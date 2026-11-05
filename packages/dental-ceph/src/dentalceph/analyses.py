"""Measurement engine: evaluates the YAML analyses (configs/analyses/*.yaml) on landmark coordinates.

Formulas: docs/primitives.md.  Evaluation is vectorised — every point may carry leading batch
dimensions (Monte-Carlo samples), the result then has the same leading shape.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .config import Config
from .geometry import primitives as P


@dataclass
class MeasureValue:
    id: str
    value: np.ndarray | None          # None — not computable (missing points)
    status: str                       # ok | missing | degenerate
    missing: list = field(default_factory=list)
    flags: list = field(default_factory=list)
    substitutions: dict = field(default_factory=dict)


def evaluate_spec(spec: dict, pts: dict) -> np.ndarray:
    """Value of one measurement spec; ``pts`` must contain every point the spec uses."""
    k = spec["kind"]
    g = pts.__getitem__
    if k == "angle3":
        p, q, r = spec["points"]
        return P.angle3(g(p), g(q), g(r))
    if k == "signed_supplement":
        p, q, r = spec["points"]
        return P.signed_supplement(g(p), g(q), g(r))
    if k == "line_angle":
        (a, b), (c, d) = spec["lines"]
        return P.line_angle(g(a), g(b), g(c), g(d)) + float(spec.get("offset_deg", 0.0))
    if k == "axis_angle":
        a, b = spec["line"]
        apex, tip = spec["axis"]
        return P.axis_angle(g(a), g(b), g(apex), g(tip))
    if k == "vector_angle":
        (a, b), (c, d) = spec["vectors"]
        return P.vector_angle(g(a), g(b), g(c), g(d))
    if k == "tilt":
        tooth = spec["tooth"]
        if "line" in spec:
            a, b = spec["line"]
            u, n = P.line_frame(g(a), g(b))
        else:
            a, b = spec["perpendicular_to"]
            u, n = P.perpendicular_down_frame(g(a), g(b))
        return P.tilt(u, n, g(tooth["apex"]), g(tooth["tip"]))
    if k == "dist":
        a, b = spec["points"]
        return P.dist(g(a), g(b))
    if k == "sdist":
        a, b = spec["line"]
        return P.sdist(g(spec["point"]), g(a), g(b))
    if k == "proj_dist":
        x, y = spec["points"]
        a, b = spec["line"]
        return P.proj_dist(g(x), g(y), g(a), g(b))
    if k == "perp_dist":
        x, y = spec["points"]
        a, b = spec["line"]
        return P.perp_dist(g(x), g(y), g(a), g(b))
    if k == "ratio":
        num = evaluate_spec(spec["num"], pts)
        den = evaluate_spec(spec["den"], pts)
        with np.errstate(invalid="ignore", divide="ignore"):
            return np.where(np.abs(den) > P.EPS, 100.0 * num / np.where(np.abs(den) > P.EPS, den, 1.0), np.nan)
    raise ValueError(f"kind {k} is evaluated from other measurements")


def _remap(spec: dict, sub: dict) -> dict:
    """Copy of spec with point codes replaced according to ``sub`` (fallback substitution)."""
    if not sub:
        return spec

    def r(x):
        if isinstance(x, str):
            return sub.get(x, x)
        if isinstance(x, list):
            return [r(v) for v in x]
        if isinstance(x, dict):
            return {k: (v if k in ("kind", "name_uk", "group", "unit", "sign_uk", "note_uk", "fallback_flag")
                        else r(v)) for k, v in x.items() if k != "fallback"}
        return x

    return r(spec)


def evaluate(cfg: Config, points: dict, ids=None) -> dict[str, MeasureValue]:
    """Evaluate measurements (all, or ``ids`` with their dependencies) in dependency order."""
    wanted = None
    if ids is not None:
        wanted = set()
        stack = list(ids)
        while stack:
            m = stack.pop()
            if m not in wanted:
                wanted.add(m)
                stack.extend(cfg.measurements[m].deps)
    out: dict[str, MeasureValue] = {}
    for mid, m in cfg.measurements.items():
        if wanted is not None and mid not in wanted:
            continue
        if m.kind in ("sum", "difference"):
            deps = [out[d] for d in m.deps]
            bad = [d.id for d in deps if d.value is None]
            flags = sorted({f for d in deps for f in d.flags})
            if bad:
                missing = sorted({x for d in deps for x in d.missing})
                out[mid] = MeasureValue(mid, None, "missing", missing, flags + [f"depends_on:{b}" for b in bad])
                continue
            if m.kind == "sum":
                v = sum(d.value for d in deps)
            else:
                v = deps[0].value - deps[1].value
            out[mid] = MeasureValue(mid, v, _status(v), [], flags)
            continue
        sub, flags = {}, []
        for a, b in m.fallback.items():
            if a not in points and b in points:
                sub[a] = b
        if sub:
            flags.append(m.spec["fallback_flag"])
        spec = _remap(m.spec, sub)
        from .config import spec_points

        need = set(spec_points(spec))
        missing = sorted(c for c in need if c not in points)
        if missing:
            out[mid] = MeasureValue(mid, None, "missing", missing, flags, sub)
            continue
        v = np.asarray(evaluate_spec(spec, points), dtype=float)
        out[mid] = MeasureValue(mid, v, _status(v), [], flags, sub)
    return out


def _status(v) -> str:
    v = np.asarray(v)
    return "ok" if v.ndim > 0 or np.isfinite(v) else "degenerate"
