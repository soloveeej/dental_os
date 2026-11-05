"""Decisions К1–К5 (01.11.2026): what each changed, checked through the code."""

import json
import math

import numpy as np
import pytest

from dentalceph import bilateral as B
from dentalceph import uncertainty as U
from dentalceph.geometry import doubling as D
from dentalceph.geometry import primitives as P
from dentalceph.measure import InputError, measure_case
from dentalceph.phantoms import bilateral_pairs, tracing_to_input

from conftest import values

AR_MEASURES = ("N_S_Ar", "S_Ar_Go", "Ar_Go_Me")
FLAGS = {"possible": 3.0, "significant": 5.0}


def _single_ar_doc(cfg, typical, psi, pts=None, codes=("Po", "Or", "Co"), same_contour=None):
    pts = dict(pts or typical)
    pairs = bilateral_pairs(pts, cfg.geometry, psi, 1.0, codes=list(codes)) if codes else {}
    single = {c: "single" for c, d in cfg.landmarks.items() if d.get("bilateral") and c in pts and c not in pairs}
    doc = tracing_to_input(pts, pairs=pairs, contours=single, projection_g=[1.0, 1.0], source_to_midsagittal_mm=1440.0)
    if same_contour is not None:
        doc["landmarks"]["RP"]["same_contour_as_ar"] = same_contour
    return doc


# ---------------------------------------------------------------------------- К1: reject whole draws, hide nothing
# (Л2 replaced the rejection by the likelihood of one contour — the К1 model stays as `single_contour_model: reject`
# for the comparison, and these tests check it there: `cfg_reject`)
@pytest.mark.parametrize("psi", [2.0, 4.5])
def test_impossible_draws_are_rejected_whole_and_nothing_is_hidden(cfg_reject, typical, psi):
    """Один контур Ar (модель К1): вибірки з другим Ar за Ba неможливі — їх відкинуто цілком і дібрано нові, тож у
    КОЖНОГО виміру не менше n вибірок; виміри з Ar не приховано за жодної частки (правило 5 % скасовано)."""
    cfg = cfg_reject
    n = 2000
    out = measure_case(_single_ar_doc(cfg, typical, psi), cfg, sigma_mm=0.5, samples=n)
    ar = out["doubling"]["Ar"]
    share = ar["beyond_limit_share"]
    assert (share > 0.05) == (psi > 4.0) and ar["side_model"] == "reject"
    rej = out["uncertainty"]["weighted_draws"]["Ar"]
    assert rej["kept"] >= n and rej["ess"] == pytest.approx(rej["kept"]) and rej["replenished"]
    assert n <= rej["draws"] <= n * rej["rounds"]
    assert rej["beyond_limit_share"] == pytest.approx(share)
    for mid in AR_MEASURES + ("SNA", "Bjork_sum"):
        m = out["measurements"][mid]
        assert m["status"] == "ok" and m["uncertainty"]["status"] == "ok"
        assert m["uncertainty"]["n"] == m["uncertainty"]["n_valid"] == rej["kept"]
        assert "n_effective" not in m["uncertainty"]            # weights 0 / 1: the kept draws are equal
    assert not any("shift_unstable" in f for f in out["flags"])
    assert "ar_shift.second_ar_limit" in {a["parameter"] for a in out["assumptions"]}


def test_probability_that_the_visible_contour_is_posterior(cfg_reject, typical):
    """Модель К1: неможливим буває лише бік, де другий контур ближчий до Ba (видимий — передній); вибірки, де видимий
    задній, не відкидаються ніколи.  Відкидання цілих вибірок дає p = ½ / (1 − частка); перемикання боку — ½ + частка."""
    cfg = cfg_reject
    # 16000 draws: SE of p ≈ 0.004, so ±0.02 is 5 SE — the seed comes from the hash of the configs and changes with
    # every edit of them (with 4000, SE ≈ 0.008, an edit in 0.8.0 drew a 3-SE seed)
    out = measure_case(_single_ar_doc(cfg, typical, 4.5), cfg, sigma_mm=0.5, samples=16000)
    ar = out["doubling"]["Ar"]
    r = ar["beyond_limit_share"]
    assert 0.05 < r < 0.5
    assert ar["p_visible_posterior"] == pytest.approx(0.5 / (1.0 - r), abs=0.02)
    assert abs(ar["p_visible_posterior"] - (0.5 + r)) > 0.02
    # without Ba there is no limit: nothing rejected, no probability
    doc = _single_ar_doc(cfg, typical, 2.0)
    doc["landmarks"].pop("Ba")
    out = measure_case(doc, cfg, sigma_mm=0.5)
    assert "p_visible_posterior" not in out["doubling"]["Ar"] and "weighted_draws" not in out["uncertainty"]


