"""The user's answers at the Phase 1 gate (G-19…G-24): seed replicate recipe and margin rule, refusal
journal, patient-clean subset with CIs and open questions, doctor's sample of unedited files, jaw check."""

import csv
import json
from pathlib import Path

import numpy as np
import pytest

from alignerseg.fdi import NUM_CLASSES, class_to_fdi
from alignerseg.geometry import vertex_to_face_labels
from alignerseg.io import save_ply
from alignerseg.synth import generate_jaw
from dentalseg import bench as bm
from dentalseg import compare as cp
from dentalseg import replicate as rp
from dentalseg.cli import main
from dentalseg.pipeline import jaw_check

ROOT = Path(__file__).resolve().parents[2]
CKPT = ROOT / "models" / "teeth3ds_v1.pt"


# ------------------------------------------------------------------ G-19 replicate
@pytest.mark.skipif(not CKPT.exists(), reason="teeth3ds_v1.pt not present")
def test_replicate_config_changes_only_seed_epochs_budget_and_paths():
    cfg, diff = rp.replicate_config(CKPT, 43, 76, "/w/processed", "/w/split.json", "/w/train")
    assert set(diff) == {"data.processed_dirs", "data.split_file", "experiment", "train.epochs",
                         "train.max_minutes", "train.out_dir", "train.seed", "train.time_budget_minutes"}
    assert diff["train.seed"] == [42, 43] and diff["train.epochs"][1] == 76
    assert diff["train.time_budget_minutes"][1] is None and diff["train.max_minutes"][1] is None
    stored = rp.stored_config(CKPT)
    for k in ("lr", "min_lr", "warmup_epochs", "batch_size", "num_workers", "amp", "weight_decay", "dice_weight"):
        assert cfg["train"][k] == stored["train"][k]
    assert cfg["augment"] == stored["augment"] and cfg["features"] == stored["features"]


def _metrics(path, lrs):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["epoch", "lr"])
        for i, lr in enumerate(lrs, 1):
            w.writerow([i, lr])


def test_replicate_check_before_and_after_training(tmp_path):
    split = tmp_path / "split.json"
    split.write_text(json.dumps({"train": [f"S{i}" for i in range(1107)], "val": [f"V{i}" for i in range(58)], "test": []}))
    assert rp.check(split, 1107, 58)["valid"]
    bad = rp.check(split, 1100, 58)
    assert not bad["valid"] and "train has 1107" in bad["problems"][0]
    lrs = [1e-3 * (1 + np.cos(np.pi * k / 76)) / 2 for k in range(76)]
    _metrics(tmp_path / "orig" / "metrics.csv", lrs)
    _metrics(tmp_path / "run" / "metrics.csv", lrs)
    ok = rp.check(split, 1107, 58, run_dir=tmp_path / "run", expect_epochs=76, orig_metrics=tmp_path / "orig" / "metrics.csv")
    assert ok["valid"] and ok["epochs"] == 76 and ok["lr_schedule"]["epochs_differing"] == []
    _metrics(tmp_path / "short" / "metrics.csv", lrs[:70])
    short = rp.check(split, 1107, 58, run_dir=tmp_path / "short", expect_epochs=76)
    assert not short["valid"] and "70 epochs trained" in short["problems"][0]
    _metrics(tmp_path / "other" / "metrics.csv", [x * 1.01 for x in lrs])
    other = rp.check(split, 1107, 58, run_dir=tmp_path / "other", expect_epochs=76, orig_metrics=tmp_path / "orig" / "metrics.csv")
    assert not other["valid"] and "learning rate differs" in other["problems"][0]


