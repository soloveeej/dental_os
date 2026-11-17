"""Evaluation harness of the photo-analysis module (specification sections 11.1-11.2).

* :mod:`.metrics` - pure metric functions (accuracy, kappa, ICC, Bland-Altman, MRE/NME/SDR,
  Dice/IoU, ECE, relative errors, risk-coverage).
* :mod:`.stats` - patient bootstrap, Clopper-Pearson, rater agreement (inter-expert ceilings).
* :mod:`.io` - input table specifications, strict CSV loading, run configuration.
* :mod:`.gates` - acceptance gates (``evaluation/gates.yaml``) and their evaluation.
* :mod:`.report` - Markdown and JSON validation report.
* :mod:`.manifest` - SHA-256 manifest of the frozen test set.
* :mod:`.cli` - ``photoanalysis eval run | tune | manifest build | manifest verify``.
"""
from __future__ import annotations

from . import gates, io, manifest, metrics, report, stats
from .gates import (
    Check,
    Evaluation,
    GateDef,
    GateResult,
    RelativeThreshold,
    SubgroupRow,
    default_gates_path,
    evaluate,
    evaluate_all,
    load_gates,
    summarize,
    tune_abstention_thresholds,
)
from .io import (
    TABLE_SPECS,
    ConfigError,
    RunConfig,
    Table,
    TableValidationError,
    load_run_config,
    load_table,
    load_tables,
    table_from_records,
)
from .manifest import ManifestError, build_manifest, load_manifest, verify_manifest, write_manifest
from .metrics import TestSplitTuningError
from .report import write_report
from .stats import clopper_pearson, patient_bootstrap, ratio_bootstrap

__all__ = [
    "gates",
    "io",
    "manifest",
    "metrics",
    "report",
    "stats",
    "Check",
    "ConfigError",
    "Evaluation",
    "GateDef",
    "GateResult",
    "ManifestError",
    "RelativeThreshold",
    "RunConfig",
    "SubgroupRow",
    "TABLE_SPECS",
    "Table",
    "TableValidationError",
    "TestSplitTuningError",
    "build_manifest",
    "clopper_pearson",
    "default_gates_path",
    "evaluate",
    "evaluate_all",
    "load_gates",
    "load_manifest",
    "load_run_config",
    "load_table",
    "load_tables",
    "patient_bootstrap",
    "ratio_bootstrap",
    "summarize",
    "table_from_records",
    "tune_abstention_thresholds",
    "verify_manifest",
    "write_manifest",
    "write_report",
]
