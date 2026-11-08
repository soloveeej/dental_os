"""Етап 2, крок 4: мітки вушних олив — еліпс через точки контуру, центральний промінь (центр подібності, Ж2),
відношення кроків з кульок (Ж5, З7). Синтетичні мітки й фантоми — жодних даних пацієнтів."""
import copy
import json
import math
from pathlib import Path

import jsonschema
import numpy as np
import pytest

from dentalceph import bilateral as B
from dentalceph import ear_rods as ER
from dentalceph.cli import main
from dentalceph.config import load_config
from dentalceph.measure import InputError, frame_from_input, measure_case, validate_input
from dentalceph.validation import ear_rods_check, phantom

OUT_SCHEMA = json.loads((Path(__file__).resolve().parents[1] / "src" / "dentalceph" / "schema" / "ceph.schema.json")
                        .read_text(encoding="utf-8"))


def _ring(c, a, b, n=8, sd=0.0, rot_deg=0.0, rng=None, t0=0.3):
    t = t0 + np.arange(n) * 2.0 * math.pi / n
    x, y = a * np.cos(t), b * np.sin(t)
    r = math.radians(rot_deg)
    pts = np.column_stack([c[0] + x * math.cos(r) - y * math.sin(r), c[1] + x * math.sin(r) + y * math.cos(r)])
    if sd:
        pts = pts + (rng or np.random.default_rng(0)).normal(0.0, sd, pts.shape)
    return pts.tolist()


def _doc(marks, shape="ball", g=None):
    d = {"ear_rods": {"shape": shape, "marks": [{"outline_px": m} for m in marks]}, "image": {}, "scale": {}}
    if g is not None:
        d["scale"]["projection_g"] = list(g)
    return d


def test_the_ellipse_fit_and_its_uncertainty():
    """Точний еліпс — точні параметри; з шумом — σ параметрів (після t Стьюдента в analyse) покривають ≈ 95 %;
    замало точок, точки на прямій — без підгонки."""
    f = ER.fit_outline(_ring((500.0, 400.0), 40.0, 37.0, n=7))
    assert f["ok"] and f["center_px"] == pytest.approx([500.0, 400.0], abs=1e-6)
    assert f["semi_axes_px"] == pytest.approx([40.0, 37.0], abs=1e-6) and f["residual_sd_px"] < 1e-6
    assert ER.fit_outline(_ring((0, 0), 10, 10, n=5)) == {"ok": False, "reason": "too_few_points", "n": 5}
    assert not ER.fit_outline([[float(i), 2.0 * i] for i in range(8)])["ok"]
    rng = np.random.default_rng(4)
    z = []
    for _ in range(600):
        er = ER.analyse(_doc([_ring((500, 400), 40, 38, n=8, sd=0.7, rng=rng, t0=rng.uniform(0, 1))], shape="ring"))
        cv = np.asarray(er["central_ray_cov_px"])
        z.append((er["central_ray_px"][0] - 500.0) / math.sqrt(cv[0, 0]))
    assert 0.92 <= float(np.mean(np.abs(z) < ER.Z975)) <= 0.98
    assert ER.t975(4) == pytest.approx(2.776) and ER.t975(1000) == pytest.approx(1.96, abs=0.01)
    assert ER.t975(11) == pytest.approx(2.201, abs=0.01) and ER.t975(0) == math.inf


def test_the_rotation_test():
    """Еліпс, повернутий відносно осей знімка (кільце під нахилом), — не розтяг сітки пікселів: виявлено; вирівняний —
    хибна тривога ≈ 5 % (t Стьюдента з n − 5 ступенями свободи)."""
    rng = np.random.default_rng(5)
    rot = [ER.fit_outline(_ring((0, 0), 44, 40, n=10, sd=0.5, rot_deg=45, rng=rng))["rotated"] for _ in range(100)]
    ali = [ER.fit_outline(_ring((0, 0), 44, 40, n=10, sd=0.5, rng=rng, t0=rng.uniform(0, 1)))["rotated"]
           for _ in range(600)]
    assert np.mean(rot) > 0.95 and np.mean(ali) < 0.09


