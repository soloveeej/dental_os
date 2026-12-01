"""What the 3D scene of the viewer draws, and what it lists without drawing (brief 5.3, 5.7; PLT-VIEW-01; decisions
Д-46, Д-54; docs/phase3.md, section 3). Derived from the case document alone: the viewer draws exactly what this
lists and computes nothing of its own.

- Drawn in place: the surfaces dental-ct wrote of the CBCT that defines the patient frame (its analysis neither its
  module nor a contradiction withholds, its side confirmed by dental-ct: `registration.patient_frame`) - the reference
  data set. On a chosen day, only if that CBCT is the study the day's CBCT layer takes (`registration.layers_on`).
  With the shipped parameters no other dataset is geometric (Д-31), and a dataset with an approximate link is not
  drawn in this phase (Д-46): every other study is listed with its link's level and reasons.
- Tooth numbers are shown only where the clinician's stage and age at the CBCT are declared (the numbers rest on them,
  П-6, П-11), and never a number dental-ct itself withholds or limits (its analysis's `numbering_withheld`: a tooth on
  the wrong side of the midline or out of the arch's order, the review of 01.12): otherwise the tooth has no number.
- The canal has no surface (R-SEG-13): it is listed «лише на зрізах», and the module writes no slice (ЗК-21). The TMJ
  is a mark on the mandible's entry with its 2D views, not a layer.
- Without a patient frame there is no avatar: the schema, «схема, не модель пацієнта» (Д-54).

A drawn layer is a group of dental-ct's structures: teeth (with their pulps), bone (maxilla, mandible), sinuses,
airway (pharynx), restorations (crown, bridge, implant).
"""
from __future__ import annotations

import re

from . import registration

GROUPS = (("teeth", re.compile(r"(?:tooth|pulp)_[0-9]{2}")), ("bone", re.compile(r"maxilla|mandible")),
          ("sinuses", re.compile(r"sinus_(?:left|right)")), ("airway", re.compile(r"pharynx")),
          ("restorations", re.compile(r"crown|bridge|implant")))
LAYERS = tuple(g for g, _ in GROUPS)


def group_of(structure: str) -> str | None:
    return next((g for g, pattern in GROUPS if pattern.fullmatch(structure)), None)


def _fdi(structure: str) -> int | None:
    m = re.fullmatch(r"(?:tooth|pulp)_([0-9]{2})", structure)
    return int(m.group(1)) if m else None


def scene(doc: dict, day: int | None, params) -> dict:
    """The scene on `day` (None: the patient frame's CBCT whatever its date). `state`: `patient_frame` (layers drawn)
    or `schema` (no avatar). `layers`: per group, its surfaces - view id, structure, tooth number or None. `not_drawn`:
    every study whose data are not drawn, with its link's level and reasons, or why the day leaves it out. `marks`:
    the TMJ on the mandible, the canal on the slices. `frame`: the patient frame's id and convention."""
    state, by = registration.patient_frame(doc)
    links = {x["link_id"]: x for x in doc["links"]}
    studies = {s["study_key"]: s for s in doc["studies"]}
    chosen = None
    day_codes: list[str] = []
    if day is not None:
        cbct = next((x for x in registration.layers_on(doc, day, params) if x["layer"] == "cbct"), None)
        chosen = cbct["study_key"] if cbct else None
        day_codes = (cbct or {}).get("codes", []) if cbct else ["no_cbct_layer"]
    frame_key = by[0].split(":", 1)[1] if state == "defined" else None
    drawn_key = frame_key if frame_key and (day is None or chosen == frame_key) else None
    layers: dict = {g: [] for g in LAYERS}
    analysis = None
    numbers = False
    if drawn_key:
        held = registration.withheld_results(doc)
        analysis = next((r for r in doc["module_results"] if r["accepted"] and r["study_key"] == drawn_key
                         and r["kind"] == "cbct_analysis" and not r["whole_result_blocked"]
                         and r["result_id"] not in held), None)
    if analysis is not None:
        numbers = not registration.undeclared(doc, (drawn_key,))
        held_numbers = set((analysis["observations"] or {}).get("numbering_withheld", []))
        for v in doc["views"]:
            if v["result_id"] != analysis["result_id"] or v["role"] != "surface" or not v["accepted"]:
                continue
            g = group_of(v["structure"])
            if g is None:
                continue
            fdi = _fdi(v["structure"]) if numbers else None
            layers[g].append({"view_id": v["view_id"], "sha256": v["sha256"], "structure": v["structure"],
                              "fdi": None if fdi in held_numbers else fdi})
    drawn = any(layers.values())
    not_drawn = []
    for s in doc["studies"]:
        key = s["study_key"]
        if key == drawn_key and drawn:
            continue
        own = [x for x in doc["links"] if x["study_key"] == key]
        why = []
        if key == frame_key and day is not None and chosen != frame_key:
            why = ["not_the_layer_of_the_day"] + day_codes
        elif key == frame_key and analysis is None:
            why = ["no_analysis_to_draw"]
        elif key == frame_key:
            why = ["no_surface_written"]           # dental-ct's gate wrote none, or the analysis came without a run
        not_drawn.append({"study_key": key, "modality": s["modality"],
                          "links": [{"link_id": x["link_id"], "level": x["level"], "reasons": x["reasons"]}
                                    for x in own],
                          "codes": why})
    marks = []
    if analysis is not None:
        marks.append({"mark": "canal_on_slices_only", "group": "bone", "result_id": analysis["result_id"],
                      "codes": ["R-SEG-13", "slices_not_written_by_module"]})
        for r in doc["module_results"]:
            if r["accepted"] and r["kind"] == "tmj_findings":
                marks.append({"mark": "tmj", "group": "bone", "result_id": r["result_id"],
                              "codes": sorted(c for c in r["contents"] or [] if c.startswith("joints="))})
    return {"state": "patient_frame" if drawn else "schema",
            "frame": {"frame_id": f"study:{drawn_key}", "convention": "lps", "units": "mm"} if drawn_key else None,
            "study_key": drawn_key, "result_id": analysis["result_id"] if analysis else None,
            "numbers_shown": numbers, "day": day,
            "age_days": None if day is None or drawn_key is None else
            next((x["age_days"] for x in registration.layers_on(doc, day, params) if x["layer"] == "cbct"), None),
            "days_from_anchor": studies[drawn_key]["days_from_anchor"] if drawn_key else None,
            "layers": [{"layer": g, "surfaces": layers[g]} for g in LAYERS if layers[g]],
            "not_drawn": not_drawn, "marks": marks,
            "link": links.get(f"study:{drawn_key}") if drawn_key else None}
