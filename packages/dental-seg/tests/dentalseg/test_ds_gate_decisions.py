"""The user's answers at the Phase 1 gate (G-19…G-24): seed replicate recipe and margin rule, refusal
journal, patient-clean subset with CIs and open questions, doctor's sample of unedited files, jaw check."""

import csv
import json
from importlib.util import find_spec
from pathlib import Path

import numpy as np
import pytest
import yaml

from alignerseg.fdi import NUM_CLASSES, class_to_fdi
from alignerseg.geometry import vertex_to_face_labels
from alignerseg.io import save_ply
from alignerseg.synth import generate_jaw
from dentalseg import bench as bm
from dentalseg import compare as cp
from dentalseg import replicate as rp
from dentalseg.cli import main
from dentalseg.pipeline import jaw_check, jaw_check_v0

ROOT = Path(__file__).resolve().parents[2]
CKPT = ROOT / "models" / "teeth3ds_v1.pt"


# ------------------------------------------------------------------ G-19 replicate
@pytest.mark.skipif(not CKPT.exists() or find_spec("torch") is None, reason="needs models/teeth3ds_v1.pt and torch")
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


def _metrics(path, lrs, val=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["epoch", "lr"] + (["val_miou"] if val else []))
        for i, lr in enumerate(lrs, 1):
            w.writerow([i, lr] + ([val[i - 1]] if val else []))


LAMBDA_SRC = ("        if step < warm:\n            return (step + 1) / max(warm, 1)\n"
              "        total = plan[\"epochs\"] * steps_per_epoch\n"
              "        prog = min(1.0, (step - warm) / max(total - warm, 1))\n"
              "        return floor + (1 - floor) * 0.5 * (1 + math.cos(math.pi * prog))\n")


def _train_lrs(planned, epochs, shrink_from=None, spe=9, warmup_epochs=2, lr=1e-3, min_lr=1e-5, shrink_after=2):
    """End-of-epoch learning rates of alignerseg.train: the same lambda and LambdaLR stepping; with
    ``shrink_from`` the plan starts there and the time budget shrinks it to ``planned`` after epoch
    ``shrink_after`` (2 = two epochs after the start of an uninterrupted run; 3 = resumed after epoch 1)."""
    import math

    import torch

    plan = {"epochs": shrink_from or planned}
    steps_per_epoch, warm, floor = spe, int(warmup_epochs * spe), min_lr / lr

    def lr_lambda(step):
        if step < warm:
            return (step + 1) / max(warm, 1)
        total = plan["epochs"] * steps_per_epoch
        prog = min(1.0, (step - warm) / max(total - warm, 1))
        return floor + (1 - floor) * 0.5 * (1 + math.cos(math.pi * prog))

    p = torch.nn.Parameter(torch.zeros(1))
    opt = torch.optim.SGD([p], lr=lr)
    sched = torch.optim.lr_scheduler.LambdaLR(opt, lr_lambda)
    out = []
    for e in range(1, epochs + 1):
        for _ in range(spe):
            opt.step()
            sched.step()
        out.append(sched.get_last_lr()[0])
        if shrink_from and e == shrink_after:
            plan["epochs"] = planned
    return out


def test_fixed_epochs_repeat_the_budget_shortened_schedule_exactly():
    pytest.importorskip("torch")  # optional extra `train`
    import inspect

    from alignerseg import train as tr

    assert LAMBDA_SRC in inspect.getsource(tr.train)          # tripwire: the schedule mirrored here is train.py's
    orig = _train_lrs(76, 76, shrink_from=400)                # teeth3ds_v1: 400 planned, shrunk to 76 after epoch 2
    assert _train_lrs(76, 76) == orig                         # the replicate: 76 from the start
    assert orig[-1] == pytest.approx(1e-5, rel=1e-9) and rp._at_floor(orig[-1], 1e-5)
    assert not rp._at_floor(_train_lrs(77, 76)[-1], 1e-5)     # one epoch short of its plan: about 4 % above
    assert not rp._at_floor(_train_lrs(400, 399)[-1], 1e-5)
    # the pure mirror used by replicate-check gives the same numbers as the LambdaLR run
    assert rp.expected_lrs(76, 9, 2, 1e-3, 1e-5) == dict(enumerate(_train_lrs(76, 76), 1))
    assert rp.steps_per_epoch(1107, 4) == 276 and rp.steps_per_epoch(3, 4) == 1      # drop_last only above one batch
    late = _train_lrs(76, 76, shrink_from=400, shrink_after=3)        # original resumed after epoch 1
    assert [e for e, (x, y) in enumerate(zip(late, orig), 1) if x != y] == [3]


