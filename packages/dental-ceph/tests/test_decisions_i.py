"""Decisions І1–І5 (31.10.2026): what each changed, checked through the code (І1 — in test_decisions_y.py next to
the scale-class rules it changed)."""

import json
import math
from statistics import NormalDist

import numpy as np
import pytest

from dentalceph.geometry import doubling as D

FLAGS = {"possible": 3.0, "significant": 5.0}
PHI = NormalDist().cdf


# ---------------------------------------------------------------------------- І5: g uniform on [0, 1]
def _x_pairs(g_true, omega0, se_g, rho=(0.04, -0.04), h=50.0):
    """Pairs along x only (ρ_y = 0, tilt not estimated, g_y not fitted): exactly determined in (g_x, ω_x), so a
    combination of sides fits with χ² = 0 at its own ĝ, all with one SE (se_g) — χ²(g) = (g − ĝ)²/SE²."""
    a = 2.0 * h
    rho = np.asarray(rho, float)
    sigma = se_g * a * math.sqrt(float(np.sum((rho - rho.mean()) ** 2)))
    return [{"code": c, "d": [a * (g_true * r + omega0), 0.0], "rho": [float(r), 0.0], "h_mu": h, "h_sd": 0.0,
             "sigma": [sigma, sigma]} for c, r in zip("ABC", rho)]


def _xfit(pairs, prior="uniform"):
    return D.fit_rotation(pairs, 0.0, FLAGS, estimate_tilt=False, refine_h=False, g_free=(True, False),
                          g_prior=prior)


@pytest.mark.parametrize("se", [0.2, 0.3, 0.5])
def test_uniform_prior_does_not_pull_g_to_the_middle(se):
    """Справжнє g = 1: рівномірне апріорне дає ĝ = 1; замінник N(0,5; 0,29²) тягне до 0,5 — 0,84 / 0,74 / 0,63 за
    SE 0,2 / 0,3 / 0,5 (числа з рішення І5)."""
    pairs = _x_pairs(1.0, math.sin(math.radians(8.0)), se)
    uni, old = _xfit(pairs), _xfit(pairs, "normal")
    assert uni["g"]["prior"] == "uniform" and old["g"]["prior"] == "normal_stand_in"
    assert uni["g"]["value"][0] == pytest.approx(1.0, abs=1e-9)
    assert uni["g"]["determined"] is True
    assert uni["g"]["unconstrained"]["value"][0] == pytest.approx(1.0, abs=1e-9)
    assert uni["g"]["unconstrained"]["se"][0] == pytest.approx(se, rel=1e-9)
    assert old["g"]["value"][0] == pytest.approx((1 / se ** 2 + 0.5 * 12.0) / (1 / se ** 2 + 12.0), abs=1e-6)
    assert old["g"]["value"][0] == pytest.approx({0.2: 0.84, 0.3: 0.74, 0.5: 0.63}[se], abs=0.0051)
    assert uni["psi_deg"] == pytest.approx(8.0, abs=1e-9)          # ρ̄ = 0: ω does not depend on g here


def test_impossible_g_is_kept_without_the_box_for_accumulation():
    """ĝ = 1,2 (шум біля краю): у звіті — межа 1, для накопичення по апарату — 1,2 зі своєю SE, без обрізання."""
    fit = _xfit(_x_pairs(1.2, math.sin(math.radians(8.0)), 0.1))
    assert fit["g"]["value"][0] == pytest.approx(1.0, abs=1e-12)
    assert fit["g"]["unconstrained"]["value"][0] == pytest.approx(1.2, abs=1e-9)
    assert fit["g"]["unconstrained"]["se"][0] == pytest.approx(0.1, rel=1e-9)
    assert fit["g"]["unconstrained"]["value"][1] is None             # g_y not fitted


@pytest.mark.parametrize("g_true, omega0, penalty", [(1.0, 0.010, -2 * math.log(0.5)),
                                                      (1.2, 0.008, -2 * math.log(PHI(-2.0)))])
