"""Unit detection for dental surface meshes (IN-06, G-20; audit P1-06).

The mesh extent (largest principal extent of the vertices, pose-free) is read only under the units that the size
can tell apart without a guess - millimetres, micrometres and metres, a factor of 1000 from each other:

1. the mm reading is arch-sized (20-130 mm) -> mm;
2. the mm reading is crown-sized (3.5-20 mm) -> refuse: the file may be a crown or die scan in mm, or an arch in cm
   or inches, and rescaling it would be a guess;
3. otherwise the um or the m reading, when it is arch-sized (they are 10^6 apart: at most one is) -> that unit;
   anything else -> refuse.

Centimetres and inches are never taken from the size (G-20; T-13: a unit comes from the size only for mm, um and m,
otherwise from the user or the file): they differ by only 2.54, full arches span a wider size ratio than that, and a
small object stored in cm reads as an arch in inches (a 15 mm die in cm, extent 1.5, is 38 mm "in inches"; it was
read so until P1-06). A refusal shows the size under cm and under inch side by side, without choosing; the caller
then states the unit the file was written in (``declared``, ``--units``), which the pipeline flags
``units_declared``. Every accepted unit other than mm is flagged ``rescaled_units``.

Metres are not in IN-06's list; they are included because aligner-seg's anonymiser already rescales metre files by
1000 (D-27).

The bounds come from the brief (section 3: crowns 3.5-13 mm; a full arch 35-75 mm wide, larger with a palate,
vestibule or base, smaller when partial); they are engineering values, not clinical thresholds.
``full_arch_like`` (U shape: the two in-plane extents are comparable) is reported for scene classification only; it
does not decide the unit.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

CANDIDATES = {"mm": 1.0, "cm": 10.0, "inch": 25.4, "um": 0.001, "m": 1000.0}   # m: as the anonymiser (x1000)
FROM_SIZE = ("um", "m")            # besides mm, the units the size tells apart; cm and inch only declared (G-20, P1-06)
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


def _declare(cands: dict) -> str:
    """The end of a refusal: the size under cm and under inch, side by side - never a choice between them."""
    return (f"; read as cm it is {cands['cm']:.1f} mm, as inch {cands['inch']:.1f} mm: declare the unit the file was "
            "written in (--units)")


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
                            f"extent {ext:.1f} as mm is crown-sized (a crown or die scan?)" + _declare(cands), full)
    for u in FROM_SIZE:                       # um and m are 10^6 apart: at most one is arch-sized
        if _arch_sized(cands[u]):
            return UnitDecision(u, CANDIDATES[u], ext, cands, f"extent {cands[u]:.1f} mm as {u}", full)
    return UnitDecision(None, None, ext, cands,
                        f"extent {ext:.1f} is no dental size as mm, um or m" + _declare(cands), full)