def test_rejection_replenishes_to_n_and_keeps_the_draws_whole(typical):
    """uncertainty.run: рівно n прийнятих вибірок; кожна вибірка — ціла (точка без подвоєння взята з тієї самої
    вибірки, що й Ar): відкинуті вибірки не лишають «чужих» значень у вимірах без Ar."""
    proj = B.Projection(("fixed", np.array([1.0, 1.0])), np.array([1.0, 1.0]), "input", ("fixed", 1440.0), 1440.0,
                        "input", typical["Po"] + np.array([2.3, -10.3]), np.zeros((2, 2)), "input", 0.0, "FH")
    e = typical["Ba"] - typical["Ar"]
    lim = {"e": e / np.linalg.norm(e), "L": float(np.linalg.norm(e)), "code": "Ba"}
    ar = {"u": P.unit(typical["RP"] - typical["Ar"]), "v": P.unit(e), "rp_mid": None, "rp_code": None, "limit": lim,
          "model": "reject"}
    mix = B.Mixture({"Ar": {"found": typical["Ar"], "h": (52.9, 3.1), "asym_sd": np.array([2.0, 2.0]), "ar": ar}},
                    proj, 1.0)
    om = B.OmegaModel([(np.array([math.sin(math.radians(6.0)), 0.0]), np.zeros((2, 2)))], 0.0, proj=proj)
    covs = {c: np.eye(2) * 0.25 for c in typical}
    info = {}
    n = 3000
    from dentalceph.config import load_config
    from conftest import CONFIGS

    cfg = load_config(CONFIGS)
    out = U.run(cfg, dict(typical), covs, n, 11, ["N_S_Ar", "SNA"], mixture=mix, omega=om, info=info)
    lim_i = info["limited"]["Ar"]
    kept = lim_i["kept"]
    assert out["N_S_Ar"].shape == (kept,) and out["SNA"].shape == (kept,) and np.all(np.isfinite(out["N_S_Ar"]))
    assert kept >= n and lim_i["rounds"] >= 2 and 0.05 < lim_i["zero_weight_share"] < 0.5
    assert info["weights"] is None                         # 0 / 1: the kept draws weigh the same
    # without the limit nothing is rejected: one round, reproducible, no record of rejections
    info2 = {}
    mix2 = B.Mixture({"Ar": {**mix.points["Ar"], "ar": {**ar, "limit": None}}}, proj, 1.0)
    a = U.run(cfg, dict(typical), covs, 500, 3, ["SNA"], mixture=mix2, omega=om, info=info2)
    b = U.run(cfg, dict(typical), covs, 500, 3, ["SNA"], mixture=mix2, omega=om)
    assert np.array_equal(a["SNA"], b["SNA"]) and "limited" not in info2


def test_not_replenished_is_flagged(cfg_reject, typical, monkeypatch):
    monkeypatch.setattr(U, "MAX_DRAW_ROUNDS", 1)
    out = measure_case(_single_ar_doc(cfg_reject, typical, 4.5), cfg_reject, sigma_mm=0.5, samples=1000)
    rej = out["uncertainty"]["weighted_draws"]["Ar"]
    assert not rej["replenished"] and rej["ess"] < 1000
    assert "mc_draws_not_replenished:Ar" in out["flags"]
    assert out["measurements"]["N_S_Ar"]["uncertainty"]["n"] == rej["kept"]


def test_mixture_marks_impossible_draws_and_the_visible_side(typical):
    proj = B.Projection(("fixed", np.array([1.0, 1.0])), np.array([1.0, 1.0]), "input", ("fixed", 1440.0), 1440.0,
                        "input", typical["Po"] + np.array([2.3, -10.3]), np.zeros((2, 2)), "input", 0.0, "FH")
    e = typical["Ba"] - typical["Ar"]
    lim = {"e": e / np.linalg.norm(e), "L": float(np.linalg.norm(e)), "code": "Ba"}
    pts = {"Ar": {"found": typical["Ar"], "h": (52.9, 3.1), "asym_sd": np.array([2.0, 2.0]),
                  "ar": {"u": P.unit(typical["RP"] - typical["Ar"]), "v": P.unit(e), "rp_mid": None, "rp_code": None,
                         "limit": lim, "model": "reject"}}}
    n = 20000
    om = np.tile([math.sin(math.radians(5.0)), 0.0], (n, 1))
    mix = B.Mixture(pts, proj, 1.0)
    sh = mix.displacements(np.random.default_rng(2), n, om)["Ar"]
    st = mix.stats["Ar"]
    assert np.all(np.isfinite(sh))                                   # no NaN: the caller weighs whole draws
    toward = sh @ lim["e"]
    assert np.array_equal(st["beyond"], 2.0 * toward > lim["L"]) and 0.02 < st["beyond"].mean() < 0.5
    assert np.array_equal(st["visible_posterior"], toward < 0.0)
    assert not np.any(st["beyond"] & st["visible_posterior"])        # the posterior visible contour is never impossible
    assert np.array_equal(st["weight"] == 0.0, st["beyond"])          # К1: exactly the impossible ones get weight 0


@pytest.mark.parametrize("psi", [2.0, 4.5])
def test_deterministic_output_keeps_only_the_possible_side(cfg_reject, typical, psi):
    """За точкових оцінок (Ba ближче до Ar, |Ar–Ba| ≈ 8 мм): ψ 4,5° — другий контур, якби видимий був передній,
    перетнув би основу далі за Ba, тож видно задній; значення вимірів — із серединою Ar (і RP того самого контуру)
    для цього боку, точки розмітника не змінено.  ψ 2° — обидва боки можливі: значення зі знайденого Ar."""
    cfg = cfg_reject
    near = dict(typical)
    near["Ba"] = typical["Ar"] + 0.75 * (typical["Ba"] - typical["Ar"])
    typical = near
    doc = _single_ar_doc(cfg, typical, psi)
    out = measure_case(doc, cfg, sigma_mm=0.5)
    ar = out["doubling"]["Ar"]
    tow, L = ar["second_ar_toward_limit_mm"], ar["limit_mm"]
    possible = [s for s, t in zip(("+", "-"), tow) if t <= L]
    assert ar["sides_possible"] == possible
    assert out["rotation"]["level"] != "significant"           # (the safeguard of К1 is not what decides here)
    if psi < 4.0:
        assert possible == ["+", "-"] and "ar_side_from_limit" not in out["flags"] and "midpoint_estimate" not in ar
        assert out["measurements"]["N_S_Ar"]["value"] == pytest.approx(values(cfg, typical)["N_S_Ar"], abs=1e-6)
        return
    assert len(possible) == 1 and ar["visible_contour"] == "posterior" and "ar_side_from_limit" in out["flags"]
    assert any("видно задній контур" in m for m in out["messages_uk"])
    lm = out["landmarks"]
    est = {c: np.asarray(out["doubling"][c]["midpoint_estimate"]["mm"], float) - np.asarray(lm[c]["mm"], float)
           for c in ("Ar", "RP")}                       # RP: the same visible contour → the same side, moved too
    assert est["Ar"] == pytest.approx(ar["midpoint_shift_mm"], abs=1e-9)
    moved = dict(typical)
    for c in ("Ar", "RP"):
        moved[c] = typical[c] + est[c]
    v = values(cfg, moved)
    for mid in AR_MEASURES:
        assert out["measurements"][mid]["value"] == pytest.approx(v[mid], abs=1e-6)
    assert lm["Ar"]["px"] == pytest.approx(doc["landmarks"]["Ar"]["px"])         # the annotator's point stays
    # the midpoint lies on the base, toward the anterior: the other (anterior) contour crosses away from Ba
    assert float(np.asarray(ar["midpoint_shift_mm"]) @ P.unit(typical["Ba"] - typical["Ar"])) < 0.0


