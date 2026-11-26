"""Small geometry helpers shared by post-processing, analysis and fusion (all in LPS millimetres).

No number of its own decides a result: the plane's refit (``plane_fit_refit``) and the arch curve's sampling
(``arch_curve_sampling``) are passed in from ``configs/thresholds.yaml`` (dental-ct audit of 17.11.2026, P1-11); the
typical crown widths of the arch-order numbering are the registry's ``typical_md_width_mm`` (P3-05: no copy here)."""

from __future__ import annotations

import numpy as np
import SimpleITK as sitk
from scipy import ndimage

from .io import zyx_to_world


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


def fit_plane(points: np.ndarray, *, iters: int, trim: float, keep_percentile: float):
    """Least-squares plane, re-fitted at most ``iters`` times keeping the points within ``trim`` mm or the
    ``keep_percentile`` percentile of the distances, whichever is larger (``plane_fit_refit`` and the caller's trim).
    Returns (point on plane, unit normal)."""
    X = np.asarray(points, dtype=float)
    keep = np.ones(len(X), dtype=bool)
    c, n = X.mean(0), np.array([0, 0, 1.0])  # numeric: unit vector
    for _ in range(iters):
        if keep.sum() < 3:  # numeric: a plane needs three points
            break
        c = X[keep].mean(0)
        _, _, vt = np.linalg.svd(X[keep] - c, full_matrices=False)
        n = vt[-1]
        d = np.abs((X - c) @ n)
        new = d <= max(trim, np.percentile(d, keep_percentile))
        if new.sum() >= 3 and (new == keep).all():  # numeric: a plane needs three points
            break
        keep = new if new.sum() >= 3 else keep  # numeric: a plane needs three points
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
    """Parabola y' = a x'^2 + b x' + c in a 2-D frame of the occlusal plane, with arc length.  The curve is sampled
    over ``sampling`` (``arch_curve_sampling``: at least ``min_half_span_mm`` either side of its vertex, or
    ``span_factor`` times the points' spread, in ``samples`` points)."""

    def __init__(self, xy: np.ndarray, weights=None, *, sampling: dict):
        xy = np.asarray(xy, dtype=float)
        if len(xy) < 3:  # numeric: a parabola needs three points
            raise ValueError("need at least 3 points for an arch")
        w = None if weights is None else np.sqrt(np.asarray(weights, dtype=float))
        A = np.c_[xy[:, 0] ** 2, xy[:, 0], np.ones(len(xy))]
        if w is not None:
            coef, *_ = np.linalg.lstsq(A * w[:, None], xy[:, 1] * w, rcond=None)
        else:
            coef, *_ = np.linalg.lstsq(A, xy[:, 1], rcond=None)
        self.a, self.b, self.c = coef
        self.x0 = (-self.b / (2 * self.a)  # numeric: the parabola's vertex (definition)
                   if abs(self.a) > 1e-9 else float(np.mean(xy[:, 0])))
        span = max(float(sampling["min_half_span_mm"]), np.ptp(xy[:, 0]) * float(sampling["span_factor"]))
        self.xs = np.linspace(self.x0 - span, self.x0 + span, int(sampling["samples"]))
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
        return unit([1.0, 2 * self.a * x + self.b])  # numeric: the tangent of the parabola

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
