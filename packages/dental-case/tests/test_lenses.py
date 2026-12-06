"""The lenses (brief 6; phase 5, docs/phase5.md, sections 2-4; decisions Д-142…Д-145; PLT-LENS-01…03, PLT-INV-01):
a view of the stored case document that measures nothing, judges nothing with a number of its own and changes
nothing; each question a finding or «не оцінено» with its reason."""
from __future__ import annotations

import builtins
import fnmatch
import inspect
import copy
import json
import re
import shutil
from pathlib import Path

import pytest
import yaml

from dentalcase import case, findings as FD, lenses, synthetic

from conftest import MODULE_FIXTURES

ALL = synthetic.vocab.MODALITIES


def lens(doc: dict) -> dict:
    v = lenses.view(doc, "orthodontics")
    assert v["state"] == "shown", v
    return v


def q(view: dict, qid: str) -> dict:
    return next(x for x in view["questions"] if x["id"] == qid)


def counted(reason: dict, held: list[dict]) -> bool:
    """A reason counts what it holds back as the platform splits it (RC5B-01): the values alone as `held`, the findings
    without a value apart (`held_not_given`) - each key only where its count is not zero."""
    values = len([f for f in held if f["value"] is not None])
    return reason.get("held", 0) == values and reason.get("held_not_given", 0) == len(held) - values \
        and ("held" in reason) == bool(values) and ("held_not_given" in reason) == bool(len(held) - values)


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
    assert json.loads(capsys.readouterr().out) == [{"lens": i, "state": "lens_failed", "error": "ZeroDivisionError"}
                                                    for i in lenses.LENS_IDS]
    with pytest.raises(SystemExit):
        cli.main(["lens", str(case_dir), "--lens", "no_such_lens"])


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
    assert "findings" not in blocked and len(held) == 8 and counted(blocked, held)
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


def test_the_airways_level_against_the_lower_jaws_plane_waits_for_habitual_occlusion(tmp_path, full_case):
    """RC7C-02 (H15): dental-ct measures the level of the airway's narrowest section against the upper jaw's own plane,
    else the lower jaw's own: on its small field of view - the upper jaw out of it - the lower's, and a level of the
    airway against the lower jaw's plane rests on where the mandible was. O-13 holds it back, counted, from a CBCT not
    declared in habitual occlusion - the reason naming the plane -, the airway's other values standing; from one
    declared in habitual occlusion it stands. Against the upper jaw's own plane (its whole phantom) it stands whatever
    the mandible's state; against a plane its file does not name (its small field with the lower jaw's frame taken out:
    planted, a state it does not write) it waits as against the lower's."""
    level_q = "airway:min_area_level_vs_occlusal_plane_mm"

    def unnamed(a):
        a["frames"]["lower"] = None
    for doc, plane in ((ct_case_with(tmp_path / "small", lambda a: None), "plane=the_lower_jaws_own"),
                       (ct_case_with(tmp_path / "unnamed", unnamed), "plane=not_named"),
                       (copy.deepcopy(full_case), "plane=the_upper_jaws_own")):
        ct = _ct_result(doc)
        mine = [f for f in doc["findings"] if f["result_id"] == ct["result_id"] and f["quantity"].startswith("airway:")
                and f["value"] is not None]
        level = [f["finding_id"] for f in mine if f["quantity"] == level_q]
        others = [f["finding_id"] for f in mine if f["quantity"] != level_q]
        assert len(level) == 1 and others
        assert plane in next(f for f in mine if f["quantity"] == level_q)["source_status"]
        study = next(s for s in doc["studies"] if s["study_key"] == ct["study_key"])
        for state in ("unknown", "habitual_occlusion"):
            study["mandible_state"] = state
            x = q(lens(doc), "O-13")
            gated = [r for r in x["not_assessed"] if r["reason"] == "mandible_state_not_habitual"]
            assert set(others) <= set(x["findings"]), (plane, state)
            if state == "unknown" and plane != "plane=the_upper_jaws_own":
                assert not set(level) & _anywhere(x) and len(gated) == 1, state
                assert gated[0]["codes"] == ["mandible_state=unknown", plane] and gated[0]["held"] == 1
            else:
                assert set(level) <= set(x["findings"]) and not gated, (plane, state)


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


def test_one_lens_failing_is_said_as_its_own_failure_without_its_text(full_case, monkeypatch):
    doc = copy.deepcopy(full_case)
    doc["findings"][0].pop("quantity")
    v = lenses.view(doc, "orthodontics")
    assert v == {"lens": "orthodontics", "state": "lens_failed", "error": "KeyError"}
    assert [x["state"] for x in lenses.views(full_case)] == ["shown"] * len(lenses.LENS_IDS)
    # one lens failing leaves the others shown (brief 6: each a separate plugin): the aligner lens's specification
    # broken, the orthodontic lens is shown as before
    original = lenses.spec
    broken = copy.deepcopy(original("aligners"))
    broken["questions"][0]["sources"][0]["patterns"] = None
    monkeypatch.setattr(lenses, "spec", lambda i: broken if i == "aligners" else original(i))
    got = {x["lens"]: x for x in lenses.views(full_case)}
    assert got["aligners"] == {"lens": "aligners", "state": "lens_failed", "error": "TypeError"}
    assert got["orthodontics"] == lenses.view(full_case, "orthodontics") and got["orthodontics"]["state"] == "shown"


def test_the_case_document_takes_an_entry_on_every_lens_and_on_no_other():
    """The review of lens 2 (its server test): a clinician's entry on the aligner lens was taken by the review layer
    and refused by the case document's schema, which named the first lens alone - the case could not be made again.
    The schema's lenses are the platform's."""
    s = json.loads((Path(case.__file__).parent / "schemas" / "case.schema.json").read_text(encoding="utf-8"))
    subjects = s["$defs"]["decision"]["properties"]["subject"]["oneOf"]
    lens = next(x for x in subjects if "lens" in x.get("properties", {}))
    assert lens["properties"]["lens"]["enum"] == list(lenses.LENS_IDS)


def test_every_word_a_lens_shows_is_in_the_glossary():
    from dentalcase import page

    words = ["lens_seen", "lens_not_assessed", "lens_problems", "lens_rules_none_approved", "lens_verdicts",
             "lens_failed"] + [f"lens_{i}" for i in lenses.LENS_IDS] + [f"lens_reason_{r}" for r in lenses.REASONS] + \
        [f"lens_state_{s}" for s in ("seen", "partly_seen", "not_assessed")] + \
        [x["term"] for i in lenses.LENS_IDS for x in lenses.spec(i)["questions"]] + \
        [f"lens_nv_{src['not_in_v1']}" for i in lenses.LENS_IDS for x in lenses.spec(i)["questions"]
         for src in x.get("sources", []) if src.get("not_in_v1")]
    assert [w for w in words if w.startswith("lens_nv_")]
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


# ---------------------------------------------------------------------------------- lens 2: aligners (Д-177, Д-178)
def aligners(doc: dict) -> dict:
    v = lenses.view(doc, "aligners")
    assert v["state"] == "shown", v
    return v


def test_the_aligner_lens_gives_the_diagnostic_inputs_as_the_modules_give_them_or_says_why_not(full_case):
    """Д-177 (docs/lenses/aligners.md): A-1 the scan's crowns and their surfaces per tooth, A-2 dental-ct's interdental
    table per pair of neighbouring teeth and the scan's contacts, A-3 and A-4 the planner file in a scan's frame - in
    the synthetic case no fusion places a scan, so said `link_not_ready` and counted -, A-5 the types of movement: never
    (the target state is not in the case). No draft problem; its layers the teeth and the bone; the planner's
    coefficients nowhere (no finding holds them)."""
    v = aligners(full_case)
    assert [q["id"] for q in v["questions"]] == ["A-1", "A-2", "A-3", "A-4", "A-5"] and v["layers"] == ["teeth", "bone"]
    by_id = {f["finding_id"]: f for f in full_case["findings"]}
    a1 = q(v, "A-1")
    assert {by_id[i]["quantity"] for i in a1["findings"]} >= {"tooth:crown_mesh", "tooth:gingival_margin",
                                                              "tooth:restoration", "tooth:eruption"}
    cannot = {c for r in a1["not_assessed"] if r["reason"] == "module_cannot" for c in r["codes"]}
    assert {"surfaces=not_implemented_in_this_version", "long_axis_crown=requires_landmarks"} <= cannot
    a2 = q(v, "A-2")
    pairs = [by_id[i] for i in a2["findings"] + a2["verdicts"] if by_id[i]["entity"]["kind"] == "tooth_pair"]
    assert pairs and {f["quantity"] for f in pairs} >= {"interdental:contact_to_crest_mm", "interdental:verdict:papilla_risk"}
    assert "contacts=empty_list" in {c for r in a2["not_assessed"] for c in r["codes"]}     # ЗК-24: no absence said
    ct = next(r for r in full_case["module_results"] if r["accepted"] and r["kind"] == "cbct_planner_scan_frame")
    spec = {x["id"]: x for x in lenses.spec("aligners")["questions"]}
    for qid in ("A-3", "A-4"):
        x = q(v, qid)
        mine = [f for f in full_case["findings"] if f["result_id"] == ct["result_id"]
                and any(fnmatch.fnmatchcase(f["quantity"], p) for p in spec[qid]["sources"][0]["patterns"])]
        assert x["state"] == "not_assessed" and not x["findings"] and x["links"] == [] and x["placements"] == []
        # the values wait (no registration places the file: counted, values alone); every finding without a value -
        # a tooth the file names only as not assessed, a point or an envelope level it does not give - is said with
        # dental-ct's own reasons, never counted as held (R5A-09, RC5A-02)
        assert [(r["reason"], r["study_key"]) for r in x["not_assessed"]] == [
            ("link_not_ready", ct["study_key"]), ("module_cannot", ct["study_key"])][(0 if qid == "A-3" else 1):]
        if qid == "A-3":
            assert x["not_assessed"][0]["held"] == len([f for f in mine if f["value"] is not None])
            assert "findings" not in x["not_assessed"][0]
        assert sorted(x["not_assessed"][-1]["findings"]) == sorted(f["finding_id"] for f in mine if f["value"] is None)
    # A-4: dental-ct gives no envelope level yet - its own reason said before any pair is confirmed (the brief: «межі
    # переміщень порожні, доки я не затверджу запас»)
    assert "envelope_mm=param_pending:envelope_margin_mm" in q(v, "A-4")["not_assessed"][0]["codes"]
    assert q(v, "A-5")["not_assessed"] == [{"reason": "not_in_v1", "codes": ["target_state_not_in_case"]}]
    assert v["problems"] == {"rules": "none_approved", "approved_shown": 0, "items": []}
    # the planner's coefficients and limits per aligner are no findings: no row of the contract could make one (Д-3)
    words = ("predictab", "coefficient", "per_aligner", "velocity", "speed", "realiz")
    assert not [p for k in FD.families().values() for p in k["patterns"] if any(w in p for w in words)]


def test_a_contact_dental_seg_gives_answers_a2_by_the_pairs_two_numbers(full_case):
    """Д-178: dental-seg's code and example write no contact yet (ЗК-24); a contact it gives is the gap to the tooth's
    neighbour as it measures it, a finding of the pair in its numbering - shown in A-2 beside dental-ct's table, and
    held back with the scan's declarations like any tooth by number."""
    doc = copy.deepcopy(full_case)
    base = next(f for f in doc["findings"] if f["quantity"] == "tooth:contacts" and f["entity"]["fdi"] == 41)
    planted = {**copy.deepcopy(base), "finding_id": "f-planted-contact", "quantity": "contact:gap_mm", "value": 0.4,
               "unit": "mm", "entity": {"kind": "tooth_pair", "fdi": 41, "fdi2": 31, "namespace": "dental-seg"},
               "source_status": ["status=measured", "definition=MP-TBD"]}
    doc["findings"].append(planted)
    a2 = q(aligners(doc), "A-2")
    assert "f-planted-contact" in a2["findings"]
    doc["clinical_input"]["dentition_stage"] = {k: None for k in doc["clinical_input"]["dentition_stage"]}
    a2 = q(aligners(doc), "A-2")
    assert "f-planted-contact" not in a2["findings"]


def test_a_pair_of_teeth_waits_for_the_declarations_even_in_a_source_that_does_not_ask_for_them(tmp_path, monkeypatch):
    """R5A-05: the framework's own gate - a tooth, or a pair of teeth, by its numbers only with its study's declarations
    (П-6, П-11) - holds whatever a specification says: a source without `needs_declarations` holds back its pairs of
    teeth, counted, and shows what names no tooth."""
    undeclared = synthetic.make_case(tmp_path, ("cbct",), clinical="stage_only")
    real = lenses.spec
    changed = copy.deepcopy(real("aligners"))
    for src in next(x for x in changed["questions"] if x["id"] == "A-2")["sources"]:
        src.pop("needs_declarations", None)
    monkeypatch.setattr(lenses, "spec", lambda i: changed if i == "aligners" else real(i))
    a2 = q(aligners(undeclared), "A-2")
    ct = next(r for r in undeclared["module_results"] if r["accepted"] and r["kind"] == "cbct_analysis")
    pairs = [f for f in undeclared["findings"] if f["result_id"] == ct["result_id"] and f["entity"]["kind"] == "tooth_pair"
             and f["quantity"].startswith("interdental:")]                  # A-2's own table
    by_id = {f["finding_id"]: f for f in undeclared["findings"]}
    assert pairs and not [i for i in a2["findings"] + a2["verdicts"] if by_id[i]["entity"]["kind"] == "tooth_pair"]
    held = next(r for r in a2["not_assessed"] if r["reason"] == "awaiting_clinician" and r.get("study_key") == "cbct")
    assert counted(held, pairs) and "findings" not in held


def test_a_pair_of_teeth_waits_for_the_declarations_and_never_shows_a_number_dental_ct_withholds(full_case, tmp_path):
    """П-6, П-11, dental-ct's rule 3.6 (Д-178): a pair of teeth is shown by its numbers only with its study's
    declarations - held back and counted without them - and never when either number is one dental-ct withholds."""
    doc = copy.deepcopy(full_case)
    ct = next(r for r in doc["module_results"] if r["accepted"] and r["kind"] == "cbct_analysis")
    ct["observations"]["numbering_withheld"] = [16]
    a2 = q(aligners(doc), "A-2")
    by_id = {f["finding_id"]: f for f in doc["findings"]}
    shown = [by_id[i]["entity"] for i in a2["findings"] + a2["verdicts"] if by_id[i]["entity"]["kind"] == "tooth_pair"]
    assert shown and not [e for e in shown if 16 in (e["fdi"], e["fdi2"])]
    gone = [f for f in doc["findings"] if f["result_id"] == ct["result_id"] and f["entity"]["kind"] == "tooth_pair"
            and 16 in (f["entity"]["fdi"], f["entity"]["fdi2"]) and f["quantity"].startswith("interdental:")]
    held = next(r for r in a2["not_assessed"] if r["reason"] == "module_blocked")
    assert held["codes"] == ["numbering_withheld=16"] and len(gone) == 6 and counted(held, gone) and "findings" not in held
    undeclared = synthetic.make_case(tmp_path, ("cbct",), clinical="stage_only")
    a2 = q(aligners(undeclared), "A-2")
    assert not a2["findings"] and [r["reason"] for r in a2["not_assessed"] if r.get("study_key") == "cbct"] == [
        "awaiting_clinician"]


@pytest.fixture
def fused_case(fused):
    return copy.deepcopy(fused[1])


def confirm(doc: dict, g: dict) -> str:
    """What the clinician's confirmation of a registration's pair leaves, in memory (phase 3, review.decided - shown end
    to end by `test_the_clinicians_confirmation_of_a_pair_places_its_jaw_and_the_lens_shows_its_values`): its outcomes
    that waited for that word confirmed, its scan jaw's link placed through its CBCT, approximate (no bound is set).
    Returns the link's id."""
    if g["identity"] == "not_assessed":
        g["identity"] = "confirmed_by_clinician"
    if g["side"] == "laterality_not_cross_checked":
        g["side"] = "confirmed_by_clinician"
    link_id = f"scan:{g['scan_study']}:{g['jaw']}"
    link = next(x for x in doc["links"] if x.get("link_id") == link_id)
    assert link["placed_as_in"]["study_key"] == g["cbct_study"]
    link.update(level="approximate", reasons=[])
    return link_id


