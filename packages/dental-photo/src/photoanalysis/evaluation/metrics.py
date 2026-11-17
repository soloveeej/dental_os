"""Pure metric functions used by the acceptance gates (specification sections 11.1-11.2).

Every function takes plain sequences / numpy arrays and returns floats, tuples or small
named containers. Nothing here knows about tables, splits or patients; patient-level
resampling lives in :mod:`photoanalysis.evaluation.stats`.

Conventions
-----------
* An undefined value (empty input, zero denominator) is returned as ``nan``; callers decide
  whether ``nan`` fails a gate or marks it "not evaluated".
* ``UNDETERMINED`` ("undetermined") is the abstention token in predictions. It is never equal
  to a ground-truth label, so in accuracy / recall it counts as a wrong answer unless the
  caller removes abstentions first.
* Percentiles use numpy's default "linear" method (Hyndman & Fan type 7).
"""
from __future__ import annotations

import math
from collections.abc import Hashable, Iterable, Sequence
from typing import Any, NamedTuple

import numpy as np
from scipy import stats as _sps

__all__ = [
    "UNDETERMINED",
    "TestSplitTuningError",
    "accuracy",
    "confusion_matrix",
    "per_class_recall",
    "precision_recall_f1",
    "per_class_prf",
    "sensitivity_specificity",
    "cohen_kappa",
    "anova_two_way",
    "icc_1_1",
    "icc_2_1",
    "icc_3_1",
    "bland_altman",
    "radial_errors",
    "mre",
    "nme",
    "sdr",
    "dice",
    "iou",
    "ece",
    "reliability_bins",
    "quantile",
    "rel_errors",
    "rel_error_stats",
    "RelErrorStats",
    "risk_coverage",
    "RiskCoverage",
    "apply_threshold",
]

UNDETERMINED = "undetermined"


class TestSplitTuningError(ValueError):
    """Raised when a tuning function is asked to use the frozen test split."""

    __test__ = False  # not a pytest test class


def _guard_split(split: str | None) -> None:
    if split is not None and str(split).strip().lower() == "test":
        raise TestSplitTuningError(
            "thresholds must never be tuned on the frozen test split; tune on split='val'"
        )


# --------------------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------------------

def _labels_1d(x: Iterable[Any]) -> np.ndarray:
    arr = np.asarray(list(x) if not isinstance(x, np.ndarray) else x, dtype=object)
    if arr.ndim != 1:
        arr = arr.reshape(-1)
    return arr


def _floats(x: Iterable[Any]) -> np.ndarray:
    arr = np.asarray(x if isinstance(x, np.ndarray) else list(x), dtype=float)
    return arr.reshape(-1)


def _same_length(*arrays: np.ndarray) -> None:
    lengths = {len(a) for a in arrays}
    if len(lengths) > 1:
        raise ValueError(f"inputs must have the same length, got {sorted(lengths)}")


def _label_sort_key(v: Any) -> tuple[int, Any]:
    if isinstance(v, (int, float, np.integer, np.floating)) and not isinstance(v, bool):
        return (0, float(v))
    return (1, str(v))


def _default_labels(*arrays: np.ndarray) -> list[Hashable]:
    seen: set[Hashable] = set()
    for a in arrays:
        seen.update(a.tolist())
    return sorted(seen, key=_label_sort_key)


def _safe_div(num: float, den: float) -> float:
    return float(num) / float(den) if den else math.nan


# --------------------------------------------------------------------------------------
# classification
# --------------------------------------------------------------------------------------

def accuracy(y_true: Sequence[Any], y_pred: Sequence[Any]) -> float:
    """Share of predictions equal to the truth; abstentions count as wrong."""
    t, p = _labels_1d(y_true), _labels_1d(y_pred)
    _same_length(t, p)
    if len(t) == 0:
        return math.nan
    return float(np.mean(t == p))


