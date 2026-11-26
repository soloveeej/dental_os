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
import re
import sys
from pathlib import Path


def _log(*a):
    print(*a, flush=True)


def _study(study_id, path, *others):
    """Study ID from --study-id or from an anonymised file name; anything else stops the command.  Every file of
    the command must belong to that study (C4, S-2, S-3): a file named for another study, or next to the
    anonymiser's sidecar of another study, stops it - another ID would drop that study's age, or pair one study's
    label map with another's volume and records.  ``others`` (a label map) must be named for the study unless
    --study-id names it.  A clinic volume (an anonymiser name or sidecar) never runs as a phantom or an
    open-dataset case."""
    from . import volmeta
    from .ids import StudyIdError, parse_study_id, study_id_from_path

    try:
        sid = parse_study_id(study_id) if study_id else study_id_from_path(path)
    except StudyIdError as exc:
        raise SystemExit(f"error: {exc}") from None
    for k, p in enumerate(p for p in (path, *others) if p is not None):
        p = Path(p)
        what = "the input" if k == 0 else "the label map"
        try:
            named = study_id_from_path(p)
        except StudyIdError:
            named = None
        try:
            # a converter's JSON beside a phantom or an open-dataset volume is no sidecar; beside a clinic one it stops
            meta = volmeta.read_sidecar(p, foreign_ok=sid.kind in ("phantom", "public"))
        except volmeta.SidecarError as exc:
            # an earlier format or a foreign file in the sidecar's place: never read as "no sidecar" (its age)
            raise SystemExit(f"error: next to {what}: {exc}") from None
        if sid.kind in ("phantom", "public") and (meta is not None or (named is not None and named.kind == "clinic")):
            raise SystemExit(f"error: {sid.study_id} names a clinic volume (an anonymiser ID or the anonymiser's "
                             "sidecar): it runs under its own study ID")
        if named is None and k > 0 and not study_id:
            raise SystemExit(f"error: {what} is not named for study {sid.study_id} (<ID>_labels.nii.gz): a map of "
                             "another study would take this study's age and records")
        if named is not None and named.study_id != sid.study_id:
            raise SystemExit(f"error: {what} is named for study {named.study_id}, not {sid.study_id}: one command "
                             "runs one study")
        if meta is not None and meta.get("study_id") != sid.study_id:
            raise SystemExit(f"error: the anonymiser's sidecar next to {what} names another study than "
                             f"{sid.study_id}: its age would be dropped")
    return sid


# ----------------------------------------------------------------------------------------------

def cmd_anonymize(a):
    from .anonymize import AnonymizeError, anonymize_cbct, cases_table, list_series
    from .params import ConfigError

    try:
        if a.list:
            list_series(a.src, log=_log, cases_csv=cases_table(a.mapping, a.private))
            return 0
        rows = anonymize_cbct(a.src, a.dst, a.mapping, pairs_csv=a.pairs, private_csv=a.private,
                              dry_run=a.dry_run, log=_log, config=a.config)
    except (AnonymizeError, ConfigError) as exc:      # a configuration's error names its files, never a patient's
        _log(f"error: {exc}")
        return 2
    except Exception as exc:  # noqa: BLE001 - its text may hold a path with a card number: the type only
        _log(f"error: anonymisation stopped: {type(exc).__name__} (no details shown: they may name files)")
        return 2
    ok = [r for r in rows if r.get("file")]
    _log(f"done: {len(ok)} volume(s) in {a.dst}; ID table: {a.mapping} (keep it in the clinic)")
    return 0 if ok else 1


def cmd_migrate(a):
    """Sidecars and manifests of earlier versions -> the current format (R-ANON-07: days from the anchor)."""
    from .migrate import MigrateError, migrate
    from .params import ConfigError

    try:
        s = migrate(a.mapping, a.folders, private_csv=a.private, dry_run=a.dry_run, log=_log, config=a.config)
    except (MigrateError, ConfigError) as exc:
        _log(f"error: {exc}")
        return 2
    except Exception as exc:  # noqa: BLE001 - its text may hold a path with a card number: the type only
        _log(f"error: the migration stopped: {type(exc).__name__} (no details shown: they may name files)")
        return 2
    for line in s["notes"]:
        _log(f"note: {line}")
    for line in s["problems"]:
        _log(f"problem: {line}")
    what = "would rewrite" if a.dry_run else "rewrote"
    _log(f"{what} {s['sidecars']} sidecar(s) ({s['reread']} patient block(s) read again from the export) and "
         f"{s['manifests']} manifest(s) ({s['manifest_rows']} row(s)); anchors set: {s['anchors_set']}"
         + ("; the ID table gets the column anchor_date" if s["column_added"] else "")
         + (f"; {s['unverified']} study(ies) " + ("would be " if a.dry_run else "") + "unverified - "
            + ("they would block" if a.dry_run else "blocked") + " until anonymised again or the doctor gives the age"
            if s["unverified"] else "")
         + (f"; predict's numbers {'would be ' if a.dry_run else ''}withdrawn in {s['withdrawn']} predict folder(s)"
            if s["withdrawn"] else "")
         + (f"; {len(s['problems'])} problem(s)" if s["problems"] else ""))
    return 1 if s["problems"] else 0


def cmd_age_units(a):
    """Counts per device of the studies whose PatientAge is a number without a unit, against their dates - the
    record a device profile's rule "a number without a unit is years" needs (08.11.2026) - adults, the children of
    18-100 months (patients) and the other children apart, the studies with a birthday between the study and the
    export (11.11.2026), the studies whose PatientAge has its unit on a line of their own (12.11.2026: they can stop
    the rule, never help it pass), and the verdict of the user's decisions of 09.11.2026, 11.11.2026 and 12.11.2026:
    whether the profile may record the check as passed.  ``--write``: the record of each device with numbers without
    a unit, written by the program for the profile to name with its sha256.  Counts only: no path, name, ID or
    date."""
    import hashlib

    from .age_units import band_label, check_export, patient_count, record, record_name, verdict
    from .io import write_json
    from .params import ConfigError, load_params

    if not Path(a.src).exists():
        _log("error: the export given is not there")
        return 2
    P = load_params(a.config)
    try:
        counts, unread = check_export(a.src, P)
    except ConfigError:
        raise
    except Exception as exc:  # noqa: BLE001 - its text may hold a path with a card number: the type only
        _log(f"error: age-units stopped: {type(exc).__name__} (no details shown: they may name files)")
        return 2
    if unread:
        _log(f"note: {unread} zip(s) did not read - their studies are not counted")
    if not counts:
        _log("no study with a PatientAge that reads as a number (with or without a unit)")
        return 0

    def group(g, patients=False):
        who = f"{patient_count(g)} patient(s), " if patients else ""
        return (f"{who}{g['with_dates']} stud(ies) (equal to the whole years {g['years']}, to the whole months "
                f"{g['months']}, neither {g['neither']})")

    band = band_label(P)
    _log("note: the export's date is taken as today: run it on an export made today (the studies with a birthday "
         "between the study and the export show whether the device writes the age at the study or at the export)")
    for dev, c in sorted(counts.items()):
        u = c["unit"]
        _log(f"{dev}: {c['unitless']} stud(ies) with a number without a unit, {c['with_dates']} of them with dates "
             f"that give an age - adults {group(c['adults'])}; children of {band} {group(c['band'], True)}; "
             f"other children {group(c['other_children'])}; with a birthday between the study and the export "
             f"{group(c['birthday_since'])}")
        _log(f"{dev}: {u['count']} stud(ies) with a unit (015Y, 180M) of its manufacturer and model, any software "
             f"version - never toward a minimum: {u['with_dates']} of them with dates that give an age, "
             f"{u['dates_differ']} of these with another age at the export than at the study (only they show the "
             f"date) - equal to the age at the study {u['at_study']}, at the export {u['at_export']}, neither "
             f"{u['neither']}")
        if u["at_export"] + u["neither"]:
            _log(f"note: {dev}: its PatientAge with a unit is not always the whole age at the study ({u['at_export']} "
                 f"at the export date, {u['neither']} at neither) - where the header has no birth date, a patient "
                 "under the adult age at the study may read as an adult (17 at the study, exported two years later: "
                 "019Y); "
                 "if export_check.py shows the device counting it at the export date (or rounding it up), "
                 "patient_age.without_birth_date: unreadable in its device profile makes such an age read as none")
        if c["deidentified"]:
            _log(f"note: {dev}: {c['deidentified']} stud(ies) of exports de-identified elsewhere (Patient Identity "
                 "Removed or a De-identification Method) - not counted: their IDs and dates may be altered")
        if c["band"]["no_patient_id"]:
            _log(f"note: {dev}: {c['band']['no_patient_id']} stud(ies) of children of {band} with neither a patient "
                 "ID nor a name and birth date - not counted as children")
        if not c["unitless"]:
            _log(f"verdict: {dev}: no number without a unit counted - nothing for the rule \"a number without a unit "
                 "is years\" to read (no record written)")
            continue
        passed, why = verdict(c, P)
        _log(f"verdict: {dev}: " + ("the check may be recorded as passed (unitless_check.result: passed)" if passed
                                    else "not passed - " + "; ".join(why)))
        if a.write:
            out = Path(a.write) / record_name(c["device"])
            write_json(out, record(c, P))
            _log(f"record: {dev}: {out.name}, sha256 {hashlib.sha256(out.read_bytes()).hexdigest()} - put it in the "
                 "device profiles' folder and name it in the profile (patient_age.unitless_check: record, sha256); "
                 "the rule applies only while it passes under the configuration in force")
    return 0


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

    import SimpleITK as sitk

    from . import provenance as PV
    from .ids import study_id_from_path
    from .io import read_image, write_json
    from .qa import orientation as OQ

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    stem = f"phantom-{a.name}"
    ph = make_phantom(PhantomConfig(spacing=a.spacing, seed=a.seed))
    # the label map named for the same study as the volume (phantom:<name>_cbct), as predict names its map
    vol, lab = out / f"{stem}_cbct.nii.gz", out / f"{stem}_cbct_labels.nii.gz"
    write_image(ph.raw(), vol)
    write_image(ph.labels, lab)
    # the phantom is laid out by construction: this record (bound to its voxels) is what lets its left-right be
    # trusted - never the phantom: ID alone (R-QA-04)
    write_json(OQ.phantom_record_path(vol), OQ.phantom_record(study_id_from_path(vol).study_id,
                                                              PV.image_digest(read_image(vol)),
                                                              PV.image_digest(sitk.ReadImage(str(lab)))))
    (out / f"{stem}_truth.json").write_text(json.dumps(ph.truth, indent=1, default=float))
    if a.dicom:
        write_dicom_series(ph.raw(), out / "dicom" / stem)
    if a.scan:
        T = random_rigid(np.random.default_rng(a.seed + 1))
        write_ios_crowns(ios_crowns(ph, transform=T), out / "scan", stem)
        (out / "scan" / "true_transform_cbct_to_scan.json").write_text(json.dumps(T.tolist()))
    _log(f"phantom written to {out}; analyse it with: dentalct analyze --image {vol} --labels {lab} --out <folder>")
    return 0


