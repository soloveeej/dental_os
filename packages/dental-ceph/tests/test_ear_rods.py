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
    чесною σ ≈ √(ρ² + 1)·σ центру / (ρ − 1) ≈ 15 σ центру; відношення кроків — середнє геометричне двох кульок; порядок міток у файлі не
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
        sd_c = np.mean([m["center_sd_px"] for m in er["marks"]])
        assert 10.0 < sd.min() / sd_c and sd.max() / sd_c < 25.0       # ≈ √(ρ² + 1) / (ρ − 1) ≈ 15 σ of a centre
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
    розмірів — середина з σ, розширеною на половину розходження (Р15; до неї — Po + зсув)."""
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
    # apart, but the same size: the middle, its σ along x widened by half the 8 px (Р15)
    er = ER.analyse(_doc([_ring(pn, 40, 40, sd=0.2), _ring(pn + (8.0, 0.0), 40, 40, sd=0.2)], shape="ring"))
    assert er["central_ray_axes"] == ["middle_widened", "middle"] and "ear_rods_ray_undetermined" not in er["notes"]
    assert er["central_ray_px"] == pytest.approx((pn + (4.0, 0.0)).tolist(), abs=0.3)
    assert er["central_ray_widened_sd_px"][0] == pytest.approx(4.0, abs=0.3)


def test_the_covariance_of_the_similarity_centre(monkeypatch):
    """Коваріація променя з двох міток — незалежно: числовий Якобіан c = p_ближня + (p_ближня − p_дальня) / (ρ − 1)
    за 8 параметрами обох підгонок, коваріації підгонок — зі спільною σ і t Стьюдента; дисперсію кожної осі
    розширено до інтервалу Філлера для θ = (p_ближня − p_дальня) / (ρ − 1) (його кінці — тут бісекцією нерівності
    (d − θv)² ≤ 1,96²·Var(d − θv), без формули модуля). Мітки 3 / 2 пікселі одна від одної, ρ − 1 ≈ 0,1: поправка
    помітна (> 2 %), але не величезна."""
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

    def parts(th):
        r = th[6:8] / th[2:4]
        d = th[0:2] - th[4:6]
        return th[0:2] + d / (r - 1.0), r, d, d / (r - 1.0)

    def grad(i, h=1e-6):
        cols = []
        for j in range(8):
            e = np.zeros(8)
            e[j] = h
            cols.append((parts(th0 + e)[i] - parts(th0 - e)[i]) / (2 * h))
        return np.stack(cols, axis=-1)

    jac, jr, jd, jt = grad(0), grad(1), grad(2), grad(3)
    c0, r0, d0, t0 = parts(th0)
    sd_r = np.sqrt(np.einsum("ij,jk,ik->i", jr, sig, jr))
    widen = []
    for k in (0, 1):
        v, d = r0[k] - 1.0, d0[k]
        vd, vv, cdv = jd[k] @ sig @ jd[k], jr[k] @ sig @ jr[k], jd[k] @ sig @ jr[k]

        def f(th, v=v, d=d, vd=vd, vv=vv, cdv=cdv):
            return (d - th * v) ** 2 - ER.Z975 ** 2 * (vd - 2.0 * th * cdv + th * th * vv)

        ends = []
        for sgn in (-1.0, 1.0):
            lo, hi = t0[k], t0[k] + sgn * 1.0
            while f(hi) < 0:
                hi = t0[k] + 2.0 * (hi - t0[k])
            for _ in range(200):
                mid = (lo + hi) / 2.0
                lo, hi = (mid, hi) if f(mid) < 0 else (lo, mid)
            ends.append(lo)
        sd_f = (ends[1] - ends[0]) / 2.0 / ER.Z975
        sd_t = math.sqrt(jt[k] @ sig @ jt[k])
        widen.append(max(1.0, sd_f / sd_t))
    assert 1.02 < min(widen) and max(widen) < 1.5
    dg = np.diag(widen)
    want = dg @ jac @ sig @ jac.T @ dg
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
    assert any("кульок олив розходиться з відомим" in m for m in out["messages_uk"])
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
    мітки однакового розміру, що розійшлися на 8 мм, — середина з σ, розширеною на половину розходження (Р15; до
    неї — Po + зсув)."""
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
    assert proj.center_source != "Po_offset"                                    # Р15: the widened middle
    out = measure_case(apart, cfg, sigma_mm=0.5, samples=600)
    assert "ear_rods_centres_apart_middle_widened" in out["flags"] and out["ear_rods"]["central_ray_used"]
    assert out["ear_rods"]["central_ray_axes"] == ["middle_widened", "middle"]
    assert out["ear_rods"]["central_ray_widened_sd_px"][0] == pytest.approx(40.0, abs=0.5)
    assert any("розширено на половину розходження" in m for m in out["messages_uk"])


