"""Аудит 17.11.2026 (нотатки Проєкту claude/audit-dental-ceph-2026-11-17*.md): тести з поля «Критерій приймання»
знахідок і рішень лікаря 18.11 (РЛ-1 — а, РЛ-2 — а, РЛ-3 — а)."""

import copy
import json
import re
from pathlib import Path

import jsonschema
import numpy as np
import pytest
import yaml

from dentalceph.cli import main
from dentalceph.measure import InputError, frame_from_input, measure_case, validate_input
from dentalceph.phantoms import tracing_to_input

from conftest import CONFIGS, values

SCHEMA_DIR = Path(__file__).resolve().parents[1] / "src" / "dentalceph" / "schema"
OUT_SCHEMA = json.loads((SCHEMA_DIR / "ceph.schema.json").read_text(encoding="utf-8"))


def _valid(out):
    jsonschema.validate(out, OUT_SCHEMA)
    json.dumps(out, allow_nan=False)
    return out


def _swapped(typical, pairs):
    pts = {c: v.copy() for c, v in typical.items()}
    for a, b in pairs:
        pts[a], pts[b] = pts[b].copy(), pts[a].copy()
    return pts


# ---------------------------------------------------------------------------------------------------- P1-02
# Бік профілю, якого не вказано, мовчки вважався правим: віддзеркалене трасування без image.profile давало 42 виміри
# «ok», 17 з них — з протилежним знаком, і перевернуту систему FOP зі статусом ok; заміни значення за замовчуванням
# right → left не ловив жоден тест (R05 аудиту).  РЛ-3 (а): файл без боку профілю не рахується.

def test_p1_02_a_file_without_the_profile_side_is_refused(cfg, typical, tmp_path, capsys):
    """Критерій приймання: «файл без profile → відмова або позначка» — РЛ-3 (а): відмова, з поясненням, що зробити.
    Сам файл лишається чинним за схемою (заготовка import для знімка без Patient Orientation його не має)."""
    for mirrored in (False, True):                      # X2 аудиту — віддзеркалене трасування без image.profile
        doc = tracing_to_input(typical, mirrored=mirrored)
        del doc["image"]["profile"]
        validate_input(doc)
        with pytest.raises(InputError, match="не вказано бік профілю"):
            measure_case(doc, cfg)
        with pytest.raises(InputError, match="не вказано бік профілю"):
            frame_from_input(doc, cfg)
    p = tmp_path / "PHANTOM1_ceph_landmarks.json"
    p.write_text(json.dumps(doc), encoding="utf-8")
    assert main(["--config", str(CONFIGS), "measure", str(p), "--out", str(tmp_path / "out")]) == 2
    said = capsys.readouterr().out
    assert "[помилка]" in said and "бік профілю" in said and "анотаторі" in said
    assert not (tmp_path / "out").exists()                               # жодного результату
    assert main(["--config", str(CONFIGS), "sensitivity", "--landmarks", str(p)]) == 2
    assert "бік профілю" in capsys.readouterr().out


def test_p1_02_there_is_no_default_side(cfg, typical):
    """R05 аудиту: значення за замовчуванням не лишилося — вказаний бік проходить від файлу до результату, а те саме
    трасування з профілем ліворуч і праворуч дає ті самі виміри."""
    right = measure_case(tracing_to_input(typical), cfg)
    left = measure_case(tracing_to_input(typical, mirrored=True), cfg)
    assert right["orientation"]["profile_in_file"] == "right" and right["orientation"]["mirrored"] is False
    assert left["orientation"]["profile_in_file"] == "left" and left["orientation"]["mirrored"] is True
    for o in (right, left):
        assert o["orientation"]["profile_side_check"] == "consistent"
        assert not any(f.startswith(("profile_side", "line_direction")) for f in o["flags"])
        assert o["checks"]["line_directions"]["forward_checked"] == ["S→N", "Po→Or", "PNS→ANS", "M6c→PMc", "MT→Me"]
        assert o["checks"]["line_directions"]["forward_reversed"] == []
    for mid, m in right["measurements"].items():
        assert m["status"] == "ok" == left["measurements"][mid]["status"]
        assert left["measurements"][mid]["value"] == pytest.approx(m["value"], abs=1e-9), mid
    assert left["reference_3d"]["points_fop"]["U1T"] == pytest.approx(right["reference_3d"]["points_fop"]["U1T"])


def test_p1_02_points_that_contradict_the_stated_side_show_nothing(cfg, typical):
    """Критерій приймання: віддзеркалене трасування → жодного виміру зі знаком у статусі ok, reference_3d.status ≠ ok.
    Файл каже right, а точки лежать як у профілю ліворуч: усі п'ять ліній «уперед» перевернуті — жодного виміру (ні
    зі знаком, ні без: система координат перевернута вся), блок для 3D-планувальника порожній, позначка й перше
    повідомлення — про бік профілю."""
    doc = tracing_to_input(typical, mirrored=True)
    doc["image"]["profile"] = "right"
    out = _valid(measure_case(doc, cfg))
    assert "profile_side_contradicted" in out["flags"] and "line_direction_unexpected" in out["flags"]
    ld = out["checks"]["line_directions"]
    assert ld["profile_side"] == "contradicted" == out["orientation"]["profile_side_check"]
    assert ld["forward_reversed"] == ld["forward_checked"] and len(ld["forward_checked"]) == 5
    # the signed measures of the audit's X2 (Overbite, the convexity, the lower lip to the E line, U1–NA, SN–GoGn)
    # would have changed their sign — what the mirrored points give when read as a right profile
    as_right = values(cfg, {c: np.array([-v[0], v[1]]) for c, v in typical.items()})
    straight = values(cfg, typical)
    flipped = [m for m in straight if straight[m] is not None and abs(as_right[m] + straight[m]) < 1e-6
               and abs(straight[m]) > 1e-6]
    assert {"Overbite", "Convexity", "Li_E", "U1_NA_mm", "SN_GoGn"} <= set(flipped) and len(flipped) >= 17
    for mid, m in out["measurements"].items():
        assert m["status"] == "hidden_profile_side" and m["value"] is None, mid
        assert m["hidden_reason"] == "profile_side_contradicted" and m["uncertainty"] is None
        assert m["norm"]["status"] == "not_compared" and m["norm"]["z"] is None
    r3 = out["reference_3d"]
    assert r3["status"] == "hidden_profile_side" and r3["reason"] == "profile_side_contradicted"
    assert r3["frame"] is None and r3["points_fop"] == {} and r3["incisor_axes"] == {}
    assert all(a["status"] == "hidden_profile_side" and a["value"] is None for a in r3["angles"].values())
    assert out["messages_uk"][0].startswith("Точки суперечать вказаному боку профілю (image.profile: right): 5 з 5")
    assert not any(m.startswith("Лінія S → N") for m in out["messages_uk"])       # named once, in the first message
    assert out["uncertainty"]["estimated"] is False and out["uncertainty"]["reason"] == "profile_side_contradicted"
    assert {"parameter": "profile_side_check.rule", "value": "majority_of_forward_lines_min_2", "status": "verify",
            "config": None} in out["assumptions"]
    # with σ of the points the Monte-Carlo does not run either: nothing to estimate in a flipped frame
    out_s = _valid(measure_case(doc, cfg, sigma_mm=0.5))
    assert all(m["status"] == "hidden_profile_side" for m in out_s["measurements"].values())
    assert out_s["uncertainty"]["estimated"] is False
    # the side stated correctly — the same tracing is measured as usual
    doc["image"]["profile"] = "left"
    assert all(m["status"] == "ok" for m in measure_case(doc, cfg)["measurements"].values())


@pytest.mark.parametrize("pairs, keep, want, hidden", [
    # all five lines on the image (the audit: «≥ 3 з 5»)
    ([("S", "N")], None, "not_decided", False),
    ([("S", "N"), ("Po", "Or")], None, "not_decided", False),
    ([("S", "N"), ("Po", "Or"), ("PNS", "ANS")], None, "contradicted", True),
    ([("S", "N"), ("Po", "Or"), ("PNS", "ANS"), ("MT", "Me")], None, "contradicted", True),
    # an incomplete tracing — more than half of the lines checked, two at least (my reading, verify)
    ([("S", "N")], ["S", "N", "A", "B"], "not_decided", False),                       # 1 of 1: swapped points as likely
    ([("S", "N")], ["S", "N", "Po", "Or", "A", "B"], "not_decided", False),           # 1 of 2
    ([("S", "N"), ("Po", "Or")], ["S", "N", "Po", "Or", "A", "B"], "contradicted", True),      # 2 of 2
    ([("S", "N"), ("Po", "Or")], ["S", "N", "Po", "Or", "PNS", "ANS", "A", "B"], "contradicted", True),   # 2 of 3
    ([("S", "N"), ("Po", "Or")], ["S", "N", "Po", "Or", "PNS", "ANS", "MT", "Me"], "not_decided", False),  # 2 of 4
    ([], ["U1T", "U1A", "L1T", "L1A"], "not_checked", False),                         # no such line on the image
])
def test_p1_02_the_rule_is_the_majority_of_the_forward_lines(cfg, typical, pairs, keep, want, hidden):
    """«≥ 3 з 5 очікуваних напрямків уперед перевернуті» (аудит); коли ліній на знімку менше — більшість перевірених і
    щонайменше дві.  Одна-дві переплутані пари точок — як і досі: позначка line_direction_unexpected і повідомлення
    (тепер і про бік профілю), виміри показано."""
    doc = tracing_to_input(_swapped(typical, pairs))
    if keep is not None:
        doc["landmarks"] = {c: d for c, d in doc["landmarks"].items() if c in keep}
    out = _valid(measure_case(doc, cfg))
    ld = out["checks"]["line_directions"]
    assert ld["profile_side"] == want == out["orientation"]["profile_side_check"]
    assert len(ld["forward_reversed"]) == len(pairs)
    assert ("profile_side_contradicted" in out["flags"]) is hidden
    shown = [m for m in out["measurements"].values() if m["value"] is not None]
    if hidden:
        assert not shown and out["reference_3d"]["status"] == "hidden_profile_side"
        assert all(m["status"] == "hidden_profile_side" for m in out["measurements"].values())
    else:
        assert shown and not any(m["status"] == "hidden_profile_side" for m in out["measurements"].values())
        assert out["reference_3d"]["status"] != "hidden_profile_side"
        if pairs:
            assert "line_direction_unexpected" in out["flags"]
            assert any("і бік профілю (у файлі — right)" in m for m in out["messages_uk"])
            assert any(a["parameter"] == "profile_side_check.rule" for a in out["assumptions"])
        else:
            assert not any(a["parameter"] == "profile_side_check.rule" for a in out["assumptions"])


def test_p1_02_a_line_that_should_run_down_says_nothing_about_the_side(cfg, typical):
    """Лінії «вниз» (N → A, N → B) від боку профілю не залежать: перевернута — лише про точки."""
    out = measure_case(tracing_to_input(_swapped(typical, [("N", "A")])), cfg)
    assert "N→A" in out["checks"]["line_directions"]["unexpected"]
    assert out["checks"]["line_directions"]["forward_reversed"] == []
    msg = next(m for m in out["messages_uk"] if m.startswith("Лінія N → A"))
    assert "бік профілю" not in msg
    assert out["orientation"]["profile_side_check"] == "consistent"


# ---------------------------------------------------------------------------------------------------- P1-03
# Дорослі норми застосовувалися до дітей без позначки: набір за замовчуванням «Класичні норми, дорослі» не мав
# вікових меж, і пацієнт 9 років отримував z і статус «норма» за дорослими нормами.  РЛ-1 (а): доросла норма до 18
# років — без статусу, з позначкою.

VERDICTS = {"normal", "high", "low", "borderline", "in_range", "below_range", "above_range"}
ADULT = {"age_years": [18.0, None]}


@pytest.mark.parametrize("dentition", [None, "mixed", "permanent"])
def test_p1_03_adult_norms_give_a_child_no_status(cfg, typical, dentition):
    """Критерій приймання: «вік 9 → немає z з дорослого набору або є позначка norm_population_mismatch» (X4 аудиту —
    зі змінним прикусом і без нього).  РЛ-1 (а): норму, відхилення й z показано, статусу немає, позначка є — і на
    справі, і біля кожного числа (norm.population)."""
    doc = tracing_to_input(typical, sex="M", age_years=9)
    if dentition:
        doc["patient"]["dentition"] = dentition
    out = _valid(measure_case(doc, cfg))
    assert "norm_population_mismatch" in out["flags"] and "norm_population_age_unknown" not in out["flags"]
    for mid in ("SNA", "SNB", "ANB", "SN_GoGn", "N_S_Ar"):                 # the five the audit names
        nb = out["measurements"][mid]["norm"]
        assert nb["selection"] == "selected" and "mean" in nb["entry"] and "sd" in nb["entry"]     # the norm is shown
        assert nb["status"] == "reference_only" and nb["reason"] == "norm_population_mismatch"
        assert nb["population"] == {**ADULT, "patient": "outside"}
        assert nb["z"] is not None and nb["deviation"] is not None                                 # РЛ-1 (а)
    assert not [mid for mid, m in out["measurements"].items() if m["norm"]["status"] in VERDICTS]
    said = [m for m in out["messages_uk"] if "норми набору" in m]
    assert len(said) == 1 and said[0].startswith("Пацієнтові 9 р.") and "від 18 років" in said[0]
    assert "без статусу" in said[0]
    # the threshold of z gave no status — it is not among the parameters that took part
    assert not any(a["parameter"] == "z_status.normal_within" for a in out["assumptions"])


@pytest.mark.parametrize("age, patient, verdicts", [
    (9.0, "outside", False), (17.99, "outside", False), (18.0, "inside", True), (30.0, "inside", True),
    (None, "age_unknown", False),
])
def test_p1_03_the_age_of_the_population_decides_the_status(config_copy, typical, age, patient, verdicts):
    """«До 18 років» — без статусу; з 18 — зі статусом; вік не вказано — як до 18, зі своєю позначкою (виправлення
    знахідки: «вік нижчий за межу чи невідомий»).  Значення z — те саме, що в дорослого: змінюється лише статус."""
    from dentalceph.config import load_config

    config_copy.edit("norms/classic.yaml", lambda d: d["norms"]["SNA"]["entries"][0].update(mean=92.0))   # z ≈ −2,9
    cfg_ = load_config(config_copy.root)
    out = _valid(measure_case(tracing_to_input(typical, sex="F", age_years=age), cfg_))
    nb = out["measurements"]["SNA"]["norm"]
    z_adult = (out["measurements"]["SNA"]["value"] - 92.0) / 3.5
    assert nb["z"] == pytest.approx(z_adult) and z_adult < -2.0
    assert nb["deviation"] == pytest.approx(out["measurements"]["SNA"]["value"] - 92.0)
    assert nb["population"] == {**ADULT, "patient": patient}
    if verdicts:
        assert nb["status"] == "low" and nb["reason"] is None
        assert not any(f.startswith("norm_population") for f in out["flags"])
        assert out["measurements"]["Jarabak_ratio"]["norm"]["status"] in ("in_range", "below_range", "above_range")
        assert any(a["parameter"] == "z_status.normal_within" for a in out["assumptions"])
    else:
        reason = "norm_population_mismatch" if patient == "outside" else "norm_population_age_unknown"
        assert nb["status"] == "reference_only" and nb["reason"] == reason
        assert reason in out["flags"] and len([f for f in out["flags"] if f.startswith("norm_population")]) == 1
        # a norm given as a range gives no «in range / below / above» either
        jr = out["measurements"]["Jarabak_ratio"]["norm"]
        assert jr["status"] == "reference_only" and jr["reason"] == reason
        # a norm that gives no status for another reason keeps that reason; the population is said beside it
        fma = out["measurements"]["FMA"]["norm"]
        assert fma["reason"] == "treatment_target_without_sd" and fma["population"]["patient"] == patient
        assert not [mid for mid, m in out["measurements"].items() if m["norm"]["status"] in VERDICTS]
    if age is None:
        said = next(m for m in out["messages_uk"] if "норми набору" in m)
        assert said.startswith("Вік пацієнта не вказано") and "вкажіть вік" in said


def test_p1_03_an_entry_with_its_own_age_band_is_its_own_population(cfg, typical):
    """Запис з власними межами віку (Li_E: 8,5–9 років і від 18) вибирається за ними, як і досі, — вік популяції
    набору його не стосується."""
    from dentalceph import norms as N

    for age, band in ((9.0, [8.5, 9.0]), (30.0, [18.0, None])):
        ch = N.select(cfg, "classic", "Li_E", "M", age)
        assert ch.selection == "selected" and ch.entry["age"] == band and ch.population is None
    assert N.select(cfg, "classic", "Li_E", "M", 12.0).selection == "no_entry_for_patient"
    assert N.select(cfg, "classic", "Li_E", "M", None).selection == "needs_age"
    assert N.select(cfg, "classic", "SNA", None, 9.0).population == {**ADULT, "patient": "outside"}
    assert N.population_match([18.0, None], 18.0) == "inside" and N.population_match([18.0, None], 17.9) == "outside"
    assert N.population_match([None, 12.0], 12.0) == "inside" and N.population_match([None, 12.0], 12.5) == "outside"
    assert N.population_match([8.0, 12.0], None) == "age_unknown"


def test_p1_03_a_set_without_a_population_age_is_as_before(cfg, typical):
    """Набір, вибраний вручну, без віку популяції (riedel1952_mixed — вік вибірки не записано, verify) вік не
    перевіряє: статус є, поля population немає."""
    out = _valid(measure_case(tracing_to_input(typical, sex="M", age_years=9), cfg, norm_set="riedel1952_mixed"))
    nb = out["measurements"]["SNB"]["norm"]
    assert nb["status"] in ("normal", "high", "low") and "population" not in nb
    assert not any(f.startswith("norm_population") for f in out["flags"])


def test_p1_03_check_config_requires_the_population_age_of_the_default_set(cfg, config_copy):
    """Критерій приймання: «check-config вимагає віку популяції для набору за замовчуванням».  І рішення РЛ-1 (а) —
    у конфігурації: дорослі — від 18 років."""
    from dentalceph.config import check_config, load_config

    assert cfg.norm_sets["classic"]["population_age_years"] == [18.0, None] and cfg.norm_sets["classic"]["default"]
    assert "population_age_years" not in cfg.norm_sets["riedel1952_mixed"]          # not the default set: optional
    assert check_config(cfg) == []
    from dentalceph.config import ConfigError

    config_copy.edit("norms/classic.yaml", lambda d: d.pop("population_age_years"))
    problems = check_config(load_config(config_copy.root, check=False))
    assert any("norms/classic" in p and "вік своєї популяції" in p for p in problems)
    with pytest.raises(ConfigError, match="вік своєї популяції"):       # such a configuration does not load at all
        load_config(config_copy.root)
    assert main(["--config", str(config_copy.root), "check-config"]) == 1
    for bad in ([18.0, 12.0], "adult", [None, None], [18.0], [-1.0, None], [True, None]):
        config_copy.edit("norms/classic.yaml", lambda d, bad=bad: d.update(population_age_years=bad))
        problems = check_config(load_config(config_copy.root, check=False))
        assert any("norms/classic: population_age_years" in p for p in problems), bad
    for good in ([18.0, None], [None, 17.9], [12, 17.9]):
        config_copy.edit("norms/classic.yaml", lambda d, good=good: d.update(population_age_years=good))
        assert check_config(load_config(config_copy.root)) == [], good
    # a set that is not the default one: a wrong band is still a problem
    config_copy.edit("norms/riedel1952_mixed.yaml", lambda d: d.update(population_age_years=[12.0, 7.0]))
    assert any("norms/riedel1952_mixed: population_age_years" in p
               for p in check_config(load_config(config_copy.root, check=False)))


