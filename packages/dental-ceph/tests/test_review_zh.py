"""Findings of the independent review of the Ж1–Ж5 code (30.10.2026) and the tests it asked for."""

import math

import numpy as np
import pytest

from dentalceph import bilateral as B
from dentalceph.geometry import doubling as D
from dentalceph.geometry import primitives as P
from dentalceph.measure import measure_case
from dentalceph.phantoms import bilateral_pairs, tracing_to_input


def _m(out, mid):
    return out["measurements"][mid]


def _doc(typical, pairs, g=(1.0, 1.0), **kw):
    return tracing_to_input(typical, pairs=pairs, projection_g=list(g), source_to_midsagittal_mm=1440.0, **kw)


def _tilted(typical, deg):
    rot = lambda p: P.rotate(p, deg, typical["Po"])
    return rot, {k: rot(v) for k, v in typical.items()}


# 1 ---------------------------------------------------------------- one pair: the order of the contours
def test_single_pair_does_not_depend_on_contour_order(cfg_keep, typical):
    """Scanning device g = (1, 0): the vertical residual cannot tell the sides — the result must not follow
    the order of pair_px; both readings of ψ are reported and the level follows the larger one."""
    cfg = cfg_keep        # К1 safeguard off: the geometry of Ar at a significant rotation
    a, b = bilateral_pairs(typical, cfg.geometry, 2.0, codes=["Or"], g=(1.0, 0.0))["Or"]
    outs = [measure_case(_doc(typical, {"Or": pr}, g=(1.0, 0.0)), cfg) for pr in ((a, b), (b, a))]
    r1, r2 = (o["rotation"] for o in outs)
    for key in ("psi_deg", "psi_range_deg", "ambiguous", "level_psi", "omega"):
        assert r1[key] == r2[key], key
    assert r1["psi_deg"] == pytest.approx(2.0, abs=1e-9) and r1["ambiguous"] is True
    assert r1["psi_range_deg"][1] == pytest.approx(7.17, abs=0.01) and r1["level_psi"] == "significant"
    assert "rotation_ambiguous" in outs[0]["flags"] and outs[0]["flags"] == outs[1]["flags"]
    for c in ("Po", "Ar", "U6", "Go"):
        assert outs[0]["doubling"][c]["half_length_mm"] == outs[1]["doubling"][c]["half_length_mm"]
        assert len(outs[0]["doubling"][c]["half_length_range_mm"]) == 2


@pytest.mark.parametrize("code,psi,g", [("Or", -5.0, (1.0, 1.0)), ("Ar", 3.2, None), ("Po", 5.0, (1.0, 1.0))])
def test_doubling_and_rotation_blocks_agree_on_the_side(cfg, typical, code, psi, g):
    pairs = bilateral_pairs(typical, cfg.geometry, psi, codes=[code])
    doc = _doc(typical, pairs, g=g) if g else tracing_to_input(typical, pairs=pairs)
    out = measure_case(doc, cfg, sigma_mm=0.3)
    assert out["doubling"][code]["rotation_deg"] == pytest.approx(out["rotation"]["psi_deg"], abs=1e-9)
    assert out["doubling"][code]["orientation"] == "rotation_fit"
    if g:
        # З2: the deterministic output is the smaller plausible rotation, the range holds the true one
        rot = out["rotation"]
        assert rot["psi_deg"] == pytest.approx(rot["psi_range_deg"][0], abs=1e-12)
        assert abs(psi) in (pytest.approx(rot["psi_range_deg"][0], abs=1e-6), pytest.approx(rot["psi_range_deg"][1], abs=1e-6))


def _only_ar_sigma(config_copy, sigma=0.4):
    from dentalceph.config import load_config

    config_copy.edit("uncertainty.yaml", lambda d: d["sigma_mm"].update(default=1e-6, per_landmark={"Ar": sigma},
                                                                        source="тест: σ лише в Ar"))
    return load_config(config_copy.root)


