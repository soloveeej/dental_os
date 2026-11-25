"""Command line: `tmjmri <command>`. Output to the terminal never contains patient identifiers."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

from . import __version__
from .ingest.convert import scrub_nifti_header as _scrub_nifti
from .ingest.convert import scrub_sidecar as _scrub_sidecar  # one sidecar allowlist (ingest/convert.py)


def _write_json(doc, out: Path) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _refuse_cloud(writer: str, *paths) -> bool:
    """Decision 2026-11-03, item 10: only the exporter writes into the cloud folder."""
    from .datasets.cloud import CloudFolderError, refuse_cloud_target

    try:
        for path in paths:
            refuse_cloud_target(path, writer)
    except CloudFolderError as exc:
        print(f"not written: {exc}", file=sys.stderr)
        return True
    return False


def cmd_inventory(args) -> int:
    from .ingest.inventory import build_inventory, write_private_map
    from .schemas import validate

    if _refuse_cloud("tmjmri inventory", args.out, args.private_map):
        return 5
    doc, private = build_inventory(args.root, salt=args.salt)
    validate("series_inventory", doc)
    _write_json(doc, Path(args.out))
    if args.private_map:
        write_private_map(private, args.private_map)
    f = doc["files"]
    print(f"files scanned {f['scanned']}, DICOM {f['dicom']}, skipped {f['skipped']}, errors {f['errors']}")
    for st in doc["studies"]:
        sides = ",".join(j["side"] for j in st["joints"]) or "-"
        print(f"{st['study_ref']}: {len(st['series'])} series, joints {sides}, quality {st['quality']['status']}"
              + (", SIDE CONFLICT (report blocked)" if st["laterality"]["blocks_report"] else "")
              + (f", {len(st['needs_confirmation'])} item(s) to confirm" if st["needs_confirmation"] else ""))
    return 2 if any(st["laterality"]["blocks_report"] for st in doc["studies"]) else 0


def cmd_phi_audit(args) -> int:
    from .deid.audit import audit_folder

    if _refuse_cloud("tmjmri phi-audit", args.out):
        return 5
    allow = {a for a in (args.allow or "").split(",") if a}
    rep = audit_folder(args.root, allow=allow, ocr=args.ocr)
    _write_json(rep, Path(args.out))
    print(f"files {rep['files_audited']}, leaks {rep['leaks']}, checks {rep['checks']}"
          + (f", OCR suspected {rep['ocr']['suspected']}/{rep['ocr']['series_checked']}" if args.ocr else ""))
    for f in rep["findings"]:
        if f["severity"] != "info":
            print(f"  {f['severity']:5s} {f['code']} x{f['count']}")
    return 1 if rep["leaks"] else 0


def cmd_rules_check(args) -> int:
    from .rules import load_rules

    rules = load_rules(args.rules)
    print(f"rules {rules.version} ({rules.approval.get('status')}): {len(rules.tables)} tables, "
          f"{sum(len(t.rules) for t in rules.tables.values())} rules, all reachable, every input combination covered")
    pending = rules.pending_params()
    print("pending [PARAM]: " + (", ".join(pending) if pending else "none"))
    prov_params = rules.provisional_params()
    print("provisional values: " + (", ".join(prov_params) if prov_params else "none"))
    provisional = [r.id for t in rules.tables.values() for r in t.rules if r.status == "provisional"]
    print("provisional rules: " + (", ".join(provisional) if provisional else "none"))
    disabled = [name for name in rules.features if not rules.feature_enabled(name)]
    print("disabled rules: " + (", ".join(disabled) if disabled else "none"))
    print(f"sha256: {rules.sha256}")
    return 0


def cmd_validate(args) -> int:
    from .schemas import validation_errors

    doc = json.loads(Path(args.file).read_text(encoding="utf-8"))
    errs = validation_errors(args.kind, doc)
    if errs:
        print("\n".join(errs[:50]))
        return 1
    print("valid")
    return 0


def cmd_examples(args) -> int:
    from .examples import write_examples

    if _refuse_cloud("tmjmri examples", args.out):
        return 5
    for p in write_examples(args.out):
        print(p)
    return 0


def _no_constant(name: str):
    raise ValueError(f"the file holds {name}, which is not a number of JSON")


def _load_json(path) -> object:
    """A JSON document, or ValueError with a message: not a file, not UTF-8, not JSON, or NaN /
    Infinity, which Python's reader would take (independent review of 2026-11-18, C-18, C-20: an
    unknown value must read as unknown, and a bad file gets a message, not a traceback). The
    message never quotes the file's content."""
    try:
        text = Path(path).read_text(encoding="utf-8")
    except UnicodeDecodeError:
        raise ValueError("the file is not UTF-8 text") from None
    except OSError as exc:
        raise ValueError(f"the file cannot be read ({type(exc).__name__})") from None
    try:
        return json.loads(text, parse_constant=_no_constant)
    except json.JSONDecodeError as exc:
        raise ValueError(f"the file is not JSON (line {exc.lineno}, column {exc.colno})") from None


