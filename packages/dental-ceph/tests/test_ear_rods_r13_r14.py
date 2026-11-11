"""Рішення лікаря Р13 і Р14 (етап 2, після кроку 4) і огляд їх коду.

Р13 — з джерел: буває, що в одній оливі кільце, у другій кулька (Planmeca ProMax: ліва — кулька, права — кільце;
патент Trophy US 10,537,298: тримач вирівняний, коли зображення кульки всередині кільця), тож кожна мітка має свою
форму, а розміри порівнюються лише в однакових.
Р14 — (а) з чесним інтервалом: на знімку відношення кроків — з тегів (А1), позначка лишається, а Монте-Карло бере
відношення між тегами й кульками з їхньою σ; для апарата — відношення «кульки / теги», накопичене по знімках
(``dentalceph device-aspect``), лікар з підтвердженням пише в профіль (``scale.pixel_aspect_correction``).
Синтетичні мітки, фантоми й вигадані апарати — жодних даних пацієнтів."""
import copy
import json
import math
from pathlib import Path

import jsonschema
import numpy as np
import pytest
import yaml

from dentalceph import ear_rods as ER
from dentalceph import uncertainty as U
from dentalceph.cli import main
from dentalceph.config import check_config, load_config
from dentalceph.device_aspect import DeviceAspectError, pool, profile_snippet
from dentalceph.devices import apply_profile, check_profile, load_profiles
from dentalceph.measure import frame_from_input, measure_case, validate_input
from dentalceph.validation import _device_series, _rotation_compare, ear_rods_check, phantom

SCHEMA_DIR = Path(__file__).resolve().parents[1] / "src" / "dentalceph" / "schema"
OUT_SCHEMA = json.loads((SCHEMA_DIR / "ceph.schema.json").read_text(encoding="utf-8"))
BAND = (1.08, 1.16)
T975 = {2: 4.303, 4: 2.776}                  # 97,5 % квантилі t Стьюдента — стандартна таблиця


def _ring(c, a, b, n=10, sd=0.0, rng=None, t0=0.3):
    t = t0 + np.arange(n) * 2.0 * math.pi / n
    pts = np.column_stack([c[0] + a * np.cos(t), c[1] + b * np.sin(t)])
    if sd:
        pts = pts + (rng or np.random.default_rng(0)).normal(0.0, sd, pts.shape)
    return pts.tolist()


def _ci(out):
    w = {}
    for k, m in out["measurements"].items():
        ci = (m.get("uncertainty") or {}).get("ci95")
        if ci:
            w[k] = ci
    return w


# ---------------------------------------------------------------- Р13: кільце й кулька

