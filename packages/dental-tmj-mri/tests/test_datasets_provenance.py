"""Content hashes instead of DVC, with the conditions of 2026-11-01 (item 2). SYNTHETIC data only.

1. The data card records the source (archive, date, its checksum) and the importer commit.
2. Re-importing the same source gives the same file checksums and the same split.
3. The salt of the refs is kept apart from the data that a DUA may require to delete.
4. Every model records the dataset hash.
Plus the fixes of the second independent review (2026-11-01).
"""

from __future__ import annotations

import csv
import datetime as dt
import gzip
import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
import yaml

from test_datasets import (_dicom_cohort, _dicom_manifest, _image2d_cohort, _image2d_manifest, _manifest,
                           _nifti_cohort, _png, _prov, _slab, _write_manifest)
from tmjmri.datasets import keys as K
from tmjmri.datasets import labels as LB
from tmjmri.datasets.imageio import load_nifti, save_nifti, voxel_to_patient
from tmjmri.datasets.importer import ImportBlocked, import_dataset
from tmjmri.deid import face as F
from tmjmri.datasets.integrity import DatasetIntegrityError, dataset_reference, verify_dataset, verify_model_card
from tmjmri.schemas import validation_errors

needs_dcm2niix = pytest.mark.skipif(shutil.which("dcm2niix") is None, reason="dcm2niix not installed")
needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="git not installed")
PKG = Path(__file__).resolve().parents[1] / "src" / "tmjmri"


def _nifti_manifest(tmp_path: Path, dataset_id: str, **changes) -> Path:
    data = _manifest("template_nifti_masks", id=dataset_id, status="unverified_layout")
    data.update(changes)
    return _write_manifest(tmp_path, data)


def _twice(tmp_path: Path, manifest: Path, src: Path, **kw):
    first = import_dataset(manifest, src, tmp_path / "first", **_prov(tmp_path, src),
                           now=dt.datetime(2026, 11, 1, 9, 0, tzinfo=dt.timezone.utc), **kw)
    second = import_dataset(manifest, src, tmp_path / "second", **_prov(tmp_path, src),
                            now=dt.datetime(2026, 11, 2, 17, 31, 7, tzinfo=dt.timezone.utc), **kw)
    return first, second


def _all_bytes(folder: Path):
    """Every file's content, gzip members decompressed (a salt would be visible there)."""
    for p in folder.rglob("*"):
        if p.is_file():
            raw = p.read_bytes()
            yield gzip.decompress(raw) if p.name.endswith(".gz") else raw


# ------------------------------------------------------------------ condition 2: same checksums, same split
@pytest.mark.parametrize("kind", ["image_2d", "nifti_with_masks"])
def test_reimport_gives_the_same_file_checksums_and_split(tmp_path, kind):
    src = tmp_path / "src"
    if kind == "image_2d":
        _image2d_cohort(src)
        manifest = _image2d_manifest(tmp_path, "repro_2d")
    else:
        _nifti_cohort(src)
        manifest = _nifti_manifest(tmp_path, "repro_nifti")
    first, second = _twice(tmp_path, manifest, src)          # another day, another output folder
    a, b = first.out_dir, second.out_dir
    assert (a / "files.sha256").read_bytes() == (b / "files.sha256").read_bytes()
    assert (a / "splits.json").read_bytes() == (b / "splits.json").read_bytes()
    assert (a / "provenance.json").read_bytes() == (b / "provenance.json").read_bytes()
    assert first.card["import"]["outputs_sha256"] == second.card["import"]["outputs_sha256"]
    assert first.card["import"]["date"] != second.card["import"]["date"]
    listed = {line.split("  ", 1)[1] for line in (a / "files.sha256").read_text().splitlines()}
    assert {"items.jsonl", "labels.jsonl", "splits.json", "provenance.json"} <= listed
    assert not listed & {"data_card.json", "data_card.md", "files.sha256", "qa/sample_sheet.png"}
    assert verify_dataset(a)["dataset_sha256"] == first.card["import"]["outputs_sha256"]


