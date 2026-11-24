"""Regression tests for the independent review of stage 1 (30.10.2026): each test reproduces a
defect the reviewer demonstrated and checks the fixed behaviour."""

import json

import numpy as np
import pytest
import yaml

from dentalceph.config import load_config
from dentalceph.geometry import doubling as D
from dentalceph.geometry import primitives as P
from dentalceph.measure import measure_case
from dentalceph.phantoms import bilateral_pairs, tracing_to_input


def _m(out, mid):
    return out["measurements"][mid]


# 1 ---------------------------------------------------------------- FOP PM2 jitter
def test_pm2_without_molar_does_not_crash(cfg, typical):
    doc = tracing_to_input(typical, fop_variant="PM2")
    del doc["landmarks"]["U6"]
    out = measure_case(doc, cfg, sigma_mm=0.5)
    assert _m(out, "SN_FOP")["status"] == "missing" and _m(out, "SNA")["uncertainty"]["status"] == "ok"


def test_pm2_jitter_independent_of_yaml_order(config_copy, typical):
    def reorder(d):
        comp = d["computed"]
        d["computed"] = {"PMc": comp["PMc"], **{k: v for k, v in comp.items() if k != "PMc"}}
    config_copy.edit("landmarks.yaml", reorder)
    cfg2 = load_config(config_copy.root)
    assert list(cfg2.computed)[0] == "PMc"
    # two contours of the molars etc.: the rotation is estimated, so the FOP angles keep their intervals (И4 б)
    pairs = bilateral_pairs(typical, cfg2.geometry, 2.0)
    doc = lambda v: tracing_to_input(typical, fop_variant=v, pairs=pairs, projection_g=[1.0, 1.0],
                                     source_to_midsagittal_mm=1440.0)
    pm1 = measure_case(doc("PM1"), cfg2, sigma_mm=0.3, samples=4000)
    pm2 = measure_case(doc("PM2"), cfg2, sigma_mm=0.3, samples=4000)
    assert _m(pm2, "SN_FOP")["uncertainty"]["sd"] > 1.05 * _m(pm1, "SN_FOP")["uncertainty"]["sd"]
    assert "fop_pm2" in _m(pm2, "SN_FOP")["flags"] and "fop_pm2" in _m(pm2, "Wits")["flags"]
    assert "fop_pm2" not in _m(pm2, "SNA")["flags"]


# 2 ---------------------------------------------------------------- uncertain points never leak
def test_uncertain_incisor_hides_planner_axis(cfg, typical):
    doc = tracing_to_input(typical)
    doc["landmarks"]["U1T"]["status"] = "uncertain"
    r = measure_case(doc, cfg)["reference_3d"]
    assert r["incisor_axes"]["U1"]["status"] == "hidden_uncertain_landmark"
    assert "unit_vector_fop" not in r["incisor_axes"]["U1"]
    assert r["incisor_axes"]["L1"]["status"] == "ok"
    assert "U1T" not in r["points_fop"] and "U1T" in r["hidden_points"]


def test_uncertain_premolar_hides_fop_frame(cfg, typical):
    doc = tracing_to_input(typical)
    doc["landmarks"]["UPM"]["status"] = "uncertain"
    r = measure_case(doc, cfg)["reference_3d"]
    assert r["status"] == "hidden_uncertain_landmark" and r["frame"] is None and r["points_fop"] == {}
    assert r["incisor_axes"] == {}


def test_uncertain_gonion_gives_no_rotation(cfg, typical):
    """An uncertain landmark never enters the rotation fit (Ж1: the other pairs still can)."""
    pairs = bilateral_pairs(typical, cfg.geometry, 6.0)
    doc = tracing_to_input(typical, pairs=pairs, projection_g=[1.0, 1.0], source_to_midsagittal_mm=1440.0)
    doc["landmarks"]["Go"]["status"] = "uncertain"
    out = measure_case(doc, cfg, sigma_mm=0.3)
    assert out["doubling"]["Go"] == {"status": "not_determined", "reason": "uncertain_landmark"}
    assert "Go" not in out["rotation"]["pairs_used"] and out["rotation"]["psi_deg"] == pytest.approx(6.0, abs=1e-6)
    doc = tracing_to_input(typical, pairs={"Go": pairs["Go"]})
    doc["landmarks"]["Go"]["status"] = "uncertain"
    out = measure_case(doc, cfg, sigma_mm=0.3)
    assert out["rotation"]["status"] == "not_determined" and out["rotation"]["reason"] == "no_pairs"
    assert "rotation_significant" not in out["flags"] and not any("ротація голови:" in m for m in out["messages_uk"])


