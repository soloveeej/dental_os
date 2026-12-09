# -*- coding: utf-8 -*-
"""Sample-size and coverage calculations for the phase-4 plan (pure Python, no SciPy).

Every function names its source; the plan text cites the same keys. Run as a script to print a check table.
"""
import math

Z975 = 1.959963984540054  # standard normal 97.5 % quantile


def n_proportion_precision(p, half_width, z=Z975):
    """Normal-approximation n for estimating a proportion p with a CI half-width (Buderer 1996 for
    sensitivity/specificity uses the same core term; divide by prevalence for cases-and-controls)."""
    return math.ceil(z * z * p * (1 - p) / (half_width ** 2))


def n_sensitivity_total(sens, half_width, prevalence, z=Z975):
    """Buderer 1996: total subjects so that the sensitivity CI half-width is <= half_width."""
    return math.ceil(n_proportion_precision(sens, half_width, z) / prevalence)


def n_mean_precision(sd, half_width, z=Z975):
    """n for estimating a mean with a CI half-width (known-SD approximation)."""
    return math.ceil((z * sd / half_width) ** 2)


Z80 = 0.8416212335729143  # standard normal 80 % quantile (power 0.8)


def n_prop_power(p0, p1, z_a=Z975, z_b=Z80):
    """One-sample proportion: n so that a true proportion p1 gives a lower confidence bound above p0
    (one-sided alpha 0.025, power 0.8), normal approximation."""
    return math.ceil((z_a * math.sqrt(p0 * (1 - p0)) + z_b * math.sqrt(p1 * (1 - p1))) ** 2 / (p1 - p0) ** 2)


def n_icc_walter(rho0, rho1, k=2, z_a=Z975, z_b=Z80):
    """Walter, Eliasziw & Donner 1998: subjects to show ICC > rho0 when the true ICC is rho1 (k ratings each).
    n = 1 + 2 (z_a + z_b)^2 k / ((ln C0)^2 (k - 1)), C0 = (1 + k rho0/(1 - rho0)) / (1 + k rho1/(1 - rho1))."""
    c0 = (1 + k * rho0 / (1 - rho0)) / (1 + k * rho1 / (1 - rho1))
    return math.ceil(1 + 2 * (z_a + z_b) ** 2 * k / (math.log(c0) ** 2 * (k - 1)))


def n_loa_precision(half_width_sd, z=Z975):
    """Bland & Altman 1986: SE of a limit of agreement is about sqrt(3 s^2 / n); n for a CI half-width of h*s."""
    return math.ceil((z * math.sqrt(3) / half_width_sd) ** 2)


def design_effect(m, icc):
    """Clustering design effect 1 + (m - 1) * rho for m units per scan (Kish)."""
    return 1 + (m - 1) * icc


def rule_of_three(n):
    """Upper 95 % bound for an event rate when 0 events are seen in n trials (Hanley & Lippman-Hand 1983)."""
    return 3.0 / n


def clopper_pearson_upper_zero(n, conf=0.95):
    """Exact one-sided upper bound when 0 events in n: 1 - (1 - conf)^(1/n)."""
    return 1 - (1 - conf) ** (1.0 / n)


def conformal_coverage_beta(n, alpha=0.05):
    """Split conformal (Angelopoulos & Bates 2023): conditional on the calibration set the coverage is
    Beta(n + 1 - l, l) with l = floor((n + 1) * alpha). Returns (a, b, mean, sd)."""
    l = math.floor((n + 1) * alpha)
    a, b = n + 1 - l, l
    mean = a / (a + b)
    sd = math.sqrt(a * b / ((a + b) ** 2 * (a + b + 1)))
    return a, b, mean, sd


def beta_quantile(a, b, q, tol=1e-10):
    """Quantile of Beta(a, b) by bisection on the regularised incomplete beta (continued fraction)."""
    def betacf(a, b, x):
        maxit, eps, fpmin = 400, 3e-14, 1e-300
        qab, qap, qam = a + b, a + 1.0, a - 1.0
        c, d = 1.0, 1.0 - qab * x / qap
        d = 1.0 / (d if abs(d) > fpmin else fpmin)
        h = d
        for m in range(1, maxit + 1):
            m2 = 2 * m
            aa = m * (b - m) * x / ((qam + m2) * (a + m2))
            d = 1.0 + aa * d; d = 1.0 / (d if abs(d) > fpmin else fpmin)
            c = 1.0 + aa / c if abs(1.0 + aa / c) > fpmin else fpmin
            h *= d * c
            aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
            d = 1.0 + aa * d; d = 1.0 / (d if abs(d) > fpmin else fpmin)
            c = 1.0 + aa / c if abs(1.0 + aa / c) > fpmin else fpmin
            de = d * c
            h *= de
            if abs(de - 1.0) < eps:
                break
        return h

    def ibeta(a, b, x):
        if x <= 0:
            return 0.0
        if x >= 1:
            return 1.0
        lbt = math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log(1 - x)
        bt = math.exp(lbt)
        if x < (a + 1) / (a + b + 2):
            return bt * betacf(a, b, x) / a
        return 1.0 - bt * betacf(b, a, 1 - x) / b

    lo, hi = 0.0, 1.0
    while hi - lo > tol:
        mid = (lo + hi) / 2
        if ibeta(a, b, mid) < q:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def conformal_coverage_range(n, alpha=0.05, mass=0.95):
    """Central `mass` range of the realised coverage for a calibration set of size n."""
    a, b, mean, sd = conformal_coverage_beta(n, alpha)
    lo = beta_quantile(a, b, (1 - mass) / 2)
    hi = beta_quantile(a, b, 1 - (1 - mass) / 2)
    return lo, hi