def test_two_balls_on_the_ray_and_the_aspect_of_the_balls():
    """Вісь олив на промені: центри міток збігаються, дальня більша — промінь однаково з центру подібності, не з
    середнього центрів (середнє ховало б зсув осі від променя: на фантомах зі зсувом 5 мм еліпс 95 % покривав 14 %), з
    чесною σ ≈ σ центрів / (ρ − 1); відношення кроків — середнє геометричне двох кульок; порядок міток у файлі не
    важить.  Обидві осі без різниці розмірів і з тим самим центром — середина (Ж2)."""
    rng = np.random.default_rng(11)
    near = _ring((500, 400), 40.0, 38.0, n=10, sd=0.4, rng=rng)
    far = _ring((500, 400), 44.0, 41.8, n=10, sd=0.4, rng=rng)
    for marks in ([near, far], [far, near]):
        er = ER.analyse(_doc(marks))
        assert er["central_ray_source"] == "ear_rods_similarity"
        assert er["central_ray_axes"] == ["similarity", "similarity"]
        assert [m["role"] for m in er["marks"]] == (["near", "far"] if marks[0] is near else ["far", "near"])
        sd = np.sqrt(np.diag(er["central_ray_cov_px"]))
        assert 1.0 < sd.min() and sd.max() < 6.0            # ≈ 0.2 px of the centres over ρ − 1 = 0.1
        assert np.all(np.abs(np.asarray(er["central_ray_px"]) - (500.0, 400.0)) < 3.0 * sd)
        assert er["rho"] == pytest.approx([1.1, 1.1], abs=0.02)
        assert er["aspect_y_over_x"] == pytest.approx(40 / 38, rel=0.02) and er["aspect_marks"] == 2
    assert ER.analyse(_doc([near, far]))["central_ray_px"] == pytest.approx(ER.analyse(_doc([far, near]))["central_ray_px"])
    # noise-free: exactly the similarity centre (498, 401) of marks 0.2 px apart
    er = ER.analyse(_doc([_ring((500, 400), 40.0, 38.0), _ring((500.2, 399.9), 44.0, 41.8)]))
    assert er["central_ray_px"] == pytest.approx([498.0, 401.0], abs=1e-6)
    # no divergence along either axis (g ≈ 0) and one centre — the middle of the two, resting on Ж2
    same = [_ring((500, 400), 40, 40, n=10, sd=0.2, rng=rng), _ring((500, 400), 40, 40, n=10, sd=0.2, rng=rng)]
    er = ER.analyse(_doc(same, shape="ring"))
    assert er["central_ray_source"] == "ear_rod_mark" and er["central_ray_axes"] == ["middle", "middle"]
    assert {"ear_rods_no_divergence_x", "ear_rods_no_divergence_y"} <= set(er["notes"])
    assert er["central_ray_px"] == pytest.approx([500.0, 400.0], abs=0.5)


def test_the_centre_of_similarity():
    """Мітки розійшлися: вісь олив поза променем — центр подібності c = (ρ·p_ближня − p_дальня) / (ρ − 1) по кожній
    осі; без шуму — точно; вісь без різниці розмірів, але з тим самим центром, — середина; розійшлися без різниці
    розмірів — променя з міток немає (лишається Po + зсув)."""
    c, delta, rho = np.array([450.0, 380.0]), np.array([60.0, -25.0]), 1.12
    pn = c + delta
    pf = c + rho * delta
    er = ER.analyse(_doc([_ring(pn, 40, 40), _ring(pf, 40 * rho, 40 * rho)], shape="ring"))
    assert er["central_ray_source"] == "ear_rods_similarity" and er["central_ray_px"] == pytest.approx(c.tolist())
    # a scanning device: no divergence along x (g_x = 0) — the marks coincide along x, differ along y
    pf2 = np.array([pn[0], c[1] + rho * delta[1]])
    er = ER.analyse(_doc([_ring(pn, 40, 40, sd=0.2), _ring(pf2, 40, 40 * rho, sd=0.2)], shape="ring"))
    assert er["central_ray_source"] == "ear_rods_similarity" and "ear_rods_no_divergence_x" in er["notes"]
    assert er["central_ray_px"] == pytest.approx([pn[0], c[1]], abs=3.0)
    # apart, but the same size: the marks cannot place the ray
    er = ER.analyse(_doc([_ring(pn, 40, 40, sd=0.2), _ring(pn + (8.0, 0.0), 40, 40, sd=0.2)], shape="ring"))
    assert er["central_ray_px"] is None and "ear_rods_ray_undetermined" in er["notes"]