def test_r13_a_ring_and_a_ball():
    """Кільце й кулька: розміри — не той самий предмет, тож ρ немає, і центр подібності теж; промінь — середина центрів
    (коваріація (Σ1 + Σ2) / 4) там, де вони збігаються в межах 1,96 σ (Ж2), а де розійшлися — та сама середина з σ,
    розширеною на половину розходження (Р15); ролі без «ближня / дальня»; критерій US 10,537,298 — центр кульки всередині
    еліпса кільця (поза ним — позначка, промінь той самий); відношення кроків — з однієї кульки, лише з відомим
    однаковим g."""
    rng = np.random.default_rng(3)
    ring, ball = _ring((500, 400), 50, 50, sd=0.2, rng=rng), _ring((500, 400), 15, 15, sd=0.2, rng=rng)
    doc = {"ear_rods": {"shape": None, "marks": [{"shape": "ring", "outline_px": ring},
                                                 {"shape": "ball", "outline_px": ball}]}, "image": {}, "scale": {}}
    er = ER.analyse(doc)
    assert er["shapes"] == ["ring", "ball"] and er["rho"] is None
    assert [m["role"] for m in er["marks"]] == ["unordered", "unordered"]
    assert [m["shape"] for m in er["marks"]] == ["ring", "ball"]
    assert er["central_ray_axes"] == ["middle", "middle"] and er["central_ray_source"] == "ear_rod_mark"
    assert er["central_ray_px"] == pytest.approx([500.0, 400.0], abs=0.3)
    assert "ear_rods_shapes_differ_no_size_ratio" in er["notes"]
    assert er["alignment"]["ball_inside_ring"]
    assert er["alignment"]["ring_semi_axes_px"] == pytest.approx([50.0, 50.0], abs=0.5)
    # the middle — exactly halfway between the two fitted centres, its covariance (Σ1 + Σ2) / 4
    c1, c2 = (np.asarray(m["center_px"], float) for m in er["marks"])
    sd1, sd2 = (np.asarray(m["center_sd_px"], float) for m in er["marks"])
    assert er["central_ray_px"] == pytest.approx(((c1 + c2) / 2.0).tolist(), abs=1e-9)
    assert np.diag(np.asarray(er["central_ray_cov_px"])) == pytest.approx((sd1 ** 2 + sd2 ** 2) / 4.0, rel=1e-6)
    assert er["aspect_y_over_x"] is None and "ear_rod_aspect_needs_both_balls" in er["notes"]
    # the gate: the centres 1 σ apart along x — the middle; 3 σ — the middle with its σ widened by half the divergence
    # along x only (Р15), never the fallback
    s_x = math.sqrt(sd1[0] ** 2 + sd2[0] ** 2)
    for k, expect in ((1.0, "middle"), (3.0, "middle_widened")):
        moved = copy.deepcopy(doc)
        dx = k * s_x - (c2[0] - c1[0])
        moved["ear_rods"]["marks"][1]["outline_px"] = [[x + dx, y] for x, y in ball]
        e2 = ER.analyse(moved)
        assert e2["central_ray_axes"] == [expect, "middle"] and "ear_rods_ray_undetermined" not in e2["notes"]
        assert e2["central_ray_px"] == pytest.approx([(c1[0] + c1[0] + k * s_x) / 2.0, (c1[1] + c2[1]) / 2.0], abs=1e-9)
        cov2 = np.asarray(e2["central_ray_cov_px"])
        w = k * s_x / 2.0 if expect == "middle_widened" else 0.0
        assert cov2[0, 0] == pytest.approx((sd1[0] ** 2 + sd2[0] ** 2) / 4.0 + w ** 2, rel=1e-6)
        assert cov2[1, 1] == pytest.approx((sd1[1] ** 2 + sd2[1] ** 2) / 4.0, rel=1e-6)
        assert ("ear_rods_centres_apart_middle_widened" in e2["notes"]) == (expect == "middle_widened")
        assert e2["central_ray_widened_sd_px"] == (None if w == 0.0 else pytest.approx([w, 0.0], abs=1e-9))
    doc["scale"]["projection_g"] = [1.0, 1.0]                     # cone beam: one ball is enough
    er = ER.analyse(doc)
    assert er["aspect_marks"] == 1 and er["aspect_y_over_x"] == pytest.approx(1.0, abs=0.03)
    # the ball's image outside the ring — the patent's sign of a misaligned holder, flagged; the ray is still the
    # middle, its σ along x widened by half the 60 px divergence (a tilt, the likeliest cause, hardly moves the middle)
    out_ = copy.deepcopy(doc)
    out_["ear_rods"]["marks"][1]["outline_px"] = _ring((560, 400), 15, 15, sd=0.2, rng=rng)
    er = ER.analyse(out_)
    assert not er["alignment"]["ball_inside_ring"] and "ear_rods_ball_outside_ring" in er["notes"]
    assert er["central_ray_axes"][0] == "middle_widened" and er["central_ray_px"][0] == pytest.approx(530.0, abs=0.5)
    assert math.sqrt(er["central_ray_cov_px"][0][0]) == pytest.approx(30.0, abs=0.5)
    # an elliptical ring image: inside is judged by its ellipse, not by its mean radius
    for centre, inside in (((555.0, 400.0), True), ((500.0, 445.0), False)):
        el = {"ear_rods": {"shape": None, "marks": [{"shape": "ring", "outline_px": _ring((500, 400), 60, 40, n=12)},
                                                    {"shape": "ball", "outline_px": _ring(centre, 6, 6, n=12)}]},
              "image": {}, "scale": {}}
        assert ER.analyse(el)["alignment"]["ball_inside_ring"] is inside
    # a mark of unknown shape: the sizes cannot be compared, and it gives no aspect either
    unk = {"ear_rods": {"shape": None, "marks": [{"outline_px": _ring((500, 400), 40, 40, sd=0.2, rng=rng)},
                                                 {"outline_px": _ring((500, 400), 44, 44, sd=0.2, rng=rng)}]},
           "image": {}, "scale": {}}
    er = ER.analyse(unk)
    assert er["rho"] is None and "ear_rods_shape_unknown_no_size_ratio" in er["notes"]
    assert er["alignment"] is None
    half = copy.deepcopy(unk)
    half["ear_rods"]["marks"][0]["shape"] = "ball"
    half["scale"]["projection_g"] = [1.0, 1.0]
    assert ER.analyse(half)["aspect_marks"] == 1                   # the ball only, not the mark of unknown shape
    # the block's shape stays the default of both marks: two balls compare their sizes as before
    two = {"ear_rods": {"shape": "ball", "marks": [{"outline_px": _ring((500, 400), 40, 40)},
                                                   {"outline_px": _ring((500, 400), 44, 44)}]}, "image": {}, "scale": {}}
    assert ER.analyse(two)["central_ray_axes"] == ["similarity", "similarity"]
    # two balls of one size along y (g ≈ 0 there) whose centres diverge along y — the widened middle too (Р15); a far
    # ball measurably smaller still contradicts the projection: no ray
    flat = {"ear_rods": {"shape": "ball", "marks": [{"outline_px": _ring((500, 400), 40, 40, sd=0.2, rng=rng)},
                                                    {"outline_px": _ring((500, 410), 44, 40, sd=0.2, rng=rng)}]},
            "image": {}, "scale": {}}
    er = ER.analyse(flat)
    assert er["central_ray_axes"] == ["similarity", "middle_widened"]
    assert er["central_ray_widened_sd_px"][1] == pytest.approx(5.0, abs=0.3) and er["central_ray_px"][1] == pytest.approx(405.0, abs=0.3)
    bad = {"ear_rods": {"shape": "ball", "marks": [{"outline_px": _ring((500, 400), 44, 40, sd=0.2, rng=rng)},
                                                   {"outline_px": _ring((500, 400), 40, 44, sd=0.2, rng=rng)}]},
           "image": {}, "scale": {}}
    er = ER.analyse(bad)
    assert er["central_ray_px"] is None and {"ear_rods_sizes_inconsistent", "ear_rods_ray_undetermined"} <= set(er["notes"])


def test_r13_measure_with_a_ring_and_a_ball(cfg):
    """Фантом з кільцем і кулькою (сторони навмання): вихід проходить схему 1.14, промінь — середина центрів (вісь олив на
    промені), позначки й повідомлення; файл точок з формою кожної мітки проходить схему входу."""
    ph = phantom(cfg, np.random.default_rng(12), ear_rods={"shape": "ring_ball", "edge_sd_px": 0.2, "n_points": 12})
    validate_input(ph.doc)
    assert {m["shape"] for m in ph.doc["ear_rods"]["marks"]} == {"ring", "ball"}
    out = measure_case(ph.doc, cfg, sigma_mm=0.5, samples=600)
    jsonschema.validate(out, OUT_SCHEMA)
    assert out["schema_version"] == "1.15"
    blk = out["ear_rods"]
    assert blk["shapes"] and set(blk["shapes"]) == {"ring", "ball"} and blk["alignment"]["ball_inside_ring"]
    assert blk["central_ray_axes"] == ["middle", "middle"] and blk["central_ray_used"]
    size = {m["shape"]: sum(m["diameter_px"]) for m in blk["marks"]}
    assert size["ring"] / size["ball"] == pytest.approx(10.0 / 6.0, rel=0.05)    # 10 mm ring, 6 mm ball (phantom)
    assert any("кільце й кулька" in m for m in out["messages_uk"])
    bad = copy.deepcopy(ph.doc)
    bad["ear_rods"]["marks"][0]["shape"] = "cube"
    with pytest.raises(Exception):
        validate_input(bad)


# ---------------------------------------------------------------- Р15: центри розійшлися, розмірів не порівняти