def test_single_ar_at_significant_rotation_is_not_determined(cfg, typical, config_copy):
    """Запобіжник К1 (перевірка при |ψ| ≥ 5° не пройшла): один контур Ar і значна ротація → Ar «не визначено» — від
    боку не залежить; Ar з двома контурами — не зачіпає; keep — без запобіжника (порівняння)."""
    from dentalceph.config import load_config

    out = measure_case(_single_ar_doc(cfg, typical, 6.0), cfg, sigma_mm=0.5)
    assert out["rotation"]["level"] == "significant"
    assert "ar_not_determined:single_contour_significant_rotation" in out["flags"]
    assert any("далекий виросток" in m for m in out["messages_uk"])
    for mid in AR_MEASURES:
        m = out["measurements"][mid]
        assert m["status"] == "hidden_not_determined" and m["hidden_reason"] == "Ar:single_contour_significant_rotation"
    assert out["measurements"]["Bjork_sum"]["status"] == "ok"
    pair = measure_case(_single_ar_doc(cfg, typical, 6.0, codes=("Po", "Or", "Co", "Ar")), cfg, sigma_mm=0.5)
    assert pair["measurements"]["N_S_Ar"]["status"] == "ok"
    config_copy.edit("geometry.yaml", lambda d: d["ar_shift"].update(single_contour_at_significant_rotation="keep"))
    keep = measure_case(_single_ar_doc(cfg, typical, 6.0), load_config(config_copy.root), sigma_mm=0.5)
    assert keep["measurements"]["N_S_Ar"]["status"] == "ok" and keep["doubling"]["Ar"]["beyond_limit_share"] > 0.05


def test_no_side_choice_without_an_estimated_rotation(cfg, typical):
    doc = _single_ar_doc(cfg, typical, 6.0, codes=None)                # no pairs: the rotation is not estimated
    out = measure_case(doc, cfg, sigma_mm=0.5)
    ar = out["doubling"]["Ar"]
    assert out["rotation"]["status"] == "not_determined" and "sides_possible" not in ar
    assert "ar_side_from_limit" not in out["flags"]


def test_share_rule_is_gone_from_the_config(config_copy):
    from dentalceph.config import check_config, load_config

    config_copy.edit("geometry.yaml", lambda d: d["ar_shift"].update(max_beyond_limit_share=0.05))
    probs = check_config(load_config(config_copy.root, check=False))
    assert any("max_beyond_limit_share" in p and "К1" in p for p in probs)


# ---------------------------------------------------------------------------- К2: level by the point estimate
def _rough_doc(cfg, typical, psi, phi=0.0, codes=("Po", "Or", "Go", "U6")):
    pairs = bilateral_pairs(typical, cfg.geometry, psi, phi, codes=list(codes))
    doc = tracing_to_input(typical, pairs=pairs)
    doc["scale"] = {"method": "none", "projection_g": [1.0, 1.0], "source_to_midsagittal_mm": 1440.0}
    doc["image"]["pixel_aspect_y_over_x"] = 1.0
    return doc


def test_rough_scale_level_by_the_point_estimate(cfg, typical):
    """ψ̂ ≈ 2,85° за грубим масштабом: рівень «немає», як і з довіреним (смуга 2,5–3,2° — у діапазоні, у
    повідомленні «з урахуванням масштабу» й у ймовірностях)."""
    k_hat = measure_case(_rough_doc(cfg, typical, 4.0), cfg)["uncertainty"]["rough_scale"]["units_per_mm"]
    psi_true = math.degrees(math.asin(math.sin(math.radians(2.85)) * k_hat / 10.0))
    out = measure_case(_rough_doc(cfg, typical, psi_true), cfg)
    rot = out["rotation"]
    assert rot["psi_deg"] == pytest.approx(2.85, abs=0.05) and rot["level_psi"] == "none" and rot["level"] == "none"
    lo, hi = rot["scale_range_deg"]["psi"]
    assert lo < 2.85 < 3.0 < hi
    assert 0.0 < rot["probabilities"]["p_rot_ge_3"] < 0.5
    assert "rotation_possible" not in out["flags"]
    msg = next(m for m in out["messages_uk"] if "без довіреного масштабу" in m)
    assert "з урахуванням масштабу" in msg and "точковою оцінкою" in msg


def test_possible_rotation_message_shows_the_scale_band(cfg, typical):
    out = measure_case(_rough_doc(cfg, typical, 4.0), cfg)
    msg = next(m for m in out["messages_uk"] if m.startswith("Можлива ротація голови"))
    lo, hi = out["rotation"]["scale_range_deg"]["psi"]
    assert f"({lo:.1f}–{hi:.1f}° з урахуванням масштабу)" in msg


def test_ten_degree_rule_by_the_point_estimate(cfg, typical):
    """Правило «> 10° — без z» — теж за точковою оцінкою: 9° за грубим масштабом (верх смуги > 10°) — z лишається."""
    k_hat = measure_case(_rough_doc(cfg, typical, 4.0), cfg)["uncertainty"]["rough_scale"]["units_per_mm"]
    psi_true = math.degrees(math.asin(math.sin(math.radians(9.0)) * k_hat / 10.0))
    rot = measure_case(_rough_doc(cfg, typical, psi_true), cfg)["rotation"]
    assert rot["total_deg"] == pytest.approx(9.0, abs=0.1) and rot["scale_range_deg"]["total"][1] > 10.0
    assert rot["projection_error_deg"]["total_deg"] == pytest.approx(rot["total_range_deg"][1])
    assert rot["projection_error_deg"]["no_z"] is False


