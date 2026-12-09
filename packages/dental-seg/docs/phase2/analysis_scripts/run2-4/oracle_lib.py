import numpy as np
from scipy.optimize import linear_sum_assignment


def oracle_map(rec):
    c = rec["confusion"]
    gt, pr = [int(x) for x in c["gt"]], [int(x) for x in c["pred"]]
    N = np.asarray(c["n"], float).reshape(len(gt), len(pr))
    gi = [i for i, g in enumerate(gt) if 0 < g < 99]
    pj = [j for j, p in enumerate(pr) if 0 < p < 99]
    if not gi or not pj:
        return {}
    M = N[np.ix_(gi, pj)]
    r, cidx = linear_sum_assignment(-M)
    return {pr[pj[b]]: gt[gi[a]] for a, b in zip(r, cidx) if M[a, b] > 0}
