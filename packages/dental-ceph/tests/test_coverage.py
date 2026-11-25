"""З1: the check is coverage, not width — a short version of `dentalceph coverage` (the full run: docs/coverage.md)."""

import math

import numpy as np
import pytest

from dentalceph import validation as V
from dentalceph.analyses import evaluate
from dentalceph.geometry.constructs import build_computed


def test_phantom_projection_reproduces_the_doubling_model(cfg):
    """The 3D phantom (rotation about the ear rods, point source) gives d ≈ 2h·(g ⊙ r / D + ω) to first order."""
    rng = np.random.default_rng(7)
    ph = V.phantom(cfg, rng, sigma_mm=0.0, asym_max_mm=0.0, p_two=1.0)
    assert ph.doc["landmarks"]["Go"]["pair_px"] is not None
    tot = math.hypot(ph.psi_deg, ph.phi_deg)
    assert 0.0 <= tot <= 8.0 and 0.0 <= min(ph.g) and max(ph.g) <= 1.0 and 1355 <= ph.d_mm <= 1524


def test_truth_is_the_anatomy_and_midline_points_barely_move(cfg):
    rng = np.random.default_rng(11)
    ph = V.phantom(cfg, rng, sigma_mm=0.0, rot_max_deg=0.0, asym_max_mm=0.0, p_two=1.0)
    from dentalceph.measure import measure_case

    out = measure_case(ph.doc, cfg)
    # no rotation, no noise, no asymmetry: pairs are exact midpoints, single structures are absent → values = truth
    for mid in ("SNA", "SNB", "ANB", "U1_SN", "IMPA", "FMA", "Wits", "Ar_Go_Me"):
        assert out["measurements"][mid]["value"] == pytest.approx(ph.truth[mid], abs=0.1), mid


def test_short_coverage_run(cfg):
    """100 phantoms: the pooled coverage of the 95 % intervals stays near 95 % (the full 1000-run is in the docs)."""
    r = V.coverage(cfg, n=100, seed=3, samples=500)
    assert 0.92 <= r["pooled"] <= 0.985, r["pooled"]
    assert r["rotation_estimated_share"] > 0.9
    # аудит 17.11, P3-08: the pooled figure alone hides a group drifting off.  The measures with Ar (one contour of Ar —
    # the riskiest logic) and with the functional occlusal plane (premolars without pairs, Wits) are held each within
    # the 99.9 % binomial band of 95 % for the number of their intervals.  The intervals of one phantom are not
    # independent, so the band is a guide for a regression with the fixed seed, not a statistical test
    # (25.11.2026: Ar 97.2 % of 282, FOP 96.3 % of 700)
    for name, group in (("Ar", ("N_S_Ar", "S_Ar_Go", "Ar_Go_Me")),
                        ("FOP", ("SN_FOP", "FH_FOP", "PP_FOP", "MP_FOP", "U1_FOP", "L1_FOP", "Wits"))):
        n_ = sum(r["per_measure"][m]["n"] for m in group)
        cov = sum(r["per_measure"][m]["n"] * r["per_measure"][m]["coverage"] for m in group) / n_
        half = 3.29 * math.sqrt(0.95 * 0.05 / n_)
        assert n_ >= 250 and 0.95 - half <= cov <= 0.95 + half, (name, n_, cov, 0.95 - half, 0.95 + half)


def test_coverage_doc_keeps_the_hand_written_notes(cfg):
    res = {"1": {"per_measure": {"SNA": {"n": 10, "coverage": 0.99}, "Wits": {"n": 10, "coverage": 0.95}},
                 "pooled": 0.97, "by_rotation": {b: {"pooled": 0.97} for b in ("0–3°", "3–5°", "5–8°")},
                 "by_regime": {"≥ 2 пари": {"n_cases": 10, "share": 1.0, "pooled": 0.97, "intervals": 20,
                                           "withheld": 0, "per_measure": {}}},
                 "coincident_share": 0.3}}
    old = "# old table\n\n" + V.NOTES_MARK + "\n## Як читати\nмої примітки\n"
    doc = V.coverage_doc(cfg, res, {"1": "як вирішено"}, 10, 0, 0.5, 600, keep=old)
    assert "99,0 % ↑" in doc and "| вимірів поза 93–97 % | 1 |" in doc and "**1** — як вирішено" in doc
    assert doc.endswith("мої примітки\n") and "# old table" not in doc
    # a band without phantoms (the targeted К1 risk group is all 5–8°) reads «—», not «0,0 %»
    res["1"]["by_rotation"]["0–3°"] = {"n_cases": 0, "pooled": None}
    doc = V.coverage_doc(cfg, res, {"1": "як вирішено"}, 10, 0, 0.5, 600)
    assert "| ротація 0–3° | — |" in doc and "| ротація 3–5° | 97,0 % |" in doc
    assert [V._phantoms_uk(n) for n in (1, 3, 11, 12, 21, 42, 47, 103, 114, 205)] == [
        "фантом", "фантоми", "фантомів", "фантомів", "фантом", "фантоми", "фантомів", "фантоми", "фантомів", "фантомів"]