def test_pair_midpoint_sigma_is_contour_over_sqrt2(config_copy, typical):
    """З1: σ of the midpoint of two contours = σ_contour / √2, no residual — N–S–Ar moves only through Ar here
    (|∂/∂Ar| = 1.64°/mm on the typical tracing)."""
    cfg2 = _only_ar_sigma(config_copy)
    pairs = bilateral_pairs(typical, cfg2.geometry, 0.0, codes=["Ar", "Go", "Po"])
    out = measure_case(_doc(typical, pairs), cfg2, samples=4000)
    assert out["rotation"]["asymmetry"] == []
    from dentalceph.sensitivity import sensitivity

    grad = next(r["per_mm"] for r in sensitivity(cfg2, ids=["N_S_Ar"])["N_S_Ar"] if r["landmark"] == "Ar")
    assert _m(out, "N_S_Ar")["uncertainty"]["sd"] == pytest.approx(grad * 0.4 / math.sqrt(2.0), rel=0.06)


def test_failed_chi2_adds_half_the_residual_along_it(config_copy, typical):
    cfg2 = _only_ar_sigma(config_copy)
    clean = bilateral_pairs(typical, cfg2.geometry, 0.0, codes=["Ar", "Go", "Po", "Or"])
    bad = bilateral_pairs(typical, cfg2.geometry, 0.0, codes=["Ar", "Go", "Po", "Or"], asymmetry_mm={"Ar": (8.0, 0.0)})
    a = measure_case(_doc(typical, clean), cfg2, samples=4000)
    b = measure_case(_doc(typical, bad), cfg2, samples=4000)
    assert "asymmetry_or_contour_error:Ar" in b["flags"] and b["doubling"]["Ar"]["test_passed"] is False
    assert _m(b, "N_S_Ar")["uncertainty"]["sd"] > 2.0 * _m(a, "N_S_Ar")["uncertainty"]["sd"]


def test_legacy_b6_gives_wider_intervals(config_copy, typical):
    """Only for the comparison of coverage: the old B6 rule (½ residual with the rotation) is far wider."""
    from dentalceph.config import load_config

    cfg2 = _only_ar_sigma(config_copy)
    pairs = bilateral_pairs(typical, cfg2.geometry, 5.0, codes=["Ar", "Go", "Po"])
    new = measure_case(_doc(typical, pairs), cfg2, samples=2000)
    config_copy.edit("uncertainty.yaml", lambda d: d.update(pair_midpoint_sigma="b6_half_residual"))
    old = measure_case(_doc(typical, pairs), load_config(config_copy.root), samples=2000)
    assert old["uncertainty"]["pair_midpoint_sigma"] == "b6_half_residual"
    assert _m(old, "N_S_Ar")["uncertainty"]["sd"] > 3.0 * _m(new, "N_S_Ar")["uncertainty"]["sd"]


# 3 ---------------------------------------------------------------- nothing reported that was not used
def test_nothing_listed_when_the_monte_carlo_did_not_run(cfg, config_copy, typical):
    doc = tracing_to_input(typical)
    doc["scale"] = {"method": "none"}
    out = measure_case(doc, cfg)                                  # σ = null: no Monte-Carlo
    # the age is not stated: the adult norms give no status (аудит 17.11, P1-03), so the threshold of z did not take
    # part either
    assert {a["parameter"] for a in out["assumptions"]} == {"pixel_aspect_y_over_x", "dentition"}
    adult = measure_case(dict(doc, patient={"age_years": 30}), cfg)
    assert {a["parameter"] for a in adult["assumptions"]} == {"z_status.normal_within", "pixel_aspect_y_over_x",
                                                              "dentition"}
    assert not {"central_ray_from_Po_offset", "projection_g_unknown"} & set(out["flags"])
    assert out["uncertainty"]["single_contour_mixture"] is None and out["uncertainty"]["rough_scale"] is None
    # the same case with the Monte-Carlo: no pairs and no mm — the rotation is not estimated, every single contour
    # is withheld (И4 б), so the mixture shaped no reported number and none of its parameters is listed
    ran = measure_case(doc, cfg, sigma_mm=0.3)
    params = {a["parameter"] for a in ran["assumptions"]}
    assert {"u1_status", "age_years", "rough_scale.sn_reference", "contours"} <= params     # the rough scale: midline
    assert not {"half_width_prior_mm.Po", "premolar_interpolation", "ar_shift.min_angle_deg"} & params
    assert not {"central_ray_from_Po_offset", "projection_g_unknown"} & set(ran["flags"])
    assert ran["uncertainty"]["single_contour_mixture"] is None and "Po" in ran["uncertainty"]["intervals_withheld"]
    assert ran["uncertainty"]["rough_scale"]["sources"] == ["S-N", "U1"]
    assert "single_contour_asymmetry" not in params                # confirmed (И5)
    # the former rule (geometric doubling only) lets the mixture shape the intervals — then it is listed
    from dentalceph.config import load_config

    config_copy.edit("uncertainty.yaml", lambda d: d.update(without_rotation="geometric_only"))
    old = measure_case(doc, load_config(config_copy.root), sigma_mm=0.3)
    params = {a["parameter"] for a in old["assumptions"]}
    assert {"half_width_prior_mm.Po", "premolar_interpolation", "ar_shift.min_angle_deg"} <= params
    assert {"central_ray_from_Po_offset", "projection_g_unknown"} <= set(old["flags"])
    assert old["uncertainty"]["single_contour_mixture"]["points"]


