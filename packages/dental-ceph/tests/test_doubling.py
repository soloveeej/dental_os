"""Double contours, projection model and head rotation (decisions B6, Ж1–Ж3)."""

import math

import numpy as np
import pytest

from dentalceph.geometry import doubling as D
from dentalceph.geometry import primitives as P
from dentalceph.measure import measure_case
from dentalceph.phantoms import bilateral_pairs, tracing_to_input

FLAGS = {"possible": 3.0, "significant": 5.0}
G1 = np.array([1.0, 1.0])


def _center(cfg, pts):
    """Central ray until stage 2: working Po + (2.3 forward, 10.3 down) in the FH frame (Ж2)."""
    alpha = float(P.incl(pts["Po"], pts["Or"]))
    return pts["Po"] + P.rotate(np.asarray(cfg.geometry["central_ray"]["offset_mm"], float), alpha)


def _doc(typical, pairs=None, g=(1.0, 1.0), d=1440.0, **kw):
    return tracing_to_input(typical, pairs=pairs, projection_g=g, source_to_midsagittal_mm=d, **kw)


# ---------------------------------------------------------------------------- projection (Ж2)
def test_geometric_doubling_matches_point_source_projection():
    """2h·r/D (working mm, M not included) against an exact point-source projection of two symmetric points."""
    d_src, h, r = 1440.0, 48.8, 58.0
    sid = d_src + 150.0
    near, far = r * sid / (d_src + h), r * sid / (d_src - h)   # detector positions (mm)
    sep_mid = (far - near) * d_src / sid                        # back to mid-sagittal mm (÷ M)
    assert D.geometric(h, [r, 0.0], d_src, G1)[0] == pytest.approx(sep_mid, rel=0.002)   # h²/D² ≈ 0.1 %


def test_scanning_axis_has_no_geometric_doubling():
    geo = D.geometric(48.8, [40.0, -60.0], 1440.0, [1.0, 0.0])    # vertical scanning axis (Orthophos DS)
    assert geo[1] == 0.0 and geo[0] == pytest.approx(2 * 48.8 * 40 / 1440)
    assert np.allclose(D.geometric(48.8, [40.0, -60.0], 1440.0, [0.0, 0.0]), 0.0)   # CBCT-synthetic


def test_ear_rod_similarity_centre():
    """c = (ρ·p_near − p_far) / (ρ − 1) on a point-source projection of two ear-rod marks (Ж2)."""
    sid, rod_half = 1650.0, 75.0
    sod = 1440.0                                       # source → mid-sagittal plane
    c_true = np.array([512.0, 640.0])                  # foot of the central ray on the detector (mm)
    axis_off = np.array([6.0, -9.0])                   # ear-rod axis off the central ray, mm in the object
    m_near, m_far = sid / (sod + rod_half), sid / (sod - rod_half)
    p_near, p_far = c_true + m_near * axis_off, c_true + m_far * axis_off
    rho = (8.0 * m_far) / (8.0 * m_near)              # 8 mm marks: size ratio far / near
    assert np.allclose(D.central_ray_from_ear_rods(p_near, p_far, rho), c_true, atol=1e-9)
    with pytest.raises(ValueError):
        D.central_ray_from_ear_rods(p_near, p_far, 1.0)


def test_po_and_ar_are_the_cleanest_rotation_sensors(cfg, typical):
    """Ж1: Po and Ar lie 2–11 mm from the central ray — their geometric doubling is below 1 mm."""
    c = _center(cfg, typical)
    pri = cfg.geometry["half_width_prior_mm"]
    for code in ("Po", "Ar"):
        assert 2.0 < np.linalg.norm(typical[code] - c) < 12.0
        assert np.linalg.norm(D.geometric(pri[code]["any"][0], typical[code] - c, 1440.0, G1)) < 1.0


def test_one_distance_for_all_devices_underestimates_by_up_to_12_percent():
    """Ж2: 1524 mm for a device with D = 1355 mm (Planmeca PM 2002) under-states the geometric part by ≈ 12 %."""
    a = D.geometric(48.8, [10.0, -50.0], 1524.0, G1)
    b = D.geometric(48.8, [10.0, -50.0], 1355.0, G1)
    assert 1.0 - np.linalg.norm(a) / np.linalg.norm(b) == pytest.approx(0.111, abs=0.002)


