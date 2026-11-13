"""dental-seg G-55 (audit P1-02): the declared dentition stage - the list format and which declaration wins - and
prelabel leaving a scan declared mixed or primary without pre-labels."""

import pytest

from alignerseg.dentition import read_dentition_list, stage_of


def test_dentition_list_reads_excel_semicolons_and_extensions(tmp_path):
    p = tmp_path / "dentition.csv"
    p.write_text("﻿Name;Dentition\nDEMOAAAA_lower2.ply;Mixed\nDEMOBBBB_upper;primary\n;\n", encoding="utf-8")
    assert read_dentition_list(p) == {"DEMOAAAA_lower2": "mixed", "DEMOBBBB_upper": "primary"}
    p.write_text("name,dentition\nDEMOCCCC_lower,permanent\n", encoding="utf-8")
    assert read_dentition_list(p) == {"DEMOCCCC_lower": "permanent"}


@pytest.mark.parametrize("body, message", [
    ("name,dentition\nSECRETAA_lower,9 years\n", "row 2: the stage must be one of permanent, mixed, primary"),
    ("name,dentition\n,mixed\n", "row 2: no scan name"),
    ("name,dentition\nSECRETAA_lower,mixed\nSECRETAA_lower.ply,permanent\n", "row 3: the same scan"),
    ("scan,stage\nSECRETAA_lower,mixed\n", "columns 'name' and 'dentition'"),
    ("", "empty"),
])
def test_dentition_list_errors_give_the_row_never_the_name(tmp_path, body, message):
    p = tmp_path / "dentition.csv"
    p.write_text(body, encoding="utf-8")
    with pytest.raises(ValueError, match=message) as err:
        read_dentition_list(p)
    assert "SECRET" not in str(err.value)


def test_the_list_wins_for_the_scans_it_names():
    listed = {"DEMOAAAA_lower": "mixed"}
    assert stage_of("DEMOAAAA_lower", "permanent", listed) == "mixed"
    assert stage_of("DEMOBBBB_lower", "permanent", listed) == "permanent"
    assert stage_of("DEMOBBBB_lower", None, listed) is None
    with pytest.raises(ValueError, match="dentition must be one of"):
        stage_of("DEMOBBBB_lower", "adult")


def test_prelabel_leaves_a_declared_child_dentition_alone(tmp_path, jaws, monkeypatch):
    pytest.importorskip("torch")                  # alignerseg.infer imports torch
    import alignerseg.infer as infer
    from alignerseg.io import save_ply
    from alignerseg.prelabel import REFUSED, prelabel, read_summary

    class NoModel:
        def __init__(self, *args, **kwargs):
            pass

        def predict(self, *args, **kwargs):
            raise RuntimeError("the model ran")

    monkeypatch.setattr(infer, "Predictor", NoModel)
    monkeypatch.setattr(infer, "ModelChooser", lambda intra, base, names: intra)
    anon = tmp_path / "anon"
    for k, (jaw, _, F, _, Vs, _) in enumerate(jaws[:2]):
        save_ply(anon / f"TESTID0{k}_{jaw}.ply", Vs, F)
    pre = tmp_path / "pre"
    rows = prelabel(anon, tmp_path / "unused.pt", pre, device="cpu", render=False, log=lambda *a: None,
                    dentition_list={"TESTID00_lower": "mixed"})
    by = {r["name"]: r for r in rows}
    assert by["TESTID00_lower"]["error"].startswith(REFUSED + "declared mixed dentition")
    assert "the model ran" in by["TESTID01_upper"]["error"]        # not declared: on to the model, as before
    assert not list(pre.glob("TESTID00_lower*"))                   # no pre-label of the declared scan
    assert [r["name"] for r in read_summary(pre / "summary.csv")] == ["TESTID00_lower", "TESTID01_upper"]
    rows = prelabel(anon, tmp_path / "unused.pt", pre, device="cpu", render=False, log=lambda *a: None,
                    retry_errors=True, dentition="primary")        # --retry-errors looks at both again
    assert all(r["error"].startswith(REFUSED + "declared primary dentition") for r in rows) and len(rows) == 2


def test_a_bad_list_stops_prelabel_and_select_before_any_work(tmp_path, capsys):
    from alignerseg.cli import main

    bad = tmp_path / "dentition.csv"
    bad.write_text("name,dentition\nSECRETAA_lower,adult\n", encoding="utf-8")
    for argv in (["select", "--summary", str(tmp_path / "none.csv"), "--out", str(tmp_path / "sel"),
                  "--dentition-list", str(bad)],
                 ["prelabel", "--input", str(tmp_path), "--out", str(tmp_path / "pre"),
                  "--checkpoint", str(tmp_path / "none.pt"), "--dentition-list", str(bad)]):
        with pytest.raises(SystemExit) as stop:
            main(argv)
        assert stop.value.code == 2
        out = capsys.readouterr().out
        assert "row 2: the stage must be one of" in out and "SECRET" not in out
    assert not (tmp_path / "sel").exists() and not (tmp_path / "pre").exists()
