"""Seed replicate of a trained model for the non-inferiority margins (T-20, G-19).

The replicate must differ from the baseline only in the training seed: same train/val split, same
hyper-parameters, same learning-rate schedule and the same number of epochs. A time budget does not give
that (a slower pod fits fewer epochs, and the cosine schedule follows the budget), so the replicate uses
the configuration stored in the baseline checkpoint with a fixed epoch count and no time budget or stop.

In aligner-seg the budget shrinks the planned epochs once, two epochs after the start of a training session
(the end of warm-up for an uninterrupted run), and the cosine then runs over the planned count; warm-up
does not depend on the plan. A run with the same planned count from the start therefore has the same
learning rate at every step, which ``expected_lrs`` reproduces from the configuration alone. The exported
checkpoint keeps only the best epoch (76 for teeth3ds_v1, validated every epoch) and its validation mIoU,
not the planned count; when the original run's ``metrics.csv`` is still on the pod volume, that pair
identifies the run (so a later, unrelated run in the same folder is never used as the reference) and its
learning-rate column tells whether a fixed-epoch replicate can repeat it.

``check`` runs before training (split; every train/val scan preprocessed and, with the original run, the
same preprocessed data; the original's epoch count and schedule; a previous attempt of the same seed with
another plan, which a resume would mix into one run) and after it (epochs, and the learning rate of every
epoch against the schedule the configuration implies and against the original's).
"""

from __future__ import annotations

import copy
import csv
import json
import math
from pathlib import Path

ORIG_RUN_HINT = "set ORIG_RUN to the folder of the run that produced the baseline, or ORIG_RUN=none to go without it"


def _load(checkpoint) -> dict:
    import torch

    return torch.load(checkpoint, map_location="cpu", weights_only=True)    # brief §7 (audit P3-03)


def stored_config(checkpoint) -> dict:
    cfg = _load(checkpoint).get("config")
    if not isinstance(cfg, dict) or "train" not in cfg:
        raise ValueError("the checkpoint carries no training configuration")
    return cfg


def baseline_info(checkpoint) -> dict:
    """The training configuration stored in the baseline checkpoint, and its best epoch (1-based) with that
    epoch's validation mIoU: the fingerprint the original run's metrics.csv must carry."""
    ck = _load(checkpoint)
    cfg = ck.get("config")
    if not isinstance(cfg, dict) or "train" not in cfg:
        raise ValueError("the checkpoint carries no training configuration")
    return {"config": cfg,
            "best_epoch": int(ck["epoch"]) + 1 if ck.get("epoch") is not None else None,
            "best_metric": float(ck["best_metric"]) if ck.get("best_metric") is not None else None}


def _flat(d, prefix=""):
    out = {}
    for k, v in d.items():
        key = f"{prefix}{k}"
        if isinstance(v, dict):
            out.update(_flat(v, key + "."))
        else:
            out[key] = v
    return out


def replicate_config(checkpoint, seed: int, epochs: int, processed_dir, split_file, out_dir) -> tuple[dict, dict]:
    """(new config, {key: [stored, new]} for every key that differs)."""
    cfg = stored_config(checkpoint)
    if int(seed) == int(cfg["train"]["seed"]):
        raise ValueError(f"seed {seed} is the baseline's own seed: a replicate needs another one")
    new = copy.deepcopy(cfg)
    t = new["train"]
    t.update(seed=int(seed), epochs=int(epochs), time_budget_minutes=None, max_minutes=None, out_dir=str(out_dir))
    new["data"].update(processed_dirs=[str(processed_dir)], split_file=str(split_file))
    new["experiment"] = f"{cfg.get('experiment', 'model')}_seed{seed}"
    a, b = _flat(cfg), _flat(new)
    diff = {k: [a.get(k), b.get(k)] for k in sorted(set(a) | set(b)) if a.get(k) != b.get(k)}
    return new, diff


# ------------------------------------------------------------------ learning-rate schedule
def steps_per_epoch(n_train: int, batch_size: int) -> int:
    """len(DataLoader) in alignerseg.train: drop_last when there are more scans than one batch."""
    n_train, batch_size = int(n_train), int(batch_size)
    return n_train // batch_size if n_train > batch_size else 1