def test_central_ray_error_changes_go_expectation_little(cfg, typical):
    """Ж2: an error of 3 mm in c changes the expected doubling of Go by only ~6 %."""
    c = _center(cfg, typical)
    h = cfg.geometry["half_width_prior_mm"]["Go"]["any"][0]
    base = np.linalg.norm(D.geometric(h, typical["Go"] - c, 1440.0, G1))
    worst = max(abs(np.linalg.norm(D.geometric(h, typical["Go"] - c - 3.0 * np.array([math.cos(a), math.sin(a)]),
                                               1440.0, G1)) / base - 1.0) for a in np.linspace(0, 2 * math.pi, 73))
    assert worst < 0.08


# ---------------------------------------------------------------------------- one pair (B6)
@pytest.mark.parametrize("theta,level", [(0.0, "none"), (2.0, "none"), (4.0, "possible"), (6.0, "significant")])
def test_rotation_from_the_horizontal_residual_of_one_pair(cfg, typical, theta, level):
    pairs = bilateral_pairs(typical, cfg.geometry, theta, codes=["Go"], d_mm=1440.0)
    a, b = pairs["Go"]
    h = cfg.geometry["half_width_prior_mm"]["Go"]["any"][0]
    res = D.analyse_pair(a, b, _center(cfg, typical), h, 1440.0, G1, FLAGS)
    assert res["rotation_deg"] == pytest.approx(theta, abs=1e-9)
    assert res["rotation_level"] == level


def test_pair_order_does_not_matter(cfg, typical):
    a, b = bilateral_pairs(typical, cfg.geometry, 3.5, codes=["Go"])["Go"]
    c = _center(cfg, typical)
    r1 = D.analyse_pair(a, b, c, 48.8, 1440.0, G1, FLAGS)
    r2 = D.analyse_pair(b, a, c, 48.8, 1440.0, G1, FLAGS)
    assert r1["rotation_deg"] == pytest.approx(r2["rotation_deg"])


def test_unknown_half_width_is_not_determined(typical):
    res = D.analyse_pair(typical["Or"] - 1, typical["Or"] + 1, typical["Po"], None, 1440.0, G1, FLAGS)
    assert res["status"] == "not_determined" and res["reason"] == "half_width_not_set"


def test_single_pair_in_pipeline_takes_psi_and_tilt_from_the_pair(cfg, typical):
    """И4 (г): one pair — ψ and φ from it for both sides (which contour is which cannot be told once the tilt is
    free): the true side (5.5°, 0°) is the smaller rotation, the other gives φ ≈ 3.8° — reported as a range."""
    out = measure_case(_doc(typical, bilateral_pairs(typical, cfg.geometry, 5.5, codes=["Go"])), cfg)
    rot = out["rotation"]
    assert rot["method"] == "single_pair" and rot["pairs_used"] == ["Go"] and rot["mc_rotation"] == "single_pair_tied"
    assert rot["psi_deg"] == pytest.approx(5.5, abs=1e-6) and rot["level_psi"] == "significant"
    assert rot["phi_deg"] == pytest.approx(0.0, abs=1e-6) and rot["phi_range_deg"][1] > 3.0 and rot["ambiguous"]
    assert rot["level_phi"] == "possible"                        # by the larger of the plausible (З2)
    assert {"rotation_asymmetry_not_separated", "rotation_significant", "tilt_possible"} <= set(out["flags"])
    assert "tilt_not_estimated" not in out["flags"]
    assert any("Значна ротація" in m for m in out["messages_uk"])


def test_single_pair_former_rule_keeps_the_tilt_out(config_copy, typical):
    from dentalceph.config import load_config

    config_copy.edit("uncertainty.yaml", lambda d: d.update(single_pair_omega="tilt_zero"))
    cfg2 = load_config(config_copy.root)
    out = measure_case(_doc(typical, bilateral_pairs(typical, cfg2.geometry, 5.5, codes=["Go"])), cfg2)
    rot = out["rotation"]
    assert rot["phi_deg"] is None and rot["level_phi"] == "not_estimated" and "tilt_not_estimated" in out["flags"]


