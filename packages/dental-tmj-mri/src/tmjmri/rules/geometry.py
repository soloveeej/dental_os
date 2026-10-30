"""Clock-face geometry for the posterior-band position (docs/adr/0001-clock-face-reference-frame.md).

All geometry is in DICOM patient coordinates (LPS, millimetres): +x = patient left,
+y = patient posterior, +z = patient superior (head). Angles are measured at the condylar
centre in the plane of the oblique-sagittal slice:

    theta = 0 deg      -> 12:00 (the reference "up" direction of the chosen method)
    theta > 0          -> anterior of 12:00 (towards the patient's face)
    theta < 0          -> posterior of 12:00
    30 minutes of clock = 15 deg, so 11:30 = +15 deg and 12:30 = -15 deg.

Because "anterior" is defined from the patient axis (-y) and not from screen left/right,
the sign does not depend on the joint side or on how a viewer flips the image. This removes
the classic error of reading "11:30" on an image displayed facing right.

The three candidate 12:00 references of section 4.2 are implemented; which one is primary
is a [PARAM] (rules param ``primary_reference_method``).
"""

from __future__ import annotations

import math
from typing import Sequence

import numpy as np

ANTERIOR_LPS = np.array([0.0, -1.0, 0.0])
SUPERIOR_LPS = np.array([0.0, 0.0, 1.0])
# The condyle-eminence option is kept as two methods until the clinician says whether 12:00 is
# the line itself or its perpendicular (open question 1); reports name the variant used.
REFERENCE_METHODS = ("frankfort_perpendicular", "slice_vertical", "condyle_eminence_line",
                     "condyle_eminence_perpendicular")


class GeometryError(ValueError):
    """The requested reference frame cannot be built from the given geometry."""


def _unit(v: np.ndarray) -> np.ndarray:
    n = float(np.linalg.norm(v))
    if n < 1e-9:
        raise GeometryError("degenerate vector")
    return v / n


def _in_plane(v: np.ndarray, normal: np.ndarray) -> np.ndarray:
    normal = _unit(normal)
    return v - float(np.dot(v, normal)) * normal


def slice_normal(image_orientation_patient: Sequence[float]) -> np.ndarray:
    """Normal of an image plane from DICOM ImageOrientationPatient (row, column cosines)."""
    iop = np.asarray(image_orientation_patient, dtype=float)
    if iop.shape != (6,):
        raise GeometryError("ImageOrientationPatient needs 6 values")
    return _unit(np.cross(iop[:3], iop[3:]))


def _frame_from_up(up: np.ndarray, normal: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Orthonormal in-plane (up, anterior) pair; anterior points towards the patient's face."""
    up = _unit(_in_plane(up, normal))
    ant = _in_plane(ANTERIOR_LPS, normal)
    ant = ant - float(np.dot(ant, up)) * up
    try:
        ant = _unit(ant)
    except GeometryError:
        raise GeometryError("slice plane does not contain an anterior-posterior direction") from None
    return up, ant


def frame_slice_vertical(normal: Sequence[float]) -> tuple[np.ndarray, np.ndarray]:
    """12:00 = patient superior (+z) projected into the slice plane."""
    n = np.asarray(normal, dtype=float)
    try:
        return _frame_from_up(SUPERIOR_LPS, n)
    except GeometryError:
        raise GeometryError("slice is (near) axial: no vertical direction in plane") from None


def frame_frankfort_perpendicular(
    normal: Sequence[float], porion: Sequence[float], orbitale: Sequence[float]
) -> tuple[np.ndarray, np.ndarray]:
    """12:00 = perpendicular to the Frankfort horizontal (porion -> orbitale) in the slice plane.

    Porion and orbitale are usually outside a small TMJ field of view; then this method is
    not computable from the TMJ series alone (needs a localizer or a larger FOV).
    """
    n = np.asarray(normal, dtype=float)
    fh = _in_plane(np.asarray(orbitale, float) - np.asarray(porion, float), n)
    fh = _unit(fh)
    up = np.cross(n, fh)
    if float(np.dot(up, SUPERIOR_LPS)) < 0:
        up = -up
    return _frame_from_up(up, n)


def frame_condyle_eminence(
    normal: Sequence[float],
    condyle_center: Sequence[float],
    eminence_apex: Sequence[float],
    mode: str,
) -> tuple[np.ndarray, np.ndarray]:
    """12:00 derived from the line condylar centre -> articular eminence apex.

    Section 4.2 names this option without saying whether 12:00 is perpendicular to the
    line or the line itself, so ``mode`` must be given explicitly ("perpendicular" or
    "line"); the clinician's choice is pending (docs/adr/0001).
    """
    n = np.asarray(normal, dtype=float)
    line = _unit(_in_plane(np.asarray(eminence_apex, float) - np.asarray(condyle_center, float), n))
    if mode == "perpendicular":
        up = np.cross(n, line)
        if float(np.dot(up, SUPERIOR_LPS)) < 0:
            up = -up
    elif mode == "line":
        up = line
    else:
        raise GeometryError("mode must be 'perpendicular' or 'line'")
    return _frame_from_up(up, n)


def clock_angle_deg(
    center: Sequence[float], point: Sequence[float], up: np.ndarray, anterior: np.ndarray
) -> float:
    """Signed angle (deg) of ``point`` around ``center``: 0 = 12:00, positive = anterior."""
    d = np.asarray(point, float) - np.asarray(center, float)
    y = float(np.dot(d, up))
    x = float(np.dot(d, anterior))
    if math.hypot(x, y) < 1e-6:
        raise GeometryError("point coincides with the centre")
    return math.degrees(math.atan2(x, y))


def angle_to_clock(theta_deg: float) -> str:
    """+15 deg -> '11:30', 0 -> '12:00', -15 -> '12:30', +90 -> '9:00'."""
    total_minutes = round((12 * 60 - theta_deg * 2)) % (12 * 60)  # 15 deg = 30 min
    hours, minutes = divmod(total_minutes, 60)
    return f"{hours if hours else 12}:{minutes:02d}"


def clock_to_angle(clock: str) -> float:
    """'11:30' -> +15.0, '12:30' -> -15.0 (range -180..+180)."""
    hh, mm = clock.split(":")
    h = int(hh) % 12
    minutes = h * 60 + int(mm)
    theta = (12 * 60 - minutes) / 2.0  # minutes before 12:00, 2 min per degree
    theta = (theta + 180.0) % 360.0 - 180.0
    return theta
