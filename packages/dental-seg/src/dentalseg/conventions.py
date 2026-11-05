"""Tooth codes, sides, tooth-frame signs and jaw/mirror mappings (docs/conventions.md).

Single source of truth for the positional mapping is ``alignerseg.fdi`` (the code the models were
trained with). This module adds what dental-seg needs on top of it and never re-derives the
side-to-quadrant table on its own: ``side_table()`` reads ``schemas/side_table.json`` and the test
suite asserts that it agrees with ``alignerseg.fdi``. The table is verified (``conv-1``): CONV-02 passed
on 1709 labelled Teeth3DS+ scans under criterion G-26 and the user set ``verified: true`` (D-16, G-26).

Sign conventions (D-24 + G-18), all for a tooth-local frame z occlusal, y facial, x = y x z:
  translation  + mesial, + buccal/facial, + extrusion
  tip          + when the occlusal/incisal part of the crown moves mesially   (Andrews 1972)
  torque       + when the occlusal/incisal part of the crown moves facially   (Andrews 1972)
  rotation     + when the mesial edge turns facially (mesial-out)             (G-18)
"""

from __future__ import annotations

import json
from functools import lru_cache
from importlib import resources

import numpy as np

from alignerseg import fdi as _fdi

GINGIVA = 0
OBJECT = 99
UNKNOWN = 255
REGIONS = {100: "base", 101: "palate", 102: "soft_tissue", 103: "artifact", 104: "torus_exostosis"}
PERMANENT = tuple(q * 10 + t for q in (1, 2, 3, 4) for t in range(1, 9))
PRIMARY = tuple(q * 10 + t for q in (5, 6, 7, 8) for t in range(1, 6))
SUPERNUMERARY = tuple(200 + c for c in PERMANENT)
TOOTH_CODES = PERMANENT + PRIMARY + SUPERNUMERARY
ALL_CODES = (GINGIVA,) + PERMANENT + PRIMARY + (OBJECT,) + tuple(sorted(REGIONS)) + SUPERNUMERARY + (UNKNOWN,)
_TOOTH_SET = frozenset(TOOTH_CODES)
_ALL_SET = frozenset(ALL_CODES)


@lru_cache(maxsize=1)
def side_table() -> dict:
    """The versioned side-to-quadrant table (``schemas/side_table.json``)."""
    text = resources.files("dentalseg.schemas").joinpath("side_table.json").read_text(encoding="utf-8")
    return json.loads(text)


def is_valid_code(code: int) -> bool:
    return int(code) in _ALL_SET


def is_tooth(code: int) -> bool:
    return int(code) in _TOOTH_SET


def is_primary(code: int) -> bool:
    return int(code) in PRIMARY


def is_supernumerary(code: int) -> bool:
    return int(code) in SUPERNUMERARY


def _require_tooth(code: int) -> int:
    code = int(code)
    if code not in _TOOTH_SET:
        raise ValueError(f"{code} is not a tooth code")
    return code


def site(code: int) -> int:
    """Permanent site of a tooth code: primary 5x->1x, 6x->2x, 7x->3x, 8x->4x; supernumerary 2xx->xx."""
    code = _require_tooth(code)
    if code >= 200:
        return code - 200
    q, t = divmod(code, 10)
    return (q - 4) * 10 + t if q >= 5 else code


def quadrant(code: int) -> int:
    """FDI quadrant (1-8) of a tooth code; a supernumerary takes the quadrant of its nearest position."""
    code = _require_tooth(code)
    return (code - 200) // 10 if code >= 200 else code // 10


def jaw_of(code: int) -> str:
    return "upper" if site(code) // 10 in (1, 2) else "lower"


def dentition(code: int) -> str:
    return "primary" if is_primary(code) else "permanent"


def fdi_designation(code: int) -> int | None:
    """ISO 3950 designation; None for a supernumerary (its record carries ``nearest_fdi``, D-10)."""
    code = _require_tooth(code)
    return None if code >= 200 else code


def nearest_fdi(code: int) -> int | None:
    code = _require_tooth(code)
    return code - 200 if code >= 200 else None


def mesial_direction(code: int) -> str:
    """'+x' if +x of the tooth-local frame points mesially (quadrants 1, 3, 5, 7), else '-x'.

    Derived from the quadrant, never estimated (docs/conventions.md section 6)."""
    return "+x" if quadrant(code) % 2 == 1 else "-x"


def mesial_sign(code: int) -> float:
    return 1.0 if mesial_direction(code) == "+x" else -1.0