def _runs(tmp_path, shift):
    rng = np.random.default_rng(0)
    a, b = [], []
    for p in range(60):
        for jaw in ("upper", "lower"):
            m = 0.88 + 0.02 * rng.standard_normal()
            row = {"name": f"P{p:07d}_{jaw}", "jaw": jaw, "failed": 0, "miou": m, "tooth_identification": 0.96,
                   "all_correct": 1.0, "boundary_assd_mm": 0.16}
            a.append(row)
            b.append(dict(row, miou=m + shift + 0.0003 * rng.standard_normal()))
    for name, rows in (("a.csv", a), ("b.csv", b)):
        with open(tmp_path / name, "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
    return tmp_path / "a.csv", tmp_path / "b.csv"


def test_margin_proposal_and_the_half_margin_rule(tmp_path):
    a, b = _runs(tmp_path, 0.0)
    m = cp.calibrate_margins(a, b, n_boot=1000, replicate_check={"valid": True})
    assert m["miou"]["proposed_margin"] == 0.003 and m["miou"]["another_seed_needed"] is False
    assert m["all_correct"]["proposed_margin"] == 0.009          # identical runs: one scan of 120, never zero
    a, b = _runs(tmp_path, -0.0025)            # seed-to-seed difference larger than half of the margin
    m = cp.calibrate_margins(a, b, n_boot=1000, replicate_check={"valid": True})
    assert m["miou"]["another_seed_needed"] is True
    m = cp.calibrate_margins(a, b, n_boot=1000, replicate_check={"valid": False})
    assert m["_recipe"]["valid"] is False and m["miou"]["proposed_margin"] is None


# ------------------------------------------------------------------ G-22 patient-clean subset
def test_clean_subset_has_counts_and_cis_and_raises_open_questions(tmp_path):
    a, b = _runs(tmp_path, 0.001)
    rows = list(csv.DictReader(open(b)))
    clean = [r["name"] for r in rows if int(r["name"][1:8]) < 20]           # 20 "clean" patients
    st = bm.clean_stats(rows, clean, n_boot=1000)
    assert st["n_scans"] == 40 and st["n_patients"] == 20
    mi = st["metrics"]["miou"]
    assert mi["lo"] < mi["mean"] < mi["hi"] and mi["n"] == 40
    # the candidate is worse only on the clean patients: the official list passes, the subset is an open question
    rows_b = []
    for r in rows:
        if r["name"] in set(clean):
            r = dict(r, miou=float(r["miou"]) - 0.006)
        rows_b.append(r)
    with open(tmp_path / "b2.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows_b[0]))
        w.writeheader()
        w.writerows(rows_b)
    res = cp.compare(a, tmp_path / "b2.csv", n_boot=1000, clean_names=clean)
    assert res["metrics"]["miou"]["not_worse"] is True and not res["not_worse_failed"]     # official rows pass
    assert res["clean"]["metrics"]["miou"]["not_worse"] is False
    assert res["open_questions"] and "patient-clean subset: miou" in res["open_questions"][0]
    (tmp_path / "clean.txt").write_text("\n".join(clean))
    code = main(["compare", str(a), str(tmp_path / "b2.csv"), "--out", str(tmp_path / "c.md"),
                 "--clean-list", str(tmp_path / "clean.txt")])
    md = (tmp_path / "c.md").read_text()
    assert "## Patient-clean subset (G-22)" in md and "**Open questions:**" in md
    assert code == 0                                              # the gate follows the official rows only


# ------------------------------------------------------------------ G-23 doctor's sample
def test_doctor_sample_takes_up_to_three_unedited_training_files_per_delivery(tmp_path):
    from alignerseg.collect import collect_labels

    rng = np.random.default_rng(3)
    anon, ret = tmp_path / "anon_share", tmp_path / "returned"
    names = [f"P{i:07d}_lower" for i in range(9)]
    sel = []
    for i, n in enumerate(names):
        V, F, cls, _ = generate_jaw("lower", rng, spacing=1.2)
        save_ply(anon / f"{n}.ply", V, F)
        batch = "batch_01" if i < 6 else "batch_02"
        (ret / batch).mkdir(parents=True, exist_ok=True)
        (ret / batch / f"{n}.json").write_text(json.dumps(
            {"jaw": "lower", "labels": class_to_fdi(cls, "lower").tolist(),
             "meta": {"status": "labeled", "labeler": "TA", "edited_vertices": 0, "active_seconds": 60}}))
        sel.append({"name": n, "subset": "test" if i == 8 else "train", "calib": "", "order": str(i), "jaw": "lower",
                    "reasons": ""})
    collect_labels(ret, anon, tmp_path / "out", selection_rows=sel, report_dir=tmp_path / "rep", log=lambda *a: None)
    sample = list(csv.DictReader(open(tmp_path / "rep" / "doctor_review_sample.csv")))
    by_batch = {}
    for r in sample:
        by_batch.setdefault(r["batch"], []).append(r["name"])
    assert len(by_batch["batch_01"]) == 3 and len(by_batch["batch_02"]) == 2      # 2 training files left in batch 2
    assert "P0000008_lower" not in {r["name"] for r in sample}                    # test scans: all reviewed anyway
    assert "Збережені без правок (9)" in (tmp_path / "rep" / "collect_summary.md").read_text()


# ------------------------------------------------------------------ G-24 jaw check
def _res(jaw, seed):
    V, F, cls_v, _ = generate_jaw(jaw, np.random.default_rng(seed), spacing=0.8, missing_prob=0.1)
    fc = vertex_to_face_labels(F, cls_v)
    return {"decimated": {"vertices": V, "faces": F, "classes": fc, "probs": np.eye(NUM_CLASSES)[fc]}}


@pytest.mark.parametrize("seed", [0, 1])
def test_jaw_check_flags_a_contradiction_without_renumbering(seed):
    res = _res("upper", seed)
    flag, g = jaw_check(res, "upper")
    assert flag is None and g["jaw"] == "upper"
    flag, g = jaw_check(res, "lower")                       # the same scan named as a lower jaw
    assert flag["code"] == "jaw_label_conflict" and flag["severity"] == "review" and "not changed" in flag["reason"]
    assert jaw_check({"labels": []}, "lower") == (None, {})


# ------------------------------------------------------------------ G-20 refusal journal
@pytest.mark.skipif(not CKPT.exists(), reason="teeth3ds_v1.pt not present")
def test_refusals_are_counted_in_a_journal(tmp_path, capsys):
    V, F, cls, _ = generate_jaw("lower", np.random.default_rng(2))
    save_ply(tmp_path / "in" / "RRRRRRRR_lower.ply", V / 10.0, F)        # cm: refused, unit not stated
    assert main(["predict", str(tmp_path / "in"), "--out", str(tmp_path / "out"), "--checkpoint", str(CKPT),
                 "--device", "cpu"]) == 0
    rows = list(csv.DictReader(open(tmp_path / "out" / "refusals.csv")))
    assert rows == [{"scan_id": "RRRRRRRR_lower", "code": "unusual_arch_size", "reason": rows[0]["reason"]}]
    assert "declare the unit" in rows[0]["reason"] and "refused: 1 of 1" in capsys.readouterr().out