def cmd_phantom_dataset(a):
    from .synthetic import write_toothfairy2_like

    version = 3 if a.like == "toothfairy3" else 2  # numeric: the ToothFairy dataset's version (a name)
    p = write_toothfairy2_like(a.out, n=a.n, spacing=a.spacing, version=version)
    _log(f"synthetic ToothFairy{version}-like dataset: {p}")
    return 0


def cmd_import(a):
    import shutil

    from .datasets import (LicenceError, build_dataset, file_sha256, make_splits, read_clinic_labels,
                           read_nnunet_dataset)
    from .testlist import TestListError, read_test_list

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
    # the test list is read before the conversion (hours on a real set), with the pod script's own reader: a list with
    # no ID in it (empty, blank, a byte-order mark alone) is refused, never taken for "no list" (review of stage 5 of
    # the audit, recheck R2)
    test = None
    if a.test_list:
        try:
            test = read_test_list(a.test_list)
        except (OSError, TestListError) as exc:
            raise SystemExit(f"error: --test-list: {exc}") from None
        if not test:
            raise SystemExit("error: --test-list: the file holds no case ID (empty, blank or a byte-order mark "
                             "alone) - a test list names at least one case; without one, leave --test-list out")
    try:
        res = build_dataset(cases, a.raw, a.purpose, dataset_id=a.dataset_id, schema_name=a.schema,
                            workers=a.workers, ignore_value=a.ignore_value, fix_flips=a.fix_flips,
                            **({"target_spacing": a.spacing} if a.spacing is not None else {}))
    except LicenceError as exc:            # a product dataset its sources or their records do not allow
        raise SystemExit(f"error: {exc}") from None
    try:
        sp = make_splits(res["folder"], n_val=a.n_val, val_full_fov=a.n_val_full, test_ids=test,
                         test_list_sha256=file_sha256(a.test_list) if a.test_list else None, log=_log)
    except ValueError as exc:              # a sealed test list the dataset does not hold whole
        raise SystemExit(f"error: {exc}") from None
    # the list this split applied, byte for byte, next to splits.json: the pod archives this copy (review of stage 5)
    applied = Path(res["folder"]) / "test_list.txt"
    if a.test_list:
        shutil.copyfile(a.test_list, applied)
    else:
        applied.unlink(missing_ok=True)
    _log(f"splits: train {len(sp['train'])}, val {len(sp['val'])}, test {len(sp['test'])}"
         + (f" (test list sha256 {sp['test_list_sha256']})" if sp["test_list_sha256"] else " (no test list)")
         + (f"; copies of test cases left out of training: {len(sp['excluded_duplicates_of_test'])}"
            if sp["excluded_duplicates_of_test"] else ""))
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
    _log(f"model exported: {p} ({p.stat().st_size / 1e6:.0f} MB)")  # numeric: bytes -> MB
    return 0


def _load_model(a):
    from .nnunet.model import load_model
    from .params import load_params

    P = load_params(getattr(a, "config", None))
    step = a.step if a.step is not None else float(P["prediction_tiles"]["step_fraction"])
    return load_model(a.model, device=a.device, folds=a.folds, use_mirroring=a.tta,
                      tile_step_size=step, allow_pickle=a.allow_pickle, threads=a.threads)


def _gated_meshes(labels, out_dir, stem, dentition, orientation, config=None) -> dict | None:
    """STL per structure (a tooth's mesh names it) - only when neither rule 3.6 nor the orientation stops the
    numbering, and without the teeth of a quadrant whose numbers are not assessed (an adult with a sign).
    ``labels``: the label map or its path; ``config``: the configuration folder (the surfaces' smoothing and size)."""
    import numpy as np
    import SimpleITK as sitk

    from . import labels as L
    from .mesh import export_meshes
    from .qa import dentition as DQ
    from .qa import orientation as OQ

    if DQ.blocked(dentition) or OQ.unconfirmed(orientation):
        return None
    img = labels if isinstance(labels, sitk.Image) else sitk.ReadImage(str(labels))
    withheld = set((dentition or {}).get("segments") or {})
    arr = sitk.GetArrayViewFromImage(img)
    values = None
    if withheld:
        def tooth(v):
            return v - L.PULP_OFFSET if L.is_pulp(v) else v

        present = {int(v) for v in np.unique(arr) if v} | {int(v) for v in np.unique(L.to_v1(np.asarray(arr)))
                                                            if L.is_tooth(v)}
        values = [v for v in present if not (L.is_tooth(tooth(v)) and DQ.segment_of(tooth(v)) in withheld)]
        _log(f"[meshes] no meshes of the teeth whose numbers are not assessed ({', '.join(sorted(withheld))})")
    from .params import load_params

    return export_meshes(img, out_dir, stem, values=values, log=_log, P=load_params(config))


def _refuse_dicom(path) -> None:
    """predict reads anonymised volumes: a DICOM export carries the patient's data, and its age and device reach
    the checks only through the anonymiser's sidecar (m5)."""
    from .anonymize import _looks_like_dicom

    p = Path(path)
    # every file of a folder until the first DICOM one (the review of stage 6 of the audit of 17.11.2026, S3: the first
    # 50 decided, and a DICOM export behind them went on)
    files = (x for x in p.rglob("*") if x.is_file()) if p.is_dir() else iter([p])
    if any(x.suffix.lower() == ".dcm" or _looks_like_dicom(x) for x in files):
        raise SystemExit("error: a DICOM export - anonymise it first (dentalct anonymize): the volume then comes "
                         "with its sidecar (age at the study, device) that the checks need")


def cmd_predict(a):
    from .predict import run_segmentation

    from .ids import OUTPUT_SUFFIXES
    from .io import is_volume_file, strip_volume_ext

    _refuse_dicom(a.input)
    inputs = [Path(a.input)]
    if inputs[0].is_dir():                         # a folder of anonymised volumes
        # predict's own outputs (<ID>_image, <ID>_labels) are not studies of their own (m8)
        inputs = sorted(p for p in inputs[0].iterdir() if p.is_file() and is_volume_file(p)
                        and not strip_volume_ext(p.name).endswith(OUTPUT_SUFFIXES))
    if a.study_id and len(inputs) > 1:
        raise SystemExit("error: --study-id names one study; a folder of volumes takes the IDs from the file names")
    studies = [(inp, _study(a.study_id, inp)) for inp in inputs]       # refuse raw names before any work
    from .params import load_params

    load_params(a.config)                       # a configuration that does not load stops before the model
    model = _load_model(a)
    for inp, sid in studies:
        out = Path(a.out) if len(inputs) == 1 else Path(a.out) / sid.file_stem
        r = run_segmentation(inp, model, out, case_id=sid.file_stem, study=sid, roi=not a.no_roi,
                             postprocess=not a.no_postprocess, log=_log, config=a.config)
        if r["blocked"]:
            _log(f"{sid.study_id}: rule 3.6 or an unconfirmed orientation - mask without tooth numbers"
                 + (" and sides" if r.get("unsided") else "") + f", no meshes -> {out}")
            continue
        if a.meshes:
            qa = r["info"].get("qa") or {}
            _gated_meshes(r["labels"], out / "meshes", sid.file_stem, qa.get("dentition"), qa.get("orientation"),
                          a.config)
        _log(f"{sid.study_id}: {len(r['info']['teeth'])} teeth -> {out}")
    return 0


def _seg_path_next_to(paths, sid) -> Path | None:
    """Where ``<ID>_segmentation.json`` written by ``predict`` lies next to the image or the label map, if it belongs
    to this study - predict's folder (review m7)."""
    from .io import read_json

    for path in paths:
        p = Path(path).with_name(f"{sid.file_stem}_segmentation.json")
        if p.is_file():
            info = read_json(p)
            if info.get("study_id") in (None, sid.study_id):
                return p
    return None


def _scan_side_doubtful(h: dict) -> bool:
    """A jaw's scan may be mirrored (dental-ct's check, or dental-seg's own flag) or its side is not determined: what
    the report calls doubtful (report.py), so the journal of a confirmed change says the same (recheck N3)."""
    return bool(h.get("possibly_mirrored")) or h.get("state") != "given_fits_better"


# what an analysis records of a confirmed renumbering (its journal holds who confirmed it as well); ``earlier``: the
# renumberings the renumbered map had been through before it, newest first (second recheck of stages 2-3, S-1)
RENUMBERING_KEYS = ("changes", "role", "event_id", "labels_sha256", "labels_scan_numbering_sha256",
                    "intraoral_scans", "jaws_with_doubtful_scan_side", "earlier", "journal", "known_by")


def _public_renumbering(doc: dict) -> dict:
    """A journal's record for the outputs: never who confirmed a change - in the chain of earlier ones neither."""
    out = {k: doc[k] for k in RENUMBERING_KEYS if k in doc}
    if isinstance(out.get("earlier"), list):
        out["earlier"] = [{k: e[k] for k in RENUMBERING_KEYS if k in e and k != "earlier"}
                          for e in out["earlier"] if isinstance(e, dict)]
    return out