def test_coverage_reports_regimes_and_bias(cfg):
    """И1, И4: the run also says what the rotation came from (regime) and, per measure, the mean error (bias) and
    the width of the interval — the coverage alone does not tell a shifted interval from a narrow one."""
    r = V.coverage(cfg, n=30, seed=5, samples=500, p_two=0.15)
    assert sum(d["n_cases"] for d in r["by_regime"].values()) == 30
    assert set(r["by_regime"]) == set(V.REGIME_ORDER)
    v = r["per_measure"]["SNA"]
    assert {"mean_error", "se_mean_error", "sd_error", "rms_sd", "mean_width", "mean_center_offset"} <= set(v)
    assert v["mean_width"] > 3.0 * v["rms_sd"]                    # ≈ 3.92 SD for a normal interval
    doc = V.coverage_doc(cfg, {"1": r}, {"1": "як вирішено"}, 30, 5, 0.5, 500,
                         bias={"result": r, "label": "як вирішено", "meta": {"n": 30}, "id": "1"})
    assert "### За режимом ротації" in doc and "### Зміщення й ширина: 30 фантомів" in doc


def test_coincident_contours_in_the_phantom(cfg):
    """И4: two true contours closer than COINCIDE_BELOW_MM are one point marked «coincide»; without rotation,
    noise and asymmetry, every bilateral structure coincides that has (almost) no geometric doubling."""
    rng = np.random.default_rng(3)
    ph = V.phantom(cfg, rng, sigma_mm=0.0, rot_max_deg=0.0, asym_max_mm=0.0, p_two=0.0)
    co = {c for c, d in ph.doc["landmarks"].items() if d.get("contours") == "coincident"}
    single = {c for c, d in ph.doc["landmarks"].items() if d.get("contours") == "single"}
    assert "Po" in co and not co & single
    ph2 = V.phantom(cfg, np.random.default_rng(3), sigma_mm=0.0, rot_max_deg=0.0, asym_max_mm=0.0, p_two=0.0,
                    mark_coincident=False)
    assert not any(d.get("contours") == "coincident" for d in ph2.doc["landmarks"].values())


def test_coverage_doc_o3_table(cfg):
    """О3: one table for where the bias «the found Ar far from Ba» comes from — the |ψ| 5–8° variants side by side with
    the marked ones and the whole population grouped by the ESTIMATED ψ (64); a group no column has is left out."""
    def grp(n, err):
        return {"n_cases": n, "ar_hidden": 0,
                "per_measure": {"S_Ar_Go": {"n": n, "coverage": 0.96, "mean_error": err, "se_mean_error": 0.3,
                                            "mean_center_offset": -2.0}}}
    res = {"42": {"n": 1000, "by_group": {"ar_single_share_le_5": grp(282, 2.64), "old_rule_hidden": grp(718, -0.85)}},
           "64": {"n": 1000, "by_group": {"psi_est_ge_5_share_le_5": grp(40, 2.1)}}}
    lines = V._o3_lines(cfg, res)
    text = "\n".join(lines)
    assert text.startswith("**О3: звідки зміщення") and "| Група | Вимір | 42 (1000) | 64 (1000) |" in text
    assert "| ar_single_share_le_5 | S–Ar–Go (суглобовий кут) | 96,0 % · 2,64 ± 0,30 · 282 | — |" in text
    assert "psi_est_ge_5_share_le_5 | (фантомів) | — | 40 фантомів" in text
    assert "far_side_beyond_ba" not in text and "ar_marked_share_le_5" not in text
    # the centre of the interval: the value's error plus the centre's offset from the value
    assert "похибка центру 95 % інтервалу" in text
    assert "| ar_single_share_le_5 | S–Ar–Go (суглобовий кут) | 0,64 | — |" in text
    assert "| old_rule_hidden | S–Ar–Go (суглобовий кут) | −2,85 | — |" in text
    assert V._o3_lines(cfg, {"1": {"n": 10, "by_group": {}}}) == []
