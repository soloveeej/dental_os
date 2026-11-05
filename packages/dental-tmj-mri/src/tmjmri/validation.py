"""Safety gate of the disc model (stage а): DDwoR read as `normal` or `ddwr`.

Decision 2026-11-05, item 4: H1 (a true DDwoR read as normal) and H8 (a true DDwoR read as
DDwR) are S4; the safety metric for stage (а) is "at most 2 % of DDwoR labelled `normal` or
`ddwr`". The share is taken over the joints whose reference summary is `ddwor`, on the
external test (a held-out centre or scanner). The gate uses the one-sided 95 % exact
(Clopper-Pearson) upper bound of the share, as the dental-ct template rates the probability
after controls by the upper bound of the confidence interval (our reading, assumption 30).
Without a single miss, 149 DDwoR joints are needed for the bound to stay within 2 %.

`integrity.verify_model_card` refuses a model card that declares disc outputs unless this
metric, recomputed from its counts, passes, and unless its denominator equals the number of
reference DDwoR joints in the external-test split of the imported datasets it names
(``reference_ddwor_joints``): an evaluation on a subset, or one that dropped joints the model
did not answer, does not pass.
"""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Iterable
from typing import Any

DDWOR_MISS_LIMIT = 0.02                 # decision 2026-11-05, item 4
MISSED_AS = ("normal", "ddwr")          # the two readings the decision names
REFERENCE_CATEGORY = "ddwor"
CONFIDENCE = 0.95                       # one-sided (assumption 30)
DISC_OUTPUTS = ("disc_position", "disc_reduction")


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


def ddwor_missed(pairs: Iterable[tuple[str, str]], split: str = "external_test",
                 datasets: Iterable[str] = ()) -> dict[str, Any]:
    """pairs: (reference summary, model summary) per joint. Returns the metric record a model
    card carries under safety.ddwor_missed_as_normal_or_ddwr; ``datasets`` are the dataset
    hashes whose external-test split was evaluated."""
    got = Counter(pred for ref, pred in pairs if ref == REFERENCE_CATEGORY)
    n = sum(got.values())
    k = sum(got[c] for c in MISSED_AS)
    ub = upper_bound(k, n)
    return {"split": split, "datasets": sorted(set(datasets)), "n_ddwor": n, "n_missed": k,
            "missed_as": {c: got[c] for c in MISSED_AS}, "rate": (k / n) if n else None,
            "upper_bound_95": ub, "limit": DDWOR_MISS_LIMIT, "passed": bool(n > 0 and ub <= DDWOR_MISS_LIMIT)}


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


def reference_ddwor_joints(labels: Iterable[dict[str, Any]], split: str = "external_test") -> int:
    """Number of joints (subject and side; image- and joint-level records of one joint count
    once) whose reference is DDwoR, in one split of an imported dataset (labels.jsonl)."""
    return len({(r.get("subject_ref"), r.get("side")) for r in labels
                if r.get("split") == split and is_reference_ddwor(r)})


def check_model_card(card: dict[str, Any]) -> list[str]:
    """Problems of the safety gate for a model card (empty = met or not applicable)."""
    if not set(card.get("outputs") or []) & set(DISC_OUTPUTS):
        return []
    m = (card.get("safety") or {}).get("ddwor_missed_as_normal_or_ddwr")
    if not m:
        return ["safety metric ddwor_missed_as_normal_or_ddwr missing for a model with disc outputs"]
    probs = []
    if m.get("split") != "external_test":
        probs.append("the safety metric must come from the external test")
    n, k = int(m.get("n_ddwor") or 0), int(m.get("n_missed") or 0)
    ub = upper_bound(k, n)                # recomputed: the card's own 'passed' is not trusted
    if not (n > 0 and ub <= DDWOR_MISS_LIMIT):
        probs.append(f"DDwoR read as normal or ddwr: {k} of {n}, upper bound {ub:.4f} > {DDWOR_MISS_LIMIT}")
    return probs
