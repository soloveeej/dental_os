"""The commands: what they write, how they refuse."""
import csv
import json

import pytest

from dentalface import cli, deid, register, scan, synthetic
from test_mesh import grid


def run(capsys, *argv):
    code = cli.main(list(argv))
    out = capsys.readouterr()
    return code, out.out, out.err


def test_the_whole_way_by_commands(tmp_path, capsys):
    root = tmp_path / "head"
    assert run(capsys, "phantom", str(root), "--seed", "2")[0] == 0
    out = tmp_path / "import"
    code, text, _ = run(capsys, "import", str(root / "raw" / "retractor.obj"), "--state", "retractor", "--source",
                        "face_scanner", "--case-id", "SYNTHFC1", "--study-id", "face-retractor", "--synthetic",
                        "--out", str(out))
    assert code == 0 and json.loads(text)["scale"] == "unverified"
    assert scan.load(out)[0]["surface"]["sha256"] == scan.load(root / "retractor")[0]["surface"]["sha256"]
    code, text, _ = run(capsys, "register-teeth", str(out), "--scan", str(root / "teeth_upper.ply"), "--pairs",
                        str(root / "pairs_teeth.json"), "--out", str(out))
    assert code == 0 and json.loads(text)["registered"] is True
    assert json.loads((out / register.TEETH_FILE).read_text())["kind"] == "face_to_scan"
    code, text, _ = run(capsys, "register-states", str(root / "rest"), str(out), "--region", str(root / "region.json"),
                        "--pairs", str(root / "pairs_rest.json"), "--out", str(root / "rest"))
    assert code == 0 and json.loads((root / "rest" / register.STATES_FILE).read_text())["kind"] == "face_to_face"
    code, text, _ = run(capsys, "check-config")
    assert code == 0 and json.loads(text)["regions"] == ["forehead_glabella"]


def test_a_refusal_is_one_line_with_its_code_and_no_path(tmp_path, capsys):
    raw = tmp_path / "patch.obj"
    raw.write_bytes(synthetic._obj(*grid()))
    code, out, err = run(capsys, "import", str(raw), "--state", "rest", "--source", "phone", "--case-id", "bad",
                         "--study-id", "face-1", "--synthetic", "--out", str(tmp_path / "o"))
    assert (code, out, err) == (2, "", "refused: case_id\n")
    code, out, err = run(capsys, "import", str(tmp_path / "missing.obj"), "--state", "rest", "--source", "phone",
                         "--case-id", "SYNTHFC1", "--study-id", "face-1", "--synthetic", "--out", str(tmp_path / "o"))
    assert (code, err) == (2, "refused: file_not_read\n") and str(tmp_path) not in err
    assert not (tmp_path / "o").exists()
    code, out, err = run(capsys, "register-teeth", str(tmp_path), "--scan", str(raw), "--already-aligned", "--out",
                         str(tmp_path / "o"))
    assert (code, err) == (2, "refused: not_an_import_folder\n")


def test_the_state_has_no_default(tmp_path, capsys):
    raw = tmp_path / "patch.obj"
    raw.write_bytes(synthetic._obj(*grid()))
    try:
        cli.main(["import", str(raw), "--source", "phone", "--case-id", "SYNTHFC1", "--study-id", "face-1",
                  "--synthetic", "--out", str(tmp_path / "o")])
    except SystemExit as e:
        assert e.code == 2
    else:
        raise AssertionError("an import without a state was taken")
    assert "--state" in capsys.readouterr().err


# ----------------------------------------------------------------------- the two paths of the import (review R4-06)
def _patch(tmp_path):
    raw = tmp_path / "export" / "patch.obj"
    raw.parent.mkdir()
    raw.write_bytes(synthetic._obj(*grid()))
    return raw


def test_a_scan_that_is_not_synthetic_is_registered_or_refused(tmp_path, capsys):
    """An id typed by hand is the synthetic path's alone: without `--synthetic` the import asks for the ID table."""
    raw = _patch(tmp_path)
    code, out, err = run(capsys, "import", str(raw), "--state", "rest", "--source", "phone", "--case-id", "SYNTHFC1",
                         "--study-id", "face-1", "--out", str(tmp_path / "o"))
    assert (code, out, err) == (2, "", "refused: ids_required\n") and not (tmp_path / "o").exists()


@pytest.mark.parametrize("extra", [
    ["--synthetic"], ["--case-id", "SYNTHFC1"], ["--study-id", "face-1"], ["--days-from-anchor", "3"]])
