"""Protocol completeness (spec 4.6): which views are present, missing, duplicated or ambiguous."""
from __future__ import annotations

from typing import Any

from ...core.config import Config
from ...core.types import ImageState


def candidate_slots(state: ImageState, cfg: Config) -> tuple[list[str], bool]:
    """Slots this image can fill and whether the assignment is ambiguous.

    Side-dependent, mirror-capable views with undetermined parity (e.g. a buccal photo that may have
    been taken through a mirror) occupy both possible slots until the doctor confirms the side."""
    view = state.view_type
    spec = cfg.view(view)
    sides = [s for s in spec["sides"] if s != "none"]
    arches = [a for a in spec["arches"] if a not in ("none", "both")]
    if sides:
        undetermined = (view in cfg.views["mirror_capable_views"]
                        and (state.parity is None or state.parity.value == "undetermined"))
        if undetermined or state.side not in sides:
            return [f"{view}:{s}" for s in sides], True
        return [f"{view}:{state.side}"], False
    if arches:
        if state.arch not in arches:
            return [f"{view}:{a}" for a in arches], True
        return [f"{view}:{state.arch}"], False
    return [view], False


def assess_protocol(states: list[ImageState], cfg: Config, protocol_id: str = "aao_abo_standard_v1") -> dict[str, Any]:
    proto = cfg.views["protocols"][protocol_id]
    required = list(proto["required"])
    all_slots = required + list(proto.get("optional", []))
    claims: dict[str, list[tuple[ImageState, bool]]] = {s: [] for s in all_slots}
    assigned: set[str] = set()
    for st in states:
        if st.status not in ("analyzed", "qc_rejected"):
            continue
        slots, ambiguous = candidate_slots(st, cfg)
        for s in slots:
            if s in claims:
                claims[s].append((st, ambiguous))
                assigned.add(st.image_id)

    slot_rows = []
    missing = []
    for slot in all_slots:
        entries = claims[slot]
        usable = [(st, amb) for st, amb in entries if st.status == "analyzed"]
        ids = [st.image_id for st, _ in entries]
        if not entries:
            status, selected = "missing", None
        elif any(amb for _, amb in entries):
            status, selected = "ambiguous", None
        else:
            best = max(usable or entries, key=lambda e: e[0].qc.score if e[0].qc else 0.0)[0]
            selected = best.image_id if best.status == "analyzed" else None
            status = "duplicate" if len(entries) > 1 else "present"
            if selected is None:
                status = "missing"  # only QC-rejected images: the slot still needs a usable photo
        if status == "missing" and slot in required:
            missing.append(slot)
        slot_rows.append({"slot": slot, "required": slot in required, "status": status, "image_ids": ids,
                          "selected_image_id": selected})
    extra = [st.image_id for st in states if st.image_id not in assigned and st.status == "analyzed"]
    ambiguous = any(r["status"] == "ambiguous" and r["required"] for r in slot_rows)
    return {"protocol_id": protocol_id, "slots": slot_rows, "missing": missing, "extra_image_ids": extra,
            "complete": not missing and not ambiguous}
