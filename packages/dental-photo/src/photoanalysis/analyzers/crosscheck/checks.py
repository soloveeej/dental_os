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
    scan_day: int | None = None                  # the scan's days_from_anchor; None: not known
    occlusion_verified: bool | None = None       # None: not checked (no lower arch, or no STL)
    occlusion_reason: str | None = None
    lower_to_upper_midline_mm: float | None = None  # + lower midline toward the patient's right
    width_11_mm: float | None = None
    # the tooth labels agree with the geometry (quadrants 1/5 on the patient's right): None = not checked (no mesh)
    side_check: bool | None = None
    side_violations: list[int] = field(default_factory=list)
    # dental-seg withheld the scan (refused it, deferred its labelling, units unknown): nothing is measured from it
    not_usable: list[str] = field(default_factory=list)
    supernumerary_near: list[int] = field(default_factory=list)   # dental-seg codes 2xx: a supernumerary tooth there
    # audit P2-03: what says the scan may be mirrored although its labels agree with its geometry ("incisor_widths",
    # "midline"); filled by `scan_possibly_mirrored`
    possibly_mirrored: list[str] = field(default_factory=list)

    @property
    def usable(self) -> bool:
        return not self.not_usable and self.side_check is not False


def scan_side_warning(scan: ScanFacts) -> list[IssueResult]:
    """A scan whose labels contradict its geometry (mirrored export or swapped labels) is not used, and says so
    (audit P1-12: the failed check used to be dropped and millimetres were computed from the scan); so is a scan
    dental-seg withheld (audit P2-02)."""
    out = []
    if scan.not_usable:
        out.append(IssueResult("SCAN_NOT_USABLE", "warning", {"reasons": "; ".join(scan.not_usable)}))
    if scan.side_check is False:
        teeth = ", ".join(str(f) for f in scan.side_violations) or "-"
        out.append(IssueResult("SCAN_SIDE_CHECK_FAILED", "warning", {"teeth": teeth}))
    return out


def date_gap(states: list[ImageState], scan: ScanFacts, cfg: Config, lang: str = "uk") -> list[ContradictionResult]:
    out = []
    for s in states:
        if s.status != "analyzed" or s.days_from_anchor is None or scan.scan_day is None:
            continue
        gap = s.days_from_anchor - scan.scan_day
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


def mirror_fits(photo: float, stl: float, tol: float) -> bool:
    """Photo and scan disagree beyond `tol`, the scan's value with the opposite sign agrees within it, and the flip
    matters by at least one tolerance (|p - s| - |p + s| = 2 min(|p|, |s|) on opposite sides: both at least tol/2)."""
    return abs(photo - stl) > tol and abs(photo + stl) <= tol and abs(photo - stl) - abs(photo + stl) >= tol


def _midline_pair(params: list[ParameterResult], scan: ScanFacts):
    """The photo's #46 and the scan's offset in the photo's unit, with the tolerance; None when not comparable."""
    if scan.occlusion_verified is not True or scan.lower_to_upper_midline_mm is None:
        return None
    p = next((x for x in params if x.key == "occlusion.midline.lower_to_upper_offset" and x.status == "determined"), None)
    if p is None or p.value is None:
        return None
    stl = scan.lower_to_upper_midline_mm
    if p.unit == "mm":
        return p, stl, MIDLINE_MM
    if p.unit == "ratio" and scan.width_11_mm:
        return p, stl / scan.width_11_mm, MIDLINE_RATIO
    return None


def midline_photo_scan(params: list[ParameterResult], scan: ScanFacts, cfg: Config, lang: str = "uk") -> list[ContradictionResult]:
    """#46 on the IO frontal photo vs the lower-to-upper midline offset of the scan in occlusion. Not run
    when the scan occlusion is not verified (spec 6.5). A disagreement that the opposite side explains is
    `scan_possibly_mirrored`'s, not this one's."""
    pair = _midline_pair(params, scan)
    if pair is None:
        return []
    p, stl_cmp, tol = pair
    stl = scan.lower_to_upper_midline_mm
    if not abs(p.value - stl_cmp) > tol or mirror_fits(p.value, stl_cmp, tol):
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


def scan_possibly_mirrored(params: list[ParameterResult], cals: list[Calibration], scan: ScanFacts, cfg: Config,
                           lang: str = "uk") -> list[ContradictionResult]:
    """Audit P2-03 (the platform's request ЗК-12): a scan mirrored before its segmentation keeps labels that agree
    with its geometry, so the side check cannot see it. Two comparisons with the photos can: the widths of 11 and 21
    agree with the photo only once they change places (`widths_swapped` of an L1), and the midline offsets of photo
    and scan disagree in a way the opposite side explains (`mirror_fits` with the midline tolerance). Either gives
    this contradiction and fills `scan.possibly_mirrored`; it never decides a side - the doctor checks the scan export
    and the photos' parity (needs_review). The tolerances are those of the two checks themselves."""
    evidence: list[str] = []
    refs: list[dict] = []
    for c in cals:
        if c.kind == "stl_tooth_scale" and "widths_swapped" in (c.failure_reasons or []):
            evidence.append("incisor_widths")
            refs.append({"kind": "photo", "ref": c.image_id, "value": None, "unit": None, "calibration_id": None})
            break
    pair = _midline_pair(params, scan)
    if pair is not None and mirror_fits(pair[0].value, pair[1], pair[2]):
        evidence.append("midline")
        p = pair[0]
        refs.append({"kind": "photo", "ref": p.source_image_ids[0] if p.source_image_ids else "photo",
                     "value": p.value, "unit": p.unit, "calibration_id": p.calibration_id})
    if not evidence:
        return []
    scan.possibly_mirrored = evidence
    refs = refs[:1] + [{"kind": "stl", "ref": scan.scan_id or "scan",
                        "value": None if scan.lower_to_upper_midline_mm is None else round(scan.lower_to_upper_midline_mm, 2),
                        "unit": None if scan.lower_to_upper_midline_mm is None else "mm", "calibration_id": None}]
    what = ", ".join(cfg.text(f"mirror.{e}", lang) for e in evidence)
    params_ids = [pair[0].parameter_id] if "midline" in evidence else []
    return [ContradictionResult("SCAN_POSSIBLY_MIRRORED", "medium", refs, {"evidence": what}, params_ids,
                                resolution_hint_key="hint.check_scan_mirror")]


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