@needs_dcm2niix
def test_dicom_reimport_gives_the_same_file_checksums_and_split(tmp_path):
    src = tmp_path / "src"
    _dicom_cohort(src)
    first, second = _twice(tmp_path, _dicom_manifest(tmp_path), src)
    assert (first.out_dir / "files.sha256").read_bytes() == (second.out_dir / "files.sha256").read_bytes()
    assert (first.out_dir / "splits.json").read_bytes() == (second.out_dir / "splits.json").read_bytes()
    assert "generated_at" not in json.loads((first.out_dir / "inventory.json").read_text())
    assert first.card["gate_stage1"]["met"], first.card["gate_stage1"]
    assert first.card["import"]["software"]["environment"]["dcm2niix"]


def test_hashes_are_taken_over_content_not_compressed_bytes(tmp_path):
    src = tmp_path / "src"
    _nifti_cohort(src)
    res = import_dataset(_nifti_manifest(tmp_path, "content"), src, tmp_path / "out", **_prov(tmp_path, src))
    nii = next((res.out_dir / "images").rglob("*.nii.gz"))
    raw = gzip.decompress(nii.read_bytes())
    nii.write_bytes(gzip.compress(raw, compresslevel=1, mtime=12345))    # another zlib, same content
    assert verify_dataset(res.out_dir)["dataset_sha256"] == res.card["import"]["outputs_sha256"]


# ------------------------------------------------------------------ condition 3: salt apart from the data
def test_salt_lives_in_the_key_store_apart_from_the_data(tmp_path):
    src = tmp_path / "src"
    _nifti_cohort(src)
    keys = tmp_path / "keys"
    res = import_dataset(_nifti_manifest(tmp_path, "keyed"), src, tmp_path / "out", key_dir=keys)
    assert res.key_file == keys / "keyed.salt" and res.key_file.exists()
    assert stat.S_IMODE(os.stat(res.key_file).st_mode) == 0o600 and stat.S_IMODE(os.stat(keys).st_mode) == 0o700
    salt = res.key_file.read_text().strip()
    for folder in (res.out_dir, res.private_dir):                      # neither copy holds the salt
        assert not [p for p in folder.rglob("*") if "salt" in p.name]
        assert all(salt.encode() not in blob for blob in _all_bytes(folder))
    # the local-only folder is private too
    assert stat.S_IMODE(os.stat(res.private_dir).st_mode) == 0o700
    assert stat.S_IMODE(os.stat(res.private_dir / "map.csv").st_mode) == 0o600
    # deleting the data (DUA) keeps the key: a re-import gives the same refs
    shutil.rmtree(res.out_dir)
    shutil.rmtree(res.private_dir)
    again = import_dataset(_nifti_manifest(tmp_path, "keyed"), src, tmp_path / "out", key_dir=keys)
    assert again.key_file.read_text().strip() == salt
    # a key store inside a data folder, or holding the data, is refused
    for inside in (tmp_path / "out2" / "keys", src / "keys"):
        with pytest.raises(ImportBlocked, match="key store"):
            import_dataset(_nifti_manifest(tmp_path, "keyed_inside"), src, tmp_path / "out2", key_dir=inside)
    with pytest.raises(ImportBlocked, match="key store"):
        import_dataset(_nifti_manifest(tmp_path, "keyed_outer"), src, keys / "out", key_dir=keys)


def test_key_store_refuses_links_shared_folders_and_the_code_repository(tmp_path, monkeypatch):
    src = tmp_path / "src"
    _nifti_cohort(src)
    shared = tmp_path / "shared"
    shared.mkdir(mode=0o755)
    shared.chmod(0o755)
    with pytest.raises(ImportBlocked, match="private folder"):
        import_dataset(_nifti_manifest(tmp_path, "k_shared"), src, tmp_path / "o1", key_dir=shared)
    keys = tmp_path / "keys"
    import_dataset(_nifti_manifest(tmp_path, "k_link"), src, tmp_path / "o2", key_dir=keys)
    old = tmp_path / "old_salt.txt"
    old.write_text("ab" * 16 + "\n")
    (keys / "k_link.salt").unlink()
    (keys / "k_link.salt").symlink_to(old)                             # e.g. an old .private/salt.txt
    with pytest.raises(ImportBlocked, match="link"):
        import_dataset(_nifti_manifest(tmp_path, "k_link"), src, tmp_path / "o3", key_dir=keys)
    (keys / "k_link.salt").unlink()
    (keys / "k_link.salt").write_text("ab" * 16 + "\n")
    (keys / "k_link.salt").chmod(0o644)
    with pytest.raises(ImportBlocked, match="chmod 600"):
        import_dataset(_nifti_manifest(tmp_path, "k_link"), src, tmp_path / "o4", key_dir=keys)
    monkeypatch.setattr(K, "_code_repository", lambda: tmp_path / "repo")
    with pytest.raises(ImportBlocked, match="code repository"):
        import_dataset(_nifti_manifest(tmp_path, "k_repo"), src, tmp_path / "o5", key_dir=tmp_path / "repo" / "keys")


