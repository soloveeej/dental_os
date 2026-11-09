"""Decisions Н2–Н6 (0.9.0): with the prior of Ar from data — the base direction combined with the prior's (Н3 в), the
side by the model with the prior and the other side's values when it is ≥ 2.5 % probable (Н4, Н5), the safeguard
lifted by the prior once confirmed (Н2); the calibration and sensitivity statistics of the coverage run.  The 2-D
prior itself (Н6) — in test_decisions_m.py.  All on the synthetic prior: the mechanics only."""

import math

import numpy as np
import pytest

from dentalceph import bilateral as B
from dentalceph.geometry import primitives as P
from dentalceph.measure import measure_case
from dentalceph.phantoms import bilateral_pairs, tracing_to_input
from test_decisions_l import AR_MEASURES, _near, _s1_case, _single_ar_doc
from test_decisions_m import _cfg_prior


@pytest.fixture(scope="module")
def cfg_prior(tmp_path_factory):
    return _cfg_prior(tmp_path_factory)


@pytest.fixture(scope="module")
def cfg_prior_chord(tmp_path_factory):
    return _cfg_prior(tmp_path_factory, base_direction_with_prior="chord")


@pytest.fixture(scope="module")
def cfg_prior_lift(tmp_path_factory):
    return _cfg_prior(tmp_path_factory, safeguard_with_prior="lift")


# ---------------------------------------------------------------------------- Н3 (в): the base direction
def test_combination_weighs_the_two_directions_by_precision():
    """The chord's angular SD is √(σ⊥² of both points) / L; the weight of the prior s_c² / (s_c² + s_p²): a long chord
    keeps its own direction, a short one takes the prior's, equal SDs meet halfway; no threshold anywhere; the angles
    are combined across ±180° correctly; vectorised."""
    u_p = P.unit(np.array([1.0, 1.0]))                    # the prior: 45°
    s_p = math.radians(5.0)
    sig = 0.5
    for L, want_w in ((40.0, None), (2.0, None)):
        chord = np.array([L, 0.0])                       # the chord: 0°
        var = 2.0 * sig * sig
        v, w, s_c = B.combine_base_direction(chord, var, u_p, s_p)
        assert float(s_c) == pytest.approx(math.sqrt(var) / L)
        assert float(w) == pytest.approx(float(s_c) ** 2 / (float(s_c) ** 2 + s_p ** 2))
        assert math.degrees(math.atan2(v[1], v[0])) == pytest.approx(45.0 * float(w))
    v_long, w_long, _ = B.combine_base_direction(np.array([40.0, 0.0]), 0.5, u_p, s_p)
    v_short, w_short, _ = B.combine_base_direction(np.array([2.0, 0.0]), 0.5, u_p, s_p)
    assert w_long < 0.05 and w_short > 0.9
    # equal SDs — halfway
    L = 10.0
    s_c = math.sqrt(0.5) / L
    v, w, _ = B.combine_base_direction(np.array([L, 0.0]), 0.5, u_p, s_c)
    assert float(w) == pytest.approx(0.5) and math.degrees(math.atan2(v[1], v[0])) == pytest.approx(22.5)
    # across ±180°: chord at 179°, prior at −179° — the combination stays near 180°, not near 0°
    ch = np.array([math.cos(math.radians(179.0)), math.sin(math.radians(179.0))]) * L
    up = np.array([math.cos(math.radians(-179.0)), math.sin(math.radians(-179.0))])
    v, w, _ = B.combine_base_direction(ch, 0.5, up, s_c)
    assert abs(abs(math.degrees(math.atan2(v[1], v[0]))) - 180.0) < 1.0
    # vectorised over draws
    vv, ww, _ = B.combine_base_direction(np.array([[40.0, 0.0], [2.0, 0.0]]), np.array([0.5, 0.5]),
                                         np.stack([u_p, u_p]), np.array([s_p, s_p]))
    assert vv.shape == (2, 2) and ww[0] == pytest.approx(float(w_long)) and ww[1] == pytest.approx(float(w_short))