# ---------------------------------------------------------------------------- joint fit (Ж1)
def test_joint_fit_recovers_rotation_and_tilt(cfg, typical):
    out = measure_case(_doc(typical, bilateral_pairs(typical, cfg.geometry, 4.0, 2.0)), cfg)
    rot = out["rotation"]
    assert rot["method"] == "joint_fit" and len(rot["pairs_used"]) >= 5
    assert rot["psi_deg"] == pytest.approx(4.0, abs=1e-6) and rot["phi_deg"] == pytest.approx(2.0, abs=1e-6)
    assert rot["level_psi"] == "possible" and rot["level_phi"] == "none" and rot["asymmetry"] == []
    assert "rotation_possible" in out["flags"] and "central_ray_from_Po_offset" in out["flags"]


def test_asymmetry_is_separated_from_rotation(cfg, typical):
    pairs = bilateral_pairs(typical, cfg.geometry, 4.0, 0.0, asymmetry_mm={"Go": (0.0, 6.0)})
    out = measure_case(_doc(typical, pairs), cfg)
    rot = out["rotation"]
    assert rot["asymmetry"] == ["Go"] and "asymmetry_or_contour_error:Go" in out["flags"]
    assert out["doubling"]["Go"]["test_passed"] is False and out["doubling"]["Go"]["chi2"] > 5.99
    assert all(out["doubling"][c]["test_passed"] for c in rot["pairs_used"] if c != "Go")
    assert rot["psi_deg"] == pytest.approx(4.0, abs=0.3) and rot["phi_deg"] < 1.5
    assert any("Go: асиметрія або помилка контуру — перевірити" in m for m in out["messages_uk"])


def test_tilt_flag_levels(cfg, typical):
    out = measure_case(_doc(typical, bilateral_pairs(typical, cfg.geometry, 0.0, 5.0)), cfg)
    assert out["rotation"]["level_phi"] == "significant" and "tilt_significant" in out["flags"]
    assert out["rotation"]["level"] == "significant" and out["rotation"]["level_psi"] == "none"


def test_orthogonal_projection_keeps_both_signs(cfg, typical):
    """CBCT-synthetic (g = 0): which contour is which side cannot be told — ω and −ω are equally likely."""
    pairs = bilateral_pairs(typical, cfg.geometry, 4.0, 0.0, g=(0.0, 0.0))
    doc = _doc(typical, pairs, g=None)
    doc["image"]["acquisition"] = "cbct_synthetic"
    out = measure_case(doc, cfg)
    assert out["doubling"]["Go"]["expected_mm"] == [0.0, 0.0]
    assert out["rotation"]["psi_deg"] == pytest.approx(4.0, abs=1e-6)
    assert out["rotation"]["solutions"] == 2                   # ±ω, equal weights in the Monte-Carlo (З2)
    assert "central_ray_from_Po_offset" not in out["flags"]


def test_rotation_not_estimated_without_pairs(cfg, typical):
    out = measure_case(tracing_to_input(typical), cfg)
    assert out["rotation"]["status"] == "not_determined" and out["rotation"]["reason"] == "no_pairs"
    assert "rotation_not_estimated" in out["flags"]
    go = out["doubling"]["Go"]
    assert go["status"] == "predicted" and go["rotation_included"] is False and go["h_source"] == "prior"
    assert out["doubling"]["RP"]["h_source"] == "prior_rule" and out["doubling"]["MT"]["h_source"] == "prior_rule"


def test_patient_own_half_width_wins(cfg, typical):
    doc = tracing_to_input(typical)
    doc["half_width_mm"] = {"U6": {"value_mm": 26.0, "sd_mm": None, "source": "aligner_seg"}}
    out = measure_case(doc, cfg)
    assert out["doubling"]["U6"]["h_mm"] == 26.0 and out["doubling"]["U6"]["h_source"] == "aligner_seg"
    assert out["doubling"]["L6"]["h_source"] == "prior"