def expected_lrs(epochs: int, n_steps: int, warmup_epochs: float, lr: float, min_lr: float) -> dict[int, float]:
    """{epoch: learning rate logged at its end} of alignerseg.train for a plan of ``epochs`` fixed from the
    start: the same lambda and LambdaLR stepping (tests/dentalseg/test_ds_gate_decisions.py fails if
    train.py's schedule changes without this mirror)."""
    warm = int(float(warmup_epochs) * n_steps)
    floor = float(min_lr) / float(lr)
    total = int(epochs) * n_steps
    out = {}
    for e in range(1, int(epochs) + 1):
        step = e * n_steps
        if step < warm:
            lam = (step + 1) / max(warm, 1)
        else:
            prog = min(1.0, (step - warm) / max(total - warm, 1))
            lam = floor + (1 - floor) * 0.5 * (1 + math.cos(math.pi * prog))
        out[e] = float(lr) * lam
    return out


def schedule_for(train_cfg: dict, data_cfg: dict, split: dict, epochs: int) -> dict[int, float]:
    n_train = sum(len(split.get(s, [])) for s in data_cfg.get("train_subsets", ["train"]))
    return expected_lrs(epochs, steps_per_epoch(n_train, train_cfg["batch_size"]), train_cfg["warmup_epochs"],
                        train_cfg["lr"], train_cfg["min_lr"])


def _differing(logged: dict[int, float], expected: dict[int, float]) -> list[int]:
    return [e for e in sorted(set(logged) | set(expected))
            if e not in logged or e not in expected
            or abs(logged[e] - expected[e]) > 1e-6 * max(abs(expected[e]), 1e-12)]


def _at_floor(lr: float, min_lr: float) -> bool:
    """The cosine reaches min_lr exactly at the end of the planned last epoch; one epoch earlier it is still
    about 4 % above it for a 76-epoch plan (0.15 % for 400), so 1e-6 relative separates a finished schedule
    from a run stopped before the end of its plan."""
    return abs(lr - min_lr) <= 1e-6 * abs(min_lr)


# ------------------------------------------------------------------ files
def _rows(path) -> list[dict]:
    with open(path, newline="") as fh:
        return list(csv.DictReader(fh))


def _by_epoch(rows, col: str) -> dict[int, float]:
    """{epoch: value} keyed by the epoch column, so a row lost at a pod restart cannot shift a comparison."""
    out = {}
    for r in rows:
        try:
            out[int(float(r["epoch"]))] = float(r[col])
        except (KeyError, TypeError, ValueError):
            continue
    return out


def _lr_by_epoch(path) -> dict[int, float]:
    return _by_epoch(_rows(path), "lr")


def _train_cfg_of(run_dir) -> dict | None:
    """The configuration a training run actually used (alignerseg.train writes it at the start)."""
    p = Path(run_dir) / "config.yaml"
    if not p.exists():
        return None
    import yaml

    try:
        cfg = yaml.safe_load(p.read_text())
        return cfg if isinstance(cfg, dict) and "train" in cfg else None
    except yaml.YAMLError:
        return None


def _fingerprint_mismatch(rows, best_epoch: int, best_metric: float) -> str | None:
    """None when metrics.csv is the run that produced the checkpoint: its best validation mIoU, at the
    checkpoint's epoch, is exactly the checkpoint's (both written from the same float)."""
    val = _by_epoch(rows, "val_miou")
    if best_epoch not in val:
        return f"no validation row for the checkpoint's best epoch {best_epoch}"
    if abs(val[best_epoch] - best_metric) > 1e-12:
        return f"epoch {best_epoch} has val mIoU {val[best_epoch]!r}, the checkpoint {best_metric!r}"
    better = sorted(e for e, v in val.items() if v > best_metric)
    if better:
        return f"epoch {better[0]} has a higher val mIoU than the checkpoint's best"
    return None


INDEX_DATA_COLUMNS = ("jaw", "n_faces_raw", "n_faces", "ignored_faces", "arch_width", "symmetry_mm")


def _index_rows(path) -> dict[str, tuple]:
    """{scan: the data-describing columns of preprocess/index.csv} (paths and warning texts left out)."""
    return {r.get("name", ""): tuple(r.get(k, "") for k in INDEX_DATA_COLUMNS) for r in _rows(path)}


