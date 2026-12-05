"""The lenses (brief 6; phase 5, docs/phase5.md, sections 2-4; decisions Д-142…Д-145; PLT-LENS-01…03, PLT-INV-01):
a view of the stored case document that measures nothing, judges nothing with a number of its own and changes
nothing; each question a finding or «не оцінено» with its reason."""
from __future__ import annotations

import builtins
import copy
import json

import pytest

from dentalcase import case, lenses, synthetic

ALL = synthetic.vocab.MODALITIES


def lens(doc: dict) -> dict:
    v = lenses.view(doc, "orthodontics")
    assert v["state"] == "shown", v
    return v


def q(view: dict, qid: str) -> dict:
    return next(x for x in view["questions"] if x["id"] == qid)


@pytest.fixture(scope="module")
def ortho(full_case) -> dict:
    return lens(full_case)


def test_every_question_of_the_specification_is_answered_in_order(ortho):
    ids = [x["id"] for x in lenses.spec("orthodontics")["questions"]]
    assert ids == [f"O-{n}" for n in range(1, 17)] and [x["id"] for x in ortho["questions"]] == ids
    for x in ortho["questions"]:
        # a finding, or «не оцінено» with a reason from the closed list - never an empty answer (PLT-H06)
        assert x["state"] in ("seen", "partly_seen", "not_assessed")
        assert x["findings"] or x["not_assessed"] or x.get("inventory", {}).get("teeth")
        assert all(r["reason"] in lenses.REASONS and r["codes"] for r in x["not_assessed"])
        assert (x["state"] == "seen") == (bool(x["findings"] or x.get("inventory")) and not x["not_assessed"])


def test_the_lens_shows_only_findings_of_its_question_and_the_modules_verdicts_as_they_stand(full_case, ortho):
    by_id = {f["finding_id"]: f for f in full_case["findings"]}
    results = {r["result_id"]: r for r in full_case["module_results"]}
    o1 = q(ortho, "O-1")
    assert o1["findings"] and all(by_id[i]["quantity"].startswith("measurement:")
                                  and "group=sagittal" in by_id[i]["source_status"] for i in o1["findings"])
    # the module's rule and its norm verdicts, as it gives them: off, its threshold not confirmed
    assert [by_id[i]["quantity"] for i in o1["verdicts"] if by_id[i]["quantity"].startswith("rule:")] == [
        "rule:sagittal_class"]
    assert all("threshold_confirmed=false" in by_id[i]["verdicts"][0]["codes"] for i in o1["findings"])
    o10 = q(ortho, "O-10")
    disabled = {by_id[i]["verdicts"][0]["state"] for i in o10["verdicts"]}
    assert disabled == {"disabled"}
    for x in ortho["questions"]:
        for i in x["findings"]:
            assert results[by_id[i]["result_id"]]["accepted"] and by_id[i]["value"] is not None


def test_dental_cts_verdicts_on_a_tooth_its_bone_and_an_eruption_answer_their_questions(full_case, ortho):
    """The re-check of phase 5 (RC5-03, RC5-11): dental-ct's own verdicts on a tooth (short root: O-8; bone loss:
    O-9), on its bone (thin bone: O-9) and on an eruption (unerupted, Winter's class, Pell and Gregory's depth: O-11)
    each stand in their question, as they stand - none read by no question."""
    where = {"tooth:verdict:short_root": "O-8", "tooth:verdict:bone_loss": "O-9", "bone:verdict:thin_bone": "O-9",
             "eruption:verdict:status": "O-11", "eruption:verdict:winter": "O-11",
             "eruption:verdict:pell_gregory_depth": "O-11"}
    for quantity, qid in where.items():
        ids = {f["finding_id"] for f in full_case["findings"] if f["quantity"] == quantity}
        assert ids and ids <= set(q(ortho, qid)["verdicts"]), quantity


def test_what_a_module_cannot_give_yet_is_said_with_its_own_reasons(full_case, ortho):
    by_id = {f["finding_id"]: f for f in full_case["findings"]}
    for qid in ("O-4", "O-5", "O-6"):
        x = q(ortho, qid)
        # dental-seg measures no arch, tooth or bite yet: only whether each jaw has teeth is seen
        assert {by_id[i]["quantity"] for i in x["findings"]} <= {"edentulous:state"}
        assert x["state"] in ("partly_seen", "not_assessed") and {r["reason"] for r in x["not_assessed"]} == {
            "module_cannot"}
    assert any("occlusion=single_arch_document" in r["codes"] for r in q(ortho, "O-6")["not_assessed"])
    # each value it did not give is named with its own reasons, beside the values it gave (H06, H13)
    o9 = q(ortho, "O-9")
    nulls = [i for r in o9["not_assessed"] for i in r.get("findings", [])]
    assert o9["findings"] and nulls and all(by_id[i]["value"] is None for i in nulls)
    assert {r["reason"] for r in o9["not_assessed"]} == {"module_cannot"}
    assert {"thickness_mm=below_resolution"} <= {c for r in o9["not_assessed"] for c in r["codes"]}
    assert o9["state"] == "partly_seen"
    face = q(ortho, "O-14")
    assert face["state"] == "partly_seen" and {"reason": "not_in_v1", "codes": ["face_scan_measurements_not_in_v1"],
                                               "study_key": "face-scan"} in face["not_assessed"]


def test_a_lens_names_the_scenes_layers_its_questions_look_at(ortho):
    """Brief 6: a lens is a choice of layers, findings and measurements; it changes no layer of the model."""
    from dentalcase import scene

    assert ortho["layers"] == ["teeth", "bone", "airway"] and set(ortho["layers"]) <= set(scene.LAYERS)


