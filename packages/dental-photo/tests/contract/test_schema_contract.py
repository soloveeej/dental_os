"""Contract tests: the examples validate, and the clinical rules encoded in the schema reject bad results.

Rules JSON Schema cannot express (cross-references, thresholds from config) are checked in
`check_references`, the same function the service runs before it stores a result.
"""
import copy
import json
import pathlib

import pytest
from jsonschema import Draft202012Validator, FormatChecker

from photoanalysis.contracts import check_references

ROOT = pathlib.Path(__file__).resolve().parents[2]
SCHEMA = json.loads((ROOT / "schemas/photo-analysis-result.schema.json").read_text(encoding="utf-8"))
CONSUMER = json.loads((ROOT / "schemas/consumer/photo-analysis-result.consumer.schema.json").read_text(encoding="utf-8"))
EXAMPLE = json.loads((ROOT / "schemas/examples/mvp-case-example.json").read_text(encoding="utf-8"))
EXAMPLES = ["mvp-case-example.json", "mvp-case-example.compact.json"]
VALIDATOR = Draft202012Validator(SCHEMA, format_checker=FormatChecker())
SIDE_DEPENDENT_VIEWS = {"eo_frontal_rest", "eo_frontal_lips_apart", "eo_frontal_smile", "eo_smile_closeup",
                        "io_frontal_occlusion", "io_frontal_open", "io_buccal", "io_occlusal", "io_overjet"}


def errors(doc):
    return list(VALIDATOR.iter_errors(doc))


def param(doc, pid):
    return next(p for p in doc["parameters"] if p["parameter_id"] == pid)


def load(name):
    return json.loads((ROOT / "schemas/examples" / name).read_text(encoding="utf-8"))


def test_schema_is_valid_draft_2020_12():
    Draft202012Validator.check_schema(SCHEMA)
    Draft202012Validator.check_schema(CONSUMER)


@pytest.mark.parametrize("name", EXAMPLES)
def test_examples_validate(name):
    assert errors(load(name)) == []


@pytest.mark.parametrize("name", EXAMPLES)
def test_examples_cross_references(name):
    assert check_references(load(name)) == []


def test_mm_requires_calibration():
    doc = copy.deepcopy(EXAMPLE)
    param(doc, "p_001")["calibration_id"] = None
    assert errors(doc)


def test_planner_mm_requires_calibration():
    doc = copy.deepcopy(EXAMPLE)
    doc["planner_inputs"][0]["calibration_id"] = None
    assert errors(doc)


def test_photo_contradiction_in_mm_requires_calibration():
    doc = copy.deepcopy(EXAMPLE)
    doc["contradictions"][0]["sources"][0].update({"unit": "mm", "value": 1.6, "calibration_id": None})
    assert errors(doc)


def test_calibration_required_ratio_needs_calibration():
    doc = copy.deepcopy(EXAMPLE)
    p = param(doc, "p_002")
    p.update({"calibration_required": True, "calibration_id": None})
    assert errors(doc)


def test_undetermined_has_no_value():
    doc = copy.deepcopy(EXAMPLE)
    param(doc, "p_007")["value"] = 0.5
    assert errors(doc)


def test_undetermined_needs_reason_and_no_flag():
    doc = copy.deepcopy(EXAMPLE)
    param(doc, "p_007")["flag"] = "within_norm"
    assert errors(doc)


def test_category_value_must_be_string():
    doc = copy.deepcopy(EXAMPLE)
    param(doc, "p_006")["value"] = 1.0
    assert errors(doc)


def test_3d_only_is_not_reported_from_photos():
    doc = copy.deepcopy(EXAMPLE)
    param(doc, "p_002")["reliability_class"] = "3d_only"
    assert errors(doc)


def test_unverified_norm_gives_no_flag():
    doc = copy.deepcopy(EXAMPLE)
    param(doc, "p_004")["flag"] = "within_norm"
    assert errors(doc)


def test_norm_in_other_unit_gives_no_flag():
    doc = copy.deepcopy(EXAMPLE)
    param(doc, "p_001")["norm_range"]["unit"] = "ratio"
    assert errors(doc)
    param(doc, "p_001")["flag"] = "not_evaluated"
    assert errors(doc) == []


