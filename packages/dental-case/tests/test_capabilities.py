"""The capability matrix (PLT-COMB-01): the machine file is the approved matrix, and every output says either which
accepted results carry it or why it is not assessed. The platform computes no value of its own."""
from __future__ import annotations

import copy

import pytest

from dentalcase import capabilities, synthetic, vocab

from conftest import PACKAGE, problems_of, rebuild_outputs

COLUMNS = ["intraoral_scan", "cbct", "ceph", "tmj_mri", "photo", "face_scan"]


def _approved_rows() -> list[list[str]]:
    text = (PACKAGE / "docs" / "phase0" / "step0b.md").read_text(encoding="utf-8")
    section = text.split("## 6. Матриця можливостей", 1)[1].split("\n## ", 1)[0]
    rows = [line for line in section.splitlines() if line.startswith("| ") and not line.startswith(("| Вихід", "| ---"))]
    return [[c.strip() for c in r.strip().strip("|").split("|")] for r in rows]


def test_the_machine_matrix_is_the_approved_one():
    """Each mark of the approved table (П needed, К improves, Н not available today, · not used) is in the file,
    and so is its «Сьогодні» column where it says Н for want of a module model."""
    for row, cells in zip(capabilities.matrix()["outputs"], _approved_rows(), strict=True):
        marks = dict(zip(COLUMNS, cells[1:7], strict=True))
        need = {m for m, c in marks.items() if c == "П" or (c.startswith("Н") and m in row["requires"])}
        either = {m for m, c in marks.items() if c.startswith("П або")}
        improves = {m for m, c in marks.items() if c.startswith("К")}
        unavailable = {m for m, c in marks.items() if c.startswith("Н")}
        assert set(row["requires"]) == need, row["id"]
        assert {m for g in row.get("requires_any", []) for m in g} == either, row["id"]
        assert set(row.get("improves", [])) | set(row.get("improvement_unavailable", {})) == improves | (
            unavailable - set(row["requires"])), row["id"]
        assert set(row.get("improvement_unavailable", {})) == unavailable - set(row["requires"]), row["id"]
        if unavailable & set(row["requires"]):
            assert "module_unavailable" in row, row["id"]
        today = cells[7]
        no_model = today.startswith(("**Н** (немає модел", "**Н** (те саме)"))
        assert bool(row.get("available_only_synthetic")) == no_model, row["id"]


def test_numbered_outputs_wait_for_the_clinicians_declarations():
    """«Клінічні дані (вік, стадія прикусу) потрібні для всього, що має номери зубів» (step 0b, section 6)."""
    numbered = {"crowns_gingiva_numbering", "roots_bone_canal_sinus_airway", "roots_bone_merged_with_crowns",
                "teeth_inventory_across_modalities", "occlusion_values", "target_state_parameters",
                "target_feasibility"}
    rows = {r["id"]: r for r in capabilities.matrix()["outputs"]}
    assert {i for i, r in rows.items() if r.get("needs_clinical") == ["dentition_stage", "age"]} == numbered


def _by_id(d: dict) -> dict:
    return {o["output_id"]: o for o in d["outputs"]}