BASE_CFG = {"train": {"batch_size": 4, "warmup_epochs": 2, "lr": 1e-3, "min_lr": 1e-5, "seed": 42, "epochs": 400},
            "data": {"train_subsets": ["train"]}}
BEST = 0.8944047657468123


def _val(n, best_at, best=BEST):
    """A validation curve whose maximum ``best`` is at epoch ``best_at``."""
    return [best - 0.001 * abs(best_at - e) - (0.0005 if e > best_at else 0) for e in range(1, n + 1)]


def _split_1107(tmp_path):
    split = tmp_path / "split.json"
    split.write_text(json.dumps({"train": [f"S{i:07d}_lower" for i in range(1107)],
                                 "val": [f"V{i:07d}_lower" for i in range(58)], "test": []}))
    return split


def test_the_original_run_must_be_the_baselines_and_follow_a_fixed_plan(tmp_path):
    pytest.importorskip("torch")  # optional extra `train`
    split = _split_1107(tmp_path)
    base = {"config": BASE_CFG, "best_epoch": 76, "best_metric": BEST}
    orig = tmp_path / "orig" / "metrics.csv"
    _metrics(orig, _train_lrs(76, 76, shrink_from=400, spe=276), _val(76, 76))
    ok = rp.check(split, 1107, 58, expect_epochs=76, orig_metrics=orig, baseline=base, seed=43)
    assert ok["valid"] and ok["original_is_baseline_run"] and ok["original_run"]["fixed_plan_schedule"]
    # a later, unrelated run in the same folder (80 epochs, best 0.9012 at 78): not used as the reference
    foreign = tmp_path / "foreign" / "metrics.csv"
    _metrics(foreign, _train_lrs(80, 80, shrink_from=400, spe=276), _val(80, 78, best=0.9012))
    r = rp.check(split, 1107, 58, expect_epochs=76, orig_metrics=foreign, baseline=base)
    assert not r["valid"] and len(r["problems"]) == 1 and "not the run that produced the baseline" in r["problems"][0]
    assert "ORIG_RUN" in r["problems"][0] and r["original_run"].startswith("not used")
    # the baseline's run was resumed in its first epochs: the budget shrank the plan one epoch late
    late = tmp_path / "late" / "metrics.csv"
    _metrics(late, _train_lrs(76, 76, shrink_from=400, spe=276, shrink_after=3), _val(76, 76))
    r = rp.check(split, 1107, 58, expect_epochs=76, orig_metrics=late, baseline=base)
    assert not r["valid"] and "does not follow a fixed 76-epoch schedule (1 epochs differ, first 3)" in r["problems"][0]
    # 77 planned and trained, best at 76: a fixed 77-epoch replicate repeats it
    o77 = tmp_path / "o77" / "metrics.csv"
    _metrics(o77, _train_lrs(77, 77, shrink_from=400, spe=276), _val(77, 76))
    r = rp.check(split, 1107, 58, expect_epochs=76, orig_metrics=o77, baseline=base)
    assert r["problems"] == ["the original run trained 77 epochs, the replicate is set to 76: set REPL_EPOCHS=77"]
    assert rp.check(split, 1107, 58, expect_epochs=77, orig_metrics=o77, baseline=base)["valid"]
    # the baseline's own seed, and a previous attempt of this seed with another plan
    assert "SEED=42 is the baseline's own seed" in rp.check(split, baseline=base, seed=42)["problems"][0]
    prev = tmp_path / "train_seed43"
    prev.mkdir()
    (prev / "config.yaml").write_text(yaml.safe_dump({"train": dict(BASE_CFG["train"], epochs=76, seed=43),
                                                      "data": BASE_CFG["data"]}))
    r = rp.check(split, expect_epochs=77, baseline=base, previous_attempt=prev, seed=43)
    assert not r["valid"] and "would mix two learning-rate schedules" in r["problems"][0]
    assert rp.check(split, expect_epochs=76, baseline=base, previous_attempt=prev, seed=43)["valid"]