def test_the_covariance_of_the_similarity_centre(monkeypatch):
    """Коваріація променя з двох міток — незалежно: числовий Якобіан c = p_ближня + (p_ближня − p_дальня) / (ρ − 1)
    за 8 параметрами обох підгонок, коваріації підгонок — зі спільною σ і t Стьюдента, кожна вісь × (1 + 3s²),
    s = σ(ρ) / (ρ − 1) (другий порядок 1/(ρ − 1)); σ(ρ) — теж числовим градієнтом."""
    rng = np.random.default_rng(2)
    cu = []
    for _ in range(2):
        a = rng.normal(size=(4, 4))
        cu.append(a @ a.T / 16.0 + 0.05 * np.eye(4))
    base = {"ok": True, "n": 10, "dof": 6, "ss": 6 * 0.5 ** 2, "rotated": False, "residual_sd_px": 0.5,
            "rotation_t": 0.1}
    fits = [{**base, "cov_unit": cu[0].tolist(), "center_px": [500.0, 400.0], "semi_axes_px": [30.0, 31.0]},
            {**base, "cov_unit": cu[1].tolist(), "center_px": [497.0, 402.0], "semi_axes_px": [33.0, 34.4]}]
    it = iter(fits)
    monkeypatch.setattr(ER, "fit_outline", lambda pts: dict(next(it)))
    er = ER.analyse(_doc([[[0.0, 0.0]] * 6, [[0.0, 0.0]] * 6]))
    assert er["central_ray_axes"] == ["similarity", "similarity"]
    infl = (ER.t975(12) / ER.Z975) ** 2
    sig = np.zeros((8, 8))
    sig[:4, :4], sig[4:, 4:] = cu[0] * 0.25 * infl, cu[1] * 0.25 * infl
    th0 = np.array(fits[0]["center_px"] + fits[0]["semi_axes_px"] + fits[1]["center_px"] + fits[1]["semi_axes_px"])

    def ray(th):
        r = th[6:8] / th[2:4]
        return th[0:2] + (th[0:2] - th[4:6]) / (r - 1.0), r

    def grad(f, h=1e-6):
        cols = []
        for j in range(8):
            e = np.zeros(8)
            e[j] = h
            cols.append((f(th0 + e) - f(th0 - e)) / (2 * h))
        return np.stack(cols, axis=-1)

    jac = grad(lambda th: ray(th)[0])
    jr = grad(lambda th: ray(th)[1])
    c0, r0 = ray(th0)
    sd_r = np.sqrt(np.einsum("ij,jk,ik->i", jr, sig, jr))
    d = np.diag(np.sqrt(1.0 + 3.0 * (sd_r / (r0 - 1.0)) ** 2))
    want = d @ jac @ sig @ jac.T @ d
    assert er["central_ray_px"] == pytest.approx(c0.tolist(), abs=1e-9)
    assert er["rho_sd"] == pytest.approx(sd_r.tolist(), rel=1e-6)
    assert np.allclose(er["central_ray_cov_px"], want, rtol=1e-6, atol=1e-9)


def test_one_mark_and_the_aspect_rules():
    """Одна мітка — її центр (Ж2); відношення кроків з однієї кульки — лише з відомим однаковим g (сканувальний
    апарат витягує кульку поза серединною площиною ще й проєкцією); кільце — відношення не дає; повернутий еліпс —
    теж."""
    one = [_ring((500, 400), 40.0, 38.0)]
    er = ER.analyse(_doc(one))
    assert er["central_ray_px"] == pytest.approx([500, 400]) and "ear_rod_single_mark" in er["notes"]
    assert er["aspect_y_over_x"] is None and "ear_rod_aspect_needs_both_balls" in er["notes"]
    assert ER.analyse(_doc(one, g=(1.0, 1.0)))["aspect_y_over_x"] == pytest.approx(40 / 38)
    assert ER.analyse(_doc(one, g=(0.0, 1.0)))["aspect_y_over_x"] is None
    assert ER.analyse({**_doc(one), "image": {"acquisition": "cbct_synthetic"}})["aspect_y_over_x"] == pytest.approx(40 / 38)
    er = ER.analyse(_doc(one, shape="ring"))
    assert er["aspect_y_over_x"] is None and "ear_rod_not_ball_no_aspect" in er["notes"]
    rng = np.random.default_rng(1)
    tilted = [_ring((500, 400), 44, 38, n=12, sd=0.3, rot_deg=40, rng=rng), _ring((501, 400), 48, 42, n=12, sd=0.3,
                                                                                  rot_deg=40, rng=rng)]
    er = ER.analyse(_doc(tilted))
    assert er["aspect_y_over_x"] is None and "ear_rod_ellipse_rotated" in er["notes"]


