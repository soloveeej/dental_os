"""The training split of the Phase 2 candidates: same-content IDs merged before splitting (K-24, G-25).

Teeth3DS+ holds groups of byte-identical (or same-geometry) scans under different IDs. The official split is per
scan, so copies of one mesh can sit in training and in the test set, and copies inside training can carry
different labels. For the candidates (``docs/phase2/PLAN_uk.md``, stage 0):

1. every training scan whose content equals an official test scan leaves training (the candidate never trains on
   a test mesh, unlike teeth3ds_v1: K-24);
2. of a group inside training one copy stays, the first name in sorted order (deterministic; conflicting labels
   never both train);
3. validation is carved by patient (D-34), patients of copies unified;
4. the result is checked: no name in two subsets, no patient in training and validation, no content shared
   across subsets (training and test may share a patient: the official split is per scan, D-34).

Scans without a fingerprint cannot be checked here; the report lists them, and the pod run that has every
fingerprint rebuilds the split and must get the same lists (``same_split``) - or a difference that those missing
fingerprints alone explain (``difference_explained``); then the rebuilt split is the one used.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np

from alignerseg.splits import patient_of

from .leakage import _content_pairs, _union_find, content_groups, find_leakage


def _sha(names) -> str:
    return hashlib.sha256("\n".join(sorted(names)).encode()).hexdigest()


def make_candidate_split(train_names, test_names, prints: dict, val_frac: float = 0.05, seed: int = 42):
    """-> (split {"train", "val", "test"}, report). ``prints``: name -> ScanPrint (``leakage.read_index``)."""
    train_names, test_names = sorted(set(train_names)), sorted(set(test_names))
    overlap = set(train_names) & set(test_names)
    if overlap:
        raise ValueError(f"{len(overlap)} names are in both lists, e.g. {sorted(overlap)[:3]}")
    S_te = set(test_names)
    groups = content_groups(train_names + test_names, prints)
    dropped = []
    for g in groups:
        in_test = [n for n in g if n in S_te]
        in_train = [n for n in g if n not in S_te]
        if in_test:
            dropped += [{"name": n, "reason": "same content as official test scan " + ", ".join(in_test),
                         "group": g[0], "with": in_test} for n in in_train]
        elif len(in_train) > 1:
            dropped += [{"name": n, "reason": f"same content as training scan {in_train[0]} (kept)", "group": g[0],
                         "with": [in_train[0]]} for n in in_train[1:]]
    gone = {d["name"] for d in dropped}
    pool = [n for n in train_names if n not in gone]
    # patients, unified through copies (none should remain in the pool; kept as a guard)
    find, union = _union_find()
    for a, b, _ in _content_pairs(pool, prints):
        union(patient_of(a), patient_of(b))
    patients = sorted({find(patient_of(n)) for n in pool})
    rng = np.random.default_rng(seed)
    order = list(patients)
    rng.shuffle(order)
    n_val = max(1, int(round(val_frac * len(order)))) if val_frac > 0 else 0
    val_p = set(order[:n_val])
    split = {"train": sorted(n for n in pool if find(patient_of(n)) not in val_p),
             "val": sorted(n for n in pool if find(patient_of(n)) in val_p),
             "test": test_names}
    problems = (find_leakage({k: split[k] for k in ("train", "val")}, prints)
                + find_leakage(split, prints, allow_patient_overlap=True))
    report = {
        "kind": "dentalseg.candidate-split/v1", "seed": seed, "val_frac": val_frac,
        "n": {k: len(v) for k, v in split.items()}, "train_pool": len(train_names),
        "sha256": {k: _sha(v) for k, v in split.items()},
        "content_groups": len(groups), "groups_touching_test": sum(1 for g in groups if set(g) & S_te),
        "dropped": sorted(dropped, key=lambda d: d["name"]),
        "val_patients": len(val_p), "patients": len(patients),
        "without_print": sorted(n for n in train_names + test_names if n not in prints),
        "problems": sorted(set(problems)),
    }
    return split, report


def same_split(a: dict, b: dict) -> list[str]:
    """Differences between two splits (empty = the same lists)."""
    out = []
    for k in sorted(set(a) | set(b)):
        x, y = set(a.get(k, [])), set(b.get(k, []))
        if x != y:
            out.append(f"{k}: {len(x - y)} only in the first (e.g. {sorted(x - y)[:3]}), "
                       f"{len(y - x)} only in the second (e.g. {sorted(y - x)[:3]})")
    return out


def difference_explained(frozen: dict, frozen_report: dict | None, rebuilt: dict, rebuilt_report: dict) -> list[str]:
    """Why a rebuilt split that differs from the frozen one may NOT replace it ([] = it may).

    It may when the difference follows from fingerprints the frozen split lacked: the frozen report lists scans
    without a fingerprint, the rebuilt split has every fingerprint and no leakage, the test list is the same, every
    scan the frozen split dropped is still dropped, and each new drop shares its content with one of the scans that
    had no fingerprint. Validation may then be drawn anew: a dropped scan can take its patient out of the draw.
    """
    why = []
    fr = frozen_report or {}
    unseen = set(fr.get("without_print", []))
    if not unseen:
        why.append("the frozen split had every fingerprint, so nothing explains a difference")
    if rebuilt_report.get("without_print"):
        why.append(f"{len(rebuilt_report['without_print'])} scans still have no fingerprint")
    if rebuilt_report.get("problems"):
        why.append("the rebuilt split has leakage problems")
    if sorted(frozen.get("test", [])) != sorted(rebuilt.get("test", [])):
        why.append("the test lists differ")
    old = {d["name"] for d in fr.get("dropped", [])}
    new = {d["name"]: d for d in rebuilt_report.get("dropped", [])}
    back = sorted(old - set(new))
    if back:
        why.append(f"{len(back)} scans the frozen split dropped are back (e.g. {back[:3]})")
    for n in sorted(set(new) - old):
        if not set(new[n].get("with", [])) & unseen:
            why.append(f"{n} is dropped for a reason the missing fingerprints do not explain ({new[n]['reason']})")
    return why


def write(split: dict, report: dict, out_dir) -> None:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "split.json").write_text(json.dumps(split, indent=1) + "\n", encoding="utf-8")
    (out / "split_report.json").write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    n = report["n"]
    lines = [
        "# Candidate training split (K-24)", "",
        f"Training pool {report['train_pool']} scans; {len(report['dropped'])} dropped as copies "
        f"({report['content_groups']} content groups, {report['groups_touching_test']} of them with an official test "
        f"scan). Validation by patient: {report['val_patients']} of {report['patients']} patients "
        f"(fraction {report['val_frac']}, seed {report['seed']}).", "",
        "| subset | scans | sha256 of the sorted list |", "|---|---|---|",
        *[f"| {k} | {n[k]} | `{report['sha256'][k][:16]}…` |" for k in ("train", "val", "test")], "",
        "## Dropped", "", "| scan | reason |", "|---|---|",
        *[f"| {d['name']} | {d['reason']} |" for d in report["dropped"]], "",
        f"Scans without a fingerprint (not checked here; the pod run rebuilds the split with every fingerprint): "
        f"{len(report['without_print'])}" + (f" — {', '.join(report['without_print'][:12])}" if report["without_print"] else ""),
        "", "Leakage problems: " + ("none" if not report["problems"] else "; ".join(report["problems"][:10])), "",
    ]
    (out / "split_report.md").write_text("\n".join(lines), encoding="utf-8")
