"""Seed replicate of a trained model for the non-inferiority margins (T-20, G-19).

The replicate must differ from the baseline only in the training seed: same train/val split, same
hyper-parameters, same learning-rate schedule and the same number of epochs. A time budget does not give
that (a slower pod fits fewer epochs, and the cosine schedule follows the budget), so the replicate uses
the configuration stored in the baseline checkpoint with a fixed epoch count and no time budget or stop.

In aligner-seg the budget shrinks the planned epochs once, after the two warm-up epochs, and the cosine
then runs over the planned count; warm-up does not depend on the plan. A run with the same planned count
from the start therefore has the same learning rate at every step. The exported checkpoint keeps only the
best epoch (76 for teeth3ds_v1, validated every epoch), not the planned count, so ``check`` verifies the
recipe before training (split; every train/val scan preprocessed, and the same preprocessed data as the
original's; and, when the original run's ``metrics.csv`` is still on the pod volume, that the original
trained exactly that many epochs to the end of its schedule) and after it (epochs, the replicate's schedule
finished, and the learning rate of every epoch against the original's).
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


def _lr_by_epoch(path) -> dict[int, float]:
    """{epoch: learning rate at the end of that epoch} from a metrics.csv (keyed by the epoch column, so a
    row lost at a pod restart cannot shift the comparison)."""
    out = {}
    for r in _rows(path):
        try:
            out[int(float(r["epoch"]))] = float(r["lr"])
        except (KeyError, TypeError, ValueError):
            continue
    return out


def _at_floor(lr: float, min_lr: float) -> bool:
    """The cosine reaches min_lr exactly at the end of the planned last epoch; one epoch earlier it is still
    about 4 % above it for a 76-epoch plan (0.15 % for 400), so 1e-6 relative separates a finished schedule
    from a run stopped before the end of its plan."""
    return abs(lr - min_lr) <= 1e-6 * abs(min_lr)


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


def _min_lr_of(run_dir) -> float | None:
    p = Path(run_dir) / "config.yaml"
    if not p.exists():
        return None
    import yaml

    try:
        return float(yaml.safe_load(p.read_text())["train"]["min_lr"])
    except (KeyError, TypeError, ValueError):
        return None


def check(split_file, expect_train: int | None = None, expect_val: int | None = None, orig_split=None,
          run_dir=None, expect_epochs: int | None = None, epoch_tolerance: int = 1, orig_metrics=None,
          min_lr: float | None = None, processed_dir=None, orig_index=None) -> dict:
    """Is the replicate a pure seed replicate?

    ``run_dir`` None = before training: the split; with ``processed_dir``, that every train/val scan has
    its preprocessed file and (with ``orig_index``) the same preprocessed data as the original run; and,
    when the original run's metrics.csv is still on the volume, that the original trained exactly
    ``expect_epochs`` epochs to the end of its learning-rate schedule (``min_lr`` = its floor) - so a wrong
    recipe stops the replicate before hours of training. After training also: epochs, the replicate's own
    schedule finished, and the learning rate of every epoch against the original's.
    """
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
    if processed_dir is not None:
        res["inputs"] = _inputs(sp, processed_dir, orig_index, res["problems"])

    orig = _lr_by_epoch(orig_metrics) if orig_metrics and Path(orig_metrics).exists() else None
    if orig:
        last = max(orig)
        res["original_run"] = {"epochs": last, "rows": len(orig), "last_lr": orig[last],
                               "schedule_finished": _at_floor(orig[last], min_lr) if min_lr is not None else None,
                               "epochs_without_row": sorted(set(range(1, last + 1)) - set(orig))[:10]}
        if res["original_run"]["schedule_finished"] is False:
            res["problems"].append(f"the original run stopped before the end of its learning-rate schedule (last lr "
                                   f"{orig[last]:.3g}, floor {min_lr:.3g}): its planned epoch count is unknown")
        if run_dir is None and expect_epochs is not None and last != expect_epochs:
            res["problems"].append(f"the original run trained {last} epochs, the replicate is set to {expect_epochs}: "
                                   f"set REPL_EPOCHS={last} if that run is the baseline")
    else:
        res["original_run"] = "original metrics.csv not on the volume"

    if run_dir is not None:
        rep = _lr_by_epoch(Path(run_dir) / "metrics.csv")
        epochs = max(rep) if rep else 0
        res["epochs"] = epochs
        if expect_epochs is not None and abs(epochs - expect_epochs) > epoch_tolerance:
            res["problems"].append(f"{epochs} epochs trained, the baseline had {expect_epochs} (tolerance ±{epoch_tolerance})")
        floor = _min_lr_of(run_dir)
        floor = min_lr if floor is None else floor
        if rep and floor is not None:
            res["schedule_finished"] = _at_floor(rep[epochs], floor)
            if not res["schedule_finished"]:
                res["problems"].append(f"the replicate stopped before the end of its learning-rate schedule "
                                       f"(last lr {rep[epochs]:.3g}, floor {floor:.3g})")
        if orig:
            common = sorted(set(orig) & set(rep))
            bad = [e for e in common if abs(orig[e] - rep[e]) > 1e-6 * max(abs(orig[e]), 1e-12)]
            res["lr_schedule"] = {"compared_epochs": len(common), "original_epochs": max(orig),
                                  "epochs_differing": bad[:10]}
            if max(orig) != epochs:
                res["problems"].append(f"the original run trained {max(orig)} epochs, the replicate {epochs}")
            if bad:
                res["problems"].append(f"learning rate differs from the original at {len(bad)} epochs (first: {bad[0]})")
        else:
            res["lr_schedule"] = "original metrics.csv not on the volume: schedule follows from the fixed epoch count"
    res["valid"] = not res["problems"]
    return res