# ------------------------------------------------------------------ condition 1: source and importer commit
def test_gate_needs_the_source_archive_date_and_a_clean_importer_commit(tmp_path):
    src = tmp_path / "src"
    _nifti_cohort(src)
    bare = import_dataset(_nifti_manifest(tmp_path, "prov_bare"), src, tmp_path / "o1").card
    assert {"source_archive_not_recorded", "importer_commit_unknown"} <= set(bare["gate_stage1"]["reasons"])
    assert bare["import"]["received"] is None and bare["import"]["received_archives"] == []
    prov = _prov(tmp_path, src)
    dirty = import_dataset(_nifti_manifest(tmp_path, "prov_dirty"), src, tmp_path / "o2",
                           **{**prov, "git_dirty": True}).card
    assert dirty["gate_stage1"]["reasons"] == ["importer_uncommitted_changes"]
    card = import_dataset(_nifti_manifest(tmp_path, "prov_full"), src, tmp_path / "o3", **prov).card
    assert card["gate_stage1"]["met"], card["gate_stage1"]
    arc = prov["archives"][0]
    assert card["import"]["received"] == "2026-11-01"
    assert card["import"]["received_archives"] == [{"label": "received_1", "sha256": hashlib.sha256(arc.read_bytes()).hexdigest(),
                                                    "bytes": arc.stat().st_size, "kind": "zip", "declared_name": None}]
    assert card["import"]["source_coverage"] == {"files": 8, "covered": 8}
    sw = card["import"]["software"]
    assert (sw["git_sha"], sw["git_dirty"]) == ("a" * 40, False) and len(sw["package_sha256"]) == 64
    assert not validation_errors("data_card", card)
    md = (tmp_path / "o3" / "prov_full" / "data_card.md").read_text(encoding="utf-8")
    assert "a" * 40 + " (clean)" in md and card["import"]["outputs_sha256"] in md
    for bad, match in (({"received": "01.11.2026"}, "YYYY-MM-DD"), ({"received": "2999-01-01"}, "future"),
                       ({"archives": [tmp_path / "missing.zip"]}, "not found")):
        with pytest.raises(ImportBlocked, match=match):
            import_dataset(_nifti_manifest(tmp_path, "prov_bad"), src, tmp_path / "o4", **{**prov, **bad})


def test_received_file_names_stay_local_and_must_cover_the_source(tmp_path):
    src = tmp_path / "src"
    _nifti_cohort(src)
    named = tmp_path / "Doe_Jane_1980-01-02_TMJ.zip"                  # free text chosen by a person
    shutil.copy(_prov(tmp_path, src)["archives"][0], named)
    prov = {**_prov(tmp_path, src), "archives": [named]}
    res = import_dataset(_nifti_manifest(tmp_path, "named"), src, tmp_path / "o1", **prov)
    assert res.card["gate_stage1"]["met"], res.card["gate_stage1"]
    assert all(b"Doe_Jane" not in blob for blob in _all_bytes(res.out_dir))
    assert "Doe_Jane_1980-01-02_TMJ.zip" in (res.private_dir / "received_files.csv").read_text()
    # a file that is not what the source was unpacked from does not count as the source
    other = tmp_path / "other.bin"
    other.write_bytes(b"not the delivery")
    card = import_dataset(_nifti_manifest(tmp_path, "unrelated"), src, tmp_path / "o2", **{**prov, "archives": [other]}).card
    assert card["import"]["received_archives"][0]["kind"] == "file"
    assert card["import"]["source_coverage"] == {"files": 8, "covered": 0}
    assert "source_not_from_received_files" in card["gate_stage1"]["reasons"]
    # a file added to the source after delivery is found
    (src / "images" / "added_note.txt").write_text("added later")
    late = import_dataset(_nifti_manifest(tmp_path, "late"), src, tmp_path / "o3", **prov)
    assert late.card["import"]["source_coverage"] == {"files": 9, "covered": 8}
    assert "source_not_from_received_files" in late.card["gate_stage1"]["reasons"]
    assert (late.private_dir / "source_files_not_received.txt").read_text().strip() == "images/added_note.txt"