def test_the_full_case(doc):
    out = _by_id(doc)
    assert out["crowns_gingiva_numbering"]["assessment"] == "available"
    assert out["crowns_gingiva_numbering"]["platform_blocks"] == []          # adult, declared: numbers shown
    assert out["roots_bone_canal_sinus_airway"]["assessment"] == "available"
    # phase 4: the face scan of the fixtures is dental-face's synthetic head, shown with its scale not verified;
    # nothing registers it with the teeth (no scan of these fixtures holds the head's teeth)
    face = out["face_3d"]
    assert (face["assessment"], face["sources"], face["mode"], face["review"]) == (
        "available", ["dental-face:1"], "research", "unreviewed")
    assert face["platform_blocks"] == ["face=face-scan:scale=unverified"] and "scale_unverified" in face["notices"]
    assert out["face_with_teeth"] == {"output_id": "face_with_teeth", "assessment": "not_assessed",
                                      "reason": "data_missing", "codes": ["no_result=face_registration"]}
    # phase 2: the fixture's fusion was made with dental-ct's own phantom crowns, no dental-seg document: the case
    # holds no scan the fusion read, so no jaw is placed and nothing of the merge is shown
    merged = out["roots_bone_merged_with_crowns"]
    assert (merged["assessment"], merged["reason"]) == ("not_assessed", "data_missing")
    assert merged["codes"] == ["registration=dental-ct:3:lower:link=transform_null",
                               "registration=dental-ct:3:upper:link=transform_null"]
    regs = {r["jaw"]: r for r in doc["registrations"]}
    assert {r["side"] for r in regs.values()} == {"laterality_not_cross_checked"}
    assert all(r["marks"] == ["mirror_not_excluded"] and r["level"] == "approximate" for r in regs.values())
    assert out["teeth_inventory_across_modalities"]["assessment"] == "available"
    assert out["occlusion_values"]["reason"] == "not_available_in_module_version"
    # the photo module's own contradiction (its midline against the scan) stands unresolved (brief 5.6)
    smile = out["smile_face_frontal"]
    assert smile["reason"] == "contradiction_unresolved"
    assert smile["codes"] and all(c.startswith("dental-photo:1:contradictions.") for c in smile["codes"])
    assert doc["contradictions"] == []


def test_each_reason_comes_from_the_check_that_failed(doc):
    d = copy.deepcopy(doc)
    seg = next(r for r in d["module_results"] if r["kind"] == "scan_segmentation")
    seg["refusal"] = {"codes": ["quality.flags=mixed_dentition_declared"]}
    assert _by_id(rebuild_outputs(d))["crowns_gingiva_numbering"]["reason"] == "module_refused"

    d = copy.deepcopy(doc)
    next(r for r in d["module_results"] if r["kind"] == "photo_analysis")["review"] = "rejected"
    assert _by_id(rebuild_outputs(d))["smile_face_frontal"]["reason"] == "rejected_by_clinician"

    d = copy.deepcopy(doc)
    next(r for r in d["module_results"] if r["kind"] == "cbct_analysis")["whole_result_blocked"] = True
    assert _by_id(rebuild_outputs(d))["roots_bone_canal_sinus_airway"]["reason"] == "module_blocked"

    d = copy.deepcopy(doc)
    next(r for r in d["module_results"] if r["kind"] == "cbct_analysis")["synthetic"] = False
    out = _by_id(rebuild_outputs(d))["roots_bone_canal_sinus_airway"]
    assert (out["reason"], out["codes"][0]) == ("not_available_in_module_version", "no_registered_model")


def test_the_numbers_wait_for_both_declarations(doc):
    """Without the dentition stage at a study, or without the age at a study, the numbers are withheld and the rest
    shown; both are declared per study (a child's scan and a later adult one of one case)."""
    d = copy.deepcopy(doc)
    scans = [s["study_key"] for s in d["studies"] if s["modality"] == "intraoral_scan"]
    for key in scans:
        d["clinical_input"]["dentition_stage"][key] = None
        d["null_reasons"][f"/clinical_input/dentition_stage/{key}"] = {"reason": "awaiting_clinician"}
    out = _by_id(rebuild_outputs(d))
    assert out["crowns_gingiva_numbering"]["platform_blocks"] == sorted(
        f"clinical_input.dentition_stage.{k}=null" for k in scans)
    assert "numbers_withheld" in out["crowns_gingiva_numbering"]["notices"]
    assert out["roots_bone_canal_sinus_airway"]["platform_blocks"] == []      # the CBCT keeps its declared stage
    assert out["ceph_profile_measurements"]["platform_blocks"] == []          # no tooth numbers
    assert problems_of(d) == []

    d = copy.deepcopy(doc)
    d["clinical_input"]["age_at_study"]["cbct"] = None
    d["null_reasons"]["/clinical_input/age_at_study/cbct"] = {"reason": "awaiting_clinician"}
    out = _by_id(rebuild_outputs(d))
    assert out["roots_bone_canal_sinus_airway"]["platform_blocks"] == ["clinical_input.age_at_study.cbct=null"]
    assert out["crowns_gingiva_numbering"]["platform_blocks"] == []           # the scans keep their declared age
    assert problems_of(d) == []


