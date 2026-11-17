"""Known-value tests of the pure metric functions (photoanalysis.evaluation.metrics)."""
import math
import sys
from pathlib import Path

import numpy as np
import pytest

try:
    import photoanalysis  # noqa: F401
except ModuleNotFoundError:  # source checkout without installation
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from photoanalysis.evaluation import metrics as M

SHROUT_FLEISS = [[9, 2, 5, 8], [6, 1, 3, 2], [8, 4, 6, 8], [7, 1, 2, 6], [10, 5, 6, 9], [6, 2, 4, 7]]


def test_icc_shrout_fleiss_example():
    icc1, lo1, hi1 = M.icc_1_1(SHROUT_FLEISS)
    icc2, lo2, hi2 = M.icc_2_1(SHROUT_FLEISS)
    icc3, lo3, hi3 = M.icc_3_1(SHROUT_FLEISS)
    assert round(icc1, 2) == 0.17
    assert round(icc2, 2) == 0.29
    assert round(icc3, 2) == 0.71
    # F-based 95% intervals as published for this data set (psych::ICC, McGraw & Wong 1996)
    assert (round(lo1, 3), round(hi1, 2)) == (-0.133, 0.72)
    assert (round(lo2, 3), round(hi2, 2)) == (0.019, 0.76)
    assert (round(lo3, 3), round(hi3, 2)) == (0.342, 0.95)


def test_icc_anova_mean_squares():
    a = M.anova_two_way(SHROUT_FLEISS)
    assert (round(a["msr"], 2), round(a["msc"], 2), round(a["mse"], 2), round(a["msw"], 2)) == (11.24, 32.49, 1.02, 6.26)


def test_icc_perfect_agreement_and_bad_input():
    x = np.array([1.0, 2.0, 4.0, 7.0])
    assert M.icc_2_1(np.column_stack([x, x])) == (1.0, 1.0, 1.0)
    assert M.icc_3_1(np.column_stack([x, x + 1.0]))[0] == 1.0  # consistency ignores a constant bias
    assert M.icc_2_1(np.column_stack([x, x + 1.0]))[0] < 1.0   # absolute agreement does not
    with pytest.raises(ValueError):
        M.icc_2_1([[1.0, 2.0]])
    with pytest.raises(ValueError):
        M.icc_2_1([[1.0, np.nan], [2.0, 3.0]])


@pytest.mark.parametrize("weights", [None, "linear", "quadratic"])
def test_cohen_kappa_matches_sklearn(weights):
    from sklearn.metrics import cohen_kappa_score

    rng = np.random.default_rng(7)
    a = rng.integers(0, 4, 300)
    b = np.where(rng.random(300) < 0.65, a, rng.integers(0, 4, 300))
    assert M.cohen_kappa(a, b, weights=weights) == pytest.approx(cohen_kappa_score(a, b, weights=weights), abs=1e-12)
    levels = ["none", "mild", "moderate", "severe"]
    sa, sb = [levels[i] for i in a], [levels[i] for i in b]
    assert M.cohen_kappa(sa, sb, weights=weights, labels=levels) == pytest.approx(
        cohen_kappa_score(sa, sb, weights=weights, labels=levels), abs=1e-12)


def test_cohen_kappa_edge_cases():
    assert M.cohen_kappa(["a", "b", "a"], ["a", "b", "a"]) == pytest.approx(1.0)
    assert math.isnan(M.cohen_kappa(["a", "a"], ["a", "a"]))  # no expected disagreement
    with pytest.raises(ValueError):
        M.cohen_kappa(["a", "x"], ["a", "b"], labels=["a", "b"])


def test_classification_metrics_match_sklearn():
    from sklearn.metrics import accuracy_score, confusion_matrix, f1_score, recall_score

    rng = np.random.default_rng(3)
    t = rng.integers(0, 3, 200).astype(str)
    p = np.where(rng.random(200) < 0.8, t, rng.integers(0, 3, 200).astype(str))
    labels = ["0", "1", "2"]
    assert M.accuracy(t, p) == pytest.approx(accuracy_score(t, p))
    cm, labs = M.confusion_matrix(t, p, labels=labels)
    assert labs == labels and (cm == confusion_matrix(t, p, labels=labels)).all()
    rec = M.per_class_recall(t, p, labels=labels)
    assert [rec[c] for c in labels] == pytest.approx(list(recall_score(t, p, labels=labels, average=None)))
    prf = M.precision_recall_f1(t, p, positive="1")
    tb, pb = (t == "1").astype(int), (p == "1").astype(int)
    assert prf["f1"] == pytest.approx(f1_score(tb, pb))
    sens, spec = M.sensitivity_specificity(t, p, positive="1")
    assert sens == pytest.approx(recall_score(tb, pb))
    assert spec == pytest.approx(recall_score(1 - tb, 1 - pb))


def test_undetermined_counts_as_wrong():
    t = ["a", "a", "b", "b"]
    p = ["a", M.UNDETERMINED, "b", "a"]
    assert M.accuracy(t, p) == 0.5
    assert M.per_class_recall(t, p) == {"a": 0.5, "b": 0.5}
    prf = M.precision_recall_f1(["1", "0", "0"], ["1", M.UNDETERMINED, "0"], positive="1")
    assert prf["specificity"] == 0.5 and prf["fp"] == 0