def test_r15_a_tilted_rod_axis_and_the_widened_middle(cfg):
    """Р15: вісь олив, нахилена навколо своєї середини (фантом, ``tilt_sd_deg``), розводить центри кільця й кульки на
    ≈ 2·70 мм·tg α·M, а середина лишається біля променя; модуль бере середину з σ, розширеною на половину розходження,
    — правда всередині 95 % еліпса; звіт, повідомлення; від'ємний нахил фантома команда відкидає."""
    ph = phantom(cfg, np.random.default_rng(21), ear_rods={"shape": "ring_ball", "edge_sd_px": 0.2, "n_points": 12,
                                                          "tilt_sd_deg": 2.0})
    tr = ph.ear_rods
    assert max(abs(a) for a in tr["tilt_deg"]) > 0.5 and tr["delta_mm"] == [0.0, 0.0]
    er = ER.analyse(ph.doc, cfg)
    assert "middle_widened" in er["central_ray_axes"] and "ear_rods_centres_apart_middle_widened" in er["notes"]
    frame, _ = frame_from_input(ph.doc, cfg)
    truth = frame.to_model(np.asarray(tr["center_px"], float))
    c = frame.to_model(np.asarray(er["central_ray_px"], float))
    cv = ER.model_cov(frame, er["central_ray_cov_px"])
    d = c - truth
    assert float(d @ np.linalg.solve(cv, d)) <= ER.CHI2_2_95
    c1, c2 = (frame.to_model(np.asarray(m["center_px"], float)) for m in er["marks"])
    assert np.linalg.norm(d) < 0.1 * np.linalg.norm(c1 - c2)          # a tilt hardly moves the middle
    out = measure_case(ph.doc, cfg, sigma_mm=0.5, samples=600)
    jsonschema.validate(out, OUT_SCHEMA)
    assert out["ear_rods"]["central_ray_used"] and out["ear_rods"]["central_ray_widened_sd_px"] is not None
    assert any("розширено на половину розходження" in m for m in out["messages_uk"])
    straight = phantom(cfg, np.random.default_rng(21), ear_rods={"shape": "ring_ball", "edge_sd_px": 0.2,
                                                                "n_points": 12})
    assert straight.ear_rods["tilt_deg"] == [0.0, 0.0]
    assert main(["ear-rods-check", "--n", "1", "--tilt-sd-deg", "-1"]) == 2


def test_r15_the_device_offset_moves_the_ray_not_the_head(cfg):
    """Р15, фантом: апарат, чия вісь олив поза променем на δ, — це промінь поза оливами й анатомією (голова сидить на
    оливах; Po + зсув, що шукає оливи з анатомії, хибить на той самий δ). Той самий фантом без зсуву має ту саму анатомію,
    ротацію, g і D (δ — з окремого потоку), а його промінь — там, де оливи фантома зі зсувом; шум — той самий, доки зсув
    променя не змінить, чи збігаються контури якоїсь пари (≈ 9 % фантомів, огляд Р15); тут — ні, і серединні точки на
    знімку майже не рухаються."""
    for seed in (3, 11):
        p0 = phantom(cfg, np.random.default_rng(seed), ear_rods={"offset_sd_mm": 0.0})
        p5 = phantom(cfg, np.random.default_rng(seed), ear_rods={"offset_sd_mm": 5.0})
        d = np.asarray(p5.ear_rods["delta_mm"], float)
        assert np.linalg.norm(d) > 1.0 and p0.ear_rods["delta_mm"] == [0.0, 0.0]
        assert (p0.psi_deg, p0.phi_deg, p0.g, p0.d_mm, p0.truth) == (p5.psi_deg, p5.phi_deg, p5.g, p5.d_mm, p5.truth)
        assert np.allclose(np.asarray(p5.center) + d, np.asarray(p0.center), atol=1e-9)    # the rods stay, the ray moves
        for code in ("S", "N"):
            assert np.linalg.norm(np.asarray(p5.points_mm[code]) - np.asarray(p0.points_mm[code])) < 0.05


def test_r15_two_marks_of_one_shape_the_gate_and_the_widening():
    """Р15 для двох міток однієї форми без різниці розмірів (моє прочитання рішення): ворота — 1,96 σ різниці центрів
    (не σ середини), середина з σ, розширеною на половину розходження, лише по осі, де центри розійшлися, і лише раз:
    дисперсія середини (Σ1 + Σ2) / 4 + (Δ / 2)²."""
    rng = np.random.default_rng(5)
    a, b = _ring((500, 400), 40, 40, sd=0.2, rng=rng), _ring((500, 400), 40, 40, sd=0.2, rng=rng)
    doc = {"ear_rods": {"shape": "ball", "marks": [{"outline_px": a}, {"outline_px": b}]}, "image": {}, "scale": {}}
    er = ER.analyse(doc)
    assert er["central_ray_axes"] == ["middle", "middle"] and er["central_ray_widened_sd_px"] is None
    c1, c2 = (np.asarray(m["center_px"], float) for m in er["marks"])
    sd1, sd2 = (np.asarray(m["center_sd_px"], float) for m in er["marks"])
    s_x = math.sqrt(sd1[0] ** 2 + sd2[0] ** 2)
    for k, expect in ((1.0, "middle"), (1.5, "middle"), (3.0, "middle_widened")):
        moved = copy.deepcopy(doc)
        dx = k * s_x - (c2[0] - c1[0])
        moved["ear_rods"]["marks"][1]["outline_px"] = [[x + dx, y] for x, y in b]
        e2 = ER.analyse(moved)
        assert e2["central_ray_axes"] == [expect, "middle"] and e2["central_ray_source"] == "ear_rod_mark"
        cov2 = np.asarray(e2["central_ray_cov_px"])
        w = k * s_x / 2.0 if expect == "middle_widened" else 0.0
        assert cov2[0, 0] == pytest.approx((sd1[0] ** 2 + sd2[0] ** 2) / 4.0 + w ** 2, rel=1e-6)
        assert cov2[1, 1] == pytest.approx((sd1[1] ** 2 + sd2[1] ** 2) / 4.0, rel=1e-6)
        assert e2["central_ray_widened_sd_px"] == (None if w == 0.0 else pytest.approx([w, 0.0], abs=1e-9))