def test_premolar_interpolation_lists_the_priors_it_uses(cfg, typical):
    doc = tracing_to_input(typical)
    del doc["landmarks"]["L6"]
    params = {a["parameter"] for a in measure_case(doc, cfg)["assumptions"]}
    assert {"premolar_interpolation", "half_width_prior_mm.L6"} <= params      # LPM: canine → L6 prior


# 4 ---------------------------------------------------------------- horizontal without FH
def test_without_fh_the_horizontal_is_sn_minus_7(cfg, typical):
    """Decision 30.10: the fallback horizontal is SN − 7°; the head is tilted 12° in the image, Or uncertain."""
    rot, pts = _tilted(typical, 12.0)
    pairs = {k: (rot(a), rot(b)) for k, (a, b) in bilateral_pairs(typical, cfg.geometry, 5.0).items()}
    doc = tracing_to_input(pts, pairs=pairs, projection_g=[1.0, 1.0], source_to_midsagittal_mm=1440.0)
    doc["landmarks"]["Or"]["status"] = "uncertain"
    out = measure_case(doc, cfg)
    assert out["rotation"]["horizontal"] == "HP_SN_minus_7" and out["orientation"]["reference_horizontal"] == "HP_SN_minus_7"
    assert out["rotation"]["psi_deg"] == pytest.approx(5.0, abs=1e-6) and out["rotation"]["phi_deg"] < 1e-6
    assert "horizontal_from_SN" in out["flags"] and any("SN − 7°" in m for m in out["messages_uk"])
    doc["landmarks"]["S"]["status"] = "uncertain"
    out = measure_case(doc, cfg)
    assert out["rotation"]["horizontal"] == "image" and out["orientation"]["reference_horizontal"] is None
    assert "horizontal_image_axis" in out["flags"]


# 6 ---------------------------------------------------------------- small ones
def test_pairs_without_a_central_ray(cfg, typical):
    doc = tracing_to_input(typical, pairs=bilateral_pairs(typical, cfg.geometry, 4.0))
    del doc["landmarks"]["Po"]
    out = measure_case(doc, cfg)
    assert out["rotation"]["reason"] == "no_central_ray" and "rotation_not_estimated" in out["flags"]


def test_film_photo_and_metadata_conflict_both_reported(cfg, typical):
    doc = tracing_to_input(typical)
    doc["image"].update(acquisition="film_photo", metadata_conflict=True)
    out = measure_case(doc, cfg)
    assert {"film_photo_uncorrected", "metadata_conflict", "preliminary"} <= set(out["flags"])
    assert len([m for m in out["messages_uk"] if "z не показано" in m]) == 2


def test_ar_direction_field_says_where_it_came_from(cfg, typical):
    ar = measure_case(tracing_to_input(typical), cfg)["doubling"]["Ar"]
    assert ar["shift_direction"] == "Ar_Ba" and ar["ramus_direction"] == "Ar_RP"
    doc = tracing_to_input(typical)
    doc["landmarks"]["Ar"]["contour_tangent_px"] = [1.0, 0.4]
    assert measure_case(doc, cfg)["doubling"]["Ar"]["shift_direction"] == "contour_tangent"
    doc = tracing_to_input(typical)
    del doc["landmarks"]["RP"]
    ar = measure_case(doc, cfg)["doubling"]["Ar"]
    assert ar["ramus_direction"] == "vertical_assumed"


