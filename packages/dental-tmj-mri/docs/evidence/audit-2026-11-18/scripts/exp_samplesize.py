"""Audit: recompute the sample sizes of docs/plan.md ('Validation: sample sizes'):
exact Clopper-Pearson bound, 80 % power, lower bound >= p0 when the true value is p1. numpy, fast."""
import math, numpy as np
from math import lgamma
def pmf(n, p):
    k = np.arange(n + 1)
    lg = np.array([lgamma(n + 1) - lgamma(i + 1) - lgamma(n - i + 1) for i in k])
    return np.exp(lg + k * math.log(p) + (n - k) * math.log1p(-p))
def k_min(n, p0, alpha):
    """smallest k with exact lower bound >= p0  <=>  P(X >= k | p0) <= alpha"""
    sf = np.cumsum(pmf(n, p0)[::-1])[::-1]          # sf[k] = P(X >= k | p0)
    ok = np.where(sf <= alpha)[0]
    return int(ok[0]) if len(ok) else None
def power(n, p0, p1, alpha):
    k = k_min(n, p0, alpha)
    return 0.0 if k is None else float(pmf(n, p1)[k:].sum())
for (p0, p1, claim) in [(0.95, 0.98, 312), (0.95, 0.99, 142), (0.70, 0.80, 155), (0.70, 0.85, 61)]:
    for alpha, name in [(0.025, "two-sided 95 % (alpha 0.025)"), (0.05, "one-sided 95 % (alpha 0.05)")]:
        pw = {n: power(n, p0, p1, alpha) for n in range(5, 801)}
        first = next((n for n in sorted(pw) if pw[n] >= 0.8), None)
        below = [n for n in pw if pw[n] < 0.8]
        stable = (max(below) + 1) if below else 5
        print(f"LB>={p0} @true {p1}: claim ~{claim} | {name}: first n={first}, stable from n={stable}, power(claim)={pw[claim]:.3f}")