def test_evidence_counts_only_the_part_of_g_inside_the_box(g_true, omega0, penalty):
    """Два варіанти сторін з χ² = 0: ĝ = 0,5 (весь у межах) і ĝ = 1 (половина правдоподібності за межею) —
    вага другого менша на Δχ² 1,39; неможливе ĝ = 1,2 — на 7,57 (Φ(−2)).  SE 0,1, як у рішенні."""
    pairs = _x_pairs(g_true, omega0, 0.1, rho=(0.05, -0.03))
    fit = _xfit(pairs)
    by_g = {round(s["g"][0], 6): s for s in fit["solutions"]}
    edge, inner = by_g[1.0], by_g[0.5]
    assert inner["delta_chi2"] == pytest.approx(0.0, abs=1e-9)
    got = -2.0 * math.log(edge["weight"] / inner["weight"])
    exact = penalty + 2.0 * math.log(PHI(5.0) - PHI(-5.0))         # ĝ = 0,5 keeps all but 6·10⁻⁷ inside
    assert got == pytest.approx(exact, abs=2e-3)
    assert got == pytest.approx({1.0: 1.4, 1.2: 7.6}[g_true], abs=0.051)
    # the former stand-in penalises the edge more (it makes the edges 4.5 times less likely than 0.5)
    old = _xfit(pairs, "normal")
    ob = {round(s["g"][0], 2): s for s in old["solutions"]}
    o_inner = min(old["solutions"], key=lambda s: abs(s["g"][0] - 0.5))
    o_edge = max(old["solutions"], key=lambda s: s["g"][0])
    assert ob and -2.0 * math.log(o_edge["weight"] / o_inner["weight"]) > got + 1.0


def test_single_pair_g_not_determined_ranges_over_the_whole_box():
    """Одна пара: g і ω не розділяються — g не визначено (оцінки для накопичення немає), діапазони ψ і φ — за всім
    квадратом [0, 1]² і обома боками; |φ| від 0, бо φ змінює знак усередині (вершини самі цього не показують)."""
    h, rho = 50.0, np.array([0.03, -0.02])
    om0 = np.array([math.sin(math.radians(4.0)), math.sin(math.radians(2.0))])
    d = 2 * h * (rho + om0)                                         # g = (1, 1)
    fit = D.fit_rotation([{"code": "Go", "d": d, "rho": rho, "h_mu": h, "h_sd": 0.0, "sigma": [0.5, 0.5]}],
                         0.0, FLAGS, refine_h=False)
    assert fit["g"]["determined"] is False and fit["g"]["unconstrained"] is None
    assert all(s["plausible"] for s in fit["solutions"]) and len(fit["solutions"]) == 2
    dh = d / (2 * h)
    # side +: ω = d/2h − g⊙ρ; side −: ω = −d/2h − g⊙ρ; g over the corners of the box
    psi = [abs(sd * dh[0] - gx * rho[0]) for sd in (1, -1) for gx in (0, 1)]
    deg = lambda x: math.degrees(math.asin(x))
    assert fit["psi_range_deg"] == pytest.approx([deg(min(psi)), deg(max(psi))], abs=1e-9)
    assert fit["phi_range_deg"] == pytest.approx([0.0, deg(om0[1])], abs=1e-9)
    # reported (З2): the smallest rotation of the flat sets — side +, g = (1, 0)
    assert fit["g"]["value"] == pytest.approx([1.0, 0.0], abs=1e-12)
    assert fit["psi_deg"] == pytest.approx(4.0, abs=1e-9)
    assert fit["phi_deg"] == pytest.approx(deg(dh[1]), abs=1e-9)
    assert fit["ambiguous"] is True


