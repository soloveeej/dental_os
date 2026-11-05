"""Decisions Л1–Л6 (01.11.2026): what each changed, checked through the code."""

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


def _single_ar_doc(cfg, pts, psi, codes=("Po", "Or", "Co"), extra=None):
    pairs = bilateral_pairs(pts, cfg.geometry, psi, 1.0, codes=list(codes) + list(extra or [])) if codes else {}
    single = {c: "single" for c, d in cfg.landmarks.items() if d.get("bilateral") and c in pts and c not in pairs}
    return tracing_to_input(pts, pairs=pairs, contours=single, projection_g=[1.0, 1.0], source_to_midsagittal_mm=1440.0)


def _proj(typical):
    return B.Projection(("fixed", np.array([1.0, 1.0])), np.array([1.0, 1.0]), "input", ("fixed", 1440.0), 1440.0,
                        "input", typical["Po"] + np.array([2.3, -10.3]), np.zeros((2, 2)), "input", 0.0, "FH")


def _lim(typical, frac=1.0):
    e = typical["Ba"] - typical["Ar"]
    return {"e": e / np.linalg.norm(e), "L": frac * float(np.linalg.norm(e)), "code": "Ba"}


# ---------------------------------------------------------------------------- Л2: the likelihood of one contour
def test_weight_of_one_contour():
    """Середина за Ba — 0; другий (задній) Ar за Ba, середина ні — 1; обидва Ar на основі — q/2 (видимим може бути
    будь-який з двох); видимий задній — q/2; модель reject (К1) — 0 лише коли другий Ar за Ba."""
    L = 10.0
    toward = np.array([12.0, 7.0, 5.0 + 1e-9, 4.0, -3.0])
    assert list(B.single_ar_weight(toward, L, "likelihood", 0.5)) == [0.0, 1.0, 1.0, 0.25, 0.25]
    assert list(B.single_ar_weight(toward, L, "likelihood", 0.2)) == [0.0, 1.0, 1.0, 0.1, 0.1]
    assert list(B.single_ar_weight(toward, L, "reject")) == [0.0, 0.0, 0.0, 1.0, 1.0]


def test_mixture_weighs_every_draw_and_never_flips_the_side(typical):
    """Вага кожної вибірки — single_ar_weight її зсуву вздовж основи до Ba цієї вибірки; правило 20° — вага 0; бік
    не перемикається (вибірки з другим Ar за Ba тепер важать 1, а не відкинуті)."""
    lim = _lim(typical)
    ar = {"u": P.unit(typical["RP"] - typical["Ar"]), "v": lim["e"], "rp_mid": None, "rp_code": None, "limit": lim,
          "model": "likelihood", "q": 0.5}
    mix = B.Mixture({"Ar": {"found": typical["Ar"], "h": (52.9, 3.1), "asym_sd": np.array([2.0, 2.0]), "ar": ar}},
                    _proj(typical), 1.0)
    n = 20000
    om = np.tile([math.sin(math.radians(5.0)), 0.0], (n, 1))
    sh = mix.displacements(np.random.default_rng(2), n, om)["Ar"]
    st = mix.stats["Ar"]
    toward = sh @ lim["e"]
    assert np.array_equal(st["weight"], B.single_ar_weight(toward, lim["L"], "likelihood", 0.5))
    assert 0.02 < st["beyond"].mean() < 0.5 and np.all(st["weight"][st["beyond"] & ~st["midpoint_beyond"]] == 1.0)
    assert np.all(st["weight"][st["visible_posterior"]] == 0.25)


def test_weighted_run_reaches_the_effective_number_and_returns_the_weights(cfg, typical):
    """uncertainty.run: вибірки з вагою 0 відкинуто, решта — з вагами; раунди — доки (Σw)²/Σw² ≥ n (Л4);
    p видимого заднього контуру — зважена частка."""
    lim = _lim(typical)
    ar = {"u": P.unit(typical["RP"] - typical["Ar"]), "v": lim["e"], "rp_mid": None, "rp_code": None, "limit": lim,
          "model": "likelihood", "q": 0.5}
    proj = _proj(typical)
    mix = B.Mixture({"Ar": {"found": typical["Ar"], "h": (52.9, 3.1), "asym_sd": np.array([2.0, 2.0]), "ar": ar}},
                    proj, 1.0)
    om = B.OmegaModel([(np.array([math.sin(math.radians(6.0)), 0.0]), np.zeros((2, 2)))], 0.0, proj=proj)
    covs = {c: np.eye(2) * 0.25 for c in typical}
    info = {}
    n = 2000
    out = U.run(cfg, dict(typical), covs, n, 11, ["N_S_Ar", "SNA"], mixture=mix, omega=om, info=info)
    w = info["weights"]
    lim_i = info["limited"]["Ar"]
    assert w is not None and set(np.round(np.unique(w), 6)) == {0.25, 1.0} and out["N_S_Ar"].shape == w.shape
    assert U.effective_n(w) == pytest.approx(lim_i["ess"]) and lim_i["ess"] >= n and lim_i["replenished"]
    assert lim_i["rounds"] >= 2 and lim_i["kept"] == w.size
    assert 0.0 < lim_i["p_visible_posterior"] < 0.5            # the far side beyond Ba explains one contour: weight 1
    # equal weights (no limit): one round, exactly the unweighted draws, no weights returned
    mix2 = B.Mixture({"Ar": {**mix.points["Ar"], "ar": {**ar, "limit": None}}}, proj, 1.0)
    info2 = {}
    a = U.run(cfg, dict(typical), covs, 500, 3, ["SNA"], mixture=mix2, omega=om, info=info2)
    b = U.run(cfg, dict(typical), covs, 500, 3, ["SNA"], mixture=mix2, omega=om)
    assert np.array_equal(a["SNA"], b["SNA"]) and info2["weights"] is None and "limited" not in info2


