"""Quality control rules (spec 4.5): the instant loop runs these on every upload (<= 3 s).

Each rule returns zero or one `QualityIssue`. Thresholds come from config/qc_rules.yaml; rules whose
inputs are absent (no mask, no landmark, no EXIF) are skipped, never guessed. Model-based checks
(SALIVA, MIRROR_FOG, GLASSES, HAIR_OCCLUSION) need the QC head's probabilities.
"""
from __future__ import annotations

import math
from typing import Any, Callable

import numpy as np

from ...core.config import Config
from ...core.geometry import mask_bbox
from ...core.types import ImageState, QCResult, QualityIssue

FRONTAL_EO = {"eo_frontal_rest", "eo_frontal_lips_apart", "eo_frontal_smile"}
IO_VIEWS = {"io_frontal_occlusion", "io_frontal_open", "io_buccal", "io_occlusal", "io_overjet"}
EO_VIEWS = {"eo_frontal_rest", "eo_frontal_lips_apart", "eo_frontal_smile", "eo_smile_closeup",
            "eo_oblique_smile", "eo_profile_rest", "eo_profile_smile"}


def _applies(rule: dict[str, Any], view: str) -> bool:
    views = rule.get("views", "all")
    if views == "all":
        return True
    if views == "io":
        return view in IO_VIEWS
    if views == "eo":
        return view in EO_VIEWS
    return view in views


def _lightness(pixels: np.ndarray) -> np.ndarray:
    import cv2

    lab = cv2.cvtColor(pixels, cv2.COLOR_RGB2LAB)
    return lab[..., 0].astype(np.float32) * (100.0 / 255.0)


def _roi_mask(state: ImageState) -> np.ndarray | None:
    teeth = state.mask_of("teeth_region")
    if teeth is not None and teeth.area > 0:
        return teeth.mask
    pts = [lm.xy for lm in state.landmarks.values()]
    if len(pts) >= 3:
        arr = np.array(pts)
        x0, y0 = np.floor(arr.min(axis=0)).astype(int)
        x1, y1 = np.ceil(arr.max(axis=0)).astype(int)
        m = np.zeros(state.image.pixels.shape[:2], bool)
        m[max(0, y0):y1 + 1, max(0, x0):x1 + 1] = True
        return m
    return None


def _issue(code: str, severity: str, affects: list[str], confidence: float = 0.9, measured: float | None = None,
           threshold: float | None = None, region=None, **params: Any) -> QualityIssue:
    return QualityIssue(code=code, severity=severity, confidence=float(np.clip(confidence, 0, 1)),
                        affects=affects, measured_value=None if measured is None else float(measured),
                        threshold=None if threshold is None else float(threshold), region=region, params=params)


# --- individual rules ------------------------------------------------------------------------

def rule_blur(state: ImageState, rule: dict, affects: list[str], **_: Any) -> QualityIssue | None:
    import cv2

    pixels = state.image.pixels
    gray = cv2.cvtColor(pixels, cv2.COLOR_RGB2GRAY)
    roi = _roi_mask(state)
    long_side = max(gray.shape)
    f = rule["normalize_long_side_px"] / float(long_side)
    if abs(f - 1.0) > 1e-3:
        gray = cv2.resize(gray, None, fx=f, fy=f, interpolation=cv2.INTER_AREA)
        if roi is not None:
            roi = cv2.resize(roi.astype(np.uint8), (gray.shape[1], gray.shape[0]), interpolation=cv2.INTER_NEAREST) > 0
    lap = cv2.Laplacian(gray.astype(np.float64), cv2.CV_64F)
    values = lap[roi] if roi is not None and roi.any() else lap.ravel()
    var = float(values.var())
    thr = float(rule["min_laplacian_var"])
    if var >= thr:
        return None
    ratio = var / thr
    sev = "blocking" if ratio < rule["blocking_below_ratio"] else "major" if ratio < rule["major_below_ratio"] else "minor"
    return _issue("BLUR", sev, affects, confidence=0.6 + 0.4 * (1 - ratio), measured=var, threshold=thr)


