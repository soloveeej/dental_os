"""The commands: what they write, how they refuse."""
import json

from dentalface import cli, register, scan, synthetic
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
                         "--study-id", "face-1", "--out", str(tmp_path / "o"))
    assert (code, out, err) == (2, "", "refused: case_id\n")
    code, out, err = run(capsys, "import", str(tmp_path / "missing.obj"), "--state", "rest", "--source", "phone",
                         "--case-id", "SYNTHFC1", "--study-id", "face-1", "--out", str(tmp_path / "o"))
    assert (code, err) == (2, "refused: file_not_read\n") and str(tmp_path) not in err
    assert not (tmp_path / "o").exists()
    code, out, err = run(capsys, "register-teeth", str(tmp_path), "--scan", str(raw), "--already-aligned", "--out",
                         str(tmp_path / "o"))
    assert (code, err) == (2, "refused: not_an_import_folder\n")


def test_the_state_has_no_default(tmp_path, capsys):
    raw = tmp_path / "patch.obj"
    raw.write_bytes(synthetic._obj(*grid()))
    try:
        cli.main(["import", str(raw), "--source", "phone", "--case-id", "SYNTHFC1", "--study-id", "face-1", "--out",
                  str(tmp_path / "o")])
    except SystemExit as e:
        assert e.code == 2
    else:
        raise AssertionError("an import without a state was taken")
    assert "--state" in capsys.readouterr().err
