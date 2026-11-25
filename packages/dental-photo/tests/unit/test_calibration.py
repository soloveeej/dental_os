import pytest

from photoanalysis.calibration.l1 import (L1Settings, StlIncisorWidths, calibrate_case, calibrations_for, compute_l1,
                                          compute_l1b)
from photoanalysis.core.types import HeadPose, ParityDecision, TreatmentEvent
from photoanalysis.testing import SyntheticTruth, synthetic_image


def _smile(**kw):
    s = synthetic_image("eo_frontal_smile", "img_s", **kw).state
    s.parity = ParityDecision("direct", 1.0, ["doctor"])
    return s


W = StlIncisorWidths(8.6, 8.6, 0.05, 0, "S_upper")


def test_l1_scale_and_reference(cfg):
    out = compute_l1(_smile(), W, cfg, photo_day=3)
    c = out.calibration
    assert c.status == "ok" and c.kind == "stl_tooth_scale" and c.valid_region == "incisor_plane"
    assert c.scale_mm_per_px == pytest.approx(1 / 6.0, rel=1e-3)
    assert 0.02 <= c.rel_uncertainty < 0.05
    assert c.reference["width_landmarks"] == ["cp_12_11", "cp_11_21", "cp_21_22"]
    assert out.warnings == []


def test_l1_not_on_non_incisor_views(cfg):
    s = _smile()
    s.view.view_type = "io_buccal"
    assert compute_l1(s, W, cfg, photo_day=0).calibration is None


@pytest.mark.parametrize("kw,reason", [
    (dict(photo_day=45), "photo_date_gap"),
    (dict(photo_day=None), "photo_date_unknown"),
    (dict(photo_day=20, events=[TreatmentEvent("ipr", (11, 12), 10)]), "treatment_between"),
    (dict(photo_day=20, events=[TreatmentEvent("veneer", (21,), 5, "treatment_plan")]), "treatment_between"),
])
def test_q5_conditions_fail_the_calibration(cfg, kw, reason):
    out = compute_l1(_smile(), W, cfg, **kw)
    assert out.calibration.status == "failed" and reason in out.calibration.failure_reasons
    assert [w.code for w in out.warnings] == ["L1_STATE_MISMATCH"]
    assert not out.calibration.usable


def test_q5_bonding_and_untouched_teeth_do_not_fail(cfg):
    ev = [TreatmentEvent("bonding", (11, 21), 10), TreatmentEvent("ipr", (33, 34), 10)]
    assert compute_l1(_smile(), W, cfg, photo_day=20, events=ev).calibration.status == "ok"


def test_q5_doctor_confirmation_replaces_unknown_date(cfg):
    assert compute_l1(_smile(), W, cfg, photo_day=None, doctor_same_timepoint=True).calibration.status == "ok"


def test_q5_a_scan_without_its_day_needs_the_doctors_confirmation(cfg):
    """Audit P2-01: the scan's day counts from the patient's anchor too; without it the photo's day decides nothing."""
    undated = StlIncisorWidths(8.6, 8.6, 0.05, None, "S_upper")
    out = compute_l1(_smile(), undated, cfg, photo_day=3)
    assert out.calibration.status == "failed" and out.calibration.failure_reasons == ["scan_date_unknown"]
    assert out.calibration.reference["q5"]["scan_day"] is None
    assert compute_l1(_smile(), undated, cfg, photo_day=3, doctor_same_timepoint=True).calibration.status == "ok"


def test_q5_asymmetric_change_is_caught_by_the_per_tooth_scales(cfg):
    # a veneer on 21 that nobody recorded: the STL width of 21 no longer matches the photo (8 %). At 12 px/mm
    # (a smile close-up) the per-tooth sigma is ~2 %, so 2 combined sigmas (~6 %) catch it; at 6 px/mm they
    # would not - the sensitivity of condition (3) depends on resolution and is calibrated on validation.
    hi_res = _smile(px_per_mm=12.0, center=(600.0, 2000.0), size=(1200, 2400))
    out = compute_l1(hi_res, StlIncisorWidths(8.6, 9.3, 0.05, 0), cfg, photo_day=0)
    assert out.calibration.status == "failed" and out.calibration.failure_reasons == ["widths_inconsistent"]
    assert compute_l1(hi_res, W, cfg, photo_day=0).calibration.status == "ok"


def test_l1b_transfer_and_pose_rule(cfg):
    t = SyntheticTruth()
    smile = _smile(truth=t)
    apart = synthetic_image("eo_frontal_lips_apart", "img_a", truth=t, px_per_mm=5.4, center=(600, 850)).state
    src = compute_l1(smile, W, cfg, photo_day=0).calibration
    c = compute_l1b(apart, smile, src, cfg).calibration
    assert c.status == "ok" and c.scale_mm_per_px == pytest.approx(1 / 5.4, rel=2e-3)
    assert c.reference == {"source_calibration_id": src.calibration_id, "transfer_landmarks": ["en_r", "en_l"]}
    apart.head_pose = HeadPose(6.0, 0.0, 0.0)
    out = compute_l1b(apart, smile, src, cfg)
    assert out.calibration.status == "failed" and [w.code for w in out.warnings] == ["SCALE_TRANSFER_POSE"]
    apart.head_pose = None
    assert compute_l1b(apart, smile, src, cfg).calibration.failure_reasons == ["head_pose_unknown"]


def test_calibrate_case_and_preference(cfg):
    t = SyntheticTruth()
    smile = _smile(truth=t)
    apart = synthetic_image("eo_frontal_lips_apart", "img_a", truth=t, px_per_mm=5.4, center=(600, 850)).state
    cals, warns = calibrate_case([smile, apart], cfg, W)
    kinds = {(c.image_id, c.kind) for c in cals}
    assert ("img_s", "stl_tooth_scale") in kinds and ("img_a", "scale_transfer") in kinds
    assert calibrations_for("img_a", cals, ["scale_transfer", "in_frame_reference"]).kind == "scale_transfer"
    assert calibrations_for("img_a", cals, ["stl_tooth_scale"]) is None
    assert warns == []


def test_poor_when_contacts_are_uncertain(cfg):
    s = _smile(sigma_px=6.0)
    c = compute_l1(s, W, cfg, photo_day=0, settings=L1Settings(poor_rel_sigma=0.05)).calibration
    assert c.status == "poor" and not c.usable