def test_weighted_summary():
    """Зважені процентилі й SD: цілі ваги — те саме, що повторені вибірки; рівні ваги — SD з ddof 1; поріг min_samples
    — на ефективну кількість."""
    rng = np.random.default_rng(5)
    x = rng.normal(0.0, 1.0, 3000)
    k = rng.integers(1, 4, x.size)
    s_w = U.summarize(0.0, x, "angle", 100, weights=k.astype(float))
    s_r = U.summarize(0.0, np.repeat(x, k), "angle", 100)
    assert s_w["ci95"] == pytest.approx(s_r["ci95"], abs=0.02) and s_w["sd"] == pytest.approx(s_r["sd"], rel=0.01)
    s_e = U.summarize(0.0, x, "angle", 100, weights=np.full(x.size, 0.3))
    assert s_e["sd"] == pytest.approx(float(np.std(x, ddof=1)), rel=1e-9) and s_e["n_effective"] == pytest.approx(3000)
    w = np.where(np.arange(x.size) < 10, 1.0, 1e-6)                    # ten draws carry everything
    assert U.summarize(0.0, x, "angle", 100, weights=w)["status"] == "unstable"


def _near(typical, frac):
    near = dict(typical)
    near["Ba"] = typical["Ar"] + frac * (typical["Ba"] - typical["Ar"])
    return near


def test_deterministic_side_by_the_larger_weight(cfg_model, typical):
    """Модель Л2 для детермінованого боку (deterministic_side_weights: model, як у 0.7.0; після М1 — для порівняння):
    Ba близько (≈ 5 мм від Ar), ψ 4,5°: якби видимий був передній, задній Ar лежав би за Ba, а середина — ні: вага
    1 проти q/2 заднього, тож для значень узято передній (К1 бере задній); обидва боки з імовірностями — у JSON."""
    cfg = cfg_model
    pts = _near(typical, 0.5)
    out = measure_case(_single_ar_doc(cfg, pts, 4.5), cfg, sigma_mm=0.5)
    ar = out["doubling"]["Ar"]
    sides = ar["sides"]
    ant, post = sides["visible_anterior"], sides["visible_posterior"]
    assert ant["second_ar_beyond_limit"] and not ant["midpoint_beyond_limit"]
    assert ant["weight"] == 1.0 and post["weight"] == 0.25
    assert ant["probability"] == pytest.approx(1.0 / 1.25) and post["probability"] == pytest.approx(0.25 / 1.25)
    assert ar["visible_contour"] == "anterior" and ar["side_source"] == "likelihood" and "ar_side_from_limit" in out["flags"]
    assert ar["midpoint_shift_mm"] == pytest.approx(ant["midpoint_shift"], abs=1e-12)
    assert float(np.asarray(ar["midpoint_shift_mm"]) @ P.unit(pts["Ba"] - pts["Ar"])) > 0.0     # toward Ba
    moved = dict(pts)
    for c in ("Ar", "RP"):
        moved[c] = pts[c] + (np.asarray(out["doubling"][c]["midpoint_estimate"]["mm"])
                             - np.asarray(out["landmarks"][c]["mm"]))
    v = values(cfg, moved)
    for mid in AR_MEASURES:
        assert out["measurements"][mid]["value"] == pytest.approx(v[mid], abs=1e-6)
    assert 0.0 < ar["p_visible_posterior"] < 0.5
    assert any("вага цього боку 1 проти 0.25" in m for m in out["messages_uk"])
    assert "ar_side_ambiguous" not in out["flags"]                    # the rule is the model: nothing to disagree with


def test_midpoint_beyond_ba_leaves_only_the_posterior_side(cfg_keep, typical):
    """Ba дуже близько (≈ 2 мм): гіпотеза «видимий передній» ставить середину за Ba — вага 0; лишається задній."""
    cfg = cfg_keep
    out = measure_case(_single_ar_doc(cfg, _near(typical, 0.2), 4.5), cfg, sigma_mm=0.5)
    ar = out["doubling"]["Ar"]
    assert ar["sides"]["visible_anterior"]["midpoint_beyond_limit"] and ar["sides"]["visible_anterior"]["weight"] == 0.0
    assert ar["visible_contour"] == "posterior" and ar["sides_possible"] in (["+"], ["-"])
    assert ar["midpoint_beyond_share"] > 0.0


def test_equal_weights_keep_the_found_contour(cfg, typical):
    out = measure_case(_single_ar_doc(cfg, typical, 2.0), cfg, sigma_mm=0.5)
    ar = out["doubling"]["Ar"]
    assert ar["sides"]["visible_anterior"]["weight"] == ar["sides"]["visible_posterior"]["weight"] == 0.25
    assert "visible_contour" not in ar and "midpoint_estimate" not in ar
    assert out["measurements"]["N_S_Ar"]["value"] == pytest.approx(values(cfg, typical)["N_S_Ar"], abs=1e-6)


def test_far_side_beyond_ba_is_taken_by_the_likelihood_and_missed_by_the_rejection(cfg_keep, config_copy):
    """3D-фантоми, де гілка одного боку основу не перетинає (видно один контур): у Монте-Карло правдоподібність тягне
    до «видимий передній» — вибірки, де другий Ar за Ba, пояснюють один контур (вага 1), — а відкидання К1 — до
    «видимий задній» (такі вибірки відкинуто); інтервали правдоподібності накривають правду не рідше.  (Детермінований
    вивід тут часто однаковий: за точкових оцінок передбачене розходження буває трохи менше за |Ar–Ba|, тоді ваги
    рівні — знайдений контур.)"""
    from dentalceph.config import load_config
    from dentalceph.validation import _covered, phantom

    config_copy.edit("geometry.yaml", lambda d: d["ar_shift"].update(single_contour_model="reject",
                                                                     single_contour_at_significant_rotation="keep"))
    cfg_rej = load_config(config_copy.root)
    rows = []
    for seed in range(600):
        ph = phantom(cfg_keep, np.random.default_rng(seed), psi_min_deg=4.5, rot_max_deg=7.0, ar_single=True)
        cr = (ph.ar_image or {}).get("crossings")
        if not cr or sum(c is None for c in cr) != 1:
            continue
        lk = measure_case(ph.doc, cfg_keep, sigma_mm=0.5, samples=600)
        rj = measure_case(ph.doc, cfg_rej, sigma_mm=0.5, samples=600)
        ml, mr = lk["measurements"]["S_Ar_Go"], rj["measurements"]["S_Ar_Go"]
        if ml["value"] is None or mr["value"] is None or (ml["uncertainty"] or {}).get("status") != "ok" \
                or (mr["uncertainty"] or {}).get("status") != "ok":
            continue
        t = ph.truth["S_Ar_Go"]
        rows.append((lk["doubling"]["Ar"]["p_visible_posterior"], rj["doubling"]["Ar"]["p_visible_posterior"],
                     _covered(ml["value"], t, ml["uncertainty"]["ci95"], ml["kind"]),
                     _covered(mr["value"], t, mr["uncertainty"]["ci95"], mr["kind"])))
        if len(rows) >= 6:
            break
    assert len(rows) >= 4
    p_l, p_r, c_l, c_r = (np.array(x) for x in zip(*rows))
    assert np.all(p_r >= 0.5 - 1e-9) and np.all(p_l <= p_r + 1e-9) and np.mean(p_l) < np.mean(p_r) - 0.1
    assert c_l.sum() >= c_r.sum()


