"""Per-tooth measurements on a segmented arch: contact points, incisor widths for the photo
calibration, incisal points and clinical crowns.

All results are either in scan coordinates (``ContactPoint``) or in the patient RAS frame of an
``AnatomicalFrame`` (x -> patient right, y -> anterior, z -> superior), as stated per field.
This module does not import ``frame`` at run time (``frame`` uses the helpers below).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np
from scipy.spatial import cKDTree

from ..core import fdi as fdi_iso
from .io import JawMesh

if TYPE_CHECKING:  # pragma: no cover
    from .frame import AnatomicalFrame

MAX_CONTACT_GAP_MM = 1.5       # larger gaps (diastema) are not treated as contacts
CONTACT_ZONE_TOL_MM = 0.05     # vertex pairs within gap + tol form the contact zone
OPEN_CONTACT_MM = 0.5          # contacts with a larger gap are flagged OPEN_CONTACT_*
EXTREME_TOL_MM = 0.05          # vertices within tol of an extreme projection are averaged
CONTACT_LEVEL_FRACTION = 0.5   # incisal share of the crown height searched for extreme points
INCISAL_BAND_FRACTION = 0.4    # central share of the mesiodistal extent for the incisal edge
INCISAL_EDGE_TOL_MM = 0.1      # depth below the most occlusal point counted as incisal edge
CUSP_TIP_TOL_MM = 0.05         # depth below the most occlusal point counted as cusp tip
ZENITH_TOL_MM = 0.05           # depth below the most apical margin point counted as zenith

UPPER_ANTERIOR = (13, 12, 11, 21, 22, 23)
LOWER_ANTERIOR = (43, 42, 41, 31, 32, 33)
_CROWN_TEETH = {"upper": frozenset(UPPER_ANTERIOR), "lower": frozenset(LOWER_ANTERIOR)}
# tooth -> (mesial contact pair, distal contact pair), pairs ordered patient right -> left
_WIDTH_LAYOUT = {11: ((11, 21), (12, 11)), 21: ((11, 21), (21, 22))}


# --- helpers shared with frame.py ------------------------------------------------------------
def _ras(points: np.ndarray, rotation: np.ndarray, origin: np.ndarray) -> np.ndarray:
    return (np.asarray(points, dtype=np.float64) - origin) @ rotation.T


def _occlusal_sign(jaw: str) -> float:
    """Sign of RAS z toward which the crowns of the jaw point (upper -1, lower +1)."""
    return -1.0 if jaw == "upper" else 1.0


def _require_jaw(jaw: JawMesh, expected: str) -> None:
    if jaw.jaw != expected:
        raise ValueError(f"expected the {expected} jaw, got a {jaw.jaw} jaw mesh")


def _contact_zone(a_pts: np.ndarray, b_pts: np.ndarray, zone_tol: float):
    """Closest approach of two vertex sets: (point, gap, point_a, point_b, n_pairs).

    gap = smallest vertex-to-vertex distance; the contact zone is every nearest-neighbour pair
    (searched in both directions) within gap + zone_tol, and point is the mean of their
    midpoints. For a unique closest pair this is that pair's midpoint; for flat contacts it is
    the centre of the contact zone, which keeps the result invariant to rigid transforms.
    """
    d_ab, j = cKDTree(b_pts).query(a_pts)
    d_ba, i = cKDTree(a_pts).query(b_pts)
    gap = float(min(d_ab.min(), d_ba.min()))
    lim = gap + zone_tol
    ia = np.nonzero(d_ab <= lim)[0]
    jb = np.nonzero(d_ba <= lim)[0]
    pairs = np.unique(np.concatenate([np.stack([ia, j[ia]], 1), np.stack([i[jb], jb], 1)]), axis=0)
    mid = 0.5 * (a_pts[pairs[:, 0]] + b_pts[pairs[:, 1]])
    return (mid.mean(axis=0), gap, a_pts[np.unique(pairs[:, 0])].mean(axis=0),
            b_pts[np.unique(pairs[:, 1])].mean(axis=0), int(len(pairs)))


def _arch_fit(jaw: JawMesh, rotation: np.ndarray, origin: np.ndarray) -> np.ndarray | None:
    """Least-squares parabola y = a x^2 + b x + c through the tooth centroids in RAS.

    Third molars are excluded. Returns None with fewer than 3 teeth or < 10 mm lateral spread.
    """
    pts = [jaw.tooth_centroid(f) for f in jaw.present_teeth() if fdi_iso.tooth_index(f) != 8]
    if len(pts) < 3:
        return None
    c = _ras(np.array(pts), rotation, origin)
    if np.ptp(c[:, 0]) < 10.0:
        return None
    design = np.stack([c[:, 0] ** 2, c[:, 0], np.ones(len(c))], axis=1)
    return np.linalg.lstsq(design, c[:, 1], rcond=None)[0]


def _arch_tangent(coef: np.ndarray | None, x: float) -> np.ndarray:
    """Unit horizontal arch tangent in RAS at lateral position x (x component > 0)."""
    slope = 0.0 if coef is None else 2.0 * coef[0] * x + coef[1]
    t = np.array([1.0, slope, 0.0])
    return t / np.linalg.norm(t)


def _incisal_point_ras(pts: np.ndarray, kind: str, tangent: np.ndarray, occl: float) -> np.ndarray:
    """Incisal-edge midpoint (incisors) or cusp tip (other teeth) of one tooth, all in RAS.

    occl = sign of z toward the occlusal side (upper -1, lower +1).
    """
    h = occl * pts[:, 2]
    if kind != "incisor":
        return pts[h >= h.max() - CUSP_TIP_TOL_MM].mean(axis=0)
    s = pts @ tangent
    mid, half = 0.5 * (s.min() + s.max()), 0.5 * INCISAL_BAND_FRACTION * np.ptp(s)
    band = np.abs(s - mid) <= half
    sel = band & (h >= h[band].max() - INCISAL_EDGE_TOL_MM)
    return pts[sel].mean(axis=0)


def _contact_level(pts: np.ndarray, occl: float) -> np.ndarray:
    """Mask of the vertices in the incisal CONTACT_LEVEL_FRACTION of the crown height."""
    h = occl * pts[:, 2]
    return h >= h.max() - CONTACT_LEVEL_FRACTION * np.ptp(h)


def _extreme_point(pts: np.ndarray, direction: np.ndarray) -> np.ndarray:
    s = pts @ direction
    return pts[s >= s.max() - EXTREME_TOL_MM].mean(axis=0)


# --- contact points ----------------------------------------------------------------------------
@dataclass(frozen=True, eq=False)
class ContactPoint:
    """Proximal contact between two teeth of one jaw, in scan coordinates (mm)."""

    fdi_a: int
    fdi_b: int
    point: np.ndarray    # (3,) centre of the contact zone (midpoint of the closest pair)
    gap_mm: float        # smallest vertex-to-vertex distance between the teeth
    point_a: np.ndarray  # (3,) contact-zone vertices on tooth a (mean)
    point_b: np.ndarray  # (3,) contact-zone vertices on tooth b (mean)
    n_pairs: int         # vertex pairs in the contact zone

    @property
    def name(self) -> str:
        """Landmark name in the result schema, e.g. cp_12_11, cp_11_21, cp_41_31."""
        return f"cp_{self.fdi_a}_{self.fdi_b}"


def contact_point(jaw: JawMesh, fdi_a: int, fdi_b: int, *,
                  zone_tol_mm: float = CONTACT_ZONE_TOL_MM) -> ContactPoint | None:
    """Contact between two teeth of the same jaw (any pair, e.g. 11/21 or 41/31); None if one is missing."""
    a, b = int(fdi_a), int(fdi_b)
    for code in (a, b):
        if not fdi_iso.is_valid(code):
            raise ValueError(f"not a valid FDI tooth code: {code}")
    if a == b:
        raise ValueError("contact_point needs two different teeth")
    if not (jaw.has_tooth(a) and jaw.has_tooth(b)):
        return None
    point, gap, pa, pb, n = _contact_zone(jaw.tooth_vertices(a), jaw.tooth_vertices(b), zone_tol_mm)
    return ContactPoint(a, b, point, gap, pa, pb, n)


# --- incisor widths ----------------------------------------------------------------------------
@dataclass(frozen=True, eq=False)
class ToothWidth:
    """Mesiodistal width of an upper central incisor for the photo calibration (mm, RAS)."""

    fdi: int
    md_width_3d: float          # 3D distance mesial point - distal point
    projected_width: float      # |x_RAS(mesial) - x_RAS(distal)|: the width a frontal photo sees
    mesial_point_ras: np.ndarray
    distal_point_ras: np.ndarray
    mesial_landmark: str        # e.g. cp_11_21
    distal_landmark: str        # e.g. cp_12_11
    mesial_gap_mm: float | None  # None when the neighbour is missing
    distal_gap_mm: float | None
    mesial_from_extreme: bool
    distal_from_extreme: bool
    contact_from_extreme: bool  # either side fell back to the tooth's extreme point
    flags: tuple[str, ...]


def incisor_widths(upper: JawMesh, frame: "AnatomicalFrame", *,
                   max_contact_gap_mm: float = MAX_CONTACT_GAP_MM,
                   open_contact_mm: float = OPEN_CONTACT_MM,
                   zone_tol_mm: float = CONTACT_ZONE_TOL_MM) -> dict[int, ToothWidth]:
    """Widths of 11 and 21 between their mesial and distal contact points.

    11: contacts 11/21 (mesial) and 12/11 (distal); 21: 11/21 and 21/22. A contact whose
    neighbour is missing or whose gap exceeds ``max_contact_gap_mm`` is replaced by the tooth's
    extreme point along the arch tangent within the incisal half of the crown (contact level).
    Teeth that are missing are absent from the result.
    """
    _require_jaw(upper, "upper")
    rot, origin = frame.rotation, frame.origin_scan
    coef = _arch_fit(upper, rot, origin)
    out: dict[int, ToothWidth] = {}
    for f, pairs in _WIDTH_LAYOUT.items():
        if not upper.has_tooth(f):
            continue
        pts = _ras(upper.tooth_vertices(f), rot, origin)
        flags: list[str] = [] if coef is not None else ["ARCH_TANGENT_FALLBACK"]
        side = 1.0 if fdi_iso.patient_side(f) == "right" else -1.0
        t_mesial = -side * _arch_tangent(coef, float(pts[:, 0].mean()))
        level = pts[_contact_level(pts, -1.0)]
        found = []
        for which, pair, direction in (("MESIAL", pairs[0], t_mesial), ("DISTAL", pairs[1], -t_mesial)):
            other = pair[0] if pair[1] == f else pair[1]
            cp = contact_point(upper, *pair, zone_tol_mm=zone_tol_mm)
            tag = f"{pair[0]}_{pair[1]}"
            if cp is not None and cp.gap_mm <= max_contact_gap_mm:
                point, extreme = _ras(cp.point, rot, origin), False
                if cp.gap_mm > open_contact_mm:
                    flags.append(f"OPEN_CONTACT_{tag}")
            else:
                flags.append(f"NEIGHBOUR_MISSING_{other}" if cp is None else f"CONTACT_GAP_EXCEEDED_{tag}")
                flags.append(f"{which}_FROM_EXTREME")
                point, extreme = _extreme_point(level, direction), True
            found.append((point, None if cp is None else cp.gap_mm, extreme, f"cp_{tag}"))
        if not frame.quality.get("side_check", False):
            flags.append("FRAME_SIDE_CHECK_FAILED")
        (pm, gm, em, nm), (pd, gd, ed, nd) = found
        out[f] = ToothWidth(f, float(np.linalg.norm(pm - pd)), float(abs(pm[0] - pd[0])), pm, pd,
                            nm, nd, gm, gd, em, ed, em or ed, tuple(flags))
    return out


# --- incisal points ----------------------------------------------------------------------------
def _incisal_points(jaw: JawMesh, frame: "AnatomicalFrame", teeth) -> dict[int, np.ndarray]:
    rot, origin = frame.rotation, frame.origin_scan
    coef = _arch_fit(jaw, rot, origin)
    occl = _occlusal_sign(jaw.jaw)
    out: dict[int, np.ndarray] = {}
    for f in teeth:
        if jaw.has_tooth(f):
            pts = _ras(jaw.tooth_vertices(f), rot, origin)
            tangent = _arch_tangent(coef, float(pts[:, 0].mean()))
            out[f] = _incisal_point_ras(pts, fdi_iso.tooth_type(f), tangent, occl)
    return out


def incisal_points(upper: JawMesh, frame: "AnatomicalFrame", *,
                   teeth: tuple[int, ...] = UPPER_ANTERIOR) -> dict[int, np.ndarray]:
    """RAS incisal points of the present teeth among 13..23.

    Incisors: incisal-edge midpoint = mean of the vertices within 0.1 mm of the most occlusal
    point inside the central 40 % of the mesiodistal extent (along the arch tangent).
    Canines: cusp tip = the most occlusal point (mean of the vertices within 0.05 mm of it).
    """
    _require_jaw(upper, "upper")
    return _incisal_points(upper, frame, teeth)


# --- clinical crowns ---------------------------------------------------------------------------
@dataclass(frozen=True, eq=False)
class ClinicalCrown:
    """Clinical crown of an anterior tooth in RAS (mm)."""

    fdi: int
    zenith_ras: np.ndarray       # most apical point of the gingival margin
    incisal_ras: np.ndarray      # incisal-edge midpoint or cusp tip (as incisal_points)
    crown_height_mm: float       # |z(incisal) - z(zenith)| along RAS z
    zenith_side: str             # "labial" | "lingual" relative to the tooth centroid
    n_margin_vertices: int
    flags: tuple[str, ...]


def clinical_crown(jaw: JawMesh, frame: "AnatomicalFrame", fdi: int, *,
                   labial_only: bool = False) -> ClinicalCrown | None:
    """Gingival zenith, incisal point and clinical crown height of one tooth (13..23 or 33..43).

    Margin = vertices of the tooth joined by a mesh edge to a gingiva (label 0) or other-tooth
    vertex; the edge of an object (label OTHER) on the crown is not a margin, and an object that reaches the gingiva
    (part of the margin under it) gives the flag MARGIN_COVERED_BY_OBJECT - on the labial half only when
    ``labial_only``. Zenith = mean of the margin vertices within 0.05 mm of the most apical one (apical =
    +z for the upper jaw, -z for the lower, RAS). ``labial_only`` restricts the margin to its
    labial half (recommended when the value is compared with a frontal photo). Returns None if
    the tooth is missing or has no margin. For the lower jaw the mesh must share the frame's scan
    coordinates (confirm with occlusion_check).
    """
    f = int(fdi)
    if f not in _CROWN_TEETH[jaw.jaw]:
        raise ValueError(f"clinical_crown supports 13..23 (upper) and 33..43 (lower); got {f} for the {jaw.jaw} jaw")
    if not jaw.has_tooth(f):
        return None
    rot, origin = frame.rotation, frame.origin_scan
    idx = jaw.tooth_indices(f)
    margin_mask = jaw.boundary_vertex_mask()[idx]
    if not margin_mask.any():
        return None
    pts = _ras(jaw.vertices[idx], rot, origin)
    centroid = pts.mean(axis=0)
    coef = _arch_fit(jaw, rot, origin)
    tangent = _arch_tangent(coef, float(centroid[0]))
    labial = np.array([-tangent[1], tangent[0], 0.0])
    centres = _ras(np.array([jaw.tooth_centroid(t) for t in jaw.present_teeth()]), rot, origin)
    if (centroid - centres.mean(axis=0)) @ labial < 0:  # outward = away from the arch centre
        labial = -labial
    margin = pts[margin_mask]
    flags: list[str] = []
    if labial_only:
        lab = margin[(margin - centroid) @ labial > 0]
        if len(lab):
            margin = lab
        else:
            flags.append("NO_LABIAL_MARGIN")
    covered = pts[jaw.covered_margin_mask()[idx]]      # an object (label OTHER) over the gingival margin
    if len(covered) and (not labial_only or ((covered - centroid) @ labial > 0).any()):
        flags.append("MARGIN_COVERED_BY_OBJECT")
    occl = _occlusal_sign(jaw.jaw)
    apical = -occl * margin[:, 2]
    zenith = margin[apical >= apical.max() - ZENITH_TOL_MM].mean(axis=0)
    incisal = _incisal_point_ras(pts, fdi_iso.tooth_type(f), tangent, occl)
    side = "labial" if (zenith - centroid) @ labial > 0 else "lingual"
    if side == "lingual":
        flags.append("ZENITH_LINGUAL")
    if -occl * (zenith[2] - incisal[2]) <= 0:
        flags.append("ZENITH_NOT_APICAL_TO_INCISAL")
    if coef is None:
        flags.append("ARCH_TANGENT_FALLBACK")
    if not frame.quality.get("side_check", False):
        flags.append("FRAME_SIDE_CHECK_FAILED")
    return ClinicalCrown(f, zenith, incisal, float(abs(incisal[2] - zenith[2])), side,
                         int(margin_mask.sum()), tuple(flags))