def _read_findings(path) -> tuple[dict | None, int]:
    """The findings if they match the schema and their review does not contradict itself."""
    from .report import review_errors
    from .schemas import validation_errors

    try:
        doc = _load_json(path)
    except ValueError as exc:
        print(f"not read: {exc}", file=sys.stderr)
        return None, 1
    errs = validation_errors("findings", doc, values=False)    # the place and the rule, never the value
    if not errs:
        errs = review_errors(doc)
    if errs:
        print("\n".join(errs[:50]), file=sys.stderr)
        return None, 1
    return doc, 0


def _images(args, doc) -> dict:
    """The key images the findings name, from --images or the images folder next to them."""
    from .report import IMAGES_DIR, load_images

    folder = Path(args.images) if getattr(args, "images", None) else Path(args.findings).parent / IMAGES_DIR
    return load_images(doc, folder)


def _review_evidence(args, doc) -> str | None:
    """Why the review the findings hold cannot be shown (review of 2026-11-18, C-02, C-03): no
    audit log ends with them, or they hold decisions no log recorded; None when it can."""
    from .report.review import AUDIT_LOG, ReviewRefused, check_review_evidence

    audit = doc["review"].get("audit")
    named = audit.get("log") if isinstance(audit, dict) else None
    log = Path(args.log) if getattr(args, "log", None) else Path(args.findings).parent / (named or AUDIT_LOG)
    try:
        check_review_evidence(doc, log)
    except ReviewRefused as exc:
        return str(exc)
    return None


def cmd_report(args) -> int:
    """Stage R (ADR-0020): report.uk.html, report.en.html and the findings with report_text."""
    from .report import GlossaryGap, ReportRefused, write_report

    if _refuse_cloud("tmjmri report", args.out):
        return 5
    doc, code = _read_findings(args.findings)
    if doc is None:
        return code
    why = _review_evidence(args, doc)
    if why:
        print(f"not written: the review is not verified: {why}", file=sys.stderr)
        return 5
    try:
        paths = write_report(doc, args.out, images=_images(args, doc))
    except ReportRefused as exc:
        print(f"not written: {exc}", file=sys.stderr)
        return 5
    except GlossaryGap as exc:
        print(f"not written: {exc}", file=sys.stderr)
        return 6
    for p in paths:
        print(p)
    return 0


def cmd_review_page(args) -> int:
    """Stage R, part 2 (ADR-0022): the review page of the findings (review.<lang>.html)."""
    from .report import GlossaryGap
    from .report.review_page import REVIEW_PAGE_FILES, build_review_page

    if _refuse_cloud("tmjmri review-page", args.out):
        return 5
    doc, code = _read_findings(args.findings)
    if doc is None:
        return code
    why = _review_evidence(args, doc)
    if why:
        print(f"not written: the review is not verified: {why}", file=sys.stderr)
        return 5
    try:
        page = build_review_page(doc, args.lang, images=_images(args, doc))
    except GlossaryGap as exc:
        print(f"not written: {exc}", file=sys.stderr)
        return 6
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    p = out / REVIEW_PAGE_FILES[args.lang]
    p.write_text(page, encoding="utf-8")
    print(p)
    return 0