def test_model_and_q_are_checked(config_copy):
    from dentalceph.config import check_config, load_config

    config_copy.edit("geometry.yaml", lambda d: d["ar_shift"].update(single_contour_model="flip"))
    assert any("single_contour_model" in p for p in check_config(load_config(config_copy.root, check=False)))
    config_copy.edit("geometry.yaml", lambda d: d["ar_shift"].update(single_contour_model="likelihood",
                                                                     q_second_contour_missed=0.0))
    assert any("q_second_contour_missed" in p for p in check_config(load_config(config_copy.root, check=False)))
    config_copy.edit("geometry.yaml", lambda d: d["ar_shift"].update(q_second_contour_missed=0.5,
                                                                     midpoint_prior="normal"))
    assert any("midpoint_prior" in p and "Л3" in p for p in check_config(load_config(config_copy.root, check=False)))


def test_q_and_the_model_are_reported(cfg, typical):
    ar = measure_case(_single_ar_doc(cfg, typical, 3.0), cfg, sigma_mm=0.5)["doubling"]["Ar"]
    assert ar["side_model"] == "likelihood" and ar["q_second_contour_missed"] == 0.5


# ---------------------------------------------------------------------------- Л4: the effective number
def test_too_few_effective_draws_make_ar_not_determined(cfg_keep, typical, monkeypatch):
    """Ba за ≈ 1 мм від Ar: гіпотеза «видимий передній» майже завжди ставить середину за Ba — половина вибірок з
    вагою 0; з одним раундом ефективна кількість < min_samples (500) → Ar «не визначено», решта — з інтервалами."""
    monkeypatch.setattr(U, "MAX_DRAW_ROUNDS", 1)
    cfg = cfg_keep
    out = measure_case(_single_ar_doc(cfg, _near(typical, 0.08), 4.0), cfg, sigma_mm=0.5, samples=600)
    assert "ar_not_determined:too_few_possible_draws" in out["flags"]
    assert out["measurements"]["N_S_Ar"]["status"] == "hidden_not_determined"
    assert out["measurements"]["SNA"]["uncertainty"]["status"] == "ok"
    assert any("ефективна кількість" in m for m in out["messages_uk"])


# ---------------------------------------------------------------------------- Л1: the safeguard by ψ, the tilt group
def test_tilt_group_of_the_phantom(cfg):
    from dentalceph.validation import phantom

    for seed in range(20):
        ph = phantom(cfg, np.random.default_rng(seed), phi_min_deg=5.0, psi_max_deg=5.0, ar_single=True)
        assert 5.0 <= abs(ph.phi_deg) <= 8.0 and abs(ph.psi_deg) < 5.0
        assert math.hypot(ph.psi_deg, ph.phi_deg) <= 8.0 + 1e-9


def test_generator_q_of_ar(cfg):
    """p_two_ar — лише для Ar і RP: з 1 обидва контури Ar видно завжди (якщо обидва існують і не збігаються)."""
    from dentalceph.validation import phantom

    n_pair = n_single = 0
    for seed in range(40):
        ph = phantom(cfg, np.random.default_rng(seed), p_two_ar=1.0)
        lm = ph.doc["landmarks"]["Ar"]
        cr = ph.ar_image["crossings"]
        if all(c is not None for c in cr) and float(np.linalg.norm(cr[0] - cr[1])) >= 1.0:
            assert lm.get("pair_px") is not None
            n_pair += 1
        elif lm.get("contours") == "single":
            n_single += 1
    assert n_pair > 10


# ---------------------------------------------------------------------------- Л6: the contour of Ar runs into RP / Go
def _marked_doc(cfg, typical, contour, point="RP", psi=4.0):
    doc = _single_ar_doc(cfg, typical, psi, extra=[point])
    doc["landmarks"]["Ar"]["contour_continues_into"] = {"point": point, "contour": contour}
    return doc


@pytest.mark.parametrize("point", ["RP", "Go"])
def test_marked_contour_gives_the_side(cfg_keep, typical, point):
    """Контур Ar переходить у задній / передній контур RP (чи Go) з двома контурами — бік Ar той, на який указує
    зсув позначеного контуру від середини пари за передбаченим подвоєнням там; задній і передній — протилежні боки."""
    cfg = cfg_keep
    outs = {c: measure_case(_marked_doc(cfg, typical, c, point), cfg, sigma_mm=0.5) for c in ("posterior", "anterior")}
    chosen = {}
    for c, out in outs.items():
        ar, rot = out["doubling"]["Ar"], out["rotation"]
        assert ar["side_source"] == "marked" and {k_: ar["side_marked"][k_] for k_ in ("point", "contour")} == \
            {"point": point, "contour": c}
        assert ar["side_marked"]["p_other"] < 0.025          # огляд О: the side of the marked contour is sure here
        assert "ar_side_marked" in out["flags"]
        pair = [np.asarray(x["mm"], float) for x in out["landmarks"][point]["pair"]]
        sel = next(v for v in ar["sides"].values() if v["midpoint_shift"] == pytest.approx(ar["midpoint_shift_mm"]))
        chosen[c] = sel["side"]
        alpha = out["orientation"]["horizontal_inclination_deg"]
        fwd = P.rotate(np.array([1.0, 0.0]), alpha)
        post, ant = sorted(pair, key=lambda q: float(q @ fwd))
        marked = post if c == "posterior" else ant
        mid = (pair[0] + pair[1]) / 2.0
        cpt = np.asarray(rot["projection"]["central_ray_point"]["mm"])
        half = D.predicted(out["doubling"][point]["h_mm"], mid - cpt, 1440.0, rot["g_used"]["value"],
                           rot["omega"], alpha) / 2.0
        assert sel["side"] == ("+" if float(half @ (marked - mid)) >= 0.0 else "-")
    assert chosen["posterior"] != chosen["anterior"]
    # the contour of Ar into the posterior contour of RP — the visible Ar is the posterior one (the same side)
    assert outs["posterior"]["doubling"]["Ar"]["visible_contour"] == "posterior"


