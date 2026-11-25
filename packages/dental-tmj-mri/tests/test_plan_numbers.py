"""The sample sizes of the plan, recomputed (audit of 2026-11-18, P3-11): exact (Clopper–Pearson)
two-sided 95 % interval, power = the chance that its lower bound reaches the goal when the true
value is the one assumed; the first number of joints with 80 % power, and the number from which
the power stays at 80 % or more (checked up to 1 500 joints)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

PKG = Path(__file__).resolve().parents[1]
GOALS = {(0.95, 0.98): (312, 338), (0.95, 0.99): (142, 173), (0.70, 0.80): (155, 167), (0.70, 0.85): (61, 70)}


def _power(n: int, goal: float, true: float, beta, binom) -> float:
    def lower(x: int) -> float:
        return 0.0 if x == 0 else float(beta.ppf(0.025, x, n - x + 1))

    lo, hi = 0, n + 1                     # the smallest number of successes whose bound reaches the goal
    while lo < hi:
        mid = (lo + hi) // 2
        if mid <= n and lower(mid) >= goal:
            hi = mid
        else:
            lo = mid + 1
    return 0.0 if lo > n else float(binom.sf(lo - 1, n, true))


def test_the_plan_states_both_numbers_of_each_sample_size():
    stats = pytest.importorskip("scipy.stats")
    plan = (PKG / "docs/plan.md").read_text(encoding="utf-8")
    for (goal, true), (first, stable) in GOALS.items():
        power = {n: _power(n, goal, true, stats.beta, stats.binom) for n in range(10, 1501)}
        assert min(n for n, p in power.items() if p >= 0.80) == first
        assert min(n for n in power if all(power[m] >= 0.80 for m in range(n, 1501))) == stable
        kind = "specificity" if goal == 0.95 else "sensitivity"
        row = rf"\| {kind} lower bound ≥ {goal:.2f} \| {true:.2f} \| {first} \w+ joints \| {stable} \|"
        assert re.search(row, plan), row
    requests = " ".join((PKG / "docs/data-requests.md").read_text(encoding="utf-8").split())
    assert "**155 positive joints** (167" in requests and "**312 negative joints** (338)" in requests