# ---------------------------------------------------------------------------------------------------- P1-01
# Один контур двобічної точки в режимі за замовчуванням (σ точок не задано, Монте-Карло немає): вимір виходив зі
# значенням видимого контуру, status ok, flags [] і статусом норми за точковим z, хоча модуль сам передбачив
# подвоєння.  РЛ-2 (а): значення видимого контуру, позначка й значення для обох боків.

def _one_contour(doc, code, which):
    """The doc with ``code`` seen as ONE contour — the first or the second of its pair («the other is not visible»)."""
    d = copy.deepcopy(doc)
    e = d["landmarks"][code]
    e["px"] = e.pop("pair_px")[which]
    e["contours"] = "single"
    return d


@pytest.fixture(scope="module")
def rotated(cfg, typical):
    """The audit's phantom (X3): rotation 3°, tilt 1°, two contours of the bilateral structures; an adult."""
    from dentalceph.phantoms import bilateral_pairs

    pairs = bilateral_pairs(typical, cfg.geometry, psi_deg=3.0, phi_deg=1.0)
    doc = tracing_to_input(typical, pairs=pairs, sex="M", age_years=30)
    return doc, measure_case(doc, cfg)


@pytest.mark.parametrize("code, which, mids", [
    ("Ar", 0, ("S_Ar_Go", "Ar_Go_Me", "N_S_Ar")), ("Ar", 1, ("S_Ar_Go", "Ar_Go_Me", "N_S_Ar")),
    ("Go", 0, ("Ar_Go_Me", "S_Ar_Go")), ("Go", 1, ("Ar_Go_Me", "S_Ar_Go")),
    ("Po", 0, ("FMA",)), ("Po", 1, ("FMA",)), ("Or", 0, ("FMA",)), ("Or", 1, ("FMA",)),
])
def test_p1_01_one_contour_without_sigma_is_flagged_at_the_measure(cfg, rotated, code, which, mids):
    """Критерій приймання: «фантом ψ = 3°, один контур Ar, без σ → у блоці S_Ar_Go є позначка й діапазон, який містить
    значення за двома контурами; те саме для Go, Po, Or».  Значення — як і досі, з видимого контуру (РЛ-2 а); поруч
    — значення для обох боків (одне з них — майже значення за двома контурами) і 95 % діапазон суміші."""
    doc, two = rotated
    out = _valid(measure_case(_one_contour(doc, code, which), cfg))             # σ of the points not set
    assert out["uncertainty"]["estimated"] is False and out["uncertainty"]["reason"] == "sigma_not_set"
    assert f"single_contour_side_unknown:{code}" in out["flags"]
    assert out["uncertainty"]["single_contour_range"]["method"] == "monte_carlo_mixture_only"
    assert code in out["uncertainty"]["single_contour_range"]["points"]
    for mid in mids:
        m, ref = out["measurements"][mid], two["measurements"][mid]["value"]
        sc = m["single_contour"]
        assert m["status"] == "ok" and f"single_contour_side_unknown:{code}" in m["flags"], mid
        assert code in sc["points"] and sc["side"][code] == "unknown" and sc["reason"] is None
        assert m["uncertainty"] == {"status": "not_estimated", "reason": "sigma_not_set"}
        # the value is the visible contour's — off the two-contour value (the finding: ±5,6° for S–Ar–Go)
        assert abs(m["value"] - ref) > 0.5, mid
        # both sides of the point: one of the values is the two-contour value (to the accuracy of the prediction)
        own = [e_["value"] for e_ in sc["values"] if all(sg_ == e_["sides"].get(c_) for c_, sg_ in
                                                         next(iter(sc["values"]))["sides"].items() if c_ != code)]
        assert len({e_["sides"][code] for e_ in sc["values"]}) == 2
        assert min(abs(v_ - ref) for v_ in own) < 0.5, (mid, own, ref)
        # … and the range covers it — and the reported value, and every side value
        lo, hi = sc["range95"]
        assert lo < ref < hi, (mid, lo, ref, hi)
        assert lo < m["value"] < hi and all(lo < e_["value"] < hi for e_ in sc["values"])
    assert sc["range95_reason"] is None
    # огляд: said once per point on the case — the per-measure flags do not leak there with the measure's id
    assert not [f_ for f_ in out["flags"] if f_.startswith("single_contour_side_") and f_.count(":") > 1]
    # a measure that does not rest on the point carries nothing
    sna = out["measurements"]["SNA"]
    assert "single_contour" not in sna and not [f for f in sna["flags"] if f.startswith("single_contour")]
    msg = next(m_ for m_ in out["messages_uk"] if m_.startswith("Двобічні точки з одним контуром"))
    assert code in msg and "значення для обох боків" in msg
    assert "95 % діапазон — лише від боку й геометрії знімка, без похибки точок" in msg     # not an interval of the measure


def test_p1_01_the_norm_status_is_borderline_when_the_sides_disagree(cfg, config_copy, rotated):
    """«Статус норми — borderline, якщо боки дають різні статуси»: норма S–Ar–Go зсунута так, що значення видимого
    контуру — «норма», а одного з боків — ні.  Без одноконтурної точки статус — за точковим z, як і досі."""
    from dentalceph.config import load_config

    doc, two = rotated
    one = _one_contour(doc, "Ar", 0)
    plain = measure_case(one, cfg)["measurements"]["S_Ar_Go"]
    lo_v = min(e_["value"] for e_ in plain["single_contour"]["values"])
    # the norm 2 SD = 12° above a value between the visible contour's and the lower side's
    mean = 0.5 * (plain["value"] + lo_v) + 12.0
    config_copy.edit("norms/classic.yaml", lambda d: d["norms"]["S_Ar_Go"]["entries"][0].update(mean=mean, sd=6.0))
    cfg_ = load_config(config_copy.root)
    m = _valid(measure_case(one, cfg_))["measurements"]["S_Ar_Go"]
    nb = m["norm"]
    assert N_status(nb["z"]) == "normal" and nb["status"] == "borderline"
    assert nb["z_sides"][0] < -2.0 < nb["z"] and nb["z_sides"][1] > nb["z"]
    assert nb["z_ci95"] is None                                   # no Monte-Carlo of the points: no interval of z
    # the same norm, two contours: one value, one status, nothing about the sides
    nb2 = measure_case(doc, cfg_)["measurements"]["S_Ar_Go"]["norm"]
    assert nb2["status"] in ("normal", "low", "high") and "z_sides" not in nb2


def N_status(z, thr=2.0):
    from dentalceph import norms as N

    return N.z_status(z, thr)


def test_p1_01_with_sigma_the_flag_and_the_sides_stay(cfg, rotated):
    """«Незалежно від σ»: з σ точок Монте-Карло дає інтервал (він охоплює обидва боки), а позначка й значення для
    обох боків лишаються біля числа; діапазону суміші окремо немає — він у самому інтервалі."""
    doc, two = rotated
    out = _valid(measure_case(_one_contour(doc, "Ar", 0), cfg, sigma_mm=0.5))
    m = out["measurements"]["S_Ar_Go"]
    sc = m["single_contour"]
    assert "single_contour_side_unknown:Ar" in m["flags"] and "single_contour_side_unknown:Ar" in out["flags"]
    assert len(sc["values"]) == 2 and sc["range95"] is None and sc["range95_reason"] == "sigma_set"
    lo, hi = m["uncertainty"]["ci95"]
    assert all(lo < e_["value"] < hi for e_ in sc["values"]) and lo < two["measurements"]["S_Ar_Go"]["value"] < hi
    assert "single_contour_range" not in out["uncertainty"]
    assert m["norm"]["z_sides"] is not None and m["norm"]["z_ci95"] is not None
    msg = next(m_ for m_ in out["messages_uk"] if m_.startswith("Двобічні точки з одним контуром"))
    assert "значення для обох боків" in msg and "95 % діапазон" not in msg      # the range is the interval itself


def test_p1_01_no_rotation_no_side_values_but_the_flag(cfg, typical):
    """Без жодної пари контурів ротацію не оцінено — подвоєння не передбачити, значень для обох боків немає (И4 б:
    значення й z без інтервалу), але позначка біля числа є, з причиною."""
    single = {c: "single" for c, d in cfg.landmarks.items() if d.get("bilateral")}
    out = _valid(measure_case(tracing_to_input(typical, contours=single, age_years=30), cfg))
    assert out["rotation"]["status"] != "ok"
    m = out["measurements"]["FMA"]
    sc = m["single_contour"]
    assert {"Po", "Or"} <= set(sc["points"]) and sc["values"] is None and sc["range95"] is None
    assert sc["range95_reason"] == "rotation_not_estimated"
    assert sc["reason"] == "rotation_not_estimated"
    assert {"single_contour_side_unknown:Po", "single_contour_side_unknown:Or"} <= set(m["flags"])
    assert "single_contour_range" not in out["uncertainty"]
    msg = next(m_ for m_ in out["messages_uk"] if m_.startswith("Двобічні точки з одним контуром"))
    assert "Значень для обох боків немає" in msg and "ротацію не оцінено" in msg
    # two contours that coincide are a pair (И4), not one contour: nothing to flag
    coincide = {c: "coincident" for c in single}
    out2 = measure_case(tracing_to_input(typical, contours=coincide, age_years=30), cfg)
    assert not [f for f in out2["flags"] if f.startswith("single_contour")]
    assert all("single_contour" not in m_ for m_ in out2["measurements"].values())


def test_p1_01_a_chosen_side_of_ar_is_said_at_the_measure(cfg, typical):
    """Ar, бік якого модуль вибрав сам (К1: інший бік за точкових оцінок неможливий), — значення вже з серединою
    цього боку; біля числа — позначка single_contour_side_chosen і значення лише можливих боків.  Нових правил для
    Ar тут немає: бік, ваги й запобіжник — ті самі."""
    from dentalceph.phantoms import bilateral_pairs

    found = None
    for psi in (2.0, 2.5, 3.0, 3.5, 4.0, 4.5):
        for which in (0, 1):
            pairs = bilateral_pairs(typical, cfg.geometry, psi_deg=psi, phi_deg=0.5)
            doc = _one_contour(tracing_to_input(typical, pairs=pairs, age_years=30), "Ar", which)
            out = measure_case(doc, cfg)
            if "ar_side_from_limit" in out["flags"]:
                found = out
                break
        if found:
            break
    assert found is not None, "жодна з перебраних ротацій не дала вибору боку за К1"
    out = _valid(found)
    ar = out["doubling"]["Ar"]
    m = out["measurements"]["S_Ar_Go"]
    sc = m["single_contour"]
    assert sc["side"]["Ar"] == "chosen" and "single_contour_side_chosen:Ar" in m["flags"]
    assert "single_contour_side_chosen:Ar" in out["flags"] and "single_contour_side_unknown:Ar" not in out["flags"]
    assert sc["chosen"]["Ar"] in ar["sides_possible"]
    assert sorted(e_["sides"]["Ar"] for e_ in sc["values"]) == sorted(ar["sides_possible"])
    chosen = next(e_["value"] for e_ in sc["values"] if e_["sides"]["Ar"] == sc["chosen"]["Ar"])
    assert chosen == pytest.approx(m["value"], abs=1e-9)             # the reported value is the chosen side's


def test_p1_01_too_many_one_contour_points_keep_the_flags_and_the_range(cfg, rotated):
    """FH–FOP спирається на Po, Or і чотири точки оклюзійної площини; усі з одним контуром — 2⁶ комбінацій боків не
    перелічено (технічна межа SINGLE_MAX_POINTS), але позначки й діапазон суміші біля числа є, і діапазон містить
    значення за двома контурами."""
    from dentalceph.measure import SINGLE_MAX_POINTS

    doc, two = rotated
    d = doc
    for c_ in ("Po", "Or", "U6", "L6"):
        d = _one_contour(d, c_, 1)
    assert all("pair_px" not in d["landmarks"][c_] for c_ in ("UPM", "LPM"))      # one contour in the phantom already
    out = _valid(measure_case(d, cfg))
    m = out["measurements"]["FH_FOP"]
    sc = m["single_contour"]
    assert set(sc["points"]) == {"Po", "Or", "U6", "L6", "UPM", "LPM"} and len(sc["points"]) > SINGLE_MAX_POINTS
    assert sc["values"] is None and sc["reason"] == "too_many_single_contours"
    assert all(f"single_contour_side_unknown:{c_}" in m["flags"] for c_ in sc["points"])
    lo, hi = sc["range95"]
    assert lo < m["value"] < hi and lo < two["measurements"]["FH_FOP"]["value"] < hi
    msg = next(m_ for m_ in out["messages_uk"] if m_.startswith("Двобічні точки з одним контуром"))
    assert f"у вимірі понад {SINGLE_MAX_POINTS} такі точки (там — лише діапазон)" in msg
    # SN–FOP rests on the four points of the occlusal plane alone — at the limit: its values are listed
    assert len(out["measurements"]["SN_FOP"]["single_contour"]["values"]) == 2 ** SINGLE_MAX_POINTS


def test_p1_01_rp_on_the_contour_of_ar_goes_with_its_side(cfg, rotated):
    """RP з одним контуром — на видимому контурі Ar (К4): бік RP окремо не перебирається, він іде з боком Ar; RP,
    позначений як контур іншого боку, іде в протилежний бік — і значення для боків Ar стають іншими."""
    doc, _ = rotated
    d = _one_contour(doc, "Ar", 0)
    assert "pair_px" not in d["landmarks"]["RP"]            # RP of the phantom has one contour
    out = _valid(measure_case(d, cfg))
    sc = out["measurements"]["S_Ar_Go"]["single_contour"]
    assert sc["points"] == ["Ar"] and [set(e_["sides"]) for e_ in sc["values"]] == [{"Ar"}, {"Ar"}]
    # no measure rests on RP itself (tGo is not measured), so nothing is said about it
    assert not [f for f in out["flags"] if f.startswith("single_contour") and f.endswith(":RP")]
    d2 = copy.deepcopy(d)
    d2["landmarks"]["RP"]["same_contour_as_ar"] = False
    out2 = measure_case(d2, cfg)
    assert "same_contour_as_ar_not_applicable" not in out2["flags"]
    sc2 = out2["measurements"]["S_Ar_Go"]["single_contour"]
    v1, v2 = (sorted(e_["value"] for e_ in x["values"]) for x in (sc, sc2))
    assert max(abs(a - b) for a, b in zip(v1, v2)) > 0.05


def test_p1_01_single_contour_check_on_phantoms(cfg, tmp_path, capsys):
    """`dentalceph single-contour-check` — рядок для docs/coverage.md: частка вимірів, де діапазон покриває правду."""
    from dentalceph.validation import single_contour_check, single_contour_markdown

    res = single_contour_check(cfg, n=40, seed=0, noise_mm=(0.0,))
    part = res["noise"][0]
    allr = part["groups"]["усі"]
    assert res["config_hash"] == cfg.hash and part["phantoms"] == 40 and part["phantoms_with_single_contour"] > 20
    assert allr["with_values"] > 100 and allr["with_range"] > 100
    assert allr["range95_coverage"] > 0.85                      # without landmark noise the mixture is the whole story
    assert allr["side_value_nearer_share"] > 0.5 and allr["rms_nearest_side_deg"] < allr["rms_visible_deg"]
    assert sum(allr["no_values"].values()) == allr["measures"] - allr["with_values"]
    assert single_contour_check(cfg, n=40, seed=0, noise_mm=(0.0,)) == res            # reproducible
    # by measure: «частка фантомів, де діапазон покриває правду» for every measure that rests on such a point
    bm = part["by_measure"]
    assert bm["S_Ar_Go"]["with_range"] <= bm["S_Ar_Go"]["measures"] <= 40 and bm["S_Ar_Go"]["name_uk"].startswith("S–Ar–Go")
    assert sum(r_["with_range"] for r_ in bm.values()) == allr["with_range"]
    assert sum(r_["measures"] for r_ in bm.values()) == allr["measures"]
    assert "SNA" not in bm                                       # no bilateral point in it
    text = single_contour_markdown(res)
    assert "| усі |" in text and "| Ar |" in text and "Діапазон 95 % покриває правду" in text
    assert "| S–Ar–Go (суглобовий кут) |" in text and "покриває правду |" in text
    # the phantom's asymmetry with the very SDs the module assumes: other phantoms, the same counts by construction
    res_s = single_contour_check(cfg, n=10, seed=0, noise_mm=(0.0,), asym_model="sanders")
    res_u = single_contour_check(cfg, n=10, seed=0, noise_mm=(0.0,))
    assert (res_s["asym_model"], res_u["asym_model"], res["asym_model"]) == ("sanders", "uniform", "uniform")
    assert res_s["noise"][0]["groups"]["усі"] != res_u["noise"][0]["groups"]["усі"]
    with pytest.raises(ValueError):
        single_contour_check(cfg, n=1, asym_model="other")
    js = tmp_path / "out" / "scc.json"
    assert main(["--config", str(CONFIGS), "single-contour-check", "--n", "3", "--noise-mm", "0", "--json",
                 str(js)]) == 0
    assert "| усі |" in capsys.readouterr().out and json.loads(js.read_text(encoding="utf-8"))["n"] == 3
    assert main(["--config", str(CONFIGS), "single-contour-check", "--n", "2", "--noise-mm", "0", "--asym-model",
                 "sanders", "--json", str(js)]) == 0
    assert json.loads(js.read_text(encoding="utf-8"))["asym_model"] == "sanders"
    capsys.readouterr()
    assert main(["--config", str(CONFIGS), "single-contour-check", "--n", "0"]) == 2
    assert main(["--config", str(CONFIGS), "single-contour-check", "--noise-mm", "-1"]) == 2


# ---------------------------------------------------------------------------------------------------- P2-04
# Розділ unconfirmed конфігів (з нього — блок assumptions результату) був неповний: ear_rods.rho_min_sigma і
# projection.g.device_determined_max_width мали «verify» лише в коментарі, а ще з півтора десятка чисел розділу 8 аудиту
# (D, центральний промінь, h для Go, Ar, Co, U6, смуга 1,08–1,16, еталони грубого масштабу …) діяли без жодної позначки.

