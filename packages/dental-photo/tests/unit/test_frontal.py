import pytest

from photoanalysis.analyzers.smile.frontal import (FrontalContext, compute_frontal_parameters, p_lip_line, p_smile_arc,
                                                   p_upper_midline, undetermined)
from photoanalysis.calibration.l1 import StlIncisorWidths, calibrate_case
from photoanalysis.core.types import HeadPose, ParityDecision
from photoanalysis.testing import SyntheticTruth, synthetic_image

W = StlIncisorWidths(8.6, 8.6, 0.05, 0)


def _case(cfg, truth=None, roll=0.0, parity="direct", with_stl=True):
    t = truth or SyntheticTruth()
    states = [synthetic_image("eo_frontal_smile", "img_s", truth=t, roll_deg=roll).state,
              synthetic_image("eo_frontal_lips_apart", "img_a", truth=t, px_per_mm=5.4, center=(600, 850), roll_deg=roll).state,
              synthetic_image("eo_frontal_rest", "img_r", truth=t, px_per_mm=5.6, center=(600, 870), roll_deg=roll).state,
              synthetic_image("io_frontal_occlusion", "img_io", truth=t, px_per_mm=14, center=(600, 500), size=(1200, 900)).state]
    for s in states:
        s.parity = ParityDecision(parity, 1.0 if parity != "undetermined" else 0.5, ["doctor"] if parity != "undetermined" else [])
    cals, _ = calibrate_case(states, cfg, W if with_stl else None)
    crowns = {11: (t.crown_height_11_mm, 0.1), 21: (t.crown_height_11_mm, 0.1)} if with_stl else {}
    return FrontalContext(cfg, "case_t", cals, crowns, states), t


def _by_key(params):
    return {(p.key, p.fdi): p for p in params}


def test_ground_truth_is_recovered(cfg):
    ctx, t = _case(cfg)
    params, _ = compute_frontal_parameters(ctx)
    p = _by_key(params)
    mm = lambda k, f=None: p[(k, f)].value
    assert p[("smile.midline.upper_to_facial_offset", None)].unit == "mm"
    assert mm("smile.midline.upper_to_facial_offset") == pytest.approx(t.upper_midline_mm, abs=0.15)
    assert mm("occlusion.midline.lower_to_upper_offset") == pytest.approx(t.lower_midline_mm - t.upper_midline_mm, abs=0.15)
    assert mm("smile.occlusal_cant.interpupillary") == pytest.approx(t.occlusal_cant_deg, abs=0.2)
    assert mm("smile.commissure_cant") == pytest.approx(t.commissure_cant_deg, abs=0.2)
    assert mm("rest.incisor_display") == pytest.approx(t.incisor_display_rest_mm, abs=0.2)
    assert mm("smile.gingival_display", 11) == pytest.approx(t.gingival_display_mm, abs=0.2)
    assert mm("smile.incisor_display_ratio") == pytest.approx(1.0, abs=0.05)
    assert mm("face.chin_deviation") == pytest.approx(t.chin_deviation_mm, abs=0.2)
    assert mm("rest.upper_lip_length") == pytest.approx(t.upper_lip_mm, abs=0.3)
    assert mm("rest.interlabial_gap") == pytest.approx(t.interlabial_gap_mm, abs=0.2)
    assert mm("face.middle_to_lower_third") == pytest.approx(t.thirds_mm[1] / t.thirds_mm[2], abs=0.01)
    assert p[("smile.arc", None)].value == "consonant"
    assert p[("smile.lip_line", None)].value == "high"
    assert p[("smile.incisal_lower_lip_contact", None)].value == "not_touching"
    ci = p[("smile.midline.upper_to_facial_offset", None)].value_ci95
    assert ci[0] < t.upper_midline_mm < ci[1]


def test_rolled_camera_gives_the_same_values(cfg):
    a, _ = _case(cfg)
    b, _ = _case(cfg, roll=7.0)
    pa, pb = _by_key(compute_frontal_parameters(a)[0]), _by_key(compute_frontal_parameters(b)[0])
    for key in ("smile.midline.upper_to_facial_offset", "smile.occlusal_cant.interpupillary", "rest.incisor_display",
                "face.chin_deviation"):
        assert pb[(key, None)].value == pytest.approx(pa[(key, None)].value, abs=0.1), key


