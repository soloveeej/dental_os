"""Mirroring of image-space annotations (used when the case-level parity decision says `mirrored`).

On a mirrored photo every detector labels points by where they appear, so after flipping the image
back each label must also swap sides: `_r` <-> `_l`, and FDI-coded names swap quadrants 1 <-> 2 and
3 <-> 4 (ie_13 <-> ie_23, cp_12_11 <-> cp_21_22; cp_11_21, um_*, lm_* keep their names).
"""
from __future__ import annotations

import re

import numpy as np

from .types import Landmark, Mask

_QUAD_SWAP = {"1": "2", "2": "1", "3": "4", "4": "3", "5": "6", "6": "5", "7": "8", "8": "7"}
_TOOTH = re.compile(r"(?<![0-9])([1-8])([1-8])(?![0-9])")


def mirror_name(name: str) -> str:
    parts = name.split("_")
    if "r" in parts[1:] or "l" in parts[1:]:  # side tokens anywhere after the stem: pu_r, go_s_l, ir_r_lat
        return "_".join([parts[0]] + [{"r": "l", "l": "r"}.get(x, x) for x in parts[1:]])
    swapped = _TOOTH.sub(lambda m: _QUAD_SWAP[m.group(1)] + m.group(2), name)
    if swapped.startswith("cp_"):  # keep contacts ordered from the patient's right: cp_21_22 not cp_22_21
        parts = swapped.split("_")
        if len(parts) == 3:
            a, b = parts[1], parts[2]
            if _side_rank(a) > _side_rank(b):
                swapped = f"cp_{b}_{a}"
    return swapped


def _side_rank(tooth: str) -> int:
    """Order teeth from the patient's right to left across the arch (17 ... 11, 21 ... 27)."""
    q, i = int(tooth[0]), int(tooth[1])
    right = q in (1, 4, 5, 8)
    return -i if right else i


def mirror_landmarks(landmarks: dict[str, Landmark], width: int) -> dict[str, Landmark]:
    out: dict[str, Landmark] = {}
    for name, lm in landmarks.items():
        new = mirror_name(name)
        out[new] = Landmark(new, (width - 1) - lm.x, lm.y, lm.confidence, lm.sigma_px, lm.visibility, lm.source)
    return out


def mirror_masks(masks: list[Mask]) -> list[Mask]:
    out = []
    for m in masks:
        fdi = int(mirror_name(str(m.fdi))) if m.fdi is not None else None
        out.append(Mask(m.segment_id, m.cls, np.ascontiguousarray(m.mask[:, ::-1]), m.confidence, fdi,
                        m.fdi_confidence, m.source))
    return out


def flip_matrix(width: int) -> np.ndarray:
    m = np.eye(3)
    m[0, 0] = -1.0
    m[0, 2] = width - 1
    return m
