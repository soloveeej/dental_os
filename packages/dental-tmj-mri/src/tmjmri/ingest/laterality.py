"""Joint side (laterality) from tags, descriptions and geometry (docs/adr/0004).

DICOM patient coordinates are LPS: +x points to the patient's LEFT. The absolute sign of x
depends on where the head sits relative to the scanner isocentre, so the module prefers a
RELATIVE comparison: of two joint series (or two slabs in one bilateral series), the one
with the larger x is the left joint. The absolute sign is only a weak fallback.

Any disagreement between strong sources (tag, description, relative geometry) is a side
conflict: the side becomes "unknown" and the study report is blocked (prompt section 5:
a side error is a critical defect). The side is never final until the clinician confirms it.
"""

from __future__ import annotations

from typing import Iterable, Sequence

import numpy as np

# Engineering heuristics (not clinical norms): the two condyles are far apart compared with
# a TMJ slab, so a gap of >= 40 mm between slice centres separates left from right, and an
# absolute |x| below 25 mm is too close to the midline to call a side.
BILATERAL_GAP_MM = 40.0
ABSOLUTE_MARGIN_MM = 25.0
STRONG_METHODS = ("tag", "description", "geometry_relative")


def split_by_gap(xs: Sequence[float], gap_mm: float = BILATERAL_GAP_MM, min_size: int = 1) -> tuple[list[int], list[int]] | None:
    """Indices of the low-x and high-x groups if the largest gap is >= gap_mm."""
    if len(xs) < 2:
        return None
    order = np.argsort(xs)
    sorted_x = np.asarray(xs, dtype=float)[order]
    gaps = np.diff(sorted_x)
    k = int(np.argmax(gaps))
    if gaps[k] < gap_mm:
        return None
    low, high = [int(i) for i in order[: k + 1]], [int(i) for i in order[k + 1:]]
    if len(low) < min_size or len(high) < min_size:
        return None
    return low, high


def absolute_side(x: float | None) -> str | None:
    if x is None:
        return None
    if x > ABSOLUTE_MARGIN_MM:
        return "L"
    if x < -ABSOLUTE_MARGIN_MM:
        return "R"
    return None


def tag_side(laterality: str | None) -> str | None:
    if laterality in ("R", "L"):
        return laterality
    if laterality == "B":
        return "bilateral"
    return None


def resolve(candidates: Iterable[tuple[str, str]], weak: tuple[str, str] | None) -> dict:
    """candidates: (value, method) from strong sources; weak: absolute-geometry fallback."""
    cands = [(v, m) for v, m in candidates if v in ("R", "L", "bilateral")]
    evidence = [f"{m}:{v}" for v, m in cands]
    if weak:
        evidence.append(f"{weak[1]}:{weak[0]}")
    values = {v for v, _ in cands}
    if len(values) > 1:
        return {"value": "unknown", "method": "none", "evidence": evidence, "conflict": True}
    if values:
        value = values.pop()
        method = next(m for m in STRONG_METHODS if any(mm == m for _, mm in cands))
        return {"value": value, "method": method, "evidence": evidence, "conflict": False}
    if weak:
        return {"value": weak[0], "method": "geometry_absolute", "evidence": evidence, "conflict": False}
    return {"value": "unknown", "method": "none", "evidence": evidence, "conflict": False}
