"""Validation report: ``report.md`` for people and ``report.json`` for machines.

Both carry the overall verdict, every gate result with its checks, confidence interval,
subgroup table and details (confusion matrices, per-class / per-point tables,
Bland-Altman statistics), the inter-expert ceilings and abstention thresholds that were used,
and the provenance of the run (configuration, gates file and input checksums, manifest
fingerprint, seed, bootstrap replicates, software versions). A development override of the
frozen-test verification is shown at the top of both files.
"""
from __future__ import annotations

import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import asdict, is_dataclass
from pathlib import Path
from typing import Any

import numpy as np

from .gates import GateResult, format_value, summarize

__all__ = ["REPORT_FORMAT", "write_report", "render_markdown", "to_jsonable", "format_value"]

REPORT_FORMAT = "photoanalysis/validation-report"
_STATUS = {"pass": "PASS", "fail": "FAIL", "not_evaluated": "NOT EVALUATED", "info": "info", "error": "ERROR"}


def to_jsonable(obj: Any) -> Any:
    """JSON-safe copy: dataclasses and numpy values converted, NaN / infinity -> null, sets
    and tuples -> lists."""
    if is_dataclass(obj) and not isinstance(obj, type):
        return to_jsonable(asdict(obj))
    if isinstance(obj, Mapping):
        return {str(k): to_jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set, frozenset)):
        items = sorted(obj, key=str) if isinstance(obj, (set, frozenset)) else obj
        return [to_jsonable(v) for v in items]
    if isinstance(obj, np.ndarray):
        return [to_jsonable(v) for v in obj.tolist()]
    if isinstance(obj, (np.bool_, bool)):
        return bool(obj)
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (float, np.floating)):
        f = float(obj)
        return f if math.isfinite(f) else None
    if isinstance(obj, Path):
        return str(obj)
    return obj


def _esc(text: Any) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ")


def _table(header: Sequence[str], rows: Sequence[Sequence[Any]]) -> list[str]:
    out = ["| " + " | ".join(_esc(h) for h in header) + " |", "|" + "---|" * len(header)]
    out += ["| " + " | ".join(_esc(c) for c in row) + " |" for row in rows]
    return out


def _ci_text(r: GateResult) -> str:
    if not r.ci:
        return ""
    return f"[{format_value(r.ci[0], r.unit)}, {format_value(r.ci[1], r.unit)}]"


def _check_threshold(c: Any, unit: str) -> str:
    if c.threshold is None:
        return c.op or ""
    return f"{c.op} {format_value(c.threshold, unit if c.rule in ('point', 'subgroup', 'target') else _check_unit(c.rule))}"


def _check_unit(rule: str) -> str:
    return {"cp_upper": "proportion", "coverage": "proportion", "icc_ci_lower": "", "class_support": "count",
            "mirror_pairs": "count", "manifest": "count", "min_persons": "count", "val_patients": "count",
            "patients": "count", "relative_to_inter_expert": "", "sensitivity": "proportion",
            "prediction_coverage": "proportion"}.get(rule, "")


def _check_value(c: Any, unit: str) -> str:
    return format_value(c.value, unit if c.rule in ("point", "subgroup", "target") else _check_unit(c.rule))


def _check_status(c: Any) -> str:
    if not c.required:
        return "info"
    return {True: "pass", False: "FAIL", None: "not evaluated"}[c.passed]


def _detail_lines(details: Mapping[str, Any], unit: str) -> list[str]:
    lines: list[str] = []
    scalars = []
    for key, value in details.items():
        if key == "traceback":
            lines += ["", "```", str(value).rstrip(), "```"]
            continue
        if key == "confusion_matrix" and isinstance(value, Mapping):
            labels, preds, matrix = value["true_labels"], value["pred_labels"], value["matrix"]
            lines += ["", "Confusion matrix (rows: truth, columns: prediction):", ""]
            lines += _table(["truth \\ pred"] + [str(p) for p in preds],
                            [[labels[i]] + [str(v) for v in row] for i, row in enumerate(matrix)])
            continue
        if key == "mutual_confusion" and isinstance(value, Mapping):
            a, b = value["a"], value["b"]
            lines += ["", f"Mutual confusion {a} / {b}: {a} predicted as {b}: {value['a_as_b']}/{value['n_a']}"
                          f" ({format_value(value['rate_a_as_b'], 'proportion')}); {b} predicted as {a}: "
                          f"{value['b_as_a']}/{value['n_b']} ({format_value(value['rate_b_as_a'], 'proportion')})"]
            continue
        if isinstance(value, list) and value and all(isinstance(v, Mapping) for v in value):
            cols = list(dict.fromkeys(k for v in value for k in v))
            lines += ["", f"{key.replace('_', ' ').capitalize()}:", ""]
            lines += _table(cols, [[_fmt_cell(v.get(c)) for c in cols] for v in value])
            continue
        if isinstance(value, Mapping):
            inner = ", ".join(f"{k}={_fmt_cell(v)}" for k, v in value.items())
            scalars.append(f"{key.replace('_', ' ')}: {inner}")
            continue
        scalars.append(f"{key.replace('_', ' ')}: {_fmt_cell(value)}")
    if scalars:
        lines = ["", *[f"- {s}" for s in scalars], *lines]
    return lines