def test_r15_review_a_size_ratio_too_small_for_fieller(cfg):
    """Огляд Р15: вісь, де ρ − 1 > rho_min_sigma·σ, але інтервал Філлера необмежений (лише з rho_min_sigma < 1,96), —
    середина центрів з власною позначкою (розміри тут різняться, тож не «не розходяться») і з дисперсією середини, без
    частки центру подібності; з rho_min_sigma 3 (за замовчуванням) такої осі не буває."""
    low = copy.deepcopy(cfg)
    low.geometry.setdefault("ear_rods", {})["rho_min_sigma"] = 1.0
    hit = None
    for seed in range(400):
        rng = np.random.default_rng(seed)
        doc = {"ear_rods": {"shape": "ball", "marks": [{"outline_px": _ring((500, 400), 40, 40, n=8, sd=0.6, rng=rng)},
                                                       {"outline_px": _ring((500, 400), 40.6, 40, n=8, sd=0.6, rng=rng)}]},
               "image": {}, "scale": {}}
        er = ER.analyse(doc, low)
        if er["rho"] is not None and er["rho_sd"][0] < er["rho"][0] - 1.0 <= ER.Z975 * er["rho_sd"][0]:
            hit = (doc, er)
            break
    assert hit is not None
    doc, er = hit
    assert er["central_ray_axes"][0] in ("middle", "middle_widened")
    assert "ear_rods_size_ratio_unbounded_x" in er["notes"] and "ear_rods_no_divergence_x" not in er["notes"]
    sd1, sd2 = (np.asarray(m["center_sd_px"], float) for m in er["marks"])
    w = (er["central_ray_widened_sd_px"] or [0.0, 0.0])[0]
    assert er["central_ray_cov_px"][0][0] == pytest.approx((sd1[0] ** 2 + sd2[0] ** 2) / 4.0 + w ** 2, rel=1e-6)
    assert "ear_rods_size_ratio_unbounded_x" not in ER.analyse(doc, cfg)["notes"]       # the default gate, 3σ
    from dentalceph.measure import EAR_ROD_MESSAGES
    assert {"ear_rods_size_ratio_unbounded_x", "ear_rods_size_ratio_unbounded_y",
            "ear_rod_not_ball_no_aspect"} <= set(EAR_ROD_MESSAGES)


def test_r15_review_the_phantom_check_passes_the_rays_and_the_tilt(cfg, monkeypatch, tmp_path):
    """Огляд Р15, `ear-rods-check`: звітну ротацію порівнюють з променем з міток (``o_er``) проти Po + зсув (``o_po``) у
    цьому порядку, ``dc`` — промінь з міток мінус Po + зсув (не мінус правда); `--tilt-sd-deg` доходить до перевірки."""
    import dentalceph.validation as V
    seen = {}
    real = V._rotation_compare

    def spy(o_er, o_po, phs, dc):
        seen.update(o_er=o_er, o_po=o_po, phs=phs, dc=dc)
        return real(o_er, o_po, phs, dc)
    monkeypatch.setattr(V, "_rotation_compare", spy)
    V.ear_rods_check(cfg, n=1, samples=200)
    o_er, o_po, ph, d = seen["o_er"][0], seen["o_po"][0], seen["phs"][0], seen["dc"][0]
    assert o_er["ear_rods"]["central_ray_used"] and not (o_po.get("ear_rods") or {}).get("central_ray_used")
    frame, _ = frame_from_input(ph.doc, cfg)
    c = frame.to_model(np.asarray(ER.analyse(ph.doc, cfg)["central_ray_px"], float))
    al = math.radians(float(o_po["orientation"]["horizontal_inclination_deg"] or 0.0))
    rot = np.array([[math.cos(al), -math.sin(al)], [math.sin(al), math.cos(al)]])
    cpo = (frame.to_model(np.asarray(ph.doc["landmarks"]["Po"]["px"], float))
           + rot @ np.asarray(cfg.geometry["central_ray"]["offset_mm"], float))
    assert np.allclose(d, c - cpo)
    truth = frame.to_model(np.asarray(ph.ear_rods["center_px"], float))
    assert not np.allclose(d, c - truth)
    out = tmp_path / "t.json"
    assert main(["ear-rods-check", "--n", "1", "--samples", "50", "--tilt-sd-deg", "1", "--json", str(out)]) == 0
    assert json.loads(out.read_text(encoding="utf-8"))["settings"]["tilt_sd_deg"] == 1.0


def test_r15_the_reported_rotation_both_ways():
    """Р15, перевірка на фантомах: звітна ротація з променем з міток і з Po + зсув на тих самих фантомах — похибка |ψ|,
    |φ| кожним способом, наскільки звіти розходяться, те саме на мм різниці променів (лише де мітки дали промінь і різниця
    ≥ 2 мм) і на скількох фантомах рівень ротації різний; фантоми без оціненої ротації — поза підрахунком."""
    class Ph:
        psi_deg, phi_deg = -3.0, 1.0
    a = {"rotation": {"status": "ok", "psi_deg": 3.2, "phi_deg": 1.0, "level": "possible"}}
    b = {"rotation": {"status": "ok", "psi_deg": 2.9, "phi_deg": 0.8, "level": "none"}}
    c = {"rotation": {"status": "ok", "psi_deg": 3.0, "phi_deg": None, "level": "possible"}}
    c2 = {"rotation": {"status": "ok", "psi_deg": 2.6, "phi_deg": None, "level": "possible"}}
    nope = {"rotation": {"status": "not_estimated", "psi_deg": None, "phi_deg": None, "level": "not_estimated"}}
    r = _rotation_compare([a, a, c, nope], [b, b, c2, b], [Ph()] * 4,
                          [np.array([5.0, 1.0]), None, np.array([-4.0, 3.0]), np.array([9.0, 9.0])])
    assert r["n"] == 3 and r["levels_differ"] == 2
    assert r["psi_abs_error_deg"]["ear_rods"]["mean"] == pytest.approx((0.2 + 0.2 + 0.0) / 3)
    assert r["psi_abs_error_deg"]["po_offset"]["mean"] == pytest.approx((0.1 + 0.1 + 0.4) / 3)
    assert r["psi_apart_deg"]["mean"] == pytest.approx((0.3 + 0.3 + 0.4) / 3) and r["psi_apart_deg"]["n"] == 3
    assert r["phi_apart_deg"]["n"] == 2 and r["phi_apart_deg"]["mean"] == pytest.approx(0.2)
    # per mm: 0.3 / 5 and 0.4 / |−4| — the size of the rays' difference, whatever its sign
    assert r["psi_apart_deg_per_mm"]["n"] == 2 and r["psi_apart_deg_per_mm"]["median"] == pytest.approx(0.08)
    assert r["phi_apart_deg_per_mm"] is None             # 1 mm apart — below 2 mm; the other has no φ
    none = _rotation_compare([nope], [nope], [Ph()], [None])
    assert none["n"] == 0 and none["psi_apart_deg"] is None and none["psi_abs_error_deg"]["ear_rods"] is None


# ---------------------------------------------------------------- Р14: на знімку