def test_partly_determined_g_ranges_along_its_flat_line(typical):
    """2-D пара + коса пара Ar (одна складова): 3 спостереження на ω (2) і g (2) — g визначається лише в одному
    напрямку.  Тоді g «не визначено», а діапазон — уздовж усього відрізка, де χ² не змінюється (правда g = (1, 1)
    на ньому); кожна його вершина пояснює обидві пари точно."""
    from dentalceph.geometry import primitives as P

    alpha = 0.0
    u = P.unit(typical["Ar"] - typical["Go"])
    v = P.unit(typical["Ba"] - typical["Ar"])
    om = np.array([math.sin(math.radians(4.0)), math.sin(math.radians(2.0))])
    spec = (("Go", 48.8, np.array([10.0, -60.0]), None), ("Ar", 52.9, np.array([-6.0, -1.0]), {"u": u, "v": v}))
    pairs, obs = [], {}
    for code, h, r, ob in spec:
        d = D.predicted(h, r, 1440.0, [1.0, 1.0], om, alpha)
        if ob is not None:
            d = D.oblique_map(u, v) @ d
        obs[code] = (d, h, r, ob)
        # σ small enough that the one direction of g the pairs carry is determined (Δχ² across the box ≥ 4)
        pairs.append({"code": code, "d": d, "rho": r / 1440.0, "h_mu": h, "h_sd": 0.0,
                      "sigma": np.array([0.05, 0.05 if ob is None else math.inf]), **({"oblique": ob} if ob else {})})
    fit = D.fit_rotation(pairs, alpha, FLAGS, refine_h=False)
    assert fit["g"]["determined"] is False and fit["g"]["unconstrained"] is None
    lo, hi = fit["psi_range_deg"]
    assert lo - 1e-6 <= 4.0 <= hi + 1e-6
    plo, phi_hi = fit["phi_range_deg"]
    assert plo - 1e-6 <= 2.0 <= phi_hi + 1e-6
    def exact(p):
        for code, (d, h, r, ob) in obs.items():
            model = D.predicted(h, r, 1440.0, p[2:], p[:2], alpha)
            if ob is not None:
                model = D.oblique_map(u, v) @ model
            if min(np.linalg.norm(d - model), np.linalg.norm(d + model)) > 1e-6:
                return False
        return True

    # the true combination of sides: its flat line holds g = (1, 1), and every vertex explains both pairs exactly
    true_sol = [s for s in fit["solutions"] if s["plausible"]
                and any(np.allclose(p[2:], [1.0, 1.0], atol=1e-6) for p in s["region"])
                and all(exact(p) for p in s["region"])]
    assert len(true_sol) == 1
    region = np.array(true_sol[0]["region"])
    assert len(region) >= 3                                         # the reported point and the two ends
    on_edge = np.any((region[:, 2:] <= 1e-9) | (region[:, 2:] >= 1 - 1e-9), axis=1)
    assert on_edge[1:].all()                                         # the ends lie on the box boundary


def test_combine_g_keeps_g_in_the_box_without_pulling_it_inward():
    """І5 → К5: оцінки без апріорного, що виходять за 0…1 (шум навколо g = 1), не тягнуть g апарата до середини:
    мода добутку правдоподібностей на 0…1 — 1,0; обрізати кожен знімок спершу — зсунути до ≈ 0,88."""
    ests = [{"value": [1.2, 0.1], "se": [0.3, 0.5]}, {"value": [0.9, None], "se": [0.3, None]}, None]
    res = D.combine_g(ests)
    assert res["value"][0] == 1.0 and res["n_axis"] == [2, 1] and res["method"] == "grid_product"
    assert res["value"][1] == pytest.approx(0.1, abs=1e-6)
    rng = np.random.default_rng(5)
    noisy = [{"value": [float(x), None], "se": [0.3, None]} for x in 1.0 + 0.3 * rng.standard_normal(400)]
    assert D.combine_g(noisy)["value"][0] == pytest.approx(1.0, abs=0.02)
    assert np.mean([min(1.0, max(0.0, e["value"][0])) for e in noisy]) < 0.9


