"""Mapping of a dataset's native labels to our fields (docs/label-mapping.md).

Rules (label-mapping.md, "Rules for every importer"): the native label is kept next to the
mapped one; a label that does not map exactly goes to the narrowest field that is certain;
an unknown native value stops the import (no guessing). Targets and their values come from
the rule domains, so a label can only take a value the findings can take.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from functools import lru_cache
from typing import Any

from ..rules import load_rules
from .manifest import UnknownValue, resolve

MASK_VALUES = {"background": 0, "disc": 1, "condyle": 2, "fossa": 3, "eminence": 4,
               "temporal_bone": 5, "effusion": 6, "ignore": 255}


@lru_cache(maxsize=1)
def label_targets() -> dict[str, tuple[str, ...]]:
    d = load_rules().domain
    return {
        "disc_closed.category": tuple(d("disc_closed_category")),
        "disc_closed.summary": tuple(d("summary")),
        "disc_closed.position_detail": tuple(d("position_detail")),
        "disc_open.iz_position": tuple(d("iz_criterion")),
        "disc_open.reduction": tuple(d("reduction")),
        "condyle_mobility.translation_category": tuple(d("translation_category")),
        "effusion.rdc_tmd": tuple(d("effusion_rdc_tmd")),
        "effusion.larheim": tuple(d("effusion_larheim")),
        "effusion.binary": tuple(d("effusion_binary")),
        "bone_marrow.category": tuple(d("marrow")),
        "osseous.djd_category": tuple(d("djd_category")),
    }


def label_map_errors(manifest_data: dict[str, Any]) -> list[str]:
    """Every mapped target and value must exist (checked before any file is read)."""
    targets = label_targets()
    errs = []
    for f in manifest_data.get("labels", {}).get("fields") or []:
        if not f.get("map"):
            # keep_only fields too: the map is the vocabulary of values that may be kept
            errs.append(f"labels/{f['name']}: needs a map (keep_only: native values -> {{}})")
            continue
        if f.get("keep_only"):
            if any(f["map"].values()):
                errs.append(f"labels/{f['name']}: keep_only maps every native value to {{}} (no target)")
            continue
        for native, assignment in f["map"].items():
            for target, value in assignment.items():
                if target not in targets:
                    errs.append(f"labels/{f['name']}/{native}: unknown target '{target}' (known: {sorted(targets)})")
                elif value not in targets[target]:
                    errs.append(f"labels/{f['name']}/{native}: '{value}' is not a value of {target} {list(targets[target])}")
    return errs


def map_item(fields: list[dict[str, Any]], attrs: dict[str, Any], *, groups: dict[str, str] | None,
             row: dict[str, str] | None) -> tuple[dict[str, Any], dict[str, str]]:
    """Native and mapped labels of one item (or joint). Raises UnknownValue on an unmapped value."""
    native: dict[str, Any] = {}
    mapped: dict[str, str] = {}
    for f in fields:
        if any(str(attrs.get(k)) != str(v) for k, v in (f.get("when") or {}).items()):
            continue
        value, _ = resolve({k: v for k, v in f["native"].items() if k != "map"}, groups=groups, row=row,
                           what=f"labels/{f['name']}")
        if value is None:
            continue
        assignment = f["map"].get(str(value))
        if assignment is None:
            raise UnknownValue(f"labels/{f['name']}", value)
        native[f["name"]] = value
        if f.get("keep_only"):
            continue
        for target, v in assignment.items():
            if target in mapped and mapped[target] != v:
                raise ValueError(f"labels/{f['name']}: {target} mapped to both {mapped[target]!r} and {v!r}")
            mapped[target] = v
    return native, mapped


def reduction_from_closed_open_pair(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Joint-level reduction from one labelled closed and one labelled open image of a joint.

    closed normal -> not_applicable; closed displaced + open IZ between -> yes; + open IZ
    anterior -> no (label-mapping.md, Yu et al. 2024 row). Anything else, or more than one
    image per mouth state, is not derived (reason given). The opening is unknown in such
    labels, so opening_adequacy stays not_assessable.
    """
    by_joint: dict[tuple, list[dict[str, Any]]] = defaultdict(list)
    for r in records:
        if r.get("level") == "image" and r.get("side") in ("R", "L"):
            by_joint[(r["subject_ref"], r["side"])].append(r)
    out = []
    for (subject, side), rs in sorted(by_joint.items()):
        closed = [r for r in rs if r.get("mouth") == "closed" and "disc_closed.category" in r["mapped"]]
        opened = [r for r in rs if r.get("mouth") == "open" and "disc_open.iz_position" in r["mapped"]]
        rec: dict[str, Any] = {"level": "joint", "subject_ref": subject, "side": side,
                               "derivation": "reduction_from_closed_open_pair",
                               "from_items": sorted(r["item_ref"] for r in closed + opened),
                               "opening_adequacy": "not_assessable", "derived": {}, "reason": None}
        if len(closed) != 1 or len(opened) > 1:
            rec["reason"] = "pair_incomplete" if not closed else "multiple_images_per_mouth_state"
        else:
            c = closed[0]["mapped"]["disc_closed.category"]
            o = opened[0]["mapped"]["disc_open.iz_position"] if opened else None
            if c == "normal":
                rec["derived"]["disc_open.reduction"] = "not_applicable"
            elif c == "displaced" and o == "between":
                rec["derived"]["disc_open.reduction"] = "yes"
            elif c == "displaced" and o == "anterior":
                rec["derived"]["disc_open.reduction"] = "no"
            else:
                rec["reason"] = f"not_derivable:{c}" + (f"_{o}" if o else "_no_open_label")
        out.append(rec)
    return out


DERIVATIONS = {"reduction_from_closed_open_pair": reduction_from_closed_open_pair}


def summarise(records: list[dict[str, Any]]) -> dict[str, Any]:
    native: dict[str, Counter] = defaultdict(Counter)
    mapped: dict[str, Counter] = defaultdict(Counter)
    derived: dict[str, Counter] = defaultdict(Counter)
    for r in records:
        for k, v in (r.get("native") or {}).items():
            native[k][str(v)] += 1
        for k, v in (r.get("mapped") or {}).items():
            mapped[k][v] += 1
        for k, v in (r.get("derived") or {}).items():
            derived[k][v] += 1
        if r.get("level") == "joint" and r.get("derivation") and r.get("reason"):
            derived[f"{r['derivation']}:not_derived"][r["reason"]] += 1
    return {"native_values": {k: dict(v) for k, v in sorted(native.items())},
            "mapped_counts": {k: dict(v) for k, v in sorted(mapped.items())},
            "derived": {k: dict(v) for k, v in sorted(derived.items())}}