# ---------------------------------------------------------------------------- К3: the stress test of the curvature
def test_curve_scale_doubles_both_curvatures_on_the_same_phantom(cfg):
    from dentalceph import validation as V

    a = V.phantom(cfg, np.random.default_rng(9))
    b = V.phantom(cfg, np.random.default_rng(9), curve_scale=2.0)
    assert b.ar_image["curvature"] == pytest.approx(2.0 * a.ar_image["curvature"])
    assert b.ar_image["bend"] == pytest.approx(2.0 * a.ar_image["bend"])
    assert a.psi_deg == b.psi_deg and a.g == b.g


# ---------------------------------------------------------------------------- К4: «Ar і RP — різні контури»
def test_same_contour_field_is_checked(cfg, typical):
    doc = _single_ar_doc(cfg, typical, 3.0)
    doc["landmarks"]["Go"]["same_contour_as_ar"] = False
    with pytest.raises(InputError):
        measure_case(doc, cfg)
    doc = _single_ar_doc(cfg, typical, 3.0, codes=("Po", "Or", "Ar"), same_contour=False)       # Ar: two contours
    out = measure_case(doc, cfg, sigma_mm=0.5)
    assert "same_contour_as_ar_not_applicable" in out["flags"]


def _rp_mixture(typical, other):
    proj = B.Projection(("fixed", np.array([1.0, 1.0])), np.array([1.0, 1.0]), "input", ("fixed", 1440.0), 1440.0,
                        "input", typical["Po"] + np.array([2.3, -10.3]), np.zeros((2, 2)), "input", 0.0, "FH")
    e = typical["Ba"] - typical["Ar"]
    ar = {"u": P.unit(typical["RP"] - typical["Ar"]), "v": P.unit(e), "rp_mid": None, "rp_code": "RP",
          "rp_other_side": other, "limit": None}
    pts = {"Ar": {"found": typical["Ar"], "h": (52.9, 0.0), "asym_sd": None, "ar": ar},
           "RP": {"found": typical["RP"], "h": (48.0, 0.0), "asym_sd": None, "ar": None}}
    return B.Mixture(pts, proj, 1.0), proj


@pytest.mark.parametrize("other", [False, True])
def test_rp_takes_the_side_of_ar_or_the_opposite(typical, other):
    """Той самий контур — RP бере бік Ar у кожній вибірці; «різні контури» (К4) — протилежний бік, а u — від
    знайденого Ar до RP, перенесеного на бік Ar (RP + 2s·w_RP)."""
    mix, proj = _rp_mixture(typical, other)
    n = 400
    om = np.tile([math.sin(math.radians(5.0)), math.sin(math.radians(2.0))], (n, 1))
    disp = mix.displacements(np.random.default_rng(1), n, om)
    ps = proj.sample(np.random.default_rng(0), 1)
    half = {c: D.predicted(mix.points[c]["h"][0], mix.points[c]["found"] - ps["c"][0], 1440.0, [1.0, 1.0],
                           om[0], 0.0) / 2.0 for c in ("Ar", "RP")}
    v = mix.points["Ar"]["ar"]["v"]
    for i in range(n):
        s_rp = -1.0 if np.allclose(disp["RP"][i], half["RP"]) else 1.0          # RP shift = −s_RP·w_RP
        assert np.allclose(disp["RP"][i], -s_rp * half["RP"])
        s_ar = -s_rp if other else s_rp
        u = (P.unit(typical["RP"] + 2.0 * s_ar * half["RP"] - typical["Ar"]) if other
             else mix.points["Ar"]["ar"]["u"])
        expect = B.ar_crossing_shift(half["Ar"], typical["Ar"], v, np.array(s_ar), u=u)
        assert np.allclose(disp["Ar"][i], expect, atol=1e-9)


def test_rp_other_side_in_the_report(cfg, typical):
    out = measure_case(_single_ar_doc(cfg, typical, 4.0, same_contour=False), cfg, sigma_mm=0.5)
    assert out["doubling"]["Ar"]["ramus_direction_of"] == "other_side_contour_moved"
    assert "same_contour_as_ar" not in {a["parameter"] for a in out["assumptions"]}
    out = measure_case(_single_ar_doc(cfg, typical, 4.0), cfg, sigma_mm=0.5)
    assert out["doubling"]["Ar"]["ramus_direction_of"] == "visible_contour"
    assert "same_contour_as_ar" in {a["parameter"] for a in out["assumptions"]}


def test_phantom_with_rp_of_the_other_side(cfg):
    """Той самий фантом: RP з одним контуром — іншого боку (його точка зсунута на подвоєння RP), Ar — той самий."""
    from dentalceph import validation as V

    seen = 0
    for seed in range(60):
        same = V.phantom(cfg, np.random.default_rng(seed))
        ph = V.phantom(cfg, np.random.default_rng(seed), rp_other_side=True)
        lm = ph.doc["landmarks"]
        assert np.allclose(ph.points_mm["Ar"], same.points_mm["Ar"])
        if lm["Ar"].get("contours") == "single" and lm["RP"].get("contours") == "single":
            seen += 1
            assert lm["RP"]["same_contour_as_ar"] is False
            assert float(np.linalg.norm(ph.points_mm["RP"] - same.points_mm["RP"])) > 0.05
        else:                       # (RP's side is random either way when Ar is not one contour — nothing to mark)
            assert "same_contour_as_ar" not in lm.get("RP", {})
        unmarked = V.phantom(cfg, np.random.default_rng(seed), rp_other_side=True, mark_rp_other=False)
        assert "same_contour_as_ar" not in unmarked.doc["landmarks"]["RP"]
    assert seen >= 5