def test_a_scanning_device_and_the_geometric_mean():
    """Сканувальний апарат (g = (0, 1)) витягує кожну кульку поза серединною площиною на ≈ ±(w/2)/D — середнє
    геометричне двох кульок по різні боки знімає це до ≈ 0,25 % (фантом: справжнє відношення 1,02)."""
    cfg = load_config()
    a_true = 1.02
    ph = phantom(cfg, np.random.default_rng(3), ear_rods={"edge_sd_px": 1e-6, "n_points": 12}, device_g=(0.0, 1.0),
                 scale_class="none", pixel_spacing_mm=(0.1 * a_true, 0.1))
    er = ER.analyse(ph.doc, cfg)
    single = [m["diameter_px"][0] / m["diameter_px"][1] for m in er["marks"]]
    assert max(abs(s / a_true - 1.0) for s in single) > 0.03            # each ball alone is biased by projection
    assert er["aspect_y_over_x"] == pytest.approx(a_true, rel=0.003)


def test_measure_takes_the_ray_and_the_aspect_from_the_marks(cfg):
    """Вимірювання: промінь — з міток (вихід за схемою, блок ear_rods), без жодного масштабу — відношення кроків з
    кульок (у Монте-Карло N(1, σ) замість U(0,96; 1,04)); теги знімка відомі — лише звірка."""
    ph = phantom(cfg, np.random.default_rng(7), ear_rods={})
    out = measure_case(ph.doc, cfg, sigma_mm=0.5, samples=600)
    jsonschema.validate(out, OUT_SCHEMA)
    er = out["ear_rods"]
    assert er["central_ray_used"] and out["rotation"]["projection"]["central_ray"] == er["central_ray_source"]
    assert er["central_ray_px"] == pytest.approx(ph.ear_rods["center_px"], abs=1.5)
    assert not er["aspect_used"] and er["aspect_check"]["known"] == pytest.approx(1.0)
    a_true = 1.03
    ph2 = phantom(cfg, np.random.default_rng(8), ear_rods={}, scale_class="none", pixel_spacing_mm=(0.1 * a_true, 0.1))
    out2 = measure_case(ph2.doc, cfg, sigma_mm=0.5, samples=600)
    jsonschema.validate(out2, OUT_SCHEMA)
    sc = out2["scale"]
    assert sc["pixel_aspect_source"] == "ear_rod_ellipse" and not sc["pixel_aspect_assumed"]
    assert sc["pixel_aspect_y_over_x"] == pytest.approx(a_true, abs=3 * sc["pixel_aspect_sd_rel"])
    assert out2["uncertainty"]["aspect_ratio_sd_rel"] == pytest.approx(sc["pixel_aspect_sd_rel"])
    assert out2["uncertainty"]["aspect_ratio_range"] is None and out2["ear_rods"]["aspect_used"]
    assert "pixel_aspect_assumed_square" not in out2["flags"] and "pixel_aspect_from_ear_rods" in out2["flags"]
    # without the marks: 1 : 1 and the uniform range of Ж5
    d0 = copy.deepcopy(ph2.doc)
    d0.pop("ear_rods")
    out0 = measure_case(d0, cfg, sigma_mm=0.5, samples=600)
    assert out0["scale"]["pixel_aspect_assumed"] and out0["uncertainty"]["aspect_ratio_range"] == [0.96, 1.04]
    assert out0["ear_rods"] is None


