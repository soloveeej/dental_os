"""Confidence intervals and rater agreement for the acceptance gates.

* :func:`patient_bootstrap` - percentile bootstrap that resamples PATIENTS: every row of a
  drawn patient enters the replicate together, so images, landmarks and parameters of one
  patient are never split. Defaults: 2000 replicates, 95 % percentile interval.
* :func:`ratio_bootstrap` - the same draws, vectorised, for statistics that are a ratio of
  per-row sums (accuracy, recall, F1, SDR, mean errors). With the same seed it returns the
  same interval as :func:`patient_bootstrap` with the equivalent statistic.
* :func:`clopper_pearson` - exact binomial interval, used by the costly-error rule.
* Rater agreement (the "ceiling" of relative thresholds): landmark distance between
  annotators, Cohen's kappa and ICC between doctors, inter- (different doctors) or intra-
  (same doctor, repeated session) rater.

Rater ids: ``doctor_a`` is session 1 of doctor_a; ``doctor_a@2`` is the same doctor's
repeated annotation (session 2, made >= 2 weeks later per protocol).
"""
from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Callable, Hashable, Mapping, Sequence
from typing import TYPE_CHECKING, Any

import numpy as np
from scipy import stats as _sps

from . import metrics as M

if TYPE_CHECKING:  # pragma: no cover
    from .io import Table

__all__ = [
    "DEFAULT_N_BOOT",
    "percentile_interval",
    "bootstrap_draws",
    "bootstrap_replicates",
    "patient_bootstrap",
    "ratio_bootstrap",
    "clopper_pearson",
    "split_rater",
    "rater_pairs",
    "select_reference",
    "landmark_agreement",
    "kappa_agreement",
    "icc_agreement",
]

DEFAULT_N_BOOT = 2000


# --------------------------------------------------------------------------------------
# bootstrap
# --------------------------------------------------------------------------------------

def percentile_interval(replicates: Any, alpha: float = 0.05) -> tuple[float, float]:
    """``(alpha/2, 1 - alpha/2)`` percentiles of the finite replicates (``nan`` if none)."""
    r = np.asarray(replicates, dtype=float).reshape(-1)
    r = r[np.isfinite(r)]
    if len(r) == 0:
        return (math.nan, math.nan)
    lo, hi = np.percentile(r, [100 * alpha / 2, 100 * (1 - alpha / 2)])
    return (float(lo), float(hi))


def _patient_ids_of(rows: Any, patient_key: str | None) -> np.ndarray:
    if patient_key is None:
        return np.arange(len(rows))
    if hasattr(rows, "take") and hasattr(rows, "columns"):  # io.Table
        return np.asarray(rows[patient_key], dtype=object)
    if isinstance(rows, Mapping):
        return np.asarray(rows[patient_key], dtype=object)
    return np.asarray([r[patient_key] for r in rows], dtype=object)


def _n_rows(rows: Any) -> int:
    if isinstance(rows, Mapping):
        first = next(iter(rows.values()), ())
        return len(first)
    return len(rows)


def _subset(rows: Any, idx: np.ndarray) -> Any:
    if hasattr(rows, "take") and hasattr(rows, "columns"):
        return rows.take(idx)
    if isinstance(rows, Mapping):
        return {k: np.asarray(v)[idx] for k, v in rows.items()}
    return [rows[i] for i in idx.tolist()]


def bootstrap_draws(n_patients: int, n_boot: int, seed: int) -> np.ndarray:
    """Patient indices drawn with replacement, shape ``(n_boot, n_patients)``. Deterministic
    for a given seed; shared by :func:`patient_bootstrap` and :func:`ratio_bootstrap`."""
    rng = np.random.default_rng(seed)
    return rng.integers(0, n_patients, size=(n_boot, n_patients))