def _chain_events(doc: dict | None) -> set:
    """The events of a journal: its own and every earlier one it holds."""
    doc = doc if isinstance(doc, dict) else {}
    earlier = doc.get("earlier") if isinstance(doc.get("earlier"), list) else []
    return {doc.get("event_id"), *(e.get("event_id") for e in earlier if isinstance(e, dict))} - {None}


def _first_pass(line: str) -> str:
    """A console line of the renumbering's first fusion pass, on the map's own numbers and without the analysis (no
    tooth is known to lie below the occlusal plane yet): said as such - the outputs are the final pass's (second
    recheck of stages 2-3, m-2)."""
    return line.replace("[fusion]", "[fusion, first pass on the map's own numbers]", 1)


def _fusion_event(path) -> str | None:
    """The renumbering event a fusion file names in its provenance (None: none, or the file does not read)."""
    from .io import read_json

    try:
        doc = read_json(path)
    except (ValueError, OSError, RecursionError):
        return None
    ren = ((doc.get("provenance") or {}).get("inputs") or {}).get("renumbering") if isinstance(doc, dict) else None
    return ren.get("event_id") if isinstance(ren, dict) else None


def _remove_fusion_of_other_events(out: Path, stem: str, keep: str | None) -> tuple[list[str], set]:
    """The study's fusion files in ``out/fusion`` written with a renumbering other than ``keep`` (the event this
    analysis carries): they go, every one of the study's there - its STL are named by that renumbering's numbers
    (review of stages 2-3, recheck N2).  Returns the names removed and the events they named."""
    from . import doctor_age as DA

    files = [f for f in DA.analysis_files(out, stem) if f.parent.name == "fusion" and f.parent.parent == out]
    events = {_fusion_event(f) for f in files if f.suffix == ".json"} - {None}
    if not events or events == {keep}:
        return [], set()
    for f in files:
        f.unlink()
    return [f.name for f in files], events


def _journal(out: Path, stem: str) -> dict:
    from .io import read_json

    journal = out / f"{stem}_renumbering.json"
    try:
        doc = read_json(journal) if journal.is_file() else {}
    except (ValueError, OSError, RecursionError):
        doc = {}
    return doc if isinstance(doc, dict) else {}


def _analysed_renumbering(out: Path, stem: str, labels_path, digests: set, seg_info: dict | None,
                          seg_dir: Path | None = None) -> dict | None:
    """Whether the map analysed now is a renumbered map, and what tells it (recheck N2; second recheck S-1, m-1, m-4;
    third recheck m-A; fourth recheck m-E): ``{"how": "journal", "doc": ..., "folder": ...}`` - a journal is its own:
    the one in ``out``, beside the map analysed (a renumbered map of another folder) or in predict's folder (a copy of
    the map made there), when the map is that folder's renumbered map or its digest is the journal's - or the map is an
    intermediate one of that journal's chain (a copy taken between two renumberings: its digest is an earlier entry's),
    and then ``doc`` is the chain up to it and ``later`` the event whose journal holds it; ``{"how": "name"}`` - it is
    such a folder's renumbered map, its journal gone; ``{"how": "predict_record"}`` - predict's record names its digest
    (a copy elsewhere, its journal nowhere here); None - it is not.  The two without a journal carry predict's event
    when its record names this map's digest."""
    analysed = Path(labels_path).resolve()
    is_file = False
    folders = (out.resolve(), analysed.parent) + ((Path(seg_dir).resolve(),) if seg_dir is not None else ())
    for folder in dict.fromkeys(folders):
        ren_map = folder / f"{stem}_labels_scan_numbering.nii.gz"
        here = ren_map.is_file() and ren_map.resolve() == analysed
        is_file = is_file or here
        doc = _journal(folder, stem)
        if doc.get("event_id") and (here or doc.get("labels_scan_numbering_sha256") in digests):
            return {"how": "journal", "doc": doc, "folder": folder}
    for folder in dict.fromkeys(folders):             # an intermediate map of a chain (fourth recheck, m-E)
        doc = _journal(folder, stem)
        earlier = [e for e in doc.get("earlier") or [] if isinstance(e, dict)] if doc.get("event_id") else []
        for i, e in enumerate(earlier):
            if e.get("event_id") and e.get("labels_scan_numbering_sha256") in digests:
                older = earlier[i + 1:]
                return {"how": "journal", "doc": {**{k: v for k, v in e.items() if k != "earlier"},
                                                  **({"earlier": older} if older else {})},
                        "folder": folder, "later": doc["event_id"]}
    mark = seg_info or {}
    by_mark = mark.get("superseded_by_sha256") in digests and mark.get("superseded_by_event")
    if is_file or by_mark:
        return {"how": "name" if is_file else "predict_record",
                "event_id": mark["superseded_by_event"] if by_mark else None}
    return None


def _other_renumbering_here(out: Path, stem: str, labels_path, found: dict | None) -> str | None:
    """When the map analysed now is a renumbered map, ``out`` must not hold another renumbering of the study - its
    journal or its renumbered map, of another event: that one would be replaced or left beside an analysis of other
    numbers without a word (third recheck of stages 2-3, m-B).  Returns its event (or "unknown"), None when there is
    none.  A map that is no renumbering removes such files instead (recheck N2)."""
    if not found:
        return None
    doc = _journal(out, stem)
    ren_map = out / f"{stem}_labels_scan_numbering.nii.gz"
    own = found["doc"].get("event_id") if found["how"] == "journal" else None
    if doc.get("event_id") and doc["event_id"] != own:
        return doc["event_id"]
    if ren_map.is_file() and ren_map.resolve() != Path(labels_path).resolve() and not (
            own and doc.get("event_id") == own):
        return doc.get("event_id") or "unknown"
    return None


def _earlier_renumbering(out: Path, stem: str, labels_path, digests: set, analysed_sha: str, seg_path,
                         seg_info: dict | None, blocked: bool) -> tuple[dict | None, list[str]]:
    """A renumbering from the scan an earlier run confirmed (review of stages 2-3, recheck N2; second recheck S-1, m-1,
    m-4).  The map analysed now is that renumbered map - its file in ``out``, its digest in the journal or in predict's
    record: the journal stays, and its record (never who confirmed it) is returned for the analysis' provenance; with
    its journal gone, what tells that the map is renumbered is recorded instead (``journal: not_found``) - never "not
    renumbered".  A blocked analysis records none of it (its outputs carry no number), and says so.  Any other map:
    whatever was made from a renumbering in ``out`` goes - the renumbered map (never the map analysed now), its
    journal, the study's fusion files that name a renumbering, the study's meshes in ``out/meshes`` (they may carry its
    numbers) - and predict's record no longer says that this map supersedes it.  Returns ``(record or None, lines for
    the console)``."""
    from .predict import remove_meshes, unmark_superseded

    found = _analysed_renumbering(out, stem, labels_path, digests, seg_info,
                                  Path(seg_path).parent if seg_path is not None else None)
    if found and found["how"] == "journal":
        doc = found["doc"]
        record = _public_renumbering(doc)
        if doc.get("labels_scan_numbering_sha256") not in digests:
            record["labels_changed_since"] = True     # edited after the renumbering: the journal is its history
        head = f"[analyze] this label map is the scan's renumbering confirmed earlier (event {doc['event_id']})"
        if blocked:
            return record, [head + ": the analysis is blocked (rule 3.6 or the orientation) and records no "
                            "renumbering - the study's numbered outputs in this folder go, its journal among them"]
        lines = [head + (f": a map between two renumberings - the journal of the later one (event {found['later']}) "
                         "holds it, and the analysis records the renumbering" if found.get("later") else
                         ": its journal stays and the analysis records the renumbering")
                 + (" and the earlier ones it holds" if doc.get("earlier") else "")
                 + (" - the map was changed since" if record.get("labels_changed_since") else "")]
        gone, _ = _remove_fusion_of_other_events(out, stem, doc["event_id"])
        if gone:
            lines.append(f"[analyze] {len(gone)} fusion files of another renumbering removed")
        return record, lines
    lines: list[str] = []
    record = None
    if found:
        record = {"journal": "not_found", "known_by": found["how"], "labels_scan_numbering_sha256": analysed_sha}
        if found["event_id"]:
            record["event_id"] = found["event_id"]
        lines.append("[analyze] this label map is the scan's renumbering of an earlier run ("
                     + ("its name in this folder" if found["how"] == "name" else "predict's record names it")
                     + "), but its journal (<ID>_renumbering.json) is not here - removed with a blocked analysis, "
                     + "or the map was moved: "
                     + ("the analysis is blocked and records no renumbering" if blocked else
                        "the analysis records that it is renumbered, without its changes and without who confirmed "
                        "them"))
        if found["how"] == "name":
            return record, lines
    doc = _journal(out, stem)
    analysed = Path(labels_path).resolve()
    ren_map, journal = out / f"{stem}_labels_scan_numbering.nii.gz", out / f"{stem}_renumbering.json"
    removed_map = None
    removed = False
    for f in (ren_map, journal):
        if f.is_file() and f.resolve() != analysed:
            f.unlink()
            removed = True
            removed_map = f if f == ren_map else removed_map
            lines.append(f"[analyze] {f.name.replace(stem, '<ID>')} of an earlier run removed: this analysis keeps "
                         "the numbers of the map it analyses")
    gone, events = _remove_fusion_of_other_events(out, stem, (record or {}).get("event_id"))
    if gone:
        removed = True
        lines.append(f"[analyze] {len(gone)} fusion files made with that renumbering removed")
    if removed and remove_meshes(out, stem):
        lines.append("[analyze] the study's meshes in meshes/ may carry the numbers of that renumbering: removed - "
                     "write them again with `dentalct meshes`")
    if removed and unmark_superseded(seg_path, (events | _chain_events(doc)) - {(record or {}).get("event_id")},
                                     removed_map):
        lines.append("[analyze] predict's record no longer names the removed renumbered map: `dentalct meshes` takes "
                     "predict's map again")
    return record, lines


def _seg_info_next_to(paths, sid) -> dict | None:
    """``<ID>_segmentation.json`` written by ``predict`` next to the image or the label map, if it belongs to
    this study."""
    from .io import read_json

    p = _seg_path_next_to(paths, sid)
    return read_json(p) if p is not None else None