# ---------------------------------------------------------------- огляд кроку 4 (окремий агент)

def _widths(out):
    w = {}
    for k, m in out["measurements"].items():
        ci = (m.get("uncertainty") or {}).get("ci95")
        if ci:
            w[k] = ci[1] - ci[0]
    return w


def _noisy_ring(rng, c, a, b, n, sd):
    t = rng.uniform(0, 2 * math.pi) + np.arange(n) * 2 * math.pi / n + rng.uniform(-0.2, 0.2, n)
    return (np.column_stack([c[0] + a * np.cos(t), c[1] + b * np.sin(t)]) + rng.normal(0, sd, (n, 2))).tolist()


def test_review_film_photo_with_its_own_aspect_error(cfg):
    """Огляд, S1: фото плівки з корекцією й власною похибкою відношення (aspect_error_rel) — джерело відношення —
    корекція (1 ± e, З7), кульки — лише звірка; раніше значення бралося з кульок, а смуга — з корекції, і 95 %
    інтервал з e = 1 % містив правду в 44 % знімків."""
    ph = phantom(cfg, np.random.default_rng(9), ear_rods={"edge_sd_px": 0.05, "n_points": 12})
    film = copy.deepcopy(ph.doc)
    film["scale"] = {"method": "none"}
    film["image"].update(acquisition="film_photo", perspective_corrected=True, aspect_error_rel=0.01)
    out = measure_case(film, cfg, sigma_mm=0.5, samples=600)
    jsonschema.validate(out, OUT_SCHEMA)
    sc = out["scale"]
    assert sc["pixel_aspect_source"] != "ear_rod_ellipse" and sc["pixel_aspect_y_over_x"] == pytest.approx(1.0)
    assert out["uncertainty"]["aspect_ratio_range"] == pytest.approx([0.99, 1.01])
    assert out["uncertainty"]["aspect_ratio_sd_rel"] is None and not out["ear_rods"]["aspect_used"]
    assert sc["ear_rod_aspect_check"]["known"] == pytest.approx(1.0)
    assert "ear_rod_aspect_disagrees" not in out["flags"]          # the balls agree with the correction here


def test_review_the_check_needs_both_conditions():
    """Огляд (мутація «і → або»): звірка з відомим відношенням — позначка лише тоді, коли розбіжність і понад 2 %
    (А1), і понад 1,96 σ еліпса."""
    from dentalceph.measure import _ear_rod_aspect_check
    for a, sd, flagged in ((1.03, 0.02, False), (1.015, 0.005, False), (1.03, 0.01, True), (0.97, 0.01, True)):
        info = {"flags": []}
        _ear_rod_aspect_check(info, {"aspect_y_over_x": a, "aspect_sd_rel": sd}, 1.0)
        assert ("ear_rod_aspect_disagrees" in info["flags"]) is flagged
        assert info["ear_rod_aspect_check"]["rel_difference"] == pytest.approx(a - 1.0)