def _inputs(sp: dict, processed_dir, orig_index, problems: list) -> dict:
    """Training silently skips split scans without a preprocessed file (alignerseg.train.resolve_files), so
    a replicate on a thinner set would still show a 1107/58 split: every train/val scan must have its .npz,
    and, when the original run's copy of preprocess/index.csv is on the volume, the same preprocessed data."""
    pdir = Path(processed_dir)
    have = {p.stem for p in pdir.glob("*.npz")}
    want = {k: list(sp.get(k, [])) for k in ("train", "val")}
    inp = {"npz_files": len(have)}
    for k, names in want.items():
        lost = sorted(set(names) - have)
        inp[f"{k}_without_file"] = len(lost)
        if lost:
            problems.append(f"{len(lost)} {k} scans have no preprocessed file: training would skip them")
    idx = pdir / "index.csv"
    if orig_index and Path(orig_index).exists() and idx.exists():
        a, b = _index_rows(orig_index), _index_rows(idx)
        diff = sorted(n for n in set(want["train"]) | set(want["val"]) if a.get(n) != b.get(n))
        inp["identical_to_original"] = not diff
        inp["scans_differing"] = len(diff)
        if diff:
            problems.append(f"the preprocessed data of {len(diff)} train/val scans differ from the original "
                            "run's (preprocess/index.csv)")
    else:
        inp["identical_to_original"] = "original preprocess/index.csv not on the volume"
    return inp


