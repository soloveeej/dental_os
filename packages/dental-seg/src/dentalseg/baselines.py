"""The training split of a frozen baseline, for the leakage assertion of its reproduction (CONV-09).

``main_v1`` was trained on Teeth3DS+ (the import split of teeth3ds_v1) plus Poseidon3D, whose training scans
were listed three times (``merge-splits``). Its checkpoint stores the path of that split; on a pod volume
that still holds the original run folder, the split there is used, but only when the folder's
``train/metrics.csv`` carries the checkpoint's fingerprint (best epoch and its validation mIoU, as for the
replicate of teeth3ds_v1, D-39), since a later run in the same folder would have written another split.
Otherwise the split is rebuilt from the same imports and its counts are compared with the counts recorded
for the original run. Either way the report says which split the assertion used.
"""

from __future__ import annotations

import json
from pathlib import Path

from .replicate import _fingerprint_mismatch, _rows, baseline_info


def _counts(sp: dict) -> dict:
    return {s: len(sp.get(s, [])) for s in ("train", "val", "test")}


def _sets(sp: dict) -> dict:
    return {s: set(sp.get(s, [])) for s in ("train", "val", "test")}


def _original(folder: Path, stored, out_dir, info) -> tuple[dict | None, str | None]:
    """(split, None) when ``folder`` holds this checkpoint's run, else (None, why not)."""
    split_path = folder / Path(stored or "split.json").name
    if not split_path.exists():
        return None, f"{folder}: no {split_path.name}"
    metrics = folder / Path(out_dir).name / "metrics.csv" if out_dir else folder / "train" / "metrics.csv"
    if not metrics.exists():
        return None, f"{folder}: no {metrics.relative_to(folder)}, cannot tell it is this checkpoint's run"
    why = _fingerprint_mismatch(_rows(metrics), info["best_epoch"], info["best_metric"])
    if why:
        return None, f"{folder}: another run ({why})"
    return json.loads(split_path.read_text(encoding="utf-8")), None


def training_split(checkpoint, rebuilt=None, orig_runs=None, expect: dict | None = None) -> tuple[dict, dict]:
    """(split, report). ``orig_runs``: candidate folders of the original run, tried in order (default: the
    folder of the split path stored in the checkpoint) - e.g. the run folder still on the volume and the
    extracted results archive of that run; ``rebuilt``: a split.json made from the current imports;
    ``expect``: the counts recorded for the original run."""
    info = baseline_info(checkpoint)
    cfg = info["config"]
    stored = cfg.get("data", {}).get("split_file")
    out_dir = cfg.get("train", {}).get("out_dir")
    folders = [Path(f) for f in orig_runs] if orig_runs else ([Path(stored).parent] if stored else [])
    report = {"checkpoint_best_epoch": info["best_epoch"], "stored_split_file": stored,
              "orig_run_candidates": [str(f) for f in folders], "source": None, "problems": []}
    split = None
    for folder in folders:
        split, why = _original(folder, stored, out_dir, info)
        if split is not None:
            report["source"] = (f"original run folder {folder.name} (identified by the checkpoint's best epoch and "
                                "val mIoU)")
            break
        report["problems"].append(why)
    reb = json.loads(Path(rebuilt).read_text(encoding="utf-8")) if rebuilt else None
    if split is None:
        if reb is None:
            raise SystemExit("no usable original split and no --rebuilt split")
        split = reb
        report["source"] = "rebuilt from the current imports (merge-splits)"
    elif reb is not None:
        a, b = _sets(split), _sets(reb)
        report["rebuilt_same_as_original"] = all(a[s] == b[s] for s in a)
        report["rebuilt_differs"] = {s: {"only_original": len(a[s] - b[s]), "only_rebuilt": len(b[s] - a[s])}
                                     for s in a if a[s] != b[s]}
    report["counts"] = _counts(split)
    if expect:
        report["expected_counts"] = expect
        report["counts_match"] = all(report["counts"][s] == expect[s] for s in expect)
        if not report["counts_match"]:
            report["problems"].append(f"counts {report['counts']} differ from the recorded {expect}: the leakage "
                                      "assertion and the test list may not be the baseline's own")
    return split, report


def parse_counts(text: str) -> dict:
    tr, va, te = (int(x) for x in text.split(","))
    return {"train": tr, "val": va, "test": te}