def cmd_review_apply(args) -> int:
    """Stage R, part 2 (ADR-0022): apply the decisions saved on the review page."""
    from .report import GlossaryGap
    from .report.review import ReviewInvalid, ReviewRefused, apply_review, log_path_for

    if _refuse_cloud("tmjmri review-apply", args.out):
        return 5
    try:
        findings = _load_json(args.findings)
        raw = Path(args.review).read_bytes()
        review = json.loads(raw.decode("utf-8"), parse_constant=_no_constant)
        if not isinstance(findings, dict) or not isinstance(findings.get("review"), dict):
            raise ReviewInvalid("not a findings document")
        if _refuse_cloud("tmjmri review-apply", log_path_for(findings, args.out, args.log)):
            return 5
        done = apply_review(findings, review, args.out, log=args.log, review_bytes=raw,
                            images=_images(args, findings))
    except (ReviewInvalid, ValueError) as exc:
        print(f"not applied: {exc}", file=sys.stderr)
        return 1
    except OSError as exc:                               # a file cannot be read (C-20) or written (C-19)
        print(f"not applied: a file cannot be read or written ({type(exc).__name__}); once the cause is fixed, run "
              "the same command again - an application the audit log already holds is completed", file=sys.stderr)
        return 1
    except ReviewRefused as exc:
        print(f"not applied: {exc}", file=sys.stderr)
        return 5
    except GlossaryGap as exc:
        print(f"not applied: {exc}", file=sys.stderr)
        return 6
    print(f"review {done.status}; audit log {done.log} (head {done.head[:12]}…)")
    if done.resumed:
        print("the audit log already held this application (interrupted before its files were written): nothing "
              "appended, its files written")
    if done.status == "rejected":
        print("the analysis is rejected: no report")
    for p in done.written:
        print(p)
    for p in done.removed:
        print(f"removed (no report for a rejected analysis): {p}")
    return 0


def cmd_review_verify(args) -> int:
    """Stage R, part 2 (ADR-0022): check the audit log against the reviewed findings, and their
    stored report text against the text they give."""
    from .report import GlossaryGap, load_glossary, stale_report_text
    from .report.review import ReviewRefused, read_audit_log, verify_review

    doc, code = _read_findings(args.findings)
    if doc is None:
        return code
    audit = doc["review"].get("audit")
    log = Path(args.log) if args.log else Path(args.findings).parent / (audit["log"] if audit else "audit-log.jsonl")
    try:
        head = verify_review(doc, log)
        stale = stale_report_text(doc)
    except ReviewRefused as exc:
        print(f"not verified: {exc}", file=sys.stderr)
        return 5
    except (OSError, UnicodeDecodeError) as exc:       # a folder or a file that is not text (C-20)
        print(f"not verified: the audit log cannot be read ({type(exc).__name__})", file=sys.stderr)
        return 5
    except GlossaryGap as exc:
        print(f"not verified: {exc}", file=sys.stderr)
        return 6
    if stale:
        # the digest leaves the text out (C-09): a text that says something else is caught here
        print(f"not verified: the stored report_text ({', '.join(stale)}) is not the text these findings give with "
              f"glossary {load_glossary().version} - edited by hand, or written with another glossary: write it "
              "again with tmjmri report", file=sys.stderr)
        return 5
    print(f"audit log intact: {len(read_audit_log(log).lines)} entries, ends with these findings (head {head[:12]}…)")
    return 0