def test_review_tags_first_flags_and_an_input_that_says_ellipse(cfg):
    """Огляд (А1, M3): відношення з тегу без кроку пікселя — діє тег, кульки — звірка; причини, чому кульки
    відношення не дали, — у прапорцях лише тоді, коли відношення нізвідки не відоме; файл, що сам каже «з еліпса
    олив» і несе мітки, — відношення з самих міток, з їхньою σ."""
    a_true = 1.03
    ph = phantom(cfg, np.random.default_rng(8), ear_rods={"edge_sd_px": 0.05, "n_points": 12}, scale_class="none",
                 pixel_spacing_mm=(0.1 * a_true, 0.1))
    tag = copy.deepcopy(ph.doc)
    tag["image"].update(pixel_aspect_y_over_x=1.0, pixel_aspect_source="pixel_aspect_ratio_tag")
    out = measure_case(tag, cfg, sigma_mm=0.5, samples=600)
    sc = out["scale"]
    assert sc["pixel_aspect_y_over_x"] == pytest.approx(1.0) and sc["pixel_aspect_source"] == "pixel_aspect_ratio_tag"
    assert not out["ear_rods"]["aspect_used"] and "ear_rod_aspect_disagrees" in out["flags"]
    assert sc["ear_rod_aspect_check"]["rel_difference"] == pytest.approx(a_true - 1.0, abs=0.01)
    one = copy.deepcopy(tag)
    one["ear_rods"]["marks"] = one["ear_rods"]["marks"][:1]
    out = measure_case(one, cfg, sigma_mm=0.5, samples=600)
    assert "ear_rod_aspect_needs_both_balls" in out["ear_rods"]["notes"]
    assert "ear_rod_aspect_needs_both_balls" not in out["flags"]
    for k in ("pixel_aspect_y_over_x", "pixel_aspect_source"):
        one["image"].pop(k)
    out = measure_case(one, cfg, sigma_mm=0.5, samples=600)
    assert "ear_rod_aspect_needs_both_balls" in out["flags"]
    said = copy.deepcopy(ph.doc)
    said["image"].update(pixel_aspect_y_over_x=1.10, pixel_aspect_source="ear_rod_ellipse")
    out = measure_case(said, cfg, sigma_mm=0.5, samples=600)
    jsonschema.validate(out, OUT_SCHEMA)
    sc = out["scale"]
    assert "pixel_aspect_input_from_ear_rods_recomputed" in out["flags"] and out["ear_rods"]["aspect_used"]
    assert sc["pixel_aspect_y_over_x"] == pytest.approx(a_true, rel=0.01) and sc["pixel_aspect_sd_rel"] > 0
    assert any("з кульок олив (теги" in m for m in out["messages_uk"])


def test_review_the_monte_carlo_takes_both_sigmas(cfg, monkeypatch):
    """Огляд (мутації «Монте-Карло без σ кульок», «без коваріації променя», «model_cov хибний»): коваріація променя
    в модельних одиницях — та сама, що через незалежний числовий Якобіан кадру (віддзеркалений профіль, різні кроки
    рядків і стовпців), і саме з нею Монте-Карло тягне промінь; σ відношення кроків з кульок у 10 разів більша —
    інтервали кутів ширші."""
    ph = phantom(cfg, np.random.default_rng(7), ear_rods={}, pixel_spacing_mm=(0.11, 0.1))
    doc = copy.deepcopy(ph.doc)
    doc["image"]["profile"] = "left"
    frame, _ = frame_from_input(doc, cfg)
    assert frame.mirrored
    pts = {c: frame.to_model(np.asarray(v["px"], float)) for c, v in doc["landmarks"].items()}
    er = ER.analyse(doc, cfg)
    proj = B.projection(cfg, doc, pts, set(), frame, 1.0)
    c0, h = np.asarray(er["central_ray_px"], float), 1e-3
    jac = np.column_stack([(frame.to_model(c0 + e) - frame.to_model(c0 - e)) / (2 * h)
                           for e in (np.array([h, 0.0]), np.array([0.0, h]))])
    want = jac @ np.asarray(er["central_ray_cov_px"], float) @ jac.T
    assert proj.center_source == er["central_ray_source"]
    assert np.allclose(proj.center_cov, want, rtol=1e-6, atol=1e-15)
    draws = proj.sample(np.random.default_rng(0), 40000)["c"]
    assert np.allclose(np.cov(draws.T), want, rtol=0.05, atol=0.05 * float(np.max(np.diag(want))))
    a_true = 1.03
    ph2 = phantom(cfg, np.random.default_rng(8), ear_rods={}, scale_class="none", pixel_spacing_mm=(0.1 * a_true, 0.1))
    base = _widths(measure_case(ph2.doc, cfg, sigma_mm=0.5, samples=600))
    orig = ER.analyse

    def wide(doc_, cfg_=None):
        r = orig(doc_, cfg_)
        if r is not None and r.get("aspect_sd_rel") is not None:
            r["aspect_sd_rel"] *= 10.0
        return r

    monkeypatch.setattr(ER, "analyse", wide)
    wider = _widths(measure_case(ph2.doc, cfg, sigma_mm=0.5, samples=600))
    ratios = [wider[k] / base[k] for k in base if k in wider and base[k] > 0]
    assert sum(r_ > 1.2 for r_ in ratios) >= len(ratios) // 2


