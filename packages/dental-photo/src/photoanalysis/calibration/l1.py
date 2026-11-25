"""Calibration L1 (`stl_tooth_scale`) and L1b (`scale_transfer`), spec 6.1.

L1: s = width of 11/21 from the STL, projected onto the frontal plane of the arch, divided by the visible
width of 11/21 between the contact points cp_12_11, cp_11_21, cp_21_22 (mean of the two teeth). Valid in the
incisor plane of frontal views only.

Q5 condition (spec 6.1): L1 is applied only if the state of 11/21 is the same on the scan and on the photos:
  (1) photos and scan belong to one time point - dates at most `max_date_gap_days` apart;
  (2) no IPR, restoration, veneer, crown or extraction on 11/21 between the scan and the photos
      (treatment plan IPR stages or a doctor's note);
  (3) the scales computed separately from 11 and from 21 agree within `consistency_k` combined sigmas.
Otherwise the calibration is reported with status `failed`, parameters stay in units of the width of 11,
and the warning L1_STATE_MISMATCH carries the reason.

L1b: s = s0 * IC0 / IC with IC the intercanthal width en_r-en_l; requires |yaw| < 5 deg on both images.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from ..core.config import Config
from ..core.geometry import distance
from ..core.types import Calibration, ImageState, IssueResult, TreatmentEvent

WIDTH_CONTACTS = ("cp_12_11", "cp_11_21", "cp_21_22")
TRANSFER_LANDMARKS = ("en_r", "en_l")
# Events that change the mesiodistal width of 11/21 (attachments and brackets do not).
WIDTH_CHANGING = {"ipr", "restoration", "veneer", "crown", "extraction"}
EO_TRANSFER_TARGETS = {"eo_frontal_rest", "eo_frontal_lips_apart", "eo_frontal_smile"}


@dataclass
class StlIncisorWidths:
    """Mesiodistal widths of 11 and 21 from the STL segmentation, projected onto the frontal plane of the
    arch (stl.incisor_widths), and the scan's day from the patient's anchor (None: not known)."""

    width_11_mm: float
    width_21_mm: float
    sigma_mm: float = 0.05
    scan_day: int | None = None
    scan_id: str | None = None


@dataclass
class L1Settings:
    max_date_gap_days: int = 30
    consistency_k: float = 2.0          # condition (3): |s11 - s21| <= k * combined sigma (starting value)
    model_rel_sigma: float = 0.02       # perspective/projection term; spec 6.1 estimates 2-3 % overall
    poor_rel_sigma: float = 0.05        # above this the calibration is `poor` (not used for mm)
    transfer_rel_sigma: float = 0.015   # L1b adds 1-2 % (spec 6.1)
    max_abs_yaw_deg: float = 5.0        # L1b pose condition


@dataclass
class CalibrationOutcome:
    calibration: Calibration | None
    warnings: list[IssueResult] = field(default_factory=list)


def compute_l1(state: ImageState, widths: StlIncisorWidths | None, cfg: Config, *,
               events: list[TreatmentEvent] | None = None, photo_day: int | None = None,
               doctor_same_timepoint: bool = False, settings: L1Settings | None = None,
               lang: str = "uk") -> CalibrationOutcome:
    """L1 on one frontal image. Returns no calibration when the view is not an incisor-plane view, the
    STL widths are missing or a contact point is missing (the parameters then stay in ratios)."""
    st = settings or L1Settings()
    if widths is None or state.view_type not in cfg.views["incisor_plane_views"] or not state.has(*WIDTH_CONTACTS):
        return CalibrationOutcome(None)
    a, b, c = (state.lm(n) for n in WIDTH_CONTACTS)
    if any(lm.visibility != "visible" for lm in (a, b, c)):  # spec 6.1: the VISIBLE width between contacts
        return CalibrationOutcome(None)
    w11 = distance(a.xy, b.xy)
    w21 = distance(b.xy, c.xy)
    if w11 <= 0 or w21 <= 0:
        return CalibrationOutcome(None)
    s11 = widths.width_11_mm / w11
    s21 = widths.width_21_mm / w21
    rel11 = math.hypot(math.hypot(a.sigma_px, b.sigma_px) / w11, widths.sigma_mm / widths.width_11_mm)
    rel21 = math.hypot(math.hypot(b.sigma_px, c.sigma_px) / w21, widths.sigma_mm / widths.width_21_mm)
    scale = 0.5 * (s11 + s21)
    meas_rel = 0.5 * math.hypot(s11 * rel11, s21 * rel21) / scale
    rel = math.hypot(meas_rel, st.model_rel_sigma)

    reasons: list[tuple[str, dict]] = []
    # (1) one time point; both days count from the patient's anchor (audit P2-01)
    if photo_day is None or widths.scan_day is None:
        if not doctor_same_timepoint:
            reasons.append(("photo_date_unknown" if photo_day is None else "scan_date_unknown", {}))
    elif abs(photo_day - widths.scan_day) > st.max_date_gap_days:
        reasons.append(("photo_date_gap", {"days": abs(photo_day - widths.scan_day), "max_days": st.max_date_gap_days}))
    # (2) no width-changing treatment on 11/21 between scan and photos. With one day unknown (the doctor
    # confirmed one time point) every such event within the time-point window of the other counts: it may lie in
    # between; with neither known, every such event counts.
    known = [d for d in (widths.scan_day, photo_day) if d is not None]
    if len(known) == 2:
        lo, hi = sorted(known)
    elif known:
        lo, hi = known[0] - st.max_date_gap_days, known[0] + st.max_date_gap_days
    else:
        lo, hi = -math.inf, math.inf
    for ev in events or []:
        touched = sorted(set(ev.fdi) & {11, 21})
        if ev.kind in WIDTH_CHANGING and touched and lo <= ev.day <= hi:
            reasons.append(("treatment_between", {"fdi": ", ".join(map(str, touched)), "kind": ev.kind}))
    # (3) consistency of the two per-tooth scales
    combined = math.hypot(s11 * rel11, s21 * rel21)
    if abs(s11 - s21) > st.consistency_k * combined:
        # audit P2-03: when the scales agree once the scan's 11 and 21 change places, the scan (or the photo) is
        # probably mirrored - said as such, never used to decide a side
        t11, t21 = widths.width_21_mm / w11, widths.width_11_mm / w21
        r11 = math.hypot(math.hypot(a.sigma_px, b.sigma_px) / w11, widths.sigma_mm / widths.width_21_mm)
        r21 = math.hypot(math.hypot(b.sigma_px, c.sigma_px) / w21, widths.sigma_mm / widths.width_11_mm)
        if abs(t11 - t21) <= st.consistency_k * math.hypot(t11 * r11, t21 * r21):
            reasons.append(("widths_swapped", {}))
        else:
            reasons.append(("widths_inconsistent", {"pct": round(100 * abs(s11 - s21) / scale, 1),
                                                    "tol_pct": round(100 * st.consistency_k * combined / scale, 1)}))

    status = "failed" if reasons else ("poor" if rel > st.poor_rel_sigma else "ok")
    cal = Calibration(
        calibration_id=f"cal_{state.image_id}_l1", image_id=state.image_id, kind="stl_tooth_scale",
        scale_mm_per_px=scale, rel_uncertainty=min(rel, 1.0), valid_region="incisor_plane", status=status,
        reference={"fdi": [11, 21], "stl_width_mm": round(0.5 * (widths.width_11_mm + widths.width_21_mm), 3),
                   "photo_width_px": round(0.5 * (w11 + w21), 2), "width_landmarks": list(WIDTH_CONTACTS),
                   # what the Q5 condition was decided on, so the contract can hold an `ok` to it (audit P1-02)
                   "q5": {"photo_day": photo_day, "scan_day": widths.scan_day,
                          "max_date_gap_days": st.max_date_gap_days,
                          "same_timepoint_by_doctor": bool(doctor_same_timepoint)}},
        failure_reasons=[r for r, _ in reasons],
        details={"scale_11": s11, "scale_21": s21, "rel_sigma_11": rel11, "rel_sigma_21": rel21,
                 "visible_width_px": {"11": w11, "21": w21},
                 "stl_width_mm": {"11": widths.width_11_mm, "21": widths.width_21_mm},
                 "scan_id": widths.scan_id, "photo_day": photo_day, "scan_day": widths.scan_day},
    )
    warnings = []
    if reasons:
        text = "; ".join(_reason_text(cfg, r, p, lang) for r, p in reasons)
        warnings.append(IssueResult("L1_STATE_MISMATCH", "warning", {"reason": text}, [state.image_id]))
    return CalibrationOutcome(cal, warnings)


def _reason_text(cfg: Config, reason: str, params: dict, lang: str) -> str:
    p = dict(params)
    if "kind" in p:
        p["kind"] = cfg.text(f"treatment.{p['kind']}", lang)
    return cfg.text(f"calib.{reason}", lang, **p)


def compute_l1b(target: ImageState, source: ImageState, source_cal: Calibration, cfg: Config, *,
                settings: L1Settings | None = None, lang: str = "uk") -> CalibrationOutcome:
    """Transfer an L1 scale from a frontal EO image (usually the smile) to another frontal EO image of the
    same session through the intercanthal width. The target keeps its own incisor plane."""
    st = settings or L1Settings()
    if (source_cal is None or not source_cal.usable or source_cal.kind != "stl_tooth_scale"
            or target.view_type not in EO_TRANSFER_TARGETS or target.image_id == source.image_id
            or not target.has(*TRANSFER_LANDMARKS) or not source.has(*TRANSFER_LANDMARKS)):
        return CalibrationOutcome(None)
    ic0 = distance(source.lm("en_r").xy, source.lm("en_l").xy)
    ic = distance(target.lm("en_r").xy, target.lm("en_l").xy)
    if ic0 <= 0 or ic <= 0:
        return CalibrationOutcome(None)
    scale = source_cal.scale_mm_per_px * ic0 / ic
    rel = math.sqrt(source_cal.rel_uncertainty ** 2
                    + (math.hypot(source.lm("en_r").sigma_px, source.lm("en_l").sigma_px) / ic0) ** 2
                    + (math.hypot(target.lm("en_r").sigma_px, target.lm("en_l").sigma_px) / ic) ** 2
                    + st.transfer_rel_sigma ** 2)
    reasons: list[str] = []
    warnings: list[IssueResult] = []
    poses = [source.head_pose, target.head_pose]
    if any(p is None for p in poses):
        reasons.append("head_pose_unknown")
    elif any(abs(p.yaw_deg) >= st.max_abs_yaw_deg for p in poses):
        reasons.append("yaw")
        warnings.append(IssueResult("SCALE_TRANSFER_POSE", "warning", {}, [source.image_id, target.image_id]))
    status = "failed" if reasons else ("poor" if rel > st.poor_rel_sigma else "ok")
    cal = Calibration(
        calibration_id=f"cal_{target.image_id}_l1b", image_id=target.image_id, kind="scale_transfer",
        scale_mm_per_px=scale, rel_uncertainty=min(rel, 1.0), valid_region="incisor_plane", status=status,
        reference={"source_calibration_id": source_cal.calibration_id, "transfer_landmarks": list(TRANSFER_LANDMARKS)},
        failure_reasons=reasons,
        details={"intercanthal_px": {"source": ic0, "target": ic}, "source_image_id": source.image_id,
                 "yaw_deg": {"source": poses[0].yaw_deg if poses[0] else None,
                             "target": poses[1].yaw_deg if poses[1] else None}},
    )
    return CalibrationOutcome(cal, warnings)


def calibrate_case(states: list[ImageState], cfg: Config, widths: StlIncisorWidths | None, *,
                   events: list[TreatmentEvent] | None = None, doctor_same_timepoint: bool = False,
                   settings: L1Settings | None = None, lang: str = "uk") -> tuple[list[Calibration], list[IssueResult]]:
    """All L1 and L1b calibrations of a case. L1b sources are frontal EO images with a usable L1, best
    (lowest uncertainty) first; every other frontal EO image with intercanthal points gets a transfer."""
    cals: list[Calibration] = []
    warnings: list[IssueResult] = []
    analyzed = [s for s in states if s.status == "analyzed"]
    for s in analyzed:
        out = compute_l1(s, widths, cfg, events=events, photo_day=s.days_from_anchor,
                         doctor_same_timepoint=doctor_same_timepoint, settings=settings, lang=lang)
        if out.calibration:
            cals.append(out.calibration)
        warnings += out.warnings
    by_id = {s.image_id: s for s in analyzed}
    sources = sorted((c for c in cals if c.usable and by_id[c.image_id].has(*TRANSFER_LANDMARKS)
                      and by_id[c.image_id].view_type in EO_TRANSFER_TARGETS), key=lambda c: c.rel_uncertainty)
    if sources:
        src_cal = sources[0]
        src = by_id[src_cal.image_id]
        for s in analyzed:  # also where the image has its own L1: each parameter lists the kinds it accepts
            if s.image_id == src.image_id:
                continue
            out = compute_l1b(s, src, src_cal, cfg, settings=settings, lang=lang)
            if out.calibration:
                cals.append(out.calibration)
            warnings += out.warnings
    return cals, _dedupe(warnings)


def _dedupe(warnings: list[IssueResult]) -> list[IssueResult]:
    seen: dict[tuple, IssueResult] = {}
    for w in warnings:
        key = (w.code, tuple(sorted(w.params.items())))
        if key in seen:
            seen[key].image_ids = sorted(set(seen[key].image_ids) | set(w.image_ids))
        else:
            seen[key] = w
    return list(seen.values())


def calibrations_for(image_id: str, cals: list[Calibration], kinds: list[str],
                     region: str = "incisor_plane") -> Calibration | None:
    """Best usable calibration of the allowed kinds on this image whose valid region is the region of the
    measurement (kind order = preference)."""
    usable = [c for c in cals if c.image_id == image_id and c.usable and c.kind in kinds and c.valid_region == region]
    if not usable:
        return None
    return sorted(usable, key=lambda c: (kinds.index(c.kind), c.rel_uncertainty))[0]