def test_sex_specific_prior(cfg, typical):
    m = measure_case(tracing_to_input(typical, sex="M"), cfg)["doubling"]["Go"]["h_mm"]
    f = measure_case(tracing_to_input(typical, sex="F"), cfg)["doubling"]["Go"]["h_mm"]
    a = measure_case(tracing_to_input(typical), cfg)["doubling"]["Go"]["h_mm"]
    pri = cfg.geometry["half_width_prior_mm"]["Go"]
    assert (m, f, a) == (pri["M"][0], pri["F"][0], pri["any"][0])


@pytest.mark.parametrize("variant,teeth,pos", [("PM1", None, "PM1"), ("PM2", None, "PM2"),
                                               ("other", {"upper_premolar": "15", "lower_premolar": "44"}, None),
                                               ("other", {"upper_premolar": "55"}, None)])
def test_premolar_half_width_interpolated(cfg, typical, variant, teeth, pos):
    doc = tracing_to_input(typical, fop_variant=variant)
    if teeth:
        doc["fop_teeth"] = teeth
    out = measure_case(doc, cfg)["doubling"]
    pri, pi = cfg.geometry["half_width_prior_mm"], cfg.geometry["premolar_interpolation"]

    def expect(code, p):
        a, b = pri["canine"]["any"][0], pri[pi["to"][code]]["any"][0]
        return a + pi["position"][p] * (b - a)

    if variant in ("PM1", "PM2"):
        assert out["UPM"]["h_mm"] == pytest.approx(expect("UPM", pos))
        assert out["UPM"]["h_source"] == "prior_interpolated"
    elif teeth.get("upper_premolar") == "15":
        assert out["UPM"]["h_mm"] == pytest.approx(expect("UPM", "PM2"))
        assert out["LPM"]["h_mm"] == pytest.approx(expect("LPM", "PM1"))
    else:                                              # deciduous molar 55: no source for h
        assert out["UPM"] == {"status": "not_determined", "reason": "premolar_tooth_unknown"}


# ---------------------------------------------------------------------------- one contour (Ж3)
def test_predicted_half_doubling_orders_of_magnitude(cfg_keep, typical):
    """Ж3 table at ψ = 5° (h from the table, g = 1, D = 1440): Po ≈ 4.6, Ar ≈ 4.6, Or either ≈ 1.2 or ≈ 4.6
    (geometry acts along the same axis), U6 ≈ 2.5 ± 1.2."""
    cfg = cfg_keep        # К1 safeguard off: the geometry of Ar at a significant rotation
    pairs = bilateral_pairs(typical, cfg.geometry, 5.0, codes=["Go"])
    doc = _doc(typical, pairs)
    doc["landmarks"]["Ar"]["contour_tangent_px"] = [1.0, 0.0]          # horizontal contour: shift = horizontal
    out = measure_case(doc, cfg)
    half = {c: out["doubling"][c]["half_length_mm"] for c in ("Po", "Ar", "Or", "U6")}
    assert all(out["doubling"][c]["rotation_included"] for c in half)
    assert 4.3 < half["Po"] < 4.9 and 4.3 < half["Ar"] < 4.9
    assert 0.9 < half["Or"] < 1.9 or 4.2 < half["Or"] < 4.9
    assert 1.3 < half["U6"] < 3.7