def test_the_lens_command_prints_the_lenses_of_the_stored_case_and_says_a_failed_one(full_case, tmp_path,
                                                                                      capsys, monkeypatch):
    from dentalcase import build, cli

    case_dir = tmp_path / "case"
    case_dir.mkdir()
    build.write(case_dir, copy.deepcopy(full_case))
    assert cli.main(["lens", str(case_dir)]) == 0
    assert json.loads(capsys.readouterr().out) == lenses.views(case.load(case_dir / "case.json"))
    assert cli.main(["lens", str(case_dir), "--lens", "orthodontics"]) == 0
    assert [v["lens"] for v in json.loads(capsys.readouterr().out)] == ["orthodontics"]
    monkeypatch.setattr(lenses, "_answer", lambda *a: 1 / 0)
    assert cli.main(["lens", str(case_dir)]) == 1
    assert json.loads(capsys.readouterr().out) == [{"lens": "orthodontics", "state": "lens_failed",
                                                     "error": "ZeroDivisionError"}]
    with pytest.raises(SystemExit):
        cli.main(["lens", str(case_dir), "--lens", "aligners"])        # no such lens yet


def test_no_draft_problem_without_an_approved_rule(ortho):
    """Д-143, PLT-H17: today every module verdict is disabled or unconfirmed - nothing for the draft list."""
    assert ortho["problems"] == {"rules": "none_approved", "approved_shown": 0, "items": []}


def _with_verdict(doc: dict, quantity: str, **change) -> dict:
    doc = copy.deepcopy(doc)
    f = next(x for x in doc["findings"] if x["quantity"].startswith(quantity) and x["verdicts"])
    f["verdicts"][0].update(change)
    return doc, f["finding_id"]


def test_a_module_verdict_enters_the_draft_list_only_where_its_module_enables_it_with_approved_thresholds(full_case):
    """Д-143, source 1 (the review of phase 5, R5-14): dental-ct enables a verdict only when every parameter it rests on
    is approved - such a verdict enters the draft list, and «немає затверджених правил» is no longer said;
    dental-ceph's rule only enabled with its z threshold confirmed; a norm comparison waits for the user's norm register
    (phase 6), the photo module's flag for norms the user verified; a state the platform does not know never enters."""
    doc, fid = _with_verdict(full_case, "dehiscence_fenestration:", state="enabled", codes=[])
    by_id = {f["finding_id"]: f for f in doc["findings"]}
    # enabled, its result not given: an approved rule, no problem (the finding stays in its question)
    assert by_id[fid]["value"] is None
    assert lens(doc)["problems"] == {"rules": "approved", "approved_shown": 1, "items": []}
    # the module's condition: true enters, false does not; a classification enters whatever its class (Д-166)
    for value, holds in ((True, True), (False, False), ("suspected", True)):
        by_id[fid]["value"] = value
        p = lens(doc)["problems"]
        assert p["rules"] == "approved" and [(x["source"], x["question"], x["finding_id"]) for x in p["items"]] == (
            [("module_verdict", "O-10", fid)] if holds else []), value
    doc, fid = _with_verdict(full_case, "rule:sagittal_class", state="enabled", codes=["z_threshold_confirmed=false"])
    next(f for f in doc["findings"] if f["finding_id"] == fid)["value"] = "class_II"
    assert lens(doc)["problems"] == {"rules": "none_approved", "approved_shown": 0, "items": []}
    doc, fid = _with_verdict(full_case, "rule:sagittal_class", state="enabled", codes=["z_threshold_confirmed=true"])
    for value in ("class_I", "class_II", "class_III", "conflict"):
        next(f for f in doc["findings"] if f["finding_id"] == fid)["value"] = value
        assert [x["finding_id"] for x in lens(doc)["problems"]["items"]] == [fid], value
    for quantity, change in (("measurement:SNA", {"state": "high", "codes": ["threshold_confirmed=true"]}),
                             ("parameter:face.chin_deviation", {"state": "outside_norm"}),
                             ("dehiscence_fenestration:", {"state": "maybe"})):
        doc, fid = _with_verdict(full_case, quantity, **change)
        next(f for f in doc["findings"] if f["finding_id"] == fid)["value"] = True
        assert lens(doc)["problems"] == {"rules": "none_approved", "approved_shown": 0, "items": []}, quantity
    # an approved verdict held back with its value (here: the study's age not declared) still makes the rules
    # approved - «немає затверджених правил» would be false (the re-check, RC5-09) - though none is shown
    doc, fid = _with_verdict(full_case, "dehiscence_fenestration:", state="enabled", codes=[])
    next(f for f in doc["findings"] if f["finding_id"] == fid)["value"] = True
    cbct = next(s["study_key"] for s in doc["studies"] if s["modality"] == "cbct")
    del doc["clinical_input"]["age_at_study"][cbct]
    assert lens(doc)["problems"] == {"rules": "approved", "approved_shown": 0, "items": []}


def test_a_missing_modality_is_data_missing_never_normal(tmp_path):
    doc = synthetic.make_case(tmp_path, ("intraoral_scan", "photo"))
    v = lens(doc)
    for qid, modality in (("O-1", "ceph"), ("O-8", "cbct"), ("O-15", "tmj_mri")):
        assert q(v, qid)["state"] == "not_assessed"
        assert q(v, qid)["not_assessed"] == [{"reason": "data_missing", "codes": [f"modality={modality}"]}]