def _check_source(paths, sid, who: str, seg_info=None) -> None:
    """In predict's folder, its copies of the sidecar and of the doctor's age against the volume predict read (the
    user's decision of 11.11.2026): refused when the volume is there and the age differs - it changed after predict
    and did not reach this folder (a copy of it, say), with the advice for what differs (review m1); said when the
    volume is not where the folder notes it, and where predict's folder has no record of its volume (m2)."""
    from . import doctor_age as DA

    if sid.kind != "clinic":
        return
    for path in paths:
        state, why = DA.source_state(path, sid.study_id)
        if state == "differs":
            raise SystemExit(f"error: {why} - nothing written")
        if state == "unchecked":
            _log(f"[{who}] {why}: the copies here (the sidecar, the doctor's age) are used unchecked")
        if state != "none":
            return
    if seg_info is not None:
        _log(f"[{who}] predict's folder holds no record of the volume it read (predict before 0.2.0.dev10, or a copy "
             "without it): the copies here (the sidecar, the doctor's age) are used unchecked")


def _sidecar_next_to(paths, sid) -> dict | None:
    """The anonymiser's sidecar (``<ID>.json``) next to the image or the label map, if it is this study's."""
    from . import volmeta

    for path in paths:
        meta = volmeta.read_sidecar(path, foreign_ok=sid.kind in ("phantom", "public"))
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


def _renumbering_arg(text) -> dict[int, int]:
    """``16:17,26:27`` -> ``{16: 17, 26: 27}`` - the changes of CBCT numbers a doctor confirmed."""
    out: dict[int, int] = {}
    for part in [p for p in re.split(r"[,\s]+", str(text or "").strip()) if p]:
        m = re.fullmatch(r"([1-8][1-8]):([1-8][1-8])", part)
        if not m:
            raise SystemExit(f"error: --confirm-renumbering takes CBCT:scan pairs of FDI numbers (16:17,26:27), not "
                             f"{part!r}")
        old, new = int(m.group(1)), int(m.group(2))
        if old in out and out[old] != new:
            raise SystemExit(f"error: --confirm-renumbering names {old} twice")
        out[old] = new
    if not out:
        raise SystemExit("error: --confirm-renumbering names no change")
    return out


