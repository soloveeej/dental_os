"""Acceptance gates (specification section 11.2) and their evaluation on the input tables.

Gate definitions live in ``evaluation/gates.yaml``; :func:`load_gates` returns the gates that
apply to a stage (mvp, v1, v2) with stage-specific values resolved. :func:`evaluate_all` runs
every gate against the loaded tables and returns one :class:`GateResult` per judged quantity
(a gate over several classes or keys expands to one result per class / key).

How a result is judged (``GateResult.checks``):

* ``point`` - the point estimate on the evaluated split meets the threshold (absolute, or a
  factor times the inter-expert ceiling).
* ``cp_upper`` - costly error rates (view, rotation, parity): the upper bound of the 95 %
  Clopper-Pearson interval of the error rate PER CASE (mirrored copies excluded) is <= ``cp_factor`` x the error threshold
  (3x at MVP, 1.5x from v1).
* ``icc_ci_lower`` - ICC gates: the lower bound of the F-based 95 % CI is >= 0.75.
* ``subgroup`` - no subgroup with n >= 20 is worse than the overall value by more than 20 %
  relative (n counts the gate's evaluation units, see ``evaluation/README.md``).
* ``coverage`` and other gate-specific checks (mirror pairs, persons in the posed subset,
  validation patients for abstention tuning, ...).

A result passes when every required check passes; it is "not evaluated" when a required
check cannot be computed (missing table, missing key, no inter-expert value) and "info" for
report-only quantities. The reported ``ci`` is the patient bootstrap (2000 replicates, 95 %
percentile) unless ``ci_method`` says otherwise (F-based for ICC).
"""
from __future__ import annotations

import fnmatch
import math
import traceback
from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import yaml

from . import metrics as M
from . import stats as S
from .io import STAGES, TASK_LABELS, UNDETERMINED, ConfigError, RunConfig, Table
from .metrics import TestSplitTuningError

__all__ = [
    "EPS",
    "RelativeThreshold",
    "GateDef",
    "Check",
    "SubgroupRow",
    "GateResult",
    "Evaluation",
    "default_gates_path",
    "load_gates",
    "evaluate",
    "evaluate_all",
    "summarize",
    "tune_abstention_thresholds",
    "TestSplitTuningError",
]

EPS = 1e-9
_OPS = (">=", "<=", ">", "<")
_RESERVED = {"id", "component", "type", "metric", "op", "threshold", "unit", "since", "until", "title",
             "spec_ref", "required"}
_MISSING = object()


# --------------------------------------------------------------------------------------
# definitions
# --------------------------------------------------------------------------------------

@dataclass(frozen=True)
class RelativeThreshold:
    """Threshold = ``factor`` x an inter-expert ceiling (computed or given in the run config)."""

    ceiling: str
    factor: float


@dataclass(frozen=True)
class GateDef:
    id: str
    component: str
    type: str
    metric: str
    op: str
    threshold: float | RelativeThreshold | None
    unit: str
    stage: str
    since: str
    params: Mapping[str, Any]
    title: str = ""
    spec_ref: str = ""
    required: bool = True


@dataclass
class Check:
    rule: str
    value: float | None
    op: str
    threshold: float | None
    passed: bool | None
    required: bool = True
    detail: str = ""


@dataclass
class SubgroupRow:
    column: str
    level: str
    n: int
    n_patients: int
    value: float | None
    overall: float | None
    limit: float | None
    judged: bool
    passed: bool | None


@dataclass
class GateResult:
    name: str
    component: str
    metric: str
    value: float | None
    ci: tuple[float, float] | None
    threshold: float | None
    passed: bool | None
    n_patients: int
    n_items: int
    notes: list[str] = field(default_factory=list)
    gate_id: str = ""
    title: str = ""
    op: str = ""
    unit: str = ""
    stage: str = ""
    status: str = "not_evaluated"
    threshold_text: str = ""
    ci_method: str = ""
    required: bool = True
    checks: list[Check] = field(default_factory=list)
    subgroups: list[SubgroupRow] = field(default_factory=list)
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def failed_checks(self) -> list[Check]:
        return [c for c in self.checks if c.required and c.passed is False]


@dataclass
class Evaluation:
    """All results plus run-level information used by the report."""

    results: list[GateResult]
    ceilings: list[dict[str, Any]]
    abstention: dict[str, Any]
    notes: list[str]
    manifest: dict[str, Any] | None


def default_gates_path() -> Path:
    """``evaluation/gates.yaml`` in the working directory or in this source checkout."""
    for candidate in (Path.cwd() / "evaluation" / "gates.yaml",
                      Path(__file__).resolve().parents[3] / "evaluation" / "gates.yaml"):
        if candidate.is_file():
            return candidate
    raise ConfigError("gates file not found; set 'gates' in the run config")


def _is_stage_map(value: Any) -> bool:
    return isinstance(value, Mapping) and bool(value) and set(map(str, value)) <= set(STAGES)


def _resolve_stage(value: Any, stage: str) -> Any:
    if _is_stage_map(value):
        chosen = _MISSING
        for s in STAGES[: STAGES.index(stage) + 1]:
            if s in value:
                chosen = value[s]
        return chosen if chosen is _MISSING else _resolve_stage(chosen, stage)
    if isinstance(value, Mapping):
        out = {}
        for k, v in value.items():
            r = _resolve_stage(v, stage)
            if r is not _MISSING:
                out[k] = r
        return out
    return value


def _parse_threshold(raw: Any, where: str) -> float | RelativeThreshold | None:
    if raw is None or raw is _MISSING:
        return None
    if isinstance(raw, Mapping):
        if set(raw) != {"ceiling", "factor"}:
            raise ConfigError(f"{where}: a relative threshold needs exactly 'ceiling' and 'factor'")
        return RelativeThreshold(str(raw["ceiling"]), float(raw["factor"]))
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        raise ConfigError(f"{where}: threshold must be a number or {{ceiling, factor}}")
    return float(raw)


def load_gates(path: str | Path, stage: str) -> list[GateDef]:
    """Gates of ``evaluation/gates.yaml`` that apply to ``stage``, with stage maps
    (``{mvp: x, v1: y}``) resolved; a stage inherits the value of the latest earlier stage.
    A gate applies from its ``since`` stage (default: the first stage of its threshold)."""
    if stage not in STAGES:
        raise ConfigError(f"stage must be one of {', '.join(STAGES)}, got {stage!r}")
    p = Path(path)
    try:
        data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    except OSError as exc:
        raise ConfigError(f"cannot read gates file {p}: {exc}") from None
    if not isinstance(data, Mapping) or not isinstance(data.get("gates"), list):
        raise ConfigError(f"{p}: expected a mapping with a 'gates' list")
    unknown_top = set(data) - {"version", "description", "anchors", "defaults", "gates"}
    if unknown_top:
        raise ConfigError(f"{p}: unknown top-level key(s): {', '.join(sorted(map(str, unknown_top)))}")
    defaults = data.get("defaults") or {}
    seen: set[str] = set()
    out: list[GateDef] = []
    for i, g in enumerate(data["gates"]):
        where = f"{p}: gate #{i + 1}"
        if not isinstance(g, Mapping) or "id" not in g:
            raise ConfigError(f"{where}: each gate needs an 'id'")
        gid = str(g["id"])
        where = f"{p}: gate {gid}"
        if gid in seen:
            raise ConfigError(f"{where}: duplicate id")
        seen.add(gid)
        for key in ("component", "type"):
            if key not in g:
                raise ConfigError(f"{where}: missing '{key}'")
        gtype = str(g["type"])
        if gtype not in _EVALUATORS:
            raise ConfigError(f"{where}: unknown type {gtype!r}; known: {', '.join(sorted(_EVALUATORS))}")
        op = str(g.get("op", ">="))
        if op not in _OPS:
            raise ConfigError(f"{where}: op must be one of {', '.join(_OPS)}")
        raw_thr = g.get("threshold")
        since = g.get("since")
        if since is None:
            since = next((s for s in STAGES if s in raw_thr), "mvp") if _is_stage_map(raw_thr) else "mvp"
        if since not in STAGES:
            raise ConfigError(f"{where}: since must be one of {', '.join(STAGES)}")
        until = g.get("until")
        if STAGES.index(stage) < STAGES.index(since):
            continue
        if until is not None and STAGES.index(stage) > STAGES.index(str(until)):
            continue
        thr = _parse_threshold(_resolve_stage(raw_thr, stage), where)
        required = bool(g.get("required", True))
        if thr is None and required and gtype not in _THRESHOLDLESS:
            raise ConfigError(f"{where}: no threshold for stage {stage}")
        params = dict(_resolve_stage(dict(defaults), stage))
        params.update(_resolve_stage({k: v for k, v in g.items() if k not in _RESERVED}, stage))
        out.append(GateDef(
            id=gid,
            component=str(g["component"]),
            type=gtype,
            metric=str(g.get("metric", gtype)),
            op=op,
            threshold=thr,
            unit=str(g.get("unit", "")),
            stage=stage,
            since=str(since),
            params=params,
            title=str(g.get("title", "")),
            spec_ref=str(g.get("spec_ref", "")),
            required=required,
        ))
    return out


# --------------------------------------------------------------------------------------
# context
# --------------------------------------------------------------------------------------

def _finite(v: Any) -> bool:
    return v is not None and isinstance(v, (int, float, np.floating, np.integer)) and math.isfinite(float(v))


def _num(v: Any) -> float | None:
    return float(v) if _finite(v) else (math.inf if v is not None and isinstance(v, float) and math.isinf(v) and v > 0 else None)


def _g(v: Any) -> str:
    if v is None:
        return "n/a"
    if isinstance(v, float) and math.isinf(v):
        return "inf"
    return f"{float(v):.4g}"


def format_value(value: Any, unit: str = "") -> str:
    """Display a value in its gate unit: proportions as percentages, mm / px / deg / s with
    the unit, counts as integers."""
    if value is None:
        return "n/a"
    if isinstance(value, (bool, np.bool_)):
        return "yes" if value else "no"
    if isinstance(value, (int, np.integer)):
        return str(int(value))
    if isinstance(value, (float, np.floating)):
        f = float(value)
        if math.isnan(f):
            return "n/a"
        if math.isinf(f):
            return "inf" if f > 0 else "-inf"
        if unit in ("proportion", "%"):
            return f"{100 * f:.2f}%"
        if unit == "count":
            return f"{f:.0f}" if f == int(f) else f"{f:.2f}"
        a = abs(f)
        text = f"{f:.4f}" if a < 10 else (f"{f:.2f}" if a < 1000 else f"{f:.0f}")
        return f"{text} {unit}" if unit in ("mm", "px", "s", "deg") else text
    return str(value)