def test_a_contradiction_that_withholds_only_the_numbers_shows_the_rest(doc):
    """None is found in phase 1a (each found withholds the result), but the rule holds for one that would."""
    d = copy.deepcopy(doc)
    d["contradictions"] = [{"contradiction_id": "c1", "topic": "tooth_presence", "sources": ["clinical_input", "dental-ct:1"],
                            "codes": [], "withholds": "numbers", "resolved": False}]
    from dentalcase import capabilities as C
    of = {(v["module"], v["module_version"]): v["state"] for v in d["validation"]}
    roots = _by_id({"outputs": C.assess(d, of)})["roots_bone_canal_sinus_airway"]
    assert roots["platform_blocks"] == ["contradiction=c1"] and "numbers_withheld" in roots["notices"]


def test_a_frontal_output_needs_an_extraoral_frontal_photo(tmp_path):
    """Proposal П-3: with intraoral photos only, «Параметри посмішки й обличчя анфас» is not assessed."""
    io = _by_id(synthetic.make_case(tmp_path / "io", ("photo",), photo="intraoral_only"))["smile_face_frontal"]
    eo = _by_id(synthetic.make_case(tmp_path / "eo", ("photo",), photo="extraoral_only"))["smile_face_frontal"]
    assert io["reason"] == "data_missing" and io["codes"][0].startswith("missing_any=images.view_type=eo_frontal")
    assert eo["assessment"] == "available"
    failed = _by_id(synthetic.make_case(tmp_path / "f", ("photo",), photo="failed"))["smile_face_frontal"]
    assert failed["reason"] == "module_refused"


def test_a_refused_file_keeps_its_modality_from_being_shown(tmp_path):
    """A file the platform did not accept may be the newer result: nothing of that modality is shown."""
    out = _by_id(synthetic.make_case(tmp_path, ("cbct",), damaged=True))["roots_bone_canal_sinus_airway"]
    assert (out["reason"], out["codes"]) == ("result_not_accepted", ["dental-ct:1:not_json"])


def test_contradictions_are_found_not_resolved(tmp_path):
    """The platform names a contradiction and shows neither side as the answer: the clinician decides. Each one
    found withholds the whole result: with the declaration the module itself would have refused (dental-seg G-55)
    or blocked (dental-ct rule 3.6), or chose its norms by another age."""
    child = synthetic.make_case(tmp_path / "child", ("intraoral_scan", "cbct", "ceph"), clinical="child")
    found = sorted((c["topic"], c["sources"][1], c["withholds"]) for c in child["contradictions"])
    assert found == [("age", "dental-ceph:1", "result"), ("age", "dental-ct:1", "result"),
                     ("dentition_stage", "dental-ct:1", "result"), ("dentition_stage", "dental-seg:2", "result")]
    assert all(c["resolved"] is False for c in child["contradictions"])
    out = _by_id(child)
    assert out["crowns_gingiva_numbering"]["reason"] == "module_blocked"        # the upper scan: labelling deferred
    assert out["roots_bone_canal_sinus_airway"]["reason"] == "contradiction_unresolved"
    assert out["ceph_profile_measurements"]["reason"] == "contradiction_unresolved"
    lower = _by_id(synthetic.make_case(tmp_path / "lower", ("intraoral_scan",), clinical="child", jaws="lower"))
    assert lower["crowns_gingiva_numbering"] == {"output_id": "crowns_gingiva_numbering", "assessment": "not_assessed",
                                                 "reason": "contradiction_unresolved", "codes": ["contradiction=c1"]}
    adult = synthetic.make_case(tmp_path / "adult", ("intraoral_scan", "cbct", "ceph", "photo"), photo="extraoral_only")
    assert adult["contradictions"] == []


