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

Phase 4 (decision Д-99; brief 5.3): the face scans.

- `placed`: each face scan whose link reaches the drawn CBCT's frame, with the similarity that takes its surface
  there (the edges of its path composed, each scale applied) and its link's level - approximate, always: no face
  scan is at the geometric level in this version (Д-112), so none is drawn with the scene. A placed one is drawn
  only when the clinician turns it on, semi-transparent, with «наближено — не для вимірів» on the screen while it
  is on and the section off; nothing of the choice is kept. A face scan whose link is semantic is never drawn in
  place.
- `alone`: every face scan whose surface the platform takes can be looked at by itself, in its own frame («власна
  система скану — не суміщено»): its axes are the scanner's, so no side is marked and nothing is measured. A face
  study that is offered neither way says why among the studies not drawn: its surface is not in the case or was
  not taken (`face_surface_not_held`), the study holds more than one surface, so its frame is no one surface's
  and none of them is shown (`face_frames_ambiguous`), or an unresolved contradiction withholds its result - as it
  withholds a CBCT's analysis from the scene (`face_result_withheld`).
- On a chosen day a face scan is offered in place only if it is that day's scan of its state.
- An intraoral scan's own mesh is no file for display (a raw export; dental-seg writes no surface of it): a scan's
  jaw with an approximate link stays listed, not drawn (a limit of this phase).
- A face is shown to the treating roles only (`roles`: `view_face`; decision Д-102): for anyone else the scene
  offers no face scan - neither placed nor alone - and lists each face study as not drawn, with why.
"""
from __future__ import annotations

import re

from . import frames as FR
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


def to_frame(doc: dict, start: str, path: list[str]) -> tuple[list[list[float]], str]:
    """(the 4×4 that takes points of the frame `start` along the transforms of `path`, the frame it ends in): each
    edge walked the way it lies or backwards, its scale applied (`p_to = scale · R · p_from + t`) - for display."""
    by_id = {t["transform_id"]: t for t in doc["transforms"]}
    m, at = FR.identity(), start
    for tid in path:
        t = by_id[tid]
        if t["from"] == at:
            step, at = FR.similarity(t["matrix"], t["scale"]), t["to"]
        elif t["to"] == at:
            step, at = FR.inverse_similarity(t["matrix"], t["scale"]), t["from"]
        else:
            raise ValueError("a path that does not hang together")
        m = FR.compose(step, m)
    return [list(row) for row in m], at


def _faces(doc: dict, drawn_key: str | None, day: int | None, params) -> tuple[list[dict], list[dict], set]:
    """(the face scans placed in the drawn CBCT's frame, the face scans that can be looked at alone, the placed ones
    the chosen day leaves out: not that day's scan of their state)."""
    frames = {f["frame_id"]: f for f in doc["frames"]}
    links = {x["link_id"]: x for x in doc["links"]}
    of_day = {x["study_key"] for x in registration.layers_on(doc, day, params)} if day is not None else None
    held = registration.withheld_results(doc)
    placed, alone, not_of_day = [], [], set()
    for s in doc["studies"]:
        if s["modality"] != "face_scan":
            continue
        key = s["study_key"]
        frame = frames.get(f"face:{key}")
        view = next((v for v in doc["views"] if v["study_key"] == key and v["role"] == "surface"
                     and v["structure"] == "face" and v["accepted"]), None)
        if frame is None or frame["state"] != "defined" or view is None:
            continue
        if view["result_id"] in held:           # withheld by an unresolved contradiction: nothing of it is shown
            continue
        base = {"study_key": key, "view_id": view["view_id"], "sha256": view["sha256"],
                "result_id": view["result_id"], "face_scan_state": s["face_scan_state"], "scale": frame["scale"]}
        alone.append({**base, "frame_id": frame["frame_id"]})
        link = links.get(f"face:{key}")
        if drawn_key is None or link is None or not link["path"]:
            continue
        matrix, end = to_frame(doc, f"face:{key}", link["path"])
        if end != f"study:{drawn_key}":
            continue
        if of_day is not None and key not in of_day:
            not_of_day.add(key)
            continue
        placed.append({**base, "layer": "face", "level": link["level"], "matrix": matrix, "path": list(link["path"]),
                       "side": link["side"], "identity": link.get("identity")})
    return placed, alone, not_of_day


def scene(doc: dict, day: int | None, params, faces: bool = True) -> dict:
    """The scene on `day` (None: the patient frame's CBCT whatever its date). `state`: `patient_frame` (layers drawn)
    or `schema` (no avatar). `layers`: per group, its surfaces - view id, structure, tooth number or None. `not_drawn`:
    every study whose data are not drawn, with its link's level and reasons, or why the day leaves it out. `marks`:
    the TMJ on the mandible, the canal on the slices. `frame`: the patient frame's id and convention. `faces`: whether
    the one who asks may be shown a face (`roles`: `view_face`) - if not, no face scan is offered at all."""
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
    placed, alone, face_not_of_day = _faces(doc, drawn_key if drawn else None, day, params) if faces else (
        [], [], set())
    offered = {a["study_key"] for a in alone}
    several = {f["frame_id"].split(":", 1)[1] for f in doc["frames"]
               if f["frame_id"].startswith("face:") and f["state"] == "ambiguous"}
    withheld = registration.withheld_results(doc)
    # a face scan result an unresolved contradiction withholds - whether or not its surface is held: the
    # contradiction is what the clinician resolves first (one surface in two studies is held by one of them: Д-134)
    face_withheld = {r["study_key"] for r in doc["module_results"] if r["accepted"] and r["kind"] == "face_scan"
                     and r["result_id"] in withheld}
    on_request = {p["study_key"] for p in placed}       # approximate, every one (Д-112): none is drawn with the scene
    not_drawn = []
    for s in doc["studies"]:
        key = s["study_key"]
        if key == drawn_key and drawn:
            continue
        own = [x for x in doc["links"] if x["study_key"] == key]
        why = ["shown_on_request"] if key in on_request else (
            ["not_the_layer_of_the_day"] if key in face_not_of_day else [])
        if s["modality"] == "face_scan" and not faces:
            why = ["face_not_shown_to_this_role"]
        elif s["modality"] == "face_scan" and key not in offered:
            # nothing of it can be shown, alone or in place: said, never a study listed without a word (R4-09) -
            # and said as it is: a study of several surfaces holds them, it is its frame that is no one surface's
            why = ["face_frames_ambiguous"] if key in several else (
                ["face_result_withheld"] if key in face_withheld else ["face_surface_not_held"])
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
            "placed": placed, "alone": alone,
            "not_drawn": not_drawn, "marks": marks,
            "link": links.get(f"study:{drawn_key}") if drawn_key else None}
