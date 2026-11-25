"""Contract tests: the examples validate, and the clinical rules encoded in the schema reject bad results.

Rules JSON Schema cannot express (cross-references, thresholds from config) are checked in
`check_references`, the same function the service runs before it stores a result; with the configuration,
`validate_result` also holds the texts to the numbers. The examples are results of the pipeline
(`scripts/make_examples.py`, audit 17.11.2026 P1-02), so every mutation below starts from a real result.
"""
import copy
import importlib.util
import json
import pathlib

import pytest
from jsonschema import Draft202012Validator, FormatChecker

from photoanalysis.contracts import check_references, validate_result

ROOT = pathlib.Path(__file__).resolve().parents[2]
SCHEMA = json.loads((ROOT / "schemas/photo-analysis-result.schema.json").read_text(encoding="utf-8"))
CONSUMER = json.loads((ROOT / "schemas/consumer/photo-analysis-result.consumer.schema.json").read_text(encoding="utf-8"))
EXAMPLE = json.loads((ROOT / "schemas/examples/mvp-case-example.json").read_text(encoding="utf-8"))
EXAMPLES = ["mvp-case-example.json", "mvp-case-example.compact.json"]
VALIDATOR = Draft202012Validator(SCHEMA, format_checker=FormatChecker())


def errors(doc):
    return list(VALIDATOR.iter_errors(doc))


def param(doc, pid):
    return next(p for p in doc["parameters"] if p["parameter_id"] == pid)


def planner(doc, key, usable=None):
    return next(pi for pi in doc["planner_inputs"] if pi["key"] == key and (usable is None or pi["usable"] is usable))


def image(doc, iid):
    return next(i for i in doc["images"] if i["image_id"] == iid)


def calibration(doc, kind):
    return next(c for c in doc["calibrations"] if c["kind"] == kind)


def load(name):
    return json.loads((ROOT / "schemas/examples" / name).read_text(encoding="utf-8"))


