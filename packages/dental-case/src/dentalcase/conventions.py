"""The axis conventions of the modules, in one place (brief 5.3; docs/phase2.md, section 2).

Each convention names the patient's direction of its +x, +y and +z axes:

- LPS (dental-ct, dental-tmj-mri): +x the patient's left, +y posterior, +z superior (DICOM);
- RAS (dental-photo's signs): +x the patient's right, +y anterior, +z superior;
- dental-seg's canonical arch frame (`docs/conventions.md` §2): +z occlusal, +y anterior, x̂ = ŷ × ẑ - so for a lower
  jaw (ẑ superior) x̂ is the patient's right, and for an upper jaw (ẑ inferior) x̂ is the patient's left;
- dental-ceph's `reference_3d`: a plane, x forward along the functional occlusal plane, y perpendicular to it upward
  (`tests/test_ceph_reference_3d_contract.py`) - no third axis.

These are directions only. A position in one frame says nothing about a position in another without a registration;
an axis of dental-seg's canonical frame or dental-ceph's plane is the patient's direction only as far as the frame
is aligned with the patient, which the module's own frame construction decides.
"""
from __future__ import annotations

DIRECTIONS = ("left", "right", "anterior", "posterior", "superior", "inferior")
OPPOSITE = {"left": "right", "right": "left", "anterior": "posterior", "posterior": "anterior",
            "superior": "inferior", "inferior": "superior"}
AXES = {
    "lps": ("left", "posterior", "superior"),
    "ras": ("right", "anterior", "superior"),
    "seg_canonical_lower": ("right", "anterior", "superior"),
    "seg_canonical_upper": ("left", "anterior", "inferior"),
    "ceph_reference_3d": ("anterior", "superior"),
}
CONVENTION_OF_MODULE = {"dental-ct": "lps", "dental-tmj-mri": "lps", "dental-photo": "ras"}


def seg_canonical(jaw: str) -> str:
    if jaw not in ("upper", "lower"):
        raise ValueError(f"a jaw is upper or lower, not {jaw!r}")
    return f"seg_canonical_{jaw}"


def vector(convention: str, direction: str) -> tuple[int, ...]:
    """The unit vector of a patient direction in a convention's own axes (a plane's convention: two components;
    a direction across the plane has none and is refused)."""
    axes = AXES[convention]
    if direction not in DIRECTIONS:
        raise ValueError(f"not a patient direction: {direction!r}")
    out = [0] * len(axes)
    for i, d in enumerate(axes):
        if d == direction:
            out[i] = 1
        elif d == OPPOSITE[direction]:
            out[i] = -1
    if not any(out):
        raise ValueError(f"{convention} has no axis along {direction}")
    return tuple(out)


def direction(convention: str, v) -> str | None:
    """The patient direction of a unit axis vector of a convention (`(0, 0, -1)` in LPS: inferior); None for a
    vector that is not along one axis."""
    axes = AXES[convention]
    nz = [(i, x) for i, x in enumerate(v) if x != 0]
    if len(v) != len(axes) or len(nz) != 1 or abs(nz[0][1]) != 1:
        return None
    i, x = nz[0]
    return axes[i] if x > 0 else OPPOSITE[axes[i]]


def to_lps(convention: str, v) -> tuple[float, float, float]:
    """A direction vector of a convention, written in LPS axes (directions only: no origin is involved)."""
    axes = AXES[convention]
    if len(v) != len(axes):
        raise ValueError(f"{convention} has {len(axes)} axes")
    out = [0.0, 0.0, 0.0]
    for x, d in zip(v, axes):
        lps = vector("lps", d)
        for k in range(3):
            out[k] += x * lps[k]
    return tuple(out)


def rotation_to_lps(convention: str) -> tuple[tuple[int, int, int], ...]:
    """The 3×3 matrix whose columns are a 3D convention's axes written in LPS (a signed permutation): `v_lps = R · v`.
    Its determinant is +1 for every convention here - each is right-handed."""
    axes = AXES[convention]
    if len(axes) != 3:
        raise ValueError(f"{convention} is a plane, not a 3D frame")
    cols = [vector("lps", d) for d in axes]
    return tuple(tuple(cols[j][i] for j in range(3)) for i in range(3))