def confusion_matrix(
    y_true: Sequence[Any], y_pred: Sequence[Any], labels: Sequence[Any] | None = None
) -> tuple[np.ndarray, list[Any]]:
    """Confusion matrix ``cm[i, j]`` = number of samples with truth ``labels[i]`` predicted as
    ``labels[j]``. Samples whose truth or prediction is not in ``labels`` are ignored (as in
    scikit-learn); pass ``UNDETERMINED`` in ``labels`` to get an abstention column."""
    t, p = _labels_1d(y_true), _labels_1d(y_pred)
    _same_length(t, p)
    labs = list(labels) if labels is not None else _default_labels(t, p)
    index = {lab: i for i, lab in enumerate(labs)}
    cm = np.zeros((len(labs), len(labs)), dtype=np.int64)
    for a, b in zip(t.tolist(), p.tolist()):
        i, j = index.get(a), index.get(b)
        if i is not None and j is not None:
            cm[i, j] += 1
    return cm, labs


def per_class_recall(
    y_true: Sequence[Any], y_pred: Sequence[Any], labels: Sequence[Any] | None = None
) -> dict[Any, float]:
    """Recall per true class (``nan`` for a class without support). Predictions outside the
    class list (for example abstentions) count as misses."""
    t, p = _labels_1d(y_true), _labels_1d(y_pred)
    _same_length(t, p)
    labs = list(labels) if labels is not None else _default_labels(t)
    out: dict[Any, float] = {}
    for lab in labs:
        mask = t == lab
        n = int(mask.sum())
        out[lab] = float(np.mean(p[mask] == lab)) if n else math.nan
    return out


def precision_recall_f1(y_true: Sequence[Any], y_pred: Sequence[Any], positive: Any = 1) -> dict[str, float]:
    """Binary precision, recall (sensitivity), specificity and F1 for the ``positive`` label.

    An abstention (``UNDETERMINED``) left in the input is a wrong answer: on a positive case
    it is a false negative; on a negative case it is not a false positive, but it is not a
    true negative either, so it lowers specificity. Remove abstentions first to exclude them."""
    t, p = _labels_1d(y_true), _labels_1d(y_pred)
    _same_length(t, p)
    pos_t = t == positive
    pos_p = p == positive
    tp = int(np.sum(pos_t & pos_p))
    fp = int(np.sum(~pos_t & pos_p))
    fn = int(np.sum(pos_t & ~pos_p))
    neg_t = ~pos_t
    tn = int(np.sum(neg_t & ~pos_p & (p != UNDETERMINED)))
    n_neg = int(neg_t.sum())
    return {
        "precision": _safe_div(tp, tp + fp),
        "recall": _safe_div(tp, tp + fn),
        "specificity": _safe_div(tn, n_neg),
        "f1": _safe_div(2 * tp, 2 * tp + fp + fn),
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "support": int(pos_t.sum()),
        "n_negative": n_neg,
    }


def per_class_prf(
    y_true: Sequence[Any], y_pred: Sequence[Any], labels: Sequence[Any] | None = None
) -> dict[Any, dict[str, float]]:
    """One-vs-rest precision / recall / specificity / F1 for each class."""
    t = _labels_1d(y_true)
    labs = list(labels) if labels is not None else _default_labels(t)
    return {lab: precision_recall_f1(y_true, y_pred, positive=lab) for lab in labs}


def sensitivity_specificity(y_true: Sequence[Any], y_pred: Sequence[Any], positive: Any = 1) -> tuple[float, float]:
    r = precision_recall_f1(y_true, y_pred, positive=positive)
    return r["recall"], r["specificity"]