def _make_examples():
    spec = importlib.util.spec_from_file_location("make_examples", ROOT / "scripts/make_examples.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_schema_is_valid_draft_2020_12():
    Draft202012Validator.check_schema(SCHEMA)
    Draft202012Validator.check_schema(CONSUMER)


@pytest.mark.parametrize("name", EXAMPLES)
def test_examples_validate(name):
    assert errors(load(name)) == []


@pytest.mark.parametrize("name", EXAMPLES)
def test_examples_cross_references(name, cfg):
    assert check_references(load(name)) == []
    assert validate_result(load(name), cfg) == []          # the texts say the numbers, too


@pytest.mark.parametrize("name", EXAMPLES)
def test_examples_are_the_generated_ones(name):
    """The examples are what the pipeline gives today: regenerated and compared (P1-02)."""
    mk = _make_examples()
    assert mk.render(mk.EXAMPLES[name]()) == (ROOT / "schemas/examples" / name).read_text(encoding="utf-8"), \
        "run scripts/make_examples.py"


def test_mm_requires_calibration():
    doc = copy.deepcopy(EXAMPLE)
    param(doc, "p_smile_midline_upper_to_facial_offset")["calibration_id"] = None
    assert errors(doc)


def test_planner_mm_requires_calibration():
    doc = copy.deepcopy(EXAMPLE)
    planner(doc, "target.lower_midline_shift")["calibration_id"] = None
    assert errors(doc)


def test_photo_contradiction_in_mm_requires_calibration():
    doc = copy.deepcopy(EXAMPLE)
    doc["contradictions"][0]["sources"][0].update({"unit": "mm", "value": 1.6, "calibration_id": None})
    assert errors(doc)


def test_calibration_required_ratio_needs_calibration():
    doc = copy.deepcopy(EXAMPLE)
    param(doc, "p_face_thirds").update({"calibration_required": True, "calibration_id": None})
    assert errors(doc)


def test_undetermined_has_no_value():
    doc = copy.deepcopy(EXAMPLE)
    param(doc, "p_smile_midline_angulation")["value"] = 0.5
    assert errors(doc)


def test_undetermined_needs_reason_and_no_flag():
    doc = copy.deepcopy(EXAMPLE)
    param(doc, "p_smile_midline_angulation")["flag"] = "within_norm"
    assert errors(doc)


def test_category_value_must_be_string():
    doc = copy.deepcopy(EXAMPLE)
    param(doc, "p_smile_arc")["value"] = 1.0
    assert errors(doc)


def test_3d_only_is_not_reported_from_photos():
    doc = copy.deepcopy(EXAMPLE)
    param(doc, "p_face_thirds")["reliability_class"] = "3d_only"
    assert errors(doc)


def test_unverified_norm_gives_no_flag():
    doc = copy.deepcopy(EXAMPLE)
    param(doc, "p_rest_incisor_display")["flag"] = "within_norm"
    assert errors(doc)


def test_norm_in_other_unit_gives_no_flag():
    doc = copy.deepcopy(EXAMPLE)
    p = param(doc, "p_smile_midline_upper_to_facial_offset")
    p["norm_range"].update(verified=True, unit="ratio")
    p["flag"] = "within_norm"
    assert errors(doc)
    p["flag"] = "not_evaluated"
    assert errors(doc) == []


def test_usable_planner_input_has_no_blocking_reasons():
    doc = copy.deepcopy(EXAMPLE)
    planner(doc, "target.lower_midline_shift")["blocking_reasons"] = ["LOW_CONFIDENCE"]
    assert errors(doc)


def test_unusable_planner_input_needs_reason():
    doc = copy.deepcopy(EXAMPLE)
    planner(doc, "target.upper_midline_shift", usable=False)["blocking_reasons"] = []
    assert errors(doc)


def test_planner_role_matches_key_prefix():
    doc = copy.deepcopy(EXAMPLE)
    planner(doc, "target.lower_midline_shift")["role"] = "constraint"
    assert errors(doc)


def test_side_dependent_input_needs_determined_parity():
    doc = copy.deepcopy(EXAMPLE)
    image(doc, "img_smile")["parity"] = {"value": "undetermined", "confidence": 0.9, "threshold": 0.98,
                                          "evidence": ["case_consistency"]}
    assert errors(doc) == []
    assert any("undetermined parity" in p for p in check_references(doc))


def test_parity_decision_below_threshold_is_rejected():
    doc = copy.deepcopy(EXAMPLE)
    image(doc, "img_apart")["parity"] = {"value": "direct", "confidence": 0.97, "threshold": 0.98,
                                          "evidence": ["case_consistency"]}
    assert any("below its threshold" in p for p in check_references(doc))


def test_planner_input_must_match_its_parameter():
    doc = copy.deepcopy(EXAMPLE)
    planner(doc, "target.lower_midline_shift")["value"] = 2.4
    assert any("value differs" in p for p in check_references(doc))


def test_approved_review_needs_who_and_when():
    doc = copy.deepcopy(EXAMPLE)
    doc["doctor_review"]["status"] = "approved"
    assert errors(doc)


def test_only_a_doctor_approves():
    doc = copy.deepcopy(EXAMPLE)
    doc["doctor_review"].update({"status": "approved", "who": {"user_id": "u_admin", "role": "admin"}, "when": "2090-01-01T09:00:00Z"})
    assert errors(doc)
    doc["doctor_review"]["who"]["role"] = "doctor"
    assert errors(doc) == []


def test_undetermined_parity_cannot_flip():
    doc = copy.deepcopy(EXAMPLE)
    img = image(doc, "img_buccal")
    assert img["parity"]["value"] == "undetermined"
    img["flip_applied"] = True
    assert errors(doc)


def test_tooth_segment_needs_fdi_and_others_have_none():
    doc = copy.deepcopy(EXAMPLE)
    seg = image(doc, "img_smile")["segments"][0]
    assert seg["class"] != "tooth"
    seg["fdi"] = 11
    assert errors(doc)
    seg["fdi"] = None
    seg["class"] = "tooth"
    del seg["fdi"]
    assert errors(doc)


def test_invalid_fdi_rejected():
    doc = copy.deepcopy(EXAMPLE)
    param(doc, "p_smile_gingival_display_11")["fdi"] = 19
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
    calibration(doc, "scale_transfer")["reference"]["source_calibration_id"] = None
    assert errors(doc)


def test_summary_sentences_point_at_evidence():
    doc = copy.deepcopy(EXAMPLE)
    doc["summary"]["sentences"][0]["image_ids"] = []
    assert errors(doc)


def test_original_file_name_is_refused():
    """P1-03: file names often carry the patient's name; the result has no place for one."""
    doc = copy.deepcopy(EXAMPLE)
    doc["images"][0]["original_filename"] = "photo.jpg"
    assert errors(doc)


def test_a_view_named_by_the_assistant_is_its_own_source():
    doc = copy.deepcopy(EXAMPLE)
    doc["images"][0]["view_source"] = "assistant"
    assert errors(doc) == []
    doc["images"][0]["view_source"] = "receptionist"
    assert errors(doc)


# --- Q5 (doctor's decision of 30.10.2026) held by the contract, audit P1-02 ---------------------------------------
def _l1(doc):
    return next(c for c in doc["calibrations"] if c["kind"] == "stl_tooth_scale" and c["status"] == "ok")


@pytest.mark.parametrize("q5,expected", [
    ({"photo_day": -41, "scan_day": 0}, "41 days apart"),                    # the old example 8.2
    ({"photo_day": 31, "scan_day": 0}, "31 days apart"),
    ({"photo_day": None, "same_timepoint_by_doctor": False}, "undated photo"),
    ({"scan_day": None, "same_timepoint_by_doctor": False}, "undated photo or scan"),     # audit P2-01
    ({"max_date_gap_days": 45}, "exceeds 30"),
])
def test_q5_l1_ok_only_within_its_condition(q5, expected):
    doc = copy.deepcopy(EXAMPLE)
    _l1(doc)["reference"]["q5"].update(q5)
    assert errors(doc) == []
    assert any(expected in p for p in check_references(doc))


def test_q5_holds_for_an_undated_photo_the_doctor_confirmed():
    doc = copy.deepcopy(EXAMPLE)
    _l1(doc)["reference"]["q5"].update(photo_day=None, same_timepoint_by_doctor=True)
    assert check_references(doc) == []


def test_q5_no_l1_on_an_image_with_a_date_gap_and_no_ok_without_its_record():
    doc = copy.deepcopy(EXAMPLE)
    cal = _l1(doc)
    doc["contradictions"].append({"contradiction_id": "c_099", "code": "PHOTO_SCAN_DATE_GAP", "severity": "low",
                                  "text": "x", "parameter_ids": [],
                                  "sources": [{"kind": "photo", "ref": cal["image_id"], "value": -41, "unit": "day",
                                               "calibration_id": None},
                                              {"kind": "stl", "ref": "scan", "value": 0, "unit": "day",
                                               "calibration_id": None}]})
    assert any("date gap" in p for p in check_references(doc))
    doc = copy.deepcopy(EXAMPLE)
    del _l1(doc)["reference"]["q5"]
    assert any("without the record of its Q5" in p for p in check_references(doc))
    doc = copy.deepcopy(EXAMPLE)
    _l1(doc)["failure_reasons"] = ["photo_date_gap"]
    assert any("ok with failure reasons" in p for p in check_references(doc))


def test_consumer_schema_is_generated_and_tolerates_new_fields():
    spec = importlib.util.spec_from_file_location("mk", ROOT / "scripts/make_consumer_schema.py")
    mk = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mk)
    assert mk.consumer_schema(SCHEMA) == CONSUMER
    doc = copy.deepcopy(EXAMPLE)
    doc["parameters"][0]["added_in_1_2"] = 0.3
    assert errors(doc)
    assert list(Draft202012Validator(CONSUMER, format_checker=FormatChecker()).iter_errors(doc)) == []
