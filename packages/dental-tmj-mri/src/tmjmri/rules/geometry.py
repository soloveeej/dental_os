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
* eminence_slope_perpendicular (secondary, Shaefer et al. 2012): (a) the tangent to the
  posterior slope of the eminence = the line from the 12:00 point of the fossa roof to the
  lowest posterior point of the eminence base; (b) the perpendicular to (a) erected from the
  midpoint of (a); Shaefer's reference point is where (b) meets the superior surface of the
  condyle. For the angle only the direction of (b) matters, so the module translates (b) in
  parallel to the condylar centre and measures the posterior band from the centre, like the
  primary method (decision 2026-11-03, items 1 and 2). The reference point is computed and
  returned for the record. Returns a :class:`ClockFrame`.
* frankfort_perpendicular: kept for studies whose field of view shows porion and orbitale.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Sequence

import numpy as np

ANTERIOR_LPS = np.array([0.0, -1.0, 0.0])
SUPERIOR_LPS = np.array([0.0, 0.0, 1.0])
REFERENCE_METHODS = ("condyle_centre_vertical", "eminence_slope_perpendicular", "frankfort_perpendicular")


# Decision 2026-11-08 (23:19), item 1: the anatomical orientation check of every series with
# geometry — the fossa roof above the condyle centre and the eminence apex in front of the roof,
# each by at least this margin. It catches a turned orientation even where qform and sform agree.
# Our readings (assumption 38): measured along the patient axes of the scanner space (superior
# and anterior of LPS), not the head's own; a series without the three landmarks is not
# processed either (the clinician's, 2026-11-09, item 2) unless it passes the cross-series check
# (the assembler, ``orientation_failures``).
ORIENTATION_MARGIN_MM = 3.0


class GeometryError(ValueError):
    """The requested reference frame cannot be built from the given geometry."""


ORIENTATION_CONDITIONS = {
    # condition -> the reason when it is violated
    "fossa_roof_above_condyle_centre": "fossa_roof_not_above_condyle_centre",
    "eminence_apex_anterior_to_roof": "eminence_apex_not_anterior_to_roof",
}


def orientation_conditions(fossa_roof: Sequence[float] | None, condyle_centre: Sequence[float] | None,
                           eminence_apex: Sequence[float] | None,
                           margin_mm: float = ORIENTATION_MARGIN_MM) -> dict[str, bool | None]:
    """Each condition of the anatomical check (decision 2026-11-08, 23:19, item 1): True holds,
    False violated, None not checkable — a landmark it needs is missing. The roof of the fossa
    must lie at least ``margin_mm`` above the centre of the condyle, and the apex of the eminence
    at least ``margin_mm`` in front of the roof (scanner coordinates, LPS, mm)."""
    pts = [None if p is None else np.asarray(p, dtype=float) for p in (fossa_roof, condyle_centre, eminence_apex)]
    # a NaN or an infinity is not a position: the condition it enters is not checkable (review B-11)
    pts = [None if p is None or not np.all(np.isfinite(p)) else p for p in pts]
    roof, centre, apex = pts
    return {
        "fossa_roof_above_condyle_centre":
            None if roof is None or centre is None else bool(float(np.dot(roof - centre, SUPERIOR_LPS)) >= margin_mm),
        "eminence_apex_anterior_to_roof":
            None if apex is None or roof is None else bool(float(np.dot(apex - roof, ANTERIOR_LPS)) >= margin_mm),
    }


def orientation_check(fossa_roof: Sequence[float] | None, condyle_centre: Sequence[float] | None,
                      eminence_apex: Sequence[float] | None, margin_mm: float = ORIENTATION_MARGIN_MM) -> list[str]:
    """Why a series' landmarks contradict anatomy — empty when no checkable condition is violated
    (decision 2026-11-08, 23:19, item 1). Any reason means the series is not processed (H3, S4):
    its orientation is turned, and with it the side or the categories of disc displacement. A
    condition whose landmarks are missing is not checked here (``orientation_conditions``)."""
    conditions = orientation_conditions(fossa_roof, condyle_centre, eminence_apex, margin_mm)
    return [ORIENTATION_CONDITIONS[name] for name, holds in conditions.items() if holds is False]


