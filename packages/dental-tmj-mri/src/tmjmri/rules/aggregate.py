"""Slice-level -> joint-level aggregation (Ahmad et al. 2009 scoring criteria).

The order of severity is read from the ``aggregation`` section of the rules file, so the
clinician sees it next to the decision tables.
"""

from __future__ import annotations

from typing import Mapping

from .engine import RuleSet, RulesError

THIRDS = ("lateral", "central", "medial")


def _order(rules: RuleSet, key: str) -> list[str]:
    try:
        return list(rules.aggregation[key]["order_worst_first"])
    except KeyError:
        raise RulesError(f"aggregation.{key}.order_worst_first missing") from None


def disc_closed_joint(slice_categories: Mapping[str, str], rules: RuleSet) -> tuple[str, list[str]]:
    """Worst case across the evaluated slices; see aggregation.disc_closed in the YAML."""
    cats = [c for c in slice_categories.values() if c != "not_assessable"]
    if not cats:
        return "not_assessable", ["no_assessable_slice"]
    order = _order(rules, "disc_closed")
    visible = [c for c in cats if c != "not_visible"]
    if not visible:
        return "not_visible", []
    worst = min(visible, key=order.index)
    if worst == "displaced":
        return "displaced", []
    if len(visible) < len(cats):
        return "indeterminate", ["partially_not_visible"]
    if worst == "indeterminate":
        return "indeterminate", []
    return "normal", []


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