def test_archive_checksum_declared_by_the_manifest_is_matched_by_checksum(tmp_path):
    src = tmp_path / "src"
    _nifti_cohort(src)
    prov = _prov(tmp_path, src)
    arc = prov["archives"][0]
    renamed = tmp_path / "download (1).zip"                            # the browser renamed it
    shutil.copy(arc, renamed)
    declared = [{"name": "cohort-v1.zip", "sha256": hashlib.sha256(arc.read_bytes()).hexdigest()}]
    data = _manifest("template_nifti_masks", id="declared", status="unverified_layout")
    data["source"]["archives"] = declared
    ok = import_dataset(_write_manifest(tmp_path, data), src, tmp_path / "o1", **{**prov, "archives": [renamed]}).card
    assert ok["import"]["archives"] == [{"name": "cohort-v1.zip", "status": "verified"}] and ok["gate_stage1"]["met"]
    assert ok["import"]["received_archives"][0]["declared_name"] == "cohort-v1.zip"
    data["id"] = "declared_other"
    data["source"]["archives"] = [{"name": "cohort-v1.zip", "sha256": "0" * 64}]   # another version was published
    bad = import_dataset(_write_manifest(tmp_path, data), src, tmp_path / "o2", **prov).card
    assert bad["import"]["archives"] == [{"name": "cohort-v1.zip", "status": "not_received"}]
    assert "received_file_not_declared_by_manifest" in bad["gate_stage1"]["reasons"]