def cohen_kappa(
    y1: Sequence[Any],
    y2: Sequence[Any],
    weights: str | None = None,
    labels: Sequence[Any] | None = None,
) -> float:
    """Cohen's kappa between two raters; ``weights`` is ``None``, ``"linear"`` or ``"quadratic"``.

    For weighted kappa the order of ``labels`` is the ordinal scale, so pass the levels in
    order (the default is the sorted union of observed values, as in scikit-learn). A value
    outside ``labels`` raises ``ValueError``. Returns ``nan`` when the expected disagreement
    is zero (both raters used a single identical category)."""
    a, b = _labels_1d(y1), _labels_1d(y2)
    _same_length(a, b)
    if len(a) == 0:
        return math.nan
    labs = list(labels) if labels is not None else _default_labels(a, b)
    index = {lab: i for i, lab in enumerate(labs)}
    try:
        ia = np.fromiter((index[v] for v in a.tolist()), dtype=np.intp, count=len(a))
        ib = np.fromiter((index[v] for v in b.tolist()), dtype=np.intp, count=len(b))
    except KeyError as exc:
        raise ValueError(f"value {exc.args[0]!r} is not one of the labels {labs!r}") from None
    q = len(labs)
    cm = np.zeros((q, q), dtype=float)
    np.add.at(cm, (ia, ib), 1.0)
    n = cm.sum()
    expected = np.outer(cm.sum(axis=1), cm.sum(axis=0)) / n
    i, j = np.indices((q, q))
    if weights is None:
        w = (i != j).astype(float)
    elif weights == "linear":
        w = np.abs(i - j).astype(float)
    elif weights == "quadratic":
        w = ((i - j) ** 2).astype(float)
    else:
        raise ValueError(f"weights must be None, 'linear' or 'quadratic', got {weights!r}")
    denom = float(np.sum(w * expected))
    if denom == 0.0:
        return math.nan
    return float(1.0 - np.sum(w * cm) / denom)


# --------------------------------------------------------------------------------------
# intraclass correlation (Shrout & Fleiss 1979; McGraw & Wong 1996)
# --------------------------------------------------------------------------------------

def anova_two_way(matrix: Any) -> dict[str, float]:
    """Two-way ANOVA mean squares for an ``n_targets x k_raters`` matrix without missing cells.

    Returns ``n, k, msr`` (between targets), ``msc`` (between raters), ``mse`` (residual) and
    ``msw`` (within targets, used by the one-way model)."""
    y = np.asarray(matrix, dtype=float)
    if y.ndim != 2:
        raise ValueError("ICC needs a 2-D matrix of shape (n_targets, k_raters)")
    n, k = y.shape
    if n < 2 or k < 2:
        raise ValueError(f"ICC needs at least 2 targets and 2 raters, got {n} x {k}")
    if not np.all(np.isfinite(y)):
        raise ValueError("ICC matrix must not contain missing or non-finite values")
    grand = y.mean()
    ss_total = float(np.sum((y - grand) ** 2))
    ss_rows = float(k * np.sum((y.mean(axis=1) - grand) ** 2))
    ss_cols = float(n * np.sum((y.mean(axis=0) - grand) ** 2))
    ss_err = max(ss_total - ss_rows - ss_cols, 0.0)
    ss_within = max(ss_total - ss_rows, 0.0)
    return {
        "n": float(n),
        "k": float(k),
        "msr": ss_rows / (n - 1),
        "msc": ss_cols / (k - 1),
        "mse": ss_err / ((n - 1) * (k - 1)),
        "msw": ss_within / (n * (k - 1)),
    }


def _fq(alpha: float, d1: float, d2: float) -> float:
    return float(_sps.f.ppf(1.0 - alpha / 2.0, d1, d2))


def icc_1_1(matrix: Any, alpha: float = 0.05) -> tuple[float, float, float]:
    """ICC(1,1): one-way random effects, single rater, with the F-based ``1 - alpha`` CI."""
    a = anova_two_way(matrix)
    n, k, msr, msw = a["n"], a["k"], a["msr"], a["msw"]
    if msw == 0.0:
        return (1.0, 1.0, 1.0) if msr > 0 else (math.nan, math.nan, math.nan)
    icc = (msr - msw) / (msr + (k - 1) * msw)
    f_obs = msr / msw
    fl = f_obs / _fq(alpha, n - 1, n * (k - 1))
    fu = f_obs * _fq(alpha, n * (k - 1), n - 1)
    return float(icc), float((fl - 1) / (fl + k - 1)), float((fu - 1) / (fu + k - 1))


def icc_3_1(matrix: Any, alpha: float = 0.05) -> tuple[float, float, float]:
    """ICC(3,1): two-way mixed effects, consistency, single rater, with the F-based CI."""
    a = anova_two_way(matrix)
    n, k, msr, mse = a["n"], a["k"], a["msr"], a["mse"]
    if mse == 0.0:
        return (1.0, 1.0, 1.0) if msr > 0 else (math.nan, math.nan, math.nan)
    icc = (msr - mse) / (msr + (k - 1) * mse)
    f_obs = msr / mse
    fl = f_obs / _fq(alpha, n - 1, (n - 1) * (k - 1))
    fu = f_obs * _fq(alpha, (n - 1) * (k - 1), n - 1)
    return float(icc), float((fl - 1) / (fl + k - 1)), float((fu - 1) / (fu + k - 1))


