"""Seed replicate of a trained model for the non-inferiority margins (T-20, G-19).

The replicate must differ from the baseline only in the training seed: same train/val split, same
hyper-parameters, same learning-rate schedule and the same number of epochs. A time budget does not give
that (a slower pod fits fewer epochs, and the cosine schedule follows the budget), so the replicate uses
the configuration stored in the baseline checkpoint with a fixed epoch count and no time budget or stop.

In aligner-seg the budget shrinks the planned epochs once, after the two warm-up epochs, and the cosine
then runs over the planned count; warm-up does not depend on the plan. A run with the same planned count
from the start therefore has the same learning rate at every step. ``check`` verifies the recipe before
training (split) and after it (epochs, and the per-epoch learning rate against the original run's
``metrics.csv`` when that file is still on the pod volume).
"""

from __future__ import annotations

import copy
import csv
import json
from pathlib import Path


def stored_config(checkpoint) -> dict:
    import torch

    ck = torch.load(checkpoint, map_location="cpu", weights_only=False)
    cfg = ck.get("config")
    if not isinstance(cfg, dict) or "train" not in cfg:
        raise ValueError("the checkpoint carries no training configuration")
    return cfg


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
    new = copy.deepcopy(cfg)
    t = new["train"]
    t.update(seed=int(seed), epochs=int(epochs), time_budget_minutes=None, max_minutes=None, out_dir=str(out_dir))
    new["data"].update(processed_dirs=[str(processed_dir)], split_file=str(split_file))
    new["experiment"] = f"{cfg.get('experiment', 'model')}_seed{seed}"
    a, b = _flat(cfg), _flat(new)
    diff = {k: [a.get(k), b.get(k)] for k in sorted(set(a) | set(b)) if a.get(k) != b.get(k)}
    return new, diff


def _rows(path) -> list[dict]:
    with open(path, newline="") as fh:
        return list(csv.DictReader(fh))


def check(split_file, expect_train: int | None = None, expect_val: int | None = None, orig_split=None,
          run_dir=None, expect_epochs: int | None = None, epoch_tolerance: int = 1, orig_metrics=None) -> dict:
    """Is the replicate a pure seed replicate? ``run_dir`` None = before training (split only)."""
    sp = json.loads(Path(split_file).read_text())
    res = {"split": {"train": len(sp.get("train", [])), "val": len(sp.get("val", []))}, "problems": []}
    if expect_train is not None and res["split"]["train"] != expect_train:
        res["problems"].append(f"train has {res['split']['train']} scans, the baseline had {expect_train}")
    if expect_val is not None and res["split"]["val"] != expect_val:
        res["problems"].append(f"val has {res['split']['val']} scans, the baseline had {expect_val}")
    if orig_split and Path(orig_split).exists():
        o = json.loads(Path(orig_split).read_text())
        same = all(sorted(o.get(k, [])) == sorted(sp.get(k, [])) for k in ("train", "val"))
        res["split"]["identical_to_original"] = same
        if not same:
            res["problems"].append("train/val lists differ from the original run's split.json")
    else:
        res["split"]["identical_to_original"] = "original split.json not on the volume: counts compared only"
    if run_dir is not None:
        rows = _rows(Path(run_dir) / "metrics.csv")
        epochs = len(rows)
        res["epochs"] = epochs
        if expect_epochs is not None and abs(epochs - expect_epochs) > epoch_tolerance:
            res["problems"].append(f"{epochs} epochs trained, the baseline had {expect_epochs} (tolerance ±{epoch_tolerance})")
        if orig_metrics and Path(orig_metrics).exists():
            orig = _rows(orig_metrics)
            n = min(len(orig), len(rows))
            bad = [i + 1 for i in range(n)
                   if abs(float(orig[i]["lr"]) - float(rows[i]["lr"])) > 1e-6 * max(abs(float(orig[i]["lr"])), 1e-12)]
            res["lr_schedule"] = {"compared_epochs": n, "original_epochs": len(orig), "epochs_differing": bad[:10]}
            if len(orig) != len(rows):
                res["problems"].append(f"the original run trained {len(orig)} epochs, the replicate {len(rows)}")
            if bad:
                res["problems"].append(f"learning rate differs from the original at {len(bad)} epochs (first: {bad[0]})")
        else:
            res["lr_schedule"] = "original metrics.csv not on the volume: schedule follows from the fixed epoch count"
    res["valid"] = not res["problems"]
    return res