class _Context:
    def __init__(self, tables: Mapping[str, Table], cfg: RunConfig) -> None:
        self.tables = dict(tables)
        self.cfg = cfg
        self.split = cfg.split
        self.stage = cfg.stage
        self.n_boot = cfg.n_boot
        self.seed = cfg.seed
        self.alpha = cfg.alpha
        self.subgroup_columns = list(cfg.subgroup_columns)
        self.model = cfg.model_rater
        self.priority = cfg.reference_raters
        self._split_cache: dict[str, Table | None] = {}
        self._ceilings: dict[tuple, tuple[float | None, str]] = {}
        self.ceiling_log: list[dict[str, Any]] = []
        self.abstention: dict[str, Any] = {}
        self.notes: list[str] = []
        self.manifest_status: dict[str, Any] | None = None

    def raw(self, name: str) -> Table | None:
        return self.tables.get(name)

    def table(self, name: str) -> Table | None:
        """The table restricted to the evaluated split."""
        if name not in self._split_cache:
            t = self.tables.get(name)
            if t is not None and "split" in t:
                t = t.filter(t["split"] == self.split)
            self._split_cache[name] = t
        return self._split_cache[name]

    def boot_ratio(self, units: Table, num: np.ndarray, den: np.ndarray) -> tuple[float, float] | None:
        if len(units) == 0:
            return None
        return S.ratio_bootstrap(units["patient_id"], num, den, n_boot=self.n_boot, seed=self.seed, alpha=self.alpha)

    def boot(self, units: Table, fn: Callable[[Table], float | None], patient_key: str | None = "patient_id"
             ) -> tuple[float, float] | None:
        if len(units) == 0:
            return None
        return S.patient_bootstrap(units, lambda t: _nan(fn(t)), patient_key=patient_key, n_boot=self.n_boot,
                                   seed=self.seed, alpha=self.alpha)

    @property
    def ci_label(self) -> str:
        return f"patient bootstrap ({self.n_boot} replicates, {100 * (1 - self.alpha):g}% percentile)"

    # inter-expert ceilings ----------------------------------------------------------
    def ceiling(self, name: str, key: str | None = None, **kw: Any) -> tuple[float | None, str]:
        cache_key = (name, key, tuple(sorted((k, str(v)) for k, v in kw.items())))
        if cache_key in self._ceilings:
            return self._ceilings[cache_key]
        value: float | None = None
        source = ""
        given = self.cfg.inter_expert.get(name)
        if given is not None:
            if isinstance(given, Mapping):
                given = given.get(key, given.get("default")) if key is not None else given.get("default")
            if given is not None:
                value, source = float(given), "run config"
        if value is None:
            value, source, info = self._compute_ceiling(name, key, **kw)
        else:
            info = {}
        entry = {"ceiling": name, "key": key, "value": value, "source": source, **info}
        self.ceiling_log.append(entry)
        self._ceilings[cache_key] = (value, source)
        return value, source

    def _compute_ceiling(self, name: str, key: str | None, **kw: Any) -> tuple[float | None, str, dict[str, Any]]:
        if name in ("face_landmarks_mre_px", "profile_landmarks_mre_px"):
            t = self.table("landmarks")
            if t is None:
                return None, "landmarks table not provided", {}
            lset = "face" if name.startswith("face") else "profile"
            agr = S.landmark_agreement(t, kind="inter", landmark_set=lset, priority=self.priority,
                                       model_rater=self.model)
            if agr["n_pairs"] == 0:
                return None, "no double-annotated landmarks", {}
            return (agr["mre_px_crop"], f"computed: {agr['n_pairs']} annotation pairs, {agr['n_images']} images, "
                    f"{agr['n_patients']} patients", {"n_pairs": agr["n_pairs"]})
        if name == "categorical_kappa":
            t = self.table("categorical")
            if t is None or key is None:
                return None, "categorical table not provided", {}
            agr = S.kappa_agreement(t, key, kind="inter", labels=kw.get("labels"), weights=kw.get("weights"),
                                    priority=self.priority, model_rater=self.model)
            if agr["n"] == 0 or not _finite(agr["kappa"]):
                return None, "no double-annotated targets", {}
            return agr["kappa"], f"computed: {agr['n']} targets rated by two doctors", {"n_pairs": agr["n"]}
        if name == "continuous_loa_abs":
            t = self.table("continuous")
            if t is None or key is None:
                return None, "continuous table not provided", {}
            agr = S.icc_agreement(t, key, kind="inter", priority=self.priority, model_rater=self.model,
                                  alpha=self.alpha, unit=kw.get("unit"))
            if agr["n"] < 2 or not _finite(agr["loa_abs"]):
                return None, "fewer than 2 double-annotated targets", {}
            return agr["loa_abs"], f"computed: {agr['n']} targets measured by two doctors", {"n_pairs": agr["n"]}
        raise ConfigError(f"unknown inter-expert ceiling {name!r}")


def _nan(v: Any) -> float:
    return float(v) if v is not None else math.nan


# --------------------------------------------------------------------------------------
# result helpers
# --------------------------------------------------------------------------------------

def _compare(value: float | None, op: str, threshold: float | None) -> bool | None:
    if value is None or threshold is None or (isinstance(value, float) and math.isnan(value)):
        return None
    if op == ">=":
        return value >= threshold - EPS
    if op == "<=":
        return value <= threshold + EPS
    if op == ">":
        return value > threshold
    return value < threshold


def _status(checks: Sequence[Check], required: bool) -> tuple[str, bool | None]:
    if not required:
        return "info", None
    req = [c for c in checks if c.required]
    if any(c.passed is False for c in req):
        return "fail", False
    if not req or any(c.passed is None for c in req):
        return "not_evaluated", None
    return "pass", True


def _threshold(gate: GateDef, ctx: _Context, key: str | None = None, **kw: Any) -> tuple[float | None, str]:
    thr = gate.threshold
    if thr is None:
        return None, ""
    if isinstance(thr, RelativeThreshold):
        ceil, source = ctx.ceiling(thr.ceiling, key, **kw)
        if ceil is None:
            return None, f"{gate.op} {thr.factor:g} x inter-expert {thr.ceiling} (unavailable: {source})"
        value = thr.factor * ceil
        return value, (f"{gate.op} {thr.factor:g} x inter-expert {format_value(ceil, gate.unit)} = "
                       f"{format_value(value, gate.unit)} ({source})")
    return float(thr), f"{gate.op} {format_value(float(thr), gate.unit)}"


def _result(
    gate: GateDef,
    ctx: _Context,
    name: str,
    value: float | None,
    *,
    n_patients: int,
    n_items: int,
    ci: tuple[float, float] | None = None,
    ci_method: str | None = None,
    key: str | None = None,
    threshold: tuple[float | None, str] | None = None,
    checks: Sequence[Check] = (),
    notes: Sequence[str] = (),
    details: Mapping[str, Any] | None = None,
    subgroup: tuple[Table, Callable[[Table], tuple[float | None, int]]] | None = None,
    required: bool | None = None,
) -> GateResult:
    thr, thr_text = threshold if threshold is not None else _threshold(gate, ctx, key)
    req = gate.required if required is None else required
    all_checks: list[Check] = []
    if gate.threshold is not None:
        detail = "" if thr is not None else thr_text
        all_checks.append(Check("point", _num(value), gate.op, thr, _compare(_num(value), gate.op, thr), True, detail))
    all_checks.extend(checks)
    sub_rows: list[SubgroupRow] = []
    if subgroup is not None and req:
        sub_rows, sub_check = _subgroups(gate, ctx, subgroup[0], subgroup[1], _num(value))
        if sub_check is not None:
            all_checks.append(sub_check)
    status, passed = _status(all_checks, req)
    ci_clean = None
    if ci is not None and all(_finite(x) for x in ci):
        ci_clean = (float(ci[0]), float(ci[1]))
    return GateResult(
        name=name,
        component=gate.component,
        metric=gate.metric,
        value=_num(value),
        ci=ci_clean,
        threshold=thr,
        passed=passed,
        n_patients=int(n_patients),
        n_items=int(n_items),
        notes=list(notes),
        gate_id=gate.id,
        title=gate.title,
        op=gate.op,
        unit=gate.unit,
        stage=gate.stage,
        status=status,
        threshold_text=thr_text,
        ci_method=(ci_method if ci_method is not None else (ctx.ci_label if ci_clean else "")),
        required=req,
        checks=all_checks,
        subgroups=sub_rows,
        details=dict(details or {}),
    )


def _not_evaluated(gate: GateDef, ctx: _Context, name: str, reason: str, *, key: str | None = None,
                   n_patients: int = 0, n_items: int = 0) -> GateResult:
    thr, text = (None, "") if isinstance(gate.threshold, RelativeThreshold) else _threshold(gate, ctx, key)
    if isinstance(gate.threshold, RelativeThreshold):
        text = f"{gate.op} {gate.threshold.factor:g} x inter-expert {gate.threshold.ceiling}"
    return GateResult(
        name=name, component=gate.component, metric=gate.metric, value=None, ci=None, threshold=thr,
        passed=None, n_patients=n_patients, n_items=n_items, notes=[reason], gate_id=gate.id, title=gate.title,
        op=gate.op, unit=gate.unit, stage=gate.stage, status="not_evaluated" if gate.required else "info",
        threshold_text=text, required=gate.required,
        checks=[Check("point", None, gate.op, thr, None, True, reason)] if gate.threshold is not None else [],
    )


def _n_pat(t: Table) -> int:
    return len(set(t["patient_id"].tolist())) if len(t) else 0


def _subgroups(
    gate: GateDef,
    ctx: _Context,
    units: Table,
    metric_fn: Callable[[Table], tuple[float | None, int]],
    overall: float | None,
) -> tuple[list[SubgroupRow], Check | None]:
    p = gate.params
    if not p.get("subgroups", True) or not _finite(overall):
        return [], None
    cols = [c for c in ctx.subgroup_columns if c in units]
    if not cols:
        return [], None
    min_n = int(p.get("subgroup_min_n", 20))
    tol = float(p.get("subgroup_rel_tolerance", 0.20))
    higher = gate.op in (">=", ">")
    assert overall is not None
    limit = overall - tol * abs(overall) if higher else overall + tol * abs(overall)
    rows: list[SubgroupRow] = []
    judged_values: list[float] = []
    failed: list[str] = []
    for col in cols:
        values = units[col]
        for level in sorted(set(values.tolist()) - {""}, key=str):
            sub = units.filter(values == level)
            v, n = metric_fn(sub)
            v = _num(v)
            judged = n >= min_n and v is not None
            passed = None
            if judged:
                assert v is not None
                passed = (v >= limit - EPS) if higher else (v <= limit + EPS)
                judged_values.append(v)
                if not passed:
                    failed.append(f"{col}={level} ({_g(v)}, n={n})")
            rows.append(SubgroupRow(col, str(level), int(n), _n_pat(sub), v, overall, limit, judged, passed))
    if not judged_values:
        return rows, Check("subgroup", None, gate.op, limit, True, True,
                           f"no subgroup with n >= {min_n}")
    worst = min(judged_values) if higher else max(judged_values)
    detail = (f"worse than overall {_g(overall)} by more than {tol:.0%}: " + "; ".join(failed)) if failed else \
        f"all {len(judged_values)} subgroup(s) with n >= {min_n} within {tol:.0%} of overall {_g(overall)}"
    return rows, Check("subgroup", worst, gate.op, limit, not failed, True, detail)


def _units(name: str, source: Table, idx: Sequence[int] | np.ndarray, **columns: Any) -> Table:
    """Evaluation-unit table: given columns plus patient_id and subgroup columns of ``source``
    rows ``idx``."""
    ix = np.asarray(idx, dtype=np.intp)
    cols: dict[str, Any] = {"patient_id": source["patient_id"][ix]}
    for c in source.subgroup_columns:
        cols[c] = source[c][ix]
    cols.update(columns)
    return Table(name, cols, subgroup_columns=source.subgroup_columns)


def _is_pattern(text: str) -> bool:
    return any(ch in text for ch in "*?[")


def _expand(patterns: Any, present: Sequence[str]) -> list[tuple[str, bool]]:
    """Items for a list of exact names / glob patterns: ``(item, found_in_data)``. An exact
    name absent from the data is kept (it becomes a "not evaluated" result)."""
    if patterns is None:
        patterns = ["*"]
    if isinstance(patterns, str):
        patterns = [patterns]
    out: list[tuple[str, bool]] = []
    seen: set[str] = set()
    for pat in patterns:
        pat = str(pat)
        if _is_pattern(pat):
            matches = sorted(x for x in present if fnmatch.fnmatchcase(x, pat))
            if not matches and pat not in seen:
                out.append((pat, False))
                seen.add(pat)
            for m in matches:
                if m not in seen:
                    out.append((m, True))
                    seen.add(m)
        elif pat not in seen:
            out.append((pat, pat in present))
            seen.add(pat)
    return out


def _item_name(gate: GateDef, item: str, single: bool) -> str:
    return gate.id if single else f"{gate.id}[{item}]"


def _single(spec: Any) -> bool:
    return isinstance(spec, str) and not _is_pattern(spec)


# --------------------------------------------------------------------------------------
# evaluator registry
# --------------------------------------------------------------------------------------

_EVALUATORS: dict[str, Callable[[GateDef, _Context], list[GateResult]]] = {}
_THRESHOLDLESS = {"protocol_manifest"}


def _evaluator(name: str) -> Callable:
    def deco(fn: Callable[[GateDef, _Context], list[GateResult]]) -> Callable:
        _EVALUATORS[name] = fn
        return fn
    return deco


# ---------------------------------------------------------------------------------- ratios

