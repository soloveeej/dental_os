import copy
import re


from photoanalysis.core.types import HeadPose, ParameterResult, PatientContext
from photoanalysis.norms.lookup import apply_norms, flag_for, norm_entry, select_profile
from photoanalysis.planner_bridge.inputs import build_planner_inputs
from photoanalysis.report.summary import display_text, parameter_sentence
from photoanalysis.testing import synthetic_image


def _p(key, value, unit, status="determined", **kw):
    return ParameterResult(parameter_id="p_" + key.replace(".", "_"), key=key, status=status, unit=unit,
                           value=value if status == "determined" else None, value_ci95=(value - 0.5, value + 0.5) if isinstance(value, float) else None,
                           confidence=0.9, method_id="midline_offset_chin_free_line", source_image_ids=["img_s"], **kw)


def test_profile_selection(cfg):
    assert select_profile(cfg, PatientContext(age_years=30, sex="female")) == "adult_eu_female_v1"
    assert select_profile(cfg, PatientContext(age_years=30)) == "adult_eu_v1"
    assert select_profile(cfg, PatientContext(age_years=12, sex="male")) is None
    assert norm_entry(cfg, "adult_eu_male_v1", "rest.incisor_display")["source_id"] == "bergman_1999"  # inherited


def test_flags_need_a_verified_norm_in_the_same_unit():
    entry = {"kind": "interval", "low": 1.0, "high": 5.0, "unit": "mm", "source_id": "x", "verified": False}
    assert flag_for(6.0, "mm", entry) == "not_evaluated"
    entry["verified"] = True
    assert flag_for(6.0, "mm", entry) == "above_norm" and flag_for(0.5, "mm", entry) == "below_norm"
    assert flag_for(3.0, "mm", entry) == "within_norm"
    assert flag_for(0.4, "ratio", entry) == "not_evaluated"   # value without calibration: reference only
    cat = {"kind": "categorical", "categories": ["consonant"], "unit": "category", "source_id": "x", "verified": True}
    assert flag_for("flat", "category", cat) == "outside_norm"


def test_apply_norms_attaches_reference_but_no_flag_while_unverified(cfg):
    p = _p("rest.incisor_display", 3.0, "mm")
    apply_norms([p], cfg, PatientContext(age_years=30))
    assert p.norm_range["verified"] is False and p.flag == "not_evaluated"


def _state(view="eo_frontal_smile", parity="direct", pose=(1.0, 1.0)):
    from photoanalysis.core.types import ParityDecision
    s = synthetic_image(view, "img_s").state
    s.parity = ParityDecision(parity, 1.0, ["doctor"])
    s.head_pose = None if pose is None else HeadPose(pose[0], pose[1], 0.0)
    return s


def test_planner_blocking_reasons(cfg):
    up = _p("smile.midline.upper_to_facial_offset", 1.4, "mm", side_dependent=True, calibration_id="cal_1")
    ratio = _p("smile.midline.lower_to_facial_offset", 0.1, "ratio", side_dependent=True)
    und = _p("smile.arc", None, "category", status="undetermined", undetermined_reason="LANDMARK_OCCLUDED")
    pi = {x.key: x for x in build_planner_inputs([up, ratio, und], [_state()], cfg)}
    assert pi["target.upper_midline_shift"].usable and pi["target.upper_midline_shift"].frame == "patient_ras"
    assert pi["info.lower_midline_to_facial"].blocking_reasons == ["CALIBRATION_REQUIRED"]
    assert pi["target.smile_arc"].blocking_reasons == ["LANDMARK_OCCLUDED"]
    turned = build_planner_inputs([copy.deepcopy(up)], [_state(pose=(4.0, 0.0))], cfg)[0]
    assert turned.blocking_reasons == ["HEAD_POSE"]
    nopose = build_planner_inputs([copy.deepcopy(up)], [_state(pose=None)], cfg)[0]
    assert nopose.blocking_reasons == ["HEAD_POSE"]
    undet = build_planner_inputs([copy.deepcopy(up)], [_state(parity="undetermined")], cfg)[0]
    assert "PARITY_UNDETERMINED" in undet.blocking_reasons


def test_targets_never_rest_on_unverified_norms(cfg):
    disp = _p("rest.incisor_display", 3.0, "mm", calibration_id="cal_1")
    apply_norms([disp], cfg, PatientContext(age_years=30))
    pi = build_planner_inputs([disp], [_state("eo_frontal_lips_apart")], cfg)[0]
    assert pi.blocking_reasons == ["NORM_NOT_VERIFIED"] and not pi.usable


FORBIDDEN = re.compile(r"діагноз|патолог|хвороб|diagnos", re.IGNORECASE)


def test_summary_wording_hedges_and_names_its_source(cfg):
    up = _p("smile.midline.upper_to_facial_offset", 1.4, "mm")
    s = parameter_sentence(cfg, up)
    # the side is the patient's, in both languages (audit P1-10: on a frontal photo the patient's right is on
    # the left of the screen, so a bare "right" can be read either way)
    assert "ймовірно" in s and "до правого боку пацієнта" in s and "img_s" in s and not FORBIDDEN.search(s)
    left = _p("smile.midline.upper_to_facial_offset", -1.4, "mm")
    assert "до лівого боку пацієнта" in parameter_sentence(cfg, left)
    assert "to the patient's right" in parameter_sentence(cfg, up, "en")
    assert "to the patient's left" in parameter_sentence(cfg, left, "en")
    near_zero = _p("smile.midline.upper_to_facial_offset", 0.2, "mm")
    assert "в межах похибки" in parameter_sentence(cfg, near_zero)
    und = _p("smile.arc", None, "category", status="undetermined", undetermined_reason="PARITY_UNDETERMINED")
    assert "не визначено" in parameter_sentence(cfg, und)
    assert "g–n′s–sn" in display_text(cfg, up)   # what it was computed from
    assert "displaced" in parameter_sentence(cfg, up, "en")
