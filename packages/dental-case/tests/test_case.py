"""The reference parser of the case document (PLT-CASE-01, PLT-CASE-02): the schema, then the rules no schema
states (every null has a reason, references point where they should)."""
from __future__ import annotations

import json

import pytest

from dentalcase import case

from conftest import problems_of


def test_a_built_case_is_valid_and_its_hash_is_canonical(doc, tmp_path):
    assert problems_of(doc) == []
    p = tmp_path / "case.json"
    p.write_text(json.dumps(doc, indent=3), encoding="utf-8")
    assert case.case_sha256(case.load(p)) == case.case_sha256(doc)        # layout does not change the hash
    assert case.canonical_bytes(doc) == case.canonical_bytes(json.loads(case.canonical_bytes(doc)))


@pytest.mark.parametrize("where", ["top", "study", "module_result", "output", "provenance"])
def test_an_unknown_field_is_an_error(doc, where):
    target = {"top": doc, "study": doc["studies"][0], "module_result": doc["module_results"][0],
              "output": doc["outputs"][0], "provenance": doc["provenance"]}[where]
    target["extra"] = 1
    found = problems_of(doc)
    assert found and all(p.startswith("schema: ") for p in found)


def test_a_null_without_a_reason_is_an_error(doc):
    doc["null_reasons"].pop("/previous_version_sha256")
    assert "null without a reason: /previous_version_sha256" in problems_of(doc)


def test_a_reason_for_a_value_that_is_not_null_is_an_error(doc):
    doc["null_reasons"]["/case_id"] = {"reason": "not_applicable"}
    assert any("/case_id" in p for p in problems_of(doc))


def test_a_reason_must_come_from_the_closed_list(doc):
    doc["null_reasons"]["/frames"] = {"reason": "unknown"}
    assert any("null_reasons" in p for p in problems_of(doc))


def test_duplicate_study_keys_and_result_ids_are_errors(doc):
    doc["studies"].append(dict(doc["studies"][0], result_ids=[]))
    assert any("duplicate study key" in p for p in problems_of(doc))


def test_a_result_belongs_to_exactly_its_study(doc):
    doc["studies"][0]["result_ids"] = []
    assert any("is in no study" in p for p in problems_of(doc))


def test_an_accepted_result_carries_its_kind_and_review(doc):
    doc["module_results"][0]["kind"] = None
    doc["null_reasons"]["/module_results/0/kind"] = {"reason": "not_provided_by_module"}
    assert any("accepted result" in p for p in problems_of(doc))


def test_an_output_rests_only_on_accepted_results(doc):
    available = next(o for o in doc["outputs"] if o["assessment"] == "available")
    available["sources"] = ["dental-seg:99"]
    assert any("output" in p and "dental-seg:99" in p for p in problems_of(doc))


def test_a_clinical_case_holds_no_synthetic_result(doc):
    doc["synthetic"] = False
    assert any("synthetic" in p for p in problems_of(doc))


def test_validate_raises_with_every_problem(doc):
    doc["extra"] = 1
    doc["null_reasons"].pop("/previous_version_sha256")
    with pytest.raises(case.CaseError) as e:
        case.validate(doc)
    assert len(e.value.problems) >= 1


def test_an_output_nobody_derived_is_an_error(doc):
    """What the platform derives is derived again: an edited output fails even when its form is valid."""
    available = next(o for o in doc["outputs"] if o["assessment"] == "available")
    available.update(review="confirmed", validation="validated_clinic", mode="clinical", notices=[])
    assert "outputs differ from what the results give" in problems_of(doc)


def test_a_face_output_made_available_from_a_scan_is_an_error(doc):
    i = next(i for i, o in enumerate(doc["outputs"]) if o["output_id"] == "face_3d")
    doc["outputs"][i] = {"output_id": "face_3d", "assessment": "available", "sources": ["dental-seg:1"],
                         "review": "unreviewed", "validation": "not_validated", "mode": "research",
                         "module_blocks": [], "platform_blocks": [], "notices": ["not_validated_notice"]}
    assert "outputs differ from what the results give" in problems_of(doc)


def test_a_contradiction_must_cite_accepted_results(doc):
    doc["contradictions"] = [{"contradiction_id": "c1", "topic": "age", "sources": ["clinical_input", "dental-ct:77"],
                              "codes": [], "withholds": "numbers", "resolved": False}]
    assert any("dental-ct:77" in p for p in problems_of(doc))


def test_the_validation_list_covers_the_accepted_module_versions(doc):
    doc["validation"] = []
    assert "validation does not list exactly the module versions of the accepted results" in problems_of(doc)


def test_a_validated_state_names_its_record_and_comes_only_from_the_validation_records(doc):
    """PLT-VAL-01 (brief 5.5): the shipped records are empty, so every module version is `not_validated`. A state
    written into the document without its decision-log record is refused; with a record the validation records do
    not hold, it is a state nobody derived."""
    assert doc["validation"] and {v["state"] for v in doc["validation"]} == {"not_validated"}
    v = doc["validation"][0]
    v["state"] = "validated_clinic"
    assert f"validation of {v['module']} {v['module_version']}: validated_clinic without a record" in problems_of(doc)
    v["record"] = "decisions.md"
    found = problems_of(doc)
    assert "validation differs from the validation records" in found and not any("without a record" in p for p in found)


def test_a_later_version_names_its_previous_one(doc):
    doc["case_version"] = 5
    assert "only version 1 names no previous version" in problems_of(doc)


def test_a_document_of_other_data_files_is_stale_not_invalid(doc):
    """An earlier version stays readable after a data file changed; its derived parts wait for a rebuild."""
    doc["provenance"]["capabilities_sha256"] = "0" * 64
    assert problems_of(doc) == [] and case.stale(doc) == ["capabilities.yaml"]