def icc_2_1(matrix: Any, alpha: float = 0.05) -> tuple[float, float, float]:
    """ICC(2,1) = ICC(A,1): two-way random effects, absolute agreement, single rater.

    Point estimate per Shrout & Fleiss (1979); confidence interval per McGraw & Wong (1996),
    which uses a Satterthwaite approximation for the denominator degrees of freedom."""
    a = anova_two_way(matrix)
    n, k, msr, msc, mse = a["n"], a["k"], a["msr"], a["msc"], a["mse"]
    denom = msr + (k - 1) * mse + k * (msc - mse) / n
    if denom == 0.0:
        return (math.nan, math.nan, math.nan)
    icc = (msr - mse) / denom
    if mse == 0.0 and msc == 0.0:
        return (1.0, 1.0, 1.0) if msr > 0 else (math.nan, math.nan, math.nan)
    if icc >= 1.0:
        return (1.0, 1.0, 1.0)
    aa = k * icc / (n * (1 - icc))
    bb = 1 + k * icc * (n - 1) / (n * (1 - icc))
    v_den = (aa * msc) ** 2 / (k - 1) + (bb * mse) ** 2 / ((n - 1) * (k - 1))
    if v_den == 0.0:
        return (float(icc), math.nan, math.nan)
    v = (aa * msc + bb * mse) ** 2 / v_den
    f_star = _fq(alpha, n - 1, v)
    f_2star = _fq(alpha, v, n - 1)
    lo = n * (msr - f_star * mse) / (f_star * (k * msc + (k * n - k - n) * mse) + n * msr)
    hi = n * (f_2star * msr - mse) / (k * msc + (k * n - k - n) * mse + n * f_2star * msr)
    return float(icc), float(lo), float(hi)


# --------------------------------------------------------------------------------------
# agreement of continuous measurements
# --------------------------------------------------------------------------------------

def bland_altman(a: Sequence[float], b: Sequence[float], z: float = 1.96) -> dict[str, float]:
    """Bland-Altman statistics of ``a - b``: mean difference (bias), SD of the differences
    (ddof=1) and the limits of agreement ``bias +- z * sd``."""
    x, y = _floats(a), _floats(b)
    _same_length(x, y)
    d = x - y
    n = len(d)
    if n == 0:
        return {"n": 0, "mean_diff": math.nan, "sd": math.nan, "loa_low": math.nan, "loa_high": math.nan}
    mean_diff = float(np.mean(d))
    sd = float(np.std(d, ddof=1)) if n > 1 else math.nan
    return {
        "n": n,
        "mean_diff": mean_diff,
        "sd": sd,
        "loa_low": mean_diff - z * sd,
        "loa_high": mean_diff + z * sd,
    }


# --------------------------------------------------------------------------------------
# landmarks
# --------------------------------------------------------------------------------------

def radial_errors(x_pred: Any, y_pred: Any, x_true: Any, y_true: Any) -> np.ndarray:
    """Euclidean distance per point; a missing prediction (``nan``) gives ``nan``."""
    xp, yp, xt, yt = (_floats(v) for v in (x_pred, y_pred, x_true, y_true))
    _same_length(xp, yp, xt, yt)
    return np.hypot(xp - xt, yp - yt)


def mre(errors: Any, scale: Any = None) -> float:
    """Mean radial error. ``scale`` (scalar or per point) converts units, e.g. image px to
    512-px crop px or to mm. Missing (``nan``) errors are ignored; report their count apart."""
    e = _floats(errors)
    if scale is not None:
        e = e * _floats(np.broadcast_to(np.asarray(scale, dtype=float), e.shape))
    e = e[~np.isnan(e)]
    return float(np.mean(e)) if len(e) else math.nan