def test_r14_between_factors_and_the_y_stretch():
    """Множник відношення кроків між відомим (u = 0) і кульками (u = 1): у межах двох значень (і коли кульки менші),
    середнє (e^L − 1)/L; σ кульок масштабується на u: sd(ln a) = σ/√3; тягнеться y (рядки), x — ні."""
    a = U.aspect_between_factors(np.random.default_rng(0), 20000, (math.log(1.05), 0.0))
    assert a.min() >= 1.0 - 1e-12 and a.max() <= 1.05 + 1e-12
    assert a.mean() == pytest.approx(0.05 / math.log(1.05), rel=2e-3)
    b = U.aspect_between_factors(np.random.default_rng(1), 40000, (0.0, 0.02))
    assert float(np.std(np.log(b))) == pytest.approx(0.02 / math.sqrt(3.0), rel=0.03)
    c = U.aspect_between_factors(np.random.default_rng(2), 5000, (math.log(0.96), 0.0))
    assert c.min() >= 0.96 - 1e-12 and c.max() <= 1.0 + 1e-12
    out = U.stretch_y({"S": np.array([[1.0, 2.0], [3.0, 4.0]])}, np.array([1.5, 2.0]))
    assert out["S"].tolist() == [[1.0, 3.0], [3.0, 8.0]]


def test_r14_the_interval_spans_tags_and_balls(cfg):
    """Теги кажуть 1 : 1, кульки — 1,06 (> 2 % і > 1,96 σ): діє відоме (А1), позначка лишається, а Монте-Карло бере
    відношення між тегами й кульками — інтервали тягнуться до значень за правильним відношенням (тих, що дав би файл з
    правильними тегами), ширші, ніж з самими тегами (``aspect_disagreement_interval: none``); з правильними тегами — без
    позначки; без Монте-Карло — повідомлення без інтервалу між і без ``aspect_ratio_between``."""
    a_true = 1.06
    ph = phantom(cfg, np.random.default_rng(8), ear_rods={"edge_sd_px": 0.05, "n_points": 12}, scale_class="none",
                 pixel_spacing_mm=(0.1 * a_true, 0.1))
    wrong, right = copy.deepcopy(ph.doc), copy.deepcopy(ph.doc)
    wrong["image"].update(pixel_aspect_y_over_x=1.0, pixel_aspect_source="pixel_aspect_ratio_tag")
    right["image"].update(pixel_aspect_y_over_x=a_true, pixel_aspect_source="pixel_aspect_ratio_tag")
    cfg_none = copy.deepcopy(cfg)
    cfg_none.geometry["ear_rods"]["aspect_disagreement_interval"] = "none"
    ow = measure_case(wrong, cfg, sigma_mm=0.5, samples=800)
    on = measure_case(wrong, cfg_none, sigma_mm=0.5, samples=800)
    orr = measure_case(right, cfg, sigma_mm=0.5, samples=800)
    jsonschema.validate(ow, OUT_SCHEMA)
    assert ow["scale"]["pixel_aspect_y_over_x"] == pytest.approx(1.0) and "ear_rod_aspect_disagrees" in ow["flags"]
    between = ow["uncertainty"]["aspect_ratio_between"]
    assert between["known"] == pytest.approx(1.0) and between["ear_rods"] == pytest.approx(a_true, rel=0.01)
    assert between["ear_rods_sd_rel"] > 0
    assert on["uncertainty"]["aspect_ratio_between"] is None and "ear_rod_aspect_disagrees" in on["flags"]
    assert orr["uncertainty"]["aspect_ratio_between"] is None and "ear_rod_aspect_disagrees" not in orr["flags"]
    assert any("охоплюють обидва значення" in m for m in ow["messages_uk"])
    assert any("інтервали — з ним самим" in m for m in on["messages_uk"])
    assert not any("охоплюють обидва значення" in m for m in on["messages_uk"])
    assert all(ow["measurements"][k]["value"] == on["measurements"][k]["value"] for k in ow["measurements"])
    cw, cn = _ci(ow), _ci(on)
    ratios = [(cw[k][1] - cw[k][0]) / (cn[k][1] - cn[k][0]) for k in cn if k in cw and cn[k][1] > cn[k][0]]
    assert float(np.mean(ratios)) > 1.01
    # the direction: toward the value the right aspect gives (measures the aspect moves by > 0.1 of the interval), and
    # those measures wider on average (огляд Р15: «≥ 3 measures wider by > 5 %» hung on the seed of the Monte Carlo —
    # a comment in geometry.yaml changed the hash of the configuration and the count fell to 2; the mean holds)
    toward = moved = 0
    wider = []
    for k in cn:
        v_w, v_r = ow["measurements"][k]["value"], orr["measurements"][k]["value"]
        if k not in cw or v_w is None or v_r is None or abs(v_r - v_w) < 0.1 * (cn[k][1] - cn[k][0]):
            continue
        moved += 1
        toward += (cw[k][1] - cn[k][1] if v_r > v_w else cn[k][0] - cw[k][0]) > 0.0
        wider.append((cw[k][1] - cw[k][0]) / (cn[k][1] - cn[k][0]))
    assert moved >= 5 and toward >= 0.9 * moved and float(np.mean(wider)) > 1.015
    # no Monte-Carlo (no σ of the points): the flag stays, but nothing «between» — and the message says so
    o0 = measure_case(wrong, cfg)
    assert "ear_rod_aspect_disagrees" in o0["flags"] and o0["uncertainty"]["aspect_ratio_between"] is None
    assert any("інтервали — з ним самим" in m for m in o0["messages_uk"])


def test_r14_tags_part_of_the_phantom_check(cfg):
    """``ear-rods-check --tag-error-rel``: хибні теги (1 : 1 при сітці 1,06) кульки помічають, і на помічених знімках
    інтервали між тегами й кульками ширші, ніж з самими тегами; правильні теги без позначок — порівнювати нічого;
    розбіжність 0,5 % (< 2 %, А1) — жодної позначки; серії апарата — з правдою 1 + похибка й 1."""
    r = ear_rods_check(cfg, n=2, samples=600, n_points=12, edge_sd_px=0.1, tag_error_rel=0.06)
    t = r["tags"]
    assert t["n"] == 2 and t["tag_error_rel"] == 0.06 and r["settings"]["tag_error_rel"] == 0.06
    w = t["wrong_tags"]
    assert w["flagged"] == 2 and w["flagged_images"]["width_ratio_between_to_tags_only"] > 1.0
    assert w["flagged_images"]["between"]["n_measurements"] == w["measurements_between"]["n_measurements"] > 0
    rt = t["right_tags"]
    assert rt["flagged"] == 0 and rt["flagged_images"]["between"]["coverage"] is None
    assert rt["flagged_images"]["width_ratio_between_to_tags_only"] is None
    assert w["device"]["truth"] == pytest.approx(1.06) and rt["device"]["truth"] == 1.0
    assert w["device"]["10"]["series"] == 0 and w["device"]["20"]["ratio_mean"] is None   # 2 images: no series
    small = ear_rods_check(cfg, n=2, samples=600, n_points=12, edge_sd_px=0.1, tag_error_rel=0.005)
    assert small["tags"]["wrong_tags"]["flagged"] == 0
    assert ear_rods_check(cfg, n=1, samples=200)["tags"] is None


