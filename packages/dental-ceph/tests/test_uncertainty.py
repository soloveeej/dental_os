import json

import numpy as np
import pytest

from dentalceph.geometry import doubling as D
from dentalceph.measure import measure_case
from dentalceph.phantoms import bilateral_pairs, tracing_to_input


def _m(out, mid):
    return out["measurements"][mid]


def test_no_sigma_no_intervals(cfg, typical_doc):
    out = measure_case(typical_doc, cfg)
    assert out["uncertainty"]["estimated"] is False and out["uncertainty"]["reason"] == "sigma_not_set"
    assert "uncertainty_not_estimated" in out["flags"]
    assert all(m["uncertainty"] == {"status": "not_estimated", "reason": "sigma_not_set"}
               for m in out["measurements"].values() if m["value"] is not None)


def test_interval_contains_value_and_scales_with_sigma(cfg, typical_doc):
    a = measure_case(typical_doc, cfg, sigma_mm=0.5)
    b = measure_case(typical_doc, cfg, sigma_mm=1.0)
    # measures without bilateral points: the single-contour mixture (Ж3) does not scale with σ
    for mid in ("SNA", "ANB", "SN_PP", "U1_SN", "U1_L1"):
        ua, ub = _m(a, mid)["uncertainty"], _m(b, mid)["uncertainty"]
        lo, hi = ua["ci95"]
        assert lo <= _m(a, mid)["value"] <= hi
        assert ub["sd"] / ua["sd"] == pytest.approx(2.0, rel=0.15), mid


def test_mc_sd_matches_linear_propagation(cfg, typical_doc):
    """For small sigma the MC sd equals sigma·sqrt(sum |grad|²) from the sensitivity table."""
    from dentalceph.sensitivity import sensitivity

    sigma = 0.3
    out = measure_case(typical_doc, cfg, sigma_mm=sigma, samples=4000)
    sens = sensitivity(cfg, ids=["SNA", "ANB", "U1_SN"])        # no bilateral points: no Ж3 mixture
    for mid, rows in sens.items():
        lin = sigma * np.sqrt(sum(r["per_mm"] ** 2 for r in rows))
        assert _m(out, mid)["uncertainty"]["sd"] == pytest.approx(lin, rel=0.08), mid


def test_fop_pm2_widens_fop_angles(cfg, typical):
    # 1° on top of the FOP angle SD is ≈ +8 % or more: 4000 draws keep the Monte-Carlo noise of the SD near 1 %.
    # Two contours of every bilateral structure: the rotation is estimated, so the FOP angles keep intervals (И4 б).
    pairs = bilateral_pairs(typical, cfg.geometry, 2.0)
    doc = lambda v: tracing_to_input(typical, fop_variant=v, pairs=pairs, projection_g=[1.0, 1.0],
                                     source_to_midsagittal_mm=1440.0)
    pm1 = measure_case(doc("PM1"), cfg, sigma_mm=0.3, samples=4000)
    pm2 = measure_case(doc("PM2"), cfg, sigma_mm=0.3, samples=4000)
    assert pm2["uncertainty"]["fop_pm2_angle_sigma_deg"] == cfg.uncertainty["fop_pm2_angle_sigma_deg"]
    for mid in ("SN_FOP", "FH_FOP", "MP_FOP", "Wits"):
        assert _m(pm2, mid)["uncertainty"]["sd"] > _m(pm1, mid)["uncertainty"]["sd"] * 1.05, mid
    # SNA does not depend on FOP
    assert _m(pm2, "SNA")["uncertainty"]["sd"] == pytest.approx(_m(pm1, "SNA")["uncertainty"]["sd"], rel=0.1)


def _pairs_doc(typical, cfg, psi, **kw):
    return tracing_to_input(typical, pairs=bilateral_pairs(typical, cfg.geometry, psi, **kw), projection_g=[1.0, 1.0],
                            source_to_midsagittal_mm=1440.0)


def test_consistent_pairs_keep_go_measures_as_without_rotation(cfg, typical):
    """З1 + И1 (б): the midpoint of two consistent contours has σ_contour / √2 whatever the rotation, and no
    projection-error term is added — so a 6° rotation leaves the gonial angle and SN–FH as at 0°. (The former B6 rule,
    ½ residual along the doubling, is tested in test_review_zh::test_legacy_b6_gives_wider_intervals.)"""
    flat = measure_case(_pairs_doc(typical, cfg, 0.0), cfg, sigma_mm=0.3, samples=4000)
    rot = measure_case(_pairs_doc(typical, cfg, 6.0), cfg, sigma_mm=0.3, samples=4000)
    assert flat["rotation"]["level"] == "none" and rot["rotation"]["level_psi"] == "significant"
    assert "rotation_significant" in rot["flags"]
    # measures whose bilateral points all have two contours here (FMA is not one: MT is a single contour, and its
    # doubling turns from across the mandibular plane at 0° to nearly along it at 6°)
    for mid in ("Ar_Go_Me", "SN_FH", "S_Ar_Go"):
        assert _m(rot, mid)["uncertainty"]["sd"] == pytest.approx(_m(flat, mid)["uncertainty"]["sd"], rel=0.15), mid