def test_the_clinicians_declarations_are_awaited_before_any_tooth_by_number(tmp_path):
    doc = synthetic.make_case(tmp_path, ALL, clinical="none")
    v = lens(doc)
    for qid in ("O-8", "O-9", "O-4"):
        x = q(v, qid)
        assert not x["findings"] and {r["reason"] for r in x["not_assessed"]} == {"awaiting_clinician"}
    # the cephalogram's values are no numbered teeth: they wait for its mandible state alone (declared nothing here)
    assert {r["reason"] for r in q(v, "O-1")["not_assessed"]} == {"mandible_state_not_habitual"}
    # a source that needs no declaration for its other values still shows no tooth by number without them (the
    # photographs' values per tooth): counted under the reason, never shown (the re-check, RC5-01)
    by_id = {f["finding_id"]: f for f in doc["findings"]}
    o14 = q(v, "O-14")
    held = [r for r in o14["not_assessed"] if r["reason"] == "awaiting_clinician" and r["study_key"] == "photo"]
    teeth = [f for f in doc["findings"] if f["entity"]["kind"] == "tooth" and f["entity"]["namespace"] == "dental-photo"
             and f["quantity"].startswith(("parameter:smile.", "parameter:face.", "parameter:rest."))]
    assert len(held) == 1 and held[0]["held"] == len(teeth) > 0 and "findings" not in held[0]
    assert o14["findings"] and not [i for i in o14["findings"] if by_id[i]["entity"]["kind"] == "tooth"]


def test_a_result_its_module_blocks_whole_gives_no_finding(tmp_path):
    doc = synthetic.make_case(tmp_path, ("cbct",), ct="blocked")
    x = q(lens(doc), "O-8")
    assert not x["findings"] and {r["reason"] for r in x["not_assessed"]} == {"module_blocked"}


def test_a_result_a_contradiction_withholds_gives_no_finding(full_case):
    doc = copy.deepcopy(full_case)
    ct = next(r["result_id"] for r in doc["module_results"] if r["accepted"] and r["kind"] == "cbct_analysis")
    doc["contradictions"].append({"contradiction_id": "c99", "topic": "tooth_presence", "sources": [ct],
                                  "codes": [], "withholds": "result", "resolved": False})
    v = lens(doc)
    x = q(v, "O-8")
    assert not x["findings"] and x["not_assessed"] == [
        {"reason": "result_withheld", "codes": ["contradiction=c99"], "study_key": "cbct"}]
    assert all(row["result_id"] != ct for row in q(v, "O-16")["inventory"]["teeth"])    # nor its teeth
    assert {"reason": "result_withheld", "codes": ["contradiction=c99"], "study_key": "cbct"} in q(v, "O-16")[
        "not_assessed"]


def test_each_study_a_lens_shows_carries_its_place_in_time_and_a_withheld_date_is_never_said(full_case):
    """H04, brief 4.4: the lens shows the findings of every study, each with its own day - never one as the patient's
    present; a day a contradiction withholds is not said, an undated study says so. Brief 5.5 (the re-check of phase
    5): each with its links to the avatar - their level and reasons as the scene has them, a scan's per jaw."""
    doc = copy.deepcopy(full_case)
    v = lens(doc)
    used = {i for x in v["questions"] for i in x["results"]}
    study = {r["result_id"]: r["study_key"] for r in doc["module_results"]}
    days = {s["study_key"]: s["days_from_anchor"] for s in doc["studies"]}
    assert set(v["studies"]) == {study[i] for i in used}
    assert all(s["date"] == "dated" and s["days_from_anchor"] == days[k] is not None for k, s in v["studies"].items())
    for k, s in v["studies"].items():
        assert s["links"] and s["links"] == [{"link_id": x["link_id"], "level": x["level"], "reasons": x["reasons"]}
                                             for x in doc["links"] if x.get("study_key") == k], k
    assert {x["level"] for s in v["studies"].values() for x in s["links"]} >= {"geometric", "semantic"}
    scans = [k for k, s in v["studies"].items() if s["modality"] == "intraoral_scan"]
    assert scans and all(x["link_id"] in (f"scan:{k}:upper", f"scan:{k}:lower", f"occlusion:{k}")
                         for k in scans for x in v["studies"][k]["links"])
    ct = next(r for r in doc["module_results"] if r["accepted"] and r["kind"] == "cbct_analysis")
    doc["contradictions"].append({"contradiction_id": "c98", "topic": "date", "sources": [ct["result_id"]],
                                  "codes": [], "withholds": "date", "resolved": False})
    w = lens(doc)
    links = v["studies"][ct["study_key"]]["links"]
    assert w["studies"][ct["study_key"]] == {"modality": "cbct", "date": "withheld", "days_from_anchor": None,
                                             "mandible_state": "unknown", "links": links}
    assert q(w, "O-8")["findings"] == q(v, "O-8")["findings"]       # its date, never its results (5.6)
    doc = copy.deepcopy(full_case)
    next(s for s in doc["studies"] if s["study_key"] == ct["study_key"])["days_from_anchor"] = None
    assert lens(doc)["studies"][ct["study_key"]] == {"modality": "cbct", "date": "undated", "days_from_anchor": None,
                                                     "mandible_state": "unknown", "links": links}


