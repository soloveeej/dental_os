"""Command line interface: ``alignerseg <command> --help``."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def _cmd_synth(a):
    from .synth import write_dataset, write_poseidon3d_zip, write_teeth3ds_archives, write_tsinghua_dataset

    if a.format == "prostho":
        from .synth import write_prostho_release

        out = write_prostho_release(a.out, n_scans=a.patients, seed=a.seed, spacing=a.spacing)
        print(f"wrote a synthetic ProsthoObjects3D release ({a.patients} scans) to {out}")
        return
    if a.format.startswith("unlabeled-"):
        from .synth import write_unlabeled_dataset

        cases = write_unlabeled_dataset(a.out, layout=a.format.split("-", 1)[1], n_cases=a.patients,
                                        seed=a.seed, spacing=a.spacing)
        print(f"wrote {len(cases)} synthetic cases without labels ({a.format}) to {a.out}")
        return
    if a.format == "tsinghua":
        cases = write_tsinghua_dataset(a.out, n_cases=a.patients, seed=a.seed, spacing=a.spacing,
                                       orientation=a.orientation)
        print(f"wrote {len(cases)} synthetic cases in the Tsinghua layout to {a.out}")
        return
    if a.format == "teeth3ds-zip":
        names = write_teeth3ds_archives(a.out, n_patients=a.patients, seed=a.seed, spacing=a.spacing,
                                        orientation=a.orientation, mislabel_test=a.mislabel_test)
        print(f"wrote {len(names)} synthetic scans as Teeth3DS-like zip parts to {a.out}")
        return
    if a.format == "poseidon3d":
        cases = write_poseidon3d_zip(a.out, n_cases=a.patients, seed=a.seed, encoding=a.encoding,
                                     spacing=a.spacing, orientation=a.orientation)
        print(f"wrote {len(cases)} synthetic cases in the Poseidon3D layout ({a.encoding}) to {a.out}")
        return
    names = write_dataset(a.out, n_patients=a.patients, seed=a.seed, spacing=a.spacing,
                          orientation=a.orientation)
    print(f"wrote {len(names)} synthetic scans to {a.out}")


def _cmd_download(a):
    from .download import DownloadError, download, use_cookies

    if a.cookies:
        use_cookies(a.cookies)
    try:
        download(a.url, a.out, md5=a.md5, workers=a.workers, chunk=int(a.chunk_mb * (1 << 20)),
                 timeout=a.timeout, deadline_min=a.deadline_min,
                 log=lambda s: print(s, flush=True), reject_html=bool(a.cookies) or a.reject_html)
    except DownloadError as exc:
        print(f"DOWNLOAD INCOMPLETE: {exc}", flush=True)
        sys.exit(4)


def _cmd_osf_download(a):
    from .download import DownloadError, osf_download

    try:
        osf_download(a.node, a.out, include=a.include, exclude=a.exclude, max_gb=a.max_gb,
                     workers=a.workers, log=lambda s: print(s, flush=True))
    except DownloadError as exc:
        print(f"DOWNLOAD INCOMPLETE: {exc}", flush=True)
        sys.exit(4)


def _cmd_merge_splits(a):
    from .splits import merge_splits, write_split

    parts = []
    for spec in a.split:
        path, _, rep = spec.partition(":") if not Path(spec).exists() else (spec, "", "")
        parts.append((path, int(rep) if rep else 1))
    merged = merge_splits(parts)
    write_split(a.out, merged)
    print(f"merged split -> {a.out}: " + ", ".join(f"{k} {len(v)}" for k, v in merged.items()))


def _cmd_teeth3ds_download(a):
    from .download import DownloadError
    from .teeth3ds import download_teeth3ds

    try:
        got = download_teeth3ds(a.out, split_dir=a.split_out, node=a.node, max_gb=a.max_gb,
                                workers=a.workers, log=lambda s: print(s, flush=True))
    except DownloadError as exc:
        print(f"DOWNLOAD INCOMPLETE: {exc}", flush=True)
        sys.exit(4)
    print(f"Teeth3DS+: {len(got)} data parts in {a.out}", flush=True)


def _cmd_import_teeth3ds(a):
    from .teeth3ds import ImportError_, import_teeth3ds

    try:
        s = import_teeth3ds(a.src, a.out, a.report, split_dir=a.split_dir, workers=a.workers,
                            limit=a.limit, render=not a.no_render, val_by=a.val_by)
    except ImportError_ as exc:
        print(f"IMPORT FAILED: {exc}")
        sys.exit(2)
    print(json.dumps(s, indent=1, ensure_ascii=False))
    if s["accepted"] < a.min_accept * max(s["scans_found"], 1):
        print(f"IMPORT FAILED: only {s['accepted']} of {s['scans_found']} scans passed the checks "
              f"(required: {a.min_accept:.0%}); see the report folder")
        sys.exit(3)


def _cmd_import_tsinghua(a):
    from .tsinghua import FormatError, import_tsinghua

    try:
        s = import_tsinghua(a.src, a.out, a.report, workers=a.workers, include_final=a.include_final,
                            limit=a.limit, mesh_mode="link" if a.link else "ply",
                            val_frac=a.val_frac, test_frac=a.test_frac, render=not a.no_render)
    except FormatError as exc:
        print(f"IMPORT FAILED: {exc}")
        sys.exit(2)
    print(json.dumps(s, indent=1, ensure_ascii=False))
    if s["accepted"] < a.min_accept * max(s["imported"], 1):
        print(f"IMPORT FAILED: only {s['accepted']} of {s['imported']} scans passed the checks "
              f"(required: {a.min_accept:.0%}); see the report folder")
        sys.exit(3)


def _cmd_import_poseidon3d(a):
    from .poseidon3d import FormatError, import_poseidon3d

    try:
        s = import_poseidon3d(a.src, a.out, a.report, workers=a.workers, calib_scans=a.calib,
                              limit=a.limit, render=not a.no_render)
    except FormatError as exc:
        print(f"IMPORT FAILED: {exc}")
        sys.exit(2)
    print(json.dumps(s, indent=1, ensure_ascii=False))
    if s["accepted"] < a.min_accept * max(s["labeled"], 1):
        print(f"IMPORT FAILED: only {s['accepted']} of {s['labeled']} scans passed the checks "
              f"(required: {a.min_accept:.0%}); see the report folder")
        sys.exit(3)


def _cmd_ditto_login(a):
    from .ditto import interactive_login

    if not interactive_login(a.out, a.check, a.user):
        sys.exit(5)


def _cmd_salvage_zip(a):
    from .salvage import SalvageError, salvage_zip

    try:
        rep = salvage_zip(a.part, a.out, keep=a.keep, workers=a.workers, log=lambda s: print(s, flush=True))
    except SalvageError as exc:
        print(f"SALVAGE FAILED: {exc}", flush=True)
        sys.exit(6)
    if a.report:
        Path(a.report).parent.mkdir(parents=True, exist_ok=True)
        Path(a.report).write_text(json.dumps(rep, indent=1, ensure_ascii=False))
    if rep["extracted"] + rep["already_there"] == 0:
        print("SALVAGE FAILED: no wanted file could be recovered", flush=True)
        sys.exit(6)


def _cmd_zenodo_download(a):
    from .download import DownloadError, zenodo_download

    try:
        zenodo_download(a.record, a.out, include=a.include, exclude=a.exclude, max_gb=a.max_gb,
                        workers=a.workers, deadline_min=a.deadline_min, log=lambda s: print(s, flush=True))
    except DownloadError as exc:
        print(f"DOWNLOAD INCOMPLETE: {exc}", flush=True)
        sys.exit(4)


def _cmd_import_prostho(a):
    from .prostho import import_prostho

    rows = import_prostho(a.src, a.metadata, a.out)
    ok = sum(not r["error"] for r in rows)
    if ok < a.min_accept * max(len(rows), 1):
        print(f"IMPORT FAILED: only {ok} of {len(rows)} scans imported (required: {a.min_accept:.0%}); "
              f"see {Path(a.out) / 'prostho_index.csv'}")
        sys.exit(3)


def _cmd_import_unlabeled(a):
    from .unlabeled import import_unlabeled

    rows = import_unlabeled(a.src, a.out, a.prefix, source=a.source, exclude=a.exclude or "",
                            workers=a.workers, known=a.known or ())
    ok = sum(not r["error"] for r in rows)
    if ok == 0:
        print(f"IMPORT FAILED: no usable scan; see {Path(a.out) / 'import_summary.json'}")
        sys.exit(3)


def _cmd_pseudo_label(a):
    from .pseudo import PseudoConfig, run_pseudo

    ratio = a.jaw_ratio_min
    if a.jaw_calibration:
        from .pseudo import ratio_threshold

        reps = [json.loads(Path(f).read_text()) for f in a.jaw_calibration if Path(f).exists()]
        ratio = ratio_threshold(reps, fallback=max(a.jaw_ratio_min, 4.0))   # unproven: only very clear cases
        print(f"unknown jaws: crown widths decide from ratio {ratio} (calibrated on {len(reps)} reports)")
    cfg = PseudoConfig(conf_min=a.conf_min, tooth_conf_min=a.tooth_conf_min, min_teeth=a.min_teeth,
                       max_ignored=a.max_ignored, tta=a.tta, tta_mirror=not a.no_mirror,
                       holdout_every=a.holdout_every, jaw_ratio_min=ratio)
    rows = run_pseudo(a.import_dir, a.checkpoint, a.out, cfg, workers=a.workers, device=a.device,
                      limit=a.limit, log=lambda s: print(s, flush=True))
    if rows and sum(bool(r.get("error")) for r in rows) > 0.5 * len(rows):
        print(f"PSEUDO-LABELS FAILED: most scans ended with an error; see {Path(a.out) / 'pseudo_report.json'}")
        sys.exit(3)


def _cmd_eval_holdout(a):
    from .pseudo import eval_holdout

    names = [ln.strip() for ln in Path(a.names).read_text().splitlines() if ln.strip()]
    s = eval_holdout(a.import_dir, a.checkpoint, names, a.out, workers=a.workers, device=a.device)
    print(json.dumps(s, indent=1))


def _cmd_anonymize(a):
    from .anonymize import AnonymizeError, anonymize_folder, summarize

    try:
        rows = anonymize_folder(a.src, a.dst, a.mapping, private_csv=a.private,
                                patient_regex=a.patient_regex, keep_colors=a.keep_colors,
                                dry_run=a.dry_run, log=print if (a.verbose or a.dry_run) else None,
                                max_minutes=a.max_minutes)
    except AnonymizeError as exc:          # its text names no patient (pseudonyms only)
        print(f"error: {exc}")
        raise SystemExit(2) from None
    if any(r.get("_stopped") for r in rows):
        print(f"STOPPED after {a.max_minutes} min (time limit); run the same command again to continue")
    s = summarize(rows)
    what = "would anonymise" if a.dry_run else "anonymised"
    print(f"{what} {s['scans']} scans (upper {s['upper']}, lower {s['lower']}, jaw unknown "
          f"{s['jaw_unknown']}) of {s['patients']} patients -> {a.dst}; skipped {s['skipped']}")
    print(f"patients with 2+ visits: {s['patients_with_2plus_visits']}; first-to-last scan 90+ days "
          f"apart (likely before/after): {s['pairs_90_days_plus']} (median span {s['median_span_days']} days)")
    if s["initials_only"]:
        print(f"  {s['initials_only']} patients are named by initials only: two people with the same "
              "initials become one patient (export with the card number to keep them apart)")
    if not a.dry_run:
        print(f"ID table and scans_private.csv (keep in the clinic): {a.mapping}")
    for r in rows:
        w = r.get("warnings", "")
        if w and w not in ("already anonymised",):
            print(f"  ! {r.get('file') or '-'}: {w}")


def _cmd_preprocess(a):
    from .preprocess import PrepConfig, preprocess_dataset

    cfg = PrepConfig(target_faces=a.faces, deciduous=a.deciduous)
    rows = preprocess_dataset(a.data_root, a.out, cfg, workers=a.workers, unlabeled=a.unlabeled,
                              include_unreviewed=a.include_unreviewed)
    bad = [r for r in rows if r.get("error")]
    warn = [r for r in rows if not r.get("error") and r.get("warnings")]
    print(f"prepared {len(rows) - len(bad)} scans -> {a.out} (index.csv); errors: {len(bad)}; "
          f"orientation warnings: {len(warn)}")
    skipped = Path(a.out) / "skipped.csv"
    if skipped.exists():
        n = sum(1 for _ in open(skipped)) - 1
        print(f"  skipped {n} labelled scans that are not reviewed or are deferred: {skipped}")
    for r in bad[:10]:
        print(f"  x {r['name']}: {r['error']}")
    for r in warn[:10]:
        print(f"  ! {r['name']}: {r['warnings']}")


def _cmd_split(a):
    from .splits import make_split, split_from_teeth3ds, write_split

    names = []
    for d in a.processed:
        names += [p.stem for p in Path(d).glob("*.npz")]
    if a.teeth3ds_split_dir:
        split = split_from_teeth3ds(a.teeth3ds_split_dir, names, a.val_frac, a.seed)
    elif a.test_list:
        from .splits import patient_of

        wanted = {ln.strip() for ln in Path(a.test_list).read_text().splitlines() if ln.strip()}
        test = [n for n in names if n in wanted or patient_of(n) in wanted]
        split = make_split(names, a.val_frac, 0.0, a.seed, fixed_test=test)
    else:
        split = make_split(names, a.val_frac, a.test_frac, a.seed)
    write_split(a.out, split)
    print(" ".join(f"{k}: {len(v)}" for k, v in split.items()), "->", a.out)


def _cmd_train(a):
    from .config import load_config
    from .train import train

    cfg = load_config(a.config, a.overrides)
    res = train(cfg, resume=not a.no_resume)
    print(json.dumps(res, indent=1))


def _cmd_export_model(a):
    from .train import export_model

    info = export_model(a.checkpoint, a.out, licence_note=a.licence_note)
    print(f"wrote {a.out} (epoch {info['epoch']}, best val mIoU {info['best_metric']:.4f})")


def _infer_cfg(a):
    from .infer import InferConfig

    return InferConfig(graphcut=not a.no_graphcut, lam=a.lam, refine_full=a.refine,
                       refine_lam=a.refine_lam, tta=a.tta, min_tooth_confidence=a.min_confidence,
                       tidy_molars=not a.no_tidy,
                       renumber="off" if a.no_renumber else ("apply" if a.renumber_apply else "flag"))


def _cmd_predict(a):
    from .infer import ModelChooser, Predictor, predict_file
    from .io import MESH_EXTS

    pred = Predictor(a.checkpoint, device=a.device, cfg=_infer_cfg(a))
    if a.checkpoint_base:
        pred = ModelChooser(pred, Predictor(a.checkpoint_base, device=a.device, cfg=_infer_cfg(a)),
                            (Path(a.checkpoint).stem, Path(a.checkpoint_base).stem))
    src = Path(a.input)
    files = [src] if src.is_file() else sorted(p for p in src.rglob("*") if p.suffix.lower() in MESH_EXTS)
    for f in files:
        res = predict_file(pred, f, a.jaw, a.out, crowns=not a.no_crowns, render=not a.no_render,
                           flip_occlusal=a.flip_occlusal)
        rep = res["report"]
        status = "NEEDS REVIEW" if rep["needs_review"] else "ok"
        print(f"{f.name}: {rep['n_teeth']} teeth, {rep['timings']['total_s']:.1f}s, {status}")
        for fl in rep["flags"]:
            print(f"   - {fl}")
        for fx in rep.get("auto_fixes", []):
            print(f"   * fixed {fx}")


def _cmd_prelabel(a):
    from .dentition import NOT_DECLARED_NOTE
    from .prelabel import REFUSED, prelabel

    only = None
    if a.only:
        only = {ln.strip() for ln in Path(a.only).read_text().splitlines() if ln.strip()}
    listed = _read_dentition_list(a.dentition_list)
    if not a.dentition and not listed:
        print(f"note: {NOT_DECLARED_NOTE}")
    rows = prelabel(a.input, a.checkpoint, a.out, checkpoint_base=a.checkpoint_base, device=a.device,
                    infer_cfg=_infer_cfg(a), render=not a.no_render, limit=a.limit, only=only,
                    retry_errors=a.retry_errors, workers=a.workers, dentition=a.dentition, dentition_list=listed)
    refused = [r for r in rows if str(r.get("error") or "").startswith(REFUSED)]
    bad = [r for r in rows if r.get("error") and r not in refused]
    review = [r for r in rows if not r.get("error") and int(r.get("n_flags") or 0) > 0]
    print(f"pre-labelled {len(rows) - len(bad) - len(refused)} scans -> {a.out} (summary.csv); "
          f"flagged for review: {len(review)}; errors: {len(bad)}"
          + (f"; not pre-labelled, declared mixed or primary dentition: {len(refused)}" if refused else ""))


def _read_dentition_list(path) -> dict | None:
    """The ``--dentition-list`` of prelabel and select (dental-seg G-55); a list with an error stops the command."""
    from .dentition import read_dentition_list

    if not path:
        return None
    try:
        return read_dentition_list(path)
    except (OSError, ValueError) as exc:      # the message gives the row, never a scan name
        print(f"error: {exc}")
        raise SystemExit(2) from None


def _cmd_select(a):
    from .selection import select_from_files

    counts = select_from_files(a.summary, a.out, previous=a.previous, n_train=a.train, n_test=a.test,
                               n_calib=a.calib, test_hard_frac=a.test_hard_frac,
                               max_per_patient=a.max_per_patient, seed=a.seed,
                               include_base_models=a.include_base_models,
                               dentition=_read_dentition_list(a.dentition_list))
    print("selection -> " + str(Path(a.out) / "selection.csv") + ": " +
          ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))
    print(f"  labelling order: {Path(a.out) / 'to_label.txt'}; test patients for 'split --test-list': "
          f"{Path(a.out) / 'test_patients.txt'}; summary: {Path(a.out) / 'selection.md'}")


def _cmd_pack(a):
    from .collect import pack_batches
    from .selection import read_selection

    rows = read_selection(a.selection)
    subsets = tuple(x.strip() for x in a.subsets.split(","))
    index = pack_batches(rows, a.prelabels, a.out, batch_size=a.batch_size, labels_only=a.labels_only,
                         subsets=subsets)
    batches = sorted({r["batch"] for r in index})
    print(f"{len(index)} scans in {len(batches)} batches -> {a.out} (index.csv)")


def _cmd_collect(a):
    from .collect import collect_labels
    from .selection import read_selection

    sel = read_selection(a.selection) if a.selection else None
    rows = collect_labels(a.returned, a.anon, a.out, prelabel_dir=a.prelabels, selection_rows=sel,
                          report_dir=a.report, log=print if a.verbose else (lambda *x: None),
                          min_active_seconds_unedited=a.min_active_seconds_unedited,
                          review_per_batch=a.review_per_batch)
    ok = [r for r in rows if not r.get("error")]
    rep = Path(a.report or a.out)
    print(f"collected {len(ok)} labelled scans -> {a.out}; not accepted: {len(rows) - len(ok)}; "
          f"report: {rep / 'collect_summary.md'}")
    for r in rows:
        if r.get("error"):
            print(f"  x {r['name']}: {r['error']}")
    if a.zip:
        from .collect import zip_folder

        zp = zip_folder(a.out)
        print(f"archive: {zp} ({zp.stat().st_size / 1e9:.2f} GB) - stays on the clinic Mac until the lawyer "
              "confirms that the consents cover a transfer to a pod (G-06)")


def _cmd_evaluate(a):
    from .evaluate import evaluate

    s = evaluate(a.checkpoint, a.processed, a.split, a.subset, a.out, _infer_cfg(a), a.limit,
                 device=a.device)
    print(json.dumps({k: v for k, v in s.items() if k != "gate"}, indent=1))
    for k, v in s["gate"].items():
        print(f"  {k}: {v['value']:.3f} (threshold {v['threshold']}) -> {'PASS' if v['pass'] else 'FAIL'}")


def _cmd_compare(a):
    from .evaluate import compare_labels

    print(json.dumps(compare_labels(a.mesh, a.a, a.b), indent=1))


def _cmd_labels_to_ply(a):
    from .labeltools import labels_to_ply

    labels_to_ply(a.mesh, a.labels, a.out)
    print(f"wrote {a.out} (paint corrections in MeshLab with the palette colours)")


def _cmd_ply_to_labels(a):
    from .labeltools import ply_to_labels

    info = ply_to_labels(a.ply, a.jaw, a.out, reference_mesh=a.mesh, id_patient=a.id or "")
    print(f"wrote {a.out}: {info}")


def _cmd_import_face_labels(a):
    import yaml

    from .labeltools import import_face_labels

    label_map = yaml.safe_load(Path(a.label_map).read_text()) if a.label_map else None
    out = import_face_labels(a.mesh, a.face_labels, a.jaw, a.out, a.name, label_map)
    print(f"wrote {out}")


def _cmd_render(a):
    import numpy as np

    from .canonical import estimate_frame
    from .fdi import fdi_to_class
    from .geometry import vertex_to_face_labels
    from .io import load_mesh, read_labels_json
    from .render import render_panels

    mesh = load_mesh(a.mesh)
    frame = estimate_frame(mesh.vertices, mesh.faces, flip_occlusal=a.flip_occlusal)
    Vc = frame.apply(mesh.vertices)
    F = mesh.faces
    fcls = ffdi = None
    if a.labels:
        lab = read_labels_json(a.labels)
        fdi = np.asarray(lab["labels"])
        fcls = vertex_to_face_labels(F, fdi_to_class(fdi, lab["jaw"] or a.jaw))
        ffdi = vertex_to_face_labels(F, fdi)
    render_panels(a.out, [(Vc, F, fcls, Path(a.mesh).name, ffdi)], size=6.0, side_view=True)
    q = frame.quality
    print(f"wrote {a.out}")
    print(f"orientation: arch width {q['arch_width']:.1f} mm, depth {q['arch_depth']:.1f} mm, "
          f"mirror symmetry {q['symmetry_mm']:.2f} mm, normal ratio {q['normal_ratio']:.2f}")
    for w in q["warnings"]:
        print(f"  ! {w}")
    print("check: incisors at the top of the occlusal view and crowns pointing up in the side view")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="alignerseg", description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("synth", help="write synthetic scans (pipeline smoke tests only)")
    s.add_argument("--out", required=True, help="folder (teeth3ds format) or .zip (poseidon3d format)")
    s.add_argument("--format", choices=["teeth3ds", "teeth3ds-zip", "poseidon3d", "tsinghua", "prostho",
                                        "unlabeled-bite2text", "unlabeled-bits2bites", "unlabeled-nojaw"],
                   default="teeth3ds",
                   help="teeth3ds-zip: zip parts like the Teeth3DS+ download, --out is a folder; prostho: "
                        "ProsthoObjects3D-like zips + MetaData.csv; unlabeled-*: releases without tooth labels")
    s.add_argument("--encoding", default="names",
                   choices=["names", "names-mirrored", "arch-int16", "dict", "fdi", "poseidon", "poseidon-last",
                            "poseidon-jawflip"],
                   help="how per-face regions are pickled (poseidon3d format only)")
    s.add_argument("--patients", type=int, default=20)
    s.add_argument("--seed", type=int, default=0)
    s.add_argument("--spacing", type=float, default=0.4)
    s.add_argument("--orientation", choices=["random", "mild", "none"], default="random")
    s.add_argument("--mislabel-test", type=int, default=0,
                   help="teeth3ds-zip: so many test scans with labels mirrored left to right, which the import rejects "
                        "(they stay in the official test list, like the real ones)")
    s.set_defaults(func=_cmd_synth)

    s = sub.add_parser("download", help="resumable parallel download with checksum (datasets)")
    s.add_argument("--url", action="append", required=True, help="repeat for mirrors / alternative URLs")
    s.add_argument("--out", required=True)
    s.add_argument("--md5")
    s.add_argument("--workers", type=int, default=6)
    s.add_argument("--chunk-mb", type=float, default=8.0)
    s.add_argument("--timeout", type=float, default=60.0, help="seconds without data before a retry")
    s.add_argument("--deadline-min", type=float, default=120.0)
    s.add_argument("--cookies", help="Netscape cookie file of a signed-in session (ditto-login)")
    s.add_argument("--reject-html", action="store_true",
                   help="a web page instead of the file is an error (on with --cookies)")
    s.set_defaults(func=_cmd_download)

    s = sub.add_parser("ditto-login", help="sign in to ditto.ing.unimore.it in the terminal; saves only the session cookies")
    s.add_argument("--out", required=True, help="cookie file (mode 600)")
    s.add_argument("--check", nargs="*", default=[], help="archive links to try with the new session")
    s.add_argument("--user", help="e-mail / user name (else asked, or DITTO_USER)")
    s.set_defaults(func=_cmd_ditto_login)

    s = sub.add_parser("salvage-zip",
                       help="files out of an incomplete ranged download (<archive>.part + .part.json)")
    s.add_argument("--part", required=True, help="<archive>.part written by `download`")
    s.add_argument("--out", required=True, help="destination folder")
    s.add_argument("--keep", default=r"\.(stl|ply|obj|off)$", help="regex of the member names to extract")
    s.add_argument("--report", help="JSON report (lost and damaged members, file types in the archive)")
    s.add_argument("--workers", type=int, default=8)
    s.set_defaults(func=_cmd_salvage_zip)

    s = sub.add_parser("osf-download", help="download the files of an OSF project (e.g. Teeth3DS+: xctdy)")
    s.add_argument("--node", required=True)
    s.add_argument("--out", required=True)
    s.add_argument("--include", default=r"\.zip$", help="regex on the file path")
    s.add_argument("--exclude", default=r"landmark|kpt|keypoint|sample", help="regex on the file path")
    s.add_argument("--max-gb", type=float, default=60.0)
    s.add_argument("--workers", type=int, default=6)
    s.set_defaults(func=_cmd_osf_download)

    s = sub.add_parser("merge-splits", help="union of split files (training part of each can be repeated)")
    s.add_argument("--split", action="append", required=True,
                   help="split.json, or split.json:N to list its training scans N times")
    s.add_argument("--out", required=True)
    s.set_defaults(func=_cmd_merge_splits)

    s = sub.add_parser("teeth3ds-download",
                       help="Teeth3DS+ data parts + official split from OSF (CC BY-NC-ND; product use by Udini's permission)")
    s.add_argument("--out", required=True, help="folder for data_part_1..7.zip")
    s.add_argument("--split-out", help="folder for the official split files (training_/testing_*.txt)")
    s.add_argument("--node", default="xctdy", help="OSF project holding the split files")
    s.add_argument("--max-gb", type=float, default=30.0)
    s.add_argument("--workers", type=int, default=6)
    s.set_defaults(func=_cmd_teeth3ds_download)

    s = sub.add_parser("import-teeth3ds",
                       help="Teeth3DS+ zips/folders -> <name>.ply + FDI labels (CC BY-NC-ND; product use by Udini's permission)")
    s.add_argument("--src", nargs="+", required=True, help="zip parts and/or folders")
    s.add_argument("--out", required=True)
    s.add_argument("--report", required=True)
    s.add_argument("--split-dir", help="folder with training_/testing_upper/lower.txt (official split)")
    s.add_argument("--workers", type=int, default=4)
    s.add_argument("--limit", type=int)
    s.add_argument("--no-render", action="store_true")
    s.add_argument("--min-accept", type=float, default=0.8)
    s.add_argument("--val-by", choices=["patient", "scan"], default="patient",
                   help="validation scans chosen by patient (default) or by scan (reproduces the split of "
                        "teeth3ds_v1 / main_v1, whose val could share patients with train)")
    s.set_defaults(func=_cmd_import_teeth3ds)

    s = sub.add_parser("import-poseidon3d",
                       help="Poseidon3D zip/folder -> <name>.ply + FDI labels, with format checks")
    s.add_argument("--src", required=True, help="poseidon3d.zip (read without extracting) or its folder")
    s.add_argument("--out", required=True)
    s.add_argument("--report", required=True, help="folder for format/calibration/import reports")
    s.add_argument("--workers", type=int, default=4)
    s.add_argument("--calib", type=int, default=24, help="scans used to calibrate the label decoding (half per jaw)")
    s.add_argument("--limit", type=int)
    s.add_argument("--no-render", action="store_true")
    s.add_argument("--min-accept", type=float, default=0.5,
                   help="fail (exit 3) if a smaller fraction of the labelled scans passes the checks")
    s.set_defaults(func=_cmd_import_poseidon3d)

    s = sub.add_parser("import-tsinghua",
                       help="Tsinghua pre/post dataset (case/ori/U_Ori.stl + .json) -> meshes + FDI labels")
    s.add_argument("--src", required=True, help="folder with the extracted case folders")
    s.add_argument("--out", required=True)
    s.add_argument("--report", required=True, help="folder for the format/import reports and split.json")
    s.add_argument("--workers", type=int, default=4)
    s.add_argument("--include-final", action="store_true",
                   help="also the planned post-treatment setups (<name>_upper2 / _lower2)")
    s.add_argument("--link", action="store_true",
                   help="link the source STL instead of writing a PLY copy (saves disk; keep the source)")
    s.add_argument("--val-frac", type=float, default=0.05)
    s.add_argument("--test-frac", type=float, default=0.1)
    s.add_argument("--limit", type=int)
    s.add_argument("--no-render", action="store_true")
    s.add_argument("--min-accept", type=float, default=0.8,
                   help="fail (exit 3) if a smaller fraction of the scans passes the checks")
    s.set_defaults(func=_cmd_import_tsinghua)

    s = sub.add_parser("zenodo-download", help="every (matching) file of a public Zenodo record, resumable, md5-checked")
    s.add_argument("--record", required=True, help="record number, e.g. 18488594 (ProsthoObjects3D)")
    s.add_argument("--out", required=True)
    s.add_argument("--include", default=".", help="regex on the file name")
    s.add_argument("--exclude", default="")
    s.add_argument("--max-gb", type=float, default=60.0)
    s.add_argument("--workers", type=int, default=6)
    s.add_argument("--deadline-min", type=float, default=240.0)
    s.set_defaults(func=_cmd_zenodo_download)

    s = sub.add_parser("import-prostho",
                       help="ProsthoObjects3D (CC BY 4.0): STL + object boxes + MetaData.csv -> scans + objects")
    s.add_argument("--src", required=True, nargs="+", help="extracted archives (folders with <id>.stl + .json)")
    s.add_argument("--metadata", required=True, help="MetaData.csv of the release")
    s.add_argument("--out", required=True)
    s.add_argument("--min-accept", type=float, default=0.7)
    s.set_defaults(func=_cmd_import_prostho)

    s = sub.add_parser("import-unlabeled",
                       help="scans without tooth labels (Bite2Text, Bits2Bites, STSR ...) -> named links + index")
    s.add_argument("--src", required=True, nargs="+", help="extracted release folder(s)")
    s.add_argument("--out", required=True)
    s.add_argument("--prefix", required=True, help="name prefix, e.g. B2T -> B2T0001_upper")
    s.add_argument("--source", default="", help="source name in the reports (default: the prefix)")
    s.add_argument("--exclude", help="regex on the relative path of files to leave out")
    s.add_argument("--known", nargs="*", help="earlier import folders: their scans count as duplicates here")
    s.add_argument("--workers", type=int, default=4)
    s.set_defaults(func=_cmd_import_unlabeled)

    s = sub.add_parser("pseudo-label",
                       help="teacher model labels an import (self-training); uncertain parts left out")
    s.add_argument("--import", dest="import_dir", required=True, help="folder from import-unlabeled / import-prostho")
    s.add_argument("--checkpoint", required=True, help="teacher model, e.g. models/teeth3ds_v1.pt")
    s.add_argument("--out", required=True)
    s.add_argument("--conf-min", type=float, default=0.9)
    s.add_argument("--tooth-conf-min", type=float, default=0.8)
    s.add_argument("--min-teeth", type=int, default=8)
    s.add_argument("--max-ignored", type=float, default=0.15)
    s.add_argument("--tta", type=int, default=2)
    s.add_argument("--no-mirror", action="store_true", help="no mirrored views in test-time augmentation")
    s.add_argument("--holdout-every", type=int, default=10)
    s.add_argument("--jaw-ratio-min", type=float, default=2.0,
                   help="how clearly the crown widths must tell an unknown jaw (cost ratio)")
    s.add_argument("--jaw-calibration", nargs="*",
                   help="pseudo_report.json of sources with known jaws: take the smallest ratio at which "
                        "the widths agreed with them (99%% of >= 30 scans); else max(--jaw-ratio-min, 4)")
    s.add_argument("--workers", type=int, default=1)
    s.add_argument("--device", default="auto")
    s.add_argument("--limit", type=int)
    s.set_defaults(func=_cmd_pseudo_label)

    s = sub.add_parser("eval-holdout",
                       help="a model on held-out scans without labels: flags, teeth, confidence (+ object checks)")
    s.add_argument("--import", dest="import_dir", required=True)
    s.add_argument("--checkpoint", required=True)
    s.add_argument("--names", required=True, help="holdout.txt from pseudo-label")
    s.add_argument("--out", required=True, help="JSON with the summary and one row per scan")
    s.add_argument("--workers", type=int, default=1)
    s.add_argument("--device", default="auto")
    s.set_defaults(func=_cmd_eval_holdout)

    s = sub.add_parser("anonymize", help="anonymise scanner exports (run inside the clinic)")
    s.add_argument("--src", required=True, nargs="+",
                   help="export folder(s) (Primescan files, case folders and/or zip archives); "
                        "several folders (Google Drive, NAS) are grouped into patients together")
    s.add_argument("--dst", required=True, help="output folder that may be shared")
    s.add_argument("--mapping", required=True,
                   help="ID <-> patient table (shared with dentalct); never share it")
    s.add_argument("--private", help="private scan table (default: scans_private.csv next to --mapping)")
    s.add_argument("--patient-regex",
                   help="regex with a group 'patient' applied to 'folders/file name', e.g. '^(?P<patient>\\d+)_'")
    s.add_argument("--keep-colors", action="store_true", help="keep vertex colours (PLY exports)")
    s.add_argument("--dry-run", action="store_true",
                   help="only show how files would be grouped into patients and visits")
    s.add_argument("--max-minutes", type=float,
                   help="stop cleanly after this many minutes; the same command continues later")
    s.add_argument("--verbose", action="store_true")
    s.set_defaults(func=_cmd_anonymize)

    s = sub.add_parser("preprocess", help="clean, orient and decimate scans -> .npz + index.csv")
    s.add_argument("--data-root", required=True)
    s.add_argument("--out", required=True)
    s.add_argument("--faces", type=int, default=16000)
    s.add_argument("--workers", type=int, default=4)
    s.add_argument("--deciduous", choices=["ignore", "position"], default="ignore")
    s.add_argument("--unlabeled", action="store_true", help="prepare meshes without label JSONs")
    s.add_argument("--include-unreviewed", action="store_true",
                   help="also use labels with meta.status 'auto' (model pre-labels) or 'draft'")
    s.set_defaults(func=_cmd_preprocess)

    s = sub.add_parser("split", help="train/val/test split grouped by patient")
    s.add_argument("--processed", nargs="+", required=True)
    s.add_argument("--out", required=True)
    s.add_argument("--val-frac", type=float, default=0.1)
    s.add_argument("--test-frac", type=float, default=0.15)
    s.add_argument("--seed", type=int, default=42)
    s.add_argument("--teeth3ds-split-dir", help="use the official Teeth3DS test lists")
    s.add_argument("--test-list", help="file with the test scans or patient IDs, one per line "
                                       "(e.g. test_patients.txt from 'select')")
    s.set_defaults(func=_cmd_split)

    s = sub.add_parser("train", help="train a model from a YAML config")
    s.add_argument("--config", required=True)
    s.add_argument("--no-resume", action="store_true")
    s.add_argument("overrides", nargs="*", help="dotted overrides, e.g. train.epochs=50")
    s.set_defaults(func=_cmd_train)

    s = sub.add_parser("export-model", help="checkpoint -> weights-only model file for inference")
    s.add_argument("--checkpoint", required=True)
    s.add_argument("--out", required=True)
    s.add_argument("--licence-note", help="dataset manifest with licences / permissions -> meta.licence_note (NFR-05)")
    s.set_defaults(func=_cmd_export_model)

    def add_infer_args(s):
        s.add_argument("--checkpoint", required=True)
        s.add_argument("--device", default="auto")
        s.add_argument("--lam", type=float, default=1.0, help="graph cut smoothness")
        s.add_argument("--tta", type=int, default=0, help="extra rotated passes to average")
        s.add_argument("--min-confidence", type=float, default=0.80)
        s.add_argument("--no-graphcut", action="store_true")
        s.add_argument("--refine", action="store_true",
                       help="experimental full-resolution boundary refinement (A/B test on real scans)")
        s.add_argument("--refine-lam", type=float, default=0.3)
        s.add_argument("--no-tidy", action="store_true",
                       help="keep second molars split into 7+8 and small 8 patches on the gum as predicted")
        s.add_argument("--no-renumber", action="store_true",
                       help="skip the numbering check (crown widths and spaces along the arch)")
        s.add_argument("--renumber-apply", action="store_true",
                       help="let the numbering check rewrite tooth numbers (default: it only flags)")

    s = sub.add_parser("predict", help="segment scans: labels JSON, coloured PLY, crowns, report")
    s.add_argument("--input", required=True, help="mesh file or folder")
    s.add_argument("--out", required=True)
    s.add_argument("--jaw", choices=["upper", "lower"], help="default: from the file name")
    s.add_argument("--flip-occlusal", action="store_true", help="if crowns end up pointing down")
    s.add_argument("--no-crowns", action="store_true")
    s.add_argument("--no-render", action="store_true")
    s.add_argument("--checkpoint-base",
                   help="model for closed models with a base (e.g. models/main_v1.pt); open scans "
                        "keep --checkpoint")
    add_infer_args(s)
    s.set_defaults(func=_cmd_predict)

    s = sub.add_parser("prelabel", help="batch pre-labels of anonymised scans for the technician "
                                        "(status 'auto') + summary.csv for 'select'")
    s.add_argument("--input", required=True, help="folder with <ID>_upper.ply ... (anon_share)")
    s.add_argument("--out", required=True)
    s.add_argument("--checkpoint-base", help="model for closed models with a base (main_v1.pt)")
    s.add_argument("--limit", type=int, help="at most this many new scans in this run")
    s.add_argument("--only", help="file with scan names to pre-label, one per line")
    s.add_argument("--retry-errors", action="store_true", help="redo scans that failed before")
    s.add_argument("--workers", type=int, default=1,
                   help="parallel processes (CPU cores / 2 is a good start; a GPU is shared)")
    s.add_argument("--no-render", action="store_true")
    s.add_argument("--dentition", choices=["permanent", "mixed", "primary"],
                   help="dentition stage declared for every scan of this run (dental-seg G-55): mixed or primary "
                        "-> not pre-labelled ('refused' row in summary.csv)")
    s.add_argument("--dentition-list", metavar="CSV",
                   help="stage per scan: rows 'name,dentition' (anonymised file name, permanent|mixed|primary); "
                        "a scan the list names takes its stage, the others --dentition")
    add_infer_args(s)
    s.set_defaults(func=_cmd_prelabel)

    s = sub.add_parser("select", help="choose clinic scans to label (train / test / calibration) "
                                      "from the prelabel summary")
    s.add_argument("--summary", required=True, help="summary.csv written by 'prelabel'")
    s.add_argument("--out", required=True)
    s.add_argument("--train", type=int, default=200, help="scans to label for training")
    s.add_argument("--test", type=int, default=36, help="scans in the held-out test (whole patients)")
    s.add_argument("--calib", type=int, default=10, help="training scans labelled by two technicians")
    s.add_argument("--test-hard-frac", type=float, default=0.7)
    s.add_argument("--max-per-patient", type=int, default=2)
    s.add_argument("--previous", help="selection.csv of an earlier round: its choices stay")
    s.add_argument("--include-base-models", action="store_true",
                   help="also select closed models with a base")
    s.add_argument("--dentition-list", metavar="CSV",
                   help="rows 'name,dentition': scans declared mixed or primary are excluded, also when they were "
                        "pre-labelled before the list existed (dental-seg G-55)")
    s.add_argument("--seed", type=int, default=42)
    s.set_defaults(func=_cmd_select)

    s = sub.add_parser("pack", help="batches of pre-labelled scans for the technician (zip + tasks.csv)")
    s.add_argument("--selection", required=True, help="selection.csv from 'select'")
    s.add_argument("--prelabels", required=True, help="output folder of 'prelabel'")
    s.add_argument("--out", required=True)
    s.add_argument("--batch-size", type=int, default=20)
    s.add_argument("--labels-only", action="store_true",
                   help="only the label JSONs (the technician has the anonymised scans already)")
    s.add_argument("--subsets", default="train,test")
    s.set_defaults(func=_cmd_pack)

    s = sub.add_parser("collect", help="technician's labels -> training layout + model-vs-technician report")
    s.add_argument("--returned", required=True, help="folder or zip with the labeler's JSON files")
    s.add_argument("--anon", required=True, help="the anonymised scans (anon_share)")
    s.add_argument("--out", required=True, help="training layout root (e.g. data/raw/clinic_labeled)")
    s.add_argument("--prelabels", help="output folder of 'prelabel' (to measure the model's errors)")
    s.add_argument("--selection", help="selection.csv (test / calibration marks, what is still missing)")
    s.add_argument("--report", help="folder for collect_report.csv / collect_summary.md (default: --out)")
    s.add_argument("--zip", action="store_true",
                   help="also write <out>.zip for the pod (scans + labels + test_patients.txt)")
    s.add_argument("--min-active-seconds-unedited", type=float, default=None,
                   help="a 'labeled' file with no edited vertex counts as a technician's check only after "
                        "this many active seconds (set from the calibration batch; default: never, CONV-11)")
    s.add_argument("--review-per-batch", type=int, default=3,
                   help="unedited training files per delivery sent to the doctor to check the technician (G-23)")
    s.add_argument("--verbose", action="store_true")
    s.set_defaults(func=_cmd_collect)

    s = sub.add_parser("evaluate", help="full-resolution metrics and the MVP gate on a split")
    s.add_argument("--processed", nargs="+", required=True, help="processed dirs (index.csv)")
    s.add_argument("--split", required=True)
    s.add_argument("--subset", default="test")
    s.add_argument("--out", required=True)
    s.add_argument("--limit", type=int)
    add_infer_args(s)
    s.set_defaults(func=_cmd_evaluate)

    s = sub.add_parser("compare-labels", help="agreement between two annotations of one scan")
    s.add_argument("--mesh", required=True)
    s.add_argument("--a", required=True)
    s.add_argument("--b", required=True)
    s.set_defaults(func=_cmd_compare)

    s = sub.add_parser("labels-to-ply", help="coloured PLY for correction in MeshLab")
    s.add_argument("--mesh", required=True)
    s.add_argument("--labels", required=True)
    s.add_argument("--out", required=True)
    s.set_defaults(func=_cmd_labels_to_ply)

    s = sub.add_parser("ply-to-labels", help="corrected PLY colours -> labels JSON")
    s.add_argument("--ply", required=True)
    s.add_argument("--jaw", required=True, choices=["upper", "lower"])
    s.add_argument("--out", required=True)
    s.add_argument("--mesh", help="original mesh, if MeshLab changed the vertex count")
    s.add_argument("--id")
    s.set_defaults(func=_cmd_ply_to_labels)

    s = sub.add_parser("import-face-labels", help="per-face label datasets (e.g. Poseidon3D) -> Teeth3DS layout")
    s.add_argument("--mesh", required=True)
    s.add_argument("--face-labels", required=True)
    s.add_argument("--jaw", required=True, choices=["upper", "lower"])
    s.add_argument("--out", required=True)
    s.add_argument("--name")
    s.add_argument("--label-map", help="YAML: raw label -> FDI code or R1..R8 / L1..L8 / gingiva")
    s.set_defaults(func=_cmd_import_face_labels)

    s = sub.add_parser("render", help="occlusal + side view PNG of a scan (orientation / label QA)")
    s.add_argument("--mesh", required=True)
    s.add_argument("--labels")
    s.add_argument("--jaw", default="lower")
    s.add_argument("--flip-occlusal", action="store_true")
    s.add_argument("--out", required=True)
    s.set_defaults(func=_cmd_render)
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    sys.exit(main())