def _analyze(image_path, labels_path, out, sid, scans, renumber, figures, seg_info=None, mode="clinical",
             config=None, native_voxel_mm=None, confirm=None, by=None, role="doctor"):
    """Analyse one study; returns ``(result, fusion, labels)`` - the label map the analysis used (renumbered from
    the scan only by the changes a doctor confirmed - ``confirm`` ``{CBCT: scan}``, ``by`` - and only when nothing
    blocked: R-FUS-01, R-REV-04; dental-ct audit of 17.11.2026, P1-01)."""
    import tempfile
    import uuid

    import SimpleITK as sitk

    from . import doctor_age as DA
    from . import labels as L
    from . import provenance as PV
    from . import volmeta
    from .age_units import effective_sidecar
    from .analysis import analyze_case
    from .analysis.pipeline import is_blocked, planner_export, to_json
    from .fusion import RenumberingError, fuse, problem_text, renumber_from_scan
    from .io import read_image, write_image, write_json
    from .params import load_params
    from .predict import check_config_of
    from .preprocess import prepare_labels, prepare_volume
    from .qa import dentition as DQ
    from .qa import orientation as OQ
    from .report import build_report

    P = load_params(config)
    out = Path(out)
    stem = sid.file_stem
    seg_info = seg_info or _seg_info_next_to([image_path, labels_path], sid)
    check_config_of(seg_info, P, config)          # predict's blocks were decided by its configuration (C6)
    _check_source([image_path, labels_path], sid, "analyze", seg_info)
    # LPS + HU-like grey scale (no-op for volumes written by `predict`)
    prep = prepare_volume(sitk.ReadImage(str(image_path), sitk.sitkFloat32), standardize=True, P=P)
    image = prep.image
    raw_labels = sitk.ReadImage(str(labels_path))
    labels = prepare_labels(raw_labels, image)
    files_sha = {"image_file_sha256": PV.file_digest(image_path), "labels_file_sha256": PV.file_digest(labels_path)}
    model, labels_source = PV.model_info(seg_info)
    seg_inputs = ((seg_info or {}).get("provenance") or {}).get("inputs", {})
    labels_sha = PV.image_digest(labels)
    if labels_source == "model" and seg_inputs.get("labels_sha256") not in (None, labels_sha):
        labels_source = "edited_after_model"     # corrected after the model (e.g. in 3D Slicer); the model stays
    # predict's own, unedited map: its records hold for it (made before the map lost its numbers under a block,
    # under the same configuration - check_config_of); any other map is checked here
    own_map = labels_source == "model" and seg_inputs.get("labels_sha256") == labels_sha
    native = _native_voxel(image_path, seg_info, native_voxel_mm)
    if native is None:
        _log("[analyze] the original voxel of this scan is unknown (no segmentation.json of predict next to it): "
             "every distance is marked limited; pass --native-voxel-mm to fix that")
    # the volume a record (a confirmation, the doctor's age) must hold for: the volume analysed, and the scan predict
    # read when this image is the one predict wrote from it
    image_sha = PV.image_digest(read_image(image_path))
    digests = {image_sha}
    if seg_inputs.get("input_sha256") and seg_inputs.get("image_sha256") == image_sha:
        digests.add(seg_inputs["input_sha256"])
    meta, rule_ended = effective_sidecar(_sidecar_next_to([image_path, labels_path], sid), P, config)
    if rule_ended:
        _log(f"[analyze] the age of this study {rule_ended}: it reads as no age")
    patient = (meta or {}).get("patient") or {}
    age, age_source, age_status = volmeta.patient_age(meta, DA.age_for([image_path, labels_path], digests,
                                                                        sid.study_id, P), clinic=sid.kind == "clinic")
    if age_status == volmeta.NO_SIDECAR:
        _log("[analyze] no anonymiser's sidecar next to this clinic study: nothing shows whether its header had an "
             "age - rule 3.6 blocks the numbering as for a minor (put its sidecar back, or anonymise it again)")
    elif age_source == "doctor":
        _log("[analyze] the age at the study is the doctor's (the header gives none that reads)")
    elif age_status in volmeta.BLOCKING_AGE_STATUSES:
        _log("[analyze] the age of this study " + ("did not read from the header" if age_status == "unreadable" else
                                                   "was not verified after the format update (anonymise it again)")
             + ": rule 3.6 blocks the numbering as for a minor - unless the doctor gives the age "
               "(confirm-age, or confirm-orientation --age)")
    elif not age:
        _log("[analyze] the age at the study is unknown (" + ("no sidecar of the anonymiser" if meta is None else
                                                              "the anonymiser's sidecar has none")
             + "): the dentition check uses the image alone")
    seg_dent = ((seg_info or {}).get("qa") or {}).get("dentition")
    # predict's verdict holds only with the age it was made with: an age that arrived since is checked (S-4)
    same_age = DQ.same_age(seg_dent, age, age_status)
    dent = seg_dent if seg_dent and own_map and same_age else \
        DQ.assess(labels, age, P, age_source=age_source, age_status=age_status)

    conf = OQ.read_confirmation(image_path) or OQ.read_confirmation(labels_path)
    phantom = OQ.read_phantom_record(image_path) or OQ.read_phantom_record(labels_path)
    if phantom is not None and not (PV.image_digest(raw_labels) == phantom.get("labels_sha256") or
                                    (own_map and OQ.phantom_holds(phantom, seg_inputs.get("input_sha256") or ""))):
        phantom = None          # a phantom vouches only for its own label map, or for predict's map of it (S-2)

    def check_orientation(lbls):
        return OQ.assess(lbls, study_kind=sid.kind, device=(meta or {}).get("device"), confirmation_doc=conf,
                         volume_sha256=digests, study_id=sid.study_id, config=config, image=image,
                         phantom_doc=phantom)

    seg_ori = ((seg_info or {}).get("qa") or {}).get("orientation")
    # predict's record stays when it withheld the sides: its mask has no side left to check (run predict again
    # after a confirmation)
    ori = seg_ori if seg_ori and OQ.unconfirmed(seg_ori) and own_map else check_orientation(labels)
    if OQ.unconfirmed(ori):
        _log("[analyze] the orientation is not confirmed (" + ", ".join(ori.get("problems") or []) + "): no tooth "
             "numbers and no sides in the outputs until a doctor confirms it (dentalct confirm-orientation)")
    renumbered = False
    renumbering = None
    fusion = None
    if (DQ.blocked(dent) or OQ.unconfirmed(ori)) and scans:
        _log("[analyze] rule 3.6 or an unconfirmed orientation: no numbering from the scan and no fusion (R-FUS-06)")
        scans = []
    raw_sha = PV.image_digest(raw_labels)
    seg_json = _seg_path_next_to([image_path, labels_path], sid) if seg_info is not None else None
    seg_dir = seg_json.parent if seg_json is not None else None          # predict's folder
    found = _analysed_renumbering(out, stem, labels_path, {labels_sha, raw_sha}, seg_info, seg_dir)
    other = _other_renumbering_here(out, stem, labels_path, found)
    if other and other == (found or {}).get("later"):
        raise SystemExit(f"error: this folder holds a later renumbering of this map (event {other}, "
                         "<ID>_renumbering.json): an analysis of this map here would lie beside it with other numbers "
                         "- analyse the later renumbered map, or this one into a folder of its own (fourth recheck of "
                         "stages 2-3, m-E)")
    if other:
        raise SystemExit(f"error: this folder holds another renumbering of the study (event {other}, "
                         "<ID>_renumbering.json): it would be replaced or left beside an analysis of other numbers - "
                         "analyse this renumbered map into its own folder or into one without a renumbering")
    if scans and confirm and found and found["how"] != "journal":
        raise SystemExit("error: this map is the scan's renumbering of an earlier run, but its journal is not here "
                         "(removed with a blocked analysis, or the map was moved): a further confirmed renumbering "
                         "would leave the earlier one unrecorded - confirm every change on predict's map (R-REV-04)")
    # after the refusals of a renumbered map (m-A, m-B, m-E): they leave no folder behind; a confirmed renumbering
    # refused after its first pass (one that would merge two teeth, say) leaves this folder, empty (fifth recheck)
    out.mkdir(parents=True, exist_ok=True)
    if scans and confirm:
        # the changes a doctor confirmed (R-FUS-01, R-REV-04): a first pass gets the scan's proposal now, into a
        # folder that does not stay, its lines held back; only confirmed changes the scan still proposes are applied,
        # none that merges two teeth or moves a CBCT number that holds two teeth (audit P1-01), and the renumbered map
        # is checked again before anything with its numbers is written (C7)
        held: list[str] = []
        with tempfile.TemporaryDirectory(prefix="dentalct_renumber_") as tmp:
            fusion0 = fuse(labels, scans, Path(tmp), stem, analysis=None, per_tooth=False, log=held.append,
                           params=P, dentition=dent, orientation=ori)
        try:
            new_labels, changes = renumber_from_scan(labels, fusion0, confirm)
        except RenumberingError as exc:
            for line in held:
                _log(_first_pass(line))
            raise SystemExit(f"error: the confirmed renumbering is not applied - {exc}; the CBCT numbers stay "
                             "(R-FUS-01)") from None
        dent2 = DQ.assess(new_labels, age, P, age_source=age_source, age_status=age_status)
        ori2 = check_orientation(new_labels)
        if DQ.blocked(dent2) or OQ.unconfirmed(ori2):
            _log("[fusion] with the numbering from the scan, rule 3.6 or the orientation check blocks the "
                 "study: no renumbered label map, no fusion; the analysis is blocked")
            scans = []
            dent, ori = dent2, ori2           # the block of the scan's numbering; the analysed map stays (m-4)
        else:
            for line in held:
                _log(_first_pass(line))
            # the map renumbered now may be a renumbered map itself: its journal's renumberings stay in the new journal
            # as the earlier ones, with who confirmed them - none is replaced without a trace (second recheck of
            # stages 2-3, S-1); without that journal, what tells that it is renumbered is recorded instead
            if found:                              # a journal's own map: a map without it was refused above
                prior = found["doc"]
                chain = [{k: prior[k] for k in (*RENUMBERING_KEYS, "confirmed_by", "software") if k in prior
                          and k != "earlier"}, *[e for e in prior.get("earlier") or [] if isinstance(e, dict)]]
            else:
                chain = []
            # who confirmed it: in the journal only, never on the console (third recheck of stages 2-3, m-D)
            _log("[fusion] CBCT teeth renumbered from the scan, as the doctor confirmed (who: in "
                 "<ID>_renumbering.json): " + ", ".join(f"{o} -> {n}" for o, n in changes)
                 + (" - on a map renumbered before (event " + str(chain[0].get("event_id") or "unknown") + "): the "
                    "journal keeps that renumbering as an earlier one" if chain else ""))
            # a jaw whose scan may be mirrored, or whose side the check cannot tell: the change is the doctor's, and
            # the record says it was made there (review of stages 2-3 of the audit, S3)
            # dental-ct's mirror check, or dental-seg's own flag on that jaw's scan (recheck N3): as the report says
            doubtful = sorted({L.jaw_of(int(o)) for o, _ in changes} & {
                j for j in ("upper", "lower")
                if _scan_side_doubtful((fusion0.get(j) or {}).get("handedness") or {})
                and "transform_scan_to_cbct" in (fusion0.get(j) or {})})
            if doubtful:
                _log("[fusion] the confirmed change is in a jaw whose scan may be mirrored or whose side is not "
                     f"determined ({', '.join(doubtful)}): recorded with the change")
            renumbering = {"changes": changes, "role": role, "event_id": uuid.uuid4().hex,
                           "labels_sha256": PV.image_digest(labels),
                           "labels_scan_numbering_sha256": PV.image_digest(new_labels),
                           "intraoral_scans": [e["files_sha256"] for e in fusion0.get("scan_inputs") or []],
                           "jaws_with_doubtful_scan_side": doubtful}
            # the journal first, then the map (review of stages 2-3, minor 5): no applied change goes unrecorded. Who
            # confirmed it is in the journal only - the outputs name the role and the event (minor 4)
            write_json(out / f"{stem}_renumbering.json",
                       {"schema_version": "ct_renumbering.v1", "study_id": sid.study_id, **renumbering,
                        **({"earlier": chain} if chain else {}),
                        "confirmed_by": by, "software": {"name": "dental-ct", "version": PV.software_version()}})
            if chain:
                renumbering["earlier"] = _public_renumbering({"earlier": chain})["earlier"]
            write_image(new_labels, out / f"{stem}_labels_scan_numbering.nii.gz")
            renumbered = True
            labels, dent, ori = new_labels, dent2, ori2
    carried = None
    if renumbered:
        from .predict import remove_meshes

        gone, _ = _remove_fusion_of_other_events(out, stem, renumbering["event_id"])
        if gone:
            _log(f"[analyze] {len(gone)} fusion files of an earlier renumbering removed")
        # the study's meshes carry the numbers before this renumbering - predict's, or an earlier renumbered map's
        # written as the console advised: they go from meshes/ in this folder, the analysed map's and predict's (third
        # recheck S-A); written anywhere else they stay, and the console says so (fourth recheck m-F); `dentalct
        # meshes` on the renumbered map writes them again
        removed = sum(remove_meshes(d, stem) for d in dict.fromkeys(
            d.resolve() for d in (out, Path(labels_path).parent, *((seg_dir,) if seg_dir else ()))))
        _log("[analyze] the study's meshes have the numbers before this renumbering: "
             + ("removed from meshes/ in this folder, in the analysed map's and in predict's; " if removed else "")
             + "meshes written anywhere else keep those numbers - write them again from the renumbered map with "
               "`dentalct meshes`")
    else:
        # a renumbering of an earlier run in this folder: the map analysed now is it - its journal stays and the
        # analysis records it; or it is not - whatever was made from it goes, never the label map analysed now
        # (review of stages 2-3, minor 5; recheck N2)
        carried, lines = _earlier_renumbering(out, stem, labels_path, {labels_sha, raw_sha}, labels_sha,
                                              _seg_path_next_to([image_path, labels_path], sid), seg_info,
                                              DQ.blocked(dent) or OQ.unconfirmed(ori))
        for line in lines:
            _log(line)
        if own_map and not carried:
            mark = _seg_info_next_to([image_path, labels_path], sid) or {}
            sup = mark.get("superseded_by")
            if sup:
                # predict's map, superseded by a renumbering made elsewhere (recheck N8); a mark an earlier version
                # wrote names no event and no folder (second recheck, m-3)
                _log(f"[analyze] predict's record says this map was superseded by the scan's renumbering "
                     f"({sup.replace(stem, '<ID>')}): this analysis has the numbers before it - analyse the renumbered "
                     "map, or confirm the renumbering again"
                     + ("" if mark.get("superseded_by_event") else
                        " (the record is of an earlier version and does not say in which folder that map is)"))
    # predict's own files keep no number the analysis takes away (S-1): a block decided only now (the scan's
    # numbering, an age predict did not have) withdraws them; a renumbering supersedes predict's map
    late = not (DQ.blocked(seg_dent) or OQ.unconfirmed(seg_ori)) and (DQ.blocked(dent) or OQ.unconfirmed(ori))
    seg_path = _seg_path_next_to([image_path, labels_path], sid) if seg_info is not None else None
    if late and seg_path is not None and (own_map or labels_source == "edited_after_model"):
        from .predict import withdraw_numbers

        # in predict's folder, where its record lies - not where --labels lies (review m7): predict's own map there
        # loses its numbers; a map edited after predict keeps them (the doctor's work), predict's own files there
        # lose theirs (the user's decision of 11.11.2026: no number anywhere that is not the doctor's)
        target = seg_path.with_name(f"{stem}_labels.nii.gz")
        own_there = target.is_file() and \
            PV.image_digest(sitk.ReadImage(str(target))) == seg_inputs.get("labels_sha256")
        if withdraw_numbers(target, dent, ori, log=_log, keep_map=not own_there) and own_there and \
                target.resolve() == Path(labels_path).resolve():
            # the blocked analysis is made of the map as it now is on disk: its provenance names that file (m-4)
            labels = prepare_labels(sitk.ReadImage(str(labels_path)), image)
            files_sha["labels_file_sha256"] = PV.file_digest(labels_path)
    elif own_map and renumbered:
        from .predict import mark_superseded

        # predict's meshes went with the renumbering above (review of stages 2-3, minor 6)
        mark_superseded(labels_path, f"{stem}_labels_scan_numbering.nii.gz", renumbering["event_id"],
                        renumbering["labels_scan_numbering_sha256"])
    elif renumbered and seg_path is not None and \
            (seg_info or {}).get("superseded_by_event") in _chain_events({"earlier": renumbering.get("earlier")}):
        from .predict import mark_superseded

        # a renumbered map renumbered again: predict's record names the latest renumbering, which holds the earlier
        # ones (second recheck of stages 2-3, S-1)
        mark_superseded(seg_path.with_name(f"{stem}_labels.nii.gz"), f"{stem}_labels_scan_numbering.nii.gz",
                        renumbering["event_id"], renumbering["labels_scan_numbering_sha256"])
    result = analyze_case(image, labels, sid, log=_log, params=P, mode=mode, config_dir=config,
                          native_voxel_mm=native, patient=patient, dentition=dent, orientation=ori)
    prov = result["provenance"]
    prov["labels_source"] = labels_source
    prov["model"] = model if labels_source in ("model", "edited_after_model") else None
    prov["inputs"].update(files_sha)
    prov["inputs"]["labels_renumbered_from_scan"] = renumbered or carried is not None
    if renumbering:
        prov["inputs"]["renumbering"] = renumbering
    elif carried and not is_blocked(result):
        # the renumbering the analysed map carries, from its journal (recheck N2); a blocked analysis keeps no number
        prov["inputs"]["renumbering"] = {**carried, "confirmed_in": "earlier_run"}
    if is_blocked(result):
        # an earlier numbered analysis of the study in this folder leaves no number behind (rule 3.6): its renumbered
        # map, fusion files and meshes go before the blocked one is written - never the label map analysed now
        # (recheck N9)
        from .predict import remove_meshes

        for f in DA.analysis_files(out, stem):
            if f.resolve() != Path(labels_path).resolve():
                f.unlink()
        remove_meshes(out, stem)
    if seg_inputs.get("input_sha256"):
        prov["inputs"]["scan_sha256"] = seg_inputs["input_sha256"]      # the volume predict read
    # research mode: no planner file for a clinic study (A35, R-FUS-08)
    planner_ok = not (mode == "research" and sid.kind == "clinic")
    planner = planner_export(result)              # refuses without provenance (R-GEN-06)
    if scans:
        fusion = fuse(labels, scans, out / "fusion", stem, analysis=result, log=_log, params=P,
                      export_planner=planner_ok)
        prop = fusion.get("numbering_proposal") or {}
        if prop.get("changes"):
            pairs = ", ".join(f"{o} -> {n}" for o, n in prop["changes"])
            _log(f"[fusion] the scan numbers CBCT teeth otherwise ({pairs}); the CBCT numbers stay (R-FUS-01) - "
                 + ("the scan's change cannot be applied: " + "; ".join(problem_text(q) for q in prop["problems"])
                    if prop["problems"] else
                    "a doctor who checked the scan applies it: --confirm-renumbering "
                    + ",".join(f"{o}:{n}" for o, n in prop["changes"]) + " --by <ID>"))
    write_json(out / f"{stem}_analysis.json", to_json(result))
    if planner_ok:
        write_json(out / f"{stem}_planner.json", to_json(planner))
    else:
        _log("[analyze] research mode on a clinic study: no planner files (A35)")
    rep = build_report(result, out / f"{stem}_report.html", fusion=fusion, seg_info=seg_info,
                       figures=figures, config_dir=config)
    _log(f"report: {rep}")
    return result, fusion, labels


