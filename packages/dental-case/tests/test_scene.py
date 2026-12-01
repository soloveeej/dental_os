"""Phase 3, the scene of the 3D view (scene.py; brief 5.3, 5.7; PLT-VIEW-01, PLT-H03; decisions Д-46, Д-54, Д-61;
gate 3: every layer drawn is the reference data set). On the fused phantom case dental-ct analysed and meshed: what is
drawn is exactly the accepted surfaces of the CBCT that defines the patient frame; every other study is listed with its
link; a surface the builder did not take, an analysis withheld or blocked, a day whose CBCT layer is another study draw
nothing in its place; tooth numbers only where the stage and the age at the CBCT are declared; the canal and the TMJ
are marks, never layers; without a patient frame, the schema."""
from __future__ import annotations

import copy

from dentalcase import params as P, registration, scene, synthetic

from phantom_cases import CT

PARAMS = P.load()


def _analysis(doc: dict) -> dict:
    return next(r for r in doc["module_results"] if r["accepted"] and r["study_key"] == CT
                and r["kind"] == "cbct_analysis")


def _drawn(sc: dict) -> dict:
    return {s["view_id"]: (layer["layer"], s) for layer in sc["layers"] for s in layer["surfaces"]}


def test_the_scene_draws_the_patient_frames_cbct_surfaces_and_nothing_else(fused):
    _, doc = fused
    assert registration.patient_frame(doc) == ("defined", [f"study:{CT}"])
    sc = scene.scene(doc, None, PARAMS)
    analysis = _analysis(doc)
    surfaces = {v["view_id"]: v for v in doc["views"] if v["result_id"] == analysis["result_id"]
                and v["role"] == "surface" and v["accepted"]}
    assert sc["state"] == "patient_frame" and sc["study_key"] == CT and sc["result_id"] == analysis["result_id"]
    assert sc["frame"] == {"frame_id": f"study:{CT}", "convention": "lps", "units": "mm"}
    drawn = _drawn(sc)
    assert surfaces and set(drawn) == set(surfaces)                  # all of them, and no view of another result
    for vid, (layer, s) in drawn.items():
        assert s["structure"] == surfaces[vid]["structure"] and layer == scene.group_of(s["structure"])
        assert s["sha256"] == surfaces[vid]["sha256"]          # the page asks for the file by it (the review of 01.12)
    assert {layer for layer, _ in drawn.values()} == set(scene.LAYERS)
    # every other study listed, with its own links as the case holds them
    listed = {n["study_key"]: n for n in sc["not_drawn"]}
    assert set(listed) == {s["study_key"] for s in doc["studies"]} - {CT}
    for key, n in listed.items():
        own = [x for x in doc["links"] if x["study_key"] == key]
        assert n["links"] == [{"link_id": x["link_id"], "level": x["level"], "reasons": x["reasons"]} for x in own]
        assert n["codes"] == []
        assert all(x["level"] != "geometric" for x in n["links"])     # nothing else is the reference data set here
    assert sc["link"] == next(x for x in doc["links"] if x["link_id"] == f"study:{CT}")


def test_a_surface_of_another_result_is_never_drawn(fused):
    """Only the frame CBCT's analysis's surfaces: a surface tied to a fusion run of the same study is not drawn."""
    _, doc = fused
    doc = copy.deepcopy(doc)
    fusion = next(r for r in doc["module_results"] if r["accepted"] and r["kind"] == "cbct_fusion")
    surface = next(v for v in doc["views"] if v["role"] == "surface")
    doc["views"].append(dict(surface, view_id=f"v{len(doc['views']) + 1}", result_id=fusion["result_id"]))
    drawn = _drawn(scene.scene(doc, None, PARAMS))
    assert doc["views"][-1]["view_id"] not in drawn and surface["view_id"] in drawn


def test_an_ambiguous_patient_frame_draws_nothing(fused, monkeypatch):
    """П-16: with two CBCTs that could define the patient frame no rule picks one - the schema, nothing drawn."""
    _, doc = fused
    monkeypatch.setattr(registration, "patient_frame", lambda d: ("ambiguous", [f"study:{CT}", "study:cbct-z"]))
    sc = scene.scene(doc, None, PARAMS)
    assert sc["state"] == "schema" and sc["layers"] == [] and sc["study_key"] is None and sc["frame"] is None


def test_a_surface_the_builder_did_not_take_is_never_drawn(fused):
    _, doc = fused
    doc = copy.deepcopy(doc)
    analysis = _analysis(doc)
    refused = next(v for v in doc["views"] if v["result_id"] == analysis["result_id"] and v["role"] == "surface")
    refused.update(accepted=False, problem="header")
    drawn = _drawn(scene.scene(doc, None, PARAMS))
    assert refused["view_id"] not in drawn and drawn