@pytest.mark.skipif(not CKPT.exists() or find_spec("torch") is None, reason="needs models/teeth3ds_v1.pt and torch")
def test_replicate_config_refuses_the_baselines_own_seed(tmp_path):
    with pytest.raises(ValueError, match="baseline's own seed"):
        rp.replicate_config(CKPT, 42, 76, "/p", "/s.json", "/o")
    assert main(["replicate-config", "--checkpoint", str(CKPT), "--seed", "42", "--epochs", "76", "--processed", "/p",
                 "--split", "/s.json", "--out-dir", "/o", "--out", str(tmp_path / "r.yaml")]) == 2
    assert not (tmp_path / "r.yaml").exists()


def test_after_training_the_replicate_must_follow_its_fixed_plan(tmp_path):
    split = _split_1107(tmp_path)
    base = {"config": BASE_CFG, "best_epoch": 76, "best_metric": BEST}
    run = tmp_path / "train_seed43"
    run.mkdir()
    (run / "config.yaml").write_text(yaml.safe_dump({"train": dict(BASE_CFG["train"], epochs=7, seed=43),
                                                     "data": BASE_CFG["data"]}))
    exp6, exp7 = rp.expected_lrs(6, 276, 2, 1e-3, 1e-5), rp.expected_lrs(7, 276, 2, 1e-3, 1e-5)
    _metrics(run / "metrics.csv", [exp7[e] for e in range(1, 8)])
    ok = rp.check(split, run_dir=run, expect_epochs=7, epoch_tolerance=0, baseline=base)
    assert ok["valid"] and ok["fixed_plan_schedule"] and ok["schedule_finished"]
    # stopped after 3 epochs of a 6-epoch plan, resumed with 7: the first epochs ran another cosine
    _metrics(run / "metrics.csv", [exp6[e] for e in (1, 2, 3)] + [exp7[e] for e in (4, 5, 6, 7)])
    r = rp.check(split, run_dir=run, expect_epochs=7, epoch_tolerance=0, baseline=base)
    assert not r["valid"] and "does not follow its fixed 7-epoch schedule (1 epochs differ, first 3" in r["problems"][0]
    # a model left from a 7-epoch run checked against 8: no tolerance when the count is fixed
    _metrics(run / "metrics.csv", [exp7[e] for e in range(1, 8)])
    assert "7 epochs trained, the baseline had 8" in rp.check(split, run_dir=run, expect_epochs=8, epoch_tolerance=0,
                                                              baseline=base)["problems"][0]


