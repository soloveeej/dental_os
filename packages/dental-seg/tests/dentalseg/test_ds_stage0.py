"""Phase 2 stage 0: the candidate split with copies merged before splitting (K-24) and the frozen slices."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from dentalseg import candsplit, slices
from dentalseg.leakage import ScanPrint, find_leakage

REPO = Path(__file__).resolve().parents[2]


def _prints(names, same=()):
    """Distinct fingerprints, except the groups in ``same`` (each group shares one sha256)."""
    out = {}
    for i, n in enumerate(names):
        out[n] = ScanPrint(n, f"sha{i:04d}", 1000.0 + i * 7.3, (60.0 + i * 0.37, 50.0, 25.0))
    for g in same:
        first = out[g[0]]
        for n in g[1:]:
            out[n] = ScanPrint(n, first.sha256, first.area, first.extents)
    return out


def test_candidate_split_merges_copies_before_splitting():
    train = [f"P{i:03d}_{j}" for i in range(40) for j in ("upper", "lower")]
    test = [f"T{i:03d}_lower" for i in range(10)] + ["P000_x_test_upper"]
    # a training scan with the content of a test scan, a group of three inside training, a test-test pair
    same = [("P001_upper", "T003_lower"), ("P010_lower", "P020_upper", "P030_lower"), ("T004_lower", "T005_lower")]
    prints = _prints(train + test, same)
    split, rep = candsplit.make_candidate_split(train, test, prints, val_frac=0.1, seed=1)
    dropped = {d["name"]: d["reason"] for d in rep["dropped"]}
    assert set(dropped) == {"P001_upper", "P020_upper", "P030_lower"}
    assert "official test scan T003_lower" in dropped["P001_upper"] and "P010_lower (kept)" in dropped["P020_upper"]
    pool = set(split["train"]) | set(split["val"])
    assert "P010_lower" in pool and not pool & set(dropped)
    assert split["test"] == sorted(test) and rep["problems"] == []
    # validation by patient: both jaws of a validation patient are in validation
    val_patients = {n.rsplit("_", 1)[0] for n in split["val"]}
    assert all(f"{p}_upper" not in split["train"] and f"{p}_lower" not in split["train"] for p in val_patients)
    assert rep["val_patients"] == 4 and rep["n"]["train"] + rep["n"]["val"] == len(train) - 3
    assert not find_leakage({k: split[k] for k in ("train", "val")}, prints)
    # deterministic, and same_split sees a difference
    again, _ = candsplit.make_candidate_split(train, test, prints, val_frac=0.1, seed=1)
    assert candsplit.same_split(split, again) == []
    other, _ = candsplit.make_candidate_split(train, test, prints, val_frac=0.1, seed=2)
    assert candsplit.same_split(split, other)


def test_candidate_split_reports_scans_without_a_fingerprint_and_refuses_overlap(tmp_path):
    train = [f"P{i:03d}_upper" for i in range(20)]
    test = ["T000_lower", "T001_lower"]
    prints = _prints(train + test[:1])
    split, rep = candsplit.make_candidate_split(train, test, prints)
    assert rep["without_print"] == ["T001_lower"]
    candsplit.write(split, rep, tmp_path)
    md = (tmp_path / "split_report.md").read_text()
    assert "without a fingerprint" in md and json.loads((tmp_path / "split.json").read_text()) == split
    with pytest.raises(ValueError):
        candsplit.make_candidate_split(train + ["T000_lower"], test, prints)


def test_rebuilt_split_replaces_the_frozen_one_only_when_missing_fingerprints_explain_it(tmp_path):
    """Pod run 2-2: the frozen split could not fingerprint the test scans the import excluded. If one of them has
    the content of a training scan, the rebuilt split drops that scan: explained (exit 4, the rebuilt split is used).
    Any other difference stops the run (exit 3)."""
    from dentalseg.cli import main
    from dentalseg.leakage import write_index

    train = [f"P{i:03d}_{j}" for i in range(30) for j in ("upper", "lower")]
    test = ["T000_lower", "T001_lower", "T002_lower"]
    full = _prints(train + test, [("P005_upper", "T002_lower")])      # T002_lower: excluded by the import
    partial = {n: p for n, p in full.items() if n != "T002_lower"}
    frozen, frozen_rep = candsplit.make_candidate_split(train, test, partial)
    rebuilt, rebuilt_rep = candsplit.make_candidate_split(train, test, full)
    assert candsplit.same_split(frozen, rebuilt) and frozen_rep["without_print"] == ["T002_lower"]
    assert candsplit.difference_explained(frozen, frozen_rep, rebuilt, rebuilt_rep) == []
    assert candsplit.difference_explained(frozen, dict(frozen_rep, without_print=[]), rebuilt, rebuilt_rep)
    other = _prints(train + test, [("P005_upper", "T002_lower"), ("P007_lower", "T000_lower")])
    r2, rep2 = candsplit.make_candidate_split(train, test, other)
    assert any("P007_lower" in w for w in candsplit.difference_explained(frozen, frozen_rep, r2, rep2))
    # the command: 4 when explained, 3 when not, 0 when the same
    (tmp_path / "train.txt").write_text("\n".join(train) + "\n")
    (tmp_path / "test.txt").write_text("\n".join(test) + "\n")
    write_index(full, tmp_path / "index.csv")
    candsplit.write(frozen, frozen_rep, tmp_path / "frozen")
    cmd = ["candidate-split", "--train", str(tmp_path / "train.txt"), "--test", str(tmp_path / "test.txt"),
           "--index", str(tmp_path / "index.csv"), "--out", str(tmp_path / "out"), "--expect"]
    assert main(cmd + [str(tmp_path / "frozen" / "split.json")]) == 4
    assert json.loads((tmp_path / "out" / "split.json").read_text()) == rebuilt
    candsplit.write(frozen, dict(frozen_rep, without_print=[]), tmp_path / "frozen_full")
    assert main(cmd + [str(tmp_path / "frozen_full" / "split.json")]) == 3
    assert main(cmd + [str(tmp_path / "out" / "split.json")]) == 0


def test_frozen_candidate_split_is_consistent():
    """The split kept in the repository (built from pod run 2-1's fingerprint index, 6.11.2026)."""
    d = REPO / "docs" / "phase2" / "splits"
    split = json.loads((d / "split.json").read_text())
    rep = json.loads((d / "split_report.json").read_text())
    assert {k: len(v) for k, v in split.items()} == rep["n"] == {"train": 1078, "val": 60, "test": 600}
    assert not set(split["train"]) & set(split["val"]) and not (set(split["train"]) | set(split["val"])) & set(split["test"])
    assert {k: candsplit._sha(v) for k, v in split.items()} == rep["sha256"]
    assert len(rep["dropped"]) == 27 and rep["problems"] == []
    tr_pat = {candsplit.patient_of(n) for n in split["train"]}
    assert not tr_pat & {candsplit.patient_of(n) for n in split["val"]}


def _report_rows(names_teeth):
    return [{"name": n, "teeth": " ".join(t), "n_teeth": str(len(t))} for n, t in names_teeth.items()]


def test_slices_build_write_read_and_report(tmp_path):
    full = [str(c) for c in (11, 12, 13, 14, 15, 16, 17, 21, 22, 23, 24, 25, 26, 27)]
    gt = {"A001_upper": full, "A001_lower": [str(int(c) + 20) for c in full] + ["38"],
          "A002_upper": full[:-2], "A003_lower": [str(int(c) + 20) for c in full[:9]]}
    test = sorted(gt)
    conv = [{"name": "A002_upper", "group": "midline_through_central"}, {"name": "ZZZ_upper", "group": "hook_shaped_arch"}]
    sl = slices.build_slices(test, test[:3], _report_rows(gt), official_train=["A001_lower2"], prints=None,
                             conv05_rows=conv)
    names = {k: v["names"] for k, v in sl.items()}
    assert names["teeth_14plus"] == ["A001_lower", "A001_upper"] and names["teeth_11_13"] == ["A002_upper"]
    assert names["teeth_10_or_fewer"] == ["A003_lower"] and names["third_molars"] == ["A001_lower"]
    assert names["frame_midline_through_central"] == ["A002_upper"] and names["frame_hook_shaped_arch"] == []
    assert names["test_clean"] == ["A002_upper", "A003_lower"]      # patient A001 has a scan in training
    slices.write_slices(sl, tmp_path)
    back = slices.read_slices(tmp_path)
    assert back["frame_ok"] == ["A001_lower", "A001_upper", "A003_lower"]
    (tmp_path / "upper.txt").write_text("A001_upper\n")          # hand-edited list: refused
    with pytest.raises(ValueError):
        slices.read_slices(tmp_path)
    with pytest.raises(ValueError):
        slices.build_slices(test + ["B999_upper"], test, _report_rows(gt))


def test_slice_report_and_compare_per_slice(tmp_path):
    from dentalseg.compare import compare, write_compare_md

    names = [f"S{i:03d}_{'upper' if i % 2 else 'lower'}" for i in range(30)]
    fields = ["name", "jaw", "failed", "miou", "tooth_identification", "all_gt_identified", "all_correct",
              "boundary_assd_mm", "boundary_hd95_mm", "TSA", "exp_neg_TLA", "TIR", "det_tp", "det_fp", "det_fn"]

    def write(path, bump):
        with open(path, "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=fields)
            w.writeheader()
            for i, n in enumerate(names):
                up = n.endswith("_upper")
                w.writerow({"name": n, "jaw": "upper" if up else "lower", "failed": 0,
                            "miou": 0.8 + 0.001 * i + (bump if up else 0.0), "tooth_identification": 0.9,
                            "all_gt_identified": 1, "all_correct": 1, "boundary_assd_mm": 0.2, "boundary_hd95_mm": 1.0,
                            "TSA": 0.9, "exp_neg_TLA": 0.9, "TIR": 0.9, "det_tp": 14, "det_fp": 0, "det_fn": 0})
    write(tmp_path / "base.csv", 0.0)
    write(tmp_path / "cand.csv", 0.02)
    sl = {"upper": [n for n in names if n.endswith("_upper")], "lower": [n for n in names if n.endswith("_lower")]}
    rows = slices.slice_report(slices.read_rows(tmp_path / "cand.csv"), sl)
    assert [r["slice"] for r in rows] == ["upper", "lower"] and rows[0]["detection_f1"] == 1.0
    slices.write_slice_report(rows, tmp_path / "slices.md", "cand")
    assert "| upper | 15 |" in (tmp_path / "slices.md").read_text()
    res = compare(tmp_path / "base.csv", tmp_path / "cand.csv", slices=sl, n_boot=200)
    up, lo = res["named_slices"]["upper"], res["named_slices"]["lower"]
    assert up["indicative"] and up["metrics"]["miou"]["better_ci"] and not lo["metrics"]["miou"]["better_ci"]
    write_compare_md(res, tmp_path / "compare.md", "base", "cand")
    assert "## Frozen slices" in (tmp_path / "compare.md").read_text()


def test_frozen_slices_match_their_manifest():
    sl = slices.read_slices(REPO / "docs" / "phase2" / "slices")
    assert len(sl["test_600"]) == 600 and len(sl["test_591"]) == 591
    assert set(sl["teeth_14plus"]) | set(sl["teeth_11_13"]) | set(sl["teeth_10_or_fewer"]) == set(sl["test_600"])
    assert set(sl["frame_failures"]) | set(sl["frame_ok"]) == set(sl["test_600"]) and len(sl["frame_failures"]) == 23
    assert len(sl["frame_hook_shaped_arch"]) == 6 and len(sl["frame_midline_through_central"]) == 13