def test_device_g_command(tmp_path, capsys):
    from dentalceph.cli import main

    files = []
    for i, (val, se) in enumerate(((1.1, 0.2), (0.95, 0.4))):
        p = tmp_path / f"c{i}.json"
        p.write_text(json.dumps({"rotation": {"g_estimate": {"unconstrained": {"value": [val, None],
                                                                                  "se": [se, None]}}}}))
        files.append(str(p))
    empty = tmp_path / "e.json"
    empty.write_text(json.dumps({"rotation": {"status": "not_estimated"}}))
    assert main(["device-g", *files, str(empty)]) == 0
    out = capsys.readouterr().out
    res = json.loads(out[:out.rindex("}") + 1])
    assert res["value"][0] == 1.0 and res["without_estimate"] == [str(empty)] and res["n_axis"] == [2, 0]
    assert main(["device-g", str(empty)]) == 1


# ---------------------------------------------------------------------------- І2: Ar — validity, not clipping
def _single_ar_doc(cfg, typical, psi, drop=()):
    from dentalceph.phantoms import bilateral_pairs, tracing_to_input

    pts = {k: v for k, v in typical.items() if k not in drop}
    pairs = bilateral_pairs(pts, cfg.geometry, psi, 1.0, codes=["Po", "Or", "Co"])
    single = {c: "single" for c, d in cfg.landmarks.items() if d.get("bilateral") and c in pts and c not in pairs}
    return tracing_to_input(pts, pairs=pairs, contours=single, projection_g=[1.0, 1.0], source_to_midsagittal_mm=1440.0)


AR_MEASURES = ("N_S_Ar", "S_Ar_Go", "Ar_Go_Me")


@pytest.mark.parametrize("psi", [2.0, 4.5])
def test_second_ar_beyond_ba_never_hides_ar(cfg, typical, psi):
    """І2 → К1: один контур Ar — з ψ ≈ 4° і більше понад 5 % вибірок дали б другий Ar далі за Ba; правило «понад 5 % —
    не визначено» скасовано: такі вибірки неможливі й відкинуті цілком, виміри з Ar показано з інтервалами
    (test_decisions_k); сума Бйорка від Ar не залежить."""
    from dentalceph.measure import measure_case

    out = measure_case(_single_ar_doc(cfg, typical, psi), cfg, sigma_mm=0.5, samples=2000)
    ar = out["doubling"]["Ar"]
    assert (ar["beyond_limit_share"] > 0.05) == (psi > 4.0)
    assert ar["limit_point"] == "Ba" and ar["limit_mm"] == pytest.approx(float(np.linalg.norm(typical["Ba"] - typical["Ar"])),
                                                                         rel=1e-6)
    assert not any("shift_unstable" in f for f in out["flags"])
    for mid in AR_MEASURES + ("Bjork_sum",):
        m = out["measurements"][mid]
        assert m["status"] == "ok" and m["uncertainty"]["status"] == "ok"
    assert "ar_shift.second_ar_limit" in {a["parameter"] for a in out["assumptions"]}


def test_impossible_draws_are_not_clipped_to_ba(cfg_reject, typical):
    """ψ = 3°, модель К1 (порівняння, Л2): ~2 % вибірок неможливі — їх відкинуто й замінено (не обрізано до Ba): у
    кожного виміру не менше n вибірок, усі рівноважні."""
    from dentalceph.measure import measure_case

    cfg = cfg_reject
    out = measure_case(_single_ar_doc(cfg, typical, 3.0), cfg, sigma_mm=0.5, samples=2000)
    share = out["doubling"]["Ar"]["beyond_limit_share"]
    assert 0.0 < share <= 0.05
    u = out["measurements"]["N_S_Ar"]["uncertainty"]
    wd = out["uncertainty"]["weighted_draws"]["Ar"]
    assert u["status"] == "ok" and u["n"] == u["n_valid"] == wd["kept"] >= 2000
    assert wd["zero_weight_share"] == pytest.approx(share)