def test_r14_device_series_of_the_phantom_check():
    """Серії апарата перевірки на фантомах: послідовні, без перекриття, кожна — як ``device-aspect``; чи інтервал
    містить правду — з правдою, яку назвали."""
    rng = np.random.default_rng(4)
    outs = [_result(None, 1.03 * math.exp(rng.normal(0.0, 0.01)), sd=0.01) for _ in range(25)]
    s = _device_series(outs, 1.03)
    assert s["truth"] == 1.03
    assert s["10"]["series"] == 2 and s["20"]["series"] == 1 and s["10"]["images_mean"] == 10.0
    assert s["10"]["differs"] == 2 and s["10"]["ci95_covers_truth"] == 2
    assert s["10"]["ratio_mean"] == pytest.approx(1.03, abs=0.01)
    assert _device_series(outs, 2.0)["20"]["ci95_covers_truth"] == 0


# ---------------------------------------------------------------- Р14: на рівні апарата

def _result(key, a_ball, known=1.0, sd=0.015, corr=None, flags=(), case=None, acq="digital", method="pixel_spacing",
            calibration_type=None):
    sc = {"method": method, "pixel_aspect_source": "pixel_spacing",
          "ear_rod_aspect_check": {"ellipse": a_ball, "ellipse_sd_rel": sd, "known": known,
                                   "rel_difference": a_ball / known - 1.0}}
    if calibration_type is not None:
        sc["calibration_type"] = calibration_type
    if corr is not None:
        sc["pixel_aspect_correction"] = corr
    r = {"schema_version": "1.14", "image": {"device_key": key, "acquisition": acq}, "scale": sc,
         "flags": list(flags)}
    if case is not None:
        r.update(case_id=case, study="ceph", input={"sha256": "0" * 64, "image_sha256": None})
    return r


def test_r14_device_pool():
    """«Кульки / теги» по знімках одного апарата: середнє з вагами 1/σ², розкид понад σ розширює похибку, 95 % інтервал
    — t Стьюдента з n − 1; той самий знімок — раз; плівка й масштаб, виміряний на знімку, — ні; хибні числа — ні;
    знімки з поправкою — «кульки / теги» = залишок × поправка, і поправку перевірено; різні апарати — помилка."""
    rng = np.random.default_rng(1)
    off = [_result("K1", 1.02 * math.exp(rng.normal(0, 0.015))) for _ in range(15)]
    res = pool(off + [{"image": {"device_key": "K1"}, "scale": {}, "flags": []}])
    assert res["images"] == 15 and res["without_check"] == 1 and res["device_key"] == "K1"
    assert res["ratio"] == pytest.approx(1.02, abs=0.012) and res["differs"]
    lo, hi = res["ci95"]
    assert lo < res["ratio"] < hi and hi - lo < 0.03
    snip = profile_snippet(res)
    assert "pixel_aspect_correction" in snip and "<rows чи columns>" in snip
    assert yaml.safe_load(snip)["scale"]["pixel_aspect_correction"]["value"] == pytest.approx(res["ratio"], abs=1e-4)
    assert not pool([_result("K1", 1.0 * math.exp(rng.normal(0, 0.015))) for _ in range(15)])["differs"]
    # the weighted mean, χ² and the interval by hand (unequal σ; t of the table)
    xs, sds = [0.0, math.log(1.04), math.log(1.02)], [0.01, 0.02, 0.04]
    r3 = pool([_result("K1", math.exp(x), sd=s) for x, s in zip(xs, sds)])
    w = [1.0 / s ** 2 for s in sds]
    m = sum(wi * x for wi, x in zip(w, xs)) / sum(w)
    chi2 = sum(wi * (x - m) ** 2 for wi, x in zip(w, xs))
    se = math.sqrt(max(1.0, chi2 / 2.0)) / math.sqrt(sum(w))
    assert r3["ln_mean"] == pytest.approx(m, abs=1e-12) and r3["chi2_per_dof"] == pytest.approx(chi2 / 2.0)
    assert r3["ci95"] == pytest.approx([math.exp(m - T975[2] * se), math.exp(m + T975[2] * se)], rel=1e-4)
    # «differs» — beyond the half-width itself (not twice it): 5 equal images at d = 1.45 half-widths
    se5 = 0.01 / math.sqrt(5.0)
    d = 1.45 * T975[4] * se5
    r5 = pool([_result("K1", math.exp(d), sd=0.01) for _ in range(5)])
    assert r5["differs"] and r5["ci95"][0] > 1.0
    # the scatter between images beyond their σ widens the error of the mean
    spread = [_result("K1", 1.02 * math.exp(rng.normal(0, 0.06))) for _ in range(15)]
    r2 = pool(spread)
    assert r2["chi2_per_dof"] > 4 and (r2["ci95"][1] - r2["ci95"][0]) > 2 * (hi - lo)
    # the same image twice — once; not a numeric check, a film, a scale measured on the image — not counted
    cases = [_result("K1", 1.02, case=f"C{i}") for i in range(4)]
    rd = pool(cases + copy.deepcopy(cases))
    assert rd["images"] == 4 and rd["duplicates"] == 4
    odd = [_result("K1", float("nan")), _result("K1", float("inf")), _result("K1", 1.02, sd=1e-300),
           _result("K1", 1.02, acq="film_photo"),
           _result("K1", 1.02, method="ruler"), _result("K1", 1.02, calibration_type="FIDUCIAL"),
           _result("K1", 1.02, flags=["pixel_aspect_correction_not_applied_scale_on_image"])]
    ro = pool(off + odd)
    assert ro["invalid"] == 3 and ro["excluded_not_device_export"] == 4 and ro["ratio"] == pytest.approx(res["ratio"])
    with pytest.raises(DeviceAspectError):
        pool([_result("K1", 1.02), _result("K2", 1.02)])
    assert pool([{"image": {"device_key": "K1"}, "scale": {}}])["ratio"] is None
    one = pool([_result("K1", 1.02)])
    assert one["ci95"] is None and one["differs"] is None
    # images with the profile's correction: the known already holds it, so balls / tags = residual × correction —
    # pooled together with images without it; a correction the interval leaves out is reported, the axis kept
    corr = {"value": 1.02, "axis": "columns"}
    with_c = [_result("K1", 1.03 * math.exp(rng.normal(0, 0.01)), known=1.02, corr=corr, sd=0.01) for _ in range(10)]
    without_c = [_result("K1", 1.03 * math.exp(rng.normal(0, 0.01)), sd=0.01) for _ in range(10)]
    rc = pool(with_c + without_c)
    assert rc["images"] == 20 and rc["ratio"] == pytest.approx(1.03, abs=0.006)
    assert rc["corrections_in_results"] == [{"value": 1.02, "axis": "columns", "images": 10}]
    assert rc["correction_checks"][0]["consistent"] is False
    assert "axis: columns" in profile_snippet(rc)
    ok_c = pool([_result("K1", 1.02 * math.exp(rng.normal(0, 0.01)), known=1.02, corr=corr, sd=0.01)
                 for _ in range(12)])
    assert ok_c["ratio"] == pytest.approx(1.02, abs=0.01) and ok_c["correction_checks"][0]["consistent"] is True