_MARK = re.compile(r"\bverify\b|\bconfirm_by_clinician\b", re.IGNORECASE)
# a key: quoted, or plain (any characters but «:» and «#», not starting as a list item «- »)
_KEY = re.compile(r"""^(\s*)(?:"([^"]*)"|'([^']*)'|([^\s#'"-][^:#]*?|-[^\s#][^:#]*?))\s*:(?:\s|$)""")
_ITEM = re.compile(r"^(\s*)-(?:\s|$)")


def _comment(line):
    """(column of «#», the comment) of a YAML line — outside quotes; None — no comment."""
    q = None
    for i, ch in enumerate(line):
        if q:
            if ch == q:
                q = None
        elif ch in "'\"":
            q = ch
        elif ch == "#" and (i == 0 or line[i - 1] in " \t"):
            return i, line[i + 1:]
    return None


def config_marks(text):
    """[(key path | None, line number, comment)] — every comment of a YAML config that says «verify» or
    «confirm_by_clinician», with the key it speaks of: an inline comment — its key; a comment line under an inline
    comment, from its column on — the same key (a continuation); any other comment line — the next key (a comment
    above it); a comment after the last key — None.  A list item speaks of its key (огляд: «- x  # verify» was not seen).
    Where a comment speaks of something else than the key beside or under it, the check cannot tell: it reads the
    layout, not the words."""
    out, stack, pending, last = [], [], [], None
    for no, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            last = None
            continue
        m, c = (None if _ITEM.match(line) else _KEY.match(line)), _comment(line)
        it = _ITEM.match(line)
        if it is not None:                                                  # a list item — of the key above it
            while stack and stack[-1][0] > len(it.group(1)):
                stack.pop()
            path = ".".join(k_ for _, k_ in stack) or None
            out += [(path, n_, t_.strip()) for n_, t_ in pending if _MARK.search(t_)]
            pending, last = [], None
            if c is not None:
                if _MARK.search(c[1]):
                    out.append((path, no, c[1].strip()))
                last = (path, c[0])
            continue
        if m is None:
            if c is not None and not line[:c[0]].strip():                  # a comment line
                if last is not None and c[0] >= last[1]:                   # … continuing an inline comment
                    if _MARK.search(c[1]):
                        out.append((last[0], no, c[1].strip()))
                else:
                    last = None
                    pending.append((no, c[1]))
            continue
        ind = len(m.group(1))
        while stack and stack[-1][0] >= ind:
            stack.pop()
        stack.append((ind, next(g_ for g_ in m.groups()[1:] if g_ is not None)))
        path = ".".join(k_ for _, k_ in stack)
        out += [(path, n_, t_.strip()) for n_, t_ in pending if _MARK.search(t_)]
        pending, last = [], None
        if c is not None:
            if _MARK.search(c[1]):
                out.append((path, no, c[1].strip()))
            last = (path, c[0])
    return out + [(None, n_, t_.strip()) for n_, t_ in pending if _MARK.search(t_)]


def _code_assumptions():
    """The parameters the code itself writes into the assumptions block (measure._extra_assumptions)."""
    import inspect

    from dentalceph import measure as M

    return set(re.findall(r'add\("([\w.]+)"', inspect.getsource(M._extra_assumptions)))


def unmarked(text, code_names=frozenset()):
    """The marks of ``config_marks`` that no entry of the config's ``unconfirmed`` covers (the key itself or a key
    above it) — nor, for a rule of the code, «assumptions: <name>» of a parameter the code writes itself.  The
    ``unconfirmed`` section is its own legend."""
    entries = set((yaml.safe_load(text) or {}).get("unconfirmed") or {})
    bad = []
    for path, no, txt in config_marks(text):
        if path == "unconfirmed" or (path or "").startswith("unconfirmed."):
            continue
        if path is not None and any(path == e_ or path.startswith(e_ + ".") for e_ in entries):
            continue
        named = re.findall(r"assumptions:\s*([\w.]+)", txt)
        if named and set(named) <= set(code_names):
            continue
        bad.append((path, no, txt))
    return bad


def test_p2_04_every_verify_of_the_configs_has_an_entry():
    """Кожен коментар «verify» / «confirm_by_clinician» у geometry.yaml і uncertainty.yaml має запис у unconfirmed (а
    правило коду — назву свого припущення в assumptions); кожен запис — справжній параметр (check-config)."""
    from dentalceph.config import check_config, load_config

    names = _code_assumptions()
    assert "device_g_prior.conflict_rule" in names
    for f in ("geometry.yaml", "uncertainty.yaml"):
        text = (CONFIGS / f).read_text(encoding="utf-8")
        assert config_marks(text), f                       # the check sees the marks at all
        assert unmarked(text, names) == [], f
    geo = config_marks((CONFIGS / "geometry.yaml").read_text(encoding="utf-8"))
    # the two of the finding — said where they are set now
    assert {"ear_rods.rho_min_sigma", "projection.g.device_determined_max_width"} <= {p_ for p_, _, _ in geo}
    assert not [p_ for p_ in check_config(load_config(CONFIGS, check=False)) if "unconfirmed" in p_]


def test_p2_04_the_check_fails_when_an_entry_is_missing():
    """Критерій приймання: «тест падає, коли в коментарі є «verify», а запису немає» — сама перевірка на прикладі
    (коментар у рядку ключа, продовження під ним, коментар над ключем) і на справжньому конфігу без одного запису."""
    text = ("a:\n"
            "  b: 1          # джерела немає — verify\n"
            "  c: 2          # технічне,\n"
            "                # моє (confirm_by_clinician)\n"
            "# про d: verify\n"
            "d: 3\n"
            "e: 4\n"
            "unconfirmed:\n"
            "  a.b: verify   # verify — легенда\n")
    assert [(p_, n_) for p_, n_, _ in unmarked(text)] == [("a.c", 4), ("d", 5)]
    assert unmarked(text + "  a.c: confirm_by_clinician\n  d: verify\n") == []
    # a rule of the code names its own assumption — only one the code really writes
    rule = "f: 1   # моє правило, verify (assumptions: device_g_prior.conflict_rule)\nunconfirmed: {}\n"
    assert unmarked(rule, _code_assumptions()) == [] and unmarked(rule) != []
    assert unmarked(rule.replace("conflict_rule", "no_such_rule"), _code_assumptions()) != []
    # the configuration without one of its entries — the finding's two and an older one
    geo = (CONFIGS / "geometry.yaml").read_text(encoding="utf-8")
    for key in ("ear_rods.rho_min_sigma", "projection.g.device_determined_max_width", "asymmetry_sd_mm"):
        line = next(l_ for l_ in geo.splitlines(keepends=True)
                    if re.match(rf"  {re.escape(key)}: (verify|confirm_by_clinician)\b", l_))
        assert [p_ for p_, _, _ in unmarked(geo.replace(line, ""), _code_assumptions())] == [key], key


def test_p2_04_the_numbers_of_section_8_are_said_when_they_take_part(cfg, rotated):
    """Числа розділу 8 аудиту доходять до блока assumptions результату — лише коли брали участь: D і промінь від Po —
    коли рахувалося подвоєння й D невідоме; h — з таблиці; SN − 7° — без довіреної FH; грубий масштаб і відношення
    кроків — коли Монте-Карло рахувався без масштабу; device_determined_max_width — лише device-g."""
    doc, out = rotated
    got = {a_["parameter"]: a_ for a_ in out["assumptions"]}
    for k_ in ("projection.source_to_midsagittal_mm.unknown_range", "projection.source_to_midsagittal_mm.deterministic",
               "central_ray.offset_mm", "central_ray.sigma_mm", "half_width_prior_mm.Go", "half_width_prior_mm.Ar",
               "half_width_prior_mm.Co", "half_width_prior_mm.U6", "half_width_prior_mm.canine",
               "pair_midpoint_tolerance_mm", "pixel_spacing_to_imager_ratio"):
        assert got[k_]["status"] == "verify" and got[k_]["config"] == "geometry.yaml", k_
    assert got["projection.source_to_midsagittal_mm.unknown_range"]["value"] == [1355.0, 1524.0]
    assert got["central_ray.offset_mm"]["value"] == [2.3, -10.3]
    off = {"hp_from_sn_deg", "ear_rods.rho_min_sigma", "projection.g.device_determined_max_width",
           "aspect_ratio_unknown_range", "rough_scale_for_intervals.u1_rel_sd", "rough_scale_for_intervals.sn_rel_sd",
           "rough_scale_for_intervals.sn_reference.adult", "rough_scale_for_intervals.sn_reference.child",
           "u1_length_check.expected_mm"}
    assert not off & set(got)
    # D of the device known: its range and 1440 mm take no part
    d = copy.deepcopy(doc)
    d["scale"]["source_to_midsagittal_mm"] = 1500.0
    got_d = {a_["parameter"] for a_ in measure_case(d, cfg)["assumptions"]}
    assert not {"projection.source_to_midsagittal_mm.unknown_range",
                "projection.source_to_midsagittal_mm.deterministic"} & got_d and "central_ray.offset_mm" in got_d
    # FH not trusted (Or uncertain): the head horizontal is SN − 7°
    d = copy.deepcopy(doc)
    d["landmarks"]["Or"]["status"] = "uncertain"
    o_ = measure_case(d, cfg)
    assert o_["orientation"]["reference_horizontal"] == "HP_SN_minus_7"
    assert "hp_from_sn_deg" in {a_["parameter"] for a_ in o_["assumptions"]}
    # no scale, σ of the points: the rough scale (U1 and S–N, the adult reference) and the unknown pixel aspect
    d = copy.deepcopy(doc)
    d["scale"] = {"method": "none"}
    got_r = {a_["parameter"]: a_ for a_ in _valid(measure_case(d, cfg, sigma_mm=0.5))["assumptions"]}
    for k_ in ("rough_scale_for_intervals.u1_rel_sd", "rough_scale_for_intervals.sn_rel_sd",
               "rough_scale_for_intervals.sn_reference.adult", "u1_length_check.expected_mm",
               "aspect_ratio_unknown_range"):
        assert got_r[k_]["status"] == "verify", k_
    assert got_r["aspect_ratio_unknown_range"]["config"] == "uncertainty.yaml"
    assert "rough_scale_for_intervals.sn_reference.child" not in got_r
    # … a child of 10: the reference of 8–12 years, no U1 (only from 11)
    d["patient"]["age_years"] = 10
    got_c = {a_["parameter"] for a_ in measure_case(d, cfg, sigma_mm=0.5)["assumptions"]}
    assert "rough_scale_for_intervals.sn_reference.child" in got_c
    assert not {"rough_scale_for_intervals.sn_reference.adult", "rough_scale_for_intervals.u1_rel_sd"} & got_c


# ---------------------------------------------------------------------------------------------------- P2-05
# Вхід не перевіряв, що точка лежить на знімку: (−500; 99 999) на знімку 1886 × 1950 давала губу до E-лінії −7,46 мм
# зі статусом ok; дві різні точки з однаковими координатами (A = B) теж приймалися без слова.

def test_p2_05_a_point_outside_the_image_is_refused(cfg, typical, tmp_path, capsys):
    """Точка поза кадром — файл не рахується (як файл без боку профілю, РЛ-3): InputError з назвою точки й
    координатами; CLI measure і sensitivity — код 2, результату немає.  Другий контур поза кадром — те саме; точка на
    самій межі кадру рахується."""
    doc = tracing_to_input(typical, age_years=30)
    w_, h_ = doc["image"]["width_px"], doc["image"]["height_px"]
    assert (w_, h_) == (1886, 1950)
    bad = copy.deepcopy(doc)
    bad["landmarks"]["Li"]["px"] = [-500.0, 99999.0]                    # X6 аудиту
    for f_ in (validate_input, lambda d_: measure_case(d_, cfg)):
        with pytest.raises(InputError, match=r"поза кадром знімка \(1886 × 1950 пікселів\): Li \(-500; 99999\)"):
            f_(bad)
    p = tmp_path / "PHANTOM1_ceph_landmarks.json"
    p.write_text(json.dumps(bad), encoding="utf-8")
    assert main(["--config", str(CONFIGS), "measure", str(p), "--out", str(tmp_path / "out")]) == 2
    said = capsys.readouterr().out
    assert "[помилка]" in said and "поза кадром" in said and "Li" in said and "анотаторі" in said
    assert not (tmp_path / "out").exists()
    assert main(["--config", str(CONFIGS), "sensitivity", "--landmarks", str(p)]) == 2
    assert "поза кадром" in capsys.readouterr().out
    # just past an edge, each of the four; a contour of a pair
    for k_, xy in ((0, -0.01), (0, w_ + 0.01), (1, -0.01), (1, h_ + 0.01)):
        d = copy.deepcopy(doc)
        d["landmarks"]["Pog"]["px"][k_] = xy
        with pytest.raises(InputError, match="поза кадром.*Pog"):
            validate_input(d)
    from dentalceph.phantoms import bilateral_pairs

    two = tracing_to_input(typical, pairs=bilateral_pairs(typical, cfg.geometry, psi_deg=3.0), age_years=30)
    two["landmarks"]["Go"]["pair_px"][1] = [float(w_) + 5.0, 100.0]
    with pytest.raises(InputError, match="поза кадром.*Go"):
        validate_input(two)
    # on the edges of the frame — taken (the lower lip on the right edge, Me on the bottom one)
    d = copy.deepcopy(doc)
    d["landmarks"]["Li"]["px"][0] = float(w_)
    d["landmarks"]["Me"]["px"][1] = float(h_)
    validate_input(d)
    out = _valid(measure_case(d, cfg))
    assert out["measurements"]["SNA"]["status"] == "ok" and out["measurements"]["Li_E"]["value"] is not None


def test_p2_05_different_points_on_one_spot_are_warned_about(cfg, typical):
    """Дві різні точки з однаковими координатами — попередження (позначка й повідомлення), а не відмова: на знімку
    вони бувають в одному місці (U1T і L1T при прямому прикусі); виміри — з точками як є."""
    doc = tracing_to_input(typical, age_years=30)
    clean = measure_case(doc, cfg)
    assert not [f for f in clean["flags"] if f.startswith("landmarks_same_position")]
    d = copy.deepcopy(doc)
    d["landmarks"]["B"]["px"] = list(d["landmarks"]["A"]["px"])         # X6 аудиту: A = B
    out = _valid(measure_case(d, cfg))
    assert "landmarks_same_position:A,B" in out["flags"]
    msg = next(m_ for m_ in out["messages_uk"] if m_.startswith("Точки A і B мають однакові координати"))
    assert "перевірте розмітку" in msg
    m = out["measurements"]
    assert m["SNA"]["status"] == "ok" and m["ANB"]["value"] == pytest.approx(0.0, abs=1e-9)
    # three at one spot — one flag naming them all; a pair of contours is not «different points»
    d["landmarks"]["Pog"]["px"] = list(d["landmarks"]["A"]["px"])
    out3 = measure_case(d, cfg)
    assert [f for f in out3["flags"] if f.startswith("landmarks_same_position")] == ["landmarks_same_position:A,B,Pog"]
    assert any(m_.startswith("Точки A, B і Pog мають однакові координати") for m_ in out3["messages_uk"])
    # close is not the same: only exactly equal coordinates
    d = copy.deepcopy(doc)
    d["landmarks"]["B"]["px"] = [d["landmarks"]["A"]["px"][0] + 0.01, d["landmarks"]["A"]["px"][1]]
    assert not [f for f in measure_case(d, cfg)["flags"] if f.startswith("landmarks_same_position")]


# ---------------------------------------------------------------------------------------------------- огляд 18.11
# Незалежний огляд п'яти виправлень (окремий агент, 52 навмисні поломки): виправлення його знахідок і тести на
# поломки, яких не ловив жоден тест.

def _no_scale(doc):
    d = copy.deepcopy(doc)
    d["scale"] = {"method": "none"}
    return d


def _assumed(out):
    return {a_["parameter"] for a_ in out["assumptions"]}


PROJ_8 = {"projection.source_to_midsagittal_mm.unknown_range", "projection.source_to_midsagittal_mm.deterministic",
          "central_ray.offset_mm", "central_ray.sigma_mm"}


def test_review_p2_04_projection_numbers_follow_what_the_doubling_used(cfg, rotated):
    """Знахідка 1: без довіреного мм подвоєння рахується (ротація за грубим масштабом), а D і промінь Po + зсув у
    assumptions не потрапляли; знахідка 7: ТРГ з КПКТ (g = 0) подвоєння не має — D і промінь не беруть участі;
    смуга 1,08–1,16 — лише коли з нею справді звіряли; промінь з міток олив — не Po + зсув; ρ олив — лише коли
    порівнювали дві мітки; допуск середини пари — лише з довіреним мм."""
    doc, out = rotated
    rough = _valid(measure_case(_no_scale(doc), cfg))
    assert rough["rotation"]["status"] == "ok" and rough["rotation"]["scale"] == "rough"
    assert PROJ_8 <= _assumed(rough) and "pair_midpoint_tolerance_mm" not in _assumed(rough)
    cbct = copy.deepcopy(doc)
    cbct["image"]["acquisition"] = "cbct_synthetic"
    assert not PROJ_8 & _assumed(_valid(measure_case(cbct, cfg)))
    # PixelSpacing equal to ImagerPixelSpacing, no M: class C before the band is ever looked at
    eq = copy.deepcopy(doc)
    eq["scale"]["imager_pixel_spacing_mm"] = list(eq["scale"]["pixel_spacing_mm"])
    o_ = _valid(measure_case(eq, cfg))
    assert o_["scale"]["source_class"] == "C" and "pixel_spacing_to_imager_ratio" not in _assumed(o_)
    assert "pixel_spacing_to_imager_ratio" in _assumed(out)                      # 1.1 — compared with the band
    # the ray from two ear-rod marks: no Po offset; ρ of the marks compared
    from dentalceph.validation import phantom

    two = measure_case(phantom(cfg, np.random.default_rng(7), ear_rods={}).doc, cfg)
    assert two["ear_rods"]["rho"] is not None
    assert "ear_rods.rho_min_sigma" in _assumed(two) and not {"central_ray.offset_mm", "central_ray.sigma_mm"} & _assumed(two)
    one = measure_case(phantom(cfg, np.random.default_rng(7), ear_rods={"marks": 1}).doc, cfg)
    assert one["ear_rods"]["rho"] is None and "ear_rods.rho_min_sigma" not in _assumed(one)


def test_review_p2_04_the_side_values_and_the_range_say_what_they_rest_on(cfg, rotated):
    """Знахідка 2: без σ точок значення боків і діапазон суміші рахуються з h таблиці, SD асиметрії й «контурів, не
    названих», — а в assumptions цього не було (лише з --sigma-mm)."""
    doc, _ = rotated
    d = _no_scale(_one_contour(doc, "Go", 0))
    out = _valid(measure_case(d, cfg))
    sc = out["measurements"]["Ar_Go_Me"]["single_contour"]
    assert sc["values"] is not None and sc["range95"] is not None and sc["range95_reason"] is None
    got = _assumed(out)
    assert {"half_width_prior_mm.Go", "half_width_prior_mm.MT", "asymmetry_sd_mm", "asymmetry_sd_like",
            "contours"} <= got
    assert "contours_not_stated" in out["flags"]
    with_sigma = _assumed(measure_case(d, cfg, sigma_mm=0.5))
    assert {"half_width_prior_mm.Go", "asymmetry_sd_mm", "contours"} <= with_sigma