def test_the_two_paths_of_the_import_are_never_mixed(tmp_path, capsys, extra):
    raw, ids = _patch(tmp_path), tmp_path / "clinic" / "ids.csv"
    code, out, err = run(capsys, "import", str(raw), "--state", "rest", "--source", "phone", "--ids", str(ids),
                         "--case", "synthetic case", "--out", str(tmp_path / "o"), *extra)
    assert (code, out, err) == (2, "", "refused: arguments\n")
    assert not ids.exists() and not (tmp_path / "o").exists()
    for clinic in (["--case", "synthetic case"], ["--date", "2090-01-01"], ["--private", str(tmp_path / "p.csv")]):
        code, out, err = run(capsys, "import", str(raw), "--state", "rest", "--source", "phone", "--synthetic",
                             "--case-id", "SYNTHFC1", "--study-id", "face-1", "--out", str(tmp_path / "o"), *clinic)
        assert (code, out, err) == (2, "", "refused: arguments\n") and not (tmp_path / "o").exists()
    code, _, err = run(capsys, "import", str(raw), "--state", "rest", "--source", "phone", "--ids", str(ids),
                       "--out", str(tmp_path / "o"))
    assert (code, err) == (2, "refused: arguments\n")          # the table without the case's name


def test_the_clinics_path_by_the_command(tmp_path, capsys):
    """`--ids`: the scan takes its ID and tag from the table, lands in OUT/<ID>_<tag>/ and the answer names neither
    the case, the day nor a path of the machine."""
    raw, ids, out = _patch(tmp_path), tmp_path / "clinic" / "ids.csv", tmp_path / "faces"
    code, text, err = run(capsys, "import", str(raw), "--state", "rest", "--source", "face_scanner", "--ids", str(ids),
                          "--case", "Synthetic Case 7", "--date", "2020-03-04", "--out", str(out))
    assert code == 0 and err == ""
    answer = json.loads(text)
    assert answer["new_id"] is True and answer["already_imported"] is False and answer["days_from_anchor"] == 0
    assert answer["scale"] == "unverified" and answer["written"] == [scan.DOCUMENT_FILE, scan.SURFACE_FILE]
    doc, _ = scan.load(out / answer["folder"])
    assert answer["folder"] == f"{doc['case_id']}_face" and doc["study_id"] == "face" and doc["synthetic"] is False
    assert doc["days_from_anchor"] == 0
    for word in ("Synthetic Case 7", "2020-03-04", "20200304", str(tmp_path), "patch"):
        assert word not in text and word not in json.dumps(doc)
    with open(ids, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    assert [(r["jaw"], r["case"]) for r in rows] == [("anchor", ""), ("face", "Synthetic Case 7")]
    # the same file again: said, nothing written twice
    code, text, _ = run(capsys, "import", str(raw), "--state", "rest", "--source", "face_scanner", "--ids", str(ids),
                        "--case", "Synthetic Case 7", "--date", "2020-03-04", "--out", str(out))
    again = json.loads(text)
    assert code == 0 and again["already_imported"] is True and again["folder"] == answer["folder"]
    assert "written" not in again and again["days_from_anchor"] == 0


def test_a_scan_of_another_case_and_a_second_run_with_other_words_by_the_command(tmp_path, capsys):
    """The refusals of a scan the tables hold already reach the person: the code, then the package's own words -
    the earlier import by its ID and tag, no case name, no path, no file name."""
    raw, ids, out = _patch(tmp_path), tmp_path / "clinic" / "ids.csv", tmp_path / "faces"

    def again(case, state="rest"):
        return run(capsys, "import", str(raw), "--state", state, "--source", "face_scanner", "--ids", str(ids),
                   "--case", case, "--date", "2020-03-04", "--out", str(out))

    code, text, _ = again("Synthetic Case 7")
    folder = json.loads(text)["folder"]
    before = {p: p.read_bytes() for p in sorted(tmp_path.rglob("*")) if p.is_file()}
    for case, state, refusal in (("Synthetic Case 8", "rest", "scan_of_another_case"),
                                 ("Synthetic Case 7", "smile", "imported_differently")):
        code, text, err = again(case, state)
        lines = err.splitlines()
        assert (code, text, lines[0], len(lines)) == (2, "", f"refused: {refusal}", 2) and f"({folder})" in lines[1]
        for word in ("Synthetic Case", "2020", str(tmp_path), "patch"):
            assert word not in err
    assert {p: p.read_bytes() for p in sorted(tmp_path.rglob("*")) if p.is_file()} == before


def test_a_refusal_over_the_table_says_what_to_do_and_names_no_file(tmp_path, capsys):
    raw, ids = _patch(tmp_path), tmp_path / "clinic" / "ids.csv"
    ids.parent.mkdir()
    (ids.parent / "ids.csv.lock").write_text("another run\n", encoding="utf-8")
    code, out, err = run(capsys, "import", str(raw), "--state", "rest", "--source", "phone", "--ids", str(ids),
                         "--case", "synthetic case", "--out", str(tmp_path / "o"))
    lines = err.splitlines()
    assert code == 2 and out == "" and lines[0] == "refused: table_locked" and len(lines) == 2
    assert "ids.csv.lock" in lines[1] and str(tmp_path) not in err and "synthetic case" not in err
    (ids.parent / "ids.csv.lock").unlink()
    code, out, err = run(capsys, "import", str(raw), "--state", "rest", "--source", "phone", "--ids", str(ids),
                         "--case", "synthetic case", "--date", "04.03.2020", "--out", str(tmp_path / "o"))
    assert (code, out, err) == (2, "", "refused: date\n")       # a refusal of an argument: its code alone
    assert not ids.exists() and not (tmp_path / "o").exists()


def test_no_warning_of_a_library_reaches_the_screen(tmp_path, capsys, monkeypatch):
    """The re-check's probe: picked pairs with huge coordinates made numpy warn of an overflow - a line with the path
    of the package's source before the refusal. Such numbers are refused where they are read; a numeric warning
    nobody provided for ends the command as an unforeseen error, nothing written; any other warning is dropped."""
    import warnings
    root = tmp_path / "head"
    assert run(capsys, "phantom", str(root), "--seed", "2")[0] == 0
    pairs = json.loads((root / "pairs_teeth.json").read_text())
    for p in pairs["pairs"]:
        p["moving"] = [x * 1e200 for x in p["moving"]]
    huge = tmp_path / "huge.json"
    huge.write_text(json.dumps(pairs))
    with warnings.catch_warnings():
        warnings.simplefilter("default")                     # as a command started from a shell would have it
        code, out, err = run(capsys, "register-teeth", str(root / "retractor"), "--scan", str(root / "teeth_upper.ply"),
                             "--pairs", str(huge), "--out", str(tmp_path / "o"))
    assert (code, out, err) == (2, "", "refused: pairs_file\n") and not (tmp_path / "o").exists()

    def warns(*a, **k):
        warnings.warn(f"overflow at {tmp_path}", RuntimeWarning)
        return 0

    def tells(*a, **k):
        warnings.warn(f"deprecated at {tmp_path}", DeprecationWarning)
        print("{}")
        return 0

    for body, expected in ((warns, (1, "", "failed: internal_error\n")), (tells, (0, "{}\n", ""))):
        monkeypatch.setattr(cli, "_check_config", body)
        with warnings.catch_warnings(record=True) as shown:  # what would be printed, were nobody to catch it
            warnings.simplefilter("always")
            assert run(capsys, "check-config") == expected
        assert shown == []


def test_nothing_unforeseen_prints_a_traceback(tmp_path, capsys, monkeypatch):
    """The review's R4-14: an error the package did not foresee ends with one line and status 1 - no traceback, no
    path of the machine."""
    raw = _patch(tmp_path)

    def broken(*a, **k):
        raise RuntimeError(f"something at {tmp_path}")

    monkeypatch.setattr(scan, "import_scan", broken)
    code, out, err = run(capsys, "import", str(raw), "--state", "rest", "--source", "phone", "--synthetic",
                         "--case-id", "SYNTHFC1", "--study-id", "face-1", "--out", str(tmp_path / "o"))
    assert (code, out, err) == (1, "", "failed: internal_error\n")


@pytest.mark.parametrize("line", ["f 1 2 99999999999999999999999", "f 1 2 -99999999999999999999999"])
def test_an_index_too_long_for_any_mesh_is_refused_like_any_other(tmp_path, capsys, line):
    raw = tmp_path / "long.obj"
    raw.write_text("v 0 0 0\nv 1 0 0\nv 0 1 0\n" + line + "\n", encoding="ascii")
    code, out, err = run(capsys, "import", str(raw), "--state", "rest", "--source", "phone", "--synthetic",
                         "--case-id", "SYNTHFC1", "--study-id", "face-1", "--out", str(tmp_path / "o"))
    assert (code, out, err) == (2, "", "refused: obj_numbers\n")


def test_the_table_codes_are_the_modules_own(tmp_path):
    """Every code whose message the command prints is raised with words of the module's own - never with a text
    taken from a file or an argument (an import's own label `<ID>_<tag>` is the one thing of a table a message may
    name, and only in the package's own form of the two: tests/test_deid.py)."""
    assert set(deid.TABLE_CODES) <= {"anchor_table", "anchor_race", "table_locked", "table_header",
                                     "case_with_several_ids", "private_inside_dst", "file_inside_dst",
                                     "date_far_from_anchor", "date_in_future", "too_many_scans",
                                     "scan_of_another_case", "tables_disagree", "scan_not_in_folder",
                                     "imported_differently", "table_encoding", "out_not_a_folder", "folder_exists",
                                     "not_written"}