# ---------------------------------------------------------------------------- К5: the whole likelihood of g
def _two_pairs(cfg, typical, codes, psi=4.0, phi=2.0, g=(1.0, 1.0)):
    pairs = bilateral_pairs(typical, cfg.geometry, psi, phi, g=g, codes=list(codes))
    single = {c: "single" for c, d in cfg.landmarks.items() if d.get("bilateral") and c not in pairs}
    return tracing_to_input(typical, pairs=pairs, contours=single, source_to_midsagittal_mm=1440.0)


def test_components_keep_the_schur_complement_vector_and_chi2(cfg, typical):
    out = measure_case(_two_pairs(cfg, typical, ("Go", "Or")), cfg, sigma_mm=0.5)
    ge = out["rotation"]["g_estimate"]
    comps = ge["components"]
    assert ge["d_ref_mm"] == 1440.0 and comps
    top = comps[0]
    assert set(top) >= {"H", "b", "chi2_min", "log_weight", "rank"} and top["log_weight"] == 0.0
    assert all(c["log_weight"] <= 0.0 for c in comps) and top["rank"] == 2
    H, b = np.asarray(top["H"]), np.asarray(top["b"])
    g_star = np.linalg.solve(H, b)
    assert top["value"] == pytest.approx(list(g_star), abs=1e-6)            # full rank: ĝ = H⁻¹b
    assert float(D.component_chi2(top, g_star[None])[0]) == pytest.approx(top["chi2_min"], abs=1e-9)
    # a 2-D pair with an oblique Ar pair: three numbers for four unknowns — rank 1, a linear constraint, kept
    out = measure_case(_two_pairs(cfg, typical, ("Go", "Ar")), cfg, sigma_mm=0.5)
    ge = out["rotation"]["g_estimate"]
    assert ge["determined"] is False and ge["components"] and {c["rank"] for c in ge["components"]} == {1}
    assert "обмеження на одну комбінацію" in ge["note_uk"]


def test_chi2_of_a_component_matches_the_profile():
    """component_chi2 на сітці = χ² профілю (ω проінтегровано) тієї самої комбінації з σ без невизначеності D."""
    h = 50.0
    om = np.array([math.sin(math.radians(3.0)), math.sin(math.radians(1.0))])
    g0 = np.array([0.8, 0.3])
    rho = np.array([[0.05, -0.02], [-0.04, 0.03], [0.01, 0.06]])
    rng = np.random.default_rng(4)
    pairs = [{"code": c, "d": 2 * h * (g0 * r + om) + rng.normal(0, 0.3, 2), "rho": r, "h_mu": h, "h_sd": 0.0,
              "sigma": [0.6, 0.6], "sigma_g": [0.4, 0.4]} for c, r in zip("ABC", rho)]
    fit = D.fit_rotation(pairs, 0.0, FLAGS, refine_h=False)
    comps = fit["g"]["components"]
    best = comps[0]
    assert best["rank"] == 2
    # rebuild χ²(g) directly: weighted least squares over ω at fixed g and signs, σ = sigma_g
    gs = np.array([[0.1, 0.9], [0.5, 0.5], [0.9, 0.2]])
    k = int(np.argmax([c_["log_weight"] for c_ in comps]))
    ref = D.component_chi2(comps[k], gs)
    S = None
    for signs in __import__("itertools").product((1.0, -1.0), repeat=3):
        chi = []
        for gg in gs:
            A = np.concatenate([2 * h * s * np.eye(2) for s in signs])
            y = np.concatenate([np.asarray(p_["d"]) - 2 * h * s * gg * np.asarray(p_["rho"]) for p_, s in
                                zip(pairs, signs)])
            w = 1 / 0.4
            om_hat = np.linalg.lstsq(A * w, y * w, rcond=None)[0]
            chi.append(float((((y - A @ om_hat) * w) ** 2).sum()))
        chi = np.array(chi)
        if np.allclose(chi - chi.min(), ref - ref.min(), atol=1e-6):
            S = signs
    assert S is not None


def test_rank_one_images_together_determine_g():
    """Два знімки, кожен — лише одна комбінація g (лінійне обмеження): g_x + g_y = 1,2 і g_x − g_y = 0,6 — разом
    g = (0,9; 0,3).  Відкинути їх (як у 0.5.0) — втратити все."""
    def rank1(n_vec, value, sigma):
        n_ = np.asarray(n_vec, float)
        H = np.outer(n_, n_) / sigma ** 2
        return {"components": [{"H": H.tolist(), "b": (n_ * value / sigma ** 2).tolist(), "chi2_min": 0.0,
                                "log_weight": 0.0, "rank": 1}], "d_ref_mm": 1440.0}
    res = D.combine_g([rank1([1, 1], 1.2, 0.05), rank1([1, -1], 0.6, 0.05)], d_device_mm=1440.0, d_known=True)
    assert res["value"] == pytest.approx([0.9, 0.3], abs=0.01) and res["determined"] == [True, True]
    one = D.combine_g([rank1([1, 1], 1.2, 0.05)], d_device_mm=1440.0, d_known=True)
    assert one["determined"] == [False, False]                   # one constraint alone: neither axis on its own


