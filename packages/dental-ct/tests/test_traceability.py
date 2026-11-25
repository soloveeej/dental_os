"""Dental-ct audit of 17.11.2026, P2-05: the table requirement -> test -> state in the repository is the one the files
give now (`scripts/traceability.py`), so it cannot go stale; its shares are counted over the whole catalogue."""
from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _script():
    spec = importlib.util.spec_from_file_location("traceability", ROOT / "scripts" / "traceability.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_the_traceability_table_is_the_one_the_files_give():
    T = _script()
    rows, shares = T.table()
    committed = (ROOT / "docs" / "ct-analysis" / "traceability-state.csv").read_text(encoding="utf-8")
    assert committed == T.render(rows), "the table is stale: python scripts/traceability.py"
    # the catalogue as the audit counted it: 171 requirements of v1, 129 breakages, 36 hazards
    assert [shares[k][3] for k in ("requirements v1", "breakages", "hazards")] == [171, 129, 36]
    assert {r["state"] for r in rows} <= {"test", "test_file", "code", "none"}
    named = [r for r in rows if r["state"] in ("test", "test_file")]
    assert named and all("::" in p for r in named for p in r["tests"].split("; "))


def test_what_the_script_finds_on_a_tree_of_its_own(tmp_path, monkeypatch):
    """Review of stage 6, M2 (its mutant T1): on a small tree whose answer is known - an ID named in a test function
    is ``test``, one named only in a test file's docstring or helper ``test_file``, one named only in the code
    ``code``, one named nowhere ``none``; requirements, breakages and hazards alike.  Its IDs are none of the real
    catalogue's, so naming them here claims nothing."""
    T = _script()
    spec = tmp_path / "docs" / "ct-analysis"
    spec.mkdir(parents=True)
    (spec / "phase2-requirements.csv").write_text(
        "id,group,title,text,release,acceptance,verify,hazards,rows,source\n" + "".join(
            f"R-ABC-0{i},g,t{i},x,v1,a,v,,,s\n" for i in (1, 2, 3, 5)), encoding="utf-8")
    (spec / "phase3-requirements-delta.csv").write_text(
        "id,change,group,title,text,release,acceptance,verify,hazards\nR-ABC-04,new,g,t4,x,v1,a,v,\n",
        encoding="utf-8")
    (spec / "phase3-breakage-tests.csv").write_text(
        "id,hazards,requirements,safeguard,mutation,must_fail,level\nBT-901,,,s1,m,f,l\nBT-902,,,s2,m,f,l\n",
        encoding="utf-8")
    (spec / "phase3-hazards.csv").write_text("id,hazard\nH97,h1\nH98,h2\nH99,h3\n", encoding="utf-8")
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_x.py").write_text(
        '"""Module docstring: R-ABC-02, H98."""\n\n\ndef _helper():\n    return "R-ABC-03"\n\n\n'
        'def test_one():\n    def inner():\n        return "H97"\n    assert "R-ABC-01" and "BT-901" and inner()\n',
        encoding="utf-8")
    (tmp_path / "src" / "dentalct").mkdir(parents=True)
    (tmp_path / "src" / "dentalct" / "x.py").write_text("# BT-902, R-ABC-04\n", encoding="utf-8")
    (tmp_path / "scripts").mkdir()
    monkeypatch.setattr(T, "ROOT", tmp_path)
    monkeypatch.setattr(T, "SPEC", spec)
    rows, shares = T.table()
    states = {r["id"]: r["state"] for r in rows}
    assert states == {"R-ABC-01": "test", "R-ABC-02": "test_file", "R-ABC-03": "test_file", "R-ABC-04": "code",
                      "R-ABC-05": "none", "BT-901": "test", "BT-902": "code", "H97": "test", "H98": "test_file",
                      "H99": "none"}
    assert shares == {"requirements v1": (1, 2, 1, 5), "breakages": (1, 0, 1, 2), "hazards": (1, 1, 0, 3)}
    by = {r["id"]: r for r in rows}
    assert by["H97"]["tests"] == "tests/test_x.py::inner" and by["R-ABC-02"]["tests"] == "tests/test_x.py::<module>"
