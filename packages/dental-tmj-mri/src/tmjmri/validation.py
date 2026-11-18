"""Safety gate of the disc model (stage а): a true DDwoR given ``ddwor = false``.

Decision 2026-11-05, item 4: H1 (a true DDwoR read as normal) and H8 (a true DDwoR read as
DDwR) are S4, hence a safety metric for stage (а). Its form, decision 2026-11-06, item 3:

* counted per patient, and only on a consensus or surgical reference standard;
* a miss is any output that gives the planner flag ``ddwor = false`` (``assemble.ddwor_value``:
  today the summaries ``normal`` and ``ddwr``);
* both conditions hold: point estimate <= 2 % AND upper bound <= 5 %. A bound <= 2 % would
  measure the noise of the reference, not the model: one reader alone errs by about 2-2.5 %;
* at least 59 patients without a miss, 93 with one, 124 with two (they follow from the bound);
* an undetermined output (``ddwor = null``) is not a miss only because the planner treats null
  as "not cleared" — the ``null_means`` contract of tmj_flags, a gate of the integration.

Our readings (assumption 30): the bound is the one-sided 95 % exact (Clopper-Pearson) upper
bound — the minimum sizes the clinician gave are exactly what it yields; the test is the
external test (a held-out centre or scanner); a patient counts when at least one of his joints
is a reference DDwoR and is missed when any such joint gets ``ddwor = false``.

``integrity.verify_model_card`` refuses a model card that declares disc outputs unless this
metric, recomputed from its counts, passes; unless its denominator is every patient with a
reference DDwoR in the external test of the imported datasets it names; and unless each of
those datasets declares a consensus or surgical reference standard.
"""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Iterable
from typing import Any

POINT_LIMIT = 0.02                      # decision 2026-11-06, item 3
BOUND_LIMIT = 0.05                      # decision 2026-11-06, item 3
CONFIDENCE = 0.95                       # one-sided (assumption 30; reproduces 59 / 93 / 124)
REFERENCE_CATEGORY = "ddwor"
REFERENCE_STANDARDS = ("consensus", "surgical")
DISC_OUTPUTS = ("disc_position", "disc_reduction")
METRIC_KEY = "ddwor_missed_per_patient"


def _binom_cdf(k: int, n: int, p: float) -> float:
    if p <= 0.0:
        return 1.0
    if p >= 1.0:
        return 1.0 if k >= n else 0.0
    lp, lq = math.log(p), math.log1p(-p)
    return min(1.0, sum(math.exp(math.lgamma(n + 1) - math.lgamma(i + 1) - math.lgamma(n - i + 1) + i * lp + (n - i) * lq)
                        for i in range(0, k + 1)))


def upper_bound(k: int, n: int, confidence: float = CONFIDENCE) -> float:
    """One-sided exact (Clopper-Pearson) upper bound of a binomial share k/n."""
    if n <= 0:
        return 1.0
    if k >= n:
        return 1.0
    alpha = 1.0 - confidence
    lo, hi = k / n, 1.0
    for _ in range(200):                # bisection: P(X <= k | p) = alpha
        mid = (lo + hi) / 2.0
        if _binom_cdf(k, n, mid) > alpha:
            lo = mid
        else:
            hi = mid
    return hi


def passes(k: int, n: int) -> bool:
    """Both conditions of the gate: point estimate <= 2 % and upper bound <= 5 %."""
    return n > 0 and k / n <= POINT_LIMIT and upper_bound(k, n) <= BOUND_LIMIT


def minimum_patients(misses: int) -> int:
    """Smallest test (patients with a reference DDwoR) that can pass with this many misses."""
    n = misses + 1
    while not passes(misses, n):
        n += 1
    return n


