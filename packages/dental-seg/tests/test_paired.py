"""Per-scan comparison of two models on the same scans (paired.py) and the official Teeth3DS split
(per scan, as teeth3ds_v1 was trained), which split --teeth3ds-split-dir now reproduces."""

import csv

from alignerseg.paired import describe, paired
from alignerseg.splits import split_from_teeth3ds


def _csv(path, rows):
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["name", "miou", "boundary_assd_mm"])
        w.writeheader()
        w.writerows(rows)
    return path


def test_paired_only_common_scans_and_direction(tmp_path):
    a = _csv(tmp_path / "a.csv", [{"name": f"s{i}", "miou": 0.80, "boundary_assd_mm": 0.20} for i in range(40)]
             + [{"name": "only_a", "miou": 0.1, "boundary_assd_mm": 1.0}])
    b = _csv(tmp_path / "b.csv", [{"name": f"s{i}", "miou": 0.80 + (0.05 if i < 30 else -0.02),
                                   "boundary_assd_mm": 0.15} for i in range(40)]
             + [{"name": "only_b", "miou": 0.99, "boundary_assd_mm": 0.0}])
    p = paired(a, b, "miou")
    assert p["n"] == 40 and p["better"] == 30 and p["worse"] == 10
    assert abs(p["mean"] - (30 * 0.05 - 10 * 0.02) / 40) < 1e-9 and p["lo"] > 0
    assert "краще" in describe(p, "mIoU")
    q = paired(a, b, "boundary_assd_mm")             # lower is better: 0.20 -> 0.15 is a gain
    assert q["mean"] > 0 and q["better"] == 40
    same = paired(a, a, "miou")
    assert same["mean"] == 0 and "шуму" in describe(same, "mIoU")


def test_official_split_is_per_scan_like_the_import(tmp_path):
    (tmp_path / "training_upper.txt").write_text("P1_upper\nP2_upper\nP3_upper\nP4_upper\n")
    (tmp_path / "training_lower.txt").write_text("P2_lower\nP3_lower\nP4_lower\n")
    (tmp_path / "testing_upper.txt").write_text("P5_upper\n")
    (tmp_path / "testing_lower.txt").write_text("P1_lower\nP5_lower\n")
    names = [f"P{i}_{j}" for i in range(1, 6) for j in ("upper", "lower")]
    sp = split_from_teeth3ds(tmp_path, names, val_frac=0.2, seed=42)
    assert sorted(sp["test"]) == ["P1_lower", "P5_lower", "P5_upper"]
    assert "P1_upper" in sp["train"] + sp["val"]           # the other jaw of a test patient stays in training
    # validation is carved by patient since dental-seg Phase 1 (D-34): both jaws of one patient, none in train
    val_patients = {n.rsplit("_", 1)[0] for n in sp["val"]}
    assert len(val_patients) == 1 and not val_patients & {n.rsplit("_", 1)[0] for n in sp["train"]}
    assert len(sp["train"]) + len(sp["val"]) == 7
    legacy = split_from_teeth3ds(tmp_path, names, val_frac=0.2, seed=42, val_by="scan")
    assert len(legacy["val"]) == 1 and len(legacy["train"]) == 6        # the split teeth3ds_v1 was trained on
