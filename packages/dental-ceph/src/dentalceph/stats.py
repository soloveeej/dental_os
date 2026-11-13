"""Small statistical helpers the module needs without SciPy (it is not a dependency).

``chi2_cdf`` — the regularized lower incomplete gamma P(k/2, x/2): the series for x < a + 1, otherwise the continued
fraction (modified Lentz; Press et al., Numerical Recipes, §6.2), to about 1e-14.  ``chi2_quantile`` inverts it by
bisection.  Р18 (13.11): the check of the residuals of the ruler's ticks — χ² with n − 2 degrees of freedom at a
technical level (``uncertainty.yaml``, ruler.residual_check_level)."""

from __future__ import annotations

import math
from functools import lru_cache

_EPS = 1e-15
_TINY = 1e-300


def chi2_cdf(x: float, k: int) -> float:
    """P(χ²_k ≤ x), k ≥ 1 degrees of freedom."""
    if k < 1:
        raise ValueError("χ²: ступенів свободи має бути щонайменше 1")
    if not x > 0.0:
        return 0.0
    if math.isinf(x):
        return 1.0
    a, z = 0.5 * k, 0.5 * x
    log_pre = -z + a * math.log(z) - math.lgamma(a)
    if z < a + 1.0:
        ap, term = a, 1.0 / a
        total = term
        for _ in range(10000):
            ap += 1.0
            term *= z / ap
            total += term
            if abs(term) < abs(total) * _EPS:
                break
        return min(1.0, total * math.exp(log_pre))
    b = z + 1.0 - a
    c, d = 1.0 / _TINY, 1.0 / b
    h = d
    for i in range(1, 10000):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        d = _TINY if abs(d) < _TINY else d
        c = b + an / c
        c = _TINY if abs(c) < _TINY else c
        d = 1.0 / d
        step = d * c
        h *= step
        if abs(step - 1.0) < _EPS:
            break
    return max(0.0, 1.0 - math.exp(log_pre) * h)


@lru_cache(maxsize=1024)
def chi2_quantile(p: float, k: int) -> float:
    """x with P(χ²_k ≤ x) = p, 0 < p < 1 (cached: a pure function of its two numbers)."""
    if not 0.0 < p < 1.0:
        raise ValueError("χ²: імовірність має бути між 0 і 1")
    lo, hi = 0.0, max(1.0, float(k))
    while chi2_cdf(hi, k) < p:
        lo, hi = hi, 2.0 * hi
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if chi2_cdf(mid, k) < p:
            lo = mid
        else:
            hi = mid
        if hi - lo <= 1e-12 * hi:
            break
    return 0.5 * (lo + hi)