def test_r14_device_aspect_command(tmp_path, capsys):
    """``dentalceph device-aspect``: підсумок і рядки для профілю, коли стабільно ≠ 1; збережений підсумок поруч і не
    JSON-об'єкт — пропущено; менше 10 знімків — без рядків; поправка, що вже діє, — підтверджується чи нове значення з
    тією самою віссю; різні апарати — помилка; без звірок — 1."""
    rng = np.random.default_rng(2)

    def write(name, doc):
        f = tmp_path / name
        f.write_text(json.dumps(doc), encoding="utf-8")
        return str(f)

    files = [write(f"r{i}.json", _result("K1", 1.025 * math.exp(rng.normal(0, 0.012)))) for i in range(12)]
    out_json = tmp_path / "sub" / "pool.json"
    assert main(["device-aspect", *files, "--json", str(out_json)]) == 0
    txt = capsys.readouterr().out
    assert "стабільно відрізняється" in txt and "pixel_aspect_correction" in txt
    assert json.loads(out_json.read_text(encoding="utf-8"))["images"] == 12
    assert main(["device-aspect", *files, str(out_json), write("list.json", [1, 2])]) == 0
    txt = capsys.readouterr().out
    assert "не результати measure" in txt and "стабільно відрізняється" in txt
    assert main(["device-aspect", *files[:5]]) == 0
    txt = capsys.readouterr().out
    assert "менше 10" in txt and "pixel_aspect_correction:" not in txt
    good = [write(f"g{i}.json", _result("K1", 1.025 * math.exp(rng.normal(0, 0.01)), known=1.025,
                                        corr={"value": 1.025, "axis": "rows"}, sd=0.01)) for i in range(12)]
    assert main(["device-aspect", *good]) == 0
    txt = capsys.readouterr().out
    assert "підтверджується" in txt and "pixel_aspect_correction:" not in txt
    stale = [write(f"s{i}.json", _result("K1", 1.025 * math.exp(rng.normal(0, 0.01)), known=1.01,
                                         corr={"value": 1.01, "axis": "rows"}, sd=0.01)) for i in range(12)]
    assert main(["device-aspect", *stale]) == 0
    txt = capsys.readouterr().out
    assert "Нове значення поправки" in txt and "axis: rows" in txt
    needless = [write(f"n{i}.json", _result("K1", 1.0 * math.exp(rng.normal(0, 0.01)), known=1.03,
                                            corr={"value": 1.03, "axis": "rows"}, sd=0.01)) for i in range(12)]
    assert main(["device-aspect", *needless]) == 0
    txt = capsys.readouterr().out
    assert "варто прибрати" in txt and "pixel_aspect_correction:" not in txt
    assert main(["device-aspect", files[0], write("other.json", _result("K2", 1.0))]) == 2
    assert main(["device-aspect", write("empty.json", {"schema_version": "1.14", "image": {"device_key": "K1"},
                                                       "scale": {}})]) == 1


# ---------------------------------------------------------------- Р14: поправка в профілі апарата

def _data(**scale_over):
    d = {"schema_version": 1, "name": "synth_ceph", "device": "Вигаданий цефалостат для тестів", "confirmed": True,
         "confirmed_by": "IS",
         "match": {"manufacturer": "SynthCo", "model": "Ceph-1", "frames_px": [[40, 50]]},
         "scale": {"magnification": None, "calibration_plane": None, "pixel_spacing_convention": None,
                   "native_pixel_spacing_mm": None},
         "geometry": {"source_to_midsagittal_mm": None, "source_to_image_mm": None, "projection_g": None},
         "sources": {"match.manufacturer": "знеособлений експорт", "match.model": "знеособлений експорт",
                     "match.frames_px": "знеособлений експорт"}}
    d["scale"].update(scale_over)
    return d