# 7 ---------------------------------------------------------------- tests that catch wrong behaviour
def test_doctor_formula_through_the_code(cfg, typical):
    """θ = arcsin(residual_detector / (2·h·M)): a pair with a known 6 mm horizontal residual at mid-sagittal scale."""
    h, m = 47.0, 1.1
    c = typical["Po"]
    mid = typical["Go"]
    geo = D.geometric(h, mid - c, 1440.0, [1.0, 1.0])
    sep = geo + np.array([6.0, 0.0])
    res = D.analyse_pair(mid - sep / 2, mid + sep / 2, c, h, 1440.0, [1.0, 1.0], {"possible": 3, "significant": 5})
    assert math.radians(res["rotation_deg"]) == pytest.approx(math.asin(6.0 * m / (2 * h * m)), abs=1e-12)


def _cfg_edit(config_copy, name, fn):
    from dentalceph.config import load_config

    config_copy.edit(name, fn)
    return load_config(config_copy.root)


def test_mixture_on_a_tilted_head_moves_po_and_or_along_fh(config_copy, typical):
    """ω is in the FH frame; turning it into the image frame with the wrong sign would push Po and Or across FH.
    The former rule «one pair — tilt 0» (still selectable, for the coverage comparison) isolates the transform."""
    cfg2 = _cfg_edit(config_copy, "uncertainty.yaml", lambda d: d.update(single_pair_omega="tilt_zero"))
    rot, pts = _tilted(typical, 15.0)
    pairs = {k: (rot(a), rot(b)) for k, (a, b) in bilateral_pairs(typical, cfg2.geometry, 5.0, codes=["Go"]).items()}
    out = measure_case(tracing_to_input(pts, pairs=pairs, projection_g=[1.0, 1.0], source_to_midsagittal_mm=1440.0),
                       cfg2, sigma_mm=0.05)
    assert out["rotation"]["psi_deg"] == pytest.approx(5.0, abs=1e-6)
    assert out["rotation"]["mc_rotation"] == "single_pair_tilt_zero"
    # along FH ≈ 0.4°, plus the natural asymmetry of Po and Or in the mixture ≈ 0.65°; the wrong sign gives ≈ 2.5°
    assert _m(out, "SN_FH")["uncertainty"]["sd"] < 1.0


@pytest.mark.parametrize("tilt", [0.0, 15.0])
def test_one_pair_tilt_comes_from_the_pair_itself(cfg, typical, tilt):
    """И4 (г): with one pair the tilt is never set to 0 — ω is tied to the pair draw by draw (g, D, c, h,
    asymmetry). A pair with little vertical geometry (Po, Or, Co) fixes the tilt well; a Go pair cannot tell the
    sides apart, and the wrong side means a tilt of ≈ 2·ρ_y — the FH angles are wide, honestly so. The same on a head
    tilted 15° in the image (ω is in the FH frame)."""
    rot, pts = _tilted(typical, tilt)
    got = {}
    for code in ("Po", "Or", "Co", "Go"):
        pairs = {k: (rot(a), rot(b)) for k, (a, b) in bilateral_pairs(typical, cfg.geometry, 4.0, codes=[code]).items()}
        out = measure_case(tracing_to_input(pts, pairs=pairs, projection_g=[1.0, 1.0], source_to_midsagittal_mm=1440.0),
                           cfg, sigma_mm=0.05, samples=2000)
        assert out["rotation"]["mc_rotation"] == "single_pair_tied" and out["rotation"]["phi_deg"] is not None
        got[code] = (out["rotation"]["probabilities"]["p_tilt_ge_3"], _m(out, "SN_FH")["uncertainty"]["sd"])
    for code in ("Po", "Or", "Co"):
        assert got[code][0] < 0.01 and got[code][1] < 1.0, (code, got[code])
    assert got["Go"][0] > 0.15 and got["Go"][1] > 2.0, got["Go"]


