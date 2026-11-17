"""2D geometry on normalized images (x right, y down).

Frontal views follow the convention of spec 4.3: the patient's right is on the image left. Directions
"toward the patient's right" are therefore derived from the pupils, never from the image axes.
"""
from __future__ import annotations

import math

import numpy as np


def unit(v: np.ndarray) -> np.ndarray:
    n = float(np.linalg.norm(v))
    if n == 0.0:
        raise ValueError("zero-length vector")
    return np.asarray(v, dtype=float) / n


def patient_right_axis(pu_r: np.ndarray, pu_l: np.ndarray) -> np.ndarray:
    """Unit vector pointing toward the patient's right along the interpupillary line."""
    return unit(np.asarray(pu_r, float) - np.asarray(pu_l, float))


def down_axis(right_axis: np.ndarray) -> np.ndarray:
    """Unit vector perpendicular to `right_axis`, pointing down the face (image y increasing)."""
    r = np.asarray(right_axis, float)
    cand = np.array([-r[1], r[0]])
    return cand if cand[1] >= 0 else -cand


def fit_line(points: np.ndarray, weights: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray]:
    """Weighted total-least-squares line through points (n >= 2). Returns (centroid, unit direction)."""
    pts = np.asarray(points, float)
    if pts.shape[0] < 2:
        raise ValueError("need at least two points")
    w = np.ones(len(pts)) if weights is None else np.asarray(weights, float)
    w = w / w.sum()
    c = (pts * w[:, None]).sum(axis=0)
    d = pts - c
    cov = (d * w[:, None]).T @ d
    vals, vecs = np.linalg.eigh(cov)
    direction = vecs[:, int(np.argmax(vals))]
    if direction[1] < 0:  # orient top -> bottom of the face
        direction = -direction
    return c, unit(direction)


def offset_along(point: np.ndarray, line_point: np.ndarray, line_dir: np.ndarray, axis: np.ndarray) -> float:
    """Signed distance from `line` to `point`, measured along `axis` (solves p = a + t*d + s*axis)."""
    m = np.column_stack([np.asarray(line_dir, float), np.asarray(axis, float)])
    t, s = np.linalg.solve(m, np.asarray(point, float) - np.asarray(line_point, float))
    return float(s)


def signed_angle_deg(v_from: np.ndarray, v_to: np.ndarray) -> float:
    """Angle from v_from to v_to in image coordinates, degrees in (-180, 180]."""
    a = np.asarray(v_from, float)
    b = np.asarray(v_to, float)
    return math.degrees(math.atan2(a[0] * b[1] - a[1] * b[0], a[0] * b[0] + a[1] * b[1]))


def tilt_deg(right_point: np.ndarray, left_point: np.ndarray, right_axis: np.ndarray) -> float:
    """Tilt of the segment left_point -> right_point against `right_axis`; + when the patient's right
    end is lower (spec 4.3: cant '+' = patient's right side lower)."""
    v = np.asarray(right_point, float) - np.asarray(left_point, float)
    e1 = unit(right_axis)
    e2 = down_axis(e1)
    return math.degrees(math.atan2(float(v @ e2), float(v @ e1)))


def project(point: np.ndarray, origin: np.ndarray, axis: np.ndarray) -> float:
    return float((np.asarray(point, float) - np.asarray(origin, float)) @ unit(axis))


def distance(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.linalg.norm(np.asarray(a, float) - np.asarray(b, float)))


def mask_bbox(mask: np.ndarray) -> tuple[float, float, float, float]:
    ys, xs = np.nonzero(mask)
    if len(xs) == 0:
        return (0.0, 0.0, 0.0, 0.0)
    return (float(xs.min()), float(ys.min()), float(xs.max() - xs.min() + 1), float(ys.max() - ys.min() + 1))


def mask_polygon(mask: np.ndarray, max_points: int = 200) -> list[list[float]]:
    """Outer contour of the largest connected component (OpenCV), simplified to <= max_points."""
    import cv2

    m = np.ascontiguousarray(mask.astype(np.uint8))
    contours, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return []
    c = max(contours, key=cv2.contourArea)
    eps = 0.5
    while len(c) > max_points:
        c = cv2.approxPolyDP(c, eps, True)
        eps *= 1.5
    return [[float(p[0][0]), float(p[0][1])] for p in c]


def rle_encode(mask: np.ndarray) -> dict:
    """Uncompressed run-length encoding, column-major, starting with a run of zeros (COCO order).
    `counts` is a space-separated string of run lengths."""
    flat = np.asarray(mask, bool).flatten(order="F")
    runs: list[int] = []
    current, count = False, 0
    for v in flat:
        if v == current:
            count += 1
        else:
            runs.append(count)
            current, count = v, 1
    runs.append(count)
    return {"type": "rle", "size": [int(mask.shape[0]), int(mask.shape[1])], "counts": " ".join(map(str, runs))}


def rle_decode(rle: dict) -> np.ndarray:
    h, w = rle["size"]
    flat = np.zeros(h * w, dtype=bool)
    pos, value = 0, False
    for run in map(int, rle["counts"].split()):
        flat[pos:pos + run] = value
        pos += run
        value = not value
    return flat.reshape((h, w), order="F")
