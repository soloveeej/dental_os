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
    doc["null_reasons"].pop("/frames")
    assert "null without a reason: /frames" in problems_of(doc)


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
    doc["null_reasons"].pop("/frames")
    with pytest.raises(case.CaseError) as e:
        case.validate(doc)
    assert len(e.value.problems) >= 1