def test_r14_profile_correction_is_checked_applied_and_measured(cfg, tmp_path):
    """Поправка профілю: схема (значення й вісь), джерело обов'язкове; імпорт переносить її (з віссю) у блок масштабу
    файлу точок; measure виправляє крок названої осі (рядків — × value, стовпців — ÷ value) і відношення кроків з тегів,
    лише з названим профілем і лише для цифрового експорту з кроком з тегів чи профілю; формат 1.0 її не знає."""
    src = "dentalceph device-aspect: 15 знімків, 95 % 1,012–1,028"
    corr = {"value": 1.02, "axis": "rows"}
    d = _data(pixel_aspect_correction=corr)
    errs = check_profile(d, "synth_ceph", BAND)
    assert any("pixel_aspect_correction" in e and "звідки" in e for e in errs)
    d["sources"]["scale.pixel_aspect_correction"] = src
    assert check_profile(d, "synth_ceph", BAND) == []
    for bad_corr in ({"value": 1.02, "axis": "<rows чи columns>"}, {"value": 102, "axis": "rows"},
                     {"value": 0.4, "axis": "columns"}):
        bad = _data(pixel_aspect_correction=bad_corr)
        bad["sources"]["scale.pixel_aspect_correction"] = src
        assert check_profile(bad, "synth_ceph", BAND)                 # the axis chosen, the value in (0.5; 2.0)
    for axis in ("rows", "columns"):
        dd = _data(pixel_aspect_correction={"value": 1.02, "axis": axis})
        dd["sources"]["scale.pixel_aspect_correction"] = src
        devs = tmp_path / axis / "devices"
        devs.mkdir(parents=True)
        (devs / "synth_ceph.yaml").write_text(yaml.safe_dump(dd, allow_unicode=True), encoding="utf-8")
        prof = load_profiles(tmp_path / axis, BAND)[0]
        image, scale, notes = {"height_px": 40, "width_px": 50}, {"method": "pixel_spacing",
                                                                  "pixel_spacing_mm": [0.1, 0.1]}, []
        apply_profile({}, image, scale, notes, prof, BAND)
        assert scale["pixel_aspect_correction"] == {"value": 1.02, "axis": axis}
        assert "pixel_aspect_correction_from_profile" in notes
    # measure: the step of the rows × 1.02 (the columns ÷ 1.02), flagged, with a message
    ph = phantom(cfg, np.random.default_rng(7))
    doc = copy.deepcopy(ph.doc)
    doc["version"] = "1.1"
    doc.setdefault("study", "ceph")
    doc["scale"].update(method="device_profile", device_profile="synth_ceph")     # the native step of a profile
    y0 = frame_from_input(doc, cfg)[1]["spacing_mm"]
    doc["scale"]["pixel_aspect_correction"] = corr
    validate_input(doc)
    fr, info = frame_from_input(doc, cfg)
    assert info["spacing_mm"]["y"] == pytest.approx(y0["y"] * 1.02) and info["spacing_mm"]["x"] == pytest.approx(y0["x"])
    assert "pixel_aspect_corrected_by_device_profile" in info["flags"] and info["pixel_aspect_correction"] == corr
    out = measure_case(doc, cfg, sigma_mm=0.5, samples=600)
    jsonschema.validate(out, OUT_SCHEMA)
    assert out["scale"]["pixel_aspect_correction"] == corr
    assert any("кульки олив / теги" in m for m in out["messages_uk"])
    cols = copy.deepcopy(doc)
    cols["scale"]["pixel_aspect_correction"] = {"value": 1.02, "axis": "columns"}
    info2 = frame_from_input(cols, cfg)[1]
    assert info2["spacing_mm"]["x"] == pytest.approx(y0["x"] / 1.02) and info2["spacing_mm"]["y"] == pytest.approx(y0["y"])
    # not without a named profile, not for a film or a ceph from CBCT, nor for a scale measured on the image
    cases = [({"scale": {"device_profile": None}}, "pixel_aspect_correction_without_profile")]
    cases += [({"image": {"acquisition": acq}}, "pixel_aspect_correction_not_applied_not_digital")
              for acq in ("film_scan", "film_photo", "cbct_synthetic")]
    cases += [({"scale": {"method": m_}}, "pixel_aspect_correction_not_applied_scale_on_image")
              for m_ in ("ruler", "manual")]
    cases += [({"scale": {"method": "pixel_spacing", "calibration_type": "FIDUCIAL"}},
               "pixel_aspect_correction_not_applied_scale_on_image")]
    for over, flag in cases:
        other = copy.deepcopy(doc)
        for blk, vals in over.items():
            other[blk].update(vals)
        inf = frame_from_input(other, cfg)[1]
        assert flag in inf["flags"], (over, inf["flags"])
        assert "pixel_aspect_corrected_by_device_profile" not in inf["flags"] and "pixel_aspect_correction" not in inf
    ruler = copy.deepcopy(doc)
    ruler["scale"]["method"] = "ruler"
    inf = frame_from_input(ruler, cfg)[1]
    assert inf["spacing_mm"]["y"] == pytest.approx(y0["y"]) and inf["spacing_mm"]["x"] == pytest.approx(y0["x"])
    out_r = measure_case(ruler, cfg)
    jsonschema.validate(out_r, OUT_SCHEMA)
    assert any("масштаб виміряно на знімку" in m for m in out_r["messages_uk"])
    # no step: the aspect of the tags is corrected; no aspect of the tags (or one «from the ear-rod ellipse») — nothing
    tag = copy.deepcopy(doc)
    tag["scale"] = {"method": "none", "device_profile": "synth_ceph", "pixel_aspect_correction": corr}
    tag["image"].update(pixel_aspect_y_over_x=1.0, pixel_aspect_source="pixel_aspect_ratio_tag")
    inf = frame_from_input(tag, cfg)[1]
    assert inf["pixel_aspect_y_over_x"] == pytest.approx(1.02) and "pixel_aspect_corrected_by_device_profile" in inf["flags"]
    for img_over in ({"pixel_aspect_y_over_x": None, "pixel_aspect_source": None},
                     {"pixel_aspect_y_over_x": 1.0, "pixel_aspect_source": "ear_rod_ellipse"}):
        none_ = copy.deepcopy(tag)
        none_["image"].update(img_over)
        inf = frame_from_input(none_, cfg)[1]
        assert "pixel_aspect_correction_not_applied_no_tag_aspect" in inf["flags"]
        assert "pixel_aspect_correction" not in inf
    assert frame_from_input(none_, cfg)[1]["pixel_aspect_y_over_x"] == pytest.approx(1.0)
    old = copy.deepcopy(ph.doc)
    assert old["version"] == "1.0"
    validate_input(old)
    old["scale"]["pixel_aspect_correction"] = corr
    with pytest.raises(Exception):
        validate_input(old)


def test_r14_config_and_check_arguments():
    """``check-config`` пропускає лише between чи none; ``ear-rods-check`` відкидає нескінченні й неможливі числа та
    кільце, не більше за кульку, для ring_ball — до будь-якого обчислення."""
    c2 = load_config()
    c2.geometry["ear_rods"] = {"rho_min_sigma": 3, "aspect_disagreement_interval": "balls"}
    assert any("aspect_disagreement_interval" in p for p in check_config(c2))
    c2.geometry["ear_rods"] = {"rho_min_sigma": 3, "aspect_disagreement_interval": "none"}
    assert not any("ear_rods" in p for p in check_config(c2))
    for bad in (["--tag-error-rel", "inf"], ["--tag-error-rel", "-1"], ["--tag-error-rel", "0"], ["--ring-mm", "nan"],
                ["--ring-mm", "0"], ["--shape", "ring_ball", "--ring-mm", "5"], ["--edge-sd-px", "inf"]):
        assert main(["ear-rods-check", "--n", "1", *bad]) == 2, bad