def test_base_direction_in_the_module(cfg_prior, cfg_prior_chord, cfg, typical):
    """With the prior and the σ of the points the shift of Ar runs along the combined direction (``Ar_Ba_prior``) and
    the report says how it was combined; without σ — the chord, and why; with the uniform prior or ``chord`` — as
    before (Н3 а)."""
    doc, _ = _s1_case(cfg, typical)
    out = measure_case(doc, cfg_prior, sigma_mm=0.5)
    ar = out["doubling"]["Ar"]
    assert ar["shift_direction"] == "Ar_Ba_prior"
    bd = ar["base_direction"]
    assert bd["combined_with_prior"] and 0.0 < bd["prior_weight"] < 1.0
    # the combined direction lies between the chord and the prior's, at the weight of the prior
    assert bd["combined_minus_chord_deg"] == pytest.approx(bd["prior_weight"] * bd["prior_minus_chord_deg"], abs=1e-6)
    assert bd["chord_sd_deg"] > 0.0 and bd["prior_sd_deg"] > 0.0
    got = {a["parameter"] for a in out["assumptions"]}
    assert "ar_shift.midpoint_prior" in got
    no_sigma = measure_case(doc, cfg_prior)
    nb = no_sigma["doubling"]["Ar"]
    assert nb["shift_direction"] == "Ar_Ba" and nb["base_direction"] == {"combined_with_prior": False,
                                                                         "reason": "sigma_not_set"}
    for c_ in (cfg, cfg_prior_chord):
        o_ = measure_case(doc, c_, sigma_mm=0.5)
        assert o_["doubling"]["Ar"]["shift_direction"] == "Ar_Ba" and "base_direction" not in o_["doubling"]["Ar"]


def test_short_chord_takes_the_prior_direction_in_the_draws(cfg_prior, cfg_prior_chord, typical):
    """Ar ≈ 1.5 mm from Ba: the chord from two noisy points is uncertain by tens of degrees, so in many draws it comes
    almost parallel to the ramus and the 20° rule rejects the draw (review of К); with the prior the direction is the
    prior's there — far fewer draws rejected (Н3: «правило 20° там рідше відкидатиме вибірки»)."""
    pts = _near(typical, 0.14)
    doc = _single_ar_doc(cfg_prior, pts, 3.5)
    share = {}
    for name, c_ in (("combined", cfg_prior), ("chord", cfg_prior_chord)):
        out = measure_case(doc, c_, sigma_mm=0.5)
        wd = (out["uncertainty"].get("weighted_draws") or {}).get("Ar") or {}
        share[name] = wd.get("ill_conditioned_share")
        if name == "combined":
            assert out["doubling"]["Ar"]["base_direction"]["prior_weight"] > 0.8
    # chord only: 5.0–6.1 % of the draws rejected over 10 Monte-Carlo seeds (other case ids; the seed also follows the
    # config hash, and with geometry.yaml 1.12 this case gives exactly 5.0 %), so the bound sits below that range —
    # the comparison with the combined direction (0–0.05 % on the same seeds) does the work
    assert share["chord"] is not None and share["chord"] >= 0.03
    assert (share["combined"] or 0.0) < 0.5 * share["chord"]


# ---------------------------------------------------------------------------- Н2: the safeguard and the prior
def test_safeguard_lifted_by_the_prior_only_when_asked_and_where_it_applies(cfg_prior, cfg_prior_lift, typical):
    """ψ 6°, one contour of Ar: the safeguard hides Ar (as before) unless ``safeguard_with_prior: lift`` — then Ar is
    shown, the side chosen with the prior, a flag, a message and the assumption; without N (the prior cannot be
    placed) the safeguard acts as before, lift or not."""
    doc = _single_ar_doc(cfg_prior, typical, 6.0)
    kept = measure_case(doc, cfg_prior, sigma_mm=0.5)
    assert kept["measurements"]["S_Ar_Go"]["status"] == "hidden_not_determined"
    assert "ar_safeguard_lifted_by_prior" not in kept["flags"]
    lifted = measure_case(doc, cfg_prior_lift, sigma_mm=0.5)
    assert lifted["measurements"]["S_Ar_Go"]["value"] is not None
    assert {"ar_safeguard_lifted_by_prior", "ar_prior_from_data"} <= set(lifted["flags"])
    assert any("Н2" in m for m in lifted["messages_uk"])
    got = {a["parameter"]: a["status"] for a in lifted["assumptions"]}
    assert got["ar_shift.safeguard_with_prior"] == "verify"
    assert "ar_shift.safeguard_with_prior" not in {a["parameter"] for a in kept["assumptions"]}
    no_n = dict(doc)
    no_n["landmarks"] = {k_: v_ for k_, v_ in doc["landmarks"].items() if k_ != "N"}
    o_ = measure_case(no_n, cfg_prior_lift, sigma_mm=0.5)
    assert o_["measurements"]["S_Ar_Go"]["status"] in ("hidden_not_determined", "missing")
    assert "ar_safeguard_lifted_by_prior" not in o_["flags"]


