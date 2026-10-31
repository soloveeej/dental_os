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

12:00 references (decision 2026-10-31, item 1; rules params ``primary_reference_method`` and
``secondary_reference_method``):

* condyle_centre_vertical (primary): the S-I axis of the oblique-sagittal image (patient
  superior projected into the slice) through the condylar centre, the centre of a circle
  fitted to the superior contour of the condylar head. Proxy for the perpendicular to the
  Frankfort plane (Rammelsberg et al. 1997), which needs landmarks outside a TMJ FOV.
* eminence_slope_perpendicular (secondary): perpendicular to the line from the 12:00 point
  of the fossa roof to the lowest posterior point of the eminence base (Shaefer et al.
  2012). Two constructions: through the condylar centre (decision text) or from the
  midpoint of that line, meeting the condylar surface (Shaefer et al. 2012, section 2.1).
* frankfort_perpendicular: kept for studies whose field of view shows porion and orbitale.
"""

from __future__ import annotations

import math
from typing import Sequence

import numpy as np

ANTERIOR_LPS = np.array([0.0, -1.0, 0.0])
SUPERIOR_LPS = np.array([0.0, 0.0, 1.0])
REFERENCE_METHODS = ("condyle_centre_vertical", "eminence_slope_perpendicular", "frankfort_perpendicular")
SECONDARY_CONSTRUCTIONS = ("through_condyle_centre", "segment_midpoint")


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


def fit_circle(points: Sequence[Sequence[float]], normal: Sequence[float]) -> tuple[np.ndarray, float]:
    """Least-squares circle (Kasa fit) through contour points lying in one slice plane.

    Used for the condylar centre: points on the superior contour of the condylar head on
    the central slice (decision 2026-10-31, item 1). Returns (centre in LPS mm, radius mm).
    """
    pts = np.asarray(points, dtype=float)
    if pts.ndim != 2 or pts.shape[0] < 3:
        raise GeometryError("a circle needs at least 3 contour points")
    n = _unit(np.asarray(normal, dtype=float))
    e1 = _unit(_in_plane(pts[-1] - pts[0], n))
    e2 = np.cross(n, e1)
    origin = pts.mean(axis=0)
    u = (pts - origin) @ e1
    v = (pts - origin) @ e2
    a = np.column_stack([u, v, np.ones_like(u)])
    rhs = u ** 2 + v ** 2
    (cu, cv, c), *_ = np.linalg.lstsq(a, rhs, rcond=None)
    cu, cv = cu / 2.0, cv / 2.0
    r2 = c + cu ** 2 + cv ** 2
    if r2 <= 0 or np.linalg.matrix_rank(a) < 3:
        raise GeometryError("contour points are collinear")
    return origin + cu * e1 + cv * e2, float(math.sqrt(r2))


def frame_condyle_centre_vertical(normal: Sequence[float]) -> tuple[np.ndarray, np.ndarray]:
    """Primary method: 12:00 = S-I axis of the oblique-sagittal image (proxy for the
    perpendicular to the Frankfort plane, assumption 16). The angle is measured at the
    fitted condylar centre."""
    return frame_slice_vertical(normal)


def frame_eminence_slope_perpendicular(
    normal: Sequence[float],
    fossa_roof_point: Sequence[float],
    eminence_base_point: Sequence[float],
    condyle_centre: Sequence[float],
    condyle_radius_mm: float | None = None,
    construction: str = "through_condyle_centre",
) -> tuple[np.ndarray, np.ndarray]:
    """Secondary method (Shaefer et al. 2012): reference perpendicular to the line from the
    12:00 point of the fossa roof to the lowest posterior point of the eminence base.

    * ``through_condyle_centre`` (decision 2026-10-31): 12:00 = that perpendicular, drawn
      through the condylar centre, pointing superiorly.
    * ``segment_midpoint`` (Shaefer et al. 2012, section 2.1): the perpendicular is drawn
      from the midpoint of the line; the reference point is where it meets the superior
      condylar surface (the fitted circle). 12:00 = direction from the condylar centre to
      that point, so "posterior band anterior of the point" = angle > 0.

    Returns (up, anterior) for :func:`clock_angle_deg` at the condylar centre.
    """
    n = np.asarray(normal, dtype=float)
    fossa = np.asarray(fossa_roof_point, dtype=float)
    base = np.asarray(eminence_base_point, dtype=float)
    centre = np.asarray(condyle_centre, dtype=float)
    slope = _unit(_in_plane(base - fossa, n))
    perp = np.cross(_unit(n), slope)
    if float(np.dot(perp, SUPERIOR_LPS)) < 0:
        perp = -perp
    if construction == "through_condyle_centre":
        return _frame_from_up(perp, n)
    if construction != "segment_midpoint":
        raise GeometryError(f"construction must be one of {SECONDARY_CONSTRUCTIONS}")
    if condyle_radius_mm is None or condyle_radius_mm <= 0:
        raise GeometryError("segment_midpoint needs the condylar radius")
    mid = (fossa + base) / 2.0
    # intersection of the line mid + s * perp with the circle |p - centre| = r (in plane)
    d = _in_plane(mid - centre, n)
    b = float(np.dot(d, perp))
    c = float(np.dot(d, d)) - condyle_radius_mm ** 2
    disc = b * b - c
    if disc < 0:
        raise GeometryError("the perpendicular from the midpoint does not meet the condyle")
    s_hi = -b + math.sqrt(disc)                 # the superior intersection
    point = centre + d + s_hi * perp
    return _frame_from_up(point - centre, n)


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
