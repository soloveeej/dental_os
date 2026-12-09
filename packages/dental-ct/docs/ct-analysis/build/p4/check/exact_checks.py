"""Independent numeric checks for phase 4 revisions (run with python3 -I)."""
import math
from scipy import stats

def cp_upper(x, n, conf2=0.95):
    """Two-sided Clopper-Pearson upper bound (one-sided level (1+conf2)/2)."""
    a = 1 - conf2
    if x >= n:
        return 1.0
    return stats.beta.ppf(1 - a / 2, x + 1, n - x)

def n_zero(p, one_sided_alpha):
    return math.ceil(round(math.log(one_sided_alpha) / math.log(1 - p), 9))

def n_for_misses(p, x, one_sided_alpha):
    n = x + 1
    while stats.beta.ppf(1 - one_sided_alpha, x + 1, n - x) > p:
        n += 1
    return n

for p in (0.10, 0.05, 0.03):
    print(f"p={p}: zero-event n one-sided 5%={n_zero(p,0.05)}, two-sided 95% (alpha 0.025)={n_zero(p,0.025)}")
for x in (1, 2):
    print(f"5% with {x} miss(es): n one-sided 0.05 = {n_for_misses(0.05,x,0.05)}, two-sided = {n_for_misses(0.05,x,0.025)}")
for n in (30, 40, 59, 72, 99, 100, 120, 122):
    print(f"0/{n}: two-sided CP upper = {cp_upper(0,n):.4f}; one-sided 95% upper = {1-0.05**(1/n):.4f}")

# exact power for ICC (one-way, k=2) to check Walter approximation n=33
def icc_power(n, rho0, rho1, k=2, alpha=0.025):
    c0 = 1 + k * rho0 / (1 - rho0)
    c1 = 1 + k * rho1 / (1 - rho1)
    d1, d2 = n - 1, n * (k - 1)
    crit = stats.f.ppf(1 - alpha, d1, d2)
    return stats.f.sf(crit * c0 / c1, d1, d2)

for n in range(25, 40):
    pw = icc_power(n, 0.75, 0.90)
    print(n, round(pw, 4))
    if pw >= 0.8:
        print("exact minimal n for power 0.8:", n)
        break

# specificity sizing: show bound <= 10% if true FP 3%
def n_prop_power(p0, p1, za=1.959963984540054, zb=0.8416212335729143):
    return math.ceil((za*math.sqrt(p0*(1-p0)) + zb*math.sqrt(p1*(1-p1)))**2/(p1-p0)**2)
print("n to show FP rate <= 10% if true 3%:", n_prop_power(0.10, 0.03))
print("n to show FP rate <= 10% if true 5%:", n_prop_power(0.10, 0.05))
# PMCF bounds
for n in (40, 120):
    print(f"PMCF 0/{n}: two-sided CP upper = {cp_upper(0,n):.4f}")
