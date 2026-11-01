"""Two models on the same scans: the per-scan difference, so that a "gain" is neither an artefact of
different test sets (30.10.2026: the student was measured on 955 scans, 364 of them in the teacher's
training set, against the teacher's 591) nor of a few outliers."""

from __future__ import annotations

import csv
import math

import numpy as np


def _read(per_scan_csv) -> dict:
    with open(per_scan_csv, newline="") as fh:
        return {r["name"]: r for r in csv.DictReader(fh)}


def _num(x) -> float | None:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(v) else v


LOWER_IS_BETTER = {"boundary_assd_mm", "boundary_hd95_mm", "seconds"}


def paired(a_csv, b_csv, metric: str = "miou", eps: float = 0.01, n_boot: int = 2000,
           seed: int = 0) -> dict:
    """The gain of model ``b`` over model ``a`` on the scans both evaluated (``per_scan.csv`` of
    ``evaluate``; positive = ``b`` better, also for metrics where lower is better): mean, 95 %
    bootstrap interval, and how many scans are better / worse by more than ``eps``."""
    a, b = _read(a_csv), _read(b_csv)
    sign = -1.0 if metric in LOWER_IS_BETTER else 1.0
    d = []
    for name in sorted(set(a) & set(b)):
        x, y = _num(a[name].get(metric)), _num(b[name].get(metric))
        if x is not None and y is not None:
            d.append(sign * (y - x))
    if not d:
        return {"metric": metric, "n": 0}
    arr = np.asarray(d)
    rng = np.random.default_rng(seed)
    boot = arr[rng.integers(0, len(arr), size=(n_boot, len(arr)))].mean(axis=1)
    lo, hi = np.percentile(boot, [2.5, 97.5])
    return {"metric": metric, "n": len(d), "mean": float(arr.mean()), "lo": float(lo), "hi": float(hi),
            "better": int((arr > eps).sum()), "worse": int((arr < -eps).sum()), "eps": eps}


def describe(p: dict, label: str) -> str:
    """One line for compare.md (Ukrainian, like the rest of the pod reports)."""
    if not p.get("n"):
        return f"{label}: немає спільних сканів"
    verdict = ("різниця в межах шуму" if p["lo"] <= 0 <= p["hi"]
               else "краще" if p["lo"] > 0 else "гірше")
    return (f"{label}: {p['mean']:+.4f} (95 % інтервал {p['lo']:+.4f}…{p['hi']:+.4f}, {verdict}); "
            f"краще на {p['better']} сканах, гірше на {p['worse']} з {p['n']} (поріг {p['eps']})")