def nme(errors: Any, norm: Any) -> float:
    """Normalised mean error: mean of ``error / norm`` (norm = interpupillary distance, or
    sn-pog_s for profile landmarks, in the same pixel units as the errors)."""
    e = _floats(errors)
    d = _floats(np.broadcast_to(np.asarray(norm, dtype=float), e.shape))
    if np.any(d[~np.isnan(e)] <= 0):
        raise ValueError("normalisation distances must be positive")
    r = e / d
    r = r[~np.isnan(r)]
    return float(np.mean(r)) if len(r) else math.nan


def sdr(errors_mm: Any, thresholds: Iterable[float]) -> dict[float, float]:
    """Successful detection rate (Wang et al. 2016): share of points with error ``< z`` mm.

    The comparison is strict. A missing prediction (``nan`` or ``inf``) is a failed
    detection and stays in the denominator."""
    e = _floats(errors_mm)
    n = len(e)
    e = np.where(np.isnan(e), np.inf, e)
    return {float(z): (float(np.mean(e < z)) if n else math.nan) for z in thresholds}


# --------------------------------------------------------------------------------------
# segmentation
# --------------------------------------------------------------------------------------

def dice(tp: Any, fp: Any, fn: Any) -> Any:
    """Dice = 2TP / (2TP + FP + FN); elementwise for arrays, ``nan`` where TP+FP+FN = 0."""
    tp_, fp_, fn_ = (np.asarray(v, dtype=float) for v in (tp, fp, fn))
    den = 2 * tp_ + fp_ + fn_
    with np.errstate(divide="ignore", invalid="ignore"):
        out = np.where(den > 0, 2 * tp_ / np.where(den > 0, den, 1.0), np.nan)
    return float(out) if out.ndim == 0 else out


def iou(tp: Any, fp: Any, fn: Any) -> Any:
    """IoU = TP / (TP + FP + FN); elementwise for arrays, ``nan`` where TP+FP+FN = 0."""
    tp_, fp_, fn_ = (np.asarray(v, dtype=float) for v in (tp, fp, fn))
    den = tp_ + fp_ + fn_
    with np.errstate(divide="ignore", invalid="ignore"):
        out = np.where(den > 0, tp_ / np.where(den > 0, den, 1.0), np.nan)
    return float(out) if out.ndim == 0 else out


# --------------------------------------------------------------------------------------
# probability calibration
# --------------------------------------------------------------------------------------

def _bin_index(p: np.ndarray, n_bins: int) -> np.ndarray:
    return np.minimum((p * n_bins).astype(np.intp), n_bins - 1)


def _check_probs(p: np.ndarray) -> None:
    if np.any(~np.isfinite(p)) or np.any(p < 0) or np.any(p > 1):
        raise ValueError("probabilities must be finite and within [0, 1]")


def ece(p: Any, correct: Any, n_bins: int = 15) -> float:
    """Expected calibration error with ``n_bins`` equal-width bins on [0, 1].

    ``p`` is the predicted probability of the predicted answer and ``correct`` is 1 when that
    answer was right. Bins are ``[i/n, (i+1)/n)`` with the last bin closed. ECE is
    ``sum_b |B_b|/N * |acc(B_b) - conf(B_b)|``."""
    pr, c = _floats(p), _floats(correct)
    _same_length(pr, c)
    if n_bins < 1:
        raise ValueError("n_bins must be >= 1")
    if len(pr) == 0:
        return math.nan
    _check_probs(pr)
    idx = _bin_index(pr, n_bins)
    sum_p = np.bincount(idx, weights=pr, minlength=n_bins)
    sum_c = np.bincount(idx, weights=c, minlength=n_bins)
    return float(np.sum(np.abs(sum_c - sum_p)) / len(pr))


def reliability_bins(p: Any, correct: Any, n_bins: int = 15) -> list[dict[str, float]]:
    """Per-bin count, mean confidence and accuracy (non-empty bins only), for reports."""
    pr, c = _floats(p), _floats(correct)
    _same_length(pr, c)
    if len(pr) == 0:
        return []
    _check_probs(pr)
    idx = _bin_index(pr, n_bins)
    rows = []
    for b in range(n_bins):
        m = idx == b
        if m.any():
            rows.append({
                "bin": f"[{b / n_bins:.3f}, {(b + 1) / n_bins:.3f}{']' if b == n_bins - 1 else ')'}",
                "n": int(m.sum()),
                "confidence": float(pr[m].mean()),
                "accuracy": float(c[m].mean()),
            })
    return rows