def _fmt_cell(v: Any) -> str:
    if isinstance(v, float):
        return format_value(v)
    if isinstance(v, (list, tuple)):
        return "[" + ", ".join(_fmt_cell(x) for x in v) + "]"
    if v is None:
        return "n/a"
    return str(v)


def render_markdown(results: Sequence[GateResult], meta: Mapping[str, Any]) -> str:
    s = summarize(results)
    lines: list[str] = ["# Photo-analysis validation report", ""]
    manifest = meta.get("manifest") or {}
    if meta.get("allow_unverified_test") and meta.get("split") == "test" and not manifest.get("verified"):
        lines += ["> **DEVELOPMENT OVERRIDE** (`--allow-unverified-test`): the frozen test set was evaluated "
                  "without a verified manifest. This report cannot support a release decision.", ""]
    elif meta.get("allow_unverified_test"):
        lines += ["> `--allow-unverified-test` was given; it had no effect (the manifest verified or the run "
                  "used the validation split).", ""]
    if meta.get("split") == "val":
        lines += ["> Development run on the validation split: not a release decision.", ""]
    lines += [f"**Verdict: {s['verdict']}** - {s['pass']} passed, {s['fail']} failed, {s['error']} errors, "
              f"{s['not_evaluated']} not evaluated, {s['info']} reported only "
              f"(stage {str(meta.get('stage', '')).upper()}, split {meta.get('split', '')})", ""]

    run_rows = [
        ("Run id", meta.get("run_id") or ""),
        ("Generated (UTC)", meta.get("generated_utc", "")),
        ("Stage / split", f"{meta.get('stage', '')} / {meta.get('split', '')}"),
        ("Run config", f"{meta.get('config_path', '')} (sha256 {str(meta.get('config_sha256') or '')[:12]})"),
        ("Gates file", f"{meta.get('gates_path', '')} (sha256 {str(meta.get('gates_sha256') or '')[:12]})"),
        ("Bootstrap", f"{meta.get('n_boot', '')} patient replicates, seed {meta.get('seed', '')}, "
                      f"{100 * (1 - float(meta.get('alpha', 0.05))):g}% percentile interval"),
        ("Frozen test manifest", _manifest_text(manifest, meta)),
        ("Software", ", ".join(f"{k} {v}" for k, v in (meta.get("versions") or {}).items())),
    ]
    if meta.get("description"):
        run_rows.insert(1, ("Description", meta["description"]))
    lines += ["## Run", ""] + _table(["Item", "Value"], run_rows) + [""]

    tables = meta.get("tables") or {}
    if tables:
        lines += ["## Inputs", ""]
        lines += _table(["Table", "Rows", "SHA-256", "Path"],
                        [(n, t.get("rows", ""), str(t.get("sha256") or "")[:16], t.get("path", ""))
                         for n, t in tables.items()]) + [""]

    lines += ["## Summary", ""]
    lines += _table(
        ["Status", "Result", "Component", "Value", "95% CI", "Threshold", "Patients", "Items"],
        [(_STATUS.get(r.status, r.status), r.name, r.component, format_value(r.value, r.unit), _ci_text(r),
          r.threshold_text, r.n_patients, r.n_items) for r in results],
    ) + [""]

    problems = [r for r in results if r.status in ("fail", "error", "not_evaluated")]
    if problems:
        lines += ["## Failed and not evaluated", ""]
        for r in problems:
            failed = r.failed_checks()
            if r.status == "fail" and failed:
                for c in failed:
                    lines.append(f"- **{r.name}** - `{c.rule}`: {_check_value(c, r.unit)} vs "
                                 f"{_check_threshold(c, r.unit)}. {c.detail}".rstrip())
            else:
                lines.append(f"- **{r.name}** - {_STATUS[r.status].lower()}: {'; '.join(r.notes) or 'no detail'}")
        lines.append("")

    hide = [r.name for r in results if r.details.get("ui_action") == "hide in UI"]
    if hide:
        lines += ["## Hide in UI", "", "Classes failing their gate (shown to clinicians only after they pass):", ""]
        lines += [f"- {n}" for n in hide] + [""]

    sub_results = [r for r in results if r.subgroups]
    if sub_results:
        lines += ["## Subgroups", "",
                  "A subgroup with n >= the minimum may not be worse than the overall value by more than the "
                  "relative tolerance (20 % by default); smaller subgroups are listed but not judged.", ""]
        rows = []
        for r in sub_results:
            for g in r.subgroups:
                status = "not judged (n too small)" if not g.judged else ("pass" if g.passed else "FAIL")
                rows.append((r.name, g.column, g.level, g.n, g.n_patients, format_value(g.value, r.unit),
                             format_value(g.overall, r.unit), format_value(g.limit, r.unit), status))
        lines += _table(["Result", "Column", "Level", "n", "Patients", "Value", "Overall", "Limit", "Status"], rows)
        lines.append("")

    ceilings = meta.get("ceilings") or []
    if ceilings:
        lines += ["## Inter-expert ceilings", ""]
        lines += _table(["Ceiling", "Key", "Value", "Source"],
                        [(c.get("ceiling"), c.get("key") or "", format_value(c.get("value")), c.get("source", ""))
                         for c in ceilings]) + [""]

    abst = meta.get("abstention") or {}
    if abst.get("tuned"):
        lines += ["## Abstention thresholds", "", f"Source: {abst.get('source', '')}."
                  + (f" {abst['note']}." if abst.get("note") else ""), ""]
        rows = []
        for key, t in abst["tuned"].items():
            rows.append((key, format_value(t.get("threshold")), format_value(t.get("coverage"), "proportion"),
                         format_value(t.get("precision"), "proportion"), t.get("n", ""), t.get("n_patients", "")))
        lines += _table(["Key", "Threshold", "Coverage (tuning)", "Precision (tuning)", "n", "Patients"], rows)
        lines.append("")

    lines += ["## Details", ""]
    component = None
    for r in results:
        if r.component != component:
            component = r.component
            lines += [f"### {component}", ""]
        lines += [f"#### {r.name} - {_STATUS.get(r.status, r.status)}", ""]
        if r.title:
            lines.append(f"{r.title}.")
        lines.append(f"- metric: {r.metric}; value: {format_value(r.value, r.unit)}"
                     + (f"; 95% CI {_ci_text(r)} ({r.ci_method})" if r.ci else "")
                     + (f"; threshold {r.threshold_text}" if r.threshold_text else ""))
        lines.append(f"- patients: {r.n_patients}; items: {r.n_items}")
        for note in r.notes:
            lines.append(f"- note: {note}")
        if r.checks:
            lines += [""] + _table(["Check", "Value", "Threshold", "Status", "Detail"],
                                   [(c.rule, _check_value(c, r.unit), _check_threshold(c, r.unit), _check_status(c),
                                     c.detail) for c in r.checks])
        lines += _detail_lines(r.details, r.unit)
        lines.append("")

    notes = meta.get("notes") or []
    if notes:
        lines += ["## Notes", ""] + [f"- {n}" for n in notes] + [""]
    return "\n".join(lines).rstrip() + "\n"


