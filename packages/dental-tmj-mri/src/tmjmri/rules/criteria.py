"""Measurements -> categorical criteria, with thresholds read from the rules params.

Each function returns a category plus a list of reason codes. A pending [PARAM] never
silently becomes a number: the category is "param_pending"/"not_assessable" and the reason
is "param_pending:<name>".
"""

from __future__ import annotations

import math
import numbers
from dataclasses import dataclass
from typing import Iterable, Mapping, Sequence

from .engine import ParamPending, RuleSet

MRI_GRADED_DJD_FEATURES = ("osteophyte", "surface_erosion", "subcortical_pseudocyst")
DJD_FEATURES = ("osteophyte", "surface_erosion", "subcortical_pseudocyst", "generalized_sclerosis")
INDETERMINATE_FEATURES = ("flattening", "subcortical_sclerosis_local")


def finite_number(value: object) -> float | None:
    """A measurement (an angle, millimetres, days) is a finite real number; anything else is a
    measurement that was not made (None): None, a NaN or an infinity of any float type (a model's
    float32 among them), a boolean, a string. Audit of 2026-11-18, P3-05: a float32 NaN angle was
    read as "normal", an infinity as "anterior", True as "normal", and a NaN stopped the joint's
    assembly; a NaN shift of the disc read as "the disc moves" the same way."""
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        return None
    v = float(value)
    return v if math.isfinite(v) else None


def finite_value(value: object) -> float | int | None:
    """finite_number for a value the findings record: a whole number stays whole (days)."""
    if isinstance(value, numbers.Integral) and not isinstance(value, bool):
        return int(value)
    return finite_number(value)


def pb_criterion(angle_deg: float | None, rules: RuleSet) -> str:
    """Posterior-band junction criterion from its clock angle (section 4.2)."""
    angle_deg = finite_number(angle_deg)
    if angle_deg is None:
        return "not_identified"
    ant = rules.param("pb_anterior_limit_deg")
    post = rules.param("pb_posterior_limit_deg")
    if angle_deg > ant:          # strictly anterior of 11:30
        return "anterior"
    if angle_deg < post:         # strictly posterior of 12:30
        return "posterior"
    return "normal"              # 11:30-12:30 inclusive


@dataclass(frozen=True)
class PbResult:
    criterion: str
    per_method: Mapping[str, str]
    angles: Mapping[str, float | None]
    reasons: tuple[str, ...]
    method_used: str
    borderline: bool = False
    beyond_drace_10deg: bool | None = None


def _secondary_criterion(angle_deg: float | None, rules: RuleSet) -> str | None:
    """Shaefer et al. 2012: an angle > secondary_anterior_limit_deg (0) = anterior displacement."""
    angle_deg = finite_number(angle_deg)
    if angle_deg is None:
        return None
    return "anterior" if angle_deg > rules.param("secondary_anterior_limit_deg") else "normal"


def pb_assess(angles_by_method: Mapping[str, float | None], rules: RuleSet,
              tangent_offset_deg: float | None = None, aspect_assumed_square: bool = False) -> PbResult:
    """Posterior-band criterion on one slice (section 4.2; decision 2026-10-31, items 1 and 5).

    * The primary method (condyle_centre_vertical) decides: anterior > +15 deg, posterior
      < -15 deg, normal in between.
    * Borderline band: within angle_uncertainty_deg of +-15 deg -> borderline, lower
      confidence. At the anterior limit the secondary method (eminence slope perpendicular,
      > 0 deg = anterior) is consulted: if the two fall on different sides, the slice is
      "method_conflict" (-> indeterminate).
    * Outside the band the secondary method only raises reference_methods_disagree.
    * beyond_drace_10deg: |primary| > 10 deg (Drace & Enzmann 1990), a separate flag; within
      the band around 10 deg it carries drace_borderline.
    * Line to the posterior band (decision 2026-11-03, item 2; our reading, provisional): the
      angles use the line from the condylar centre to the junction of the posterior band with
      the bilaminar zone; ``tangent_offset_deg`` = angle between that line and the tangent from
      the centre to the posterior-most contour of the posterior band (the literal "tangent to
      the posterior band"). A difference above angle_uncertainty_deg -> borderline (needs
      review) with reason pb_tangent_line_disagrees; the category is not changed.
    * Square pixels assumed (a 2D export whose pixel aspect is not known; decision 2026-11-08,
      item 2): every band above is angle_uncertainty_deg_aspect_assumed (7 deg) instead, and
      the slice carries the reason aspect_assumed_square.
    """
    primary = rules.param("primary_reference_method")
    secondary = rules.param("secondary_reference_method")
    angles = {method: finite_number(value) for method, value in angles_by_method.items()}
    theta = angles.get(primary)
    tangent_offset_deg = finite_number(tangent_offset_deg)
    per_method: dict[str, str] = {}
    for method, value in angles.items():
        if value is None:
            continue
        per_method[method] = (_secondary_criterion(value, rules) if method == secondary
                              else pb_criterion(value, rules))
    aspect = ("aspect_assumed_square",) if aspect_assumed_square else ()
    if theta is None:
        return PbResult("not_identified", per_method, angles, ("primary_method_not_computable",) + aspect, primary)
    reasons: list[str] = list(aspect)
    criterion = pb_criterion(theta, rules)
    band = rules.param("angle_uncertainty_deg_aspect_assumed" if aspect_assumed_square else "angle_uncertainty_deg")
    ant, post = rules.param("pb_anterior_limit_deg"), rules.param("pb_posterior_limit_deg")
    sec = _secondary_criterion(angles.get(secondary), rules)
    primary_anterior = criterion == "anterior"
    disagree = sec is not None and (sec == "anterior") != primary_anterior
    borderline = abs(theta - ant) <= band or abs(theta - post) <= band
    if borderline:
        reasons.append("borderline")
    if abs(theta - ant) <= band:
        if sec is None:
            reasons.append("secondary_method_not_computable")
        elif disagree:
            criterion = "method_conflict"
            reasons.append("borderline_methods_disagree")
    if disagree:
        reasons.append("reference_methods_disagree")
    if tangent_offset_deg is not None and abs(tangent_offset_deg) > band:
        reasons.append("pb_tangent_line_disagrees")
        if not borderline:
            borderline = True
            reasons.append("borderline")
    drace = rules.param("drace_enzmann_half_width_deg")
    beyond = abs(theta) > drace
    if abs(abs(theta) - drace) <= band:
        reasons.append("drace_borderline")
    return PbResult(criterion, per_method, angles, tuple(reasons), primary, borderline, beyond)


