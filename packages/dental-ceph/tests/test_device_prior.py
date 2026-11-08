"""Л5 (етап 2, крок 3): апостеріорне g апарата — апріорне нового знімка того самого апарата.  Файл апарата
(``device-g --write``) несе правдоподібність g кожного знімка без апріорного; ``measure --device-g`` бере добуток решти
знімків (без самого знімка), лише для того самого ключа апарата й того самого D; у Монте-Карло g — з сітки апарата;
власна 95 % область g знімка, що не торкається 95 % області апарата, — конфлікт: рівномірне апріорне й позначка.
Апарати й знімки — фантоми з відомим g."""

import json
import math
from pathlib import Path

import jsonschema
import numpy as np
import pytest

from dentalceph import bilateral as B
from dentalceph import device_prior as DP
from dentalceph.cli import main
from dentalceph.geometry import doubling as D
from dentalceph.measure import measure_case, write_case
from dentalceph.validation import phantom

KEY = "0123456789abcdef"
D_MM = 1500.0
OUT_SCHEMA = json.loads((Path(__file__).resolve().parents[1] / "src" / "dentalceph" / "schema" / "ceph.schema.json")
                        .read_text(encoding="utf-8"))


def _valid(out):
    """Огляд кроку 3 (1): вихід з апріорним апарата — за власною схемою (prior device_grid)."""
    jsonschema.validate(out, OUT_SCHEMA)
    return out


def _ph(cfg, seed, g, p_two=1.0, key=KEY, d_mm=D_MM, cid=None):
    ph = phantom(cfg, np.random.default_rng(seed), case_id=cid or f"PH{seed:06d}", p_two=p_two, device_g=g,
                 device_d_mm=d_mm, d_in_input=True)
    ph.doc.update(version="1.1", study="ceph")
    if key is not None:
        ph.doc["image"]["device_key"] = key
    ph.doc["image"]["sha256"] = f"{seed:064x}"
    return ph


def _sharp_device(g0, n=3, se=0.01, key=KEY, d_mm=D_MM, d_known=True) -> dict:
    """Файл апарата з n записами, кожен — гострий гаусіан правдоподібності g біля g0 (SE ``se``)."""
    H = np.eye(2) / se ** 2
    comp = {"H": H.tolist(), "b": (H @ np.asarray(g0, float)).tolist(), "chi2_min": 0.0, "log_weight": 0.0, "rank": 2}
    doc = {"format": DP.FORMAT, "version": DP.VERSION, "module_version": "test", "device_key": key,
           "d_device_mm": d_mm, "d_known": d_known,
           "entries": [{"case_id": f"DEVX{i:04d}", "study": "ceph", "image_sha256": f"{i + 1:064x}",
                        "g_estimate": {"components": [comp], "d_ref_mm": d_mm}} for i in range(n)],
           "summary": {}}
    DP.validate(doc)
    doc["_sha256"] = "f" * 64
    return doc


# --------------------------------------------------------------------------------------------- the grid of І5
def test_grid_density_region_and_sampling():
    """Густина нормована (Σ exp · w = 1); 95 % область гострої густини мала й містить моду, пласкої — уся коробка;
    вибірки g — із сітки, у [0, 1], із середнім густини."""
    pts, wt = D._grid(2)
    flat = D.grid_log_density(np.zeros(len(pts)))
    assert float(np.sum(np.exp(flat) * wt)) == pytest.approx(1.0)
    assert D.hpd_mask(flat).all()
    m = D.g_prior_moments(flat)
    assert m["mean"] == pytest.approx([0.5, 0.5], abs=1e-6) and m["rms"] == pytest.approx([math.sqrt(1 / 3)] * 2, abs=1e-4)
    dev = _sharp_device((0.3, 0.8), n=1, se=0.03)
    ll, n = D.g_log_likelihood([e["g_estimate"] for e in dev["entries"]], D_MM)
    lp = D.grid_log_density(ll)
    mask = D.hpd_mask(lp)
    i0 = int(np.argmax(lp))
    assert n == 1 and mask[i0] and 0.005 < mask.mean() < 0.05
    assert np.allclose(pts[i0], (0.3, 0.8), atol=0.011)
    g = B.sample_g_grid(np.random.default_rng(0), lp, 20000)
    assert g.min() >= 0.0 and g.max() <= 1.0 and g.mean(0) == pytest.approx([0.3, 0.8], abs=0.005)
    assert g.std(0) == pytest.approx([0.03, 0.03], rel=0.1)
    u = B.sample_g_grid(np.random.default_rng(1), flat, 20000)
    assert u.mean(0) == pytest.approx([0.5, 0.5], abs=0.01) and u.std(0) == pytest.approx([0.2887] * 2, abs=0.01)


