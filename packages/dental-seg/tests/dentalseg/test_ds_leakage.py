"""Leakage assertion (NFR-02): planted overlaps by name, patient, identical file and same geometry."""

import shutil

import numpy as np
import pytest

from alignerseg.io import save_obj, save_ply
from alignerseg.synth import generate_jaw
from dentalseg.leakage import LeakageError, assert_no_leakage, build_index, find_leakage, read_index


@pytest.fixture(scope="module")
def scans(tmp_path_factory):
    root = tmp_path_factory.mktemp("data")
    rng = np.random.default_rng(2)
    meshes = {}
    for name in ("AAAAAAAA_lower", "BBBBBBBB_lower", "CCCCCCCC_upper", "DDDDDDDD_lower"):
        V, F, _, _ = generate_jaw(name.split("_")[1], rng, spacing=0.8)
        save_ply(root / f"{name}.ply", V, F)
        meshes[name] = (V, F)
    shutil.copyfile(root / "AAAAAAAA_lower.ply", root / "EEEEEEEE_lower.ply")       # identical file, new name
    V, F = meshes["BBBBBBBB_lower"]
    perm = np.random.default_rng(0).permutation(len(V))                             # same scan, other format
    inv = np.empty_like(perm)
    inv[perm] = np.arange(len(V))
    R = np.linalg.qr(np.random.default_rng(1).normal(size=(3, 3)))[0]
    save_obj(root / "sub" / "FFFFFFFF_lower.obj", V[perm] @ R.T + 5.0, inv[F])
    return root


def test_clean_split_passes(scans):
    split = {"train": ["AAAAAAAA_lower", "CCCCCCCC_upper"], "val": [], "test": ["BBBBBBBB_lower", "DDDDDDDD_lower"]}
    prints = build_index(scans, sum(split.values(), []))
    assert find_leakage(split, prints) == []
    assert_no_leakage(split, prints)


def test_name_and_patient_overlap(scans):
    split = {"train": ["AAAAAAAA_lower", "BBBBBBBB_lower"], "test": ["AAAAAAAA_upper2", "BBBBBBBB_lower"]}
    problems = find_leakage(split)
    assert any("scan BBBBBBBB_lower is in both" in p for p in problems)
    assert any("patient AAAAAAAA is in test and train" in p for p in problems)
    with pytest.raises(LeakageError):
        assert_no_leakage(split)


def test_identical_file_under_another_name(scans):
    split = {"train": ["AAAAAAAA_lower"], "test": ["EEEEEEEE_lower"]}
    problems = find_leakage(split, build_index(scans, sum(split.values(), [])))
    assert problems == ["identical files: AAAAAAAA_lower (train) and EEEEEEEE_lower (test)"]


def test_same_geometry_in_another_format_order_and_pose(scans, tmp_path):
    split = {"train": ["BBBBBBBB_lower", "CCCCCCCC_upper"], "test": ["FFFFFFFF_lower", "DDDDDDDD_lower"]}
    prints = build_index(scans, sum(split.values(), []), out_csv=tmp_path / "index.csv")
    problems = find_leakage(split, prints)
    assert problems == ["same geometry: BBBBBBBB_lower (train) and FFFFFFFF_lower (test)"]
    assert find_leakage(split, read_index(tmp_path / "index.csv")) == problems


def test_official_per_scan_split_allows_patient_overlap_only_explicitly():
    split = {"train": ["AAAAAAAA_upper", "BBBBBBBB_lower"], "test": ["AAAAAAAA_lower", "BBBBBBBB_lower"]}
    assert any("patient AAAAAAAA" in p for p in find_leakage(split))
    allowed = find_leakage(split, allow_patient_overlap=True)
    assert allowed == ["scan BBBBBBBB_lower is in both train and test"]      # names stay a hard check


def test_import_split_carves_validation_by_patient(tmp_path):
    from alignerseg.teeth3ds import make_split
    from dentalseg.leakage import patient_overlaps

    names = [f"P{p:07d}_{j}" for p in range(60) for j in ("upper", "lower")]
    sdir = tmp_path / "split"
    sdir.mkdir()
    for f, sub in (("training_upper", "upper"), ("training_lower", "lower")):
        (sdir / f"{f}.txt").write_text("\n".join(n for n in names[:100] if n.endswith(sub)))
    for f, sub in (("testing_upper", "upper"), ("testing_lower", "lower")):
        (sdir / f"{f}.txt").write_text("\n".join(n for n in names[100:] if n.endswith(sub)))
    new, _ = make_split(names, sdir)
    assert not patient_overlaps(new, ("train", "val"))
    legacy, _ = make_split(names, sdir, val_by="scan")
    # the legacy rule as it was: shuffle the training scans with seed 42, first 5 % are val
    rng = np.random.default_rng(42)
    train = sorted(names[:100])
    rng.shuffle(train)
    assert sorted(legacy["val"]) == sorted(train[: max(1, int(round(0.05 * len(train))))])
    assert legacy["test"] == new["test"] == sorted(names[100:])