def test_usable_planner_input_has_no_blocking_reasons():
    doc = copy.deepcopy(EXAMPLE)
    doc["planner_inputs"][0]["blocking_reasons"] = ["LOW_CONFIDENCE"]
    assert errors(doc)


def test_unusable_planner_input_needs_reason():
    doc = copy.deepcopy(EXAMPLE)
    doc["planner_inputs"][1]["blocking_reasons"] = []
    assert errors(doc)


def test_planner_role_matches_key_prefix():
    doc = copy.deepcopy(EXAMPLE)
    doc["planner_inputs"][0]["role"] = "constraint"
    assert errors(doc)


def test_side_dependent_input_needs_determined_parity():
    doc = copy.deepcopy(EXAMPLE)
    img = doc["images"][0]
    img["parity"] = {"value": "undetermined", "confidence": 0.9, "threshold": 0.98, "evidence": ["case_consistency"]}
    assert errors(doc) == []
    assert any("undetermined parity" in p for p in check_references(doc))


def test_parity_decision_below_threshold_is_rejected():
    doc = copy.deepcopy(EXAMPLE)
    doc["images"][1]["parity"]["confidence"] = 0.97
    assert any("below its threshold" in p for p in check_references(doc))


def test_planner_input_must_match_its_parameter():
    doc = copy.deepcopy(EXAMPLE)
    doc["planner_inputs"][0]["value"] = 2.4
    assert any("value differs" in p for p in check_references(doc))


def test_approved_review_needs_who_and_when():
    doc = copy.deepcopy(EXAMPLE)
    doc["doctor_review"]["status"] = "approved"
    assert errors(doc)


def test_only_a_doctor_approves():
    doc = copy.deepcopy(EXAMPLE)
    doc["doctor_review"].update({"status": "approved", "who": {"user_id": "u_admin", "role": "admin"}, "when": "2026-10-30T09:00:00Z"})
    assert errors(doc)
    doc["doctor_review"]["who"]["role"] = "doctor"
    assert errors(doc) == []


def test_undetermined_parity_cannot_flip():
    doc = copy.deepcopy(EXAMPLE)
    doc["images"][3]["flip_applied"] = True
    assert errors(doc)


def test_tooth_segment_needs_fdi_and_others_have_none():
    doc = copy.deepcopy(EXAMPLE)
    seg = doc["images"][0]["segments"][0]
    seg["fdi"] = 11
    assert errors(doc)
    seg["fdi"] = None
    seg["class"] = "tooth"
    del seg["fdi"]
    assert errors(doc)


def test_invalid_fdi_rejected():
    doc = copy.deepcopy(EXAMPLE)
    param(doc, "p_005")["fdi"] = 19
    assert errors(doc)


def test_complete_protocol_has_no_missing_slots():
    doc = copy.deepcopy(EXAMPLE)
    doc["protocol"]["complete"] = True
    assert errors(doc)


def test_gps_must_be_removed():
    doc = copy.deepcopy(EXAMPLE)
    doc["images"][0]["normalization"]["gps_removed"] = False
    assert errors(doc)


@pytest.mark.parametrize("field", ["calibration_id", "image_id", "kind"])
def test_calibration_required_fields(field):
    doc = copy.deepcopy(EXAMPLE)
    del doc["calibrations"][0][field]
    assert errors(doc)


def test_scale_transfer_needs_source():
    doc = copy.deepcopy(EXAMPLE)
    doc["calibrations"][1]["reference"]["source_calibration_id"] = None
    assert errors(doc)


def test_summary_sentences_point_at_evidence():
    doc = copy.deepcopy(EXAMPLE)
    doc["summary"]["sentences"][0]["image_ids"] = []
    assert errors(doc)


def test_consumer_schema_is_generated_and_tolerates_new_fields():
    import importlib.util
    spec = importlib.util.spec_from_file_location("mk", ROOT / "scripts/make_consumer_schema.py")
    mk = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mk)
    assert mk.consumer_schema(SCHEMA) == CONSUMER
    doc = copy.deepcopy(EXAMPLE)
    doc["parameters"][0]["added_in_1_1"] = 0.3
    assert errors(doc)
    assert list(Draft202012Validator(CONSUMER, format_checker=FormatChecker()).iter_errors(doc)) == []
