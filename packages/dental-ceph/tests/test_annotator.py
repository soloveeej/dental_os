"""Етап 2, крок 5 — анотатор: формат файлу точок 1.2 (лінійка поділками, журнал без часу), модуль (крок з лінійки,
А1 з тегами, середини Ar у пікселях для маркера Л6) і сам HTML (команда `dentalceph annotator`; у браузері —
tests/annotator_driver.py, лише коли є Python з Playwright і Chromium)."""
import copy
import json
import math
from pathlib import Path

import jsonschema
import numpy as np
import pytest

from dentalceph.measure import InputError, RulerError, measure_case, ruler_fit, validate_input
from dentalceph.phantoms import tracing_to_input

SCHEMA_DIR = Path(__file__).resolve().parents[1] / "src" / "dentalceph" / "schema"
OUT_SCHEMA = json.loads((SCHEMA_DIR / "ceph.schema.json").read_text(encoding="utf-8"))


def _ticks(x0, y0, step_px, values, dx=0.0):
    """Ticks of a ruler: value v at (x0 + dx·k, y0 + step_px·k), k = 0, 1 …"""
    return [{"px": [x0 + dx * k, y0 + step_px * k], "mm": float(v)} for k, v in enumerate(values)]


def _doc12(typical, scale, ticks=None):
    doc = tracing_to_input(typical)
    doc["version"] = "1.2"
    doc["scale"] = dict(scale)
    if ticks is not None:
        doc["scale"]["ruler"] = {"ticks": ticks}
    return doc


# ---------------------------------------------------------------------------- the fit of the ruler
def test_ruler_fit_any_direction_and_aspect():
    """Поділки на прямій під будь-яким кутом і за будь-якого відношення кроків a: крок стовпців s і рядків a·s — точно;
    σ — з залишків, лише з трьох поділок і більше."""
    rng = np.random.default_rng(1)
    for _ in range(20):
        s_cols, a = rng.uniform(0.05, 0.2), rng.uniform(0.9, 1.1)
        th = rng.uniform(0.0, math.pi)
        mm = np.arange(0.0, 60.0, 10.0)
        phys = np.outer(mm, [math.cos(th), math.sin(th)]) + [7.0, 3.0]
        px = np.column_stack([phys[:, 0] / s_cols, phys[:, 1] / (a * s_cols)])
        fit = ruler_fit([{"px": list(p), "mm": float(v)} for p, v in zip(px, mm)], a)
        assert fit["spacing_mm"] == pytest.approx([a * s_cols, s_cols], rel=1e-9)
        assert fit["sigma_rel"] == pytest.approx(0.0, abs=1e-9) and fit["n_ticks"] == 6
        assert fit["span_mm"] == pytest.approx(50.0)
    two = ruler_fit(_ticks(10, 10, 100, [0, 10]), 1.0)
    assert two["sigma_rel"] is None and two["spacing_mm"] == pytest.approx([0.1, 0.1])


def test_ruler_fit_sigma_from_the_residuals():
    """σ(s)/s — стандартна похибка нахилу з залишків (n − 2 ступенів свободи): на 2000 серій з шумом поділок
    розкид оцінок кроку відповідає середній σ (у межах 10 %)."""
    rng = np.random.default_rng(2)
    est, sig = [], []
    for _ in range(2000):
        t = _ticks(100.0, 100.0, 100.0, [0, 10, 20, 30, 40])
        for t_ in t:
            t_["px"][1] += rng.normal(0.0, 1.0)
        f = ruler_fit(t, 1.0)
        est.append(f["spacing_mm"][1])
        sig.append(f["sigma_rel"] * f["spacing_mm"][1])
    assert np.std(est) == pytest.approx(np.sqrt(np.mean(np.square(sig))), rel=0.1)
    assert np.mean(est) == pytest.approx(0.1, rel=2e-3)


@pytest.mark.parametrize("ticks, words", [
    ([{"px": [10, 10], "mm": 0}], "дві поділки"),
    (_ticks(10, 10, 3, [0, 10, 20]), "ближчі"),
    (_ticks(10, 10, 100, [5, 5, 5]), "те саме значення"),
])
def test_ruler_fit_refuses_what_gives_no_step(ticks, words):
    with pytest.raises(RulerError, match=words):
        ruler_fit(ticks, 1.0)
    assert issubclass(RulerError, InputError)


# ---------------------------------------------------------------------------- format 1.2
def test_format_1_2_ruler_and_log_without_time(typical):
    """1.2: лінійка поділками й журнал з порядковим номером без часу; 1.0 і 1.1 цього не знають (час у журналі там
    обов'язковий); у 1.2 кожен запис — з номером чи з часом."""
    doc = _doc12(typical, {"method": "none"}, _ticks(20, 20, 100, [0, 10, 20]))
    doc["review"] = {"status": "partially_confirmed",
                     "log": [{"seq": 1, "by": "IS", "action": "confirm", "landmark": "S"}]}
    validate_input(doc)
    old = copy.deepcopy(doc)
    old["version"] = "1.1"
    with pytest.raises(InputError):
        validate_input(old)
    old["scale"].pop("ruler")
    with pytest.raises(InputError):                     # 1.1: the time is required
        validate_input(old)
    old["review"]["log"][0]["at"] = "2091-01-01T10:00:00"
    validate_input(old)
    bare = copy.deepcopy(doc)
    bare["review"]["log"][0].pop("seq")
    with pytest.raises(InputError):
        validate_input(bare)
    bad = copy.deepcopy(doc)
    bad["scale"]["ruler"]["ticks"][0]["px"] = [1.0]
    with pytest.raises(InputError):
        validate_input(bad)


# ---------------------------------------------------------------------------- the ruler in measure
def test_ruler_alone_gives_class_a_with_its_sigma(cfg, typical):
    """Без тегів масштабу (method none) лінійка дає клас A: крок з поділок, σ — з їхньої підгонки (З6), мм показано;
    дві поділки — σ не задано (позначка й повідомлення)."""
    rng = np.random.default_rng(3)
    ticks = _ticks(30.0, 40.0, 100.0, [0, 10, 20, 30, 40, 50])
    for t in ticks:
        t["px"][1] += rng.normal(0.0, 0.3)
    out = measure_case(_doc12(typical, {"method": "none"}, ticks), cfg, sigma_mm=0.5, samples=300)
    jsonschema.validate(out, OUT_SCHEMA)
    sc = out["scale"]
    assert sc["source_class"] == "A" and sc["class_rule"] == "ruler_ticks" and sc["status"] == "absolute"
    assert sc["spacing_mm"]["x"] == pytest.approx(0.1, rel=0.01) and sc["ruler"]["n_ticks"] == 6
    assert sc["sigma_rel_source"] == "ruler_fit" and sc["sigma_rel"] == pytest.approx(sc["ruler"]["sigma_rel"])
    assert sc["ruler"]["tags"] is None and out["coordinates"]["units"] == "mm"
    assert "pixel_aspect_assumed_square" in out["flags"]            # no tags: the grid's aspect is assumed 1 : 1
    assert any("лінійки назіон-упора (клас A)" in m for m in out["messages_uk"])
    two = measure_case(_doc12(typical, {"method": "none"}, _ticks(30, 40, 100, [0, 50])[:1]
                              + [{"px": [30.0, 540.0], "mm": 50.0}]), cfg, sigma_mm=0.5, samples=300)
    assert two["scale"]["sigma_rel_source"] == "not_given" and "scale_ruler_two_ticks" in two["flags"]
    assert any("лише дві поділки" in m for m in two["messages_uk"])


def test_ruler_against_the_tags(cfg, typical):
    """А1: крок з тегів (класи A і B) — друге джерело: у межах 2 % — два джерела згодні; понад 2 % — мм приховано
    з позначкою й повідомленням; теги класу C (тут — ImagerPixelSpacing без M) лінійка не порівнює."""
    tags = {"method": "imager_spacing_magnification", "pixel_spacing_mm": [0.1, 0.1], "plane": "midsagittal",
            "magnification": 1.1}
    agree = measure_case(_doc12(typical, tags, _ticks(30, 40, 100, [0, 10, 20, 30, 40])), cfg, sigma_mm=0.5,
                         samples=300)
    assert agree["scale"]["ruler"]["tags"]["agree"] and agree["scale"]["sources_agreeing"] == 2
    assert agree["scale"]["status"] == "absolute" and "scale_ruler_agrees_with_tags" in agree["flags"]
    assert agree["scale"]["ruler"]["tags"]["source_class"] == "B"
    off = measure_case(_doc12(typical, tags, _ticks(30, 40, 100, [0, 10.5, 21, 31.5, 42])), cfg, sigma_mm=0.5,
                       samples=300)
    jsonschema.validate(off, OUT_SCHEMA)
    assert not off["scale"]["ruler"]["tags"]["agree"] and off["scale"]["status"] == "hidden"
    assert off["scale"]["hidden_reason"] == "scale_sources_disagree" and off["coordinates"]["units"] == "relative"
    assert "scale_ruler_disagrees_with_tags" in off["flags"]
    assert any("розходиться на 5,0 %" in m for m in off["messages_uk"])
    c_tags = {"method": "imager_spacing_magnification", "pixel_spacing_mm": [0.1, 0.1], "plane": "midsagittal"}
    alone = measure_case(_doc12(typical, c_tags, _ticks(30, 40, 100, [0, 10.5, 21, 31.5])), cfg, sigma_mm=0.5,
                         samples=300)
    assert alone["scale"]["ruler"]["tags"] is None and alone["scale"]["status"] == "absolute"


