"""Frozen test manifest: build, verify, detect changes, cross-check tables
(photoanalysis.evaluation.manifest and the `manifest` CLI commands)."""
import json
import sys
from pathlib import Path

import pytest

try:
    import photoanalysis  # noqa: F401
except ModuleNotFoundError:  # source checkout without installation
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from photoanalysis.evaluation import cli
from photoanalysis.evaluation import io as E
from photoanalysis.evaluation import manifest as MF


@pytest.fixture()
def frozen(tmp_path):
    root = tmp_path / "frozen"
    for pid in ("P001", "P002"):
        for img in ("img_01", "img_02"):
            (root / pid).mkdir(parents=True, exist_ok=True)
            (root / pid / f"{img}.jpg").write_bytes(f"{pid}-{img}".encode())
    (root / "P001" / "notes.txt").write_text("not an image")
    manifest_path = tmp_path / "manifest.json"
    MF.write_manifest(MF.build_manifest(MF.scan_entries(root), root, description="unit test"), manifest_path)
    return root, manifest_path


def test_build_and_verify(frozen):
    root, manifest_path = frozen
    m = MF.load_manifest(manifest_path)
    assert m["n_files"] == 4 and m["n_patients"] == 2 and m["format"] == MF.FORMAT
    assert [f["path"] for f in m["files"]] == ["P001/img_01.jpg", "P001/img_02.jpg", "P002/img_01.jpg", "P002/img_02.jpg"]
    assert m["files"][0]["patient_id"] == "P001" and m["files"][0]["image_id"] == "img_01"
    assert len(m["files"][0]["sha256"]) == 64
    assert MF.verify_manifest(manifest_path, root) == []
    lines = manifest_path.read_text(encoding="utf-8").splitlines()
    assert sum('"path"' in line for line in lines) == 4  # one file entry per line (readable git diffs)


def test_verify_detects_a_changed_file(frozen):
    root, manifest_path = frozen
    (root / "P002" / "img_01.jpg").write_bytes(b"P002-img_0X")  # same size, other content
    problems = MF.verify_manifest(manifest_path, root)
    assert len(problems) == 1 and problems[0].startswith("P002/img_01.jpg: changed (sha256")
    (root / "P002" / "img_02.jpg").write_bytes(b"longer content")
    assert any("P002/img_02.jpg: changed (size" in p for p in MF.verify_manifest(manifest_path, root))


def test_verify_detects_missing_extra_and_hand_edits(frozen):
    root, manifest_path = frozen
    (root / "P001" / "img_02.jpg").unlink()
    (root / "P002" / "img_03.png").write_bytes(b"new")
    assert MF.verify_manifest(manifest_path, root) == ["P001/img_02.jpg: missing"]
    assert "P002/img_03.png: present under the data root but not in the manifest" in \
        MF.verify_manifest(manifest_path, root, check_extra=True)
    m = json.loads(manifest_path.read_text(encoding="utf-8"))
    m["files"][0]["sha256"] = "0" * 64
    manifest_path.write_text(json.dumps(m), encoding="utf-8")
    problems = MF.verify_manifest(manifest_path, root)
    assert any("fingerprint does not match" in p for p in problems)
    assert any(p.startswith("P001/img_01.jpg: changed") for p in problems)


def test_duplicate_content_across_patients_and_bad_paths(tmp_path):
    root = tmp_path / "d"
    for pid in ("A", "B"):
        (root / pid).mkdir(parents=True)
        (root / pid / "x.jpg").write_bytes(b"same bytes")
    mp = tmp_path / "m.json"
    MF.write_manifest(MF.build_manifest(MF.scan_entries(root), root), mp)
    assert any("identical image content" in p for p in MF.verify_manifest(mp, root))
    with pytest.raises(MF.ManifestError):
        MF.build_manifest(["../escape.jpg"], root)
    with pytest.raises(MF.ManifestError, match="already listed"):
        MF.build_manifest([{"path": "A/x.jpg", "patient_id": "A", "image_id": "x"},
                           {"path": "B/x.jpg", "patient_id": "A", "image_id": "x"}], root)
    assert MF.verify_manifest(tmp_path / "missing.json", root)[0].startswith("cannot read manifest")


def test_build_from_index_with_explicit_ids(tmp_path):
    root = tmp_path / "flat"
    root.mkdir()
    (root / "a.jpg").write_bytes(b"a")
    index = tmp_path / "index.csv"
    index.write_text("path,patient_id,image_id\na.jpg,P9,front\n", encoding="utf-8")
    m = MF.build_manifest(MF.read_index(index), root)
    assert m["files"][0]["patient_id"] == "P9" and m["files"][0]["image_id"] == "front"


def test_cross_check_tables(frozen):
    root, manifest_path = frozen
    status = MF.verification_status(manifest_path, root)
    assert status["verified"] and ("P001", "img_01") in status["entries"]
    cls = E.table_from_records("classification", [
        dict(patient_id="P001", image_id="img_01", task="rotation", y_true="0", y_pred="0", split="test"),
        dict(patient_id="P001", image_id="img_09", task="rotation", y_true="0", y_pred="0", split="test"),
        dict(patient_id="P777", image_id="img_01", task="rotation", y_true="0", y_pred="0", split="val"),
    ])
    dec = E.table_from_records("decisions", [dict(patient_id="P003", key="smile.arc", confidence=1, correct=1, split="test")])
    problems = MF.cross_check_tables(status["entries"], {"classification": cls, "decisions": dec})
    assert problems == ["classification: 1 test image(s) not in the manifest (e.g. P001/img_09)",
                        "decisions: 1 test patient(s) not in the manifest (e.g. P003)"]


def test_manifest_cli(frozen, tmp_path, capsys):
    root, _ = frozen
    out = tmp_path / "cli_manifest.json"
    assert cli.main(["manifest", "build", "--data-root", str(root), "--out", str(out)]) == 0
    assert cli.main(["manifest", "verify", "--manifest", str(out), "--data-root", str(root)]) == 0
    (root / "P001" / "img_01.jpg").write_bytes(b"tampered!")
    assert cli.main(["manifest", "verify", "--manifest", str(out), "--data-root", str(root)]) == 1
    assert "P001/img_01.jpg: changed" in capsys.readouterr().out
    assert cli.main(["manifest", "build", "--data-root", str(tmp_path / "nowhere"), "--out", str(out)]) == 2
    assert cli.main(["manifest"]) == 2  # usage error
