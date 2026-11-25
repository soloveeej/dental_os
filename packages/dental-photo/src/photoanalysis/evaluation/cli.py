"""Command line of the evaluation harness (``photoanalysis eval ...``).

    photoanalysis eval run --config run.yaml --out DIR [--allow-unverified-test] [--n-boot N] [--seed S]
    photoanalysis eval tune --config run.yaml --out thresholds.yaml [--min-precision 0.95]
    photoanalysis eval manifest build --data-root DIR --out manifest.json [--index index.csv] [--pattern GLOB]
    photoanalysis eval manifest verify --manifest manifest.json --data-root DIR [--check-extra]
    photoanalysis eval leak-check --test DIR [--test DIR] --train DIR [--train DIR] --out summary.json

Exit codes: 0 = all gates passed / manifest verified; 1 = a gate failed or could not be
evaluated / manifest problems; 2 = invalid input, configuration or an unverified frozen test
set (the run is aborted before any evaluation).
"""
from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import platform
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import numpy as np
import scipy
import yaml

from . import manifest as _manifest
from .gates import default_gates_path, evaluate, load_gates, summarize, tune_abstention_thresholds
from .io import ConfigError, RunConfig, TableValidationError, load_run_config, load_table, load_tables
from .report import write_report

__all__ = ["main", "build_parser", "run"]

PROG = "photoanalysis eval"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog=PROG, description="Validation harness: metrics, acceptance gates, report.")
    sub = parser.add_subparsers(dest="command", required=True)

    r = sub.add_parser("run", help="evaluate all gates of the configured stage and write the report")
    r.add_argument("--config", required=True, help="run-config YAML")
    r.add_argument("--out", help="output directory (overrides output_dir of the run config)")
    r.add_argument("--allow-unverified-test", action="store_true",
                   help="development only: evaluate the test split even if the manifest does not verify; "
                        "recorded in the report, which then cannot pass")
    r.add_argument("--n-boot", type=int, help="bootstrap replicates (overrides the run config)")
    r.add_argument("--seed", type=int, help="bootstrap seed (overrides the run config)")

    t = sub.add_parser("tune", help="tune abstention thresholds on the validation split")
    t.add_argument("--config", required=True, help="run-config YAML listing the decisions table")
    t.add_argument("--out", required=True, help="thresholds YAML to write")
    t.add_argument("--min-precision", type=float, default=0.95)

    m = sub.add_parser("manifest", help="frozen test manifest")
    msub = m.add_subparsers(dest="manifest_command", required=True)
    b = msub.add_parser("build", help="hash the frozen test images and write the manifest")
    b.add_argument("--data-root", required=True)
    b.add_argument("--out", required=True)
    b.add_argument("--index", help="CSV with path[, patient_id, image_id]; default: scan <patient_id>/<file>")
    b.add_argument("--pattern", action="append", help="file glob when scanning (repeatable)")
    b.add_argument("--description")
    v = msub.add_parser("verify", help="check the image files against the manifest")
    v.add_argument("--manifest", required=True)
    v.add_argument("--data-root", required=True)
    v.add_argument("--check-extra", action="store_true", help="also report images missing from the manifest")
    k = sub.add_parser("leak-check", help="the same photo in the test and in training, by content (audit P1-11)")
    k.add_argument("--test", action="append", required=True, help="a folder of test (or validation) images")
    k.add_argument("--train", action="append", required=True, help="a folder of training images")
    k.add_argument("--out", required=True, help="summary JSON (no paths); the pairs go to leak_check_private.csv")
    return parser


def _sha256_file(path: Path | None) -> str | None:
    if path is None or not Path(path).is_file():
        return None
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _verify_frozen(cfg: RunConfig) -> tuple[dict[str, Any] | None, str | None]:
    """Manifest status for a test-split run, or an error message that aborts the run."""
    if cfg.split != "test":
        return None, None
    if cfg.frozen_manifest is None or cfg.frozen_data_root is None:
        status = {"verified": False, "problems": ["frozen_test.manifest / frozen_test.data_root not configured"],
                  "manifest": None, "n_files": 0, "n_patients": 0, "fingerprint": None, "entries": None}
    else:
        status = _manifest.verification_status(cfg.frozen_manifest, cfg.frozen_data_root)
    if status["problems"] and not cfg.allow_unverified_test:
        shown = "\n".join(f"  - {p}" for p in status["problems"][:20])
        return status, ("the frozen test set does not verify against its manifest; refusing to evaluate the test "
                        f"split:\n{shown}\n(use --allow-unverified-test for a recorded development run)")
    return status, None