# --------------------------------------------------------------------------------------
# relative errors, quantiles
# --------------------------------------------------------------------------------------

def quantile(x: Any, q: float) -> float:
    """Type-7 (numpy "linear") quantile that tolerates ``inf`` (a missing measurement counted
    as an unbounded error): the result is ``inf`` when an infinite order statistic is needed."""
    v = np.sort(_floats(x))
    v = v[~np.isnan(v)]
    n = len(v)
    if n == 0:
        return math.nan
    if not 0.0 <= q <= 1.0:
        raise ValueError("q must be within [0, 1]")
    h = (n - 1) * q
    lo, hi = int(math.floor(h)), int(math.ceil(h))
    frac = h - lo
    if frac == 0.0 or lo == hi:
        return float(v[lo])
    if math.isinf(v[hi]):
        return math.inf
    return float(v[lo] + frac * (v[hi] - v[lo]))


def rel_errors(pred: Any, ref: Any) -> np.ndarray:
    """Signed relative errors ``(pred - ref) / ref``."""
    p, r = _floats(pred), _floats(ref)
    _same_length(p, r)
    if np.any(r == 0):
        raise ValueError("reference values must be non-zero for relative errors")
    return (p - r) / r


class RelErrorStats(NamedTuple):
    median: float
    p95: float
    abs: np.ndarray


def rel_error_stats(pred: Any, ref: Any) -> RelErrorStats:
    """Median and 95th percentile of the absolute relative error ``|pred - ref| / |ref|``,
    plus the per-item absolute relative errors. A missing prediction (``nan``) counts as an
    unbounded error (``inf``)."""
    e = np.abs(rel_errors(pred, ref))
    e = np.where(np.isnan(e), np.inf, e)
    return RelErrorStats(median=quantile(e, 0.5), p95=quantile(e, 0.95), abs=e)


# --------------------------------------------------------------------------------------
# abstention ("undetermined") thresholds
# --------------------------------------------------------------------------------------

class RiskCoverage(NamedTuple):
    threshold: float
    coverage: float
    precision: float


def risk_coverage(
    confidence: Any, correct: Any, min_precision: float = 0.95, *, split: str | None = None
) -> RiskCoverage:
    """Pick the confidence threshold with maximum coverage whose precision on accepted
    answers is ``>= min_precision``. An answer is accepted when ``confidence >= threshold``;
    tied confidences are accepted or rejected together.

    This is a tuning function: it raises :class:`TestSplitTuningError` for ``split="test"``.
    When no threshold reaches the precision, it returns ``threshold=inf, coverage=0``."""
    _guard_split(split)
    conf, corr = _floats(confidence), _floats(correct)
    _same_length(conf, corr)
    n = len(conf)
    if n == 0:
        return RiskCoverage(math.inf, 0.0, math.nan)
    if np.any(~np.isfinite(conf)):
        raise ValueError("confidence values must be finite")
    order = np.argsort(-conf, kind="stable")
    c_sorted = conf[order]
    k_sorted = corr[order]
    cum_correct = np.cumsum(k_sorted)
    cum_n = np.arange(1, n + 1, dtype=float)
    precision = cum_correct / cum_n
    last_of_tie = np.r_[c_sorted[1:] != c_sorted[:-1], True]
    ok = last_of_tie & (precision >= min_precision - 1e-12)
    if not ok.any():
        return RiskCoverage(math.inf, 0.0, math.nan)
    i = int(np.flatnonzero(ok).max())
    return RiskCoverage(float(c_sorted[i]), float((i + 1) / n), float(precision[i]))


def apply_threshold(confidence: Any, correct: Any, threshold: float) -> tuple[float, float]:
    """Coverage and precision on accepted answers for a fixed threshold (no tuning)."""
    conf, corr = _floats(confidence), _floats(correct)
    _same_length(conf, corr)
    if len(conf) == 0:
        return math.nan, math.nan
    accepted = conf >= threshold
    cov = float(np.mean(accepted))
    prec = float(np.mean(corr[accepted])) if accepted.any() else math.nan
    return cov, prec
