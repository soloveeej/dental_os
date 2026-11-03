"""FDI tooth numbering <-> model class indices.

The model predicts *positional* classes in the canonical frame (see ``canonical.py``):

    0        gingiva
    1..8     teeth on the +x side of the canonical frame (1 = central incisor ... 8 = third molar)
    9..16    teeth on the -x side (9 = central incisor ... 16 = third molar)

Canonical frame: +z occlusal (crowns point up), +y anterior, x = y cross z.
For the lower jaw +x is the patient's right (FDI quadrant 4); for the upper jaw it is the
patient's left (quadrant 2). The jaw must therefore be known to convert classes to FDI.
"""

from __future__ import annotations

import numpy as np

NUM_CLASSES = 17
GINGIVA = 0
IGNORE = -1
# A construction the technician marks in the labeler ("конструкція": a removable denture with its
# artificial teeth, base, framework and clasps; healing abutments, scan bodies): one code outside
# FDI. fdi_to_class maps it to IGNORE (it is no tooth position), so training learns neither tooth
# nor gingiva there, and evaluate.score_scan leaves it out of the scores.
PROSTHESIS = 99
JAWS = ("upper", "lower")

_POS_SIDE_QUADRANT = {"lower": 4, "upper": 2}
_NEG_SIDE_QUADRANT = {"lower": 3, "upper": 1}
# deciduous quadrant -> permanent quadrant on the same side
_DECIDUOUS_TO_PERMANENT = {5: 1, 6: 2, 7: 3, 8: 4}

_JAW_ALIASES = {
    "upper": "upper", "maxilla": "upper", "maxillary": "upper", "max": "upper", "u": "upper",
    "lower": "lower", "mandible": "lower", "mandibular": "lower", "mand": "lower", "l": "lower",
}

# 17 well separated colours (index = class). Used for viewing and for the colour based
# correction round trip (labels -> coloured PLY -> MeshLab painting -> labels).
PALETTE = np.array(
    [
        (255, 192, 203),  # 0 gingiva (pink)
        (31, 119, 180), (255, 127, 14), (44, 160, 44), (214, 39, 40),
        (148, 103, 189), (140, 86, 75), (0, 0, 128), (127, 127, 127),
        (188, 189, 34), (23, 190, 207), (128, 0, 0), (0, 128, 0),
        (255, 215, 0), (0, 255, 255), (255, 0, 255), (75, 0, 130),
    ],
    dtype=np.uint8,
)


def normalize_jaw(jaw: str) -> str:
    key = str(jaw).strip().lower()
    if key not in _JAW_ALIASES:
        raise ValueError(f"unknown jaw {jaw!r}; expected 'upper' or 'lower'")
    return _JAW_ALIASES[key]


def fdi_to_class(fdi, jaw: str, deciduous: str = "ignore") -> np.ndarray:
    """Map FDI labels (0 = gingiva) to positional classes.

    Teeth that do not belong to ``jaw`` and unknown codes map to ``IGNORE``.
    ``deciduous``: 'ignore' -> IGNORE, 'position' -> class of the permanent tooth position.
    """
    jaw = normalize_jaw(jaw)
    fdi = np.asarray(fdi, dtype=np.int64)
    quadrant = fdi // 10
    tooth = fdi % 10
    if deciduous == "position":
        for dq, pq in _DECIDUOUS_TO_PERMANENT.items():
            quadrant = np.where(quadrant == dq, pq, quadrant)
    elif deciduous != "ignore":
        raise ValueError("deciduous must be 'ignore' or 'position'")
    cls = np.full(fdi.shape, IGNORE, dtype=np.int64)
    cls[fdi == 0] = GINGIVA
    valid = (tooth >= 1) & (tooth <= 8)
    pos = valid & (quadrant == _POS_SIDE_QUADRANT[jaw])
    neg = valid & (quadrant == _NEG_SIDE_QUADRANT[jaw])
    cls[pos] = tooth[pos]
    cls[neg] = 8 + tooth[neg]
    return cls


def class_to_fdi(cls, jaw: str) -> np.ndarray:
    """Inverse of :func:`fdi_to_class`; gingiva and IGNORE map to 0."""
    jaw = normalize_jaw(jaw)
    cls = np.asarray(cls, dtype=np.int64)
    out = np.zeros(cls.shape, dtype=np.int64)
    pos = (cls >= 1) & (cls <= 8)
    neg = (cls >= 9) & (cls <= 16)
    out[pos] = _POS_SIDE_QUADRANT[jaw] * 10 + cls[pos]
    out[neg] = _NEG_SIDE_QUADRANT[jaw] * 10 + (cls[neg] - 8)
    return out


def arch_index(cls) -> np.ndarray:
    """Position along the arch from the +x distal end (0) to the -x distal end (15).

    Class 8 (third molar, +x) -> 0, class 1 -> 7, class 9 -> 8, class 16 -> 15.
    Gingiva / ignore -> -1.
    """
    cls = np.asarray(cls, dtype=np.int64)
    out = np.full(cls.shape, -1, dtype=np.int64)
    pos = (cls >= 1) & (cls <= 8)
    neg = (cls >= 9) & (cls <= 16)
    out[pos] = 8 - cls[pos]
    out[neg] = cls[neg] - 1
    return out


def tooth_name(fdi: int) -> str:
    names = {1: "central incisor", 2: "lateral incisor", 3: "canine", 4: "first premolar",
             5: "second premolar", 6: "first molar", 7: "second molar", 8: "third molar"}
    return names.get(int(fdi) % 10, "?") if fdi else "gingiva"


def colors_for_classes(cls) -> np.ndarray:
    cls = np.asarray(cls, dtype=np.int64)
    safe = np.clip(cls, 0, NUM_CLASSES - 1)
    col = PALETTE[safe].copy()
    col[cls < 0] = (60, 60, 60)
    return col


def classes_from_colors(colors: np.ndarray) -> np.ndarray:
    """Snap RGB colours (painted in MeshLab) to the nearest palette entry -> class."""
    c = np.asarray(colors, dtype=np.float64)[:, :3]
    d = ((c[:, None, :] - PALETTE[None, :, :].astype(np.float64)) ** 2).sum(-1)
    return d.argmin(1).astype(np.int64)
