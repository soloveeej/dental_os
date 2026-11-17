"""Patient bootstrap, Clopper-Pearson and rater agreement (photoanalysis.evaluation.stats)."""
import math
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import pytest

try:
    import photoanalysis  # noqa: F401
except ModuleNotFoundError:  # source checkout without installation
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from scipy.stats import binomtest

from photoanalysis.evaluation import io as E
from photoanalysis.evaluation import stats as S


def _rows(seed: int = 0):
    rng = np.random.default_rng(seed)
    rows = []
    for p in range(12):
        for j in range(int(rng.integers(1, 6))):  # patients with different numbers of rows
            rows.append({"patient_id": f"P{p:02d}", "row": f"P{p:02d}-{j}", "correct": float(rng.random() < 0.8)})
    return rows


def _accuracy(rows) -> float:
    return float(np.mean([r["correct"] for r in rows]))


def test_bootstrap_is_reproducible_with_a_seed():
    rows = _rows()
    a = S.patient_bootstrap(rows, _accuracy, n_boot=200, seed=5)
    b = S.patient_bootstrap(rows, _accuracy, n_boot=200, seed=5)
    c = S.patient_bootstrap(rows, _accuracy, n_boot=200, seed=6)
    assert a == b
    assert a != c
    lo, hi = a
    assert lo <= _accuracy(rows) <= hi
    # row order does not change the draws (patients are sorted before drawing)
    assert S.patient_bootstrap(list(reversed(rows)), _accuracy, n_boot=200, seed=5) == pytest.approx(a)