def eligible_for_acceptance(joint: dict[str, Any]) -> bool:
    """Whether a joint of the findings may enter a test set of an acceptance criterion: not when
    a read comes from a series without a cross-series partner (decision 2026-11-10, item 1:
    swapped sides can create a miss or hide one) or from a 2D export (decision 2026-11-08,
    item 2). The evaluation of stage (а) passes only such joints to ``ddwor_safety`` and to the
    other acceptance metrics."""
    return joint.get("acceptance_eligible") is True and not joint.get("acceptance_exclusions")   # review B-10


def ddwor_safety(joints: Iterable[tuple[str, str, str]], split: str = "external_test",
                 datasets: Iterable[str] = ()) -> dict[str, Any]:
    """joints: (patient, reference summary, model summary) per joint of the test. Returns the
    record a model card carries under safety.ddwor_missed_per_patient; ``datasets`` are the
    hashes of the datasets whose external test was evaluated."""
    from .assemble import ddwor_value

    patients: set[str] = set()
    missed: set[str] = set()
    missed_as: Counter = Counter()
    null_joints = 0
    for patient, ref, pred in joints:
        if ref != REFERENCE_CATEGORY:
            continue
        patients.add(patient)
        value = ddwor_value(pred)
        if value is False:              # any output that clears the joint of DDwoR is a miss
            missed.add(patient)
            missed_as[pred] += 1
        elif value is None:             # not cleared: safe only with the planner's null contract
            null_joints += 1
    n, k = len(patients), len(missed)
    return {"unit": "patient", "split": split, "datasets": sorted(set(datasets)), "n_patients": n,
            "n_missed": k, "missed_as": dict(sorted(missed_as.items())), "null_joints": null_joints,
            "null_means": "not_cleared", "point_estimate": (k / n) if n else None,
            "upper_bound_95": upper_bound(k, n),
            "limits": {"point_estimate": POINT_LIMIT, "upper_bound_95": BOUND_LIMIT},
            "passed": passes(k, n)}


def is_reference_ddwor(record: dict[str, Any]) -> bool:
    """A label record (labels.jsonl) whose reference is DDwoR: the summary label is `ddwor`
    (joint or image level), or, for a joint-level record, a displaced closed-mouth disc with
    reduction "no" (mapped, or derived from a closed/open pair, which derives "no" only for a
    displaced disc)."""
    lab = {**(record.get("mapped") or {}), **(record.get("derived") or {})}
    if lab.get("disc_closed.summary") == REFERENCE_CATEGORY:
        return True
    if record.get("level") == "joint" and lab.get("disc_open.reduction") == "no":
        derived_pair = (record.get("derived") or {}).get("disc_open.reduction") == "no"
        return derived_pair or lab.get("disc_closed.category") == "displaced"
    return False


def reference_ddwor_patients(labels: Iterable[dict[str, Any]], split: str = "external_test") -> set[str]:
    """Patients with at least one reference-DDwoR joint in one split of an imported dataset."""
    return {r.get("subject_ref") for r in labels if r.get("split") == split and is_reference_ddwor(r)}


def check_model_card(card: dict[str, Any]) -> list[str]:
    """Problems of the safety gate for a model card (empty = met or not applicable)."""
    if not set(card.get("outputs") or []) & set(DISC_OUTPUTS):
        return []
    m = (card.get("safety") or {}).get(METRIC_KEY)
    if not m:
        return [f"safety metric {METRIC_KEY} missing for a model with disc outputs"]
    probs = []
    if m.get("split") != "external_test":
        probs.append("the safety metric must come from the external test")
    if m.get("unit") != "patient":
        probs.append("the safety metric is counted per patient")
    n, k = int(m.get("n_patients") or 0), int(m.get("n_missed") or 0)
    if not passes(k, n):                 # recomputed: the card's own 'passed' is not trusted
        point = f"{k / n:.4f}" if n else "none"
        probs.append(f"DDwoR given ddwor = false: {k} of {n} patients, point estimate {point} (limit "
                     f"{POINT_LIMIT}), upper bound {upper_bound(k, n):.4f} (limit {BOUND_LIMIT}); "
                     f"at least {minimum_patients(k)} patients are needed with {k} misses")
    return probs