def test_bayes_factor_against_uniform():
    """Лише для звіту: знімок без інформації про g — log10 BF = 0; g знімка там, де густина апарата, — додатний; там,
    де її немає, — від'ємний."""
    pts, _ = D._grid(2)
    dev = _sharp_device((0.3, 0.8), n=1, se=0.03)
    lp = D.grid_log_density(D.g_log_likelihood([e["g_estimate"] for e in dev["entries"]], D_MM)[0])
    assert D.g_log10_bayes_factor(np.zeros(len(pts)), lp) == pytest.approx(0.0, abs=1e-9)
    near = -0.5 * np.sum((pts - (0.3, 0.8)) ** 2, axis=1) / 0.05 ** 2
    far = -0.5 * np.sum((pts - (0.9, 0.1)) ** 2, axis=1) / 0.05 ** 2
    assert D.g_log10_bayes_factor(near, lp) == pytest.approx(math.log10(0.05 ** 2 / (0.05 ** 2 + 0.03 ** 2)
                                                                        / (2 * math.pi * 0.05 ** 2)), abs=0.02)
    assert D.g_log10_bayes_factor(far, lp) < -10


def test_a_rescaled_image_keeps_its_own_d():
    """Знімок, виміряний при своєму D, переводиться до D апарата: подвоєння бачить лише g / D, тож g апарата =
    g знімка · D_dev / D_i (К5)."""
    dev = _sharp_device((0.4, 0.4), n=1, se=0.02, d_mm=1600.0)
    ll, _ = D.g_log_likelihood([e["g_estimate"] for e in dev["entries"]], 1500.0)
    pts, _ = D._grid(2)
    assert np.allclose(pts[int(np.argmax(ll))], (0.4 * 1500 / 1600,) * 2, atol=0.011)


# -------------------------------------------------------------------------------------------- the case's prior
def test_prior_for_case_rules():
    """Без самого знімка (sha256 пікселів чи ID зі знімком); інший ключ апарата, інше D чи D відоме лише в одного —
    без апріорного й з позначкою; лише сам знімок у файлі — без апріорного; g відоме — апріорне не потрібне; без
    ключа в обох — з позначкою «апарат не перевірено»."""
    dev = _sharp_device((0.3, 0.8), n=3)
    doc = {"case_id": "DEVX0001", "study": "ceph", "image": {"sha256": "0" * 63 + "9", "device_key": KEY},
           "scale": {"source_to_midsagittal_mm": D_MM}}
    prior, info, flags = DP.prior_for_case(dev, doc)
    assert prior is not None and (info["n_images"], info["self_excluded"]) == (2, 1) and flags == []
    doc2 = {**doc, "case_id": "OTHER001", "image": {**doc["image"], "sha256": f"{3:064x}"}}
    assert DP.prior_for_case(dev, doc2)[1]["self_excluded"] == 1
    for ch, reason, flag in (
            ({"image": {**doc["image"], "device_key": "f" * 16}}, "other_device", "device_g_prior_other_device"),
            ({"image": {"sha256": doc["image"]["sha256"]}}, "other_device", "device_g_prior_other_device"),
            ({"scale": {"source_to_midsagittal_mm": 1440.0}}, "other_d", "device_g_prior_other_d"),
            ({"scale": {}}, "other_d", "device_g_prior_other_d")):
        p_, i_, f_ = DP.prior_for_case(dev, {**doc, **ch})
        assert p_ is None and i_["reason"] == reason and flag in f_, ch
    one = _sharp_device((0.3, 0.8), n=1)
    p_, i_, f_ = DP.prior_for_case(one, {**doc, "case_id": "DEVX0000"})
    assert p_ is None and i_["reason"] == "empty" and "device_g_prior_empty" in f_
    assert DP.prior_for_case(dev, {**doc, "scale": {**doc["scale"], "projection_g": [1.0, 1.0]}})[1]["reason"] == \
        "g_known"
    nokey = _sharp_device((0.3, 0.8), key=None)
    p_, _, f_ = DP.prior_for_case(nokey, {**doc, "image": {"sha256": doc["image"]["sha256"]}})
    assert p_ is not None and f_ == ["device_g_prior_device_unverified"]
    with pytest.raises(DP.DeviceGError):
        DP.validate({**dev, "entries": [{"case_id": "Ivan", "study": "ceph", "image_sha256": None,
                                         "g_estimate": dev["entries"][0]["g_estimate"]}]})