def test_ruler_takes_the_aspect_with_the_profile_correction(cfg, typical):
    """Р14: крок з лінійки — з відношенням кроків, що вже містить поправку профілю апарата (measure її вдруге не
    застосовує): сітка 0,103 × 0,1 мм, теги кажуть 0,1 × 0,1, профіль — рядки × 1,03; вертикальна лінійка дає
    0,103 / 0,1 і згодна з тегами; без поправки той самий файл дав би 0,103 / 0,103 — і розбіжність з тегами."""
    sc = {"method": "pixel_spacing", "pixel_spacing_mm": [0.1, 0.1], "plane": "midsagittal",
          "imager_pixel_spacing_mm": [0.11, 0.11], "device_profile": "clinic_ceph",
          "pixel_aspect_correction": {"value": 1.03, "axis": "rows"}}
    ticks = _ticks(30, 40, 10.0 / 0.103, [0, 10, 20, 30, 40])
    out = measure_case(_doc12(typical, sc, ticks), cfg, sigma_mm=0.5, samples=300)
    assert out["scale"]["spacing_mm"]["y"] == pytest.approx(0.103, rel=1e-6)
    assert out["scale"]["spacing_mm"]["x"] == pytest.approx(0.1, rel=1e-6)
    assert out["scale"]["ruler"]["tags"]["agree"] and "pixel_aspect_corrected_by_device_profile" in out["flags"]
    plain = copy.deepcopy(sc)
    plain.pop("pixel_aspect_correction")
    out2 = measure_case(_doc12(typical, plain, ticks), cfg, sigma_mm=0.5, samples=300)
    assert out2["scale"]["spacing_mm"]["x"] == pytest.approx(0.103, rel=1e-6)
    assert out2["scale"]["status"] == "hidden"


def test_ruler_errors_reach_the_user_as_input_errors(cfg, typical):
    with pytest.raises(InputError, match="ближчі"):
        measure_case(_doc12(typical, {"method": "none"}, _ticks(30, 40, 2, [0, 10, 20])), cfg, sigma_mm=0.5,
                     samples=100)


# ---------------------------------------------------------------------------- Л6: the midpoints in pixels
def test_ar_sides_carry_their_midpoints_in_pixels(cfg):
    """Л6, маркер «середина — розрахунок»: обидва положення середини Ar з одним контуром — у пікселях знімка
    (симетрично навколо поставленої точки: ± половина передбаченого подвоєння), разом з імовірністю; внутрішній
    зсув у робочих одиницях у вихід не потрапляє; середина детермінованого виводу (коли бік вибрано) — теж з px."""
    from dentalceph.validation import phantom

    seen = det = 0
    for seed in range(30):
        ph = phantom(cfg, np.random.default_rng(seed), ar_single=True)
        out = measure_case(ph.doc, cfg, sigma_mm=0.5, samples=200)
        assert "_midpoint_shift_w" not in json.dumps(out)
        ent = (out.get("doubling") or {}).get("Ar") or {}
        if not ent.get("sides"):
            continue
        jsonschema.validate(out, OUT_SCHEMA)
        seen += 1
        ar_px = np.asarray(ph.doc["landmarks"]["Ar"]["px"], float)
        mids = [np.asarray(s["midpoint_px"], float) for s in ent["sides"].values()]
        assert all(s.get("probability") is not None for s in ent["sides"].values())
        if len(mids) == 2:
            assert np.allclose((mids[0] + mids[1]) / 2.0, ar_px, atol=1e-6)
        if ent.get("midpoint_estimate"):
            det += 1
            est = np.asarray(ent["midpoint_estimate"]["px"], float)
            assert min(np.linalg.norm(est - m) for m in mids) < 1e-6
    assert seen >= 5


# ---------------------------------------------------------------------------- the page itself (static)
def _page(cfg):
    from dentalceph.annotator import build_html

    return build_html(cfg)


def _embedded(page):
    import re

    m = re.search(r'<script id="dc-config" type="application/json">(.*?)</script>', page, re.S)
    assert m, "немає вбудованої конфігурації"
    return json.loads(m.group(1))


def test_page_is_self_contained_and_offline(cfg):
    """Одна сторінка без мережі: CSP забороняє будь-яке з'єднання; жодного зовнішнього ресурсу, мережевого API чи
    сховища браузера (нічого не зберігає й не надсилає — дані пацієнта лишаються у файлах)."""
    from dentalceph.annotator import script_hash

    page = _page(cfg)
    h_ = script_hash(page)
    assert h_.startswith("'sha256-") and len(h_) == len("'sha256-") + 44 + 1
    csp = (f"default-src 'none'; style-src 'unsafe-inline'; script-src {h_}; connect-src 'none'; "
           "form-action 'none'; base-uri 'none'")
    assert f'http-equiv="Content-Security-Policy" content="{csp}"' in page
    assert "__SCRIPT_HASH__" not in page and " on" + "click=" not in page.lower()      # no inline handlers either
    import re

    low = page.lower()
    for bad in ("http:", "https:", "//cdn", "xmlhttprequest", "websocket", "eventsource", "sendbeacon",
                "localstorage", "sessionstorage", "indexeddb", "document.cookie", "<link", "<iframe", "<img", "<embed",
                "<object", "src=", "@import", "new worker", "serviceworker", "postmessage", "window.open"):
        assert bad not in low, bad
    for pat in (r"\bfetch\(", r"\bimport\(", r"\burl\("):             # not createObjectURL( of the download
        assert not re.search(pat, low), pat
    assert page.count("<script") == 2                    # the embedded configuration and the page's own code


def test_page_config_matches_the_configuration_and_the_schema(cfg):
    """Що сторінка знає про конфігурацію — з configs/ (усі базові точки, без обчислюваних; групи по порядку;
    точки продовження Л6), а коди причин, код працівника, мінімум точок мітки й формат — ті самі, що в схемі."""
    from dentalceph.annotator import annotator_config

    emb = _embedded(_page(cfg))
    assert emb == json.loads(json.dumps(annotator_config(cfg)))
    codes = [lm["code"] for lm in emb["landmarks"]]
    assert sorted(codes) == sorted(cfg.landmarks) and not set(codes) & set(cfg.computed)
    groups = [lm["group"] for lm in emb["landmarks"]]
    assert groups == sorted(groups, key=["skeletal", "dental", "soft_tissue"].index)
    for g in ("skeletal", "dental", "soft_tissue"):          # the configuration's order within a group
        assert [c for c in codes if cfg.landmarks[c]["group"] == g] == [c for c in cfg.landmarks
                                                                       if cfg.landmarks[c]["group"] == g]
    assert {lm["code"] for lm in emb["landmarks"] if lm["bilateral"]} == {c for c, d in cfg.landmarks.items()
                                                                       if d.get("bilateral")}
    assert emb["continuation_points"] == list(cfg.geometry["ar_shift"]["continuation_points"])
    sch = json.loads((SCHEMA_DIR / "landmarks.schema.json").read_text(encoding="utf-8"))
    assert emb["landmarks_format"] in sch["properties"]["version"]["enum"]
    assert emb["staff_code_pattern"] == sch["$defs"]["log_entry"]["properties"]["by"]["pattern"]
    reasons = sch["$defs"]["landmark"]["properties"]["reason"]["enum"]
    assert {r[0] for r in emb["reasons"]} == set(reasons) - {None, "moved_by_clinician"}
    outline = sch["properties"]["ear_rods"]["properties"]["marks"]["items"]["properties"]["outline_px"]
    assert emb["ear_rods"]["min_points"] == outline["minItems"]


def test_page_config_cannot_break_out_of_its_element(cfg, monkeypatch):
    """Текст конфігурації (визначення точок) не може закрити свій елемент і стати кодом: <, > і & — як \\u-екрани,
    JSON.parse повертає їх незмінними."""
    import dentalceph.annotator as an

    evil = "</script><script>alert(1)</script><!-- & -->"
    orig = an.annotator_config

    def patched(c):
        d = orig(c)
        d["landmarks"][0]["definition_uk"] = evil
        return d

    monkeypatch.setattr(an, "annotator_config", patched)
    page = an.build_html(cfg)
    assert "alert(1)</script>" not in page and page.count("</script>") == 2
    assert _embedded(page)["landmarks"][0]["definition_uk"] == evil
    import re

    raw = re.search(r'<script id="dc-config" type="application/json">(.*?)</script>', page, re.S).group(1)
    assert "<" not in raw and ">" not in raw and "&" not in raw          # \u003c … — nothing the parser could read


def test_cli_writes_the_page(tmp_path, capsys):
    from dentalceph.cli import main

    assert main(["annotator", "--out", str(tmp_path)]) == 0
    out = tmp_path / "dentalceph_annotator.html"
    assert out.is_file() and "__DENTALCEPH_CONFIG__" not in out.read_text(encoding="utf-8")
    assert "[ok] dentalceph_annotator.html" in capsys.readouterr().out
    assert main(["annotator", "--out", str(tmp_path / "a" / "b.html")]) == 0
    assert (tmp_path / "a" / "b.html").is_file()
    assert main(["annotator", "--out", str(tmp_path / "new" / "clinic")]) == 0       # a folder, made
    assert (tmp_path / "new" / "clinic" / "dentalceph_annotator.html").is_file()


# ---------------------------------------------------------------------------- the page in a browser
DRIVER = Path(__file__).resolve().parent / "annotator_driver.py"
CASE, STUDY = "Q7K2M9XA", "ceph"
_PROBE = ("from playwright.sync_api import sync_playwright\n"
          "with sync_playwright() as p:\n    b = p.chromium.launch(); b.close()\n")


