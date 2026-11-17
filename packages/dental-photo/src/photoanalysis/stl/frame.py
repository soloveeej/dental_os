"""Patient anatomical frame (RAS) from the segmented upper arch.

RAS: x -> patient right, y -> anterior, z -> superior; right-handed, x = y x z. Only geometry
and FDI labels are used, never the axes of the export, so the frame is invariant to rigid
transforms of the input (Y-up vs Z-up exports included).

1. Provisional occlusal direction: smallest principal axis of the tooth centroids when the arch
   is two-dimensional enough, otherwise the gingiva-to-crown direction; its sign points from the
   gingiva (label 0) toward the crowns.
2. Occlusal plane: weighted least-squares plane through the tip region of every tooth (vertices
   in the most occlusal 20 % of the tooth's extent along the current axis; equal weight per
   tooth; third molars excluded), re-selected with the fitted normal until it converges; a tooth
   whose tip centroid lies > 2 mm off the plane is dropped (at most a quarter of the teeth).
3. z = plane normal oriented from the occlusal surface toward the upper gingiva.
4. y = posterior reference -> anterior reference (11/21 centroids), projected onto the plane.
5. x = y x z.
6. Origin = 11/21 contact zone (lateral and anteroposterior position) at the incisal level
   (mean incisal-edge height of 11 and 21); without a contact (gap > 1.5 mm) the mean of the
   11 and 21 incisal points.
7. Side check: teeth of quadrants 1/5 must have x > 0, quadrants 2/6 x < 0. A failure is
   reported in quality["side_check"], never silently corrected.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np

from ..core import fdi as fdi_iso
from .io import JawMesh
from .teeth import (CONTACT_ZONE_TOL_MM, MAX_CONTACT_GAP_MM, _arch_fit, _arch_tangent, _contact_zone,
                    _incisal_point_ras, _ras)

METHOD = "occlusal_plane_ls_v1"
SIDE_CHECK_REASON = "labels inconsistent with geometry (mirrored mesh or wrong FDI)"


@dataclass(frozen=True)
class FrameParams:
    """Settings of the frame construction (see docs/stl-geometry.md)."""

    tip_fraction: float = 0.2           # occlusal share of each tooth's extent used for the plane
    max_iterations: int = 10
    plane_outlier_mm: float = 2.0       # tip centroid farther off the plane -> tooth dropped
    min_planar_spread_mm: float = 3.0   # 2nd principal std of tooth centroids needed for PCA
    min_sign_margin_mm: float = 0.5     # gingiva-to-tip distance below which the sign is "weak"
    max_contact_gap_mm: float = MAX_CONTACT_GAP_MM
    contact_zone_tol_mm: float = CONTACT_ZONE_TOL_MM


@dataclass(frozen=True, eq=False)
class AnatomicalFrame:
    """Rigid map from scan coordinates to the patient RAS frame (mm)."""

    scan_to_ras: np.ndarray   # (4, 4) homogeneous, rotation rows = x_right, y_anterior, z_superior
    origin_scan: np.ndarray   # (3,) RAS origin in scan coordinates
    x_right: np.ndarray       # (3,) unit axes in scan coordinates
    y_anterior: np.ndarray
    z_superior: np.ndarray
    quality: dict[str, Any]

    @property
    def rotation(self) -> np.ndarray:
        return self.scan_to_ras[:3, :3]

    @property
    def ras_to_scan(self) -> np.ndarray:
        inv = np.eye(4)
        inv[:3, :3] = self.rotation.T
        inv[:3, 3] = self.origin_scan
        return inv

    @property
    def side_check(self) -> bool:
        return bool(self.quality.get("side_check", False))

    def to_ras(self, points_scan: np.ndarray) -> np.ndarray:
        return to_ras(self, points_scan)

    def vectors_to_ras(self, vectors_scan: np.ndarray) -> np.ndarray:
        return np.asarray(vectors_scan, dtype=np.float64) @ self.rotation.T

    def from_ras(self, points_ras: np.ndarray) -> np.ndarray:
        return np.asarray(points_ras, dtype=np.float64) @ self.rotation + self.origin_scan


def to_ras(frame: AnatomicalFrame, points_scan: np.ndarray) -> np.ndarray:
    """Map points (3,) or (N, 3) from scan coordinates to RAS."""
    m = frame.scan_to_ras
    return np.asarray(points_scan, dtype=np.float64) @ m[:3, :3].T + m[:3, 3]


@dataclass(frozen=True, eq=False)
class ArchAxes:
    """Axes of one arch in its own scan coordinates (used for the frame and the occlusion check)."""

    jaw: str
    x_right: np.ndarray
    y_anterior: np.ndarray
    z_superior: np.ndarray
    plane_point: np.ndarray    # weighted centroid of the tip regions (on the occlusal plane)
    sign_resolved: bool        # False: no gingiva and no hint, the sign of z is arbitrary
    info: dict[str, Any]


def _unit(v: np.ndarray) -> np.ndarray:
    return v / np.linalg.norm(v)


def _angle_deg(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.degrees(np.arccos(np.clip(_unit(a) @ _unit(b), -1.0, 1.0))))


def _weighted_plane(tips: list[np.ndarray]) -> tuple[np.ndarray, np.ndarray, float, int]:
    pts = np.concatenate(tips)
    w = np.concatenate([np.full(len(t), 1.0 / len(t)) for t in tips])
    w /= w.sum()
    c = w @ pts
    d = pts - c
    evals, evecs = np.linalg.eigh((d * w[:, None]).T @ d)
    return c, evecs[:, 0], float(np.sqrt(max(evals[0], 0.0))), len(pts)


def _references(jaw: JawMesh, centroid: dict[int, np.ndarray]) -> dict[str, Any]:
    """Anterior and posterior reference points: the most mesial and the most distal tooth rank
    present on both sides (third molars last), averaged per side and then between the sides."""
    groups: dict[str, dict[int, list[int]]] = {"right": {}, "left": {}}
    for f in jaw.present_teeth():
        groups[fdi_iso.patient_side(f)].setdefault(fdi_iso.tooth_index(f), []).append(f)

    def point(teeth_by_side: list[list[int]]) -> np.ndarray:
        return np.mean([np.mean([centroid[t] for t in ts], axis=0) for ts in teeth_by_side if ts], axis=0)

    both = [r for r in groups["right"] if r in groups["left"]]
    symmetric = True
    ant = [r for r in (1, 2, 3) if r in both]
    if ant:
        ant_rank, ant_teeth = ant[0], [groups["right"][ant[0]], groups["left"][ant[0]]]
    else:
        front = {s: min((r for r in g if r <= 3), default=None) for s, g in groups.items()}
        if all(v is None for v in front.values()):
            raise ValueError(f"the {jaw.jaw} jaw has no segmented incisors or canines; the anteroposterior axis is undefined")
        ant_rank = max(v for v in front.values() if v is not None)
        ant_teeth = [groups[s][r] for s, r in front.items() if r is not None]
        symmetric = False
    post = [r for r in (7, 6, 5, 4, 3, 2, 8) if r in both and r > ant_rank]
    if post:
        post_teeth = [groups["right"][post[0]], groups["left"][post[0]]]
    else:
        back = {s: max((r for r in g if ant_rank < r <= 7), default=None) or (8 if 8 in g else None)
                for s, g in groups.items()}
        post_teeth = [groups[s][r] for s, r in back.items() if r is not None]
        if not post_teeth:
            raise ValueError(f"the {jaw.jaw} jaw has no teeth distal to the anterior reference; "
                             "the anteroposterior axis is undefined")
        symmetric = False
    return {"anterior_point": point(ant_teeth), "posterior_point": point(post_teeth),
            "anterior_reference": sorted(t for ts in ant_teeth for t in ts),
            "posterior_reference": sorted(t for ts in post_teeth for t in ts),
            "reference_symmetric": symmetric}


def arch_axes(jaw: JawMesh, params: FrameParams | None = None, *,
              superior_hint: np.ndarray | None = None) -> ArchAxes:
    """Occlusal plane and axes of one arch (upper or lower) in its scan coordinates.

    ``superior_hint`` (a vector pointing superiorly) resolves the sign of z when the mesh has
    no gingiva vertices.
    """
    p = params or FrameParams()
    present = jaw.present_teeth()
    use = [f for f in present if fdi_iso.tooth_index(f) != 8]
    if len(use) < 3:
        use = present
    if len(use) < 3:
        raise ValueError(f"the {jaw.jaw} jaw has {len(present)} segmented teeth; at least 3 are needed")
    pts = {f: jaw.tooth_vertices(f) for f in present}
    centroid = {f: v.mean(axis=0) for f, v in pts.items()}
    cents = np.array([centroid[f] for f in use])
    crown_c = cents.mean(axis=0)
    ging = jaw.gingiva_vertices()
    notes: list[str] = []
    # reference vector expected to point from the gingiva toward the crown tips
    if len(ging):
        ref, sign_source = crown_c - ging.mean(axis=0), "gingiva"
    elif superior_hint is not None:
        hint = _unit(np.asarray(superior_hint, dtype=np.float64))
        ref, sign_source = (-hint if jaw.jaw == "upper" else hint), "hint"
    else:
        ref, sign_source = None, "none"
        notes.append(f"{jaw.jaw} jaw: no gingiva and no hint, the sign of z is unresolved")
    evals, evecs = np.linalg.eigh(np.cov((cents - crown_c).T, bias=True))
    planar = np.sqrt(max(evals[1], 0.0)) >= p.min_planar_spread_mm and evals[1] >= 4.0 * evals[0]
    if planar:
        occl, provisional = evecs[:, 0], "pca_arch"
    elif ref is not None and np.linalg.norm(ref) > 0:
        occl, provisional = _unit(ref), f"{sign_source}_to_crown"
    else:
        raise ValueError(f"cannot determine the occlusal direction of the {jaw.jaw} jaw: the arch is too "
                         "narrow for a principal-axis estimate and no gingiva or opposing jaw is available")
    if ref is not None and occl @ ref < 0:
        occl = -occl
    occl_prov = occl.copy()

    def tips_of(direction: np.ndarray, teeth: list[int]) -> list[np.ndarray]:
        out = []
        for f in teeth:
            h = pts[f] @ direction
            out.append(pts[f][h >= h.max() - p.tip_fraction * (h.max() - h.min())])
        return out

    included, excluded = list(use), []
    while True:
        for _ in range(p.max_iterations):
            tips = tips_of(occl, included)
            c, n, rms, n_pts = _weighted_plane(tips)
            n = n if n @ occl >= 0 else -n
            converged = _angle_deg(n, occl) < 1e-6
            occl = n
            if converged:
                break
        resid = {f: float((t.mean(axis=0) - c) @ occl) for f, t in zip(included, tips)}
        worst = max(resid, key=lambda f: abs(resid[f]))
        if abs(resid[worst]) > p.plane_outlier_mm and len(included) > 4 and len(excluded) < len(use) // 4:
            included.remove(worst)
            excluded.append(worst)
            notes.append(f"tooth {worst} excluded from the occlusal plane ({resid[worst]:+.2f} mm off)")
            continue
        break
    margin = None
    if len(ging):
        margin = float((c - ging.mean(axis=0)) @ occl)
        if margin < p.min_sign_margin_mm:
            notes.append(f"weak vertical sign evidence (gingiva only {margin:.2f} mm from the tips)")
    z = np.array(-occl if jaw.jaw == "upper" else occl, dtype=np.float64)
    c = np.array(c, dtype=np.float64)
    refs = _references(jaw, centroid)
    y_raw = refs["anterior_point"] - refs["posterior_point"]
    y_proj = y_raw - (y_raw @ z) * z
    if np.linalg.norm(y_proj) < 1.0:
        raise ValueError(f"the {jaw.jaw} jaw's anterior and posterior references coincide on the occlusal plane")
    y = _unit(y_proj)
    x = np.cross(y, z)
    if not refs["reference_symmetric"]:
        notes.append("anteroposterior reference uses teeth of one side only (asymmetric)")
    info = {"plane_rms_mm": rms, "plane_n_points": n_pts, "plane_teeth": sorted(included),
            "plane_excluded_teeth": sorted(excluded), "plane_tip_fraction": p.tip_fraction,
            "provisional_axis": provisional, "provisional_to_final_deg": _angle_deg(occl_prov, occl),
            "z_sign_source": sign_source, "z_sign_margin_mm": margin,
            "y_plane_tilt_deg": _angle_deg(y_raw, y), "notes": notes, **refs}
    return ArchAxes(jaw.jaw, x, y, z, c, sign_source != "none", info)


def _origin(upper: JawMesh, rot: np.ndarray, o0: np.ndarray, p: FrameParams) -> tuple[np.ndarray, dict[str, Any]]:
    """Origin in scan coordinates and its provenance (o0 = provisional origin)."""
    coef = _arch_fit(upper, rot, o0)

    def incisal(f: int) -> np.ndarray:
        pts = _ras(upper.tooth_vertices(f), rot, o0)
        return _incisal_point_ras(pts, fdi_iso.tooth_type(f), _arch_tangent(coef, float(pts[:, 0].mean())), -1.0)

    info: dict[str, Any] = {"contact_11_21_gap_mm": None, "notes": []}
    if upper.has_tooth(11) and upper.has_tooth(21):
        i11, i21 = incisal(11), incisal(21)
        # x and y come from the contact zone, z is set to the incisal level below
        point, gap, *_ = _contact_zone(upper.tooth_vertices(11), upper.tooth_vertices(21), p.contact_zone_tol_mm)
        info["contact_11_21_gap_mm"] = gap
        if gap <= p.max_contact_gap_mm:
            c = _ras(point, rot, o0)
            c[2] = 0.5 * (i11[2] + i21[2])
            info["origin_method"] = "contact_11_21"
        else:
            c = 0.5 * (i11 + i21)
            info["origin_method"] = "incisal_points_11_21"
            info["notes"].append(f"no 11/21 contact (gap {gap:.2f} mm > {p.max_contact_gap_mm} mm)")
    else:
        mesial = {}
        for f in upper.present_teeth():
            if fdi_iso.tooth_index(f) <= 3:
                s = fdi_iso.patient_side(f)
                if s not in mesial or fdi_iso.tooth_index(f) < fdi_iso.tooth_index(mesial[s]):
                    mesial[s] = f
        if not mesial:
            raise ValueError("the upper jaw has no segmented incisors or canines; the origin is undefined")
        used = sorted(mesial.values())
        c = np.mean([incisal(f) for f in used], axis=0)
        info["origin_method"] = "incisal_points_" + "_".join(str(f) for f in used)
        info["notes"].append(f"11 or 21 missing: origin from the incisal points of {used}")
    return o0 + rot.T @ c, info


def anatomical_frame(upper: JawMesh, lower: JawMesh | None = None,
                     params: FrameParams | None = None) -> AnatomicalFrame:
    """Patient RAS frame of the upper arch; the lower jaw (optional) only confirms the sign of z."""
    p = params or FrameParams()
    if upper.jaw != "upper":
        raise ValueError(f"anatomical_frame needs the upper jaw first, got a {upper.jaw} jaw mesh")
    if lower is not None and lower.jaw != "lower":
        raise ValueError(f"the second argument must be the lower jaw, got a {lower.jaw} jaw mesh")
    notes: list[str] = []
    hint = None
    has_gingiva = len(upper.gingiva_vertices()) > 0
    lower_c = None
    if lower is not None and lower.present_teeth():
        lower_c = np.mean([lower.tooth_centroid(f) for f in lower.present_teeth()], axis=0)
    if not has_gingiva:
        if lower_c is None:
            raise ValueError("cannot resolve the vertical direction: the upper mesh has no gingiva "
                             "vertices (label 0) and no lower jaw was given")
        upper_c = np.mean([upper.tooth_centroid(f) for f in upper.present_teeth()], axis=0)
        hint = upper_c - lower_c
        notes.append("no upper gingiva: vertical sign taken from the lower jaw (assumed below the upper)")
    axes = arch_axes(upper, p, superior_hint=hint)
    notes.extend(axes.info["notes"])
    x, y, z = axes.x_right, axes.y_anterior, axes.z_superior
    confirmed = None
    if lower_c is not None and has_gingiva:
        confirmed = bool((lower_c - axes.plane_point) @ z < 0)
        if not confirmed:
            notes.append("lower jaw is not below the upper occlusal plane (different export frames or "
                         "swapped jaws); z kept from the upper gingiva")
    rot = np.vstack([x, y, z])
    origin, oinfo = _origin(upper, rot, axes.info["anterior_point"], p)
    notes.extend(oinfo.pop("notes"))
    violations = []
    for f in upper.present_teeth():
        xr = float((upper.tooth_centroid(f) - origin) @ x)
        right = fdi_iso.patient_side(f) == "right"
        if (right and xr <= 0) or (not right and xr >= 0):
            violations.append(f)
    side_ok = not violations
    if not side_ok:
        notes.append(f"side check failed: {SIDE_CHECK_REASON}; teeth on the wrong side: {violations}")
    m = np.eye(4)
    m[:3, :3] = rot
    m[:3, 3] = -rot @ origin
    info = {k: v for k, v in axes.info.items() if k not in ("notes", "anterior_point", "posterior_point")}
    quality: dict[str, Any] = {"method": METHOD, **info, "z_sign_source": "lower_jaw" if hint is not None
                               else info["z_sign_source"], "z_confirmed_by_lower": confirmed, **oinfo,
                               "side_check": side_ok, "side_check_reason": None if side_ok else SIDE_CHECK_REASON,
                               "side_violations": violations, "notes": notes}
    for arr in (m, origin, x, y, z):
        arr.setflags(write=False)
    return AnatomicalFrame(m, origin, x, y, z, quality)
