"""Small geometry helpers shared by post-processing, analysis and fusion (all in LPS millimetres)."""

from __future__ import annotations

import numpy as np
import SimpleITK as sitk
from scipy import ndimage

from .io import zyx_to_world

# Typical mesio-distal crown widths (mm) by FDI position 1..8, used for arch-order numbering
TYPICAL_MD = {"upper": {1: 8.6, 2: 6.6, 3: 7.6, 4: 7.0, 5: 6.6, 6: 10.2, 7: 9.2, 8: 8.6},
              "lower": {1: 5.4, 2: 5.9, 3: 6.9, 4: 7.0, 5: 7.1, 6: 11.0, 7: 10.4, 8: 10.0}}
# Typical whole-tooth volumes (mm3), rough, for sanity checks and numbering cues
TYPICAL_VOLUME = {1: 450, 2: 350, 3: 500, 4: 450, 5: 420, 6: 900, 7: 800, 8: 700}


def unit(v) -> np.ndarray:
    v = np.asarray(v, dtype=float)
    n = np.linalg.norm(v)
    return v / n if n > 0 else v


def mask_points(mask: np.ndarray, img: sitk.Image, max_points: int | None = None,
                offset_zyx=(0, 0, 0)) -> np.ndarray:
    """World (LPS mm) coordinates of the voxel centres of a (z, y, x) mask."""
    idx = np.argwhere(mask)
    if max_points and len(idx) > max_points:
        idx = idx[:: len(idx) // max_points + 1]
    return zyx_to_world(img, idx + np.asarray(offset_zyx))


def bbox_slices(mask: np.ndarray, pad: int = 0):
    sl = ndimage.find_objects(mask.astype(np.uint8))
    if not sl or sl[0] is None:
        return None
    return tuple(slice(max(0, s.start - pad), min(n, s.stop + pad)) for s, n in zip(sl[0], mask.shape))


def fit_plane(points: np.ndarray, iters: int = 5, trim: float = 2.0):
    """Least-squares plane, re-fitted after dropping points further than ``trim`` mm.
    Returns (point on plane, unit normal)."""
    P = np.asarray(points, dtype=float)
    keep = np.ones(len(P), dtype=bool)
    c, n = P.mean(0), np.array([0, 0, 1.0])
    for _ in range(iters):
        if keep.sum() < 3:
            break
        c = P[keep].mean(0)
        _, _, vt = np.linalg.svd(P[keep] - c, full_matrices=False)
        n = vt[-1]
        d = np.abs((P - c) @ n)
        new = d <= max(trim, np.percentile(d, 60))
        if new.sum() >= 3 and (new == keep).all():
            break
        keep = new if new.sum() >= 3 else keep
    return c, unit(n)


def principal_axes(points: np.ndarray):
    """Centroid, eigenvalues (descending) and eigenvectors (columns) of a point cloud."""
    c = points.mean(0)
    cov = np.cov((points - c).T)
    w, v = np.linalg.eigh(cov)
    order = np.argsort(w)[::-1]
    return c, w[order], v[:, order]


def orthonormal_frame(normal, forward_hint):
    """(e1, e2, n): e2 = forward hint projected into the plane, e1 = e2 x n."""
    n = unit(normal)
    f = np.asarray(forward_hint, dtype=float)
    f = unit(f - n * (f @ n))
    e1 = unit(np.cross(f, n))
    return e1, f, n


class Arch:
    """Parabola y' = a x'^2 + b x' + c in a 2-D frame of the occlusal plane, with arc length."""

    def __init__(self, xy: np.ndarray, weights=None):
        xy = np.asarray(xy, dtype=float)
        if len(xy) < 3:
            raise ValueError("need at least 3 points for an arch")
        w = None if weights is None else np.sqrt(np.asarray(weights, dtype=float))
        A = np.c_[xy[:, 0] ** 2, xy[:, 0], np.ones(len(xy))]
        if w is not None:
            coef, *_ = np.linalg.lstsq(A * w[:, None], xy[:, 1] * w, rcond=None)
        else:
            coef, *_ = np.linalg.lstsq(A, xy[:, 1], rcond=None)
        self.a, self.b, self.c = coef
        self.x0 = -self.b / (2 * self.a) if abs(self.a) > 1e-9 else float(np.mean(xy[:, 0]))
        span = max(60.0, np.ptp(xy[:, 0]) * 1.5)
        self.xs = np.linspace(self.x0 - span, self.x0 + span, 6001)
        self.ys = self.a * self.xs ** 2 + self.b * self.xs + self.c
        seg = np.hypot(np.diff(self.xs), np.diff(self.ys))
        s = np.concatenate([[0], np.cumsum(seg)])
        self.s = s - np.interp(self.x0, self.xs, s)

    def project(self, xy: np.ndarray):
        """Arc position s (signed, + towards +x) and signed offset (+ = outside the arch)."""
        from scipy.spatial import cKDTree

        xy = np.atleast_2d(np.asarray(xy, dtype=float))
        tree = cKDTree(np.c_[self.xs, self.ys])
        d, i = tree.query(xy)
        curve_y = self.a * xy[:, 0] ** 2 + self.b * xy[:, 0] + self.c
        # the arch opens towards +y' (posterior); "outside" = in front of / around the curve
        inside = xy[:, 1] > curve_y if self.a > 0 else xy[:, 1] < curve_y
        return self.s[i], np.where(inside, -d, d)

    def tangent(self, s: float) -> np.ndarray:
        x = np.interp(s, self.s, self.xs)
        return unit([1.0, 2 * self.a * x + self.b])

    def point(self, s: float) -> np.ndarray:
        x = np.interp(s, self.s, self.xs)
        return np.array([x, self.a * x ** 2 + self.b * x + self.c])


def distance_map_mm(mask: np.ndarray, spacing_zyx) -> np.ndarray:
    """Distance (mm) of every voxel to the mask (0 inside)."""
    return ndimage.distance_transform_edt(~mask, sampling=spacing_zyx)


def sample_volume(arr: np.ndarray, img: sitk.Image, pts_world: np.ndarray, order: int = 1,
                  cval: float = 0.0) -> np.ndarray:
    """Trilinear (order 1) sampling of a (z, y, x) array at world points."""
    from .io import world_to_zyx

    zyx = world_to_zyx(img, pts_world)
    return ndimage.map_coordinates(arr, zyx.T, order=order, mode="constant", cval=cval)