def test_sum_with_hidden_component_is_hidden(config_copy, typical):
    config_copy.edit("analyses/steiner.yaml", lambda d: d["measurements"].update(
        Incisor_sum={"name_uk": "сума", "group": "dental", "unit": "mm", "kind": "sum", "of": ["U1_NA_mm", "L1_NB_mm"]}))
    config_copy.edit("analyses/mvp.yaml", lambda d: d["sections"][2]["measurements"].append("Incisor_sum"))
    cfg2 = load_config(config_copy.root)
    doc = tracing_to_input(typical)
    del doc["landmarks"]["U1L"], doc["landmarks"]["L1L"]
    doc["landmarks"]["U1T"]["status"] = "uncertain"
    out = measure_case(doc, cfg2)
    s = _m(out, "Incisor_sum")
    assert s["value"] is None and s["status"] == "hidden_uncertain_landmark"
    assert s["hidden_reason"] == "depends_on:U1_NA_mm"
    assert {"U1T", "L1T"} <= set(s["points_used"]) and "U1L" not in s["points_used"]


# 3/4 ------------------------------------------------------------- see test_norms.py

# 6 ---------------------------------------------------------------- sigma for some landmarks only
def test_partial_sigma_keeps_intervals_where_possible(cfg, typical):
    doc = tracing_to_input(typical)
    for code, d in doc["landmarks"].items():
        if code != "Ba":                                   # Ba is used by no MVP measure
            d["cov_px"] = [[25.0, 0.0], [0.0, 25.0]]
    out = measure_case(doc, cfg)
    assert out["uncertainty"]["estimated"] and out["uncertainty"]["landmarks_without_sigma"] == ["Ba"]
    assert _m(out, "SNA")["uncertainty"]["status"] == "ok"
    doc["landmarks"]["N"].pop("cov_px")
    out = measure_case(doc, cfg)
    assert _m(out, "SNA")["uncertainty"] == {"status": "not_estimated", "reason": "sigma_missing",
                                             "landmarks_without_sigma": ["N"]}
    assert _m(out, "U1_L1")["uncertainty"]["status"] == "ok"
    # single contours of Po, Or, Go and no pair: the rotation is not estimated — FMA without an interval (И4 б)
    assert _m(out, "FMA")["uncertainty"]["reason"] == "rotation_not_estimated"
    assert "uncertainty_partial" in out["flags"]


# 7 ---------------------------------------------------------------- bilateral point given only by contours
def test_working_point_from_pair(cfg, typical):
    doc = tracing_to_input(typical, pairs=bilateral_pairs(typical, cfg.geometry, 6.0))
    doc["landmarks"]["Go"]["px"] = None
    out = measure_case(doc, cfg)
    assert "px_from_pair:Go" in out["flags"] and "Go" not in out["landmarks_absent"]
    assert _m(out, "Ar_Go_Me")["value"] == pytest.approx(
        measure_case(tracing_to_input(typical), cfg)["measurements"]["Ar_Go_Me"]["value"], abs=1e-6)
    assert out["rotation"]["level"] == "significant"


# 13 --------------------------------------------------------------- small ones
def test_exactly_five_degrees_is_significant(cfg, typical):
    a, b = bilateral_pairs(typical, cfg.geometry, 5.0, codes=["Go"])["Go"]
    alpha = float(P.incl(typical["Po"], typical["Or"]))
    c = typical["Po"] + P.rotate(np.asarray(cfg.geometry["central_ray"]["offset_mm"], float), alpha)
    res = D.analyse_pair(a, b, c, 48.8, 1440.0, [1.0, 1.0], cfg.geometry["rotation_flags_deg"])
    assert res["rotation_level"] == "significant"


def test_central_ray_flag_only_when_used(cfg, typical):
    """The Po-offset central ray is flagged whenever a geometric doubling was computed from it."""
    assert "central_ray_from_Po_offset" in measure_case(tracing_to_input(typical), cfg)["flags"]
    doc = tracing_to_input(typical)
    doc["central_ray_px"] = [500.0, 600.0]
    doc["central_ray_source"] = "ear_rod_mark"
    out = measure_case(doc, cfg)
    assert "central_ray_from_Po_offset" not in out["flags"]
    assert out["rotation"]["projection"]["central_ray"] == "ear_rod_mark"
    doc = tracing_to_input(typical)
    doc["image"]["acquisition"] = "cbct_synthetic"               # orthogonal projection: no geometric part
    assert "central_ray_from_Po_offset" not in measure_case(doc, cfg)["flags"]