def rule_exposure(state: ImageState, rules: dict, affects_hi: list[str], affects_lo: list[str]) -> list[QualityIssue]:
    hi, lo = rules["EXPOSURE_HIGH"], rules["EXPOSURE_LOW"]
    lstar = _lightness(state.image.pixels)
    roi = _roi_mask(state)
    vals = lstar[roi] if roi is not None and roi.any() else lstar.ravel()
    clipped = float((vals > hi["clip_l_star"]).mean())
    mean_l = float(vals.mean())
    out = []
    if clipped > hi["max_clipped_fraction"] or mean_l > hi["max_mean_l_star"]:
        severe = clipped > 5 * hi["max_clipped_fraction"]
        out.append(_issue("EXPOSURE_HIGH", "blocking" if severe else "major", affects_hi, 0.8,
                          measured=clipped, threshold=hi["max_clipped_fraction"]))
    if mean_l < lo["min_mean_l_star"]:
        severe = mean_l < 0.6 * lo["min_mean_l_star"]
        out.append(_issue("EXPOSURE_LOW", "blocking" if severe else "major", affects_lo, 0.8,
                          measured=mean_l, threshold=lo["min_mean_l_star"]))
    return out


def rule_specular(state: ImageState, rule: dict, affects: list[str], **_: Any) -> QualityIssue | None:
    import cv2

    teeth = state.mask_of("teeth_region")
    if teeth is None or teeth.area == 0:
        return None
    hsv = cv2.cvtColor(state.image.pixels, cv2.COLOR_RGB2HSV).astype(np.float32)
    v, s = hsv[..., 2] / 255.0, hsv[..., 1] / 255.0
    glare = (v > rule["min_value"]) & (s < rule["max_saturation"]) & teeth.mask
    frac = float(glare.sum()) / teeth.area
    if frac <= rule["max_fraction_of_teeth"]:
        return None
    sev = "major" if frac > rule["major_fraction_of_teeth"] else "minor"
    return _issue("SPECULAR_GLARE", sev, affects, 0.8, measured=frac, threshold=rule["max_fraction_of_teeth"],
                  region=mask_bbox(glare))


def _overlap_fraction(state: ImageState, classes: list[str]) -> tuple[float, np.ndarray | None]:
    teeth = state.mask_of("teeth_region")
    if teeth is None or teeth.area == 0:
        return 0.0, None
    union = np.zeros_like(teeth.mask)
    found = False
    for m in state.masks:
        if m.cls in classes:
            union |= m.mask
            found = True
    if not found:
        return 0.0, None
    inter = union & teeth.mask
    return float(inter.sum()) / teeth.area, inter


def rule_mirror_edge(state: ImageState, rule: dict, affects: list[str], **_: Any) -> QualityIssue | None:
    frac, inter = _overlap_fraction(state, ["mirror_edge"])
    if inter is None or frac <= rule["min_overlap_fraction_of_teeth"]:
        return None
    return _issue("MIRROR_EDGE", "major", affects, 0.85, measured=frac, threshold=rule["min_overlap_fraction_of_teeth"],
                  region=mask_bbox(inter))


def rule_obstruction(state: ImageState, rule: dict, affects: list[str], **_: Any) -> QualityIssue | None:
    frac, inter = _overlap_fraction(state, rule["classes"])
    if inter is None or frac <= rule["max_fraction_of_teeth"]:
        return None
    sev = "blocking" if frac > 5 * rule["max_fraction_of_teeth"] else "major"
    return _issue("OBSTRUCTION", sev, affects, 0.85, measured=frac, threshold=rule["max_fraction_of_teeth"],
                  region=mask_bbox(inter))


def rule_framing_posterior(state: ImageState, rule: dict, affects: list[str], teeth_text: str = "", **_: Any) -> QualityIssue | None:
    """Buccal views: the teeth mask must reach the inner edge of the cheek retractor on the posterior
    side (right buccal: molars on the image left; left buccal: on the image right; spec 4.3)."""
    if state.view_type != "io_buccal" or state.side not in ("right", "left"):
        return None
    teeth, retr = state.mask_of("teeth_region"), state.mask_of("retractor")
    if teeth is None or retr is None or teeth.area == 0 or retr.area == 0:
        return None
    w = state.image.width
    tx = np.nonzero(teeth.mask.any(axis=0))[0]
    rx = np.nonzero(retr.mask.any(axis=0))[0]
    if state.side == "right":  # posterior = image left
        inner = rx[rx < tx.min()]
        gap = float(tx.min() - inner.max()) if inner.size else 0.0
    else:
        inner = rx[rx > tx.max()]
        gap = float(inner.min() - tx.max()) if inner.size else 0.0
    if gap / w <= rule["max_gap_fraction_of_width"]:
        return None
    return _issue("FRAMING_POSTERIOR", "major", affects, 0.7, measured=gap / w, threshold=rule["max_gap_fraction_of_width"],
                  teeth=teeth_text)