@dataclass
class _Ratio:
    units: Table
    num: np.ndarray
    den: np.ndarray

    @property
    def value(self) -> float | None:
        d = float(np.sum(self.den))
        return float(np.sum(self.num)) / d if d > 0 else None


# ---------------------------------------------------------------------------------- classification

def _cls_ratio(metric: str, units: Table, p: Mapping[str, Any]) -> _Ratio:
    t, y = units["y_true"], units["y_pred"]
    one = lambda u: np.ones(len(u))  # noqa: E731
    if metric in ("accuracy", "error_rate"):
        correct = (t == y).astype(float)
        return _Ratio(units, correct if metric == "accuracy" else 1.0 - correct, one(units))
    if metric == "class_recall":
        cls = str(p["class"])
        sub = units.filter(t == cls)
        return _Ratio(sub, (sub["y_pred"] == cls).astype(float), one(sub))
    pos = str(p.get("positive", "1"))
    if metric == "sensitivity":
        sub = units.filter(t == pos)
        return _Ratio(sub, (sub["y_pred"] == pos).astype(float), one(sub))
    if metric == "specificity":
        sub = units.filter(t != pos)
        ok = (sub["y_pred"] != pos) & (sub["y_pred"] != UNDETERMINED)
        return _Ratio(sub, ok.astype(float), one(sub))
    if metric == "f1":
        tp = ((t == pos) & (y == pos)).astype(float)
        fp = ((t != pos) & (y == pos)).astype(float)
        fn = ((t == pos) & (y != pos)).astype(float)
        return _Ratio(units, 2 * tp, 2 * tp + fp + fn)
    raise ConfigError(f"unknown classification metric {metric!r}")


def _min_recall(units: Table, classes: Sequence[str]) -> tuple[float | None, dict[str, float]]:
    rec = M.per_class_recall(units["y_true"], units["y_pred"], labels=list(classes))
    finite = [v for v in rec.values() if _finite(v)]
    return (min(finite) if finite else None), rec


def _mirror_equivariance(rows: Table) -> list[str]:
    """The decision on a mirrored copy is the mirror of the decision on its original - in every pair (audit P1-01:
    the copies are a test of equivariance, not extra decisions)."""
    flip = {"direct": "mirrored", "mirrored": "direct", UNDETERMINED: UNDETERMINED}
    by_img: dict[tuple[str, str], dict[int, str]] = defaultdict(dict)
    for pid, iid, m, yp in zip(rows["patient_id"].tolist(), rows["image_id"].tolist(), rows["mirrored"].tolist(),
                               rows["y_pred"].tolist()):
        if _finite(m):
            by_img[(pid, iid)][int(m)] = yp
    return [f"{pid}/{iid}: {d[0]} on the original, {d[1]} on its mirrored copy"
            for (pid, iid), d in sorted(by_img.items()) if 0 in d and 1 in d and d[1] != flip.get(d[0], d[0])]


def _cases_needed(limit: float, alpha: float) -> int | None:
    """Smallest number of cases for which no error at all gives a Clopper-Pearson upper bound <= limit."""
    if not 0 < limit < 1:
        return None
    return int(math.ceil(math.log(alpha / 2) / math.log(1 - limit)))


def _mirror_problems(rows: Table) -> list[str]:
    flip = {"direct": "mirrored", "mirrored": "direct"}
    by_img: dict[tuple[str, str], dict[int, str]] = defaultdict(dict)
    for pid, iid, m, yt in zip(rows["patient_id"].tolist(), rows["image_id"].tolist(), rows["mirrored"].tolist(),
                               rows["y_true"].tolist()):
        if _finite(m):
            by_img[(pid, iid)][int(m)] = yt
    problems = []
    for (pid, iid), d in sorted(by_img.items()):
        if 0 not in d:
            problems.append(f"{pid}/{iid}: mirrored copy without its original")
        elif 1 not in d:
            problems.append(f"{pid}/{iid}: no mirrored copy")
        elif d[1] != flip.get(d[0]):
            problems.append(f"{pid}/{iid}: the mirrored copy must carry the opposite parity label")
    return problems


def _apply_filter(rows: Table, flt: Mapping[str, Any] | None) -> Table:
    if not flt:
        return rows
    mask = np.ones(len(rows), dtype=bool)
    for col, want in flt.items():
        if col not in rows:
            raise ConfigError(f"filter column {col!r} is not in table {rows.name}")
        values = rows[col]
        if values.dtype == float:
            mask &= values == float(want)
        else:
            mask &= values == str(want)
    return rows.filter(mask)


@_evaluator("classification")
def _eval_classification(gate: GateDef, ctx: _Context) -> list[GateResult]:
    p = gate.params
    spec = p.get("tasks", p.get("task"))
    if spec is None:
        raise ConfigError(f"gate {gate.id}: 'task' or 'tasks' is required")
    t = ctx.table("classification")
    present = sorted(set(t["task"].tolist())) if t is not None else []
    items = _expand(spec, present)
    single = _single(spec)
    out: list[GateResult] = []
    for task, found in items:
        name = _item_name(gate, task, single)
        if t is None:
            out.append(_not_evaluated(gate, ctx, name, "classification table not provided"))
            continue
        if not found:
            out.append(_not_evaluated(gate, ctx, name, f"no rows for task {task!r} in split {ctx.split}"))
            continue
        rows = _apply_filter(t.filter(t["task"] == task), p.get("filter"))
        if len(rows) == 0:
            out.append(_not_evaluated(gate, ctx, name, f"no rows for task {task!r} with filter {p.get('filter')}"))
            continue
        out.append(_classification_result(gate, ctx, name, task, rows))
    return out


def _classification_result(gate: GateDef, ctx: _Context, name: str, task: str, rows: Table) -> GateResult:
    p = gate.params
    policy = str(p.get("undetermined", "error"))
    if policy not in ("error", "exclude"):
        raise ConfigError(f"gate {gate.id}: undetermined must be 'error' or 'exclude'")
    abst = rows["y_pred"] == UNDETERMINED
    coverage = float(1.0 - np.mean(abst))
    units = rows.filter(~abst) if policy == "exclude" else rows
    notes: list[str] = []
    checks: list[Check] = []
    details: dict[str, Any] = {"undetermined_policy": policy, "n_rows": len(rows), "n_undetermined": int(abst.sum()),
                               "coverage": coverage}
    if p.get("filter"):
        details["filter"] = dict(p["filter"])
    if abst.any():
        notes.append(f"{int(abst.sum())} undetermined answer(s) "
                     + ("excluded (decisions only)" if policy == "exclude" else "counted as errors"))
    family = task.split(":", 1)[0]
    classes = [str(c) for c in (p.get("classes") or TASK_LABELS.get(family) or sorted(set(rows["y_true"].tolist())))]

    if gate.metric == "min_class_recall":
        value, per_class = _min_recall(units, classes)
        missing = [c for c, v in per_class.items() if not _finite(v)]
        checks.append(Check("class_support", float(len(missing)), "<=", 0.0, not missing, True,
                            ("classes without test samples: " + ", ".join(missing)) if missing else
                            f"all {len(classes)} classes represented"))
        worst = [c for c, v in per_class.items() if _finite(v) and value is not None and v <= value + EPS]
        details["worst_classes"] = worst
        ci = ctx.boot(units, lambda u: _min_recall(u, classes)[0])
        metric_fn = lambda u: (_min_recall(u, classes)[0], len(u))  # noqa: E731
        sub_units, n_items = units, len(units)
    else:
        ratio = _cls_ratio(gate.metric, units, p)
        value = ratio.value
        sub_units, n_items = ratio.units, len(ratio.units)
        ci = ctx.boot_ratio(ratio.units, ratio.num, ratio.den)

        def metric_fn(u: Table) -> tuple[float | None, int]:
            r = _cls_ratio(gate.metric, u, p)
            return r.value, len(r.units)

        if gate.metric in ("sensitivity", "class_recall") and len(ratio.units) == 0:
            notes.append("no positive cases in the evaluated rows")

    if p.get("cp_rule"):
        thr, _ = _threshold(gate, ctx)
        if thr is not None:
            err_thr = (1.0 - thr) if gate.metric == "accuracy" else thr
            # The unit of the costly-error rule is the case (patient), not the row (audit P1-01): the images of a
            # case share its errors - parity is decided for the whole case - and a mirrored copy is the same
            # decision seen in a mirror, so copies never enter the count (they are checked for equivariance).
            originals = units.filter(~(units["mirrored"] == 1)) if "mirrored" in units else units
            wrong = originals["y_true"] != originals["y_pred"]
            case_wrong: dict[str, bool] = {}
            for pid, w in zip(originals["patient_id"].tolist(), wrong.tolist()):
                case_wrong[pid] = case_wrong.get(pid, False) or bool(w)
            n, k = len(case_wrong), sum(case_wrong.values())
            lo, hi = S.clopper_pearson(k, n, ctx.alpha)
            factor = float(p.get("cp_factor", 3.0))
            limit = factor * err_thr
            need = _cases_needed(limit, ctx.alpha)
            checks.append(Check("cp_upper", hi, "<=", limit, _compare(hi, "<=", limit) if n else None, True,
                                f"cases with an error {k}/{n} (a case counts once; mirrored copies are not decisions); "
                                f"Clopper-Pearson {100 * (1 - ctx.alpha):g}% CI [{_g(lo)}, {_g(hi)}]; upper bound must "
                                f"be <= {factor:g} x {_g(err_thr)}" + (f"; even with no error {need} cases are needed"
                                                                         if need else "")))
            details["error_rate_cp"] = {"unit": "case", "k": k, "n": n, "ci": [lo, hi], "limit": limit,
                                        "factor": factor, "cases_needed_without_error": need,
                                        "k_images": int(np.sum(wrong)), "n_images": len(originals)}
            min_cases = p.get("min_cases")
            if min_cases is not None:   # the minimum of the protocol on the subset the gate is computed on
                checks.append(Check("min_cases", float(n), ">=", float(min_cases), n >= int(min_cases), True,
                                    f"{n} case(s) in the rows of this gate (filter {p.get('filter') or '-'})"))

    cov_min = p.get("coverage_min")
    if cov_min is not None:
        checks.append(Check("coverage", coverage, ">=", float(cov_min), _compare(coverage, ">=", float(cov_min)), True,
                            f"share of answers that are not undetermined: {int((~abst).sum())}/{len(rows)}"))
    elif p.get("report_coverage"):
        checks.append(Check("coverage", coverage, "", None, None, False, "coverage reported only"))

    if p.get("report_sensitivity"):
        sens = _cls_ratio("sensitivity", units, p)
        checks.append(Check("sensitivity", sens.value, "", None, None, False,
                            f"sensitivity reported only (n positive = {len(sens.units)})"))
        details["sensitivity"] = sens.value

    if p.get("mirror_check"):
        problems = _mirror_problems(rows)
        checks.append(Check("mirror_pairs", float(len(problems)), "<=", 0.0, not problems, True,
                            "every image has its mirrored copy with the opposite label" if not problems
                            else f"{len(problems)} problem(s): " + "; ".join(problems[:5])))
        broken = _mirror_equivariance(rows)
        checks.append(Check("mirror_equivariance", float(len(broken)), "<=", 0.0, not broken, True,
                            "the decision on every mirrored copy is the mirror of the original's" if not broken
                            else f"{len(broken)} pair(s) not mirrored: " + "; ".join(broken[:5])))

    if p.get("confusion_matrix"):
        labs = classes + [UNDETERMINED]
        cm, _ = M.confusion_matrix(rows["y_true"], rows["y_pred"], labels=labs)
        details["confusion_matrix"] = {"true_labels": classes, "pred_labels": labs, "matrix": cm[:-1].tolist()}
        prf = M.per_class_prf(rows["y_true"], rows["y_pred"], labels=classes)
        details["per_class"] = [
            {"class": c, "support": prf[c]["support"], "recall": prf[c]["recall"], "precision": prf[c]["precision"],
             "f1": prf[c]["f1"]}
            for c in classes
        ]
    mutual = p.get("mutual_confusion")
    if mutual:
        a, b = str(mutual[0]), str(mutual[1])
        ta, ya = rows["y_true"], rows["y_pred"]
        n_a, n_b = int(np.sum(ta == a)), int(np.sum(ta == b))
        a_as_b, b_as_a = int(np.sum((ta == a) & (ya == b))), int(np.sum((ta == b) & (ya == a)))
        details["mutual_confusion"] = {"a": a, "b": b, "n_a": n_a, "n_b": n_b, "a_as_b": a_as_b, "b_as_a": b_as_a,
                                       "rate_a_as_b": a_as_b / n_a if n_a else None,
                                       "rate_b_as_a": b_as_a / n_b if n_b else None}
    if gate.metric == "min_class_recall":
        details["per_class_recall"] = {c: v for c, v in _min_recall(units, classes)[1].items()}

    result = _result(gate, ctx, name, value, n_patients=_n_pat(sub_units), n_items=n_items, ci=ci, checks=checks,
                     notes=notes, details=details, subgroup=(sub_units, metric_fn))
    if p.get("ui_hide_on_fail") and result.status == "fail":
        result.details["ui_action"] = "hide in UI"
        result.notes.append("class fails its gate: hide in UI")
    return result