def test_missing_points_name_base_landmarks(cfg, typical):
    doc = tracing_to_input(typical)
    del doc["landmarks"]["U6"]
    m = _m(measure_case(doc, cfg), "Wits")
    assert m["status"] == "missing" and m["missing_points"] == ["U6"]


def test_degenerate_computed_point_is_degenerate_not_missing(cfg, typical):
    pts = dict(typical)
    pts["UPM"], pts["LPM"] = pts["U6"].copy(), pts["L6"].copy()     # PMc == M6c: FOP undefined
    out = measure_case(tracing_to_input(pts), cfg)
    assert _m(out, "SN_FOP")["status"] == "degenerate" and _m(out, "SN_FOP")["missing_points"] == []


def test_gnathion_thresholds_come_from_config(config_copy, typical):
    config_copy.edit("geometry.yaml", lambda d: d["gnathion_check"].update(chord_fraction=[0.6, 0.9]))
    out = measure_case(tracing_to_input(typical), load_config(config_copy.root))
    assert not out["checks"]["gnathion"]["ok"] and "gnathion_check_failed" in out["flags"]
    assert any("60%–90%" in m for m in out["messages_uk"])


# аудит 17.11, P2-04: what the predicted doubling of a one-contour point takes from the configuration (D of an unknown
# device, the central ray from Po and its σ, the table h of Go, Co and U6)
SECTION_8_DOUBLING = ("projection.source_to_midsagittal_mm.unknown_range",
                      "projection.source_to_midsagittal_mm.deterministic", "central_ray.offset_mm",
                      "central_ray.sigma_mm", "half_width_prior_mm.Go", "half_width_prior_mm.Co",
                      "half_width_prior_mm.U6")


def test_assumptions_list_only_parameters_in_use(cfg, typical):
    doc = tracing_to_input(typical, age_years=30)     # an adult: the threshold of z takes part (аудит 17.11, P1-03)
    doc["patient"]["dentition"] = "permanent"
    plain = measure_case(doc, cfg)
    # one contour everywhere: the predicted doubling (Ж3) uses the unverified h of Po, Or, L6, RP, MT and the premolar
    # interpolation; g = 0.5 is now the decided fallback (З3), the direction of Ar comes from Ar → Ba (З4)
    assert {a["parameter"]: a["status"] for a in plain["assumptions"]} == {
        "z_status.normal_within": "confirm_by_clinician", "half_width_prior_mm.Po": "verify",
        "half_width_prior_mm.Or": "verify", "half_width_prior_mm.L6": "verify", "half_width_prior_mm.RP": "verify",
        "half_width_prior_mm.MT": "verify", "premolar_interpolation": "verify", "ar_shift.min_angle_deg": "verify",
        "ar_shift.second_ar_limit": "verify",    # І2: the second Ar never beyond Ba decides whether Ar is determined
        "ar_shift.q_second_contour_missed": "verify",    # Л2, огляд Л M5: q weighs the two sides of one contour of Ar
        "ar_shift.midpoint_prior": "verify",             # Л3, М2: uniform until the prior from data
        "contours": "assumed",                    # И4: «coincide» / «not visible» not said — read as one contour
        # аудит 17.11, P2-04: the numbers of the audit's section 8 that take part in the predicted doubling — D of an
        # unknown device, the central ray from Po, h of the table (and the canine for the premolars); the band of И5
        # (the phantom's ImagerPixelSpacing / PixelSpacing is checked against it)
        **dict.fromkeys(SECTION_8_DOUBLING + ("half_width_prior_mm.Ar", "half_width_prior_mm.canine",
                                              "pixel_spacing_to_imager_ratio"), "verify")}
    # … and only while they are in use: own 3D h, deciduous molars for FOP, the contours said
    single = {c: "single" for c, d in cfg.landmarks.items() if d.get("bilateral")}
    doc = tracing_to_input(typical, fop_variant="other", projection_g=[1.0, 1.0], contours=single, age_years=30)
    doc["patient"]["dentition"] = "permanent"
    doc["fop_teeth"] = {"upper_premolar": "55", "lower_premolar": "85"}
    doc["half_width_mm"] = {c: {"value_mm": 30.0, "source": "dental_ct"} for c in ("Po", "Or", "L6", "RP", "MT", "Ar")}
    assert {a["parameter"] for a in measure_case(doc, cfg)["assumptions"]} == {
        "z_status.normal_within", "ar_shift.min_angle_deg", "ar_shift.second_ar_limit",
        "ar_shift.q_second_contour_missed", "ar_shift.midpoint_prior", "pixel_spacing_to_imager_ratio",
        *SECTION_8_DOUBLING}                      # own h of Ar: its table h no more; deciduous molars: no canine
    # joint rotation fit + PM2 + intervals
    doc = tracing_to_input(typical, fop_variant="PM2", pairs=bilateral_pairs(typical, cfg.geometry, 6.0))
    doc["patient"]["dentition"] = "permanent"
    got = {a["parameter"]: a["status"] for a in measure_case(doc, cfg, sigma_mm=0.3)["assumptions"]}
    # single contours here: premolars, RP, MT — their SD is a neighbour's (И2, verify); the asymmetry of the side not
    # seen is confirmed (И5), so it is no longer listed
    assert set(got) >= {"asymmetry_sd_mm", "asymmetry_sd_like", "fop_pm2_angle_sigma_deg", "premolar_interpolation"}
    assert "single_contour_asymmetry" not in got
    assert "projection_error_per_angle" not in got        # И1 (б): no projection-error term
    assert "ar_shift_direction" not in got and "u1_length_check.ratio_band" not in got
    # Sanders' sample: adolescents, but selected as symmetric — verify for them too (аудит 17.11, P2-08)
    doc["patient"]["age_years"] = 15
    assert "asymmetry_sd_mm" in {a["parameter"] for a in measure_case(doc, cfg, sigma_mm=0.3)["assumptions"]}


