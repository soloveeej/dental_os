"""Command line: `photoanalysis <command>`.

  check-config            validate config/*.yaml (cross-file rules)
  import EXPORT SHARE     in the clinic: de-identified copies of the photos of every case folder, the shared ID
                          table and the patient's anchor; days in SHARE/manifest_photo.csv (photoanalysis.deid)
  ingest FILE...          normalisation + instant QC of single photos (no landmarks), JSON to stdout
  analyze CASE_DIR        full case analysis from a case folder (pipeline.case_file), result JSON + overlays
  demo                    synthetic case with known ground truth, to see a complete result without data
  demo-case DIR           the same case written as a case folder (case.yaml + photos + annotations)
  validate RESULT.json    schema + reference rules of a stored result
  audit-verify            the API's access log against its chain, its head and a head kept elsewhere
  register-model ONNX     write the model card (SHA-256, licence) for exported weights
  eval ...                evaluation harness (photoanalysis.evaluation.cli)
  serve                   run the API (uvicorn) on local storage
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path


def _dump(doc: object, out: Path | None) -> None:
    text = json.dumps(doc, ensure_ascii=False, indent=2)
    if out is None:
        sys.stdout.write(text + "\n")
    else:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")


def cmd_check_config(args: argparse.Namespace) -> int:
    from .core.config import ConfigError, load_config

    try:
        cfg = load_config(args.config)
    except ConfigError as exc:
        print(exc, file=sys.stderr)
        return 1
    print(f"config ok: {cfg.root} sha256={cfg.sha256}")
    return 0


def cmd_import(args: argparse.Namespace) -> int:
    from .deid import DeidError, import_photos

    try:
        summary = import_photos(args.export, args.share, args.ids, private_csv=args.private,
                                log=lambda line: print(line, file=sys.stderr))
    except DeidError as exc:          # its messages name no file or folder (they carry patients' names)
        print(f"import stopped: {exc.code} - {exc}", file=sys.stderr)
        return 2
    print(json.dumps(summary))
    return 0 if not summary["errors"] else 1


def cmd_audit_verify(args: argparse.Namespace) -> int:
    from .audit.log import AuditLog, head_key
    from .storage.local import load_master_key

    root = Path(args.data)
    key = load_master_key(root, insecure_dev=os.environ.get("PHOTOANALYSIS_DEV_INSECURE") == "1")
    log = AuditLog(root / "audit" / "audit.jsonl", key=head_key(key))
    expected = None
    if args.expect:
        count, _, digest = args.expect.partition(":")
        expected = (int(count), digest)
    problems = log.verify(expected)
    head = log.head() or {}
    print(json.dumps({"count": head.get("count"), "hash": head.get("hash"), "problems": problems}))
    return 1 if problems else 0


def cmd_ingest(args: argparse.Namespace) -> int:
    from .analyzers.qc.rules import assess_quality
    from .core.config import load_config
    from .core.types import ImageState, ViewPrediction
    from .ingest.normalize import UnsupportedMedia, normalize_image
    from .pipeline.assemble import image_json

    cfg = load_config(args.config)
    out = []
    for k, f in enumerate(args.files):
        try:
            img = normalize_image(Path(f).read_bytes(), f"img_{k + 1:02d}", Path(f).name)
        except UnsupportedMedia as exc:
            out.append({"file": f, "problem": "UNSUPPORTED_MEDIA", "detail": str(exc)})
            continue
        s = ImageState(image=img, view=ViewPrediction(args.view or "unknown", 1.0 if args.view else 0.0,
                                                      source="doctor" if args.view else "model"))
        s.qc = assess_quality(s, cfg, args.lang)
        out.append(image_json(s))
    _dump(out, Path(args.out) if args.out else None)
    return 0


def _report(res, out_dir: Path) -> int:
    out_dir.mkdir(parents=True, exist_ok=True)
    _dump(res.result, out_dir / "result.json")
    print(res.result["summary"]["text"])
    for position, why in res.skipped:
        print(f"skipped image {position} of the case: {why}", file=sys.stderr)
    if res.problems:
        print("CONTRACT PROBLEMS:\n- " + "\n- ".join(res.problems), file=sys.stderr)
        return 2
    print(f"result: {out_dir / 'result.json'} (schema and reference rules: ok)")
    return 0


def _without_paths(message: str, folder: Path) -> str:
    """The message with every path and file name of the case folder replaced by <file>."""
    names = sorted({str(folder.resolve()), str(folder)} | {p.name for p in folder.rglob("*")} if folder.exists()
                   else {str(folder)}, key=len, reverse=True)
    for name in names:
        if name:
            message = message.replace(name, "<file>")
    return message


def cmd_analyze(args: argparse.Namespace) -> int:
    from .core.config import load_config
    from .pipeline.case_file import load_case
    from .pipeline.run import run_case

    try:
        case = load_case(args.case_dir)
    except (ValueError, OSError) as exc:
        # a refusal, not a traceback, and without the paths: file names of the clinic carry card numbers
        # and names (audit P3-12)
        print(f"the case folder cannot be analysed: {_without_paths(str(exc), Path(args.case_dir))}", file=sys.stderr)
        return 2
    out = Path(args.out or Path(args.case_dir) / "analysis")
    return _report(run_case(case, load_config(args.config), out_dir=out), out)


def cmd_demo(args: argparse.Namespace) -> int:
    from .pipeline.run import run_case
    from .testing import synthetic_case

    case, _ = synthetic_case(mirrored_smile=args.mirrored)
    return _report(run_case(case, out_dir=Path(args.out)), Path(args.out))


def cmd_demo_case(args: argparse.Namespace) -> int:
    from .testing import SyntheticTruth, synthetic_case, write_case_folder

    t = SyntheticTruth()
    _, images = synthetic_case(truth=t)
    write_case_folder(args.folder, images, truth=t, scan={
        "id": "SYNTH_upper", "widths_mm": {11: t.width_11_mm, 21: t.width_21_mm, "sigma": 0.05},
        "crowns_mm": {11: [t.crown_height_11_mm, 0.1], 21: [t.crown_height_11_mm, 0.1]}})
    print(f"case folder: {args.folder} (run: photoanalysis analyze {args.folder})")
    return 0


def cmd_validate(args: argparse.Namespace) -> int:
    from .contracts import validate_result

    problems = validate_result(json.loads(Path(args.result).read_text(encoding="utf-8")))
    for p in problems:
        print(p)
    print("ok" if not problems else f"{len(problems)} problem(s)")
    return 1 if problems else 0


def cmd_register_model(args: argparse.Namespace) -> int:
    import yaml

    from .models.registry import sha256_file

    onnx = Path(args.onnx)
    card = {"name": args.name, "version": args.version, "component": args.component, "file": onnx.name,
            "sha256": sha256_file(onnx), "license": args.license, "input_name": args.input_name,
            "input_size": args.input_size}
    target = onnx.parent / "model_card.yaml"
    target.write_text(yaml.safe_dump(card, sort_keys=False, allow_unicode=True), encoding="utf-8")
    print(f"model card: {target}")
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    import uvicorn

    from .api.app import create_app

    uvicorn.run(create_app(), host=args.host, port=args.port)
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "eval":
        from .evaluation.cli import main as eval_main
        return int(eval_main(argv[1:]) or 0)
    ap = argparse.ArgumentParser(prog="photoanalysis", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", help="config directory (default: $PHOTOANALYSIS_CONFIG or the repository's config/)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check-config").set_defaults(fn=cmd_check_config)
    p = sub.add_parser("import", help="in the clinic: de-identified copies, the ID table and the anchor (photo audit P2-01)")
    p.add_argument("export", help="the clinic's export folder: one folder per case (its name, often the card number, "
                                  "goes only to the ID table)")
    p.add_argument("share", help="the folder of de-identified copies and manifest_photo.csv")
    p.add_argument("--ids", required=True, help="the clinic's shared ID table ids.csv (stays in the clinic)")
    p.add_argument("--private", help="photos_private.csv (default: next to ids.csv; stays in the clinic)")
    p.set_defaults(fn=cmd_import)
    p = sub.add_parser("audit-verify", help="the access log: chain, head, and a head kept elsewhere (audit P2-16)")
    p.add_argument("--data", default=os.environ.get("PHOTOANALYSIS_DATA", "./data"), help="the API's data folder")
    p.add_argument("--expect", help="COUNT:HASH of a head written down earlier (the external anchor)")
    p.set_defaults(fn=cmd_audit_verify)
    p = sub.add_parser("ingest")
    p.add_argument("files", nargs="+")
    p.add_argument("--view", help="doctor-confirmed view for all files")
    p.add_argument("--lang", default="uk", choices=["uk", "en"])
    p.add_argument("--out")
    p.set_defaults(fn=cmd_ingest)
    p = sub.add_parser("analyze")
    p.add_argument("case_dir")
    p.add_argument("--out")
    p.set_defaults(fn=cmd_analyze)
    p = sub.add_parser("demo")
    p.add_argument("--out", default="demo-output")
    p.add_argument("--mirrored", action="store_true", help="the smile photo arrives mirrored (selfie export)")
    p.set_defaults(fn=cmd_demo)
    p = sub.add_parser("demo-case", help="write the synthetic case as a case folder (input format of analyze)")
    p.add_argument("folder")
    p.set_defaults(fn=cmd_demo_case)
    p = sub.add_parser("validate")
    p.add_argument("result")
    p.set_defaults(fn=cmd_validate)
    p = sub.add_parser("register-model")
    p.add_argument("onnx")
    p.add_argument("--name", required=True)
    p.add_argument("--version", required=True)
    p.add_argument("--component", required=True)
    p.add_argument("--license", required=True)
    p.add_argument("--input-name", default="image")
    p.add_argument("--input-size", type=int, default=448)
    p.set_defaults(fn=cmd_register_model)
    p = sub.add_parser("serve")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8080)
    p.set_defaults(fn=cmd_serve)
    sub.add_parser("eval", help="evaluation harness; see `photoanalysis eval --help`")
    args = ap.parse_args(argv)
    return int(args.fn(args) or 0)


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