@needs_git
def test_git_state_sees_untracked_files_and_ignored_copies(tmp_path):
    repo = tmp_path / "repo"
    shutil.copytree(PKG, repo / "src" / "tmjmri", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    (repo / ".gitignore").write_text(".venv/\n__pycache__/\n")
    git = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid"]
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    subprocess.run(git + ["add", "-A"], check=True)
    subprocess.run(git + ["commit", "-qm", "synthetic"], check=True)
    sha = subprocess.run(git + ["rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()

    def state(parent: Path):
        code = "from tmjmri.datasets.provenance import git_state; print(git_state())"
        env = {**os.environ, "PYTHONPATH": str(parent), "PYTHONDONTWRITEBYTECODE": "1"}
        return subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env,
                              cwd=tmp_path, check=True).stdout.strip()

    assert state(repo / "src") == f"('{sha}', False)"
    subprocess.run(git + ["config", "status.showUntrackedFiles", "no"], check=True)
    (repo / "src" / "tmjmri" / "extra.py").write_text("X = 1\n")      # code in no commit
    assert state(repo / "src") == f"('{sha}', True)"
    (repo / "src" / "tmjmri" / "extra.py").unlink()
    shutil.copytree(repo / "src" / "tmjmri", repo / ".venv" / "lib" / "tmjmri")   # pip install . into .venv
    assert state(repo / ".venv" / "lib") == "(None, None)"


# ------------------------------------------------------------------ masks follow the defacing of their image
def test_mask_is_cut_where_its_image_is_defaced(tmp_path):
    src = tmp_path / "src"
    _nifti_cohort(src)
    # a thick right-joint volume reaching far forward: defaced; its mask labels the front too
    shape, aff = _slab([-50.0, 10.0, -20.0], [-1.0, 0.2, 0.0], fov=160.0, n=30, gap=3.0, px=1.0)
    vol = np.full(shape, 100, dtype=np.int16)
    mask = np.zeros(shape, dtype=np.uint8)
    mask[:12, :, :] = 9                                                 # e.g. bone along the front edge
    mask[75:85, 75:85, 14:16] = 1                                      # disc at the joint
    save_nifti(src / "images" / "A01_R_thick.nii.gz", vol, aff)
    save_nifti(src / "masks" / "A01_R_thick.nii.gz", mask, aff)
    data = _manifest("template_nifti_masks", id="cut_masks", status="unverified_layout")
    data["source"]["path_regex"] = r'images/(?P<patient>[A-Za-z0-9]+)_(?P<side>[LR])(?:_\w+)?\.nii\.gz$'
    data["source"]["masks"]["values"] = {"0": "background", "1": "disc", "9": "temporal_bone"}
    res = import_dataset(_write_manifest(tmp_path, data), src, tmp_path / "out", **_prov(tmp_path, src))
    assert res.card["face"]["defaced"] == 1
    items = [json.loads(x) for x in (res.out_dir / "items.jsonl").read_text().splitlines()]
    thick = next(i for i in items if i["face"] and i["face"]["action"] == "deface")
    img, iaff, _ = load_nifti(res.out_dir / thick["outputs"][0])
    msk, maff, _ = load_nifti(res.out_dir / thick["outputs"][1])
    ii, jj, kk = np.meshgrid(*(np.arange(n) for n in img.shape), indexing="ij")
    y = voxel_to_patient(iaff, np.stack([ii, jj, kk], -1).reshape(-1, 3))[:, 1].reshape(img.shape)
    ref_y = 10.0                                                       # joint centre of the cohort
    front = y < ref_y - 35.0
    assert front.any() and not img[front].any()                        # image defaced
    assert set(np.unique(msk[front])) == {LB.MASK_VALUES["ignore"]}    # mask cut at the same plane
    assert (msk[~front] == LB.MASK_VALUES["disc"]).any()               # the joint labels stay


# ------------------------------------------------------------------ 2D: pixel size, field of view, automatic checks
def test_2d_pixel_above_0_7_mm_excludes_and_the_qa_sheet_never_blocks(tmp_path):
    # Decision 2026-11-03, item 4: the defining criterion is the pixel size <= 0.7 mm; the
    # checks are automatic and the QA sheet is kept for optional viewing only.
    src = tmp_path / "src"
    _image2d_cohort(src)                                               # 64 x 48 px images
    data = yaml.safe_load(_image2d_manifest(tmp_path, "coarse").read_text())
    data["orientation_2d"].update(pixel_spacing_mm=0.8, image_matrix=[64, 48])
    card = import_dataset(_write_manifest(tmp_path, data), src, tmp_path / "o1", **_prov(tmp_path, src)).card
    assert card["counts"]["items_kept"] == 0
    assert {"reason": "inplane_pixel_gt_0_7mm", "count": 12} in card["exclusions"]
    # a size without the matrix describes the acquisition itself: above 0.7 mm it is coarse for
    # any raster (decision 2026-11-08, 23:19, item 2)
    data["id"] = "coarse_no_matrix"
    del data["orientation_2d"]["image_matrix"]
    card = import_dataset(_write_manifest(tmp_path, data), src, tmp_path / "o0", **_prov(tmp_path, src)).card
    assert card["counts"]["items_kept"] == 0
    data["id"] = "fine"
    data["orientation_2d"].update(pixel_spacing_mm=0.5, verified=False)  # 32 mm; orientation never checked by hand
    card = import_dataset(_write_manifest(tmp_path, data), src, tmp_path / "o2", ocr=False, **_prov(tmp_path, src)).card
    assert card["counts"]["items_kept"] == 12
    assert card["gate_stage1"]["reasons"] == ["burned_in_text_not_screened"]   # nothing waits for the sheet
    # H5 (decision 2026-11-06, item 1): a declared pixel size of a 2D export serves the width
    # and 0.7 mm checks only; millimetres need an original MR image (assumption 32)
    assert card["counts"]["items_mm_unavailable"] == 12 and card["splits"]["mm_metric_items"] == {}
    assert "mm_outputs_need_original_mr_dicom" in card["limitations"]


def _wide_2d_cohort(root: Path, size) -> None:
    for pid in ("p001", "p002"):
        for side in ("L", "R"):
            _png(root / pid / f"{side}_closed.png", hash((pid, side)) % 1000, size=size)
            _png(root / pid / f"{side}_open.png", hash((pid, side, 1)) % 1000, size=size)
    rows = [("key", "label", "hospital")] + [(f"{p}/{s}_{m}.png", "normal", "H1") for p in ("p001", "p002")
                                              for s in ("L", "R") for m in ("closed", "open")]
    with open(root / "labels.csv", "w", newline="", encoding="utf-8") as fh:
        csv.writer(fh).writerows(rows)


@pytest.mark.parametrize("plane, kept", [("oblique_sagittal", 0), ("coronal", 8)])
def test_2d_field_of_view_limit_depends_on_the_plane(tmp_path, plane, kept):
    # 320 px x 0.7 mm = 224 mm: wider than 200 mm (oblique-sagittal limit), within 240 mm
    # (coronal and axial bilateral images; decision 2026-11-03, item 4)
    src = tmp_path / "src"
    _wide_2d_cohort(src, (320, 240))
    data = yaml.safe_load(_image2d_manifest(tmp_path, f"wide_{plane}").read_text())
    data["orientation_2d"]["pixel_spacing_mm"] = 0.7
    data["orientation_2d"]["image_matrix"] = [320, 240]          # the size counts only on this raster
    data["attributes"]["plane"] = {"from": "constant", "value": plane}
    card = import_dataset(_write_manifest(tmp_path, data), src, tmp_path / "o", **_prov(tmp_path, src)).card
    assert card["counts"]["items_kept"] == kept
    if not kept:
        assert {"reason": "face_not_placeable:large_fov_2d", "count": 8} in card["exclusions"]
    assert F.fov_limit_2d(plane) == (200.0 if plane == "oblique_sagittal" else 240.0)
    assert F.fov_limit_2d(None) == 200.0                                # unknown plane: the stricter limit


# ------------------------------------------------------------------ condition 4: models record the dataset hash
def test_dataset_hash_is_verified_and_recorded_in_model_cards(tmp_path):
    src = tmp_path / "src"
    _nifti_cohort(src)
    res = import_dataset(_nifti_manifest(tmp_path, "for_model"), src, tmp_path / "out", **_prov(tmp_path, src))
    ref = dataset_reference(res.out_dir, ["val", "train"])
    assert ref == {"dataset_id": "for_model", "dataset_sha256": res.card["import"]["outputs_sha256"],
                   "manifest_sha256": res.card["dataset"]["manifest_sha256"], "splits": ["train", "val"]}
    card = {"schema_version": "0.3.0", "model": {"name": "pretraining_encoder", "version": "0.0.1"},
            "code": {"git_sha": "b" * 40, "git_dirty": False}, "datasets": [ref],
            "intended_use": "research_use_only", "outputs": ["pretraining_only"]}
    assert not validation_errors("model_card", card)
    assert verify_model_card(card, [res.out_dir])[0]["dataset_id"] == "for_model"
    assert validation_errors("model_card", {**card, "datasets": []})                     # a model without data
    assert validation_errors("model_card", {**card, "datasets": [{**ref, "dataset_sha256": None}]})
    assert validation_errors("model_card", {**card, "code": {"git_sha": "b" * 40, "git_dirty": True}})
    with pytest.raises(DatasetIntegrityError):
        verify_model_card({**card, "datasets": [{**ref, "dataset_sha256": "c" * 64}]}, [res.out_dir])
    for other in ({"dataset_id": "another_cohort"}, {"manifest_sha256": "d" * 64}):   # the hash alone is not enough
        with pytest.raises(DatasetIntegrityError, match="no verified folder"):
            verify_model_card({**card, "datasets": [{**ref, **other}]}, [res.out_dir])
    with pytest.raises(ValueError):
        dataset_reference(res.out_dir, ["holdout"])
    # any change to the data breaks the reference
    (res.out_dir / "extra.txt").write_text("x", encoding="utf-8")
    with pytest.raises(DatasetIntegrityError, match="extra"):
        verify_dataset(res.out_dir)
    (res.out_dir / "extra.txt").unlink()
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (res.out_dir / "images" / "pt_extra").symlink_to(elsewhere, target_is_directory=True)
    with pytest.raises(DatasetIntegrityError, match="link"):
        verify_dataset(res.out_dir)
    (res.out_dir / "images" / "pt_extra").unlink()
    first_item = next(p for p in (res.out_dir / "images").rglob("*.nii.gz"))
    original = first_item.read_bytes()
    first_item.write_bytes(gzip.compress(gzip.decompress(original) + b"\0"))
    with pytest.raises(DatasetIntegrityError, match="changed"):
        verify_dataset(res.out_dir)
    first_item.write_bytes(original)


def test_a_forged_data_card_is_detected(tmp_path):
    src = tmp_path / "src"
    _nifti_cohort(src)
    res = import_dataset(_nifti_manifest(tmp_path, "forged"), src, tmp_path / "out",
                         **{**_prov(tmp_path, src), "git_dirty": True})
    assert not res.card["gate_stage1"]["met"]
    card = json.loads((res.out_dir / "data_card.json").read_text())
    card["import"]["software"]["git_dirty"] = False
    card["gate_stage1"].update(met=True, reasons=[])
    card["dataset"]["manifest_sha256"] = "f" * 64
    (res.out_dir / "data_card.json").write_text(json.dumps(card))
    with pytest.raises(DatasetIntegrityError, match="provenance"):
        verify_dataset(res.out_dir)


def test_dataset_reference_refuses_an_unmet_gate_unless_the_reason_is_accepted(tmp_path):
    src = tmp_path / "src"
    _nifti_cohort(src)
    source = {k: v for k, v in _manifest("template_nifti_masks")["source"].items() if k != "masks"}
    unl = import_dataset(_nifti_manifest(tmp_path, "unlabelled", source=source), src, tmp_path / "o1",
                         **_prov(tmp_path, src))
    assert unl.card["gate_stage1"]["reasons"] == ["no_tmj_labels"]
    with pytest.raises(DatasetIntegrityError, match="not met"):
        dataset_reference(unl.out_dir, ["train"])
    ref = dataset_reference(unl.out_dir, ["train"], accept_gate_reasons=["no_tmj_labels"])
    assert ref["accepted_gate_reasons"] == ["no_tmj_labels"]
    dirty = import_dataset(_nifti_manifest(tmp_path, "dirty_ref"), src, tmp_path / "o2",
                           **{**_prov(tmp_path, src), "git_dirty": True})
    with pytest.raises(DatasetIntegrityError, match="importer_uncommitted_changes"):
        dataset_reference(dirty.out_dir, ["train"], accept_gate_reasons=["no_tmj_labels"])
    with pytest.raises(ValueError):
        dataset_reference(dirty.out_dir, ["train"], accept_gate_reasons=["output_phi_leaks"])
    # a reason outside ACCEPTABLE_GATE_REASONS is refused also when it is the one that is open
    with pytest.raises(ValueError, match="may be accepted"):
        dataset_reference(dirty.out_dir, ["train"], accept_gate_reasons=["importer_uncommitted_changes"])


def test_manifest_cannot_exempt_public_data_from_the_face_rule():
    data = _manifest("ixi")
    assert data["face_policy"] == "crop_to_joints"
    bad = yaml.safe_load(yaml.safe_dump({**data, "face_policy": "public_source_exempt"}))
    assert validation_errors("dataset_manifest", bad)


# ------------------------------------------------------------------ the second review of 2026-11-01, one by one
# Audit of 2026-11-18, section 10, item 5: each fix of the second independent review has a break
# in tests/mutation/safeguards.py (r2-01 ... r2-35; the masks: a15-35). The tests below hold the
# fixes that no earlier test held; the table is in docs/gates/stage-1.md.
def test_the_card_and_provenance_are_bound_to_the_dataset_hash(tmp_path):
    src = tmp_path / "src"
    _nifti_cohort(src)
    res = import_dataset(_nifti_manifest(tmp_path, "bound"), src, tmp_path / "out",
                         **{**_prov(tmp_path, src), "git_dirty": True})
    card_path, prov_path = res.out_dir / "data_card.json", res.out_dir / "provenance.json"
    card_text, prov_text = card_path.read_text(), prov_path.read_text()
    # a card that names another files.sha256, its provenance part untouched
    card = json.loads(card_text)
    card["import"]["outputs_sha256"] = "0" * 64
    card_path.write_text(json.dumps(card))
    with pytest.raises(DatasetIntegrityError, match="does not describe this files.sha256"):
        verify_dataset(res.out_dir)
    # the card and provenance.json forged alike: they agree, only the dataset hash can tell
    from tmjmri.datasets import provenance as PV

    card, prov = json.loads(card_text), json.loads(prov_text)
    for d in (card, prov):
        d["import"]["software"]["git_dirty"] = False
        d["gate_stage1"].update(met=True, reasons=[])
    assert PV.core(card) == prov
    card_path.write_text(json.dumps(card))
    prov_path.write_text(json.dumps(prov))
    with pytest.raises(DatasetIntegrityError, match="changed"):
        verify_dataset(res.out_dir)
    card_path.write_text(card_text)
    prov_path.write_text(prov_text)
    assert verify_dataset(res.out_dir)["dataset_sha256"] == res.card["import"]["outputs_sha256"]
    # a folder reached through a link, and a pipe where no hash looks (qa/), are refused
    linked = tmp_path / "linked"
    linked.symlink_to(res.out_dir, target_is_directory=True)
    with pytest.raises(DatasetIntegrityError, match="is a symbolic link"):
        verify_dataset(linked)
    (res.out_dir / "qa").mkdir(exist_ok=True)
    os.mkfifo(res.out_dir / "qa" / "pipe")
    with pytest.raises(DatasetIntegrityError, match="special file"):
        verify_dataset(res.out_dir)


def test_png_content_hash_is_taken_over_the_pixels(tmp_path):
    from PIL import Image

    from tmjmri.datasets import provenance as PV

    px = (np.arange(48 * 64) % 251).astype(np.uint8).reshape(48, 64)
    a, b = tmp_path / "a.png", tmp_path / "b.png"
    Image.fromarray(px).save(a, compress_level=9)
    Image.fromarray(px).save(b, compress_level=0)                    # another encoder, the same pixels
    assert a.read_bytes() != b.read_bytes()
    assert PV.content_sha256(a) == PV.content_sha256(b)
    px[0, 0] ^= 1
    Image.fromarray(px).save(b, compress_level=9)
    assert PV.content_sha256(a) != PV.content_sha256(b)


def test_key_store_refuses_a_linked_folder_a_damaged_salt_and_an_unusable_name(tmp_path):
    real = tmp_path / "real_keys"
    real.mkdir(mode=0o700)
    real.chmod(0o700)
    linked = tmp_path / "keys_link"
    linked.symlink_to(real, target_is_directory=True)
    with pytest.raises(K.KeyStoreError, match="not a link"):
        K.salt_for("cohort_a", linked)
    assert not list(real.iterdir())
    store = tmp_path / "keys"
    K.salt_for("cohort_a", store)
    (store / "cohort_a.salt").write_text("not a salt\n")              # the mode stays 0600
    with pytest.raises(K.KeyStoreError, match="not a valid salt"):
        K.salt_for("cohort_a", store)
    with pytest.raises(K.KeyStoreError, match="key name"):
        K.salt_for("../cohort_a", store)
    assert not (tmp_path / "cohort_a.salt").exists()


def test_the_local_only_folder_is_locked_down_without_following_links(tmp_path):
    from tmjmri.datasets.importer import _lock_down

    outside = tmp_path / "outside.txt"
    outside.write_text("someone else's file\n")
    outside.chmod(0o644)
    folder = tmp_path / "local_only"
    (folder / "sub").mkdir(parents=True)
    (folder / "sub" / "map.csv").write_text("ref,key\n")
    (folder / "sub" / "link.txt").symlink_to(outside)
    _lock_down(folder)
    assert stat.S_IMODE(os.stat(outside).st_mode) == 0o644
    assert stat.S_IMODE(os.stat(folder / "sub" / "map.csv").st_mode) == 0o600
    assert {stat.S_IMODE(os.stat(d).st_mode) for d in (folder, folder / "sub")} == {0o700}


def test_a_failing_qa_sheet_never_decides_an_import(tmp_path, monkeypatch):
    from tmjmri.datasets import qa

    def no_sheet(*args, **kwargs):
        raise RuntimeError("no sheet")

    monkeypatch.setattr(qa, "contact_sheet", no_sheet)
    src = tmp_path / "src"
    _nifti_cohort(src)
    res = import_dataset(_nifti_manifest(tmp_path, "no_sheet"), src, tmp_path / "out", **_prov(tmp_path, src))
    assert res.card["gate_stage1"]["met"], res.card["gate_stage1"]
    assert "qa_sheet_failed:runtimeerror" in res.card["limitations"]
    assert not (res.out_dir / "qa" / "sample_sheet.png").exists()
    assert verify_dataset(res.out_dir)["dataset_sha256"] == res.card["import"]["outputs_sha256"]
