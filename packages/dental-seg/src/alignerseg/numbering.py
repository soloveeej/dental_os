"""Tooth renumbering along the arch: network evidence + crown widths + spaces between teeth.

The network numbers each tooth from what it sees around it. When teeth are missing
(extractions, agenesis, second molars not yet erupted) it tends to number the remaining
teeth consecutively, e.g. 15 16 17 come out as 14 15 16 when 14 is missing. On the
Teeth3DS+ test set this accounted for 45 of the 55 scans with mIoU < 0.8, while the
segmentation itself was right.

Here the teeth found by the segmentation are ordered along the arch and given the best
increasing sequence of arch positions (gaps allowed). A numbering is scored by
  - the network's mean class probability over each tooth,
  - each tooth's mesiodistal width against typical crown widths scaled to the patient
    (a molar is about 1.5 premolars wide, which the network's local view tends to miss),
  - the space between neighbours: a space as wide as the teeth assumed missing there
    supports the gap; a missing tooth whose space has closed costs a little extra,
  - a prior cost for every missing tooth (third molars free at the ends of the arch).
The best numbering (Viterbi over 16 arch positions) replaces the network's only when it
scores clearly better (``min_gain``). The margin to the second-best numbering measures how
ambiguous the numbering is and drives the "check numbering" flag.

Arch positions follow ``fdi.arch_index``: 0 = class 8 (+x third molar) ... 7 = class 1,
8 = class 9 ... 15 = class 16 (-x third molar).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .fdi import NUM_CLASSES, arch_index
from .geometry import barycenters, face_areas

# typical mesiodistal crown widths, mm, teeth 1..8 (Wheeler's dental anatomy, averages)
MD_WIDTH_MM = {
    "upper": np.array([8.5, 6.5, 7.5, 7.0, 6.5, 10.0, 9.0, 8.5]),
    "lower": np.array([5.0, 5.5, 7.0, 7.0, 7.0, 11.0, 10.5, 10.0]),
}
Q_CLASS = np.array([8, 7, 6, 5, 4, 3, 2, 1, 9, 10, 11, 12, 13, 14, 15, 16])  # arch position -> class
Q_TOOTH = np.array([8, 7, 6, 5, 4, 3, 2, 1, 1, 2, 3, 4, 5, 6, 7, 8])         # arch position -> tooth 1..8
NQ = 16


@dataclass
class NumberingConfig:
    w_net: float = 0.7            # weight of log(mean class probability); < 1: the network is
                                  # overconfident exactly where it shifts the numbers
    w_size: float = 1.0           # weight of the crown width term
    size_sd: float = 0.15         # relative sd of a crown width around its typical value
    size_cap: float = 8.0         # most a single width can cost (nats)
    # prior cost of a missing tooth between two teeth that are present, by tooth number 1..8
    missing_inner: tuple = (3.0, 2.0, 3.0, 1.5, 1.5, 2.0, 2.5, 3.0)
    # ... and beyond the last tooth at either end of the arch (third molars free)
    missing_end: tuple = (3.0, 3.0, 3.0, 2.5, 2.5, 2.0, 0.7, 0.0)
    contact_mm: float = 1.0       # a space up to this needs no explanation
    space_sd_mm: float = 2.0      # unexplained space beyond contact_mm costs 0.5 * (excess / sd)^2
    gap_cap: float = 6.0
    closed_space_cost: float = 1.0  # missing tooth whose space has closed (orthodontics, drift)
    open_space_sd: float = 0.3    # relative sd of the space left by missing teeth
    min_gain: float = 2.0         # take the new numbering only if it scores this much better
    ambiguous_margin: float = 2.0  # flag when the second-best numbering is this close
    min_tooth_mm2: float = 8.0    # smaller regions are left alone
    max_width_factor: float = 1.45  # wider than this x the widest typical crown: merged teeth, skip
    max_changed_frac: float = 0.6  # out-of-order network numbering: rewrite at most this share


def _wquantile(x: np.ndarray, w: np.ndarray, qs) -> np.ndarray:
    o = np.argsort(x)
    x, w = x[o], w[o]
    c = np.cumsum(w)
    c = c / c[-1]
    return np.interp(qs, c, x)


def tooth_features(V: np.ndarray, F: np.ndarray, labels: np.ndarray, probs: np.ndarray,
                   min_tooth_mm2: float = 8.0) -> dict | None:
    """Per tooth region (class present), ordered along the arch from the +x end: class,
    area, centroid, mean class probabilities, mesiodistal width, space to the next tooth.
    Expects the canonical frame (+z occlusal, +y anterior). None if fewer than 2 teeth."""
    area = face_areas(V, F)
    bc = barycenters(V, F)
    classes = [int(c) for c in np.unique(labels) if c > 0]
    classes = [c for c in classes if area[labels == c].sum() >= min_tooth_mm2]
    if len(classes) < 2:
        return None
    masks = [labels == c for c in classes]
    cen = np.array([(bc[m, :2] * area[m, None]).sum(0) / area[m].sum() for m in masks])
    yc = cen[:, 1].mean()
    phi = np.arctan2(cen[:, 0], cen[:, 1] - yc)
    order = np.argsort(-phi)                       # +x distal end first, like arch_index
    classes = [classes[i] for i in order]
    masks = [masks[i] for i in order]
    cen = cen[order]
    n = len(classes)
    P = np.array([(probs[m] * area[m, None]).sum(0) / area[m].sum() for m in masks])
    widths, gaps = np.zeros(n), np.zeros(max(n - 1, 0))
    for i in range(n):
        a, b = cen[max(i - 1, 0)], cen[min(i + 1, n - 1)]
        t = b - a
        t = t / (np.linalg.norm(t) + 1e-9)
        proj = (bc[masks[i], :2] - cen[i]) @ t
        lo, hi = _wquantile(proj, area[masks[i]], [0.03, 0.97])
        widths[i] = hi - lo
    for i in range(n - 1):
        t = cen[i + 1] - cen[i]
        t = t / (np.linalg.norm(t) + 1e-9)
        hi_i = _wquantile((bc[masks[i], :2] - cen[i]) @ t, area[masks[i]], [0.97])[0]
        lo_j = _wquantile((bc[masks[i + 1], :2] - cen[i]) @ t, area[masks[i + 1]], [0.03])[0]
        gaps[i] = max(0.0, lo_j - hi_i)
    return {"classes": np.array(classes), "area": np.array([area[m].sum() for m in masks]),
            "centroid": cen, "probs": P, "width": widths, "gap": gaps, "masks": masks}


def _unary(feat: dict, jaw: str, scale: float, cfg: NumberingConfig) -> np.ndarray:
    mu = MD_WIDTH_MM[jaw][Q_TOOTH - 1] * scale                         # (16,)
    net = np.log(feat["probs"][:, Q_CLASS] + 1e-3)                      # (n, 16)
    z = (feat["width"][:, None] - mu[None, :]) / (cfg.size_sd * mu[None, :])
    size = -np.minimum(cfg.size_cap, 0.5 * z ** 2)
    return cfg.w_net * net + cfg.w_size * size


def _space_cost(g: float, cfg: NumberingConfig) -> float:
    ex = max(0.0, g - cfg.contact_mm)
    return min(cfg.gap_cap, 0.5 * (ex / cfg.space_sd_mm) ** 2)


def _transitions(feat: dict, jaw: str, scale: float, cfg: NumberingConfig) -> np.ndarray:
    """T[i, q, q2]: score of tooth i at position q followed by tooth i+1 at q2 (> q)."""
    n = len(feat["classes"])
    mu = MD_WIDTH_MM[jaw][Q_TOOTH - 1] * scale
    miss = np.asarray(cfg.missing_inner)[Q_TOOTH - 1]
    T = np.full((max(n - 1, 0), NQ, NQ), -np.inf)
    for i in range(n - 1):
        g = float(feat["gap"][i])
        closed_space = _space_cost(g, cfg)
        for q in range(NQ):
            for q2 in range(q + 1, NQ):
                if q2 == q + 1:
                    T[i, q, q2] = -closed_space
                    continue
                skip = slice(q + 1, q2)
                W = float(mu[skip].sum())
                open_ = -min(cfg.gap_cap, 0.5 * ((g - W) / (cfg.open_space_sd * W + 0.5)) ** 2)
                closed = -cfg.closed_space_cost - closed_space
                T[i, q, q2] = -float(miss[skip].sum()) + max(open_, closed)
    return T


def _ends(cfg: NumberingConfig):
    me = np.asarray(cfg.missing_end)[Q_TOOTH - 1]
    start = -np.concatenate([[0.0], np.cumsum(me)[:-1]])          # positions before q are missing
    end = -np.concatenate([np.cumsum(me[::-1])[:-1][::-1], [0.0]])  # positions after q are missing
    return start, end


def _viterbi(U, T, start, end):
    n = U.shape[0]
    alpha = np.full((n, NQ), -np.inf)
    back = np.zeros((n, NQ), dtype=np.int64)
    alpha[0] = start + U[0]
    for i in range(1, n):
        cand = alpha[i - 1][:, None] + T[i - 1]                       # (q, q2)
        back[i] = cand.argmax(0)
        alpha[i] = cand.max(0) + U[i]
    beta = np.full((n, NQ), -np.inf)
    beta[n - 1] = end
    for i in range(n - 2, -1, -1):
        beta[i] = (T[i] + (U[i + 1] + beta[i + 1])[None, :]).max(1)
    total = alpha[n - 1] + end
    q = np.zeros(n, dtype=np.int64)
    q[-1] = int(total.argmax())
    for i in range(n - 1, 0, -1):
        q[i - 1] = back[i, q[i]]
    best = float(total.max())
    M = alpha + beta                                                   # best path through (i, q)
    M2 = M.copy()
    M2[np.arange(n), q] = -np.inf
    second = float(M2.max()) if np.isfinite(M2).any() else -np.inf
    return q, best, best - second


def _path_score(q, U, T, start, end) -> float:
    if np.any(np.diff(q) <= 0) or q.min() < 0:
        return -np.inf
    s = start[q[0]] + U[np.arange(len(q)), q].sum() + end[q[-1]]
    for i in range(len(q) - 1):
        s += T[i, q[i], q[i + 1]]
    return float(s)


def _scale(feat: dict, jaw: str, q: np.ndarray) -> float:
    ratio = feat["width"] / MD_WIDTH_MM[jaw][Q_TOOTH[q] - 1]
    return float(np.clip(np.median(ratio), 0.75, 1.35))


def renumber_teeth(V: np.ndarray, F: np.ndarray, labels: np.ndarray, probs: np.ndarray, jaw: str,
                   cfg: NumberingConfig | None = None):
    """Returns (labels, probs, info). ``labels``/``probs`` are per face of the (decimated,
    canonical) mesh; classes as in ``fdi.py``. ``info["changes"]``: [(old, new), ...] classes;
    ``info["margin"]``: score gap to the second-best numbering (small = ambiguous)."""
    cfg = cfg or NumberingConfig()
    info = {"applied": False, "changes": [], "gain": 0.0, "margin": float("inf"), "reason": ""}
    feat = tooth_features(V, F, labels, probs, cfg.min_tooth_mm2)
    if feat is None or len(feat["classes"]) < 3:
        info["reason"] = "fewer than 3 teeth"
        return labels, probs, info
    n = len(feat["classes"])
    if n > NQ:
        info["reason"] = f"{n} tooth regions"
        return labels, probs, info
    q_cur = arch_index(feat["classes"])
    s = _scale(feat, jaw, q_cur)
    if feat["width"].max() > cfg.max_width_factor * MD_WIDTH_MM[jaw].max() * s:
        info["reason"] = "a tooth region is too wide (merged teeth?)"
        info["features"] = _public(feat, jaw, s)
        return labels, probs, info
    start, end = _ends(cfg)
    for _ in range(2):                                                # scale from the new numbering
        U, T = _unary(feat, jaw, s, cfg), _transitions(feat, jaw, s, cfg)
        q_best, best, margin = _viterbi(U, T, start, end)
        s_new = _scale(feat, jaw, q_best)
        if abs(s_new - s) < 0.01:
            break
        s = s_new
    U, T = _unary(feat, jaw, s, cfg), _transitions(feat, jaw, s, cfg)
    q_best, best, margin = _viterbi(U, T, start, end)
    cur = _path_score(q_cur, U, T, start, end)
    info.update({"scale": round(s, 3), "best_score": round(best, 3),
                 "current_score": round(cur, 3) if np.isfinite(cur) else None,
                 "margin": round(float(margin), 3), "features": _public(feat, jaw, s, q_best)})
    gain = best - cur if np.isfinite(cur) else float("inf")
    info["gain"] = round(float(gain), 3) if np.isfinite(gain) else None
    new_classes = Q_CLASS[q_best]
    n_changed = int((new_classes != feat["classes"]).sum())
    if n_changed == 0 or gain < cfg.min_gain:
        info["reason"] = "network numbering kept"
        return labels, probs, info
    if not np.isfinite(cur) and n_changed > cfg.max_changed_frac * n:
        # the network's numbers do not even follow the arch, and fixing them would rewrite most
        # of it: more likely an orientation or segmentation problem than missing teeth
        info["reason"] = "numbering out of arch order; not rewritten"
        return labels, probs, info
    lut = np.arange(NUM_CLASSES)
    for old, new in zip(feat["classes"], new_classes):
        lut[old] = new
    out_labels = lut[labels]
    out_probs = np.zeros_like(probs)
    for c in range(NUM_CLASSES):
        out_probs[:, lut[c]] += probs[:, c]
    info["applied"] = True
    info["changes"] = [(int(o), int(nw)) for o, nw in zip(feat["classes"], new_classes) if o != nw]
    info["reason"] = "renumbered (crown widths / spaces)"
    return out_labels, out_probs, info


def _public(feat: dict, jaw: str, scale: float, q_best=None) -> dict:
    d = {"jaw": jaw, "scale": round(float(scale), 3),
         "classes": feat["classes"].tolist(), "area_mm2": np.round(feat["area"], 1).tolist(),
         "width_mm": np.round(feat["width"], 2).tolist(), "gap_mm": np.round(feat["gap"], 2).tolist(),
         "centroid": np.round(feat["centroid"], 2).tolist(),
         "probs": np.round(feat["probs"], 4).tolist()}
    if q_best is not None:
        d["best_classes"] = Q_CLASS[q_best].tolist()
    return d