def test_bjork_sum_is_360_plus_sn_to_gome_and_does_not_depend_on_ar(cfg, typical):
    from dentalceph.geometry import primitives as P

    from conftest import values

    base = values(cfg, typical)
    expect = 360.0 + float(P.line_angle(typical["S"], typical["N"], typical["Go"], typical["Me"]))
    assert base["Bjork_sum"] == pytest.approx(expect, abs=1e-9)
    assert base["Bjork_sum"] == pytest.approx(sum(base[m] for m in AR_MEASURES), abs=1e-9)
    for dx, dy in ((-6.0, 2.0), (4.0, -3.0)):
        moved = dict(typical)
        moved["Ar"] = typical["Ar"] + np.array([dx, dy])
        v = values(cfg, moved)
        assert v["Bjork_sum"] == pytest.approx(expect, abs=1e-9)
        assert sum(v[m] for m in AR_MEASURES) == pytest.approx(expect, abs=1e-9)
    assert cfg.measurements["Bjork_sum"].deps == [] or not cfg.measurements["Bjork_sum"].deps


# ---------------------------------------------------------------------------- І3: rotation with the rough scale
def _rough_doc(cfg, typical, psi, phi=2.0, codes=("Po", "Or", "Go", "U6")):
    from dentalceph.phantoms import bilateral_pairs, tracing_to_input

    pairs = bilateral_pairs(typical, cfg.geometry, psi, phi, codes=list(codes))
    doc = tracing_to_input(typical, pairs=pairs)
    doc["scale"] = {"method": "none", "projection_g": [1.0, 1.0], "source_to_midsagittal_mm": 1440.0}
    doc["image"]["pixel_aspect_y_over_x"] = 1.0
    return doc


def test_rotation_is_estimated_with_the_rough_scale(cfg, typical):
    """Без довіреного масштабу ротацію оцінено за грубим (U1 / S–N): ω масштабується на k_true / k̂ (тут робочі
    одиниці — пікселі, 10 на мм), а не відкидається; позначка й повідомлення."""
    from dentalceph.measure import measure_case

    out = measure_case(_rough_doc(cfg, typical, 4.0), cfg, sigma_mm=0.5)
    rot = out["rotation"]
    k_hat = out["uncertainty"]["rough_scale"]["units_per_mm"]
    assert rot["status"] == "ok" and rot["scale"] == "rough" and "rotation_from_rough_scale" in out["flags"]
    assert math.sin(math.radians(rot["psi_deg"])) == pytest.approx(math.sin(math.radians(4.0)) * 10.0 / k_hat, abs=1e-3)
    assert math.sin(math.radians(rot["phi_deg"])) == pytest.approx(math.sin(math.radians(2.0)) * 10.0 / k_hat, abs=1e-3)
    sig = out["uncertainty"]["rough_scale"]["sigma_rel"]
    assert sig == pytest.approx(1.0 / math.sqrt(1 / 0.11 ** 2 + 1 / 0.07 ** 2), rel=1e-9)
    band = 1.96 * sig
    assert rot["scale_range_deg"]["psi"][1] == pytest.approx(rot["psi_range_deg"][1] / (1 - band), rel=1e-12)
    assert rot["scale_range_deg"]["psi"][0] == pytest.approx(rot["psi_range_deg"][0] / (1 + band), rel=1e-12)
    assert any("за грубим" in m for m in out["messages_uk"])
    assert out["doubling"]["Go"]["status"] == "not_determined"          # mm of the doubling stay untrusted


def test_rough_scale_level_like_the_trusted_one(cfg, typical):
    """І3 → К2: ψ̂ ≈ 2,85° — «немає» і з довіреним масштабом, і з грубим (смуга масштабу — лише в діапазоні й
    імовірностях; test_decisions_k)."""
    from dentalceph.measure import measure_case
    from dentalceph.phantoms import bilateral_pairs, tracing_to_input

    k_hat = measure_case(_rough_doc(cfg, typical, 4.0), cfg)["uncertainty"]["rough_scale"]["units_per_mm"]
    psi_true = math.degrees(math.asin(math.sin(math.radians(2.85)) * k_hat / 10.0))
    rough = measure_case(_rough_doc(cfg, typical, psi_true, 0.0), cfg)["rotation"]
    assert rough["psi_deg"] == pytest.approx(2.85, abs=0.05) and rough["level_psi"] == "none"
    assert rough["scale_range_deg"]["psi"][1] > 3.0
    pairs = bilateral_pairs(typical, cfg.geometry, 2.85, 0.0, codes=["Po", "Or", "Go", "U6"])
    trusted = measure_case(tracing_to_input(typical, pairs=pairs, projection_g=[1.0, 1.0],
                                            source_to_midsagittal_mm=1440.0), cfg)["rotation"]
    assert trusted["scale"] == "trusted" and trusted["scale_range_deg"] is None
    assert trusted["psi_deg"] == pytest.approx(2.85, abs=1e-6) and trusted["level_psi"] == "none"