# ---------------------------------------------------------------------------- Н4, Н5 with the uniform prior: unchanged
def test_uniform_prior_keeps_the_rule_of_k1(cfg, typical):
    """With the uniform prior nothing of Н applies: К1 for the deterministic side, the flag of М1 in the band, no
    probability rule, no flag «бік вибрало апріорне», the chord for the base."""
    doc, truth = _s1_case(cfg, typical)
    out = measure_case(doc, cfg, sigma_mm=0.5)
    ar = out["doubling"]["Ar"]
    assert ar["side_source"] == "limit" and ar["visible_contour"] == "posterior"
    assert "ar_side_ambiguous" in out["flags"] and ar["side_ambiguous"]["model_prior"] == "uniform"
    assert "side_probability" not in ar and "ar_side_from_prior" not in out["flags"]
    assert ar["shift_direction"] == "Ar_Ba"
    names = {a["parameter"] for a in out["assumptions"]}
    assert not {"ar_shift.side_rule_with_prior", "ar_shift.safeguard_with_prior"} & names


# ---------------------------------------------------------------------------- the statistics of the coverage run
def test_coverage_reports_calibration_and_sensitivity(cfg_prior):
    """Н5: the phantoms with the side chosen with the prior binned by its probability (the share of the true side per
    bin); Н4: with Ar at ±2 SD the sensitivity of |z| > 2 against the truth's."""
    from dentalceph.validation import CALIB_BINS, coverage

    r = coverage(cfg_prior, n=8, seed=3, samples=600, ar_single=True, ar_prior_gen={"at_sd": 2.0})
    cal = r["side_calibration"]
    assert cal is not None and cal["n"] >= 1 and len(cal["rule"]) == len(CALIB_BINS)
    assert sum(b["n"] for b in cal["rule"]) == cal["n"]
    for b in cal["rule"]:
        if b["n"]:
            assert b["lo"] <= b["mean_p"] <= b["hi"] and 0.0 <= b["share_true"] <= 1.0 and b["se"] > 0.0
    zs = r["z_sensitivity"]
    assert zs is not None and set(zs) <= set(AR_MEASURES)
    for mid, d in zs.items():
        assert d["all"]["n"] >= d["single"]["n"] >= 0


# ---------------------------------------------------------------------------- огляд Н (independent review of 0.9.0)
def _ph_out(cfg, seed, **kw):
    from dentalceph.validation import phantom

    ph = phantom(cfg, np.random.default_rng(seed), sigma_mm=0.5, case_id=f"COV{seed:08d}", **kw)
    return ph, measure_case(ph.doc, cfg, sigma_mm=0.5, samples=600)


def test_review_s1_limit_is_judged_along_the_direction_of_the_shift(cfg_prior_lift):
    """огляд Н (S1): found Ar ≈ 1.2 mm from Ba, the combined direction > 90° off the chord — the limit «midpoint beyond
    Ba» and the side names were judged along the chord while the shift ran along the combined direction: the candidate
    1 mm from the true shift got weight 0 and the one 16 mm off was shown (S–Ar–Go −30.6°). Judged along the direction
    of the shift the right one stays."""
    ph, out = _ph_out(cfg_prior_lift, 30037, psi_min_deg=5.0, ar_single=True, ar_prior_gen={})
    ar = out["doubling"]["Ar"]
    assert abs(ar["base_direction"]["combined_minus_chord_deg"]) > 90.0 and ar["limit_along"] == "shift_direction"
    cr = ph.ar_image["crossings"]
    true_shift = (np.asarray(cr[0]) + np.asarray(cr[1])) / 2.0 - ph.points_mm["Ar"]
    assert np.linalg.norm(np.asarray(ar["midpoint_shift_mm"]) - true_shift) < 5.0
    assert abs(out["measurements"]["S_Ar_Go"]["value"] - ph.truth["S_Ar_Go"]) < 10.0