def test_correlation_of_full_rank_images_is_used():
    """Еліпси двох знімків видовжені в різних напрямках і перетинаються в (0,5; 0,5), а їхні центри зсунуті вздовж
    довгих осей: добуток по обох осях разом дає (0,5; 0,5); правило І5 «1/SE² окремо по осях» дало б (0,8; 0,5)."""
    def gauss(mean, long_dir, s_long, s_short):
        u = np.asarray(long_dir, float) / np.linalg.norm(long_dir)
        v = np.array([-u[1], u[0]])
        C = s_long ** 2 * np.outer(u, u) + s_short ** 2 * np.outer(v, v)
        Hi = np.linalg.inv(C)
        return {"components": [{"H": Hi.tolist(), "b": (Hi @ np.asarray(mean, float)).tolist(), "chi2_min": 0.0,
                                "log_weight": 0.0, "rank": 2}], "d_ref_mm": 1440.0}
    a = gauss([0.8, 0.8], [1, 1], 0.6, 0.02)
    b = gauss([0.8, 0.2], [1, -1], 0.6, 0.02)
    res = D.combine_g([a, b], d_device_mm=1440.0, d_known=True)
    assert res["value"] == pytest.approx([0.5, 0.5], abs=0.02)
    sx = [math.sqrt(np.linalg.inv(np.asarray(e["components"][0]["H"]))[0, 0]) for e in (a, b)]
    per_axis = (0.8 / sx[0] ** 2 + 0.8 / sx[1] ** 2) / (1 / sx[0] ** 2 + 1 / sx[1] ** 2)
    assert per_axis == pytest.approx(0.8) and abs(res["value"][0] - per_axis) > 0.2


def test_device_posterior_is_the_product_with_one_uniform_prior():
    """Пряма перевірка: середнє апостеріорного = ∫ g Π_i Σ_k exp(lw − χ²/2) dg / ∫ … на густій сітці; ваги компонент —
    за фіксованого g (вузька й широка компоненти з однаковим χ²_min важать за своєю висотою, а не площею)."""
    narrow = {"H": [[400.0, 0.0], [0.0, 400.0]], "b": [360.0, 160.0], "chi2_min": 0.0, "log_weight": 0.0, "rank": 2}
    broad = {"H": [[4.0, 0.0], [0.0, 4.0]], "b": [0.8, 3.2], "chi2_min": 0.0, "log_weight": 0.0, "rank": 2}
    imgs = [{"components": [narrow, broad], "d_ref_mm": 1440.0}, {"components": [broad], "d_ref_mm": 1440.0}]
    res = D.combine_g(imgs, d_device_mm=1440.0, d_known=True)
    t = np.linspace(0, 1, 801)
    gg = np.stack(np.meshgrid(t, t, indexing="ij"), -1).reshape(-1, 2)
    L = (np.exp(-0.5 * D.component_chi2(narrow, gg)) + np.exp(-0.5 * D.component_chi2(broad, gg))) * \
        np.exp(-0.5 * D.component_chi2(broad, gg))
    mean = (L[:, None] * gg).sum(0) / L.sum()
    assert res["mean"] == pytest.approx(list(mean), abs=2e-3)


def test_one_d_for_the_device_and_its_uncertainty_once():
    """g бачить лише g/D: знімок з D = 1500 і ĝ = 0,96 — те саме, що знімок з D = 1440 і ĝ = 0,9216; невідоме D —
    множник на результат один раз (1355…1524 / 1440), а не σ кожного знімка."""
    def img(gx, gy, d_ref):
        return {"components": [{"H": [[100.0, 0.0], [0.0, 100.0]], "b": [100.0 * gx, 100.0 * gy], "chi2_min": 0.0,
                                "log_weight": 0.0, "rank": 2}], "d_ref_mm": d_ref}
    a = D.combine_g([img(0.96, 0.5, 1500.0)], d_device_mm=1440.0, d_known=True)
    b = D.combine_g([img(0.96 * 1440 / 1500, 0.5 * 1440 / 1500, 1440.0)], d_device_mm=1440.0, d_known=True)
    assert a["value"] == pytest.approx(b["value"], abs=2e-3) and a["value"][0] == pytest.approx(0.9216, abs=2e-3)
    unk = D.combine_g([img(0.6, 0.5, 1440.0)] * 50, d_device_mm=1440.0, d_known=False, d_range_mm=[1355.0, 1524.0])
    assert unk["d_factor_range"] == pytest.approx([1355 / 1440, 1524 / 1440])
    sd_d = (1524 - 1355) / math.sqrt(12) / 1440
    assert unk["se_total"][0] == pytest.approx(math.hypot(unk["sd"][0], unk["mean"][0] * sd_d), rel=1e-9)
    assert unk["se_total"][0] > 1.5 * unk["sd"][0]                 # with 50 images D dominates — it does not shrink
    assert unk["value_range_d"][0] == pytest.approx([0.6 * 1355 / 1440, 0.6 * 1524 / 1440], abs=0.01)


def test_sigma_without_d_for_the_likelihood_of_g(cfg, typical):
    """σ пар для правдоподібності g — без невизначеності D (D одне на апарат); для самої ротації — як і було."""
    seen = {}
    orig = D.fit_rotation

    def spy(pairs, *a, **k):
        seen["pairs"] = pairs
        return orig(pairs, *a, **k)
    D.fit_rotation = spy
    try:
        doc = _two_pairs(cfg, typical, ("Go", "Or", "Po"))
        doc["scale"].pop("source_to_midsagittal_mm", None)              # D unknown
        measure_case(doc, cfg, sigma_mm=0.5)
        unknown = [(np.asarray(p["sigma"]), np.asarray(p["sigma_g"])) for p in seen["pairs"]]
        measure_case(_two_pairs(cfg, typical, ("Go", "Or", "Po")), cfg, sigma_mm=0.5)
        known = [(np.asarray(p["sigma"]), np.asarray(p["sigma_g"])) for p in seen["pairs"]]
    finally:
        D.fit_rotation = orig
    assert all(np.all(sg <= s + 1e-12) for s, sg in unknown) and any(np.any(sg < s - 1e-6) for s, sg in unknown)
    assert all(np.allclose(s, sg) for s, sg in known)