def rule_framing_face(state: ImageState, rule: dict, affects: list[str], **_: Any) -> QualityIssue | None:
    h, w = state.image.height, state.image.width
    m = rule["margin_fraction"]
    present = [state.landmarks[n] for n in rule["required_points"] if n in state.landmarks]
    if not present:
        return None
    worst = min(min(lm.x / w, 1 - lm.x / w, lm.y / h, 1 - lm.y / h) for lm in present)
    if worst >= m:
        return None
    return _issue("FRAMING_FACE", "major", affects, 0.8, measured=worst, threshold=m)


def rule_head_roll(state: ImageState, rule: dict, affects: list[str], **_: Any) -> QualityIssue | None:
    if not state.has("pu_r", "pu_l"):
        return None
    v = state.landmarks["pu_l"].xy - state.landmarks["pu_r"].xy  # image-left -> image-right
    roll = math.degrees(math.atan2(v[1], v[0]))
    if abs(roll) <= rule["max_deg"]:
        return None
    return _issue("HEAD_ROLL", "major" if abs(roll) > rule["major_deg"] else "minor", affects, 0.9,
                  measured=roll, threshold=rule["max_deg"])


def rule_head_yaw_pitch(state: ImageState, rule: dict, affects: list[str], **_: Any) -> QualityIssue | None:
    p = state.head_pose
    if p is None:
        return None
    over_yaw = abs(p.yaw_deg) > rule["max_yaw_deg"]
    over_pitch = abs(p.pitch_deg) > rule["max_pitch_deg"]
    if not (over_yaw or over_pitch):
        return None
    measured = p.yaw_deg if over_yaw else p.pitch_deg
    thr = rule["max_yaw_deg"] if over_yaw else rule["max_pitch_deg"]
    return _issue("HEAD_YAW_PITCH", "major", affects, 0.8, measured=measured, threshold=thr)


def profile_fh_angle(state: ImageState) -> float | None:
    """Angle of FH' (t -> or_s) to the image horizontal; + when the anterior end is higher.
    Profiles: nose to the right for a right profile (spec 4.3)."""
    if not state.has("t", "or_s"):
        return None
    t, o = state.landmarks["t"].xy, state.landmarks["or_s"].xy
    dx = o[0] - t[0]
    if state.side == "left":
        dx = -dx
    return math.degrees(math.atan2(t[1] - o[1], dx))


def rule_head_pitch_profile(state: ImageState, rule: dict, affects: list[str], **_: Any) -> QualityIssue | None:
    ang = profile_fh_angle(state)
    if ang is None or abs(ang) <= rule["max_deg"]:
        return None
    return _issue("HEAD_PITCH_PROFILE", "minor", affects, 0.6, measured=ang, threshold=rule["max_deg"])


def rule_io_plane_tilt(state: ImageState, rule: dict, affects: list[str], **_: Any) -> QualityIssue | None:
    if not state.has("ie_13", "ie_23"):
        return None
    v = state.landmarks["ie_23"].xy - state.landmarks["ie_13"].xy
    ang = math.degrees(math.atan2(v[1], v[0]))
    if abs(ang) <= rule["max_deg"]:
        return None
    return _issue("IO_PLANE_TILT", "minor", affects, 0.7, measured=ang, threshold=rule["max_deg"])