# ------------------------------------------------------------------------------------------------ measurement
def test_measure_uses_the_device_prior(cfg):
    """Одна пара контурів: g не визначається з самого знімка — з апріорним апарата g бере значення апарата, діапазон
    ротації не ширший, у Монте-Карло g — з сітки (позначка); правдоподібність g для накопичення — без апріорного."""
    ph = _ph(cfg, 11, (0.3, 0.8), p_two=0.0)
    lm = ph.doc["landmarks"]
    lm["Go"]["pair_px"] = lm["Go"].get("pair_px") or [lm["Go"]["px"], [lm["Go"]["px"][0] + 25.0, lm["Go"]["px"][1] + 4.0]]
    lm["Go"].pop("contours", None)
    dev = _sharp_device((0.3, 0.8))
    base = measure_case(ph.doc, cfg, sigma_mm=0.5, samples=600)
    withp = _valid(measure_case(ph.doc, cfg, sigma_mm=0.5, samples=600, device_g=dev))
    gp = withp["rotation"]["g_prior"]
    assert gp["used"] and not gp["conflict"] and gp["n_images"] == 3 and gp["device_key"] == KEY
    assert isinstance(gp["log10_bayes_factor"], float) and 0.0 < gp["own_region95_share"] <= 1.0
    assert gp["mean"] == pytest.approx([0.3, 0.8], abs=0.01)
    assert withp["rotation"]["g_estimate"]["prior"] == "device_grid"
    assert withp["rotation"]["g_estimate"]["value"] == pytest.approx([0.3, 0.8], abs=0.02)
    assert "projection_g_device_prior" in withp["flags"] and "projection_g_unknown" not in withp["flags"]
    rb, rw = base["rotation"]["psi_range_deg"], withp["rotation"]["psi_range_deg"]
    assert rw[1] - rw[0] <= rb[1] - rb[0] + 1e-9
    # the likelihood kept for the device — the σ of the uniform prior either way (h is refitted: to ~10⁻⁵)
    for cb, cw in zip(base["rotation"]["g_estimate"]["components"], withp["rotation"]["g_estimate"]["components"]):
        assert np.allclose(cb["H"], cw["H"], rtol=1e-4) and np.allclose(cb["b"], cw["b"], rtol=1e-4, atol=1e-6)


def test_a_conflicting_image_falls_back_to_uniform(cfg):
    """Інформативний знімок (кілька пар) з g ≈ (0,9; 0,9) і файл апарата з g ≈ (0,05; 0,05): 95 % області не
    перетинаються — знімок виміряно з рівномірним апріорним, позначка й повідомлення; той самий файл зі знімком без
    інформації про g — без конфлікту."""
    dev = _sharp_device((0.05, 0.05), se=0.005)
    out = None
    for seed in range(40, 60):
        ph = _ph(cfg, seed, (0.9, 0.9), p_two=1.0)
        o = measure_case(ph.doc, cfg, sigma_mm=0.5, samples=600, device_g=dev)
        if (o["rotation"].get("g_prior") or {}).get("conflict"):
            out = o
            break
    assert out is not None, "no informative phantom among the seeds"
    gp = out["rotation"]["g_prior"]
    _valid(out)
    assert gp["used"] is False and gp["reason"] == "conflict" and "device_g_prior_conflict" in out["flags"]
    assert {a["parameter"] for a in out["assumptions"]} >= {"device_g_prior.conflict_rule",
                                                             "device_g_prior.same_d_within_rel"}
    assert gp["log10_bayes_factor"] < 0.0
    assert out["rotation"]["g_estimate"]["prior"] == "uniform"
    assert any("не узгоджується з g апарата" in m for m in out["messages_uk"])
    flat = _ph(cfg, 7, (0.9, 0.9), p_two=0.0)
    o2 = measure_case(flat.doc, cfg, sigma_mm=0.5, samples=600, device_g=dev)
    assert (o2["rotation"].get("g_prior") or {}).get("used") is True
    assert o2["rotation"]["g_prior"]["log10_bayes_factor"] is None       # no pairs — no likelihood of g at all