# ---------------------------------------------------------------------------------- segmentation / detection

@_evaluator("segmentation")
def _eval_segmentation(gate: GateDef, ctx: _Context) -> list[GateResult]:
    p = gate.params
    spec = p.get("classes")
    if spec is None:
        raise ConfigError(f"gate {gate.id}: 'classes' is required")
    t = ctx.table("segmentation")
    per_class = bool(p.get("per_class", True))
    label = str(p.get("label", gate.id))
    if t is None:
        return [_not_evaluated(gate, ctx, gate.id, "segmentation table not provided")]
    vt = p.get("view_types")
    if vt:
        t = t.filter(np.isin(t["view_type"].astype(str), [str(v) for v in vt]))
    present = sorted(set(t["cls"].tolist()))
    items = _expand(spec, present)
    aggregate = str(p.get("aggregate", "mean"))
    metric = gate.metric
    if metric not in ("dice", "iou"):
        raise ConfigError(f"gate {gate.id}: segmentation metric must be dice or iou")
    groups: list[tuple[str, list[str], bool]]
    if per_class:
        groups = [(item, [item], found) for item, found in items]
    else:
        found_items = [i for i, f in items if f]
        groups = [(label, found_items or [i for i, _ in items], bool(found_items))]
    out: list[GateResult] = []
    single = not per_class or _single(spec)
    for item, classes, found in groups:
        name = gate.id if single else f"{gate.id}[{item}]"
        if not found:
            out.append(_not_evaluated(gate, ctx, name, f"no rows for class(es) {', '.join(classes)}"
                                      + (f" in views {', '.join(map(str, vt))}" if vt else "")))
            continue
        rows = t.filter(np.isin(t["cls"].astype(str), classes))
        fn = _seg_metric_fn(metric, aggregate)
        units, num, den, n_empty = _seg_terms(rows, metric, aggregate)
        notes = [f"{n_empty} row(s) with TP+FP+FN = 0 excluded"] if n_empty else []
        value = float(np.sum(num) / np.sum(den)) if len(units) and np.sum(den) > 0 else None
        d = M.dice(units["tp"], units["fp"], units["fn"]) if len(units) else np.array([])
        j = M.iou(units["tp"], units["fp"], units["fn"]) if len(units) else np.array([])
        details = {"aggregate": aggregate, "classes": classes, "mean_dice": float(np.mean(d)) if len(d) else None,
                   "mean_iou": float(np.mean(j)) if len(j) else None}
        if vt:
            details["view_types"] = list(vt)
        out.append(_result(gate, ctx, name, value, n_patients=_n_pat(units), n_items=len(units),
                           ci=ctx.boot_ratio(units, num, den), notes=notes, details=details,
                           subgroup=(units, fn)))
    return out


def _seg_terms(rows: Table, metric: str, aggregate: str) -> tuple[Table, np.ndarray, np.ndarray, int]:
    tp, fp, fn = rows["tp"], rows["fp"], rows["fn"]
    valid = (tp + fp + fn) > 0
    units = rows.filter(valid)
    tp, fp, fn = units["tp"], units["fp"], units["fn"]
    if aggregate == "pooled":
        num = 2 * tp if metric == "dice" else tp
        den = (2 * tp + fp + fn) if metric == "dice" else (tp + fp + fn)
    elif aggregate == "mean":
        num = np.asarray(M.dice(tp, fp, fn) if metric == "dice" else M.iou(tp, fp, fn), dtype=float).reshape(-1)
        den = np.ones(len(units))
    else:
        raise ConfigError("segmentation aggregate must be 'mean' or 'pooled'")
    return units, np.asarray(num, dtype=float), np.asarray(den, dtype=float), int((~valid).sum())


def _seg_metric_fn(metric: str, aggregate: str) -> Callable[[Table], tuple[float | None, int]]:
    def fn(sub: Table) -> tuple[float | None, int]:
        units, num, den, _ = _seg_terms(sub, metric, aggregate)
        return (float(np.sum(num) / np.sum(den)) if len(units) and np.sum(den) > 0 else None), len(units)
    return fn


@_evaluator("detection")
def _eval_detection(gate: GateDef, ctx: _Context) -> list[GateResult]:
    p = gate.params
    spec = p.get("classes")
    t = ctx.table("detection")
    if t is None:
        return [_not_evaluated(gate, ctx, gate.id, "detection table not provided")]
    items = _expand(spec, sorted(set(t["cls"].tolist())))
    single = _single(spec)
    out = []

    def terms(u: Table) -> _Ratio:
        yt, yp = u["present_true"] == 1, u["present_pred"] == 1
        tp, fp, fn = (yt & yp).astype(float), (~yt & yp).astype(float), (yt & ~yp).astype(float)
        if gate.metric == "f1":
            return _Ratio(u, 2 * tp, 2 * tp + fp + fn)
        if gate.metric == "precision":
            return _Ratio(u, tp, tp + fp)
        if gate.metric == "recall":
            return _Ratio(u, tp, tp + fn)
        raise ConfigError(f"gate {gate.id}: detection metric must be f1, precision or recall")

    for cls, found in items:
        name = _item_name(gate, cls, single)
        if not found:
            out.append(_not_evaluated(gate, ctx, name, f"no detection rows for class {cls!r}"))
            continue
        rows = t.filter(t["cls"] == cls)
        r = terms(rows)
        prf = M.precision_recall_f1(rows["present_true"], rows["present_pred"], positive=1.0)
        details = {k: prf[k] for k in ("precision", "recall", "f1", "tp", "fp", "fn", "support")}
        out.append(_result(gate, ctx, name, r.value, n_patients=_n_pat(rows), n_items=len(rows),
                           ci=ctx.boot_ratio(rows, r.num, r.den), details=details,
                           subgroup=(rows, lambda u: (terms(u).value, len(u)))))
    return out


@_evaluator("fdi")
def _eval_fdi(gate: GateDef, ctx: _Context) -> list[GateResult]:
    t = ctx.table("fdi")
    if t is None:
        return [_not_evaluated(gate, ctx, gate.id, "fdi table not provided")]
    rows = _apply_filter(t, gate.params.get("filter"))
    if len(rows) == 0:
        return [_not_evaluated(gate, ctx, gate.id, f"no fdi rows with filter {gate.params.get('filter')}")]

    def ratio(u: Table) -> _Ratio:
        return _Ratio(u, (u["fdi_pred"] == u["fdi_true"]).astype(float), np.ones(len(u)))

    r = ratio(rows)
    und = int(np.sum(rows["fdi_pred"] == UNDETERMINED))
    notes = [f"{und} undetermined FDI answer(s) counted as errors"] if und else []
    images = len(set(zip(rows["patient_id"].tolist(), rows["image_id"].tolist())))
    return [_result(gate, ctx, gate.id, r.value, n_patients=_n_pat(rows), n_items=len(rows),
                    ci=ctx.boot_ratio(rows, r.num, r.den), notes=notes,
                    details={"n_images": images, "filter": dict(gate.params.get("filter") or {})},
                    subgroup=(rows, lambda u: (ratio(u).value, _n_images(u))))]


# ---------------------------------------------------------------------------------- landmarks

def _landmark_reference(ctx: _Context, landmark_set: str | Sequence[str] | None, names: Any) -> Table | None:
    t = ctx.table("landmarks")
    if t is None:
        return None
    mask = np.ones(len(t), dtype=bool)
    if landmark_set is not None:
        sets = [landmark_set] if isinstance(landmark_set, str) else list(landmark_set)
        mask &= np.isin(t["landmark_set"].astype(str), sets)
    if names is not None:
        pats = [names] if isinstance(names, str) else list(names)
        mask &= np.asarray([any(fnmatch.fnmatchcase(n, pt) for pt in pats) for n in t["name"].tolist()], dtype=bool)
    t = t.filter(mask)
    if len(t) == 0:
        return t
    keys = list(zip(t["patient_id"].tolist(), t["image_id"].tolist(), t["name"].tolist()))
    raters = t["rater_true"].tolist()
    idx = S.select_reference(keys, raters, priority=ctx.priority, exclude=(ctx.model,))
    return t.take(idx)


def _lm_errors(rows: Table) -> np.ndarray:
    return M.radial_errors(rows["x_pred"], rows["y_pred"], rows["x_true"], rows["y_true"])


def _lm_values(rows: Table, unit: str) -> np.ndarray:
    err = _lm_errors(rows)
    if unit == "px_crop":
        return err * rows["crop_scale"]
    if unit == "px_image":
        return err
    if unit == "mm":
        return err * rows["mm_per_px"]
    if unit == "nme":
        return err / rows["norm_px"]
    raise ConfigError(f"landmark unit must be px_crop, px_image, mm or nme, got {unit!r}")


def _n_images(t: Table) -> int:
    return len(set(zip(t["patient_id"].tolist(), t["image_id"].tolist()))) if len(t) else 0


@_evaluator("landmark_mre")
def _eval_landmark_mre(gate: GateDef, ctx: _Context) -> list[GateResult]:
    p = gate.params
    unit = str(p.get("error_unit", "px_crop"))
    rows = _landmark_reference(ctx, p.get("landmark_set"), p.get("names"))
    if rows is None:
        return [_not_evaluated(gate, ctx, gate.id, "landmarks table not provided")]
    if unit == "mm":
        rows = rows.filter(np.isfinite(rows["mm_per_px"]))
    if len(rows) == 0:
        what = "with an in-frame scale reference (mm_per_px)" if unit == "mm" else ""
        return [_not_evaluated(gate, ctx, gate.id, f"no reference landmarks of {p.get('landmark_set')} "
                                                   f"{p.get('names') or ''} {what}".strip())]
    aggregate = str(p.get("aggregate", "pooled"))

    def stat(u: Table) -> tuple[float | None, int]:
        v = _lm_values(u, unit)
        ok = np.isfinite(v)
        if not ok.any():
            return None, _n_images(u)
        if aggregate == "per_point":
            names = u["name"]
            per = [float(np.mean(v[ok & (names == n)])) for n in set(names[ok].tolist())]
            return max(per), _n_images(u)
        return float(np.mean(v[ok])), _n_images(u)

    values = _lm_values(rows, unit)
    ok = np.isfinite(values)
    n_missing = int(np.sum(np.isnan(_lm_errors(rows))))
    value, _ = stat(rows)
    if aggregate == "per_point":
        ci = ctx.boot(rows, lambda u: stat(u)[0])
    else:
        ci = ctx.boot_ratio(rows, np.where(ok, values, 0.0), ok.astype(float))
    per_point = []
    for n in sorted(set(rows["name"].tolist())):
        m = rows["name"] == n
        vm = values[m & ok]
        per_point.append({"name": n, "n": int(m.sum()), "n_missing": int(np.sum(m & ~ok)),
                          "mre": float(np.mean(vm)) if len(vm) else None})
    notes = [f"{n_missing} point(s) without a model prediction excluded from the mean"] if n_missing else []
    details = {"unit": unit, "aggregate": aggregate, "per_point": per_point, "n_images": _n_images(rows)}
    coverage = float(np.mean(~np.isnan(_lm_errors(rows))))
    checks = [Check("prediction_coverage", coverage, "", None, None, False,
                    f"{len(rows) - n_missing}/{len(rows)} reference points have a model prediction (reported only; "
                    "SDR gates count missing points as failures)")]
    return [_result(gate, ctx, gate.id, value, n_patients=_n_pat(rows), n_items=int(ok.sum()), ci=ci,
                    checks=checks, notes=notes, details=details, subgroup=(rows, stat))]