def _manifest_text(manifest: Mapping[str, Any], meta: Mapping[str, Any]) -> str:
    if meta.get("split") != "test":
        return "not used (validation split)"
    if not manifest:
        return "NOT VERIFIED"
    state = "verified" if manifest.get("verified") else f"NOT VERIFIED ({len(manifest.get('problems') or [])} problem(s))"
    fp = str(manifest.get("fingerprint") or "")[:16]
    return (f"{state}; {manifest.get('n_files', 0)} files, {manifest.get('n_patients', 0)} patients; "
            f"fingerprint {fp}; {manifest.get('manifest', '')}")


def write_report(results: Sequence[GateResult], out_dir: str | Path, meta: Mapping[str, Any]) -> tuple[Path, Path]:
    """Write ``report.md`` and ``report.json`` into ``out_dir`` and return their paths."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    meta_clean = dict(meta)
    if isinstance(meta_clean.get("manifest"), Mapping):
        meta_clean["manifest"] = {k: v for k, v in meta_clean["manifest"].items() if k != "entries"}
    md_path = out / "report.md"
    json_path = out / "report.json"
    md_path.write_text(render_markdown(results, meta_clean), encoding="utf-8")
    doc = {
        "format": REPORT_FORMAT,
        "format_version": 1,
        "summary": summarize(results),
        "meta": meta_clean,
        "results": [r.to_dict() for r in results],
    }
    json_path.write_text(json.dumps(to_jsonable(doc), indent=2, ensure_ascii=False, allow_nan=False) + "\n",
                         encoding="utf-8")
    return md_path, json_path