def position(code: int, jaw: str) -> int:
    """Positional class 1-16 of a tooth code in ``jaw`` (via alignerseg.fdi, the trained mapping)."""
    jaw = _fdi.normalize_jaw(jaw)
    s = site(code)
    if jaw_of(code) != jaw:
        raise ValueError(f"tooth {code} does not belong to the {jaw} jaw")
    cls = int(_fdi.fdi_to_class(np.array([s]), jaw)[0])
    if not 1 <= cls <= 16:  # pragma: no cover - guarded by jaw_of
        raise ValueError(f"no positional class for {code} in the {jaw} jaw")
    return cls


def permanent_code(position_class: int, jaw: str) -> int:
    """Permanent FDI code of a positional class in ``jaw`` (via alignerseg.fdi.class_to_fdi)."""
    if not 1 <= int(position_class) <= 16:
        raise ValueError(f"positional class must be 1-16, got {position_class}")
    return int(_fdi.class_to_fdi(np.array([int(position_class)]), jaw)[0])


def canonical_side(code: int, jaw: str) -> str:
    """'+x' or '-x': the side of the canonical arch frame on which the tooth lies (positions 1-8 = +x)."""
    return "+x" if position(code, jaw) <= 8 else "-x"


def jaw_swap(code: int) -> int:
    """The code a tooth gets if its scan is mislabelled with the other jaw.

    Exercises the production mapping: the canonical position is read with the true jaw and written
    back with the other jaw. Quadrants map 1<->3 and 2<->4 (CONV-03)."""
    jaw = jaw_of(code)
    other = "lower" if jaw == "upper" else "upper"
    swapped = permanent_code(position(code, jaw), other)
    return _with_tooth_number(code, swapped)


def mirror_code(code: int) -> int:
    """The code of the same tooth in a mirrored (reflected) scan: positions 1-8 <-> 9-16 in the same jaw,
    i.e. quadrants 1<->2, 3<->4 (5<->6, 7<->8 for primary teeth). Used by the equivariance tests."""
    jaw = jaw_of(code)
    p = position(code, jaw)
    mirrored = permanent_code(p + 8 if p <= 8 else p - 8, jaw)
    return _with_tooth_number(code, mirrored)


def _with_tooth_number(original: int, permanent_target: int) -> int:
    """Carry primary/supernumerary status from ``original`` onto the permanent site ``permanent_target``."""
    if original >= 200:
        return permanent_target + 200
    if is_primary(original):
        q, t = divmod(permanent_target, 10)
        return (q + 4) * 10 + t
    return permanent_target


# ---------------------------------------------------------------------------- anatomical signs

def anatomical_translation(delta_tooth_frame, code: int) -> dict:
    """Translation in the tooth-local frame -> mesial / buccal / extrusion (mm, signed)."""
    d = np.asarray(delta_tooth_frame, dtype=np.float64).reshape(3)
    return {"mesial_mm": float(mesial_sign(code) * d[0]), "buccal_mm": float(d[1]), "extrusion_mm": float(d[2])}


def anatomical_rotation(rotvec_deg_tooth_frame, code: int) -> dict:
    """Small rotation given as a rotation vector (axis * angle, degrees) in the tooth-local frame ->
    tip / torque / rotation in degrees with the signs of the module docstring.

    Derivation (right-hand rule, crown tip at +z, facial +y, mesial at x * mesial_sign > 0):
      a turn about +y by a moves the crown tip towards +x  -> tip      = mesial_sign * a_y
      a turn about +x by b moves the crown tip towards -y  -> torque   = -b_x
      a turn about +z by c moves the +x edge towards +y    -> rotation = mesial_sign * c_z
    Valid for small angles; the Phase 3 measurement protocol fixes the decomposition of large ones."""
    w = np.asarray(rotvec_deg_tooth_frame, dtype=np.float64).reshape(3)
    s = mesial_sign(code)
    return {"tip_deg": float(s * w[1]), "torque_deg": float(-w[0]), "rotation_deg": float(s * w[2])}


def describe_rotation(value_deg: float, lang: str = "en") -> str:
    """'+12.0°, mesial edge facial' — the sign always comes with words (G-18)."""
    if lang == "uk":
        words = "мезіальний край вестибулярно" if value_deg > 0 else "мезіальний край орально" if value_deg < 0 else "без ротації"
    else:
        words = "mesial edge facial" if value_deg > 0 else "mesial edge oral" if value_deg < 0 else "no rotation"
    return f"{value_deg:+.1f}°, {words}"