def test_projection_error_term_is_off_and_over_10_deg_has_no_z(cfg, typical):
    """И1 (б): no projection-error term — the rotation is handled by the doubling model; > 10° — angles without z."""
    def run(psi, phi=0.0):
        return measure_case(_doc(typical, bilateral_pairs(typical, cfg.geometry, psi, phi)), cfg, sigma_mm=1e-4,
                            samples=4000)
    for psi in (0.0, 4.0, 7.0):
        out = run(psi)
        assert _m(out, "SNA")["uncertainty"]["sd"] < 0.05, psi    # SNA has no bilateral points: nothing is added
        assert "projection_error_applied" not in out["flags"]
        assert out["rotation"]["projection_error_deg"]["bound_deg"] is None
    o11 = run(9.0, 6.0)                                            # √(81 + 36) ≈ 10.8° > 10°
    assert "rotation_over_10_deg" in o11["flags"]
    m = _m(o11, "SNA")
    assert m["norm"]["z"] is None and m["norm"]["reason"] == "head_rotation_over_10_deg"
    assert _m(o11, "Wits")["norm"]["reason"] != "head_rotation_over_10_deg"      # mm: not this rule
    p = run(7.0)["rotation"]["probabilities"]
    assert p["p_rot_ge_5"] > 0.9 and p["p_rot_ge_3"] > p["p_rot_ge_5"] - 1e-12 and p["p_total_ge_10"] < 0.05


def test_former_projection_error_bands_still_work_for_the_comparison(config_copy, typical):
    """The former З1 term (±1° from 3°, ±2° from 5°) stays selectable in geometry.yaml — only for the coverage
    comparison; it is not the decided rule."""
    cfg2 = _cfg_edit(config_copy, "geometry.yaml",
                     lambda d: d["projection_error_deg"].update(bands=[[3.0, 1.0], [5.0, 2.0]]))

    def sd(psi):
        out = measure_case(_doc(typical, bilateral_pairs(typical, cfg2.geometry, psi)), cfg2, sigma_mm=1e-4,
                           samples=4000)
        return _m(out, "SNA")["uncertainty"]["sd"], out
    s4, o4 = sd(4.0)
    s7, _ = sd(7.0)
    assert s4 == pytest.approx(1.0 / math.sqrt(3.0), rel=0.15)     # uniform ±1°
    assert s7 == pytest.approx(2.0 / math.sqrt(3.0), rel=0.15)     # uniform ±2°
    assert o4["rotation"]["projection_error_deg"]["bound_deg"] == 1.0 and "projection_error_applied" in o4["flags"]


def test_no_scale_mixture_matches_the_mm_run(config_copy, typical):
    """Without mm the mixture runs in image units (× units per mm): the FOP angles get the same spread. No pairs
    here, so the former rule «geometric doubling only» (selectable for the comparison) keeps the intervals."""
    cfg2 = _cfg_edit(config_copy, "uncertainty.yaml", lambda d: d.update(without_rotation="geometric_only"))
    mm = measure_case(tracing_to_input(typical), cfg2, sigma_mm=0.3, samples=4000)
    doc = tracing_to_input(typical)
    doc["scale"] = {"method": "none"}
    doc["image"]["pixel_aspect_y_over_x"] = 1.0
    rel = measure_case(doc, cfg2, sigma_mm=0.3, samples=4000)
    # (the rough scale of the typical tracing is 5.7 % above the true one, and f varies by draw: the spreads in mm
    # of the asymmetry and the doubling come out ~6–10 % wider for the angles with Ar)
    for mid, tol in (("SN_FOP", 0.1), ("FMA", 0.1), ("S_Ar_Go", 0.13)):
        assert _m(rel, mid)["uncertainty"]["sd"] == pytest.approx(_m(mm, mid)["uncertainty"]["sd"], rel=tol), mid


def _proj(g_spec, d_spec, center, ccov=None, alpha=0.0):
    gdet = np.asarray(g_spec[1], float) if g_spec[0] == "fixed" else np.full(2, 0.5)
    ddet = d_spec[1] if d_spec[0] == "fixed" else 1440.0
    return B.Projection(g_spec, gdet, "test", d_spec, ddet, "test", np.asarray(center, float),
                        np.zeros((2, 2)) if ccov is None else np.asarray(ccov, float), "test", alpha, "FH")


def _halves(mix, n=20000, seed=11, oms=None):
    rng = np.random.default_rng(seed)
    om = B.OmegaModel([(np.asarray(o, float), np.zeros((2, 2))) for o in (oms or [np.zeros(2)])]).sample(rng, n)
    return np.linalg.norm(next(iter(mix.displacements(rng, n, om).values())), axis=1)