def test_a_value_in_a_scans_frame_is_shown_only_where_that_scans_jaw_is_placed(fused_case):
    """Д-178 (lens 2, A-3, A-4): dental-ct's planner file in a scan's frame rests on its own registration - on the
    fused phantom every pair waits for the clinician or is stopped, so every value waits (`link_not_ready`, the
    registration's and the link's reasons, the values counted); a jaw the clinician confirms gives its values, the link
    they rest on named with them, each tooth with its marks and its move (brief 4.4); the other jaws' stay held. A
    tooth the file names only as not assessed is said with dental-ct's reasons - a visit of the lower jaw alone: its
    upper teeth have no scan (R5A-09)."""
    doc = fused_case
    v = aligners(doc)
    planners = [r for r in doc["module_results"] if r["accepted"] and r["kind"] == "cbct_planner_scan_frame"]
    a3 = q(v, "A-3")
    assert planners and not a3["findings"] and a3["links"] == []
    why = [r for r in a3["not_assessed"] if r["reason"] == "link_not_ready"]
    assert why and all(r["held"] > 0 and "findings" not in r for r in why)
    # each code names the registration and its stop, or the scan jaw's link and its reason
    stops = ("awaiting_clinician", "pair_inconsistent", "laterality_conflict", "contradiction_unresolved")
    outcomes = ("not_assessed", "pair_inconsistent", "laterality_conflict", "laterality_not_cross_checked",
                "contradiction_unresolved")
    codes = {c for r in why for c in r["codes"]}
    assert codes and all(c.split("=", 1)[1] in stops if c.startswith("scan:") else
                         c.startswith("registration=") and c.rsplit(":", 1)[1] in outcomes for c in codes)
    lower_only = [g for g in doc["registrations"] if g["scan_study"] == "scan-lower-only"]
    assert [g["jaw"] for g in lower_only] == ["lower"] and not [c for c in codes if c.startswith("jaw=")]
    upper_named = {by: f["finding_id"] for by, f in ((f["entity"]["fdi"], f) for f in doc["findings"]
                                                     if f["result_id"] == lower_only[0]["pairing"]["scan_frame_result"]
                                                     and f["quantity"] == "tooth" and f["entity"]["fdi"] // 10 in (1, 2))}
    cannot = {i for r in a3["not_assessed"] if r["reason"] == "module_cannot" for i in r["findings"]}
    assert upper_named and set(upper_named.values()) <= cannot
    # the lower jaw of one visit confirmed by the clinician (its link approximate, no reason)
    g = next(g for g in doc["registrations"] if g["jaw"] == "lower"
             and g["pairing"]["scan_frame_result"] in {r["result_id"] for r in planners})
    link_id = confirm(doc, g)
    v = aligners(doc)
    by_id = {f["finding_id"]: f for f in doc["findings"]}
    a3 = q(v, "A-3")
    shown = [by_id[i] for i in a3["findings"]]
    assert shown and {f["result_id"] for f in shown} == {g["pairing"]["scan_frame_result"]}
    assert all(f["entity"]["fdi"] // 10 in (3, 4) for f in shown) and a3["links"] == [link_id]
    # each tooth shown with the registration that places it, its level, its marks and its move between the studies
    placed = {t["fdi"]: t for t in g["teeth"] if t["state"] == "placed"}
    assert {x["fdi"] for x in a3["placements"]} == {f["entity"]["fdi"] for f in shown}
    assert all(x["registration_id"] == g["registration_id"] and x["link_id"] == link_id and
               (x["level"], x["marks"], x["moved_mm"]) == (placed[x["fdi"]]["level"], placed[x["fdi"]]["marks"],
                                                           placed[x["fdi"]]["moved_mm"]) for x in a3["placements"])
    assert any("moved" in x["marks"] and x["moved_mm"] is not None for x in a3["placements"])
    assert {by_id[i]["quantity"] for i in a3["findings"]} >= {"tooth:root_length_mm", "tooth:n_roots", "tooth:root",
                                                              "tooth:apex"}
    # the real dental-ct writes no centre of resistance where it found no crest, and no reason for it (request ЗК-25):
    # said as a value it did not give - never as given
    assert "center_of_resistance=null" in {c for r in a3["not_assessed"] if r["reason"] == "module_cannot"
                                           for c in r["codes"]}
    assert [r for r in a3["not_assessed"] if r["reason"] == "link_not_ready"]        # the other jaws and visits wait
    # A-4: no envelope - dental-ct's own reason for every file (here its crest not found; its margin pending
    # otherwise) and the teeth the files name only as not assessed, with their own reasons; no level holds a value, so
    # none is held back (RC5A-02)
    a4 = q(v, "A-4")
    cannot = {c for r in a4["not_assessed"] if r["reason"] == "module_cannot" for c in r["codes"]}
    assert not a4["findings"] and any(c.startswith("envelope_mm=") for c in cannot)
    assert all(c.startswith("envelope_mm=") or re.fullmatch(r"[1-8][1-8]=[a-z_:]+", c) for c in cannot)
    assert not [r for r in a4["not_assessed"] if r["reason"] in ("link_not_ready", "tooth_not_registered")]


def test_a_planner_files_teeth_carry_the_numbers_its_studys_analysis_withholds(germ):
    """dental-ct's rule 3.6 (Д-178): a planner file's numbering is its study's analysis's, and its fusion's - on the
    germ phantom the analysis withholds the numbers of the lower right segment and the fusion does not number that
    quadrant, so the planner file's teeth there are held back with them, even where the scan's jaw is placed."""
    doc = copy.deepcopy(germ[1])
    for g in doc["registrations"]:
        if g["pairing"]["scan_frame_result"]:
            confirm(doc, g)
    withheld = set(next(r for r in doc["module_results"] if r["accepted"] and r["kind"] == "cbct_analysis")[
        "observations"]["numbering_withheld"])
    a3 = q(aligners(doc), "A-3")
    by_id = {f["finding_id"]: f for f in doc["findings"]}
    assert a3["findings"] and not {by_id[i]["entity"]["fdi"] for i in a3["findings"]} & withheld
    assert not {by_id[i]["entity"]["fdi"] // 10 for i in a3["findings"]} & {4, 8}
    held = next(r for r in a3["not_assessed"] if r["reason"] == "module_blocked")
    assert held["codes"] == [f"numbering_withheld={t}" for t in sorted(withheld)] + [
        "numbering_not_assessed=lower_right"]
    # what it holds there names no value: the teeth the file names only as not assessed - counted as such, never as
    # values (RC5B-01)
    planner = next(r for r in doc["module_results"] if r["accepted"] and r["kind"] == "cbct_planner_scan_frame")
    gone = [f for f in doc["findings"] if f["result_id"] == planner["result_id"] and f["entity"].get("fdi", 0) // 10 == 4
            and f["quantity"] in ("tooth:root", "tooth:apex", "tooth:axis", "tooth:center_of_resistance", "tooth:cej",
                                  "tooth:root_length_mm", "tooth:n_roots", "tooth")]
    assert gone and counted(held, gone) and "held" not in held and held["held_not_given"] == len(gone)


def test_a_planner_files_teeth_in_a_quadrant_its_fusion_does_not_number_are_held_back(fused_case):
    """dental-ct's rule 3.6 (Д-178): a quadrant the fusion does not number (`numbering_not_assessed`, its
    registrations' `withheld_segments`) holds back the planner file's teeth there - counted, never shown - even where
    the study's analysis withholds no number and the scan's jaw is placed."""
    doc = fused_case
    planners = {r["result_id"] for r in doc["module_results"] if r["accepted"] and r["kind"] == "cbct_planner_scan_frame"}
    g = next(g for g in doc["registrations"] if g["jaw"] == "lower" and g["pairing"]["scan_frame_result"] in planners)
    confirm(doc, g)
    assert not any((r["observations"] or {}).get("numbering_withheld") for r in doc["module_results"]
                   if r["accepted"] and r["kind"] == "cbct_analysis")
    by_id = {f["finding_id"]: f for f in doc["findings"]}
    before = q(aligners(doc), "A-3")
    assert {by_id[i]["entity"]["fdi"] // 10 for i in before["findings"]} == {3, 4}
    g["module_values"]["withheld_segments"] = ["lower_right"]
    a3 = q(aligners(doc), "A-3")
    assert {by_id[i]["entity"]["fdi"] // 10 for i in a3["findings"]} == {3}
    held = next(r for r in a3["not_assessed"] if r["reason"] == "module_blocked")
    assert held["codes"] == ["numbering_not_assessed=lower_right"] and "findings" not in held
    assert counted(held, [f for f in doc["findings"] if f["result_id"] == g["pairing"]["scan_frame_result"]
                          and f["entity"].get("fdi", 0) // 10 == 4 and f["quantity"] in (
                              "tooth:root", "tooth:apex", "tooth:axis", "tooth:center_of_resistance",
                              "tooth:cej", "tooth:root_length_mm", "tooth:n_roots", "tooth")])
    assert held["held"] > 0                     # the teeth placed there hold values


def test_a_planner_file_rests_on_its_own_registration_never_on_a_scan_another_cbct_places(fused_case):
    """R5A-01 (Д-178): a value of a planner file in a scan's frame is shown only where its own registration stands -
    the scan's jaw placed through that registration's own CBCT (a second CBCT's file never rests on a scan the patient
    frame's CBCT places), the registration not stopped: its pair inconsistent, its side in conflict, a contradiction
    withholding it - each held, counted, with the registration's code."""
    doc = fused_case
    planners = {r["result_id"] for r in doc["module_results"] if r["accepted"] and r["kind"] == "cbct_planner_scan_frame"}
    g = next(g for g in doc["registrations"] if g["scan_study"] == "scan-right" and g["jaw"] == "lower")
    assert g["pairing"]["scan_frame_result"] in planners
    link_id = confirm(doc, g)
    mine = lambda x: [i for i in x["findings"] if i in {f["finding_id"] for f in doc["findings"]  # noqa: E731
                                                       if f["result_id"] == g["pairing"]["scan_frame_result"]}]
    assert mine(q(aligners(doc), "A-3"))
    rid = g["registration_id"]
    link = next(x for x in doc["links"] if x.get("link_id") == link_id)
    for change, code in (
            (lambda: link.update(placed_as_in={**link["placed_as_in"], "study_key": "cbct-b"}),
             f"{link_id}:placed_through_another_cbct"),
            (lambda: g.update(identity="pair_inconsistent"), f"registration={rid}:pair_inconsistent"),
            (lambda: g.update(side="laterality_conflict"), f"registration={rid}:laterality_conflict"),
            (lambda: doc["contradictions"].append({"contradiction_id": "c-planted", "resolved": False, "withholds": "link",
                                                   "sources": [g["result_id"]], "codes": []}),
             f"registration={rid}:contradiction_unresolved"),
            # the registration stands but the scan's jaw is not placed (another pair of it stopped): the link's reason
            (lambda: link.update(level="semantic", reasons=["contradiction_unresolved"]),
             f"{link_id}=contradiction_unresolved"),
            (lambda: link.update(link_id="scan:elsewhere:lower"), f"registration={rid}:no_link"),
            (lambda: g.update(scan_study=None), f"registration={rid}:no_scan_study"),
            # its numbers withheld by phase 2 (its analysis not paired with it: Д-32) - no tooth placed by number
            (lambda: g["pairing"].update(cbct_result=None), f"registration={rid}:numbers_withheld:cbct_result=null")):
        before = copy.deepcopy((link, g, doc["contradictions"]))
        change()
        ctx_links = {x["link_id"] for x in doc["links"] if "link_id" in x}
        assert (link_id in ctx_links) == (code != f"registration={rid}:no_link"), code
        a3 = q(aligners(doc), "A-3")
        assert not mine(a3), code
        held = [r for r in a3["not_assessed"] if r["reason"] == "link_not_ready" and code in r["codes"]]
        assert held and held[0]["held"] > 0 and "findings" not in held[0], code
        link.clear(), link.update(before[0])
        g.clear(), g.update(before[1])
        doc["contradictions"][:] = before[2]
    assert mine(q(aligners(doc), "A-3"))


def test_a_tooth_its_registration_does_not_place_is_held_and_a_moved_one_is_shown_with_its_move(fov):
    """R5A-02 (brief 5.3, 4.4): on the field-of-view phantom the moved visit's tooth 33 sits on no CBCT tooth
    (`crown_on_no_tooth`): with that jaw confirmed, its values in the scan's frame are held back - counted, never shown,
    with the registration's reason (`tooth_not_registered`) - while the jaw's placed teeth are shown, each with its marks
    and its move between the studies."""
    doc = copy.deepcopy(fov[1])
    g = next(g for g in doc["registrations"] if g["scan_study"] == "scan-moved" and g["jaw"] == "lower")
    t33 = next(t for t in g["teeth"] if t["fdi"] == 33)
    assert (t33["state"], t33["reasons"]) == ("not_registered", ["crown_on_no_tooth"])
    of33 = [f for f in doc["findings"] if f["result_id"] == g["pairing"]["scan_frame_result"]
            and f["entity"].get("fdi") == 33 and f["quantity"] in (
                "tooth:root", "tooth:apex", "tooth:axis", "tooth:center_of_resistance", "tooth:cej",
                "tooth:root_length_mm", "tooth:n_roots")]
    assert [f for f in of33 if f["value"] is not None]
    confirm(doc, g)
    a3 = q(aligners(doc), "A-3")
    by_id = {f["finding_id"]: f for f in doc["findings"]}
    assert a3["findings"] and 33 not in {by_id[i]["entity"]["fdi"] for i in a3["findings"]}
    lost = next(r for r in a3["not_assessed"] if r["reason"] == "tooth_not_registered")
    assert lost["codes"] == [f"registration={g['registration_id']}:crown_on_no_tooth"]
    assert lost["held"] == len([f for f in of33 if f["value"] is not None])
    assert "findings" not in lost and 33 not in {x["fdi"] for x in a3["placements"]}
    moved = [x for x in a3["placements"] if "moved" in x["marks"]]
    assert moved and all(x["moved_mm"] is not None and x["level"] == "approximate" for x in moved)
    # a tooth of the file its registration does not hold at all: held too, said so
    shown = {by_id[i]["entity"]["fdi"] for i in a3["findings"]}
    gone = sorted(shown)[0]
    g["teeth"] = [t for t in g["teeth"] if t["fdi"] != gone]
    a3 = q(aligners(doc), "A-3")
    assert gone not in {by_id[i]["entity"]["fdi"] for i in a3["findings"]}
    lost = next(r for r in a3["not_assessed"] if r["reason"] == "tooth_not_registered")
    assert f"registration={g['registration_id']}:tooth_not_in_registration" in lost["codes"]


def test_a_tooth_the_planner_file_names_by_a_withheld_number_is_never_shown_without_its_analysis(germ, tmp_path):
    """RC5A-01 (Д-186): on the germ phantom the clinician sets aside the CBCT's analysis and its fusion; the planner file
    in the scan's frame stays, naming the teeth whose numbers the analysis withholds (41-47: they may be primary teeth)
    only as not assessed - those teeth are held back by their numbers, counted, never listed under what the module did
    not give; 38, which the fusion names for its own reason (no crown), is said."""
    from phantom_cases import CLINICIAN
    from dentalcase import manifest, review

    case_dir = tmp_path / "case"
    shutil.copytree(germ[0], case_dir, symlinks=True)
    doc = manifest.refresh(case_dir)
    for kind in ("cbct_analysis", "cbct_fusion"):
        r = next(r for r in doc["module_results"] if r["accepted"] and r["kind"] == kind)
        review.decide(case_dir, doc, CLINICIAN, "result_use", {"result_sha256": r["sha256"]}, "not_used", "set aside")
        doc = manifest.refresh(case_dir)
    planner = next(r for r in doc["module_results"] if r["accepted"] and r["kind"] == "cbct_planner_scan_frame")
    named = {f["entity"]["fdi"]: f for f in doc["findings"] if f["result_id"] == planner["result_id"]
             and f["quantity"] == "tooth" and f["value"] is None}
    withheld = {n for n, f in named.items() if f["source_status"]}
    assert withheld == {41, 42, 43, 44, 45, 47} and 38 in named and not named[38]["source_status"]
    by_id = {f["finding_id"]: f for f in doc["findings"]}
    for qid in ("A-3", "A-4"):
        x = q(aligners(doc), qid)
        listed = {by_id[i]["entity"]["fdi"] for r in x["not_assessed"] for i in r.get("findings", [])}
        assert not listed & withheld and 38 in listed, qid
        held = next(r for r in x["not_assessed"] if r["reason"] == "module_blocked")
        assert {f"numbering_withheld={n}" for n in withheld} <= set(held["codes"]) and "findings" not in held


def test_the_lens_gives_each_file_in_a_scans_frame_with_the_scan_links_of_its_jaws(fused_case):
    """RC5A-05, RC5B-02: the page shows a result's values in a scan's frame on the scan links its jaws rest on, never on
    its CBCT study's own link - the lens gives them per jaw: each registration that holds the file, its scan link with
    its level and reasons, and what stops that registration as the gate weighs it: a registration that does not stand
    gives no level of its own (`semantic`, its stops), whatever the scan's jaw has through another; a jaw no
    registration holds (a visit of the lower jaw alone) has no link."""
    doc = fused_case
    v = aligners(doc)
    planners = {r["result_id"] for r in doc["module_results"] if r["accepted"] and r["kind"] == "cbct_planner_scan_frame"}
    assert set(v["scan_frames"]) == planners
    links = {x["link_id"]: x for x in doc["links"] if "link_id" in x}
    for rid, rows in v["scan_frames"].items():
        for row in rows:
            assert set(row["stops"]) <= set(lenses.FRAME_STOPS) and row["stops"], row      # none stands unconfirmed
            g = next((g for g in doc["registrations"] if g["registration_id"] == row["registration_id"]), None)
            if g is None:
                assert (row["link_id"], row["level"], row["reasons"], row["stops"]) == (None, "semantic", [],
                                                                                        ["no_registration"])
                continue
            assert g["pairing"]["scan_frame_result"] == rid and g["jaw"] == row["jaw"] and row["level"] == "semantic"
            link = links[f"scan:{g['scan_study']}:{g['jaw']}"]
            assert (row["link_id"], row["reasons"]) == (link["link_id"], link["reasons"])
    lower_only = next(g for g in doc["registrations"] if g["scan_study"] == "scan-lower-only")
    rows = v["scan_frames"][lower_only["pairing"]["scan_frame_result"]]
    assert [(r["jaw"], r["link_id"], r["stops"]) for r in rows] == [
        ("lower", "scan:scan-lower-only:lower", ["awaiting_clinician"]), ("upper", None, ["no_registration"])]
    # confirmed: the link's own level, no stop; then each stop the gate weighs, said on the row as on the gate
    g = next(g for g in doc["registrations"] if g["scan_study"] == "scan-right" and g["jaw"] == "lower")
    link_id = confirm(doc, g)
    link = next(x for x in doc["links"] if x.get("link_id") == link_id)

    def row() -> dict:
        return next(r for r in aligners(doc)["scan_frames"][g["pairing"]["scan_frame_result"]]
                    if r["registration_id"] == g["registration_id"])
    assert (row()["link_id"], row()["level"], row()["stops"]) == (link_id, "approximate", [])
    for change, stop in ((lambda: link.update(placed_as_in={**link["placed_as_in"], "study_key": "cbct-b"}),
                          "placed_through_another_cbct"),
                         (lambda: g["pairing"].update(cbct_result=None), "numbers_withheld"),
                         (lambda: g.update(scan_study=None), "no_scan_study")):
        before = copy.deepcopy((link, g))
        change()
        assert row()["level"] == "semantic" and stop in row()["stops"], stop
        link.clear(), link.update(before[0])
        g.clear(), g.update(before[1])
    assert all(not x["link_id"].startswith("study:") for rows in v["scan_frames"].values() for x in rows if x["link_id"])


def test_a_number_the_planner_file_marks_as_contradicting_its_place_is_never_shown(fused_case):
    """P1-12 (R5A-06): a tooth whose number the planner file itself limits (`limited.numbering`: its number contradicts
    its place) is held back by that number - counted, never shown - even where its study's analysis withholds none."""
    doc = fused_case
    g = next(g for g in doc["registrations"] if g["scan_study"] == "scan-right" and g["jaw"] == "lower")
    confirm(doc, g)
    by_id = {f["finding_id"]: f for f in doc["findings"]}
    n = sorted({by_id[i]["entity"]["fdi"] for i in q(aligners(doc), "A-3")["findings"]})[0]
    for f in doc["findings"]:
        if f["result_id"] == g["pairing"]["scan_frame_result"] and f["entity"].get("fdi") == n:
            f["source_status"] = f["source_status"] + ["limited.numbering=fdi_position_mismatch"]
    a3 = q(aligners(doc), "A-3")
    assert a3["findings"] and n not in {by_id[i]["entity"]["fdi"] for i in a3["findings"]}
    held = next(r for r in a3["not_assessed"] if r["reason"] == "module_blocked")
    assert f"numbering_withheld={n}" in held["codes"] and held["held"] > 0 and "findings" not in held


def test_a_crown_mesh_the_platform_did_not_ask_for_is_said_as_the_platforms(fused_case):
    """RC5B-03 (Д-194): the platform's step runs dental-seg's prediction without its crown export, so dental-seg writes
    each crown mesh null with `not_requested` - the platform's choice, said under its own reason, never as a value the
    module could not give."""
    a1 = q(aligners(fused_case), "A-1")
    unasked = [r for r in a1["not_assessed"] if r["reason"] == "not_requested"]
    by_id = {f["finding_id"]: f for f in fused_case["findings"]}
    assert unasked and all(by_id[i]["quantity"] == "tooth:crown_mesh" for r in unasked for i in r["findings"])
    assert all(c == "crown_mesh=not_requested" for r in unasked for c in r["codes"])
    assert not [c for r in a1["not_assessed"] if r["reason"] == "module_cannot" for c in r["codes"]
                if c.endswith("=not_requested")]


def test_a1_says_an_object_on_no_numbered_tooth_and_a_tooth_without_a_number(full_case):
    """R5A-04 (Д-182): A-1 holds the objects dental-seg relates to no numbered tooth and the teeth it gives no number
    (each at its arch, by its type or its nearest number) - here planted beside the example's findings, as its code
    writes them (`relation=empty_list`)."""
    doc = copy.deepcopy(full_case)
    base = next(f for f in doc["findings"] if f["quantity"] == "edentulous:state" and f["entity"]["kind"] == "arch")
    doc["findings"] += [
        {**copy.deepcopy(base), "finding_id": "f-planted-object", "quantity": "object", "value": "removable_prosthesis",
         "source_status": ["object_id=1", "subtype=null", "relation=empty_list"]},
        {**copy.deepcopy(base), "finding_id": "f-planted-unnumbered", "quantity": "tooth:unnumbered", "value": True,
         "source_status": ["nearest_fdi=41", "supernumerary=true", "code=null"]}]
    a1 = q(aligners(doc), "A-1")
    assert {"f-planted-object", "f-planted-unnumbered"} <= set(a1["findings"])


def test_the_clinicians_confirmation_of_a_pair_places_its_jaw_and_the_lens_shows_its_values(fused, tmp_path):
    """Д-178, end to end (phase 3's review layer, phase 2's links): on the fused phantom the right visit's lower jaw
    waits for the clinician's word on its identity; once the clinician confirms it, the platform places that jaw
    (its link approximate - no bound is set, so never geometric) and the aligner lens shows the planner's values of
    that visit's lower teeth, naming the link; the upper jaw still waits."""
    from phantom_cases import CLINICIAN, CT, STUDY, copy_of
    from dentalcase import manifest, review

    case_dir = copy_of(fused, tmp_path)
    doc = manifest.refresh(case_dir)
    lower = {"scan_study": STUDY["right"], "jaw": "lower", "cbct_study": CT}
    link_id = f"scan:{STUDY['right']}:lower"
    assert not [i for i in q(aligners(doc), "A-3")["findings"]]
    review.decide(case_dir, doc, CLINICIAN, "pair_identity", lower, "same_patient")
    doc = manifest.refresh(case_dir)
    link = next(x for x in doc["links"] if x.get("link_id") == link_id)
    assert link["level"] == "approximate" and link["reasons"] == []
    a3 = q(aligners(doc), "A-3")
    by_id = {f["finding_id"]: f for f in doc["findings"]}
    planner = {g["pairing"]["scan_frame_result"] for g in doc["registrations"]
               if g["scan_study"] == STUDY["right"] and g["jaw"] == "lower"}
    shown = [by_id[i] for i in a3["findings"]]
    assert shown and {f["result_id"] for f in shown} <= planner and a3["links"] == [link_id]
    assert all(f["entity"]["fdi"] // 10 in (3, 4) for f in shown)
    assert any(c.startswith(f"scan:{STUDY['right']}:upper=") for r in a3["not_assessed"]
               if r["reason"] == "link_not_ready" for c in r["codes"])



# --------------------------------------------------------------------------------------- lens 3: brackets (Д-196)
def brackets(doc: dict) -> dict:
    v = lenses.view(doc, "brackets")
    assert v["state"] == "shown", v
    return v


def test_the_bracket_lens_gives_the_inputs_of_a_fixed_appliance_as_the_modules_give_them_or_says_why_not(full_case):
    """Д-196 (docs/lenses/brackets.md): B-1 the crowns' reference points and axes - dental-seg's frame, crown axis,
    zenith and landmarks (none given in this version: their own reasons; an empty list of landmarks says no absence,
    ЗК-28), dental-ct's axis and crown tip given or not and its angles -, B-2 dental-ct's parallelism and root proximity
    per pair of neighbouring teeth, B-3 its mini-screw sites (a site outside the alveolar process not in v1), B-4 its
    bone thickness, dehiscence and fenestration, its envelope (empty until its margin is approved) and its transverse
    table. No point by its coordinates, no draft problem, no verdict enabled."""
    v = brackets(full_case)
    assert [x["id"] for x in v["questions"]] == ["B-1", "B-2", "B-3", "B-4"] and v["layers"] == ["teeth", "bone"]
    by_id = {f["finding_id"]: f for f in full_case["findings"]}
    b1 = q(v, "B-1")
    shown = {by_id[i]["quantity"] for i in b1["findings"]}
    assert {"tooth:axis", "tooth:crown_tip", "tooth:angulation_deg"} <= shown
    assert all(by_id[i]["value"] is True for i in b1["findings"] if by_id[i]["quantity"] in ("tooth:axis", "tooth:crown_tip"))
    cannot = {c for r in b1["not_assessed"] if r["reason"] == "module_cannot" for c in r["codes"]}
    assert {"frame=requires_landmarks", "long_axis_crown=requires_landmarks", "zenith=requires_landmarks",
            "landmarks=empty_list"} <= cannot
    b2 = q(v, "B-2")
    pairs = [by_id[i] for i in b2["findings"] + b2["verdicts"]]
    assert {f["quantity"] for f in pairs} >= {"parallelism:md_angle_difference_deg", "root_proximity:min_root_distance_mm",
                                              "root_proximity:at_height_above_apex_mm", "root_proximity:verdict:proximity"}
    assert all(f["entity"]["kind"] == "tooth_pair" for f in pairs)
    assert all(by_id[i]["verdicts"][0]["state"] == "disabled" for i in b2["verdicts"])
    assert "min_root_distance_mm=below_resolution" in {c for r in b2["not_assessed"] for c in r["codes"]}
    b3 = q(v, "B-3")
    assert b3["state"] == "partly_seen" and {by_id[i]["quantity"].rsplit(":", 1)[0] for i in b3["findings"]} == {
        "tad_sites:inter_radicular_mm"}
    assert {"reason": "not_in_v1", "codes": ["tad_sites_outside_alveolar_process"]} in b3["not_assessed"]
    assert "inter_radicular_mm.2=below_resolution" in {c for r in b3["not_assessed"] for c in r["codes"]}
    b4 = q(v, "B-4")
    quantities = {by_id[i]["quantity"].split(":")[0] for i in b4["findings"]}
    assert {"bone_thickness_below_crest", "bone_thickness_apical", "transverse"} <= quantities
    # the envelope: dental-ct gives no level until the user approves its margin (its own reason, by side and level)
    assert "envelope.buccal.cervical=param_pending:envelope_margin_mm" in {
        c for r in b4["not_assessed"] if r["reason"] == "module_cannot" for c in r["codes"]}
    assert not [i for i in b4["findings"] if by_id[i]["quantity"].startswith("bone_envelope:")]
    assert v["problems"] == {"rules": "none_approved", "approved_shown": 0, "items": []}
    # no point is a value (R5C-12): a point or an axis is given or not, its coordinates in no code of the lens's findings
    # and nowhere in what the lens gives the page
    points = [by_id[i] for x in v["questions"] for i in x["findings"] + [r for n in x["not_assessed"]
                                                                          for r in n.get("findings", [])]
              if by_id[i]["quantity"] in ("tooth:axis", "tooth:crown_tip", "tooth:zenith")
              or by_id[i]["quantity"].startswith("tooth:landmark")]
    assert points and all(f["value"] in (True, None) for f in points)
    # a code turns "[", "," and a space into "_" (RC5C-01): no code of a point holds a number with a fraction (a
    # landmark's confidence apart), and nothing the lens gives the page holds a list of them in either form
    assert not [c for f in points for c in f["source_status"] + f["evidence"]
                if not c.startswith("confidence=") and re.search(r"\d\.\d", c)]
    assert not re.search(r"\[\s*-?\d+(\.\d+)?\s*,\s*-?\d|-?\d+\.\d+_+-?\d+\.\d+", json.dumps(v))


def test_a_graded_verdict_enters_the_draft_list_only_with_a_result_its_module_itself_flags(full_case):
    """R5C-01 (Д-199): a graded verdict of dental-ct - root proximity (none, attention, critical), a mini-screw site's
    suitability, the papilla's risk - enters the draft list only with a result dental-ct's own flags raise (its
    `collect_flags`: attention and critical; none for a site; high), as its contract names them (`flagged`); `none`, a
    site `suitable` and every other result stays in its question, its rule still approved."""
    for lens_id, qid, quantity, results in (
            ("brackets", "B-2", "root_proximity:verdict:proximity", {"none": False, "attention": True, "critical": True}),
            ("brackets", "B-3", "tad_sites:verdict:suitability", {"suitable": False, "borderline": False,
                                                                  "not suitable": False}),
            ("aligners", "A-2", "interdental:verdict:papilla_risk", {"low": False, "moderate": False, "high": True})):
        doc, fid = _with_verdict(full_case, quantity, state="enabled", codes=[])
        f = next(x for x in doc["findings"] if x["finding_id"] == fid)
        for value, enters in results.items():
            f["value"] = value
            v = lenses.view(doc, lens_id)
            assert fid in q(v, qid)["verdicts"], (quantity, value)
            p = v["problems"]
            assert (p["rules"], p["approved_shown"]) == ("approved", 1), (quantity, value)
            assert [(x["source"], x["question"], x["finding_id"]) for x in p["items"]] == (
                [("module_verdict", qid, fid)] if enters else []), (quantity, value)


def test_a_jaw_a_per_jaw_source_does_not_cover_is_said_never_a_silence(fov):
    """R5C-03 (Д-200): the fov phantom's CBCT holds the lower jaw alone and dental-ct says why
    (`missing_upper=out_of_fov`): every question that reads its analysis or its planner file per tooth, pair or jaw
    says the upper jaw with that reason - B-1…B-4, A-2…A-4, O-8…O-12 -, never the upper roots read as nothing to
    report; the airway is no jaw's. The
    scans cover both jaws (the right visit holds both): nothing said of them. A jaw no scan of the case has an accepted
    result of is said once for the case, with a refusal of the kind in a study that has another result."""
    doc = copy.deepcopy(fov[1])
    ana = next(r for r in doc["module_results"] if r["accepted"] and r["kind"] == "cbct_analysis")
    assert ana["observations"]["missing_not_assessed"] == {"upper": ["missing_upper=out_of_fov"]}
    want = {"reason": "module_cannot", "codes": ["jaw=upper", "missing_upper=out_of_fov"], "study_key": ana["study_key"]}
    asked = {"orthodontics": ("O-8", "O-9", "O-10", "O-11", "O-12"), "aligners": ("A-2", "A-3", "A-4"),
             "brackets": ("B-1", "B-2", "B-3", "B-4"), "implants": ("I-1", "I-2", "I-6"),
             "prosthodontics": ("P-1", "P-2", "P-4"), "endodontics": ("E-2", "E-3", "E-5", "E-6", "E-7"),
             "surgery": ("S-2", "S-3", "S-4", "S-5")}
    for lens_id, qids in asked.items():
        v = lenses.view(doc, lens_id)
        for x in v["questions"]:
            assert (want in x["not_assessed"]) == (x["id"] in qids), (lens_id, x["id"])
            assert x["id"] not in qids or x["state"] != "seen", (lens_id, x["id"])
            assert not [r for r in x["not_assessed"] if r["reason"] == "no_result" and "jaw=upper" in r["codes"]]
    b2 = q(lenses.view(doc, "brackets"), "B-2")
    by_id = {f["finding_id"]: f for f in doc["findings"]}
    assert b2["findings"] and {by_id[i]["entity"]["fdi"] // 10 for i in b2["findings"]} <= {3, 4}
    # a planner file in a scan's frame says no jaw of its own: its study's analysis does (RC5C-02); with no analysis
    # of its study accepted, that is said - the platform's refusal of it where it refused one (RC5D-03), else no result
    gone = copy.deepcopy(doc)
    a = next(r for r in gone["module_results"] if r["result_id"] == ana["result_id"])
    a["accepted"], a["rejection"] = False, {"code": "schema_invalid", "codes": []}
    for qid in ("A-3", "A-4"):
        x = q(lenses.view(gone, "aligners"), qid)
        assert {"reason": "module_refused", "codes": [f"{ana['result_id']}:schema_invalid", "jaws=not_assessed"],
                "study_key": ana["study_key"]} in x["not_assessed"] and want not in x["not_assessed"], qid
    study = next(s for s in gone["studies"] if s["study_key"] == ana["study_key"])
    study["result_ids"] = [i for i in study["result_ids"] if i != ana["result_id"]]
    for qid in ("A-3", "A-4"):
        x = q(lenses.view(gone, "aligners"), qid)
        assert {"reason": "no_result", "codes": ["result=cbct_analysis", "jaws=not_assessed"],
                "study_key": ana["study_key"]} in x["not_assessed"], qid
    # the upper jaw's scan result refused: said once for the case, with the refusal, wherever a scan is read per jaw
    upper = next(r for r in doc["module_results"] if r["accepted"] and r["kind"] == "scan_segmentation"
                 and r["observations"]["jaw"] == "upper")
    upper["accepted"], upper["rejection"] = False, {"code": "schema_invalid", "codes": []}
    seg = {"orthodontics": ("O-4", "O-5", "O-6", "O-7"), "aligners": ("A-1", "A-2"), "brackets": ("B-1",),
           "implants": ("I-3", "I-5"), "prosthodontics": ("P-1", "P-2", "P-4", "P-5"), "endodontics": ("E-2",),
           "surgery": ("S-2",)}
    for lens_id, qids in seg.items():
        v = lenses.view(doc, lens_id)
        for qid in qids:
            x = q(v, qid)
            assert {"reason": "no_result", "codes": ["result=scan_segmentation", "jaw=upper"]} in x["not_assessed"], qid
            assert {"reason": "module_refused", "codes": [f"{upper['result_id']}:schema_invalid"],
                    "study_key": upper["study_key"]} in x["not_assessed"], qid
            assert not [r for r in x["not_assessed"] if r["reason"] == "no_result" and "jaw=lower" in r["codes"]], qid
    # the case as it is: both jaws of the scans covered (the right visit holds both) - no scan jaw said by any lens
    assert not [r for x in lens(fov[1])["questions"] for r in x["not_assessed"] if r["reason"] == "no_result"
                and any(c.startswith("jaw=") for c in r["codes"])]


def test_a_jaw_no_scan_covers_is_said_by_every_question_that_reads_the_scans_per_jaw(tmp_path, full_case):
    """R5C-03, RC5D-07: a case with the upper jaw's scan alone - each question that reads dental-seg per jaw, and the
    inventory of teeth, says the lower jaw (`no_result`, `jaw=lower`), once; with both jaws, in a study each (the
    synthetic case), none says a jaw."""
    doc = synthetic.make_case(tmp_path, ("intraoral_scan",), jaws="upper")
    o16 = q(lens(doc), "O-16")
    assert o16["state"] == "partly_seen" and o16["inventory"]["teeth"]
    for lens_id, qids in (("orthodontics", ("O-4", "O-5", "O-6", "O-7", "O-16")), ("aligners", ("A-1", "A-2")),
                          ("brackets", ("B-1",)), ("implants", ("I-3", "I-5")),
                          ("prosthodontics", ("P-1", "P-2", "P-4", "P-5")), ("endodontics", ("E-1", "E-2")),
                          ("surgery", ("S-1", "S-2"))):
        for x in lenses.view(doc, lens_id)["questions"]:
            said = [r for r in x["not_assessed"] if r["reason"] == "no_result" and "jaw=lower" in r["codes"]]
            assert said == ([{"reason": "no_result", "codes": ["result=scan_segmentation", "jaw=lower"]}]
                            if x["id"] in qids else []), (lens_id, x["id"])
    for lens_id in lenses.LENS_IDS:
        assert not [r for x in lenses.view(full_case, lens_id)["questions"] for r in x["not_assessed"]
                    if any(c.startswith("jaw=") for c in r["codes"]) and r["reason"] == "no_result"], lens_id


def test_only_a_per_jaw_kind_takes_the_jaws_flag(full_case):
    """R5C-03, RC5C-02: `jaws` names a source of dental-seg's scan segmentation, dental-ct's analysis or its planner
    file in a scan's frame (by its study's analysis) - the kinds whose jaws the case can say; on any other source the
    lens refuses to run rather than say nothing."""
    for lens_id in lenses.LENS_IDS:
        for x in lenses.spec(lens_id)["questions"]:
            for src in x.get("sources", []):
                assert not src.get("jaws") or (src["module"], src["kind"]) in lenses.JAW_KINDS, (lens_id, x["id"])
    spec = copy.deepcopy(lenses.spec("orthodontics"))
    o1 = next(x for x in spec["questions"] if x["id"] == "O-1")         # dental-ceph's: it has no jaw to say
    o1["sources"][0]["jaws"] = True
    with pytest.raises(ValueError, match="jaws on a source of dental-ceph ceph_analysis"):
        lenses._answer(full_case, lenses._context(full_case), o1)


def test_a_width_measured_between_a_molar_whose_number_dental_ct_withholds_is_held_back_and_counted(full_case):
    """R5C-14 (Д-201): dental-ct measures a jaw's transverse widths between the teeth it numbers as its first molars (its
    table's `molars`, said with each width): with such a number withheld (its rule 3.6) the jaw's widths are held back,
    counted, beside the molar's own inclination - never shown "between the first molars" that may be other teeth."""
    doc = copy.deepcopy(full_case)
    ana = next(r for r in doc["module_results"] if r["accepted"] and r["kind"] == "cbct_analysis")
    by_id = {f["finding_id"]: f for f in doc["findings"]}
    widths = [f for f in doc["findings"] if f["result_id"] == ana["result_id"] and f["quantity"].startswith("transverse:")
              and f["entity"]["kind"] == "jaw" and f["entity"].get("jaw") == "upper" and f["value"] is not None]
    assert widths and all({"molar=16", "molar=26"} <= set(f["source_status"]) for f in widths)
    for lens_id, qid in (("orthodontics", "O-12"), ("brackets", "B-4")):
        assert {f["finding_id"] for f in widths} <= set(q(lenses.view(doc, lens_id), qid)["findings"]), qid
    ana["observations"]["numbering_withheld"] = [26]
    for lens_id, qid in (("orthodontics", "O-12"), ("brackets", "B-4")):
        x = q(lenses.view(doc, lens_id), qid)
        shown = [by_id[i] for i in x["findings"] + x["verdicts"]]
        assert not [f for f in shown if f in widths], qid
        assert not [f for f in shown if f["entity"].get("fdi") == 26 or "molar=26" in f["source_status"]], qid
        assert [f for f in shown if f["quantity"] == "transverse:molar_inclination_deg" and f["entity"]["fdi"] == 16]
        held = next(r for r in x["not_assessed"] if r["reason"] == "module_blocked")
        assert "numbering_withheld=26" in held["codes"], qid
        spec = {s["id"]: s for s in lenses.spec(lens_id)["questions"]}[qid]
        gone = [f for f in doc["findings"] if f["result_id"] == ana["result_id"]
                and (f["entity"].get("fdi") == 26 or f["entity"].get("fdi2") == 26 or "molar=26" in f["source_status"])
                and any(fnmatch.fnmatchcase(f["quantity"], p) for src in spec["sources"] for p in src.get("patterns", []))]
        assert all(w in gone for w in widths) and counted(held, gone), qid


def test_a_transverse_width_dental_ct_leaves_out_of_a_jaw_it_gives_is_said(fused_case):
    """RC5C-03: on the fused phantom dental-ct gives the upper jaw's transverse table without its alveolar widths (no
    crest found for a molar: no reason in its code, request ЗК-30) - B-4's bone limits for expansion and O-12 say each
    width it left out, beside the crown width it gives, never the jaw read as measured."""
    doc = fused_case
    ana = next(r for r in doc["module_results"] if r["accepted"] and r["kind"] == "cbct_analysis")
    upper = [f for f in doc["findings"] if f["result_id"] == ana["result_id"] and f["entity"].get("jaw") == "upper"
             and f["quantity"].startswith("transverse:alveolar_width_")]
    assert upper and all(f["value"] is None for f in upper)
    for lens_id, qid in (("orthodontics", "O-12"), ("brackets", "B-4")):
        x = q(lenses.view(doc, lens_id), qid)
        codes = {c for r in x["not_assessed"] if r["reason"] == "module_cannot" for c in r["codes"]}
        assert {"transverse.upper.alveolar_width_furcation_mm=no_entry",
                "transverse.upper.alveolar_width_apical_mm=no_entry"} <= codes, qid
        assert {f["finding_id"] for f in upper} <= {i for r in x["not_assessed"] for i in r.get("findings", [])}, qid


def test_a_third_molars_class_and_depth_never_enter_the_draft_list_by_themselves(full_case):
    """RC5C-06 (Д-204): dental-ct flags a third molar's Winter class and Pell and Gregory depth only as words of its
    «unerupted» flag, whose own verdict is the tooth's status - enabled, the class and the depth stay in O-11 whatever
    they are, and the status enters while it holds."""
    for quantity, value, enters in (("eruption:verdict:winter", "vertical", False),
                                    ("eruption:verdict:winter", "horizontal", False),
                                    ("eruption:verdict:pell_gregory_depth", "C", False),
                                    ("eruption:verdict:status", True, True)):
        doc, fid = _with_verdict(full_case, quantity, state="enabled", codes=[])
        next(f for f in doc["findings"] if f["finding_id"] == fid)["value"] = value
        p = lens(doc)["problems"]
        assert (p["rules"], p["approved_shown"]) == ("approved", 1), quantity
        assert [x["finding_id"] for x in p["items"]] == ([fid] if enters else []), (quantity, value)


def test_a_third_molars_class_and_depth_are_held_back_with_its_second_molars_number(full_case):
    """RC5C-07: a third molar's class and depth are measured against its second molar - with that tooth's number
    withheld by dental-ct, they are held back and counted with it, its own status shown."""
    doc = copy.deepcopy(full_case)
    ana = next(r for r in doc["module_results"] if r["accepted"] and r["kind"] == "cbct_analysis")
    by_id = {f["finding_id"]: f for f in doc["findings"]}
    rests = [f for f in doc["findings"] if f["result_id"] == ana["result_id"] and f["entity"].get("fdi") == 38
             and f["quantity"] in ("eruption:verdict:winter", "eruption:verdict:pell_gregory_depth")]
    assert len(rests) == 2 and all("measured_against=37" in f["source_status"] for f in rests)
    assert {f["finding_id"] for f in rests} <= set(q(lens(doc), "O-11")["verdicts"])
    ana["observations"]["numbering_withheld"] = [37]
    x = q(lens(doc), "O-11")
    assert not {f["finding_id"] for f in rests} & set(x["verdicts"] + x["findings"])
    assert [i for i in x["verdicts"] if by_id[i]["quantity"] == "eruption:verdict:status" and by_id[i]["entity"]["fdi"] == 38]
    held = next(r for r in x["not_assessed"] if r["reason"] == "module_blocked")
    assert held["codes"] == ["numbering_withheld=37"]
    spec = {s["id"]: s for s in lenses.spec("orthodontics")["questions"]}["O-11"]
    gone = [f for f in doc["findings"] if f["result_id"] == ana["result_id"]
            and (f["entity"].get("fdi") == 37 or "measured_against=37" in f["source_status"])
            and any(fnmatch.fnmatchcase(f["quantity"], p) for s in spec["sources"] for p in s.get("patterns", []))]
    assert all(f in gone for f in rests) and counted(held, gone)


def test_a_planner_file_is_held_back_by_the_numbers_its_studys_analysis_withholds_without_its_own_marks(germ):
    """dental-ct's rule 3.6 (Д-178; the breakage run of lens 2, at 33e7646, found this not held): a planner file's
    numbering is its study's analysis's. With the file's own marks on its teeth and its fusion's withheld quadrant
    taken away (in memory), the numbers its study's analysis withholds still hold its teeth back, counted - the
    analysis is read for them, never the file alone."""
    doc = copy.deepcopy(germ[1])
    planners = {r["result_id"] for r in doc["module_results"] if r["accepted"] and r["kind"] == "cbct_planner_scan_frame"}
    for g in doc["registrations"]:
        if g["pairing"]["scan_frame_result"] in planners:
            confirm(doc, g)
            g["module_values"]["withheld_segments"] = []
    for f in doc["findings"]:
        if f["result_id"] in planners:
            f["source_status"] = [c for c in f["source_status"]
                                  if not c.startswith(("limited.numbering=", "not_assessed.numbering="))]
    withheld = set(next(r for r in doc["module_results"] if r["accepted"] and r["kind"] == "cbct_analysis")[
        "observations"]["numbering_withheld"])
    assert withheld
    for qid in ("A-3", "A-4"):
        x = q(aligners(doc), qid)
        held = next(r for r in x["not_assessed"] if r["reason"] == "module_blocked")
        assert held["codes"] == [f"numbering_withheld={t}" for t in sorted(withheld)], qid
        spec = {s["id"]: s for s in lenses.spec("aligners")["questions"]}[qid]
        gone = [f for f in doc["findings"] if f["result_id"] in planners and f["entity"].get("fdi") in withheld
                and any(fnmatch.fnmatchcase(f["quantity"], p) for s in spec["sources"] for p in s.get("patterns", []))]
        assert gone and counted(held, gone), qid


def test_an_envelope_level_in_a_scans_frame_waits_for_its_scans_link(fused_case):
    """A-4's `needs_link` (Д-178, Д-185; the breakage run of lens 2, at 33e7646, found it held by no test - this
    dental-ct gives no envelope level): a level given (in memory) on the fused phantom, where every pair waits for the
    clinician, is held back with the link it waits for, counted, never shown."""
    doc = fused_case
    planners = {r["result_id"] for r in doc["module_results"] if r["accepted"] and r["kind"] == "cbct_planner_scan_frame"}
    withheld = {n for r in doc["module_results"] if r["accepted"] and r["kind"] == "cbct_analysis"
                for n in (r["observations"] or {}).get("numbering_withheld") or []}
    f = next(f for f in doc["findings"] if f["result_id"] in planners and f["quantity"].startswith("envelope:")
             and f["entity"]["kind"] == "tooth" and f["entity"]["fdi"] not in withheld
             and not [c for c in f["source_status"] if "numbering" in c])
    f["value"] = 1.5
    a4 = q(aligners(doc), "A-4")
    assert f["finding_id"] not in a4["findings"]
    waiting = [r for r in a4["not_assessed"] if r["reason"] == "link_not_ready"]
    assert waiting and sum(r.get("held", 0) for r in waiting) == 1


def test_the_bracket_lens_holds_back_a_pair_with_a_number_dental_ct_withholds_and_counts_it(germ):
    """B-2 and B-3 by the pair's numbers only: on the germ phantom dental-ct's analysis withholds the numbers of a
    segment - a pair of neighbouring teeth with one of them is held back with its codes, counted (its values apart from
    the findings without one, RC5B-01), never shown by those numbers."""
    doc = germ[1]
    withheld = set(next(r for r in doc["module_results"] if r["accepted"] and r["kind"] == "cbct_analysis")[
        "observations"]["numbering_withheld"])
    assert withheld
    v = brackets(doc)
    by_id = {f["finding_id"]: f for f in doc["findings"]}
    for qid in ("B-2", "B-3"):
        x = q(v, qid)
        shown = [by_id[i] for i in x["findings"] + x["verdicts"]]
        assert shown and not {n for f in shown for n in (f["entity"]["fdi"], f["entity"]["fdi2"])} & withheld, qid
        held = next(r for r in x["not_assessed"] if r["reason"] == "module_blocked")
        assert held["codes"][:len(withheld)] == [f"numbering_withheld={t}" for t in sorted(withheld)]
        spec = {s["id"]: s for s in lenses.spec("brackets")["questions"]}[qid]
        gone = [f for f in doc["findings"] if f["entity"]["kind"] == "tooth_pair"
                and {f["entity"]["fdi"], f["entity"]["fdi2"]} & withheld
                and any(fnmatch.fnmatchcase(f["quantity"], p) for s in spec["sources"] for p in s.get("patterns", []))]
        assert gone and counted(held, gone), qid


def test_the_bracket_lens_holds_back_a_tooth_with_a_number_dental_ct_withholds_in_b1_and_b4(germ):
    """R5C-12: B-1's and B-4's values of dental-ct's analysis per tooth (its axis and crown tip given or not, its
    angles, its bone; a width measured between its molars) are held back by a number it withholds, counted, as B-2's
    and B-3's pairs are; dental-seg's own teeth of B-1 are its own numbering's."""
    doc = germ[1]
    ana = next(r for r in doc["module_results"] if r["accepted"] and r["kind"] == "cbct_analysis")
    withheld = set(ana["observations"]["numbering_withheld"])
    assert withheld
    v = brackets(doc)
    by_id = {f["finding_id"]: f for f in doc["findings"]}

    def named(f: dict) -> set:
        e = f["entity"]
        own = (e["fdi"],) if e["kind"] == "tooth" else (e["fdi"], e["fdi2"]) if e["kind"] == "tooth_pair" else ()
        return set(own) | {int(c.split("=", 1)[1]) for c in f["source_status"] if c.startswith("molar=")}
    spec = {x["id"]: x for x in lenses.spec("brackets")["questions"]}
    for qid in ("B-1", "B-4"):
        x = q(v, qid)
        shown = [by_id[i] for i in x["findings"] + x["verdicts"] if by_id[i]["result_id"] == ana["result_id"]]
        assert shown and not set().union(*map(named, shown)) & withheld, qid
        held = next(r for r in x["not_assessed"] if r["reason"] == "module_blocked"
                    and r.get("study_key") == ana["study_key"])
        assert held["codes"][:len(withheld)] == [f"numbering_withheld={t}" for t in sorted(withheld)], qid
        src = next(s for s in spec[qid]["sources"] if s.get("module") == "dental-ct")
        gone = [f for f in doc["findings"] if f["result_id"] == ana["result_id"] and named(f) & withheld
                and any(fnmatch.fnmatchcase(f["quantity"], p) for p in src["patterns"])]
        assert gone and counted(held, gone), qid


def test_a_pair_dental_cts_tables_leave_out_is_said_in_its_question(tmp_path):
    """R5C-07, R5C-12: a pair of neighbouring teeth dental-ct's mini-screw sites leave out by their own scope (the
    central pairs) and a pair its root proximity drops while its parallelism lists it are said in B-3 and B-2, with the
    table and the pair's two numbers, never a silence."""
    fixtures = tmp_path / "modules"
    shutil.copytree(synthetic.FIXTURES, fixtures)
    path = fixtures / "dental-ct" / "research" / "analysis.json"
    raw = json.loads(path.read_text(encoding="utf-8"))
    dropped = raw["pairs"]["root_proximity"].pop(3)["pair"]
    path.write_text(json.dumps(raw), encoding="utf-8")
    doc = synthetic.make_case(tmp_path / "case", ("cbct",), fixtures=fixtures)
    v = brackets(doc)
    codes = {x["id"]: {c for r in x["not_assessed"] if r["reason"] == "module_cannot" for c in r["codes"]}
             for x in v["questions"]}
    assert {"tad_sites.11-21=no_entry", "tad_sites.41-31=no_entry"} <= codes["B-3"]
    assert f"root_proximity.{dropped[0]}-{dropped[1]}=no_entry" in codes["B-2"]
    assert not [c for c in codes["B-2"] if c.startswith(("parallelism.", "tad_sites."))]


def test_a_clinicians_entry_on_a_bracket_question_enters_its_draft_list_end_to_end(ct_case):
    """R5C-12: an entry on a question of the bracket lens - taken by the review layer on the results the question rests
    on, held by the case document, shown in this lens's draft list with its question and in no other lens's; a question
    the lens does not have refused."""
    from phantom_cases import CLINICIAN
    from dentalcase import manifest, review

    case_dir, doc = ct_case
    b2 = {"lens": "brackets", "question": "B-2"}
    assert review.basis(doc, "lens_entry", b2) == sorted(
        r["sha256"] for r in doc["module_results"] if r["accepted"] and r["kind"] == "cbct_analysis")
    for bad in ({"lens": "brackets", "question": "B-9"}, {"lens": "brackets", "question": "O-8"},
                {"lens": "brackets", "question": "A-2"}):
        with pytest.raises(review.DecisionRefused, match="unknown_subject"):
            review.decide(case_dir, doc, CLINICIAN, "lens_entry", bad, "entry", "a note")
    review.decide(case_dir, doc, CLINICIAN, "lens_entry", b2, "entry", "корені 12 і 13 - перевірити")
    doc = manifest.refresh(case_dir)
    assert case.problems(doc) == []
    assert brackets(doc)["problems"] == {"rules": "none_approved", "approved_shown": 0, "items": [
        {"source": "clinician", "decision_id": "d1", "question": "B-2", "note": "корені 12 і 13 - перевірити",
         "by": "clinician", "state": "applied", "withheld": [], "blocked": []}]}
    assert lens(doc)["problems"]["items"] == [] and aligners(doc)["problems"]["items"] == []


# ----------------------------------------------------------------------------------- lens 4: implants (Д-211, Д-212)
def implants(doc: dict) -> dict:
    v = lenses.view(doc, "implants")
    assert v["state"] == "shown", v
    return v


def test_the_implant_lens_gives_the_inputs_of_an_implant_site_as_the_modules_give_them_or_says_why_not(full_case):
    """Д-211 (docs/lenses/implants.md): I-1 dental-ct's sites of missing teeth - a site's state, space, bone height,
    ridge widths, distance to the canal or the sinus floor and its verdict as it stands; an implant present said as
    dental-ct writes it; bone density not in v1 -, I-2 the roots' angles and their distance to the sinus or the canal
    (the site's neighbours dental-ct does not name: not in v1), I-3 the scan's edentulous state, saddles (an empty list no
    value), the ridge's crest line and profile said as given or not (R5E-06), restorations, objects and occlusion as
    dental-seg gives them (the mucosa's thickness not in v1), I-4 not in v1, I-5 the ridge's line and profile and the
    rest not in v1, I-6 the sinus as dental-ct gives it (its septa, membrane and volume not in v1); a tooth dental-ct
    relates to no structure (outside its scope) said in I-2 and, an upper one, in I-6 (R5E-03). No implant, axis, length
    or class proposed; no point a value; no draft problem."""
    v = implants(full_case)
    assert [x["id"] for x in v["questions"]] == ["I-1", "I-2", "I-3", "I-4", "I-5", "I-6"]
    assert v["layers"] == ["bone", "teeth", "sinuses", "restorations"]
    by_id = {f["finding_id"]: f for f in full_case["findings"]}
    i1 = q(v, "I-1")
    shown = {(by_id[i]["entity"].get("fdi"), by_id[i]["quantity"]): by_id[i]["value"] for i in i1["findings"]}
    assert shown[(46, "implant_site:state")] == "site" and shown[(36, "implant_site:state")] == "implant present"
    assert {(46, q) for q in ("implant_site:bone_height_mm", "implant_site:crest_to_canal_mm",
                              "implant_site:mesiodistal_space_mm", "implant_site:ridge_width_mm:3")} <= set(shown)
    assert [by_id[i]["quantity"] for i in i1["verdicts"]] == ["implant_site:verdict:available_length_mm"]
    assert {"reason": "not_in_v1", "codes": ["bone_density_hounsfield_units"]} in i1["not_assessed"]
    assert {"reason": "not_in_v1", "codes": ["canal_uncertainty_band_not_given"]} in i1["not_assessed"]     # R7-04
    i2 = q(v, "I-2")
    assert {by_id[i]["quantity"].split(":")[0] for i in i2["findings"]} >= {"tooth", "root_to_sinus", "root_to_canal"}
    assert {"reason": "not_in_v1", "codes": ["implant_site_neighbours_not_named"]} in i2["not_assessed"]
    assert {"reason": "not_in_v1", "codes": ["canal_uncertainty_band_not_given"]} in i2["not_assessed"]     # R7-04
    assert "min_root_distance_mm=below_resolution" in {c for r in i2["not_assessed"] for c in r["codes"]}
    i3 = q(v, "I-3")
    assert "saddles=empty_list" in {c for r in i3["not_assessed"] if r["reason"] == "module_cannot" for c in r["codes"]}
    assert {"reason": "not_in_v1", "codes": ["soft_tissue_thickness"]} in i3["not_assessed"]
    assert {by_id[i]["quantity"] for i in i3["findings"]} >= {"edentulous:state"}
    ridge = {(by_id[i]["entity"]["jaw"], by_id[i]["quantity"]) for i in i3["findings"]}
    assert ("upper", "edentulous:ridge_crest") in ridge                # dental-seg's edentulous example gives one
    said = {c for r in i3["not_assessed"] if r["reason"] == "module_cannot" for c in r["codes"]}
    assert {"edentulous.ridge_profile=not_implemented_in_this_version", "edentulous.ridge_crest=not_applicable"} <= said
    x = q(v, "I-4")
    assert x["state"] == "not_assessed" and x["findings"] == [] and [
        (r["reason"], r["codes"]) for r in x["not_assessed"]] == [("not_in_v1", ["target_crown_position"])]
    i5 = q(v, "I-5")
    assert {by_id[i]["quantity"] for i in i5["findings"]} == {"edentulous:ridge_crest"}
    assert [(r["reason"], r["codes"]) for r in i5["not_assessed"] if r["reason"] == "not_in_v1"] == [
        ("not_in_v1", ["ridge_defect_relative_to_target_crown"]), ("not_in_v1", ["defect_volume"])]
    outside = {11, 12, 21, 22, 31, 32, 33, 41, 42, 43}       # dental-ct's tooth_scope on the synthetic analysis
    for qid, teeth in (("I-2", outside), ("I-6", {t for t in outside if t < 30})):
        codes = {c for r in q(v, qid)["not_assessed"] for c in r["codes"]}
        assert {c for c in codes if c.startswith("sinus_canal.")} == {f"sinus_canal.{t}=no_entry" for t in teeth}, qid
    i6 = q(v, "I-6")
    assert {by_id[i]["quantity"].split(":")[0] for i in i6["findings"]} == {"root_to_sinus"}
    assert {"reason": "not_in_v1", "codes": ["sinus_septa_membrane_volume"]} in i6["not_assessed"]
    assert v["problems"] == {"rules": "none_approved", "approved_shown": 0, "items": []}
    points = [by_id[i] for x in v["questions"] for i in x["findings"] + x["verdicts"]]
    assert not [c for f in points for c in f["source_status"] + f["evidence"] if "point" in c or re.search(r"\d\.\d+_", c)]


def test_a_roots_relation_or_a_sites_length_enters_the_draft_list_only_as_dental_ct_flags_it(full_case):
    """Д-199, Д-212: enabled, a root's relation to the sinus or the canal enters the draft list only as a contact or a
    possible contact below the resolution (dental-ct's own flags), never close or separate; a site's available length
    never (dental-ct's note on every site with a length selects none: Д-214)."""
    for lens_id, qid, quantity, results in (
            ("implants", "I-2", "root_to_canal:verdict:relation",
             {"contact": True, "possible contact (below the resolution limit)": True, "close": False,
              "separate": False}),
            ("implants", "I-1", "implant_site:verdict:available_length_mm", {9.5: False})):
        doc, fid = _with_verdict(full_case, quantity, state="enabled", codes=[])
        f = next(x for x in doc["findings"] if x["finding_id"] == fid)
        for value, enters in results.items():
            f["value"] = value
            p = lenses.view(doc, lens_id)["problems"]
            assert (p["rules"], p["approved_shown"]) == ("approved", 1), (quantity, value)
            assert [(x["question"], x["finding_id"]) for x in p["items"]] == ([(qid, fid)] if enters else []), (
                quantity, value)


def test_the_implant_lens_holds_back_a_site_or_a_root_with_a_number_dental_ct_withholds(germ):
    """A root's relation by the tooth's number, a site of a missing tooth by the numbering of its quadrant (its
    neighbours, its place on the arch and its jaw are that quadrant's teeth's: R5E-01, Д-168's rule): on the germ
    phantom dental-ct's analysis withholds the numbers of the lower right segment - its roots there and the site of the
    missing 46 (between 45 and 47) are held back with their codes, counted, never shown or listed, while the sites of
    the lower left (34, 35, 36) are shown."""
    doc = germ[1]
    ana = next(r for r in doc["module_results"] if r["accepted"] and r["kind"] == "cbct_analysis")
    withheld = set(ana["observations"]["numbering_withheld"])
    quadrants = {t // 10 for t in withheld}
    v = implants(doc)
    by_id = {f["finding_id"]: f for f in doc["findings"]}
    spec = {x["id"]: x for x in lenses.spec("implants")["questions"]}
    sites = {f["entity"]["fdi"] for f in doc["findings"] if f["result_id"] == ana["result_id"]
             and f["quantity"] == "implant_site:state"}
    assert quadrants == {4} and 46 in sites and {34, 35, 36} <= sites
    for qid in ("I-1", "I-2"):
        x = q(v, qid)
        shown = [by_id[i] for i in x["findings"] + x["verdicts"]]
        listed_ = [by_id[i] for r in x["not_assessed"] for i in r.get("findings") or []]
        assert not {f["entity"].get("fdi") for f in shown + listed_} & withheld, qid
        assert not {f["entity"].get("fdi") // 10 for f in shown + listed_ if f["quantity"].startswith("implant_site")
                    and f["entity"]["kind"] == "tooth"} & quadrants, qid
        src = next(s for s in spec[qid]["sources"] if s.get("module") == "dental-ct")
        gone = [f for f in doc["findings"] if f["result_id"] == ana["result_id"]
                and any(fnmatch.fnmatchcase(f["quantity"], p) for p in src["patterns"])
                and f["entity"]["kind"] == "tooth" and (f["entity"]["fdi"] in withheld or (
                    f["quantity"].startswith("implant_site") and f["entity"]["fdi"] // 10 in quadrants))]
        # I-2: the roots of the segment (its canal from position 4 on); I-1: the site of 46, every value of it
        assert gone, qid
        held = next(r for r in x["not_assessed"] if r["reason"] == "module_blocked")
        assert held["codes"][:len(withheld)] == [f"numbering_withheld={t}" for t in sorted(withheld)], qid
        assert counted(held, gone), qid
    i1 = {by_id[i]["entity"].get("fdi") for i in q(v, "I-1")["findings"]}
    assert {34, 35, 36} <= i1 and 46 not in i1


def test_a_site_rests_on_the_numbering_of_its_quadrant_and_of_a_jaw_dental_ct_numbered_whole(full_case):
    """R5E-01, R5E-08 (Д-168's rule for an absence): a site of a missing tooth rests on the numbering of its quadrant -
    its neighbours, its place along the arch and its jaw are that quadrant's teeth's: held back and counted where
    dental-ct withholds or limits any number there, never shown or listed; and on the teeth of its jaw being numbered -
    held back where dental-ct left teeth of that jaw without numbers, said with its label. The other quadrant's and the
    other jaw's sites shown."""
    def run(doc):
        x = q(implants(doc), "I-1")
        by_id = {f["finding_id"]: f for f in doc["findings"]}
        seen = [by_id[i] for i in x["findings"] + x["verdicts"]] + [
            by_id[i] for r in x["not_assessed"] for i in r.get("findings") or []]
        return x, {f["entity"]["fdi"] for f in seen if f["entity"]["kind"] == "tooth"}

    ct = next(r for r in full_case["module_results"] if r["accepted"] and r["kind"] == "cbct_analysis")
    site = [f for f in full_case["findings"] if f["result_id"] == ct["result_id"]
            and f["quantity"].startswith("implant_site") and f["entity"]["kind"] == "tooth"]
    # the sites of 36 and 46, and the third molars it says are absent (no site: said)
    assert {f["entity"]["fdi"] for f in site} == {18, 28, 36, 46, 48}
    _, shown = run(full_case)
    assert {18, 28, 36, 46, 48} <= shown

    def of(quadrants):
        return [f for f in site if f["entity"]["fdi"] // 10 in quadrants]

    # a number of quadrant 4 withheld - 45, beside the site of 46: every finding of that quadrant's sites held back
    doc = copy.deepcopy(full_case)
    next(r for r in doc["module_results"] if r["result_id"] == ct["result_id"])["observations"][
        "numbering_withheld"] = [45]
    x, shown = run(doc)
    assert {18, 28, 36} <= shown and not {t for t in shown if t // 10 == 4}
    held = next(r for r in x["not_assessed"] if r["reason"] == "module_blocked")
    assert held["codes"] == ["numbering_withheld=45"] and counted(held, of({4}))
    # dental-ct left teeth of the lower jaw without numbers: its sites held back, said with its label
    doc = copy.deepcopy(full_case)
    doc["findings"].append({"finding_id": f"f{len(doc['findings']) + 1}", "result_id": ct["result_id"],
                            "entity": {"kind": "jaw", "jaw": "lower"}, "quantity": "inventory:unnumbered_teeth_left",
                            "value": True, "unit": None, "frame": "cbct", "uncertainty": [],
                            "source_status": ["label=lower_teeth"], "verdicts": [], "evidence": []})
    x, shown = run(doc)
    assert {18, 28} <= shown and not {t for t in shown if t // 10 in (3, 4)}
    held = next(r for r in x["not_assessed"] if r["reason"] == "module_blocked")
    assert held["codes"] == ["unnumbered_teeth_left=lower_teeth"] and counted(held, of({3, 4}))
    # of the upper jaw: the lower sites shown, the upper held back
    doc["findings"][-1]["entity"]["jaw"], doc["findings"][-1]["source_status"] = "upper", ["label=upper_teeth"]
    x, shown = run(doc)
    assert {36, 46, 48} <= shown and not {t for t in shown if t // 10 in (1, 2)}
    held = next(r for r in x["not_assessed"] if r["reason"] == "module_blocked")
    assert held["codes"] == ["unnumbered_teeth_left=upper_teeth"] and counted(held, of({1, 2}))


def test_a_numbering_check_holds_its_jaws_sites_and_the_teeth_left_unnumbered_are_said_wherever_roots_are(full_case):
    """RC5E-01, RC5E-02, RC5E-04 (Д-220): a tooth dental-ct's numbering check names (`limited.numbering`: a side check's
    tooth stands across the midline, in the other quadrant of its jaw, where dental-ct may put a site) holds every site
    of its jaw, said with `numbering_checked_jaw`, the other jaw's sites shown; a site's quadrant is its own number's
    even without its code; dental-ct's teeth left unnumbered are a finding of I-1, I-2 and I-6 whatever their sites."""
    ct = next(r for r in full_case["module_results"] if r["accepted"] and r["kind"] == "cbct_analysis")
    site = [f for f in full_case["findings"] if f["result_id"] == ct["result_id"]
            and f["quantity"].startswith("implant_site") and f["entity"]["kind"] == "tooth"]

    def shown_of(doc, qid):
        x = q(implants(doc), qid)
        by_id = {f["finding_id"]: f for f in doc["findings"]}
        seen = [by_id[i] for i in x["findings"] + x["verdicts"]] + [
            by_id[i] for r in x["not_assessed"] for i in r.get("findings") or []]
        return x, {f["entity"]["fdi"] for f in seen if f["entity"]["kind"] == "tooth"}, by_id

    # a side check names 35 (its findings limited, as the extractor writes dental-ct's mark): the whole lower jaw's sites
    doc = copy.deepcopy(full_case)
    next(r for r in doc["module_results"] if r["result_id"] == ct["result_id"])["observations"][
        "numbering_withheld"] = [35]
    for f in doc["findings"]:
        if f["result_id"] == ct["result_id"] and f["entity"].get("fdi") == 35 and f["entity"]["kind"] == "tooth":
            f["source_status"] = f["source_status"] + ["limited.numbering=qa_limited:numbering_check"]
    x, shown, _ = shown_of(doc, "I-1")
    assert {18, 28} <= shown and not {t for t in shown if t // 10 in (3, 4)}
    held = next(r for r in x["not_assessed"] if r["reason"] == "module_blocked")
    assert held["codes"] == ["numbering_withheld=35", "numbering_checked_jaw=lower"]
    assert counted(held, [f for f in site if f["entity"]["fdi"] // 10 in (3, 4)])
    # rule 3.6's segment alone (no check's mark): its quadrant alone - and a site without its code by its own number
    doc = copy.deepcopy(full_case)
    next(r for r in doc["module_results"] if r["result_id"] == ct["result_id"])["observations"][
        "numbering_withheld"] = [45]
    for f in doc["findings"]:
        f["source_status"] = [c for c in f["source_status"] if not c.startswith("rests_on_quadrant=")]
    x, shown, _ = shown_of(doc, "I-1")
    assert 36 in shown and not {t for t in shown if t // 10 == 4}
    held = next(r for r in x["not_assessed"] if r["reason"] == "module_blocked")
    assert held["codes"] == ["numbering_withheld=45"]
    assert counted(held, [f for f in site if f["entity"]["fdi"] // 10 == 4])
    # the lower teeth left unnumbered: said in I-1, I-2 and I-6, whatever their sites
    doc = copy.deepcopy(full_case)
    fid = f"f{len(doc['findings']) + 1}"
    doc["findings"].append({"finding_id": fid, "result_id": ct["result_id"],
                            "entity": {"kind": "jaw", "jaw": "lower"}, "quantity": "inventory:unnumbered_teeth_left",
                            "value": True, "unit": None, "frame": "cbct", "uncertainty": [],
                            "source_status": ["label=lower_teeth"], "verdicts": [], "evidence": []})
    for qid in ("I-1", "I-2", "I-6"):
        x, _, _ = shown_of(doc, qid)
        assert fid in x["findings"], qid


def test_the_implant_lens_reads_the_antagonists_only_from_a_study_in_habitual_occlusion(tmp_path):
    """H15, brief 5.3 (R5E-02): I-3's antagonists - dental-seg's occlusion - only from a scan study declared in habitual
    occlusion, as O-6: held back and counted otherwise, never shown or listed; the scan's other findings shown."""
    doc = synthetic.make_case(tmp_path, ALL, bite=False)
    by_id = {f["finding_id"]: f for f in doc["findings"]}
    x = q(implants(doc), "I-3")
    seen = [by_id[i] for i in x["findings"] + x["verdicts"]] + [
        by_id[i] for r in x["not_assessed"] for i in r.get("findings") or []]
    assert not [f for f in seen if f["quantity"] == "occlusion"]
    assert [f for f in seen if f["quantity"] == "edentulous:state"]
    gated = [r for r in x["not_assessed"] if r["reason"] == "mandible_state_not_habitual"]
    seg = {r["result_id"] for r in doc["module_results"] if r["accepted"] and r["kind"] == "scan_segmentation"}
    occlusion = [f for f in doc["findings"] if f["result_id"] in seg and f["quantity"] == "occlusion"]
    assert gated and occlusion and sum(r.get("held", 0) + r.get("held_not_given", 0) for r in gated) == len(occlusion)
    assert all("findings" not in r for r in gated)


def test_a_verdict_two_questions_show_is_one_item_of_the_draft_list(full_case):
    """R5E-09: a root's relation to the sinus answers I-2 and I-6 alike - enabled with a contact, it is one item of the
    draft list (under I-2, the first question that shows it), counted once."""
    doc, fid = _with_verdict(full_case, "root_to_sinus:verdict:relation", state="enabled", codes=[])
    f = next(x for x in doc["findings"] if x["finding_id"] == fid)
    f["value"] = "contact"
    v = implants(doc)
    assert fid in q(v, "I-2")["verdicts"] and fid in q(v, "I-6")["verdicts"]
    assert v["problems"]["approved_shown"] == 1
    assert [(x["question"], x["finding_id"]) for x in v["problems"]["items"]] == [("I-2", fid)]


def test_a_clinicians_entry_on_an_implant_question_enters_its_draft_list_end_to_end(ct_case):
    """R5E-12: an entry on a question of the implant lens - taken by the review layer on the results the question rests
    on, held by the case document, shown in this lens's draft list with its question and in no other lens's; a question
    the lens does not have refused."""
    from phantom_cases import CLINICIAN
    from dentalcase import manifest, review

    case_dir, doc = ct_case
    i1 = {"lens": "implants", "question": "I-1"}
    assert review.basis(doc, "lens_entry", i1) == sorted(
        r["sha256"] for r in doc["module_results"] if r["accepted"] and r["kind"] == "cbct_analysis")
    for bad in ({"lens": "implants", "question": "I-9"}, {"lens": "implants", "question": "B-2"}):
        with pytest.raises(review.DecisionRefused, match="unknown_subject"):
            review.decide(case_dir, doc, CLINICIAN, "lens_entry", bad, "entry", "a note")
    review.decide(case_dir, doc, CLINICIAN, "lens_entry", i1, "entry", "ділянка 46 - перевірити на зрізах")
    doc = manifest.refresh(case_dir)
    assert case.problems(doc) == []
    assert implants(doc)["problems"] == {"rules": "none_approved", "approved_shown": 0, "items": [
        {"source": "clinician", "decision_id": "d1", "question": "I-1", "note": "ділянка 46 - перевірити на зрізах",
         "by": "clinician", "state": "applied", "withheld": [], "blocked": []}]}
    assert brackets(doc)["problems"]["items"] == [] and lens(doc)["problems"]["items"] == []


def test_the_implant_lens_waits_for_the_declarations_before_any_value_of_its_sources(tmp_path):
    """П-6, П-11: without the age of its studies no value of the CBCT or the scan is shown in any question of the lens -
    each source said `awaiting_clinician` as a whole (`needs_declarations`: the source waits, not only the findings
    that name a tooth - none held back and counted, which is the gate of a tooth's number alone); the parts not in v1
    said as such."""
    doc = synthetic.make_case(tmp_path / "case", ("cbct", "intraoral_scan"), clinical="stage_only")
    v = implants(doc)
    spec = {x["id"]: x for x in lenses.spec("implants")["questions"]}
    for x in v["questions"]:
        assert x["findings"] == [] and x["verdicts"] == [], x["id"]
        modalities = {src["modality"] for src in spec[x["id"]]["sources"] if "modality" in src}
        awaiting = [r for r in x["not_assessed"] if r["reason"] == "awaiting_clinician"]
        assert {r["study_key"] for r in awaiting} == {s["study_key"] for s in doc["studies"]
                                                      if s["modality"] in modalities}, x["id"]
        assert not [r for r in awaiting if "held" in r or "held_not_given" in r], x["id"]
        assert all(any(c.startswith("clinical_input.age_at_study.") for c in r["codes"]) for r in awaiting), x["id"]


def test_the_bracket_lens_waits_for_the_declarations_before_any_value_of_its_sources(tmp_path):
    """П-6, П-11: every source of the lens waits for its study's declarations (`needs_declarations`): without the age
    of its studies no value of a scan or a CBCT is shown in any question - not a tooth's, not a pair's, not a jaw's
    (the transverse table) - each source said `awaiting_clinician` with the declaration it waits for."""
    doc = synthetic.make_case(tmp_path / "case", ("cbct", "intraoral_scan"), clinical="stage_only")
    v = brackets(doc)
    spec = {x["id"]: x for x in lenses.spec("brackets")["questions"]}
    for x in v["questions"]:
        assert x["findings"] == [] and x["verdicts"] == [], x["id"]
        modalities = {src["modality"] for src in spec[x["id"]]["sources"] if "modality" in src}
        waiting = {r["study_key"] for r in x["not_assessed"] if r["reason"] == "awaiting_clinician"
                   and any(c.startswith("clinical_input.age_at_study.") for c in r["codes"])}
        assert waiting and waiting == {s["study_key"] for s in doc["studies"] if s["modality"] in modalities}, x["id"]
    assert len({s["modality"] for s in doc["studies"]} & {"cbct", "intraoral_scan"}) == 2


# ------------------------------------------------------------------------------ lens 5: prosthodontics (Д-222, Д-223)
def prosth(doc: dict) -> dict:
    v = lenses.view(doc, "prosthodontics")
    assert v["state"] == "shown", v
    return v


def test_the_prosthodontic_lens_gives_the_inputs_of_a_prosthesis_as_the_modules_give_them_or_says_why_not(full_case):
    """Д-222 (docs/lenses/prosthodontics.md): P-1 the defects - dental-ct's missing and absent teeth, its restorations
    (a crown by its tooth, an implant by its place, with its length and diameter), a site's state; dental-seg's
    edentulous state, Kennedy class, saddles, ridge, surveying, denture landmarks, vibrating line, restorations and
    objects -, which teeth could bear a prosthesis not in v1; P-2 the occlusal plane (dental-seg's planes, each crown
    tip's distance to its jaw's plane, the cephalogram's functional occlusal plane angles, the photo's cant); P-3 not in
    v1; P-4 the abutment teeth and roots (dental-ct's crown, root and bone values per tooth with their verdicts as they
    stand, its crowns, dental-seg's restorations); P-5 the preparations; P-6 the TMJ as lens 1 shows it and the target
    state not in v1. No prosthesis designed; no point a value; no draft problem."""
    v = prosth(full_case)
    assert [x["id"] for x in v["questions"]] == ["P-1", "P-2", "P-3", "P-4", "P-5", "P-6"]
    assert v["layers"] == ["teeth", "bone", "restorations"]
    by_id = {f["finding_id"]: f for f in full_case["findings"]}

    def quantities(x):
        return {by_id[i]["quantity"] for i in x["findings"] + x["verdicts"]}

    def codes(x):
        return {c for r in x["not_assessed"] for c in r["codes"]}

    p1, p2, p4, p5, p6 = (q(v, i) for i in ("P-1", "P-2", "P-4", "P-5", "P-6"))
    assert {"restoration:crown", "restoration:implant", "restoration:implant:length_mm", "restoration:implant:diameter_mm",
            "inventory:missing", "implant_site:state", "edentulous:state", "tooth:restoration"} <= quantities(p1)
    crown = next(by_id[i] for i in p1["findings"] if by_id[i]["quantity"] == "restoration:crown")
    assert crown["entity"]["kind"] == "tooth" and all(c.startswith("touches_tooth=") for c in crown["source_status"])
    assert {"edentulous.kennedy=not_applicable", "edentulous.vibrating_line=not_derivable_from_scan",
            "denture_landmarks=empty_list", "edentulous.surveying=not_requested"} <= codes(p1)
    # dental-seg's surveying `not_requested` is its own word - no option of its command asks for it -, said as the
    # module's, never as the platform's own omission (R5F-03)
    assert "edentulous.surveying=not_requested" in {c for r in p1["not_assessed"] if r["reason"] == "module_cannot"
                                                    for c in r["codes"]}
    assert not [r for x in v["questions"] for r in x["not_assessed"] if r["reason"] == "not_requested"]
    assert {"reason": "not_in_v1", "codes": ["abutments_not_named"]} in p1["not_assessed"]
    assert {"tooth:tip_to_occlusal_plane_mm", "measurement:SN_FOP", "measurement:FH_FOP", "measurement:PP_FOP",
            "measurement:MP_FOP", "parameter:smile.occlusal_cant.interpupillary"} <= quantities(p2)
    assert {"occlusal_plane_functional=null", "occlusal_plane_anatomical=null"} <= codes(p2)      # dental-seg's planes
    p3 = q(v, "P-3")
    assert p3["state"] == "not_assessed" and p3["findings"] == [] and [
        (r["reason"], r["codes"]) for r in p3["not_assessed"]] == [("not_in_v1", ["interalveolar_distance"])]
    assert {"tooth:root_in_bone_mm", "tooth:root_length_mm", "tooth:crown_root_ratio", "tooth:bone_support_pct",
            "tooth:n_roots", "tooth:verdict:short_root", "tooth:verdict:bone_loss", "restoration:crown",
            "tooth:restoration"} <= quantities(p4)
    assert "root_length_mm=restoration_covers_cej" in codes(p4)           # a crowned tooth's CEJ: dental-ct's reason
    assert quantities(p5) <= {"tooth:restoration", "tooth:preparation", "tooth:preparation_margin",
                              "tooth:insertion_axis", "tooth:undercut_map", "tooth:reduction_map"}
    assert any(c.startswith("preparation=") for c in codes(p5))
    assert {"disc_closed:category", "effusion:binary", "osseous:djd_category"} <= quantities(p6)
    assert {"reason": "not_in_v1", "codes": ["prosthesis_target_state"]} in p6["not_assessed"]
    assert v["problems"] == {"rules": "none_approved", "approved_shown": 0, "items": []}
    # no point, axis, margin or file a value (R5C-12): given or not, no coordinate, no volume, no centroid and no file in
    # any code of what the lens shows, nor anywhere in what it gives the page (a cephalogram's point=… codes name the
    # landmarks a measurement rests on)
    shown = [by_id[i] for x in v["questions"] for i in x["findings"] + x["verdicts"]]
    assert not [c for f in shown for c in f["source_status"] + f["evidence"]
                if re.search(r"\d\.\d+_", c) or "centroid" in c or c.startswith("volume") or ".ply" in c]
    assert not re.search(r"\[\s*-?\d+(\.\d+)?\s*,\s*-?\d|-?\d+\.\d+_+-?\d+\.\d+", json.dumps(v))


def test_the_prosthodontic_lens_holds_back_a_restoration_by_any_number_it_rests_on(full_case):
    """A crown by the tooth it sits on and the teeth it touches, a bridge by its abutments: a lens holds it back,
    counted, where dental-ct withholds or limits any of those numbers - never shown by them (RESTS_ON)."""
    ct = next(r for r in full_case["module_results"] if r["accepted"] and r["kind"] == "cbct_analysis")
    crown = next(f for f in full_case["findings"] if f["result_id"] == ct["result_id"]
                  and f["quantity"] == "restoration:crown" and f["entity"]["kind"] == "tooth")
    touched = sorted(int(c.split("=")[1]) for c in crown["source_status"] if c.startswith("touches_tooth="))
    other = next(t for t in touched if t != crown["entity"]["fdi"])          # a neighbour it touches, not its tooth
    doc = copy.deepcopy(full_case)
    next(r for r in doc["module_results"] if r["result_id"] == ct["result_id"])["observations"][
        "numbering_withheld"] = [other]
    for qid in ("P-1", "P-4"):
        x = q(prosth(doc), qid)
        by_id = {f["finding_id"]: f for f in doc["findings"]}
        seen = [by_id[i] for i in x["findings"] + x["verdicts"]] + [
            by_id[i] for r in x["not_assessed"] for i in r.get("findings") or []]
        assert crown["finding_id"] not in {f["finding_id"] for f in seen}, qid
        held = next(r for r in x["not_assessed"] if r["reason"] == "module_blocked")
        assert held["codes"][0] == f"numbering_withheld={other}", qid
    # an implant touching a tooth whose number dental-ct withholds is held back with its length and diameter: no
    # measurement points at what is held (R5F-13)
    doc = copy.deepcopy(full_case)
    teeth_codes = ["implant=1", "on_tooth=37", "touches_tooth=37"]
    for f in doc["findings"]:
        if f["result_id"] == ct["result_id"] and f["quantity"].startswith("restoration:implant"):
            f["source_status"] = teeth_codes + [c for c in f["source_status"] if c.startswith("basis=")]
    next(r for r in doc["module_results"] if r["result_id"] == ct["result_id"])["observations"]["numbering_withheld"] = [37]
    p1 = q(prosth(doc), "P-1")
    by_id = {f["finding_id"]: f for f in doc["findings"]}
    assert not [i for i in p1["findings"] if by_id[i]["quantity"].startswith("restoration:implant")]
    held = next(r for r in p1["not_assessed"] if r["reason"] == "module_blocked")
    assert held["codes"][0] == "numbering_withheld=37" and held["held"] >= 3
    # a bridge rests on the tooth it sits on and on its abutments, whichever teeth its ring touches: one whose abutment
    # dental-ct withholds is held back, though it names that number nowhere else
    doc = copy.deepcopy(full_case)
    bridge = dict(next(f for f in doc["findings"] if f["finding_id"] == crown["finding_id"]))
    for codes, gone in ((["bridge=1", "on_tooth=24", "abutment=24", "abutment=26"], 26),
                        (["bridge=1", "on_tooth=24", "abutment=26"], 24)):
        d = copy.deepcopy(doc)
        f = dict(bridge, finding_id="f-bridge-test", quantity="restoration:bridge", source_status=codes,
                 entity={"kind": "structure", "name": "restorations"})
        d["findings"].append(f)
        next(r for r in d["module_results"] if r["result_id"] == ct["result_id"])["observations"][
            "numbering_withheld"] = [gone]
        x = q(prosth(d), "P-1")
        assert "f-bridge-test" not in x["findings"] and any(
            r["reason"] == "module_blocked" and f"numbering_withheld={gone}" in r["codes"] for r in x["not_assessed"])
        d["module_results"][[r["result_id"] for r in d["module_results"]].index(ct["result_id"])]["observations"][
            "numbering_withheld"] = []
        assert "f-bridge-test" in q(prosth(d), "P-1")["findings"]


def test_the_prosthodontic_lens_reads_a_cephalograms_occlusal_plane_only_from_habitual_occlusion(full_case):
    """H15, Д-174: the functional occlusal plane's angles of a cephalogram whose study is not declared in habitual
    occlusion are held back and counted in P-2 - its other sources shown."""
    doc = copy.deepcopy(full_case)
    for st in doc["studies"]:
        if st["modality"] == "ceph":
            st["mandible_state"] = "unknown"
    x = q(prosth(doc), "P-2")
    by_id = {f["finding_id"]: f for f in doc["findings"]}
    assert not [i for i in x["findings"] + x["verdicts"] if by_id[i]["quantity"].startswith("measurement:")]
    gated = [r for r in x["not_assessed"] if r["reason"] == "mandible_state_not_habitual"]
    assert len(gated) == 1 and gated[0]["held"] == 4 and "findings" not in gated[0]
    assert [i for i in x["findings"] if by_id[i]["quantity"] == "tooth:tip_to_occlusal_plane_mm"]


def test_the_prosthodontic_lens_waits_for_the_declarations_before_any_value_of_its_sources(tmp_path):
    """П-6, П-11: without the age of its studies no value of the CBCT or the scans is shown in any question - each such
    source said `awaiting_clinician` as a whole (no tooth held and counted: the gate of a number alone)."""
    doc = synthetic.make_case(tmp_path / "case", ("cbct", "intraoral_scan"), clinical="stage_only")
    v = prosth(doc)
    spec = {x["id"]: x for x in lenses.spec("prosthodontics")["questions"]}
    for x in v["questions"]:
        assert x["findings"] == [] and x["verdicts"] == [], x["id"]
        modalities = {src["modality"] for src in spec[x["id"]]["sources"] if "modality" in src} & {"cbct", "intraoral_scan"}
        awaiting = [r for r in x["not_assessed"] if r["reason"] == "awaiting_clinician"]
        assert {r["study_key"] for r in awaiting} == {s["study_key"] for s in doc["studies"]
                                                      if s["modality"] in modalities}, x["id"]
        assert not [r for r in awaiting if "held" in r or "held_not_given" in r], x["id"]


def test_a_module_verdict_on_an_abutment_tooth_enters_the_prosthodontic_draft_list_once_as_its_module_gives_it(full_case):
    """Д-143, Д-166: enabled with approved thresholds, dental-ct's short root on a tooth is the module's condition - an
    item of P-4 while it holds (true), none when false; one verdict, one item."""
    doc, fid = _with_verdict(full_case, "tooth:verdict:short_root", state="enabled", codes=[])
    f = next(x for x in doc["findings"] if x["finding_id"] == fid)
    for value, enters in ((True, True), (False, False)):
        f["value"] = value
        p = prosth(doc)["problems"]
        assert (p["rules"], p["approved_shown"]) == ("approved", 1), value
        assert [(x["question"], x["finding_id"]) for x in p["items"]] == ([("P-4", fid)] if enters else []), value


def test_a_clinicians_entry_on_a_prosthodontic_question_enters_its_draft_list_end_to_end(ct_case):
    """An entry on a question of the prosthodontic lens - taken by the review layer on the results the question rests
    on, held by the case document, shown in this lens's draft list with its question and in no other lens's; a question
    the lens does not have refused."""
    from phantom_cases import CLINICIAN
    from dentalcase import manifest, review

    case_dir, doc = ct_case
    p4 = {"lens": "prosthodontics", "question": "P-4"}
    assert review.basis(doc, "lens_entry", p4) == sorted(
        r["sha256"] for r in doc["module_results"] if r["accepted"] and r["kind"] in ("cbct_analysis",
                                                                                   "scan_segmentation"))
    for bad in ({"lens": "prosthodontics", "question": "P-9"}, {"lens": "prosthodontics", "question": "I-1"}):
        with pytest.raises(review.DecisionRefused, match="unknown_subject"):
            review.decide(case_dir, doc, CLINICIAN, "lens_entry", bad, "entry", "a note")
    review.decide(case_dir, doc, CLINICIAN, "lens_entry", p4, "entry", "опори 14 і 16 - перевірити кістку")
    doc = manifest.refresh(case_dir)
    assert case.problems(doc) == []
    assert prosth(doc)["problems"] == {"rules": "none_approved", "approved_shown": 0, "items": [
        {"source": "clinician", "decision_id": "d1", "question": "P-4", "note": "опори 14 і 16 - перевірити кістку",
         "by": "clinician", "state": "applied", "withheld": [], "blocked": []}]}
    assert implants(doc)["problems"]["items"] == [] and lens(doc)["problems"]["items"] == []


# the quantities the inventory question (O-16) reads by its code, not by a source's patterns (lenses._inventory)
INVENTORY_READS = {("dental-ct", "cbct_analysis"): {"inventory:missing", "inventory:third_molar_absent",
                                                    "inventory:unnumbered_teeth_left"},
                   ("dental-seg", "scan_segmentation"): {"tooth:unnumbered", "edentulous:state"}}


def test_each_row_of_the_findings_contract_names_every_question_that_reads_it_and_no_other():
    """The contract's `lens` of each row (findings.yaml: «the lens questions it answers») is the questions whose sources
    read it - by the lenses' own matching of a pattern - and no other: lens 5's self-check found the column short of
    lens 1's soft tissue measurements (O-14) and of lens 3's B-1 (a tooth without a number, an arch without teeth)."""
    rows = [(k["module"], k["kind"], r) for k in FD.contract()["kinds"] for r in k["quantities"]]
    want: dict = {}
    for lens_id in lenses.LENS_IDS:
        for x in lenses.spec(lens_id)["questions"]:
            for src in x.get("sources", []):
                for m, kind, r in rows:
                    if (m, kind) == (src.get("module"), src.get("kind")) and any(
                            fnmatch.fnmatchcase(r["pattern"], p) or fnmatch.fnmatchcase(p, r["pattern"])
                            for p in src["patterns"]):
                        want.setdefault((m, kind, r["pattern"]), set()).add(x["id"])
            if x.get("inventory"):
                for (m, kind), quantities in INVENTORY_READS.items():
                    for quantity in quantities:
                        want.setdefault((m, kind, quantity), set()).add(x["id"])
    # the inventory's reads as its code names them (each quantity, quoted, in lenses._inventory - dental-ct's absences
    # through the lenses' own list of them)
    code = inspect.getsource(lenses._inventory)
    assert "ABSENCES" in code and set(lenses.ABSENCES) <= INVENTORY_READS[("dental-ct", "cbct_analysis")]
    assert all(f'"{quantity}"' in code for qs in INVENTORY_READS.values() for quantity in qs
               if quantity not in lenses.ABSENCES)
    wrong = [(m, r["pattern"], sorted(r["lens"]), sorted(want.get((m, kind, r["pattern"]), set())))
             for m, kind, r in rows if set(r["lens"]) != want.get((m, kind, r["pattern"]), set())]
    assert wrong == []


def test_the_prosthodontic_lens_holds_an_absence_with_the_numbering_of_its_segment(germ):
    """R5F-01 (Д-168): the germ phantom - dental-ct withholds the numbers of the lower right segment and says 46
    missing and 48 absent there, 34, 35 and 36 missing in the lower left, 18 and 28 absent: P-1 shows those of the
    segments it numbers and holds back, counted, those of the segment whose numbering it withholds - as O-16 does -,
    beside the site of the same 46 it holds back (Д-215)."""
    _, doc = germ
    p1 = q(prosth(doc), "P-1")
    ct = next(r for r in doc["module_results"] if r["accepted"] and r["kind"] == "cbct_analysis")
    withheld = set(ct["observations"]["numbering_withheld"])
    by_id = {f["finding_id"]: f for f in doc["findings"]}
    absent = ("inventory:missing", "inventory:third_molar_absent")      # named here, never through the lens's list
    absences = [f for f in doc["findings"] if f["result_id"] == ct["result_id"] and f["quantity"] in absent
                and f["value"] is True]
    shown = {by_id[i]["entity"]["fdi"] for i in p1["findings"] if by_id[i]["quantity"] in absent}
    assert {t // 10 for t in withheld} == {4} and {46, 48} <= {f["entity"]["fdi"] for f in absences}
    assert shown == {f["entity"]["fdi"] for f in absences if f["entity"]["fdi"] // 10 != 4} >= {18, 28, 34, 35, 36}
    held = next(r for r in p1["not_assessed"] if r["reason"] == "module_blocked")
    assert held["codes"][:len(withheld)] == [f"numbering_withheld={t}" for t in sorted(withheld)]
    # the absences of the segment are counted with the site of 46 and every other value of a withheld number
    gone = [f for f in doc["findings"] if f["result_id"] == ct["result_id"] and _in_p1(f) and (
        f["entity"].get("fdi") in withheld or f["entity"].get("fdi", 0) // 10 == 4 and (
            f["quantity"] in absent or f["quantity"].startswith("implant_site")))]
    assert counted(held, gone)


def _in_p1(f: dict) -> bool:
    src = lenses.spec("prosthodontics")["questions"][0]["sources"][0]
    return f["entity"]["kind"] == "tooth" and any(fnmatch.fnmatchcase(f["quantity"], p) for p in src["patterns"])


def test_a_value_dental_ct_measured_against_the_opposing_jaws_plane_waits_for_habitual_occlusion(tmp_path):
    """R5F-06 (H15), RC7C-01: on dental-ct's own analysis whose lower jaw, 37 and 38 alone, has too few teeth for a
    plane of its own (`dental-ct/borrowed`), it measures them against the upper jaw's plane and marks the values
    `dependency:frame_lower` - they rest on where the mandible was in that CBCT: every lens holds them back, counted,
    from a study not declared in habitual occlusion (the angles of O-8, B-1 and I-2, the crown tip's distance and the
    root length of P-2 and P-4), and shows them, marked, from one that is."""
    doc = ct_case_with(tmp_path, lambda a: None, source="dental-ct/borrowed/analysis.json")
    ct = _ct_result(doc)
    asked = {("orthodontics", "O-8"): "tooth:angulation_deg", ("brackets", "B-1"): "tooth:angulation_deg",
             ("implants", "I-2"): "tooth:angulation_deg", ("prosthodontics", "P-2"): "tooth:tip_to_occlusal_plane_mm",
             ("prosthodontics", "P-4"): "tooth:root_length_mm"}
    marked = {f["finding_id"]: f["entity"]["fdi"] for f in doc["findings"] if f["result_id"] == ct["result_id"]
              and f["entity"]["kind"] == "tooth" and f["quantity"] in asked.values() and f["value"] is not None
              and f"limited.{f['quantity'].split(':')[1]}=dependency:frame_lower" in f["source_status"]}
    assert sorted(marked.values()) == [37, 37, 37, 38, 38, 38]
    study = next(s for s in doc["studies"] if s["study_key"] == ct["study_key"])
    for state in ("unknown", "habitual_occlusion"):
        study["mandible_state"] = state
        for (lens_id, qid), quantity in asked.items():
            x = q(lenses.view(doc, lens_id), qid)
            ids = {i for i in x["findings"] + x["verdicts"]} & set(marked)
            gated = [r for r in x["not_assessed"] if r["reason"] == "mandible_state_not_habitual"
                     and r["study_key"] == ct["study_key"]]
            if state == "unknown":
                assert not ids and len(gated) == 1 and gated[0]["codes"] == [
                    "mandible_state=unknown", "frame_borrowed=lower"], (lens_id, qid)
                assert gated[0]["held"] >= 1 and "findings" not in gated[0], (lens_id, qid)
            else:
                assert ids and not gated, (lens_id, qid)


def test_every_pattern_of_a_lens_reads_some_row_of_the_findings_contract():
    """R5F-16: the converse of the contract's `lens` column - a lens's pattern that names no row of its module's kind
    (a typo) would read nothing and say nothing of it."""
    rows = {(k["module"], k["kind"]): [r["pattern"] for r in k["quantities"]] for k in FD.contract()["kinds"]}
    dangling = [(lens_id, x["id"], p) for lens_id in lenses.LENS_IDS for x in lenses.spec(lens_id)["questions"]
                for src in x.get("sources", []) if "module" in src for p in src["patterns"]
                if not any(fnmatch.fnmatchcase(r, p) or fnmatch.fnmatchcase(p, r)
                           for r in rows.get((src["module"], src["kind"]), []))]
    assert dangling == []


def _ct_result(doc: dict) -> dict:
    return next(r for r in doc["module_results"] if r["accepted"] and r["kind"] == "cbct_analysis")


def _mark_tooth(doc: dict, rid: str, fdi: int, mark: str) -> None:
    """dental-ct's mark on a tooth's record as the extractor carries it: on each of the tooth's own values (`tooth:*`,
    the per-tooth table) - never on another table's findings that name the tooth."""
    for f in doc["findings"]:
        if f["result_id"] == rid and f["entity"]["kind"] == "tooth" and f["entity"]["fdi"] == fdi \
                and f["quantity"].startswith("tooth:"):
            f["source_status"] = f["source_status"] + [mark]


def _anywhere(x: dict) -> set:
    """Every finding a question points at: shown, with a verdict, or said as not given."""
    return set(x["findings"] + x["verdicts"] + [i for r in x["not_assessed"] for i in r.get("findings") or []])


def test_a_number_dental_ct_marks_holds_what_rests_on_it_in_every_question(full_case):
    """RC5F-02, RC5G-01: a tooth dental-ct's numbering check marks holds back, counted, whatever names it in any
    question, whichever table it is of - P-1's crown on 16 and the crown touching 17, O-12's widths between 16 and 26
    and 16's own molar inclination, O-11's and S-3's class, depth and angle of 38 measured against 37 (Д-205, Д-258) -,
    as P-4 and O-8 hold
    the tooth's own values: as the adapter writes it (the mark on the tooth's values and the tooth in the result's
    `numbering_withheld`), by the list alone, and by the marks alone - a stored document whose findings and
    observations disagree, read a second time (`_marked_numbers`)."""
    rid = _ct_result(full_case)["result_id"]
    by_id = {f["finding_id"]: f for f in full_case["findings"]}
    crown = next(f for f in full_case["findings"] if f["result_id"] == rid and f["quantity"] == "restoration:crown"
                 and f["entity"]["kind"] == "tooth")
    widths = [f["finding_id"] for f in full_case["findings"] if f["result_id"] == rid
              and f["quantity"].startswith("transverse:") and ("molar=16" in f["source_status"]
                                                               or f["entity"].get("fdi") == 16)]
    eruption = [f["finding_id"] for f in full_case["findings"] if f["result_id"] == rid
                and "measured_against=37" in f["source_status"]]
    # (its class, its depth and - lens 7, Д-258 - its angle)
    assert crown["entity"]["fdi"] == 16 and len(widths) == 4 and len(eruption) == 3
    for fdi, asked in ((16, (("prosthodontics", "P-1", [crown["finding_id"]]), ("orthodontics", "O-12", widths))),
                       (17, (("prosthodontics", "P-1", [crown["finding_id"]]),)),
                       (37, (("orthodontics", "O-11", eruption), ("surgery", "S-3", eruption)))):
        for marks, listed in ((True, True), (False, True), (True, False)):
            doc = copy.deepcopy(full_case)
            if marks:
                _mark_tooth(doc, rid, fdi, "limited.numbering=qa_limited:numbering_check")
            if listed:
                next(r for r in doc["module_results"] if r["result_id"] == rid)["observations"][
                    "numbering_withheld"] = [fdi]
            for lens_id, qid, ids in asked:
                x = q(lenses.view(doc, lens_id), qid)
                assert not set(ids) & _anywhere(x), (fdi, marks, listed, qid)
                held = [r for r in x["not_assessed"] if r["reason"] == "module_blocked"]
                assert held and f"numbering_withheld={fdi}" in held[0]["codes"], (fdi, marks, listed, qid)
        # unmarked, every one of them stands
        for lens_id, qid, ids in asked:
            assert set(ids) <= _anywhere(q(lenses.view(full_case, lens_id), qid)), (fdi, qid)


def test_an_absence_waits_in_every_question_for_a_jaw_a_numbering_check_marks_or_left_partly_unnumbered(full_case):
    """RC5F-01 (Д-168, Д-215, Д-220): dental-ct says 36 and 46 missing and 48 absent in the lower jaw, 18 and 28 absent
    in the upper. Where a numbering check marks a lower tooth (31: it may stand in the other quadrant), or dental-ct
    left lower teeth without numbers, the lower absences rest on that numbering: P-1 and O-16 alike hold them back,
    counted, with the jaw or the label said - the upper ones stand; and a restoration of a jaw left partly unnumbered
    with them (RC5F-06: its ring counts numbered teeth alone)."""
    ct = _ct_result(full_case)
    rid = ct["result_id"]
    lower = {36, 46, 48}

    def absences(x, inventory=False):
        if inventory:
            return {r["fdi"] for r in x["inventory"]["teeth"] if r["result_id"] == rid and r["state"] != "present"
                    and r["fdi"] is not None}
        by_id = {f["finding_id"]: f for f in doc["findings"]}
        return {by_id[i]["entity"]["fdi"] for i in x["findings"]
                if by_id[i]["quantity"] in ("inventory:missing", "inventory:third_molar_absent")}

    doc = full_case
    assert absences(q(prosth(doc), "P-1")) == absences(q(lens(doc), "O-16"), True) == lower | {18, 28}
    # (a) a numbering check marks 31
    doc = copy.deepcopy(full_case)
    _mark_tooth(doc, rid, 31, "limited.numbering=qa_limited:numbering_check")
    p1, o16 = q(prosth(doc), "P-1"), q(lens(doc), "O-16")
    assert absences(p1) == absences(o16, True) == {18, 28}
    for x in (p1, o16):
        held = next(r for r in x["not_assessed"] if r["reason"] == "module_blocked")
        assert "numbering_checked_jaw=lower" in held["codes"] and "numbering_withheld=31" in held["codes"], x["id"]
    assert next(r for r in o16["not_assessed"] if r["reason"] == "module_blocked")["held"] == len(lower) + 1   # 31 too
    # (b) the lower teeth left partly unnumbered; the upper teeth: the crown on 16 is held with the label
    for jaw, held_absences, crown_held in (("lower", lower, False), ("upper", {18, 28}, True)):
        doc = copy.deepcopy(full_case)
        label = dict(next(f for f in doc["findings"] if f["result_id"] == rid and f["quantity"] == "inventory:missing"),
                     finding_id=f"f-unnumbered-{jaw}", quantity="inventory:unnumbered_teeth_left",
                     entity={"kind": "jaw", "jaw": jaw}, value=True, source_status=[f"label={jaw}_teeth"])
        doc["findings"].append(label)
        p1, o16 = q(prosth(doc), "P-1"), q(lens(doc), "O-16")
        assert absences(p1) == absences(o16, True) == (lower | {18, 28}) - held_absences, jaw
        for x in (p1, o16):
            held = next(r for r in x["not_assessed"] if r["reason"] == "module_blocked")
            assert f"unnumbered_teeth_left={jaw}_teeth" in held["codes"], (jaw, x["id"])
        assert next(r for r in o16["not_assessed"] if r["reason"] == "module_blocked")["held"] == len(held_absences)
        assert label["finding_id"] in p1["findings"]                       # the label itself is said
        by_id = {f["finding_id"]: f for f in doc["findings"]}
        crowns = [i for i in p1["findings"] if by_id[i]["quantity"] == "restoration:crown"
                  and by_id[i]["entity"]["kind"] == "tooth"]
        assert (crowns == []) == crown_held, jaw


def test_a_jaw_whose_plane_dental_ct_borrows_waits_for_habitual_occlusion_whatever_it_marks(tmp_path):
    """RC5F-03 (Д-226), RC7C-01: on dental-ct's own analysis whose lower jaw, 37 and 38 alone, borrows the upper's plane
    (`dental-ct/borrowed`): it flags each tooth of it (`frame_borrowed`, carried on the tooth's values) and marks only
    some of what it computes from that plane - the root in bone, the verdicts on its values, root proximity and a root's
    distance below the crest go unmarked. From a CBCT not declared in habitual occlusion every value of that jaw is held
    back, counted - but what dental-ct takes from its segmentation alone (the roots counted, the axis, the crown tip, a
    structure's distance at the apex: `FRAME_FREE`) -, an enabled verdict on it never in the draft list; from one that
    is, all stand. Too few teeth for a plane are too few for dental-ct's inventory: the borrowing jaw's missing teeth are
    said not assessed, no absence of it shown - the upper jaw's absences stand."""
    doc = ct_case_with(tmp_path, lambda a: None, source="dental-ct/borrowed/analysis.json")
    ct = _ct_result(doc)
    rid = ct["result_id"]
    by_id = {f["finding_id"]: f for f in doc["findings"]}

    def of(quantity, fdi=None, kind="tooth"):
        return [f["finding_id"] for f in doc["findings"] if f["result_id"] == rid and f["quantity"] == quantity
                and (fdi is None or f["entity"].get("fdi") == fdi) and f["entity"]["kind"] == kind]

    in_bone = by_id[of("tooth:root_in_bone_mm", 37)[0]]
    assert in_bone["value"] is not None and "frame_borrowed=lower" in in_bone["source_status"]
    assert not [c for c in in_bone["source_status"] if c.startswith("limited.root_in_bone_mm=")]   # unmarked
    waits = {("prosthodontics", "P-4"): of("tooth:root_in_bone_mm", 37) + of("tooth:verdict:short_root", 37),
             ("orthodontics", "O-8"): of("tooth:verdict:short_root", 37),
             ("brackets", "B-2"): [i for i in of("root_proximity:min_root_distance_mm", kind="tooth_pair")
                                   if by_id[i]["entity"]["fdi"] // 10 in (3, 4)],
             ("implants", "I-2"): [i for i in of("root_to_canal:min_root_distance_mm") if by_id[i]["value"] is not None]}
    absent = [f["finding_id"] for f in doc["findings"] if f["result_id"] == rid
              and f["quantity"] in ("inventory:missing", "inventory:third_molar_absent") and f["value"] is True]
    assert sorted(by_id[i]["entity"]["fdi"] for i in absent) == [18, 26, 28]
    stands = {("prosthodontics", "P-4"): of("tooth:n_roots", 37),
              ("prosthodontics", "P-1"): absent,
              # the axis and the crown tip (its raw geometry) and a root apex's distance to the canal (its structure's
              # distance at the apex) are its segmentation's own (RC5G-05)
              ("brackets", "B-1"): of("tooth:axis", 37) + of("tooth:crown_tip", 37),
              ("implants", "I-2"): [i for i in of("root_to_canal:apex_distance_mm") if by_id[i]["value"] is not None],
              # the other jaw is no borrowed jaw
              ("orthodontics", "O-8"): of("tooth:angulation_deg", 13)}
    assert all(waits.values()) and all(stands.values())
    study = next(s for s in doc["studies"] if s["study_key"] == ct["study_key"])
    for state in ("unknown", "habitual_occlusion"):
        study["mandible_state"] = state
        for (lens_id, qid), ids in waits.items():
            x = q(lenses.view(doc, lens_id), qid)
            gated = [r for r in x["not_assessed"] if r["reason"] == "mandible_state_not_habitual"
                     and r["study_key"] == ct["study_key"]]
            if state == "unknown":
                assert not set(ids) & _anywhere(x) and gated and "frame_borrowed=lower" in gated[0]["codes"], qid
            else:
                assert set(ids) <= _anywhere(x) and not gated, qid
        for (lens_id, qid), ids in stands.items():
            assert set(ids) <= _anywhere(q(lenses.view(doc, lens_id), qid)), (state, qid)
        # the borrowing jaw's absences: dental-ct lists none - its missing teeth said not assessed
        p1 = q(prosth(doc), "P-1")
        assert {c for r in p1["not_assessed"] for c in r["codes"]} >= {"jaw=lower", "missing_lower=dependency:teeth_lower"}
    # an enabled verdict on a held value is no item of the draft list
    study["mandible_state"] = "unknown"
    verdict = by_id[of("tooth:verdict:short_root", 37)[0]]
    verdict["value"], verdict["verdicts"] = True, [{"name": "short_root", "state": "enabled", "codes": [], "values": {},
                                                     "text": []}]
    for lens_id in ("orthodontics", "prosthodontics"):
        items = lenses.view(doc, lens_id)["problems"]["items"]
        assert verdict["finding_id"] not in {x.get("finding_id") for x in items}, lens_id


def test_a_restoration_of_a_jaw_whose_plane_dental_ct_borrows_stands_as_its_segmentation_gives_it(full_case):
    """RC5G-02 (b), RC5G-05: the upper jaw flagged as dental-ct flags a borrowed plane, from a CBCT not declared in
    habitual occlusion: 16's angulation, root in bone and root's distance to the sinus wait for the mandible state; the
    crown on 16 - a restoration its segmentation gives - stands in P-1 and P-4, its axis and crown tip in B-1, its apex's
    distance to the sinus (the structure's distance sampled at the apex) in I-2. The flag is planted on the whole
    phantom (RC7C-01): no run of dental-ct gives a crown in a jaw that borrows its plane - its dentition check counts the
    crowned tooth's object, its crown apart, a germ, and the result is blocked without an age (its phantom with 16,
    crowned, and 17 alone in the upper jaw, tried); the hold rests on the flag alone."""
    rid = _ct_result(full_case)["result_id"]
    doc = copy.deepcopy(full_case)
    for f in doc["findings"]:
        if f["result_id"] == rid and f["entity"]["kind"] == "tooth" and f["entity"]["fdi"] // 10 in (1, 2) \
                and f["quantity"].startswith("tooth:"):
            f["source_status"] = f["source_status"] + ["frame_borrowed=upper"]
    of = {(f["quantity"], f["entity"].get("fdi")): f["finding_id"] for f in doc["findings"] if f["result_id"] == rid
          and f["entity"]["kind"] == "tooth"}
    crown = of[("restoration:crown", 16)]
    assert next(s for s in doc["studies"] if s["study_key"] == _ct_result(doc)["study_key"])["mandible_state"] == \
        "unknown"
    p4 = q(prosth(doc), "P-4")
    assert crown in q(prosth(doc), "P-1")["findings"] and crown in p4["findings"]
    assert {of[("tooth:axis", 16)], of[("tooth:crown_tip", 16)]} <= set(
        q(lenses.view(doc, "brackets"), "B-1")["findings"])
    gated = [r for r in p4["not_assessed"] if r["reason"] == "mandible_state_not_habitual"]
    assert of[("tooth:root_in_bone_mm", 16)] not in _anywhere(p4) and gated and "frame_borrowed=upper" in gated[0][
        "codes"]
    assert of[("tooth:angulation_deg", 16)] not in _anywhere(q(lens(doc), "O-8"))
    i2 = q(lenses.view(doc, "implants"), "I-2")
    assert of[("root_to_sinus:apex_distance_mm", 16)] in i2["findings"]
    assert of[("root_to_sinus:min_root_distance_mm", 16)] not in _anywhere(i2)


def test_a_planner_file_waits_for_habitual_occlusion_with_its_analysis_jaw_and_places_no_tooth_it_holds(fused_case):
    """RC5G-02 (c), RC5G-04, RC5G-05: a planner file in a scan's frame says no plane of its own - its study's analysis
    flags the lower jaw's plane as borrowed (the planner's own values unmarked): from a CBCT not declared in habitual
    occlusion A-3 holds its lower teeth's values but the segmentation's own (the axis, the roots counted, the apex),
    and A-4 an envelope level of 31 - and no tooth whose every value it holds is placed or linked (its registration,
    marks and move never named); from one that is, they stand, placed. The flag is planted on the analysis of the whole
    phantom (RC7C-01): a jaw that borrows its plane has at most two teeth, and no scan of such a phantom is made for a
    planner file to be registered with; the hold rests on the flag alone."""
    doc = fused_case
    planners = [r for r in doc["module_results"] if r["accepted"] and r["kind"] == "cbct_planner_scan_frame"]
    g = next(g for g in doc["registrations"] if g["jaw"] == "lower"
             and g["pairing"]["scan_frame_result"] in {r["result_id"] for r in planners})
    confirm(doc, g)
    planner = g["pairing"]["scan_frame_result"]
    study_key = next(r for r in planners if r["result_id"] == planner)["study_key"]
    analysis = next(r for r in doc["module_results"] if r["accepted"] and r["kind"] == "cbct_analysis"
                    and r["study_key"] == study_key)
    for f in doc["findings"]:
        if f["result_id"] == analysis["result_id"] and f["entity"]["kind"] == "tooth" \
                and f["entity"]["fdi"] // 10 in (3, 4) and f["quantity"].startswith("tooth:"):
            f["source_status"] = f["source_status"] + ["frame_borrowed=lower"]
    assert not [f for f in doc["findings"] if f["result_id"] == planner and any(
        c.startswith("frame_borrowed=") or "dependency:frame_" in c for c in f["source_status"])]
    # one envelope level of 31 given, as a planner file holding one would give it
    level = next(f for f in doc["findings"] if f["result_id"] == planner and f["quantity"].startswith("envelope:")
                 and f["entity"].get("fdi") == 31)
    level["value"] = 1.2
    study = next(s for s in doc["studies"] if s["study_key"] == study_key)
    for state in ("unknown", "habitual_occlusion"):
        study["mandible_state"] = state
        v = aligners(doc)
        by_id = {f["finding_id"]: f for f in doc["findings"]}
        a3, a4 = q(v, "A-3"), q(v, "A-4")
        shown = {by_id[i]["quantity"] for i in a3["findings"] if by_id[i]["result_id"] == planner}
        if state == "unknown":
            assert shown == {"tooth:axis", "tooth:n_roots", "tooth:apex"}, shown
            assert level["finding_id"] not in a4["findings"] and a4["placements"] == [] and a4["links"] == []
            gated = [r for r in a4["not_assessed"] if r["reason"] == "mandible_state_not_habitual"]
            assert gated and "frame_borrowed=lower" in gated[0]["codes"] and gated[0]["held"] >= 1
        else:
            assert {"tooth:root_length_mm", "tooth:root", "tooth:cej"} <= shown
            assert level["finding_id"] in a4["findings"] and {x["fdi"] for x in a4["placements"]} == {31}
        # every tooth placed in A-3 has a value of it shown there
        assert {x["fdi"] for x in a3["placements"]} == {by_id[i]["entity"]["fdi"] for i in a3["findings"]
                                                         if by_id[i]["result_id"] == planner}, state


def test_a_crowned_teeths_values_wait_with_the_crown_dental_ct_gives_them(full_case):
    """RC5G-06: dental-ct leaves 16's values from the CEJ out because its crown covers it (`restoration_covers_cej`).
    Where P-4 holds that crown - a tooth its ring touches marked (17), or the upper teeth left partly unnumbered - it
    holds those values with it, counted: never «a crown covers 16's CEJ» beside a crown held back. A bridge on 16 as
    its abutment (dental-ct's pipeline measures a bridge's abutments as crowned) alike."""
    rid = _ct_result(full_case)["result_id"]
    covered = [f["finding_id"] for f in full_case["findings"] if f["result_id"] == rid
               and f["entity"].get("fdi") == 16 and f["quantity"].startswith("tooth:")
               and any(c.endswith("=restoration_covers_cej") for c in full_case["null_reasons"].get(
                   f"/findings/{full_case['findings'].index(f)}/value", {}).get("codes", []))]
    assert covered
    assert set(covered) <= _anywhere(q(prosth(full_case), "P-4"))
    root_in_bone = next(f["finding_id"] for f in full_case["findings"] if f["result_id"] == rid
                        and f["entity"].get("fdi") == 16 and f["quantity"] == "tooth:root_in_bone_mm")
    for change in ("marked", "unnumbered", "bridge"):
        doc = copy.deepcopy(full_case)
        if change == "bridge":
            # the crown read as a bridge whose abutment is 16, touching 17 - and 17 marked
            crown = next(f for f in doc["findings"] if f["result_id"] == rid and f["quantity"] == "restoration:crown")
            crown.update(quantity="restoration:bridge", entity={"kind": "structure", "name": "restorations"},
                         source_status=["bridge=1", "on_tooth=16", "abutment=16", "touches_tooth=15",
                                        "touches_tooth=17"])
            _mark_tooth(doc, rid, 17, "limited.numbering=qa_limited:numbering_check")
            next(r for r in doc["module_results"] if r["result_id"] == rid)["observations"]["numbering_withheld"] = [17]
            assert crown["finding_id"] not in _anywhere(q(prosth(doc), "P-4"))
        elif change == "marked":
            _mark_tooth(doc, rid, 17, "limited.numbering=qa_limited:numbering_check")
            next(r for r in doc["module_results"] if r["result_id"] == rid)["observations"]["numbering_withheld"] = [17]
        else:
            doc["findings"].append(dict(next(f for f in doc["findings"] if f["result_id"] == rid
                                             and f["quantity"] == "inventory:missing"),
                                        finding_id="f-unnumbered-upper", quantity="inventory:unnumbered_teeth_left",
                                        entity={"kind": "jaw", "jaw": "upper"}, value=True,
                                        source_status=["label=upper_teeth"]))
        p4 = q(prosth(doc), "P-4")
        assert not set(covered) & _anywhere(p4), change
        assert not [c for r in p4["not_assessed"] if r["reason"] != "module_blocked" for c in r["codes"]
                    if c.endswith("=restoration_covers_cej")], change
        # counted with the restoration: the values given and those not given apart (RC5B-01)
        held = next(r for r in p4["not_assessed"] if r["reason"] == "module_blocked")
        assert held.get("held_not_given", 0) >= len(covered), (change, held)
        # the tooth's other values stand: only what says the restoration goes with it
        assert root_in_bone in p4["findings"], change
        # in every question that reads them: lens 6's root lengths (E-6) too
        e6 = q(lenses.view(doc, "endodontics"), "E-6")
        assert not set(covered) & _anywhere(e6), change
        assert not [c for r in e6["not_assessed"] if r["reason"] != "module_blocked" for c in r["codes"]
                    if c.endswith("=restoration_covers_cej")], change
        in_e6 = [i for i in covered if next(f for f in doc["findings"] if f["finding_id"] == i)["quantity"]
                 == "tooth:root_length_mm"]
        held = next(r for r in e6["not_assessed"] if r["reason"] == "module_blocked")
        assert in_e6 and held.get("held_not_given", 0) >= len(in_e6), (change, held)


def test_a_planner_files_crowned_tooth_waits_with_the_crown_in_a_question_that_reads_no_restoration(fused_case):
    """RC5G-06 in every question: a planner file copies dental-ct's marks on a crowned tooth (`limited.cej=
    restoration_covers_cej`). A-3 reads no restoration, yet where a number holds the crown on 31 - a tooth its ring
    touches marked (32) - or a label does (the lower teeth left partly unnumbered), it holds 31's CEJ with it, counted,
    said with what holds it; the tooth's other values stand, and it stays placed. With nothing held the CEJ stands, its
    mark said."""
    planners = [r for r in fused_case["module_results"] if r["accepted"] and r["kind"] == "cbct_planner_scan_frame"]
    g = next(g for g in fused_case["registrations"] if g["jaw"] == "lower"
             and g["pairing"]["scan_frame_result"] in {r["result_id"] for r in planners})
    planner = g["pairing"]["scan_frame_result"]
    for hold in (None, "marked", "label"):
        doc = copy.deepcopy(fused_case)
        confirm(doc, next(x for x in doc["registrations"] if x["registration_id"] == g["registration_id"]))
        analysis = next(r for r in doc["module_results"] if r["accepted"] and r["kind"] == "cbct_analysis")
        seed = next(f for f in doc["findings"] if f["result_id"] == analysis["result_id"]
                    and f["entity"]["kind"] == "tooth")
        doc["findings"].append(dict(copy.deepcopy(seed), finding_id="f-crown-31", quantity="restoration:crown",
                                    entity={"kind": "tooth", "fdi": 31, "namespace": "dental-ct"}, value=True,
                                    unit=None, uncertainty=[], verdicts=[], evidence=[],
                                    source_status=["touches_tooth=31", "touches_tooth=32", "touches_tooth=41"]))
        of = {f["quantity"]: f for f in doc["findings"] if f["result_id"] == planner and f["entity"].get("fdi") == 31}
        of["tooth:cej"]["source_status"] = of["tooth:cej"]["source_status"] + ["limited.cej=restoration_covers_cej"]
        if hold == "marked":
            _mark_tooth(doc, analysis["result_id"], 32, "limited.numbering=qa_limited:numbering_check")
            analysis["observations"]["numbering_withheld"] = [32]
        elif hold == "label":
            label = next(f for f in doc["findings"] if f["result_id"] == analysis["result_id"]
                         and f["quantity"] == "inventory:missing")
            doc["findings"].append(dict(copy.deepcopy(label), finding_id="f-unnumbered-lower",
                                        quantity="inventory:unnumbered_teeth_left",
                                        entity={"kind": "jaw", "jaw": "lower"}, value=True,
                                        source_status=["label=lower_teeth"]))
        a3 = q(aligners(doc), "A-3")
        assert of["tooth:axis"]["finding_id"] in a3["findings"], hold
        assert 31 in {x["fdi"] for x in a3["placements"]}, hold
        if hold is None:
            assert of["tooth:cej"]["finding_id"] in a3["findings"]
            continue
        assert of["tooth:cej"]["finding_id"] not in _anywhere(a3), hold
        held = next(r for r in a3["not_assessed"] if r["reason"] == "module_blocked"
                    and r.get("study_key") == analysis["study_key"])
        assert held["held"] >= 1, (hold, held)
        assert ("numbering_withheld=32" if hold == "marked" else "unnumbered_teeth_left=lower_teeth") in held["codes"], \
            (hold, held)
        if hold == "marked":
            assert 32 not in {x["fdi"] for x in a3["placements"]}



# --------------------------------------------------------------- lens 6: endodontics and restorative (Д-235, Д-236)
def endo(doc: dict) -> dict:
    v = lenses.view(doc, "endodontics")
    assert v["state"] == "shown", v
    return v


def pulp_case(tmp_path: Path, mode: str, edit=None) -> dict:
    """A CBCT case whose analysis is dental-ct's own on its phantom with the pulp labelled (the fixture
    `dental-ct/pulp/<mode>/analysis.json`, laid out in the place of the small field of view's: an analysis alone) -
    with `edit`, changed first as dental-ct's own code writes what it adds (its analysis, read by the platform's
    extraction as any)."""
    fx = tmp_path / f"fixtures_{mode}"
    shutil.copytree(MODULE_FIXTURES, fx)
    analysis = json.loads((MODULE_FIXTURES / f"dental-ct/pulp/{mode}/analysis.json").read_text(encoding="utf-8"))
    if edit is not None:
        edit(analysis)
    (fx / "dental-ct/small_field/analysis.json").write_text(json.dumps(analysis, indent=1), encoding="utf-8")
    doc = synthetic.make_case(tmp_path / f"case_{mode}", ("cbct",), fixtures=fx, ct="small_field")
    assert _ct_result(doc)["mode"] == mode
    return doc


def test_the_endodontic_lens_gives_the_inputs_of_a_tooths_treatment_as_the_modules_give_them_or_says_why_not(
        full_case):
    """Д-235 (docs/lenses/endodontics.md): E-1 the inventory of teeth as lens 1 gives it (O-16); E-2 the restorations
    (dental-ct's crowns, bridges and implants, dental-seg's restoration of each tooth and the objects on it); E-3
    dental-ct's root-canal filling finding - none in its phantom: said, never «not treated»; E-4 caries and visible
    defects of the crowns not in v1; E-5 the pulp - none in a label map without it (schema v1): said with it -, the
    number of canals not in v1; E-6 the roots' lengths, the roots counted and the apex given, the working length not
    in v1; E-7 the sign near the apex - none in research mode: said. No diagnosis; no point a value; no draft problem."""
    v = endo(full_case)
    assert [x["id"] for x in v["questions"]] == ["E-1", "E-2", "E-3", "E-4", "E-5", "E-6", "E-7"]
    assert v["layers"] == ["teeth", "restorations", "bone"]
    by_id = {f["finding_id"]: f for f in full_case["findings"]}
    e1, o16 = q(v, "E-1"), q(lens(full_case), "O-16")
    assert e1["inventory"] == o16["inventory"] and e1["not_assessed"] == o16["not_assessed"] and e1["inventory"]["teeth"]
    e2 = q(v, "E-2")
    shown = {(by_id[i]["result_id"].split(":")[0], by_id[i]["quantity"]) for i in e2["findings"]}
    assert {("dental-ct", "restoration:crown"), ("dental-ct", "restoration:implant"),
            ("dental-seg", "tooth:restoration"), ("dental-seg", "tooth:object")} <= shown
    assert not {qq for _, qq in shown} - {"restoration:crown", "restoration:bridge", "restoration:implant",
                                          "tooth:restoration", "tooth:object", "object", "root_filling"}
    # dental-ct's root-filling finding read there too (its dense material in a crown is its restoration mark: R6-07) -
    # none in its phantom: said, never «no restoration»
    assert ["root_filling=no_entry"] in [r["codes"] for r in e2["not_assessed"] if r["reason"] == "module_cannot"]
    rid = _ct_result(full_case)["result_id"]
    teeth = {f["entity"]["fdi"] for f in full_case["findings"] if f["result_id"] == rid and f["quantity"] == "tooth:apex"}
    for qid, quantity, codes in (("E-3", "root_filling", ["root_filling=no_entry"]),
                                 ("E-5", "pulp", ["label_schema=v1", "pulp=no_entry"]),
                                 ("E-7", "periapical:relative_drop", ["periapical=no_entry"])):
        x = q(v, qid)
        assert not x["findings"] and x["state"] == "not_assessed", qid
        cannot = [r for r in x["not_assessed"] if r["reason"] == "module_cannot"]
        assert len(cannot) == 1 and cannot[0]["codes"] == codes, (qid, cannot)
        assert {by_id[i]["entity"]["fdi"] for i in cannot[0]["findings"]} == teeth, qid
        assert {by_id[i]["quantity"] for i in cannot[0]["findings"]} == {quantity}, qid
    nv = {x["id"]: [r["codes"] for r in x["not_assessed"] if r["reason"] == "not_in_v1"] for x in v["questions"]}
    assert nv == {"E-1": [], "E-2": [], "E-3": [], "E-4": [["caries_not_detected"], ["crown_defects_not_given"]],
                  "E-5": [["canal_count"]], "E-6": [["working_length"]], "E-7": []}
    assert q(v, "E-4")["state"] == "not_assessed" and not q(v, "E-4")["findings"]
    e6 = q(v, "E-6")
    given = {by_id[i]["quantity"] for i in e6["findings"]}
    assert given == {"tooth:root_length_mm", "tooth:n_roots", "tooth:apex"}
    assert all(by_id[i]["value"] is True for i in e6["findings"] if by_id[i]["quantity"] == "tooth:apex")
    assert v["problems"]["items"] == [] and v["problems"]["rules"] == "none_approved"


def test_the_endodontic_lens_shows_dental_cts_pulp_as_it_gives_it_and_its_visibility_only_from_research_mode(
        tmp_path):
    """E-5 and E-7 on dental-ct's own analysis of its phantom with the pulp labelled: each tooth's pulp volume and,
    where above the resolution, the end of the visible canal against the apex, with what each is; whether it found the
    pulp - an experimental sign - shown only from the research result, from the clinical one not assessed with the
    file's own reason (`pulp_visibility=research_only`); the sign near the apex likewise (`periapical_lucency=
    research_only`); a canal end below the resolution said with its reasons."""
    def signs(a):
        # a darker zone dental-ct finds at 12 and a filling in 11's root, as its code writes them (a clinical result
        # holds no sign: its pipeline looks in research mode alone)
        if a["mode"] == "research":
            a["teeth"]["12"]["periapical"] = {"relative_drop": 0.62}
        a["teeth"]["11"]["root_filling"] = {"kind": "root canal filling suspected", "extent_mm": 9.4,
                                            "closest_to_apex_mm": 1.2}
        a["teeth"]["14"]["root_filling"] = {"kind": "dense material in the crown (restoration)", "volume_mm3": 3.2}

    for mode in ("research", "clinical"):
        doc = pulp_case(tmp_path / mode, mode, signs)
        rid = _ct_result(doc)["result_id"]
        by_id = {f["finding_id"]: f for f in doc["findings"]}
        e5, e7 = q(endo(doc), "E-5"), q(endo(doc), "E-7")
        shown = {}
        for i in e5["findings"]:
            shown.setdefault(by_id[i]["quantity"], set()).add(by_id[i]["entity"]["fdi"])
        teeth = {f["entity"]["fdi"] for f in doc["findings"] if f["result_id"] == rid and f["quantity"] == "pulp:volume_mm3"}
        assert teeth and shown["pulp:volume_mm3"] == teeth
        assert shown["pulp:canal_end_to_apex_mm"] and shown["pulp:canal_end_to_apex_mm"] < teeth
        cannot = {c for r in e5["not_assessed"] if r["reason"] == "module_cannot" for c in r["codes"]}
        assert {"canal_end_to_apex_mm=below_resolution"} <= cannot
        e2, e3 = q(endo(doc), "E-2"), q(endo(doc), "E-3")
        kind = next(f for f in doc["findings"] if f["result_id"] == rid and f["quantity"] == "root_filling"
                    and f["entity"]["fdi"] == 11)
        assert kind["finding_id"] in e2["findings"] and kind["finding_id"] in e3["findings"]
        assert kind["source_status"] == ["limit=post_not_told_apart_from_filling"]
        # dense material in a crown: what dental-ct's rule decided and what it does not exclude, said wherever it is
        # shown - never «no root filling» (RC6-04, RC6C-01)
        crown = next(f for f in doc["findings"] if f["result_id"] == rid and f["quantity"] == "root_filling"
                     and f["entity"]["fdi"] == 14)
        assert crown["finding_id"] in e2["findings"] and crown["finding_id"] in e3["findings"]
        assert crown["source_status"] == ["basis=less_than_root_min_mm3_of_it_below_the_crown_root_boundary",
                                          "limit=a_root_filling_under_root_min_mm3_not_excluded"]
        assert {"canal_end_to_apex_mm=below_resolution", "canal_end=below_resolution_includes_at_or_past_the_mean_apex"} \
            <= {c for r in e5["not_assessed"] if r["reason"] == "module_cannot" for c in r["codes"]}
        assert {by_id[i]["quantity"] for i in e3["findings"]} == {"root_filling", "root_filling:extent_mm",
                                                                 "root_filling:closest_to_apex_mm"}
        if mode == "research":
            assert shown["pulp:detected"] == teeth and "pulp_visibility=research_only" not in cannot
            assert [r["codes"] for r in e7["not_assessed"] if r["reason"] == "module_cannot"] == [["periapical=no_entry"]]
            sign = [by_id[i] for i in e7["findings"]]
            assert [(f["entity"]["fdi"], f["value"], f["unit"]) for f in sign] == [(12, 0.62, "ratio")]
            assert sign[0]["source_status"] == [
                "basis=bone_shell_median_less_apex_zone_mean_over_bone_less_soft_tissue", "sign=experimental"]
        else:
            assert "pulp:detected" not in shown and "pulp_visibility=research_only" in cannot
            assert [r["codes"] for r in e7["not_assessed"] if r["reason"] == "module_cannot"] == [
                ["periapical_lucency=research_only"]] and not e7["findings"]
        assert all("basis=" in " ".join(by_id[i]["source_status"]) for i in e5["findings"]
                   if by_id[i]["quantity"] != "pulp:detected")


def test_the_endodontic_lens_waits_for_the_declarations_before_any_value_of_its_sources(tmp_path):
    """П-6, П-11: without the age of its studies no value of the CBCT or the scan is shown in any question of the lens -
    each such source said `awaiting_clinician` as a whole (no tooth held and counted: the gate of a number alone); E-1,
    the inventory, as lens 1's O-16 (no tooth listed by number); the parts not in v1 said as such."""
    doc = synthetic.make_case(tmp_path / "case", ("cbct", "intraoral_scan"), clinical="stage_only")
    v = endo(doc)
    spec = {x["id"]: x for x in lenses.spec("endodontics")["questions"]}
    for x in v["questions"]:
        assert x["findings"] == [] and x["verdicts"] == [], x["id"]
        modalities = {src["modality"] for src in spec[x["id"]].get("sources", []) if "modality" in src}
        awaiting = [r for r in x["not_assessed"] if r["reason"] == "awaiting_clinician"]
        if x["id"] == "E-1":
            o16 = q(lens(doc), "O-16")
            assert x["inventory"] == o16["inventory"] and x["inventory"]["teeth"] == [] and awaiting
            assert x["not_assessed"] == o16["not_assessed"]
            continue
        assert {r["study_key"] for r in awaiting} == {s["study_key"] for s in doc["studies"]
                                                      if s["modality"] in modalities}, x["id"]
        assert not [r for r in awaiting if "held" in r or "held_not_given" in r], x["id"]
        assert all(any(c.startswith("clinical_input.age_at_study.") for c in r["codes"]) for r in awaiting), x["id"]
    assert [r["codes"] for r in q(v, "E-4")["not_assessed"]] == [["caries_not_detected"], ["crown_defects_not_given"]]
    assert {s["modality"] for s in doc["studies"]} >= {"cbct", "intraoral_scan"}


def test_a_clinicians_entry_on_an_endodontic_question_enters_its_draft_list_end_to_end(ct_case):
    """An entry on a question of the endodontic lens - taken by the review layer on the results the question rests on
    (E-3: the CBCT's analysis alone), held by the case document, shown in this lens's draft list with its question and
    in no other lens's; a question the lens does not have refused."""
    from phantom_cases import CLINICIAN
    from dentalcase import manifest, review

    case_dir, doc = ct_case
    e3 = {"lens": "endodontics", "question": "E-3"}
    assert review.basis(doc, "lens_entry", e3) == sorted(
        r["sha256"] for r in doc["module_results"] if r["accepted"] and r["kind"] == "cbct_analysis")
    for bad in ({"lens": "endodontics", "question": "E-9"}, {"lens": "endodontics", "question": "P-4"}):
        with pytest.raises(review.DecisionRefused, match="unknown_subject"):
            review.decide(case_dir, doc, CLINICIAN, "lens_entry", bad, "entry", "a note")
    review.decide(case_dir, doc, CLINICIAN, "lens_entry", e3, "entry", "канал 16 - перевірити на знімку")
    doc = manifest.refresh(case_dir)
    assert case.problems(doc) == []
    assert endo(doc)["problems"] == {"rules": "none_approved", "approved_shown": 0, "items": [
        {"source": "clinician", "decision_id": "d1", "question": "E-3", "note": "канал 16 - перевірити на знімку",
         "by": "clinician", "state": "applied", "withheld": [], "blocked": []}]}
    assert prosth(doc)["problems"]["items"] == [] and lens(doc)["problems"]["items"] == []


def test_a_tooths_endodontic_values_wait_for_its_number_and_a_borrowed_plane_holds_all_but_its_pulp(tmp_path):
    """E-3, E-5, E-6, E-7 hold as every question: a tooth dental-ct's numbering check marks (16, its mark planted) - its
    root filling, its pulp, its root length and its apex held back, counted; and, from a CBCT not declared in habitual
    occlusion, the lower jaw's plane borrowed - dental-ct's own analysis of its phantom with the lower jaw's 37 and 38
    alone, its pulp labelled (RC7C-01: its teeth.py flags each `frame_borrowed`, its values from the plane limited
    `dependency:frame_lower`; read by the platform's own extraction, R6-11): a root filling (its crown and root split
    at the CEJ) and the sign near the apex - a given one too: whether a tooth is looked at is dental-ct's protective
    filter on its crown tip against the plane (Д-242) - wait, with the roots' lengths; the pulp, the apex and the roots
    counted - its segmentation's own (FRAME_FREE) - stand."""
    def with_endo(a):
        # a root filling on 16 and on 37, and a darker zone at 33 and at 23, planted as dental-ct's code writes them (its
        # phantom gives neither)
        for k in ("16", "37"):
            a["teeth"][k]["root_filling"] = {"kind": "root canal filling suspected", "extent_mm": 9.0,
                                             "closest_to_apex_mm": 1.5}
        for k in ("33", "23"):
            a["teeth"][k]["periapical"] = {"relative_drop": 0.6}

    base = pulp_case(tmp_path / "a", "research", with_endo)
    rid = _ct_result(base)["result_id"]

    def of(doc, quantity, fdi):
        return next(f for f in doc["findings"] if f["result_id"] == rid and f["quantity"] == quantity
                    and f["entity"].get("fdi") == fdi)

    doc = copy.deepcopy(base)
    _mark_tooth(doc, rid, 16, "limited.numbering=qa_limited:numbering_check")
    next(r for r in doc["module_results"] if r["result_id"] == rid)["observations"]["numbering_withheld"] = [16]
    v = endo(doc)
    for qid, quantity in (("E-3", "root_filling"), ("E-3", "root_filling:extent_mm"), ("E-5", "pulp:volume_mm3"),
                          ("E-6", "tooth:root_length_mm"), ("E-6", "tooth:apex")):
        x = q(v, qid)
        assert of(doc, quantity, 16)["finding_id"] not in _anywhere(x), (qid, quantity)
        held = [r for r in x["not_assessed"] if r["reason"] == "module_blocked"]
        assert held and "numbering_withheld=16" in held[0]["codes"], qid
    assert of(doc, "root_filling", 37)["finding_id"] in q(v, "E-3")["findings"]
    assert {of(doc, "periapical:relative_drop", f)["finding_id"] for f in (33, 23)} <= set(q(v, "E-7")["findings"])

    # the lower jaw's plane borrowed - dental-ct's own analysis of its phantom with the lower jaw's 37 and 38 alone, its
    # pulp labelled (`dental-ct/borrowed`, RC7C-01) -, a root filling planted on 17 and 37 and a sign at 37 and 23, as
    # its code writes them (its phantom gives neither)
    def borrowed(a):
        for k in ("17", "37"):
            a["teeth"][k]["root_filling"] = {"kind": "root canal filling suspected", "extent_mm": 9.0,
                                             "closest_to_apex_mm": 1.5}
        for k in ("37", "23"):
            a["teeth"][k]["periapical"] = {"relative_drop": 0.6}

    doc = ct_case_with(tmp_path / "b", borrowed, source="dental-ct/borrowed/analysis.json")
    rid = _ct_result(doc)["result_id"]
    assert next(s for s in doc["studies"] if s["study_key"] == _ct_result(doc)["study_key"])["mandible_state"] == \
        "unknown"
    assert "frame_borrowed=lower" in of(doc, "pulp:volume_mm3", 37)["source_status"]
    v = endo(doc)
    e3, e5, e6, e7 = q(v, "E-3"), q(v, "E-5"), q(v, "E-6"), q(v, "E-7")
    for quantity in ("root_filling", "root_filling:extent_mm", "root_filling:closest_to_apex_mm"):
        assert of(doc, quantity, 37)["finding_id"] not in _anywhere(e3), quantity
        assert of(doc, quantity, 17)["finding_id"] in e3["findings"], quantity
    gated = [r for r in e3["not_assessed"] if r["reason"] == "mandible_state_not_habitual"]
    assert gated and "frame_borrowed=lower" in gated[0]["codes"] and gated[0]["held"] == 3
    assert {of(doc, "pulp:volume_mm3", f)["finding_id"] for f in (37, 38)} <= set(e5["findings"])
    assert not [r for r in e5["not_assessed"] if r["reason"] == "mandible_state_not_habitual"]
    assert not {of(doc, "tooth:root_length_mm", f)["finding_id"] for f in (37, 38)} & _anywhere(e6)
    assert {of(doc, quantity, f)["finding_id"] for quantity in ("tooth:apex", "tooth:n_roots")
            for f in (37, 38)} <= set(e6["findings"])
    # the sign near the apex at 37 - given - waits with 38's no entry: counted, never shown; the upper's stands
    assert not {of(doc, "periapical:relative_drop", f)["finding_id"] for f in (37, 38)} & _anywhere(e7)
    gated = [r for r in e7["not_assessed"] if r["reason"] == "mandible_state_not_habitual"]
    assert gated and gated[0]["held"] == 1 and gated[0].get("held_not_given", 0) == 1
    assert of(doc, "periapical:relative_drop", 23)["finding_id"] in e7["findings"]


def test_a_sign_near_the_apex_from_a_result_with_no_plane_is_shown_with_dental_cts_filter_said_not_applied(tmp_path):
    """RC6-02, RC6C-04 (Д-249), RC7C-01: a result with no plane at all - dental-ct's own analysis of its phantom with 17,
    27, 37 and 38 alone (`dental-ct/no_plane`: neither jaw has one to give or to borrow; its teeth.py writes every
    value from the plane null, with its reasons) - is looked at whole: its protective filter on the plane is not applied.
    A sign near the apex there (planted at 37 and 27, as its code writes one: its phantom gives none) is shown - nothing
    of it rests on where the mandible was - with that said (`below_plane_skip_mm=not_applied`, with the tooth's own
    reasons), its no entries likewise; a result with its planes (its phantom with the pulp labelled, the signs planted
    alike), nothing said, anywhere."""
    reasons = ("dependency:occlusal_plane", "param_pending:min_teeth_plane")

    def signs(a):
        a["teeth"]["37"]["periapical"] = {"relative_drop": 0.6}
        a["teeth"]["27"]["periapical"] = {"relative_drop": 0.6}

    note = ["below_plane_skip_mm=not_applied"] + [f"tip_to_occlusal_plane_mm={r}" for r in reasons]
    for planes in (False, True):
        doc = pulp_case(tmp_path / "planes", "research", signs) if planes else \
            ct_case_with(tmp_path / "no_plane", signs, source="dental-ct/no_plane/analysis.json")
        rid = _ct_result(doc)["result_id"]
        by_id = {f["finding_id"]: f for f in doc["findings"]}
        e7 = q(endo(doc), "E-7")
        shown = {by_id[i]["entity"]["fdi"]: by_id[i] for i in e7["findings"]}
        assert set(shown) == {37, 27}, planes
        assert not [r for r in e7["not_assessed"] if r["reason"] == "mandible_state_not_habitual"], planes
        cannot = [r["codes"] for r in e7["not_assessed"] if r["reason"] == "module_cannot"]
        nulls = [doc["null_reasons"].get(f"/findings/{i}/value", {}).get("codes", []) for i, f in enumerate(doc["findings"])
                 if f["result_id"] == rid and f["quantity"] == "periapical:relative_drop" and f["value"] is None]
        if planes:
            assert all("below_plane_skip_mm=not_applied" not in f["source_status"] for f in shown.values())
            assert cannot == [["periapical=no_entry"]] and nulls and all(c == ["periapical=no_entry"] for c in nulls)
        else:
            assert all(f["source_status"][-3:] == note for f in shown.values())
            # (beside each jaw's missing teeth, dental-ct's inventory not assessed: too few teeth)
            assert [c for c in cannot if "periapical=no_entry" in c] == [sorted(["periapical=no_entry"] + note)]
            assert len(nulls) == 2 and all(c == ["periapical=no_entry"] + note for c in nulls)         # 17 and 38


# ------------------------------------------------------------------------------------------- lens 7: oral surgery
def surg(doc: dict) -> dict:
    v = lenses.view(doc, "surgery")
    assert v["state"] == "shown", v
    return v


def test_the_surgery_lens_gives_the_inputs_of_impacted_teeth_third_molars_and_extractions_or_says_why_not(full_case):
    """Д-257 (docs/lenses/surgery.md): S-1 the inventory of teeth as lens 1 gives it (O-16); S-2 dental-ct's eruption
    table - 38's depth below its plane, its status verdict as it stands - and dental-seg's eruption of each tooth; S-3
    the third molars - 38's angle against 37 with its definition and named with 37, its Winter class and Pell and
    Gregory depth as they stand, the third molars dental-ct says absent -, the class against the ramus not in v1; S-4
    each root's distance to the canal or the sinus of its side with its relation as it stands, a tooth outside
    dental-ct's scope said; S-5 the roots counted, each tooth's root length and the roots' proximity, a root's shape not
    in v1; S-6 not in v1. No diagnosis, no point a value; no draft problem while its parameters are pending."""
    v = surg(full_case)
    assert [x["id"] for x in v["questions"]] == ["S-1", "S-2", "S-3", "S-4", "S-5", "S-6"]
    assert v["layers"] == ["teeth", "bone", "sinuses"]
    rid = _ct_result(full_case)["result_id"]
    by_id = {f["finding_id"]: f for f in full_case["findings"]}
    s1, o16 = q(v, "S-1"), q(lens(full_case), "O-16")
    assert s1["inventory"] == o16["inventory"] and s1["not_assessed"] == o16["not_assessed"] and s1["inventory"]["teeth"]

    def shown(x):
        return {(by_id[i]["result_id"].split(":")[0], by_id[i]["quantity"], by_id[i]["entity"].get("fdi"))
                for i in x["findings"] + x["verdicts"]}

    s2 = q(v, "S-2")
    assert {("dental-ct", "eruption:tip_below_plane_mm", 38), ("dental-ct", "eruption:verdict:status", 38)} <= shown(s2)
    assert {qq for m, qq, _ in shown(s2) if m == "dental-seg"} == {"tooth:eruption"}
    assert not {qq for _, qq, _ in shown(s2)} - {"tooth:tip_to_occlusal_plane_mm", "eruption:tip_below_plane_mm",
                                                 "eruption:verdict:status", "tooth:eruption",
                                                 "inventory:unnumbered_teeth_left"}
    # every tooth's crown tip against its jaw's plane - not only those the eruption table lists (R7-01): 16 among them
    tips = {by_id[i]["entity"]["fdi"]: by_id[i] for i in s2["findings"]
            if by_id[i]["quantity"] == "tooth:tip_to_occlusal_plane_mm"}
    teeth = {f["entity"]["fdi"] for f in full_case["findings"] if f["result_id"] == rid and f["quantity"] == "tooth:apex"}
    assert set(tips) == teeth and 16 in tips and tips[16]["value"] < 0
    assert all(f["source_status"][:1] == ["sign=positive_beyond_the_plane_towards_the_opposing_jaw"] for f in tips.values())
    s3 = q(v, "S-3")
    angle = next(by_id[i] for i in s3["findings"] if by_id[i]["quantity"] == "eruption:winter_angle_deg")
    assert (angle["entity"]["fdi"], angle["value"], angle["unit"]) == (38, 42.0, "deg")
    assert angle["source_status"] == ["basis=its_axis_projected_on_the_occlusal_mesial_plane_from_occlusal_towards_mesial_less_its_second_molars",
                                      "sign=positive_mesially_as_its_winter_classes_read_it", "measured_against=37"]
    assert {("dental-ct", "eruption:verdict:winter", 38), ("dental-ct", "eruption:verdict:pell_gregory_depth", 38)} \
        <= shown(s3)
    absent = {by_id[i]["entity"]["fdi"] for i in s3["findings"] if by_id[i]["quantity"] == "inventory:third_molar_absent"}
    assert absent == {18, 28, 48}
    assert all(by_id[i]["result_id"] == rid for i in s3["findings"] + s3["verdicts"])
    s4 = q(v, "S-4")
    canal = {by_id[i]["entity"]["fdi"] for i in s4["findings"] if by_id[i]["quantity"] == "root_to_canal:min_root_distance_mm"}
    sinus = {by_id[i]["entity"]["fdi"] for i in s4["findings"] if by_id[i]["quantity"] == "root_to_sinus:min_root_distance_mm"}
    assert 38 in canal and sinus and all(n // 10 in (1, 2) for n in sinus) and all(n // 10 in (3, 4) for n in canal)
    outside = {c for r in s4["not_assessed"] if r["reason"] == "module_cannot" for c in r["codes"]}
    assert {"sinus_canal.11=no_entry", "sinus_canal.31=no_entry"} <= outside
    s5 = q(v, "S-5")
    assert {qq for _, qq, _ in shown(s5)} >= {"tooth:n_roots", "tooth:root_length_mm",
                                              "root_proximity:min_root_distance_mm"}
    assert not {qq for _, qq, _ in shown(s5)} - {"tooth:n_roots", "tooth:root_length_mm",
                                                 "root_proximity:min_root_distance_mm",
                                                 "root_proximity:at_height_above_apex_mm",
                                                 "root_proximity:verdict:proximity", "inventory:unnumbered_teeth_left"}
    nv = {x["id"]: [r["codes"] for r in x["not_assessed"] if r["reason"] == "not_in_v1"] for x in v["questions"]}
    assert nv == {"S-1": [], "S-2": [], "S-3": [["pell_gregory_ramus_class"]], "S-4": [["canal_uncertainty_band_not_given"]],
                  "S-5": [["root_shape_not_given"]],
                  "S-6": [["pathology_around_teeth_not_given"], ["extraction_difficulty_not_given"]]}
    assert q(v, "S-6")["state"] == "not_assessed" and not q(v, "S-6")["findings"]
    assert v["problems"] == {"rules": "none_approved", "approved_shown": 0, "items": []}


def ct_case_with(tmp_path: Path, edit, source: str = "dental-ct/small_field/analysis.json") -> dict:
    """A CBCT case whose analysis is dental-ct's own of its phantom (`source`: its small field of view by default; its
    whole phantom, both jaws, from `dental-ct/clinical/analysis.json`), laid out in the place of the small field's and
    changed first by `edit` as dental-ct's own code writes it - read by the platform's own extraction, as any."""
    fx = tmp_path / "fixtures"
    shutil.copytree(MODULE_FIXTURES, fx)
    analysis = json.loads((MODULE_FIXTURES / source).read_text(encoding="utf-8"))
    edit(analysis)
    (fx / "dental-ct/small_field/analysis.json").write_text(json.dumps(analysis, indent=1), encoding="utf-8")
    return synthetic.make_case(tmp_path / "case", ("cbct",), fixtures=fx, ct="small_field")


def test_a_third_molar_dental_ct_lists_without_its_values_or_does_not_list_is_said_in_the_surgery_lens(tmp_path):
    """Д-258, R7-01, RC7-01, on dental-ct's own analyses of variants of its phantom (scripts/make_module_fixtures.py,
    CT_VARIANTS): 38 erupted without its second molar - listed with its canal alone: its depth said in S-2 and O-11 as
    lying no deeper than its listing depth, its angle, class and depth in S-3 with no_entry; 28 without its second molar,
    not deep - not listed: its three values said in S-3; no plane at all - 38's angle, class and depth said in S-3 and
    O-11 with the tooth's own reasons, every tooth's distance to its plane said in S-2 with its reasons, 38's distance
    to the canal in S-4 and the pair 37-38 in S-5 said as measured from the whole tooth (RC7-02): never a silence."""
    def codes(doc, lens_id, qid):
        return {c for r in q(lenses.view(doc, lens_id), qid)["not_assessed"] if r["reason"] == "module_cannot"
                for c in r["codes"]}

    doc = ct_case_with(tmp_path / "third", lambda a: None, source="dental-ct/third_molars/analysis.json")
    assert FD.CT_TIP_NOT_DEEP in codes(doc, "surgery", "S-2") and FD.CT_TIP_NOT_DEEP in codes(doc, "orthodontics", "O-11")
    assert FD.CT_TIP_NOT_DEEP not in codes(doc, "surgery", "S-3")                  # the depth is S-2's
    assert {"eruption.winter_angle_deg=no_entry", "eruption.winter=no_entry", "eruption.pell_gregory_depth=no_entry",
            "eruption.28=no_entry"} <= codes(doc, "surgery", "S-3")

    doc = ct_case_with(tmp_path / "no_plane", lambda a: None, source="dental-ct/no_plane/analysis.json")
    rid = _ct_result(doc)["result_id"]
    gone = [f for f in doc["findings"] if f["result_id"] == rid and f["entity"].get("fdi") == 38
            and f["quantity"].startswith("eruption")]
    assert sorted(f["quantity"] for f in gone) == ["eruption:verdict:pell_gregory_depth", "eruption:verdict:winter",
                                                   "eruption:winter_angle_deg"]
    for lens_id, qid in (("surgery", "S-3"), ("orthodontics", "O-11")):
        said = [r for r in q(lenses.view(doc, lens_id), qid)["not_assessed"] if r["reason"] == "module_cannot"
                and "eruption.38=no_entry" in r["codes"]]
        assert said and "tip_to_occlusal_plane_mm=dependency:occlusal_plane" in said[0]["codes"], qid
        assert {f["finding_id"] for f in gone} <= set(said[0]["findings"]), qid
    v = surg(doc)
    s2 = q(v, "S-2")
    assert not s2["findings"] and "tip_to_occlusal_plane_mm=dependency:occlusal_plane" in codes(doc, "surgery", "S-2")
    tips = [f["finding_id"] for f in doc["findings"] if f["result_id"] == rid
            and f["quantity"] == "tooth:tip_to_occlusal_plane_mm"]
    assert len(tips) == 4 and set(tips) <= {i for r in s2["not_assessed"] for i in r.get("findings") or []}
    by_id = {f["finding_id"]: f for f in doc["findings"]}
    canal = [by_id[i] for i in q(v, "S-4")["findings"] if by_id[i]["quantity"] == "root_to_canal:min_root_distance_mm"]
    assert canal and all(FD.CT_WHOLE_TOOTH in f["source_status"] for f in canal)
    pair = [by_id[i] for i in q(v, "S-5")["findings"] if by_id[i]["entity"]["kind"] == "tooth_pair"]
    assert pair and all("measured_from_the_whole_tooth=38" in f["source_status"] for f in pair)


def test_the_surgery_lens_waits_for_the_declarations_before_any_value_of_its_sources(tmp_path):
    """П-6, П-11: without the age of its studies no value of the CBCT or the scan is shown in any question of the lens -
    each such source said `awaiting_clinician` as a whole (no tooth held and counted: the gate of a number alone); S-1,
    the inventory, as lens 1's O-16; the parts not in v1 said as such."""
    doc = synthetic.make_case(tmp_path / "case", ("cbct", "intraoral_scan"), clinical="stage_only")
    v = surg(doc)
    spec = {x["id"]: x for x in lenses.spec("surgery")["questions"]}
    for x in v["questions"]:
        assert x["findings"] == [] and x["verdicts"] == [], x["id"]
        modalities = {src["modality"] for src in spec[x["id"]].get("sources", []) if "modality" in src}
        awaiting = [r for r in x["not_assessed"] if r["reason"] == "awaiting_clinician"]
        if x["id"] == "S-1":
            o16 = q(lens(doc), "O-16")
            assert x["inventory"] == o16["inventory"] and x["inventory"]["teeth"] == [] and awaiting
            assert x["not_assessed"] == o16["not_assessed"]
            continue
        assert {r["study_key"] for r in awaiting} == {s["study_key"] for s in doc["studies"]
                                                      if s["modality"] in modalities}, x["id"]
        assert not [r for r in awaiting if "held" in r or "held_not_given" in r], x["id"]
        assert all(any(c.startswith("clinical_input.age_at_study.") for c in r["codes"]) for r in awaiting), x["id"]
    assert [r["codes"] for r in q(v, "S-6")["not_assessed"]] == [["pathology_around_teeth_not_given"],
                                                                 ["extraction_difficulty_not_given"]]
    assert {s["modality"] for s in doc["studies"]} >= {"cbct", "intraoral_scan"}


def test_a_clinicians_entry_on_a_surgery_question_enters_its_draft_list_end_to_end(ct_case):
    """An entry on a question of the surgery lens - taken by the review layer on the results the question rests on
    (S-3: the CBCT's analysis alone), held by the case document, shown in this lens's draft list with its question and
    in no other lens's; a question the lens does not have refused."""
    from phantom_cases import CLINICIAN
    from dentalcase import manifest, review

    case_dir, doc = ct_case
    s3 = {"lens": "surgery", "question": "S-3"}
    assert review.basis(doc, "lens_entry", s3) == sorted(
        r["sha256"] for r in doc["module_results"] if r["accepted"] and r["kind"] == "cbct_analysis")
    for bad in ({"lens": "surgery", "question": "S-9"}, {"lens": "surgery", "question": "E-3"}):
        with pytest.raises(review.DecisionRefused, match="unknown_subject"):
            review.decide(case_dir, doc, CLINICIAN, "lens_entry", bad, "entry", "a note")
    review.decide(case_dir, doc, CLINICIAN, "lens_entry", s3, "entry", "38 - оцінити на зрізах")
    doc = manifest.refresh(case_dir)
    assert case.problems(doc) == []
    assert surg(doc)["problems"] == {"rules": "none_approved", "approved_shown": 0, "items": [
        {"source": "clinician", "decision_id": "d1", "question": "S-3", "note": "38 - оцінити на зрізах",
         "by": "clinician", "state": "applied", "withheld": [], "blocked": []}]}
    assert endo(doc)["problems"]["items"] == [] and lens(doc)["problems"]["items"] == []


def test_a_borrowed_plane_holds_what_rests_on_it_and_a_third_molars_absent_values_stand(tmp_path):
    """H15, R7-02, RC7-01, RC7-03 (Д-232, Д-258): dental-ct's own analysis of its phantom with the lower jaw holding 37
    and 38 alone - too few teeth for a plane of its own: the upper's borrowed (`dental-ct/borrowed`) -, from a CBCT not
    declared in habitual occlusion: what rests on the borrowed plane waits, held and counted - 37's and 38's crown tips
    against the plane and 38's depth below it (S-2), 38's root's distance below the crest to the canal (S-4), the pair
    37-38 (S-5) -, the upper teeth's tips stand; what dental-ct measures in a jaw's own plane alone - 38's angle, class
    and depth, the lower jaw's transverse table, none of which it writes with a borrowed plane - stands as not given,
    said with its flag and why (`frame_borrowed=lower`, `measured_in=its_jaws_own_plane_alone`): it would never come;
    the third molars dental-ct says absent (18, 28) and 38's apex's distance to the canal stand; the lower jaw's missing
    teeth said as not assessed (too few teeth). From a CBCT declared in habitual occlusion all stand."""
    doc = ct_case_with(tmp_path, lambda a: None, source="dental-ct/borrowed/analysis.json")
    ct = _ct_result(doc)
    rid = ct["result_id"]
    by_id = {f["finding_id"]: f for f in doc["findings"]}

    def of(quantity, fdi=None, given=True, kind="tooth"):
        return [f["finding_id"] for f in doc["findings"] if f["result_id"] == rid and f["quantity"] == quantity
                and f["entity"]["kind"] == kind and (fdi is None or f["entity"].get("fdi") == fdi)
                and (f["value"] is not None) == given]

    tips = of("tooth:tip_to_occlusal_plane_mm")
    lower_tips = [i for i in tips if by_id[i]["entity"]["fdi"] // 10 in (3, 4)]
    upper_tips = [i for i in tips if i not in lower_tips]
    assert len(lower_tips) == 2 and upper_tips
    waits = {("surgery", "S-2"): lower_tips + of("eruption:tip_below_plane_mm", 38),
             ("surgery", "S-4"): of("root_to_canal:min_root_distance_mm", 38),
             ("surgery", "S-5"): of("root_proximity:min_root_distance_mm", 37, kind="tooth_pair")}
    absent = [i for quantity in ("eruption:winter_angle_deg", "eruption:verdict:winter",
                                 "eruption:verdict:pell_gregory_depth") for i in of(quantity, 38, given=False)]
    widths = [f["finding_id"] for f in doc["findings"] if f["result_id"] == rid and f["quantity"].startswith("transverse:")
              and f["entity"].get("jaw") == "lower"]
    stands = {("surgery", "S-2"): upper_tips,
              ("surgery", "S-3"): of("inventory:third_molar_absent", 18) + of("inventory:third_molar_absent", 28),
              ("surgery", "S-4"): of("root_to_canal:apex_distance_mm", 38)}
    assert all(waits.values()) and all(stands.values()) and len(absent) == 3 and len(widths) == 3
    study = next(s for s in doc["studies"] if s["study_key"] == ct["study_key"])
    for state in ("unknown", "habitual_occlusion"):
        study["mandible_state"] = state
        for (lens_id, qid), ids in waits.items():
            x = q(lenses.view(doc, lens_id), qid)
            gated = [r for r in x["not_assessed"] if r["reason"] == "mandible_state_not_habitual"]
            if state == "unknown":
                assert not set(ids) & _anywhere(x) and gated and "frame_borrowed=lower" in gated[0]["codes"], qid
            else:
                assert set(ids) <= _anywhere(x) and not gated, qid
        for (lens_id, qid), ids in stands.items():
            assert set(ids) <= set(q(lenses.view(doc, lens_id), qid)["findings"]), (state, qid)
        # never coming, said and standing: the third molar's three values (S-3), the lower jaw's widths (O-12)
        for lens_id, qid, ids in (("surgery", "S-3", absent), ("orthodontics", "O-12", widths)):
            x = q(lenses.view(doc, lens_id), qid)
            said = [r for r in x["not_assessed"] if r["reason"] == "module_cannot" and set(ids) & set(r.get("findings") or [])]
            assert said and set(ids) <= set(said[0]["findings"]), (state, qid)
            assert {"frame_borrowed=lower", "measured_in=its_jaws_own_plane_alone"} <= set(said[0]["codes"]), (state, qid)
            assert not [r for r in x["not_assessed"] if r["reason"] == "mandible_state_not_habitual"
                        and set(ids) & set(r.get("findings") or [])], (state, qid)
    s3 = q(surg(doc), "S-3")
    assert {"jaw=lower", "missing_lower=dependency:teeth_lower"} <= {c for r in s3["not_assessed"] for c in r["codes"]}


def test_a_surgery_verdict_enters_its_draft_list_only_as_its_module_flags_it(full_case):
    """Section 3 (Д-143, Д-166, Д-199, Д-204): enabled with approved parameters, 38's status below the plane enters the
    surgery lens's draft list while it holds, once; its Winter class and its Pell and Gregory depth never by themselves
    (words of dental-ct's «unerupted» flag); a root's relation to the canal with the results dental-ct flags alone
    (contact: an item; separate: none)."""
    for quantity, value, enters in (("eruption:verdict:status", True, True),
                                    ("eruption:verdict:winter", "horizontal", False),
                                    ("eruption:verdict:pell_gregory_depth", "C", False),
                                    ("root_to_canal:verdict:relation", "contact", True),
                                    ("root_to_canal:verdict:relation", "separate", False)):
        doc, fid = _with_verdict(full_case, quantity, state="enabled", codes=[])
        next(f for f in doc["findings"] if f["finding_id"] == fid)["value"] = value
        p = surg(doc)["problems"]
        assert (p["rules"], p["approved_shown"]) == ("approved", 1), quantity
        assert [x["finding_id"] for x in p["items"]] == ([fid] if enters else []), (quantity, value)


def test_every_question_that_shows_a_distance_to_the_canal_says_it_is_not_for_planning_surgical_guides():
    """Brief 5.7 (R-SEG-13; Д-257, Д-258, R7-04): the mandibular canal is shown with the words «не для проєктування
    хірургічних шаблонів» - each question of every lens whose sources read a distance to it or what rests on one (a
    root's, a site's crest's, their relation, a site's available length) carries them in its own words, in both
    languages, and says that dental-ct gives no uncertainty band for the canal: lens 4's I-1 and I-2, lens 7's S-4."""
    words = {t["id"]: t for t in yaml.safe_load((Path(lenses.__file__).parents[1] / "glossary.yaml").read_text(
        encoding="utf-8"))["terms"]}
    canal = ("root_to_canal:min_root_distance_mm", "root_to_canal:apex_distance_mm", "root_to_canal:verdict:relation",
             "implant_site:crest_to_canal_mm", "implant_site:verdict:available_length_mm")
    asked = []
    for lens_id in lenses.LENS_IDS:
        for x in lenses.spec(lens_id)["questions"]:
            if any(src.get("module") == "dental-ct" and any(fnmatch.fnmatchcase(c, p) for c in canal
                                                            for p in src["patterns"]) for src in x.get("sources", [])):
                asked.append(x["id"])
                assert "не для проєктування хірургічних шаблонів" in words[x["term"]]["uk"], x["id"]
                assert "not for planning surgical guides" in words[x["term"]]["en"], x["id"]
                assert {"not_in_v1": "canal_uncertainty_band_not_given"} in x["sources"], x["id"]
    assert sorted(asked) == ["I-1", "I-2", "S-4"]