def test_a_refused_prior_is_reported(cfg):
    ph = _ph(cfg, 12, (0.3, 0.8), p_two=0.5)
    out = _valid(measure_case(ph.doc, cfg, sigma_mm=0.5, samples=600,
                              device_g=_sharp_device((0.3, 0.8), key="f" * 16)))
    assert out["rotation"]["g_prior"] == {**out["rotation"]["g_prior"], "used": False, "reason": "other_device"}
    assert "device_g_prior_other_device" in out["flags"]
    assert any("від іншого апарата" in m for m in out["messages_uk"])


# --------------------------------------------------------------------------------------------------------- CLI
def test_device_g_writes_the_file_and_measure_reads_it(tmp_path, cfg, capsys):
    """device-g --write: файл апарата з усіма знімками з правдоподібністю g; знімки різних апаратів — помилка;
    measure --device-g бере його без самого знімка."""
    outs = []
    for seed in range(20, 26):
        ph = _ph(cfg, seed, (0.3, 0.8))
        o = measure_case(ph.doc, cfg, sigma_mm=0.5, samples=500)
        outs.append(write_case(o, tmp_path / "res"))
    dev_p = tmp_path / "devices_g" / "dev.json"
    assert main(["device-g", *map(str, outs), "--source-distance-mm", str(D_MM), "--write", str(dev_p)]) == 0
    dev = json.loads(dev_p.read_text(encoding="utf-8"))
    DP.validate(dev)
    assert dev["device_key"] == KEY and dev["d_known"] and len(dev["entries"]) >= 4
    assert "Ivan" not in dev_p.read_text(encoding="utf-8")
    capsys.readouterr()
    other = json.loads(outs[0].read_text(encoding="utf-8"))
    other["image"]["device_key"] = "f" * 16
    other_p = tmp_path / "other.json"
    other_p.write_text(json.dumps(other), encoding="utf-8")
    assert main(["device-g", str(outs[1]), str(other_p)]) == 2
    assert "різних апаратів" in capsys.readouterr().out
    # measure one of the device's own images with the file: itself excluded
    ph = _ph(cfg, 20, (0.3, 0.8))
    lm_p = tmp_path / "lm.json"
    lm_p.write_text(json.dumps(ph.doc), encoding="utf-8")
    assert main(["measure", str(lm_p), "--out", str(tmp_path / "m"), "--device-g", str(dev_p),
                 "--sigma-mm", "0.5", "--samples", "500"]) == 0
    res = json.loads((tmp_path / "m" / "ceph" / f"{ph.doc['case_id']}_ceph.json").read_text(encoding="utf-8"))
    gp = res["rotation"]["g_prior"]
    assert gp["self_excluded"] == 1 and gp["n_images"] == len(dev["entries"]) - 1
    bad = tmp_path / "bad.json"
    bad.write_text("{}", encoding="utf-8")
    assert main(["measure", str(lm_p), "--out", str(tmp_path / "m"), "--device-g", str(bad)]) == 2


