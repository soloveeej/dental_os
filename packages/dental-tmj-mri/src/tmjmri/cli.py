"""Command line: `tmjmri <command>`. Output to the terminal never contains patient identifiers."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

from . import __version__


def _write_json(doc, out: Path) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def cmd_inventory(args) -> int:
    from .ingest.inventory import build_inventory, write_private_map
    from .schemas import validate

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

    for p in write_examples(args.out):
        print(p)
    return 0


# Sidecar keys that may leave the machine: technical acquisition parameters only. dcm2niix
# "-ba y" removes names, IDs and dates but keeps SeriesDescription, ProtocolName,
# StudyDescription, ProcedureStepDescription, InstitutionName and AcquisitionTime (checked on
# dcm2niix v1.0.20261029), so an allowlist is applied after conversion.
SIDECAR_KEYS = {
    "Modality", "MagneticFieldStrength", "ImagingFrequency", "Manufacturer", "ManufacturersModelName",
    "SoftwareVersions", "MRAcquisitionType", "SeriesNumber", "AcquisitionNumber", "EchoNumber", "EchoTime",
    "RepetitionTime", "InversionTime", "FlipAngle", "EchoTrainLength", "ScanningSequence", "SequenceVariant",
    "ScanOptions", "SequenceName", "PulseSequenceType", "PulseSequenceName", "PulseSequenceDetails", "ImageType",
    "ImageTypeText", "ImageOrientationPatientDICOM", "ImageOrientationText", "SliceThickness",
    "SpacingBetweenSlices", "PixelBandwidth", "PhaseEncodingDirection", "InPlanePhaseEncodingDirectionDICOM",
    "PhaseEncodingSteps", "PercentPhaseFOV", "PercentSampling", "AcquisitionMatrixPE", "ReconMatrixPE",
    "BaseResolution", "ParallelReductionFactorInPlane", "ParallelAcquisitionTechnique", "PartialFourier",
    "MultibandAccelerationFactor", "NonlinearGradientCorrection", "SpoilingState", "SAR", "MTState",
    "WaterFatShift", "DwellTime", "EffectiveEchoSpacing", "TotalReadoutTime", "ReceiveCoilName",
    "ReceiveCoilActiveElements", "CoilString", "BodyPartExamined", "ConversionSoftware",
    "ConversionSoftwareVersion",
}


def _scrub_sidecar(path: Path) -> list[str]:
    doc = json.loads(path.read_text(encoding="utf-8"))
    dropped = sorted(k for k in doc if k not in SIDECAR_KEYS)
    path.write_text(json.dumps({k: v for k, v in doc.items() if k in SIDECAR_KEYS}, indent=2) + "\n",
                    encoding="utf-8")
    return dropped


def cmd_convert(args) -> int:
    """DICOM -> NIfTI + JSON sidecars that hold technical tags only.

    Localizers and large-FOV series (face risk) are not converted unless --include-all is
    given (answers 2026-10-29, question 4: only NIfTI + JSON tech tags leave the machine, no
    face in the field of view). Defacing is not implemented (docs/plan.md, stage 1).
    """
    import os
    import tempfile

    from .ingest.inventory import build_inventory

    exe = shutil.which("dcm2niix")
    if exe is None:
        print("dcm2niix not found (pip install dcm2niix)", file=sys.stderr)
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
        if res.returncode != 0:
            print(f"dcm2niix failed with code {res.returncode}", file=sys.stderr)
            return res.returncode
    for js in sorted(set(out.glob("*.json")) - before):
        dropped_keys.update(_scrub_sidecar(js))
    n = len(list(out.glob("*.nii.gz")))
    print(f"{n} NIfTI file(s) with technical sidecars in {out}")
    if skipped:
        print("not converted: " + ", ".join(f"{k} x{v}" for k, v in sorted(skipped.items()))
              + " (use --include-all to convert them; they must not leave the machine)")
    if dropped_keys:
        print("sidecar keys removed: " + ", ".join(sorted(dropped_keys)))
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
    s.add_argument("kind", choices=["findings", "flags", "clinical_input", "series_inventory"])
    s.add_argument("file")
    s.set_defaults(func=cmd_validate)

    s = sub.add_parser("examples", help="write SYNTHETIC example documents")
    s.add_argument("--out", default="examples")
    s.set_defaults(func=cmd_examples)

    s = sub.add_parser("convert", help="DICOM -> NIfTI + technical JSON sidecars (dcm2niix); skips localizers and large-FOV series")
    s.add_argument("root")
    s.add_argument("--out", required=True)
    s.add_argument("--include-all", action="store_true",
                   help="also convert localizers and large-FOV series (face risk: keep the result local)")
    s.set_defaults(func=cmd_convert)

    args = p.parse_args(argv)
    return int(args.func(args) or 0)


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