def test_review_the_film_rule_takes_1_96_sigma(cfg, monkeypatch):
    """Огляд (мутація «1σ замість 1,96σ»): фото плівки без власної похибки відношення — похибка 1,96 σ кульок для
    правила З7: σ 2,5 % → 4,9 % > 4 % — без z; σ 1,5 % → 2,9 % — z з невизначеністю."""
    ph = phantom(cfg, np.random.default_rng(9), ear_rods={"edge_sd_px": 0.05, "n_points": 12})
    film = copy.deepcopy(ph.doc)
    film["scale"] = {"method": "none"}
    film["image"].update(acquisition="film_photo", perspective_corrected=True)
    orig = ER.analyse
    for sd, no_z in ((0.025, True), (0.015, False)):
        def fixed(doc_, cfg_=None, sd=sd):
            r = orig(doc_, cfg_)
            if r is not None and r.get("aspect_sd_rel") is not None:
                r["aspect_sd_rel"] = sd
            return r

        monkeypatch.setattr(ER, "analyse", fixed)
        out = measure_case(film, cfg, sigma_mm=0.5, samples=600)
        assert ("film_photo_aspect_uncertain" in out["flags"]) is no_z
        if not no_z:
            assert any("±2.9%" in m for m in out["messages_uk"])


def test_review_the_sigmas_of_the_aspect_and_the_semi_axes():
    """Огляд (мутації дисперсії відношення): 95 % інтервали відношення кроків з двох кульок і півосей мітки
    покривають ≈ 95 % (кульки 30 / 33 пікселі, 8 точок, шум 0,7 пікселя)."""
    rng = np.random.default_rng(6)
    a_true, used, ok_a, ok_s, n_s = 1.02, 0, 0, 0, 0
    for _ in range(1200):
        marks = [_noisy_ring(rng, (500, 400), 30.0, 30.0 * a_true, 8, 0.7),
                 _noisy_ring(rng, (520, 390), 33.0, 33.0 * a_true, 8, 0.7)]
        er = ER.analyse(_doc(marks))
        if er["aspect_y_over_x"] is not None:
            used += 1
            ok_a += abs(math.log(er["aspect_y_over_x"]) + math.log(a_true)) <= ER.Z975 * er["aspect_sd_rel"]
        for m in er["marks"]:
            a = 30.0 if m["role"] == "near" else 33.0
            n_s += 1
            ok_s += abs(m["diameter_px"][0] / 2.0 - a) <= ER.Z975 * m["diameter_sd_px"][0] / 2.0
    assert used > 900
    assert 0.915 <= ok_a / used <= 0.968 and 0.93 <= ok_s / n_s <= 0.97


def test_review_coverage_of_the_similarity_centre():
    """Огляд: покриття 95 % інтервалу центру подібності по осі — вісь олив на промені й зсунута на 50 пікселів
    (ρ − 1 = 0,1, 8 точок, шум 0,7 пікселя): поправка Філлера тримає ≈ 94–98 %."""
    for off in (0.0, 50.0):
        rng = np.random.default_rng(5)
        ok = n = 0
        for _ in range(300):
            c, delta, rho = np.array([600.0, 500.0]), np.array([off, -off]), 1.1
            near = _noisy_ring(rng, c + delta, 30.0, 30.0, 8, 0.7)
            far = _noisy_ring(rng, c + rho * delta, 33.0, 33.0, 8, 0.7)
            er = ER.analyse(_doc([near, far], shape="ring"))
            for k in (0, 1):
                if er["central_ray_px"] is not None and er["central_ray_axes"][k] == "similarity":
                    n += 1
                    ok += abs(er["central_ray_px"][k] - c[k]) <= ER.Z975 * math.sqrt(er["central_ray_cov_px"][k][k])
        assert n > 300 and 0.92 <= ok / n <= 0.995


