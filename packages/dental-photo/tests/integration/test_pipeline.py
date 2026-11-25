import json

import pytest

from photoanalysis.cli import main
from photoanalysis.contracts import validate_result
from photoanalysis.pipeline.run import run_case
from photoanalysis.testing import SyntheticTruth, synthetic_case


def _params(doc):
    return {(p["key"], p["fdi"]): p for p in doc["parameters"]}


@pytest.fixture(scope="module")
def direct():
    case, _ = synthetic_case()
    return run_case(case)


def test_result_satisfies_the_contract(direct):
    assert direct.problems == []
    assert validate_result(direct.result) == []
    doc = direct.result
    assert doc["status"] == "partial"  # profile, buccal and occlusal views are not part of the synthetic case
    assert {w["code"] for w in doc["warnings"]} >= {"PROTOCOL_INCOMPLETE"}
    assert doc["summary"]["text"].startswith("Оцінка за 4 знімками")


def test_mm_only_with_calibration_everywhere(direct):
    doc = direct.result
    cals = {c["calibration_id"]: c for c in doc["calibrations"]}
    for p in doc["parameters"]:
        if p["unit"] == "mm":
            c = cals[p["calibration_id"]]
            assert c["status"] == "ok" and c["image_id"] in p["source_image_ids"]
    for pi in doc["planner_inputs"]:
        if pi["unit"] == "mm":
            assert pi["calibration_id"] in cals


def test_mirrored_selfie_is_flipped_back_and_gives_the_same_answer(direct):
    case, _ = synthetic_case(mirrored_smile=True)
    mirrored = run_case(case)
    assert mirrored.problems == []
    img = next(i for i in mirrored.result["images"] if i["image_id"] == "img_smile")
    assert img["parity"]["value"] == "mirrored" and img["flip_applied"] is True
    a, b = _params(direct.result), _params(mirrored.result)
    for key in ("smile.midline.upper_to_facial_offset", "smile.occlusal_cant.interpupillary", "smile.commissure_cant"):
        assert b[(key, None)]["value"] == pytest.approx(a[(key, None)]["value"], abs=0.1)
    assert b[("smile.gingival_display", 13)]["value"] == pytest.approx(a[("smile.gingival_display", 13)]["value"], abs=0.15)


def test_unconfirmed_parity_withholds_the_midline_from_block_3():
    case, _ = synthetic_case()
    for ann in case.annotations.values():
        ann.parity = None
    res = run_case(case)
    assert res.problems == []
    pi = {x["key"]: x for x in res.result["planner_inputs"]}
    assert not pi["target.upper_midline_shift"]["usable"]
    assert "PARITY_UNDETERMINED" in pi["target.upper_midline_shift"]["blocking_reasons"]
    assert res.result["needs_review"]["required"] is True
    assert any(r["code"] == "PARITY_UNDETERMINED" for r in res.result["needs_review"]["reasons"])


def test_ipr_between_scan_and_photos_disables_l1():
    from photoanalysis.core.types import TreatmentEvent

    case, _ = synthetic_case()
    case.treatment_events = [TreatmentEvent("ipr", (11, 21), 0, "treatment_plan")]
    res = run_case(case)
    assert res.problems == []
    doc = res.result
    assert any(w["code"] == "L1_STATE_MISMATCH" for w in doc["warnings"])
    up = _params(doc)[("smile.midline.upper_to_facial_offset", None)]
    assert up["unit"] == "ratio" and up["calibration_id"] is None
    assert all(c["status"] == "failed" for c in doc["calibrations"] if c["kind"] == "stl_tooth_scale")


def test_photo_scan_date_gap_is_reported():
    case, _ = synthetic_case()
    for inp in case.images:
        inp.capture_day = -41
    res = run_case(case)
    codes = [c["code"] for c in res.result["contradictions"]]
    assert "PHOTO_SCAN_DATE_GAP" in codes
    assert any(w["code"] == "L1_STATE_MISMATCH" for w in res.result["warnings"])


def test_demo_cli(tmp_path, capsys):
    assert main(["demo", "--out", str(tmp_path)]) == 0
    doc = json.loads((tmp_path / "result.json").read_text(encoding="utf-8"))
    assert validate_result(doc) == []
    assert (tmp_path / doc["overlays"][0]["uri"]).read_text(encoding="utf-8").startswith("<svg")
    assert "ймовірно" in capsys.readouterr().out


def test_case_folder_cli(tmp_path):
    import yaml

    from photoanalysis.testing import encode_jpeg, synthetic_image, to_annotation

    t = SyntheticTruth()
    si = synthetic_image("eo_frontal_smile", "smile", truth=t)
    (tmp_path / "smile.jpg").write_bytes(encode_jpeg(si))
    ann = to_annotation(si)
    (tmp_path / "annotations.json").write_text(json.dumps({"images": {"smile.jpg": {
        "view": {"view_type": "eo_frontal_smile"}, "parity": "direct",
        "landmarks": {n: [x, y, m] for n, (x, y, m) in ann.landmarks.items()},
        "polygons": [{"class": c, "points": q.tolist()} for c, q in ann.polygons]}}}), encoding="utf-8")
    (tmp_path / "case.yaml").write_text(yaml.safe_dump({
        "case_id": "K_TEST", "patient": {"age_years": 31, "sex": "female"},
        "images": [{"file": "smile.jpg", "view": "eo_frontal_smile", "day": 0}], "timepoint": {"days_from_anchor": 0,
                                                                                            "kind": "initial", "index": 0},
        "annotations": "annotations.json",
        "head_poses": {"smile.jpg": {"yaw_deg": 0.5, "pitch_deg": 1.0, "roll_deg": 0.0, "sigma_deg": 2.0, "source": "mediapipe"}},
        "scan": {"id": "K_TEST_upper", "widths_mm": {11: 8.6, 21: 8.6, "sigma": 0.05}, "crowns_mm": {11: [10.0, 0.1], 21: [10.0, 0.1]},
                 "occlusion_verified": True}}), encoding="utf-8")
    assert main(["analyze", str(tmp_path), "--out", str(tmp_path / "out")]) == 0
    doc = json.loads((tmp_path / "out" / "result.json").read_text(encoding="utf-8"))
    up = _params(doc)[("smile.midline.upper_to_facial_offset", None)]
    assert up["unit"] == "mm" and up["value"] == pytest.approx(1.5, abs=0.2)


def test_privacy_of_the_result(direct, tmp_path):
    case, _ = synthetic_case()
    res = run_case(case, out_dir=tmp_path)
    text = json.dumps(res.result, ensure_ascii=False)
    assert "original_filename" not in text            # file names often carry the patient's name
    assert all(i["normalization"]["gps_removed"] is True for i in res.result["images"])
    for ov in res.result["overlays"]:
        svg = (tmp_path / ov["uri"]).read_text(encoding="utf-8")
        assert "<image" not in svg and "base64" not in svg   # marks only, never pixels of the face


def test_per_tooth_planner_inputs_follow_their_parameters(direct):
    doc = direct.result
    params = {p["parameter_id"]: p for p in doc["parameters"]}
    gd = [pi for pi in doc["planner_inputs"] if pi["key"] == "constraint.gingival_display"]
    assert {pi["fdi"] for pi in gd} == {13, 12, 11, 21, 22, 23}
    for pi in gd:
        p = params[pi["parameter_id"]]
        assert p["fdi"] == pi["fdi"] and p["value"] == pi["value"] and pi["laterality"] == p["laterality"]
