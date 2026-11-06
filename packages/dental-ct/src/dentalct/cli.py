"""dentalct - CBCT segmentation and analysis for the clinic.

    dentalct anonymize export/ anon/ --mapping clinic_private/ids.csv
    dentalct fetch-ditto --out /workspace/ct-data/zips/toothfairy3   # ToothFairy3, your ditto account
    dentalct import-dataset --source toothfairy2 --src ToothFairy2/ --raw nnUNet_raw --purpose product
    dentalct predict anon/ABCD1234_cbct.nii.gz --model model.zip --out cases/ABCD1234_cbct
    dentalct analyze --image cases/ABCD1234_cbct/ABCD1234_cbct_image.nii.gz --labels ... --scan scans/ --out ...
    dentalct run anon/ABCD1234_cbct.nii.gz --model model.zip --scan pred_scans/ --out cases/ABCD1234_cbct
    dentalct check-config                      # thresholds.yaml and reasons.yaml against the code

Outputs are named after the study ID (A38): ABCD1234_cbct, ABCD1234_cbct2 for the patient's second CBCT.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def _log(*a):
    print(*a, flush=True)


def _study(study_id, path):
    """Study ID from --study-id or from an anonymised file name; anything else stops the command."""
    from .ids import StudyIdError, parse_study_id, study_id_from_path

    try:
        return parse_study_id(study_id) if study_id else study_id_from_path(path)
    except StudyIdError as exc:
        raise SystemExit(f"error: {exc}") from None


# ----------------------------------------------------------------------------------------------

def cmd_anonymize(a):
    from .anonymize import AnonymizeError, anonymize_cbct, cases_table, list_series

    try:
        if a.list:
            list_series(a.src, log=_log, cases_csv=cases_table(a.mapping, a.private))
            return 0
        rows = anonymize_cbct(a.src, a.dst, a.mapping, pairs_csv=a.pairs, private_csv=a.private,
                              dry_run=a.dry_run, log=_log)
    except AnonymizeError as exc:
        _log(f"error: {exc}")
        return 2
    except Exception as exc:  # noqa: BLE001 - its text may hold a path with a card number: the type only
        _log(f"error: anonymisation stopped: {type(exc).__name__} (no details shown: they may name files)")
        return 2
    ok = [r for r in rows if r.get("file")]
    _log(f"done: {len(ok)} volume(s) in {a.dst}; ID table: {a.mapping} (keep it in the clinic)")
    return 0 if ok else 1


def cmd_fetch_ditto(a):
    from . import fetch

    args = ["ditto", "--page", a.page, "--out", a.out, "--connections", str(a.connections)]
    if a.name:
        args += ["--name", a.name]
    if a.url:
        args += ["--url", a.url]
    if a.debug_dir:
        args += ["--debug-dir", a.debug_dir]
    return fetch.main(args)


def cmd_phantom(a):
    import numpy as np

    from .io import write_image
    from .synthetic import (PhantomConfig, ios_crowns, make_phantom, random_rigid,
                            write_dicom_series, write_ios_crowns)

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    stem = f"phantom-{a.name}"
    ph = make_phantom(PhantomConfig(spacing=a.spacing, seed=a.seed))
    write_image(ph.raw(), out / f"{stem}_cbct.nii.gz")
    write_image(ph.labels, out / f"{stem}_labels.nii.gz")
    (out / f"{stem}_truth.json").write_text(json.dumps(ph.truth, indent=1, default=float))
    if a.dicom:
        write_dicom_series(ph.raw(), out / "dicom" / stem)
    if a.scan:
        T = random_rigid(np.random.default_rng(a.seed + 1))
        write_ios_crowns(ios_crowns(ph, transform=T), out / "scan", stem)
        (out / "scan" / "true_transform_cbct_to_scan.json").write_text(json.dumps(T.tolist()))
    _log(f"phantom written to {out}; analyse it with: dentalct analyze --image {out / (stem + '_cbct.nii.gz')} "
         f"--labels {out / (stem + '_labels.nii.gz')} --out <folder>")
    return 0


def cmd_phantom_dataset(a):
    from .synthetic import write_toothfairy2_like

    version = 3 if a.like == "toothfairy3" else 2
    p = write_toothfairy2_like(a.out, n=a.n, spacing=a.spacing, version=version)
    _log(f"synthetic ToothFairy{version}-like dataset: {p}")
    return 0


def cmd_import(a):
    from .datasets import build_dataset, make_splits, read_clinic_labels, read_nnunet_dataset

    if a.schema is None:                    # ToothFairy3 keeps its 77 classes unless asked otherwise
        a.schema = "v2-tf3" if a.source == "toothfairy3" else "v1"
    if a.source in ("toothfairy2", "toothfairy3", "synthetic"):
        cases = read_nnunet_dataset(a.src, a.source, v2=a.schema != "v1")
    elif a.source == "clinic":
        if not a.labels:
            raise SystemExit("--labels is required for clinic data")
        cases = read_clinic_labels(a.src, a.labels, v2=a.schema != "v1")
    else:
        raise SystemExit(f"unknown source {a.source}")
    if a.limit:
        cases = cases[: a.limit]
    res = build_dataset(cases, a.raw, a.purpose, dataset_id=a.dataset_id, schema_name=a.schema,
                        workers=a.workers, ignore_value=a.ignore_value, fix_flips=a.fix_flips,
                        target_spacing=a.spacing)
    test = Path(a.test_list).read_text().split() if a.test_list else None
    sp = make_splits(res["folder"], n_val=a.n_val, val_full_fov=a.n_val_full, test_ids=test)
    _log(f"splits: train {len(sp['train'])}, val {len(sp['val'])}, test {len(sp['test'])}")
    print(json.dumps({"folder": res["folder"], "ok": res["ok"], "failed": res["failed"]}))
    return 0 if res["ok"] else 1


def cmd_write_splits(a):
    from .datasets import write_nnunet_splits

    p = write_nnunet_splits(a.dataset, a.preprocessed)
    _log(f"wrote {p}")
    return 0


def cmd_install_trainers(a):
    from .nnunet.install import install_trainers

    _log(f"trainers installed: {install_trainers()}")
    return 0


def cmd_export_model(a):
    from .nnunet.model import export_model

    meta = json.loads(Path(a.meta).read_text()) if a.meta else None
    p = export_model(a.results, a.out, folds=a.folds, fp16=not a.fp32, extra_meta=meta)
    _log(f"model exported: {p} ({p.stat().st_size / 1e6:.0f} MB)")
    return 0


def _load_model(a):
    from .nnunet.model import load_model

    return load_model(a.model, device=a.device, folds=a.folds, use_mirroring=a.tta,
                      tile_step_size=a.step, allow_pickle=a.allow_pickle, threads=a.threads)


def cmd_predict(a):
    from .mesh import export_meshes
    from .predict import run_segmentation

    from .anonymize import _looks_like_dicom
    from .io import is_volume_file

    inputs = [Path(a.input)]
    if inputs[0].is_dir():
        files = [p for p in inputs[0].rglob("*") if p.is_file()]
        if not any(_looks_like_dicom(p) for p in files[:50]):     # a folder of NIfTI volumes
            inputs = sorted(p for p in inputs[0].iterdir() if p.is_file() and is_volume_file(p))
    if a.study_id and len(inputs) > 1:
        raise SystemExit("error: --study-id names one study; a folder of volumes takes the IDs from the file names")
    studies = [(inp, _study(a.study_id, inp)) for inp in inputs]       # refuse raw names before any work
    model = _load_model(a)
    for inp, sid in studies:
        out = Path(a.out) if len(inputs) == 1 else Path(a.out) / sid.file_stem
        r = run_segmentation(inp, model, out, case_id=sid.file_stem, study=sid, roi=not a.no_roi,
                             postprocess=not a.no_postprocess, log=_log)
        if r["blocked"]:
            _log(f"{sid.study_id}: rule 3.6 or an unconfirmed orientation - mask without tooth numbers"
                 + (" and sides" if r.get("unsided") else "") + f", no meshes -> {out}")
            continue
        if a.meshes:
            import SimpleITK as sitk
            export_meshes(sitk.ReadImage(r["labels"]), out / "meshes", sid.file_stem)
        _log(f"{sid.study_id}: {len(r['info']['teeth'])} teeth -> {out}")
    return 0


def _seg_info_next_to(paths, sid) -> dict | None:
    """``<ID>_segmentation.json`` written by ``predict`` next to the image or the label map, if it belongs to
    this study."""
    from .io import read_json

    for path in paths:
        p = Path(path).with_name(f"{sid.file_stem}_segmentation.json")
        if p.is_file():
            info = read_json(p)
            if info.get("study_id") in (None, sid.study_id):
                return info
    return None


def _sidecar_next_to(paths, sid) -> dict | None:
    """The anonymiser's sidecar (``<ID>.json``) next to the image or the label map, if it is this study's."""
    from . import volmeta

    for path in paths:
        meta = volmeta.read_sidecar(path)
        if meta is not None and meta.get("study_id") == sid.study_id:
            return meta
    return None


def _native_voxel(image_path, seg_info, explicit):
    """Voxel of the original scan (resolution limit, R-MEAS-02): --native-voxel-mm, the predict record, or the
    image itself when it is an anonymised or phantom volume (not resampled); None when unknown."""
    from .ids import strip_volume_name

    if explicit:
        return float(explicit)
    spacing = (seg_info or {}).get("input", {}).get("spacing_mm")
    if spacing:
        return float(max(spacing))
    name = Path(image_path).name
    if strip_volume_name(name) == name.split(".")[0] and not name.split(".")[0].endswith("_image"):
        return "image"           # <ID>_cbct.nii.gz from the anonymiser, phantom-<name>_cbct.nii.gz
    return None


def _analyze(image_path, labels_path, out, sid, scans, renumber, figures, seg_info=None, mode="clinical",
             config=None, native_voxel_mm=None):
    import SimpleITK as sitk

    from . import provenance as PV
    from .analysis import analyze_case
    from .analysis.pipeline import planner_export, to_json
    from .fusion import fuse, renumber_from_scan
    from .io import write_image, write_json
    from .params import load_params
    from .preprocess import prepare_labels, prepare_volume
    from .report import build_report

    P = load_params(config)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    stem = sid.file_stem
    seg_info = seg_info or _seg_info_next_to([image_path, labels_path], sid)
    # LPS + HU-like grey scale (no-op for volumes written by `predict`)
    prep = prepare_volume(sitk.ReadImage(str(image_path), sitk.sitkFloat32), standardize=True)
    image = prep.image
    labels = prepare_labels(sitk.ReadImage(str(labels_path)), image)
    model, labels_source = PV.model_info(seg_info)
    seg_inputs = ((seg_info or {}).get("provenance") or {}).get("inputs", {})
    if labels_source == "model" and seg_inputs.get("labels_sha256") not in (None, PV.image_digest(labels)):
        labels_source = "edited_after_model"     # corrected after the model (e.g. in 3D Slicer); the model stays
    native = _native_voxel(image_path, seg_info, native_voxel_mm)
    if native is None:
        _log("[analyze] the original voxel of this scan is unknown (no segmentation.json of predict next to it): "
             "every distance is marked limited; pass --native-voxel-mm to fix that")
    from .qa import dentition as DQ

    meta = _sidecar_next_to([image_path, labels_path], sid)
    patient = (meta or {}).get("patient") or {}
    if not patient.get("age"):
        _log("[analyze] the age at the study is unknown (" + ("no sidecar of the anonymiser" if meta is None else
                                                              "the anonymiser's sidecar has none")
             + "): the dentition check uses the image alone")
    seg_dent = ((seg_info or {}).get("qa") or {}).get("dentition")
    dent = seg_dent if seg_dent and DQ.blocked(seg_dent) and labels_source == "model" else \
        DQ.assess(labels, patient.get("age"), P, age_source="sidecar" if patient.get("age") else None)
    from .io import read_image
    from .qa import orientation as OQ

    # the volume a confirmation must hold for: the scan predict read, or the volume analysed itself
    digests = {seg_inputs.get("input_sha256"), PV.image_digest(read_image(image_path))} - {None}
    conf = OQ.read_confirmation(image_path) or OQ.read_confirmation(labels_path)
    seg_ori = ((seg_info or {}).get("qa") or {}).get("orientation")
    # predict's record stays when it withheld the sides: its mask has no side left to check (run predict again
    # after a confirmation)
    ori = seg_ori if seg_ori and OQ.unconfirmed(seg_ori) and labels_source == "model" else \
        OQ.assess(labels, study_kind=sid.kind, device=(meta or {}).get("device"), confirmation_doc=conf,
                  volume_sha256=digests, study_id=sid.study_id, config=config)
    if OQ.unconfirmed(ori):
        _log("[analyze] the orientation is not confirmed (" + ", ".join(ori.get("problems") or []) + "): no tooth "
             "numbers and no sides in the outputs until a doctor confirms it (dentalct confirm-orientation)")
    renumbered = False
    fusion = None
    if (DQ.blocked(dent) or OQ.unconfirmed(ori)) and scans:
        _log("[analyze] rule 3.6 or an unconfirmed orientation: no numbering from the scan and no fusion (R-FUS-06)")
        scans = []
    if scans and renumber:
        # first pass only to get the numbering from the scan
        fusion0 = fuse(labels, scans, out / "fusion", stem, analysis=None, per_tooth=False, log=_log, params=P,
                       dentition=dent, orientation=ori)
        labels, changes = renumber_from_scan(labels, fusion0)
        if changes:
            renumbered = True
            _log(f"[fusion] CBCT teeth renumbered from the scan: {changes}")
            write_image(labels, out / f"{stem}_labels_scan_numbering.nii.gz")
            dent = None                 # new numbers: the check runs again on them
    result = analyze_case(image, labels, sid, log=_log, params=P, mode=mode, config_dir=config,
                          native_voxel_mm=native, patient=patient, dentition=dent, orientation=ori)
    prov = result["provenance"]
    prov["labels_source"] = labels_source
    prov["model"] = model if labels_source in ("model", "edited_after_model") else None
    prov["inputs"]["image_file_sha256"] = PV.file_digest(image_path)
    prov["inputs"]["labels_file_sha256"] = PV.file_digest(labels_path)
    prov["inputs"]["labels_renumbered_from_scan"] = renumbered
    if seg_inputs.get("input_sha256"):
        prov["inputs"]["scan_sha256"] = seg_inputs["input_sha256"]      # the volume predict read
    # research mode: no planner file for a clinic study (A35, R-FUS-08)
    planner_ok = not (mode == "research" and sid.kind == "clinic")
    planner = planner_export(result)              # refuses without provenance (R-GEN-06)
    if scans:
        fusion = fuse(labels, scans, out / "fusion", stem, analysis=result, log=_log, params=P,
                      export_planner=planner_ok)
    write_json(out / f"{stem}_analysis.json", to_json(result))
    if planner_ok:
        write_json(out / f"{stem}_planner.json", to_json(planner))
    else:
        _log("[analyze] research mode on a clinic study: no planner files (A35)")
    rep = build_report(result, out / f"{stem}_report.html", fusion=fusion, seg_info=seg_info,
                       figures=figures, config_dir=config)
    _log(f"report: {rep}")
    return result, fusion


def cmd_analyze(a):
    sid = _study(a.study_id, a.image)
    _analyze(a.image, a.labels, a.out, sid, a.scan, a.renumber_from_scan, not a.no_figures, mode=a.mode,
             config=a.config, native_voxel_mm=a.native_voxel_mm)
    return 0


def cmd_run(a):
    from .predict import run_segmentation

    sid = _study(a.study_id, a.input)
    model = _load_model(a)
    out = Path(a.out)
    r = run_segmentation(a.input, model, out, case_id=sid.file_stem, study=sid, roi=not a.no_roi, log=_log)
    if a.meshes and r["blocked"]:
        _log("[run] rule 3.6 or an unconfirmed orientation: no meshes (a mesh per tooth names it)")
    elif a.meshes:
        import SimpleITK as sitk

        from .mesh import export_meshes
        export_meshes(sitk.ReadImage(r["labels"]), out / "meshes", sid.file_stem)
    _analyze(r["image"], r["labels"], out, sid, a.scan, a.renumber_from_scan, not a.no_figures,
             seg_info=r["info"], mode=a.mode, config=a.config, native_voxel_mm=a.native_voxel_mm)
    return 0


def cmd_confirm_orientation(a):
    """R-QA-04: the doctor confirms the orientation of an anonymised volume (left-right, up-down, front-back as the
    header gives them) after looking at it; the record binds to the volume's voxels and names the doctor's ID,
    role and the event."""
    import uuid

    from . import provenance as PV
    from .io import read_image, write_json
    from .qa import orientation as OQ

    sid = _study(a.study_id, a.image)
    if not a.by.strip():
        raise SystemExit("error: --by names the doctor who confirms (their ID in the clinic)")
    doc = OQ.confirmation(sid.study_id, PV.image_digest(read_image(a.image)), user=a.by.strip(), role=a.role,
                          event_id=uuid.uuid4().hex)
    path = OQ.confirmation_path(a.image)
    write_json(path, doc)
    _log(f"{sid.study_id}: orientation confirmed by the {a.role} {a.by.strip()} (event {doc['event']['id']}) -> "
         f"{path.name}; run predict / run again for this volume")
    return 0


def cmd_deface(a):
    """R-ANON-02: deface an anonymised volume for a transfer outside the clinic, by its segmentation; the volume,
    its label map on the same grid and the defaced sidecar go to ``--out`` (the folder to share)."""
    import SimpleITK as sitk

    from . import volmeta
    from .deface import DefaceError, deface, defaced_sidecar, labels_on_grid
    from .io import read_image, write_image, write_json

    sid = _study(a.study_id, a.image)
    out = Path(a.out)
    for private in ("ids.csv", "cbct_private.csv", "cbct_cases_private.csv"):
        if (out / private).exists():
            raise SystemExit(f"error: {private} is in {out}: the folder to share never holds the clinic's tables")
    image = read_image(a.image)
    labels = labels_on_grid(sitk.ReadImage(str(a.labels)), image)
    meta = volmeta.read_sidecar(a.image)
    try:
        img, rep = deface(image, labels)
        doc = defaced_sidecar(meta, sid.study_id, img, labels, rep)
    except DefaceError as exc:
        _log(f"error: {exc}")
        return 2
    write_image(img, out / f"{sid.file_stem}.nii.gz")
    write_image(labels, out / f"{sid.file_stem}_labels.nii.gz")
    write_json(out / f"{sid.file_stem}.json", doc)
    _log(f"{sid.study_id}: defaced ({rep['changed_voxels']} voxels outside the segmented structures cleared, "
         f"{100 * rep['kept_fraction']:.1f} % kept) -> {out}. The method awaits validation V-07: look at the "
         "surface render before every transfer, then run dentalct phi-audit on the folder")
    return 0


def cmd_phi_audit(a):
    """R-ANON-02-04: may this folder leave the clinic?  Exit 0 only when nothing stops it."""
    from .deface import guard_share

    problems = guard_share(a.folder)
    for line in problems:
        _log(f"refused: {line}")
    _log("the folder may leave the clinic" if not problems else f"{len(problems)} problem(s): the folder stays")
    return 1 if problems else 0


def cmd_check_config(a):
    from .params import check_config, config_dir

    errors, warnings = check_config(a.config)
    for w in warnings:
        _log(f"warning: {w}")
    for e in errors:
        _log(f"error: {e}")
    if not errors:
        _log(f"ok: {config_dir(a.config)}")
    return 1 if errors else 0


def cmd_evaluate(a):
    from .evaluate import evaluate_folder

    s = evaluate_folder(a.pred, a.gt, a.out, index_coded=a.index_coded, schema_name=a.schema,
                        surface=not a.no_surface, apex=not a.no_apex, log=_log)
    print(json.dumps({k: v for k, v in s.items() if k != "classes"}, indent=1))
    return 0


def cmd_meshes(a):
    import SimpleITK as sitk

    from .mesh import export_meshes

    import numpy as np

    from . import labels as L
    from . import volmeta
    from .qa import dentition as DQ

    cid = a.case_id or Path(a.labels).name.split(".")[0].replace("_labels", "")
    labels = sitk.ReadImage(a.labels)
    present = {int(v) for v in np.unique(sitk.GetArrayViewFromImage(labels))}
    if present & {*L.UNNUMBERED_TEETH, L.CANAL_UNSIDED}:
        _log("error: a mask without tooth numbers or sides (rule 3.6 or an unconfirmed orientation): no meshes")
        return 2
    age = ((volmeta.read_sidecar(a.labels) or {}).get("patient") or {}).get("age")
    if DQ.blocked(DQ.assess(labels, age)):
        _log("error: rule 3.6 - a primary, mixed or undetermined dentition: no meshes (a mesh per tooth names it)")
        return 2
    files = export_meshes(labels, a.out, cid)
    _log(f"{len(files)} meshes written to {a.out}")
    return 0


def cmd_colors(a):
    from .labels import get_schema, slicer_color_table

    Path(a.out).write_text(slicer_color_table(get_schema(a.schema)), encoding="utf-8")
    _log(f"colour table: {a.out}")
    return 0


# ----------------------------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="dentalct", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("anonymize", help="clinic DICOM exports -> anonymised NIfTI")
    s.add_argument("src")
    s.add_argument("dst")
    s.add_argument("--mapping", required=True, help="ID table shared with aligner-seg (stays in the clinic)")
    s.add_argument("--pairs", help="CSV cbct_case,scan_case for manual pairing")
    s.add_argument("--private", help="private CSV with names/dates (default: next to --mapping)")
    s.add_argument("--list", action="store_true", help="only list what the export contains")
    s.add_argument("--dry-run", action="store_true")
    s.set_defaults(func=cmd_anonymize)

    s = sub.add_parser("fetch-ditto", help="download ToothFairy3/2 from ditto.ing.unimore.it with your "
                                           "account (DITTO_USER / DITTO_PASSWORD or a prompt); the "
                                           "portal e-mails the download link: then run again with --url")
    s.add_argument("--page", default="https://ditto.ing.unimore.it/toothfairy3/")
    s.add_argument("--out", required=True, help="folder for the archive")
    s.add_argument("--name", help="archive file name (default: as the portal names it)")
    s.add_argument("--url", help="the download link from the portal's e-mail, or the archive's address")
    s.add_argument("--connections", type=int, default=4)
    s.add_argument("--debug-dir", help="save the pages seen (secrets masked) when no archive is found")
    s.set_defaults(func=cmd_fetch_ditto)

    s = sub.add_parser("phantom", help="synthetic CBCT + labels (+ DICOM, + scan crowns) for dry runs")
    s.add_argument("out")
    s.add_argument("--name", default="demo", help="files are named phantom-<name>_... (study phantom:<name>)")
    s.add_argument("--spacing", type=float, default=0.4)
    s.add_argument("--seed", type=int, default=0)
    s.add_argument("--dicom", action="store_true")
    s.add_argument("--scan", action="store_true")
    s.set_defaults(func=cmd_phantom)

    s = sub.add_parser("phantom-dataset", help="ToothFairy-like dataset of phantoms (pipeline dry runs)")
    s.add_argument("out")
    s.add_argument("--n", type=int, default=4)
    s.add_argument("--spacing", type=float, default=1.0)
    s.add_argument("--like", choices=["toothfairy2", "toothfairy3"], default="toothfairy2")
    s.set_defaults(func=cmd_phantom_dataset)

    s = sub.add_parser("import-dataset", help="labelled dataset -> nnU-Net raw dataset (licence-checked)")
    s.add_argument("--source", required=True, choices=["toothfairy2", "toothfairy3", "clinic", "synthetic"])
    s.add_argument("--src", required=True, help="dataset folder (with dataset.json) or clinic images")
    s.add_argument("--labels", help="clinic: folder with corrected label maps")
    s.add_argument("--raw", required=True, help="nnUNet_raw folder")
    s.add_argument("--purpose", required=True, choices=["product", "personal"])
    s.add_argument("--dataset-id", type=int)
    s.add_argument("--schema", default=None, choices=["v1", "v2-tf3"],
                   help="label schema (default: v2-tf3 for toothfairy3, v1 otherwise)")
    s.add_argument("--workers", type=int, default=4)
    s.add_argument("--spacing", type=float, default=0.3)
    s.add_argument("--ignore-value", type=int, help="label value meaning 'not annotated'")
    s.add_argument("--fix-flips", action="store_true", help="flip volumes whose anatomy contradicts the header")
    s.add_argument("--n-val", type=int, default=20)
    s.add_argument("--n-val-full", type=int, default=6, help="validation cases with full field of view")
    s.add_argument("--test-list", help="file with case IDs held out for testing")
    s.add_argument("--limit", type=int)
    s.set_defaults(func=cmd_import)

    s = sub.add_parser("write-splits", help="splits.json -> nnU-Net splits_final.json")
    s.add_argument("--dataset", required=True)
    s.add_argument("--preprocessed", required=True)
    s.set_defaults(func=cmd_write_splits)

    s = sub.add_parser("install-trainers", help="copy the dental trainers into nnU-Net")
    s.set_defaults(func=cmd_install_trainers)

    s = sub.add_parser("export-model", help="trained nnU-Net folder -> compact model zip")
    s.add_argument("--results", required=True)
    s.add_argument("--out", required=True)
    s.add_argument("--folds", nargs="+")
    s.add_argument("--fp32", action="store_true")
    s.add_argument("--meta", help="JSON with extra metadata (validation metrics, data, licence)")
    s.set_defaults(func=cmd_export_model)

    def model_args(s):
        s.add_argument("--model", required=True, help="model zip / nnU-Net folder / DentalSegmentator zip")
        s.add_argument("--device", default="cpu")
        s.add_argument("--folds", nargs="+")
        s.add_argument("--tta", action="store_true", help="mirroring test-time augmentation (slower)")
        s.add_argument("--step", type=float, default=0.5, help="sliding-window step (fraction of patch)")
        s.add_argument("--threads", type=int)
        s.add_argument("--allow-pickle", action="store_true",
                       help="open a checkpoint with full pickle (only files from a trusted source)")
        s.add_argument("--no-roi", action="store_true")

    def study_arg(s):
        s.add_argument("--study-id", "--case-id", dest="study_id",
                       help="study ID (default: from the anonymised file name, e.g. Q7K2M9XA_cbct2)")

    def mode_args(s):
        s.add_argument("--mode", choices=["clinical", "research"], default="clinical",
                       help="research: also the experimental signs; every output is marked Research use only")
        s.add_argument("--config", help="folder with thresholds.yaml and reasons.yaml (default: the package's)")
        s.add_argument("--native-voxel-mm", type=float,
                       help="voxel of the original scan when the image was resampled and its segmentation.json is "
                            "not next to it (resolution limit)")

    s = sub.add_parser("predict", help="segment CBCT volume(s)")
    s.add_argument("input")
    s.add_argument("--out", required=True)
    study_arg(s)
    s.add_argument("--no-postprocess", action="store_true")
    s.add_argument("--meshes", action="store_true")
    model_args(s)
    s.set_defaults(func=cmd_predict)

    def analysis_args(s):
        s.add_argument("--scan", nargs="+", help="aligner-seg prediction folder(s) of the same patient")
        s.add_argument("--renumber-from-scan", action="store_true",
                       help="take FDI numbers from the scan where they disagree with the CBCT")
        s.add_argument("--no-figures", action="store_true")

    s = sub.add_parser("analyze", help="measurements, fusion and report for a segmented CBCT")
    s.add_argument("--image", required=True)
    s.add_argument("--labels", required=True)
    s.add_argument("--out", required=True)
    study_arg(s)
    analysis_args(s)
    mode_args(s)
    s.set_defaults(func=cmd_analyze)

    s = sub.add_parser("run", help="predict + analyze + fusion + report")
    s.add_argument("input")
    s.add_argument("--out", required=True)
    study_arg(s)
    s.add_argument("--meshes", action="store_true")
    model_args(s)
    analysis_args(s)
    mode_args(s)
    s.set_defaults(func=cmd_run)

    s = sub.add_parser("confirm-orientation", help="a doctor confirms that a volume's left-right, up-down and "
                       "front-back are as its header gives them (R-QA-04)")
    s.add_argument("image", help="the anonymised volume (<ID>_cbct.nii.gz)")
    s.add_argument("--by", required=True, help="the confirming doctor's ID in the clinic")
    s.add_argument("--role", default="doctor", choices=["doctor"])
    s.add_argument("--study-id", default=None)
    s.set_defaults(func=cmd_confirm_orientation)

    s = sub.add_parser("deface", help="deface an anonymised volume by its segmentation before it leaves the clinic "
                       "(R-ANON-02)")
    s.add_argument("image", help="the anonymised volume (<ID>_cbct.nii.gz, its sidecar next to it)")
    s.add_argument("--labels", required=True, help="its segmentation (predict's <ID>_labels.nii.gz)")
    s.add_argument("--out", required=True, help="the folder to share")
    s.add_argument("--study-id", default=None)
    s.set_defaults(func=cmd_deface)

    s = sub.add_parser("phi-audit", help="may this folder leave the clinic? (defacing, identifier tables, DICOM)")
    s.add_argument("folder")
    s.set_defaults(func=cmd_phi_audit)

    s = sub.add_parser("check-config", help="check thresholds.yaml and reasons.yaml against the code")
    s.add_argument("--config", help="folder with thresholds.yaml and reasons.yaml (default: the package's)")
    s.set_defaults(func=cmd_check_config)

    s = sub.add_parser("evaluate", help="metrics of predictions against reference labels")
    s.add_argument("--pred", required=True)
    s.add_argument("--gt", required=True)
    s.add_argument("--out", required=True)
    s.add_argument("--index-coded", action="store_true", help="files hold nnU-Net indices (schema)")
    s.add_argument("--schema", default="v1")
    s.add_argument("--no-surface", action="store_true")
    s.add_argument("--no-apex", action="store_true")
    s.set_defaults(func=cmd_evaluate)

    s = sub.add_parser("meshes", help="STL per structure from a label map")
    s.add_argument("--labels", required=True)
    s.add_argument("--out", required=True)
    s.add_argument("--case-id")
    s.set_defaults(func=cmd_meshes)

    s = sub.add_parser("colors", help="3D Slicer colour table for FDI-coded label maps")
    s.add_argument("out")
    s.add_argument("--schema", default="v2-tf3", choices=["v1", "v2-tf3"])
    s.set_defaults(func=cmd_colors)
    return p


def main(argv=None) -> int:
    from .params import ConfigError
    from .provenance import ProvenanceError

    args = build_parser().parse_args(argv)
    try:
        return int(args.func(args) or 0)
    except ProvenanceError as exc:
        _log(f"error: {exc}")
        _log("hint: a label map from an older predict lacks the model hash - run `dentalct predict` again, or "
             "analyse the label map as a file without its segmentation.json")
        return 2
    except ConfigError as exc:
        _log(f"error: {exc}")
        _log("hint: run `dentalct check-config` (and see the header of configs/thresholds.yaml)")
        return 2


if __name__ == "__main__":
    sys.exit(main())