def test_mixture_samples_every_source(typical):
    """g, D, c, h and the ω hypotheses are drawn from their distributions (Ж3) — checked against direct sampling."""
    found, c0 = np.array([60.0, -30.0]), np.array([0.0, 0.0])
    pt = lambda sd=0.0: {"X": {"found": found, "h": (33.5, sd), "asym_sd": None, "ar": None}}
    rng = np.random.default_rng(5)
    n = 20000
    # g uniform per axis
    got = _halves(B.Mixture(pt(), _proj(("uniform", 0.0, 1.0), ("fixed", 1440.0), c0), 1.0))
    ref = np.linalg.norm(33.5 * rng.uniform(0, 1, (n, 2)) * found / 1440.0, axis=1)
    assert got.mean() == pytest.approx(ref.mean(), rel=0.02) and got.std() == pytest.approx(ref.std(), rel=0.04)
    # D uniform
    got = _halves(B.Mixture(pt(), _proj(("fixed", [1.0, 1.0]), ("uniform", 1355.0, 1524.0), c0), 1.0))
    ref = 33.5 * np.linalg.norm(found) / rng.uniform(1355.0, 1524.0, n)
    assert got.std() == pytest.approx(ref.std(), rel=0.05)
    # central ray jitter
    cc = np.diag([2.3 ** 2, 2.8 ** 2])
    got = _halves(B.Mixture(pt(), _proj(("fixed", [1.0, 1.0]), ("fixed", 1440.0), c0, cc), 1.0))
    ref = np.linalg.norm(33.5 * (found - rng.multivariate_normal(c0, cc, n)) / 1440.0, axis=1)
    assert got.std() == pytest.approx(ref.std(), rel=0.05) and got.std() > 0.01
    # h with an SD
    got = _halves(B.Mixture(pt(3.5), _proj(("fixed", [1.0, 1.0]), ("fixed", 1440.0), c0), 1.0))
    assert got.std() / got.mean() == pytest.approx(3.5 / 33.5, rel=0.05)
    # two plausible solutions with g = 0: |shift| = h·|ω|, EQUAL weights (З2)
    oms = [np.array([math.sin(math.radians(2.0)), 0.0]), np.array([math.sin(math.radians(6.0)), 0.0])]
    got = _halves(B.Mixture(pt(), _proj(("fixed", [0.0, 0.0]), ("fixed", 1440.0), c0), 1.0), oms=oms)
    small = np.isclose(got, 33.5 * math.sin(math.radians(2.0)))
    assert small.mean() == pytest.approx(0.5, abs=0.02) and np.all(small | np.isclose(got, 33.5 * math.sin(math.radians(6.0))))


def test_mixture_ar_shift_is_t_times_v():
    """З4 in the Monte-Carlo: shift = t·v, t = (w × u) / (v × u); with u vertical it is |w_x| / cos β."""
    om = [np.array([math.sin(math.radians(5.0)), 0.0])]
    t45 = np.array([1.0, -1.0]) / math.sqrt(2.0)
    up = np.array([0.0, 1.0])
    spec = lambda v: {"Ar": {"found": np.array([-5.0, -25.0]), "h": (52.9, 0.0), "asym_sd": None,
                             "ar": {"u": up, "v": v}}}
    proj = _proj(("fixed", [0.0, 0.0]), ("fixed", 1440.0), [0.0, 0.0])
    flat = _halves(B.Mixture(spec(np.array([1.0, 0.0])), proj, 1.0), oms=om)
    slope = _halves(B.Mixture(spec(t45), proj, 1.0), oms=om)
    assert np.allclose(flat, 52.9 * math.sin(math.radians(5.0))) and np.allclose(slope, flat * math.sqrt(2.0))


def test_central_ray_sigma_is_in_the_fh_frame(cfg, typical):
    rot, pts = _tilted(typical, 15.0)
    proj = B.projection(cfg, tracing_to_input(pts), pts, set(), None, 1.0)
    want = P.rotate(np.asarray(cfg.geometry["central_ray"]["offset_mm"], float), 15.0)
    assert np.allclose(proj.center, pts["Po"] + want)
    r = np.array([[math.cos(math.radians(15)), -math.sin(math.radians(15))],
                  [math.sin(math.radians(15)), math.cos(math.radians(15))]])
    assert np.allclose(proj.center_cov, r @ np.diag(np.asarray(cfg.geometry["central_ray"]["sigma_mm"]) ** 2) @ r.T)