def test_marked_side_in_every_draw(typical):
    """Монте-Карло: з позначкою бік Ar у кожній вибірці — той, куди вказує передбачене подвоєння позначеної точки."""
    proj = _proj(typical)
    lim = _lim(typical)
    mid = typical["RP"]
    off = np.array([3.0, 0.0])
    sf = {"code": "RP", "contour": "posterior", "mid": mid, "offset": off, "h": (50.0, 0.0)}
    ar = {"u": P.unit(typical["RP"] - typical["Ar"]), "v": lim["e"], "rp_mid": typical["RP"], "rp_code": None,
          "limit": lim, "model": "likelihood", "q": 0.5, "side_from": sf, "a_dir": True, "min_angle_deg": 20.0}
    mix = B.Mixture({"Ar": {"found": typical["Ar"], "h": (52.9, 0.0), "asym_sd": None, "ar": ar}}, proj, 1.0)
    n = 400
    om = np.tile([math.sin(math.radians(5.0)), 0.0], (n, 1))
    om[n // 2:] *= -1.0                                         # the other rotation: the other side
    sh = mix.displacements(np.random.default_rng(1), n, om)["Ar"]
    half_rp = 50.0 * (np.array([1.0, 1.0]) * (mid - proj.center) / 1440.0 + om)
    s = np.where(half_rp @ off >= 0.0, 1.0, -1.0)
    half_ar = 52.9 * (np.array([1.0, 1.0]) * (typical["Ar"] - proj.center) / 1440.0 + om)
    for i in (0, n - 1):
        expect = B.ar_crossing_shift(half_ar[i], typical["Ar"], lim["e"], np.array(s[i]), rp_mid=typical["RP"])
        assert sh[i] == pytest.approx(expect, abs=1e-9)
    assert s[0] != s[-1]


def test_marked_field_is_checked(cfg, typical):
    doc = _marked_doc(cfg, typical, "posterior")
    doc["landmarks"]["Go"]["contour_continues_into"] = {"point": "RP", "contour": "posterior"}
    with pytest.raises(InputError):
        measure_case(doc, cfg)
    doc = _marked_doc(cfg, typical, "posterior")
    doc["landmarks"]["Ar"]["contour_continues_into"] = {"point": "Po", "contour": "posterior"}
    with pytest.raises(InputError):
        measure_case(doc, cfg)
    doc = _single_ar_doc(cfg, typical, 4.0)                    # RP with ONE contour: the field does not apply
    doc["landmarks"]["Ar"]["contour_continues_into"] = {"point": "RP", "contour": "posterior"}
    out = measure_case(doc, cfg, sigma_mm=0.5)
    assert "contour_continues_into_not_applicable" in out["flags"] and "side_marked" not in out["doubling"]["Ar"]


# ---------------------------------------------------------------------------- Л5: «g of the device determined»
def test_device_g_determined_by_the_width_of_the_interval():
    """«Визначено» — лише позначка: найкоротший 95 % інтервал осі не ширший за device_determined_max_width (0,5);
    для одного широкого знімка — ні, хоча SE з кривизни могла бути ≤ 0,5."""
    comp = {"H": [[30.0, 0.0], [0.0, 30.0]], "b": [30.0, 0.0], "chi2_min": 0.0, "log_weight": 0.0, "rank": 2}
    one = D.combine_g([{"components": [comp]}], d_device_mm=1440.0, d_known=True)
    w = one["ci95_width"]
    assert all(x is not None for x in w) and one["determined_max_width"] == 0.5
    assert one["determined"] == [w[0] <= 0.5, w[1] <= 0.5]
    many = D.combine_g([{"components": [comp]}] * 12, d_device_mm=1440.0, d_known=True)
    assert many["determined"] == [True, True] and max(many["ci95_width"]) < 0.5
    weak = {"H": [[4.0, 0.0], [0.0, 4.0]], "b": [4.0, 0.0], "chi2_min": 0.0, "log_weight": 0.0, "rank": 2}
    w1 = D.combine_g([{"components": [weak]}], d_device_mm=1440.0, d_known=True)
    assert w1["se_curvature"][1] <= 0.5 + 1e-9 and not w1["determined"][1] and w1["ci95_width"][1] > 0.5


# ============================================================================ review of Л (independent agent, 01.11)
def _spy_summarize(monkeypatch):
    seen = []
    orig = U.summarize

    def spy(value, samples, kind, min_valid, weights=None):
        seen.append(weights)
        return orig(value, samples, kind, min_valid, weights=weights)

    monkeypatch.setattr(U, "summarize", spy)
    return seen


def test_review_l_reported_intervals_are_weighted_with_the_q_of_the_config(config_copy, typical, monkeypatch):
    """M3: the weights of the draws reach the reported intervals and SD (not only p), and q comes from the config —
    q = 0,2 gives the weights 0,1 and 1."""
    from dentalceph.config import load_config

    config_copy.edit("geometry.yaml", lambda d: d["ar_shift"].update(single_contour_at_significant_rotation="keep",
                                                                     q_second_contour_missed=0.2))
    cfg = load_config(config_copy.root)
    seen = _spy_summarize(monkeypatch)
    out = measure_case(_single_ar_doc(cfg, _near(typical, 0.6), 4.5), cfg, sigma_mm=0.5, samples=600)
    w = [x for x in seen if x is not None]
    assert w, "the weights never reached the summary"
    vals = set(np.round(np.unique(np.concatenate([np.asarray(x, float) for x in w])), 6))
    assert vals <= {0.1, 1.0} and vals == {0.1, 1.0}
    assert out["measurements"]["N_S_Ar"]["uncertainty"]["n_effective"] < out["measurements"]["N_S_Ar"]["uncertainty"]["n"]


def test_review_l_weights_take_ba_of_every_draw(typical):
    """M3, Л4: the distance and direction to Ba in the weight of a draw are the draw's own (its Ar and Ba with their
    noise) — with either fixed at the found points the weights would differ."""
    lim = _lim(typical)
    ar = {"u": P.unit(typical["RP"] - typical["Ar"]), "v": lim["e"], "rp_mid": None, "rp_code": None, "limit": lim,
          "model": "likelihood", "q": 0.5, "v_code": "Ba", "v_point": typical["Ba"], "a_dir": True,
          "min_angle_deg": 20.0}
    mix = B.Mixture({"Ar": {"found": typical["Ar"], "h": (52.9, 3.1), "asym_sd": np.array([2.0, 2.0]), "ar": ar}},
                    _proj(typical), 1.0)
    n = 4000
    rng = np.random.default_rng(3)
    smp = {"Ar": typical["Ar"] + rng.normal(0.0, 0.5, (n, 2)), "Ba": typical["Ba"] + rng.normal(0.0, 2.0, (n, 2))}
    om = np.tile([math.sin(math.radians(5.0)), 0.0], (n, 1))
    sh = mix.displacements(np.random.default_rng(4), n, om, samples=smp)["Ar"]
    st = mix.stats["Ar"]
    to = smp["Ba"] - smp["Ar"]
    L = np.linalg.norm(to, axis=1)
    e = to / L[:, None]
    ok = ~st["ill_conditioned"]

    def w_of(toward, L_):
        return np.where(ok, B.single_ar_weight(toward, L_, "likelihood", 0.5), 0.0)

    assert np.array_equal(st["weight"], w_of(np.einsum("ni,ni->n", sh, e), L))
    assert np.any(w_of(np.einsum("ni,ni->n", sh, e), lim["L"]) != st["weight"])          # L fixed — differs
    assert np.any(w_of(sh @ lim["e"], L) != st["weight"])                                 # e fixed — differs


def test_review_l_too_few_is_judged_by_the_effective_number(cfg_keep, typical, monkeypatch):
    """M3, Л4: all 600 draws kept (no weight 0), yet with weights 1 and ¼ their effective number is below 500 — Ar
    «not determined» (a check on the kept count would pass it)."""
    monkeypatch.setattr(U, "MAX_DRAW_ROUNDS", 1)
    rec = []
    orig = U.run

    def spy(*a, **k):
        out = orig(*a, **k)
        if (k.get("info") or {}).get("limited"):
            rec.append(dict(k["info"]["limited"]["Ar"]))
        return out

    monkeypatch.setattr(U, "run", spy)
    out = measure_case(_single_ar_doc(cfg_keep, _near(typical, 0.7), 3.0), cfg_keep, sigma_mm=0.5, samples=600)
    assert rec and rec[0]["kept"] >= 500 > rec[0]["ess"]
    assert "ar_not_determined:too_few_possible_draws" in out["flags"]
    assert out["measurements"]["N_S_Ar"]["status"] == "hidden_not_determined"


def test_review_l_q_of_one_is_a_valid_config(config_copy):
    """M3: q = 1 (variant 25: a per-side weight of ½) passes check-config."""
    from dentalceph.config import check_config, load_config

    config_copy.edit("geometry.yaml", lambda d: d["ar_shift"].update(q_second_contour_missed=1.0))
    assert not any("q_second_contour_missed" in p for p in check_config(load_config(config_copy.root, check=False)))
    config_copy.edit("geometry.yaml", lambda d: d["ar_shift"].update(q_second_contour_missed=1.01,
                                                                     deterministic_side_weights="flip"))
    probs = check_config(load_config(config_copy.root, check=False))
    assert any("q_second_contour_missed" in p for p in probs) and any("deterministic_side_weights" in p for p in probs)


def test_review_l_mark_on_a_coincident_or_uncertain_pair_does_not_apply(cfg, typical):
    """M3, m8: the mark speaks of two distinct contours — on «coincide» or an uncertain RP it is not used, with a
    message saying why."""
    doc = _marked_doc(cfg, typical, "posterior")
    doc["landmarks"]["RP"].pop("pair_px")
    doc["landmarks"]["RP"]["contours"] = "coincident"
    out = measure_case(doc, cfg, sigma_mm=0.5)
    assert "contour_continues_into_not_applicable" in out["flags"] and "side_marked" not in out["doubling"]["Ar"]
    assert any("не враховано" in m and "двох контурів" in m for m in out["messages_uk"])
    doc = _marked_doc(cfg, typical, "posterior")
    doc["landmarks"]["RP"]["status"] = "uncertain"
    out = measure_case(doc, cfg, sigma_mm=0.5)
    assert "contour_continues_into_not_applicable" in out["flags"]
    assert "side_marked" not in (out["doubling"].get("Ar") or {})


def test_review_l_mark_on_a_pair_one_above_the_other_is_not_used(cfg_keep, typical):
    """m8: two contours of RP one above the other along FH — «posterior» means nothing there; the mark is not used
    (``continuation_min_fwd_mm``), with a message."""
    cfg = cfg_keep
    pairs = bilateral_pairs(typical, cfg.geometry, 4.0, 1.0, codes=["Po", "Or", "Co"])
    up = P.rotate(np.array([0.0, 1.0]), float(P.incl(typical["Po"], typical["Or"])))
    pairs["RP"] = (typical["RP"] + 1.5 * up, typical["RP"] - 1.5 * up)
    single = {c: "single" for c, d in cfg.landmarks.items() if d.get("bilateral") and c in typical and c not in pairs}
    doc = tracing_to_input(typical, pairs=pairs, contours=single, projection_g=[1.0, 1.0],
                           source_to_midsagittal_mm=1440.0)
    doc["landmarks"]["Ar"]["contour_continues_into"] = {"point": "RP", "contour": "posterior"}
    out = measure_case(doc, cfg, sigma_mm=0.5)
    assert "contour_continues_into_not_applicable" in out["flags"] and "side_marked" not in out["doubling"]["Ar"]
    assert any("не розрізнити" in m for m in out["messages_uk"])
    assert "ar_shift.continuation_min_fwd_mm" in {a["parameter"] for a in out["assumptions"]}


def test_review_l_marked_side_with_the_midpoint_beyond_ba_is_handled_as_unmarked(cfg_keep, cfg, typical):
    """M3, m1, М4: the marked side puts the midpoint of Ar beyond Ba (weight 0, impossible by the model) — a message, and
    Ar is handled as without the mark: here the side whose midpoint stays before Ba (the posterior), and at |ψ| ≥ 5° the
    safeguard hides it again."""
    out = measure_case(_marked_doc(cfg_keep, _near(typical, 0.2), "anterior"), cfg_keep, sigma_mm=0.5)
    ar = out["doubling"]["Ar"]
    assert "contour_continues_into_conflicts_with_limit" in out["flags"] and "side_marked" not in ar
    assert ar["visible_contour"] == "posterior" and ar["side_source"] != "marked"
    assert out["measurements"]["N_S_Ar"]["value"] is not None
    assert any("оброблено як без позначки" in m for m in out["messages_uk"])
    assert not any("паралельні" in m for m in out["messages_uk"])
    out2 = measure_case(_marked_doc(cfg, _near(typical, 0.2), "anterior", psi=6.0), cfg, sigma_mm=0.5)
    assert "contour_continues_into_conflicts_with_limit" in out2["flags"]
    assert "ar_not_determined:single_contour_significant_rotation" in out2["flags"]
    # the mark dropped, so Ar is hidden as unmarked — neither lifted by the mark (М4) nor kept despite it (П1 а; огляд П, m7)
    assert "ar_safeguard_lifted_by_mark" not in out2["flags"] and "ar_safeguard_kept_despite_mark" not in out2["flags"]


def test_review_l_marked_side_uses_g_of_the_draw(typical):
    """M3: the side of a marked contour in a draw comes from that draw's predicted doubling there, g included: without
    rotation (ω = 0) a point source (g = 1) and a scanning axis (g = 0) give opposite sides here."""
    n = 4
    c = np.tile(_proj(typical).center, (n, 1))
    r = typical["RP"] - c[0]
    sf = {"mid": typical["RP"], "offset": -r / np.linalg.norm(r), "h": (50.0, 0.0)}
    args = (np.random.default_rng(0), n)
    rest = (np.full(n, 1440.0), c, np.ones(n), np.zeros((n, 2)))
    assert np.all(B.Mixture._marked_side(sf, *args, np.ones((n, 2)), *rest) == -1.0)
    assert np.all(B.Mixture._marked_side(sf, *args, np.zeros((n, 2)), *rest) == 1.0)


def test_review_l_weighted_quantile_positions():
    """M3: positions — the cumulative weight minus half the weight, over the total (Hazen); equal weights are numpy's
    «hazen»; a weight of 3 against 1 puts the median a quarter of the way."""
    x = np.array([0.0, 1.0, 2.0, 3.0])
    for q in (0.125, 0.2, 0.37, 0.5, 0.81, 0.875):
        assert U.weighted_quantiles(x, np.ones(4), [q])[0] == pytest.approx(float(np.quantile(x, q, method="hazen")))
    assert U.weighted_quantiles(np.array([0.0, 1.0]), np.array([3.0, 1.0]), [0.5])[0] == pytest.approx(0.25)


def test_review_l_weighted_summary_unwraps_line_angles():
    """M3: in the weighted branch too a line angle near ±180° is unwrapped around the value."""
    rng = np.random.default_rng(1)
    x = 179.0 + rng.normal(0.0, 1.0, 2000)
    x = np.where(x > 180.0, x - 360.0, x)
    s = U.summarize(179.0, x, "line_angle", 100, weights=rng.uniform(0.2, 1.0, x.size))
    lo, hi = s["ci95"]
    assert 175.0 < lo < 179.0 < hi < 183.0 and s["sd"] < 2.0


@pytest.mark.parametrize("psi", [3.0, 4.0, 6.0])
def test_review_l_marked_side_puts_ar_on_its_true_midpoint(cfg_keep, typical, psi):
    """M3, M1: an independent check of Л6 — on the module's own model (bilateral_pairs: the first contour is the near
    side) only one contour of Ar is shown and the annotator marks the contour of RP of the same side; the midpoint of
    Ar is then the true Ar (within 0,3 mm; the other side would be |t| ≈ 5–10 mm off), and the probabilities of the
    two sides in ``sides`` follow the mark (1 / 0; огляд О: 1 − p / p of the mark, p < 0.001 here)."""
    cfg = cfg_keep
    allp = bilateral_pairs(typical, cfg.geometry, psi, 1.0, codes=["Po", "Or", "Co", "RP", "Ar"])
    fwd = P.rotate(np.array([1.0, 0.0]), float(P.incl(typical["Po"], typical["Or"])))
    for idx in (0, 1):
        ar_c = np.asarray(allp["Ar"][idx], float)
        rp_c, rp_o = (np.asarray(allp["RP"][i], float) for i in (idx, 1 - idx))
        pts = dict(typical)
        pts["Ar"] = ar_c
        pairs = {c: allp[c] for c in ("Po", "Or", "Co", "RP")}
        single = {c: "single" for c, d in cfg.landmarks.items() if d.get("bilateral") and c in pts and c not in pairs}
        doc = tracing_to_input(pts, pairs=pairs, contours=single, projection_g=[1.0, 1.0],
                               source_to_midsagittal_mm=1440.0)
        lab = "posterior" if float(rp_c @ fwd) < float(rp_o @ fwd) else "anterior"
        doc["landmarks"]["Ar"]["contour_continues_into"] = {"point": "RP", "contour": lab}
        out = measure_case(doc, cfg, sigma_mm=0.5)
        ar = out["doubling"]["Ar"]
        assert ar["side_source"] == "marked" and ar["visible_contour"] == lab
        est = np.asarray(ar["midpoint_estimate"]["mm"]) - np.asarray(out["landmarks"]["Ar"]["mm"])
        assert np.linalg.norm(est - (typical["Ar"] - ar_c)) < 0.3
        probs = {k: v["probability"] for k, v in ar["sides"].items()}
        # огляд О: the mark's own probability (the spread of the separation of RP) — practically 1 / 0 here
        p_o = ar["side_marked"]["p_other"]
        assert p_o < 1e-3 and ar["sides"][f"visible_{lab}"]["marked"] is True
        assert probs[f"visible_{lab}"] == pytest.approx(1.0 - p_o) and sorted(probs.values()) == \
            pytest.approx([p_o, 1.0 - p_o])
        assert (ar["p_visible_posterior"] > 0.95) == (lab == "posterior")


def test_review_l_mark_lifts_the_safeguard(cfg, cfg_mark_lifts, typical):
    """M2 (М4, kept for the comparison: ``mark_lifts_safeguard: true``): the ψ safeguard is there for the choice of the
    side; a usable Л6 mark settles it, so a marked Ar at |ψ| ≥ 5° is shown (flag and message), an unmarked one stays
    hidden.  П1 (а, the default since 0.10.1): the marked one is hidden too — the mark settles the side, not the length
    of the shift — with its own flag and message, and the side the mark names kept for the journal (О2 а)."""
    out0 = measure_case(_single_ar_doc(cfg, typical, 6.0, extra=["RP"]), cfg, sigma_mm=0.5)
    assert "ar_not_determined:single_contour_significant_rotation" in out0["flags"]
    out = measure_case(_marked_doc(cfg_mark_lifts, typical, "posterior", psi=6.0), cfg_mark_lifts, sigma_mm=0.5)
    ar = out["doubling"]["Ar"]
    assert "ar_safeguard_lifted_by_mark" in out["flags"] and ar["side_source"] == "marked"
    assert out["measurements"]["N_S_Ar"]["value"] is not None and ar["p_visible_posterior"] > 0.95
    assert any("бік позначено" in m for m in out["messages_uk"])
    hid = measure_case(_marked_doc(cfg, typical, "posterior", psi=6.0), cfg, sigma_mm=0.5)
    ah = hid["doubling"]["Ar"]
    assert "ar_safeguard_kept_despite_mark" in hid["flags"] and "ar_safeguard_lifted_by_mark" not in hid["flags"]
    assert ah["status"] == "not_determined" and ah["reason"] == "ar_single_contour_significant_rotation"
    assert hid["measurements"]["N_S_Ar"]["value"] is None
    assert ah["side_marked"]["visible_contour"] == "posterior" and ah["side_marked"]["p_other"] < 0.025
    assert any("П1" in m and "приховано, хоча бік позначено" in m for m in hid["messages_uk"])


def test_review_l_class_c_reports_how_the_side_was_chosen(cfg_keep, typical):
    """m2: without a trusted mm the values are moved all the same — the JSON says by what (model, q, the mark, both
    sides with weights and probabilities), only without mm."""
    doc = _marked_doc(cfg_keep, typical, "posterior")
    doc["scale"].pop("imager_pixel_spacing_mm", None)
    out = measure_case(doc, cfg_keep, sigma_mm=0.5)
    ar = out["doubling"]["Ar"]
    assert out["scale"]["source_class"] == "C" and ar.get("mm_hidden")
    assert ar["side_source"] == "marked" and ar["side_model"] == "likelihood" and ar["q_second_contour_missed"] == 0.5
    assert {k_: ar["side_marked"][k_] for k_ in ("point", "contour")} == {"point": "RP", "contour": "posterior"}
    assert ar["side_marked"]["p_other"] < 0.025              # огляд О: a probability, no mm — shown in class C too
    assert set(ar["sides"]) == {"visible_posterior", "visible_anterior"}
    assert all("midpoint_shift" not in v and "weight" in v for v in ar["sides"].values())


def test_review_l_q_is_an_assumption_when_it_weighs(cfg, typical):
    """M5: q (verify) is listed in ``assumptions`` when the likelihood of one contour of Ar took part — not when Ar has
    two contours."""
    out = measure_case(_single_ar_doc(cfg, _near(typical, 0.6), 4.0), cfg, sigma_mm=0.5)
    assert "ar_shift.q_second_contour_missed" in {a["parameter"] for a in out["assumptions"]}
    out2 = measure_case(_single_ar_doc(cfg, typical, 3.0, extra=["Ar", "RP"]), cfg, sigma_mm=0.5)
    assert "ar_shift.q_second_contour_missed" not in {a["parameter"] for a in out2["assumptions"]}


def _s1_case(cfg, typical):
    """The posterior contour of Ar (and RP of the same side) shown, the found Ar between |t|/2 and |t| from Ba."""
    pts = _near(typical, 0.8)
    allp = bilateral_pairs(pts, cfg.geometry, 4.5, 1.0, codes=["Po", "Or", "Co", "RP", "Ar"])
    a0, a1 = (np.asarray(x, float) for x in allp["Ar"])
    ip = 0 if float((a0 - a1) @ P.unit(pts["Ba"] - pts["Ar"])) > 0.0 else 1          # the posterior: nearer Ba
    shown = dict(pts)
    shown["Ar"], shown["RP"] = np.asarray(allp["Ar"][ip], float), np.asarray(allp["RP"][ip], float)
    pairs = {c: allp[c] for c in ("Po", "Or", "Co")}
    single = {c: "single" for c, d in cfg.landmarks.items() if d.get("bilateral") and c in shown and c not in pairs}
    doc = tracing_to_input(shown, pairs=pairs, contours=single, projection_g=[1.0, 1.0],
                           source_to_midsagittal_mm=1440.0)
    return doc, values(cfg, pts)


def test_m1_rule_of_k1_takes_the_posterior_and_flags_the_ambiguity(cfg, cfg_model, typical):
    """S1 → М1: the POSTERIOR contour of Ar is seen and the found Ar lies between |t|/2 and |t| from Ba (both Ar on the
    base). «The anterior is seen» weighs 1 by the model (its other Ar would be beyond Ba) against ¼ — with the uniform
    prior of Л3 the model takes the anterior (S–Ar–Go −16°). The default now is the rule of К1 for the deterministic
    side: the posterior, the truth; the model disagrees — the flag ``ar_side_ambiguous``, the values of the other side
    (``value_if_other_side`` = what the model gives) and the message «бік Ar неоднозначний»; the Monte-Carlo (Л2) is the
    same, its interval holds the truth."""
    doc, truth = _s1_case(cfg, typical)
    out = measure_case(doc, cfg, sigma_mm=0.5)
    ar = out["doubling"]["Ar"]
    assert ar["visible_contour"] == "posterior" and ar["side_source"] == "limit"
    assert ar["sides"]["visible_anterior"]["weight"] == 1.0 and ar["sides"]["visible_posterior"]["weight"] == 0.25
    assert abs(out["measurements"]["S_Ar_Go"]["value"] - truth["S_Ar_Go"]) < 1.0
    assert "ar_side_ambiguous" in out["flags"]
    assert ar["side_ambiguous"] == {"rule": "reject", "model_side": ar["sides"]["visible_anterior"]["side"],
                                    "other_side": ar["sides"]["visible_anterior"]["side"],
                                    "model_prior": "uniform", "other_visible_contour": "anterior"}
    out_m = measure_case(doc, cfg_model, sigma_mm=0.5)
    assert out_m["doubling"]["Ar"]["visible_contour"] == "anterior" and "ar_side_ambiguous" not in out_m["flags"]
    for mid in AR_MEASURES:
        alt = out["measurements"][mid]["value_if_other_side"]
        assert alt == pytest.approx(out_m["measurements"][mid]["value"], abs=1e-6)
        assert ar["values_if_other_side"][mid] == pytest.approx(alt)
    assert out["measurements"]["S_Ar_Go"]["value_if_other_side"] - truth["S_Ar_Go"] < -10.0
    assert "value_if_other_side" not in out["measurements"]["SNA"]
    msg = [m for m in out["messages_uk"] if "неоднозначний" in m]
    assert msg and "за правилом К1 (видно задній контур)" in msg[0] and "якщо видимий контур передній" in msg[0]
    lo, hi = out["measurements"]["S_Ar_Go"]["uncertainty"]["ci95"]
    assert lo < truth["S_Ar_Go"] < hi


def test_m1_no_ambiguity_when_the_rules_agree(cfg, typical):
    """М1: the flag only in the band |t|/2 < x < |t| — with the midpoint of the anterior beyond Ba both exclude it
    (Ba ≈ 2 мм), with Ar far from Ba (no side beyond Ba) neither chooses."""
    for frac, psi in ((0.2, 4.5), (1.0, 2.0)):
        out = measure_case(_single_ar_doc(cfg, _near(typical, frac), psi), cfg, sigma_mm=0.5)
        assert "ar_side_ambiguous" not in out["flags"]
        assert all("value_if_other_side" not in out["measurements"][m] for m in AR_MEASURES)


def test_review_l_posterior_contour_near_ba_is_taken_for_the_anterior(cfg_model, config_copy, typical):
    """S1 — the documented limit of Л2 with the uniform prior of Л3 (question М1): the POSTERIOR contour of Ar is seen
    and the found Ar lies between |t|/2 and |t| from Ba (both Ar on the base). «The anterior is seen» then weighs 1
    (its other Ar would be beyond Ba) against ¼, so the weights of the model take the anterior side and the values are
    off (S–Ar–Go −16°; ψ 4,5° is not «significant», the safeguard does not act). The rule of К1 for the deterministic
    side (the default after М1) takes the posterior and gives the truth; the Monte-Carlo (Л2) is the same in both, its
    interval holds the truth."""
    from dentalceph.config import load_config

    cfg = cfg_model
    pts = _near(typical, 0.8)
    allp = bilateral_pairs(pts, cfg.geometry, 4.5, 1.0, codes=["Po", "Or", "Co", "RP", "Ar"])
    a0, a1 = (np.asarray(x, float) for x in allp["Ar"])
    ip = 0 if float((a0 - a1) @ P.unit(pts["Ba"] - pts["Ar"])) > 0.0 else 1          # the posterior: nearer Ba
    shown = dict(pts)
    shown["Ar"], shown["RP"] = np.asarray(allp["Ar"][ip], float), np.asarray(allp["RP"][ip], float)
    pairs = {c: allp[c] for c in ("Po", "Or", "Co")}
    single = {c: "single" for c, d in cfg.landmarks.items() if d.get("bilateral") and c in shown and c not in pairs}
    doc = tracing_to_input(shown, pairs=pairs, contours=single, projection_g=[1.0, 1.0],
                           source_to_midsagittal_mm=1440.0)
    truth = values(cfg, pts)
    out = measure_case(doc, cfg, sigma_mm=0.5)
    ar = out["doubling"]["Ar"]
    assert ar["visible_contour"] == "anterior" and ar["side_source"] == "likelihood"
    assert ar["sides"]["visible_anterior"]["weight"] == 1.0 and ar["sides"]["visible_posterior"]["weight"] == 0.25
    err = out["measurements"]["S_Ar_Go"]["value"] - truth["S_Ar_Go"]
    config_copy.edit("geometry.yaml", lambda d: d["ar_shift"].update(deterministic_side_weights="reject"))
    out_r = measure_case(doc, load_config(config_copy.root), sigma_mm=0.5)
    assert out_r["doubling"]["Ar"]["visible_contour"] == "posterior" and out_r["doubling"]["Ar"]["side_source"] == "limit"
    err_r = out_r["measurements"]["S_Ar_Go"]["value"] - truth["S_Ar_Go"]
    assert abs(err_r) < 1.0 and err < -10.0
    for o in (out, out_r):
        lo, hi = o["measurements"]["S_Ar_Go"]["uncertainty"]["ci95"]
        assert lo < truth["S_Ar_Go"] < hi
    # the weights of the side reported are the model's (Л2) in both; only the choice differs
    assert out_r["doubling"]["Ar"]["sides"] == ar["sides"]


def test_review_l_coverage_counts_the_side_and_the_rms(cfg, monkeypatch):
    """S1: the coverage tables now say how often the deterministic side was chosen and how often wrongly, and the RMS
    error — the mean error and the coverage do not show a wrong side."""
    from dentalceph import validation as V

    def row(err, true, det, hidden=False):
        return {"total_deg": 2.0, "covered": {"S_Ar_Go": True, "N_S_Ar": True},
                "stats": {"S_Ar_Go": (err, 1.0, 4.0, 0.0), "N_S_Ar": (err / 2.0, 1.0, 4.0, 0.0)}, "withheld": [],
                "regime": "≥ 2 пари", "n_pairs": 3, "coincident": [], "rotation_estimated": True, "psi_est": 2.0,
                "groups": ["ar_single"], "ar_hidden": hidden, "ar_side": {"true": true, "det": det}}

    rows = [row(1.0, "posterior", "posterior"), row(-3.0, "posterior", "anterior"), row(2.0, "anterior", None),
            row(0.0, None, None)]
    monkeypatch.setattr(V, "run_one", lambda a: rows[a[1] % len(rows)])
    res = V.coverage(cfg, n=4, workers=1)
    g = res["by_group"]["ar_single"]
    assert g["side"] == {"side_known": 3, "true_posterior": 2, "side_chosen": 2, "side_wrong": 1}
    assert g["per_measure"]["S_Ar_Go"]["rms_error"] == pytest.approx(math.sqrt((1 + 9 + 4 + 0) / 4.0))
    md = V.group_markdown(cfg, {"1": res})
    assert "2 з 3, хибно 1" in md and "Бік детермінованого виводу" in md