def _wide_prior_cfg(tmp_path_factory, **kw):
    """The synthetic prior 3× wider (its covariances × 9) — a prior that leaves the side less sure."""
    import shutil

    import yaml

    from conftest import CONFIGS
    from dentalceph.config import load_config
    from test_decisions_m import SYNTH

    spec = yaml.safe_load(SYNTH.read_text(encoding="utf-8"))
    for key in ("ar", "co_model"):
        spec[key]["residual_cov"] = [[v * 9.0 for v in row] for row in spec[key]["residual_cov"]]
    dst = tmp_path_factory.mktemp("wide") / "configs"
    shutil.copytree(CONFIGS, dst)
    (dst / "priors" / "ar_wide.yaml").write_text(yaml.safe_dump(spec, allow_unicode=True), encoding="utf-8")
    g = yaml.safe_load((dst / "geometry.yaml").read_text(encoding="utf-8"))
    g["ar_shift"].update(midpoint_prior="data", midpoint_prior_file="priors/ar_wide.yaml", **kw)
    (dst / "geometry.yaml").write_text(yaml.safe_dump(g, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return load_config(dst)


def _posterior_shown(cfg, pts, psi=4.5):
    allp = bilateral_pairs(pts, cfg.geometry, psi, 1.0, codes=["Po", "Or", "Co", "RP", "Ar"])
    a0, a1 = (np.asarray(x, float) for x in allp["Ar"])
    ip = 0 if float((a0 - a1) @ P.unit(pts["Ba"] - pts["Ar"])) > 0.0 else 1          # the posterior: nearer Ba
    shown = dict(pts)
    shown["Ar"], shown["RP"] = np.asarray(allp["Ar"][ip], float), np.asarray(allp["RP"][ip], float)
    pairs = {c: allp[c] for c in ("Po", "Or", "Co")}
    single = {c: "single" for c, d in cfg.landmarks.items() if d.get("bilateral") and c in shown and c not in pairs}
    return tracing_to_input(shown, pairs=pairs, contours=single, projection_g=[1.0, 1.0], source_to_midsagittal_mm=1440.0)


def test_review_m2_flag_whenever_the_other_side_reaches_the_threshold(tmp_path_factory, typical):
    """огляд Н (M2): the posterior contour shown ≈ 0.9 mm in front of Ba (the midline Ar 3.9 mm from Ba, ψ 3°): the
    other side's midpoint lies beyond Ba at the point estimates (impossible there), yet with the noise of the points the
    Monte-Carlo gives it ≥ 2.5 % (a wider prior) — the flag and that side's values all the same (Н5 has no exception),
    with a note; the side shown holds the truth, the other is the wrong hypothesis (повторна перевірка огляду Н: a
    physical case, the values checked too)."""
    from conftest import values

    c_ = _wide_prior_cfg(tmp_path_factory)
    pts = _near(typical, 0.35)
    out = measure_case(_posterior_shown(c_, pts, psi=3.0), c_, sigma_mm=0.5)
    truth = values(c_, pts)
    ar = out["doubling"]["Ar"]
    sp = ar["side_probability"]
    assert ar["visible_contour"] == "posterior"
    assert not sp["other_possible_at_point_estimates"] and sp["other"] >= sp["threshold_other"]
    assert "ar_side_ambiguous" in out["flags"] and ar["side_ambiguous"]["p_other"] == pytest.approx(sp["other"])
    assert any("лягла б за Ba" in m for m in out["messages_uk"])
    for mid in AR_MEASURES:
        m = out["measurements"][mid]
        assert "value_if_other_side" in m
        assert abs(m["value"] - truth[mid]) < 1.0
    assert abs(out["measurements"]["S_Ar_Go"]["value_if_other_side"] - truth["S_Ar_Go"]) > 5.0


def test_review_m3_model_side_is_the_side_of_the_model(cfg_prior, typical):
    """огляд Н (M3): side_ambiguous.model_side — the side the model takes (the larger probability), other_side — the
    side not shown."""
    out = measure_case(_single_ar_doc(cfg_prior, typical, 2.0), cfg_prior, sigma_mm=0.5)
    ar = out["doubling"]["Ar"]
    amb, sp = ar["side_ambiguous"], ar["side_probability"]
    chosen_sign = next(e_["side"] for nm_, e_ in ar["sides"].items() if nm_ == f"visible_{ar['visible_contour']}")
    assert amb["other_side"] != chosen_sign
    assert amb["model_side"] == (amb["other_side"] if sp["other"] > 0.5 else chosen_sign)


def test_review_m3_k1_message_says_who_takes_which_side(tmp_path_factory, cfg, typical):
    """огляд Н (M3): К1 kept (side_rule_with_prior: k1), К1 chooses and the model agrees (a prior 3× wider, P(other)
    ≈ 0.16): the message must not say the other side is the model's."""
    c_ = _wide_prior_cfg(tmp_path_factory, side_rule_with_prior="k1")
    doc, _ = _s1_case(cfg, typical)
    out = measure_case(doc, c_, sigma_mm=0.5)
    ar = out["doubling"]["Ar"]
    assert ar["side_source"] == "limit" and ar["side_probability"]["other"] < 0.5
    msg = [m for m in out["messages_uk"] if "неоднозначний" in m]
    assert msg and "за правилом К1" in msg[0] and "цей бік бере модель" not in msg[0]
    assert ar["side_ambiguous"]["model_side"] != ar["side_ambiguous"]["other_side"]


def test_review_m4_the_side_shown_is_named_by_what_chose_it(cfg_prior, typical):
    """огляд Н (m4): the side is the most probable one AT THE POINT ESTIMATES; the probability reported is the
    Monte-Carlo's, which can fall below ½ — the message says so, and then both values are shown anyway (the other
    side ≥ 2.5 %).  Ar far from Ba (ψ 2°, ≈ ½ either way) is always flagged, so the wording is checked every time."""
    out = measure_case(_single_ar_doc(cfg_prior, typical, 2.0), cfg_prior, sigma_mm=0.5)
    ar = out["doubling"]["Ar"]
    assert ar["side_source"] == "likelihood_prior" and "ar_side_ambiguous" in out["flags"]
    msg = [m for m in out["messages_uk"] if "неоднозначний" in m]
    assert msg and "за точкових оцінок" in msg[0] and "за Монте-Карло" in msg[0]
    _, out = _ph_out(cfg_prior, 2069, ar_single=True, ar_prior_gen={})
    ar = out["doubling"]["Ar"]
    if ar.get("side_probability") and ar["side_probability"]["chosen"] < 0.5:      # the Monte-Carlo disagrees
        assert "ar_side_ambiguous" in out["flags"]
        assert ar["side_ambiguous"]["model_side"] == ar["side_ambiguous"]["other_side"]


def test_review_m5_prior_reported_where_its_direction_is_used(cfg_prior, typical):
    """огляд Н (m5): a marked Ar near Ba — the (synthetic) prior sets the base direction and moves the values: its flags
    and its warning are reported; Ar hidden by the safeguard — nothing of the prior, not even the assumption."""
    doc = _single_ar_doc(cfg_prior, _near(typical, 0.14), 4.0, extra=["RP"])
    doc["landmarks"]["Ar"]["contour_continues_into"] = {"point": "RP", "contour": "posterior"}
    out = measure_case(doc, cfg_prior, sigma_mm=0.5)
    ar = out["doubling"]["Ar"]
    assert ar["shift_direction"] == "Ar_Ba_prior" and ar["base_direction"]["prior_weight"] > 0.8
    assert {"ar_prior_from_data", "ar_prior_synthetic"} <= set(out["flags"])
    assert sum("СИНТЕТИЧНЕ" in m for m in out["messages_uk"]) == 1
    hidden = measure_case(_single_ar_doc(cfg_prior, typical, 6.0), cfg_prior, sigma_mm=0.5)
    assert hidden["measurements"]["S_Ar_Go"]["status"] == "hidden_not_determined"
    assert "ar_shift.midpoint_prior" not in {a["parameter"] for a in hidden["assumptions"]}
    assert "ar_prior_from_data" not in hidden["flags"]


def test_review_m6_lift_flags_go_when_ar_ends_up_hidden(cfg_prior_lift, typical, monkeypatch):
    """огляд Н (m6): lifted, then hidden by the Monte-Carlo (too few effective draws) — «показано», the lift and side
    flags and the side probability go away."""
    from dentalceph import uncertainty as U

    monkeypatch.setattr(U, "MAX_DRAW_ROUNDS", 1)
    out = measure_case(_single_ar_doc(cfg_prior_lift, typical, 6.0), cfg_prior_lift, sigma_mm=0.5, samples=500)
    ar = out["doubling"]["Ar"]
    assert ar["reason"] == "ar_too_few_possible_draws"
    assert not {"ar_safeguard_lifted_by_prior", "ar_side_from_prior", "ar_side_ambiguous"} & set(out["flags"])
    assert not any("показано" in m and "Н2" in m for m in out["messages_uk"])
    assert "side_probability" not in ar and "visible_contour" not in ar


def test_review_n1_true_side_is_named_from_the_noise_free_geometry(cfg_prior_lift):
    """повторна перевірка огляду Н (N1): the true side of the check is named along the projected base (noise-free),
    not along the chord from the noisy found point to the noisy Ba — near Ba (|v − e| > 90°) a right choice was scored
    as wrong; the side shown is right when its midpoint is the nearer of the two candidates to the true Ar."""
    from dentalceph.validation import run_one

    for seed in (30037, 17, 105):           # the chord > 90° off the direction used; the module's choice is right
        r = run_one((cfg_prior_lift, seed, 0.5, 600, {"psi_min_deg": 5.0, "ar_single": True, "ar_prior_gen": {}}))
        sd = r["ar_side"]
        assert sd["det"] == sd["true"] == "posterior" and sd["det_correct"] is True
        assert r["side_calib"][1] is True