@_evaluator("landmark_sdr")
def _eval_landmark_sdr(gate: GateDef, ctx: _Context) -> list[GateResult]:
    p = gate.params
    radius = float(p["radius_mm"])
    rows = _landmark_reference(ctx, p.get("landmark_set"), p.get("names"))
    if rows is None:
        return [_not_evaluated(gate, ctx, gate.id, "landmarks table not provided")]
    rows = rows.filter(np.isfinite(rows["mm_per_px"]))
    if len(rows) == 0:
        return [_not_evaluated(gate, ctx, gate.id, "no reference landmarks with an in-frame scale (mm_per_px)")]

    def success(u: Table) -> np.ndarray:
        e = _lm_values(u, "mm")
        return (np.where(np.isnan(e), np.inf, e) < radius).astype(float)

    s = success(rows)
    n_missing = int(np.sum(np.isnan(_lm_errors(rows))))
    notes = [f"{n_missing} point(s) without a model prediction counted as failed detections"] if n_missing else []
    return [_result(gate, ctx, gate.id, float(np.mean(s)), n_patients=_n_pat(rows), n_items=len(rows),
                    ci=ctx.boot_ratio(rows, s, np.ones(len(rows))), notes=notes,
                    details={"radius_mm": radius, "n_images": _n_images(rows)},
                    subgroup=(rows, lambda u: (float(np.mean(success(u))) if len(u) else None, _n_images(u))))]


@_evaluator("landmark_width")
def _eval_landmark_width(gate: GateDef, ctx: _Context) -> list[GateResult]:
    p = gate.params
    pairs: Mapping[str, Sequence[str]] = p["pairs"]
    statistic = str(p.get("statistic", "median"))
    q = {"median": 0.5, "p95": 0.95}.get(statistic)
    if q is None:
        raise ConfigError(f"gate {gate.id}: statistic must be median or p95")
    horizontal = str(p.get("distance", "euclidean")) == "horizontal"
    names = sorted({n for pair in pairs.values() for n in pair})
    rows = _landmark_reference(ctx, None, names)
    if rows is None:
        return [_not_evaluated(gate, ctx, gate.id, "landmarks table not provided")]
    pts: dict[tuple[str, str], dict[str, int]] = defaultdict(dict)
    for i, (pid, iid, n) in enumerate(zip(rows["patient_id"].tolist(), rows["image_id"].tolist(),
                                          rows["name"].tolist())):
        pts[(pid, iid)][n] = i
    idx, teeth, errs = [], [], []
    xt, yt, xp, yp = rows["x_true"], rows["y_true"], rows["x_pred"], rows["y_pred"]

    def dist(x: np.ndarray, y: np.ndarray, a: int, b: int) -> float:
        return float(abs(x[a] - x[b])) if horizontal else float(math.hypot(x[a] - x[b], y[a] - y[b]))

    for _image, found in sorted(pts.items()):
        for tooth, (na, nb) in pairs.items():
            if na in found and nb in found:
                a, b = found[na], found[nb]
                w_true = dist(xt, yt, a, b)
                if w_true <= 0:
                    continue
                w_pred = dist(xp, yp, a, b)
                errs.append(abs(w_pred - w_true) / w_true if math.isfinite(w_pred) else math.inf)
                idx.append(a)
                teeth.append(str(tooth))
    if not idx:
        return [_not_evaluated(gate, ctx, gate.id, f"no image with both reference contact points of tooth "
                                                   f"{' or '.join(pairs)} (and a positive reference width)")]
    units = _units("contact_widths", rows, idx, image_id=rows["image_id"][np.asarray(idx)],
                   tooth=np.asarray(teeth, dtype=object), abs_rel_err=np.asarray(errs, dtype=float))

    def stat(u: Table) -> tuple[float | None, int]:
        return (M.quantile(u["abs_rel_err"], q) if len(u) else None), _n_images(u)

    value, _ = stat(units)
    n_inf = int(np.sum(np.isinf(units["abs_rel_err"])))
    notes = [f"{n_inf} width(s) without both predicted points counted as unbounded errors"] if n_inf else []
    per_tooth = [{"tooth": tooth, "n": int(np.sum(units["tooth"] == tooth)),
                  "median": M.quantile(units["abs_rel_err"][units["tooth"] == tooth], 0.5),
                  "p95": M.quantile(units["abs_rel_err"][units["tooth"] == tooth], 0.95)}
                 for tooth in pairs]
    return [_result(gate, ctx, gate.id, value, n_patients=_n_pat(units), n_items=len(units),
                    ci=ctx.boot(units, lambda u: stat(u)[0]), notes=notes,
                    details={"statistic": statistic, "distance": "horizontal" if horizontal else "euclidean",
                             "per_tooth": per_tooth, "pairs": {k: list(v) for k, v in pairs.items()}},
                    subgroup=(units, stat))]


# ---------------------------------------------------------------------------------- continuous parameters

def _continuous_pairs(ctx: _Context, key: str) -> tuple[Table | None, list[str]]:
    """Model-reference pairs of one key (non-posed rows). A pair shares the target
    (patient_id, case_id, image_id) and the unit: a key may come in mm when calibrated and as a
    ratio otherwise, and values in different units are never compared."""
    t = ctx.table("continuous")
    if t is None:
        return None, ["continuous table not provided"]
    rows = t.filter((t["key"] == key) & (t["pose_person"] == ""))
    if len(rows) == 0:
        return rows, []
    targets = list(zip(rows["patient_id"].tolist(), rows["case_id"].tolist(), rows["image_id"].tolist()))
    raters = rows["rater"].tolist()
    model_idx = {targets[i]: i for i, r in enumerate(raters) if r == ctx.model}
    ref_idx = {targets[i]: i for i in S.select_reference(targets, raters, priority=ctx.priority,
                                                          exclude=(ctx.model,)).tolist()}
    common = sorted(set(model_idx) & set(ref_idx))
    both = [k for k in common if rows["unit"][model_idx[k]] == rows["unit"][ref_idx[k]]]
    notes = []
    if len(common) - len(both):
        notes.append(f"{len(common) - len(both)} model/doctor value pair(s) in different units (not paired)")
    if len(model_idx) - len(common):
        notes.append(f"{len(model_idx) - len(common)} model value(s) without a doctor reference (not paired)")
    if len(ref_idx) - len(common):
        notes.append(f"{len(ref_idx) - len(common)} doctor value(s) without a model value (not paired)")
    mi = np.asarray([model_idx[k] for k in both], dtype=np.intp)
    ri = np.asarray([ref_idx[k] for k in both], dtype=np.intp)
    units = _units(f"pairs:{key}", rows, mi, case_id=rows["case_id"][mi], image_id=rows["image_id"][mi],
                   model=rows["value"][mi], ref=rows["value"][ri], unit=rows["unit"][mi],
                   ref_rater=rows["rater"][ri])
    # subgroup values missing on the model row: take them from the reference row
    for c in rows.subgroup_columns:
        merged = np.where(units[c] == "", rows[c][ri], units[c]) if len(mi) else units[c]
        units = units.with_columns(**{c: merged})
    return units, notes


def _icc(u: Table, alpha: float) -> tuple[float, float, float] | None:
    if len(u) < 2:
        return None
    return M.icc_2_1(np.column_stack([u["model"], u["ref"]]), alpha=alpha)


def _loa_abs(u: Table) -> float | None:
    if len(u) < 2:
        return None
    ba = M.bland_altman(u["model"], u["ref"])
    return max(abs(ba["loa_low"]), abs(ba["loa_high"]))


def _keys_present(ctx: _Context, table: str, posed: bool | None = False) -> list[str]:
    t = ctx.table(table)
    if t is None:
        return []
    if table == "continuous" and posed is not None:
        t = t.filter((t["pose_person"] != "") if posed else (t["pose_person"] == ""))
    return sorted(set(t["key"].tolist()))


def _key_specs(spec: Any, present: Sequence[str], default_unit: str | None) -> list[tuple[str, str | None, bool]]:
    """Gate key entries ``key`` or ``key:unit`` (glob patterns allowed) expanded against the
    keys present: ``(key, declared unit or None, found)``. Without ``:unit`` the declared unit
    is the gate's ``value_unit`` (if any)."""
    entries = ["*"] if spec is None else ([spec] if isinstance(spec, str) else list(spec))
    out: list[tuple[str, str | None, bool]] = []
    seen: set[tuple[str, str | None]] = set()
    for entry in entries:
        pattern, _, unit = str(entry).partition(":")
        declared = unit or default_unit or None
        for key, found in _expand([pattern], present):
            if (key, declared) not in seen:
                seen.add((key, declared))
                out.append((key, declared, found))
    return out


def _unit_groups(gate: GateDef, key: str, declared: str | None, units: Table) -> list[tuple[str, str, Table, bool]]:
    """``(result name, unit, pairs, judged)``. With a declared unit the judged result is that
    unit (``id[key]``) and other units are reported only (``id[key:unit]``); without one every
    unit is judged (``id[key]`` when the key has a single unit)."""
    present = sorted(set(units["unit"].tolist()))
    if declared is not None:
        groups = [(f"{gate.id}[{key}]", declared, units.filter(units["unit"] == declared), True)]
        groups += [(f"{gate.id}[{key}:{u}]", u, units.filter(units["unit"] == u), False)
                   for u in present if u != declared]
        return groups
    if len(present) <= 1:
        return [(f"{gate.id}[{key}]", present[0] if present else "", units, True)]
    return [(f"{gate.id}[{key}:{u}]", u, units.filter(units["unit"] == u), True) for u in present]


@_evaluator("continuous_icc")
def _eval_continuous_icc(gate: GateDef, ctx: _Context) -> list[GateResult]:
    p = gate.params
    lower_min = float(p.get("icc_ci_lower", 0.75))
    level = f"{100 * (1 - ctx.alpha):g}%"
    out = []
    for key, declared, found in _key_specs(p.get("keys"), _keys_present(ctx, "continuous"), p.get("value_unit")):
        units, notes = _continuous_pairs(ctx, key) if found else (None, [f"no values for key {key!r}"])
        if units is None or len(units) == 0:
            out.append(_not_evaluated(gate, ctx, f"{gate.id}[{key}]",
                                      "; ".join(notes) or f"no model-doctor pairs for {key}", key=key))
            continue
        for name, unit, g, judged in _unit_groups(gate, key, declared, units):
            if len(g) < 2:
                if judged:
                    out.append(_not_evaluated(gate, ctx, name, f"fewer than 2 model-doctor pairs in {unit} for {key}"
                                              + "".join(f"; {n}" for n in notes), key=key, n_items=len(g)))
                continue
            icc, lo, hi = _icc(g, ctx.alpha) or (None, None, None)
            gnotes = list(notes)
            if not judged:
                gnotes.append(f"values in {unit}: reported only (the gate judges {declared})")
            if not _finite(icc):
                gnotes.append("ICC is undefined: no variance between targets")
            if _n_pat(g) < len(g):
                gnotes.append("several targets per patient: the F-based CI assumes independent targets; "
                              "see the patient-bootstrap CI in the details")
            checks = [Check("icc_ci_lower", _num(lo), ">=", lower_min, _compare(_num(lo), ">=", lower_min), True,
                            f"lower bound of the F-based {level} CI (McGraw & Wong 1996)")]
            boot = ctx.boot(g, lambda u: (_icc(u, ctx.alpha) or (None,))[0])
            details = {"key": key, "unit": unit, "icc_model": "ICC(2,1) absolute agreement, single rater",
                       "bland_altman": M.bland_altman(g["model"], g["ref"]),
                       "bootstrap_ci": list(boot) if boot else None,
                       "reference_raters": sorted(set(g["ref_rater"].tolist()))}
            out.append(_result(gate, ctx, name, icc, key=key, n_patients=_n_pat(g), n_items=len(g),
                               ci=(lo, hi) if _finite(lo) and _finite(hi) else None,
                               ci_method=f"F-based (McGraw & Wong 1996), {level}", checks=checks, notes=gnotes,
                               details=details, required=None if judged else False,
                               subgroup=(g, lambda u: ((_icc(u, ctx.alpha) or (None,))[0], len(u)))))
    return out


