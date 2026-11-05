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


# ------------------------------------------------------------------ G-25 same scan under two IDs in an official split
def test_content_duplicates_are_allowed_only_explicitly_and_listed(scans):
    from dentalseg.leakage import content_groups, cross_subset_duplicates

    split = {"train": ["AAAAAAAA_lower", "BBBBBBBB_lower"], "test": ["EEEEEEEE_lower", "FFFFFFFF_lower", "DDDDDDDD_lower"]}
    prints = build_index(scans, sum(split.values(), []))
    hard = find_leakage(split, prints, allow_patient_overlap=True)
    assert hard == ["identical files: AAAAAAAA_lower (train) and EEEEEEEE_lower (test)",
                    "same geometry: BBBBBBBB_lower (train) and FFFFFFFF_lower (test)"]
    assert find_leakage(split, prints, allow_patient_overlap=True, allow_content_duplicates=True) == []
    named = dict(split, test=split["test"] + ["AAAAAAAA_lower"])
    assert find_leakage(named, prints, allow_patient_overlap=True, allow_content_duplicates=True) == [
        "scan AAAAAAAA_lower is in both train and test"]                          # names stay a hard check
    assert content_groups(sum(split.values(), []), prints) == [["AAAAAAAA_lower", "EEEEEEEE_lower"],
                                                              ["BBBBBBBB_lower", "FFFFFFFF_lower"]]
    assert [x[0] for x in cross_subset_duplicates(split, prints)] == ["AAAAAAAA_lower", "BBBBBBBB_lower"]


def test_clean_subset_treats_ids_of_one_scan_as_one_patient(scans):
    from dentalseg.leakage import clean_test_scans

    # EEEEEEEE_lower is AAAAAAAA_lower under another ID, so EEEEEEEE is patient AAAAAAAA, who trains: both of
    # EEEEEEEE's jaws leave the clean subset, although no ID of a test scan appears in training
    split = {"train": ["AAAAAAAA_lower", "CCCCCCCC_upper"], "test": ["EEEEEEEE_lower", "EEEEEEEE_upper", "DDDDDDDD_lower"]}
    prints = build_index(scans, ["AAAAAAAA_lower", "EEEEEEEE_lower", "CCCCCCCC_upper", "DDDDDDDD_lower"])
    assert clean_test_scans(split) == split["test"]                               # by ID alone all look clean
    assert clean_test_scans(split, prints) == ["DDDDDDDD_lower"]


def test_duplicate_labels_compare_the_copies_vertex_by_vertex(tmp_path):
    from alignerseg.fdi import class_to_fdi
    from alignerseg.io import write_labels_json
    from dentalseg.bench import scan_sources
    from dentalseg.cli import main
    from dentalseg.duplicates import duplicate_labels, summarize

    rng = np.random.default_rng(5)
    V, F, cls, _ = generate_jaw("upper", rng, spacing=0.8)
    fdi = class_to_fdi(cls, "upper")
    root = tmp_path / "raw"
    other = fdi.copy()
    other[fdi == 13] = 12                                     # the second annotation numbers one tooth differently
    for name, lab in (("XXXXXXXX_upper", fdi), ("YYYYYYYY_upper", other), ("ZZZZZZZZ_upper", fdi)):
        (root / name).mkdir(parents=True)
        save_ply(root / name / f"{name}.ply", V, F)
        write_labels_json(root / name / f"{name}.json", lab, "upper", name.split("_")[0])
    split = {"train": ["XXXXXXXX_upper", "ZZZZZZZZ_upper"], "val": [], "test": ["YYYYYYYY_upper"]}
    prints = build_index(root, sum(split.values(), []))
    rows = duplicate_labels(prints, split, scan_sources([root]))
    by = {r["name"]: r for r in rows}
    assert len(rows) == 3 and by["XXXXXXXX_upper"]["group"] == by["YYYYYYYY_upper"]["group"]
    assert by["YYYYYYYY_upper"]["tooth_set_differs_from_first"] is True
    assert by["YYYYYYYY_upper"]["vertices_differing_from_first"] == int((fdi == 13).sum())
    assert 0 < by["YYYYYYYY_upper"]["tooth_vertex_disagreement"] < 1
    assert by["ZZZZZZZZ_upper"]["vertices_differing_from_first"] == 0
    s = summarize(rows)
    assert s["groups"] == 1 and s["test_scans_with_a_copy_elsewhere"] == ["YYYYYYYY_upper"]
    assert s["groups_with_other_tooth_numbers"] == 1 and s["copies_compared"] == 2
    # the CLI: refused without the allowance, listed with it; the label report next to it
    import json

    (tmp_path / "split.json").write_text(json.dumps(split))
    common = ["check-leakage", "--split", str(tmp_path / "split.json"), "--subsets", "train,test",
              "--data-root", str(root), "--index", str(tmp_path / "idx.csv")]
    assert main(common) == 2
    assert main(common + ["--allow-content-duplicates", "official split holds the same scan twice",
                          "--duplicates-out", str(tmp_path / "groups.csv")]) == 0
    assert (tmp_path / "groups.csv").read_text().count("\n") == 4                 # header + 3 scans
    assert main(["duplicate-labels", "--index", str(tmp_path / "idx.csv"), "--split", str(tmp_path / "split.json"),
                 "--data-root", str(root), "--out", str(tmp_path / "dup.csv")]) == 0
    assert json.loads((tmp_path / "dup.json").read_text())["groups_with_other_tooth_numbers"] == 1