def test_the_phantom_check_is_reproducible_by_command(cfg):
    """docs/devices.md: перевірку на фантомах відтворює `dentalceph device-prior-check` (тут — крихітна)."""
    from dentalceph.validation import _other_device_g, device_prior_check

    assert _other_device_g((0.3, 0.8)) == pytest.approx((0.7, 0.2)) and _other_device_g((1.0, 1.0)) == (0.0, 1.0)
    r = device_prior_check(cfg, g=(0.3, 0.8), n_device=3, n_test=2, n_other=1, samples=600)
    assert r["device"]["n"] >= 1 and r["same"]["prior_used"] + r["same"]["conflicts"] <= 2
    assert r["same"]["with"]["n_measurements"] > 0 and 0.0 <= r["same"]["with"]["coverage"] <= 1.0
    assert r["other"]["g"] == pytest.approx([0.7, 0.2])
    assert main(["device-prior-check", "--g", "1.5,0"]) == 2


# ------------------------------------------------------------------------------------------- огляд кроку 3
def test_review_the_prior_is_in_the_fit_and_in_the_assumptions(cfg):
    """Огляд кроку 3 (1, 7, 8, 9): з апріорним вихід валідний, підгонка теж бере його (in_fit), примітка про
    діапазон — з апостеріорним апарата, правила апріорного — у блоці assumptions; з правилом порівняння
    normal_stand_in апріорне апарата заміняє замінник, а не додається до нього."""
    ph = _ph(cfg, 11, (0.3, 0.8), p_two=0.0)
    lm = ph.doc["landmarks"]
    lm["Go"]["pair_px"] = lm["Go"].get("pair_px") or [lm["Go"]["px"], [lm["Go"]["px"][0] + 25.0, lm["Go"]["px"][1] + 4.0]]
    lm["Go"].pop("contours", None)
    dev = _sharp_device((0.3, 0.8))
    out = _valid(measure_case(ph.doc, cfg, sigma_mm=0.5, samples=600, device_g=dev))
    gp, ge = out["rotation"]["g_prior"], out["rotation"]["g_estimate"]
    assert gp["used"] and gp["in_fit"] and ge["prior"] == "device_grid"
    if not ge["determined"]:
        assert "з апостеріорним g апарата" in ge["note_uk"] and "рівномірне апріорне" not in ge["note_uk"]
    params = {a["parameter"]: a for a in out["assumptions"]}
    assert params["device_g_prior.conflict_rule"]["status"] == "verify"
    assert "device_g_prior.keyless_file_accepted" not in params
    # the stand-in of the comparison rule and the device's prior are not both in χ²
    lp = D.grid_log_density(D.g_log_likelihood([e["g_estimate"] for e in dev["entries"]], D_MM)[0])
    a = D._profile(np.array([1.0]), np.array([48.0]), np.zeros(2), (True, True), *(_design_args()), True, 0.0,
                   (np.array([0.5, 0.5]), np.array([0.29, 0.29])), log_prior=lp)
    b = D._profile(np.array([1.0]), np.array([48.0]), np.zeros(2), (True, True), *(_design_args()), True, 0.0,
                   None, log_prior=lp)
    assert np.allclose(a["chi"], b["chi"])


def _design_args():
    """d, w, ex, ey, Bw for one synthetic pair (for _profile)."""
    d = np.array([[2.0, 0.5]])
    w = np.array([[4.0, 4.0]])
    ex = np.array([[0.04, 0.0]])
    ey = np.array([[0.0, 0.027]])
    Bw = np.array([[[96.0, 0.0], [0.0, 96.0]]])
    return d, w, ex, ey, Bw


