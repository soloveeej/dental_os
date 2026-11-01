import json

import pytest

from alignerseg.splits import merge_splits


def test_merge_splits_repeats_training_scans(tmp_path):
    a, b = tmp_path / "a.json", tmp_path / "b.json"
    a.write_text(json.dumps({"train": ["A1_upper", "A2_lower"], "val": ["A3_upper"], "test": ["A4_lower"]}))
    b.write_text(json.dumps({"train": ["P1_upper"], "val": ["P2_lower"], "test": ["P3_upper"]}))
    m = merge_splits([(a, 1), (b, 3)])
    assert m["train"] == ["A1_upper", "A2_lower", "P1_upper", "P1_upper", "P1_upper"]
    assert m["val"] == ["A3_upper", "P2_lower"] and m["test"] == ["A4_lower", "P3_upper"]


def test_merge_splits_refuses_name_clashes(tmp_path):
    a, b = tmp_path / "a.json", tmp_path / "b.json"
    a.write_text(json.dumps({"train": ["X_upper"], "val": [], "test": []}))
    b.write_text(json.dumps({"train": [], "val": [], "test": ["X_upper"]}))
    with pytest.raises(ValueError, match="X_upper"):
        merge_splits([(a, 1), (b, 1)])


def test_visits_of_a_patient_stay_in_one_subset():
    from alignerseg.splits import make_split, patient_of

    assert patient_of("K7Q2M9XA_upper2") == patient_of("K7Q2M9XA_lower") == "K7Q2M9XA"
    assert patient_of("K7Q2M9XA_unknown1") == "K7Q2M9XA" and patient_of("01A6HAN6_upper") == "01A6HAN6"
    names = [f"P{i:03d}_{t}" for i in range(30) for t in ("upper", "lower", "upper2", "lower2")]
    sp = make_split(names, val_frac=0.2, test_frac=0.2, seed=1)
    where = {n: k for k, v in sp.items() for n in v}
    for i in range(30):
        assert len({where[f"P{i:03d}_{t}"] for t in ("upper", "lower", "upper2", "lower2")}) == 1