def test_sign_flips_with_the_anatomy(cfg):
    t = SyntheticTruth(upper_midline_mm=-1.5, occlusal_cant_deg=-2.0)
    ctx, _ = _case(cfg, truth=t)
    p = _by_key(compute_frontal_parameters(ctx)[0])
    assert p[("smile.midline.upper_to_facial_offset", None)].value == pytest.approx(-1.5, abs=0.15)
    assert p[("smile.occlusal_cant.interpupillary", None)].value == pytest.approx(-2.0, abs=0.2)


def test_undetermined_parity_blocks_side_dependent_values_only(cfg):
    ctx, _ = _case(cfg, parity="undetermined")
    p = _by_key(compute_frontal_parameters(ctx)[0])
    assert p[("smile.midline.upper_to_facial_offset", None)].undetermined_reason == "PARITY_UNDETERMINED"
    assert p[("smile.occlusal_cant.interpupillary", None)].undetermined_reason == "PARITY_UNDETERMINED"
    assert p[("smile.gingival_display", 13)].undetermined_reason == "PARITY_UNDETERMINED"
    assert p[("smile.arc", None)].status == "determined"
    assert p[("rest.incisor_display", None)].status == "determined"


def test_without_stl_values_stay_in_ratios(cfg):
    ctx, t = _case(cfg, with_stl=False)
    p = _by_key(compute_frontal_parameters(ctx)[0])
    up = p[("smile.midline.upper_to_facial_offset", None)]
    assert up.unit == "ratio" and up.calibration_id is None
    assert up.value == pytest.approx(t.upper_midline_mm / t.width_11_mm, abs=0.02)
    # needs STL + L1 or an io_frontal_open photo
    assert p[("smile.incisor_display_ratio", None)].undetermined_reason == "CALIBRATION_REQUIRED"
    # but the lip-line category is still available (gingival band visible above the zeniths)
    assert p[("smile.lip_line", None)].value == "high"


def test_unknown_pose_widens_the_ci(cfg):
    ctx, _ = _case(cfg)
    smile = ctx.states[0]
    known = p_upper_midline(smile, ctx)
    smile.head_pose = None
    unknown = p_upper_midline(smile, ctx)
    assert unknown.confidence < known.confidence - 0.1
    smile.head_pose = HeadPose(0.0, 0.0, 0.0, 2.0)


@pytest.mark.parametrize("sag,expected", [(0.0, "flat"), (-2.0, "reverse"), (2.5, "consonant")])
def test_smile_arc_categories(cfg, sag, expected):
    ctx, _ = _case(cfg, truth=SyntheticTruth(smile_sag_incisal_mm=sag))
    assert p_smile_arc(ctx.states[0], ctx).value == expected


def test_low_lip_line_without_gingival_band(cfg):
    t = SyntheticTruth(gingival_display_mm=-4.0)  # the lip covers the cervical 4 mm of the crown
    ctx, _ = _case(cfg, truth=t)
    r = p_lip_line(ctx.states[0], ctx)
    assert r.value == "low" and r.extras["mode"] == "stl_crown_with_l1"
    p = _by_key(compute_frontal_parameters(ctx)[0])
    g = p[("smile.gingival_display", 11)]
    assert g.unit == "mm" and g.value == pytest.approx(-4.0, abs=0.3)  # lip covers the zenith: from STL crown + L1


def test_missing_view(cfg):
    ctx, _ = _case(cfg)
    ctx.states = [s for s in ctx.states if s.view_type != "io_frontal_occlusion"]
    p = _by_key(compute_frontal_parameters(ctx)[0])
    assert p[("occlusion.midline.lower_to_upper_offset", None)].undetermined_reason == "VIEW_MISSING"
    assert undetermined(ctx, None, "smile.arc", "VIEW_MISSING").value is None
