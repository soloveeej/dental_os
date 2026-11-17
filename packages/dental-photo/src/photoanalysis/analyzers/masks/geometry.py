"""Points read off semantic masks (lip borders) for the frontal parameters.

A border point is found by walking along a line (usually the face's down axis through a dental point)
and taking the last / first pixel inside the mask. It is returned as a `Landmark` with the boundary
sigma from conventions.yaml, so the Monte Carlo treats it like any other point.
"""
from __future__ import annotations

import numpy as np

from ...core.types import Landmark, Mask


def _walk(mask: np.ndarray, point: np.ndarray, direction: np.ndarray, t_min: float, t_max: float,
          step: float = 0.5) -> tuple[np.ndarray, np.ndarray]:
    t = np.arange(t_min, t_max + step, step)
    pts = np.asarray(point, float)[None, :] + t[:, None] * np.asarray(direction, float)[None, :]
    xi = np.round(pts[:, 0]).astype(int)
    yi = np.round(pts[:, 1]).astype(int)
    h, w = mask.shape
    ok = (xi >= 0) & (xi < w) & (yi >= 0) & (yi < h)
    inside = np.zeros(len(t), bool)
    inside[ok] = mask[yi[ok], xi[ok]]
    return t, inside


def last_inside(mask: np.ndarray, point: np.ndarray, direction: np.ndarray, t_min: float, t_max: float) -> float | None:
    """Largest t in [t_min, t_max] with point + t*direction inside the mask (e.g. the lower border of the
    upper lip when walking down the face)."""
    t, inside = _walk(mask, point, direction, t_min, t_max)
    return float(t[inside].max()) if inside.any() else None


def first_inside(mask: np.ndarray, point: np.ndarray, direction: np.ndarray, t_min: float, t_max: float) -> float | None:
    """Smallest t with the point inside the mask (e.g. the upper border of the lower lip)."""
    t, inside = _walk(mask, point, direction, t_min, t_max)
    return float(t[inside].min()) if inside.any() else None


def border_landmark(mask: Mask, point: np.ndarray, down: np.ndarray, reach_px: float, which: str, name: str,
                    sigma_px: float) -> Landmark | None:
    """Lip border on the line through `point` along `down`.

    which = "upper_lip_lower": lowest pixel of the upper-lip mask; "lower_lip_upper": highest pixel of the
    lower-lip mask. `reach_px` bounds the search on both sides of the point."""
    if which == "upper_lip_lower":
        t = last_inside(mask.mask, point, down, -reach_px, reach_px)
    elif which == "lower_lip_upper":
        t = first_inside(mask.mask, point, down, -reach_px, reach_px)
    else:  # pragma: no cover - programming error
        raise ValueError(which)
    if t is None:
        return None
    p = np.asarray(point, float) + t * np.asarray(down, float)
    return Landmark(name, float(p[0]), float(p[1]), confidence=mask.confidence, sigma_px=sigma_px,
                    visibility="visible", source="doctor" if mask.source == "doctor" else "model")