def run(config: str | Path | RunConfig, out_dir: str | Path | None = None, *, allow_unverified_test: bool = False,
        n_boot: int | None = None, seed: int | None = None) -> tuple[str, Path, Path]:
    """Full harness run: verify the frozen manifest (test split), load and validate the tables,
    evaluate every gate, write the report. Returns ``(verdict, report.md, report.json)``."""
    cfg = config if isinstance(config, RunConfig) else load_run_config(config)
    if allow_unverified_test:
        cfg.allow_unverified_test = True
    if n_boot is not None:
        if n_boot < 1:
            raise ConfigError("--n-boot must be >= 1")
        cfg.n_boot = n_boot
    if seed is not None:
        cfg.seed = seed
    out = Path(out_dir) if out_dir is not None else cfg.output_dir
    if out is None:
        raise ConfigError("no output directory: pass --out or set output_dir in the run config")
    gates_path = cfg.gates_path or default_gates_path()
    gates = load_gates(gates_path, cfg.stage)
    status, error = _verify_frozen(cfg)
    if error:
        raise _FrozenTestError(error)
    cfg.manifest_status = status
    tables = load_tables(cfg.tables, subgroup_columns=cfg.subgroup_columns, ordinal_levels=cfg.ordinal_levels)
    evaluation = evaluate(tables, cfg, gates)
    meta = {
        "run_id": cfg.run_id,
        "description": cfg.description,
        "stage": cfg.stage,
        "split": cfg.split,
        "generated_utc": _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "config_path": str(cfg.config_path) if cfg.config_path else None,
        "config_sha256": cfg.config_sha256,
        "gates_path": str(gates_path),
        "gates_sha256": _sha256_file(Path(gates_path)),
        "n_boot": cfg.n_boot,
        "seed": cfg.seed,
        "alpha": cfg.alpha,
        "model_rater": cfg.model_rater,
        "reference_raters": cfg.reference_raters,
        "subgroup_columns": cfg.subgroup_columns,
        "allow_unverified_test": cfg.allow_unverified_test,
        "manifest": evaluation.manifest or status,
        "tables": {name: {"path": str(t.path), "sha256": t.sha256, "rows": len(t)} for name, t in tables.items()},
        "ceilings": evaluation.ceilings,
        "abstention": evaluation.abstention,
        "notes": evaluation.notes,
        "versions": {"python": platform.python_version(), "numpy": np.__version__, "scipy": scipy.__version__,
                     "photoanalysis": _package_version()},
    }
    md, js = write_report(evaluation.results, out, meta)
    return summarize(evaluation.results)["verdict"], md, js


class _FrozenTestError(RuntimeError):
    pass


def _package_version() -> str:
    try:
        from .. import __version__
        return str(__version__)
    except Exception:  # pragma: no cover
        return "unknown"


def _cmd_run(args: argparse.Namespace) -> int:
    verdict, md, js = run(args.config, args.out, allow_unverified_test=args.allow_unverified_test,
                          n_boot=args.n_boot, seed=args.seed)
    print(f"verdict: {verdict}")
    print(f"report: {md}")
    print(f"report: {js}")
    return 0 if verdict == "PASS" else 1


def _cmd_tune(args: argparse.Namespace) -> int:
    cfg = load_run_config(args.config)
    if "decisions" not in cfg.tables:
        raise ConfigError("the run config lists no decisions table")
    table = load_table("decisions", cfg.tables["decisions"], subgroup_columns=cfg.subgroup_columns)
    tuned = tune_abstention_thresholds(table, "val", min_precision=args.min_precision)
    if not tuned:
        raise ConfigError("the decisions table has no validation rows to tune on")
    doc = {"source": f"tuned on the validation split of {cfg.tables['decisions']}",
           "generated_utc": _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "min_precision": args.min_precision,
           "thresholds": {k: {kk: (float(vv) if isinstance(vv, (float, np.floating)) else vv)
                              for kk, vv in v.items()} for k, v in tuned.items()}}
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(yaml.safe_dump(doc, sort_keys=False), encoding="utf-8")
    for k, v in tuned.items():
        print(f"{k}: threshold {v['threshold']:.4g}, coverage {v['coverage']:.1%}, patients {v['n_patients']}")
    print(f"thresholds: {out}")
    return 0


def _cmd_leak_check(args: argparse.Namespace) -> int:
    from ..core.config import load_config
    from .leakage import leak_check, write_report

    dup = load_config().qc_rules["rules"]["DUPLICATE"]
    summary, pairs = leak_check([Path(p) for p in args.test], [Path(p) for p in args.train],
                                int(dup["max_phash_hamming"]))
    out, private = write_report(summary, pairs, Path(args.out))
    print(f"summary: {out}; pairs with their paths (stays in the clinic): {private}")
    return 1 if pairs else 0


def _cmd_manifest(args: argparse.Namespace) -> int:
    if args.manifest_command == "build":
        entries = (_manifest.read_index(args.index) if args.index
                   else _manifest.scan_entries(args.data_root, tuple(args.pattern or _manifest.DEFAULT_PATTERNS)))
        m = _manifest.build_manifest(entries, args.data_root, description=args.description)
        path = _manifest.write_manifest(m, args.out)
        print(f"manifest: {path} ({m['n_files']} files, {m['n_patients']} patients, fingerprint {m['fingerprint'][:16]})")
        return 0
    problems = _manifest.verify_manifest(args.manifest, args.data_root, check_extra=args.check_extra)
    if problems:
        for p in problems:
            print(f"problem: {p}")
        print(f"{len(problems)} problem(s): the frozen test set does NOT match its manifest")
        return 1
    print("manifest verified")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    try:
        args = parser.parse_args(list(argv) if argv is not None else None)
    except SystemExit as exc:  # --help or a usage error
        return int(exc.code) if isinstance(exc.code, int) else 2
    try:
        if args.command == "run":
            return _cmd_run(args)
        if args.command == "tune":
            return _cmd_tune(args)
        if args.command == "leak-check":
            return _cmd_leak_check(args)
        return _cmd_manifest(args)
    except (ConfigError, TableValidationError, _manifest.ManifestError, _FrozenTestError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