def test_review_fits_stationary_sizes_consistent_null_and_messages(cfg):
    """Огляд (m1–m5): прийнята підгонка — у стаціонарній точці (короткі дуги теж); дальня мітка помітно менша по осі
    — розміри суперечать проєкції, променя з міток немає; ``ear_rods: null`` у форматі 1.1 — як без міток;
    повідомлення про промінь, коли й запасного немає; ``ear-rods-check`` перевіряє вибірки й σ."""
    rng = np.random.default_rng(3)
    accepted = 0
    for _ in range(300):
        span = rng.uniform(math.radians(90), math.radians(200))
        t = rng.uniform(0, 2 * math.pi) + np.linspace(0.0, span, 8)
        pts = np.column_stack([500 + 30 * np.cos(t), 400 + 34 * np.sin(t)]) + rng.normal(0, 0.7, (8, 2))
        f = ER.fit_outline(pts)
        if not f["ok"]:
            assert f["reason"] in ("fit_not_converged", "not_an_ellipse", "degenerate")
            continue
        accepted += 1
        e, jac = ER._residuals(pts, np.array(f["center_px"] + f["semi_axes_px"]))
        assert float(np.linalg.norm(jac.T @ e)) <= 1e-6 * float(np.linalg.norm(jac)) * float(np.linalg.norm(e)) + 1e-9
    assert accepted > 150
    rng = np.random.default_rng(1)
    er = ER.analyse(_doc([_ring((500, 400), 30, 33, n=10, sd=0.2, rng=rng), _ring((500, 400), 33, 30, n=10, sd=0.2,
                                                                                 rng=rng)], shape="ring"))
    assert "ear_rods_sizes_inconsistent" in er["notes"] and er["central_ray_px"] is None
    ph = phantom(cfg, np.random.default_rng(7), ear_rods={})
    none = copy.deepcopy(ph.doc)
    none["ear_rods"] = None
    validate_input(none)
    assert measure_case(none, cfg, sigma_mm=0.5, samples=600)["ear_rods"] is None
    apart = copy.deepcopy(ph.doc)
    m0 = apart["ear_rods"]["marks"]
    o0 = np.asarray(m0[0]["outline_px"], float)
    cen = o0.mean(axis=0)
    m0[1]["outline_px"] = (cen + (o0 - cen) * (0.8, 1.3)).tolist()    # the far mark smaller along x: no ray (Р15 aside)
    apart["landmarks"].pop("Po")
    out = measure_case(apart, cfg, sigma_mm=0.5, samples=600)
    assert "ear_rods_sizes_inconsistent" in out["flags"] and not out["ear_rods"]["central_ray_used"]
    assert any("запасного променя теж немає" in m for m in out["messages_uk"])
    assert main(["ear-rods-check", "--n", "1", "--samples", "0"]) == 2
    assert main(["ear-rods-check", "--n", "1", "--sigma-mm", "0"]) == 2


def test_check_config_and_the_phantom_check(cfg, tmp_path):
    """Налаштування ear_rods перевіряє check-config; перевірку на фантомах відтворює `dentalceph ear-rods-check`
    (тут — крихітна)."""
    r = ear_rods_check(cfg, n=2, samples=600)
    ray = r["ray"]
    assert sum(ray["sources"].values()) == 2 and ray["used"] == 2 - ray["sources"].get("none", 0) >= 1
    assert sum(v["n"] for v in ray["ear_rods"]["by_axes"].values()) == ray["used"]
    assert ray["ear_rods"]["error_rms_mm"] < 2.0 and ray["ear_rods"]["g_weighted_error_rms_mm"] is not None
    assert ray["rotation"]["n"] <= 2 and {"levels_differ", "psi_apart_deg", "psi_apart_deg_per_mm"} <= set(ray["rotation"])
    assert r["aspect"]["n"] == 2 and r["aspect"]["square"]["error_rms_rel"] is not None
    assert main(["ear-rods-check", "--n", "0"]) == 2
    from dentalceph.config import check_config
    c2 = load_config()
    c2.geometry["ear_rods"] = {"rho_min_sigma": -1}
    assert any("ear_rods.rho_min_sigma" in p for p in check_config(c2))
    c2.geometry["ear_rods"] = {"rho_min_sigma": 3, "extra": 1}
    assert any("ear_rods — лише" in p for p in check_config(c2))