def test_device_g_from_real_images_with_one_d(cfg, tmp_path, capsys):
    from dentalceph.cli import main
    from dentalceph.phantoms import random_tracing

    rng = np.random.default_rng(31)
    files = []
    for i in range(12):
        t = random_tracing(rng)
        tot, beta = rng.uniform(1, 6), rng.uniform(0, 2 * math.pi)
        pairs = bilateral_pairs(t, cfg.geometry, tot * math.cos(beta), tot * math.sin(beta), g=(1.0, 0.0),
                                codes=["Po", "Or", "Go", "U6"])
        out = measure_case(tracing_to_input(t, pairs=pairs, case_id=f"DG{i:02d}"), cfg)
        p = tmp_path / f"d{i}.json"
        p.write_text(json.dumps(out))
        files.append(str(p))
    assert main(["device-g", *files]) == 0
    txt = capsys.readouterr().out
    res = json.loads(txt[:txt.rindex("}") + 1])
    assert res["method"] == "grid_product" and res["n"] == 12 and res["d_device_mm"] == 1440.0
    assert res["value"] == pytest.approx([1.0, 0.0], abs=0.06)
    assert res["d_factor_range"] is not None and "невідоме" in txt
    assert main(["device-g", *files, "--source-distance-mm", "1500"]) == 0
    txt = capsys.readouterr().out
    res2 = json.loads(txt[:txt.rindex("}") + 1])
    assert res2["d_known"] and res2["d_factor_range"] is None and res2["d_device_mm"] == 1500.0


# ---------------------------------------------------------------------------- review of К: pinned by tests
def test_deterministic_side_with_rp_of_the_other_side(cfg_reject, typical):
    """К4 у детермінованому виводі (огляд К, M3): RP «іншого боку» і бік Ar, визначений межею Ba, — зсув середини Ar і
    середина RP збігаються з ручним розрахунком: u — від Ar до RP, перенесеного на бік Ar (RP + 2s·w_RP), RP — на
    протилежний бік (RP + s·w_RP)."""
    cfg = cfg_reject                     # (the side by the К1 rule: one side possible — the geometry of К4 checked)
    near = dict(typical)
    near["Ba"] = typical["Ar"] + 0.5 * (typical["Ba"] - typical["Ar"])
    out = measure_case(_single_ar_doc(cfg, near, 4.5, same_contour=False), cfg, sigma_mm=0.5)
    ar, rp, rot = out["doubling"]["Ar"], out["doubling"]["RP"], out["rotation"]
    assert ar["ramus_direction_of"] == "other_side_contour_moved" and len(ar["sides_possible"]) == 1
    alpha = out["orientation"]["horizontal_inclination_deg"]
    c = np.asarray(rot["projection"]["central_ray_point"]["mm"])
    pts = {k: np.asarray(v["mm"]) for k, v in out["landmarks"].items()}
    g_used, om = rot["g_used"]["value"], rot["omega"]
    w_ar = D.predicted(ar["h_mm"], pts["Ar"] - c, 1440.0, g_used, om, alpha) / 2.0
    w_rp = D.predicted(rp["h_mm"], pts["RP"] - c, 1440.0, g_used, om, alpha) / 2.0
    s = 1.0 if ar["sides_possible"] == ["+"] else -1.0
    u = P.unit(pts["RP"] + 2.0 * s * w_rp - pts["Ar"])
    expect = B.ar_crossing_shift(w_ar, pts["Ar"], P.unit(pts["Ba"] - pts["Ar"]), np.array(s), u=u)
    assert ar["midpoint_shift_mm"] == pytest.approx(list(expect), abs=1e-9)
    rp_mid = np.asarray(rp["midpoint_estimate"]["mm"]) - pts["RP"]
    assert rp_mid == pytest.approx(list(s * w_rp), abs=1e-9)                     # the opposite side: −(−s)·w_RP


def test_drawn_directions_come_from_the_drawn_points(typical):
    """Огляд К (M14): u, v і межа Ba в кожній вибірці — з точок вибірки: зсув дорівнює формулі з напрямками саме цих
    точок, а не знайдених."""
    proj = B.Projection(("fixed", np.array([1.0, 1.0])), np.array([1.0, 1.0]), "input", ("fixed", 1440.0), 1440.0,
                        "input", typical["Po"] + np.array([2.3, -10.3]), np.zeros((2, 2)), "input", 0.0, "FH")
    e = typical["Ba"] - typical["Ar"]
    lim = {"e": e / np.linalg.norm(e), "L": float(np.linalg.norm(e)), "code": "Ba"}
    ar = {"u": P.unit(typical["RP"] - typical["Ar"]), "v": P.unit(e), "rp_mid": None, "rp_code": None, "limit": lim,
          "u_code": "RP", "u_point": typical["RP"], "v_code": "Ba", "v_point": typical["Ba"], "min_angle_deg": 20.0}
    mix = B.Mixture({"Ar": {"found": typical["Ar"], "h": (52.9, 0.0), "asym_sd": None, "ar": ar}}, proj, 1.0)
    n = 50
    rng = np.random.default_rng(3)
    samples = {c: np.asarray(typical[c], float) + rng.normal(0.0, 1.5, (n, 2)) for c in ("Ar", "RP", "Ba")}
    om = np.tile([math.sin(math.radians(4.0)), 0.0], (n, 1))
    sh = mix.displacements(np.random.default_rng(4), n, om, samples=samples)["Ar"]
    half = D.predicted(52.9, typical["Ar"] - proj.center, 1440.0, [1.0, 1.0], om[0], 0.0) / 2.0
    for i in range(n):
        u_i = P.unit(samples["RP"][i] - samples["Ar"][i])
        v_i = P.unit(samples["Ba"][i] - samples["Ar"][i])
        cands = [B.ar_crossing_shift(half, samples["Ar"][i], v_i, np.array(sd), u=u_i) for sd in (1.0, -1.0)]
        assert min(np.linalg.norm(sh[i] - c_) for c_ in cands) < 1e-9
    to_ba = samples["Ba"] - samples["Ar"]
    L = np.linalg.norm(to_ba, axis=1)
    expect = np.einsum("ni,ni->n", 2.0 * sh, to_ba / L[:, None]) > L
    assert np.array_equal(mix.stats["Ar"]["beyond"], expect)


