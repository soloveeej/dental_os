"""Unit detection for dental surface meshes (IN-06).

The mesh extent (largest principal extent of the vertices, pose-free) is read under every candidate
unit. Millimetres come first because a size in the arch range cannot be anything else:

1. the mm reading is arch-sized (20-130 mm) -> mm. No other candidate can be arch-sized at the same
   time: the range spans a factor of 6.5, less than the factor 10 to cm and um and 25.4 to inch;
2. the mm reading is crown-sized (3.5-20 mm) -> refuse: the file may be a crown or die scan in mm,
   and rescaling it by 10 or 25.4 would be a guess;
3. otherwise (mm is impossible) -> the single other candidate (cm, inch, um, m) with an arch-sized
   reading; refuse when there is none or there are several (cm and inch differ by only 2.54).
   Metres are not in IN-06's list; they are included because aligner-seg's anonymiser already rescales
   metre files by 1000 (D-27).

Ties are refused, never ranked by typicality: full arches span a wider size ratio than 2.54, and a
tie-break by segmenting under both scales was not reliable on synthetic arches (Phase 1 probe: the
model still finds teeth at 1/2.54 scale with confidence 0.85-0.89). A refusal is recoverable: the
caller declares the unit (``declared``). Every accepted unit other than mm is flagged ``rescaled_units``
(severity review) by the pipeline.

What size alone recovers (true extents 20-130 mm): mm, um and m always; inch below 50.8 mm; cm never
(its mm reading is crown-sized or it ties with inch). Outside that range the result is a refusal, with
one residual: an object smaller than 20 mm stored in cm reads as inch (flagged as rescaled). KNOWN_ISSUES
K-13 records the gap to IN-06 / T-13 (100 % recovery of cm and inch copies).

The bounds come from the brief (section 3: crowns 3.5-13 mm; a full arch 35-75 mm wide, larger with a
palate, vestibule or base, smaller when partial); they are engineering values, not clinical thresholds.
``full_arch_like`` (U shape: the two in-plane extents are comparable) is reported for scene
classification only; it does not decide the unit.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

CANDIDATES = {"mm": 1.0, "cm": 10.0, "inch": 25.4, "um": 0.001, "m": 1000.0}   # m: as the anonymiser (x1000)
ARCH_EXTENT_MM = (20.0, 130.0)     # any arch scan, partial scans included
MIN_DENTAL_MM = 3.5                # the smallest crown in the brief (section 3)
FULL_ARCH_ASPECT = 0.55            # second / first principal extent of a U-shaped arch (scene only)


@dataclass
class UnitDecision:
    unit: str | None          # None = ambiguous or implausible: refuse
    scale_to_mm: float | None
    extent_raw: float
    candidates: dict          # unit -> extent in mm
    reason: str
    full_arch_like: bool = False

    @property
    def rescaled(self) -> bool:
        return self.unit not in (None, "mm")


def principal_extents(V) -> tuple[float, float]:
    """Largest and second-largest extent of the vertices along their principal axes (pose-free)."""
    V = np.asarray(V, dtype=np.float64).reshape(-1, 3)
    if len(V) < 3:
        return 0.0, 0.0
    C = V - V.mean(0)
    S = C[:: max(1, len(C) // 20000)]
    if not np.isfinite(S).all():
        return 0.0, 0.0
    _, _, vt = np.linalg.svd(S, full_matrices=False)
    out = []
    for k in (0, 1):
        lo, hi = np.quantile(C @ vt[k], [0.001, 0.999])
        out.append(float(hi - lo))
    return out[0], out[1]


def principal_extent(V) -> float:
    return principal_extents(V)[0]


def _arch_sized(e: float) -> bool:
    return ARCH_EXTENT_MM[0] <= e <= ARCH_EXTENT_MM[1]


def declared(unit: str, V) -> UnitDecision:
    """The unit stated by the caller (``--units``); checked only for being a known unit."""
    if unit not in CANDIDATES:
        raise ValueError(f"unknown unit {unit!r}; one of {sorted(CANDIDATES)}")
    ext, ext2 = principal_extents(V)
    return UnitDecision(unit, CANDIDATES[unit], ext, {u: ext * s for u, s in CANDIDATES.items()},
                        f"declared by the caller as {unit}", ext > 0 and ext2 / ext >= FULL_ARCH_ASPECT)


def detect_units(V) -> UnitDecision:
    ext, ext2 = principal_extents(V)
    cands = {u: ext * s for u, s in CANDIDATES.items()}
    if not ext > 0:
        return UnitDecision(None, None, ext, cands, "empty or degenerate mesh")
    full = ext2 / ext >= FULL_ARCH_ASPECT
    if _arch_sized(cands["mm"]):
        return UnitDecision("mm", 1.0, ext, cands, f"extent {ext:.1f} mm as mm", full)
    if cands["mm"] >= MIN_DENTAL_MM and cands["mm"] < ARCH_EXTENT_MM[0]:
        return UnitDecision(None, None, ext, cands,
                            f"extent {ext:.1f} as mm is crown-sized (a crown or die scan?) and as another unit "
                            "arch-sized; declare the unit", full)
    others = [u for u in ("cm", "inch", "um", "m") if _arch_sized(cands[u])]
    if len(others) == 1:
        u = others[0]
        return UnitDecision(u, CANDIDATES[u], ext, cands, f"extent {cands[u]:.1f} mm as {u}", full)
    if not others:
        return UnitDecision(None, None, ext, cands, "no candidate unit gives a plausible dental extent", full)
    return UnitDecision(None, None, ext, cands,
                        "ambiguous between " + " and ".join(f"{u} ({cands[u]:.1f} mm)" for u in others)
                        + "; declare the unit", full)