@_evaluator("continuous_loa")
def _eval_continuous_loa(gate: GateDef, ctx: _Context) -> list[GateResult]:
    p = gate.params
    want = p.get("value_unit")
    out = []
    for key, declared, found in _key_specs(p.get("keys"), _keys_present(ctx, "continuous"), want):
        units, notes = _continuous_pairs(ctx, key) if found else (None, [f"no values for key {key!r}"])
        if units is None or len(units) == 0:
            out.append(_not_evaluated(gate, ctx, f"{gate.id}[{key}]",
                                      "; ".join(notes) or f"no model-doctor pairs for {key}", key=key))
            continue
        for name, unit, g, judged in _unit_groups(gate, key, declared, units):
            judged = judged and (want is None or unit == want)
            if len(g) < 2:
                if judged:
                    out.append(_not_evaluated(gate, ctx, name, f"fewer than 2 model-doctor pairs in {unit} for {key}"
                                              + "".join(f"; {n}" for n in notes), key=key, n_items=len(g)))
                continue
            details = {"key": key, "unit": unit, "bland_altman": M.bland_altman(g["model"], g["ref"]),
                       "reference_raters": sorted(set(g["ref_rater"].tolist()))}
            if not judged:
                reason = (f"unit is {unit}, the limit is in {want}: limits of agreement reported only"
                          if want and unit != want else f"values in {unit}: reported only")
                res = _result(gate, ctx, name, _loa_abs(g), key=key, n_patients=_n_pat(g), n_items=len(g),
                              ci=ctx.boot(g, _loa_abs), notes=notes + [reason], details=details, required=False,
                              threshold=(None, "reported only"))
                res.checks = [c for c in res.checks if c.rule != "point"]
                res.unit = unit if unit in ("mm", "px", "deg") else ""
                out.append(res)
                continue
            out.append(_result(gate, ctx, name, _loa_abs(g), key=key, n_patients=_n_pat(g), n_items=len(g),
                               ci=ctx.boot(g, _loa_abs), threshold=_threshold(gate, ctx, key, unit=unit),
                               notes=notes, details=details, subgroup=(g, lambda u: (_loa_abs(u), len(u)))))
    return out


@_evaluator("head_pose")
def _eval_head_pose(gate: GateDef, ctx: _Context) -> list[GateResult]:
    p = gate.params
    t = ctx.table("continuous")
    if t is None:
        return [_not_evaluated(gate, ctx, gate.id, "continuous table not provided")]
    keys = [k for k, _unit, found in _key_specs(p.get("keys"), _keys_present(ctx, "continuous", posed=True),
                                                 p.get("value_unit")) if found]
    posed = t.filter((t["pose_person"] != "") & (t["rater"] == ctx.model) & np.isin(t["key"].astype(str), keys))
    notes: list[str] = []
    want_unit = p.get("value_unit")
    if want_unit and len(posed):
        other = posed["unit"] != want_unit
        if other.any():
            notes.append(f"{int(other.sum())} posed value(s) not in {want_unit} left out "
                         f"({', '.join(sorted(set(posed['key'][other].tolist())))})")
            posed = posed.filter(~other)
    if len(posed) == 0:
        return [_not_evaluated(gate, ctx, gate.id, "no posed (head-pose) model values for the configured keys")]
    persons = sorted(set(posed["pose_person"].tolist()))
    yaw, pitch = posed["yaw_deg"], posed["pitch_deg"]
    frontal_mask = (np.abs(yaw) < 1e-9) & (np.abs(pitch) < 1e-9)
    frontal: dict[tuple[str, str], list[float]] = defaultdict(list)
    for i in np.flatnonzero(frontal_mask):
        frontal[(posed["pose_person"][i], posed["key"][i])].append(float(posed["value"][i]))
    if any(len(v) > 1 for v in frontal.values()):
        notes.append("several frontal (0, 0) values for one person and key: their mean is the reference")
    ref = {k: float(np.mean(v)) for k, v in frontal.items()}
    window = (np.abs(yaw) <= float(p.get("yaw_max", 3)) + 1e-9) & (np.abs(pitch) <= float(p.get("pitch_max", 5)) + 1e-9) \
        & ~frontal_mask
    sel = np.flatnonzero(window)
    has_ref = np.asarray([(posed["pose_person"][i], posed["key"][i]) in ref for i in sel], dtype=bool)
    if (~has_ref).any():
        notes.append(f"{int((~has_ref).sum())} posed value(s) without the person's frontal value left out")
    sel = sel[has_ref]
    if len(sel) == 0:
        return [_not_evaluated(gate, ctx, gate.id, "no posed values inside the yaw/pitch window with a frontal reference")]
    fr = np.asarray([ref[(posed["pose_person"][i], posed["key"][i])] for i in sel])
    units = _units("posed", posed, sel, pose_person=posed["pose_person"][sel], key=posed["key"][sel],
                   dev=posed["value"][sel] - fr, ci_lo=posed["ci_lo"][sel], ci_hi=posed["ci_hi"][sel], frontal=fr)
    grid = [-6.0, -3.0, 0.0, 3.0, 6.0]
    expected = {(a, b) for a in grid for b in grid}
    incomplete = []
    for person in persons:
        m = posed["pose_person"] == person
        got = {(float(a), float(b)) for a, b in zip(yaw[m], pitch[m])}
        if not expected <= got:
            incomplete.append(person)
    min_persons = int(p.get("min_persons", 10))
    checks = [Check("min_persons", float(len(persons)), ">=", float(min_persons), len(persons) >= min_persons, True,
                    f"{len(persons)} person(s) in the posed subset")]
    details: dict[str, Any] = {"keys": keys, "n_persons": len(persons),
                               "window": {"yaw_max": p.get("yaw_max", 3), "pitch_max": p.get("pitch_max", 5)},
                               "persons_with_incomplete_grid": incomplete}
    if incomplete:
        notes.append(f"{len(incomplete)} person(s) without the full yaw x pitch grid {{0, +-3, +-6}} (reported only)")
    if gate.metric == "max_abs_dev":
        q = float(p.get("quantile", 1.0))

        def stat(u: Table) -> tuple[float | None, int]:
            return (M.quantile(np.abs(u["dev"]), q) if len(u) else None), len(u)

        value, _ = stat(units)
        per_key = [{"key": k, "n": int(np.sum(units["key"] == k)),
                    "max_abs_dev": float(np.max(np.abs(units["dev"][units["key"] == k])))
                    if np.any(units["key"] == k) else None} for k in keys]
        details.update({"quantile": q, "per_key": per_key,
                        "share_within_limit": float(np.mean(np.abs(units["dev"]) <= (gate.threshold or 0) + EPS))
                        if isinstance(gate.threshold, float) else None})
        return [_result(gate, ctx, gate.id, value, n_patients=_n_pat(units), n_items=len(units),
                        ci=ctx.boot(units, lambda u: stat(u)[0]), checks=checks, notes=notes, details=details,
                        subgroup=(units, stat))]
    if gate.metric == "ci95_coverage":
        has_ci = np.isfinite(units["ci_lo"]) & np.isfinite(units["ci_hi"])
        if (~has_ci).any():
            notes.append(f"{int((~has_ci).sum())} posed value(s) without a predicted CI left out")
        cu = units.filter(has_ci)
        if len(cu) == 0:
            return [_not_evaluated(gate, ctx, gate.id, "posed values carry no predicted CI (ci_lo, ci_hi)")]

        def covered(u: Table) -> np.ndarray:
            return ((u["ci_lo"] <= u["frontal"] + EPS) & (u["frontal"] <= u["ci_hi"] + EPS)).astype(float)

        c = covered(cu)
        return [_result(gate, ctx, gate.id, float(np.mean(c)), n_patients=_n_pat(cu), n_items=len(cu),
                        ci=ctx.boot_ratio(cu, c, np.ones(len(cu))), checks=checks, notes=notes, details=details,
                        subgroup=(cu, lambda u: (float(np.mean(covered(u))) if len(u) else None, len(u))))]
    raise ConfigError(f"gate {gate.id}: head_pose metric must be max_abs_dev or ci95_coverage")


# ---------------------------------------------------------------------------------- categorical parameters

def _categorical_pairs(ctx: _Context, key: str) -> tuple[Table | None, dict[str, Any], list[str]]:
    notes: list[str] = []
    info: dict[str, Any] = {}
    t = ctx.table("categorical")
    if t is not None and np.any(t["key"] == key):
        rows = t.filter(t["key"] == key)
        targets = list(zip(rows["patient_id"].tolist(), rows["case_id"].tolist()))
        raters = rows["rater"].tolist()
        model_idx = {targets[i]: i for i, r in enumerate(raters) if r == ctx.model}
        ref_idx = {targets[i]: i for i in S.select_reference(targets, raters, priority=ctx.priority,
                                                              exclude=(ctx.model,)).tolist()}
        both = sorted(set(model_idx) & set(ref_idx))
        mi = np.asarray([model_idx[k] for k in both], dtype=np.intp)
        ri = np.asarray([ref_idx[k] for k in both], dtype=np.intp)
        units = _units(f"pairs:{key}", rows, mi, case_id=rows["case_id"][mi], model=rows["value"][mi],
                       ref=rows["value"][ri])
        info["source"] = "categorical"
        unpaired = len(model_idx) + len(ref_idx) - 2 * len(both)
        if unpaired:
            notes.append(f"{unpaired} value(s) without a model/doctor counterpart (not paired)")
    else:
        c = ctx.table("classification")
        task = f"category:{key}"
        if c is None or not np.any(c["task"] == task):
            return None, info, [f"no values for key {key!r}"]
        rows = c.filter(c["task"] == task)
        idx = np.arange(len(rows))
        units = _units(f"pairs:{key}", rows, idx, case_id=rows["image_id"], model=rows["y_pred"], ref=rows["y_true"])
        info["source"] = "classification (category task)"
    ref_und = units["ref"] == UNDETERMINED
    if ref_und.any():
        notes.append(f"{int(ref_und.sum())} target(s) with an undetermined reference left out")
        units = units.filter(~ref_und)
    model_und = units["model"] == UNDETERMINED
    info["n_targets"] = len(units)
    info["coverage"] = float(1 - np.mean(model_und)) if len(units) else None
    if model_und.any():
        notes.append(f"{int(model_und.sum())} undetermined model answer(s) left out of kappa "
                     f"(coverage {info['coverage']:.1%})")
    return units.filter(~model_und), info, notes


def _kappa_setup(ctx: _Context, key: str, units: Table, p: Mapping[str, Any]) -> tuple[list[str], str | None]:
    levels = ctx.cfg.ordinal_levels.get(key)
    if levels is not None:
        return list(levels), str(p.get("ordinal_weights", "linear"))
    return sorted(set(units["model"].tolist()) | set(units["ref"].tolist())), None


def _kappa_of(u: Table, labels: list[str], weights: str | None) -> float | None:
    if len(u) == 0:
        return None
    k = M.cohen_kappa(u["model"], u["ref"], weights=weights, labels=labels)
    return k if _finite(k) else None


def _categorical_keys(ctx: _Context) -> list[str]:
    """Keys of the categorical table plus ``category:<key>`` tasks of the classification table."""
    keys = set(_keys_present(ctx, "categorical", posed=None))
    c = ctx.table("classification")
    if c is not None:
        keys |= {tk.split(":", 1)[1] for tk in set(c["task"].tolist()) if tk.startswith("category:")}
    return sorted(keys)