@pytest.fixture(scope="module")
def browser_python():
    """A Python with Playwright and its Chromium (DENTALCEPH_PLAYWRIGHT_PYTHON, this one, python3 on PATH, the
    system one) — the package needs none: without it the browser tests are skipped."""
    import os
    import shutil
    import subprocess
    import sys

    seen = []
    for c in (os.environ.get("DENTALCEPH_PLAYWRIGHT_PYTHON"), sys.executable, shutil.which("python3"),
              "/usr/local/bin/python3", "/usr/bin/python3"):
        if not c or c in seen or not Path(c).exists():
            continue
        seen.append(c)
        try:
            r = subprocess.run([c, "-c", _PROBE], capture_output=True, timeout=60)
        except (OSError, subprocess.TimeoutExpired):
            continue
        if r.returncode == 0:
            return c
    pytest.skip("немає Python з Playwright і Chromium (DENTALCEPH_PLAYWRIGHT_PYTHON) — сторінку в браузері не перевірено")


def _drive(py, tmp, html, steps, name="job"):
    import subprocess

    out_dir = tmp / f"{name}_out"
    out_dir.mkdir(exist_ok=True)
    job = {"html": str(html), "steps": steps, "report": str(tmp / f"{name}_report.json"), "out_dir": str(out_dir)}
    (tmp / f"{name}.json").write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")
    r = subprocess.run([py, str(DRIVER), str(tmp / f"{name}.json")], capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr[-3000:]
    rep = json.loads((tmp / f"{name}_report.json").read_text(encoding="utf-8"))
    assert rep["page_errors"] == [] and rep["console_errors"] == [], (rep["page_errors"], rep["console_errors"])
    assert rep["requests"] == []                          # nothing but the page itself
    return rep


@pytest.fixture(scope="module")
def case_files(cfg, typical, tmp_path_factory):
    """What import leaves for one image (a synthetic one): the view and the template of the landmarks file (1.1,
    no points), and the page; plus the phantom's points (with two contours of the bilateral ones) to place."""
    from PIL import Image

    from dentalceph.annotator import write_html
    from dentalceph.phantoms import bilateral_pairs

    tmp = tmp_path_factory.mktemp("annotator")
    pairs = bilateral_pairs(typical, cfg.geometry, psi_deg=2.0)
    full = tracing_to_input(typical, pairs=pairs)
    w, h = full["image"]["width_px"], full["image"]["height_px"]
    stub = {"format": "dentalceph-landmarks", "version": "1.1", "case_id": CASE, "study": STUDY,
            "image": {"width_px": w, "height_px": h, "sha256": "0" * 64}, "scale": full["scale"], "landmarks": {},
            "patient": {"sex": "F", "age_years": 14.0}}
    validate_input(stub)
    lm_p = tmp / f"{CASE}_{STUDY}_landmarks.json"
    lm_p.write_text(json.dumps(stub, indent=1), encoding="utf-8")
    yy, xx = np.mgrid[0:h, 0:w]
    view = tmp / f"{CASE}_{STUDY}_view.png"
    Image.fromarray((40 + 150 * (xx / w) * (yy / h)).astype(np.uint8), mode="L").save(view)
    html = write_html(cfg, tmp / "annotator.html")
    return {"tmp": tmp, "html": html, "view": view, "landmarks": lm_p, "full": full, "w": w, "h": h}


def _circle(c, r, n=12, phase=0.3):
    return [[c[0] + r * math.cos(phase + 2 * math.pi * k / n), c[1] + r * math.sin(phase + 2 * math.pi * k / n)]
            for k in range(n)]


def test_page_annotates_a_whole_image_and_measure_takes_it(cfg, browser_python, case_files):
    """Уся розмітка одного знімка в браузері: код працівника, усі 42 точки (двобічні — двома контурами, «один
    контур» (Ar, RP) і «контури збігаються» (Po)), К4, Л6, мітки олив (кулька й кільце, по 12 точок), лінійка з
    п'ятьма поділками, профіль і стать, «підтвердити всі», одна точка — невпевнена; файл збережено — він відповідає
    схемі 1.2 (журнал з номерами, без часу), точки там, де клацнули, і measure його приймає: масштаб з лінійки
    (клас A, згоден з тегами), промінь з міток, бік Ar — з позначки Л6.  Потім — області вшитого тексту (Р3): файл
    приймає перевірка redact."""
    from dentalceph.deid import _regions

    f = case_files
    lm = f["full"]["landmarks"]
    bil = {c for c, d in cfg.landmarks.items() if d.get("bilateral")}
    mode = {}
    for code in cfg.landmarks:
        mode[code] = ("coincident" if code == "Po" else "single" if code in ("Ar", "RP")
                      else "pair" if "pair_px" in lm[code] else "single" if code in bil else "place")
    assert list(mode.values()).count("pair") >= 5 and list(mode.values()).count("single") >= 4
    steps = [{"op": "open", "files": [str(f["view"]), str(f["landmarks"])]},
             {"op": "click_px", "px": lm["S"]["px"]},                       # no staff code yet: refused
             {"op": "message", "name": "no_staff"},
             {"op": "eval", "name": "placed_without_code",
              "js": "() => Object.keys(window.dentalcephAnnotator.state().doc.landmarks).length"},
             {"op": "type", "selector": "#staff", "text": "is1"},
             {"op": "key", "key": "Enter"}]
    for code in [x["code"] for x in _embedded(_page(cfg))["landmarks"]]:
        e = lm[code]
        if mode[code] == "pair":
            steps.append({"op": "pair", "code": code, "pair_px": e["pair_px"], "zoom": 2.0})
        else:
            steps.append({"op": mode[code], "code": code, "px": e["px"], "zoom": 2.0})
    po, n_ = lm["Po"]["px"], lm["N"]["px"]
    near, far = [po[0] - 6.0, po[1] + 4.0], [po[0] + 94.0, po[1] - 2.0]
    ticks = [{"px": [n_[0] + 150.0, n_[1] - 200.0 + 100.0 * k], "mm": 10.0 * k} for k in range(5)]
    steps += [
        {"op": "select", "code": "RP"}, {"op": "select_option", "selector": "#k4", "value": "false"},
        {"op": "select", "code": "Ar"}, {"op": "select_option", "selector": "#l6", "value": "Go:posterior"},
        {"op": "ear", "mark": 0, "shape": "ball", "pts": _circle(near, 33.0), "px": near, "zoom": 3.0},
        {"op": "ear", "mark": 1, "shape": "ring", "pts": _circle(far, 48.0, phase=0.1), "px": far, "zoom": 3.0},
        {"op": "fit"},
        {"op": "eval", "name": "zoom_fit", "js": "() => window.dentalcephAnnotator.state().view.z"},
        {"op": "ruler", "step": 10, "ticks": ticks},
        {"op": "tab", "name": "image"},
        {"op": "select_option", "selector": "#profile", "value": "right"},
        {"op": "select_option", "selector": "#acq", "value": "digital"},
        {"op": "select_option", "selector": "#sex", "value": "M"},
        {"op": "fill", "selector": "#age", "value": 15},
        {"op": "click", "selector": "#btnConfirmAll"},
        {"op": "select", "code": "Ba"}, {"op": "key", "key": "u"},
        {"op": "select_option", "selector": "#uncReason", "value": "artifact"},
        {"op": "eval", "name": "ruler_preview",
         "js": f"() => window.dentalcephAnnotator.rulerFit({json.dumps(ticks)}, 1.0)"},
        {"op": "save", "selector": "#btnSave", "name": "points"},
        {"op": "tab", "name": "text"},
        {"op": "drag", "from": [12.0, 15.0], "to": [400.5, 70.2]},
        {"op": "drag", "from": [f["w"] - 300.0, f["h"] - 40.0], "to": [f["w"] + 50.0, f["h"] + 50.0]},
        {"op": "save", "selector": "#btnSaveRegions", "name": "regions"},
        {"op": "screenshot", "path": str(f["tmp"] / "annotated.png")},
    ]
    rep = _drive(browser_python, f["tmp"], f["html"], steps, "whole")
    assert "код працівника" in rep["evals"]["no_staff"] and rep["evals"]["placed_without_code"] == 0
    doc = json.loads(Path(rep["saved"]["points"]).read_text(encoding="utf-8"))
    validate_input(doc)
    assert doc["version"] == "1.2" and doc["case_id"] == CASE and doc["study"] == STUDY
    assert doc["scale"]["pixel_spacing_mm"] == f["full"]["scale"]["pixel_spacing_mm"]      # the tags' block kept
    assert doc["image"]["sha256"] == "0" * 64 and doc["image"]["profile"] == "right"
    assert doc["image"]["acquisition"] == "digital" and doc["patient"] == {"sex": "M", "age_years": 15}
    # where the doctor clicked — within a screen pixel at the zoom the point was placed at (2) or at the whole
    # image (the ruler)
    tol, tol_fit = 1.5 / 2.0, 1.5 / rep["evals"]["zoom_fit"]
    got = doc["landmarks"]
    assert sorted(got) == sorted(cfg.landmarks)
    for code, e in lm.items():
        g_ = got[code]
        if mode[code] == "pair":
            assert "contours" not in g_
            for a, b in zip(g_["pair_px"], e["pair_px"]):
                assert np.allclose(a, b, atol=tol), code
            assert np.allclose(g_["px"], np.mean(g_["pair_px"], axis=0), atol=1e-2)
        else:
            assert np.allclose(g_["px"], e["px"], atol=tol), code
            assert "pair_px" not in g_
            assert g_.get("contours") == (mode[code] if code in bil else None), code
        assert g_["source"] == "manual"
    assert got["RP"]["same_contour_as_ar"] is False
    assert got["Ar"]["contour_continues_into"] == {"point": "Go", "contour": "posterior"}
    assert got["Ba"]["status"] == "uncertain" and got["Ba"]["reason"] == "artifact" and not got["Ba"]["confirmed"]
    assert all(e_["confirmed"] for c, e_ in got.items() if c != "Ba")
    assert doc["review"]["status"] == "partially_confirmed"
    log = doc["review"]["log"]
    assert [e_["seq"] for e_ in log] == list(range(1, len(log) + 1))
    assert all("at" not in e_ and e_["by"] == "IS1" for e_ in log)
    assert {e_["action"] for e_ in log} == {"add", "confirm_all", "mark_uncertain"}
    assert [e_["action"] for e_ in log].count("add") == len(cfg.landmarks)
    er = doc["ear_rods"]
    assert er["shape"] is None and [m["shape"] for m in er["marks"]] == ["ball", "ring"]
    assert [len(m["outline_px"]) for m in er["marks"]] == [12, 12]
    ru = doc["scale"]["ruler"]["ticks"]
    assert [t["mm"] for t in ru] == [0.0, 10.0, 20.0, 30.0, 40.0]
    assert all(np.allclose(a["px"], b["px"], atol=tol_fit) for a, b in zip(ru, ticks))
    # the page's preview of the ruler is the module's fit
    py_fit = ruler_fit(ticks, 1.0)
    assert rep["evals"]["ruler_preview"]["s"] == pytest.approx(py_fit["spacing_mm"][1], rel=1e-12)
    assert rep["evals"]["ruler_preview"]["sigma"] == pytest.approx(py_fit["sigma_rel"], abs=1e-12)
    out = measure_case(doc, cfg, sigma_mm=0.5, samples=300)
    jsonschema.validate(out, OUT_SCHEMA)
    sc = out["scale"]
    assert sc["source_class"] == "A" and sc["class_rule"] == "ruler_ticks" and sc["sources_agreeing"] == 2
    assert sc["status"] == "absolute" and sc["spacing_mm"]["x"] == pytest.approx(0.1, rel=0.01)
    assert out["ear_rods"]["shapes"] == ["ball", "ring"] and out["ear_rods"]["central_ray_px"] is not None
    assert out["doubling"]["Ar"].get("side_marked") is not None or out["doubling"]["Ar"].get("side_source")
    assert out["review"]["status"] == "partially_confirmed" and "Ba" not in out["review"]["confirmed_landmarks"]
    # Р3: the regions — whole pixels inside the frame (the second one clipped at the frame's edge)
    reg = json.loads(Path(rep["saved"]["regions"]).read_text(encoding="utf-8"))
    rs = _regions(reg, f["w"], f["h"], CASE, STUDY)
    assert reg["format"] == "dentalceph-redaction" and reg["study"] == STUDY
    assert np.allclose(rs[0], [12, 15, 401, 71], atol=tol_fit + 1.0) and len(rs) == 2
    assert rs[1][2:] == (f["w"], f["h"]) and np.allclose(rs[1][:2], [f["w"] - 300, f["h"] - 40], atol=tol_fit + 1.0)
    case_files["annotated"] = Path(rep["saved"]["points"])
    case_files["result"] = out


def test_page_overlay_edits_undo_and_refusals(cfg, typical, browser_python, case_files):
    """Розмічений файл старого формату (1.1, журнал з часом) разом з результатом measure: маркери «середина —
    розрахунок» Ar (Л6) — з результату, не точки; посунута точка робить їх застарілими (попередження), скасування
    повертає точку з її підтвердженням; незавершена пара, мітка олив з трьох точок і лінійка з однієї поділки не дають
    зберегти; збережений файл — 1.2: старий запис журналу лишився як був, нові — з номерами після нього, без часу;
    і measure його приймає.  Вид іншого розміру й невідомий код точки сторінка називає."""
    from dentalceph.phantoms import bilateral_pairs

    f = case_files
    tmp = f["tmp"]
    pairs = bilateral_pairs(typical, cfg.geometry, psi_deg=2.0)
    pairs.pop("Ar")
    doc = tracing_to_input(typical, pairs=pairs, contours={"Ar": "single"})
    doc.update(version="1.1", case_id=CASE, study=STUDY)
    doc["image"]["sha256"] = "0" * 64
    for c in ("S", "N"):
        doc["landmarks"][c]["confirmed"] = True
    doc["review"] = {"status": "partially_confirmed",
                     "log": [{"at": "2091-01-02T10:00:00", "by": "IS", "action": "confirm", "landmark": "S"}]}
    validate_input(doc)
    src = tmp / "old" / f"{CASE}_{STUDY}_landmarks.json"
    src.parent.mkdir(exist_ok=True)
    src.write_text(json.dumps(doc), encoding="utf-8")
    res = measure_case(doc, cfg, sigma_mm=0.5, samples=300)
    sides = (res["doubling"].get("Ar") or {}).get("sides") or {}
    assert len(sides) == 2 and all(s_["midpoint_px"] for s_ in sides.values())
    res_p = tmp / "old" / f"{CASE}_{STUDY}.json"
    res_p.write_text(json.dumps(res), encoding="utf-8")
    other = dict(doc, image=dict(doc["image"], width_px=doc["image"]["width_px"] + 1))
    other_p = tmp / "other" / f"{CASE}_{STUDY}_landmarks.json"
    other_p.parent.mkdir(exist_ok=True)
    other_p.write_text(json.dumps(other), encoding="utf-8")
    unk = copy.deepcopy(doc)
    unk["landmarks"]["ZZ"] = {"px": [10.0, 10.0]}
    unk_p = tmp / "unk" / f"{CASE}_{STUDY}_landmarks.json"
    unk_p.parent.mkdir(exist_ok=True)
    unk_p.write_text(json.dumps(unk), encoding="utf-8")
    lm = doc["landmarks"]
    s0 = lm["S"]["px"]
    s1 = [s0[0] + 25.0, s0[1] + 10.0]
    co = pairs["Co"]
    co_px = [[float(v) for v in q] for q in tracing_to_input(typical, pairs={"Co": co})["landmarks"]["Co"]["pair_px"]]
    banner = "() => { const b = document.getElementById('banner'); return b.style.display === 'block' ? b.textContent : null; }"
    s_state = "() => { const e = window.dentalcephAnnotator.state().doc.landmarks.S; return [e.px, !!e.confirmed]; }"
    steps = [
        {"op": "open", "files": [str(f["view"]), str(other_p)]},
        {"op": "message", "name": "other_size"},
        {"op": "open", "files": [str(f["view"]), str(unk_p)]},
        {"op": "message", "name": "unknown_code"},
        {"op": "open", "files": [str(f["view"]), str(src), str(res_p)]},
        {"op": "type", "selector": "#staff", "text": "AB"}, {"op": "key", "key": "Enter"},
        {"op": "eval", "name": "result_loaded", "js": "() => Object.keys(window.dentalcephAnnotator.state().result.doubling.Ar.sides)"},
        {"op": "eval", "name": "banner_fresh", "js": banner},
        {"op": "tab", "name": "result"},
        {"op": "eval", "name": "result_text", "js": "() => document.getElementById('resultInfo').textContent"},
        {"op": "tab", "name": "point"},
        # not only a moved point makes the markers stale: the profile, the contours of Ar — and undo makes them current
        {"op": "tab", "name": "image"}, {"op": "select_option", "selector": "#profile", "value": "left"},
        {"op": "eval", "name": "banner_profile", "js": banner},
        {"op": "key", "key": "Control+z"}, {"op": "eval", "name": "banner_profile_undone", "js": banner},
        {"op": "mode", "code": "Ar", "mode": "coincident"}, {"op": "eval", "name": "banner_ar", "js": banner},
        {"op": "key", "key": "Control+z"}, {"op": "eval", "name": "banner_ar_undone", "js": banner},
        {"op": "zoom_at", "at": s0, "z": 2.0},
        {"op": "drag", "from": s0, "to": s1},
        {"op": "eval", "name": "banner_stale", "js": banner},
        {"op": "eval", "name": "s_moved", "js": s_state},
        {"op": "key", "key": "Control+z"},
        {"op": "eval", "name": "s_undone", "js": s_state},
        {"op": "eval", "name": "banner_undone", "js": banner},
        {"op": "key", "key": "Control+Shift+z"},
        {"op": "eval", "name": "s_redone", "js": s_state},
        # Esc in the middle of a drag: N back where it was, still confirmed, nothing in the journal
        {"op": "zoom_at", "at": lm["N"]["px"], "z": 2.0},
        {"op": "down", "px": lm["N"]["px"]}, {"op": "move", "px": [lm["N"]["px"][0] + 30.0, lm["N"]["px"][1]]},
        {"op": "key", "key": "Escape"}, {"op": "up"},
        # a Ukrainian keyboard layout: the key under N types «т», the shortcut is the same physical key
        {"op": "eval", "name": "layout_next",
         "js": "() => { const S = window.dentalcephAnnotator.state(); const a = S.sel;"
               " window.dispatchEvent(new KeyboardEvent('keydown', {key: 'т', code: 'KeyN', bubbles: true}));"
               " return [a, S.sel]; }"},
        {"op": "eval", "name": "n_after_escape",
         "js": "() => { const S = window.dentalcephAnnotator.state(); const e = S.doc.landmarks.N;"
               " return [e.px, !!e.confirmed, S.log.length]; }"},
        # Co: deleted, then only its first contour — a half pair is not saved
        {"op": "select", "code": "Co"}, {"op": "key", "key": "Delete"},
        {"op": "pair", "code": "Co", "pair_px": co_px, "only_first": True, "zoom": 2.0},
        {"op": "save_refused", "selector": "#btnSave", "name": "refused_pair"},
        {"op": "select", "code": "Co"}, {"op": "zoom_at", "at": co_px[1], "z": 2.0}, {"op": "click_px", "px": co_px[1]},
        # an ear-rod mark of three points and a ruler of one tick are not saved either
        {"op": "ear", "mark": 0, "pts": _circle([300.0, 300.0], 30.0, n=5), "px": [300.0, 300.0], "zoom": 3.0},
        {"op": "save_refused", "selector": "#btnSave", "name": "refused_ear"},
        {"op": "ear", "mark": 0, "pts": [[300.0, 270.0]]},
        {"op": "eval", "name": "six_points", "js": "() => window.dentalcephAnnotator.build().errors.filter(e => e.includes('Мітка олив'))"},
        {"op": "click", "selector": '[data-earclear="0"]'},
        {"op": "ruler", "ticks": [{"px": [500.0, 500.0]}], "px": [500.0, 500.0], "zoom": 2.0},
        {"op": "save_refused", "selector": "#btnSave", "name": "refused_ruler"},
        {"op": "click_px", "px": [500.0, 500.0], "modifiers": ["Alt"]},
        {"op": "save", "selector": "#btnSave", "name": "points"},
    ]
    rep = _drive(browser_python, tmp, f["html"], steps, "overlay")
    ev = rep["evals"]
    assert "Розмір виду" in ev["other_size"] and "ZZ" in ev["unknown_code"]
    assert sorted(ev["result_loaded"]) == sorted(sides) and ev["banner_fresh"] is None
    assert "застарілі" in ev["banner_profile"] and ev["banner_profile_undone"] is None
    assert "Ar" in ev["banner_ar"] and ev["banner_ar_undone"] is None
    assert "Ar з одним контуром" in ev["result_text"]
    assert "застарілі" in ev["banner_stale"] and "S" in ev["banner_stale"]
    assert np.allclose(ev["s_moved"][0], s1, atol=1.0) and ev["s_moved"][1] is False
    assert ev["s_undone"] == [s0, True] and ev["banner_undone"] is None
    assert ev["s_redone"][0] == ev["s_moved"][0] and ev["s_redone"][1] is False
    assert ev["n_after_escape"] == [lm["N"]["px"], True, 2]          # the old entry and the move of S
    order = [x["code"] for x in _embedded(_page(cfg))["landmarks"]]
    assert ev["layout_next"][1] == order[(order.index(ev["layout_next"][0]) + 1) % len(order)]
    assert "Co: поставлено лише контур 1" in ev["refused_pair"]
    assert "Мітка олив 1: 5 точок — потрібно щонайменше 6" in ev["refused_ear"] and "одна поділка" in ev["refused_ruler"]
    assert ev["six_points"] == []
    saved = json.loads(Path(rep["saved"]["points"]).read_text(encoding="utf-8"))
    validate_input(saved)                               # nothing of the result (additionalProperties: false)
    assert saved["version"] == "1.2" and "ear_rods" not in saved and "ruler" not in saved["scale"]
    log = saved["review"]["log"]
    assert log[0] == doc["review"]["log"][0]            # the old entry as it was
    assert [e_["seq"] for e_ in log[1:]] == list(range(2, len(log) + 1))
    assert all("at" not in e_ and e_["by"] == "AB" for e_ in log[1:])
    assert [e_["action"] for e_ in log[1:]] == ["move", "delete", "add"]
    assert log[1]["landmark"] == "S" and np.allclose(log[1]["from_px"], s0, atol=1e-3)
    s_ = saved["landmarks"]["S"]
    assert np.allclose(s_["px"], s1, atol=1.0) and not s_["confirmed"] and s_["reason"] == "moved_by_clinician"
    assert saved["landmarks"]["N"]["confirmed"] and saved["landmarks"]["Ar"]["contours"] == "single"
    assert np.allclose(saved["landmarks"]["Co"]["pair_px"], co_px, atol=0.75)
    out = measure_case(saved, cfg, sigma_mm=0.5, samples=300)
    jsonschema.validate(out, OUT_SCHEMA)


# ---------------------------------------------------------------------------- after the review of step 5
def test_ruler_direction_and_limits_of_the_schema(typical):
    """Напрямок лінійки в пікселях — одиничний, до більших значень (з відношенням кроків); у схемі — до 64 поділок і
    дія журналу mark_certain лише з 1.2."""
    down = ruler_fit(_ticks(10, 10, 100, [0, 10, 20]), 1.0)
    assert down["direction_px"] == pytest.approx([0.0, 1.0], abs=1e-12)
    up = ruler_fit(_ticks(10, 10, 100, [20, 10, 0]), 1.0)
    assert up["direction_px"] == pytest.approx([0.0, -1.0], abs=1e-12)
    a, th = 1.05, 0.6
    mm = np.arange(0.0, 50.0, 10.0)
    phys = np.outer(mm, [math.cos(th), math.sin(th)])
    px = np.column_stack([phys[:, 0] / 0.1, phys[:, 1] / (a * 0.1)])
    d = ruler_fit([{"px": list(p), "mm": float(v)} for p, v in zip(px, mm)], a)["direction_px"]
    want = np.array([math.cos(th) / 0.1, math.sin(th) / (a * 0.1)])
    assert d == pytest.approx(want / np.linalg.norm(want), abs=1e-9)
    doc = _doc12(typical, {"method": "none"}, _ticks(10, 10, 20, list(range(0, 650, 10))))
    with pytest.raises(InputError):                                    # 65 ticks
        validate_input(doc)
    doc["scale"]["ruler"]["ticks"] = doc["scale"]["ruler"]["ticks"][:64]
    validate_input(doc)
    doc["review"] = {"status": "auto_unreviewed", "log": [{"seq": 1, "by": "IS", "action": "mark_certain",
                                                           "landmark": "S"}]}
    validate_input(doc)
    old = copy.deepcopy(doc)
    old["version"] = "1.1"
    old["scale"].pop("ruler")
    old["review"]["log"][0]["at"] = "2091-01-01T10:00:00"
    with pytest.raises(InputError):
        validate_input(old)
    old["review"]["log"][0]["action"] = "confirm"
    validate_input(old)


def test_ruler_disagreeing_tags_is_class_c_and_the_count_of_sources(cfg, typical):
    """А1 і З6: лінійка й теги розходяться понад 2 % — клас C (як будь-яка розбіжність джерел), мм приховано, згодних
    джерел — 1; згодні — на одне джерело більше, ніж мали теги (2, а з тегами, що вже мали 2, — 3). Теги без M
    масштабом не є — повідомлення не каже «мм приховано», коли масштаб дає лінійка."""
    tags = {"method": "imager_spacing_magnification", "pixel_spacing_mm": [0.1, 0.1], "plane": "midsagittal",
            "magnification": 1.1}
    off = measure_case(_doc12(typical, tags, _ticks(30, 40, 100, [0, 10.5, 21, 31.5, 42])), cfg, sigma_mm=0.5,
                       samples=200)
    sc = off["scale"]
    assert sc["source_class"] == "C" and sc["class_rule"] == "sources_disagree" and sc["sources_agreeing"] == 1
    assert any("(клас C)" in m for m in off["messages_uk"])
    assert not any("лінійки назіон-упора (клас A)" in m for m in off["messages_uk"])
    assert sc["ruler"]["tags"]["rel_difference"][0] == pytest.approx(sc["ruler"]["tags"]["rel_difference"][1])
    two = dict(tags, sources_agreeing=2)
    ok3 = measure_case(_doc12(typical, two, _ticks(30, 40, 100, [0, 10, 20, 30])), cfg, sigma_mm=0.5, samples=200)
    assert ok3["scale"]["sources_agreeing"] == 3 and ok3["scale"]["source_class"] == "A"
    no_m = {"method": "imager_spacing_magnification", "pixel_spacing_mm": [0.1, 0.1], "plane": "midsagittal"}
    out = measure_case(_doc12(typical, no_m, _ticks(30, 40, 100, [0, 10, 20])), cfg, sigma_mm=0.5, samples=200)
    assert out["scale"]["status"] == "absolute" and "imager_spacing_without_magnification" in out["flags"]
    assert not any("мм приховано" in m for m in out["messages_uk"])
    assert any("масштабом не є: масштаб — з лінійки" in m for m in out["messages_uk"])
    assert any("лінійку ні з чим звірити" in m for m in out["messages_uk"])


def test_aspect_spread_goes_across_the_ruler():
    """Огляд кроку 5 (9): лінійка фіксує крок уздовж себе — непевне відношення кроків змінює крок поперек неї: без
    лінійки — рядки; з горизонтальною — те саме; з вертикальною — стовпці (×1/k), рядки ні; з косою — довжина вздовж
    лінійки та сама."""
    from dentalceph.uncertainty import stretch_aspect, stretch_y

    rng = np.random.default_rng(4)
    smp = {"A": rng.normal(size=(50, 2)) * 30.0, "B": rng.normal(size=(50, 2)) * 30.0}
    k = rng.uniform(0.95, 1.05, 50)
    plain, horiz = stretch_y(smp, k), stretch_aspect(smp, k, [1.0, 0.0])
    assert all(np.allclose(plain[c], horiz[c]) for c in smp)
    vert = stretch_aspect(smp, k, [0.0, 1.0])
    assert np.allclose(vert["A"][:, 1], smp["A"][:, 1]) and np.allclose(vert["A"][:, 0], smp["A"][:, 0] / k)
    d = np.array([0.6, 0.8])
    along = {"P": np.zeros((50, 2)), "Q": np.tile(d * 40.0, (50, 1))}
    st = stretch_aspect(along, k, list(d))
    assert np.allclose(np.linalg.norm(st["Q"] - st["P"], axis=1), 40.0)
    assert stretch_aspect(along, k, None)["Q"] == pytest.approx(stretch_y(along, k)["Q"])


def test_measure_spreads_an_unknown_aspect_across_the_ruler(cfg, typical):
    """Відношення кроків невідоме (тегів немає, 1 : 1 з позначкою, Ж5), лінійка вертикальна: горизонтальна ширина
    альвеоли (10 мм) отримує розкид відношення, вертикальна щілина між губами (1,2 мм) — ні; з горизонтальною
    лінійкою — навпаки; у виході — напрямок, уздовж якого масштаб виміряно."""
    def widths(ticks):
        out = measure_case(_doc12(typical, {"method": "none"}, ticks), cfg, sigma_mm=0.02, samples=1500)
        jsonschema.validate(out, OUT_SCHEMA)
        w = {m: out["measurements"][m]["uncertainty"]["ci95"][1] - out["measurements"][m]["uncertainty"]["ci95"][0]
             for m in ("U_alveolus_width", "Interlabial_gap")}
        return w, out["uncertainty"]["aspect_ratio_fixed_along"]

    v_w, v_ax = widths(_ticks(30.0, 40.0, 100.0, [0, 10, 20, 30, 40]))
    h_w, h_ax = widths(_ticks(30.0, 40.0, 0.0, [0, 10, 20, 30, 40], dx=100.0))
    assert v_ax == pytest.approx([0.0, -1.0], abs=1e-9) or v_ax == pytest.approx([0.0, 1.0], abs=1e-9)
    assert abs(h_ax[0]) == pytest.approx(1.0) and h_ax[1] == pytest.approx(0.0, abs=1e-9)
    assert v_w["U_alveolus_width"] > 3.0 * h_w["U_alveolus_width"]          # 10 mm across a vertical ruler: ±4 %
    assert h_w["Interlabial_gap"] > v_w["Interlabial_gap"]                    # 1,2 mm along it: only a little


def test_device_aspect_takes_images_scaled_by_ticks(cfg):
    """Р14 для апарата: знімок з лінійкою поділками лишається в пулі «кульки / теги» (відношення кроків там — з тегів),
    а масштаб, виміряний на знімку раніше (метод ruler без поділок), — ні, як і було."""
    from dentalceph.device_aspect import pool
    from dentalceph.validation import phantom

    ph = phantom(cfg, np.random.default_rng(7), ear_rods={})
    doc = copy.deepcopy(ph.doc)
    doc["version"] = "1.2"
    doc["image"]["device_key"] = "0123456789abcdef"
    doc["scale"] = {"method": "pixel_spacing", "pixel_spacing_mm": [0.1, 0.1], "plane": "midsagittal",
                    "imager_pixel_spacing_mm": [0.11, 0.11]}
    plain = measure_case(doc, cfg, sigma_mm=0.5, samples=200)
    assert plain["scale"].get("ear_rod_aspect_check") and pool([plain])["images"] == 1
    doc["scale"]["ruler"] = {"ticks": _ticks(30, 40, 100, [0, 10, 20, 30])}
    ruled = measure_case(doc, cfg, sigma_mm=0.5, samples=200)
    assert ruled["scale"]["method"] == "ruler" and ruled["scale"].get("ear_rod_aspect_check")
    res = pool([ruled])
    assert res["images"] == 1 and res["excluded_not_device_export"] == 0
    old = copy.deepcopy(plain)
    old["scale"]["method"] = "ruler"
    assert pool([old])["excluded_not_device_export"] == 1


def test_side_midpoints_in_pixels_side_by_side(cfg, typical):
    """Л6: середина кожного боку в пікселях — точка Ar, зсунута на `midpoint_shift` цього боку (мм), переведений у
    пікселі кадром файлу: і з профілем ліворуч (віддзеркалення), і з неквадратним пікселем; середина детермінованого
    виводу — середина вибраного боку (тут бік вибирає позначка Л6); без масштабу (мм приховано) пікселі є, а мм — ні."""
    from dentalceph.phantoms import bilateral_pairs

    pairs = bilateral_pairs(typical, cfg.geometry, psi_deg=2.0)
    pairs.pop("Ar")
    for mirrored, spacing in ((False, (0.1, 0.1)), (True, (0.103, 0.1))):
        doc = tracing_to_input(typical, pairs=pairs, contours={"Ar": "single"}, mirrored=mirrored, spacing_mm=spacing)
        out = measure_case(doc, cfg, sigma_mm=0.5, samples=300)
        ent = out["doubling"]["Ar"]
        assert len(ent["sides"]) == 2
        ar = np.asarray(doc["landmarks"]["Ar"]["px"], float)
        sx, sy = spacing[1], spacing[0]
        for side in ent["sides"].values():
            dx, dy = side["midpoint_shift"]
            want = ar + np.array([(-dx if mirrored else dx) / sx, -dy / sy])      # model y up, pixel rows down
            assert np.allclose(side["midpoint_px"], want, atol=1e-6), (mirrored, side)
    marked = copy.deepcopy(doc)
    marked["landmarks"]["Ar"]["contour_continues_into"] = {"point": "Go", "contour": "posterior"}
    out = measure_case(marked, cfg, sigma_mm=0.5, samples=300)
    ent = out["doubling"]["Ar"]
    est = ent.get("midpoint_estimate")
    assert est is not None and est.get("px") is not None
    chosen = [s for s in ent["sides"].values() if s.get("marked")]
    assert len(chosen) == 1 and np.allclose(est["px"], chosen[0]["midpoint_px"], atol=1e-6)
    hidden = copy.deepcopy(doc)
    hidden["scale"] = {"method": "none"}
    out = measure_case(hidden, cfg, sigma_mm=0.5, samples=300)
    assert out["coordinates"]["units"] == "relative" and len(out["doubling"]["Ar"]["sides"]) == 2
    for side in out["doubling"]["Ar"]["sides"].values():
        assert side.get("midpoint_px") is not None and side.get("midpoint_shift") is None


def test_page_clicks_contours_journal_and_files(cfg, typical, browser_python, case_files):
    """Огляд кроку 5, у браузері: клац біля іншої точки ставить вибрану непоставлену, а не вибирає ту; поставлену
    точку клац не посуває (Shift + клац — так, і з неї знято коваріацію й впевненість моделі); точка, якої модель не
    знайшла, поставлена лікарем — уже лише його; К4 і Л6 лишаються, коли контури змінилися (з поясненням), і діють знову
    після скасування; «підтвердити всі» — без невпевнених і з записом про кожну точку; «впевнена» знову — у журналі й
    без старого підтвердження; Ctrl+Z під час перетягування нічого не ламає; список віддає фокус після вибору; Ctrl+S
    зберігає й набране, але не підтверджене полем значення; файл областей з чужим вмістом не відкривається, а
    прямокутник — цілими пікселями (floor / ceil); межі 64 поділок і 64 областей; формат 2.0 не відкривається; журнал
    продовжує номери після найбільшого; невідомий код лишається; попередній перегляд лінійки й відношення кроків з
    поправкою профілю — ті самі, що в модулі."""
    from dentalceph.phantoms import bilateral_pairs

    f = case_files
    tmp = f["tmp"] / "clicks"
    tmp.mkdir(exist_ok=True)
    pairs = bilateral_pairs(typical, cfg.geometry, psi_deg=2.0)
    pairs.pop("Ar")
    doc = tracing_to_input(typical, pairs=pairs, contours={"Ar": "single", "RP": "single"})
    doc.update(version="1.1", case_id=CASE, study=STUDY)
    doc["image"].update(sha256="0" * 64, acquisition="digital")
    doc["scale"].update(device_profile="clinic_ceph", pixel_aspect_correction={"value": 1.03, "axis": "rows"})
    lm = doc["landmarks"]
    full = copy.deepcopy(lm)
    lm["S"].update(source="model", confirmed=True, cov_px=[[4.0, 0.0], [0.0, 4.0]], confidence=0.9)
    lm["N"].update(source="model", confirmed=True)
    lm["Pog"].update(source="model", status="uncertain", reason="artifact")
    lm["B"] = {"px": None, "source": "model", "status": "uncertain", "reason": "outside_image", "confidence": 0.2,
               "cov_px": [[9.0, 0.0], [0.0, 9.0]]}
    lm.pop("L1T")
    lm["Co"] = {"px": None, "source": "model", "confidence": 0.3, "cov_px": [[9.0, 0.0], [0.0, 9.0]]}
    lm.pop("MT")                                            # the next point to place after Co
    lm["Go"]["px"] = None                                   # given only as its two contours
    lm["RP"]["same_contour_as_ar"] = False
    lm["Ar"]["contour_continues_into"] = {"point": "Go", "contour": "posterior"}
    lm["ZZ"] = {"px": [5.0, 5.0]}
    doc["review"] = {"status": "partially_confirmed",
                     "log": [{"seq": 1, "by": "IS", "action": "confirm", "landmark": "S"},
                             {"seq": 5, "by": "IS", "action": "confirm", "landmark": "N"}]}
    src = tmp / f"{CASE}_{STUDY}_landmarks.json"
    src.write_text(json.dumps(doc), encoding="utf-8")
    bad = copy.deepcopy(doc)
    bad["version"] = "2.0"
    (tmp / "v2").mkdir(exist_ok=True)
    bad_p = tmp / "v2" / f"{CASE}_{STUDY}_landmarks.json"
    bad_p.write_text(json.dumps(bad), encoding="utf-8")
    evil = {"format": "dentalceph-redaction", "version": "1.0", "case_id": CASE, "study": STUDY,
            "regions": [["<img src=x onerror=\"document.title='INJECTED'\">", 0, 10, 10]]}
    evil_p = tmp / f"{CASE}_{STUDY}_regions.json"
    evil_p.write_text(json.dumps(evil), encoding="utf-8")
    rng = np.random.default_rng(11)
    rulers = []
    for _ in range(6):                                      # oblique, noisy, a ≠ 1: the page's preview = ruler_fit
        a, th = float(rng.uniform(0.95, 1.06)), float(rng.uniform(0.0, math.pi))
        mm = np.arange(0.0, 50.0, 10.0)
        phys = np.outer(mm, [math.cos(th), math.sin(th)]) + 30.0
        px = np.column_stack([phys[:, 0] / 0.1, phys[:, 1] / (a * 0.1)]) + rng.normal(0.0, 0.8, (5, 2))
        rulers.append(([{"px": [float(v) for v in q], "mm": float(m)} for q, m in zip(px, mm)], a))
    js_rulers = json.dumps(rulers)
    st_js = "() => window.dentalcephAnnotator.state()"
    entry_js = lambda c: f"() => window.dentalcephAnnotator.state().doc.landmarks[{json.dumps(c)}] || null"
    msg_js = "() => { const m = document.getElementById('msg'); return m.style.display === 'block' ? m.textContent : null; }"
    s_px, u1t = full["S"]["px"], full["U1T"]["px"]
    empty = [s_px[0] + 60.0, s_px[1] + 40.0]
    near_u1t = [u1t[0] + 6.0, u1t[1] + 4.0]
    a_px = full["A"]["px"]
    co_pair = full["Co"]["pair_px"]
    steps = [
        {"op": "open", "files": [str(f["view"]), str(src)]},
        {"op": "message", "name": "unknown"},
        {"op": "type", "selector": "#staff", "text": "AB"}, {"op": "key", "key": "Enter"},
        {"op": "eval", "name": "go_px", "js": entry_js("Go")},
        {"op": "eval", "name": "tag_aspect", "js": "() => window.dentalcephAnnotator.tagAspect().a"},
        {"op": "eval", "name": "ruler_js",
         "js": f"() => {js_rulers}.map(([t, a]) => window.dentalcephAnnotator.rulerFit(t, a))"},
        # a click near U1T places the selected L1T (not selecting U1T, which the next click would move)
        {"op": "select", "code": "L1T"}, {"op": "click_px", "px": near_u1t},
        {"op": "eval", "name": "l1t", "js": entry_js("L1T")}, {"op": "eval", "name": "u1t", "js": entry_js("U1T")},
        {"op": "eval", "name": "zoom", "js": "() => window.dentalcephAnnotator.state().view.z"},
        # S is placed: a click elsewhere does not move it; Shift + click does
        {"op": "select", "code": "S"}, {"op": "click_px", "px": empty},
        {"op": "eval", "name": "s_kept", "js": entry_js("S")}, {"op": "eval", "name": "s_kept_msg", "js": msg_js},
        {"op": "select", "code": "S"}, {"op": "click_px", "px": empty, "modifiers": ["Shift"]},
        {"op": "eval", "name": "s_moved", "js": entry_js("S")},
        {"op": "select", "code": "S"}, {"op": "key", "key": "u"}, {"op": "key", "key": "u"},
        {"op": "eval", "name": "s_after_u", "js": entry_js("S")},
        # an uncertain point of the model, moved: it keeps why it is uncertain
        {"op": "zoom_at", "at": full["Pog"]["px"], "z": 2.0},
        {"op": "drag", "from": full["Pog"]["px"], "to": [full["Pog"]["px"][0] + 15.0, full["Pog"]["px"][1]]},
        {"op": "eval", "name": "pog", "js": entry_js("Pog")}, {"op": "fit"},
        # a click on another placed point selects it
        {"op": "click_px", "px": full["N"]["px"]},
        {"op": "eval", "name": "sel_after_click", "js": "() => window.dentalcephAnnotator.state().sel"},
        {"op": "eval", "name": "n_after_click", "js": entry_js("N")},
        # B was not found by the model: placed by the doctor, nothing of the model's stays
        {"op": "select", "code": "B"}, {"op": "click_px", "px": full["B"]["px"]},
        {"op": "eval", "name": "b", "js": entry_js("B")},
        # Go to one contour: Л6 on Ar stays, not applying; undo — it applies again
        {"op": "select", "code": "Go"}, {"op": "key", "key": "c"},
        {"op": "eval", "name": "go_confirmed", "js": entry_js("Go")},
        {"op": "mode", "code": "Go", "mode": "single"},
        {"op": "eval", "name": "go_single", "js": entry_js("Go")},
        {"op": "eval", "name": "log_go", "js": "() => window.dentalcephAnnotator.state().log.slice(-1)[0]"},
        {"op": "select", "code": "Ar"},
        {"op": "eval", "name": "ar_warn", "js": "() => Array.from(document.querySelectorAll('#pane-point .warn')).map(e => e.textContent).join(' | ')"},
        {"op": "eval", "name": "ar_mark", "js": entry_js("Ar")},
        {"op": "key", "key": "Control+z"}, {"op": "select", "code": "Ar"},
        {"op": "eval", "name": "ar_warn_undone", "js": "() => document.querySelectorAll('#pane-point .warn').length"},
        # Ar coincident: К4 on RP stays, not applying
        {"op": "mode", "code": "Ar", "mode": "coincident"}, {"op": "select", "code": "RP"},
        {"op": "eval", "name": "rp_warn", "js": "() => Array.from(document.querySelectorAll('#pane-point .warn')).map(e => e.textContent).join(' | ')"},
        {"op": "eval", "name": "rp_mark", "js": entry_js("RP")},
        {"op": "key", "key": "Control+z"},
        # Go deleted: Л6 on Ar stays (it applies again with Go back)
        {"op": "select", "code": "Go"}, {"op": "key", "key": "Delete"},
        {"op": "eval", "name": "ar_after_go_deleted", "js": entry_js("Ar")},
        {"op": "key", "key": "Control+z"},
        # Co, not found by the model, placed as a pair; undo of its completion gives back the selection and contour —
        # the next click completes it again
        {"op": "pair", "code": "Co", "pair_px": co_pair, "zoom": 2.0},
        {"op": "eval", "name": "sel_after_pair", "js": "() => window.dentalcephAnnotator.state().sel"},
        {"op": "key", "key": "Control+z"},
        {"op": "eval", "name": "sel_after_undo", "js": "() => [window.dentalcephAnnotator.state().sel, window.dentalcephAnnotator.state().contour]"},
        {"op": "click_px", "px": co_pair[1]},
        {"op": "eval", "name": "co", "js": entry_js("Co")},
        # confirm all leaves the uncertain N; certain again — journal and no old confirmation
        {"op": "select", "code": "N"}, {"op": "key", "key": "u"},
        {"op": "click", "selector": "#btnConfirmAll"}, {"op": "message", "name": "confirm_all_msg"},
        {"op": "eval", "name": "n_unc", "js": entry_js("N")},
        {"op": "select", "code": "N"}, {"op": "key", "key": "c"},           # confirmed while uncertain
        {"op": "eval", "name": "n_unc_conf", "js": entry_js("N")},
        {"op": "select", "code": "N"}, {"op": "key", "key": "u"},
        {"op": "eval", "name": "n_certain", "js": entry_js("N")},
        # Ctrl+Z in the middle of a drag waits; the drag ends as a drag
        {"op": "fit"},
        {"op": "down", "px": a_px}, {"op": "move", "px": [a_px[0] + 20.0, a_px[1]]},
        {"op": "key", "key": "Control+z"}, {"op": "up"},
        {"op": "eval", "name": "a_dragged", "js": entry_js("A")},
        # a list gives the focus back after a choice: ↑ then is the page's (previous point)
        {"op": "tab", "name": "image"}, {"op": "focus", "selector": "#profile"},
        {"op": "select_option", "selector": "#profile", "value": "left"},
        {"op": "eval", "name": "sel_before_up", "js": "() => window.dentalcephAnnotator.state().sel"},
        {"op": "key", "key": "ArrowUp"},
        {"op": "eval", "name": "after_up", "js": "() => [window.dentalcephAnnotator.state().doc.image.profile, window.dentalcephAnnotator.state().sel]"},
        {"op": "tab", "name": "image"}, {"op": "select_option", "selector": "#profile", "value": "right"},
        # Ctrl+S with a value still being typed
        {"op": "type_into", "selector": "#age", "text": "16"},
        {"op": "save_key", "key": "Control+s", "name": "typed_age", "as": "typed_age.json"},
        {"op": "ruler", "ticks": [{"px": [300.0, 300.0]}, {"px": [300.0, 500.0]}]},
        {"op": "type_into", "selector": '[data-tick="1"]', "text": "25"},
        {"op": "save_key", "key": "Control+s", "name": "typed_tick", "as": "typed_tick.json"},
        {"op": "type_into", "selector": '[data-tick="1"]', "text": ""}, {"op": "key", "key": "Backspace"},
        {"op": "tab", "name": "ruler"},
        {"op": "save_refused", "selector": "#btnSave", "name": "empty_tick"},
        {"op": "type_into", "selector": '[data-tick="1"]', "text": "25"}, {"op": "tab", "name": "ruler"},
        {"op": "type_into", "selector": '[data-tick="1"]', "text": "0"}, {"op": "tab", "name": "ruler"},
        {"op": "save_refused", "selector": "#btnSave", "name": "same_values"},
        {"op": "type_into", "selector": '[data-tick="1"]', "text": "25"}, {"op": "tab", "name": "ruler"},
        {"op": "eval", "name": "close_ticks", "js": "() => { const R = window.dentalcephAnnotator.state().ruler; R[1].keep = R[1].px; R[1].px = [R[0].px[0], R[0].px[1] + 5]; return 1; }"},
        {"op": "save_refused", "selector": "#btnSave", "name": "too_close"},
        {"op": "eval", "name": "far_ticks", "js": "() => { const R = window.dentalcephAnnotator.state().ruler; R[1].px = R[1].keep; delete R[1].keep; return 1; }"},
        # regions: a file with markup is refused; a drawn region — whole pixels, floor and ceil
        {"op": "open", "files": [str(evil_p)]}, {"op": "message", "name": "evil"},
        {"op": "eval", "name": "after_evil", "js": "() => [document.title, window.dentalcephAnnotator.state().regions.length]"},
        # at zoom 8 a screen pixel is 0,125 image pixel: each corner lands within it of where it is aimed, so floor
        # (12,75 → 12) and ceil (100,25 → 101) differ from rounding (13, 100)
        {"op": "tab", "name": "text"}, {"op": "zoom_at", "at": [56.5, 28.0], "z": 8.0},
        {"op": "drag", "from": [12.75, 15.75], "to": [100.25, 40.25]},
        {"op": "eval", "name": "regions", "js": "() => window.dentalcephAnnotator.state().regions"},
        # whatever reaches the list of regions is text, not markup
        {"op": "eval", "name": "inject", "js": "() => { window.dentalcephAnnotator.state().regions.push(['<b id=\"inj\">x</b>', 0, 1, 1]); return 1; }"},
        {"op": "tab", "name": "text"},
        {"op": "eval", "name": "escaped", "js": "() => [document.getElementById('inj') === null, document.getElementById('regionList').textContent.includes('<b id')]"},
        {"op": "eval", "name": "uninject", "js": "() => window.dentalcephAnnotator.state().regions.pop() && 1"},
        # the limits of the schema
        {"op": "eval", "name": "push_ticks", "js": "() => { const S = window.dentalcephAnnotator.state(); for (let k = 0; k < 63; k++) S.ruler.push({px: [600 + k, 300], mm: 30 + k}); return S.ruler.length; }"},
        {"op": "save_refused", "selector": "#btnSave", "name": "too_many_ticks"},
        {"op": "eval", "name": "trim_ticks", "js": "() => { const S = window.dentalcephAnnotator.state(); S.ruler.length = 2; return S.ruler.length; }"},
        {"op": "eval", "name": "push_regions", "js": "() => { const S = window.dentalcephAnnotator.state(); for (let k = 0; k < 64; k++) S.regions.push([k, 100, k + 1, 101]); return S.regions.length; }"},
        {"op": "save_refused", "selector": "#btnSaveRegions", "name": "too_many_regions"},
        {"op": "eval", "name": "trim_regions", "js": "() => { const S = window.dentalcephAnnotator.state(); S.regions.length = 1; return S.regions.length; }"},
        # a format the page does not know
        {"op": "open", "files": [str(f["view"]), str(bad_p)]}, {"op": "wait", "ms": 300}, {"op": "message", "name": "v2"},
        {"op": "eval", "name": "still_open", "js": "() => window.dentalcephAnnotator.state().doc.version"},
        {"op": "save", "selector": "#btnSave", "name": "points"},
        # every placed point confirmed, one of them uncertain: the review is not «confirmed»
        {"op": "eval", "name": "status_unc", "js": "() => { const A = window.dentalcephAnnotator, S = A.state();"
                                                  " for (const e of Object.values(S.doc.landmarks)) e.confirmed = true;"
                                                  " S.doc.landmarks.N.status = 'uncertain'; return A.build().doc.review.status; }"},
    ]
    rep = _drive(browser_python, tmp, f["html"], steps, "clicks")
    ev = rep["evals"]
    tol = 1.5 / ev["zoom"]
    assert "ZZ" in ev["unknown"]
    assert np.allclose(ev["go_px"]["px"], np.mean(full["Go"]["pair_px"], axis=0), atol=1e-9)
    assert ev["tag_aspect"] == pytest.approx(1.03)
    for (ticks, a), js in zip(rulers, ev["ruler_js"]):
        py = ruler_fit(ticks, a)
        assert js["s"] == pytest.approx(py["spacing_mm"][1], rel=1e-9)
        assert js["rows"] == pytest.approx(py["spacing_mm"][0], rel=1e-9)
        assert js["sigma"] == pytest.approx(py["sigma_rel"], rel=1e-6)
    assert np.allclose(ev["l1t"]["px"], near_u1t, atol=tol) and ev["u1t"]["px"] == full["U1T"]["px"]
    assert ev["s_kept"]["px"] == s_px and ev["s_kept"]["confirmed"] and "уже поставлено" in ev["s_kept_msg"]
    sm = ev["s_moved"]
    assert np.allclose(sm["px"], empty, atol=tol) and not sm["confirmed"] and sm["reason"] == "moved_by_clinician"
    assert "cov_px" not in sm and "confidence" not in sm and sm["source"] == "model"
    assert ev["s_after_u"]["reason"] == "moved_by_clinician" and "status" not in ev["s_after_u"]
    pog = ev["pog"]
    assert pog["status"] == "uncertain" and pog["reason"] == "artifact"
    assert np.allclose(pog["px"], [full["Pog"]["px"][0] + 15.0, full["Pog"]["px"][1]], atol=0.75)
    assert ev["sel_after_click"] == "N" and ev["n_after_click"]["px"] == full["N"]["px"]
    assert set(ev["b"]) == {"px", "source"} and ev["b"]["source"] == "manual"
    assert np.allclose(ev["b"]["px"], full["B"]["px"], atol=tol)
    assert ev["go_confirmed"]["confirmed"] is True
    gs = ev["go_single"]
    assert gs["contours"] == "single" and "pair_px" not in gs and not gs.get("confirmed")
    assert ev["log_go"]["action"] == "mark_single" and np.allclose(ev["log_go"]["from_px"], ev["go_px"]["px"], atol=1e-3)
    assert "Go" in ev["ar_warn"] and ev["ar_mark"]["contour_continues_into"] == {"point": "Go", "contour": "posterior"}
    assert ev["ar_warn_undone"] == 0
    assert "Ar" in ev["rp_warn"] and ev["rp_mark"]["same_contour_as_ar"] is False
    assert ev["ar_after_go_deleted"]["contour_continues_into"] == {"point": "Go", "contour": "posterior"}
    assert ev["sel_after_pair"] == "MT" and ev["sel_after_undo"] == ["Co", 1]
    assert set(ev["co"]) == {"px", "pair_px", "source"} and ev["co"]["source"] == "manual"
    assert np.allclose(ev["co"]["pair_px"], co_pair, atol=0.75)
    assert "N" in ev["confirm_all_msg"] and not ev["n_unc"]["confirmed"] and ev["n_unc"]["status"] == "uncertain"
    assert ev["n_unc_conf"]["confirmed"] and ev["n_unc_conf"]["status"] == "uncertain"
    assert "status" not in ev["n_certain"] and not ev["n_certain"]["confirmed"]
    assert np.allclose(ev["a_dragged"]["px"], [a_px[0] + 20.0, a_px[1]], atol=tol)
    assert ev["after_up"][0] == "left" and ev["after_up"][1] != ev["sel_before_up"]
    assert json.loads(Path(rep["saved"]["typed_age"]).read_text(encoding="utf-8"))["patient"]["age_years"] == 16
    ticks_saved = json.loads(Path(rep["saved"]["typed_tick"]).read_text(encoding="utf-8"))["scale"]["ruler"]["ticks"]
    assert [t["mm"] for t in ticks_saved] == [0.0, 25.0]
    assert "у кожної поділки має бути значення" in ev["empty_tick"]
    assert "те саме значення" in ev["same_values"] and "надто близько" in ev["too_close"]
    assert "Файл областей" in ev["evil"] and ev["after_evil"][0] != "INJECTED" and ev["after_evil"][1] == 0
    assert ev["regions"] == [[12, 15, 101, 41]]
    assert ev["escaped"] == [True, True]
    assert ev["push_ticks"] == 65 and "65 поділок" in ev["too_many_ticks"]
    assert ev["push_regions"] == 65 and "64" in ev["too_many_regions"]
    assert "2.0" in ev["v2"] and ev["still_open"] in ("1.1", "1.2")
    assert ev["status_unc"] == "partially_confirmed"
    saved = json.loads(Path(rep["saved"]["points"]).read_text(encoding="utf-8"))
    validate_input(saved)
    assert saved["landmarks"]["ZZ"] == {"px": [5.0, 5.0]}                       # kept as it was
    log = saved["review"]["log"]
    assert log[:2] == doc["review"]["log"] and log[2]["seq"] == 6
    seqs = [e_["seq"] for e_ in log]
    assert seqs == sorted(seqs) and len(set(seqs)) == len(seqs)
    new = log[2:]
    assert all(e_["by"] == "AB" and "at" not in e_ for e_ in new)
    ca = [e_ for e_ in new if e_["action"] == "confirm_all"]
    assert ca and all(e_["landmark"] for e_ in ca) and "N" not in {e_["landmark"] for e_ in ca}
    assert any(e_["action"] == "mark_certain" and e_["landmark"] == "N" for e_ in new)
    s_moves = [e_ for e_ in new if e_["action"] == "move" and e_["landmark"] == "S"]
    assert len(s_moves) == 1 and s_moves[0]["from_px"] == pytest.approx(s_px, abs=1e-3)
    assert np.allclose(s_moves[0]["to_px"], empty, atol=tol)
    assert any(e_["action"] == "add" and e_["landmark"] == "B" for e_ in new)
    assert saved["landmarks"]["Ar"]["contour_continues_into"] == {"point": "Go", "contour": "posterior"}
    assert saved["landmarks"]["RP"]["same_contour_as_ar"] is False and "pair_px" in saved["landmarks"]["Go"]
    measured = copy.deepcopy(saved)
    measured["landmarks"].pop("ZZ")
    out = measure_case(measured, cfg, sigma_mm=0.5, samples=300)
    jsonschema.validate(out, OUT_SCHEMA)
    assert "pixel_aspect_corrected_by_device_profile" in out["flags"]