def test_review_p2_04_film_photo_and_the_reference_of_adolescents(cfg, typical):
    """Фото плівки з власною похибкою відношення сторін бере в Монте-Карло її, а не 0,96–1,04; підліткові 15 років
    грубий масштаб бере обидва еталони S–N (між 12 і 18 — лінійно)."""
    doc = tracing_to_input(typical, sex="M", age_years=30)
    film = _no_scale(doc)
    film["image"].update(acquisition="film_photo", perspective_corrected=True, aspect_error_rel=0.02)
    o_ = _valid(measure_case(film, cfg, sigma_mm=0.5, samples=600))
    assert o_["uncertainty"]["aspect_ratio_range"] == pytest.approx([0.98, 1.02])
    assert "aspect_ratio_unknown_range" not in _assumed(o_)
    teen = _no_scale(doc)
    teen["patient"]["age_years"] = 15
    got = _assumed(measure_case(teen, cfg, sigma_mm=0.5, samples=600))
    assert {"rough_scale_for_intervals.sn_reference.adult", "rough_scale_for_intervals.sn_reference.child"} <= got


def _near_ba(typical, cfg, psi=4.0):
    """Ar about 1 mm from Ba, rotation ψ 4° with pairs of Po, Or and Co only (as in the review)."""
    from dentalceph.phantoms import bilateral_pairs

    pts = dict(typical)
    pts["Ba"] = typical["Ar"] + 0.08 * (typical["Ba"] - typical["Ar"])
    pairs = bilateral_pairs(pts, cfg.geometry, psi, 1.0, codes=["Po", "Or", "Co"])
    single = {c: "single" for c, d in cfg.landmarks.items() if d.get("bilateral") and c in pts and c not in pairs}
    return tracing_to_input(pts, pairs=pairs, contours=single, projection_g=[1.0, 1.0],
                            source_to_midsagittal_mm=1440.0, sex="M", age_years=30)


def test_review_p1_01_a_side_the_model_excludes_is_not_listed(cfg, typical):
    """Поломка P1-01d: бік Ar, який модель виключає (середина за Ba), не перелічується серед значень боків."""
    out = _valid(measure_case(_near_ba(typical, cfg), cfg))
    possible = out["doubling"]["Ar"]["sides_possible"]
    assert len(possible) == 1
    for mid in ("N_S_Ar", "S_Ar_Go"):
        sc = out["measurements"][mid]["single_contour"]
        assert {e_["sides"]["Ar"] for e_ in sc["values"]} == set(possible) and sc["side"]["Ar"] == "chosen"


def test_review_p1_01_too_few_possible_draws_leave_no_range_but_say_why(cfg, typical, monkeypatch):
    """Знахідка 3: у суміші без σ точок ефективна кількість вибірок для Ar лишилася меншою за min_samples — тоді
    діапазону не мали всі виміри, без причини.  Тепер — лише виміри з Ar (причина в блоці), решта суміші
    проганяється знову; виміри з Ar не приховано (нового правила для Ar немає)."""
    import dentalceph.uncertainty as U

    monkeypatch.setattr(U, "MAX_DRAW_ROUNDS", 1)
    out = _valid(measure_case(_near_ba(typical, cfg), cfg, samples=600))
    rng = out["uncertainty"]["single_contour_range"]
    assert rng["too_few_possible_draws"] == ["Ar"] and "Ar" not in rng["points"]
    for mid in ("N_S_Ar", "S_Ar_Go"):
        m = out["measurements"][mid]
        assert m["status"] == "ok" and m["value"] is not None
        assert m["single_contour"]["range95"] is None
        assert m["single_contour"]["range95_reason"] == "too_few_possible_draws"
    for mid in ("FMA", "SN_GoGn"):
        sc = out["measurements"][mid]["single_contour"]
        assert "Ar" not in sc["points"] and sc["range95"] is not None and sc["range95_reason"] is None


def test_review_p1_01_the_lone_pair_of_ar_gives_values_but_no_range(cfg, typical):
    """Поломка P1-01g: лише пара Ar — ротацію для Монте-Карло не оцінено (И4 б), тож діапазону немає, з причиною;
    значення боків — з ψ самої пари Ar (документоване прочитання)."""
    from dentalceph.phantoms import bilateral_pairs

    ar_pair = bilateral_pairs(typical, cfg.geometry, psi_deg=3.0, phi_deg=1.0, codes=["Ar"])
    single = {c: "single" for c, d in cfg.landmarks.items() if d.get("bilateral") and c not in ar_pair}
    out = _valid(measure_case(tracing_to_input(typical, pairs=ar_pair, contours=single, sex="M", age_years=30), cfg))
    sc = out["measurements"]["FMA"]["single_contour"]
    assert sc["values"] is not None and sc["range95"] is None and sc["range95_reason"] == "rotation_not_estimated"
    assert "single_contour_range" not in out["uncertainty"]


def test_review_p1_01_plus_is_the_visible_contour_minus_half_the_predicted_doubling(cfg, rotated):
    """Поломка P1-01a: «+» у схемі — середина = видимий контур − половина передбаченого подвоєння
    (doubling.<точка>.predicted_mm), «−» — плюс половина; значення боку — те саме, що вимір з точкою, поставленою туди."""
    doc, _ = rotated
    for which in (0, 1):
        d = _one_contour(doc, "Go", which)
        out = measure_case(d, cfg)
        pred = np.asarray(out["doubling"]["Go"]["predicted_mm"], float)
        seen = np.asarray(out["landmarks"]["Go"]["mm"], float)
        frame, _ = frame_from_input(d, cfg)
        for sign, mid_mm in (("+", seen - pred / 2.0), ("-", seen + pred / 2.0)):
            moved = copy.deepcopy(d)
            moved["landmarks"]["Go"]["px"] = [float(x) for x in frame.to_pixels(mid_mm)]
            there = measure_case(moved, cfg)["measurements"]
            for mid in ("Ar_Go_Me", "Jarabak_ratio"):
                side = next(e_ for e_ in out["measurements"][mid]["single_contour"]["values"]
                            if e_["sides"] == {"Go": sign})
                assert side["value"] == pytest.approx(there[mid]["value"], abs=1e-6), (which, sign, mid)


def test_review_p1_01_borderline_from_the_ends_of_the_range_for_a_range_norm(cfg, rotated):
    """Поломки P1-01h і P1-01j: норма-діапазон (S–Go / N–Me, Jarabak 62–65 %) — значення й обидва боки в межах, а
    кінець діапазону суміші — ні: статус «на межі» (кінці діапазону — моє доповнення, docs/assumptions.md 93)."""
    doc, _ = rotated
    m = _valid(measure_case(_one_contour(doc, "Go", 0), cfg))["measurements"]["Jarabak_ratio"]
    lo, hi = m["norm"]["entry"]["range"]
    sc = m["single_contour"]
    assert lo <= m["value"] <= hi and all(lo <= e_["value"] <= hi for e_ in sc["values"])     # the preconditions
    assert not (lo <= sc["range95"][0] and sc["range95"][1] <= hi)
    assert m["norm"]["status"] == "borderline"


def test_review_p1_02_a_contradicted_result_has_no_markers_no_gn_and_no_population_flag(cfg, typical):
    """Знахідка 4 і поломки P1-02i, P1-03g: у результаті з точками проти вказаного боку — жодного маркера середини
    Ar, перевірка Gn («опуклий бік» читається в перевернутій системі) не звітується, позначки норм для віку немає
    (жодного виміру не показано); перше повідомлення каже, що ротацію й подвоєння не брати."""
    from dentalceph.phantoms import bilateral_pairs

    left = tracing_to_input(typical, pairs=bilateral_pairs(typical, cfg.geometry, psi_deg=7.0, phi_deg=1.0), sex="M",
                            age_years=30, mirrored=True)
    right = _one_contour(left, "Ar", 0)
    right["image"]["profile"] = "right"                        # contradicted
    out = _valid(measure_case(right, cfg))
    assert "profile_side_contradicted" in out["flags"]
    assert not [s_ for s_ in (out["doubling"]["Ar"].get("sides") or {}).values() if (s_ or {}).get("midpoint_px")]
    assert "midpoint_px" not in str(out["doubling"]["Ar"].get("midpoint_estimate") or {})
    assert "gnathion_check_failed" not in out["flags"] and not [m_ for m_ in out["messages_uk"] if m_.startswith("Gn ")]
    assert out["checks"]["gnathion"]["ok"] is None and out["checks"]["gnathion"]["reason"] == "profile_side_contradicted"
    assert "ротацію й подвоєння пораховано в цій перевернутій системі" in out["messages_uk"][0]
    right["patient"]["age_years"] = 9
    kid = measure_case(right, cfg)
    assert not [f_ for f_ in kid["flags"] if f_.startswith("norm_population")]


def test_review_p1_02_markers_come_back_on_the_right_side(cfg, typical):
    """До попереднього: на правильному боці маркери середини Ar є (тож їх відсутність вище — від суперечності)."""
    from dentalceph.phantoms import bilateral_pairs

    left = tracing_to_input(typical, pairs=bilateral_pairs(typical, cfg.geometry, psi_deg=3.0, phi_deg=1.0), sex="M",
                            age_years=30, mirrored=True)
    good = _one_contour(left, "Ar", 0)
    out = _valid(measure_case(good, cfg))
    assert [s_ for s_ in (out["doubling"]["Ar"].get("sides") or {}).values() if (s_ or {}).get("midpoint_px")]
    bad = copy.deepcopy(good)
    bad["image"]["profile"] = "right"
    out2 = measure_case(bad, cfg)
    assert "profile_side_contradicted" in out2["flags"]
    assert not [s_ for s_ in (out2["doubling"]["Ar"].get("sides") or {}).values() if (s_ or {}).get("midpoint_px")]


def test_review_p1_03_the_population_band_and_its_edges(config_copy):
    """Поломки P1-03i, P1-03j: межа [12, 12] — не діапазон; [0, 12] — чинна (від народження).  Межа без рішення —
    з позначкою verify (огляд P2-03, № 6: числа набору поза нормами — з позначкою чи джерелом)."""
    from dentalceph.config import check_config, load_config

    for band, bad in (([12.0, 12.0], True), ([0.0, 12.0], False), ([0.0, None], False), ([-1.0, 12.0], True)):
        config_copy.edit("norms/riedel1952_mixed.yaml", lambda d, b=band: d.update(
            population_age_years=b, unconfirmed={"population_age_years": "verify"}))
        probs = [p_ for p_ in check_config(load_config(config_copy.root, check=False)) if "population_age_years" in p_]
        assert bool(probs) == bad, (band, probs)


def test_review_p2_05_central_ray_off_the_image_and_the_order_of_the_points(cfg, typical):
    """Знахідка 6: центральний промінь файлу (central_ray_px) поза кадром — так само відмова; поломка P2-05d: точки
    в позначці — у порядку конфігурації, хоч би який порядок у файлі."""
    doc = tracing_to_input(typical, age_years=30)
    d = copy.deepcopy(doc)
    d["central_ray_px"] = [-5.0, 10.0]
    with pytest.raises(InputError, match=r"поза кадром.*central_ray_px \(-5; 10\).*центральний промінь файлу"):
        validate_input(d)
    d["central_ray_px"] = [100.0, 100.0]
    validate_input(d)
    d = copy.deepcopy(doc)
    d["landmarks"]["B"]["px"] = list(d["landmarks"]["A"]["px"])
    d["landmarks"] = {"B": d["landmarks"]["B"], **{k_: v_ for k_, v_ in d["landmarks"].items() if k_ != "B"}}
    assert next(iter(d["landmarks"])) == "B"
    assert "landmarks_same_position:A,B" in measure_case(d, cfg)["flags"]


def test_review_p2_04_the_check_reads_list_items_and_odd_keys():
    """Знахідка 5: «verify» з великої літери, у пункті списку, біля ключа в лапках, з дефісом чи цифрою — перевірка
    їх бачить (у чинних конфігах таких немає, тож прогалина була прихована)."""
    text = ("a:\n"
            "  - x          # Verify the source\n"
            '"b-c": 1       # verify\n'
            "'d e': 2       # verify\n"
            "f-1: 3         # verify\n"
            "2g: 4          # VERIFY\n"
            "unconfirmed:\n"
            "  a: verify\n")
    assert [p_ for p_, _, _ in unmarked(text)] == ["b-c", "d e", "f-1", "2g"]
    assert [p_ for p_, _, _ in config_marks(text)][:1] == ["a"]           # the list item speaks of its key


# ---------------------------------------------------------------------------------------------------- P2-08
# SD природної асиметрії взято з вибірки, відібраної як симетрична (Sanders 2014: «no dental or skeletal asymmetries
# on clinical exam», збіг середніх ліній, клас I, 10–18 років), а документи згадували лише вік — verify діяв лише для
# дорослих; зсув олив (Choi 2015 — дорослі) діяв для всіх віків, хоча машинний Po з віком опускається (Pancherz і
# Gökbuget 1996).  Критерій приймання: «рядки в unconfirmed і assumptions.md».

ASSUMPTIONS_MD = Path(__file__).resolve().parents[1] / "docs" / "assumptions.md"


def _item(text, n):
    """Пункт n списку docs/assumptions.md — до наступного пункту чи заголовка."""
    m = re.search(rf"(?ms)^{n}\. (.*?)(?=^\d+[а-я]?\. |^## |\Z)", text)
    assert m, f"у docs/assumptions.md немає пункту {n}"
    return " ".join(m.group(1).split())


@pytest.mark.parametrize("age", [9, 15, 17.9, 18, 30, None])
def test_p2_08_the_asymmetry_sd_is_verify_at_every_age(cfg, typical, rotated, age):
    """SD асиметрії Sanders — verify для кожного віку, коли брала участь (підгонка ротації за парами), а не лише для
    дорослих і невідомого віку; без пар і без Монте-Карло вона участі не бере — і не названа."""
    doc, _ = rotated
    d = copy.deepcopy(doc)
    d["patient"]["age_years"] = age
    got = {a_["parameter"]: a_ for a_ in _valid(measure_case(d, cfg))["assumptions"]}
    assert got["asymmetry_sd_mm"]["status"] == "verify" and got["asymmetry_sd_mm"]["config"] == "geometry.yaml"
    assert got["asymmetry_sd_mm"]["value"] == cfg.geometry["asymmetry_sd_mm"]
    with_sigma = _assumed(measure_case(d, cfg, sigma_mm=0.3))
    assert "asymmetry_sd_mm" in with_sigma
    flat = tracing_to_input(typical, sex="M", age_years=age)          # no pairs: no rotation fit, no asymmetry
    assert "asymmetry_sd_mm" not in _assumed(measure_case(flat, cfg))


@pytest.mark.parametrize("age", [9, 15, 30])
def test_p2_08_the_offset_of_the_ear_rods_is_verify_under_18_too(cfg, rotated, age):
    """Зсув олив від Po (дорослі, Choi 2015) — verify і для дітей та підлітків: коли промінь узято з Po + зсув
    (міток олив немає), обидва його числа в assumptions за будь-якого віку."""
    doc, _ = rotated
    d = copy.deepcopy(doc)
    d["patient"]["age_years"] = age
    out = _valid(measure_case(d, cfg))
    assert "central_ray_from_Po_offset" in out["flags"]
    got = {a_["parameter"]: a_["status"] for a_ in out["assumptions"]}
    assert got["central_ray.offset_mm"] == "verify" and got["central_ray.sigma_mm"] == "verify"


def test_p2_08_the_limits_are_written_down():
    """Критерій приймання: рядки в unconfirmed (обидва числа — verify, коментар каже чому, а не «лише для дорослих») і
    в docs/assumptions.md (обмеження вибірки Sanders з критеріями включення й PMID; вік і зсув олив — з PMID Pancherz і
    Gökbuget)."""
    geo_text = (CONFIGS / "geometry.yaml").read_text(encoding="utf-8")
    geo = yaml.safe_load(geo_text)
    assert geo["unconfirmed"]["asymmetry_sd_mm"] == "verify" and geo["unconfirmed"]["central_ray.offset_mm"] == "verify"
    block = geo_text.split("\nunconfirmed:\n", 1)[1].split("\nsources:\n", 1)[0]
    lines = {l_.split(":")[0].strip(): l_ for l_ in block.splitlines() if ":" in l_ and not l_.lstrip().startswith("#")}
    assert "P2-08" in lines["asymmetry_sd_mm"] and "дорослих" not in lines["asymmetry_sd_mm"]
    text = ASSUMPTIONS_MD.read_text(encoding="utf-8")
    sanders = _item(text, 98)
    for s_ in ("P2-08", "PMID 24935152", "10.1186/s40510-014-0026-0", "no dental or skeletal asymmetries",
               "coincident dental and facial midlines", "клас I", "10–18", "для всіх віків"):
        assert s_ in sanders, s_
    offset = _item(text, 99)
    for s_ in ("P2-08", "PMID 8921658", "10.1093/ejo/18.4.367", "11 і 14 років", "verify"):
        assert s_ in offset, s_
    assert "п. 98" in _item(text, 30) and "п. 99" in _item(text, 28)


# ---------------------------------------------------------------------------------------------------- P2-03
# Джерела без повної довідки: у пакеті не було жодного DOI чи PMID клінічної літератури; «Jacobson 1976» для SNA, ANB,
# SN–GoGn анотацією PMID 1066054 не підтверджується, а норми не мали verify.  Критерій приймання: «check-config вимагає
# DOI, PMID чи рішення з ідентифікатором для кожного числа без verify».

def _sources_of(d):
    for k_, v_ in (d.get("sources") or {}).items():
        for r_ in (v_ if isinstance(v_, list) else [v_]):
            yield k_, r_