def cmd_key_images(args) -> int:
    """Stage R, part 3 (ADR-0023): the key image of every key slice of the findings."""
    from .report.keyimage import KeyImageError, KeyImagesRefused, SideConflict, write_key_images

    if _refuse_cloud("tmjmri key-images", args.out):
        return 5
    doc, code = _read_findings(args.findings)
    if doc is None:
        return code
    try:
        paths = write_key_images(doc, args.dicom_root, args.salt, args.out)
    except KeyImagesRefused as exc:
        print(f"not written: {exc}", file=sys.stderr)
        return 5
    except SideConflict as exc:
        print(f"not written: SIDE CONFLICT: {exc}", file=sys.stderr)
        return 2
    except KeyImageError as exc:
        print(f"not written: {exc}", file=sys.stderr)
        return 1
    for p in paths:
        print(p)
    return 0


def cmd_convert(args) -> int:
    """DICOM -> NIfTI + JSON sidecars that hold technical tags only (local use).

    Localizers and large-FOV series are not converted unless --include-all is given. This
    stage-0 tool knows no joint reference, so it cannot place the face: for anything that
    leaves the machine use `tmjmri dataset import`, which checks the face per volume and
    defaces or excludes (ADR-0009). Every written file is scrubbed, also when a later series
    fails to convert.
    """
    import os
    import tempfile

    from .ingest.inventory import build_inventory

    if _refuse_cloud("tmjmri convert", args.out):            # decision 2026-11-03, item 10
        return 5
    from .ingest.convert import dcm2niix_path

    exe = dcm2niix_path()
    if exe is None:
        print("dcm2niix not found (install the package with its extra 'data')", file=sys.stderr)
        return 3
    root, out = Path(args.root), Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    doc, private = build_inventory(root)
    excluded_refs: dict[str, str] = {}
    for st in doc["studies"]:
        for s in st["series"]:
            if s["is_localizer"]:
                excluded_refs[s["series_ref"]] = "localizer"
            elif "large_fov_face_risk" in s["qc"]["flags"]:
                excluded_refs[s["series_ref"]] = "large_fov_face_risk"
    files_by_uid: dict[str, list[str]] = {}
    reason_by_uid: dict[str, str] = {}
    for row in private:
        if row["kind"] == "study":
            continue
        files_by_uid.setdefault(row["uid"], []).extend(row["files"])
        if row["ref"] in excluded_refs:
            reason_by_uid[row["uid"]] = excluded_refs[row["ref"]]
    skipped: dict[str, int] = {}
    dropped_keys: set[str] = set()
    before = set(out.glob("*.json"))
    before_nii = set(out.glob("*.nii.gz"))

    def scrub_new() -> None:
        for js in sorted(set(out.glob("*.json")) - before):
            dropped_keys.update(_scrub_sidecar(js))
            before.add(js)
        for nii in sorted(set(out.glob("*.nii.gz")) - before_nii):
            # dcm2niix writes AcquisitionTime into the NIfTI 'descrip' field even with -ba y
            dropped_keys.update(f"nifti:{k}" for k in _scrub_nifti(nii))
            before_nii.add(nii)

    try:
        for uid, files in sorted(files_by_uid.items()):
            if uid in reason_by_uid and not args.include_all:
                skipped[reason_by_uid[uid]] = skipped.get(reason_by_uid[uid], 0) + 1
                continue
            with tempfile.TemporaryDirectory(dir=out, prefix=".convert_") as tmp:
                for i, rel in enumerate(sorted(set(files))):
                    src, dst = root / rel, Path(tmp) / f"f{i:05d}.dcm"
                    try:
                        os.link(src, dst)
                    except OSError:
                        shutil.copy2(src, dst)
                # -f: never the default '%f_%p_%t_%s' (folder names and times can identify the
                # patient); -ba y: anonymise the sidecar; -z i: internal zlib (no pigz needed).
                cmd = [exe, "-b", "y", "-ba", "y", "-z", "i", "-f", "s%s_e%e", "-o", str(out), tmp]
                res = subprocess.run(cmd, capture_output=True, text=True, check=False)
            scrub_new()
            if res.returncode != 0:
                print(f"dcm2niix failed with code {res.returncode} (files written so far are scrubbed)",
                      file=sys.stderr)
                return res.returncode
    finally:
        scrub_new()
    n = len(list(out.glob("*.nii.gz")))
    print(f"{n} NIfTI file(s) with technical sidecars in {out}")
    if skipped:
        print("not converted: " + ", ".join(f"{k} x{v}" for k, v in sorted(skipped.items()))
              + " (use --include-all to convert them; they must not leave the machine)")
    if dropped_keys:
        print("sidecar keys removed: " + ", ".join(sorted(dropped_keys)))
    return 0