def cmd_analyze(a):
    sid = _study(a.study_id, a.image, a.labels)
    confirm, by = _confirmed_renumbering(a)
    _analyze(a.image, a.labels, a.out, sid, a.scan, a.renumber_from_scan, not a.no_figures, mode=a.mode,
             config=a.config, native_voxel_mm=a.native_voxel_mm, confirm=confirm, by=by, role=a.role)
    return 0


def _confirmed_renumbering(a):
    """``(changes, doctor)`` from ``--confirm-renumbering`` and ``--by``; refused without a scan or a doctor."""
    if a.confirm_renumbering is None:
        if a.by:
            raise SystemExit("error: --by names the doctor who confirms a renumbering (--confirm-renumbering)")
        return None, None
    if not a.scan:
        raise SystemExit("error: --confirm-renumbering needs the scan whose numbers it confirms (--scan)")
    if not (a.by or "").strip():
        raise SystemExit("error: --confirm-renumbering needs --by: the doctor who checked the scan's numbers")
    return _renumbering_arg(a.confirm_renumbering), a.by.strip()


def cmd_run(a):
    from .analysis.pipeline import is_blocked
    from .params import load_params
    from .predict import run_segmentation

    _refuse_dicom(a.input)
    sid = _study(a.study_id, a.input)
    confirm, by = _confirmed_renumbering(a)
    load_params(a.config)                       # a configuration that does not load stops before the model
    model = _load_model(a)
    out = Path(a.out)
    r = run_segmentation(a.input, model, out, case_id=sid.file_stem, study=sid, roi=not a.no_roi, log=_log,
                         config=a.config)
    result, _, labels = _analyze(r["image"], r["labels"], out, sid, a.scan, a.renumber_from_scan,
                                 not a.no_figures, seg_info=r["info"], mode=a.mode, config=a.config,
                                 native_voxel_mm=a.native_voxel_mm, confirm=confirm, by=by, role=a.role)
    if a.meshes and is_blocked(result):
        _log("[run] rule 3.6 or an unconfirmed orientation: no meshes (a mesh per tooth names it)")
    elif a.meshes:
        # the meshes follow the analysis: its checks, and its numbering (renumbered from the scan, if it was)
        qa = result.get("qa") or {}
        _gated_meshes(labels, out / "meshes", sid.file_stem, qa.get("dentition"), qa.get("orientation"), a.config)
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
    _refuse_outputs(a.image)
    if not a.by.strip():
        raise SystemExit("error: --by names the doctor who confirms (their ID in the clinic)")
    digest = PV.image_digest(read_image(a.image))
    age, old = _doctor_age_check(a, sid, digest) if a.age is not None else (None, None)
    event = uuid.uuid4().hex
    doc = OQ.confirmation(sid.study_id, digest, user=a.by.strip(), role=a.role, event_id=event,
                          contradictions=a.acknowledge or ())
    path = OQ.confirmation_path(a.image)
    write_json(path, doc)
    acked = doc["acknowledges"]["contradictions"]
    _log(f"{sid.study_id}: orientation confirmed by the {a.role} {a.by.strip()} (event {doc['event']['id']}"
         + (f"; contradictions of the labels accepted: {', '.join(acked)}" if acked else "") + f") -> {path.name}; "
         "run predict / run again for this volume")
    if age is not None:
        return 0 if _write_doctor_age(a, sid, digest, event, age, old) else 1
    if old is not None:                            # the same age again: it reaches predict's folders again (S1)
        return 0 if _reach_outputs(a, sid, digest, old) else 1
    return 0


def cmd_confirm_age(a):
    """The doctor's age at a study whose header gives none that reads (the user's decision of 08.11.2026), without a
    new orientation confirmation: the record binds to the volume's voxels and names the doctor's ID, role and a new
    event, like ``confirm-orientation --age``."""
    import uuid

    from . import provenance as PV
    from .io import read_image

    sid = _study(a.study_id, a.image)
    _refuse_outputs(a.image)
    if not a.by.strip():
        raise SystemExit("error: --by names the doctor who gives the age (their ID in the clinic)")
    digest = PV.image_digest(read_image(a.image))
    age, old = _doctor_age_check(a, sid, digest)
    if age is not None:
        return 0 if _write_doctor_age(a, sid, digest, uuid.uuid4().hex, age, old) else 1
    return 0 if _reach_outputs(a, sid, digest, old) else 1      # the same age again: it reaches the folders again


def _doctor_age_check(a, sid, digest) -> tuple[str | None, dict | None]:
    """``--age`` checked before anything is written (08.11.2026): it reads (a number with its unit, under the
    plausible maximum); the anonymiser's sidecar of a clinic study is there and gives no age (the doctor's age never
    overrides a header's); an age recorded already changes only with ``--replace-age`` (the new age then reaches
    predict's folders of the volume).  Returns ``(age, the record it replaces)``; ``(None, the record)`` when the same
    age is recorded for these voxels already (kept: the caller lets it reach predict's folders again)."""
    from . import doctor_age as DA
    from . import volmeta
    from .age_units import effective_sidecar
    from .params import load_params

    try:
        age = DA.parse(a.age, load_params(a.config))
    except DA.DoctorAgeError as exc:
        raise SystemExit(f"error: {exc}") from None
    meta = volmeta.read_sidecar(a.image, foreign_ok=sid.kind in ("phantom", "public"))
    # an age read by a device rule that no longer holds reads as none: the doctor's age may lift it (review S5)
    meta, rule_ended = effective_sidecar(meta, load_params(a.config), a.config)
    if rule_ended:
        _log(f"{sid.study_id}: the age of this study {rule_ended}: it reads as no age, and the doctor's age is taken "
             "for it")
    if meta is None and sid.kind == "clinic":
        raise SystemExit("error: no anonymiser's sidecar next to this volume: the doctor's age is for a study the "
                         "anonymiser read and found no age that reads in - nothing written (put its sidecar back next "
                         "to it, or anonymise it again)")
    if ((meta or {}).get("patient") or {}).get("age"):
        raise SystemExit("error: the anonymiser's sidecar gives this study's age (it read from the header): the "
                         "doctor's age is only for a study without one - nothing written")
    old = DA.read_record(a.image)
    if old is not None and old.get("age") == age and DA.holds_for(old, digest, sid.study_id):
        _log(f"{sid.study_id}: the age at the study {age} is recorded for this volume already - kept")
        return None, old
    if old is not None and not getattr(a, "replace_age", False):
        shown = old.get("age") if volmeta.AGE.match(str(old.get("age") or "")) else "an age that does not read"
        raise SystemExit(f"error: the age at this study is recorded already ({shown}): --replace-age changes it "
                         "(the new age then reaches predict's folders of this volume) - nothing written")
    return age, old


def _write_doctor_age(a, sid, digest, event, age, old) -> bool:
    """The record next to the volume, then into predict's folders of this volume (the user's decision of
    09.11.2026): the new age reaches them as an age that arrives late reaches analyze.  Returns whether all of it
    went through."""
    from . import doctor_age as DA
    from .io import write_json

    apath = DA.record_path(a.image)
    doc = DA.record(sid.study_id, digest, age, user=a.by.strip(), role=a.role, event_id=event)
    write_json(apath, doc)
    _log(f"{sid.study_id}: the age at the study {age}, given by the {a.role} {a.by.strip()} -> {apath.name}"
         + (" (the earlier record replaced)" if old is not None else ""))
    return _reach_outputs(a, sid, digest, doc)


def _refuse_outputs(path) -> None:
    """The doctor's records go next to the anonymised volume predict reads - next to predict's outputs nothing reads
    them, and the age would reach no folder (recheck N6)."""
    from .ids import OUTPUT_SUFFIXES
    from .io import strip_volume_ext

    if strip_volume_ext(Path(path).name).endswith(OUTPUT_SUFFIXES):
        raise SystemExit("error: this is an output of predict (an image or a label map it wrote): give it for the "
                         "anonymised volume <ID>.nii.gz that predict read - nothing written")