@_evaluator("categorical_kappa")
def _eval_categorical_kappa(gate: GateDef, ctx: _Context) -> list[GateResult]:
    p = gate.params
    rel = p.get("relative")
    present = _categorical_keys(ctx)
    out = []
    for key, found in _expand(p.get("keys"), present):
        name = f"{gate.id}[{key}]"
        units, info, notes = _categorical_pairs(ctx, key) if found else (None, {}, [f"no values for key {key!r}"])
        if units is None or len(units) == 0:
            out.append(_not_evaluated(gate, ctx, name, "; ".join(notes) or "no model-doctor pairs", key=key))
            continue
        labels, weights = _kappa_setup(ctx, key, units, p)
        value = _kappa_of(units, labels, weights)
        if value is None:
            notes = notes + ["kappa is undefined: model and reference used a single identical category"]
        checks: list[Check] = []
        thr, thr_text = _threshold(gate, ctx, key)
        if rel:
            ceil, source = ctx.ceiling(str(rel.get("ceiling", "categorical_kappa")), key, labels=labels,
                                       weights=weights)
            factor = float(rel["factor"])
            limit = factor * ceil if ceil is not None else None
            checks.append(Check("relative_to_inter_expert", value, ">=", limit, _compare(value, ">=", limit), True,
                                f">= {factor:g} x inter-expert kappa {_g(ceil)} ({source})" if ceil is not None
                                else f"inter-expert kappa unavailable ({source})"))
            if limit is not None and thr is not None:
                thr_text = f"{thr_text} and {gate.op} {factor:g} x inter-expert {_g(ceil)} = {_g(limit)}"
            elif thr is not None:
                thr_text = f"{thr_text} and {gate.op} {factor:g} x inter-expert kappa (unavailable)"
        prf = M.per_class_prf(units["ref"], units["model"], labels=labels)
        cm, _ = M.confusion_matrix(units["ref"], units["model"], labels=labels)
        details = {"key": key, "weights": weights or "unweighted", "labels": labels, **info,
                   "per_class": [{"class": c, "support": prf[c]["support"], "sensitivity": prf[c]["recall"],
                                  "specificity": prf[c]["specificity"], "f1": prf[c]["f1"]} for c in labels],
                   "confusion_matrix": {"true_labels": labels, "pred_labels": labels, "matrix": cm.tolist()}}
        def kappa_stat(u: Table, labels: list[str] = labels, weights: str | None = weights) -> tuple[float | None, int]:
            return _kappa_of(u, labels, weights), len(u)

        out.append(_result(gate, ctx, name, value, key=key, n_patients=_n_pat(units), n_items=len(units),
                           ci=ctx.boot(units, lambda u, f=kappa_stat: f(u)[0]), threshold=(thr, thr_text),
                           checks=checks, notes=notes, details=details, subgroup=(units, kappa_stat)))
    return out


@_evaluator("categorical_binary")
def _eval_categorical_binary(gate: GateDef, ctx: _Context) -> list[GateResult]:
    p = gate.params
    negatives = {str(v) for v in p.get("negative_values", ["absent", "none", "no", "0", "false"])}
    present = _categorical_keys(ctx)
    out = []
    for key, found in _expand(p.get("keys"), present):
        name = f"{gate.id}[{key}]"
        units, info, notes = _categorical_pairs(ctx, key) if found else (None, {}, [f"no values for key {key!r}"])
        if units is None or len(units) == 0:
            out.append(_not_evaluated(gate, ctx, name, "; ".join(notes) or "no model-doctor pairs", key=key))
            continue

        def ratio(u: Table) -> _Ratio:
            ref_pos = np.asarray([v not in negatives for v in u["ref"].tolist()], dtype=bool)
            mod_pos = np.asarray([v not in negatives for v in u["model"].tolist()], dtype=bool)
            if gate.metric == "sensitivity":
                sub = u.filter(ref_pos)
                return _Ratio(sub, mod_pos[ref_pos].astype(float), np.ones(len(sub)))
            if gate.metric == "specificity":
                sub = u.filter(~ref_pos)
                return _Ratio(sub, (~mod_pos[~ref_pos]).astype(float), np.ones(len(sub)))
            raise ConfigError(f"gate {gate.id}: metric must be sensitivity or specificity")

        r = ratio(units)
        if len(r.units) == 0:
            out.append(_not_evaluated(gate, ctx, name, f"no {'positive' if gate.metric == 'sensitivity' else 'negative'} "
                                                       f"reference cases for {key}", key=key))
            continue
        out.append(_result(gate, ctx, name, r.value, key=key, n_patients=_n_pat(r.units), n_items=len(r.units),
                           ci=ctx.boot_ratio(r.units, r.num, r.den), notes=notes,
                           details={"key": key, "negative_values": sorted(negatives), **info},
                           subgroup=(units, lambda u: (ratio(u).value, len(ratio(u).units)))))
    return out


# ---------------------------------------------------------------------------------- calibration (scale)

@_evaluator("scale")
def _eval_scale(gate: GateDef, ctx: _Context) -> list[GateResult]:
    p = gate.params
    t = ctx.table("scale")
    if t is None:
        return [_not_evaluated(gate, ctx, gate.id, "scale table not provided")]
    kind = str(p["kind"])
    rows = t.filter(t["kind"] == kind)
    if len(rows) == 0:
        return [_not_evaluated(gate, ctx, gate.id, f"no scale rows of kind {kind}")]
    abs_err = np.abs(rows["scale_pred"] - rows["scale_ref"]) / rows["scale_ref"]
    units = rows.with_columns(abs_rel_err=abs_err)
    metric = gate.metric
    if metric in ("median", "p95"):
        q = 0.5 if metric == "median" else 0.95

        def stat(u: Table) -> tuple[float | None, int]:
            return (M.quantile(u["abs_rel_err"], q) if len(u) else None), len(u)

        return [_result(gate, ctx, gate.id, stat(units)[0], n_patients=_n_pat(units), n_items=len(units),
                        ci=ctx.boot(units, lambda u: stat(u)[0]), details={"kind": kind},
                        subgroup=(units, stat))]
    if metric == "sigma_coverage":
        z = float(p.get("z", 1.96))
        has = np.isfinite(units["rel_sigma"])
        notes = [f"{int((~has).sum())} row(s) without rel_sigma left out"] if (~has).any() else []
        su = units.filter(has)
        if len(su) == 0:
            return [_not_evaluated(gate, ctx, gate.id, f"no rel_sigma values for kind {kind}")]

        def cov(u: Table) -> np.ndarray:
            return (u["abs_rel_err"] <= z * u["rel_sigma"] + EPS).astype(float)

        c = cov(su)
        return [_result(gate, ctx, gate.id, float(np.mean(c)), n_patients=_n_pat(su), n_items=len(su),
                        ci=ctx.boot_ratio(su, c, np.ones(len(su))), notes=notes, details={"kind": kind, "z": z},
                        subgroup=(su, lambda u: (float(np.mean(cov(u))) if len(u) else None, len(u))))]
    raise ConfigError(f"gate {gate.id}: scale metric must be median, p95 or sigma_coverage")


# ---------------------------------------------------------------------------------- registration (v2)

@_evaluator("registration")
def _eval_registration(gate: GateDef, ctx: _Context) -> list[GateResult]:
    p = gate.params
    t = ctx.table("registration")
    if t is None:
        return [_not_evaluated(gate, ctx, gate.id, "registration table not provided")]
    column = str(p["column"])
    rows = t.filter((t["kind"] == str(p["kind"])) & np.isfinite(t[column]))
    if len(rows) == 0:
        return [_not_evaluated(gate, ctx, gate.id, f"no {p['kind']} registration rows with {column}")]
    statistic = str(p.get("statistic", "mean"))
    qs = {"median": 0.5, "p95": 0.95, "max": 1.0}

    def stat(u: Table) -> tuple[float | None, int]:
        if len(u) == 0:
            return None, 0
        v = u[column]
        return (float(np.mean(v)) if statistic == "mean" else M.quantile(v, qs[statistic])), len(u)

    details: dict[str, Any] = {"column": column, "statistic": statistic}
    if column == "iou":
        details["per_fdi"] = [{"fdi": f, "n": int(np.sum(rows["fdi"] == f)), "mean_iou": float(np.mean(rows[column][rows["fdi"] == f]))}
                              for f in sorted(set(rows["fdi"].tolist()), key=lambda s: int(s) if s else 0)]
    return [_result(gate, ctx, gate.id, stat(rows)[0], n_patients=_n_pat(rows), n_items=len(rows),
                    ci=ctx.boot(rows, lambda u: stat(u)[0]), details=details, subgroup=(rows, stat))]


# ---------------------------------------------------------------------------------- abstention

def tune_abstention_thresholds(
    decisions: Table,
    split: str = "val",
    *,
    min_precision: float = 0.95,
    keys: Sequence[str] | None = None,
) -> dict[str, dict[str, Any]]:
    """Per-key confidence threshold with maximum coverage at precision >= ``min_precision``
    on the ``split`` rows of a decisions table. Raises :class:`TestSplitTuningError` for
    ``split="test"``: the frozen test set is never used for tuning."""
    if str(split).strip().lower() == "test":
        raise TestSplitTuningError("abstention thresholds must be tuned on split='val', never on the test split")
    rows = decisions.filter(decisions["split"] == split) if "split" in decisions else decisions
    if "split" in rows and np.any(rows["split"] == "test"):
        raise TestSplitTuningError("tuning rows include the test split")
    out: dict[str, dict[str, Any]] = {}
    for key in (keys if keys is not None else sorted(set(rows["key"].tolist()))):
        r = rows.filter(rows["key"] == key)
        if len(r) == 0:
            continue
        rc = M.risk_coverage(r["confidence"], r["correct"], min_precision, split=split)
        out[key] = {"threshold": rc.threshold, "coverage": rc.coverage, "precision": rc.precision, "n": len(r),
                    "n_patients": _n_pat(r), "split": split, "min_precision": min_precision}
    return out


@_evaluator("abstention")
def _eval_abstention(gate: GateDef, ctx: _Context) -> list[GateResult]:
    p = gate.params
    raw = ctx.raw("decisions")
    if raw is None:
        return [_not_evaluated(gate, ctx, gate.id, "decisions table not provided")]
    min_precision = float(p.get("min_precision", gate.threshold if isinstance(gate.threshold, float) else 0.95))
    cov_min = float(p.get("coverage_min", 0.80))
    min_val = int(p.get("min_val_patients", 20))
    given = ctx.cfg.abstention_thresholds
    if "tuned" not in ctx.abstention:
        if given is not None:
            ctx.abstention.update({"source": "run config", "tuned": {k: {"threshold": v} for k, v in given.items()}})
        else:
            tuned = tune_abstention_thresholds(raw, "val", min_precision=min_precision)
            ctx.abstention.update({"source": "tuned on the validation split", "tuned": tuned,
                                   "n_val_patients": _n_pat(raw.filter(raw["split"] == "val"))})
        if ctx.split == "val":
            ctx.abstention["note"] = "evaluated on the validation split it was tuned on (in-sample, optimistic)"
    tuned = ctx.abstention["tuned"]
    rows = ctx.table("decisions")
    assert rows is not None
    out = []
    for key, found in _expand(p.get("keys"), sorted(set(rows["key"].tolist()))):
        name = f"{gate.id}[{key}]"
        if not found:
            out.append(_not_evaluated(gate, ctx, name, f"no decisions for key {key!r} in split {ctx.split}"))
            continue
        if key not in tuned:
            out.append(_not_evaluated(gate, ctx, name, f"no threshold for {key}: no validation rows and none in the run config"))
            continue
        thr = float(tuned[key]["threshold"])
        r = rows.filter(rows["key"] == key)
        acc = (r["confidence"] >= thr).astype(float)
        corr = r["correct"]
        coverage = float(np.mean(acc))
        precision = float(np.sum(corr * acc) / np.sum(acc)) if acc.sum() else None
        checks = [Check("coverage", coverage, ">=", cov_min, _compare(coverage, ">=", cov_min), True,
                        f"{int(acc.sum())}/{len(r)} answers accepted at confidence >= {_g(thr)}")]
        notes = []
        if ctx.abstention["source"] != "run config":
            n_val = int(tuned[key]["n_patients"])
            checks.append(Check("val_patients", float(n_val), ">=", float(min_val), n_val >= min_val, True,
                                f"threshold tuned on {n_val} validation patient(s)"))
        if ctx.split == "val":
            notes.append(ctx.abstention["note"])
        details = {"key": key, "threshold": thr, "threshold_source": ctx.abstention["source"],
                   "tuning": {k: v for k, v in tuned[key].items() if k != "threshold"},
                   "coverage_ci": list(ctx.boot_ratio(r, acc, np.ones(len(r))) or ()) or None}

        def stat(u: Table, thr: float = thr) -> tuple[float | None, int]:
            a = (u["confidence"] >= thr).astype(float)
            return (float(np.sum(u["correct"] * a) / np.sum(a)) if a.sum() else None), int(a.sum())

        out.append(_result(gate, ctx, name, precision, n_patients=_n_pat(r), n_items=int(acc.sum()),
                           ci=ctx.boot_ratio(r, corr * acc, acc), checks=checks, notes=notes, details=details,
                           subgroup=(r, stat)))
    return out