def cmd_dataset_list(args) -> int:
    from .datasets.manifest import load_manifest, packaged_manifests

    for name in packaged_manifests():
        m = load_manifest(name)
        print(f"{name}: {m.data['name']} [{m.status}, {m.data['access']}, face policy {m.data['face_policy']}]")
    return 0


def cmd_dataset_lint(args) -> int:
    import yaml

    from .datasets.labels import label_map_errors
    from .datasets.manifest import manifest_errors

    path = Path(args.manifest)
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    errs = manifest_errors(data)
    if not errs:
        errs = label_map_errors(data)
    if errs:
        print("\n".join(errs[:50]))
        return 6
    print(f"valid: {data['id']} ({data['source']['format']}, labels {data['labels']['level']})")
    return 0


def cmd_dataset_import(args) -> int:
    """Exit codes: 0 ok, 1 PHI found in the output, 4 unmapped value, 5 not imported,
    6 invalid manifest, 7 unexpected error, 8 source version quarantined (identifying data in
    the source DICOM files of a DUA dataset). Nothing from the source is printed: messages
    name fields, never values or paths (--debug shows the traceback on this machine)."""
    from .datasets.importer import ImportBlocked, Quarantined, import_dataset
    from .datasets.manifest import ManifestError, UnknownValue
    from .datasets.provenance import git_state

    git_sha, git_dirty = git_state()
    try:
        res = import_dataset(args.manifest, args.source, args.out, convert=not args.no_convert, ocr=args.ocr,
                             ocr_review=args.ocr_review,
                             qa_sheet=not args.no_qa_sheet, git_sha=git_sha, git_dirty=git_dirty,
                             key_dir=args.key_dir, archives=args.archive, received=args.received,
                             joint_template=args.joint_template)
    except UnknownValue as exc:
        print(f"stopped: {exc.what} has a value the manifest does not map (no guessing). The value is in "
              f"the local file <out>/<id>.import_error.private.txt; add it to the manifest map.", file=sys.stderr)
        return 4
    except Quarantined as exc:
        print(f"not imported: {exc}", file=sys.stderr)
        return 8
    except ImportBlocked as exc:
        print(f"not imported: {exc}", file=sys.stderr)
        return 5
    except ManifestError as exc:
        print(str(exc), file=sys.stderr)
        return 6
    except Exception as exc:
        if args.debug:
            raise
        print(f"import failed: {type(exc).__name__}. Details may contain source paths; rerun with --debug "
              "on this machine to see them.", file=sys.stderr)
        return 7
    c = res.card
    print(f"{c['dataset']['id']}: {c['counts']['items_kept']} kept / {c['counts']['items_excluded']} excluded items, "
          f"{c['counts']['subjects']} subjects, {c['counts']['label_records']} label records")
    print(f"face: kept {c['face']['kept']}, defaced {c['face']['defaced']}, excluded {c['face']['excluded']}; "
          f"PHI in output {c['phi']['leaks']}; classified {c['classification_check']['classified_pct']} %")
    print("splits: " + ", ".join(f"{k} {v}" for k, v in c['splits']['patients'].items()))
    g = c["gate_stage1"]
    print("stage-1 gate for this dataset: " + ("met" if g["met"] else "not met (" + ", ".join(g["reasons"]) + ")"))
    print(f"dataset sha256 (files.sha256): {c['import']['outputs_sha256']}")
    print(f"shareable: {res.out_dir}   local only: {res.private_dir}")
    if res.key_file is not None:
        print(f"refs key: {res.key_file} (keep it and back it up; do not delete it with the data)")
    return 1 if c["phi"]["leaks"] else 0