def test_p2_03_every_number_of_the_shipped_configs_has_a_mark_or_a_source(cfg):
    """Чинні конфіги: кожне число geometry.yaml і uncertainty.yaml — у unconfirmed чи з джерелом (рішення з реєстру
    configs/decisions.yaml чи стаття з PMID або DOI і місцем у ній); названі рішення є в реєстрі з датою; SNA, ANB,
    SN–GoGn і Wits — verify (сторінки джерела немає), з PMID статей; звірені статті (Sanders 2014, Pancherz і Gökbuget
    1996, Jacobson 1975) — з PMID і DOI."""
    from dentalceph.config import check_config, check_sources, numeric_keys
    from dentalceph.docs_gen import measurements_md

    assert check_config(cfg) == []
    for name_, d_ in (("geometry.yaml", cfg.geometry), ("uncertainty.yaml", cfg.uncertainty)):
        assert check_sources(name_, d_, cfg.decisions) == []
        assert len(list(numeric_keys(d_))) >= (40 if name_ == "geometry.yaml" else 15), name_
    named = {r_["decision"] for d_ in (cfg.geometry, cfg.uncertainty) for _, r_ in _sources_of(d_) if "decision" in r_}
    assert named and named <= set(cfg.decisions)
    assert all(re.fullmatch(r"\d{4}-\d{2}-\d{2}", cfg.decisions[i_]["date"]) for i_ in named)
    arts = {r_.get("pmid"): (k_, r_) for d_ in (cfg.geometry, cfg.uncertainty) for k_, r_ in _sources_of(d_)
            if "cite" in r_}
    assert arts[24935152][0] == "asymmetry_sd_mm" and arts[24935152][1]["doi"] == "10.1186/s40510-014-0026-0"
    assert arts[8921658][0] == "central_ray.offset_mm" and arts[8921658][1]["doi"] == "10.1093/ejo/18.4.367"
    norms = cfg.norm_sets["classic"]["norms"]
    for mid in ("SNA", "ANB", "SN_GoGn", "Wits"):
        assert norms[mid]["verify"] is True and norms[mid]["decided"] == "2026-10-30", mid
        assert 1066054 in {r_["pmid"] for r_ in norms[mid]["ref"]}, mid
    wits = {r_["pmid"]: r_ for r_ in norms["Wits"]["ref"]}
    assert wits[1054214]["doi"] == "10.1016/0002-9416(75)90065-2" and wits[1054214]["where"]
    assert "PMID 1054214" in measurements_md(cfg)                       # the generated docs name the article


@pytest.mark.parametrize("rel, edit, needle", [
    # a number of a decision loses its source
    ("geometry.yaml", lambda g: g["sources"].pop("rotation_flags_deg"), "rotation_flags_deg.possible — число без джерела"),
    ("uncertainty.yaml", lambda u: u["sources"].pop("min_samples"), "uncertainty.yaml: min_samples — число без джерела"),
    # a new number, neither marked nor with a source
    ("geometry.yaml", lambda g: g["ar_shift"].update(new_threshold_mm=0.3), "ar_shift.new_threshold_mm — число без джерела"),
    # a decision the register does not have; not an id
    ("geometry.yaml", lambda g: g["sources"].update(rotation_flags_deg={"decision": "Б99"}),
     "рішення Б99 немає в configs/decisions.yaml"),
    ("geometry.yaml", lambda g: g["sources"].update(rotation_flags_deg={"decision": "30.10"}), "decision — ідентифікатор"),
    # an article without the place in it, or without a PMID or a DOI, is not a source
    ("geometry.yaml", lambda g: g["sources"].update(rotation_flags_deg=[{"cite": "X 2000", "pmid": 123}]),
     "rotation_flags_deg.possible — число без джерела"),
    ("geometry.yaml", lambda g: g["sources"].update(rotation_flags_deg=[{"cite": "X 2000", "where": "с. 5"}]),
     "rotation_flags_deg.possible — число без джерела"),
    ("geometry.yaml", lambda g: g["sources"].update(rotation_flags_deg=[{"cite": "X 2000", "doi": "doi:10.1/x",
                                                                          "where": "с. 5"}]), "doi — 10.xxxx"),
    ("geometry.yaml", lambda g: g["sources"].update(rotation_flags_deg=[{"cite": "X 2000", "pmid": "PMID 1",
                                                                          "where": "с. 5"}]), "pmid — додатне ціле число"),
    ("geometry.yaml", lambda g: g["sources"].update(no_such_key={"decision": "А1"}),
     "sources.no_such_key — такого параметра немає"),
    # the register itself
    ("decisions.yaml", lambda d: d["decisions"]["Б6"].update(date="30.10.2026"), "decisions.yaml: Б6: date"),
    ("decisions.yaml", lambda d: d["decisions"].update({"A1": {"date": "2026-10-30", "summary_uk": "латинська A"}}),
     "decisions.yaml: A1 — ідентифікатор"),
    ("decisions.yaml", lambda d: d["decisions"]["Н5"].pop("summary_uk"), "decisions.yaml: Н5: summary_uk"),
])
def test_p2_03_check_config_requires_a_source_for_every_number(config_copy, rel, edit, needle):
    """Критерій приймання: число без verify і без джерела — помилка конфігурації; рішення має бути в реєстрі, стаття —
    з PMID чи DOI і місцем у ній."""
    from dentalceph.config import ConfigError, load_config

    config_copy.edit(rel, edit)
    with pytest.raises(ConfigError) as e:
        load_config(config_copy.root)
    assert needle in str(e.value)


def test_p2_03_a_mark_a_decision_or_an_article_with_its_place_is_enough(config_copy, capsys):
    """Нове число приймається з будь-яким із трьох: запис у unconfirmed, рішення з реєстру, яке його встановило (sets,
    P2-09), стаття з PMID і місцем; запис для ключа діє на вкладені числа.  CLI check-config називає число без
    джерела."""
    from dentalceph.config import check_config, load_config

    def problems():
        return check_config(load_config(config_copy.root, check=False))

    config_copy.edit("geometry.yaml", lambda g: g["ar_shift"].update(new_rule={"a_mm": 0.3, "b": [1, 2]}))
    # огляд P2-03, № 13: each number named, the explanation once
    assert [p_ for p_ in problems() if "без джерела" in p_] == [
        "geometry.yaml: ar_shift.new_rule.a_mm — число без джерела",
        "geometry.yaml: ar_shift.new_rule.b — число без джерела",
        "geometry.yaml: числу без джерела — запис у unconfirmed (verify), рішення лікаря, що його встановило "
        "(sources: {decision: …}; sets у configs/decisions.yaml), чи стаття з PMID або DOI і місцем у ній "
        "(sources: {cite, pmid, doi, where}) — аудит 17.11, P2-03"]
    assert main(["--config", str(config_copy.root), "check-config"]) != 0
    assert "ar_shift.new_rule.a_mm — число без джерела" in capsys.readouterr().out
    config_copy.edit("geometry.yaml", lambda g: g["unconfirmed"].update({"ar_shift.new_rule": "verify"}))
    assert problems() == []
    config_copy.edit("geometry.yaml", lambda g: (g["unconfirmed"].pop("ar_shift.new_rule"),
                                                 g["sources"].update({"ar_shift.new_rule": {"decision": "Н5"}})))
    assert [p_ for p_ in problems() if "new_rule" in p_][0].startswith(       # P2-09: Н5 did not set these numbers
        "geometry.yaml: sources.ar_shift.new_rule: рішення Н5 у реєстрі не встановлює geometry.yaml:ar_shift.new_rule")
    config_copy.edit("decisions.yaml", lambda d: d["decisions"]["Н5"]["sets"].update(
        {"geometry.yaml:ar_shift.new_rule": {"a_mm": 0.3, "b": [1, 2]}}))   # … a decision that sets them is enough
    assert problems() == []
    config_copy.edit("geometry.yaml", lambda g: g["sources"].update({"ar_shift.new_rule": [
        {"cite": "Y 2001", "pmid": 11605875, "where": None},                    # named, the number not found in it …
        {"cite": "X 2000", "doi": "10.1000/xyz", "where": "табл. 2"}]}))        # … and one where it is
    assert problems() == []
    config_copy.edit("geometry.yaml", lambda g: g["sources"].update({"ar_shift.new_rule.a_mm": {"decision": "Н5"}}))
    assert [p_ for p_ in problems() if "new_rule" in p_] == []


@pytest.mark.parametrize("ref, ok", [
    (None, False),                                                                 # no ref, no verify
    ([{"cite": "Jacobson A. 1976", "pmid": 1066054, "where": None}], False),        # named, the norm not found in it
    ([{"cite": "Jacobson A. 1976", "pmid": 1066054, "where": "с. 181, табл. 1"}], True),
    ([{"cite": "Jacobson A. 1976", "doi": "10.1016/s0002-9416(76)90318-3", "where": "с. 181"}], True),
    ([{"decision": "А1"}], False),                     # a decision of the register that did not set this norm (P2-09)
    ([{"decision": "В1"}], True),                      # the decision that set it (sets: norms.SNA.entries)
    ([{"decision": "Я7"}], False),
    ([], False),
])
def test_p2_03_a_norm_without_verify_names_its_source(config_copy, ref, ok):
    """Норма без verify — лише зі статтею (PMID чи DOI і місце в ній) чи з рішенням з реєстру, яке встановило її записи
    (sets, P2-09); довідка без джерела (no_z, source: null) — як і досі, без ref."""
    from dentalceph.config import check_config, load_config

    def fn(d):
        n_ = d["norms"]["SNA"]
        n_.pop("verify")
        n_.pop("ref")
        if ref is not None:
            n_["ref"] = ref

    config_copy.edit("norms/classic.yaml", fn)
    probs = [p_ for p_ in check_config(load_config(config_copy.root, check=False)) if ".SNA" in p_]
    assert (probs == []) == ok, probs
    if not ok:
        assert any("норма без verify" in p_ for p_ in probs)
    sn_pp = load_config(config_copy.root, check=False).norm_sets["classic"]["norms"]["SN_PP"]
    assert sn_pp["source"] is None and sn_pp["no_z"] is True and "ref" not in sn_pp and "verify" not in sn_pp


def test_p2_03_point_sigma_written_into_the_configuration_is_unconfirmed(config_copy, typical):
    """σ точок, вписані в конфігурацію, — до етапу 3 не з розкиду експертів: verify у блоці assumptions, коли брали
    участь; σ з --sigma-mm (вона має перевагу) чи не задана — ні.  Так число без джерела, вписане для досліду, не
    ламає конфігурації, а йде з позначкою."""
    from dentalceph.config import load_config

    doc = tracing_to_input(typical, sex="M", age_years=30)
    plain = load_config(config_copy.root)
    assert "sigma_mm" not in _assumed(measure_case(doc, plain))
    assert "sigma_mm" not in _assumed(measure_case(doc, plain, sigma_mm=0.5))
    config_copy.edit("uncertainty.yaml", lambda d: d["sigma_mm"].update(default=0.5, per_landmark={"Ar": 0.4},
                                                                        source="тест"))
    cfg2 = load_config(config_copy.root)
    out = _valid(measure_case(doc, cfg2))
    got = {a_["parameter"]: a_ for a_ in out["assumptions"]}
    assert out["uncertainty"]["sigma_sources"] == ["config"]
    assert got["sigma_mm"]["status"] == "verify" and got["sigma_mm"]["config"] == "uncertainty.yaml"
    assert got["sigma_mm"]["value"] == {"default": 0.5, "per_landmark": {"Ar": 0.4}, "source": "тест"}
    assert "sigma_mm" not in _assumed(measure_case(doc, cfg2, sigma_mm=0.5))       # --sigma-mm wins


# ---------------------------------------------------------------------------------------------------- P2-11
# Правило sagittal_class можна було ввімкнути самим конфігом (check-config приймав enabled: true, хоча Г1 не
# вирішено), а sigma_mm.default приймав будь-яке число без джерела.  Критерій приймання: «check-config відхиляє обидва
# випадки».

@pytest.mark.parametrize("extra, ok", [
    ({}, False),                                                    # no decision
    ({"decided": "18.11.2026"}, False),                             # not a date РРРР-ММ-ДД
    ({"decided": "2026-11-18"}, False),                             # огляд, № 4: the decision itself is required …
    ({"decided": "2026-11-18", "decision": "Г99"}, False),          # an id the register does not have
    ({"decided": "2026-11-18", "decision": "Б6"}, False),           # … and it must name this rule (Б6 is the rotation)
    ({"decided": "2026-11-18", "decision": "Г1"}, False),           # an open question is not a decision
    ({"enabled": "так", "decided": "2026-11-18"}, False),           # not true / false, even with a decision
])
def test_p2_11_the_sagittal_class_is_enabled_only_with_the_decision(config_copy, extra, ok):
    """Правило, яке код уміє рахувати, але чиї структура й числа — рішення лікаря (Г1), вмикається лише з датою цього
    рішення й самим рішенням: чинним у реєстрі й таким, що називає це правило (огляд P2-11, № 4)."""
    from dentalceph.config import check_config, load_config

    config_copy.edit("rules/interpretation.yaml", lambda d: d["sagittal_class"].update({"enabled": True, **extra}))
    probs = [p_ for p_ in check_config(load_config(config_copy.root, check=False)) if "sagittal_class" in p_]
    assert (probs == []) == ok, probs
    if not ok and "enabled" not in extra:
        assert any(s_ in p_ for s_ in ("рішенням лікаря", "немає в configs/decisions.yaml", "не називає") for p_ in probs)


@pytest.mark.parametrize("edit, ok", [
    ({"default": 0.5}, False),
    ({"per_landmark": {"Ar": 0.4}}, False),
    ({"default": 0.5, "source": "  "}, False),
    ({"default": 0.5, "source": "етап 3: розкид двох експертів ISBI 2015"}, True),
    ({"per_landmark": {"Ar": {"sigma_mm": [0.4, 0.6], "angle_deg": 10.0}}, "source": "тест"}, True),
    ({"default": None, "per_landmark": {}}, True),                  # nothing written — no source needed
    ({"sigma": 0.5}, False),                                        # a key the code does not read
])
def test_p2_11_point_sigma_only_with_its_source(config_copy, edit, ok):
    """σ точок вмикає інтервали; у конфігурації — лише зі source (звідки числа); для дослідів лишається --sigma-mm."""
    from dentalceph.config import check_config, load_config

    config_copy.edit("uncertainty.yaml", lambda d: d["sigma_mm"].update(edit))
    probs = [p_ for p_ in check_config(load_config(config_copy.root, check=False)) if "sigma_mm" in p_]
    assert (probs == []) == ok, probs


# ---------------------------------------------------------------------------------------------------- P2-07
# Реєстру небезпек, опису призначення й режиму використання в пакеті не було.  Критерій приймання: «файл docs/risks.md
# з посиланнями на тести; відповідь юриста в нотатці» (друга частина — коли юрист відповість).

RISKS_MD = Path(__file__).resolve().parents[1] / "docs" / "risks.md"


def _register_rows():
    rows = []
    for line in RISKS_MD.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^\| (H\d+) \| (.*) \|$", line)
        if m:
            cells = [c_.strip() for c_ in re.split(r"(?<!\\)\|", m.group(2))]
            rows.append((m.group(1), cells))
    return rows


def test_p2_07_every_test_the_register_names_exists():
    """Кожен тест, названий у реєстрі, є (рівно одна функція з такою назвою в тестах пакета чи кореня); кожна
    небезпека із заходом має щонайменше один тест; ідентифікатори H1… йдуть по порядку без пропусків; небезпеки, які
    назвав аудит (бік профілю, масштаб, один контур, норми, вшитий текст), — у реєстрі."""
    tests_dir = Path(__file__).resolve().parent
    sources = {p_: p_.read_text(encoding="utf-8") for p_ in [*tests_dir.glob("test_*.py"),
                                                             *(tests_dir.parents[2] / "tests").glob("test_*.py")]}
    rows = _register_rows()
    assert [r_[0] for r_ in rows] == [f"H{i_}" for i_ in range(1, len(rows) + 1)] and len(rows) >= 15
    for hid, cells in rows:
        assert len(cells) == 5, (hid, len(cells))
        hazard, _, measure, tests, _ = cells
        named = re.findall(r"`(test_[a-z0-9_]+)`", tests)
        if measure.startswith("—"):
            continue
        assert named, hid
        for t_ in named:
            hits = [p_ for p_, src in sources.items() if re.search(rf"^def {t_}\(", src, re.M)]
            assert len(hits) == 1, (hid, t_, hits)
    text = " ".join(c_[0] for _, c_ in rows).lower()
    for word in ("бік профілю", "масштаб", "одним видимим контуром", "норма", "вшитий текст"):
        assert word in text, word


# ---------------------------------------------------------------------------------------------------- P2-09
# Простежуваності бракувало артефактів: рішення А1…Р20 розкидано по прозі чотирьох документів, звітів незалежних
# оглядів і списків мутацій не було — заяву «на кожну знахідку є тест» не можна перевірити.  Критерій приймання:
# «файли існують; тест перевіряє, що кожне рішення має ключ або тест».

PKG_DIR = Path(__file__).resolve().parents[1]
REVIEWS = PKG_DIR / "docs" / "reviews"
# an id of a decision or a question in a text (the series of the plan and of the audit; Ю- and РГ- — the questions to
# the lawyer and the regulator — are not the doctor's and stay in docs/audit_17_11.md)
ID_IN_TEXT = re.compile(r"(?<![А-ЯҐЄІЇа-яґєії0-9\-\w])((?:РЛ-|ТЗ-|[АБВГДЕЖЗИІКЛМНОПР])\d{1,2})(?![0-9А-ЯҐЄІЇа-яґєії])")
FAKE_IDS = {"Б98", "Б99", "Г99"}         # written on purpose by the tests of the register: ids the register does not have


def _test_functions():
    import ast

    return {f_.name: [n_.name for n_ in ast.parse(f_.read_text(encoding="utf-8")).body
                      if isinstance(n_, ast.FunctionDef)]
            for f_ in (PKG_DIR / "tests").glob("test_*.py")}


def test_p2_09_every_decision_has_a_key_or_a_test(cfg):
    """Критерій приймання: кожне чинне рішення має значення (sets), ключ конфігурації (keys) чи тест (tests); кожен
    названий тест є — рівно одна функція з цією назвою в названому файлі; ключі й значення збігаються з конфігурацією
    (check-config); рішення, якого ще не зроблено, каже де й коли, а без числа й коду — чому.  У реєстрі — усі серії
    плану, рядки таблиці 30.10 без номера й відкриті питання з тим, що діє зараз."""
    from dentalceph.config import check_config

    assert check_config(cfg) == []
    funcs = _test_functions()
    entries = [*cfg.decisions.items(), *((d_["title_uk"], d_) for d_ in cfg.unnumbered_decisions),
               *cfg.open_questions.items()]
    named = 0
    for name, d_ in entries:
        if d_.get("status") == "in_force":
            assert d_.get("sets") or d_.get("keys") or d_.get("tests"), name
        if d_.get("status") == "pending":
            assert d_["where_uk"].strip(), name
        if d_.get("status") == "info":
            assert d_["note_uk"].strip(), name
        for t_ in d_.get("tests") or []:
            f_, n_ = t_.split("::")
            assert funcs.get(f_, []).count(n_) == 1, (name, t_)
            named += 1
    assert named >= 240
    plan = ["ТЗ-7", "А1", "А2", "А4", "А6", "Б1", "Б2", "Б6", "Б9", "Б10", "В1",
            *(f"{s_}{i_}" for s_, n_ in (("Ж", 5), ("З", 8), ("И", 5), ("І", 5), ("К", 5), ("Л", 6), ("М", 4), ("Н", 6))
              for i_ in range(1, n_ + 1)),
            "О2", "О3", "П1", "П2", "Р2", "Р3", "Р13", "Р14", "Р15", "Р17", "Р18", "РЛ-1", "РЛ-2", "РЛ-3"]
    assert list(cfg.decisions) == plan
    assert [d_["title_uk"] for d_ in cfg.unnumbered_decisions] == ["Ліцензії", "Точки без розмітки",
                                                                   "Перевірка лікарем", "Похибка точок", "Метрика"]
    assert {i_ for i_, d_ in cfg.decisions.items() if d_["status"] != "in_force"} == {"Б9", "Н1"}
    for q_ in ("А3", "Б3", "Б12", "В2", "В10", "Г1", "Д1", "Е3", "О1", "Р1", "Р10", "Р16", "Р20", "РЛ-4", "РЛ-7",
               "РЛ-8"):
        assert cfg.open_questions[q_]["interim_uk"].strip(), q_
    assert not set(cfg.open_questions) & set(cfg.decisions)