def test_rough_scale_factor_per_draw_scales_the_mm_sigma(cfg, typical):
    """У кожній вибірці — свій k (f ~ N(1, σ)): σ точок, задана в мм, переходить у робочі одиниці за ним (σ, задана з
    точкою в пікселях, — ні); ω спільної підгонки — як ω / f."""
    from dentalceph import bilateral as B
    from dentalceph import uncertainty as U

    proj = B.Projection(("fixed", np.array([1.0, 1.0])), np.array([1.0, 1.0]), "input", ("fixed", 1440.0), 1440.0,
                        "input", typical["Po"] + np.array([2.3, -10.3]), np.zeros((2, 2)), "Po_offset", 0.0, "FH",
                        scale_rel_sd=0.4, center_anchor=typical["Po"])
    n = 40000
    rng = np.random.default_rng(1)
    ps = proj.sample(rng, n)
    assert ps["f"].std() == pytest.approx(0.4, rel=0.03) and np.allclose(ps["c"], typical["Po"] + ps["f"][:, None] *
                                                                          np.array([2.3, -10.3]))
    om = B.OmegaModel([(np.array([0.05, 0.0]), np.zeros((2, 2)))], 0.0, proj=proj).sample(rng, n, ps)
    assert np.allclose(om[:, 0], 0.05 / ps["f"])
    # a distance spreads as σ √(1 + 0.4²) per axis for a σ in mm — and as σ for a σ given in pixels
    pts = {"Sts": typical["Sts"], "Sti": typical["Sts"] + np.array([30.0, 0.0])}        # far apart: ≈ Gaussian
    covs = {"Sts": np.eye(2), "Sti": np.eye(2)}
    base = float(np.linalg.norm(pts["Sts"] - pts["Sti"]))
    res = U.run(cfg, pts, covs, n, 3, ["Interlabial_gap"], proj=proj)["Interlabial_gap"]
    res_px = U.run(cfg, pts, covs, n, 3, ["Interlabial_gap"], proj=proj,
                   sigma_in_pixels={"Sts", "Sti"})["Interlabial_gap"]
    assert base > 1.0
    assert np.std(res) == pytest.approx(math.sqrt(2.0) * math.sqrt(1 + 0.16), rel=0.05)
    assert np.std(res_px) == pytest.approx(math.sqrt(2.0), rel=0.05)


def test_no_rough_scale_no_rotation(cfg, typical):
    """Ні U1, ні S–N — як зараз: ротацію не оцінено (без масштабу)."""
    from dentalceph.measure import measure_case

    doc = _rough_doc(cfg, typical, 4.0)
    for c in ("U1A", "S"):
        del doc["landmarks"][c]
    out = measure_case(doc, cfg, sigma_mm=0.5)
    assert out["rotation"]["status"] == "not_determined" and out["rotation"]["reason"] == "no_scale"


# ---------------------------------------------------------------------------- І4: coincident Ar is not «tilt 0»
def _contours_doc(cfg, typical, contours, psi=0.0, phi=0.0, pairs_codes=()):
    from dentalceph.phantoms import bilateral_pairs, tracing_to_input

    pairs = bilateral_pairs(typical, cfg.geometry, psi, phi, codes=list(pairs_codes)) if pairs_codes else None
    single = {c: "single" for c, d in cfg.landmarks.items() if d.get("bilateral") and c not in (pairs or {})}
    single.update(contours)
    return tracing_to_input(typical, pairs=pairs, contours=single, projection_g=[1.0, 1.0],
                            source_to_midsagittal_mm=1440.0)