def test_bland_altman_hand_example():
    ba = M.bland_altman([1.0, 2.0, 3.0, 4.0], [1.5, 1.5, 3.5, 3.5])
    sd = math.sqrt(1.0 / 3.0)
    assert ba["mean_diff"] == pytest.approx(0.0)
    assert ba["sd"] == pytest.approx(sd)
    assert ba["loa_low"] == pytest.approx(-1.96 * sd)
    assert ba["loa_high"] == pytest.approx(1.96 * sd)
    ba2 = M.bland_altman([2.0, 3.0, 4.0], [1.0, 2.0, 2.0])
    assert ba2["mean_diff"] == pytest.approx(4.0 / 3.0)
    assert ba2["loa_high"] - ba2["loa_low"] == pytest.approx(2 * 1.96 * np.std([1, 1, 2], ddof=1))


def test_mre_nme_sdr_hand_example():
    # radial errors 3-4-5 triangle: (3,4) -> 5 px
    e = M.radial_errors([3.0, 0.0, np.nan], [4.0, 1.0, np.nan], [0.0, 0.0, 1.0], [0.0, 0.0, 1.0])
    assert e[0] == pytest.approx(5.0) and e[1] == pytest.approx(1.0) and math.isnan(e[2])
    assert M.mre(e) == pytest.approx(3.0)                  # missing point ignored
    assert M.mre(e, scale=0.25) == pytest.approx(0.75)     # image px -> 512-px crop
    assert M.nme(e, norm=[10.0, 2.0, 5.0]) == pytest.approx((0.5 + 0.5) / 2)
    errors_mm = [0.5, 1.5, 2.0, 2.5, 3.5, np.nan]
    s = M.sdr(errors_mm, [2, 3, 4])
    # strict "<": 2.0 mm is not a success at 2 mm; the missing point is a failure
    assert s == {2.0: pytest.approx(2 / 6), 3.0: pytest.approx(4 / 6), 4.0: pytest.approx(5 / 6)}


def test_dice_iou():
    assert M.dice(8, 1, 1) == pytest.approx(16 / 18)
    assert M.iou(8, 1, 1) == pytest.approx(0.8)
    d = M.dice([8, 0], [1, 0], [1, 0])
    assert d[0] == pytest.approx(16 / 18) and math.isnan(d[1])


def test_ece_zero_when_perfectly_calibrated():
    p = np.repeat([0.95, 0.8, 0.6, 0.3], [20, 10, 5, 10])
    correct = np.concatenate([np.r_[np.ones(19), 0], np.r_[np.ones(8), np.zeros(2)], np.r_[np.ones(3), np.zeros(2)],
                              np.r_[np.ones(3), np.zeros(7)]])
    assert M.ece(p, correct) == pytest.approx(0.0, abs=1e-12)
    rng = np.random.default_rng(11)
    q = rng.random(200_000)
    c = (rng.random(200_000) < q).astype(float)
    assert M.ece(q, c) < 0.01
    assert M.ece(np.full(100, 0.9), np.zeros(100)) == pytest.approx(0.9)  # always wrong, always confident
    assert len(M.reliability_bins(p, correct)) == 4


def test_rel_error_stats_and_quantile():
    st = M.rel_error_stats([1.01, 0.98, 1.0, 1.03], [1.0, 1.0, 1.0, 1.0])
    assert st.median == pytest.approx(0.015)
    assert st.p95 == pytest.approx(np.percentile([0.01, 0.02, 0.0, 0.03], 95))
    median, p95, abs_err = st
    assert list(abs_err) == pytest.approx([0.01, 0.02, 0.0, 0.03])
    st2 = M.rel_error_stats([1.0, np.nan], [1.0, 1.0])  # a missing prediction is an unbounded error
    assert math.isinf(st2.p95)
    assert M.quantile([1, 2, 3, 4], 0.5) == pytest.approx(2.5)


def test_risk_coverage_threshold_selection():
    conf = [0.9, 0.8, 0.7, 0.6, 0.5, 0.4]
    corr = [1, 1, 1, 1, 0, 0]
    rc = M.risk_coverage(conf, corr, min_precision=0.95)
    assert (rc.threshold, rc.coverage, rc.precision) == (0.6, pytest.approx(4 / 6), 1.0)
    rc = M.risk_coverage(conf, corr, min_precision=0.75)  # 4/5 = 0.8 >= 0.75 -> accept down to 0.5
    assert rc.threshold == 0.5 and rc.coverage == pytest.approx(5 / 6)
    # ties are accepted together: accepting the tie at 0.5 would drop precision below 0.8
    rc = M.risk_coverage([0.9, 0.5, 0.5, 0.5], [1, 1, 0, 0], min_precision=0.8)
    assert rc.threshold == 0.9 and rc.coverage == 0.25
    rc = M.risk_coverage([0.9, 0.8], [0, 0])
    assert math.isinf(rc.threshold) and rc.coverage == 0.0
    assert M.apply_threshold(conf, corr, 0.6) == (pytest.approx(4 / 6), 1.0)


def test_risk_coverage_refuses_test_split():
    with pytest.raises(M.TestSplitTuningError):
        M.risk_coverage([0.5], [1], split="test")
    assert M.risk_coverage([0.5], [1], split="val").coverage == 1.0