def disc_motion(disc_shift_mm: float | None, rules: RuleSet) -> tuple[str, list[str]]:
    """Does the disc move between closed and open mouth? (section 4.3, stuck disc).

    Disc displacement relative to the temporal bone, closed -> open (decision 2026-10-31,
    item 5): "no" below disc_motion_min_mm.
    """
    disc_shift_mm = finite_number(disc_shift_mm)
    if disc_shift_mm is None:
        return "unknown", []
    try:
        minimum = rules.param("disc_motion_min_mm")
    except ParamPending as exc:
        return "unknown", [exc.reason]
    return ("no" if disc_shift_mm < minimum else "yes"), []


def opened(translation_mm: float | None, rules: RuleSet) -> str:
    """Is the open-mouth series open at all? (decision 2026-10-31, item 4).

    translation_mm = displacement of the condylar centre closed -> open after rigid
    registration on the temporal bone (fossa + eminence). Below translation_min_mm the
    series is not taken as open.
    """
    translation_mm = finite_number(translation_mm)
    if translation_mm is None:
        return "unknown"
    return "yes" if translation_mm >= rules.param("translation_min_mm") else "no"


def translation_tolerance(rules: RuleSet, pixel_spacing_mm: float) -> float:
    """tol = max(apex_tolerance_mm, pixel_multiple x PixelSpacing) (decision 2026-10-31, item 5);
    raises ParamPending while the value is pending."""
    tol = float(rules.param("apex_tolerance_mm"))
    multiple = rules.params["apex_tolerance_mm"].get("pixel_multiple")
    if multiple:
        tol = max(tol, float(multiple) * pixel_spacing_mm)
    return tol


def translation_category(apex_offset_mm: float | None, rules: RuleSet,
                         pixel_spacing_mm: float | None = None) -> tuple[str, list[str]]:
    """Condylar position at opening relative to the eminence apex (section 4.6).

    ``apex_offset_mm`` (Delta) = horizontal distance between the highest point of the
    condylar head on the central open-mouth slice and the eminence apex, + anterior.
    Categories (Ahmad et al. 2009): less_than_apex / to_apex / beyond_apex, with the band
    tol = max(apex_tolerance_mm, pixel_multiple x PixelSpacing) (decision 2026-10-31,
    item 5). Without the pixel size there is no millimetre and no category: a missing
    PixelSpacing is unknown, never 1.0 (decision 2026-11-06, item 1).
    """
    apex_offset_mm = finite_number(apex_offset_mm)
    if pixel_spacing_mm is None:
        return "not_assessable", ["pixel_spacing_unknown"]
    if apex_offset_mm is None:
        return "not_assessable", ["apex_or_condyle_not_identified"]
    try:
        tol = translation_tolerance(rules, pixel_spacing_mm)
    except ParamPending as exc:
        return "not_assessable", [exc.reason]
    reasons: list[str] = []
    if apex_offset_mm < -tol:
        return "less_than_apex", reasons
    if apex_offset_mm > tol:
        return "beyond_apex", reasons
    return "to_apex", reasons


