"""Geometric primitives for lateral-ceph measurements (definitions: docs/primitives.md).

All functions are vectorised: a point is an array of shape (..., 2) holding (x, y) in mm of the
mid-sagittal plane, x forward (towards the face), y up.  A line [P, Q] is directed P -> Q; its normal
is the direction rotated by +90 degrees, so "+" along the normal means "above" for back-to-front
lines and "in front" for top-to-bottom lines.  Degenerate input (zero-length line, parallel lines)
gives NaN, never an exception, so Monte-Carlo batches keep their shape.
"""

from __future__ import annotations

import numpy as np

EPS = 1e-12


def _a(p) -> np.ndarray:
    return np.asarray(p, dtype=float)


def unit(v) -> np.ndarray:
    v = _a(v)
    n = np.linalg.norm(v, axis=-1, keepdims=True)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(n > EPS, v / np.where(n > EPS, n, 1.0), np.nan)


def normal(u) -> np.ndarray:
    """Direction rotated by +90 degrees (counter-clockwise): (-u_y, u_x)."""
    u = _a(u)
    return np.stack([-u[..., 1], u[..., 0]], axis=-1)


def dot(a, b) -> np.ndarray:
    return np.sum(_a(a) * _a(b), axis=-1)


def cross(a, b) -> np.ndarray:
    a, b = _a(a), _a(b)
    return a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]


def norm180(a) -> np.ndarray:
    """Angle in degrees normalised to (-180, 180]."""
    a = np.mod(_a(a) + 180.0, 360.0) - 180.0
    return np.where(a == -180.0, 180.0, a)


def incl(p, q) -> np.ndarray:
    """Inclination of line p -> q in degrees: atan2(u_y, u_x)."""
    d = _a(q) - _a(p)
    out = np.degrees(np.arctan2(d[..., 1], d[..., 0]))
    return np.where(np.linalg.norm(d, axis=-1) > EPS, out, np.nan)


def vec_angle(v1, v2) -> np.ndarray:
    """Unsigned angle between two vectors, 0..180 degrees.  Computed as atan2(|v1×v2|, v1·v2):
    the same value as arccos(û1·û2), but accurate near 0 and 180 degrees."""
    v1, v2 = _a(v1), _a(v2)
    ok = (np.linalg.norm(v1, axis=-1) > EPS) & (np.linalg.norm(v2, axis=-1) > EPS)
    out = np.degrees(np.arctan2(np.abs(cross(v1, v2)), dot(v1, v2)))
    return np.where(ok, out, np.nan)


def angle3(p, q, r) -> np.ndarray:
    """Angle at q between q->p and q->r, 0..180 degrees."""
    q = _a(q)
    return vec_angle(_a(p) - q, _a(r) - q)


def line_angle(p1, q1, p2, q2) -> np.ndarray:
    """norm180(incl(L1) - incl(L2)); + when L2's anterior end is lower than L1's."""
    return norm180(incl(p1, q1) - incl(p2, q2))


def axis_angle(p, q, apex, tip) -> np.ndarray:
    """Angle between the line's posterior ray q - p and the tooth axis tip - apex, 0..180."""
    return vec_angle(_a(q) - _a(p), _a(tip) - _a(apex))


def vector_angle(p1, q1, p2, q2) -> np.ndarray:
    return vec_angle(_a(q1) - _a(p1), _a(q2) - _a(p2))


def line_frame(p, q):
    """(u, n) of the line p -> q."""
    u = unit(_a(q) - _a(p))
    return u, normal(u)


def perpendicular_down_frame(p, q):
    """(u, n) of the perpendicular to p -> q, directed downwards: u = (v_y, -v_x)."""
    v = unit(_a(q) - _a(p))
    u = np.stack([v[..., 1], -v[..., 0]], axis=-1)
    return u, normal(u)


def tilt(u, n, apex, tip) -> np.ndarray:
    """Acute angle between the tooth axis and a line (direction u, normal n), signed:
    + when the tip lies in front of the apex relative to the line (crown forward), for either arch."""
    ax = _a(tip) - _a(apex)
    ok = np.linalg.norm(ax, axis=-1) > EPS
    # arccos(|â·u|) written as atan2(|a×u|, |a·u|) for accuracy near 0 degrees
    mag = np.degrees(np.arctan2(np.abs(cross(ax, u)), np.abs(dot(ax, u))))
    s = np.where(dot(ax, n) >= 0.0, 1.0, -1.0)
    return np.where(ok, mag * s, np.nan)


def dist(p, q) -> np.ndarray:
    return np.linalg.norm(_a(q) - _a(p), axis=-1)


def sdist(x, p, q) -> np.ndarray:
    """Signed distance of x from line p -> q along its +90 degree normal."""
    _, n = line_frame(p, q)
    return dot(_a(x) - _a(p), n)


def proj_dist(x, y, p, q) -> np.ndarray:
    """(x - y) . u — x in front of y along the line direction is positive."""
    u, _ = line_frame(p, q)
    return dot(_a(x) - _a(y), u)


def perp_dist(x, y, p, q) -> np.ndarray:
    """(y - x) . n — y above x (for a back-to-front line) is positive."""
    _, n = line_frame(p, q)
    return dot(_a(y) - _a(x), n)


def signed_supplement(p, q, r) -> np.ndarray:
    """(180 - angle3(p, q, r)) signed by the side of q relative to line p -> r."""
    mag = 180.0 - angle3(p, q, r)
    s = np.where(sdist(q, p, r) >= 0.0, 1.0, -1.0)
    return mag * s


# ---------------------------------------------------------------------------- constructions

def midpoint(p, q) -> np.ndarray:
    return (_a(p) + _a(q)) / 2.0


def intersection(p1, q1, p2, q2) -> np.ndarray:
    """Intersection of the infinite lines p1q1 and p2q2; NaN when (nearly) parallel."""
    p1, q1, p2, q2 = map(_a, (p1, q1, p2, q2))
    r, s = q1 - p1, q2 - p2
    den = cross(r, s)
    ok = np.abs(den) > EPS * np.maximum(1.0, np.linalg.norm(r, axis=-1) * np.linalg.norm(s, axis=-1))
    with np.errstate(invalid="ignore", divide="ignore"):
        t = cross(p2 - p1, s) / np.where(ok, den, 1.0)
    out = p1 + t[..., None] * r
    return np.where(ok[..., None], out, np.nan)


def projection(x, p, q) -> np.ndarray:
    """Orthogonal projection of x onto the infinite line p -> q."""
    u, _ = line_frame(p, q)
    p = _a(p)
    return p + dot(_a(x) - p, u)[..., None] * u


def rotate(points, angle_deg: float, center=(0.0, 0.0)) -> np.ndarray:
    """Rotate points counter-clockwise about center (used by tests and by the FOP jitter)."""
    a = np.radians(angle_deg)
    c, s = np.cos(a), np.sin(a)
    pts = _a(points) - _a(center)
    x, y = pts[..., 0], pts[..., 1]
    return np.stack([c * x - s * y, s * x + c * y], axis=-1) + _a(center)