def test_p2_09_every_id_the_configs_the_code_and_the_tests_name_is_in_the_register(cfg):
    """Кожен ідентифікатор рішення чи питання, який називають конфігурації (і коментарі в них), код і тести пакета, є в
    реєстрі — рішенням чи відкритим питанням; винятки — ідентифікатори, які тести реєстру пишуть навмисно."""
    known = set(cfg.decisions) | set(cfg.open_questions)
    missing, seen = {}, set()
    for root, pats in ((PKG_DIR / "configs", ("**/*.yaml",)),
                       (PKG_DIR / "src" / "dentalceph", ("**/*.py", "**/*.js", "**/*.html", "**/*.css")),
                       (PKG_DIR / "tests", ("*.py",))):
        for pat in pats:
            for f_ in root.glob(pat):
                for m_ in ID_IN_TEXT.finditer(f_.read_text(encoding="utf-8")):
                    seen.add(m_.group(1))
                    if m_.group(1) not in known | FAKE_IDS:
                        missing.setdefault(m_.group(1), set()).add(f_.name)
    assert missing == {}
    assert len(seen & set(cfg.decisions)) >= 60 and {"Б3", "Б12", "В4", "Г1", "Д1", "Р1", "РЛ-7"} <= seen


@pytest.mark.parametrize("rel, edit, needle", [
    # where a decision is seen: a value, a key or a test — none
    ("decisions.yaml", lambda d: [d["decisions"]["И3"].pop(k_) for k_ in ("tests",)],
     "decisions.yaml: И3: чинне рішення — значення (sets), ключ конфігурації (keys) чи тест (tests)"),
    ("decisions.yaml", lambda d: d["decisions"]["Б2"].update(keys=["geometry.yaml:no_such_key"]),
     "decisions.yaml: Б2: keys — у configs/geometry.yaml немає ключа no_such_key"),
    ("decisions.yaml", lambda d: d["decisions"]["Б2"].update(keys=["nofile.yaml:a"]), "keys — файлу configs/nofile.yaml немає"),
    ("decisions.yaml", lambda d: d["decisions"]["Б2"].update(keys=["geometry.yaml"]), "«файл.yaml:ключ.через.крапку»"),
    ("decisions.yaml", lambda d: d["decisions"]["Б2"].update(tests=["test_x.py:test_y"]), "«test_файл.py::test_назва»"),
    ("decisions.yaml", lambda d: d["decisions"]["Б2"].update(tests=["test_x.py::test_y\n"]), "«test_файл.py::test_назва»"),
    # the status and what each status asks for
    ("decisions.yaml", lambda d: d["decisions"]["Б2"].update(status="done"), "Б2: status — in_force / pending / info"),
    ("decisions.yaml", lambda d: d["decisions"]["Б9"].pop("where_uk"), "Б9: рішення ще не зроблено — where_uk"),
    ("decisions.yaml", lambda d: d["decisions"]["Н1"].pop("note_uk"), "Н1: рішення без числа й поведінки коду — note_uk"),
    ("decisions.yaml", lambda d: d["decisions"]["Б2"].update(see=["Ю9"]), "Б2: see — 'Ю9' немає в реєстрі"),
    ("decisions.yaml", lambda d: d["decisions"]["Б2"].update(date="2026-02-30"), "Б2: date — РРРР-ММ-ДД"),
    ("decisions.yaml", lambda d: d["decisions"]["Б2"].update(date="2026-10-30\n"), "Б2: date — РРРР-ММ-ДД"),
    ("decisions.yaml", lambda d: d["decisions"]["Б2"].update(by="лікар"), "Б2: зайвий ключ 'by'"),
    ("decisions.yaml", lambda d: d["decisions"].update({"Б6\n": d["decisions"]["Б6"]}), "— ідентифікатор рішення лікаря"),
    ("decisions.yaml", lambda d: d.pop("version"), "decisions.yaml: version — рядок"),
    # open questions and the rows without a number
    ("decisions.yaml", lambda d: d["open"].update({"Б2": d["open"]["Б3"]}), "open.Б2 — питання вирішено"),
    ("decisions.yaml", lambda d: d["open"]["Б3"].pop("interim_uk"), "open.Б3: interim_uk — що діє зараз"),
    ("decisions.yaml", lambda d: d["open"]["Б3"].update(keys=["analyses/steiner.yaml:measurements.U1_NA_cm"]),
     "open.Б3: keys — у configs/analyses/steiner.yaml немає ключа measurements.U1_NA_cm"),
    ("decisions.yaml", lambda d: d["unnumbered"][0].pop("title_uk"), "unnumbered[0]: title_uk — назва рядка"),
    ("decisions.yaml", lambda d: d["unnumbered"][1].update(title_uk="Ліцензії"), "«Ліцензії»: title_uk — повторено"),
    # the value a decision set (огляд P2-03, № 2): a changed number, a decision that set another number, a new number
    # under a key with a decision, a decision not in force
    ("geometry.yaml", lambda g: g.update(sn_length_plausible_mm=[40.0, 120.0]),
     "decisions.yaml: А1: geometry.yaml:sn_length_plausible_mm = [40.0, 120.0] у конфігурації, а рішення встановило"),
    ("norms/classic.yaml", lambda d: d["norms"]["SNA"]["entries"][0].update(mean=81.0),
     "decisions.yaml: В1: norms/classic.yaml:norms.SNA.entries"),
    ("geometry.yaml", lambda g: g["sources"].update(rotation_flags_deg={"decision": "А1"}),
     "sources.rotation_flags_deg: рішення А1 у реєстрі не встановлює geometry.yaml:rotation_flags_deg"),
    ("geometry.yaml", lambda g: (g["sources"].update({"ar_shift": {"decision": "Н5"}}), g["ar_shift"].update(new_x=9)),
     "sources.ar_shift: рішення Н5 у реєстрі не встановлює geometry.yaml:ar_shift"),
    ("geometry.yaml", lambda g: g["sources"].update(rotation_flags_deg={"decision": "Б9"}),
     "рішення Б9 не чинне (status: pending)"),
    ("geometry.yaml", lambda g: g["sources"].update(rotation_flags_deg={"decision": "Г1"}),
     "рішення Г1 немає в configs/decisions.yaml"),                              # an open question is not a decision
    # the open question of a measure is a question of the register
    ("analyses/steiner.yaml", lambda d: d["measurements"]["U1_NA_mm"].update(open_question="Б98"),
     "steiner.U1_NA_mm: open_question Б98 — немає в open configs/decisions.yaml"),
    ("analyses/steiner.yaml", lambda d: d["measurements"]["U1_NA_mm"].update(open_question="Б2"),
     "steiner.U1_NA_mm: open_question Б2 — питання вирішено"),
])
def test_p2_09_check_config_checks_the_register(config_copy, rel, edit, needle):
    """Перевірка реєстру: де видно рішення, стан і що він вимагає, дата, ідентифікатор, відкриті питання й рядки без
    номера; значення, яке встановило рішення, звіряється з конфігурацією, а число в sources спирається лише на чинне
    рішення, що його встановило (огляд P2-03, № 2)."""
    from dentalceph.config import ConfigError, load_config

    config_copy.edit(rel, edit, follow=False)          # the register of the copy does not follow: the mismatch is the test
    with pytest.raises(ConfigError) as e:
        load_config(config_copy.root)
    assert needle in str(e.value)


def test_p2_09_a_copy_that_changes_a_decided_number_on_purpose_follows_in_its_register(config_copy):
    """Варіант порівняння покриття (колишні смуги З1) чи тест поведінки змінює вирішене число навмисно: реєстр КОПІЇ
    йде слідом, як нове рішення (config.follow_register); справжній реєстр так не правиться."""
    import tempfile

    from dentalceph.cli import _PE_FORMER, _variant_cfg
    from dentalceph.config import load_config

    with tempfile.TemporaryDirectory() as td:
        c_ = _variant_cfg(CONFIGS, [_PE_FORMER], Path(td))
        assert c_.geometry["projection_error_deg"]["bands"] == [[3.0, 1.0], [5.0, 2.0]]
        assert c_.decisions["И1"]["sets"]["geometry.yaml:projection_error_deg"]["bands"] == [[3.0, 1.0], [5.0, 2.0]]
    config_copy.edit("geometry.yaml", lambda g: g.update(sn_length_plausible_mm=[50.0, 100.0]))
    assert load_config(config_copy.root).decisions["А1"]["sets"]["geometry.yaml:sn_length_plausible_mm"] == [50.0, 100.0]
    shipped = yaml.safe_load((CONFIGS / "decisions.yaml").read_text(encoding="utf-8"))
    assert shipped["decisions"]["А1"]["sets"]["geometry.yaml:sn_length_plausible_mm"] == [55.0, 95.0]
    assert shipped["decisions"]["И1"]["sets"]["geometry.yaml:projection_error_deg"]["bands"] == []


def test_p2_09_the_register_is_not_in_the_hash(cfg, config_copy):
    """Реєстр — запис (дати, тексти, ключі, тести), числа не змінює: його правка не змінює хешу конфігурації (а з ним —
    зерен Монте-Карло й таблиці покриття); правка числа — змінює."""
    from dentalceph.config import load_config

    config_copy.edit("decisions.yaml", lambda d: d["decisions"]["А1"].update(summary_uk="інший текст того самого рішення"))
    c2 = load_config(config_copy.root)
    assert c2.hash == cfg.hash and "decisions.yaml" not in c2.files and c2.decisions["А1"]["summary_uk"].startswith("інш")
    config_copy.edit("geometry.yaml", lambda g: g.update(pair_midpoint_tolerance_mm=0.6))
    assert load_config(config_copy.root).hash != cfg.hash


def test_p2_09_docs_decisions_md_names_every_decision_and_its_tests(cfg):
    """docs/decisions.md — з реєстру (dentalceph docs): кожне рішення з датою, станом, значеннями, ключами й тестами,
    рядки без номера й відкриті питання."""
    from dentalceph.docs_gen import decisions_md

    text = decisions_md(cfg)
    assert (PKG_DIR / "docs" / "decisions.md").read_text(encoding="utf-8") == text, "docs/decisions.md: dentalceph docs"
    for did, d_ in cfg.decisions.items():
        row = next(l_ for l_ in text.splitlines() if l_.startswith(f"| {did}"))
        assert str(d_["date"]) in row and all(t_ in row for t_ in d_.get("tests") or []), did
        assert all(k_ in row for k_ in [*(d_.get("sets") or {}), *(d_.get("keys") or [])]), did
    for qid in cfg.open_questions:
        assert any(l_.startswith(f"| {qid} |") for l_ in text.splitlines()), qid
    assert "`geometry.yaml:sn_length_plausible_mm` = [55.0, 95.0]" in text and "| Метрика | 2026-10-30 | ще не зроблено" in text


def test_p2_09_every_review_is_a_file():
    """Звіт огляду — файлом у docs/reviews/: покажчик README.md називає кожен файл теки й лише наявні; у кожному звіті —
    знахідки й навмисні поломки, які тести ловлять і які ні."""
    index = (REVIEWS / "README.md").read_text(encoding="utf-8")
    files = sorted(p_.name for p_ in REVIEWS.glob("*.md") if p_.name != "README.md")
    named = sorted(set(re.findall(r"\]\(([^)]+\.md)\)", index)))
    assert files and named == files
    for f_ in files:
        text = (REVIEWS / f_).read_text(encoding="utf-8")
        assert "Знахідки" in text and "Навмисні поломки" in text, f_


# ---------------------------------------------------------------------------------------------------- огляд P2-08, P2-03, P2-11
# Незалежний огляд комітів P2-08, P2-03 і P2-11 (docs/reviews/audit_17_11_p2_08_p2_03_p2_11.md): серйозних знахідок
# немає, 3 середні й 13 дрібних; з 53 навмисних поломок тести ловили 33.  № 2 і № 7 закрито реєстром P2-09; тут —
# решта, кожна з тестом.

def _move_open_to_decisions(qid, **entry):
    """A copy of the register in which the open question ``qid`` has been decided (what a test of the path needs)."""
    def fn(d):
        d["open"].pop(qid)
        d["decisions"][qid] = {"date": "2026-11-25", "status": "in_force", "summary_uk": "тестове рішення", **entry}
    return fn


def test_review_n1_an_article_without_the_number_is_not_its_source(cfg, config_copy):
    """№ 1: Pancherz і Gökbuget 1996 зсуву олив 2,3 і −10,3 мм не містить — where: null (статтю названо, числа в ній не
    знайдено), тож без запису в unconfirmed число — без джерела, а не «зі статтею»."""
    from dentalceph.config import check_config, load_config

    ref = cfg.geometry["sources"]["central_ray.offset_mm"][0]
    assert ref["pmid"] == 8921658 and ref["where"] is None and "Choi 2015" in ref["note_uk"]
    config_copy.edit("geometry.yaml", lambda g: g["unconfirmed"].pop("central_ray.offset_mm"))
    assert "geometry.yaml: central_ray.offset_mm — число без джерела" in check_config(
        load_config(config_copy.root, check=False))


@pytest.mark.parametrize("edit, needle", [
    ({"confirm_by_clinician": False}, "z_status — лише з рішенням лікаря: decided"),
    ({"confirm_by_clinician": False, "decided": "2026-11-25"}, "z_status — лише з рішенням лікаря: decision"),
    ({"confirm_by_clinician": False, "decided": "2026-11-25", "decision": "Б6"},
     "рішення Б6 у реєстрі не встановлює rules/interpretation.yaml:z_status.normal_within"),
    ({"confirm_by_clinician": False, "decided": "2026-11-25", "decision": "В5"}, "рішення 'В5' немає в configs/decisions.yaml"),
    ({"confirm_by_clinician": "ні"}, "z_status.confirm_by_clinician — true / false"),
    ({"confirmed_by": "лікар"}, "z_status — зайвий ключ 'confirmed_by'"),
])
def test_review_n3_the_z_threshold_is_confirmed_only_by_a_decision(config_copy, typical, edit, needle):
    """№ 3: поріг |z| ≤ 2 «підтверджувався» самим конфігом (confirm_by_clinician: false) — без рішення лікаря.  Тепер
    лише з датою й рішенням з реєстру, що встановило поріг (В5 відкрите — до того confirm_by_clinician); measure з
    конфігом, завантаженим без перевірки, поріг теж не підтверджує."""
    from dentalceph.config import check_config, load_config

    config_copy.edit("rules/interpretation.yaml", lambda r: r["z_status"].update(edit))
    c_ = load_config(config_copy.root, check=False)
    assert any(needle in p_ for p_ in check_config(c_)), check_config(c_)
    if edit.get("confirm_by_clinician") is False:
        out = measure_case(tracing_to_input(typical, sex="M", age_years=30), c_)
        assert out["interpretation"]["z_threshold_confirmed"] is False and "z_status.normal_within" in _assumed(out)


def test_review_n3_a_decision_that_set_the_threshold_confirms_it(config_copy, typical):
    """Шлях, яким поріг підтверджується: рішення в реєстрі (тут — тестове В5) встановлює z_status.normal_within, у
    правилі — його дата й ідентифікатор."""
    from dentalceph.config import check_config, load_config

    config_copy.edit("decisions.yaml", _move_open_to_decisions(
        "В5", sets={"rules/interpretation.yaml:z_status.normal_within": 2.0}))
    config_copy.edit("rules/interpretation.yaml", lambda r: r["z_status"].update(
        confirm_by_clinician=False, decided="2026-11-25", decision="В5"))
    c_ = load_config(config_copy.root)
    assert check_config(c_) == []
    out = measure_case(tracing_to_input(typical, sex="M", age_years=30), c_)
    assert out["interpretation"]["z_threshold_confirmed"] is True and "z_status.normal_within" not in _assumed(out)


@pytest.mark.parametrize("decided, ok", [
    ("2026-11-25", True),
    (__import__("datetime").date(2026, 11, 25), True),               # № 4: a YAML date written without quotes
    ("2026-11-25T10:00", False), ("2026-99-99", False), ("2026-11-25\n", False), (None, False),
])
def test_review_n4_the_class_rule_with_its_decision(config_copy, typical, decided, ok):
    """№ 4: правило класу — лише з датою (справжній день; YAML-дата без лапок теж) і рішенням з реєстру, що називає
    правило; зайвий ключ (decison) — помилка, а не мовчання."""
    from dentalceph.config import check_config, load_config

    config_copy.edit("decisions.yaml", _move_open_to_decisions("Г1", keys=["rules/interpretation.yaml:sagittal_class"]))
    extra = {"decision": "Г1"} if decided is None else {"decided": decided, "decision": "Г1"}
    config_copy.edit("rules/interpretation.yaml", lambda r: r["sagittal_class"].update(enabled=True, **extra))
    probs = [p_ for p_ in check_config(load_config(config_copy.root, check=False)) if "sagittal_class" in p_]
    assert (probs == []) == ok, probs
    config_copy.edit("rules/interpretation.yaml", lambda r: r["sagittal_class"].update(decison="Г99"))
    assert any("sagittal_class — зайвий ключ 'decison'" in p_
               for p_ in check_config(load_config(config_copy.root, check=False)))


def test_review_n11_measure_does_not_apply_an_undecided_class_rule(config_copy, typical):
    """№ 11: конфіг, завантажений без перевірки (check=False), з правилом класу без рішення — measure правила не
    рахує й каже чому; з рішенням — рахує."""
    from dentalceph.config import load_config

    doc = tracing_to_input(typical, sex="M", age_years=30)
    config_copy.edit("rules/interpretation.yaml", lambda r: r["sagittal_class"].update(enabled=True))
    rule = measure_case(doc, load_config(config_copy.root, check=False))["interpretation"]["rules"]["sagittal_class"]
    assert rule["enabled"] is False and rule["result"] is None and "без рішення лікаря" in rule["note_uk"]
    config_copy.edit("decisions.yaml", _move_open_to_decisions("Г1", keys=["rules/interpretation.yaml:sagittal_class"]))
    config_copy.edit("rules/interpretation.yaml", lambda r: r["sagittal_class"].update(decided="2026-11-25", decision="Г1"))
    rule = measure_case(doc, load_config(config_copy.root))["interpretation"]["rules"]["sagittal_class"]
    assert rule["enabled"] is True and rule["result"] is not None


