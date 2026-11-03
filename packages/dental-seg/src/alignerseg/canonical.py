"""Canonical orientation of a single-jaw scan.

Canonical frame (millimetres):
    +z  occlusal direction (crowns point up, for BOTH jaws)
    +y  anterior (towards the incisors)
    +x  = y cross z  (patient's right for the lower jaw, patient's left for the upper jaw)
    origin: on the arch's mirror-symmetry axis, at the centroid of the crown region.

Algorithm
1. Occlusal direction. An open intraoral scan "faces" the scanner, so the area-weighted sum of
   its face normals points to the occlusal side. A printed model with a base is (almost) closed
   and its normals cancel out: then the axis is the main direction of the normal tensor and the
   sign comes from surface roughness at the two ends (cusps and fissures versus a flat base).
   The direction is refined by a plane fit to the highest points.
2. In the occlusal plane, the crown points are mirrored across candidate axes through their
   centroid; the axis with the smallest mirror (chamfer) distance is the sagittal axis.
3. The anterior end is the end of that axis where the arch crosses it (the incisors): the U is
   closed in front and open at the back.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy.spatial import cKDTree

from .geometry import face_normals


@dataclass
class CanonicalFrame:
    R: np.ndarray  # (3, 3) rows = canonical x, y, z axes expressed in source coordinates
    center: np.ndarray  # (3,) source coordinates of the canonical origin
    quality: dict = field(default_factory=dict)

    def apply(self, P: np.ndarray) -> np.ndarray:
        return (np.asarray(P, dtype=np.float64) - self.center) @ self.R.T

    def apply_vectors(self, N: np.ndarray) -> np.ndarray:
        return np.asarray(N, dtype=np.float64) @ self.R.T

    def invert(self, Q: np.ndarray) -> np.ndarray:
        return np.asarray(Q, dtype=np.float64) @ self.R + self.center

    def matrix(self) -> np.ndarray:
        T = np.eye(4)
        T[:3, :3] = self.R
        T[:3, 3] = -self.R @ self.center
        return T


def _mirror_score(uv: np.ndarray, tree: cKDTree, theta: float, offset: float = 0.0) -> float:
    """Mean distance between the points and their mirror image across the line through the
    origin + offset * normal with direction (cos theta, sin theta)."""
    d = np.array([np.cos(theta), np.sin(theta)])
    nrm = np.array([-d[1], d[0]])
    s = uv @ nrm - offset
    mirrored = uv - 2.0 * s[:, None] * nrm[None, :]
    dist, _ = tree.query(mirrored)
    return float(dist.mean())


def _symmetry_axis(uv: np.ndarray, rng: np.random.Generator, n_coarse: int = 1500):
    """Joint search over axis direction and offset: a missing tooth or crowding on one side
    shifts the centroid, so the symmetry axis need not pass through it."""
    coarse_pts = uv if len(uv) <= n_coarse else uv[rng.choice(len(uv), n_coarse, replace=False)]
    tree = cKDTree(coarse_pts)
    best = (np.inf, 0.0, 0.0)
    for t in np.deg2rad(np.arange(0.0, 180.0, 3.0)):
        for o in np.arange(-6.0, 6.0001, 1.0):
            sc = _mirror_score(coarse_pts, tree, t, o)
            if sc < best[0]:
                best = (sc, t, o)
    tree = cKDTree(uv)
    _, t0, o0 = best
    best = (np.inf, t0, o0)
    for t in t0 + np.deg2rad(np.arange(-3.0, 3.0001, 0.25)):
        for o in o0 + np.arange(-1.0, 1.0001, 0.25):
            sc = _mirror_score(uv, tree, t, o)
            if sc < best[0]:
                best = (sc, t, o)
    return float(best[1]), float(best[2]), float(best[0])


OPEN_RATIO = 0.10  # |sum of normals| / sum |normals| above this: an open scan surface


def _surface_samples(V: np.ndarray, F: np.ndarray, n: int, rng: np.random.Generator):
    """Area-uniform random points on the surface with their (unit) face normals."""
    tri = V[F]
    cr = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    dbl = np.linalg.norm(cr, axis=1)
    idx = rng.choice(len(F), size=n, p=dbl / dbl.sum())
    r1 = np.sqrt(rng.random(n))[:, None]
    r2 = rng.random(n)[:, None]
    t = tri[idx]
    pts = (1 - r1) * t[:, 0] + r1 * (1 - r2) * t[:, 1] + r1 * r2 * t[:, 2]
    return pts, cr[idx] / np.maximum(dbl[idx], 1e-12)[:, None]


def _end_roughness(pts: np.ndarray, nrm: np.ndarray, tree: cKDTree, axis: np.ndarray,
                   rng: np.random.Generator, band: float = 0.15, radius: float = 1.5):
    """Median normal variation within ``radius`` mm over the highest and the lowest ``band`` of
    the surface along ``axis``. Crowns (cusps, fissures, incisal edges) are rough; a printed
    model's flat base and the smooth gingiva at a scan's cut edge are not.
    Returns (roughness at the +axis end, roughness at the -axis end)."""
    h = pts @ axis
    out = []
    for sel in (h >= np.quantile(h, 1.0 - band), h <= np.quantile(h, band)):
        q = np.nonzero(sel)[0]
        if len(q) > 2500:
            q = rng.choice(q, 2500, replace=False)
        vals = [1.0 - float(np.linalg.norm(nrm[nb].mean(0)))
                for nb in tree.query_ball_point(pts[q], r=radius) if len(nb) >= 4]
        out.append(float(np.median(vals)) if vals else 0.0)
    return out[0], out[1]


def occlusal_roughness(V: np.ndarray, F: np.ndarray, axis: np.ndarray, rng: np.random.Generator,
                       n: int = 20000) -> tuple[float, float]:
    pts, nrm = _surface_samples(V, F, n, rng)
    return _end_roughness(pts, nrm, cKDTree(pts), np.asarray(axis, dtype=np.float64), rng)


def occlusal_direction(V: np.ndarray, F: np.ndarray, rng: np.random.Generator) -> tuple[np.ndarray, dict]:
    """Unit vector pointing to the occlusal side, before the plane-fit refinement.

    Open scan: the normal sum.
    Closed model: among the principal axes of the surface and the main axis of the normal
    tensor, the one whose two ends differ most in roughness (crowns at one end, base at the
    other); the rough end is occlusal."""
    n = face_normals(V, F, normalize=False)
    s = n.sum(0)
    a = np.linalg.norm(n, axis=1)
    ratio = float(np.linalg.norm(s) / max(a.sum(), 1e-12))
    info = {"normal_ratio": round(ratio, 4)}
    pts, nrm = _surface_samples(V, F, 20000, rng)
    tree = cKDTree(pts)
    eps = 1e-3
    if ratio >= OPEN_RATIO:
        # roughness is only recorded here: soft-tissue flaps at the cut edge of an intraoral scan
        # can be rougher than the crowns, so it must not overrule the normals
        z = s / np.linalg.norm(s)
        up, down = _end_roughness(pts, nrm, tree, z, rng)
        info["occlusal_method"] = "normals"
    else:
        c = pts - pts.mean(0)
        _, pvecs = np.linalg.eigh(c.T @ c)
        u = n / np.maximum(a, 1e-12)[:, None]
        _, tvecs = np.linalg.eigh((u * a[:, None]).T @ u)
        best = None
        for cand in (pvecs[:, 0], pvecs[:, 1], pvecs[:, 2], tvecs[:, -1]):
            r_up, r_down = _end_roughness(pts, nrm, tree, cand, rng)
            contrast = abs(np.log((r_up + eps) / (r_down + eps)))
            if best is None or contrast > best[0]:
                best = (contrast, cand if r_up >= r_down else -cand, max(r_up, r_down), min(r_up, r_down))
        _, z, up, down = best
        info["occlusal_method"] = "base"
        if up < 1.3 * down + eps:
            info["occlusal_uncertain"] = True
    info.update({"roughness_occlusal": round(up, 4), "roughness_opposite": round(down, 4)})
    return z, info


def estimate_frame(V: np.ndarray, F: np.ndarray, crown_frac: float = 0.35,
                   flip_occlusal: bool = False, max_points: int = 20000,
                   n_symmetry_points: int = 3000, seed: int = 0,
                   flip_anterior: bool = False) -> CanonicalFrame:
    """``flip_occlusal`` / ``flip_anterior`` force the opposite occlusal side / anterior end, so a
    caller can evaluate the candidate poses when the cues disagree (dental-seg orientation check)."""
    V = np.asarray(V, dtype=np.float64)
    rng = np.random.default_rng(seed)
    z, quality = occlusal_direction(V, F, rng)
    if flip_occlusal:
        z = -z
    pts = V if len(V) <= max_points else V[rng.choice(len(V), max_points, replace=False)]
    # refine the occlusal direction with a plane through the highest points
    for _ in range(2):
        h = pts @ z
        top = pts[h >= np.quantile(h, 1.0 - crown_frac)]
        c = top - top.mean(0)
        _, vecs = np.linalg.eigh(c.T @ c)
        nz = vecs[:, 0] * np.sign(vecs[:, 0] @ z)
        if nz @ z > np.cos(np.deg2rad(40)):
            z = nz
    h = pts @ z
    top = pts[h >= np.quantile(h, 1.0 - crown_frac)]
    c0 = top.mean(0)
    helper = np.array([1.0, 0.0, 0.0]) if abs(z[0]) < 0.9 else np.array([0.0, 1.0, 0.0])
    e1 = np.cross(z, helper)
    e1 /= np.linalg.norm(e1)
    e2 = np.cross(z, e1)
    uv = np.stack([(top - c0) @ e1, (top - c0) @ e2], 1)
    if len(uv) > n_symmetry_points:
        uv_s = uv[rng.choice(len(uv), n_symmetry_points, replace=False)]
    else:
        uv_s = uv
    theta, offset, sym = _symmetry_axis(uv_s, rng)
    axis = np.array([np.cos(theta), np.sin(theta)])  # sagittal direction (sign unknown yet)
    nrm = np.array([-axis[1], axis[0]])
    along = uv @ axis
    across = uv @ nrm - offset
    strip = np.abs(across) < 4.0
    if strip.sum() < 10:
        strip = np.abs(across) < 8.0
    # independent check: the arch is closed at the incisors and open between the molars, so the
    # end whose points spread less across the axis is anterior (needs no points on the axis)
    lo, hi = np.quantile(along, [0.2, 0.8])
    shape_sign = 1.0 if np.abs(across[along >= hi]).mean() < np.abs(across[along <= lo]).mean() else -1.0
    if strip.sum() >= 10:
        # the arch crosses the sagittal axis only at the incisors -> anterior end
        sign = 1.0 if along[strip].mean() > along.mean() else -1.0
    else:
        sign = shape_sign
        quality.setdefault("warnings", []).append(
            "could not find incisors on the symmetry axis; front taken from the arch shape")
    quality["front_checks_agree"] = bool(sign == shape_sign)
    if flip_anterior:
        sign = -sign
        quality["flipped_anterior"] = True
    if flip_occlusal:
        quality["flipped_occlusal"] = True
    ydir2 = sign * axis
    xdir2 = np.array([ydir2[1], -ydir2[0]])  # rotate -90 deg so that x = y cross z
    yaxis = ydir2[0] * e1 + ydir2[1] * e2
    xaxis = xdir2[0] * e1 + xdir2[1] * e2
    R = np.stack([xaxis, yaxis, z])
    if np.linalg.det(R) < 0:  # safety: keep a proper rotation (cannot happen by construction)
        R[0] = -R[0]
        quality.setdefault("warnings", []).append("frame was left-handed and x was flipped (bug guard)")
    center = c0 + offset * (nrm[0] * e1 + nrm[1] * e2)
    xy = (top - center) @ R[:2].T
    width = float(np.ptp(xy[:, 0]))
    depth = float(np.ptp(xy[:, 1]))
    quality.update({"symmetry_mm": sym, "arch_width": width, "arch_depth": depth,
                    "incisor_strip_points": int(strip.sum())})
    warnings = list(quality.get("warnings", []))
    if quality.get("occlusal_uncertain"):
        warnings.append("occlusal direction uncertain (closed model, crowns and base look alike)")
    if not 30.0 <= width <= 90.0:
        warnings.append(f"unusual arch width {width:.1f} mm (units? partial scan?)")
    if sym > 2.5:
        warnings.append(f"arch is far from symmetric (mirror distance {sym:.1f} mm)")
    quality["warnings"] = warnings
    return CanonicalFrame(R=R, center=center, quality=quality)