# --- one convention for every decision: bounds of the two-sided 95 % CI, i.e. one-sided alpha = 0.025
ALPHA1 = 0.025


def n_zero_events(rate, alpha=ALPHA1):
    """Smallest n with 0 events whose exact (Clopper-Pearson) upper bound is <= rate: n = ceil(ln alpha / ln(1 - rate))."""
    return math.ceil(round(math.log(alpha) / math.log(1 - rate), 9))


def cp_upper(x, n, alpha=ALPHA1):
    """Exact Clopper-Pearson upper bound (one-sided level 1 - alpha) for x events in n."""
    if x >= n:
        return 1.0
    if x == 0:
        return 1 - alpha ** (1.0 / n)
    return beta_quantile(x + 1, n - x, 1 - alpha)


def n_for_events(rate, x, alpha=ALPHA1):
    """Smallest n such that x events in n still give an exact upper bound <= rate."""
    n = max(x + 1, n_zero_events(rate, alpha))
    while cp_upper(x, n, alpha) > rate:
        n += 1
    return n


def _beta_sf(a, b, x, steps=4000):
    # Simpson integration of the Beta density on [x, 1]; adequate for the F-test check below (a, b >= 0.5)
    if x <= 0:
        return 1.0
    if x >= 1:
        return 0.0
    lnorm = math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)

    def pdf(t):
        if t <= 0 or t >= 1:
            return 0.0
        return math.exp(lnorm + (a - 1) * math.log(t) + (b - 1) * math.log(1 - t))
    h = (1 - x) / steps
    s = pdf(x) + pdf(1 - 1e-12)
    for i in range(1, steps):
        s += (4 if i % 2 else 2) * pdf(x + i * h)
    return s * h / 3


def f_sf(f, d1, d2):
    """Survival function of the F(d1, d2) distribution."""
    if f <= 0:
        return 1.0
    x = d1 * f / (d1 * f + d2)
    return _beta_sf(d1 / 2.0, d2 / 2.0, x)


def f_ppf(q, d1, d2):
    """Quantile of F(d1, d2) by bisection on f_sf."""
    lo, hi = 0.0, 1.0
    while f_sf(hi, d1, d2) > 1 - q:
        hi *= 2
    for _ in range(200):
        mid = (lo + hi) / 2
        if f_sf(mid, d1, d2) > 1 - q:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def icc_power_oneway(n, rho0, rho1, k=2, alpha=ALPHA1):
    """Exact power of the one-way ANOVA F test of H0: ICC = rho0 against ICC = rho1 > rho0 (k ratings, n subjects).
    MSB/MSW ~ (1 + k rho/(1 - rho)) * F(n - 1, n(k - 1))."""
    c0 = 1 + k * rho0 / (1 - rho0)
    c1 = 1 + k * rho1 / (1 - rho1)
    d1, d2 = n - 1, n * (k - 1)
    crit = f_ppf(1 - alpha, d1, d2)
    return f_sf(crit * c0 / c1, d1, d2)


def n_icc_exact(rho0, rho1, k=2, alpha=ALPHA1, power=0.8):
    """Smallest n with exact one-way F-test power >= power (independent check of the Walter approximation)."""
    n = 5
    while icc_power_oneway(n, rho0, rho1, k, alpha) < power:
        n += 1
    return n


if __name__ == "__main__":
    for n in (50, 100, 200, 300, 500, 1000):
        lo, hi = conformal_coverage_range(n)
        print(f"conformal n={n}: 95% of calibration sets give coverage in [{lo:.3f}; {hi:.3f}]")
    print("rule of three n=100:", rule_of_three(100), "exact:", round(clopper_pearson_upper_zero(100), 4))
    print("proportion p=0.95 w=0.03:", n_proportion_precision(0.95, 0.03))