def test_bootstrap_resamples_whole_patients():
    rows = _rows(1)
    per_patient = Counter(r["patient_id"] for r in rows)
    violations = []

    def stat(sample):
        counts = Counter(r["row"] for r in sample)
        for pid, n_rows in per_patient.items():
            mine = [counts[f"{pid}-{j}"] for j in range(n_rows)]
            if len(set(mine)) != 1:  # every row of a drawn patient appears equally often
                violations.append((pid, mine))
        drawn = Counter(r["patient_id"] for r in sample)
        assert sum(drawn[p] // per_patient[p] for p in drawn) == len(per_patient)  # n_patients draws
        return _accuracy(sample)

    S.patient_bootstrap(rows, stat, n_boot=100, seed=0)
    assert violations == []


def test_bootstrap_on_tables_and_column_mappings():
    rows = _rows(2)
    table = E.Table("t", {"patient_id": [r["patient_id"] for r in rows], "correct": [r["correct"] for r in rows]})
    columns = {"patient_id": np.array([r["patient_id"] for r in rows]), "correct": np.array([r["correct"] for r in rows])}
    ci_rows = S.patient_bootstrap(rows, _accuracy, n_boot=150, seed=3)
    ci_table = S.patient_bootstrap(table, lambda t: float(np.mean(t["correct"])), n_boot=150, seed=3)
    ci_cols = S.patient_bootstrap(columns, lambda t: float(np.mean(t["correct"])), n_boot=150, seed=3)
    assert ci_table == pytest.approx(ci_rows)
    assert ci_cols == pytest.approx(ci_rows)


def test_ratio_bootstrap_equals_generic_bootstrap():
    rows = _rows(4)
    pids = [r["patient_id"] for r in rows]
    corr = np.array([r["correct"] for r in rows])
    fast = S.ratio_bootstrap(pids, corr, np.ones(len(corr)), n_boot=300, seed=9)
    slow = S.patient_bootstrap(rows, _accuracy, n_boot=300, seed=9)
    assert fast == pytest.approx(slow)


def test_iid_bootstrap_and_degenerate_inputs():
    values = [{"v": float(v)} for v in range(20)]
    lo, hi = S.patient_bootstrap(values, lambda r: np.mean([x["v"] for x in r]), patient_key=None, n_boot=200, seed=1)
    assert lo < 9.5 < hi
    one = [{"patient_id": "P1", "correct": 1.0}, {"patient_id": "P1", "correct": 0.0}]
    assert S.patient_bootstrap(one, _accuracy, n_boot=50) == (0.5, 0.5)
    assert all(math.isnan(x) for x in S.patient_bootstrap([], _accuracy, n_boot=10))


@pytest.mark.parametrize("k,n", [(0, 10), (1, 200), (3, 50), (49, 50), (50, 50), (7, 7), (0, 1)])
def test_clopper_pearson_matches_scipy(k, n):
    ref = binomtest(k, n).proportion_ci(method="exact")
    lo, hi = S.clopper_pearson(k, n)
    assert lo == pytest.approx(ref.low, abs=1e-12)
    assert hi == pytest.approx(ref.high, abs=1e-12)


def test_clopper_pearson_alpha_and_errors():
    ref = binomtest(4, 40).proportion_ci(confidence_level=0.9, method="exact")
    assert S.clopper_pearson(4, 40, alpha=0.1) == pytest.approx((ref.low, ref.high))
    assert S.clopper_pearson(0, 0) == (0.0, 1.0)
    with pytest.raises(ValueError):
        S.clopper_pearson(5, 3)


def test_rater_pairs_inter_and_intra():
    items = ["a", "a", "a", "b", "b", "c", "c"]
    raters = ["doctor_a", "doctor_b", "model", "doctor_a", "doctor_a@2", "doctor_b", "doctor_c"]
    assert S.split_rater("doctor_a@2") == ("doctor_a", 2)
    assert S.rater_pairs(items, raters, kind="inter") == [(0, 1), (5, 6)]
    assert S.rater_pairs(items, raters, kind="intra") == [(3, 4)]
    # priority decides the order: listed doctors first, then the rest alphabetically
    assert S.rater_pairs(items, raters, kind="inter", priority=["doctor_c", "doctor_b"]) == [(1, 0), (6, 5)]
    ref = S.select_reference(items, raters, priority=["doctor_b"])
    assert ref.tolist() == [1, 3, 5]  # doctor_b where present, otherwise the first doctor; never the model


def _landmarks(records):
    return E.table_from_records("landmarks", records)


def test_landmark_agreement_between_annotators():
    base = dict(patient_id="P1", image_id="img", x_pred=0.0, y_pred=0.0, crop_scale=0.5, norm_px=100.0,
                mm_per_px=0.1, split="test")
    t = _landmarks([
        dict(base, name="sn", x_true=10.0, y_true=10.0, rater_true="doctor_a"),
        dict(base, name="sn", x_true=13.0, y_true=14.0, rater_true="doctor_b"),       # 5 px apart
        dict(base, name="pu_r", x_true=0.0, y_true=0.0, rater_true="doctor_a"),
        dict(base, name="pu_r", x_true=0.0, y_true=1.0, rater_true="doctor_b"),       # 1 px apart
        dict(base, name="pu_r", x_true=0.0, y_true=2.0, rater_true="doctor_a@2"),     # repeat session
    ])
    inter = S.landmark_agreement(t, kind="inter")
    assert inter["n_pairs"] == 2
    assert inter["mre_px_image"] == pytest.approx(3.0)
    assert inter["mre_px_crop"] == pytest.approx(1.5)
    assert inter["mre_mm"] == pytest.approx(0.3)
    assert inter["nme"] == pytest.approx(0.03)
    intra = S.landmark_agreement(t, kind="intra")
    assert intra["n_pairs"] == 1 and intra["mre_px_image"] == pytest.approx(2.0)


def test_kappa_and_icc_agreement_between_doctors():
    cat, cont = [], []
    a_vals = ["flat", "consonant", "reverse", "flat", "consonant", "flat"]
    b_vals = ["flat", "consonant", "reverse", "consonant", "consonant", "flat"]
    for i, (a, b) in enumerate(zip(a_vals, b_vals)):
        base = dict(patient_id=f"P{i}", case_id="c1", key="smile.arc", split="test")
        cat += [dict(base, rater="doctor_a", value=a), dict(base, rater="doctor_b", value=b),
                dict(base, rater="model", value=a)]
        cbase = dict(patient_id=f"P{i}", case_id="c1", key="smile.gingival_display", unit="mm", split="test")
        cont += [dict(cbase, rater="doctor_a", value=float(i)), dict(cbase, rater="doctor_b", value=float(i) + 0.1 * (-1) ** i)]
    cat_t = E.table_from_records("categorical", cat)
    from sklearn.metrics import cohen_kappa_score

    k = S.kappa_agreement(cat_t, "smile.arc")
    assert k["n"] == 6 and k["kappa"] == pytest.approx(cohen_kappa_score(a_vals, b_vals))
    levels = ["reverse", "flat", "consonant"]
    kw = S.kappa_agreement(cat_t, "smile.arc", labels=levels, weights="linear")
    assert kw["kappa"] == pytest.approx(cohen_kappa_score(a_vals, b_vals, labels=levels, weights="linear"))
    cont_t = E.table_from_records("continuous", cont)
    icc = S.icc_agreement(cont_t, "smile.gingival_display")
    assert icc["n"] == 6 and icc["icc"] > 0.99 and icc["icc_lo"] < icc["icc"] < icc["icc_hi"]
    assert icc["mean_diff"] == pytest.approx(0.0)
    assert icc["loa_abs"] == pytest.approx(1.96 * np.std([0.1, -0.1] * 3, ddof=1))