# re-review (30.10.2026) -------------------------------------------------------------------------
def test_zero_length_incisor_axis_is_degenerate(cfg, typical):
    pts = dict(typical)
    pts["U1A"] = pts["U1T"].copy()
    out = measure_case(tracing_to_input(pts), cfg)
    assert out["reference_3d"]["incisor_axes"]["U1"] == {"status": "degenerate", "reason": "zero_length_axis"}
    assert _m(out, "U1_FOP")["status"] == "degenerate"


def test_uncertain_sella_does_not_reject_the_scale(cfg, typical):
    doc = tracing_to_input(typical)
    doc["landmarks"]["S"]["status"] = "uncertain"
    doc["landmarks"]["S"]["px"][0] -= 300.0                         # 30 mm off: S–N would look implausible
    out = measure_case(doc, cfg)
    assert out["scale"]["status"] == "absolute" and "sn_check_not_possible" in out["flags"]
    assert any("невпевнена" in m for m in out["messages_uk"])
    assert _m(out, "Wits")["value"] is not None and _m(out, "SNA")["status"] == "hidden_uncertain_landmark"


def test_reason_when_nothing_can_be_estimated(cfg, typical):
    doc = tracing_to_input(typical)
    doc["scale"].update(calibration_type="GEOMETRY",       # physical scale: stays without S–N (Ж4)
                        calibration_plane="midsagittal", calibration_plane_source="dicom_0028_0A04")    # И5
    for d in doc["landmarks"].values():
        d["status"] = "uncertain"
    out = measure_case(doc, cfg, sigma_mm=0.5)
    assert out["uncertainty"]["estimated"] is False and out["uncertainty"]["reason"] == "no_estimable_measure"
    # single metadata source: nothing can check the scale (S, N and U1 uncertain) → no mm, no rough scale
    for k in ("calibration_type", "calibration_plane", "calibration_plane_source"):
        doc["scale"].pop(k)
    out = measure_case(doc, cfg, sigma_mm=0.5)
    assert out["scale"]["status"] == "hidden" and out["scale"]["hidden_reason"] == "no_scale_check"
    assert out["uncertainty"]["reason"] == "no_absolute_scale"


def test_open_questions_reach_measurements(cfg, typical):
    out = measure_case(tracing_to_input(typical), cfg)
    assert _m(out, "Ar_Go_Me")["open_question"] == "Б12" and _m(out, "Ar_Go_Me")["definition_verify"]
    assert _m(out, "MP_FOP")["open_question"] == "Б7"
    assert _m(out, "SNA")["open_question"] is None and not _m(out, "SNA")["definition_verify"]