def _shown(path: str) -> str:
    """A noted folder as the console shows it: no control character can start a line of its own (recheck m8)."""
    return "".join(ch if ch.isprintable() else "?" for ch in str(path))


def _reach_outputs(a, sid, digest, doc) -> bool:
    """The doctor's age (a new record, or the one kept) into predict's folders of this volume, and what the console
    says about them: the folders updated and withdrawn, those not found, failed, edited, without predict's label map,
    made under another configuration or of other voxels, and - whenever an age is written or kept - what lies
    elsewhere (recheck S1, S3, m9, N1, N4, N9).  Returns whether every folder found went through."""
    from . import doctor_age as DA
    from .params import load_params

    P = load_params(a.config)
    who = "confirm-orientation" if a.func is cmd_confirm_orientation else "confirm-age"
    sid_ = sid.study_id
    try:
        res = DA.update_outputs(a.image, doc, digest, sid.study_id, sid.file_stem, P, config=a.config, log=_log,
                                who=who)
    except Exception as exc:  # noqa: BLE001 - its text may hold a path with a card number: the type only (N1)
        _log(f"{sid_}: predict's folders of this volume could not be reached ({type(exc).__name__}; no details shown: "
             "they may name folders) - give the age again, or run predict / run again there")
        return False
    if res["updated"]:
        _log(f"{sid_}: the age reached {len(res['updated'])} predict folder(s) of this volume"
             + (f"; numbers withdrawn by rule 3.6 in {len(res['withdrawn'])}, the study's numbered analysis files "
                "there removed - analyze again" if res["withdrawn"] else ""))
    for path in res["edited"]:
        _log(f"{sid_}: the label map in {_shown(path)} was edited after predict: kept with its numbers (the doctor's "
             "work) - rule 3.6 blocks it with this age, nothing numbered comes from it"
             + ("; predict's own files there lose theirs and the study's numbered analysis files there are removed - "
                "analyze it again" if path in res["removed"] else ""))
    for path in res["no_map"]:
        _log(f"{sid_}: in {_shown(path)} predict's label map is not there under its name: the age is recorded there "
             "for its image (an analysis there sees it); where it blocks, predict's own record, colour table and "
             "meshes there lose their numbers - analyze again there, or run predict / run again")
    if res["stricter"]:
        _log(f"{sid_}: {len(res['stricter'])} predict folder(s) were made under an age block this age may lift - run "
             "predict / run again there for their numbers")
    for path in res["config"]:
        _log(f"{sid_}: {_shown(path)} was made under another configuration than this command's: judged under both "
             "where its own still loads (a block of either holds) - give the age with predict's --config to judge it "
             "as analyze does")
    for path in res["missing"]:
        _log(f"{sid_}: predict's folder not found (moved or deleted): {_shown(path)} - if it was moved, run predict "
             "and analyze (or run) again there: they do not see this age")
    for path in res["failed"]:
        _log(f"{sid_}: predict's folder could not be updated: {_shown(path)} - give the age again (the command "
             "goes on where it stopped) or run predict / run again there")
    if res["other"]:
        _log(f"{sid_}: {len(res['other'])} noted folder(s) hold the outputs of other voxels now - not changed: run "
             "predict again for this volume")
    if res["list"] != "ok":
        why = {"absent": "no list of predict's folders lies next to the volume",
               "unreadable": "the list of predict's folders next to the volume does not read",
               "foreign": "the list of predict's folders next to the volume is not this study's"}[res["list"]]
        _log(f"{sid_}: {why} - if predict ran on it before (an earlier version, or one that could not write the "
             "list), its folders are not updated: run predict again there")
    _log(f"{sid_}: what lies elsewhere is not updated - copies of predict's folders: run predict and analyze (or run) "
         "again there, they do not see this age; analyses and meshes written into other folders: analyze / meshes "
         "again")
    return not res["failed"]


def cmd_deface(a):
    """R-ANON-02: deface an anonymised volume by predict's own segmentation of it - the first of the three conditions
    under which a clinic volume may go to the chat (defacing, its validation V-07, the patient's consent: OQ10 a; to
    RunPod never, Q5 a); the volume, its label map on the same grid and the sealed sidecar go to ``--out`` (the folder
    of defaced volumes)."""
    import SimpleITK as sitk

    from . import provenance as PV
    from . import volmeta
    from .deface import DefaceError, check_segmentation_of, deface, defaced_sidecar, labels_on_grid, seal
    from .io import read_image, read_json, write_image, write_json

    sid = _study(a.study_id, a.image, a.labels)
    out = Path(a.out)
    for private in ("ids.csv", "cbct_private.csv", "cbct_cases_private.csv"):
        if (out / private).exists():
            raise SystemExit(f"error: {private} is in the folder of defaced volumes: it never holds the clinic's "
                             "tables")
    if out.resolve() in {Path(a.image).resolve().parent, Path(a.labels).resolve().parent}:
        # the defaced files take the names of the anonymised ones: the defaced volumes have a folder of their own (m-5)
        raise SystemExit("error: --out is the folder of the volume or of its label map: the defaced volumes go to a "
                         "folder of their own")
    image = read_image(a.image)
    raw_labels = sitk.ReadImage(str(a.labels))
    seg_path = Path(a.labels).with_name(f"{sid.file_stem}_segmentation.json")
    seg_info = read_json(seg_path) if seg_path.is_file() else None
    meta = volmeta.read_sidecar(a.image, foreign_ok=sid.kind in ("phantom", "public"))
    try:
        check_segmentation_of(image, raw_labels, seg_info, sid.study_id)
        labels = labels_on_grid(raw_labels, image)
        img, rep = deface(image, labels)
        doc = defaced_sidecar(meta, sid.study_id, img, labels, rep, PV.image_digest(image))
    except DefaceError as exc:
        _log(f"error: {exc}")
        return 2
    vol, lab = out / f"{sid.file_stem}.nii.gz", out / f"{sid.file_stem}_labels.nii.gz"
    write_image(img, vol)
    write_image(labels, lab)
    write_json(out / f"{sid.file_stem}.json", seal(doc, vol, lab))
    kept = 100 * rep["kept_fraction"]  # numeric: a percent (unit)
    _log(f"{sid.study_id}: defaced ({rep['changed_voxels']} voxels outside the segmented structures cleared, "
         f"{kept:.1f} % kept) -> {out}. The method awaits validation V-07: until then no "
         "clinic volume leaves (dentalct phi-audit says why)")
    return 0