# ---------------------------------------------------------------------------------- probability calibration

@_evaluator("ece")
def _eval_ece(gate: GateDef, ctx: _Context) -> list[GateResult]:
    p = gate.params
    n_bins = int(p.get("ece_bins", 15))
    t = ctx.table("probabilities")
    source = "probabilities"
    if t is None:
        c = ctx.table("classification")
        if c is None or not np.any(np.isfinite(c["p_pred"])):
            return [_not_evaluated(gate, ctx, gate.id, "probabilities table not provided "
                                                       "(and no p_pred in the classification table)")]
        c = c.filter(np.isfinite(c["p_pred"]) & (c["y_pred"] != UNDETERMINED))
        t = _units("probabilities", c, np.arange(len(c)), task=c["task"], p_pred=c["p_pred"],
                   correct=(c["y_true"] == c["y_pred"]).astype(float))
        source = "classification p_pred"
    out = []
    spec = p.get("tasks")
    for task, found in _expand(spec, sorted(set(t["task"].tolist()))):
        name = f"{gate.id}[{task}]"
        if not found:
            out.append(_not_evaluated(gate, ctx, name, f"no probabilities for task {task!r}"))
            continue
        r = t.filter(t["task"] == task)

        def stat(u: Table) -> tuple[float | None, int]:
            return (M.ece(u["p_pred"], u["correct"], n_bins) if len(u) else None), len(u)

        out.append(_result(gate, ctx, name, stat(r)[0], n_patients=_n_pat(r), n_items=len(r),
                           ci=ctx.boot(r, lambda u: stat(u)[0]),
                           details={"n_bins": n_bins, "source": source,
                                    "reliability": M.reliability_bins(r["p_pred"], r["correct"], n_bins)},
                           subgroup=(r, stat)))
    return out


# ---------------------------------------------------------------------------------- latency

@_evaluator("latency")
def _eval_latency(gate: GateDef, ctx: _Context) -> list[GateResult]:
    p = gate.params
    t = ctx.raw("latency")
    if t is None:
        return [_not_evaluated(gate, ctx, gate.id, "latency table not provided")]
    scenario = str(p["scenario"])
    rows = t.filter(t["scenario"] == scenario)
    if len(rows) == 0:
        return [_not_evaluated(gate, ctx, gate.id, f"no latency rows for scenario {scenario}")]
    q = float(p.get("quantile", 0.95))
    value = M.quantile(rows["seconds"], q)
    checks = []
    target = p.get("target")
    if target is not None:
        checks.append(Check("target", value, "<=", float(target), _compare(value, "<=", float(target)), False,
                            f"target {_g(target)} s (reported only)"))
    units = Table("latency", {"patient_id": np.arange(len(rows)).astype(str).astype(object),
                              "seconds": rows["seconds"]})
    return [_result(gate, ctx, gate.id, value, n_patients=0, n_items=len(rows),
                    ci=ctx.boot(units, lambda u: M.quantile(u["seconds"], q), patient_key=None),
                    ci_method=f"row bootstrap ({ctx.n_boot} replicates; latency runs have no patient)",
                    checks=checks, details={"scenario": scenario, "quantile": q,
                                            "mean": float(np.mean(rows["seconds"])),
                                            "max": float(np.max(rows["seconds"]))})]


# ---------------------------------------------------------------------------------- protocol

def _split_patients(ctx: _Context, split: str) -> dict[str, set[str]]:
    out: dict[str, set[str]] = {}
    for name, t in ctx.tables.items():
        if "split" not in t or "patient_id" not in t:
            continue
        m = t["split"] == split
        if name == "continuous":
            m &= t["pose_person"] == ""
        out[name] = set(t["patient_id"][m].tolist())
    return out


@_evaluator("protocol_patients")
def _eval_protocol_patients(gate: GateDef, ctx: _Context) -> list[GateResult]:
    split = str(gate.params.get("split", "test"))
    if ctx.split != split:
        return [_not_evaluated(gate, ctx, gate.id, f"applies to the {split} split; this run evaluates {ctx.split}")]
    per_table = _split_patients(ctx, split)
    patients = set().union(*per_table.values()) if per_table else set()
    return [_result(gate, ctx, gate.id, float(len(patients)), n_patients=len(patients), n_items=len(patients),
                    details={"per_table": {k: len(v) for k, v in per_table.items()}},
                    notes=["posed (head-pose) persons are not counted"] if "continuous" in per_table else [])]


@_evaluator("protocol_manifest")
def _eval_protocol_manifest(gate: GateDef, ctx: _Context) -> list[GateResult]:
    from . import manifest as _manifest

    if ctx.split != "test":
        return [_not_evaluated(gate, ctx, gate.id, "manifest verification applies to the test split")]
    status = ctx.manifest_status or ctx.cfg.manifest_status
    if status is None:
        if ctx.cfg.frozen_manifest is not None and ctx.cfg.frozen_data_root is not None:
            status = _manifest.verification_status(ctx.cfg.frozen_manifest, ctx.cfg.frozen_data_root)
        else:
            status = {"verified": False, "problems": ["no frozen_test manifest/data_root in the run config"],
                      "manifest": None}
    ctx.manifest_status = status
    problems = list(status.get("problems") or [])
    entries = status.get("entries")
    if entries is not None:
        problems.extend(_manifest.cross_check_tables(entries, ctx.tables, split="test"))
    override = bool(ctx.cfg.allow_unverified_test) and bool(problems)
    notes = []
    if override:
        notes.append("DEVELOPMENT OVERRIDE (--allow-unverified-test): evaluated although the frozen test set "
                     "does not verify")
    elif ctx.cfg.allow_unverified_test:
        notes.append("--allow-unverified-test was given but had no effect: the manifest verified")
    detail = "manifest verified and every test row is in the manifest" if not problems else \
        f"{len(problems)} problem(s): " + "; ".join(problems[:5])
    checks = [Check("manifest", float(len(problems)), "<=", 0.0, not problems, True,
                    detail + (" (development override recorded)" if override else ""))]
    return [_result(gate, ctx, gate.id, float(len(problems)), n_patients=int(status.get("n_patients") or 0),
                    n_items=int(status.get("n_files") or 0), checks=checks, notes=notes,
                    details={"manifest": status.get("manifest"), "fingerprint": status.get("fingerprint"),
                             "problems": problems[:50], "override": override},
                    threshold=(0.0, "<= 0 problems"))]


@_evaluator("protocol_inter_expert")
def _eval_protocol_inter_expert(gate: GateDef, ctx: _Context) -> list[GateResult]:
    p = gate.params
    min_patients = int(p.get("min_patients", 10))
    out = []
    for name in p.get("tables", ["landmarks", "continuous", "categorical"]):
        rname = f"{gate.id}[{name}]"
        t = ctx.table(name)
        if t is None:
            continue
        if name == "landmarks":
            if not np.any(t["rater_true"] != ""):
                out.append(_not_evaluated(gate, ctx, rname, "landmarks carry no rater_true: the inter-expert subset "
                                                            "cannot be checked here"))
                continue
            keys = list(zip(t["patient_id"].tolist(), t["image_id"].tolist(), t["name"].tolist()))
            pairs = S.rater_pairs(keys, t["rater_true"].tolist(), kind="inter", priority=ctx.priority,
                                  exclude=(ctx.model,))
            items = set(zip(t["patient_id"].tolist(), t["image_id"].tolist()))
            double = {keys[i][:2] for i, _ in pairs}
            unit = "images"
            ceilings = ("face_landmarks_mre_px", "profile_landmarks_mre_px")
        else:
            if name == "continuous":
                t = t.filter(t["pose_person"] == "")
                keys = list(zip(t["patient_id"].tolist(), t["case_id"].tolist(), t["image_id"].tolist(),
                                t["key"].tolist()))
                ceilings = ("continuous_loa_abs",)
            else:
                keys = list(zip(t["patient_id"].tolist(), t["case_id"].tolist(), t["key"].tolist()))
                ceilings = ("categorical_kappa",)
            doctor = np.asarray([r != ctx.model for r in t["rater"].tolist()], dtype=bool)
            items = {k for k, d in zip(keys, doctor) if d}
            pairs = S.rater_pairs(keys, t["rater"].tolist(), kind="inter", priority=ctx.priority,
                                  exclude=(ctx.model,))
            double = {keys[i] for i, _ in pairs}
            unit = "targets"
        if not items:
            continue
        if not double and all(c in ctx.cfg.inter_expert for c in ceilings):
            out.append(_not_evaluated(gate, ctx, rname, "no double annotations here; inter-expert values are given "
                                                        "in the run config"))
            continue
        share = len(double) / len(items)
        n_pat = len({k[0] for k in double})
        checks = [Check("patients", float(n_pat), ">=", float(min_patients), n_pat >= min_patients, True,
                        f"{n_pat} patient(s) in the inter-expert subset")]
        out.append(_result(gate, ctx, rname, share, n_patients=n_pat, n_items=len(double), checks=checks,
                           details={"unit": unit, "n_double": len(double), "n_total": len(items)}))
    if not out:
        out.append(_not_evaluated(gate, ctx, gate.id, "no annotation tables with doctor ratings"))
    return out


# --------------------------------------------------------------------------------------
# driver
# --------------------------------------------------------------------------------------

def evaluate(
    tables: Mapping[str, Table],
    run_config: RunConfig | Mapping[str, Any],
    gates: Sequence[GateDef] | None = None,
) -> Evaluation:
    """Evaluate every gate; see :func:`evaluate_all` for the plain result list."""
    cfg = run_config if isinstance(run_config, RunConfig) else RunConfig.from_mapping(run_config)
    if gates is None:
        gates = load_gates(cfg.gates_path or default_gates_path(), cfg.stage)
    ctx = _Context(tables, cfg)
    results: list[GateResult] = []
    for gate in gates:
        try:
            results.extend(_EVALUATORS[gate.type](gate, ctx))
        except ConfigError:
            raise
        except Exception as exc:  # one broken gate must not hide the others
            tb = traceback.format_exc(limit=3)
            results.append(GateResult(
                name=gate.id, component=gate.component, metric=gate.metric, value=None, ci=None, threshold=None,
                passed=None, n_patients=0, n_items=0, notes=[f"internal error: {type(exc).__name__}: {exc}"],
                gate_id=gate.id, title=gate.title, op=gate.op, unit=gate.unit, stage=gate.stage, status="error",
                required=gate.required, details={"traceback": tb},
            ))
    return Evaluation(results=results, ceilings=ctx.ceiling_log, abstention=ctx.abstention, notes=ctx.notes,
                      manifest=ctx.manifest_status)


def evaluate_all(
    tables: Mapping[str, Table],
    run_config: RunConfig | Mapping[str, Any],
    gates: Sequence[GateDef] | None = None,
) -> list[GateResult]:
    """Run all gates of the configured stage on ``tables`` (restricted to the configured split)
    and return one :class:`GateResult` per judged quantity."""
    return evaluate(tables, run_config, gates).results


def summarize(results: Sequence[GateResult]) -> dict[str, Any]:
    """Overall verdict: PASS when every required result passes; FAIL when any fails or errors;
    otherwise INCOMPLETE (something could not be evaluated)."""
    counts = {s: 0 for s in ("pass", "fail", "not_evaluated", "info", "error")}
    for r in results:
        counts[r.status] = counts.get(r.status, 0) + 1
    if counts["fail"] or counts["error"]:
        verdict = "FAIL"
    elif counts["not_evaluated"]:
        verdict = "INCOMPLETE"
    else:
        verdict = "PASS"
    return {"verdict": verdict, **counts, "total": len(results)}