def test_ill_conditioned_draws_are_rejected_and_shifts_stay_bounded(cfg, typical):
    """Огляд К (S1): знайдений Ar за 1–3 мм від Ba — v з двох зашумлених точок; вибірки, де гілка й основа майже
    паралельні (кут < 20° у самій вибірці), відкинуто цілком — зсуви обмежені (≤ |w| / sin 20°), інтервал скінченний."""
    near = dict(typical)
    near["Ba"] = typical["Ar"] + 0.08 * (typical["Ba"] - typical["Ar"])       # ≈ 0.9 mm
    out = measure_case(_single_ar_doc(cfg, near, 4.0), cfg, sigma_mm=0.5, samples=2000)
    rd = out["uncertainty"]["weighted_draws"]["Ar"]
    assert rd["ill_conditioned_share"] > 0.02 and rd["ess"] >= 2000 and rd["replenished"]
    ci = out["measurements"]["N_S_Ar"]["uncertainty"]["ci95"]
    assert ci[1] - ci[0] < 30.0                                    # (before the fix: [108.9, 159.5])
    assert out["doubling"]["Ar"]["ill_conditioned_share"] == pytest.approx(rd["ill_conditioned_share"])


def test_safeguard_by_psi_alone_and_the_whole_level_for_comparison(cfg, typical, config_copy):
    """Л1 (замість огляду К, M2): запобіжник — за рівнем ψ: значний нахил φ при незначній ψ Ar з одним контуром не
    ховає (нахил майже не зсуває Ar уздовж основи; у групі φ ≥ 5°, ψ < 5° зміщення не більше, ніж без нахилу);
    not_determined — за рівнем ротації загалом, як у 0.6.0 (порівняння)."""
    from dentalceph.config import load_config

    assert cfg.geometry["ar_shift"]["single_contour_at_significant_rotation"] == "not_determined_psi"
    pairs = bilateral_pairs(typical, cfg.geometry, 1.0, 6.5, codes=["Po", "Or", "Co"])
    single = {c: "single" for c, d in cfg.landmarks.items() if d.get("bilateral") and c not in pairs}
    doc = tracing_to_input(typical, pairs=pairs, contours=single, projection_g=[1.0, 1.0],
                           source_to_midsagittal_mm=1440.0)
    out = measure_case(doc, cfg, sigma_mm=0.5)
    rot = out["rotation"]
    assert rot["level_psi"] != "significant" and rot["level"] == "significant"
    assert out["measurements"]["N_S_Ar"]["status"] == "ok"
    config_copy.edit("geometry.yaml",
                     lambda d: d["ar_shift"].update(single_contour_at_significant_rotation="not_determined"))
    whole = measure_case(doc, load_config(config_copy.root), sigma_mm=0.5)
    assert whole["measurements"]["N_S_Ar"]["hidden_reason"] == "Ar:single_contour_significant_rotation"


def test_component_weights_are_at_a_fixed_g_and_chi2_keeps_the_h_prior():
    """Огляд К (M4, M5): з фіксованими h інформація про ω (|F|) від сторін не залежить — усі комбінації важать однаково
    (апостеріорні ваги відрізнялися б на χ²_u і |H|); з уточненням h мінімум χ² найкращої комбінації (g усередині 0…1)
    — це χ² самої підгонки, разом з апріорним h."""
    h = 50.0
    om = np.array([math.sin(math.radians(3.0)), math.sin(math.radians(1.5))])
    g0 = np.array([0.6, 0.4])
    rho = np.array([[0.05, -0.02], [-0.04, 0.03], [0.01, 0.06]])
    rng = np.random.default_rng(8)
    pairs = [{"code": c, "d": 2 * h * (g0 * r + om) + rng.normal(0, 0.2, 2), "rho": r, "h_mu": h, "h_sd": 0.0,
              "sigma": [0.3, 0.3]} for c, r in zip("ABC", rho)]
    fixed = D.fit_rotation(pairs, 0.0, FLAGS, refine_h=False)
    assert all(c_["log_weight"] == pytest.approx(0.0, abs=1e-9) for c_ in fixed["g"]["components"])
    refined = D.fit_rotation([{**p_, "h_sd": 3.0, "h_mu": 52.0} for p_ in pairs], 0.0, FLAGS, refine_h=True)
    best = min(c_["chi2_min"] for c_ in refined["g"]["components"])
    assert best == pytest.approx(refined["objective"], abs=1e-6)


def test_device_g_interval_holds_an_edge_value():
    """Огляд К (M1): g = 1 — звичайне значення (точкове джерело); 95 % інтервал апарата з модою на краю — найкоротший,
    тож межу містить; рівний розподіл — [0,025; 0,975]."""
    def img(gx, gy, se):
        H = np.diag([1 / se ** 2, 1 / se ** 2])
        return {"components": [{"H": H.tolist(), "b": (H @ np.array([gx, gy])).tolist(), "chi2_min": 0.0,
                                "log_weight": 0.0, "rank": 2}], "d_ref_mm": 1440.0}
    for k in (1, 20):
        r = D.combine_g([img(1.0, 0.0, 0.05)] * k, d_device_mm=1440.0, d_known=True)
        (lo_x, hi_x), (lo_y, hi_y) = r["ci95"]
        assert r["value"] == [1.0, 0.0] and hi_x == 1.0 and lo_y == 0.0 and lo_x < 1.0 and hi_y > 0.0
    t = np.linspace(0, 1, 101)
    assert D._shortest_interval(t, np.ones(101)) == pytest.approx([0.025, 0.975], abs=1e-3)
    mid = D._shortest_interval(t, np.exp(-0.5 * ((t - 0.5) / 0.1) ** 2))
    assert mid == pytest.approx([0.5 - 0.196, 0.5 + 0.196], abs=2e-3)