def cmd_phi_audit(a):
    """R-ANON-02-04: may this folder leave the clinic?  Exit 0 only when nothing stops it - and while the defacing
    is not validated (V-07), something always does."""
    from .deface import transfer_refusals

    problems = transfer_refusals(a.folder)
    for line in problems:
        _log(f"refused: {line}")
    _log("the folder may leave the clinic" if not problems else f"{len(problems)} reason(s): the folder stays")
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
    """STL per structure from a label map - gated like predict's: the dentition (rule 3.6) and the orientation
    (R-QA-04) of this very map, under the configuration in force (C5, m12)."""
    import numpy as np
    import SimpleITK as sitk

    from . import doctor_age as DA
    from . import labels as L
    from . import provenance as PV
    from . import volmeta
    from .age_units import effective_sidecar
    from .params import load_params
    from .predict import check_config_of
    from .qa import dentition as DQ
    from .qa import orientation as OQ

    sid = _study(a.case_id, a.image or a.labels, a.labels if a.image else None)
    P = load_params(a.config)
    labels = sitk.ReadImage(a.labels)
    present = {int(v) for v in np.unique(sitk.GetArrayViewFromImage(labels))}
    if present & set(L.UNNUMBERED_TEETH):
        # a canal without a side is no sign of a block any more (a numbered map whose midline was not found keeps it,
        # P3-02), and no canal gets a surface (R-SEG-13): the checks below decide for this map
        _log("error: a mask without tooth numbers (rule 3.6 or an unconfirmed orientation): no meshes")
        return 2
    paths = [p for p in (a.labels, a.image) if p]
    seg_info = _seg_info_next_to(paths, sid)
    check_config_of(seg_info, P, a.config)
    _check_source(paths, sid, "meshes", seg_info)
    seg_inputs = ((seg_info or {}).get("provenance") or {}).get("inputs", {})
    lab_sha = PV.image_digest(labels)
    meta, rule_ended = effective_sidecar(_sidecar_next_to(paths, sid), P, a.config)
    if rule_ended:
        _log(f"[meshes] the age of this study {rule_ended}: it reads as no age")
    # the volumes a record (a confirmation, the doctor's age) may hold for: predict's input and image, and --image
    digests = {seg_inputs.get(k) for k in ("input_sha256", "image_sha256")} - {None}
    image = None
    if a.image:
        from .io import read_image

        image = read_image(a.image)
        digests.add(PV.image_digest(image))
    age, age_source, age_status = volmeta.patient_age(meta, DA.age_for(paths, digests, sid.study_id, P),
                                                      clinic=sid.kind == "clinic")
    own_map = bool(seg_info) and seg_inputs.get("labels_sha256") == lab_sha
    if own_map and seg_info.get("superseded_by"):
        _log(f"error: the scan's numbering replaced this map's numbers: take {seg_info['superseded_by']}"
             + ("" if seg_info.get("superseded_by_event") else
                " (predict's record is of an earlier version and names no folder: if that map is gone, confirm the "
                "renumbering again or run predict again)"))
        return 2
    qa = (seg_info or {}).get("qa") or {}
    same_age = DQ.same_age(qa.get("dentition"), age, age_status)
    if own_map and same_age:
        dent, ori = qa.get("dentition"), qa.get("orientation")     # predict's own map: its checks hold for it
    else:
        # another map (corrected in 3D Slicer, a phantom's own labels), or an age predict did not have: both
        # checks on it
        if image is not None:
            from .preprocess import prepare_labels

            labels = prepare_labels(labels, image)
        conf = next((c for c in (OQ.read_confirmation(p) for p in paths) if c), None)
        phantom = next((c for c in (OQ.read_phantom_record(p) for p in paths) if c), None)
        if phantom is not None and not (lab_sha == phantom.get("labels_sha256") or
                                        (own_map and OQ.phantom_holds(phantom, seg_inputs.get("input_sha256") or ""))):
            phantom = None      # a phantom vouches only for its own label map, or for predict's map of it (S-2)
        dent = DQ.assess(labels, age, P, age_source=age_source, age_status=age_status)
        ori = OQ.assess(labels, study_kind=sid.kind, device=(meta or {}).get("device"), confirmation_doc=conf,
                        volume_sha256=digests, study_id=sid.study_id, config=a.config, image=image,
                        phantom_doc=phantom)
    if DQ.blocked(dent):
        _log("error: rule 3.6 - a primary, mixed or undetermined dentition: no meshes (a mesh per tooth names it)")
        return 2
    if OQ.unconfirmed(ori):
        _log("error: the orientation of this label map is not confirmed (dentalct confirm-orientation on its "
             "volume, then predict): no meshes")
        return 2
    files = _gated_meshes(labels, a.out, sid.file_stem, dent, ori, a.config) or {}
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
    s.add_argument("--config", default=None, help="the configuration folder (the age rules' limits, the device "
                                                 "profiles); default: the package's")
    s.set_defaults(func=cmd_anonymize)

    s = sub.add_parser("migrate", help="rewrite the anonymiser's sidecars (ct_volume.v1, v2, v3 without the version "
                                       "mark) and manifests of earlier versions: days from the patient's anchor date "
                                       "(R-ANON-07), the age status by the rules of 08.11.2026; predict's numbers "
                                       "withdrawn where the age blocks (11.11.2026) - in the clinic")
    s.add_argument("folders", nargs="+", help="the anonymiser's output folders (and predict's or deface's folders "
                                              "holding copies of its sidecars)")
    s.add_argument("--mapping", required=True, help="the clinic's ID table (ids.csv; stays in the clinic)")
    s.add_argument("--private", help="cbct_private.csv (default: next to --mapping)")
    s.add_argument("--dry-run", action="store_true", help="only say what would be rewritten")
    s.add_argument("--config", default=None, help="the configuration folder (the age rules' limits); default: the "
                                                 "package's")
    s.set_defaults(func=cmd_migrate)

    s = sub.add_parser("age-units", help="per device, how many studies write PatientAge as a number without a unit "
                                         "and whether those numbers are whole years or months by their dates, and "
                                         "whether a PatientAge with its unit is the age at the study or at the export "
                                         "- the record a device profile's rule needs (in the clinic; counts only)")
    s.add_argument("src", help="an export folder (DICOM; zips in it are read too)")
    s.add_argument("--config", default=None, help="the configuration folder (the adult age, the plausible maximum, "
                                                  "the minimums of the check)")
    s.add_argument("--write", default=None, metavar="FOLDER",
                   help="write the record of the check of each device with numbers without a unit into FOLDER "
                        "(counts only: for its profile to name with its sha256)")
    s.set_defaults(func=cmd_age_units)

    s = sub.add_parser("fetch-ditto", help="download ToothFairy3/2 from ditto.ing.unimore.it with your "
                                           "account (DITTO_USER / DITTO_PASSWORD or a prompt); the "
                                           "portal e-mails the download link: then run again with --url")
    s.add_argument("--page", default="https://ditto.ing.unimore.it/toothfairy3/")
    s.add_argument("--out", required=True, help="folder for the archive")
    s.add_argument("--name", help="archive file name (default: as the portal names it)")
    s.add_argument("--url", help="the download link from the portal's e-mail, or the archive's address")
    s.add_argument("--connections", type=int, default=4)  # numeric: parallel downloads
    s.add_argument("--debug-dir", help="save the pages seen (secrets masked) when no archive is found")
    s.set_defaults(func=cmd_fetch_ditto)

    s = sub.add_parser("phantom", help="synthetic CBCT + labels (+ DICOM, + scan crowns) for dry runs")
    s.add_argument("out")
    s.add_argument("--name", default="demo", help="files are named phantom-<name>_cbct... (study phantom:<name>_cbct)")
    s.add_argument("--spacing", type=float, default=0.4)  # numeric: a synthetic phantom's voxel
    s.add_argument("--seed", type=int, default=0)
    s.add_argument("--dicom", action="store_true")
    s.add_argument("--scan", action="store_true")
    s.set_defaults(func=cmd_phantom)

    s = sub.add_parser("phantom-dataset", help="ToothFairy-like dataset of phantoms (pipeline dry runs)")
    s.add_argument("out")
    s.add_argument("--n", type=int, default=4)  # numeric: how many phantoms
    s.add_argument("--spacing", type=float, default=1.0)  # numeric: a synthetic phantom's voxel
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
    s.add_argument("--workers", type=int, default=4)  # numeric: processes
    s.add_argument("--spacing", type=float, default=None,
                   help="grid of the training set, mm (default: training_grid of configs/thresholds.yaml)")
    s.add_argument("--ignore-value", type=int, help="label value meaning 'not annotated'")
    s.add_argument("--fix-flips", action="store_true", help="flip volumes whose anatomy contradicts the header")
    s.add_argument("--n-val", type=int, default=None, help="validation cases (default: training_split)")
    s.add_argument("--n-val-full", type=int, default=None,
                   help="validation cases with full field of view (default: training_split)")
    s.add_argument("--test-list", help="file with the case IDs held out for testing (S-INT): they leave imagesTr "
                                       "for imagesTs, and every one of them must be in the dataset")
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
        s.add_argument("--step", type=float, default=None,
                       help="sliding-window step, a fraction of the patch (default: prediction_tiles)")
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
    s.add_argument("--config", help="folder with thresholds.yaml and the device profiles (default: the package's); "
                                    "analyze must use the same one")
    model_args(s)
    s.set_defaults(func=cmd_predict)

    def analysis_args(s):
        s.add_argument("--scan", nargs="+", help="aligner-seg prediction folder(s) of the same patient")
        s.add_argument("--renumber-from-scan", action="store_true",
                       help="kept for older commands: the scan's proposal for the CBCT numbers is always reported; "
                            "they change only by --confirm-renumbering (R-FUS-01)")
        s.add_argument("--confirm-renumbering", metavar="CBCT:SCAN[,...]",
                       help="the changes of CBCT tooth numbers a doctor checked on the scan (16:17,26:27): applied "
                            "when the scan still proposes them and none merges two teeth; with --by")
        s.add_argument("--by", help="the doctor who confirms --confirm-renumbering (their ID in the clinic)")
        s.add_argument("--role", default="doctor", choices=["doctor"])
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
    s.add_argument("--acknowledge", nargs="+", choices=["si", "ap", "lr"], default=[],
                   help="axes on which the labels contradict the header and the doctor, having looked again, "
                        "accepts the header (predict names them)")
    s.add_argument("--age", default=None,
                   help="the patient's age at the study, with its unit (15Y, 150M), when the header gives none that "
                        "reads (age status unknown, unreadable or unverified); never over a header's age")
    s.add_argument("--replace-age", action="store_true",
                   help="change an age recorded already (it then reaches predict's folders of this volume)")
    s.add_argument("--config", default=None, help="the configuration folder (the plausible maximum of an age, and "
                   "the dentition check of predict's folders the age reaches: give predict's)")
    s.add_argument("--study-id", default=None)
    s.set_defaults(func=cmd_confirm_orientation)

    s = sub.add_parser("confirm-age", help="a doctor gives the patient's age at the study when its header gives none "
                       "that reads (age status unknown, unreadable or unverified), without confirming the orientation "
                       "again")
    s.add_argument("image", help="the anonymised volume (<ID>_cbct.nii.gz, its sidecar next to it)")
    s.add_argument("--by", required=True, help="the doctor's ID in the clinic")
    s.add_argument("--role", default="doctor", choices=["doctor"])
    s.add_argument("--age", required=True, help="the age at the study with its unit: 15Y (years) or 150M (months)")
    s.add_argument("--replace-age", action="store_true",
                   help="change an age recorded already (it then reaches predict's folders of this volume)")
    s.add_argument("--config", default=None, help="the configuration folder (the plausible maximum of an age, and "
                   "the dentition check of predict's folders the age reaches: give predict's)")
    s.add_argument("--study-id", default=None)
    s.set_defaults(func=cmd_confirm_age)

    s = sub.add_parser("deface", help="deface an anonymised volume by its segmentation (R-ANON-02): a clinic volume "
                       "goes to the chat only defaced, validated (V-07) and with the patient's consent; to RunPod never "
                       "(Q5 a)")
    s.add_argument("image", help="the anonymised volume (<ID>_cbct.nii.gz, its sidecar next to it)")
    s.add_argument("--labels", required=True, help="its segmentation (predict's <ID>_labels.nii.gz)")
    s.add_argument("--out", required=True, help="the folder of defaced volumes")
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

    s = sub.add_parser("meshes", help="STL per structure from a label map (not under rule 3.6 or an unconfirmed "
                       "orientation); canals get no surface - no file, and none inside a bone's (R-SEG-13)")
    s.add_argument("--labels", required=True, help="predict's <ID>_labels.nii.gz (its segmentation.json next to "
                                                   "it), or a corrected map")
    s.add_argument("--image", help="the volume of the map (predict's <ID>_image.nii.gz, a phantom's _cbct): its "
                                   "grey values judge up-down of a one-jaw map, and its records are read")
    s.add_argument("--out", required=True)
    s.add_argument("--case-id", "--study-id", dest="case_id")
    s.add_argument("--config", help="folder with thresholds.yaml and the device profiles (default: the package's)")
    s.set_defaults(func=cmd_meshes)

    s = sub.add_parser("colors", help="3D Slicer colour table for FDI-coded label maps")
    s.add_argument("out")
    s.add_argument("--schema", default="v2-tf3", choices=["v1", "v2-tf3"])
    s.set_defaults(func=cmd_colors)
    return p


def main(argv=None) -> int:
    from .fusion import ScanInputError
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
    except ScanInputError as exc:
        _log(f"error: {exc}")
        _log("hint: the fusion takes dental-seg scans that are not deferred and are in millimetres (dental-ct audit "
             "17.11.2026, P1-02)")
        return 2


if __name__ == "__main__":
    sys.exit(main())