def test_replicate_check_before_and_after_training(tmp_path):
    pytest.importorskip("torch")  # optional extra `train`
    split = tmp_path / "split.json"
    split.write_text(json.dumps({"train": [f"S{i}" for i in range(1107)], "val": [f"V{i}" for i in range(58)], "test": []}))
    assert rp.check(split, 1107, 58)["valid"]
    bad = rp.check(split, 1100, 58)
    assert not bad["valid"] and "train has 1107" in bad["problems"][0]
    lrs = _train_lrs(76, 76, shrink_from=400)
    orig = tmp_path / "orig" / "metrics.csv"
    _metrics(orig, lrs)
    # before training: the original's own metrics.csv confirms 76 epochs to the end of the schedule
    before = rp.check(split, 1107, 58, expect_epochs=76, orig_metrics=orig, min_lr=1e-5)
    assert before["valid"] and before["original_run"]["epochs"] == 76 and before["original_run"]["schedule_finished"]
    _metrics(tmp_path / "o77" / "metrics.csv", _train_lrs(77, 77, shrink_from=400))
    b77 = rp.check(split, 1107, 58, expect_epochs=76, orig_metrics=tmp_path / "o77" / "metrics.csv", min_lr=1e-5)
    assert not b77["valid"] and "set REPL_EPOCHS=77" in b77["problems"][0]
    _metrics(tmp_path / "ostop" / "metrics.csv", _train_lrs(80, 76, shrink_from=400))     # stopped by max_minutes
    bstop = rp.check(split, 1107, 58, expect_epochs=76, orig_metrics=tmp_path / "ostop" / "metrics.csv", min_lr=1e-5)
    assert not bstop["valid"] and "before the end of its learning-rate schedule" in bstop["problems"][0]
    assert rp.check(split, 1107, 58, expect_epochs=76, min_lr=1e-5)["original_run"] == "original metrics.csv not on the volume"
    # after training
    _metrics(tmp_path / "run" / "metrics.csv", _train_lrs(76, 76))
    ok = rp.check(split, 1107, 58, run_dir=tmp_path / "run", expect_epochs=76, orig_metrics=orig, min_lr=1e-5)
    assert ok["valid"] and ok["epochs"] == 76 and ok["schedule_finished"] and ok["lr_schedule"]["epochs_differing"] == []
    _metrics(tmp_path / "short" / "metrics.csv", lrs[:70])
    short = rp.check(split, 1107, 58, run_dir=tmp_path / "short", expect_epochs=76, min_lr=1e-5)
    assert not short["valid"] and "70 epochs trained" in short["problems"][0]
    assert "stopped before the end" in short["problems"][1]
    _metrics(tmp_path / "other" / "metrics.csv", [x * 1.01 for x in lrs])
    other = rp.check(split, 1107, 58, run_dir=tmp_path / "other", expect_epochs=76, orig_metrics=orig)
    assert not other["valid"] and "learning rate differs" in other["problems"][0]
    # a row lost at a pod restart neither shifts the comparison nor changes the epoch count
    rows = list(csv.DictReader(open(tmp_path / "run" / "metrics.csv")))
    (tmp_path / "gap").mkdir()
    with open(tmp_path / "gap" / "metrics.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["epoch", "lr"])
        w.writeheader()
        w.writerows(r for r in rows if r["epoch"] != "40")
    gap = rp.check(split, 1107, 58, run_dir=tmp_path / "gap", expect_epochs=76, orig_metrics=orig, min_lr=1e-5)
    assert gap["valid"] and gap["epochs"] == 76 and gap["lr_schedule"]["compared_epochs"] == 75


def _index(path, names, faces=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["name", "jaw", "mesh_path", "labels_path", "n_faces_raw", "n_faces",
                                           "ignored_faces", "arch_width", "symmetry_mm", "warnings"])
        w.writeheader()
        for n in names:
            w.writerow({"name": n, "jaw": "lower", "mesh_path": f"{path.parent}/{n}.npz", "labels_path": f"/raw/{n}.json",
                        "n_faces_raw": 200000, "n_faces": (faces or {}).get(n, 16000), "ignored_faces": 0,
                        "arch_width": 52.3, "symmetry_mm": 0.41, "warnings": ""})


def test_replicate_inputs_must_be_complete_and_identical(tmp_path):
    train, val, test = [f"T{i:07d}_lower" for i in range(10)], ["V0000000_lower", "V0000001_lower"], ["X0000000_lower"]
    split = tmp_path / "split.json"
    split.write_text(json.dumps({"train": train, "val": val, "test": test}))
    proc = tmp_path / "processed"
    proc.mkdir()
    for n in train + val + test:
        (proc / f"{n}.npz").write_bytes(b"")
    _index(proc / "index.csv", train + val + test)
    _index(tmp_path / "orig" / "preprocess" / "index.csv", train + val + test, faces={"X0000000_lower": 15990})
    r = rp.check(split, processed_dir=proc, orig_index=tmp_path / "orig" / "preprocess" / "index.csv")
    assert r["valid"] and r["inputs"]["identical_to_original"] is True        # a test scan does not train
    assert rp.check(split, processed_dir=proc)["inputs"]["identical_to_original"].startswith("original preprocess")
    _index(tmp_path / "o2" / "index.csv", train + val, faces={train[3]: 15990})
    r = rp.check(split, processed_dir=proc, orig_index=tmp_path / "o2" / "index.csv")
    assert not r["valid"] and "of 1 train/val scans differ" in r["problems"][0]
    (proc / f"{train[0]}.npz").unlink()                    # alignerseg.train would skip it with a warning only
    r = rp.check(split, processed_dir=proc)
    assert not r["valid"] and r["problems"] == ["1 train scans have no preprocessed file: training would skip them"]
    assert main(["replicate-check", "--split", str(split), "--processed", str(proc), "--out", str(tmp_path / "c.json")]) == 2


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
    # a value missing in either run (no boundary without a predicted tooth) is not seed noise: no proposal
    for victim, run in ((a, "run1"), (b, "run2")):
        a, b = _runs(tmp_path, 0.0)
        rows = list(csv.DictReader(open(victim)))
        rows[5]["boundary_assd_mm"] = "nan"
        with open(victim, "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
        m = cp.calibrate_margins(a, b, n_boot=500, replicate_check={"valid": True})
        assert m["boundary_assd_mm"]["proposed_margin"] is None and m["boundary_assd_mm"]["missing_values"][run]
        assert m["miou"]["proposed_margin"] == 0.003                      # other metrics are unaffected


def _rewrite(path, rows):
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def test_no_margin_from_failures_or_gaps_in_both_runs_or_different_environments(tmp_path):
    pytest.importorskip("torch")  # optional extra `train`
    from dentalseg.bench import environment, same_environment

    a, b = _runs(tmp_path, 0.0)
    ra, rb = list(csv.DictReader(open(a))), list(csv.DictReader(open(b)))
    ra[3]["failed"] = rb[3]["failed"] = "1"                 # the same scan failed in both runs
    _rewrite(a, ra)
    _rewrite(b, rb)
    m = cp.calibrate_margins(a, b, n_boot=300, replicate_check={"valid": True})
    assert m["_failures"]["both"] == [ra[3]["name"]] and m["miou"]["proposed_margin"] is None
    a, b = _runs(tmp_path, 0.0)
    ra, rb = list(csv.DictReader(open(a))), list(csv.DictReader(open(b)))
    ra[7]["boundary_assd_mm"] = rb[7]["boundary_assd_mm"] = "nan"     # no boundary in either run
    _rewrite(a, ra)
    _rewrite(b, rb)
    m = cp.calibrate_margins(a, b, n_boot=300, replicate_check={"valid": True})
    assert m["boundary_assd_mm"]["proposed_margin"] is None and m["boundary_assd_mm"]["missing_values"]["both"]
    assert m["miou"]["proposed_margin"] == 0.003
    env = environment("cpu", "baseline")
    assert set(env) == {"code_sha256", "torch", "numpy", "device", "mode"} and env["device"] == "cpu"
    assert env["code_sha256"] == environment("cpu", "baseline")["code_sha256"]
    s1, s2 = {"environment": env}, {"environment": dict(env, device="NVIDIA RTX A6000")}
    assert same_environment(s1, dict(s1)) == (True, {})
    assert same_environment(s1, s2) == (False, {"device": ["cpu", "NVIDIA RTX A6000"]})
    assert same_environment(s1, {"model": {}})[0] is False                       # an older summary without a record
    a, b = _runs(tmp_path, 0.0)
    m = cp.calibrate_margins(a, b, n_boot=300, replicate_check={"valid": True}, environments=(s1, s2))
    assert m["_environment"]["same"] is False and m["miou"]["proposed_margin"] is None
    m = cp.calibrate_margins(a, b, n_boot=300, replicate_check={"valid": True}, environments=(s1, s1))
    assert m["_environment"]["same"] is True and m["miou"]["proposed_margin"] == 0.003
    for name, summ in (("s1.json", s1), ("s2.json", s2)):
        (tmp_path / name).write_text(json.dumps(summ))
    assert main(["same-environment", str(tmp_path / "s1.json"), str(tmp_path / "s1.json")]) == 0
    assert main(["same-environment", str(tmp_path / "s1.json"), str(tmp_path / "s2.json")]) == 2
    assert main(["calibrate-margins", str(a), str(b), "--out", str(tmp_path / "m.json"),
                 "--env1", str(tmp_path / "s1.json"), "--env2", str(tmp_path / "s2.json")]) == 0
    assert json.loads((tmp_path / "m.json").read_text())["miou"]["proposed_margin"] is None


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
    res = cp.compare(a, tmp_path / "b2.csv", n_boot=1000, clean_names=clean, margins=cp.START_MARGINS)
    assert res["metrics"]["miou"]["not_worse"] is True and not res["not_worse_failed"]     # official rows pass
    assert res["clean"]["metrics"]["miou"]["not_worse"] is False
    assert res["open_questions"] and "patient-clean subset: miou" in res["open_questions"][0]
    (tmp_path / "clean.txt").write_text("\n".join(clean))
    (tmp_path / "start.json").write_text(json.dumps(cp.START_MARGINS))
    code = main(["compare", str(a), str(tmp_path / "b2.csv"), "--out", str(tmp_path / "c.md"),
                 "--clean-list", str(tmp_path / "clean.txt"), "--margins", str(tmp_path / "start.json")])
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
def test_jaw_check_v0_flags_a_contradiction_without_renumbering(seed):
    res = _res("upper", seed)
    flag, g = jaw_check_v0(res, "upper")
    assert flag is None and g["jaw"] == "upper"
    flag, g = jaw_check_v0(res, "lower")                    # the same scan named as a lower jaw
    assert flag["code"] == "jaw_label_conflict" and flag["severity"] == "review" and "not changed" in flag["reason"]
    assert jaw_check_v0({"labels": []}, "lower") == (None, {})


@pytest.mark.parametrize("seed", [0, 1])
def test_jaw_check_v1_is_symmetric_and_never_renumbers(seed):
    """CONV-04 v1 (D-43, G-38) with the packaged model: whatever it decides for a scan, the swapped name gets the
    mirror decision (agree <-> conflict) or both names stay unverified; labels are never touched."""
    res = _res("upper", seed)
    before = res["decimated"]["classes"].copy()
    (fu, ou), (fl, ol) = jaw_check(res, "upper"), jaw_check(res, "lower")
    pair = (ou["decision"], ol["decision"])
    assert pair in {("agree", "conflict"), ("conflict", "agree"), ("unsure", "unsure")}
    for flag, out in ((fu, ou), (fl, ol)):
        code = {"agree": None, "conflict": "jaw_label_conflict", "unsure": "jaw_label_unverified"}[out["decision"]]
        assert (flag or {}).get("code") == code
        if flag:
            assert flag["severity"] == "review" and len(flag["reason"]) <= 300
    assert np.array_equal(res["decimated"]["classes"], before)
    res["report"] = {"orientation": {"front_checks_agree": False}}       # the frame's front checks disagree
    flag, out = jaw_check(res, "upper")
    assert out["decision"] == "unsure" and flag["code"] == "jaw_label_unverified" and "front checks" in flag["reason"]


def test_jaw_check_v1_that_cannot_run_leaves_the_name_unverified():
    flag, out = jaw_check({"labels": []}, "lower")          # no decimated mesh: no features
    assert flag["code"] == "jaw_label_unverified" and "could not run" in flag["reason"]
    assert out["decision"] == "unsure" and out["error"].startswith("KeyError")


# ------------------------------------------------------------------ G-20 refusal journal
@pytest.mark.skipif(not CKPT.exists() or find_spec("torch") is None, reason="needs models/teeth3ds_v1.pt and torch")
def test_refusals_are_counted_in_a_journal(tmp_path, capsys):
    V, F, cls, _ = generate_jaw("lower", np.random.default_rng(2))
    save_ply(tmp_path / "in" / "RRRRRRRR_lower.ply", V / 10.0, F)        # cm: refused, unit not stated
    assert main(["predict", str(tmp_path / "in"), "--out", str(tmp_path / "out"), "--checkpoint", str(CKPT),
                 "--device", "cpu"]) == 0
    rows = list(csv.DictReader(open(tmp_path / "out" / "refusals.csv")))
    assert rows == [{"scan_id": "RRRRRRRR_lower", "code": "unusual_arch_size", "reason": rows[0]["reason"]}]
    assert "declare the unit" in rows[0]["reason"] and "refused: 1 of 1" in capsys.readouterr().out
