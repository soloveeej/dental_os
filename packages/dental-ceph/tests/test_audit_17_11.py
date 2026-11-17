"""Аудит 17.11.2026 (нотатки Проєкту claude/audit-dental-ceph-2026-11-17*.md): тести з поля «Критерій приймання»
знахідок і рішень лікаря 18.11 (РЛ-1 — а, РЛ-2 — а, РЛ-3 — а)."""

import copy
import json
from pathlib import Path

import jsonschema
import numpy as np
import pytest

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