def test_single_contour_mixture_is_two_point_along_the_doubling(cfg, typical):
    """Ж3: with all other σ ≈ 0 the true midpoint of a single contour is found ± D_i / 2 — variance (|D_i|/2)²
    along D_i and zero across."""
    from dentalceph import bilateral as B
    from dentalceph import uncertainty as U

    pts = {k: v for k, v in typical.items()}
    proj = B.Projection(("fixed", np.array([1.0, 1.0])), np.array([1.0, 1.0]), "input", ("fixed", 1440.0), 1440.0,
                        "input", typical["Po"] + np.array([2.3, -10.3]), np.zeros((2, 2)), "Po_offset", 0.0, "FH")
    om = np.array([np.sin(np.radians(5.0)), 0.0])
    omega = B.OmegaModel([(om, np.zeros((2, 2)))])
    mix = B.Mixture({"Or": {"found": pts["Or"], "h": (33.5, 0.0), "asym_sd": None, "ar": None}}, proj, 1.0,
                    {"points": ["Or"], "rotation_included": True})
    shift = mix.displacements(np.random.default_rng(3), 4000, np.tile(om, (4000, 1)))["Or"]
    d_i = D.predicted(33.5, pts["Or"] - proj.center, 1440.0, proj.g_det, om, 0.0)
    u = d_i / np.linalg.norm(d_i)
    along, across = shift @ u, shift @ np.array([-u[1], u[0]])
    assert np.allclose(np.abs(along), np.linalg.norm(d_i) / 2.0) and np.allclose(across, 0.0, atol=1e-12)
    assert 0.45 < np.mean(along > 0) < 0.55
    # the whole run, every other point fixed: SN–FH takes exactly the two values of Or ± D_i / 2
    from conftest import values

    res = U.run(cfg, pts, {}, 800, 5, ["SN_FH"], mixture=mix, omega=omega)["SN_FH"]
    want = sorted(values(cfg, {**pts, "Or": pts["Or"] + s * d_i / 2.0}, ["SN_FH"])["SN_FH"] for s in (-1.0, 1.0))
    assert want[1] - want[0] > 0.01
    assert np.allclose(np.sort(np.unique(np.round(res, 9))), np.round(want, 9))


def test_fh_angle_stays_tight_under_rotation(cfg, typical):
    """Ж3: rotation shifts Po and Or along FH, so the FH angles barely change — unlike an isotropic σ. Two pairs
    (Go, U6) fix the rotation and its tilt jointly; Po and Or are single contours here. Weighted by
    exp(−Δχ²/2) (И5), the wrong-side solution of the pair signs (Δχ² ≈ 4, weight ≈ 0.1) also enters."""
    sd = {}
    for psi in (0.0, 5.0):
        out = measure_case(_pairs_doc(typical, cfg, psi, codes=["Go", "U6"]), cfg, sigma_mm=0.05, samples=4000)
        assert out["rotation"]["mc_rotation"] == "joint_fit"
        assert out["uncertainty"]["single_contour_mixture"]["rotation_included"] is True
        sd[psi] = _m(out, "SN_FH")["uncertainty"]["sd"]
    assert sd[5.0] < 1.3 * sd[0.0] and sd[5.0] < 2.0, sd     # isotropic σ ≈ 4.3 mm on Po and Or would give ≈ 4.6°


def test_residual_covariance_is_along_the_doubling_direction():
    """Decision of 30.10: σ ≈ ½ residual along the doubling direction (the line joining the contours)."""
    c = D.residual_covariance([0.0, 4.0], 3.0, 0.5)          # contours one above the other, residual 3 mm
    assert np.allclose(c, [[0, 0], [0, 2.25]])
    assert np.allclose(D.residual_covariance([0, 0], 3.0, 0.5), 0)
    assert np.allclose(D.residual_covariance([1, 0], 0.0, 0.5), 0)


def test_samples_below_minimum_are_refused(cfg, typical_doc):
    out = measure_case(typical_doc, cfg, sigma_mm=0.5, samples=100)
    assert out["uncertainty"]["estimated"] is False and out["uncertainty"]["reason"] == "too_few_samples"
    assert out["measurements"]["SNA"]["uncertainty"]["reason"] == "too_few_samples"


def test_borderline_status_from_interval(cfg, typical):
    pts = dict(typical)
    # SNA ≈ 88.5 (z ≈ 1.86): the interval crosses the +2 SD boundary
    from dentalceph.geometry import primitives as P

    pts["A"] = P.rotate(pts["A"] - pts["N"], 6.5) + pts["N"]
    out = measure_case(tracing_to_input(pts, age_years=30), cfg, sigma_mm=1.0)      # an adult (аудит 17.11, P1-03)
    m = _m(out, "SNA")
    assert m["norm"]["status"] == "borderline"
    assert m["norm"]["z_ci95"][0] < 2.0 < m["norm"]["z_ci95"][1]
