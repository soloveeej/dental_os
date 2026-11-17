"""Frontal face and smile parameters, MVP (spec 5.2; table 14.1).

Geometry is taken on the normalized image after the case-level parity decision: a mirrored photo has been
flipped back and its landmark names swapped (core.mirror), so on every frontal view the patient's right is
on the image left. Directions come from the pupils (or, on a smile close-up, from the canine tips), never
from the image axes (spec 4.3).

Each parameter is computed on the usable images of the views listed in the catalog, in that order, and the
first determined result is reported. Continuous values carry a Monte Carlo CI (spec 6.4): landmark sigmas,
the calibration's relative sigma and a symmetric head-pose term for the soft-tissue points that lie in front
of the incisor plane (conventions.yaml `depth_prior_mm`). Confidence = the share of the MC samples within the
catalog tolerance of their median - a spread, not a calibrated probability of being right (audit P2-15);
categories report the share of MC samples in the reported class.

Millimetres come only from a calibration of a kind the catalog allows for the parameter, through
`core.units.px_to_mm` (spec 6.2); otherwise the value is a ratio of the basis named in the catalog.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Callable

import numpy as np

from ...calibration.l1 import calibrations_for
from ...core.config import Config
from ...core.confidence import N_SAMPLES, sample_pose_angles, seeded_rng, summarize
from ...core.types import Calibration, ImageState, IssueResult, Landmark, ParameterResult
from ...core.units import MmRuleError, px_to_mm
from ..masks.geometry import border_landmark

ESTIMATED_SIGMA_FACTOR = 2.0   # landmarks marked "estimated" (or "occluded" with a position) count with 2x sigma
UNKNOWN_POSE_SIGMA_DEG = 6.0   # no pose estimate: wide symmetric pose term
TAU_ARC = 0.1                  # spec 5.2: smile-arc threshold, widths of 11 (calibrated on doctor labels)
ARC_RATIO_BOUNDS = (0.5, 2.0)  # spec 5.2: consonant when 0.5 <= s_i / s_l <= 2
TOUCH_TOL = 0.05               # spec 5.2: incisal edge touches the lower lip when |d| < 0.05 width of 11
HIGH_LINE_GD = 0.05            # gingival band above the zeniths of 11/21 that makes the lip line high [verify]
LOW_LINE_FRACTION = 0.75       # Tjan 1984: low smile line < 75 % of the crown visible
MIDLINE_REF_MAX_DEG = 2.0      # spec 5.2: facial midline vs interpupillary perpendicular
GINGIVAL_FDI = (13, 12, 11, 21, 22, 23)
REGION = "incisor_plane"
VISIBLE = ("visible",)
POSITIONED = ("visible", "estimated")
ANY_POSITION = ("visible", "estimated", "occluded")


class Undetermined(Exception):
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


@dataclass
class FrontalContext:
    cfg: Config
    case_id: str
    calibrations: list[Calibration] = field(default_factory=list)
    stl_crowns: dict[int, tuple[float, float]] = field(default_factory=dict)  # fdi -> (clinical crown mm, 1 sigma)
    states: list[ImageState] = field(default_factory=list)
    n: int = N_SAMPLES

    def prior(self, name: str) -> float:
        return float(self.cfg.conventions["scale_priors_mm"][name])


# --- vectorised 2D helpers; arrays are (n, 2) or (2,) --------------------------------------------------------
def _norm(v: np.ndarray) -> np.ndarray:
    return np.linalg.norm(v, axis=-1)


def _unit(v: np.ndarray) -> np.ndarray:
    return v / _norm(v)[..., None]


def _dot(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return np.sum(a * b, axis=-1)


def _cross(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]


def _down(e_r: np.ndarray) -> np.ndarray:
    cand = np.stack([-e_r[..., 1], e_r[..., 0]], axis=-1)
    return cand * np.where(cand[..., 1] < 0, -1.0, 1.0)[..., None]


def _offset_along(p: np.ndarray, a: np.ndarray, d: np.ndarray, axis: np.ndarray) -> np.ndarray:
    """Signed distance from the line (a, d) to p measured along `axis`: p = a + t d + s axis."""
    return _cross(d, p - a) / _cross(d, axis)


def _fit_line(points: list[np.ndarray], weights: list[float]) -> tuple[np.ndarray, np.ndarray]:
    """Weighted total-least-squares line per MC sample; direction oriented down the image."""
    pts = np.stack(points)                       # (k, n, 2)
    w = np.asarray(weights, float)
    w = w / w.sum()
    c = np.tensordot(w, pts, axes=(0, 0))        # (n, 2)
    dv = pts - c[None]
    sxx = np.tensordot(w, dv[..., 0] ** 2, axes=(0, 0))
    syy = np.tensordot(w, dv[..., 1] ** 2, axes=(0, 0))
    sxy = np.tensordot(w, dv[..., 0] * dv[..., 1], axes=(0, 0))
    th = 0.5 * np.arctan2(2.0 * sxy, sxx - syy)
    d = np.stack([np.cos(th), np.sin(th)], axis=-1)
    return c, d * np.where(d[..., 1] < 0, -1.0, 1.0)[..., None]


def _reflect(p: np.ndarray, c: np.ndarray, d: np.ndarray) -> np.ndarray:
    q = p - c
    return c + 2.0 * _dot(q, d)[..., None] * d - q


def _angle_from_up(v: np.ndarray, e_r: np.ndarray) -> np.ndarray:
    """Angle (rad) of v from the face's 'up' direction, positive toward the patient's right."""
    e_up = -_down(e_r)
    return np.arctan2(_dot(v, e_r), _dot(v, e_up))


def _r(x: float, unit: str) -> float:
    return round(float(x), {"mm": 2, "deg": 2, "ratio": 3}.get(unit, 3))


# --- Monte Carlo inputs of one parameter on one image --------------------------------------------------------
class _MC:
    def __init__(self, state: ImageState, key: str, ctx: FrontalContext, salt: str = ""):
        self.state, self.ctx, self.key, self.n = state, ctx, key, ctx.n
        self.rng = seeded_rng(ctx.case_id, key, state.image_id, salt)
        self._cache: dict[object, np.ndarray] = {}
        self.extra: dict[str, Landmark] = {}       # pseudo-landmarks read off masks
        self.used_landmarks: list[str] = []
        self.used_segments: list[str] = []
        self.depth = {k: (float(v[0]), float(v[1])) for k, v in ctx.cfg.conventions["depth_prior_mm"].items()}

    def lm(self, name: str, allow: tuple[str, ...] = POSITIONED) -> Landmark:
        lm = self.extra.get(name) or self.state.lm(name)
        if lm is None or lm.visibility not in allow:
            raise Undetermined("LANDMARK_OCCLUDED")
        return lm

    def has(self, name: str, allow: tuple[str, ...] = POSITIONED) -> bool:
        lm = self.extra.get(name) or self.state.lm(name)
        return lm is not None and lm.visibility in allow

    def p(self, name: str, allow: tuple[str, ...] = POSITIONED) -> np.ndarray:
        if name in self._cache:
            return self._cache[name]
        lm = self.lm(name, allow)
        sigma = lm.sigma_px * (1.0 if lm.visibility == "visible" else ESTIMATED_SIGMA_FACTOR)
        pts = np.repeat(lm.xy[None, :], self.n, axis=0)
        pts[1:] += self.rng.normal(0.0, max(sigma, 1e-6), size=(self.n - 1, 2))
        self._cache[name] = pts
        if name in self.state.landmarks and name not in self.used_landmarks:
            self.used_landmarks.append(name)
        return pts

    def angles(self, kind: str) -> np.ndarray:
        key = ("pose", kind)
        if key not in self._cache:
            pose = self.state.head_pose
            if pose is None:
                self._cache[key] = sample_pose_angles(None, UNKNOWN_POSE_SIGMA_DEG, self.n, self.rng)
            else:
                measured = pose.yaw_deg if kind == "yaw" else pose.pitch_deg
                self._cache[key] = sample_pose_angles(measured, pose.sigma_deg, self.n, self.rng)
        return self._cache[key]

    def shifted(self, name: str, axis: np.ndarray, kind: str, px_per_mm: float) -> np.ndarray:
        """Landmark samples plus the image shift of a point lying `depth_prior_mm` in front of the incisor
        plane under the (symmetric) yaw or pitch term. Points without a depth prior are returned as is."""
        pts = self.p(name)
        if name not in self.depth:
            return pts
        key = ("shift", name, kind)
        if key not in self._cache:
            depth = self.rng.uniform(*self.depth[name], size=self.n)
            shift = depth * np.sin(np.radians(self.angles(kind))) * px_per_mm
            shift[0] = 0.0
            self._cache[key] = shift
        return pts + self._cache[key][:, None] * np.asarray(axis, float)

    def scale(self, cal: Calibration) -> np.ndarray:
        """Scale samples (mm/px). The single conversion path of spec 6.2 guards region and image."""
        s0 = px_to_mm(1.0, cal, image_id=self.state.image_id, region=REGION)
        key = ("scale", cal.calibration_id)
        if key not in self._cache:
            s = np.full(self.n, s0)
            s[1:] *= 1.0 + self.rng.normal(0.0, cal.rel_uncertainty, size=self.n - 1)
            self._cache[key] = s
        return self._cache[key]

    def border(self, cls: str, through: str, down: np.ndarray, which: str, reach_px: float) -> str:
        """Pseudo-landmark on a lip border on the line through landmark `through` along `down`."""
        name = f"{cls}_border_at_{through}"
        if name in self.extra:
            return name
        mask = self.state.mask_of(cls)
        if mask is None:
            raise Undetermined("LANDMARK_OCCLUDED")
        sigma = float(self.ctx.cfg.conventions["mask_border_sigma_px"]["doctor" if mask.source == "doctor" else "model"])
        lm = border_landmark(mask, self.lm(through, ANY_POSITION).xy, down, reach_px, which, name, sigma)
        if lm is None:
            raise Undetermined("LANDMARK_OCCLUDED")
        self.extra[name] = lm
        if mask.segment_id not in self.used_segments:
            self.used_segments.append(mask.segment_id)
        return name


def _frame(mc: _MC, require_pupils: bool = True) -> tuple[np.ndarray, np.ndarray, str]:
    """(toward the patient's right, down the face, reference used)."""
    if mc.has("pu_r") and mc.has("pu_l"):
        e_r, src = _unit(mc.p("pu_r") - mc.p("pu_l")), "interpupillary"
    elif require_pupils:
        raise Undetermined("LANDMARK_OCCLUDED")
    elif mc.has("ie_13") and mc.has("ie_23"):
        e_r, src = _unit(mc.p("ie_13") - mc.p("ie_23")), "canine_tips"
    elif mc.has("ch_r") and mc.has("ch_l"):
        e_r, src = _unit(mc.p("ch_r") - mc.p("ch_l")), "commissures"
    else:
        raise Undetermined("LANDMARK_OCCLUDED")
    return e_r, _down(e_r), src


def _w11(mc: _MC) -> np.ndarray:
    return _norm(mc.p("cp_12_11", ANY_POSITION) - mc.p("cp_11_21", ANY_POSITION))


def _units(ctx: FrontalContext, state: ImageState, key: str) -> tuple[str, Calibration | None]:
    spec = ctx.cfg.param(key)
    kinds = list(spec.get("calibration") or [])
    if spec["unit_calibrated"] == "mm" and kinds:
        cal = calibrations_for(state.image_id, ctx.calibrations, kinds, region=REGION)
        if cal is not None:
            return "mm", cal
    return spec["unit_uncalibrated"], None


def _facial_midline(mc: _MC, e_r: np.ndarray, px_per_mm: float) -> tuple[np.ndarray, np.ndarray]:
    """Least-squares line through g, n_s, sn with weights 1/sigma^2, without the chin (spec 5.2)."""
    names = ("g", "n_s", "sn")
    pts = [mc.shifted(nm, e_r[0], "yaw", px_per_mm) for nm in names]
    w = [1.0 / max(mc.lm(nm).sigma_px, 1e-3) ** 2 for nm in names]
    return _fit_line(pts, w)


# --- result construction ------------------------------------------------------------------------------------
def parameter_id(key: str, fdi: int | None = None) -> str:
    return "p_" + key.replace(".", "_") + (f"_{fdi}" if fdi is not None else "")


def _base(ctx: FrontalContext, state: ImageState | None, key: str, fdi: int | None) -> ParameterResult:
    spec = ctx.cfg.param(key)
    lat = "none" if fdi is None else ("right" if fdi // 10 in (1, 4, 5, 8) else "left")
    return ParameterResult(
        parameter_id=parameter_id(key, fdi), key=key, status="undetermined", unit=spec["unit_uncalibrated"],
        reliability_class=spec["reliability_class"], method_id=spec["method"]["id"],
        method_version=str(spec["method"]["version"]), source_image_ids=[state.image_id] if state else [],
        laterality=lat, fdi=fdi, side_dependent=bool(spec.get("side_dependent", False)))


def undetermined(ctx: FrontalContext, state: ImageState | None, key: str, reason: str,
                 fdi: int | None = None) -> ParameterResult:
    r = _base(ctx, state, key, fdi)
    r.undetermined_reason = reason
    return r


def _evidence(r: ParameterResult, mc: _MC) -> None:
    r.evidence_landmarks = [(mc.state.image_id, n) for n in mc.used_landmarks]
    r.evidence_segments = [(mc.state.image_id, s) for s in mc.used_segments]


def _continuous(ctx: FrontalContext, mc: _MC, key: str, samples: np.ndarray, unit: str, cal: Calibration | None, *,
                value_px: float | None = None, fdi: int | None = None, extras: dict | None = None,
                calibration_required: bool = False, extra_images: list[str] | None = None) -> ParameterResult:
    spec = ctx.cfg.param(key)
    r = _base(ctx, mc.state, key, fdi)
    _evidence(r, mc)
    r.source_image_ids += [i for i in (extra_images or []) if i not in r.source_image_ids]
    finite = np.asarray(samples, float)
    finite = finite[np.isfinite(finite)]
    # spec 6.4: the reported value is the MC median (it equals the plug-in estimate for symmetric errors and
    # keeps the estimate inside its CI for bounded quantities such as the symmetry index)
    summ = summarize(float(np.median(finite)) if finite.size else float("nan"), samples)
    conf = summ.confidence(float(spec["tolerance"][unit]))
    r.unit, r.confidence = unit, round(conf, 4)
    r.calibration_id = cal.calibration_id if cal else None
    r.calibration_required = calibration_required
    r.value_px = None if value_px is None else round(float(value_px), 2)
    r.extras = dict(extras or {})
    if not np.isfinite(summ.estimate):
        r.undetermined_reason = "LOW_CONFIDENCE"
        return r
    if conf < ctx.cfg.min_confidence(key):
        r.undetermined_reason = "LOW_CONFIDENCE"
        r.extras["rejected_value"] = _r(summ.estimate, unit)
        return r
    r.status = "determined"
    r.value = _r(summ.estimate, unit)
    r.value_ci95 = (_r(summ.ci95[0], unit), _r(summ.ci95[1], unit))
    return r


def _categorical(ctx: FrontalContext, mc: _MC, key: str, cats: list[str | None], *, extras: dict | None = None,
                 extra_images: list[str] | None = None, reason_if_none: str = "LANDMARK_OCCLUDED") -> ParameterResult:
    r = _base(ctx, mc.state, key, None)
    _evidence(r, mc)
    r.source_image_ids += [i for i in (extra_images or []) if i not in r.source_image_ids]
    r.unit = "category"
    r.extras = dict(extras or {})
    est = cats[0]
    if est is None:
        r.undetermined_reason = reason_if_none
        return r
    conf = float(np.mean([c == est for c in cats]))
    r.confidence = round(conf, 4)
    r.extras["class_share"] = {c: round(float(np.mean([x == c for x in cats])), 4)
                               for c in ctx.cfg.param(key).get("categories", [])}
    if conf < ctx.cfg.min_confidence(key):
        r.undetermined_reason = "LOW_CONFIDENCE"
        r.extras["rejected_value"] = est
        return r
    r.status, r.value = "determined", est
    return r


def _check_parity(ctx: FrontalContext, state: ImageState, key: str) -> None:
    if ctx.cfg.param(key).get("side_dependent") and (state.parity is None or state.parity.value == "undetermined"):
        raise Undetermined("PARITY_UNDETERMINED")


def _line(a: np.ndarray, b: np.ndarray, label: str, style: str = "measure") -> dict:
    return {"from": [round(float(a[0]), 1), round(float(a[1]), 1)], "to": [round(float(b[0]), 1), round(float(b[1]), 1)],
            "label": label, "style": style}


# --- midlines (#2, #71, #46) and angles (#3, #4, #5) --------------------------------------------------------
def _midline_to_facial(state: ImageState, ctx: FrontalContext, key: str, point: str,
                       allow: tuple[str, ...]) -> ParameterResult:
    _check_parity(ctx, state, key)
    mc = _MC(state, key, ctx)
    e_r, e_d, _ = _frame(mc)
    p = mc.p(point, allow)
    w11 = _w11(mc)
    unit, cal = _units(ctx, state, key)
    scale = mc.scale(cal) if cal else None
    ppm = 1.0 / scale[0] if scale is not None else w11[0] / ctx.prior("visible_width_11")
    c, d = _facial_midline(mc, e_r, ppm)
    off_px = _offset_along(p, c, d, e_r)
    vals = off_px * scale if unit == "mm" else off_px / w11
    span = 1.2 * _norm(mc.p("sn")[0] - mc.p("g")[0])
    foot = p[0] - off_px[0] * e_r[0]
    overlay = {"kind": "midlines", "lines": [
        _line(c[0] - span * d[0], c[0] + 1.6 * span * d[0], "facial_midline", "reference"),
        _line(mc.p("pu_r")[0], mc.p("pu_l")[0], "interpupillary", "reference"),
        _line(foot, p[0], point, "measure")]}
    if state.has("pog_s"):
        overlay["lines"].append(_line(state.lm("g").xy, state.lm("pog_s").xy, "g_sn_pog_s_display", "display"))
    return _continuous(ctx, mc, key, vals, unit, cal, value_px=off_px[0],
                       extras={"overlay": overlay, "ratio_basis_px": round(float(w11[0]), 2)})


def p_upper_midline(state: ImageState, ctx: FrontalContext) -> ParameterResult:
    return _midline_to_facial(state, ctx, "smile.midline.upper_to_facial_offset", "um_inc", POSITIONED)


def p_lower_midline_to_facial(state: ImageState, ctx: FrontalContext) -> ParameterResult:
    # only where the 31/41 contact is actually visible (spec 5.2)
    return _midline_to_facial(state, ctx, "smile.midline.lower_to_facial_offset", "lm_inc", VISIBLE)


def p_lower_to_upper(state: ImageState, ctx: FrontalContext) -> ParameterResult:
    key = "occlusion.midline.lower_to_upper_offset"
    _check_parity(ctx, state, key)
    mc = _MC(state, key, ctx)
    um, lmi = mc.p("um_inc"), mc.p("lm_inc", VISIBLE)
    if mc.has("ie_13") and mc.has("ie_23"):
        h, ref = _unit(mc.p("ie_13") - mc.p("ie_23")), "canine_tips"
    elif mc.has("um_pap"):
        a = _unit(um - mc.p("um_pap"))
        h = np.stack([-a[..., 1], a[..., 0]], axis=-1)
        h = h * np.where(h[..., 0] > 0, -1.0, 1.0)[..., None]  # frontal view: patient right = image left
        ref = "upper_midline_perpendicular"
    else:
        h, ref = np.tile([-1.0, 0.0], (mc.n, 1)), "image_horizontal"
    w11 = _w11(mc)
    unit, cal = _units(ctx, state, key)
    off_px = _dot(lmi - um, h)
    vals = off_px * mc.scale(cal) if unit == "mm" else off_px / w11
    return _continuous(ctx, mc, key, vals, unit, cal, value_px=off_px[0],
                       extras={"horizontal_reference": ref, "ratio_basis_px": round(float(w11[0]), 2),
                               "overlay": {"kind": "midlines", "lines": [_line(um[0], lmi[0], "lower_to_upper")]}})


def p_angulation(state: ImageState, ctx: FrontalContext) -> ParameterResult:
    key = "smile.midline.angulation"
    _check_parity(ctx, state, key)
    mc = _MC(state, key, ctx)
    e_r, _, _ = _frame(mc)
    w11 = _w11(mc) if mc.has("cp_12_11", ANY_POSITION) and mc.has("cp_11_21", ANY_POSITION) else None
    ppm = (w11[0] / ctx.prior("visible_width_11")) if w11 is not None else 10.0
    _, d = _facial_midline(mc, e_r, ppm)
    up_dental = _unit(mc.p("um_pap") - mc.p("um_inc"))
    vals = np.degrees(_angle_from_up(up_dental, e_r) - _angle_from_up(-d, e_r))
    return _continuous(ctx, mc, key, vals, "deg", None)


def _cant(state: ImageState, ctx: FrontalContext, key: str, right: str, left: str) -> ParameterResult:
    _check_parity(ctx, state, key)
    mc = _MC(state, key, ctx)
    e_r, e_d, _ = _frame(mc)
    v = mc.p(right) - mc.p(left)
    vals = np.degrees(np.arctan2(_dot(v, e_d), _dot(v, e_r)))  # + when the patient's right end is lower
    return _continuous(ctx, mc, key, vals, "deg", None,
                       extras={"overlay": {"kind": "midlines", "lines": [
                           _line(mc.p(right)[0], mc.p(left)[0], f"{right}_{left}"),
                           _line(mc.p("pu_r")[0], mc.p("pu_l")[0], "interpupillary", "reference")]}})


def p_occlusal_cant(state: ImageState, ctx: FrontalContext) -> ParameterResult:
    return _cant(state, ctx, "smile.occlusal_cant.interpupillary", "ie_13", "ie_23")


def p_commissure_cant(state: ImageState, ctx: FrontalContext) -> ParameterResult:
    return _cant(state, ctx, "smile.commissure_cant", "ch_r", "ch_l")


# --- vertical display (#14, #15, #16, #17) --------------------------------------------------------------------
def p_rest_display(state: ImageState, ctx: FrontalContext) -> ParameterResult:
    key = "rest.incisor_display"
    mc = _MC(state, key, ctx)
    e_r, e_d, _ = _frame(mc)
    edges = [n for n in ("ie_11", "ie_21") if mc.has(n)]
    if not edges:
        raise Undetermined("LANDMARK_OCCLUDED")
    ie = np.mean([mc.p(n) for n in edges], axis=0)
    unit, cal = _units(ctx, state, key)
    if unit == "mm":
        scale = mc.scale(cal)
        ppm, basis = 1.0 / scale[0], None
    else:
        basis = _norm(mc.p("en_r") - mc.p("en_l"))
        ppm = basis[0] / ctx.prior("intercanthal_width")
    lip = "stms" if mc.has("stms") else "sto"
    top = mc.shifted(lip, e_d[0], "pitch", ppm)
    val_px = _dot(ie - top, e_d)   # + incisors visible below the upper lip
    vals = val_px * scale if unit == "mm" else val_px / basis
    pose = state.head_pose
    return _continuous(ctx, mc, key, vals, unit, cal, value_px=val_px[0],
                       extras={"pitch_deg": None if pose is None else round(pose.pitch_deg, 2),
                               "overlay": {"kind": "midlines", "lines": [_line(top[0], ie[0], "incisor_display")]}})


def _visible_crown_px(mc: _MC, tooth: int, e_d: np.ndarray, reach: float) -> np.ndarray:
    """Visible height of the crown along the face's down axis: from the zenith when it is visible (the whole
    crown shows), otherwise from the lower border of the upper lip, down to the incisal edge."""
    ie = mc.p(f"ie_{tooth}")
    if mc.has(f"gz_{tooth}", VISIBLE):  # an "estimated" zenith is hidden under the lip (spec 12.2)
        top = mc.p(f"gz_{tooth}", VISIBLE)
    else:
        top = mc.p(mc.border("lip_upper", f"ie_{tooth}", e_d[0], "upper_lip_lower", reach))
    return _dot(ie - top, e_d)


def _io_open_crowns(ctx: FrontalContext, teeth: list[int]) -> tuple[ImageState, dict[int, float]] | None:
    """Full crown heights of 11/21 in widths of 11 from an io_frontal_open image (no calibration needed)."""
    for s in ctx.states:
        if s.view_type != "io_frontal_open" or not s.usable_for("tissue_status"):
            continue
        if not s.has("cp_12_11", "cp_11_21"):
            continue
        w = float(np.linalg.norm(s.lm("cp_12_11").xy - s.lm("cp_11_21").xy))
        if w <= 0:
            continue
        down = None
        if s.has("um_pap", "um_inc"):
            down = s.lm("um_inc").xy - s.lm("um_pap").xy
            down = down / np.linalg.norm(down)
        out = {}
        for t in teeth:
            if s.has(f"gz_{t}", f"ie_{t}"):
                v = s.lm(f"ie_{t}").xy - s.lm(f"gz_{t}").xy
                out[t] = float((v @ down) if down is not None else np.linalg.norm(v)) / w
        if out:
            return s, out
    return None


def _crown_fraction(mc: _MC, ctx: FrontalContext, e_d: np.ndarray, allow_prior: bool) -> tuple[np.ndarray, dict]:
    """Share of the clinical crown of 11 (and 21) visible on the smile, MC samples.

    1. STL clinical crown height + L1 on this image (`calibration_required`);
    2. full crown height from io_frontal_open, both in widths of 11 (no calibration);
    3. only when allowed (lip-line category): the W/H prior of the crown of 11 (conventions.yaml)."""
    state = mc.state
    teeth = [t for t in (11, 21) if mc.has(f"ie_{t}")]
    if not teeth:
        raise Undetermined("LANDMARK_OCCLUDED")
    w11 = _w11(mc)
    reach = 3.0 * float(w11[0])
    vis = {t: _visible_crown_px(mc, t, e_d, reach) for t in teeth}
    cal = calibrations_for(state.image_id, ctx.calibrations, ["stl_tooth_scale"], region=REGION)
    crowns = [t for t in teeth if t in ctx.stl_crowns]
    if cal is not None and crowns:
        scale = mc.scale(cal)
        num = np.mean([vis[t] for t in crowns], axis=0) * scale
        den = np.mean([np.r_[ctx.stl_crowns[t][0], ctx.stl_crowns[t][0] + mc.rng.normal(0, ctx.stl_crowns[t][1], mc.n - 1)]
                       for t in crowns], axis=0)
        return num / den, {"mode": "stl_crown_with_l1", "calibration": cal, "teeth": crowns}
    io = _io_open_crowns(ctx, teeth)
    if io is not None:
        io_state, heights = io
        common = [t for t in teeth if t in heights]
        if common:
            num = np.mean([vis[t] for t in common], axis=0) / w11
            den = float(np.mean([heights[t] for t in common]))
            return num / den, {"mode": "io_frontal_open", "image_id": io_state.image_id, "teeth": common}
    if allow_prior:
        wh = ctx.cfg.conventions["crown_wh_prior_11"]
        r = np.r_[wh["mean"], mc.rng.normal(wh["mean"], wh["sd"], mc.n - 1)]
        height = w11 / r
        return np.mean([vis[t] for t in teeth], axis=0) / height, {"mode": "crown_wh_prior", "teeth": teeth}
    raise Undetermined("CALIBRATION_REQUIRED")


def p_smile_display_ratio(state: ImageState, ctx: FrontalContext) -> ParameterResult:
    key = "smile.incisor_display_ratio"
    mc = _MC(state, key, ctx)
    _, e_d, frame = _frame(mc, require_pupils=False)
    frac, info = _crown_fraction(mc, ctx, e_d, allow_prior=False)
    cal = info.get("calibration")
    extra = [info["image_id"]] if info["mode"] == "io_frontal_open" else []
    return _continuous(ctx, mc, key, frac, "ratio", cal, calibration_required=cal is not None, extra_images=extra,
                       extras={"mode": info["mode"], "teeth": info["teeth"], "frame": frame})


def _gingival_display_px(mc: _MC, tooth: int, e_d: np.ndarray, reach: float) -> np.ndarray:
    """Lower border of the upper lip -> zenith, along the down axis; + gingiva visible above the zenith. An
    "estimated" zenith (under the lip) gives a negative value with twice the sigma."""
    gz = mc.p(f"gz_{tooth}")
    border = mc.p(mc.border("lip_upper", f"gz_{tooth}", e_d[0], "upper_lip_lower", reach))
    return _dot(gz - border, e_d)


def p_lip_line(state: ImageState, ctx: FrontalContext) -> ParameterResult:
    key = "smile.lip_line"
    mc = _MC(state, key, ctx)
    _, e_d, frame = _frame(mc, require_pupils=False)
    w11 = _w11(mc)
    reach = 3.0 * float(w11[0])
    if state.mask_of("lip_upper") is None:  # without the lip a gingival band cannot be told from "average"
        raise Undetermined("LANDMARK_OCCLUDED")
    zeniths = [t for t in (11, 21) if mc.has(f"gz_{t}", VISIBLE)]
    extras: dict = {"frame": frame}
    if zeniths:
        gd = np.mean([_gingival_display_px(mc, t, e_d, reach) for t in zeniths], axis=0) / w11
        cats = ["high" if g > HIGH_LINE_GD else "average" for g in gd]
        extras.update(mode="gingival_band", gingival_display_ratio=_r(gd[0], "ratio"))
    else:
        frac, info = _crown_fraction(mc, ctx, e_d, allow_prior=True)
        cats = ["average" if f >= LOW_LINE_FRACTION else "low" for f in frac]
        extras.update(mode=info["mode"], crown_fraction=_r(frac[0], "ratio"))
        if info["mode"] == "io_frontal_open":
            return _categorical(ctx, mc, key, cats, extras=extras, extra_images=[info["image_id"]])
    return _categorical(ctx, mc, key, cats, extras=extras)


def p_gingival_display(state: ImageState, ctx: FrontalContext) -> list[ParameterResult]:
    key = "smile.gingival_display"
    out = []
    for tooth in GINGIVAL_FDI:
        try:
            out.append(_gingival_one(state, ctx, key, tooth))
        except Undetermined as u:
            out.append(undetermined(ctx, state, key, u.reason, fdi=tooth))
    return out


def _gingival_one(state: ImageState, ctx: FrontalContext, key: str, tooth: int) -> ParameterResult:
    _check_parity(ctx, state, key)
    mc = _MC(state, key, ctx, salt=str(tooth))
    _, e_d, frame = _frame(mc, require_pupils=False)
    w11 = _w11(mc)
    reach = 3.0 * float(w11[0])
    unit, cal = _units(ctx, state, key)
    if mc.has(f"gz_{tooth}"):
        val_px = _gingival_display_px(mc, tooth, e_d, reach)
        mode = "lip_to_zenith"
    elif cal is not None and tooth in ctx.stl_crowns and mc.has(f"ie_{tooth}"):
        # zenith under the lip: display = -(crown height - visible height), from the STL crown and L1
        vis_px = _dot(mc.p(f"ie_{tooth}") - mc.p(mc.border("lip_upper", f"ie_{tooth}", e_d[0], "upper_lip_lower", reach)), e_d)
        h, sd = ctx.stl_crowns[tooth]
        h_s = np.r_[h, h + mc.rng.normal(0, sd, mc.n - 1)]
        scale = mc.scale(cal)
        vals = vis_px * scale - h_s
        return _continuous(ctx, mc, key, vals, "mm", cal, value_px=None, fdi=tooth,
                           extras={"mode": "stl_crown_lip_covers_zenith", "frame": frame})
    else:
        raise Undetermined("LANDMARK_OCCLUDED")
    vals = val_px * mc.scale(cal) if unit == "mm" else val_px / w11
    return _continuous(ctx, mc, key, vals, unit, cal, value_px=val_px[0], fdi=tooth,
                       extras={"mode": mode, "frame": frame, "ratio_basis_px": round(float(w11[0]), 2)})


# --- smile arc (#18) and incisal edge to lower lip (#19) ------------------------------------------------------
def _arc_sags(mc: _MC) -> tuple[np.ndarray, np.ndarray | None, np.ndarray, dict]:
    """s_i and s_l in widths of 11 (spec 5.2); s_l is None without a lower-lip mask."""
    e_r, e_d, frame = _frame(mc, require_pupils=False)
    centrals = [n for n in ("ie_11", "ie_21") if mc.has(n)]
    if not centrals:
        raise Undetermined("LANDMARK_OCCLUDED")
    c13, c23 = mc.p("ie_13"), mc.p("ie_23")
    mid = np.mean([mc.p(n) for n in centrals], axis=0)
    w11 = _w11(mc)
    canine_dir = _unit(c13 - c23)
    s_i = _offset_along(mid, c23, canine_dir, e_d) / w11   # + convex downward
    s_l = None
    info = {"frame": frame, "centrals": centrals}
    if mc.state.mask_of("lip_lower") is not None:
        reach = 4.0 * float(w11[0])
        try:
            names = [mc.border("lip_lower", n, e_d[0], "lower_lip_upper", reach) for n in ("ie_13", "ie_23", *centrals)]
        except Undetermined:  # the lip border is not found under one of the points: no s_l
            names = None
        if names:
            b13, b23 = mc.p(names[0]), mc.p(names[1])
            bm = np.mean([mc.p(n) for n in names[2:]], axis=0)
            s_l = _offset_along(bm, b23, _unit(b13 - b23), e_d) / w11
            info["lower_lip_points"] = [[round(float(v), 1) for v in x[0]] for x in (b13, bm, b23)]
    info["points"] = {"canine_r": c13[0].round(1).tolist(), "canine_l": c23[0].round(1).tolist(), "central": mid[0].round(1).tolist()}
    return s_i, s_l, w11, info


def _arc_category(si: float, sl: float | None) -> str | None:
    if si < -TAU_ARC:
        return "reverse"
    if abs(si) <= TAU_ARC:
        return "flat"
    if sl is None:
        return None  # consonant vs non-consonant needs the lower lip
    lo, hi = ARC_RATIO_BOUNDS
    if sl > TAU_ARC and lo <= si / sl <= hi:
        return "consonant"
    return "non_consonant"


def p_smile_arc(state: ImageState, ctx: FrontalContext) -> ParameterResult:
    key = "smile.arc"
    mc = _MC(state, key, ctx)
    s_i, s_l, _, info = _arc_sags(mc)
    cats = [_arc_category(float(a), None if s_l is None else float(b))
            for a, b in zip(s_i, s_l if s_l is not None else [None] * len(s_i))]
    extras = {"s_i": _r(s_i[0], "ratio"), "s_l": None if s_l is None else _r(s_l[0], "ratio"), "tau": TAU_ARC,
              "overlay": {"kind": "smile_arc", **info}}
    return _categorical(ctx, mc, key, cats, extras=extras)


def p_sag_ratio(state: ImageState, ctx: FrontalContext) -> ParameterResult:
    key = "smile.arc.sag_ratio"
    mc = _MC(state, key, ctx)
    s_i, s_l, _, info = _arc_sags(mc)
    if s_l is None:
        raise Undetermined("LANDMARK_OCCLUDED")
    if abs(float(s_l[0])) < 0.02:  # lower lip practically straight: the ratio is not meaningful
        raise Undetermined("LOW_CONFIDENCE")
    return _continuous(ctx, mc, key, s_i / s_l, "ratio", None,
                       extras={"s_i": _r(s_i[0], "ratio"), "s_l": _r(s_l[0], "ratio")})


def p_incisal_lip_contact(state: ImageState, ctx: FrontalContext) -> ParameterResult:
    key = "smile.incisal_lower_lip_contact"
    mc = _MC(state, key, ctx)
    _, e_d, frame = _frame(mc, require_pupils=False)
    edges = [n for n in ("ie_11", "ie_21") if mc.has(n, ANY_POSITION)]
    if not edges:
        raise Undetermined("LANDMARK_OCCLUDED")
    w11 = _w11(mc)
    reach = 3.0 * float(w11[0])
    ds = []
    for n in edges:
        b = mc.p(mc.border("lip_lower", n, e_d[0], "lower_lip_upper", reach))
        ds.append(_dot(b - mc.p(n, ANY_POSITION), e_d) / w11)   # + gap between edge and lip
    d = np.mean(ds, axis=0)
    cats = ["touching" if abs(x) < TOUCH_TOL else ("not_touching" if x > 0 else "covered") for x in d]
    return _categorical(ctx, mc, key, cats, extras={"distance_ratio": _r(d[0], "ratio"), "frame": frame})


# --- proportions and symmetry (#6 - #12) ------------------------------------------------------------------------
def _vertical(mc: _MC, a: str, b: str, e_d: np.ndarray) -> np.ndarray:
    return _dot(mc.p(b) - mc.p(a), e_d)


def p_thirds(state: ImageState, ctx: FrontalContext) -> ParameterResult:
    key = "face.thirds"
    mc = _MC(state, key, ctx)
    _, e_d, _ = _frame(mc)
    up, mid, low = _vertical(mc, "tr", "g", e_d), _vertical(mc, "g", "sn", e_d), _vertical(mc, "sn", "me_s", e_d)
    total = up + mid + low
    return _continuous(ctx, mc, key, up / mid, "ratio", None,
                       extras={"thirds": [_r(up[0] / total[0], "ratio"), _r(mid[0] / total[0], "ratio"),
                                          _r(low[0] / total[0], "ratio")]})


def p_middle_lower(state: ImageState, ctx: FrontalContext) -> ParameterResult:
    key = "face.middle_to_lower_third"
    mc = _MC(state, key, ctx)
    _, e_d, _ = _frame(mc)
    return _continuous(ctx, mc, key, _vertical(mc, "g", "sn", e_d) / _vertical(mc, "sn", "me_s", e_d), "ratio", None)


def _lips(mc: _MC) -> tuple[str, str]:
    if mc.has("stms") and mc.has("stmi"):
        return "stms", "stmi"
    if mc.has("sto"):
        return "sto", "sto"  # closed lips: stms = stmi = sto
    raise Undetermined("LANDMARK_OCCLUDED")


def p_lower_third(state: ImageState, ctx: FrontalContext) -> ParameterResult:
    key = "face.lower_third_proportion"
    mc = _MC(state, key, ctx)
    _, e_d, _ = _frame(mc)
    up, lo = _lips(mc)
    return _continuous(ctx, mc, key, _vertical(mc, "sn", up, e_d) / _vertical(mc, lo, "me_s", e_d), "ratio", None)


SYMMETRY_PAIRS = (("ex_r", "ex_l"), ("en_r", "en_l"), ("al_r", "al_l"), ("ch_r", "ch_l"), ("go_s_r", "go_s_l"))


def p_symmetry(state: ImageState, ctx: FrontalContext) -> ParameterResult:
    key = "face.symmetry_index"
    mc = _MC(state, key, ctx)
    e_r, _, _ = _frame(mc)
    ipd = _norm(mc.p("pu_r") - mc.p("pu_l"))
    c, d = _facial_midline(mc, e_r, ipd[0] / ctx.prior("interpupillary_distance"))
    pairs = [(a, b) for a, b in SYMMETRY_PAIRS if mc.has(a) and mc.has(b)]
    if len(pairs) < 2:
        raise Undetermined("LANDMARK_OCCLUDED")
    devs = [_norm(mc.p(a) - _reflect(mc.p(b), c, d)) for a, b in pairs]
    return _continuous(ctx, mc, key, np.mean(devs, axis=0) / ipd, "ratio", None,
                       extras={"pairs": [f"{a}/{b}" for a, b in pairs]})


def p_chin(state: ImageState, ctx: FrontalContext) -> ParameterResult:
    key = "face.chin_deviation"
    _check_parity(ctx, state, key)
    mc = _MC(state, key, ctx)
    e_r, _, _ = _frame(mc)
    ipd = _norm(mc.p("pu_r") - mc.p("pu_l"))
    unit, cal = _units(ctx, state, key)
    scale = mc.scale(cal) if cal else None
    ppm = 1.0 / scale[0] if scale is not None else ipd[0] / ctx.prior("interpupillary_distance")
    c, d = _facial_midline(mc, e_r, ppm)
    pog = mc.shifted("pog_s", e_r[0], "yaw", ppm)
    off_px = _offset_along(pog, c, d, e_r)
    vals = off_px * scale if unit == "mm" else off_px / ipd
    return _continuous(ctx, mc, key, vals, unit, cal, value_px=off_px[0])


def _rest_vertical(state: ImageState, ctx: FrontalContext, key: str, which: str) -> ParameterResult:
    mc = _MC(state, key, ctx)
    _, e_d, _ = _frame(mc)
    up, lo = _lips(mc)
    unit, cal = _units(ctx, state, key)
    basis = _vertical(mc, "sn", "me_s", e_d)
    scale = mc.scale(cal) if cal else None
    ppm = 1.0 / scale[0] if scale is not None else basis[0] / ctx.prior("sn_me_s")
    sn = mc.shifted("sn", e_d[0], "pitch", ppm)
    top = mc.shifted(up, e_d[0], "pitch", ppm)
    bottom = mc.shifted(lo, e_d[0], "pitch", ppm)
    val_px = _dot(top - sn, e_d) if which == "upper_lip" else _dot(bottom - top, e_d)
    vals = val_px * scale if unit == "mm" else val_px / basis
    return _continuous(ctx, mc, key, vals, unit, cal, value_px=val_px[0])


def p_upper_lip(state: ImageState, ctx: FrontalContext) -> ParameterResult:
    return _rest_vertical(state, ctx, "rest.upper_lip_length", "upper_lip")


def p_interlabial(state: ImageState, ctx: FrontalContext) -> ParameterResult:
    return _rest_vertical(state, ctx, "rest.interlabial_gap", "gap")


# --- case level --------------------------------------------------------------------------------------------------
FRONTAL_PARAMETERS: dict[str, Callable[[ImageState, FrontalContext], ParameterResult | list[ParameterResult]]] = {
    "smile.midline.upper_to_facial_offset": p_upper_midline,
    "smile.midline.lower_to_facial_offset": p_lower_midline_to_facial,
    "occlusion.midline.lower_to_upper_offset": p_lower_to_upper,
    "smile.midline.angulation": p_angulation,
    "smile.occlusal_cant.interpupillary": p_occlusal_cant,
    "smile.commissure_cant": p_commissure_cant,
    "rest.incisor_display": p_rest_display,
    "smile.incisor_display_ratio": p_smile_display_ratio,
    "smile.lip_line": p_lip_line,
    "smile.gingival_display": p_gingival_display,
    "smile.arc": p_smile_arc,
    "smile.arc.sag_ratio": p_sag_ratio,
    "smile.incisal_lower_lip_contact": p_incisal_lip_contact,
    "face.thirds": p_thirds,
    "face.middle_to_lower_third": p_middle_lower,
    "face.lower_third_proportion": p_lower_third,
    "face.symmetry_index": p_symmetry,
    "face.chin_deviation": p_chin,
    "rest.upper_lip_length": p_upper_lip,
    "rest.interlabial_gap": p_interlabial,
}


def _candidates(states: list[ImageState], views: list[str]) -> list[ImageState]:
    ordered = []
    for v in views:
        same = [s for s in states if s.view_type == v and s.status == "analyzed"]
        ordered += sorted(same, key=lambda s: -(s.qc.score if s.qc else 0.0))
    return ordered


def _run(fn: Callable, state: ImageState, ctx: FrontalContext, key: str) -> list[ParameterResult]:
    try:
        res = fn(state, ctx)
    except (Undetermined, MmRuleError) as u:
        reason = u.reason if isinstance(u, Undetermined) else "CALIBRATION_REQUIRED"
        if key == "smile.gingival_display":
            return [undetermined(ctx, state, key, reason, fdi=t) for t in GINGIVAL_FDI]
        return [undetermined(ctx, state, key, reason)]
    return res if isinstance(res, list) else [res]


def compute_frontal_parameters(ctx: FrontalContext, keys: list[str] | None = None) -> tuple[list[ParameterResult], list[IssueResult]]:
    """One result per catalog key (per FDI for the gingival display): the first determined over the
    usable images of the catalog views in their order; otherwise the reason from the preferred view."""
    results: list[ParameterResult] = []
    for key in keys or list(FRONTAL_PARAMETERS):
        spec = ctx.cfg.param(key)
        groups = spec.get("qc_groups", [])
        per_slot: dict[int | None, list[ParameterResult]] = {}
        cands = _candidates(ctx.states, spec["views"])
        for s in cands:
            if groups and not any(s.usable_for(g) for g in groups):
                rs = ([undetermined(ctx, s, key, "QC_UNUSABLE", fdi=t) for t in GINGIVAL_FDI]
                      if key == "smile.gingival_display" else [undetermined(ctx, s, key, "QC_UNUSABLE")])
            else:
                rs = _run(FRONTAL_PARAMETERS[key], s, ctx, key)
            for r in rs:
                per_slot.setdefault(r.fdi, []).append(r)
        if not cands:
            slots = GINGIVAL_FDI if key == "smile.gingival_display" else (None,)
            results += [undetermined(ctx, None, key, "VIEW_MISSING", fdi=t) for t in slots]
            continue
        for _, rs in per_slot.items():
            determined = [r for r in rs if r.status == "determined"]
            results.append(determined[0] if determined else rs[0])
    return results, midline_reference_warnings(ctx)


def midline_reference_warnings(ctx: FrontalContext) -> list[IssueResult]:
    """Facial midline (g, n_s, sn) vs the perpendicular to the interpupillary line through the pupil midpoint;
    > 2 deg -> MIDLINE_REFERENCE_DISAGREE (asymmetry or head turn), spec 5.2."""
    out = []
    for s in ctx.states:
        if s.status != "analyzed" or s.view_type not in ("eo_frontal_rest", "eo_frontal_lips_apart", "eo_frontal_smile"):
            continue
        if not s.has("g", "n_s", "sn", "pu_r", "pu_l"):
            continue
        e_r = _unit(s.lm("pu_r").xy - s.lm("pu_l").xy)
        _, d = _fit_line([s.lm(n).xy[None] for n in ("g", "n_s", "sn")],
                         [1.0 / max(s.lm(n).sigma_px, 1e-3) ** 2 for n in ("g", "n_s", "sn")])
        ang = abs(math.degrees(math.atan2(_cross(_down(e_r), d[0]), _dot(_down(e_r), d[0]))))
        if ang > MIDLINE_REF_MAX_DEG:
            out.append(IssueResult("MIDLINE_REFERENCE_DISAGREE", "info", {"deg": round(ang, 1)}, [s.image_id]))
    return out
