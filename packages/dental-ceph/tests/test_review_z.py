"""Independent review of the code for decisions З1–З8 and the Ar two-contour model (separate agent, 30.10):
each test states the expected behaviour and failed on the code as reviewed; all fixed."""

import copy
import math

import numpy as np
import pytest

from dentalceph import bilateral as B
from dentalceph.geometry import doubling as D
from dentalceph.geometry import primitives as P
from dentalceph.measure import measure_case
from dentalceph.phantoms import bilateral_pairs, tracing_to_input


def _doc(typical, cfg, psi, phi, codes=None, **kw):
    pairs = bilateral_pairs(typical, cfg.geometry, psi, phi, codes=codes)
    doc = tracing_to_input(typical, pairs=pairs, **kw)
    doc["patient"]["dentition"] = "permanent"
    return doc


# 1 (serious) ------------------------------------------------ Ar pair across the base: σ = 1e-6 mm by default
def test_ar_pair_off_the_base_line_does_not_wreck_the_fit(cfg, typical):
    """Shipped config: no point σ (sigma_mm null, contour_sigma_mm null).  The two Ar contours never lie
    exactly on Ar→Ba; 0.5 mm off the line must not flag every pair nor collapse ψ = 4°, φ = 2° to ≈ 0."""
    doc = _doc(typical, cfg, 4.0, 2.0)
    n = P.normal(P.unit(typical["Ba"] - typical["Ar"]))
    pp = doc["landmarks"]["Ar"]["pair_px"]
    pp[1] = [pp[1][0] + 0.5 * n[0] / 0.1, pp[1][1] - 0.5 * n[1] / 0.1]
    r = measure_case(doc, cfg)["rotation"]
    assert r["psi_deg"] == pytest.approx(4.2, abs=0.5)
    assert r["phi_deg"] == pytest.approx(1.9, abs=0.5)
    assert set(r["asymmetry"]) <= {"Ar"}


# 2 (serious) ------------------------------------------------ no central ray: the mixture silently disappears
@pytest.mark.parametrize("how", ["uncertain", "absent"])
def test_single_contours_keep_their_doubling_without_po(cfg, typical, how):
    """Every bilateral point a single contour.  Without a usable Po the doubling of Go / Ar is not smaller,
    so the intervals of Go/Ar angles must not shrink (or they must be withheld / flagged)."""
    doc = tracing_to_input(typical)
    doc["patient"]["dentition"] = "permanent"
    ref = measure_case(doc, cfg, sigma_mm=0.5, samples=1000)
    doc2 = copy.deepcopy(doc)
    if how == "uncertain":
        doc2["landmarks"]["Po"]["status"] = "uncertain"
    else:
        del doc2["landmarks"]["Po"]
    out = measure_case(doc2, cfg, sigma_mm=0.5, samples=1000)
    # fixed by withholding: no central ray → the doubling of a single contour is not modelled → no interval
    u = out["measurements"]["S_Ar_Go"]["uncertainty"]
    assert u["status"] == "not_estimated" and u["reason"] == "single_contour_doubling_not_modelled"
    assert "Go" in u["landmarks"] and any(f.startswith("single_contour_doubling_not_modelled:Go:no_central_ray")
                                          for f in out["flags"])
    assert out["rotation"]["reason"] == "no_central_ray"
    assert out["measurements"]["SNA"]["uncertainty"]["status"] == "ok"            # midline measures keep theirs


# 3 (medium) ------------------------------------------------- docs 32а: deterministic output = smaller rotation
def test_deterministic_rotation_is_the_smaller_plausible_one(cfg, typical):
    r = measure_case(_doc(typical, cfg, -4.0, 0.0, codes=["Or"]), cfg)["rotation"]
    assert r["ambiguous"]
    assert r["psi_deg"] == pytest.approx(r["psi_range_deg"][0], abs=1e-6)


# 4 (medium) ------------------------------------------------- one pair: the h prior is missing from cov(ω)
def test_single_pair_omega_covariance_includes_h(cfg, typical):
    cap = {}
    orig = D.fit_rotation

    def spy(*a, **k):
        cap["r"] = orig(*a, **k)
        return cap["r"]

    B.D.fit_rotation = spy
    try:
        doc = tracing_to_input(typical, pairs=bilateral_pairs(typical, cfg.geometry, 8.0, codes=["Go"]),
                               projection_g=[1.0, 1.0], source_to_midsagittal_mm=1440.0)
        measure_case(doc, cfg, sigma_mm=0.5, samples=500)
    finally:
        B.D.fit_rotation = orig
    sd = math.degrees(math.sqrt(cap["r"]["solutions"][0]["cov_omega"][0][0]))
    # contour+asymmetry part alone ≈ 1.06°; h: 4.1 / 48.8 of 8° ≈ 0.67° → ≈ 1.26°
    assert sd > 1.2