def test_the_age_dental_ct_read_is_read_as_dicom_writes_it(doc):
    d = copy.deepcopy(doc)
    ct = next(r for r in d["module_results"] if r["kind"] == "cbct_analysis")
    ct["contents"] = [c if not c.startswith("qa.dentition.age.value=") else "qa.dentition.age.value=035Y"
                      for c in ct["contents"]]
    found = capabilities.contradictions(d)
    assert [(c["topic"], c["codes"][-1]) for c in found] == [("age", "qa.dentition.age.value=35")]


def test_the_strictest_source_sets_review_validation_and_mode():
    assert capabilities._strictest_review(["confirmed", "unreviewed", "confirmed_with_changes"]) == "unreviewed"
    assert capabilities._strictest_validation(["validated_clinic", "not_validated"]) == "not_validated"


def test_mode_is_clinical_only_when_every_source_says_so(doc, tmp_path):
    out = _by_id(doc)
    assert out["crowns_gingiva_numbering"]["mode"] == "research"      # dental-seg writes no mode: never clinical
    assert "research_mode" in out["crowns_gingiva_numbering"]["notices"]
    clinical = _by_id(synthetic.make_case(tmp_path, ("cbct",), ct="clinical_mode"))["roots_bone_canal_sinus_airway"]
    assert clinical["mode"] == "clinical" and "not_validated_notice" in clinical["notices"]


@pytest.mark.parametrize("review,validation,mode,blocks,shown", [
    ("confirmed", "validated_clinic", "clinical", [], True),
    ("confirmed_with_changes", "validated_clinic", "clinical", [], True),
    ("confirmed", "validated_clinic", "clinical", ["clinical_input.dentition_stage=null"], False),
    ("unreviewed", "validated_clinic", "clinical", [], False),
    ("confirmed", "validated_public", "clinical", [], False),
    ("confirmed", "not_validated", "clinical", [], False),
    ("confirmed", "validated_clinic", "research", [], False),
])
def test_the_clinical_view_holds_only_validated_clinical_confirmed_findings(review, validation, mode, blocks, shown):
    """Brief 5.5 and hazard PLT-H05: the clinical view is empty until a module is validated on the clinic's data,
    runs in clinical mode and its finding is confirmed, with nothing withheld."""
    o = {"output_id": "x", "assessment": "available", "sources": ["dental-ct:1"], "review": review,
         "validation": validation, "mode": mode, "module_blocks": [], "platform_blocks": blocks, "notices": []}
    assert (capabilities.clinical_view({"outputs": [o]}) == [o]) is shown


def test_the_outputs_follow_the_matrix_order(doc):
    assert [o["output_id"] for o in doc["outputs"]] == [r["id"] for r in capabilities.matrix()["outputs"]]
    assert all(o["assessment"] in vocab.ASSESSMENTS for o in doc["outputs"])


def test_a_result_without_a_module_version_is_never_validated(monkeypatch):
    monkeypatch.setattr(capabilities, "validation_records", lambda: (
        {"module": "dental-seg", "module_version": "unknown", "state": "validated_clinic", "record": "x"},))
    of, entries = capabilities.validation_entries([{"module": "dental-seg", "module_version": None, "accepted": True}])
    assert of == {("dental-seg", "unknown"): "not_validated"} and "record" not in entries[0]


def test_the_stage_is_read_at_each_study(doc):
    """A mixed dentition declared at one scan and a permanent one at the other studies (a child followed into
    adulthood): only the scan declared mixed contradicts its numbered result (review of phase 1b, finding 5)."""
    d = copy.deepcopy(doc)
    d["clinical_input"]["dentition_stage"]["scan-lower"] = {"value": "mixed", "declared_by": "clinician"}
    d = rebuild_outputs(d)
    lower = next(r["result_id"] for r in d["module_results"] if r["study_key"] == "scan-lower")
    assert sorted((c["topic"], c["sources"][1]) for c in d["contradictions"]) == [("dentition_stage", lower)]