def rule_retraction(state: ImageState, rule: dict, affects: list[str], **_: Any) -> QualityIssue | None:
    lip = state.mask_of("lip_upper")
    if lip is None or not state.has("gz_11", "ie_11", "gz_21", "ie_21"):
        return None
    covered = []
    for t in ("11", "21"):
        gz, ie = state.landmarks[f"gz_{t}"].xy, state.landmarks[f"ie_{t}"].xy
        y0, y1 = sorted([gz[1], gz[1] + (ie[1] - gz[1]) / 3.0])
        x = int(round((gz[0] + ie[0]) / 2))
        ys = np.arange(int(math.floor(y0)), int(math.ceil(y1)) + 1)
        ys = ys[(ys >= 0) & (ys < lip.mask.shape[0])]
        if ys.size == 0 or not 0 <= x < lip.mask.shape[1]:
            continue
        covered.append(float(lip.mask[ys, x].mean()))
    if not covered or max(covered) <= rule["max_cervical_cover_fraction"]:
        return None
    return _issue("RETRACTION_INCOMPLETE", "minor", affects, 0.7, measured=max(covered),
                  threshold=rule["max_cervical_cover_fraction"])


def rule_not_in_occlusion(state: ImageState, rule: dict, affects: list[str], **_: Any) -> QualityIssue | None:
    """Vertical dark gap between upper and lower teeth in the lateral thirds of the dentition
    (anterior open bite with posterior contact is not an error)."""
    teeth, dark = state.mask_of("teeth_region"), state.mask_of("oral_dark_space")
    if teeth is None or dark is None or teeth.area == 0:
        return None
    x0, _, bw, _ = mask_bbox(teeth.mask)
    cols = [c for c in range(int(x0), int(x0 + bw)) if c < x0 + bw / 3 or c >= x0 + 2 * bw / 3]
    ratios = []
    for c in cols:
        col_t = np.nonzero(teeth.mask[:, c])[0]
        if col_t.size < 4:
            continue
        span = col_t.max() - col_t.min() + 1
        gap = int(dark.mask[col_t.min():col_t.max() + 1, c].sum())
        crown = (span - gap) / 2.0
        if crown > 0:
            ratios.append(gap / crown)
    if not ratios:
        return None
    med = float(np.median(ratios))
    if med <= rule["max_gap_fraction_of_crown"]:
        return None
    return _issue("NOT_IN_OCCLUSION", "major", affects, 0.7, measured=med, threshold=rule["max_gap_fraction_of_crown"])


def rule_low_resolution(state: ImageState, rule: dict, affects: list[str], **_: Any) -> QualityIssue | None:
    measured, thr = None, None
    if state.has("cp_12_11", "cp_11_21"):
        measured = float(np.linalg.norm(state.landmarks["cp_12_11"].xy - state.landmarks["cp_11_21"].xy))
        thr = rule["min_width_11_px"]
    elif state.has("pu_r", "pu_l") and state.view_type in FRONTAL_EO:
        measured = float(np.linalg.norm(state.landmarks["pu_r"].xy - state.landmarks["pu_l"].xy))
        thr = rule["min_interpupillary_px"]
    if measured is None or measured >= thr:
        return None
    return _issue("LOW_RESOLUTION", "blocking" if measured < 0.5 * thr else "major", affects, 0.9,
                  measured=measured, threshold=thr)


def rule_wide_angle(state: ImageState, rule: dict, affects: list[str], **_: Any) -> QualityIssue | None:
    f35 = state.image.camera.focal_length_35mm
    if f35 is None or f35 >= rule["min_focal_35mm"]:
        return None
    return _issue("WIDE_ANGLE_CLOSE", "minor", affects, 0.9, measured=f35, threshold=rule["min_focal_35mm"])


def rule_compression(state: ImageState, rule: dict, affects: list[str], **_: Any) -> QualityIssue | None:
    q = state.image.jpeg_quality
    if q is None or q >= rule["min_jpeg_quality"]:
        return None
    return _issue("HEAVY_COMPRESSION", "minor", affects, 0.8, measured=q, threshold=rule["min_jpeg_quality"])


def rule_qc_head(code: str, state: ImageState, rule: dict, affects: list[str], qc_head: dict[str, float] | None = None,
                 **_: Any) -> QualityIssue | None:
    if not qc_head or code not in qc_head:
        return None
    p = float(qc_head[code])
    if p <= rule["min_probability"]:
        return None
    return _issue(code, "major", affects, p, measured=p, threshold=rule["min_probability"])