def _group(patient_ids: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Unique patients (sorted, so the draw does not depend on row order) and the patient
    index of every row."""
    keys = np.asarray([str(p) for p in patient_ids.tolist()], dtype=object)
    uniq, inverse = np.unique(keys.astype(str), return_inverse=True)
    return uniq, inverse.reshape(-1)


def bootstrap_replicates(
    rows: Any,
    statistic_fn: Callable[[Any], float],
    patient_key: str | None = "patient_id",
    n_boot: int = DEFAULT_N_BOOT,
    seed: int = 0,
) -> np.ndarray:
    """Replicates of ``statistic_fn`` over patient-resampled copies of ``rows``.

    ``rows`` is an :class:`~photoanalysis.evaluation.io.Table`, a mapping of equal-length
    columns or a list of row mappings; ``statistic_fn`` receives an object of the same kind.
    ``patient_key=None`` resamples rows independently (used for latency runs, which have no
    patient). Replicates where the statistic is undefined come back as ``nan``."""
    n = _n_rows(rows)
    if n == 0 or n_boot <= 0:
        return np.full(max(n_boot, 0), np.nan)
    pids = _patient_ids_of(rows, patient_key)
    _, inverse = _group(pids)
    n_pat = int(inverse.max()) + 1
    order = np.argsort(inverse, kind="stable")
    counts = np.bincount(inverse, minlength=n_pat)
    starts = np.r_[0, np.cumsum(counts)[:-1]]
    members = [order[s:s + c] for s, c in zip(starts, counts)]
    draws = bootstrap_draws(n_pat, n_boot, seed)
    out = np.empty(n_boot, dtype=float)
    for b in range(n_boot):
        idx = np.concatenate([members[p] for p in draws[b]])
        try:
            v = statistic_fn(_subset(rows, idx))
            out[b] = float(v) if v is not None else math.nan
        except (ValueError, ZeroDivisionError, FloatingPointError):
            out[b] = math.nan
    return out


def patient_bootstrap(
    rows: Any,
    statistic_fn: Callable[[Any], float],
    patient_key: str | None = "patient_id",
    n_boot: int = DEFAULT_N_BOOT,
    seed: int = 0,
    alpha: float = 0.05,
) -> tuple[float, float]:
    """Percentile ``1 - alpha`` interval of ``statistic_fn`` under patient resampling."""
    reps = bootstrap_replicates(rows, statistic_fn, patient_key=patient_key, n_boot=n_boot, seed=seed)
    return percentile_interval(reps, alpha)


def ratio_bootstrap(
    patient_ids: Sequence[Hashable],
    numerator: Any,
    denominator: Any,
    n_boot: int = DEFAULT_N_BOOT,
    seed: int = 0,
    alpha: float = 0.05,
) -> tuple[float, float]:
    """Patient bootstrap of ``sum(numerator) / sum(denominator)`` (vectorised)."""
    num = np.asarray(numerator, dtype=float).reshape(-1)
    den = np.asarray(denominator, dtype=float).reshape(-1)
    if len(num) != len(den) or len(num) != len(patient_ids):
        raise ValueError("patient_ids, numerator and denominator must have the same length")
    if len(num) == 0 or n_boot <= 0:
        return (math.nan, math.nan)
    _, inverse = _group(np.asarray(list(patient_ids), dtype=object))
    n_pat = int(inverse.max()) + 1
    num_p = np.bincount(inverse, weights=num, minlength=n_pat)
    den_p = np.bincount(inverse, weights=den, minlength=n_pat)
    draws = bootstrap_draws(n_pat, n_boot, seed)
    with np.errstate(divide="ignore", invalid="ignore"):
        reps = num_p[draws].sum(axis=1) / den_p[draws].sum(axis=1)
    return percentile_interval(reps, alpha)


def clopper_pearson(k: int, n: int, alpha: float = 0.05) -> tuple[float, float]:
    """Exact (Clopper-Pearson) ``1 - alpha`` interval for a binomial proportion ``k / n``.

    ``n = 0`` returns the uninformative interval ``(0, 1)``."""
    k, n = int(k), int(n)
    if n < 0 or k < 0 or k > n:
        raise ValueError(f"need 0 <= k <= n, got k={k}, n={n}")
    if n == 0:
        return (0.0, 1.0)
    lo = 0.0 if k == 0 else float(_sps.beta.ppf(alpha / 2, k, n - k + 1))
    hi = 1.0 if k == n else float(_sps.beta.ppf(1 - alpha / 2, k + 1, n - k))
    return (lo, hi)


# --------------------------------------------------------------------------------------
# raters
# --------------------------------------------------------------------------------------

def split_rater(rater: str) -> tuple[str, int]:
    """``"doctor_a@2" -> ("doctor_a", 2)``; no suffix means session 1."""
    text = str(rater)
    if "@" in text:
        base, _, session = text.partition("@")
        return base, int(session)
    return text, 1


def _priority_rank(priority: Sequence[str] | None) -> Callable[[str], tuple[int, str]]:
    ranks = {name: i for i, name in enumerate(priority or ())}
    return lambda base: (ranks.get(base, len(ranks)), base)


def select_reference(
    item_keys: Sequence[Hashable],
    raters: Sequence[str],
    *,
    priority: Sequence[str] | None = None,
    exclude: Sequence[str] = ("model",),
) -> np.ndarray:
    """Row indices of the reference annotation for each item: session-1 rows of a doctor
    (any rater not in ``exclude``), choosing the first doctor in ``priority`` and then
    alphabetically. A row with an empty rater counts as a reference annotation."""
    rank = _priority_rank(priority)
    best: dict[Hashable, tuple[tuple[int, str], int]] = {}
    excluded = set(exclude)
    for i, (key, rater) in enumerate(zip(item_keys, raters)):
        base, session = split_rater(rater) if rater else ("", 1)
        if session != 1 or base in excluded:
            continue
        r = rank(base) if base else (-1, "")
        if key not in best or r < best[key][0]:
            best[key] = (r, i)
    return np.asarray(sorted(i for _, i in best.values()), dtype=np.intp)


def rater_pairs(
    item_keys: Sequence[Hashable],
    raters: Sequence[str],
    *,
    kind: str = "inter",
    priority: Sequence[str] | None = None,
    exclude: Sequence[str] = ("model",),
) -> list[tuple[int, int]]:
    """Row-index pairs of two independent annotations of the same item.

    ``kind="inter"``: the two highest-priority different doctors (session 1) of each item.
    ``kind="intra"``: for each doctor, session 1 against that doctor's next session."""
    if kind not in ("inter", "intra"):
        raise ValueError("kind must be 'inter' or 'intra'")
    rank = _priority_rank(priority)
    excluded = set(exclude)
    by_item: dict[Hashable, list[tuple[str, int, int]]] = defaultdict(list)
    for i, (key, rater) in enumerate(zip(item_keys, raters)):
        if not rater:
            continue
        base, session = split_rater(rater)
        if base in excluded:
            continue
        by_item[key].append((base, session, i))
    pairs: list[tuple[int, int]] = []
    for key in sorted(by_item, key=str):
        entries = by_item[key]
        if kind == "inter":
            first = {}
            for base, session, i in entries:
                if session == 1 and base not in first:
                    first[base] = i
            doctors = sorted(first, key=rank)
            if len(doctors) >= 2:
                pairs.append((first[doctors[0]], first[doctors[1]]))
        else:
            sessions: dict[str, dict[int, int]] = defaultdict(dict)
            for base, session, i in entries:
                sessions[base].setdefault(session, i)
            for base in sorted(sessions, key=rank):
                s = sessions[base]
                later = sorted(x for x in s if x > 1)
                if 1 in s and later:
                    pairs.append((s[1], s[later[0]]))
    return pairs


def landmark_agreement(
    table: "Table",
    *,
    kind: str = "inter",
    landmark_set: str | None = None,
    names: Sequence[str] | None = None,
    priority: Sequence[str] | None = None,
    model_rater: str = "model",
) -> dict[str, Any]:
    """Distance between two annotators' positions of the same landmark (rows of a
    landmarks table sharing patient_id, image_id and name but with different ``rater_true``).

    Returns the mean distance in 512-px crop px (``mre_px_crop``), image px, mm (pairs with a
    scale) and normalised by ``norm_px``, plus pair / image / patient counts."""
    empty = {"kind": kind, "n_pairs": 0, "n_images": 0, "n_patients": 0, "mre_px_crop": math.nan,
             "mre_px_image": math.nan, "mre_mm": math.nan, "nme": math.nan, "n_pairs_mm": 0}
    if len(table) == 0 or "rater_true" not in table:
        return empty
    t = table
    mask = np.ones(len(t), dtype=bool)
    if landmark_set is not None:
        mask &= t["landmark_set"] == landmark_set
    if names is not None:
        allowed = set(names)
        mask &= np.asarray([n in allowed for n in t["name"].tolist()], dtype=bool)
    t = t.filter(mask)
    keys = list(zip(t["patient_id"].tolist(), t["image_id"].tolist(), t["name"].tolist()))
    pairs = rater_pairs(keys, t["rater_true"].tolist(), kind=kind, priority=priority, exclude=(model_rater,))
    if not pairs:
        return empty
    i = np.asarray([p[0] for p in pairs], dtype=np.intp)
    j = np.asarray([p[1] for p in pairs], dtype=np.intp)
    d = np.hypot(t["x_true"][i] - t["x_true"][j], t["y_true"][i] - t["y_true"][j])
    crop = d * t["crop_scale"][i]
    mm_scale = t["mm_per_px"][i] if "mm_per_px" in t else np.full(len(i), np.nan)
    mm = d * mm_scale
    has_mm = np.isfinite(mm)
    images = {(keys[a][0], keys[a][1]) for a in i.tolist()}
    return {
        "kind": kind,
        "n_pairs": len(pairs),
        "n_pairs_mm": int(has_mm.sum()),
        "n_images": len(images),
        "n_patients": len({p for p, _ in images}),
        "mre_px_crop": float(np.mean(crop)),
        "mre_px_image": float(np.mean(d)),
        "mre_mm": float(np.mean(mm[has_mm])) if has_mm.any() else math.nan,
        "nme": float(np.mean(d / t["norm_px"][i])),
    }


def _target_keys(table: "Table", with_image: bool) -> list[tuple]:
    cols = [table["patient_id"].tolist(), table["case_id"].tolist()]
    if with_image and "image_id" in table:
        cols.append(table["image_id"].tolist())
    cols.append(table["key"].tolist())
    return list(zip(*cols))


def kappa_agreement(
    table: "Table",
    key: str,
    *,
    kind: str = "inter",
    labels: Sequence[str] | None = None,
    weights: str | None = None,
    priority: Sequence[str] | None = None,
    model_rater: str = "model",
) -> dict[str, Any]:
    """Cohen's kappa between two doctors (inter) or two sessions of one doctor (intra) for one
    categorical parameter ``key`` of a categorical table. Targets where either answer is
    ``undetermined`` are left out."""
    t = table.filter(table["key"] == key)
    pairs = rater_pairs(_target_keys(t, False), t["rater"].tolist(), kind=kind, priority=priority,
                        exclude=(model_rater,))
    v = t["value"]
    pairs = [(a, b) for a, b in pairs if v[a] != M.UNDETERMINED and v[b] != M.UNDETERMINED]
    if not pairs:
        return {"kind": kind, "key": key, "n": 0, "kappa": math.nan}
    a = [v[x] for x, _ in pairs]
    b = [v[y] for _, y in pairs]
    if labels is not None:
        kappa = M.cohen_kappa(a, b, weights=weights, labels=labels)
    else:
        kappa = M.cohen_kappa(a, b, weights=weights)
    return {"kind": kind, "key": key, "n": len(pairs), "kappa": kappa,
            "n_patients": len({t["patient_id"][x] for x, _ in pairs})}


def icc_agreement(
    table: "Table",
    key: str,
    *,
    kind: str = "inter",
    priority: Sequence[str] | None = None,
    model_rater: str = "model",
    alpha: float = 0.05,
    unit: str | None = None,
) -> dict[str, Any]:
    """ICC(2,1) with its F-based CI and Bland-Altman limits between two doctors (inter) or
    two sessions of one doctor (intra) for one continuous parameter ``key`` (only values in
    ``unit`` when given). Posed (head-pose robustness) rows are not used."""
    t = table.filter(table["key"] == key)
    if unit is not None:
        t = t.filter(t["unit"] == unit)
    if "pose_person" in t:
        t = t.filter(t["pose_person"] == "")
    pairs = rater_pairs(_target_keys(t, True), t["rater"].tolist(), kind=kind, priority=priority,
                        exclude=(model_rater,))
    out: dict[str, Any] = {"kind": kind, "key": key, "n": len(pairs), "icc": math.nan, "icc_lo": math.nan,
                           "icc_hi": math.nan}
    if not pairs:
        out.update(M.bland_altman([], []))
        out["loa_abs"] = math.nan
        return out
    a = t["value"][[x for x, _ in pairs]]
    b = t["value"][[y for _, y in pairs]]
    if len(pairs) >= 2:
        out["icc"], out["icc_lo"], out["icc_hi"] = M.icc_2_1(np.column_stack([a, b]), alpha=alpha)
    ba = M.bland_altman(a, b)
    out.update(ba)
    out["loa_abs"] = max(abs(ba["loa_low"]), abs(ba["loa_high"])) if len(pairs) > 1 else math.nan
    out["n_patients"] = len({t["patient_id"][x] for x, _ in pairs})
    return out