def test_fit_sigma_has_contour_asymmetry_and_geometric_terms(cfg, typical):
    """σ² of a pair in the fit = 2σ_contour² + asymmetry² + Var(geometric part) from D and c only (З3: g and h are
    fitted; for a fitted g the D and c terms use its prior RMS √⅓)."""
    out = measure_case(tracing_to_input(typical, pairs=bilateral_pairs(typical, cfg.geometry, 0.0)), cfg, sigma_mm=0.3)
    g = cfg.geometry
    h = g["half_width_prior_mm"]["Go"]["any"][0]
    c = typical["Po"] + np.asarray(g["central_ray"]["offset_mm"], float)            # FH horizontal here
    r = np.abs(typical["Go"] - c)
    lo, hi = g["projection"]["source_to_midsagittal_mm"]["unknown_range"]
    e1, e2 = math.log(hi / lo) / (hi - lo), (1 / lo - 1 / hi) / (hi - lo)
    gr = math.sqrt(1.0 / 3.0)
    sc = np.asarray(g["central_ray"]["sigma_mm"], float)
    var_geo = (2 * h * gr * r) ** 2 * (e2 - e1 ** 2) + (2 * h * gr * e1 * sc) ** 2
    asym = np.array([g["asymmetry_sd_mm"]["horizontal"]["Go"], g["asymmetry_sd_mm"]["vertical"]["Go"]])
    want = np.sqrt(2 * 0.3 ** 2 + asym ** 2 + var_geo)
    assert np.allclose(out["doubling"]["Go"]["fit_sigma_mm"], want, rtol=1e-9)


def test_premolar_sd_is_interpolated_too(cfg, typical):
    out = measure_case(tracing_to_input(typical, fop_variant="PM2"), cfg)["doubling"]["UPM"]
    pri, pos = cfg.geometry["half_width_prior_mm"], cfg.geometry["premolar_interpolation"]["position"]["PM2"]
    sd_c, sd_u6 = pri["canine"]["any"][1], pri["U6"]["any"][1]
    assert out["h_sd_mm"] == pytest.approx(sd_c + pos * (sd_u6 - sd_c))


def test_swapping_contours_changes_nothing_in_a_joint_fit(cfg, typical):
    """Orthogonal projection: ±ω fit equally well — the output must still not depend on the contour order."""
    pairs = bilateral_pairs(typical, cfg.geometry, 4.0, 1.5, g=(0.0, 0.0))
    swapped = {k: ((b, a) if k in ("Go", "Or") else (a, b)) for k, (a, b) in pairs.items()}
    outs = []
    for pr in (pairs, swapped):
        doc = tracing_to_input(typical, pairs=pr)
        doc["image"]["acquisition"] = "cbct_synthetic"
        outs.append(measure_case(doc, cfg))
    assert outs[0]["rotation"] == outs[1]["rotation"]
    for c in ("Ar", "Po", "U6", "UPM"):
        for key in ("predicted_mm", "half_shift_mm", "rotation_deg", "residual_mm"):
            assert outs[0]["doubling"][c].get(key) == outs[1]["doubling"][c].get(key), (c, key)


def test_cbct_synthetic_scale_is_physical(cfg, typical):
    doc = tracing_to_input(typical)
    doc["image"]["acquisition"] = "cbct_synthetic"
    del doc["landmarks"]["S"]
    out = measure_case(doc, cfg)
    assert out["scale"]["source_class"] == "A" and out["scale"]["status"] == "absolute"
    # И5: «клас A з позначкою — так» — a flag, no longer a reading to confirm
    assert "scale_class_a:cbct_synthetic" in out["flags"] and out["scale"]["class_rule"] == "cbct_synthetic"
    assert "scale_class" not in {a["parameter"] for a in out["assumptions"]}


def test_ambiguous_rotation_is_an_explicit_reading(cfg, typical):
    a, b = bilateral_pairs(typical, cfg.geometry, 2.0, codes=["Or"], g=(1.0, 0.0))["Or"]
    out = measure_case(_doc(typical, {"Or": (a, b)}, g=(1.0, 0.0)), cfg)
    assert "rotation_ambiguous_level" in {x["parameter"] for x in out["assumptions"]}
