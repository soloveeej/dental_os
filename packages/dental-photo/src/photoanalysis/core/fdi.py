"""FDI (ISO 3950) tooth numbering helpers shared by all analyzers.

Quadrants: 1 upper right, 2 upper left, 3 lower left, 4 lower right (permanent);
5-8 the same order for primary teeth. "Right" and "left" are the patient's sides.
"""
from __future__ import annotations

PERMANENT: frozenset[int] = frozenset(10 * q + t for q in (1, 2, 3, 4) for t in range(1, 9))
PRIMARY: frozenset[int] = frozenset(10 * q + t for q in (5, 6, 7, 8) for t in range(1, 6))
VALID: frozenset[int] = PERMANENT | PRIMARY

RIGHT_QUADRANTS = frozenset({1, 4, 5, 8})
UPPER_QUADRANTS = frozenset({1, 2, 5, 6})

POSTERIOR_UPPER: frozenset[int] = frozenset({14, 15, 16, 17, 24, 25, 26, 27})
POSTERIOR_LOWER: frozenset[int] = frozenset({34, 35, 36, 37, 44, 45, 46, 47})
ANTERIOR_UPPER: frozenset[int] = frozenset({13, 12, 11, 21, 22, 23})
ANTERIOR_LOWER: frozenset[int] = frozenset({43, 42, 41, 31, 32, 33})


def is_valid(fdi: int) -> bool:
    return int(fdi) in VALID


def _check(fdi: int) -> int:
    fdi = int(fdi)
    if fdi not in VALID:
        raise ValueError(f"not a valid FDI tooth code: {fdi}")
    return fdi


def quadrant(fdi: int) -> int:
    return _check(fdi) // 10


def tooth_index(fdi: int) -> int:
    """Position from the midline: 1 = central incisor ... 8 = third molar."""
    return _check(fdi) % 10


def is_primary(fdi: int) -> bool:
    return quadrant(fdi) >= 5


def arch(fdi: int) -> str:
    return "upper" if quadrant(fdi) in UPPER_QUADRANTS else "lower"


def patient_side(fdi: int) -> str:
    return "right" if quadrant(fdi) in RIGHT_QUADRANTS else "left"


def tooth_type(fdi: int) -> str:
    """incisor | canine | premolar | molar (primary molars are 'molar')."""
    i = tooth_index(fdi)
    if is_primary(fdi):
        return "incisor" if i <= 2 else "canine" if i == 3 else "molar"
    return "incisor" if i <= 2 else "canine" if i == 3 else "premolar" if i <= 5 else "molar"


def contralateral(fdi: int) -> int:
    """Same tooth on the other side of the same arch: 11 <-> 21, 36 <-> 46, 51 <-> 61."""
    q, i = quadrant(fdi), tooth_index(fdi)
    partner = {1: 2, 2: 1, 3: 4, 4: 3, 5: 6, 6: 5, 7: 8, 8: 7}[q]
    return _check(10 * partner + i)


def antagonist_quadrant(fdi: int) -> int:
    """Quadrant of the opposing arch on the same patient side: 1 -> 4, 2 -> 3."""
    return {1: 4, 4: 1, 2: 3, 3: 2, 5: 8, 8: 5, 6: 7, 7: 6}[quadrant(fdi)]


def mesial_neighbour(fdi: int) -> int | None:
    """Next tooth toward the midline; for central incisors the contralateral central."""
    q, i = quadrant(fdi), tooth_index(fdi)
    if i == 1:
        return contralateral(fdi)
    return 10 * q + (i - 1)