def cmd_localize_define(args) -> int:
    """Record the two joint centres of a whole-head template once (decision 2026-11-03, item 6)."""
    from .localize.joints import define_joint_template

    def xyz(text: str) -> list[float]:
        vals = [float(v) for v in text.split(",")]
        if len(vals) != 3:
            raise argparse.ArgumentTypeError("x,y,z in LPS mm")
        return vals

    if _refuse_cloud("tmjmri localize define", args.out):
        return 5
    try:
        out = define_joint_template(args.template, {"R": xyz(args.right), "L": xyz(args.left)}, args.out,
                                    name=args.name, method=args.method)
    except (ValueError, argparse.ArgumentTypeError) as exc:
        print(f"not written: {exc}", file=sys.stderr)
        return 6
    print(f"joint template: {out}")
    return 0


def cmd_dataset_cloud_init(args) -> int:
    from .datasets.cloud import init_cloud_folder

    folder = init_cloud_folder(args.folder)
    print(f"cloud folder marked: {folder} (only 'tmjmri dataset export' writes into it)")
    return 0


def cmd_dataset_export(args) -> int:
    """Exit 0 exported; 1 the exporter's own PHI or face check found a problem; 5 refused
    (not a cloud folder, gate or licence). Nothing is written unless every check passes."""
    from .datasets.cloud import CloudFolderError, export_dataset

    try:
        res = export_dataset(args.folder, args.to)
    except CloudFolderError as exc:
        print(str(exc), file=sys.stderr)
        return 1 if "exporter's own checks" in str(exc) else 5
    print(f"{res['dataset_id']}: {res['files']} files exported, dataset sha256 {res['dataset_sha256']}, "
          f"to {res['target']}")
    return 0