RULES: dict[str, Callable[..., QualityIssue | None]] = {
    "BLUR": rule_blur,
    "SPECULAR_GLARE": rule_specular,
    "MIRROR_EDGE": rule_mirror_edge,
    "OBSTRUCTION": rule_obstruction,
    "FRAMING_POSTERIOR": rule_framing_posterior,
    "FRAMING_FACE": rule_framing_face,
    "HEAD_ROLL": rule_head_roll,
    "HEAD_YAW_PITCH": rule_head_yaw_pitch,
    "HEAD_PITCH_PROFILE": rule_head_pitch_profile,
    "IO_PLANE_TILT": rule_io_plane_tilt,
    "RETRACTION_INCOMPLETE": rule_retraction,
    "NOT_IN_OCCLUSION": rule_not_in_occlusion,
    "LOW_RESOLUTION": rule_low_resolution,
    "WIDE_ANGLE_CLOSE": rule_wide_angle,
    "HEAVY_COMPRESSION": rule_compression,
}
QC_HEAD_CODES = ("SALIVA", "MIRROR_FOG", "GLASSES", "HAIR_OCCLUSION")


def base_usable_for(cfg: Config, state: ImageState) -> list[str]:
    spec = cfg.view(state.view_type)
    if "usable_for_by_side" in spec:
        return list(spec["usable_for_by_side"].get(state.side, []))
    if "usable_for_by_arch" in spec:
        return list(spec["usable_for_by_arch"].get(state.arch, []))
    return list(spec.get("usable_for", []))


def assess_quality(state: ImageState, cfg: Config, lang: str = "uk", qc_head: dict[str, float] | None = None,
                   duplicate_of: str | None = None) -> QCResult:
    rules = cfg.qc_rules["rules"]
    base = base_usable_for(cfg, state)
    view = state.view_type

    def affects_of(code: str) -> list[str]:
        a = cfg.qc_rules["affects"][code]
        return list(base) if a == "all" else [g for g in a if g in base] or list(a)

    issues: list[QualityIssue] = []
    for code, fn in RULES.items():
        rule = rules[code]
        if not rule.get("enabled", True) or not _applies(rule, view):
            continue
        teeth_text = cfg.text("qc.framing_posterior_default_teeth", lang) if code == "FRAMING_POSTERIOR" else ""
        issue = fn(state, rule, affects_of(code), teeth_text=teeth_text)
        if issue is not None:
            issues.append(issue)
    if _applies(rules["EXPOSURE_HIGH"], view):
        issues.extend(rule_exposure(state, rules, affects_of("EXPOSURE_HIGH"), affects_of("EXPOSURE_LOW")))
    for code in QC_HEAD_CODES:
        rule = rules[code]
        if rule.get("enabled", True) and _applies(rule, view):
            issue = rule_qc_head(code, state, rule, affects_of(code), qc_head=qc_head)
            if issue is not None:
                issues.append(issue)
    if duplicate_of is not None:
        issues.append(_issue("DUPLICATE", "minor", affects_of("DUPLICATE"), 0.95, of=duplicate_of))

    grading = cfg.qc_rules["grading"]
    score = 1.0 - sum(grading["penalty"][i.severity] for i in issues)
    score = float(np.clip(score, 0.0, 1.0))
    removed = {g for i in issues if i.severity == "blocking" for g in i.affects}
    usable = [g for g in base if g not in removed]
    thr = grading["grade_thresholds"]
    if (base and not usable) or score < thr["poor"]:
        grade, usable = "unusable", []
    elif score >= thr["good"]:
        grade = "good"
    elif score >= thr["acceptable"]:
        grade = "acceptable"
    else:
        grade = "poor"
    advice = []
    for i in issues:
        info = cfg.code(i.code, "quality_issue")
        params = {k: v for k, v in i.params.items() if isinstance(v, (str, int, float))}
        advice.append({"code": i.code, "message_key": info["message_key"], "params": params,
                       "text": cfg.text(info["message_key"], lang, **params)})
    return QCResult(score=score, grade=grade, issues=issues, usable_for=usable, retake_advice=advice)