def test_an_occlusal_value_of_any_module_comes_only_from_a_study_in_habitual_occlusion(full_case, ortho):
    """Brief 5.3, H15 (R5-05; the re-check, RC5-01, RC5-14): the photo's occlusal midline is a value of the bite, and a
    cephalogram's measurements put the mandible where its study holds it - shown only from a study declared in habitual
    occlusion; what is held back is counted, never shown (no finding id reaches the page)."""
    by_id = {f["finding_id"]: f for f in full_case["findings"]}
    ceph = {s["study_key"]: s for s in full_case["studies"]}["ceph"]
    assert ceph["mandible_state"] == "habitual_occlusion"          # the synthetic cephalogram is declared so
    assert {"measurement:Overjet", "measurement:Overbite", "measurement:U1_L1"} <= {
        by_id[i]["quantity"] for i in q(ortho, "O-3")["findings"]}
    o7 = q(ortho, "O-7")
    assert not [i for i in o7["findings"] if by_id[i]["quantity"].startswith("parameter:occlusion.")]
    gated = next(r for r in o7["not_assessed"] if r["reason"] == "mandible_state_not_habitual")
    occlusion = [f for f in full_case["findings"] if f["quantity"].startswith("parameter:occlusion.midline.")]
    assert gated["codes"] == ["mandible_state=unknown"] and gated["held"] == len(occlusion) and "findings" not in gated
    doc = copy.deepcopy(full_case)
    for st in doc["studies"]:
        if st["modality"] == "ceph":
            st["mandible_state"] = "unknown"
    v = lens(doc)
    for qid in ("O-1", "O-2", "O-3", "O-14"):
        x = q(v, qid)
        assert not [i for i in x["findings"] + x["verdicts"] if by_id[i]["quantity"].startswith(("measurement:", "rule:"))]
        held = [r for r in x["not_assessed"] if r["reason"] == "mandible_state_not_habitual" and r["study_key"] == "ceph"]
        assert len(held) == 1 and held[0]["held"] > 0 and "findings" not in held[0], qid
    for st in doc["studies"]:
        if st["modality"] in ("ceph", "photo"):
            st["mandible_state"] = "habitual_occlusion"
    v = lens(doc)
    assert [i for i in q(v, "O-7")["findings"] if by_id[i]["quantity"].startswith("parameter:occlusion.")]
    assert not [r for x in v["questions"] for r in x["not_assessed"] if r["reason"] == "mandible_state_not_habitual"]


def test_a_jaw_dental_ct_leaves_out_of_its_transverse_table_is_said_and_the_soft_tissue_profile_is_shown(full_case,
                                                                                                         ortho):
    """R5-12, R5-20: O-12 says the jaw dental-ct gives no transverse value for; O-14 holds the cephalogram's soft
    tissue profile beside the photos."""
    assert "transverse.lower=not_given" in {c for r in q(ortho, "O-12")["not_assessed"] for c in r["codes"]}
    by_id = {f["finding_id"]: f for f in full_case["findings"]}
    assert [i for i in q(ortho, "O-14")["findings"] if "group=soft_tissue" in by_id[i]["source_status"]]


def test_a_clinicians_entry_whose_results_a_contradiction_withholds_says_so(full_case):
    """Brief 5.6 (R5-04): what rests on a withheld result waits - the entry names the contradictions that withhold the
    results its question rests on, until they are resolved."""
    doc = copy.deepcopy(full_case)
    ct = next(r["result_id"] for r in doc["module_results"] if r["accepted"] and r["kind"] == "cbct_analysis")
    doc["review"]["decisions"].append({"decision_id": "d1", "kind": "lens_entry",
                                       "subject": {"lens": "orthodontics", "question": "O-8"}, "basis": [],
                                       "answer": "entry", "note": "x", "by": "clinician", "state": "applied"})
    assert lens(doc)["problems"]["items"][0]["withheld"] == []
    doc["contradictions"].append({"contradiction_id": "c99", "topic": "age", "sources": [ct], "codes": [],
                                  "withholds": "result", "resolved": False})
    item = lens(doc)["problems"]["items"][0]
    assert item["withheld"] == ["c99"] and item["state"] == "applied"
    doc["contradictions"][-1]["resolved"] = True
    assert lens(doc)["problems"]["items"][0]["withheld"] == []


def test_a_clinicians_entry_on_a_result_its_module_blocks_says_so(tmp_path):
    """Д-143 with brief 5.6: an entry whose question rests on a result its module withholds whole says so (the
    review of phase 5, R5-04) - as it does of a result a contradiction withholds."""
    doc = synthetic.make_case(tmp_path, ("cbct",), ct="blocked")
    ct = next(r for r in doc["module_results"] if r["kind"] == "cbct_analysis")
    assert ct["accepted"] and ct["whole_result_blocked"]
    doc["review"]["decisions"].append({"decision_id": "d1", "kind": "lens_entry", "answer": "entry",
                                       "subject": {"lens": "orthodontics", "question": "O-8"}, "note": "a note",
                                       "by": "clinician", "state": "applied"})
    items = lens(doc)["problems"]["items"]
    assert [(x["source"], x["blocked"], x["withheld"]) for x in items] == [("clinician", [ct["result_id"]], [])]


def test_occlusion_is_read_only_from_a_study_in_habitual_occlusion(tmp_path):
    """H15, brief 5.3: one study's mandible position is not the patient's bite."""
    doc = synthetic.make_case(tmp_path, ALL, bite=False)
    x = q(lens(doc), "O-6")
    assert x["not_assessed"] and {r["reason"] for r in x["not_assessed"]} == {"mandible_state_not_habitual"}