def cmd_dataset_verify(args) -> int:
    """Exit 0 when every file matches files.sha256 and the data card, 1 otherwise."""
    from .datasets.integrity import DatasetIntegrityError, verify_dataset

    try:
        v = verify_dataset(args.folder)
    except DatasetIntegrityError as exc:
        print(f"not verified: {exc}", file=sys.stderr)
        return 1
    print(f"{v['dataset_id']}: {v['files']} files verified; dataset sha256 {v['dataset_sha256']}; "
          f"manifest sha256 {v['manifest_sha256']}; stage-1 gate met: {v['gate_stage1_met']}")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="tmjmri", description=f"dental-tmj-mri {__version__} (research use only)")
    sub = p.add_subparsers(dest="command", required=True)

    s = sub.add_parser("inventory", help="classify every DICOM series and apply the quality gates")
    s.add_argument("root")
    s.add_argument("--out", default="inventory.json")
    s.add_argument("--private-map", help="CSV with UIDs and paths; stays on this machine")
    s.add_argument("--salt", help="salt for hashed refs (keep with the private map)")
    s.set_defaults(func=cmd_inventory)

    s = sub.add_parser("phi-audit", help="audit de-identification before any upload (exit 1 on leaks)")
    s.add_argument("root")
    s.add_argument("--out", default="phi_report.json")
    s.add_argument("--allow", help="comma list of retained options: dates,institution,device")
    s.add_argument("--ocr", action="store_true", help="also look for burned-in text with tesseract")
    s.set_defaults(func=cmd_phi_audit)

    s = sub.add_parser("rules-check", help="load and verify the clinical rules")
    s.add_argument("--rules", help="path to a rules YAML (default: packaged)")
    s.set_defaults(func=cmd_rules_check)

    s = sub.add_parser("validate", help="validate a JSON file against a schema")
    s.add_argument("kind", choices=["findings", "flags", "review", "clinical_input", "series_inventory", "data_card",
                                   "model_card"])
    s.add_argument("file")
    s.set_defaults(func=cmd_validate)

    s = sub.add_parser("examples", help="write SYNTHETIC example documents")
    s.add_argument("--out", default="examples")
    s.set_defaults(func=cmd_examples)

    s = sub.add_parser("report", help="human-readable report (UA/EN HTML) from tmj_findings.json (exit 1 invalid "
                                      "findings, 5 refused, 6 a code without a glossary entry; nothing written)")
    s.add_argument("findings")
    s.add_argument("--out", required=True)
    s.add_argument("--images", help="the key images (default: the images folder next to the findings)")
    s.add_argument("--log", help="the audit log of reviewed findings (default: the one they name, next to them); a "
                                 "review no log ends with is refused (exit 5)")
    s.set_defaults(func=cmd_report)

    s = sub.add_parser("key-images", help="the key image of every key slice: the slice on its own pixels with its "
                                          "overlay, from the study's DICOM files (exit 1 an overlay that does not fit "
                                          "its slice or a series not found, 2 the joint's side is not the side of "
                                          "its series, 5 findings already reviewed or the cloud folder; nothing "
                                          "written)")
    s.add_argument("findings")
    s.add_argument("dicom_root", help="the study's DICOM folder (as given to tmjmri inventory)")
    s.add_argument("--salt", required=True, help="the salt of the inventory the findings came from")
    s.add_argument("--out", required=True, help="writes images/<sha256>.png and tmj_findings.json there")
    s.set_defaults(func=cmd_key_images)

    s = sub.add_parser("review-page", help="the clinician's review page of tmj_findings.json: accept or reject each "
                                           "item, save the decisions to a file (exit 1 invalid findings, 5 refused, "
                                           "6 a word without a glossary entry)")
    s.add_argument("findings")
    s.add_argument("--out", required=True)
    s.add_argument("--lang", choices=["uk", "en"], default="uk")
    s.add_argument("--images", help="the key images (default: the images folder next to the findings)")
    s.add_argument("--log", help="the audit log of reviewed findings (default: the one they name, next to them)")
    s.set_defaults(func=cmd_review_page)

    s = sub.add_parser("review-apply", help="apply a review saved on the review page: the findings, flags and report "
                                            "pages in --out, every event in the audit log (exit 1 invalid, 5 refused: "
                                            "other findings, a broken or foreign audit log; 6 glossary gap; nothing "
                                            "written)")
    s.add_argument("findings")
    s.add_argument("review", help="the file the review page saved (tmj-review-<sha>-<time>.json)")
    s.add_argument("--out", required=True)
    s.add_argument("--log", help="the audit log (default: the one the findings name, else audit-log.jsonl, in --out)")
    s.add_argument("--images", help="the key images (default: the images folder next to the findings)")
    s.set_defaults(func=cmd_review_apply)

    s = sub.add_parser("review-verify", help="check that the audit log is intact and ends with these reviewed findings "
                                             "(exit 5 if not)")
    s.add_argument("findings")
    s.add_argument("--log", help="the audit log (default: the one the findings name, next to them)")
    s.set_defaults(func=cmd_review_verify)

    s = sub.add_parser("convert", help="DICOM -> NIfTI + technical JSON sidecars for LOCAL use (dcm2niix); for the cloud use 'dataset import'")
    s.add_argument("root")
    s.add_argument("--out", required=True)
    s.add_argument("--include-all", action="store_true",
                   help="also convert localizers and large-FOV series (face risk: keep the result local)")
    s.set_defaults(func=cmd_convert)

    s = sub.add_parser("dataset", help="stage 1: import an external dataset (manifest -> NIfTI, labels, splits, data card)")
    dsub = s.add_subparsers(dest="dataset_command", required=True)
    d = dsub.add_parser("list", help="packaged manifests")
    d.set_defaults(func=cmd_dataset_list)
    d = dsub.add_parser("lint", help="check a manifest file")
    d.add_argument("manifest")
    d.set_defaults(func=cmd_dataset_lint)
    d = dsub.add_parser("import", help="import one dataset (exit 1 PHI in output, 4 unmapped value, 5 blocked, "
                                       "6 bad manifest, 7 error, 8 source version quarantined)")
    d.add_argument("manifest", help="manifest path or packaged id")
    d.add_argument("source", help="folder with the dataset as received")
    d.add_argument("--out", required=True, help="output root; <id>/ is shareable, <id>.private/ stays local")
    d.add_argument("--no-convert", action="store_true", help="DICOM: checks only, no NIfTI (face not checked)")
    d.add_argument("--ocr", action="store_true", help="screen pixels for burned-in text (tesseract)")
    d.add_argument("--ocr-review", action="store_true",
                   help="keep local copies of OCR-excluded items for an optional review (nothing waits for it)")
    d.add_argument("--no-qa-sheet", action="store_true")
    d.add_argument("--archive", action="append", metavar="FILE",
                   help="archive (zip/tar) or file the source was received as (repeatable); its checksum and size go "
                        "into the data card, every source file must be found in it, its name stays local"),
    d.add_argument("--received", metavar="YYYY-MM-DD", help="date the source was received")
    d.add_argument("--key-dir", help="key store for the secret salt of the refs, outside the data folders "
                                     "(default: $TMJMRI_KEY_DIR or ~/.local/share/tmjmri/keys)")
    d.add_argument("--joint-template", metavar="JSON",
                   help="whole-head datasets (face_policy crop_to_joints): joint-template definition "
                        "('tmjmri localize define'); only the joint crops are written")
    d.add_argument("--debug", action="store_true", help="show tracebacks (may contain source paths; local use only)")
    d.set_defaults(func=cmd_dataset_import)
    d = dsub.add_parser("verify", help="check an imported dataset folder against files.sha256 and its data card")
    d.add_argument("folder")
    d.set_defaults(func=cmd_dataset_verify)
    d = dsub.add_parser("cloud-init", help="mark a folder as the cloud folder (only 'dataset export' writes into it)")
    d.add_argument("folder")
    d.set_defaults(func=cmd_dataset_cloud_init)
    d = dsub.add_parser("export", help="copy an imported dataset into the cloud folder after its own PHI and face "
                                       "checks (exit 1 problem found, 5 refused)")
    d.add_argument("folder", help="the shareable dataset folder <out>/<id>")
    d.add_argument("--to", required=True, help="the cloud folder")
    d.set_defaults(func=cmd_dataset_export)

    s = sub.add_parser("localize", help="joint localization of whole-head volumes (crop path)")
    lsub = s.add_subparsers(dest="localize_command", required=True)
    d = lsub.add_parser("define", help="record the two joint-box centres of a whole-head template once (LPS mm)")
    d.add_argument("--template", required=True, help="whole-head template NIfTI (e.g. MNI/ICBM with the skull)")
    d.add_argument("--right", required=True, metavar="X,Y,Z",
                   help="right box centre on the temporal bone (anterior-posterior: midway between the fossa "
                        "roof and the eminence apex; superior-inferior: at the apex); write --right=-50,8,-30")
    d.add_argument("--left", required=True, metavar="X,Y,Z", help="left box centre, likewise; write --left=50,8,-30")
    d.add_argument("--name", required=True, help="template name and version")
    d.add_argument("--method", required=True, help="how the centres were obtained")
    d.add_argument("--out", required=True, help="definition file to write (kept next to the template)")
    d.set_defaults(func=cmd_localize_define)

    args = p.parse_args(argv)
    try:
        return int(args.func(args) or 0)
    except ImportError as exc:
        # an installation problem, not a result: no traceback, its own code (review of
        # 2026-11-18, D-12; the code dcm2niix already had for convert)
        print(f"tmjmri {args.command}: a library it needs is not installed ({exc.name or 'unknown'}): install the "
              "package with its dependencies", file=sys.stderr)
        return 3


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
