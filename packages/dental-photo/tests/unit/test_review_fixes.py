"""Regression tests for the findings of the independent review (30.10.2026)."""
import copy

import numpy as np
import pytest

from photoanalysis.analyzers.crosscheck.checks import scale_plausibility
from photoanalysis.analyzers.parity.fusion import ParityEvidence, decide_parity
from photoanalysis.analyzers.smile.frontal import (FrontalContext, compute_frontal_parameters, p_lip_line,
                                                   p_smile_display_ratio)
from photoanalysis.calibration.l1 import StlIncisorWidths, calibrate_case, compute_l1
from photoanalysis.contracts import check_references
from photoanalysis.core.mirror import mirror_name
from photoanalysis.core.types import (Calibration, ImageState, Landmark, NormalizedImage, ParityDecision, QCResult,
                                      TreatmentEvent, ViewPrediction)
from photoanalysis.testing import SyntheticTruth, synthetic_image

W = StlIncisorWidths(8.6, 8.6, 0.05, 0)


def _smile(truth=None, **kw):
    s = synthetic_image("eo_frontal_smile", "img_s", truth=truth or SyntheticTruth(), **kw).state
    s.parity = ParityDecision("direct", 1.0, ["doctor"])
    return s


def _ctx(cfg, states, with_stl=True, extra_cals=()):
    cals, _ = calibrate_case(states, cfg, W if with_stl else None)
    return FrontalContext(cfg, "case_r", list(cals) + list(extra_cals), {11: (10.0, 0.1), 21: (10.0, 0.1)}, states)


def test_estimated_zenith_under_the_lip_is_not_a_visible_crown(cfg):
    t = SyntheticTruth(gingival_display_mm=-4.0)   # lip covers 4 mm of a 10 mm crown: 60 % visible
    s = _smile(t)
    for n in ("gz_11", "gz_21"):
        s.landmarks[n].visibility = "estimated"   # annotator's guess under the lip (spec 12.2)
    ctx = _ctx(cfg, [s])
    assert p_lip_line(s, ctx).value == "low"
    assert p_smile_display_ratio(s, ctx).value == pytest.approx(0.6, abs=0.05)


def test_lip_line_needs_the_upper_lip(cfg):
    s = _smile()
    s.masks = [m for m in s.masks if m.cls != "lip_upper"]
    params, _ = compute_frontal_parameters(_ctx(cfg, [s]), ["smile.lip_line"])
    assert params[0].status == "undetermined" and params[0].undetermined_reason == "LANDMARK_OCCLUDED"


def test_q5_unknown_date_still_checks_treatment(cfg):
    ev = [TreatmentEvent("ipr", (11, 21), 10, "treatment_plan")]
    out = compute_l1(_smile(), W, cfg, events=ev, photo_day=None, doctor_same_timepoint=True)
    assert out.calibration.status == "failed" and "treatment_between" in out.calibration.failure_reasons
    far = [TreatmentEvent("ipr", (11, 21), 200, "treatment_plan")]
    assert compute_l1(_smile(), W, cfg, events=far, photo_day=None, doctor_same_timepoint=True).calibration.status == "ok"


def test_l1_needs_visible_contacts(cfg):
    s = _smile()
    s.landmarks["cp_12_11"].visibility = "occluded"
    assert compute_l1(s, W, cfg, photo_day=0).calibration is None


def test_marker_calibration_does_not_crash_the_frontal_parameters(cfg):
    s = _smile()
    marker = Calibration("cal_m", "img_s", "in_frame_reference", 0.1, 0.02, "marker_plane", "ok",
                         reference={"marker_size_mm": 10.0})
    params, _ = compute_frontal_parameters(_ctx(cfg, [s], with_stl=False, extra_cals=[marker]))
    up = next(p for p in params if p.key == "smile.midline.upper_to_facial_offset")
    assert up.unit == "ratio" and up.calibration_id is None


def _buccal(iid, side):
    s = ImageState(NormalizedImage(iid, np.full((40, 60, 3), 128, np.uint8), "0" * 64),
                   ViewPrediction("io_buccal", 1.0, "doctor", visible_side=side), side=side)
    s.qc = QCResult(0.9, "good", [], [], [])
    return s


def test_account_prior_never_decides_a_coupled_pair():
    a, b = _buccal("a", "right"), _buccal("b", "left")
    ev = ParityEvidence()
    ev.add("a", "uploader_prior", -4.5)
    ev.add("b", "uploader_prior", -4.5)
    d = decide_parity([a, b], ev, {"io_buccal"})
    assert d["a"].value == "undetermined" and d["b"].value == "undetermined"


def test_check_references_reports_unknown_calibrations_instead_of_crashing():
    from photoanalysis.pipeline.run import run_case
    from photoanalysis.testing import synthetic_case

    case, _ = synthetic_case()
    doc = copy.deepcopy(run_case(case).result)
    pi = next(x for x in doc["planner_inputs"] if x["calibration_id"])
    for p in doc["parameters"]:
        if p["parameter_id"] == pi["parameter_id"]:
            p["calibration_id"] = "cal_missing"
    pi["calibration_id"] = "cal_missing"
    problems = check_references(doc)
    assert any("unknown calibration" in x for x in problems)


def test_scale_plausibility_reports_a_ratio_not_millimetres(cfg):
    s = _smile()
    for n, x in (("ir_r_lat", 300.0), ("ir_r_med", 370.0), ("ir_l_lat", 600.0), ("ir_l_med", 670.0)):
        s.landmarks[n] = Landmark(n, x, 200.0)
    cal = Calibration("cal_x", "img_s", "stl_tooth_scale", 0.1, 0.02, "incisor_plane", "ok")
    out = scale_plausibility([s], [cal], cfg)   # 70 px * 0.1 = 7 mm vs 11.7 mm: implausible
    assert out and out[0].sources[0]["unit"] == "ratio" and out[0].sources[0]["value"] == pytest.approx(0.598, abs=0.01)


@pytest.mark.parametrize("name,expected", [("ir_r_lat", "ir_l_lat"), ("ir_l_med", "ir_r_med"), ("go_s_l", "go_s_r")])
def test_side_tokens_inside_names(name, expected):
    assert mirror_name(name) == expected
