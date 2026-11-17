import math

import numpy as np
import pytest

from photoanalysis.core import fdi
from photoanalysis.core.confidence import seeded_rng, summarize
from photoanalysis.core.geometry import (fit_line, offset_along, patient_right_axis, rle_decode, rle_encode,
                                         signed_angle_deg, tilt_deg)
from photoanalysis.core.mirror import flip_matrix, mirror_landmarks, mirror_masks, mirror_name
from photoanalysis.core.types import Calibration, Landmark, Mask
from photoanalysis.core.units import MmRuleError, px_to_mm, try_px_to_mm


def test_fdi_helpers():
    assert fdi.contralateral(13) == 23 and fdi.contralateral(46) == 36
    assert fdi.patient_side(11) == "right" and fdi.patient_side(21) == "left"
    assert fdi.antagonist_quadrant(16) == 4 and fdi.mesial_neighbour(11) == 21


def test_patient_right_axis_points_to_image_left_on_frontal_views():
    # frontal convention: the patient's right pupil is on the image left
    e_r = patient_right_axis(np.array([400.0, 300.0]), np.array([600.0, 300.0]))
    assert e_r[0] < 0 and abs(e_r[1]) < 1e-12


def test_tilt_sign_patient_right_lower_is_positive():
    e_r = np.array([-1.0, 0.0])
    right, left = np.array([400.0, 310.0]), np.array([600.0, 300.0])  # right end lower (larger y)
    assert tilt_deg(right, left, e_r) == pytest.approx(math.degrees(math.atan2(10, 200)))
    assert tilt_deg(np.array([400.0, 300.0]), np.array([600.0, 310.0]), e_r) < 0  # left end lower


def test_offset_along_and_fit_line():
    c, d = fit_line(np.array([[100.0, 0.0], [100.0, 50.0], [100.0, 200.0]]))
    assert d[1] > 0 and abs(d[0]) < 1e-9
    assert offset_along(np.array([90.0, 120.0]), c, d, np.array([-1.0, 0.0])) == pytest.approx(10.0)


def test_signed_angle():
    assert signed_angle_deg(np.array([1.0, 0.0]), np.array([0.0, 1.0])) == pytest.approx(90.0)


def test_rle_roundtrip():
    rng = np.random.default_rng(0)
    m = rng.random((17, 23)) > 0.6
    assert (rle_decode(rle_encode(m)) == m).all()


@pytest.mark.parametrize("name,expected", [
    ("pu_r", "pu_l"), ("ch_l", "ch_r"), ("ie_13", "ie_23"), ("gz_22", "gz_12"), ("cp_12_11", "cp_21_22"),
    ("cp_11_21", "cp_11_21"), ("cp_21_22", "cp_12_11"), ("um_inc", "um_inc"), ("mb_16", "mb_26"), ("bg_46", "bg_36"),
    ("emb_43_44", "emb_33_34"), ("sn", "sn")])
def test_mirror_names(name, expected):
    assert mirror_name(name) == expected
    assert mirror_name(mirror_name(name)) == name


def test_mirror_landmarks_and_masks_are_involutions():
    w = 100
    lms = {"pu_r": Landmark("pu_r", 30.0, 10.0), "ie_13": Landmark("ie_13", 40.0, 50.0)}
    once = mirror_landmarks(lms, w)
    assert once["pu_l"].x == pytest.approx(69.0) and "ie_23" in once
    twice = mirror_landmarks(once, w)
    assert twice["pu_r"].x == pytest.approx(30.0)
    m = np.zeros((4, 5), bool)
    m[1, 0] = True
    mm = mirror_masks([Mask("t", "tooth", m, fdi=13)])[0]
    assert mm.fdi == 23 and mm.mask[1, 4]
    f = flip_matrix(w)
    assert (f @ np.array([30.0, 10.0, 1.0]))[0] == pytest.approx(69.0)


def _cal(**kw):
    base = dict(calibration_id="cal_a", image_id="img_a", kind="stl_tooth_scale", scale_mm_per_px=0.1,
                rel_uncertainty=0.02, valid_region="incisor_plane", status="ok")
    base.update(kw)
    return Calibration(**base)


def test_mm_rule():
    assert px_to_mm(10, _cal(), image_id="img_a", region="incisor_plane") == pytest.approx(1.0)
    with pytest.raises(MmRuleError):
        px_to_mm(10, None, image_id="img_a", region="incisor_plane")
    with pytest.raises(MmRuleError):
        px_to_mm(10, _cal(), image_id="img_b", region="incisor_plane")
    with pytest.raises(MmRuleError):
        px_to_mm(10, _cal(), image_id="img_a", region="dental_arch")
    with pytest.raises(MmRuleError):
        px_to_mm(10, _cal(status="failed"), image_id="img_a", region="incisor_plane")
    assert try_px_to_mm(10, _cal(status="poor"), image_id="img_a", region="incisor_plane") is None


def test_seeded_rng_is_deterministic_and_summary():
    a = seeded_rng("case", "key", "img").normal(size=5)
    b = seeded_rng("case", "key", "img").normal(size=5)
    c = seeded_rng("case", "key", "img2").normal(size=5)
    assert np.allclose(a, b) and not np.allclose(a, c)
    s = summarize(0.0, np.random.default_rng(1).normal(0, 1, 4000))
    assert s.ci95[0] == pytest.approx(-1.96, abs=0.1) and s.confidence(1.96) == pytest.approx(0.95, abs=0.02)