@pytest.mark.parametrize("rel, edit, needle", [
    ("uncertainty.yaml", lambda u: u.update(sigma_mm=0.5), "uncertainty.yaml: sigma_mm — {default, per_landmark, source}"),
    ("uncertainty.yaml", lambda u: u["sigma_mm"].update(per_landmark=[0.5], source="тест"),
     "uncertainty.yaml: sigma_mm.per_landmark — точка → σ"),
    ("decisions.yaml", lambda d: d.update(decisions=["А1"]), "decisions.yaml: decisions — ідентифікатор → запис"),
])
def test_review_n5_wrong_types_give_a_message_not_a_traceback(config_copy, rel, edit, needle):
    """№ 5: sigma_mm числом, per_landmark списком, decisions списком — повідомлення check-config, а не AttributeError."""
    from dentalceph.config import check_config, load_config

    config_copy.edit(rel, edit, follow=False)
    assert any(needle in p_ for p_ in check_config(load_config(config_copy.root, check=False)))


@pytest.mark.parametrize("edit, needle", [
    (lambda d: d["sources"].pop("population_age_years"), "norms/classic.yaml: population_age_years — число без джерела"),
    (lambda d: d["unconfirmed"].pop("policy.assume_magnification"),
     "norms/classic.yaml: policy.assume_magnification — число без джерела"),
    (lambda d: d.update(population_age_years=[16.0, None]),
     "decisions.yaml: РЛ-1: norms/classic.yaml:population_age_years = [16.0, None] у конфігурації"),
])
def test_review_n6_numbers_of_a_norm_set_outside_its_norms(config_copy, edit, needle):
    """№ 6: числа набору норм поза нормами (вік популяції — РЛ-1, припущене збільшення — verify) мають позначку чи
    джерело, як у geometry.yaml; змінений вік популяції — не те, що вирішив лікар."""
    from dentalceph.config import check_config, load_config

    config_copy.edit("norms/classic.yaml", edit, follow=False)
    assert any(needle in p_ for p_ in check_config(load_config(config_copy.root, check=False)))


def test_review_n7_the_number_of_draws_is_marked_as_technical(cfg, typical):
    """№ 7: ТЗ-7 вимагає ≥ 500 вибірок, не 1000 — samples: verify (технічне) і в блоці assumptions, коли Монте-Карло
    рахувався з числом конфігурації; з числом, заданим явно, чи без Монте-Карло — ні.  Зміст ТЗ-7 — дослівно."""
    doc = tracing_to_input(typical, sex="M", age_years=30)
    assert cfg.uncertainty["unconfirmed"]["samples"] == "verify" and "samples" not in cfg.uncertainty["sources"]
    assert "з валідації, ≥ 500 вибірок" in cfg.decisions["ТЗ-7"]["summary_uk"]
    assert "samples" in _assumed(measure_case(doc, cfg, sigma_mm=0.5))
    assert "samples" not in _assumed(measure_case(doc, cfg, sigma_mm=0.5, samples=600))
    assert "samples" not in _assumed(measure_case(doc, cfg))


@pytest.mark.parametrize("edit, needle", [
    (lambda g: g.update(x_text="0.3"), "geometry.yaml: x_text — число без джерела"),           # № 10: text that reads
    (lambda g: g.update(x_exp="1e-6"), "geometry.yaml: x_exp — число без джерела"),            # as a number
    (lambda g: g.update(x_deep=[[{"a": 1.5}]]), "geometry.yaml: x_deep — число без джерела"),  # a mapping in nested lists
    (lambda g: g.update(x_rows=[{"a": 1.5}]), "geometry.yaml: x_rows.a — число без джерела"),  # M02: a mapping in a list
    (lambda g: g["ar_shift"].update(version=3), "geometry.yaml: ar_shift.version — число без джерела"),   # M03
    (lambda g: g.update(x_pairs=[[3, 1], [5, 2]]), "geometry.yaml: x_pairs — число без джерела"),        # M04
    (lambda g: g.update({"rotation_flags_deg.extra": 7}), "ключ 'rotation_flags_deg.extra' з крапкою"),
])
def test_review_n10_numbers_in_text_nested_lists_and_dotted_keys(config_copy, edit, needle):
    """№ 10 і № 16: число рядком (PyYAML читає 1e-6 як текст), у словнику всередині списку списків, у словнику в
    списку, у вкладених списках, під вкладеним ключем version; ключ з крапкою (успадкував би джерело ключа вище)."""
    from dentalceph.config import check_config, load_config

    config_copy.edit("geometry.yaml", edit)
    assert any(needle in p_ for p_ in check_config(load_config(config_copy.root, check=False)))


def test_review_n10_a_switch_is_not_a_number(config_copy):
    """true / false — перемикачі, не числа: джерела не потребують (рішення про них — у реєстрі, keys)."""
    from dentalceph.config import check_config, load_config

    config_copy.edit("geometry.yaml", lambda g: g.update(x_flag=True))
    assert [p_ for p_ in check_config(load_config(config_copy.root, check=False)) if "x_flag" in p_] == []


@pytest.mark.parametrize("ref, needle", [
    ({"cite": "X 2000", "pmid": True, "where": "с. 5"}, "pmid — додатне ціле число"),          # M10
    ({"cite": "X 2000", "pmid": 0, "where": "с. 5"}, "pmid — додатне ціле число"),             # M11
    ({"pmid": 123, "where": "с. 5"}, "cite — автори, рік, видання"),                           # M12
    ({"cite": "X 2000", "pmid": 123, "where": "с. 5", "page": 5}, "зайвий ключ 'page'"),        # M13
    ({"decision": "А1", "cite": "X 2000"}, "зайвий ключ 'cite' (рішення — decision і note_uk)"),  # M14
    ({"cite": "X 2000", "pmid": 123, "where": "  "}, "where — сторінка, таблиця чи «анотація»"),  # M15
])
def test_review_n16_every_part_of_a_reference_is_checked(config_copy, ref, needle):
    """№ 16: поломки, яких тести не ловили, — PMID true чи 0, стаття без cite, зайвий ключ статті, ключі статті поруч з
    рішенням, порожнє місце в статті."""
    from dentalceph.config import check_config, load_config

    config_copy.edit("geometry.yaml", lambda g: g["sources"].update(rotation_flags_deg=[ref]))
    assert any(needle in p_ for p_ in check_config(load_config(config_copy.root, check=False)))


def test_review_n16_a_reference_only_norm_with_a_source_still_needs_its_place(config_copy):
    """№ 16 (M31): no_z звільняє від ref лише довідку без джерела (source: null); норма з джерелом без verify — як
    будь-яка інша, з ref."""
    from dentalceph.config import check_config, load_config

    def fn(d):
        n_ = d["norms"]["SN_PP"]
        n_.update(source="X 2000")
    config_copy.edit("norms/classic.yaml", fn)
    assert any("SN_PP: норма без verify — потрібне ref" in p_
               for p_ in check_config(load_config(config_copy.root, check=False)))


def test_review_n16_point_sigma_of_the_configuration_where_it_took_part(config_copy, typical):
    """№ 16 (M50, M51): σ з конфігурації — у блоці assumptions лише коли брала участь: не тоді, коли кожна точка має
    свою коваріацію (cov_px), і тоді, коли σ задано лише для Ar (Монте-Карло тоді не рахується — інтервалів немає)."""
    from dentalceph.config import load_config

    doc = tracing_to_input(typical, sex="M", age_years=30)
    config_copy.edit("uncertainty.yaml", lambda d: d["sigma_mm"].update(default=0.5, source="тест"))
    cfg2 = load_config(config_copy.root)
    with_cov = copy.deepcopy(doc)
    for lm_ in with_cov["landmarks"].values():
        if lm_.get("px") is not None:
            lm_["cov_px"] = [[4.0, 0.0], [0.0, 4.0]]
    out = measure_case(with_cov, cfg2)
    assert "config" not in out["uncertainty"]["sigma_sources"] and "sigma_mm" not in _assumed(out)
    config_copy.edit("uncertainty.yaml", lambda d: d["sigma_mm"].update(default=None, per_landmark={"Ar": 0.4}))
    assert "sigma_mm" in _assumed(measure_case(doc, load_config(config_copy.root)))


def test_review_n14_an_article_without_the_norm_is_not_shown_as_a_confirmation(cfg):
    """№ 14: у docs/measurements.md PMID статті, де норми не знайдено (where: null), названо так, а не як джерело."""
    from dentalceph.docs_gen import measurements_md

    text = measurements_md(cfg)
    sna = next(l_ for l_ in text.splitlines() if l_.startswith("| SNA |"))
    wits = next(l_ for l_ in text.splitlines() if l_.startswith("| Wits |"))
    assert "PMID 1066054 — числа норми там не знайдено" in sna
    assert "PMID 1054214," in wits and "PMID 1054214 —" not in wits      # the abstract holds the means of Wits


def test_review_n8_n15_the_written_limits_say_what_the_sources_say():
    """№ 8: до 18 років зсув олив змінюється з ростом (а не «інший»); № 15: SD іклів у Sanders менші за молярні, крім
    верхнього ікла до осьової площини (0,96 проти 0,90 мм, табл. 3)."""
    geo_text = (CONFIGS / "geometry.yaml").read_text(encoding="utf-8")
    assert "зсув інший" not in geo_text and "зсув змінюється з ростом" in geo_text
    assert "0,96 проти 0,90" in geo_text and "0,96 проти 0,90" in _item(ASSUMPTIONS_MD.read_text(encoding="utf-8"), 30)


@pytest.mark.parametrize("rel, edit, needle", [
    ("geometry.yaml", lambda g: g.update(sources="А1"), "geometry.yaml: sources — ключ → посилання чи список посилань"),
    ("geometry.yaml", lambda g: g["sources"].update(rotation_flags_deg=[]), "sources.rotation_flags_deg — порожній список"),
    ("geometry.yaml", lambda g: g["sources"].update({"unconfirmed.asymmetry_sd_mm": {"decision": "А1"}}),
     "sources.unconfirmed.asymmetry_sd_mm — такого параметра немає"),
    ("norms/classic.yaml", lambda d: d["norms"]["SNA"].update(ref="Jacobson 1976"), "SNA: ref — непорожній список посилань"),
])
def test_review_n16_a_malformed_source_is_named(config_copy, rel, edit, needle):
    """№ 16 (M24, M21, M20, M33): sources не словником, порожній список, джерело для version / unconfirmed / sources,
    ref не списком — check-config каже, що саме не так (а не лише «число без джерела»)."""
    from dentalceph.config import check_config, load_config

    config_copy.edit(rel, edit, follow=False)
    assert any(needle in p_ for p_ in check_config(load_config(config_copy.root, check=False)))


def test_review_n16_a_good_reference_counts_whatever_comes_after_it(config_copy):
    """№ 16 (M32): норму тримає будь-яке добре посилання в ref, а не лише останнє (статтю, де норми немає, можна
    назвати поруч)."""
    from dentalceph.config import check_config, load_config

    def fn(d):
        n_ = d["norms"]["SNA"]
        n_.pop("verify")
        n_["ref"] = [{"cite": "Jacobson A. 1976", "pmid": 1066054, "where": "с. 181, табл. 1"},
                     {"cite": "Jacobson A. 1975", "pmid": 1054214, "where": None}]
    config_copy.edit("norms/classic.yaml", fn)
    assert [p_ for p_ in check_config(load_config(config_copy.root, check=False)) if ".SNA" in p_] == []


def test_review_n16_the_class_switch_is_a_switch_even_with_a_decision(config_copy):
    """№ 16 (M34, M38): enabled — лише true / false, навіть коли рішення є; без ключа enabled правило вимкнене, а не
    помилкове."""
    from dentalceph.config import check_config, load_config

    config_copy.edit("decisions.yaml", _move_open_to_decisions("Г1", keys=["rules/interpretation.yaml:sagittal_class"]))
    config_copy.edit("rules/interpretation.yaml", lambda r: r["sagittal_class"].update(
        enabled="так", decided="2026-11-25", decision="Г1"))
    assert "rules/interpretation.yaml: sagittal_class.enabled — true / false" in check_config(
        load_config(config_copy.root, check=False))
    config_copy.edit("rules/interpretation.yaml", lambda r: [r["sagittal_class"].pop(k_) for k_ in
                                                             ("enabled", "decided", "decision")])
    assert [p_ for p_ in check_config(load_config(config_copy.root)) if "sagittal_class" in p_] == []


# ------------------------------------------------------------------ P3-06: a zip is unpacked next to the ID table


def _zip_case(tmp_path):
    import zipfile

    from dicom_synth import make_dicom

    src = tmp_path / "export"
    src.mkdir()
    one = make_dicom(tmp_path / "one.dcm", pixel_spacing=[0.1, 0.1])
    with zipfile.ZipFile(src / "T-031.zip", "w") as z:
        z.write(one, "disc/IMG0001.dcm")
    return src


@pytest.mark.parametrize("dry_run", [False, True])
def test_p3_06_a_zip_is_unpacked_next_to_the_id_table_and_cleared(tmp_path, monkeypatch, dry_run):
    """Аудит 17.11, P3-06: the originals of a zip went to the system temp folder and stayed there after kill -9.  Now
    they are unpacked into ceph_unzip/ next to ids.csv (the clinic's folder, like ceph_pending/), each zip into its own
    dentalceph_zip_… folder holding a lock this run keeps (огляд 25.11, № 1, № 8), removed after the case; the empty
    ceph_unzip/ goes too, and a dry run leaves nothing — not even the clinic's folder."""
    import tempfile

    from dentalceph import deid as D

    src = _zip_case(tmp_path)
    ids = tmp_path / "clinic" / "ids.csv"
    seen, real = [], D._safe_extract
    monkeypatch.setattr(D, "_safe_extract", lambda z, out: (seen.append(Path(out)), real(z, out))[1])
    before = {p_.name for p_ in Path(tempfile.gettempdir()).glob("dentalceph_zip_*")}
    s = D.import_images(src, tmp_path / "dst", ids, log=lambda *_: None, dry_run=dry_run)
    assert s["errors"] == 0 and len(seen) == 1
    assert seen[0].parent.parent == D.unzip_dir(ids) == tmp_path / "clinic" / "ceph_unzip"
    assert seen[0].parent.name.startswith("dentalceph_zip_") and seen[0].name == "zip"
    assert not seen[0].parent.exists() and not D.unzip_dir(ids).exists()
    if dry_run:                                   # a dry run writes nothing — not even the clinic's folder
        assert not ids.parent.exists()
    assert {p_.name for p_ in Path(tempfile.gettempdir()).glob("dentalceph_zip_*")} <= before


def _unzip_folder(root, name, *, lock=True):
    d = root / name
    (d / "zip" / "disc").mkdir(parents=True)
    (d / "zip" / "disc" / "IMG0001.dcm").write_bytes(b"original")
    if lock:
        (d / ".dentalceph_unzip.lock").write_bytes(b"")
    return d


@pytest.mark.parametrize("dry_run", [False, True])
def test_p3_06_only_folders_whose_lock_nobody_holds_are_removed(tmp_path, dry_run):
    """The leftovers of a killed run go at the start of the next run, the dry run too; a folder is ours only with our
    lock file (огляд 25.11, № 1: not by its name), and a lock somebody holds is a live run (№ 8: by flock, not by the
    number of a process).  Folders named like ours without the lock, links and other folders stay."""
    import fcntl
    import os

    from dentalceph import deid as D

    src = _zip_case(tmp_path)
    ids = tmp_path / "clinic" / "ids.csv"
    root = D.unzip_dir(ids)
    dead = _unzip_folder(root, "dentalceph_zip_dead")
    live = _unzip_folder(root, "dentalceph_zip_live")
    unlocked = _unzip_folder(root, "dentalceph_zip_2024_backup", lock=False)      # a user's folder with our prefix
    other = _unzip_folder(root, "keep_me")
    (root / "dentalceph_zip_link").symlink_to(other, target_is_directory=True)
    fd = os.open(live / ".dentalceph_unzip.lock", os.O_RDWR)
    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)                               # a run that is alive
    try:
        logs = []
        s = D.import_images(src, tmp_path / "dst", ids, log=logs.append, dry_run=dry_run)
        assert s["errors"] == 0
        assert not dead.exists() and live.exists() and unlocked.exists() and other.exists()
        assert (root / "dentalceph_zip_link").is_symlink() and (other / "zip" / "disc" / "IMG0001.dcm").exists()
        assert any("перерваний запуск: 1" in line for line in logs)
    finally:
        os.close(fd)
    assert D.clear_unzip_leftovers(ids, log=lambda *_: None) == 1                  # released: now it is a leftover
    assert not live.exists()


def test_p3_06_the_input_or_shared_folder_inside_ceph_unzip_is_refused_before_anything(tmp_path):
    """Огляд 25.11, № 1, № 2: an input folder (an unpacked zip imported by hand) or the shared folder inside
    ceph_unzip/ — refused, before the cleaning that could remove it, and before the originals could land in the shared
    folder; the dry run too."""
    from dentalceph import deid as D

    ids = tmp_path / "clinic" / "ids.csv"
    root = D.unzip_dir(ids)
    inside = _unzip_folder(root, "dentalceph_zip_old")
    for kw, code in (({"src": inside / "zip", "dst": tmp_path / "dst"}, "src_inside_unzip"),
                     ({"src": _zip_case(tmp_path), "dst": root}, "dst_inside_unzip"),
                     ({"src": tmp_path / "export", "dst": root / "shared"}, "dst_inside_unzip")):
        for dry_run in (False, True):
            with pytest.raises(D.DeidError) as e:
                D.import_images(kw["src"], kw["dst"], ids, log=lambda *_: None, dry_run=dry_run)
            assert e.value.code == code
            assert inside.exists() and (inside / "zip" / "disc" / "IMG0001.dcm").exists()


def test_p3_06_links_the_race_and_a_vanished_folder(tmp_path, monkeypatch):
    """Огляд 25.11: № 10 — ids.csv as a link: the originals go next to the table itself (the link may sit in a synced
    folder); ceph_unzip as a link — refused; № 9 — another run removing the empty ceph_unzip/ meanwhile is retried;
    № 8 — the folder vanishing while it is read is an error of the case, not «no images»."""
    from dentalceph import deid as D

    src = _zip_case(tmp_path)
    (tmp_path / "clinic").mkdir()
    (tmp_path / "synced").mkdir()
    link = tmp_path / "synced" / "ids.csv"
    link.symlink_to(tmp_path / "clinic" / "ids.csv")
    assert D.unzip_dir(link) == tmp_path / "clinic" / "ceph_unzip"
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    dead_there = _unzip_folder(elsewhere, "dentalceph_zip_dead")       # never cleaned through the link
    (tmp_path / "clinic" / "ceph_unzip").symlink_to(elsewhere, target_is_directory=True)
    s = D.import_images(src, tmp_path / "dst1", tmp_path / "clinic" / "ids.csv", log=lambda *_: None, dry_run=True)
    assert s["errors"] == 1 and list(elsewhere.iterdir()) == [dead_there]               # unzip_dir_is_link
    assert D.clear_unzip_leftovers(tmp_path / "clinic" / "ids.csv", log=lambda *_: None) == 0 and dead_there.exists()
    (tmp_path / "clinic" / "ceph_unzip").unlink()
    real_mk, calls = D.tempfile.mkdtemp, []

    def flaky(*a, **k):                                   # the first try finds ceph_unzip/ removed by another run
        calls.append(1)
        if len(calls) == 1:
            Path(k["dir"]).rmdir()
            raise FileNotFoundError(k["dir"])
        return real_mk(*a, **k)

    monkeypatch.setattr(D.tempfile, "mkdtemp", flaky)
    s = D.import_images(src, tmp_path / "dst2", tmp_path / "clinic" / "ids.csv", log=lambda *_: None, dry_run=True)
    assert s["errors"] == 0 and s["imported"] == 1 and len(calls) == 2
    monkeypatch.setattr(D.tempfile, "mkdtemp", real_mk)
    real_scan = D.studies_in

    def vanish(root, source_of):
        import shutil
        shutil.rmtree(root)
        return real_scan(root, source_of)

    monkeypatch.setattr(D, "studies_in", vanish)
    logs = []
    s = D.import_images(src, tmp_path / "dst3", tmp_path / "clinic" / "ids.csv", log=logs.append, dry_run=True)
    assert s["errors"] == 1 and any("unzip_folder_vanished" in line for line in logs)


