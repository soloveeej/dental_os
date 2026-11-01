"""Train / val / test splits grouped by patient (both jaws of a patient stay together)."""

from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np


_SCAN_SUFFIX = re.compile(r"_(upper|lower)\d*$|_unknown\d+$")


def patient_of(name: str) -> str:
    """Patient part of a scan name: <ID>_upper, <ID>_lower2 (later visit), <ID>_unknown1 -> <ID>.
    All scans of a patient (both jaws, every visit) therefore land in the same subset."""
    return _SCAN_SUFFIX.sub("", name)


def make_split(names, val_frac: float = 0.1, test_frac: float = 0.1, seed: int = 42,
               fixed_test: list[str] | None = None) -> dict:
    names = sorted(set(names))
    fixed_test = set(fixed_test or [])
    test_patients = {patient_of(n) for n in fixed_test}
    patients = sorted({patient_of(n) for n in names} - test_patients)
    rng = np.random.default_rng(seed)
    rng.shuffle(patients)
    n_test = 0 if fixed_test else int(round(test_frac * len(patients)))
    n_val = max(1, int(round(val_frac * len(patients)))) if val_frac > 0 else 0
    test_p = set(patients[:n_test]) | test_patients
    val_p = set(patients[n_test:n_test + n_val])
    split = {"train": [], "val": [], "test": []}
    for n in names:
        p = patient_of(n)
        key = "test" if p in test_p else "val" if p in val_p else "train"
        split[key].append(n)
    return split


def split_from_teeth3ds(split_dir, names, val_frac: float = 0.05, seed: int = 42, val_by: str = "patient") -> dict:
    """The official Teeth3DS split exactly as ``import-teeth3ds`` makes it: the lists are per scan
    (a patient's upper jaw can be in training and the lower in testing), validation scans come out of
    training. teeth3ds_v1 was trained on this split, so its test scans (591) are ones it never saw.
    Grouping by patient instead (as before 31.10.2026) moved 364 of its training scans into the test
    set and made a model started from it look better than it is.
    Validation is carved by patient since dental-seg Phase 1 (D-34); ``val_by="scan"`` reproduces the
    split of teeth3ds_v1 / main_v1."""
    from .teeth3ds import make_split as official_split

    split, _ = official_split(sorted(set(names)), split_dir, val_frac=val_frac, seed=seed, val_by=val_by)
    return split


def write_split(path, split: dict) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as fh:
        json.dump(split, fh, indent=1)


def merge_splits(parts) -> dict:
    """Union of several split files: ``parts`` = [(path, train_repeat), ...]. Training scans of
    a part are listed ``train_repeat`` times (oversampling a small dataset); val and test once.
    Scan names must be unique across the parts (training data is looked up by name)."""
    merged = {"train": [], "val": [], "test": []}
    owner = {}
    for path, repeat in parts:
        with open(path) as fh:
            sp = json.load(fh)
        for subset in ("train", "val", "test"):
            for n in sp.get(subset, []):
                if n in owner and owner[n] != str(path):
                    raise ValueError(f"scan name {n!r} is in both {owner[n]} and {path}")
                owner[n] = str(path)
            merged[subset] += list(sp.get(subset, [])) * (max(1, int(repeat)) if subset == "train" else 1)
    return merged