def jma_comparison(t_mri_chord_mm: float | None, t_jma_chord_mm: float | None,
                   interval_days: int | None, rules: RuleSet) -> tuple[str, list[str]]:
    """MRI vs JMA condylar translation (answers rule 1; decision 2026-10-31, item 8).

    Both are chords: MRI = condylar-centre displacement closed -> open after registration on
    the temporal bone; JMA = start-to-end distance of the condylar-point trajectory at
    maximal opening of the same side. Instrument data never change an MRI finding.
    """
    if not rules.feature_enabled("jma_comparison"):
        return "not_assessable", ["jma_comparison_not_enabled"]
    t_mri_chord_mm, t_jma_chord_mm = finite_number(t_mri_chord_mm), finite_number(t_jma_chord_mm)
    if t_mri_chord_mm is None or t_jma_chord_mm is None:
        return "not_assessable", ["translation_not_available"]
    if clinical_freshness(interval_days, rules) != "fresh":
        return "not_assessable", ["instrument_data_absent_or_older_than_limit"]
    tol = rules.param("jma_tolerance_mm")
    mri, jma = abs(t_mri_chord_mm), abs(t_jma_chord_mm)
    if mri > jma + tol:
        return "instrument_discrepancy", ["mri_translation_exceeds_recorded_maximum"]
    if mri < jma - tol:
        return "submaximal", ["mri_opening_submaximal_vs_jma"]
    return "consistent", []


def pullinger(posterior_mm: float | None, anterior_mm: float | None, rules: RuleSet) -> tuple[float | None, str]:
    """(P - A) / (P + A) x 100 (Pullinger et al. 1985); research parameter (section 4.11)."""
    posterior_mm, anterior_mm = finite_number(posterior_mm), finite_number(anterior_mm)
    if posterior_mm is None or anterior_mm is None or posterior_mm < 0 or anterior_mm < 0:
        return None, "not_assessable"
    total = posterior_mm + anterior_mm
    if total <= 0:
        return None, "not_assessable"
    # rounded before the comparison: 3.3 and 4.2 mm give 12.000000000000005 in binary, which read
    # as "anterior" although the index is 12 % (independent review of 2026-11-18, C-11)
    index = round((posterior_mm - anterior_mm) / total * 100.0, 9)
    limit = rules.param("pullinger_concentric_limit_pct")
    if index > limit:
        return index, "anterior"
    if index < -limit:
        return index, "posterior"
    return index, "concentric"


def clinical_freshness(interval_days: int | None, rules: RuleSet) -> str:
    """fresh / stale / absent for clinical or instrumental data (assumption 10)."""
    interval_days = finite_number(interval_days)
    if interval_days is None:
        return "absent"
    return "fresh" if abs(interval_days) <= rules.param("clinical_data_max_age_days") else "stale"


def opening_below_limit(
    max_assisted_opening_mm: float | None,
    includes_vertical_overlap: bool | None,
    vertical_overlap_mm: float | None,
    rules: RuleSet,
) -> str:
    """DC/TMD: maximum assisted opening *including* vertical incisal overlap < 40 mm."""
    max_assisted_opening_mm = finite_number(max_assisted_opening_mm)
    vertical_overlap_mm = finite_number(vertical_overlap_mm)
    if max_assisted_opening_mm is None:
        return "unknown"
    total = max_assisted_opening_mm
    if includes_vertical_overlap is not True:
        if includes_vertical_overlap is False and vertical_overlap_mm is not None:
            total = max_assisted_opening_mm + vertical_overlap_mm
        else:
            return "unknown"
    return "yes" if total < rules.param("limited_opening_mm") else "no"


def djd_inputs(finding_types: Iterable[str]) -> tuple[str, str]:
    """('yes'|'no', 'yes'|'no') for DJD features and indeterminate features."""
    types = set(finding_types)
    return (
        "yes" if types & set(DJD_FEATURES) else "no",
        "yes" if types & set(INDETERMINATE_FEATURES) else "no",
    )


def graded_djd_features(findings: Sequence[Mapping]) -> list[Mapping]:
    """The findings the DJD grade counts: graded features, an erosion-merged pseudocyst not
    counted again (it is one erosion)."""
    return [f for f in findings if f.get("type") in MRI_GRADED_DJD_FEATURES and not f.get("merged_with_erosion")]


def djd_grade(findings: Sequence[Mapping], rules: RuleSet) -> tuple[int | None, list[str]]:
    """DJD grade 1/2 (Ahmad & Schiffman 2016, Validation Project criteria).

    grade 1: a single feature < 2 mm (osteophyte, single erosion or single pseudocyst);
    grade 2: a feature >= 2 mm, or more than one erosion/pseudocyst, or two grade-1 features.
    The most severe finding must be visible in two orientations; erosion and pseudocyst that
    merge count as one erosion (done upstream, finding flag ``merged_with_erosion``).
    """
    size_limit = rules.param("djd_grade2_size_mm")
    graded = graded_djd_features(findings)
    if not graded:
        return None, ["no_gradable_feature"]
    if any(f.get("size_mm") is None or finite_number(f["size_mm"]) is None for f in graded):
        return None, ["feature_size_missing"]
    big = [f for f in graded if f["size_mm"] >= size_limit]
    erosions_cysts = [f for f in graded if f["type"] in ("surface_erosion", "subcortical_pseudocyst")]
    grade = 2 if (big or len(erosions_cysts) > 1 or len(graded) >= 2) else 1
    most_severe = max(graded, key=lambda f: f["size_mm"])
    if most_severe.get("visible_in_two_orientations") is not True:
        return None, ["most_severe_not_in_two_orientations"]
    return grade, []
