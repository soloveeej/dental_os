"""The clinician's declarations (brief 4.6; PLT-RUN-04): one source of truth, the stage and the age per study,
declared by the clinician or by the assistant with the clinician's confirmation, never by anyone else; checked
values; `by` never in the case; the case is made again after a declaration."""
from __future__ import annotations

import json

import pytest

from dentalcase import build, declare, intake, manifest, roles

from test_orchestrate import ASSISTANT, CLINICIAN, CT, LANDMARKS, ct_parts, take_in


@pytest.fixture
def case_dir(tmp_path):
    return take_in(tmp_path, {**ct_parts(), "landmarks": LANDMARKS}, declare_all=False)


def test_the_clinician_declares_and_the_assistant_only_with_the_clinicians_confirmation(case_dir):
    doc = declare.declare(case_dir, CLINICIAN, dentition_stage={CT: "permanent"}, age_at_study={CT: (29, "years")})
    assert doc["dentition_stage"] == {CT: {"value": "permanent", "declared_by": "clinician", "by": CLINICIAN.id}}
    with pytest.raises(roles.PermissionDenied):
        declare.declare(case_dir, ASSISTANT, sex="female")
    with pytest.raises(roles.PermissionDenied):
        declare.declare(case_dir, ASSISTANT, sex="female", confirmed_by=roles.Actor("assistant", "asst-02"))
    doc = declare.declare(case_dir, ASSISTANT, sex="female", confirmed_by=roles.Actor("clinician", "clin-02"))
    assert doc["sex"] == {"value": "female", "declared_by": "assistant_confirmed_by_clinician", "by": "clin-02"}
    for role in ("patient", "admin", "auditor"):
        with pytest.raises(roles.PermissionDenied):
            declare.declare(case_dir, roles.Actor(role, "x"), sex="male")
    assert declare.load(case_dir)["sex"]["value"] == "female"


@pytest.mark.parametrize("kw", [
    {"dentition_stage": {CT: "adult"}}, {"dentition_stage": {"no-such-study": "mixed"}}, {"sex": "f"},
    {"age_at_study": {CT: (29, "decades")}},
    {"age_at_study": {CT: (-1, "years")}}, {"age_at_study": {CT: (29.5, "years")}},
    {"age_at_study": {CT: (True, "years")}}, {"age_at_study": {"no-such-study": (29, "years")}}, {},
])
def test_values_outside_the_vocabulary_are_refused(case_dir, kw):
    with pytest.raises(declare.DeclarationError):
        declare.declare(case_dir, CLINICIAN, **kw)
    assert not (case_dir / declare.FILE).exists()


def test_an_attachment_takes_no_age_and_nothing_is_declared_before_the_intake(tmp_path):
    case_dir = take_in(tmp_path, {"photo": b"%PDF-1.4\n"}, declare_all=False)
    (key,) = manifest.study_modalities(case_dir)
    with pytest.raises(declare.DeclarationError):
        declare.declare(case_dir, CLINICIAN, age_at_study={key: (29, "years")})
    with pytest.raises(declare.DeclarationError):
        declare.declare(tmp_path / "empty", CLINICIAN, sex="male")


def test_the_case_holds_the_declarations_per_study_without_who_declared_them(case_dir):
    declare.declare(case_dir, CLINICIAN, dentition_stage={CT: "mixed", "ceph-1": "permanent"}, sex="male",
                    age_at_study={CT: (10, "years")})
    doc = build.case.load(case_dir / "case.json")              # made again by the declaration
    assert doc["clinical_input"] == {
        "dentition_stage": {CT: {"value": "mixed", "declared_by": "clinician"},
                            "ceph-1": {"value": "permanent", "declared_by": "clinician"}},
        "age_at_study": {CT: {"value": 10, "unit": "years", "declared_by": "clinician"}, "ceph-1": None},
        "mandible_state": {CT: None, "ceph-1": None}, "days_from_anchor": {CT: None, "ceph-1": None},
        "sex": "male"}
    assert CLINICIAN.id not in json.dumps(doc) and build.verify(case_dir) == []


def test_the_mandible_state_and_the_day_of_each_study_are_declared_and_reach_the_case(case_dir):
    """П-17, П-18: the clinician declares each study's mandible state and day from the anchor; the study shows them,
    the case says who declared them, and an undeclared study stays unknown and undated."""
    declare.declare(case_dir, CLINICIAN, mandible_state={CT: "open_mouth"}, days_from_anchor={CT: -40})
    doc = build.case.load(case_dir / "case.json")
    study = {s["study_key"]: s for s in doc["studies"]}
    assert (study[CT]["mandible_state"], study[CT]["days_from_anchor"]) == ("open_mouth", -40)
    assert (study["ceph-1"]["mandible_state"], study["ceph-1"]["days_from_anchor"]) == ("unknown", None)
    assert doc["clinical_input"]["mandible_state"][CT] == {"value": "open_mouth", "declared_by": "clinician"}
    assert doc["clinical_input"]["days_from_anchor"][CT] == {"value": -40, "declared_by": "clinician"}
    assert CLINICIAN.id not in json.dumps(doc) and build.verify(case_dir) == []
    declare.declare(case_dir, CLINICIAN, days_from_anchor={CT: 3})           # declared again: replaced
    assert {s["study_key"]: s["days_from_anchor"] for s in build.case.load(case_dir / "case.json")["studies"]}[CT] == 3


