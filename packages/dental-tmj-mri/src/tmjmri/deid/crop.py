"""Box around a temporomandibular joint and exact crops of a volume to it.

Decision 2026-11-03, item 6: a box of about 50 x 50 x 40 mm per joint. The clinician gave the
three sizes without naming the axes; we read them as 50 mm anterior-posterior, 50 mm
superior-inferior and 40 mm left-right (the condyle is narrower medio-laterally than the
fossa-eminence span is long) - our reading, to be confirmed (assumption 20).
The box is axis-aligned in patient coordinates (LPS). Used by:

* the burned-in-text rule (decision 2026-11-03, item 8): text inside the box excludes the
  image, text only outside it keeps the crop to the box;
* the crop path of whole-head data such as IXI (decision 2026-11-01, item 1; 2026-11-03,
  item 6): the box must lie entirely in the volume, otherwise the joint is excluded.

Crops never resample: they take whole voxels, so the voxel grid and the affine stay exact.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..datasets.imageio import corners, patient_to_voxel

# Our reading of "50 x 50 x 40 mm" (see the module docstring): LR, AP, SI in mm.
TMJ_BOX_MM = (40.0, 50.0, 50.0)


@dataclass(frozen=True)
class Box:
    """Axis-aligned box in LPS mm."""

    lo: np.ndarray
    hi: np.ndarray

    def contains(self, pts: np.ndarray) -> np.ndarray:
        p = np.atleast_2d(np.asarray(pts, dtype=float))
        return np.all((p >= self.lo - 1e-6) & (p <= self.hi + 1e-6), axis=1)

    def intersects(self, lo: np.ndarray, hi: np.ndarray) -> bool:
        return bool(np.all(np.asarray(lo) <= self.hi) and np.all(np.asarray(hi) >= self.lo))

    def as_dict(self) -> dict[str, list[float]]:
        return {"lo_lps_mm": [round(float(v), 2) for v in self.lo], "hi_lps_mm": [round(float(v), 2) for v in self.hi]}


def joint_box(center_lps_mm, size_mm=TMJ_BOX_MM) -> Box:
    c = np.asarray(center_lps_mm, dtype=float)
    half = np.asarray(size_mm, dtype=float) / 2.0
    return Box(c - half, c + half)


def box_inside_volume(box: Box, shape: tuple[int, ...], affine: np.ndarray) -> bool:
    """Every corner of the box lies inside the volume (voxel centres -0.5 .. n-0.5)."""
    lo, hi = box.lo, box.hi
    pts = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])])
    ijk = patient_to_voxel(np.asarray(affine, dtype=float), pts)
    dims = np.array(list(shape[:3]) + [1] * (3 - len(shape[:3])), dtype=float)
    return bool(np.all(ijk >= -0.5 - 1e-6) and np.all(ijk <= dims - 0.5 + 1e-6))


def voxel_bounds(box: Box, shape: tuple[int, ...], affine: np.ndarray) -> tuple[tuple[int, int], ...] | None:
    """Index ranges [start, stop) of the voxels whose centres lie in the box, per axis of the
    volume (the box is axis-aligned in LPS, the grid may be oblique: the bounding range of the
    box corners is taken, so the crop contains the whole box)."""
    lo, hi = box.lo, box.hi
    pts = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])])
    ijk = patient_to_voxel(np.asarray(affine, dtype=float), pts)
    dims = list(shape[:3]) + [1] * (3 - len(shape[:3]))
    out = []
    for ax in range(3):
        start = max(0, int(np.floor(ijk[:, ax].min() + 0.5)))
        stop = min(dims[ax], int(np.ceil(ijk[:, ax].max() + 0.5)))
        if stop <= start:
            return None
        out.append((start, stop))
    return tuple(out)


def crop(data: np.ndarray, affine: np.ndarray, bounds: tuple[tuple[int, int], ...]) -> tuple[np.ndarray, np.ndarray]:
    """Exact crop (whole voxels); the affine is shifted to the first kept voxel."""
    a = np.asarray(affine, dtype=float).copy()
    vol = np.asarray(data)
    squeeze = vol.ndim == 2
    if squeeze:
        vol = vol[..., None]
    (i0, i1), (j0, j1), (k0, k1) = bounds
    out = vol[i0:i1, j0:j1, k0:k1, ...]
    a[:3, 3] = a[:3, :3] @ np.array([i0, j0, k0], dtype=float) + a[:3, 3]
    return (out[..., 0] if squeeze else out), a


def extent(shape: tuple[int, ...], affine: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """LPS bounding box of the voxel centres of a volume."""
    pts = corners(shape, affine)
    return pts.min(axis=0), pts.max(axis=0)
