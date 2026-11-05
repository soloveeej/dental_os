"""Sensitivity of each measurement to a 1 mm error of each landmark it uses.

Central finite differences on a tracing (by default the typical phantom): for every landmark the
gradient of the measurement with respect to its position; |gradient| is the change of the value for
a 1 mm shift in the worst direction (linear approximation).
"""

from __future__ import annotations

import math

import numpy as np

from .analyses import evaluate
from .geometry.constructs import build_computed
from .phantoms import typical_tracing

H = 0.01  # mm


def sensitivity(cfg, points: dict | None = None, ids=None) -> dict:
    """measurement id -> list of {landmark, per_mm, direction_deg} sorted by per_mm (desc)."""
    base = {k: np.asarray(v, float) for k, v in (points or typical_tracing()).items()}
    ids = list(ids or cfg.report_measurements("mvp"))
    out = {}
    for mid in ids:
        used = sorted(cfg.computed_closure(cfg.measurement_points(mid, with_fallback=False)) & set(base))
        rows = []
        for code in used:
            grad = []
            for axis in (0, 1):
                vals = []
                for s in (+1, -1):
                    pts = dict(base)
                    d = np.zeros(2)
                    d[axis] = s * H
                    pts[code] = base[code] + d
                    v = evaluate(cfg, build_computed(pts, cfg.computed), [mid])[mid].value
                    vals.append(float(v))
                grad.append((vals[0] - vals[1]) / (2 * H))
            g = math.hypot(*grad)
            rows.append({"landmark": code, "per_mm": g,
                         "direction_deg": math.degrees(math.atan2(grad[1], grad[0])) if g > 1e-12 else None})
        rows.sort(key=lambda r: -r["per_mm"])
        out[mid] = rows
    return out


def markdown_table(cfg, sens: dict, top: int = 3) -> str:
    unit = {"deg": "°", "mm": "мм", "percent": "в. п."}
    lines = ["| Вимір | Од. | Найчутливіші точки: зміна на 1 мм похибки (у найгіршому напрямку) |",
             "| --- | --- | --- |"]
    for mid, rows in sens.items():
        m = cfg.measurements[mid]
        u = unit[m.unit]
        cells = ", ".join(f"{r['landmark']} {r['per_mm']:.2f}" for r in rows[:top] if r["per_mm"] > 1e-9)
        lines.append(f"| {m.name_uk} | {u} | {cells} |")
    return "\n".join(lines)