def test_an_analysis_withheld_or_blocked_draws_nothing_and_its_link_says_why(fused, monkeypatch):
    """Without the analysis there is no patient frame (П-16): the schema, the CBCT listed with its link's reason -
    the module withheld it whole, or a contradiction withholds it - never «бік не підтверджено» (Д-66)."""
    _, doc = fused
    blocked = copy.deepcopy(doc)
    _analysis(blocked)["whole_result_blocked"] = True
    withheld = copy.deepcopy(doc)
    real = registration.withheld_results
    monkeypatch.setattr(registration, "withheld_results",
                        lambda d: real(d) | ({_analysis(doc)["result_id"]} if d is withheld else set()))
    for d, why in ((blocked, "whole_result_withheld"), (withheld, "contradiction_unresolved")):
        registration.apply(d, PARAMS)                          # the links as the builder derives them
        sc = scene.scene(d, None, PARAMS)
        assert sc["state"] == "schema" and sc["layers"] == [] and sc["result_id"] is None and sc["marks"] == []
        ct = next(n for n in sc["not_drawn"] if n["study_key"] == CT)
        assert [x["reasons"] for x in ct["links"]] == [[why]] and ct["codes"] == []
    refused = copy.deepcopy(doc)
    _analysis(refused).update(accepted=False)                  # only a fusion or a planner file of the study taken
    registration.apply(refused, PARAMS)
    link = next(x for x in refused["links"] if x["link_id"] == f"study:{CT}")
    assert link["reasons"] == ["no_analysis"] and link["level"] == "semantic"
    # the scene's own guard: a frame named without an analysis it may draw draws nothing and says so
    monkeypatch.setattr(registration, "patient_frame", lambda d: ("defined", [f"study:{CT}"]))
    sc = scene.scene(blocked, None, PARAMS)
    assert sc["state"] == "schema" and next(n for n in sc["not_drawn"] if n["study_key"] == CT)["codes"] == [
        "no_analysis_to_draw"]


def test_tooth_numbers_only_where_the_stage_and_the_age_at_the_cbct_are_declared(fused):
    _, doc = fused
    sc = scene.scene(doc, None, PARAMS)
    teeth = [s for layer in sc["layers"] if layer["layer"] == "teeth" for s in layer["surfaces"]]
    assert sc["numbers_shown"] is True and teeth
    assert all(s["fdi"] == int(s["structure"].split("_")[1]) for s in teeth)
    # a number dental-ct itself withholds or limits (its analysis's numbering_withheld) is never shown
    limited = copy.deepcopy(doc)
    _analysis(limited)["observations"]["numbering_withheld"] = [16]
    by = {s["structure"]: s for layer in scene.scene(limited, None, PARAMS)["layers"] for s in layer["surfaces"]}
    assert by["tooth_16"]["fdi"] is None and by["tooth_26"]["fdi"] == 26
    for name in ("dentition_stage", "age_at_study"):
        undeclared = copy.deepcopy(doc)
        undeclared["clinical_input"][name][CT] = None
        sc = scene.scene(undeclared, None, PARAMS)
        assert sc["state"] == "patient_frame" and sc["numbers_shown"] is False
        assert all(s["fdi"] is None for layer in sc["layers"] for s in layer["surfaces"])


def test_on_a_day_the_cbct_is_drawn_only_as_that_days_layer(fused, monkeypatch):
    _, doc = fused
    day = next(s["days_from_anchor"] for s in doc["studies"] if s["study_key"] == CT)
    assert scene.scene(doc, day, PARAMS)["state"] == "patient_frame"
    assert scene.scene(doc, day + 5, PARAMS)["state"] == "patient_frame"      # the latest CBCT on or before the day
    before = scene.scene(doc, day - 1, PARAMS)
    assert before["state"] == "schema" and before["study_key"] is None and before["layers"] == []
    codes = next(n for n in before["not_drawn"] if n["study_key"] == CT)["codes"]
    assert codes[0] == "not_the_layer_of_the_day" and len(codes) > 1
    # a day whose CBCT layer is another study: the patient frame's CBCT is not drawn on it
    other = [{"layer": "cbct", "study_key": "cbct-other", "age_days": 0, "codes": []}]
    monkeypatch.setattr(registration, "layers_on", lambda d, n, p: other)
    sc = scene.scene(doc, day, PARAMS)
    assert sc["state"] == "schema" and _drawn(sc) == {}
    assert next(n for n in sc["not_drawn"] if n["study_key"] == CT)["codes"] == ["not_the_layer_of_the_day"]


def test_the_canal_and_the_tmj_are_marks_never_layers(fused, full_case):
    _, doc = fused
    sc = scene.scene(doc, None, PARAMS)
    assert [m["mark"] for m in sc["marks"]] == ["canal_on_slices_only"]
    assert not any("canal" in s["structure"] or "foramen" in s["structure"]
                   for layer in sc["layers"] for s in layer["surfaces"])
    # the full synthetic case: an MRI beside the CBCT, whose analysis came without a run that wrote surfaces
    sc = scene.scene(full_case, None, PARAMS)
    marks = {m["mark"]: m for m in sc["marks"]}
    assert set(marks) == {"canal_on_slices_only", "tmj"} and marks["tmj"]["codes"]
    assert sc["state"] == "schema" and sc["layers"] == []
    frame_ct = sc["study_key"]
    assert frame_ct and next(n for n in sc["not_drawn"] if n["study_key"] == frame_ct)["codes"] == ["no_surface_written"]


def test_without_a_patient_frame_the_scene_is_the_schema(tmp_path):
    doc = synthetic.make_case(tmp_path / "case", ("photo", "tmj_mri"))
    sc = scene.scene(doc, None, PARAMS)
    assert sc["state"] == "schema" and sc["frame"] is None and sc["study_key"] is None and sc["link"] is None
    assert sc["layers"] == [] and sc["marks"] == []
    assert {n["study_key"] for n in sc["not_drawn"]} == {s["study_key"] for s in doc["studies"]}