# 5 (minor) -------------------------------------------------- reporting: what the result rests on is listed
def test_no_scale_pairs_list_what_the_rough_scale_rotation_used(cfg, typical):
    """І3: without a trusted scale the rotation is estimated with the rough one — the h priors, the unknown device
    and the central ray from Po it rests on are listed (before І3 nothing used them here and nothing was)."""
    codes = ["Or", "Po", "Go", "Ar", "Co", "U6", "L6", "UPM", "LPM", "RP", "MT"]
    hw = {"UPM": 21.5, "LPM": 21.5, "RP": 50.5, "MT": 48.8}
    doc = tracing_to_input(typical, pairs=bilateral_pairs(typical, cfg.geometry, 4.0, 2.0, codes=codes,
                                                          half_widths=hw))
    doc["patient"]["dentition"] = "permanent"
    doc["scale"] = {"method": "none"}
    out = measure_case(doc, cfg, sigma_mm=0.5, samples=500)
    assert out["rotation"]["status"] == "ok" and out["rotation"]["scale"] == "rough"
    assert out["uncertainty"]["estimated"] and out["uncertainty"]["single_contour_mixture"] is None
    listed = {a["parameter"] for a in out["assumptions"]}
    assert {"half_width_prior_mm.Po", "half_width_prior_mm.Or"} <= listed
    assert {"central_ray_from_Po_offset", "projection_g_unknown", "source_distance_unknown"} <= set(out["flags"])


# 6 (minor) -------------------------------------------------- Ar single contour: other side of the BEST solution
def test_other_side_length_belongs_to_the_reported_solution(cfg_keep, typical):
    cfg = cfg_keep        # К1 safeguard off: the geometry of Ar at a significant rotation
    out = measure_case(_doc(typical, cfg, 2.0, -2.5, codes=["U6", "L6"]), cfg)
    e, r = out["doubling"]["Ar"], out["rotation"]
    assert r["ambiguous"]
    alpha = out["orientation"]["horizontal_inclination_deg"]
    c = np.asarray(r["projection"]["central_ray_point"]["mm"])
    pts = {k: np.asarray(v["mm"]) for k, v in out["landmarks"].items()}
    dv = D.predicted(e["h_mm"], pts["Ar"] - c, 1440.0, r["g_used"]["value"], r["omega"], alpha)
    # І2: u of the visible contour (found Ar → found RP, both with one contour here)
    other = B.ar_crossing_shift(dv / 2, pts["Ar"], P.unit(pts["Ba"] - pts["Ar"]), -1.0,
                                u=P.unit(pts["RP"] - pts["Ar"]))
    assert e["half_length_other_side_mm"] == pytest.approx(float(np.linalg.norm(other)), abs=1e-6)


# 7 (minor) -------------------------------------------------- Ar pair gated by the 20° safeguard: not listed
def test_ar_pair_safeguard_is_an_assumption_when_it_decides(cfg, typical):
    t = dict(typical)
    t["Ba"] = typical["Ar"] + 45.0 * P.rotate(P.unit(typical["RP"] - typical["Ar"]), 10.0)
    out = measure_case(_doc(t, cfg, 4.0, 2.0, codes=["Go", "Ar", "Po"]), cfg)
    ar = out["doubling"]["Ar"]
    assert ar["not_in_fit_reason"] == "ar_ramus_and_base_nearly_parallel"
    assert "ar_shift.min_angle_deg" in {a["parameter"] for a in out["assumptions"]}
    assert ar.get("rotation_deg") is None          # B6 on the non-oblique model is meaningless for Ar


# 8 (minor) -------------------------------------------------- the order of the two contours moves the MC seed
def test_contour_order_does_not_change_the_intervals(cfg, typical):
    doc = _doc(typical, cfg, 4.0, 2.0)
    doc2 = copy.deepcopy(doc)
    for d in doc2["landmarks"].values():
        if "pair_px" in d:
            d["pair_px"] = d["pair_px"][::-1]
    a = measure_case(doc, cfg, sigma_mm=0.5, samples=500)["measurements"]["ANB"]["uncertainty"]["ci95"]
    b = measure_case(doc2, cfg, sigma_mm=0.5, samples=500)["measurements"]["ANB"]["uncertainty"]["ci95"]
    assert a == b


