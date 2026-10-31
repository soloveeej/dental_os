"""Reformat a 3D volume onto (oblique) sagittal or coronal slices (docs/plan.md, stage 1).

Some centres acquire a 3D isotropic series in another plane instead of oblique-sagittal and
oblique-coronal 2D series. Prompt section 4.1: oblique-sagittal slices are perpendicular to
the long axis of the condyle, oblique-coronal ones parallel to it. That axis is measured in
stage (а) (condyle landmarks); here it is an input, and no population angle is assumed.
Without it only true sagittal / coronal reformats are possible (`true_sagittal`).

Conventions (as the rest of the package): LPS patient coordinates; array index (i, j, k);
output axis i runs to the image right, j down the image (towards the patient's feet), k
across slices. Sagittal output: image right = anterior. Coronal output: image right = the
patient's left (radiological display). Values are trilinear interpolations; points outside
the source get `fill`.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from ..datasets.imageio import patient_to_voxel

UP = np.array([0.0, 0.0, 1.0])
ANTERIOR = np.array([0.0, -1.0, 0.0])
LEFT = np.array([1.0, 0.0, 0.0])


def _unit(v: np.ndarray) -> np.ndarray:
    v = np.asarray(v, dtype=float)
    n = float(np.linalg.norm(v))
    if n < 1e-9:
        raise ValueError("zero-length direction")
    return v / n


def _project(v: np.ndarray, normal: np.ndarray) -> np.ndarray:
    return _unit(v - float(np.dot(v, normal)) * normal)


def trilinear(volume: np.ndarray, ijk: np.ndarray, fill: float = 0.0) -> np.ndarray:
    """Sample volume at fractional voxel coordinates ijk (..., 3); outside -> fill."""
    vol = np.asarray(volume, dtype=float)
    p = np.asarray(ijk, dtype=float)
    shape = np.array(vol.shape[:3])
    i0 = np.floor(p).astype(int)
    f = p - i0
    out = np.zeros(p.shape[:-1], dtype=float)
    inside = np.all((p >= 0) & (p <= shape - 1), axis=-1)
    for di in (0, 1):
        for dj in (0, 1):
            for dk in (0, 1):
                idx = i0 + np.array([di, dj, dk])
                idx = np.minimum(np.maximum(idx, 0), shape - 1)
                w = ((f[..., 0] if di else 1 - f[..., 0])
                     * (f[..., 1] if dj else 1 - f[..., 1])
                     * (f[..., 2] if dk else 1 - f[..., 2]))
                out += w * vol[idx[..., 0], idx[..., 1], idx[..., 2]]
    out[~inside] = fill
    return out


def reformat(volume: np.ndarray, affine: np.ndarray, *, center: np.ndarray, normal: np.ndarray,
             image_right: np.ndarray, fov_mm: tuple[float, float], pixel_mm: float,
             slice_spacing_mm: float, n_slices: int, slab_mm: float = 0.0, n_sub: int = 5,
             fill: float = 0.0) -> tuple[np.ndarray, np.ndarray, dict[str, Any]]:
    """Resample `volume` (LPS `affine`) onto n_slices parallel planes.

    The image-right direction and the patient's inferior direction are projected into the
    plane (image down); the slice axis completes a right-handed frame, so it equals +/- the
    given normal. A plane without a vertical direction (axial) is refused. slab_mm > 0
    averages n_sub samples across the slab (thick-slice MPR); 0 samples the centre plane only.
    """
    n = _unit(normal)
    right = _project(np.asarray(image_right, dtype=float), n)
    inferior = -UP - float(np.dot(-UP, n)) * n
    inferior = inferior - float(np.dot(inferior, right)) * right
    if float(np.linalg.norm(inferior)) < 1e-6:
        raise ValueError("the plane contains no vertical direction (axial reformat is not supported)")
    down = _unit(inferior)
    slice_dir = _unit(np.cross(right, down))
    w = max(1, int(round(fov_mm[0] / pixel_mm)))
    h = max(1, int(round(fov_mm[1] / pixel_mm)))
    c = np.asarray(center, dtype=float)
    origin = (c - right * pixel_mm * (w - 1) / 2.0 - down * pixel_mm * (h - 1) / 2.0
              - slice_dir * slice_spacing_mm * (n_slices - 1) / 2.0)
    out_aff = np.eye(4)
    out_aff[:3, 0] = right * pixel_mm
    out_aff[:3, 1] = down * pixel_mm
    out_aff[:3, 2] = slice_dir * slice_spacing_mm
    out_aff[:3, 3] = origin
    ii, jj = np.meshgrid(np.arange(w), np.arange(h), indexing="ij")
    offsets = [0.0] if slab_mm <= 0 else list(np.linspace(-slab_mm / 2.0, slab_mm / 2.0, max(2, n_sub)))
    out = np.zeros((w, h, n_slices), dtype=float)
    for k in range(n_slices):
        acc = np.zeros((w, h), dtype=float)
        for off in offsets:
            pts = (origin + slice_dir * (slice_spacing_mm * k + off)
                   + ii[..., None] * right * pixel_mm + jj[..., None] * down * pixel_mm)
            acc += trilinear(volume, patient_to_voxel(affine, pts), fill=fill)
        out[:, :, k] = acc / len(offsets)
    info = {"normal_lps": [round(float(v), 5) for v in slice_dir],
            "image_right_lps": [round(float(v), 5) for v in right],
            "pixel_mm": pixel_mm, "slice_spacing_mm": slice_spacing_mm, "slab_mm": slab_mm,
            "n_slices": n_slices, "fov_mm": list(fov_mm)}
    return out, out_aff, info


def oblique_sagittal(volume, affine, *, center, condyle_axis, **kw):
    """Slices perpendicular to the condyle's long axis (prompt 4.1); image right = anterior."""
    return reformat(volume, affine, center=center, normal=condyle_axis, image_right=ANTERIOR, **kw)


def oblique_coronal(volume, affine, *, center, condyle_axis, **kw):
    """Slices parallel to the condyle's long axis and to the vertical; image right = patient left."""
    axis = _unit(condyle_axis)
    normal = _unit(np.cross(axis, UP))
    right = axis if np.dot(axis, LEFT) >= 0 else -axis
    return reformat(volume, affine, center=center, normal=normal, image_right=right, **kw)


def true_sagittal(volume, affine, *, center, **kw):
    return reformat(volume, affine, center=center, normal=LEFT, image_right=ANTERIOR, **kw)


def true_coronal(volume, affine, *, center, **kw):
    return reformat(volume, affine, center=center, normal=ANTERIOR, image_right=LEFT, **kw)
