"""Cross-checks photo <-> scan <-> metadata (spec 5.7). All of them are warnings in `contradictions`;
none blocks the analysis. MVP: date gap, midline photo vs scan, scale plausibility (iris), and the scan
occlusion warning. Tooth presence, Angle class and OJ/OB checks need FDI and the occlusion analyzers (v1).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from ...core.config import Config
from ...core.types import Calibration, ContradictionResult, ImageState, IssueResult, ParameterResult

DATE_GAP_DAYS = 30
MIDLINE_MM = 1.0
MIDLINE_RATIO = 0.15
SCALE_PLAUSIBILITY_REL = 0.15


@dataclass
class ScanFacts:
    """What the cross-checks need from the scan (filled from the STL module)."""
    scan_id: str | None = None
    scan_day: int = 0
    occlusion_verified: bool | None = None       # None: not checked (no lower arch, or no STL)
    occlusion_reason: str | None = None
    lower_to_upper_midline_mm: float | None = None  # + lower midline toward the patient's right
    width_11_mm: float | None = None
    # the tooth labels agree with the geometry (quadrants 1/5 on the patient's right): None = not checked (no mesh)
    side_check: bool | None = None
    side_violations: list[int] = field(default_factory=list)


def scan_side_warning(scan: ScanFacts) -> list[IssueResult]:
    """A scan whose labels contradict its geometry (mirrored export or swapped labels) is not used, and says so
    (audit P1-12: the failed check used to be dropped and millimetres were computed from the scan)."""
    if scan.side_check is False:
        teeth = ", ".join(str(f) for f in scan.side_violations) or "-"
        return [IssueResult("SCAN_SIDE_CHECK_FAILED", "warning", {"teeth": teeth})]
    return []


def date_gap(states: list[ImageState], scan: ScanFacts, cfg: Config, lang: str = "uk") -> list[ContradictionResult]:
    out = []
    for s in states:
        if s.status != "analyzed" or s.days_from_first_scan is None:
            continue
        gap = s.days_from_first_scan - scan.scan_day
        if abs(gap) > DATE_GAP_DAYS:
            out.append(ContradictionResult(
                "PHOTO_SCAN_DATE_GAP", "low",
                [{"kind": "photo", "ref": s.image_id, "value": gap, "unit": "day", "calibration_id": None},
                 {"kind": "stl", "ref": scan.scan_id or "scan", "value": 0, "unit": "day", "calibration_id": None}],
                {"days": abs(gap), "direction": cfg.text("dir.earlier" if gap < 0 else "dir.later", lang)},
                resolution_hint_key="hint.check_timepoint"))
    return out


def occlusion_warning(scan: ScanFacts) -> list[IssueResult]:
    if scan.occlusion_verified is False:
        return [IssueResult("STL_OCCLUSION_UNVERIFIED", "warning", {"reason": scan.occlusion_reason or "-"})]
    return []


def midline_photo_scan(params: list[ParameterResult], scan: ScanFacts, cfg: Config, lang: str = "uk") -> list[ContradictionResult]:
    """#46 on the IO frontal photo vs the lower-to-upper midline offset of the scan in occlusion. Not run
    when the scan occlusion is not verified (spec 6.5)."""
    if scan.occlusion_verified is not True or scan.lower_to_upper_midline_mm is None:
        return []
    p = next((x for x in params if x.key == "occlusion.midline.lower_to_upper_offset" and x.status == "determined"), None)
    if p is None:
        return []
    stl = scan.lower_to_upper_midline_mm
    if p.unit == "mm":
        mismatch = abs(p.value - stl) > MIDLINE_MM
    elif p.unit == "ratio" and scan.width_11_mm:
        mismatch = abs(p.value - stl / scan.width_11_mm) > MIDLINE_RATIO
    else:
        return []
    if not mismatch:
        return []
    unit_txt = cfg.text("summary.unit_mm" if p.unit == "mm" else "summary.ratio_of_11", lang)
    photo_txt = f"{p.value:+.2f} {unit_txt}"
    return [ContradictionResult(
        "MIDLINE_PHOTO_SCAN_MISMATCH", "medium",
        [{"kind": "photo", "ref": p.source_image_ids[0] if p.source_image_ids else "photo", "value": p.value,
          "unit": p.unit, "calibration_id": p.calibration_id},
         {"kind": "stl", "ref": scan.scan_id or "scan", "value": round(stl, 2), "unit": "mm", "calibration_id": None}],
        {"photo": photo_txt, "stl": f"{stl:+.2f} {cfg.text('summary.unit_mm', lang)}"}, [p.parameter_id],
        resolution_hint_key="hint.check_timepoint")]


def scale_plausibility(states: list[ImageState], cals: list[Calibration], cfg: Config) -> list[ContradictionResult]:
    """L1 vs the horizontal visible iris diameter (control only; mm are never computed from the iris)."""
    expected = float(cfg.conventions.get("iris_diameter_mm", 11.7))
    by_id = {s.image_id: s for s in states}
    out = []
    for c in cals:
        if c.kind != "stl_tooth_scale" or not c.usable or c.image_id not in by_id:
            continue
        s = by_id[c.image_id]
        diam = [float(np.linalg.norm(s.lm(a).xy - s.lm(b).xy)) for a, b in (("ir_r_lat", "ir_r_med"), ("ir_l_lat", "ir_l_med"))
                if s.has(a, b)]
        if not diam:
            continue
        # A control, not a measurement: the iris lies outside the incisor plane, so no millimetres are reported
        # for it - only the ratio of the size the L1 scale implies to the population prior.
        ratio = float(np.mean(diam)) * c.scale_mm_per_px / expected
        if abs(ratio - 1.0) > SCALE_PLAUSIBILITY_REL:
            out.append(ContradictionResult(
                "SCALE_PLAUSIBILITY", "low",
                [{"kind": "photo", "ref": c.image_id, "value": round(ratio, 3), "unit": "ratio", "calibration_id": c.calibration_id},
                 {"kind": "metadata", "ref": "prior:iris_diameter", "value": expected, "unit": "mm", "calibration_id": None}],
                {"ratio": f"{ratio:.2f}"}, resolution_hint_key="hint.check_scale"))
    return out