def test_p3_06_a_dry_run_removes_the_folders_it_made_deepest_first(tmp_path):
    """M05 of the review: two missing levels above ids.csv — both made for the zip, both gone after the dry run."""
    from dentalceph import deid as D

    src = _zip_case(tmp_path)
    ids = tmp_path / "a" / "b" / "ids.csv"
    assert D.import_images(src, tmp_path / "dst", ids, log=lambda *_: None, dry_run=True)["imported"] == 1
    assert not (tmp_path / "a").exists()


# ------------------------------------------------------------------ P3-05: the dry run counts; an old prior file


def test_p3_05_a_dry_run_counts_what_it_would_import(tmp_path, capsys):
    """Аудит 17.11, P3-05 (X7): `import --dry-run` listed the images and then said «План: 0».  The plan now counts what
    the real run would import (and the manifest rows it would restore), and does not say the copies are waiting."""
    from dicom_synth import make_dicom

    case = tmp_path / "export" / "Testcase_T040"
    case.mkdir(parents=True)
    make_dicom(case / "a.dcm", pixel_spacing=[0.1, 0.1])
    make_dicom(case / "b.dcm", pixel_spacing=[0.1, 0.1], rows=42)
    dst, ids = tmp_path / "dst", tmp_path / "clinic" / "ids.csv"
    args = ["import", str(tmp_path / "export"), str(dst), "--ids", str(ids)]
    assert main(args + ["--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "План — імпортувати: 2; уже імпортовано: 0; рядків маніфесту відновити: 0;" in out, out
    assert "Копії — у" not in out and not dst.exists() and not ids.parent.exists()
    assert main(args) == 0
    assert "Імпортовано: 2; уже імпортовано: 0; рядків маніфесту відновлено: 0;" in capsys.readouterr().out
    assert main(args + ["--dry-run"]) == 0
    assert "План — імпортувати: 0; уже імпортовано: 2;" in capsys.readouterr().out
    (dst / "manifest_ceph.csv").unlink()            # the copies are there, their manifest rows are not
    assert main(args + ["--dry-run"]) == 0
    assert "План — імпортувати: 0; уже імпортовано: 0; рядків маніфесту відновити: 2;" in capsys.readouterr().out


def test_p3_05_coverage_with_an_old_prior_file_is_a_message_not_a_traceback(tmp_path, capsys):
    """X14: `coverage --prior-file` with a file of the old version ended in a Python traceback."""
    d = yaml.safe_load((CONFIGS / "priors" / "ar_synthetic.yaml").read_text(encoding="utf-8"))
    d["version"] = 1
    old = tmp_path / "old_prior.yaml"
    old.write_text(yaml.safe_dump(d, allow_unicode=True), encoding="utf-8")
    assert main(["coverage", "--prior-file", str(old), "--variants", "33", "--n", "2"]) == 2
    out = capsys.readouterr().out
    assert "[помилка] апріорне з даних не прочитано" in out and "version" in out and "ar-prior-fit" in out


# ------------------------------------------------------------------ P3-07: no time of the visit on the files


def _dated(paths):
    """What carries a date: a file whose time is not FIXED_MTIME + a small counter, or whose access time differs; a
    folder whose time is not FIXED_MTIME."""
    from dentalceph.filetime import FIXED_MTIME

    bad = []
    for p_ in paths:
        st = p_.stat()
        ok = st.st_mtime == FIXED_MTIME if p_.is_dir() else \
            (FIXED_MTIME <= st.st_mtime < FIXED_MTIME + 1000 and st.st_atime == st.st_mtime)
        if not ok:
            bad.append((p_.name, st.st_mtime, st.st_atime))
    return bad


def test_p3_07_the_files_the_module_writes_carry_no_time_of_the_visit(tmp_path, cfg):
    """Аудит 17.11, P3-07: the copies had the time of the import — usually the day of the patient's visit — as their
    modification time.  Every file the module writes into ceph_pending/ and the shared folder (copy, view, landmark
    file, manifest, the result of measure) now carries a counter, not a date: a new file FIXED_MTIME, a rewritten one a
    second later than the file it replaced — so that a copy redacted again with the same size still looks changed to
    rsync / cp -u (огляд 25.11, № 3); the access time is the same (№ 12); the folders — FIXED_MTIME, the --out folder
    and the folders after a refused redact too (№ 13)."""
    from dicom_synth import make_dicom

    from dentalceph import deid as D
    from dentalceph.filetime import FIXED_MTIME
    from dentalceph.measure import write_case

    case = tmp_path / "export" / "Testcase_T050"
    case.mkdir(parents=True)
    make_dicom(case / "a.dcm", pixel_spacing=[0.1, 0.1])
    dst, ids = tmp_path / "dst", tmp_path / "clinic" / "ids.csv"
    assert D.import_images(tmp_path / "export", dst, ids, log=lambda *_: None)["imported"] == 1
    pend = D.pending_dir(ids)
    written = sorted(pend.rglob("*")) + sorted(dst.rglob("*")) + [pend, dst]
    assert len(written) >= 6 and not _dated(written)
    assert all(p_.stat().st_mtime == FIXED_MTIME for p_ in pend.iterdir())       # new files: the constant itself
    name = next(pend.glob("*_ceph.dcm")).stem
    D.redact(dst, name, ids, no_text=True, by="IS", log=lambda *_: None)
    written = sorted(dst.rglob("*")) + [dst, pend]
    assert any(p_.suffix == ".dcm" for p_ in written) and not _dated(written)
    copy_ = dst / f"{name}.dcm"
    size0, t0 = copy_.stat().st_size, copy_.stat().st_mtime
    D.redact(dst, name, ids, regions_doc={"format": "dentalceph-redaction", "version": "1.0", "case_id": name[:8],
                                          "study": "ceph", "regions": [[0, 0, 5, 5]]}, by="IS", log=lambda *_: None)
    assert copy_.stat().st_size == size0 and copy_.stat().st_mtime == t0 + 1      # same size, later: rsync sees it
    assert not _dated(sorted(dst.rglob("*")) + [dst, pend])
    with pytest.raises(D.DeidError):
        D.redact(dst, "ZZZZ9999_ceph", ids, no_text=True, by="IS", log=lambda *_: None)
    assert not _dated([dst, pend])
    out = measure_case(tracing_to_input(_typical(), sex="M", age_years=30), cfg)
    p_ = write_case(out, tmp_path / "cases")
    assert not _dated([p_, p_.parent, tmp_path / "cases"]) and p_.stat().st_mtime == FIXED_MTIME
    assert write_case(out, tmp_path / "cases").stat().st_mtime == FIXED_MTIME + 1


def test_p3_07_a_folder_whose_time_cannot_be_set_does_not_stop_the_import(tmp_path, monkeypatch):
    """Огляд 25.11, № 14: setting a time is refused (a folder of another owner, a network disk) — the import goes on
    and warns once, instead of leaving copies without a manifest."""
    import os

    from dicom_synth import make_dicom

    from dentalceph import deid as D
    from dentalceph import filetime as FT

    case = tmp_path / "export" / "Testcase_T051"
    case.mkdir(parents=True)
    make_dicom(case / "a.dcm", pixel_spacing=[0.1, 0.1])
    real = os.utime

    def refused(path, *a, **k):
        if Path(path).is_dir():
            raise PermissionError(1, "Operation not permitted")
        return real(path, *a, **k)

    monkeypatch.setattr(FT.os, "utime", refused)
    monkeypatch.setattr(FT, "_warned", False)
    with pytest.warns(FT.FileTimeWarning):
        s = D.import_images(tmp_path / "export", tmp_path / "dst", tmp_path / "clinic" / "ids.csv", log=lambda *_: None)
    assert (s["imported"], s["errors"]) == (1, 0) and (tmp_path / "dst" / "manifest_ceph.csv").exists()


def _typical():
    from dentalceph.phantoms import typical_tracing

    return typical_tracing()


# ------------------------------------------------------------------ P3-01, P3-02: the package as the repository sees it


def test_p3_01_the_root_readme_names_the_current_version():
    """Аудит 17.11, P3-01: the root README showed 0.11.0.dev8 while the package was at dev14.  Its row of dental-ceph
    names the version of the package, so the row changes with every version (pyproject.toml, __init__.py)."""
    import tomllib

    from conftest import ROOT
    from dentalceph import __version__

    assert tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"] == __version__
    rows = [r_ for r_ in (ROOT.parents[1] / "README.md").read_text(encoding="utf-8").splitlines()
            if r_.startswith("| `packages/dental-ceph` |")]
    assert len(rows) == 1 and f" {__version__}," in rows[0], rows


def test_p3_02_python_and_test_dependencies_as_in_the_repository():
    """P3-02: the package asked for Python ≥ 3.10 while the repository needs ≥ 3.11, and a test used SciPy, which the
    package did not name."""
    import tomllib

    from conftest import ROOT

    pkg = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    root = tomllib.loads((ROOT.parents[1] / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert pkg["requires-python"] == root["requires-python"] == ">=3.11"
    assert any(d_.startswith("scipy") for d_ in pkg["optional-dependencies"]["dev"])
    # огляд 25.11, № 19: the check against SciPy is there, and in this environment (dev extras) it runs, not skipped
    import importlib.util

    assert 'importorskip("scipy.stats")' in (ROOT / "tests" / "test_annotator.py").read_text(encoding="utf-8")
    assert importlib.util.find_spec("scipy") is not None


def test_p3_05_the_plan_of_a_dry_run_is_what_the_real_run_does(tmp_path):
    """Огляд 25.11, № 15: an unreadable image was planned as «import» (the real run: an error), and one file in three
    places was planned three times (the real run: one import and two «already imported»)."""
    import shutil

    from dicom_synth import make_dicom

    from dentalceph import deid as D

    a = tmp_path / "export" / "Testcase_T060"
    b = tmp_path / "export" / "Testcase_T061"
    a.mkdir(parents=True)
    b.mkdir(parents=True)
    one = make_dicom(a / "a.dcm", pixel_spacing=[0.1, 0.1])
    make_dicom(a / "b.dcm", pixel_spacing=[0.1, 0.1], rows=44)
    shutil.copy(one, a / "a_copy.dcm")
    shutil.copy(one, b / "same.dcm")
    bad = make_dicom(b / "cut.dcm", pixel_spacing=[0.1, 0.1], rows=46)
    bad.write_bytes(bad.read_bytes()[:-1500])                                    # truncated pixel data
    keys = ("imported", "already", "restored", "skipped", "errors")
    dry = D.import_images(tmp_path / "export", tmp_path / "dst", tmp_path / "clinic" / "ids.csv", log=lambda *_: None,
                          dry_run=True)
    real = D.import_images(tmp_path / "export", tmp_path / "dst", tmp_path / "clinic" / "ids.csv", log=lambda *_: None)
    assert {k: dry[k] for k in keys} == {k: real[k] for k in keys}, (dry, real)
    assert real["errors"] >= 1 and real["already"] >= 2


@pytest.mark.parametrize("content", ["key: [unclosed", "- 1\n- 2\n", "kind: ar_midpoint_prior\nversion: 2\nar: {}\n",
                                     "kind: ar_midpoint_prior\nversion: 2\npredictors: [1, 2]\n"])
def test_p3_05_any_unreadable_prior_file_is_a_message(tmp_path, capsys, content):
    """Огляд 25.11, № 16: not only the old version — a file that is not YAML, of another shape or without the keys
    gives the message and code 2, not a traceback."""
    bad = tmp_path / "bad_prior.yaml"
    bad.write_text(content, encoding="utf-8")
    assert main(["coverage", "--prior-file", str(bad), "--variants", "33", "--n", "2"]) == 2
    assert "[помилка] апріорне з даних не прочитано" in capsys.readouterr().out


# ------------------------------------------------------------------ review of 25.11 (docs/reviews/audit_17_11_batch_25_11.md)

# № 7: the date and the values of every decision that sets values (sha256 of date, status and sets, 16 hex digits).
DECIDED_VALUES = {"А1": "dbb72f190517d03d", "Б1": "f74b198f217d5148", "Б2": "cdfc04acf71d56bc", "Б6": "c85102e2110ad6f2",
                  "В1": "d4ef8be0a4e233ab", "Ж2": "5fcfc2cc791a44ca", "З1": "a3169ff00795668e", "З3": "44ae0791031fa4fb",
                  "З5": "bacc02348938b45f", "З7": "559ee79845c814fa", "И1": "7480fb27936f216d", "Л4": "6347c7e92645ea7b",
                  "Н5": "8da3f24b9529eba5", "О2": "f1d9b3944cbb14e6", "РЛ-1": "5c747722456436fb"}


def test_review_b07_a_decided_value_is_not_rewritten_with_its_register_entry():
    """Огляд 25.11, № 7: a value the doctor decided, changed together with the `sets` of its decision (and docs
    regenerated), passed check-config and every test.  A decision's values are not rewritten: a new decision is a new
    record with its own identifier and date (configs/decisions.yaml, header) — and this snapshot is updated knowingly."""
    import hashlib

    reg = yaml.safe_load((CONFIGS / "decisions.yaml").read_text(encoding="utf-8"))["decisions"]
    now = {}
    for k_, v_ in reg.items():
        if isinstance(v_, dict) and v_.get("sets"):
            blob = json.dumps({"date": str(v_.get("date")), "status": v_.get("status"), "sets": v_["sets"]},
                              sort_keys=True, ensure_ascii=False)
            now[k_] = hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]
    changed = sorted(k_ for k_ in set(now) | set(DECIDED_VALUES) if now.get(k_) != DECIDED_VALUES.get(k_))
    assert not changed, (f"значення чи дату рішень {changed} змінено: рішення лікаря не переписують — нове рішення є "
                         "новим записом зі своїм ідентифікатором і датою; знімок DECIDED_VALUES оновлюють свідомо")


def test_review_b17_the_edges_of_the_sets_rule():
    """№ 17: a key without the dot boundary is another key; 0.1 is a change; true is not 1."""
    from dentalceph.config import _same, covers

    assert covers(["geometry.yaml:projection"], "geometry.yaml:projection.g.deterministic")
    assert not covers(["geometry.yaml:proj"], "geometry.yaml:projection.g.deterministic")
    assert not covers(["geometry.yaml:projection.g.deterministic"], "geometry.yaml:projection")
    assert _same(0.5, 0.5) and _same(1, 1.0) and not _same(0.5, 0.6) and not _same(0.5, 0.5000001)
    assert not _same(True, 1) and not _same(1, True) and _same(True, True)
    assert _same({"a": [1, 2.0]}, {"a": [1.0, 2]}) and not _same({"a": [1, 2]}, {"a": [1, 2.1]})


def test_review_b18_a_register_entry_that_is_not_a_mapping_is_a_message(config_copy):
    """№ 18: `Н5: "text"` in the register gave a traceback in check_sources."""
    from dentalceph.config import check_config, load_config

    config_copy.edit("decisions.yaml", lambda d: d["decisions"].__setitem__("Н5", "текст"), follow=False)
    probs = check_config(load_config(config_copy.root, check=False))
    assert any("Н5" in p_ and "не словник" in p_ for p_ in probs), probs


def test_review_b13_a_rewritten_file_is_later_than_the_one_it_replaced(tmp_path):
    """Огляд 25.11, № 3, № 13: the landmark file `redact` rewrites in place goes through _write_atomic — a new file
    gets FIXED_MTIME, every rewrite a second more (rsync and cp -u see a change of the same size), access time alike."""
    from dentalceph import deid as D
    from dentalceph.filetime import FIXED_MTIME

    f = tmp_path / "AB12CD34_ceph_landmarks.json"
    D._write_atomic(f, b"{}")
    assert f.stat().st_mtime == f.stat().st_atime == FIXED_MTIME
    D._write_atomic(f, b"[]")
    assert f.stat().st_mtime == f.stat().st_atime == FIXED_MTIME + 1



def test_review_b08_a_run_starting_meanwhile_does_not_remove_a_live_run_s_folder(tmp_path, monkeypatch):
    """Огляд 25.11, № 8: another run (a dry run beside this one) clears leftovers while this run reads its zip — the
    folder of this run is locked, so it stays and the case is imported."""
    from dentalceph import deid as D

    src = _zip_case(tmp_path)
    ids = tmp_path / "clinic" / "ids.csv"
    real, removed = D._safe_extract, []

    def extract_then_another_run_clears(z, out):
        real(z, out)
        removed.append(D.clear_unzip_leftovers(ids, log=lambda *_: None))

    monkeypatch.setattr(D, "_safe_extract", extract_then_another_run_clears)
    s = D.import_images(src, tmp_path / "dst", ids, log=lambda *_: None)
    assert removed == [0] and (s["imported"], s["errors"]) == (1, 0)


def test_review_b08_the_lock_gets_its_name_only_once_it_is_held(tmp_path, monkeypatch):
    """Огляд 25.11, № 8 (checking the fix): another run clears leftovers between the moment this run creates its lock
    file and the moment it takes ``flock`` — the file has no lock name yet, so the folder of this run stays."""
    import os
    import shutil

    from dentalceph import deid as D

    if D.fcntl is None:
        pytest.skip("flock — POSIX only")
    ids = tmp_path / "clinic" / "ids.csv"
    ids.parent.mkdir()
    real, removed = D.fcntl.flock, []

    def another_run_clears_first(fd, op):
        if not removed:
            removed.append(None)
            removed[0] = D.clear_unzip_leftovers(ids, log=lambda *_: None)
        return real(fd, op)

    monkeypatch.setattr(D.fcntl, "flock", another_run_clears_first)
    tmp, fd = D._new_unzip_folder(ids, [])
    try:
        assert removed == [0] and tmp.is_dir() and [p.name for p in tmp.iterdir()] == [D.UNZIP_LOCK]
    finally:
        os.close(fd)
        shutil.rmtree(tmp.parent)
