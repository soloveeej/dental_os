"""Constructed points (configs/landmarks.yaml, section ``computed``) and geometric plausibility checks."""

from __future__ import annotations

import numpy as np

from . import primitives as P


def _refs(construct: dict) -> list[str]:
    op = construct["op"]
    if op == "midpoint":
        return list(construct["points"])
    if op == "intersection":
        return [n for line in construct["lines"] for n in line]
    if op == "projection":
        return [construct["point"], *construct["line"]]
    raise ValueError(f"unknown construct op: {op}")


def construct_order(computed: dict) -> list[str]:
    """Computed point codes in dependency order (a computed point may use another one)."""
    order, state = [], {}

    def visit(code: str, chain: tuple = ()):
        if state.get(code) == "done":
            return
        if state.get(code) == "active":
            raise ValueError(f"cyclic construct: {' -> '.join(chain + (code,))}")
        state[code] = "active"
        for ref in _refs(computed[code]["construct"]):
            if ref in computed:
                visit(ref, chain + (code,))
        state[code] = "done"
        order.append(code)

    for code in computed:
        visit(code)
    return order


def build_computed(points: dict[str, np.ndarray], computed: dict, adjust: dict | None = None) -> dict[str, np.ndarray]:
    """Return a new dict with the computed points added. A computed point whose inputs are missing
    is left out; NaN from degenerate geometry (parallel lines) is kept and reported upstream.

    ``adjust`` maps a computed code to f(points_so_far, value) -> new value, applied right after the
    point is built and before the points that depend on it (used for the FOP PM2 jitter)."""
    out = dict(points)
    adjust = adjust or {}
    for code in construct_order(computed):
        c = computed[code]["construct"]
        refs = _refs(c)
        if any(r not in out for r in refs):
            continue
        op = c["op"]
        if op == "midpoint":
            a, b = c["points"]
            out[code] = P.midpoint(out[a], out[b])
        elif op == "intersection":
            (a, b), (d, e) = c["lines"]
            out[code] = P.intersection(out[a], out[b], out[d], out[e])
        elif op == "projection":
            a, b = c["line"]
            out[code] = P.projection(out[c["point"]], out[a], out[b])
        if code in adjust:
            out[code] = adjust[code](out, out[code])
    return out


# ---------------------------------------------------------------------------- plausibility checks

def gnathion_check(pog, me, gn, lo: float = 0.25, hi: float = 0.75) -> dict:
    """Gn must project onto the chord Pog -> Me within [lo, hi] of its length and lie on the
    convex (anterior-inferior) side of the chord (decision of 30.10)."""
    pog, me, gn = map(np.asarray, (pog, me, gn))
    chord = me - pog
    t = float(P.dot(gn - pog, chord) / max(P.dot(chord, chord), P.EPS))
    side = float(P.sdist(gn, pog, me))
    return {"t": t, "side_mm": side, "ok": bool(lo <= t <= hi and side >= 0.0)}


def gonion_check(ar, rp, me, mt, go) -> dict:
    """Deviation of Go from the bisector of the angle between the tangents Ar-RP and Me-MT,
    and how far inside the tangent corner it lies (positive = inside)."""
    tgo = P.intersection(ar, rp, me, mt)
    if np.any(~np.isfinite(tgo)):
        return {"tGo": None, "deviation_deg": None, "inside_mm": None}
    b = P.unit(P.unit(np.asarray(ar) - tgo) + P.unit(np.asarray(me) - tgo))
    v = np.asarray(go) - tgo
    inside = float(P.dot(v, b))
    dev = float(P.vec_angle(v, b)) if np.linalg.norm(v) > 1e-9 else 0.0
    return {"tGo": [float(tgo[0]), float(tgo[1])], "deviation_deg": dev, "inside_mm": inside}