@dataclass(frozen=True)
class ClockFrame:
    """Where and against what a clock angle is measured: ``vertex`` (LPS mm), ``up`` = 12:00
    and ``anterior`` (in-plane unit vectors). ``reference_point``: Shaefer's point on the
    condylar surface for the secondary method (None when it cannot be placed, with
    ``reference_note`` saying why); it does not enter the angle."""

    vertex: np.ndarray
    up: np.ndarray
    anterior: np.ndarray
    reference_point: np.ndarray | None = None
    reference_note: str | None = None

    def angle_deg(self, point: Sequence[float]) -> float:
        """Signed angle of ``point`` at the vertex: 0 = 12:00, positive = anterior. A point
        closer to the vertex than the landmark precision (about one pixel) has no meaningful
        angle; the caller (stage (а), which knows the pixel size) treats it as not assessable."""
        return clock_angle_deg(self.vertex, point, self.up, self.anterior)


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
) -> ClockFrame:
    """Secondary method (Shaefer et al. 2012, sections 2.1 and 2.4.1; decision 2026-11-03,
    items 1 and 2). (a) runs from the 12:00 point of the fossa roof to the lowest posterior
    point of the eminence base; (b) is the perpendicular to (a) erected from its midpoint;
    12:00 = (b) pointing superiorly. The frame's vertex is the condylar centre: (b) is
    translated there in parallel, since only its direction enters the angle, and the line to
    the posterior band starts at the centre as in the primary method (an angle > 0 = anterior).

    Shaefer's reference point - where (b) from the midpoint meets the superior surface of the
    condyle (the circle fitted to the superior contour) - is returned as
    ``reference_point`` when the radius is given and (b) meets that surface; otherwise it is
    None and ``reference_note`` says why. The angle does not depend on it.

    Refused (no numeric threshold involved): a slice without a vertical direction; an
    eminence base that is not anterior and inferior of the fossa point (the posterior slope
    descends anteriorly, so (b) pointing superiorly is then well defined).
    """
    n = _unit(np.asarray(normal, dtype=float))
    fossa = np.asarray(fossa_roof_point, dtype=float)
    base = np.asarray(eminence_base_point, dtype=float)
    centre = np.asarray(condyle_centre, dtype=float)
    vertical, anterior = frame_slice_vertical(n)       # in-plane image S-I and A-P axes
    s_ant = float(np.dot(base - fossa, anterior))
    s_sup = float(np.dot(base - fossa, vertical))
    if not (s_ant > 0 and s_sup < 0):
        raise GeometryError("the eminence base point must lie anterior and inferior of the fossa point")
    perp = _unit(-s_sup * anterior + s_ant * vertical)  # (b): perpendicular to (a), pointing superiorly
    up, ant = _frame_from_up(perp, n)
    point, note = _shaefer_reference_point(n, fossa, base, centre, perp, vertical, condyle_radius_mm)
    return ClockFrame(centre, up, ant, point, note)


def _shaefer_reference_point(n, fossa, base, centre, perp, vertical, radius):
    """Where (b), erected from the midpoint of (a), meets the superior surface of the condyle."""
    if radius is None or radius <= 0:
        return None, "condylar_radius_unknown"
    mid = (fossa + base) / 2.0
    # The circle lies in the slice through the centre; work with the projections into it.
    d = _in_plane(mid - centre, n)               # midpoint relative to the centre, in plane
    b = float(np.dot(d, perp))
    c = float(np.dot(d, d)) - radius ** 2
    disc = b * b - c
    if disc < 0:
        return None, "perpendicular_misses_condyle"
    t_sup = -b + math.sqrt(disc)                 # the superior of the two intersections
    point = centre + d + t_sup * perp
    if float(np.dot(point - centre, vertical)) <= 0:
        return None, "perpendicular_meets_condyle_below_its_centre"
    return point, None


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