def test_a_tooth_whose_number_dental_ct_withholds_is_not_shown_by_that_number(full_case):
    doc = copy.deepcopy(full_case)
    ct = next(r for r in doc["module_results"] if r["accepted"] and r["kind"] == "cbct_analysis")
    ct["observations"]["numbering_withheld"] = [11, 21]
    x = q(lens(doc), "O-8")
    by_id = {f["finding_id"]: f for f in doc["findings"]}
    assert x["findings"] and {by_id[i]["entity"]["fdi"] for i in x["findings"]}.isdisjoint({11, 21})
    blocked = next(r for r in x["not_assessed"] if r["reason"] == "module_blocked")
    assert blocked["codes"] == ["numbering_withheld=11", "numbering_withheld=21"] and blocked["study_key"] == "cbct"
    # held back - counted, never pointed at: no id of theirs reaches the page (the re-check, RC5-01)
    held = [f for f in doc["findings"] if f["result_id"] == ct["result_id"] and f["entity"].get("fdi") in (11, 21)
            and f["quantity"] in ("tooth:angulation_deg", "tooth:inclination_deg", "tooth:tilt_from_plane_normal_deg",
                                  "tooth:verdict:short_root")]
    assert "findings" not in blocked and blocked["held"] == len(held) == 8
    # nor in any other question, nor in the inventory (R5-01): O-12's molars, O-9's bone, the inventory's rows
    v = lens(doc)
    for qid in ("O-9", "O-10", "O-11", "O-12"):
        assert not {by_id[i]["entity"].get("fdi") for i in q(v, qid)["findings"]} & {11, 21}, qid
    assert not [r for r in q(v, "O-16")["inventory"]["teeth"] if r["result_id"] == ct["result_id"]
                and r["fdi"] in (11, 21)]


def test_a_result_the_platform_did_not_take_is_said_as_refused(tmp_path):
    doc = synthetic.make_case(tmp_path, ("intraoral_scan", "cbct", "ceph"), damaged=True)
    refused = [r for r in doc["module_results"] if not r["accepted"]]
    assert refused
    x = next(y for y in lens(doc)["questions"] if any(
        r["reason"] == "module_refused" for r in y["not_assessed"]))
    assert any(c.startswith(refused[0]["result_id"]) for r in x["not_assessed"] for c in r["codes"])


def test_a_refusal_of_another_kind_is_no_reason_of_a_question(full_case):
    """A study whose result of the kind a question asks is not in the case says so (`no_result`); a refused file of
    another kind of the same module is not that reason - one of no kind the platform could read is."""
    doc = copy.deepcopy(full_case)
    study = next(s for s in doc["studies"] if s["modality"] == "cbct")
    res = {r["result_id"]: r for r in doc["module_results"]}
    other = next(i for i in study["result_ids"] if res[i]["kind"] != "cbct_analysis")
    res[other].update(accepted=False, rejection={"code": "schema_invalid", "codes": []})
    study["result_ids"] = [i for i in study["result_ids"] if res[i]["kind"] != "cbct_analysis"]
    for qid in ("O-8", "O-16"):
        assert {"reason": "no_result", "codes": ["result=cbct_analysis"], "study_key": study["study_key"]} in q(
            lens(doc), qid)["not_assessed"], qid
    res[other]["kind"] = None
    for qid in ("O-8", "O-16"):
        assert {"reason": "module_refused", "codes": [f"{other}:schema_invalid"], "study_key": study["study_key"]} in q(
            lens(doc), qid)["not_assessed"], qid


def test_the_inventory_of_teeth_holds_each_modalitys_own_teeth_and_renumbers_nothing(full_case, ortho):
    """Д-145, brief 5.2 (the review of phase 5, R5-01…R5-03, R5-17): each result's own teeth in its module's numbering -
    present, said missing or absent by its module, given without a number - each with the registrations that placed
    it and their identity; no row joins two modules by a number alone; a jaw whose missing teeth dental-ct does not
    assess is said, and so are the contradictions on teeth."""
    o16 = q(ortho, "O-16")
    inv = o16["inventory"]
    held = {r["result_id"]: set((r["observations"] or {}).get("teeth") or []) for r in full_case["module_results"]
            if r["accepted"] and r["kind"] in ("scan_segmentation", "cbct_analysis")}
    present = {(r["result_id"], r["fdi"]) for r in inv["teeth"] if r["state"] == "present"}
    assert present == {(rid, t) for rid, teeth in held.items() for t in teeth}
    # the teeth dental-ct itself says are missing, as its inventory says it (its fixture: 46 and 36 missing, the
    # third molars 18, 28 and 48 absent) - never read from a tooth a result lacks
    said = {(r["result_id"], r["fdi"], r["state"]) for r in inv["teeth"] if r["state"] != "present"}
    ct = next(r["result_id"] for r in full_case["module_results"] if r["accepted"] and r["kind"] == "cbct_analysis")
    assert {(t, st) for rid, t, st in said if rid == ct} == {(46, "missing"), (36, "missing"),
                                                            (18, "third_molar_absent"), (28, "third_molar_absent"),
                                                            (48, "third_molar_absent")}
    regs = {g["registration_id"]: g for g in full_case["registrations"]}
    for row in inv["teeth"]:
        for x in row["placed"]:            # a placement names the registration, its identity and side as they stand
            g = regs[x["registration_id"]]
            assert x == {"registration_id": g["registration_id"], "identity": g["identity"], "side": g["side"],
                         "level": g["level"]}
            assert row["result_id"] in (g["result_id"], *g["pairing"].values())
    assert o16["results"] == sorted(held)


