"""Repository guard: the pre-commit hook refuses data, weights and identifier tables."""
import importlib.util
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("guard", ROOT / "scripts" / "guard_private_files.py")
guard = importlib.util.module_from_spec(spec)
sys.modules["guard"] = guard
spec.loader.exec_module(guard)


def test_blocks_meshes_volumes_weights_and_archives():
    for p in (
        "packages/dental-seg/data/scan.stl",
        "anon/GLKFXILD_cbct.nii.gz",
        "export/IM0001.dcm",
        "packages/dental-seg/models/teeth3ds_v1.pt",
        "results_main_20261028.zip",
        "cache.npz",
    ):
        assert guard.check(p, read_header=False), p


def test_allows_small_fixtures_under_tests_data():
    assert guard.check("packages/dental-seg/tests/data/weld/chunk_ascii.stl", read_header=False) is None
    assert guard.check("packages/dental-ct/tests/data/phantom.nii.gz", read_header=False) is None


def test_blocks_identifier_tables_everywhere():
    for p in (
        "ids.csv",
        "clinic_private/ids.csv",
        "packages/dental-seg/tests/data/ids.csv",
        "scans_private.csv",
        "cbct_private.csv",
        "anonymize_mapping.csv",
        "test_patients.txt",
    ):
        assert guard.check(p, read_header=False), p


def test_blocks_raster_images_outside_fixtures_and_figures():
    for p in (
        "export/Ceph_0001.png",
        "packages/dental-ceph/scan.JPG",
        "shared/AB12CD34_ceph.png",
        "packages/dental-ceph/docs/ceph.tiff",
        "photo.jpeg",
        "film.bmp",
        "x.tif",
    ):
        assert guard.check(p, read_header=False), p
    assert guard.check("packages/dental-ceph/tests/data/synthetic.png", read_header=False) is None
    assert guard.check("packages/dental-seg/docs/img/synthetic_prediction.png", read_header=False) is None


def test_blocks_the_pending_copies_and_pair_tables():
    for p in (
        "clinic/ceph_pending/AB12CD34_ceph_landmarks.json",
        "clinic/ceph_pending/AB12CD34_ceph.png",
        "pairs.csv",
        "clinic/ceph_pairs.csv",
        "ceph_pairs_private.csv",
    ):
        assert guard.check(p, read_header=False), p
    assert guard.check("packages/dental-ceph/src/dentalceph/schema/redaction.schema.json", read_header=False) is None


def test_allows_code_and_docs():
    for p in ("packages/dental-ct/src/dentalct/fusion.py", "docs/architecture.md", "configs/model.yaml"):
        assert guard.check(p, read_header=False) is None, p


def test_csv_header_naming_a_person_is_blocked(tmp_path):
    bad = tmp_path / "patients.csv"
    bad.write_text("anon_id,patient_name,birth_date\nA1,X,2000-01-01\n", encoding="utf-8")
    assert guard.check(str(bad))
    good = tmp_path / "metrics.csv"
    good.write_text("scan,miou,teeth_correct\nA1,0.91,14\n", encoding="utf-8")
    assert guard.check(str(good)) is None


def test_main_exit_codes(tmp_path, capsys):
    ok = tmp_path / "notes.md"
    ok.write_text("x", encoding="utf-8")
    assert guard.main([str(ok)]) == 0
    assert guard.main([str(ok), "weights.pt"]) == 1
    assert "BLOCKED" in capsys.readouterr().err
