"""Measurements -> categorical criteria, with thresholds read from the rules params.

Each function returns a category plus a list of reason codes. A pending [PARAM] never
silently becomes a number: the category is "param_pending"/"not_assessable" and the reason
is "param_pending:<name>".
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Iterable, Mapping, Sequence

from .engine import ParamPending, RuleSet

MRI_GRADED_DJD_FEATURES = ("osteophyte", "surface_erosion", "subcortical_pseudocyst")
DJD_FEATURES = ("osteophyte", "surface_erosion", "subcortical_pseudocyst", "generalized_sclerosis")
INDETERMINATE_FEATURES = ("flattening", "subcortical_sclerosis_local")


def pb_criterion(angle_deg: float | None, rules: RuleSet) -> str:
    """Posterior-band junction criterion from its clock angle (section 4.2)."""
    if angle_deg is None or (isinstance(angle_deg, float) and math.isnan(angle_deg)):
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


def pb_consensus(angles_by_method: Mapping[str, float | None], rules: RuleSet) -> PbResult:
    """Combine the clock-angle methods (section 4.2: show sensitivity to the method).

    * primary method approved -> its criterion; disagreement of others -> reason flag.
    * primary method pending  -> consensus of the computable methods; any disagreement ->
      "method_conflict" (the disc category then falls to indeterminate).
    """
    per_method = {m: pb_criterion(a, rules) for m, a in angles_by_method.items() if a is not None}
    reasons: list[str] = []
    near = rules.param_or_none("angle_uncertainty_deg")
    if near is None:
        # The near-threshold review cannot run without the approved uncertainty: say so,
        # instead of silently skipping it (pending-[PARAM] convention, ADR-0005).
        if per_method:
            reasons.append("param_pending:angle_uncertainty_deg")
    else:
        for a in angles_by_method.values():
            if a is not None and (abs(a - rules.param("pb_anterior_limit_deg")) < near
                                  or abs(a - rules.param("pb_posterior_limit_deg")) < near):
                reasons.append("near_threshold")
                break
    primary = rules.param_or_none("primary_reference_method")
    if not per_method:
        return PbResult("not_identified", per_method, dict(angles_by_method), tuple(reasons), "none")
    distinct = set(per_method.values())
    if primary is not None:
        if primary not in per_method:
            reasons.append("primary_method_not_computable")
            return PbResult("not_identified", per_method, dict(angles_by_method), tuple(reasons), primary)
        if len(distinct) > 1:
            reasons.append("reference_method_sensitive")
        return PbResult(per_method[primary], per_method, dict(angles_by_method), tuple(reasons), primary)
    reasons.append("param_pending:primary_reference_method")
    if len(distinct) > 1:
        reasons.append("reference_method_sensitive")
        return PbResult("method_conflict", per_method, dict(angles_by_method), tuple(reasons), "consensus")
    return PbResult(distinct.pop(), per_method, dict(angles_by_method), tuple(reasons), "consensus")


def drace_enzmann_within(angle_deg: float | None, rules: RuleSet) -> bool | None:
    """Comparison criterion only: junction within +/-10 deg of 12:00 (Drace & Enzmann 1990)."""
    if angle_deg is None:
        return None
    return abs(angle_deg) <= rules.param("drace_enzmann_half_width_deg")


def disc_motion(disc_shift_mm: float | None, rules: RuleSet) -> tuple[str, list[str]]:
    """Does the disc move between closed and open mouth? (section 4.3, stuck disc).

    "no" when the disc moves less than disc_motion_min_mm [PARAM]; while the parameter is
    pending the answer is "unknown" with reason param_pending:disc_motion_min_mm.
    """
    if disc_shift_mm is None:
        return "unknown", []
    try:
        minimum = rules.param("disc_motion_min_mm")
    except ParamPending as exc:
        return "unknown", [exc.reason]
    return ("no" if disc_shift_mm < minimum else "yes"), []


def translation_vs_min(translation_mm: float | None, rules: RuleSet) -> str:
    try:
        minimum = rules.param("translation_min_mm")
    except ParamPending:
        return "param_pending" if translation_mm is not None else "unknown"
    if translation_mm is None:
        return "unknown"
    return "ge_min" if translation_mm >= minimum else "lt_min"


def translation_category(apex_offset_mm: float | None, rules: RuleSet) -> tuple[str, list[str]]:
    """Condylar position at maximal opening relative to the eminence apex (section 4.6).

    ``apex_offset_mm`` is signed along the anterior direction: < 0 behind the apex, > 0 in
    front of it. Categories (Ahmad et al. 2009): less_than_apex / to_apex / beyond_apex.
    """
    if apex_offset_mm is None:
        return "not_assessable", ["apex_or_condyle_not_identified"]
    try:
        tol = rules.param("apex_tolerance_mm")
    except ParamPending as exc:
        return "not_assessable", [exc.reason]
    if apex_offset_mm < -tol:
        return "less_than_apex", []
    if apex_offset_mm > tol:
        return "beyond_apex", []
    return "to_apex", []


def mobility(translation_cat: str, rules: RuleSet) -> tuple[str, list[str]]:
    """Hypo/normal/hypermobility (section 4.6): thresholds are a pending [PARAM]."""
    try:
        rules.param("mobility_thresholds")
    except ParamPending as exc:
        return "not_assessable", [exc.reason]
    # The mapping is written when the clinician approves the thresholds; until then an
    # approved value must not silently produce a category.
    return "not_assessable", ["mobility_mapping_not_implemented"]


def pullinger(posterior_mm: float | None, anterior_mm: float | None, rules: RuleSet) -> tuple[float | None, str]:
    """(P - A) / (P + A) x 100 (Pullinger et al. 1985); research parameter (section 4.11)."""
    if posterior_mm is None or anterior_mm is None or posterior_mm < 0 or anterior_mm < 0:
        return None, "not_assessable"
    total = posterior_mm + anterior_mm
    if total <= 0:
        return None, "not_assessable"
    index = (posterior_mm - anterior_mm) / total * 100.0
    limit = rules.param("pullinger_concentric_limit_pct")
    if index > limit:
        return index, "anterior"
    if index < -limit:
        return index, "posterior"
    return index, "concentric"


def clinical_freshness(interval_days: int | None, rules: RuleSet) -> str:
    """fresh / stale / absent for clinical or instrumental data (assumption 10)."""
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


def djd_grade(findings: Sequence[Mapping], rules: RuleSet) -> tuple[int | None, list[str]]:
    """DJD grade 1/2 (Ahmad & Schiffman 2016, Validation Project criteria).

    grade 1: a single feature < 2 mm (osteophyte, single erosion or single pseudocyst);
    grade 2: a feature >= 2 mm, or more than one erosion/pseudocyst, or two grade-1 features.
    The most severe finding must be visible in two orientations; erosion and pseudocyst that
    merge count as one erosion (done upstream, finding flag ``merged_with_erosion``).
    """
    size_limit = rules.param("djd_grade2_size_mm")
    graded = [f for f in findings if f.get("type") in MRI_GRADED_DJD_FEATURES and not f.get("merged_with_erosion")]
    if not graded:
        return None, ["no_gradable_feature"]
    if any(f.get("size_mm") is None for f in graded):
        return None, ["feature_size_missing"]
    big = [f for f in graded if f["size_mm"] >= size_limit]
    erosions_cysts = [f for f in graded if f["type"] in ("surface_erosion", "subcortical_pseudocyst")]
    grade = 2 if (big or len(erosions_cysts) > 1 or len(graded) >= 2) else 1
    most_severe = max(graded, key=lambda f: f["size_mm"])
    if most_severe.get("visible_in_two_orientations") is not True:
        return None, ["most_severe_not_in_two_orientations"]
    return grade, []
