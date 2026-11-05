"""Slice-level -> joint-level aggregation (Ahmad et al. 2009 scoring criteria).

The order of severity is read from the ``aggregation`` section of the rules file, so the
clinician sees it next to the decision tables.
"""

from __future__ import annotations

from typing import Mapping, Sequence

from .engine import RuleSet, RulesError

THIRDS = ("lateral", "central", "medial")


def _order(rules: RuleSet, key: str) -> list[str]:
    try:
        return list(rules.aggregation[key]["order_worst_first"])
    except KeyError:
        raise RulesError(f"aggregation.{key}.order_worst_first missing") from None


def disc_closed_joint(slices: Sequence[tuple[str, str]], rules: RuleSet) -> tuple[str, list[str]]:
    """Joint category from (third, slice category) pairs; see aggregation.disc_closed.

    Decision 2026-10-31, item 6: displacement on any slice where the disc is identified ->
    displaced (worst case unchanged); normal only when the disc is identified and normal on at
    least one slice in each third; otherwise indeterminate (incomplete_coverage); no slice
    with an identified disc -> not_visible.
    """
    order = _order(rules, "disc_closed")
    cats = [(role, c) for role, c in slices if c != "not_assessable"]
    if not cats:
        return "not_assessable", ["no_assessable_slice"]
    identified = [(role, c) for role, c in cats if c in order]
    if not identified:
        return "not_visible", []
    worst = min((c for _, c in identified), key=order.index)
    if worst == "displaced":
        return "displaced", []
    if worst == "indeterminate":
        return "indeterminate", []
    covered = {role for role, c in identified if c == "normal"}
    if not set(THIRDS) <= covered:
        return "indeterminate", ["incomplete_coverage"]
    return "normal", []


def third_categories(slices: Sequence[tuple[str, str]], rules: RuleSet) -> dict[str, str]:
    """Worst category per third (for the Tasaki pattern); a third without slices is absent."""
    order = _order(rules, "disc_closed")
    out: dict[str, str] = {}
    for role in THIRDS:
        cats = [c for r, c in slices if r == role]
        identified = [c for c in cats if c in order]
        if identified:
            out[role] = min(identified, key=order.index)
        elif cats:
            out[role] = cats[0]
    return out


def lateral_variant_possible(slices: Sequence[tuple[str, str, float | None, int | None]],
                             rules: RuleSet) -> bool:
    """Rammelsberg et al. 1997 (decision 2026-10-31, item 1): the only displaced slice is the
    most lateral slice and its primary angle is <= lateral_variant_max_deg.

    ``slices``: (third, category, primary angle, lateral order: 0 = most lateral or None).
    """
    displaced = [s for s in slices if s[1] == "displaced"]
    if len(displaced) != 1:
        return False
    role, _, angle, order = displaced[0]
    if role != "lateral" or angle is None:
        return False
    lateral = [s for s in slices if s[0] == "lateral"]
    if order is None:
        if len(lateral) != 1:   # cannot tell which lateral slice is the most lateral
            return False
    elif any(s[3] is not None and s[3] < order for s in lateral):
        return False
    return angle <= rules.param("lateral_variant_max_deg")


def sagittal_component_joint(slice_components: Mapping[str, str]) -> str:
    comps = set(slice_components.values())
    if "anterior" in comps:
        return "anterior"
    if "posterior" in comps:
        return "posterior"
    if comps == {"none"}:
        return "none"
    if comps <= {"not_assessable"}:
        return "not_assessable"
    return "indeterminate"


def sagittal_pattern(slice_categories: Mapping[str, str]) -> str:
    """Pattern over the lateral/central/medial thirds used for the Tasaki position."""
    if any(t not in slice_categories for t in THIRDS):
        return "incomplete"
    lat, cen, med = (slice_categories[t] for t in THIRDS)
    if any(c not in ("normal", "displaced") for c in (lat, cen, med)):
        return "incomplete"
    if lat == cen == med == "normal":
        return "all_normal"
    if lat == cen == med == "displaced":
        return "all_displaced"
    if lat == "displaced" and med == "normal":
        return "lateral_part"
    if med == "displaced" and lat == "normal":
        return "medial_part"
    if cen == "displaced":
        return "central_only"
    return "mixed"  # pragma: no cover - exhaustive above for two values per third


def reduction_joint(slice_reductions: Mapping[str, str], rules: RuleSet) -> str:
    """Worst case across slices; slices that were normal at closed mouth do not vote."""
    order = _order(rules, "reduction")
    votes = [r for r in slice_reductions.values()]
    if not votes:
        return "not_assessable"
    return min(votes, key=order.index)
