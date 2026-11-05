"""Decisions М1–М4 (0.8.0): the prior of the mid-sagittal Ar from data (М2) — its fit, frame, use for the side of a
single contour (applied to the side only), the phantoms that take Ar from the same distribution — and the group
«|ψ| 5–8°, side marked correctly» of М4.  М1 and the conflict of М4 are in test_decisions_l.py."""

import json
import math
import shutil

import numpy as np
import pytest
import yaml

from conftest import CONFIGS, values
from dentalceph import ar_prior as A
from dentalceph import uncertainty as U
from dentalceph.config import ConfigError, check_config, load_config
from dentalceph.geometry import primitives as P
from dentalceph.measure import measure_case
from dentalceph.phantoms import bilateral_pairs, tracing_to_input, typical_tracing
from test_decisions_l import AR_MEASURES, _near, _s1_case, _single_ar_doc

SYNTH = CONFIGS / "priors" / "ar_synthetic.yaml"


def _cfg_prior(tmp_path_factory, **kw):
    dst = tmp_path_factory.mktemp("prior") / "configs"
    shutil.copytree(CONFIGS, dst)
    p = dst / "geometry.yaml"
    d = yaml.safe_load(p.read_text(encoding="utf-8"))
    d["ar_shift"].update({"midpoint_prior": "data", "midpoint_prior_file": "priors/ar_synthetic.yaml", **kw})
    p.write_text(yaml.safe_dump(d, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return load_config(dst)


@pytest.fixture(scope="module")
def cfg_prior(tmp_path_factory):
    """The synthetic prior (the anatomy of the phantoms — only for the mechanics) with the rules as decided (Н4, Н5:
    the most probable side by the model with the prior; Н3 в: the base direction combined)."""
    return _cfg_prior(tmp_path_factory)


@pytest.fixture(scope="module")
def cfg_prior_k1(tmp_path_factory):
    """The synthetic prior with the rule of К1 kept for the deterministic side (side_rule_with_prior: k1; Н5 — the most
    probable side only where К1 does not choose)."""
    return _cfg_prior(tmp_path_factory, side_rule_with_prior="k1")


# ---------------------------------------------------------------------------- М2: the frame and the fit
def test_frame_ignores_mirroring_the_y_axis_and_similarity(typical):
    """The frame of the prior (origin Ba, x to S, y toward N, unit |S–Ba|) and the predictors are the same for the
    pixels of a dataset (y down, any facing) and the module's frame: mirroring, a flipped y, rotation and scale."""
    codes = ("S", "N", "Ba", "Ar", "Co")
    ref = {c: typical[c] for c in codes}
    fr = A.frame(ref["S"], ref["N"], ref["Ba"])
    xy = {c: A.to_frame(ref[c], fr) for c in ("Ar", "Co")}
    for tf in (lambda p: np.array([-p[0], p[1]]), lambda p: np.array([p[0], -p[1]]),
               lambda p: 3.7 * P.rotate(p, 33.0) + np.array([500.0, -20.0])):
        t = {c: tf(ref[c]) for c in codes}
        fr2 = A.frame(t["S"], t["N"], t["Ba"])
        for c in ("Ar", "Co"):
            assert A.to_frame(t[c], fr2) == pytest.approx(xy[c], abs=1e-12)
        assert A.predictors(t["S"], t["N"], t["Ba"]) == pytest.approx(A.predictors(ref["S"], ref["N"], ref["Ba"]))
        assert float(A.r_of(t["Ar"], t["Ba"], t["S"])) == pytest.approx(float(A.r_of(ref["Ar"], ref["Ba"], ref["S"])))
    # back and forth
    assert A.from_frame(xy["Ar"], fr) == pytest.approx(ref["Ar"], abs=1e-9)
    # typical tracing: |Ar−Ba| ≈ 11 mm of |S−Ba| = 45 mm; Ar between Ba and S, on the side of N
    assert float(A.r_of(ref["Ar"], ref["Ba"], ref["S"])) == pytest.approx(11.11 / 45.0, abs=0.005)
    assert 0.0 < xy["Ar"][0] < 1.0 and xy["Ar"][1] > 0.0


def _known_records(rng, n, B, cov, co_shift=(0.22, -0.04), co_noise=0.0005):
    """Records from a known 2-D model (Н6): Ar in the frame of S–Ba = B · [1, angle − 130, ratio − 1.55] + ε,
    ε ~ N(0, cov); Co = Ar + a constant shift (above and a little in front of Ar, as in the anatomy) + a little noise
    (in units of |S–Ba|: 0.0005 ≈ 0.02 mm)."""
    recs = []
    for i in range(n):
        S = np.zeros(2)
        ang = rng.normal(130.0, 4.0)
        sba = rng.uniform(40.0, 50.0)
        Ba = sba * np.array([math.cos(math.radians(-123.0)), math.sin(math.radians(-123.0))])
        sn = sba * rng.normal(1.55, 0.08)
        N = S + sn * P.unit(P.rotate(Ba - S, -ang))           # the angle N–S–Ba = ang, N on the anterior side
        x = A.predictors(S, N, Ba)
        mu = np.asarray(B, float) @ np.array([1.0, x[0] - 130.0, x[1] - 1.55])
        xy = mu + np.linalg.cholesky(np.asarray(cov, float)) @ rng.standard_normal(2)
        fr = A.frame(S, N, Ba)
        Ar = A.from_frame(xy, fr)
        # Co nearly without noise: with noise the coefficient on it is attenuated (regression of Ar on a noisy Co —
        # the right predictor for a noisy Co), which is not what this test is about
        Co = A.from_frame(xy + np.asarray(co_shift, float) + rng.normal(0.0, co_noise, 2), fr)
        recs.append({"S": S, "N": N, "Ba": Ba, "Ar": Ar, "Co": Co, "_image": i})
    return recs


def test_fit_recovers_a_known_conditional_prior(typical):
    """Н6: records drawn from a known 2-D model give back its coefficients and residual covariance; with both
    predictors acting, the cross-validation keeps both; Co ≈ Ar + a constant shift gives coefficients on Co ≈ 1."""
    rng = np.random.default_rng(5)
    B = [[0.21, 0.004, -0.10], [0.11, -0.002, 0.08]]
    cov = [[0.03 ** 2, 0.3 * 0.03 * 0.025], [0.3 * 0.03 * 0.025, 0.025 ** 2]]
    sp = A.fit(_known_records(rng, 1500, B, cov), {"dataset": "test"})
    assert sp["predictors"]["names"] == ["N_S_Ba_deg", "SN_over_SBa"]
    assert sp["selection"]["chosen"] == ["N_S_Ba_deg", "SN_over_SBa"] and len(sp["selection"]["candidates"]) == 3
    m = sp["predictors"]["mean"]
    c = np.asarray(sp["ar"]["coef"])
    for j in (0, 1):            # the intercept is the mean at the predictors' mean
        assert c[j, 0] == pytest.approx(B[j][0] + B[j][1] * (m[0] - 130.0) + B[j][2] * (m[1] - 1.55), abs=0.003)
        assert c[j, 1] == pytest.approx(B[j][1], abs=0.0015) and c[j, 2] == pytest.approx(B[j][2], abs=0.03)
    rc = np.asarray(sp["ar"]["residual_cov"])
    assert np.diag(rc) == pytest.approx(np.diag(np.asarray(cov)), rel=0.12)
    assert rc[0, 1] == pytest.approx(cov[0][1], abs=7e-5)          # SE of the covariance ≈ 2·10⁻⁵ at n = 1500
    cc = np.asarray(sp["co_model"]["coef"])                         # [1, angle, ratio, Co_x, Co_y]
    assert cc[0, 3] == pytest.approx(1.0, abs=0.05) and cc[1, 4] == pytest.approx(1.0, abs=0.05)
    assert abs(cc[0, 4]) < 0.05 and abs(cc[1, 3]) < 0.05
    pr = A.ArPrior(sp)
    assert pr.has_co and not pr.synthetic and A.check_spec(sp) == []
    assert sp["checks"]["co_direction"]["share_co_in_front_of_ar"] > 0.9


def test_predictors_are_chosen_on_the_data():
    """Н6: no predictor acting — the simplest set (none) is within 1 SE of the best; the records of three devices
    (pixel spacings) are also left out one device at a time, and the choice holds under both."""
    rng = np.random.default_rng(8)
    recs = _known_records(rng, 600, [[0.21, 0.0, 0.0], [0.11, 0.0, 0.0]], [[0.03 ** 2, 0.0], [0.0, 0.025 ** 2]])
    for i, r_ in enumerate(recs):
        r_["_scale_mm_per_px"] = (0.1, 0.125, 0.15)[i % 3]
    sp = A.fit(recs, {"dataset": "test"})
    sel = sp["selection"]
    assert sel["chosen"] == [] and sp["predictors"]["names"] == [] and np.asarray(sp["ar"]["coef"]).shape == (2, 1)
    assert sel["devices"] == ["0.1", "0.125", "0.15"]
    for c_ in sel["candidates"]:
        assert set(c_["lodo_per_device"]) == {"0.1", "0.125", "0.15"} and c_["lodo_se"] > 0
    pr = A.ArPrior(sp)
    t = typical_tracing()
    assert A.check_spec(sp) == [] and pr.radial(t["S"], t["N"], t["Ba"])[0] == pytest.approx(
        math.hypot(*sp["ar"]["coef"][0][:1], *sp["ar"]["coef"][1][:1]))
    # a fixed set instead of the choice
    sp2 = A.fit(recs, {"dataset": "test"}, predictor_names=["N_S_Ba_deg"])
    assert sp2["predictors"]["names"] == ["N_S_Ba_deg"] and np.asarray(sp2["ar"]["coef"]).shape == (2, 2)
    with pytest.raises(ValueError, match="предиктори"):
        A.fit(recs, {"dataset": "test"}, predictor_names=["SN_over_SBa"])


def test_po_in_place_of_co_is_caught_by_its_direction():
    """Н6: Co lies above and a little in front of Ar, Po above and behind it — the horizontal sign tells them apart,
    so Po under the number of Co stops the fit (the distance check alone let it pass)."""
    rng = np.random.default_rng(9)
    B, cov = [[0.21, 0.0, 0.0], [0.11, 0.0, 0.0]], [[0.03 ** 2, 0.0], [0.0, 0.025 ** 2]]
    recs = _known_records(rng, 300, B, cov)
    po_like = []
    for r_ in recs:
        a = P.unit(r_["N"] - r_["S"])
        up = P.normal(a)
        if float((r_["Ba"] - r_["S"]) @ up) > 0.0:
            up = -up
        L = float(P.dist(r_["S"], r_["Ba"]))
        po_like.append({**r_, "Co": r_["Ar"] + L * (0.22 * up - 0.08 * a)})      # above and behind Ar
    with pytest.raises(ValueError, match="Po"):
        A.fit(po_like, {"dataset": "test"})
    assert A.fit(recs, {"dataset": "test"})["checks"]["co_direction"]["co_minus_ar_forward_median"] > 0


def test_fit_spots_a_wrong_numbering(typical):
    """Ar and Ba swapped (a numbering of the points other than the one assumed): Ar no longer lies between Ba and S —
    the fit stops and names the numbers; a slipped record is excluded and listed."""
    recs = A.synthetic_records(200, 3)
    swapped = [{**r_, "Ar": r_["Ba"], "Ba": r_["Ar"]} for r_ in recs]
    with pytest.raises(ValueError, match="номери точок"):
        A.fit(swapped, {"dataset": "test"})
    bad = [dict(r_) for r_ in recs]
    bad[7]["Ar"] = bad[7]["N"]
    sp = A.fit(bad, {"dataset": "test"})
    assert sp["source"]["n_excluded"] == 1 and sp["checks"]["excluded"][0]["image"] == 7


def test_cl_detection_format_is_read(tmp_path):
    """train-gt.json of CL-Detection 2023 as the challenge reads it: {"points": [{"name", "point": [x, y, image_id],
    "scale"}]} — 38 points per image; the numbers S 1, N 2, Ar 19, Co 25, Ba 27 (М2), others by --numbers."""
    t = typical_tracing()
    num = A.CL_DETECTION_NUMBERS
    pts = []
    for img in (1, 2):
        for code, k in num.items():
            x, y = t[code] * 10.0 + np.array([1000.0, -2000.0])
            pts.append({"name": str(k), "point": [float(x), float(-y), img], "scale": 0.1})   # pixels, y down
        pts.append({"name": "3", "point": [1.0, 2.0, img], "scale": 0.1})
    f = tmp_path / "train-gt.json"
    f.write_text(json.dumps({"points": pts}), encoding="utf-8")
    recs, meta = A.read_cl_detection(f)
    assert len(recs) == 2 and set(recs[0]) >= {"S", "N", "Ar", "Co", "Ba"} and recs[0]["_scale_mm_per_px"] == 0.1
    assert meta["licence"] == "CC BY-NC-ND 4.0" and len(meta["sha256"]) == 64
    assert float(A.r_of(recs[0]["Ar"], recs[0]["Ba"], recs[0]["S"])) == pytest.approx(
        float(A.r_of(t["Ar"], t["Ba"], t["S"])))
    recs2, _ = A.read_cl_detection(f, {**num, "Co": 3})
    assert recs2[0]["Co"] == pytest.approx([1.0, 2.0])


def test_prior_file_is_checked_and_must_live_in_configs(config_copy, tmp_path):
    config_copy.edit("geometry.yaml", lambda d: d["ar_shift"].update(midpoint_prior="data",
                                                                     midpoint_prior_file="priors/none.yaml"))
    with pytest.raises(ConfigError, match="midpoint_prior_file"):
        load_config(config_copy.root)
    outside = tmp_path / "p.yaml"
    shutil.copyfile(SYNTH, outside)
    config_copy.edit("geometry.yaml", lambda d: d["ar_shift"].update(midpoint_prior_file=str(outside)))
    with pytest.raises(ConfigError, match="всередині"):
        load_config(config_copy.root)
    (config_copy.root / "priors" / "broken.yaml").write_text("kind: ar_midpoint_prior\nversion: 1\n", encoding="utf-8")
    config_copy.edit("geometry.yaml", lambda d: d["ar_shift"].update(midpoint_prior_file="priors/broken.yaml"))
    with pytest.raises(ConfigError, match="апріорне положення Ar"):
        load_config(config_copy.root)
    config_copy.edit("geometry.yaml", lambda d: d["ar_shift"].update(midpoint_prior_file="priors/ar_synthetic.yaml",
                                                                     midpoint_prior_applies_to="all"))
    assert any("midpoint_prior_applies_to" in p for p in check_config(load_config(config_copy.root, check=False)))


def test_synthetic_prior_file_is_the_phantom_anatomy():
    """configs/priors/ar_synthetic.yaml — fitted on the module's own tracings (`ar-prior-fit --synthetic 600`), so it
    says so and is only for the mechanics; it is not used unless the configs say «data» with that file."""
    pr = A.load_prior(SYNTH)
    assert pr.synthetic and pr.spec["source"]["licence"] is None
    assert SYNTH.read_text(encoding="utf-8").startswith("# СИНТЕТИЧНЕ")
    t = typical_tracing()
    assert float(pr.radial(t["S"], t["N"], t["Ba"])[0]) == pytest.approx(0.247, abs=0.01)
    assert pr.spec["version"] == A.PRIOR_VERSION == 2 and pr.summary()["density"] == "normal_2d"
    assert load_config(CONFIGS).ar_prior is None


# ---------------------------------------------------------------------------- М2: the prior in the module
def test_prior_settles_the_side_near_ba(cfg_prior, cfg_prior_k1, cfg, typical):
    """S1 with the prior: the posterior contour is seen and the found Ar lies between |t|/2 and |t| from Ba. With the
    uniform prior the model takes the anterior (М1 — hence К1); with the prior the anterior's midpoint would be ≈ on
    Ba (r ≈ 0, the prior: ≈ 0.24 ± 0.03), so the model takes the posterior — the rule and the model agree, no
    ambiguity; the Monte-Carlo moves its side shares the same way and its interval narrows, still holding the truth."""
    doc, truth = _s1_case(cfg, typical)
    base = measure_case(doc, cfg, sigma_mm=0.5)
    for c_ in (cfg_prior, cfg_prior_k1):
        out = measure_case(doc, c_, sigma_mm=0.5)
        ar = out["doubling"]["Ar"]
        assert ar["visible_contour"] == "posterior"
        # Н4: as decided the side is the most probable one («бік вибрало апріорне»); with К1 kept — К1 chooses here
        assert ar["side_source"] == ("limit" if c_ is cfg_prior_k1 else "likelihood_prior")
        assert ("ar_side_from_prior" in out["flags"]) == (c_ is cfg_prior)
        post, ant = ar["sides"]["visible_posterior"], ar["sides"]["visible_anterior"]
        assert post["probability"] > 0.99 and post["probability_without_prior"] == pytest.approx(0.2)
        assert ant["probability_without_prior"] == pytest.approx(0.8) and ant["prior_weight"] < 1e-6
        pri = ar["prior"]
        assert pri["synthetic"] and pri["applies_to"] == "side" and pri["co_used"]
        assert pri["r_of_sides"][int(post["side"] == "-")] == pytest.approx(pri["r_mean"], abs=2.5 * pri["r_sd"])
        mc = pri["monte_carlo"]
        assert mc["p_visible_posterior"] > 0.95 and mc["p_visible_posterior_without_prior"] < 0.5
        assert ar["p_visible_posterior"] == pytest.approx(mc["p_visible_posterior"], abs=0.02)
        assert mc["ess_with_prior"] > 0 and mc["se_p_visible_posterior"] is not None
        assert "ar_side_ambiguous" not in out["flags"] and {"ar_prior_from_data", "ar_prior_synthetic"} <= set(out["flags"])
        assert any("СИНТЕТИЧНЕ" in m for m in out["messages_uk"])
        for mid in AR_MEASURES:
            lo, hi = out["measurements"][mid]["uncertainty"]["ci95"]
            lo0, hi0 = base["measurements"][mid]["uncertainty"]["ci95"]
            assert lo < truth[mid] < hi and hi - lo < hi0 - lo0
            assert abs(out["measurements"][mid]["value"] - truth[mid]) < 1.0
        got = {a["parameter"]: a["status"] for a in out["assumptions"]}
        assert got["ar_shift.midpoint_prior"] == "verify"
        assert got["ar_shift.midpoint_prior_applies_to"] == "confirm_by_clinician"
        assert got["ar_shift.side_rule_with_prior"] == "verify"            # Н4, Н5: checked on data
        # Н5: the other side is below 2.5 % — no flag, no values of it, the probability reported
        sp_ = ar["side_probability"]
        assert sp_["other"] < 0.025 and sp_["source"] == "monte_carlo" and sp_["threshold_other"] == 0.025
    assert "ar_shift.midpoint_prior_applies_to" not in {a["parameter"] for a in base["assumptions"]}


def test_prior_side_only_keeps_the_weights_within_a_side():
    """applies_to: side — each hypothesis' share (the visible contour posterior / anterior) is Σ w·π over its draws;
    within it the draws keep their likelihood weights (the prior does not pull the position within a hypothesis).
    draws — w·π for every draw."""
    rng = np.random.default_rng(1)
    n = 400
    w = rng.choice([0.0, 0.25, 1.0], n)
    grp = rng.choice([-1.0, 1.0], n)
    lp = rng.normal(0.0, 2.0, n) + np.where(grp > 0, 1.0, -1.0)
    st = {"weight": w, "log_prior": lp, "prior_group": grp, "prior_mode": "side"}
    parts = [(None, None, w, {"Ar": st})]
    out, rep = U.prior_weights(parts)
    pw = np.exp(lp - lp[w > 0].max())
    mass = {s_: float((w * pw)[grp == s_].sum()) for s_ in (1.0, -1.0)}
    for s_ in (1.0, -1.0):
        m_ = (grp == s_) & (w > 0)
        assert np.allclose(out[m_] / w[m_], (out[m_] / w[m_])[0])           # one factor per hypothesis
        assert out[grp == s_].sum() / out.sum() == pytest.approx(mass[s_] / sum(mass.values()))
    assert rep["p_visible_posterior"] == pytest.approx(mass[1.0] / sum(mass.values()))
    assert rep["p_visible_posterior_without_prior"] == pytest.approx(w[grp > 0].sum() / w.sum())
    assert rep["ess_with_prior"] == pytest.approx(U.effective_n(w * pw))
    # the SE of the share — Agresti–Coull on the effective number: never 0 from a few effective draws
    m_, p_ = rep["ess_with_prior"], rep["p_visible_posterior"]
    pt = (p_ * m_ + 2.0) / (m_ + 4.0)
    assert rep["se_p_visible_posterior"] == pytest.approx(math.sqrt(pt * (1.0 - pt) / (m_ + 4.0)))
    few = np.array([1.0, 1.0, 1.0])
    _, rep3 = U.prior_weights([(None, None, few, {"Ar": {"weight": few, "log_prior": np.zeros(3),
                                                          "prior_group": np.ones(3), "prior_mode": "side"}})])
    assert rep3["p_visible_posterior"] == 1.0 and rep3["se_p_visible_posterior"] > 0.1
    st["prior_mode"] = "draws"
    out_d, _ = U.prior_weights(parts)
    assert np.allclose(out_d, w * pw)
    # nothing to weigh: the likelihood alone, unchanged
    out0, rep0 = U.prior_weights([(None, None, w, {"Ar": {"weight": w}})])
    assert rep0 is None and np.array_equal(out0, w)


def test_prior_groups_by_the_visible_contour_not_by_the_left_right_label(cfg_prior, cfg, typical):
    """огляд М (M1): with one pair only (Co) the rotation is tied to it and the sign of the doubling along the base —
    which of the labels ± is the posterior contour — changes from draw to draw. Grouped by the label, the prior was
    diluted (P(posterior) 0.39 with the prior, 0.41 without, the same interval); grouped by the visible contour it
    moves the Monte-Carlo as it moves the deterministic side."""
    pts = _near(typical, 0.8)
    allp = bilateral_pairs(pts, cfg.geometry, 4.5, 1.0, codes=["Co", "RP", "Ar"])
    a0, a1 = (np.asarray(x, float) for x in allp["Ar"])
    ip = 0 if float((a0 - a1) @ P.unit(pts["Ba"] - pts["Ar"])) > 0.0 else 1
    shown = dict(pts)
    shown["Ar"], shown["RP"] = np.asarray(allp["Ar"][ip], float), np.asarray(allp["RP"][ip], float)
    pairs = {"Co": allp["Co"]}
    single = {c: "single" for c, d in cfg.landmarks.items() if d.get("bilateral") and c in shown and c not in pairs}
    doc = tracing_to_input(shown, pairs=pairs, contours=single, projection_g=[1.0, 1.0],
                           source_to_midsagittal_mm=1440.0)
    truth = values(cfg, pts)
    base = measure_case(doc, cfg, sigma_mm=0.5)
    out = measure_case(doc, cfg_prior, sigma_mm=0.5)
    ar = out["doubling"]["Ar"]
    assert out["rotation"]["mc_rotation"] == "single_pair_tied"
    assert ar["sides"]["visible_posterior"]["probability"] > 0.99
    mc = ar["prior"]["monte_carlo"]
    assert mc["p_visible_posterior_without_prior"] < 0.6 and mc["p_visible_posterior"] > 0.9
    assert ar["p_visible_posterior"] > 0.9 and base["doubling"]["Ar"]["p_visible_posterior"] < 0.6
    lo, hi = out["measurements"]["S_Ar_Go"]["uncertainty"]["ci95"]
    lo0, hi0 = base["measurements"]["S_Ar_Go"]["uncertainty"]["ci95"]
    assert lo < truth["S_Ar_Go"] < hi and hi - lo < 0.85 * (hi0 - lo0)


def test_density_is_the_two_dimensional_normal(cfg_prior, typical):
    """Н6: the prior is the 2-D normal of Ar in the frame of S–Ba — no factor 1/r (the former polar form favoured the
    candidate nearer Ba by r₂/r₁): two points differ by the quadratic forms alone, two points symmetric about the mean
    have one density, and a uniform scale of the image adds the same −2·log k to every point."""
    pr = cfg_prior.ar_prior
    t = typical
    mu, cov, fr = pr.mean_cov(t["S"], t["N"], t["Ba"])
    ic = np.linalg.inv(cov)
    ray = mu / np.linalg.norm(mu)
    x1, x2 = mu - 0.06 * ray, mu + 0.06 * ray                      # nearer to and farther from Ba, symmetric
    m1, m2 = A.from_frame(x1, fr), A.from_frame(x2, fr)
    l1, l2 = (float(pr.log_density(m_, t["S"], t["N"], t["Ba"])) for m_ in (m1, m2))
    assert l1 == pytest.approx(l2, abs=1e-9)
    x3 = mu + np.array([0.05, -0.02])
    want = -0.5 * float((x3 - mu) @ ic @ (x3 - mu))
    got = float(pr.log_density(A.from_frame(x3, fr), t["S"], t["N"], t["Ba"])) - float(
        pr.log_density(A.from_frame(mu, fr), t["S"], t["N"], t["Ba"]))
    assert got == pytest.approx(want, abs=1e-9)
    k = 3.0
    sc = {c: k * t[c] for c in ("S", "N", "Ba")}
    assert float(pr.log_density(k * m1, sc["S"], sc["N"], sc["Ba"])) == pytest.approx(l1 - 2.0 * math.log(k))
    # Н3 (в): the direction from the mean toward Ba and its angular SD (across the ray / the distance from Ba)
    u, s = pr.direction(t["S"], t["N"], t["Ba"])
    assert u == pytest.approx(P.unit(t["Ba"] - A.from_frame(mu, fr)), abs=1e-9)
    nrm = np.array([-ray[1], ray[0]])
    assert float(s) == pytest.approx(math.sqrt(float(nrm @ cov @ nrm)) / float(np.linalg.norm(mu)))


def test_most_probable_side_and_the_other_side_when_unsure(cfg_prior, cfg_prior_k1, typical):
    """Н4, Н5: Ar far from Ba (ψ 2°) — К1 does not choose and the model with the prior is unsure (≈ 0.5): the most
    probable side is taken («бік вибрало апріорне»), and since the other side's probability is ≥ 2.5 % its values go
    with it and the flag «бік Ar неоднозначний» (with К1 kept the same rule acts where К1 does not choose, Н5).
    (0.8.0, огляд М m2: no flag here — the prior was not yet a rule of the side.)"""
    for c_ in (cfg_prior, cfg_prior_k1):
        out = measure_case(_single_ar_doc(c_, typical, 2.0), c_, sigma_mm=0.5)
        ar = out["doubling"]["Ar"]
        p_ = {nm_: e_["probability"] for nm_, e_ in ar["sides"].items()}
        assert ar["side_source"] == "likelihood_prior" and "ar_side_from_prior" in out["flags"]
        assert ar["visible_contour"] in ("posterior", "anterior")
        sp_ = ar["side_probability"]
        assert sp_["source"] == "monte_carlo" and 0.025 <= sp_["other"] <= 0.75
        assert "ar_side_ambiguous" in out["flags"] and ar["side_ambiguous"]["p_other"] == pytest.approx(sp_["other"])
        assert ar["side_ambiguous"]["rule"] == ("k1" if c_ is cfg_prior_k1 else "most_probable")
        assert all("value_if_other_side" in out["measurements"][m] for m in AR_MEASURES)
        assert any("найімовірнішого боку" in m and "Н5" in m for m in out["messages_uk"])
        assert max(p_.values()) == pytest.approx(p_[f"visible_{ar['visible_contour']}"])


def test_prior_is_reported_only_where_it_takes_part(cfg_prior, typical):
    """огляд М (m3): Ar hidden by the safeguard (ψ 6°, unmarked) — the prior takes no part, so neither its flags, its
    message nor its assumption appear.  Without an estimated rotation (no pairs) the side is not chosen, so the prior
    of the side takes no part either (no prior block, no applies_to) — but since Н3 (в) it sets the base direction of
    the shown Ar, and that is reported (огляд Н, m5)."""
    out = measure_case(_single_ar_doc(cfg_prior, typical, 6.0), cfg_prior, sigma_mm=0.5)
    assert not {"ar_prior_from_data", "ar_prior_synthetic", "ar_prior_unavailable"} & set(out["flags"])
    assert not any("СИНТЕТИЧНЕ" in m for m in out["messages_uk"])
    assert not {"ar_shift.midpoint_prior_applies_to", "ar_shift.midpoint_prior"} & {a["parameter"] for a in out["assumptions"]}
    assert "prior" not in (out["doubling"].get("Ar") or {})
    out = measure_case(_single_ar_doc(cfg_prior, typical, 3.0, codes=()), cfg_prior, sigma_mm=0.5)
    ar = out["doubling"]["Ar"]
    assert "prior" not in ar and ar["shift_direction"] == "Ar_Ba_prior"
    assert {"ar_prior_from_data", "ar_prior_synthetic"} <= set(out["flags"])
    assert "ar_shift.midpoint_prior_applies_to" not in {a["parameter"] for a in out["assumptions"]}


def test_unused_prior_files_do_not_change_the_seeds(config_copy):
    """огляд М (m6 e): files under configs/priors/ are in the hash of the configs only when the prior is used — a new
    prior file must not change every Monte-Carlo seed; the one in use is."""
    h0 = load_config(config_copy.root).hash
    shutil.copyfile(SYNTH, config_copy.root / "priors" / "ar_cl_detection.yaml")
    assert load_config(config_copy.root).hash == h0
    config_copy.edit("geometry.yaml", lambda d: d["ar_shift"].update(midpoint_prior="data"))
    c1 = load_config(config_copy.root)
    (config_copy.root / "priors" / "ar_cl_detection.yaml").write_text(
        SYNTH.read_text(encoding="utf-8") + "\n# змінено\n", encoding="utf-8")
    c2 = load_config(config_copy.root)
    assert c1.hash != c2.hash and "priors/ar_cl_detection.yaml" in c1.files


def test_fit_drops_a_slipped_co(typical):
    """огляд М (m7): Co has its own sanity bound (|Co − Ar| / |S − Ba|); a slipped Co drops only that record's Co."""
    recs = A.synthetic_records(200, 4)
    recs[3]["Co"] = recs[3]["N"]
    sp = A.fit(recs, {"dataset": "test"})
    assert sp["checks"]["co_dropped"] == [3] and sp["co_model"]["n"] == 199 and sp["source"]["n_excluded"] == 0
    bad = [{**r_, "Co": r_["S"]} for r_ in recs]
    with pytest.raises(ValueError, match="co_ar|номери"):
        A.fit(bad, {"dataset": "test"})


def test_prior_needs_the_midline_triangle(cfg_prior, typical):
    """Without N (or with Ba «uncertain») the prior cannot be placed — a flag and the uniform prior."""
    doc = _single_ar_doc(cfg_prior, _near(typical, 0.8), 4.5)
    doc["landmarks"].pop("N")
    out = measure_case(doc, cfg_prior, sigma_mm=0.5)
    assert "ar_prior_unavailable" in out["flags"] and "ar_prior_from_data" not in out["flags"]
    assert "prior" not in (out["doubling"].get("Ar") or {})
    assert any("не застосовано" in m for m in out["messages_uk"])


def test_prior_does_not_override_a_mark(cfg_prior, typical):
    """Л6 settles the side by itself: with a usable mark the prior takes no part (no prior block, no flag)."""
    pts = _near(typical, 0.8)
    allp = bilateral_pairs(pts, cfg_prior.geometry, 4.5, 1.0, codes=["Po", "Or", "Co", "RP", "Ar"])
    a0, a1 = (np.asarray(x, float) for x in allp["Ar"])
    ip = 0 if float((a0 - a1) @ P.unit(pts["Ba"] - pts["Ar"])) > 0.0 else 1
    shown = dict(pts)
    shown["Ar"] = np.asarray(allp["Ar"][ip], float)
    pairs = {c: allp[c] for c in ("Po", "Or", "Co", "RP")}
    single = {c: "single" for c, d in cfg_prior.landmarks.items() if d.get("bilateral") and c in shown and c not in pairs}
    doc = tracing_to_input(shown, pairs=pairs, contours=single, projection_g=[1.0, 1.0], source_to_midsagittal_mm=1440.0)
    r0, r1 = (np.asarray(x, float) for x in allp["RP"])
    rp_side = r0 if ip == 0 else r1
    fwd = P.unit(pts["Or"] - pts["Po"])
    label = "posterior" if float((rp_side - (r1 if ip == 0 else r0)) @ fwd) < 0.0 else "anterior"
    doc["landmarks"]["Ar"]["contour_continues_into"] = {"point": "RP", "contour": label}
    out = measure_case(doc, cfg_prior, sigma_mm=0.5)
    ar = out["doubling"]["Ar"]
    assert ar["side_source"] == "marked" and ar["visible_contour"] == "posterior"
    # the prior of the side takes no part; since Н3 (в) it sets the base direction (reported, огляд Н m5)
    assert "prior" not in ar and "ar_side_from_prior" not in out["flags"]
    assert ar["shift_direction"] == "Ar_Ba_prior" and "ar_prior_from_data" in out["flags"]


# ---------------------------------------------------------------------------- the phantoms of М2 and М4
def test_phantom_draws_ar_from_the_prior(cfg_prior):
    """ar_prior_gen: the true Ar (and Co) from the distribution of the data — at_sd puts r exactly that many residual
    SDs from the conditional mean; the measures with Ar at the typical position are kept for the «pull» check."""
    from dentalceph.validation import phantom

    pr = cfg_prior.ar_prior
    for at in (2.0, -2.0):
        ph = phantom(cfg_prior, np.random.default_rng(11), ar_prior_gen={"at_sd": at})
        t = ph.true_points
        # Н6: the component along the ray from Ba through the mean is exactly at_sd SDs from the mean
        mu, cov, fr = pr.mean_cov(t["S"], t["N"], t["Ba"])
        e = mu / np.linalg.norm(mu)
        a = float((A.to_frame(t["Ar"], fr) - mu) @ e)
        assert a == pytest.approx(at * math.sqrt(float(e @ cov @ e)), abs=1e-9)
        assert ph.ar_draw["z_r"] == at
        for mid in AR_MEASURES:
            assert ph.truth_typical[mid] != pytest.approx(ph.truth[mid], abs=1e-6)
        assert ph.truth_typical["SNA"] == pytest.approx(ph.truth["SNA"])
    rs = []
    for i in range(300):
        ph = phantom(cfg_prior, np.random.default_rng(100 + i), ar_prior_gen={"shift_sd": 1.0, "width": 1.5})
        rs.append(ph.ar_draw["z_r"])
    assert np.mean(rs) == pytest.approx(1.0, abs=0.25) and np.std(rs) == pytest.approx(1.5, rel=0.15)


def test_pull_toward_the_typical_is_measured(cfg_prior):
    """run_one gives, for Ar at an atypical position, each Ar measure's error signed toward its value with Ar at the
    typical position (+ — pulled toward the norm) and that error in SDs of the norm."""
    from dentalceph.validation import run_one

    res = run_one((cfg_prior, 7, 0.5, 600, {"ar_prior_gen": {"at_sd": 2.0}}))
    assert set(res["pull"]) <= set(AR_MEASURES) and res["pull"]
    for mid, (e_, sd_, ec_) in res["pull"].items():
        # the deterministic value and the centre of the interval, each signed toward the typical value
        assert math.isfinite(e_) and (sd_ is None or sd_ > 0) and (ec_ is None or math.isfinite(ec_))
    assert res["ar_draw"]["z_r"] == 2.0


def test_mark_phantom_marks_the_side_of_the_visible_contour(cfg, cfg_mark_lifts):
    """М4: mark_side — one contour of Ar, two of RP, the mark set as the annotator sees the image: the contour of RP
    on the side of the shown contour of Ar. The module takes the side from the mark and gets the true side (with
    ``mark_lifts_safeguard: true``, М4 — the comparison since П1 а).  As decided (П1 а) the same phantoms: where the
    safeguard acts (by the ESTIMATED ψ) the marked Ar is hidden too, flagged so."""
    from dentalceph.validation import phantom, run_one

    n_ok, n_lifted, n_kept = 0, 0, 0
    for i in range(12):
        ph = phantom(cfg, np.random.default_rng(300 + i), psi_min_deg=5.0, ar_single=True, mark_side=True)
        lm = ph.doc["landmarks"]
        if ph.mark is None:                  # no Ar, or RP's two contours coincide (one point) — no mark to set
            assert "contour_continues_into" not in lm.get("Ar", {})
            continue
        assert lm["Ar"]["contour_continues_into"] == {"point": "RP", "contour": ph.mark["contour"]}
        opts = {"psi_min_deg": 5.0, "ar_single": True, "mark_side": True}
        res = run_one((cfg_mark_lifts, 300 + i, 0.5, 600, opts))
        if res["ar_side"]["source"] == "marked" and res["ar_side"]["true"] is not None:
            n_ok += 1
            assert res["ar_side"]["det"] == res["ar_side"]["true"] or ph.mark["fwd_separation_mm"] < 1.5
            # the safeguard acts by the ESTIMATED ψ: where it would have hidden Ar, the mark lifts it
            assert not res["ar_hidden"]
            lifted = "ar_safeguard_lifted_by_mark" in res["mark"]["flags"]
            n_lifted += lifted
            if lifted:
                dec = run_one((cfg, 300 + i, 0.5, 600, opts))
                assert dec["ar_hidden"] and "ar_safeguard_kept_despite_mark" in dec["mark"]["flags"]
                n_kept += 1
    assert n_ok >= 6 and n_lifted >= 3 and n_kept == n_lifted