@pytest.mark.parametrize("kwargs", [
    {"mandible_state": {CT: "unknown"}},          # not declared is unknown: nobody declares it
    {"mandible_state": {CT: "bite"}},
    {"days_from_anchor": {CT: 1.5}},
    {"days_from_anchor": {CT: True}},
    {"days_from_anchor": {CT: "12"}},
    {"days_from_anchor": {CT: 45657}},
    {"days_from_anchor": {CT: -45657}},
])
def test_a_mandible_state_or_a_day_out_of_the_lists_is_refused(case_dir, kwargs):
    with pytest.raises(declare.DeclarationError):
        declare.declare(case_dir, CLINICIAN, **kwargs)
    assert declare.load(case_dir) == declare.empty()


@pytest.mark.parametrize("edit", [
    lambda d: d["dentition_stage"][CT].update(declared_by="patient"),
    lambda d: d["dentition_stage"][CT].update(by="a1234567890"),           # five digits in a row: not a pseudonym
    lambda d: d["dentition_stage"][CT].update(by="clin\n"),
    lambda d: d.update(dentition_stage="permanent"),                       # the earlier, case-wide form
])
def test_an_edited_declarations_file_is_refused(case_dir, edit):
    declare.declare(case_dir, CLINICIAN, dentition_stage={CT: "permanent"})
    path = case_dir / declare.FILE
    doc = json.loads(path.read_text(encoding="utf-8"))
    edit(doc)
    path.write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(declare.DeclarationError):
        declare.load(case_dir)
    with pytest.raises(declare.DeclarationError):
        manifest.compose(case_dir)


def test_the_intake_takes_no_declaration(tmp_path):
    with pytest.raises(intake.IntakeError):
        intake.intake(tmp_path, tmp_path / "c", {"case_id": "SYNTHPT1", "synthetic": True,
                                                 "clinical_input": {"sex": "male"}}, CLINICIAN)


def test_an_actor_id_is_a_pseudonym():
    for bad in ("Dr Smith", "ivan.petrenko", "clin-12345", "", "1abc", "x" * 33, "clin\n", None):
        with pytest.raises(ValueError):
            roles.Actor("clinician", bad)
    assert roles.Actor("clinician", "clin-1234").id == "clin-1234"


def test_a_declaration_takes_the_runs_results_out_until_the_next_run(case_dir):
    from test_orchestrate import FakeModules, fake_env
    from dentalcase import orchestrate

    declare.declare(case_dir, CLINICIAN, dentition_stage={CT: "permanent"}, age_at_study={CT: (29, "years")})
    orchestrate.run(case_dir, CLINICIAN, fake_env(FakeModules()))
    assert [r for r in build.case.load(case_dir / "case.json")["module_results"] if "-run-" in r["path"]]
    declare.declare(case_dir, CLINICIAN, age_at_study={CT: (12, "years")})
    stored = build.case.load(case_dir / "case.json")
    assert stored["clinical_input"]["age_at_study"][CT]["value"] == 12
    assert not [r for r in stored["module_results"] if "-run-" in r["path"]]
    assert build.verify(case_dir) == []


def test_verify_finds_a_manifest_its_sources_no_longer_say(case_dir):
    from dentalcase import page

    declare.declare(case_dir, CLINICIAN, dentition_stage={CT: "permanent"})
    assert build.verify(case_dir) == []
    path = case_dir / declare.FILE
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc["dentition_stage"][CT]["value"] = "mixed"
    path.write_text(json.dumps(doc), encoding="utf-8")       # written around declare(): nothing made again
    assert build.verify(case_dir) == ["stale: manifest.json"]
    stored = build.case.load(case_dir / "case.json")
    with pytest.raises(ValueError):                           # the page does not show a case its folder disowns
        page.render(stored, actor=CLINICIAN, case_dir=case_dir)


def test_a_declaration_whose_case_cannot_be_written_is_kept_and_the_case_is_not_shown(case_dir, monkeypatch):
    """Re-check N2: another write holds the case past the wait: the declaration is saved, the stored case is now
    older than its folder, and nothing shows it as current until the next intake, declaration or run."""
    from dentalcase import locks, page

    monkeypatch.setattr(build, "WRITE_WAIT", 0.2)
    with locks.exclusive(case_dir / build.LOCK, "a write"):
        with pytest.raises(locks.Busy):
            declare.declare(case_dir, CLINICIAN, age_at_study={CT: (12, "years")})
    assert declare.load(case_dir)["age_at_study"][CT]["value"] == 12
    stored = build.case.load(case_dir / "case.json")
    assert build.verify(case_dir) != []
    with pytest.raises(ValueError):
        page.render(stored, actor=CLINICIAN, case_dir=case_dir)
    manifest.refresh(case_dir)
    assert build.verify(case_dir) == []