# ------------------------------------------------------------------ the check
def check(split_file, expect_train: int | None = None, expect_val: int | None = None, orig_split=None,
          run_dir=None, expect_epochs: int | None = None, epoch_tolerance: int = 1, orig_metrics=None,
          min_lr: float | None = None, processed_dir=None, orig_index=None, baseline: dict | None = None,
          previous_attempt=None, seed: int | None = None) -> dict:
    """Is the replicate a pure seed replicate?

    ``run_dir`` None = before training. ``baseline`` = ``baseline_info(checkpoint)``: identifies the
    original run's metrics.csv and gives the configuration whose schedule the original must follow
    (``min_lr`` alone still allows the end-of-schedule check). ``previous_attempt`` = the training folder
    of this seed, if an attempt already started there. ``run_dir`` = the replicate's training folder after
    training.
    """
    sp = json.loads(Path(split_file).read_text())
    problems: list[str] = []
    res: dict = {"split": {"train": len(sp.get("train", [])), "val": len(sp.get("val", []))}, "problems": problems}
    cfg = (baseline or {}).get("config")
    if cfg is not None:
        min_lr = float(cfg["train"]["min_lr"])
        if seed is not None and int(seed) == int(cfg["train"]["seed"]):
            problems.append(f"SEED={seed} is the baseline's own seed: a replicate needs another one")

    # the original run folder: trusted only if its metrics.csv carries the checkpoint's best epoch
    orig_rows = _rows(orig_metrics) if orig_metrics and Path(orig_metrics).exists() else None
    trusted = True
    if orig_rows and baseline and baseline.get("best_epoch") and baseline.get("best_metric") is not None:
        why = _fingerprint_mismatch(orig_rows, baseline["best_epoch"], baseline["best_metric"])
        res["original_is_baseline_run"] = why is None
        if why:
            trusted = False
            problems.append(f"the original run folder is not the run that produced the baseline checkpoint ({why}): "
                            + ORIG_RUN_HINT)

    if expect_train is not None and res["split"]["train"] != expect_train:
        problems.append(f"train has {res['split']['train']} scans, the baseline had {expect_train}")
    if expect_val is not None and res["split"]["val"] != expect_val:
        problems.append(f"val has {res['split']['val']} scans, the baseline had {expect_val}")
    if trusted and orig_split and Path(orig_split).exists():
        o = json.loads(Path(orig_split).read_text())
        same = all(sorted(o.get(k, [])) == sorted(sp.get(k, [])) for k in ("train", "val"))
        res["split"]["identical_to_original"] = same
        if not same:
            problems.append("train/val lists differ from the original run's split.json")
    else:
        res["split"]["identical_to_original"] = ("original split.json not on the volume: counts compared only" if trusted
                                                 else "not compared: the original run folder is not the baseline's")
    if processed_dir is not None:
        res["inputs"] = _inputs(sp, processed_dir, orig_index if trusted else None, problems)

    orig = _by_epoch(orig_rows, "lr") if orig_rows and trusted else {}
    if orig:
        last = max(orig)
        o = res["original_run"] = {"epochs": last, "rows": len(orig), "last_lr": orig[last],
                                   "schedule_finished": _at_floor(orig[last], min_lr) if min_lr is not None else None,
                                   "epochs_without_row": sorted(set(range(1, last + 1)) - set(orig))[:10]}
        if cfg is not None:
            # does the original follow a fixed-plan schedule at all? (not if it was resumed during its first
            # two epochs - the budget then shrank the plan one epoch late - or stopped before the end of its plan)
            bad = _differing(orig, schedule_for(cfg["train"], cfg["data"], sp, last))
            o["fixed_plan_schedule"] = not bad
            if bad:
                problems.append(f"the original run's learning rate does not follow a fixed {last}-epoch schedule "
                                f"({len(bad)} epochs differ, first {bad[0]}): no fixed-epoch replicate repeats it")
        elif o["schedule_finished"] is False:
            problems.append(f"the original run stopped before the end of its learning-rate schedule (last lr "
                            f"{orig[last]:.3g}, floor {min_lr:.3g}): its planned epoch count is unknown")
        if (run_dir is None and expect_epochs is not None and last != expect_epochs
                and o.get("fixed_plan_schedule") is not False):
            problems.append(f"the original run trained {last} epochs, the replicate is set to {expect_epochs}: "
                            f"set REPL_EPOCHS={last}")
    else:
        res["original_run"] = ("original metrics.csv not on the volume" if trusted
                               else "not used: the original run folder is not the baseline's")

    if previous_attempt is not None and run_dir is None:
        prev = _train_cfg_of(previous_attempt)
        if prev is not None:
            pe = int(prev["train"].get("epochs", -1))
            res["previous_attempt"] = {"planned_epochs": pe}
            if expect_epochs is not None and pe != expect_epochs:
                problems.append(f"a previous attempt of this seed planned {pe} epochs: resuming it with {expect_epochs} "
                                f"would mix two learning-rate schedules in one run; move {Path(previous_attempt).name} "
                                "away or use another SEED")

    if run_dir is not None:
        rep = _lr_by_epoch(Path(run_dir) / "metrics.csv")
        epochs = max(rep) if rep else 0
        res["epochs"] = epochs
        if expect_epochs is not None and abs(epochs - expect_epochs) > epoch_tolerance:
            problems.append(f"{epochs} epochs trained, the baseline had {expect_epochs} (tolerance ±{epoch_tolerance})")
        used = _train_cfg_of(run_dir)
        floor = float(used["train"]["min_lr"]) if used else min_lr
        if rep and floor is not None:
            res["schedule_finished"] = _at_floor(rep[epochs], floor)
            if not res["schedule_finished"]:
                problems.append(f"the replicate stopped before the end of its learning-rate schedule "
                                f"(last lr {rep[epochs]:.3g}, floor {floor:.3g})")
        if used and rep:
            if cfg is not None and int(used["train"]["seed"]) == int(cfg["train"]["seed"]):
                problems.append(f"the replicate used the baseline's own seed {used['train']['seed']}")
            plan = int(used["train"]["epochs"])
            bad = _differing(rep, schedule_for(used["train"], used["data"], sp, plan))
            res["fixed_plan_schedule"] = not bad
            if bad:
                problems.append(f"the replicate's learning rate does not follow its fixed {plan}-epoch schedule "
                                f"({len(bad)} epochs differ, first {bad[0]}; e.g. resumed with another plan)")
        if orig:
            common = sorted(set(orig) & set(rep))
            bad = [e for e in common if abs(orig[e] - rep[e]) > 1e-6 * max(abs(orig[e]), 1e-12)]
            res["lr_schedule"] = {"compared_epochs": len(common), "original_epochs": max(orig),
                                  "epochs_differing": bad[:10]}
            if max(orig) != epochs:
                problems.append(f"the original run trained {max(orig)} epochs, the replicate {epochs}")
            if bad:
                problems.append(f"learning rate differs from the original at {len(bad)} epochs (first: {bad[0]})")
        else:
            res["lr_schedule"] = ("original metrics.csv not on the volume: schedule checked against the fixed "
                                  "epoch count only")
    res["valid"] = not problems
    return res