def test_coincident_ar_alone_asks_to_check_po_and_co(cfg, typical):
    """Збіг контурів Ar — лише складова впоперек гілки (одне обмеження, нахил вільний): ротацію з нього як з однієї
    пари Ar не оцінено (як зараз) і підказка перевірити Po та Co."""
    from dentalceph.measure import measure_case

    out = measure_case(_contours_doc(cfg, typical, {"Ar": "coincident"}), cfg, sigma_mm=0.5)
    assert out["rotation"]["mc_rotation"] == "lone_ar_pair"
    assert "ar_coincident_check_po_co" in out["flags"]
    msg = next(m for m in out["messages_uk"] if "Контури Ar збігаються" in m)
    assert "Po" in msg and "Co" in msg and "нахил вільний" in msg


def test_coincident_ar_with_coincident_po_is_a_full_pair(cfg, typical):
    """Оливи вставлені: контури Po теж збігаються — повна двовимірна пара; підказки немає, ротацію оцінено."""
    from dentalceph.measure import measure_case

    out = measure_case(_contours_doc(cfg, typical, {"Ar": "coincident", "Po": "coincident"}), cfg, sigma_mm=0.5)
    assert "ar_coincident_check_po_co" not in out["flags"]
    rot = out["rotation"]
    assert rot["status"] == "ok" and "Po" in rot["pairs_used"] and rot["mc_rotation"] in ("joint_fit",
                                                                                          "single_pair_tied")
    assert rot["phi_range_deg"] is not None                         # the tilt is estimated (not set to 0)


def test_coincident_ar_is_one_oblique_constraint_not_psi_zero(typical):
    """І4: coincident Ar means w parallel to the ramus, not w = 0 — for a ramus at 80° to the horizontal ψ ≈ 0.18·φ,
    any tilt.  A coincident Ar (d = 0 along the base) with a Go pair of φ = 4°, ψ = 0.18·φ fits exactly (χ² = 0):
    one linear constraint, as for an Ar pair, not ψ = 0."""
    from dentalceph.geometry import primitives as P

    u = P.rotate(np.array([1.0, 0.0]), 80.0)                          # the ramus, 80° to the horizontal (FH)
    v = P.unit(np.array([-1.0, -0.6]))                                 # the base
    phi = math.radians(4.0)
    om = np.array([math.sin(phi) * u[0] / u[1], math.sin(phi)])      # ω ∥ u: sin ψ = 0.176·sin φ
    assert om[0] / om[1] == pytest.approx(0.176, abs=1e-3)
    r_go = np.array([10.0, -60.0])
    go = {"code": "Go", "d": D.predicted(48.8, r_go, 1440.0, [0.0, 0.0], om, 0.0), "rho": r_go / 1440.0,
          "h_mu": 48.8, "h_sd": 0.0, "sigma": np.array([0.7, 0.7])}
    ar = {"code": "Ar", "d": np.zeros(2), "rho": np.array([-6.0, -1.0]) / 1440.0, "h_mu": 52.9, "h_sd": 0.0,
          "sigma": np.array([0.7, math.inf]), "oblique": {"u": u, "v": v}}
    fit = D.fit_rotation([go, ar], 0.0, FLAGS, g_fixed=[0.0, 0.0], refine_h=False)
    best = min(fit["solutions"], key=lambda s_: s_["delta_chi2"])
    assert best["delta_chi2"] == 0.0 and fit["objective"] == pytest.approx(0.0, abs=1e-12)
    assert fit["phi_deg"] == pytest.approx(4.0, abs=1e-6)
    assert fit["psi_deg"] == pytest.approx(math.degrees(math.asin(om[0])), abs=1e-6) and fit["psi_deg"] > 0.6