def test_the_inventory_waits_for_the_declarations_keeps_a_blocked_result_out_and_says_what_it_cannot(tmp_path):
    """R5-01, R5-03, R5-17: without the dentition stage and age of a study none of its teeth is listed by number; a
    result its module defers whole gives no tooth; dental-ct's jaws whose missing teeth it does not assess are said,
    and the question is then partly assessed; a tooth without a number is listed as such."""
    doc = synthetic.make_case(tmp_path / "a", ("intraoral_scan", "cbct"), clinical="stage_only")
    x = q(lens(doc), "O-16")
    assert x["inventory"]["teeth"] == [] and x["state"] == "not_assessed"
    assert {r["reason"] for r in x["not_assessed"]} == {"awaiting_clinician"}
    assert all(c.endswith("=null") and ".age_at_study." in c for r in x["not_assessed"] for c in r["codes"])
    doc = synthetic.make_case(tmp_path / "b", ("intraoral_scan",), clinical="child")
    seg = [r for r in doc["module_results"] if r["accepted"] and r["kind"] == "scan_segmentation"]
    blocked = [r["result_id"] for r in seg if r["whole_result_blocked"]]
    x = q(lens(doc), "O-16")
    assert blocked and not [r for r in x["inventory"]["teeth"] if r["result_id"] in blocked]
    assert [r for r in x["not_assessed"] if r["reason"] == "module_blocked"]
    doc = synthetic.make_case(tmp_path / "c", ("cbct",), ct="small_field")
    x = q(lens(doc), "O-16")
    nas = x["inventory"]["missing_not_assessed"]
    assert nas and x["state"] == "partly_seen"
    assert {c for r in x["not_assessed"] if r["reason"] == "module_cannot" for c in r["codes"]} == {
        c for n in nas for c in n["codes"]}


def test_the_inventory_on_the_fused_phantom_places_each_tooth_only_by_its_own_results_registrations(fused):
    """The re-check of phase 5 (RC5-05; Д-145, Д-168): on the fused phantom - the CBCT and its five scan visits, run by
    the real dental-ct - a tooth's row names only the registrations of the tooth map that placed that tooth and rest on
    its own result: a visit's teeth never another visit's, never one that did not place it (two visits' lower
    registrations place no 34, 35 or 48); the CBCT's teeth by every visit whose registration placed them; a tooth
    dental-ct says is missing by none. The unresolved contradictions on teeth are listed in the case's order - one on
    the side is no contradiction on teeth, and a resolved one is not listed."""
    _, doc = fused
    inv = q(lens(doc), "O-16")["inventory"]
    regs = {g["registration_id"]: g for g in doc["registrations"]}
    ct = next(r["result_id"] for r in doc["module_results"] if r["accepted"] and r["kind"] == "cbct_analysis")
    not_placed = {(e["fdi"], x["registration_id"]) for e in doc["tooth_map"] for x in e["registrations"] or []
                  if x["state"] != "placed"}
    # the phantom as this test means it: a registration that did not place a tooth its visit's scan holds
    assert {(row["fdi"], g) for row in inv["teeth"] for (t, g) in not_placed
            if t == row["fdi"] and regs[g]["pairing"]["scan_result"] == row["result_id"]}
    for row in inv["teeth"]:
        for x in row["placed"]:
            assert (row["fdi"], x["registration_id"]) not in not_placed, row
            g = regs[x["registration_id"]]
            if row["result_id"] != ct:
                assert g["pairing"]["scan_result"] == row["result_id"], (row, g["registration_id"])
            assert x == {"registration_id": g["registration_id"], "identity": g["identity"], "side": g["side"],
                         "level": g["level"]}
        if row["state"] != "present":
            assert row["placed"] == [], row
    assert max(len(r["placed"]) for r in inv["teeth"] if r["result_id"] == ct) > 1
    on_teeth = [c["contradiction_id"] for c in doc["contradictions"] if c["topic"] in ("tooth_presence",
                                                                                       "tooth_numbering")]
    other = [c["contradiction_id"] for c in doc["contradictions"] if c["contradiction_id"] not in on_teeth]
    assert len(on_teeth) > 9 and other and inv["contradictions"] == on_teeth
    changed = copy.deepcopy(doc)
    changed["contradictions"][0]["resolved"] = True
    assert q(lens(changed), "O-16")["inventory"]["contradictions"] == on_teeth[1:]