def test_review_device_file_errors_and_duplicates(tmp_path, cfg, capsys):
    """Огляд кроку 3 (5, 6): файлу немає чи він не JSON — помилка без шляху; NaN — помилка; порожній вхід — помилка;
    той самий знімок двічі — один запис; знімки без ключа — попередження device-g."""
    with pytest.raises(DP.DeviceGError) as e:
        DP.load(tmp_path / "no_such_file.json")
    assert e.value.code == "device_g_unreadable" and "no_such_file" not in str(e.value)
    dev = {k: v for k, v in _sharp_device((0.3, 0.8)).items() if k != "_sha256"}
    bad = json.loads(json.dumps(dev))
    bad["entries"][0]["g_estimate"]["components"][0]["chi2_min"] = float("nan")
    f = tmp_path / "nan.json"
    f.write_text(json.dumps(bad), encoding="utf-8")          # json.dumps writes NaN, json.loads reads it
    with pytest.raises(DP.DeviceGError) as e:
        DP.load(f)
    assert e.value.code == "device_g_invalid"
    with pytest.raises(DP.DeviceGError):
        DP.build([], D_MM, True)
    ph = _ph(cfg, 21, (0.3, 0.8), p_two=1.0)
    o = measure_case(ph.doc, cfg, sigma_mm=0.5, samples=600)
    built = DP.build([o, json.loads(json.dumps(o))], D_MM, True)
    assert len(built["entries"]) == 1 and built["summary"]["duplicates_skipped"] == 1
    lf = tmp_path / "PH000021_landmarks.json"
    lf.write_text(json.dumps(ph.doc), encoding="utf-8")
    assert main(["measure", str(lf), "--out", str(tmp_path / "o"), "--device-g", str(tmp_path / "missing.json")]) == 2
    assert "файл апарата не прочитано" in capsys.readouterr().out
    # keyless results: device-g warns that it cannot check one device
    o2 = json.loads(json.dumps(o))
    o2["image"]["device_key"] = None
    r = tmp_path / "PH000021_ceph.json"
    r.write_text(json.dumps(o2), encoding="utf-8")
    main(["device-g", str(r), "--source-distance-mm", str(D_MM)])
    assert "немає ключа апарата" in capsys.readouterr().out
    assert main(["device-prior-check", "--n-device", "0"]) == 2


def test_review_prior_at_the_image_d_and_the_reader_key(cfg):
    """Огляд кроку 3 (14, 15): записи апарата перераховано на D самого знімка (у межах 2 %); CR чи скан плівки —
    позначка, що ключ — зчитувача чи сканера, а не рентгенівського апарата."""
    dev = _sharp_device((0.4, 0.8), d_mm=D_MM)
    doc = {"case_id": "DEVX0009", "study": "ceph", "image": {"sha256": "a" * 64, "device_key": KEY},
           "scale": {"source_to_midsagittal_mm": D_MM * 1.015}}
    pr, _, flags = DP.prior_for_case(dev, doc)
    m = D.g_prior_moments(pr["log_density"])
    assert m["mean"][0] == pytest.approx(0.4 * 1.015, abs=0.003) and flags == []
    _, _, f2 = DP.prior_for_case(dev, {**doc, "image": {**doc["image"], "dicom_iod": "CR"}})
    assert "device_g_prior_key_of_reader" in f2
    _, _, f3 = DP.prior_for_case(dev, {**doc, "image": {**doc["image"], "acquisition": "film_scan"}})
    assert "device_g_prior_key_of_reader" in f3


def test_review_grid_draws_and_region_mass():
    """Огляд кроку 3 (11): вибірки біля краю коробки не злипаються на g = 0 і 1 (SD гострої густини біля (1, 1) — як
    у самої густини); 95 % область гострої густини тримає ≈ 95 % маси (клітинки трапеції, а не ваги Сімпсона)."""
    pts, _ = D._grid(2)
    sd = 0.02
    lp = D.grid_log_density(-0.5 * np.sum((pts - (1.0, 1.0)) ** 2, axis=1) / sd ** 2)
    g = B.sample_g_grid(np.random.default_rng(3), lp, 40000)
    assert np.mean(g == 1.0) == 0.0 and g.max() <= 1.0
    # a half-normal at the edge: its SD is sd·√(1 − 2/π)
    assert g.std(0) == pytest.approx([sd * math.sqrt(1 - 2 / math.pi)] * 2, rel=0.08)
    for c, s in (((0.5, 0.5), 0.01), ((0.3, 0.8), 0.02), ((0.5, 0.5), 0.05)):
        lp = D.grid_log_density(-0.5 * np.sum((pts - c) ** 2, axis=1) / s ** 2)
        mask = D.hpd_mask(lp)
        dens = np.exp(lp)
        cells = D._cell_weights()
        share = float(np.sum(dens[mask] * cells[mask]) / np.sum(dens * cells))
        assert 0.95 <= share < 0.985, (c, s, share)