# 11 (minor) ------------------------------------------------- Co and Ar: the same condyle, one pair in the fit
def test_co_and_ar_pairs_count_the_condyle_once(cfg, typical):
    out = measure_case(_doc(typical, cfg, 4.0, 2.0, codes=["Go", "Po", "Ar", "Co"]), cfg)
    assert "Co" in out["rotation"]["pairs_used"] and "Ar" not in out["rotation"]["pairs_used"]
    assert out["doubling"]["Ar"]["not_in_fit_reason"] == "same_structure_as_Co"
    alone = measure_case(_doc(typical, cfg, 4.0, 2.0, codes=["Go", "Po", "Ar"]), cfg)
    assert "Ar" in alone["rotation"]["pairs_used"]


# 9 (minor) -------------------------------------------------- cov_px is the midpoint's: the separation has 4×
def test_cov_px_of_a_pair_is_the_midpoint_covariance(cfg, typical):
    doc = _doc(typical, cfg, 3.0, 1.0, codes=["Go", "Po", "Or"])
    for c_ in ("Go", "Po", "Or"):
        doc["landmarks"][c_]["cov_px"] = [[25.0, 0.0], [0.0, 25.0]]                 # 0.5 mm per axis (0.1 mm px)
    by_cov = measure_case(doc, cfg, samples=500)["doubling"]
    by_sigma = measure_case(_doc(typical, cfg, 3.0, 1.0, codes=["Go", "Po", "Or"]), cfg, sigma_mm=math.sqrt(2) * 0.5,
                            samples=500)["doubling"]
    # midpoint σ 0.5 ⇔ contour σ 0.5·√2: the same σ of the separation in the fit
    for c_ in ("Go", "Po", "Or"):
        assert by_cov[c_]["fit_sigma_mm"] == pytest.approx(by_sigma[c_]["fit_sigma_mm"], rel=1e-9)


# 10 (minor) ------------------------------------------------- g unknown and not fitted: its spread enters σ
def test_unfitted_unknown_g_widens_the_fit_sigma(config_copy, typical):
    from dentalceph.config import load_config

    base = load_config(config_copy.root)
    doc = tracing_to_input(typical, pairs=bilateral_pairs(typical, base.geometry, 4.0, 1.0, codes=["Go", "Po"]))
    doc["patient"]["dentition"] = "permanent"
    a = measure_case(doc, base)["doubling"]["Go"]["fit_sigma_mm"]
    config_copy.edit("geometry.yaml", lambda d: d["projection"]["g"].update(fit=False))
    b = measure_case(doc, load_config(config_copy.root))["doubling"]["Go"]["fit_sigma_mm"]
    # in quadrature: 2h·|r_y|·E[1/D]·SD(g) = 2·48.8·≈ 48 / 1440·0.29 ≈ 0.9 mm for Go's vertical
    assert math.sqrt(b[1] ** 2 - a[1] ** 2) == pytest.approx(0.94, abs=0.15)


def test_device_profile_without_frame_check_is_an_assumption(cfg, typical):
    doc = tracing_to_input(typical, scale_method="device_profile")
    doc["scale"].pop("frame_matches_native", None)
    out = measure_case(doc, cfg)
    assert out["scale"]["source_class"] == "B"
    assert {"parameter": "scale.frame_matches_native", "value": True, "status": "assumed", "config": None} \
        in out["assumptions"]


def test_class_a_scale_sigma_assumption_only_with_the_monte_carlo(cfg, typical):
    doc = tracing_to_input(typical, scale_method="ruler")
    det = measure_case(doc, cfg)
    assert "scale_sigma_not_given" not in det["flags"]
    assert "scale.sigma_rel" not in {a["parameter"] for a in det["assumptions"]}
    mc = measure_case(doc, cfg, sigma_mm=0.5, samples=500)
    assert "scale_sigma_not_given" in mc["flags"] and "scale.sigma_rel" in {a["parameter"] for a in mc["assumptions"]}


def test_cbct_without_pairs_lists_no_half_widths(cfg, typical):
    doc = tracing_to_input(typical)
    doc["patient"]["dentition"] = "permanent"
    doc["image"]["acquisition"] = "cbct_synthetic"
    out = measure_case(doc, cfg, sigma_mm=0.5, samples=500)
    assert not {a["parameter"] for a in out["assumptions"] if a["parameter"].startswith("half_width_prior_mm")}