def test_a_tooth_dental_ct_says_is_missing_in_a_segment_whose_numbers_it_withholds_is_held_back(germ):
    """The re-check of phase 5 (RC5-15, RC5-01; Д-163, Д-168): the germ phantom - dental-ct withholds the numbers of
    the lower right segment (its successor germ) and says 46 missing and 48 absent there, 34, 35 and 36 missing in the
    lower left: the absences of the segment whose numbering it withholds are held back with its numbers - counted on
    the reason, never shown -, those of the other segments stand as it says them."""
    _, doc = germ
    o16 = q(lens(doc), "O-16")
    ct = next(r for r in doc["module_results"] if r["accepted"] and r["kind"] == "cbct_analysis")
    withheld = set(ct["observations"]["numbering_withheld"])
    said = {f["entity"]["fdi"] for f in doc["findings"] if f["result_id"] == ct["result_id"]
            and f["quantity"] in ("inventory:missing", "inventory:third_molar_absent") and f["value"] is True}
    assert withheld and {t // 10 for t in withheld} == {4} and {46, 48, 34, 35, 36} <= said
    rows = [r for r in o16["inventory"]["teeth"] if r["result_id"] == ct["result_id"]]
    assert not [r for r in rows if r["fdi"] in withheld or r["fdi"] in (46, 48)]
    assert {r["fdi"] for r in rows if r["state"] != "present"} == {t for t in said if t // 10 != 4}
    reason = next(r for r in o16["not_assessed"] if r["reason"] == "module_blocked")
    assert reason["codes"] == [f"numbering_withheld={t}" for t in sorted(withheld)] and "findings" not in reason
    assert reason["held"] == len(set(ct["observations"]["teeth"]) & withheld) + len({t for t in said if t // 10 == 4})


def test_the_inventory_carries_its_results_partial_blocks_and_says_a_jaw_without_teeth(full_case, ortho, tmp_path):
    """The re-check of phase 5 (RC5-06, RC5-08; Д-168): the inventory carries the partial blocks of the results it
    lists, as every question does, and a jaw dental-seg says has no tooth is said - never an inventory empty without a
    word."""
    o16 = q(ortho, "O-16")
    want = sorted({f"{r['result_id']}:{b}" for r in full_case["module_results"] if r["result_id"] in o16["results"]
                   for b in r["module_blocks"] or []})
    assert want and o16["module_blocks"] == want
    doc = synthetic.make_case(tmp_path, ("intraoral_scan",))
    seg = [r for r in doc["module_results"] if r["accepted"] and r["kind"] == "scan_segmentation"]
    index = {f["finding_id"]: n for n, f in enumerate(doc["findings"])}
    for r in seg:
        r["observations"]["teeth"] = []
        for f in doc["findings"]:
            if f["result_id"] == r["result_id"] and f["quantity"] == "edentulous:state":
                f["value"] = "complete"
                doc["null_reasons"].pop(f"/findings/{index[f['finding_id']]}/value", None)
    x = q(lens(doc), "O-16")
    jaws = sorted(f["entity"]["jaw"] for f in doc["findings"] if f["quantity"] == "edentulous:state"
                  and f["result_id"] in {r["result_id"] for r in seg})
    assert jaws and sorted(r["codes"][0] for r in x["inventory"]["teeth"]) == [f"jaw={j}" for j in jaws]
    assert {(r["state"], r["fdi"], r["codes"][1]) for r in x["inventory"]["teeth"]} == {
        ("edentulous", None, "edentulous.state=complete")}
    assert x["state"] != "not_assessed" or x["not_assessed"]


def test_a_source_whose_result_holds_no_finding_of_its_question_says_so(full_case):
    """The re-check of phase 5 (RC5-05): a result of the source's kind holding no finding its question names is said -
    its module gives none of them - never a question left out in silence."""
    doc = copy.deepcopy(full_case)
    ct = next(r for r in doc["module_results"] if r["accepted"] and r["kind"] == "cbct_analysis")
    doc["findings"] = [f for f in doc["findings"]
                       if not (f["result_id"] == ct["result_id"] and f["quantity"].split(":")[0] == "airway")]
    x = q(lens(doc), "O-13")
    assert x["state"] == "not_assessed" and not x["findings"] and not x["verdicts"]
    assert x["not_assessed"] == [{"reason": "module_cannot", "codes": ["no_finding"], "study_key": ct["study_key"],
                                  "findings": []}]


def test_a_value_the_platform_did_not_take_is_said_as_its_own_never_the_modules(full_case):
    """Д-173 (the re-check of phase 5, RC5-13): a value its module gave that the case document cannot hold as written
    is the platform's refusal - said as such, with its codes and the value's place -, never «модуль значення не дав»."""
    doc = copy.deepcopy(full_case)
    index = {f["finding_id"]: n for n, f in enumerate(doc["findings"])}
    f = next(f for f in doc["findings"] if f["quantity"] == "rule:sagittal_class")
    f["value"] = None
    doc["null_reasons"][f"/findings/{index[f['finding_id']]}/value"] = {"reason": "value_not_taken",
                                                                         "codes": ["value_not_taken"]}
    x = q(lens(doc), "O-1")
    refused = [r for r in x["not_assessed"] if r["reason"] == "value_not_taken"]
    assert refused == [{"reason": "value_not_taken", "codes": ["value_not_taken"], "study_key": "ceph",
                        "findings": [f["finding_id"]]}]
    assert not [r for r in x["not_assessed"] if r["reason"] == "module_cannot" and f["finding_id"] in r["findings"]]


def test_a_tooth_without_a_number_is_listed_as_such(full_case):
    doc = copy.deepcopy(full_case)
    seg = next(r for r in doc["module_results"] if r["accepted"] and r["kind"] == "scan_segmentation")
    doc["findings"].append({"finding_id": f"f{len(doc['findings']) + 1}", "result_id": seg["result_id"],
                            "entity": {"kind": "arch", "jaw": "lower"}, "quantity": "tooth:unnumbered", "value": True,
                            "unit": None, "frame": "scan", "uncertainty": [],
                            "source_status": ["nearest_fdi=31", "supernumerary=true", "code=211"], "verdicts": [],
                            "evidence": []})
    rows = [r for r in q(lens(doc), "O-16")["inventory"]["teeth"] if r["state"] == "unnumbered"]
    assert rows == [{"result_id": seg["result_id"], "fdi": None, "state": "unnumbered", "placed": [],
                     "codes": ["nearest_fdi=31", "supernumerary=true", "code=211"]}]


def test_a_lens_reads_the_case_document_alone_and_changes_nothing(full_case, monkeypatch):
    doc = copy.deepcopy(full_case)
    before = json.dumps(doc, sort_keys=True)

    def no_file(*a, **k):
        raise AssertionError("a lens opened a file")

    lens(doc)                                    # its specification is read once, then kept
    monkeypatch.setattr(builtins, "open", no_file)
    lens(doc)
    assert json.dumps(doc, sort_keys=True) == before and case.problems(doc) == []


def test_one_lens_failing_is_said_as_its_own_failure_without_its_text(full_case):
    doc = copy.deepcopy(full_case)
    doc["findings"][0].pop("quantity")
    v = lenses.view(doc, "orthodontics")
    assert v == {"lens": "orthodontics", "state": "lens_failed", "error": "KeyError"}
    assert [x["state"] for x in lenses.views(full_case)] == ["shown"]


def test_every_word_a_lens_shows_is_in_the_glossary():
    from dentalcase import page

    words = ["lens_seen", "lens_not_assessed", "lens_problems", "lens_rules_none_approved", "lens_verdicts",
             "lens_failed"] + [f"lens_{i}" for i in lenses.LENS_IDS] + [f"lens_reason_{r}" for r in lenses.REASONS] + \
        [f"lens_state_{s}" for s in ("seen", "partly_seen", "not_assessed")] + \
        [x["term"] for i in lenses.LENS_IDS for x in lenses.spec(i)["questions"]]
    for w in words:
        assert page.term(w, "uk") and page.term(w, "en"), w


# ------------------------------------------------------------------------------- the clinician's own entries (Д-143)
@pytest.fixture
def ct_case(fused, tmp_path):
    from phantom_cases import copy_of
    from dentalcase import manifest

    case_dir = copy_of(fused, tmp_path)
    return case_dir, manifest.refresh(case_dir)


def test_the_clinicians_entry_enters_the_draft_list_and_goes_stale_with_its_results(ct_case):
    from phantom_cases import CLINICIAN
    from dentalcase import manifest, review

    case_dir, doc = ct_case
    o8 = {"lens": "orthodontics", "question": "O-8"}
    ct = next(r for r in doc["module_results"] if r["accepted"] and r["kind"] == "cbct_analysis")
    assert review.basis(doc, "lens_entry", o8) == sorted(
        r["sha256"] for r in doc["module_results"] if r["accepted"] and r["kind"] == "cbct_analysis")
    assert ct["sha256"] in review.basis(doc, "lens_entry", o8)
    for note, why in ((None, "note_required"), ("   ", "note_required"), ("01.12.2026", "note_identifier_suspect")):
        with pytest.raises(review.DecisionRefused, match=why):
            review.decide(case_dir, doc, CLINICIAN, "lens_entry", o8, "entry", note)
    for bad in ({"lens": "orthodontics", "question": "O-99"}, {"lens": "aligners", "question": "O-8"},
                {"lens": "orthodontics"}, {"lens": "orthodontics", "question": "O-8", "jaw": "upper"}):
        with pytest.raises(review.DecisionRefused, match="unknown_subject"):
            review.decide(case_dir, doc, CLINICIAN, "lens_entry", bad, "entry", "a note")
    # a question no result of the case answers takes no entry: an entry rests on what the lens shows
    with pytest.raises(review.DecisionRefused, match="subject_not_in_case"):
        review.decide(case_dir, doc, CLINICIAN, "lens_entry", {"lens": "orthodontics", "question": "O-1"}, "entry",
                      "a note")
    review.decide(case_dir, doc, CLINICIAN, "lens_entry", o8, "entry", "нахил коренів 13 і 23 - перевірити")
    doc = manifest.refresh(case_dir)
    assert case.problems(doc) == []
    assert lens(doc)["problems"] == {"rules": "none_approved", "approved_shown": 0, "items": [
        {"source": "clinician", "decision_id": "d1", "question": "O-8", "note": "нахил коренів 13 і 23 - перевірити",
         "by": "clinician", "state": "applied", "withheld": [], "blocked": []}]}
    # the results the question rests on change - the CBCT analysis is set aside: the entry is stale, looked at again
    review.decide(case_dir, doc, CLINICIAN, "result_use", {"result_sha256": ct["sha256"]}, "not_used", "a test")
    doc = manifest.refresh(case_dir)
    assert [x["state"] for x in lens(doc)["problems"]["items"]] == ["stale"]
    review.decide(case_dir, doc, CLINICIAN, "lens_entry", o8, "revoked", "looked at again")
    doc = manifest.refresh(case_dir)
    assert lens(doc)["problems"]["items"] == []


def test_a_study_whose_result_is_not_in_the_case_says_so_never_as_missing_data(ct_case):
    """R5-18 (4): a declaration that changes what dental-ct ran from sets its run's results aside until it runs again
    (manifest.py): the CBCT study holds no result then - «результату модуля в кейсі немає», not «бракує даних» (that
    is for a modality the case does not hold) - in every question that reads it and in the inventory of teeth."""
    from phantom_cases import CLINICIAN
    from dentalcase import declare, manifest

    case_dir, doc = ct_case
    cbct = next(s["study_key"] for s in doc["studies"] if s["modality"] == "cbct")
    assert q(lens(doc), "O-8")["findings"]
    declare.declare(case_dir, CLINICIAN, age_at_study={cbct: (30, "years")})
    doc = manifest.refresh(case_dir)
    assert next(s for s in doc["studies"] if s["study_key"] == cbct)["result_ids"] == []
    v = lens(doc)
    for qid in ("O-8", "O-9", "O-13"):
        assert q(v, qid)["not_assessed"] == [{"reason": "no_result", "codes": ["result=cbct_analysis"],
                                              "study_key": cbct}], qid
    o16 = q(v, "O-16")
    assert {"reason": "no_result", "codes": ["result=cbct_analysis"], "study_key": cbct} in o16["not_assessed"]
    assert o16["inventory"]["teeth"] and o16["state"] == "partly_seen"
    assert not [r for r in o16["inventory"]["teeth"] if r["result_id"].startswith("dental-ct:")]


def test_only_a_clinician_writes_an_entry(ct_case):
    from dentalcase import review, roles

    case_dir, doc = ct_case
    with pytest.raises(roles.PermissionDenied):
        review.decide(case_dir, doc, roles.Actor("assistant", "as-1"), "lens_entry",
                      {"lens": "orthodontics", "question": "O-8"}, "entry", "a note")