def test_the_marks_against_the_tags_and_the_film_photo(cfg):
    """Теги відомі (А1 — діють вони): кульки розходяться понад 2 % і понад свій шум — позначка й повідомлення, мм не
    ховаються. Фото плівки з корекцією без похибки відношення — похибка з кульок (З7)."""
    ph = phantom(cfg, np.random.default_rng(9), ear_rods={"edge_sd_px": 0.05, "n_points": 12})
    doc = copy.deepcopy(ph.doc)
    for m in doc["ear_rods"]["marks"]:                    # the balls say rows are 5 % longer than the tags do
        m["outline_px"] = [[x, 400.0 + (y - 400.0) / 1.05] for x, y in m["outline_px"]]
    out = measure_case(doc, cfg, sigma_mm=0.5, samples=600)
    assert "ear_rod_aspect_disagrees" in out["flags"] and out["scale"]["status"] == "absolute"
    assert any("кульок олив розходиться з тегами" in m for m in out["messages_uk"])
    film = copy.deepcopy(ph.doc)
    film["scale"] = {"method": "none"}
    film["image"].update(acquisition="film_photo", perspective_corrected=True)
    out = measure_case(film, cfg, sigma_mm=0.5, samples=600)
    assert out["scale"]["pixel_aspect_source"] == "ear_rod_ellipse"
    assert any("з кульок олив" in m for m in out["messages_uk"]) and "film_photo_aspect_uncertain" not in out["flags"]
    rough = copy.deepcopy(film)
    rng = np.random.default_rng(2)
    for m in rough["ear_rods"]["marks"]:                  # a rough tracing: the error of the ratio above 4 %
        m["outline_px"] = (np.asarray(m["outline_px"]) + rng.normal(0, 6.0, (len(m["outline_px"]), 2))).tolist()
    out = measure_case(rough, cfg, sigma_mm=0.5, samples=600)
    assert out["scale"]["pixel_aspect_source"] == "ear_rod_ellipse" and out["scale"]["pixel_aspect_sd_rel"] > 0.03
    assert "film_photo_aspect_uncertain" in out["flags"]                    # 1,96 σ > 4 %: no z (З7)
    assert all((m.get("norm") or {}).get("z") is None for m in out["measurements"].values())


def test_inputs_rules_and_the_fallback(cfg):
    """Формат 1.0 мітки не знає; нескінченні точки — помилка; промінь з міток заміняє central_ray_px (позначка);
    мітки, що не визначають промінь, — Po + зсув (Ж2)."""
    ph = phantom(cfg, np.random.default_rng(7), ear_rods={})
    d10 = copy.deepcopy(ph.doc)
    d10["version"] = "1.0"
    d10.pop("study", None)
    with pytest.raises(InputError):
        validate_input(d10)
    bad = copy.deepcopy(ph.doc)
    bad["ear_rods"]["marks"][0]["outline_px"][0] = [float("nan"), 1.0]
    with pytest.raises(InputError):
        validate_input(bad)
    both = copy.deepcopy(ph.doc)
    both["central_ray_px"], both["central_ray_source"] = [10.0, 10.0], "other"
    out = measure_case(both, cfg, sigma_mm=0.5, samples=600)
    assert "central_ray_px_ignored_ear_rods" in out["flags"] and out["ear_rods"]["central_ray_used"]
    apart = copy.deepcopy(ph.doc)
    m0 = apart["ear_rods"]["marks"]
    m0[1]["outline_px"] = (np.asarray(m0[0]["outline_px"]) + (80.0, 0.0)).tolist()    # same size, 8 mm apart
    frame, _ = frame_from_input(apart, cfg)
    pts = {c: frame.to_model(np.asarray(v["px"], float)) for c, v in apart["landmarks"].items()}
    proj = B.projection(cfg, apart, pts, set(), frame, 1.0 / 0.1 / 10.0)
    assert proj.center_source == "Po_offset"
    out = measure_case(apart, cfg, sigma_mm=0.5, samples=600)
    assert "ear_rods_ray_undetermined" in out["flags"] and not out["ear_rods"]["central_ray_used"]


def test_check_config_and_the_phantom_check(cfg, tmp_path):
    """Налаштування ear_rods перевіряє check-config; перевірку на фантомах відтворює `dentalceph ear-rods-check`
    (тут — крихітна)."""
    r = ear_rods_check(cfg, n=2, samples=600)
    ray = r["ray"]
    assert sum(ray["sources"].values()) == 2 and ray["used"] == 2 - ray["sources"].get("none", 0) >= 1
    assert sum(v["n"] for v in ray["ear_rods"]["by_axes"].values()) == ray["used"]
    assert ray["ear_rods"]["error_rms_mm"] < 2.0 and ray["ear_rods"]["g_weighted_error_rms_mm"] is not None
    assert r["aspect"]["n"] == 2 and r["aspect"]["square"]["error_rms_rel"] is not None
    assert main(["ear-rods-check", "--n", "0"]) == 2
    from dentalceph.config import check_config
    c2 = load_config()
    c2.geometry["ear_rods"] = {"rho_min_sigma": -1}
    assert any("ear_rods.rho_min_sigma" in p for p in check_config(c2))
    c2.geometry["ear_rods"] = {"rho_min_sigma": 3, "extra": 1}
    assert any("ear_rods — лише" in p for p in check_config(c2))