def test_ar_slides_along_the_cranial_base_contour(cfg_keep, typical):
    """З4, І2: the condyle's posterior border shifts by w; the new Ar is where it meets the cranial-base contour
    (direction v = Ar → Ba): t·v, t = (w × u) / (v × u).  The other contour is a parallel translation of the visible
    one, so u is the direction of the VISIBLE contour — found Ar → found RP (both with one contour here): t is
    linear in w and both sides give the same length (u taken from the corrected Ar fed the shift back into it)."""
    cfg = cfg_keep        # К1 safeguard off: the geometry of Ar at a significant rotation
    out = measure_case(_doc(typical, bilateral_pairs(typical, cfg.geometry, 5.0, codes=["Go"])), cfg)
    ar = out["doubling"]["Ar"]
    assert ar["shift_direction"] == "Ar_Ba" and ar["ramus_direction"] == "Ar_RP"
    assert ar["ramus_direction_of"] == "visible_contour"
    w = np.asarray(ar["predicted_mm"]) / 2.0
    shift = np.asarray(ar["half_shift_mm"])                         # t·v of the + side: the true Ar = found − t·v
    v = P.unit(typical["Ba"] - typical["Ar"])
    u = P.unit(typical["RP"] - typical["Ar"])
    assert abs(P.cross(shift, u) - P.cross(w, u)) < 1e-9           # Ar + shift lies on the shifted ramus border
    assert abs(P.cross(shift, v)) < 1e-9                            # … and on the cranial-base line through Ar
    beta = math.degrees(math.atan(abs(v[1] / v[0])))                 # slope of Ar → Ba below the horizontal
    # the typical tracing is built from N–S–Ar 123°, N–S–Ba 130°, S–Ar 35, S–Ba 45 mm, SN–FH 7°: Ar → Ba ≈ 34°
    assert 30.0 < beta < 40.0
    # w is mostly horizontal and u nearly vertical: t ≈ 1.0–1.2·|w| here
    assert 0.9 < ar["shift_over_half_doubling"] < 1.35
    assert ar["half_length_other_side_mm"] == pytest.approx(ar["half_length_mm"], rel=1e-9)
    doc = _doc(typical, bilateral_pairs(typical, cfg.geometry, 5.0, codes=["Go"]))
    doc["landmarks"]["Ar"]["contour_tangent_px"] = [1.0, 0.8]     # stage 2: tangent of the found contour wins
    assert measure_case(doc, cfg)["doubling"]["Ar"]["shift_direction"] == "contour_tangent"


def test_ar_without_ba(cfg, typical):
    """Ba absent: horizontal direction assumed — unless the rotation is significant, then Ar is not determined."""
    small = _doc(typical, bilateral_pairs(typical, cfg.geometry, 2.0, codes=["Go"]))
    del small["landmarks"]["Ba"]
    out = measure_case(small, cfg)
    assert out["doubling"]["Ar"]["shift_direction"] == "horizontal_assumed"
    assert "ar_horizontal_assumed" in out["flags"]
    assert {"parameter": "ar_shift_direction", "value": "horizontal_assumed", "status": "assumed",
            "config": None} in out["assumptions"]
    big = _doc(typical, bilateral_pairs(typical, cfg.geometry, 6.0, codes=["Go"]))
    del big["landmarks"]["Ba"]
    out = measure_case(big, cfg)
    assert out["doubling"]["Ar"]["reason"] == "ar_no_Ba_significant_rotation"
    assert "ar_not_determined:no_Ba_significant_rotation" in out["flags"]
    for mid in ("N_S_Ar", "S_Ar_Go", "Ar_Go_Me"):
        assert out["measurements"][mid]["status"] == "hidden_not_determined", mid
    assert out["measurements"]["SNA"]["status"] == "ok"


def test_ar_ramus_parallel_to_base_is_not_determined(cfg, typical):
    pts = dict(typical)
    pts["Ba"] = typical["Ar"] + 30.0 * P.unit(typical["RP"] - typical["Ar"]) + np.array([0.5, 0.0])
    out = measure_case(tracing_to_input(pts), cfg)
    assert out["doubling"]["Ar"]["reason"] == "ar_ramus_and_base_nearly_parallel"
    assert out["measurements"]["S_Ar_Go"]["status"] == "hidden_not_determined"


def test_pair_midpoint_mismatch_warning(cfg, typical):
    pairs = bilateral_pairs(typical, cfg.geometry, 0.0)
    a, b = pairs["Go"]
    pairs["Go"] = (a + np.array([3.0, 0.0]), b + np.array([3.0, 0.0]))     # working point no longer the midpoint
    out = measure_case(tracing_to_input(typical, pairs=pairs), cfg)
    assert "pair_midpoint_mismatch:Go" in out["flags"]
