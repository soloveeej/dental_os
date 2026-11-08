"""Arch shape after a first pass (D-44): where the dental midline is, and whether the arch is hook-shaped.

All inputs are in the canonical frame of the first pass (+z occlusal, +y anterior) on the decimated mesh, with the
network's face classes and probabilities (positional classes 1..8 on +x, 9..16 on -x; class k and k + 8 are the
same tooth type).

Midline estimators (``midline_offset``), each returns the canonical x of the dental midline or no estimate:

* ``incisor_contact`` - the contact of the regions labelled as the two central incisors (classes 1 and 9): the
  midpoint of their closest pair of faces. It trusts the network's sides.
* ``central_area_median`` - the side-free central-incisor region (faces whose most likely tooth type, sides merged,
  is a central incisor): two equal crowns meet at the area median of the region along x. Used only when the
  region is about two crowns wide (``CENTRAL_PAIR``), so one central incisor alone is never split.

Neither threshold here is clinical; ``CENTRAL_PAIR`` and the second-pass shift in ``pipeline`` are provisional and
calibrated on the CONV-05 scans in a pod run (D-44).

Hook measure (``arch_end_angle``): the teeth ordered along the arch by the longest path of their minimum spanning
tree (a hook-shaped arch is ordered as well as a U); the angle between the directions of the two arch ends. A U has
two roughly parallel ends (small angle); a hook turns one end sideways. Report-only until calibrated.
"""

from __future__ import annotations

import numpy as np
from scipy.sparse.csgraph import minimum_spanning_tree, shortest_path
from scipy.spatial import cKDTree
from scipy.spatial.distance import pdist, squareform

from alignerseg.geometry import barycenters, face_areas
from alignerseg.numbering import MD_WIDTH_MM

CENTRAL_PAIR = (1.5, 2.6)     # the central-incisor region spans this many typical central widths (provisional)


def tooth_types(probs: np.ndarray) -> np.ndarray:
    """Per face: 0 gingiva or the tooth type 1..8 with sides merged (P(type k) = P(class k) + P(class k + 8))."""
    p = np.asarray(probs, dtype=np.float64)
    t = p[:, 1:9] + p[:, 9:17]
    best = t.argmax(1)
    return np.where(t[np.arange(len(t)), best] > p[:, 0], best + 1, 0)


def midline_offset(Vd, Fd, classes, probs, jaw: str, method: str = "central_area_median") -> dict:
    Vd, Fd = np.asarray(Vd, dtype=np.float64), np.asarray(Fd, dtype=np.int64)
    bc, area = barycenters(Vd, Fd), face_areas(Vd, Fd)
    out = {"method": method, "offset_mm": None, "reason": ""}
    if method == "incisor_contact":
        a, b = np.flatnonzero(classes == 1), np.flatnonzero(classes == 9)
        if not len(a) or not len(b):
            out["reason"] = "a central incisor class is missing"
            return out
        d, j = cKDTree(bc[b]).query(bc[a])
        k = int(np.argmin(d))
        out["offset_mm"] = float(0.5 * (bc[a[k], 0] + bc[b[j[k]], 0]))
        out["gap_mm"] = float(d[k])
        return out
    if method == "central_area_median":
        r = np.flatnonzero(tooth_types(probs) == 1)
        if not len(r):
            out["reason"] = "no central incisor region"
            return out
        x, w = bc[r, 0], area[r]
        lo, hi = np.quantile(x, [0.02, 0.98])
        width = float(MD_WIDTH_MM[jaw][0])
        span = (hi - lo) / width
        out["span_in_central_widths"] = round(float(span), 2)
        if not CENTRAL_PAIR[0] <= span <= CENTRAL_PAIR[1]:
            out["reason"] = f"the central-incisor region is {span:.1f} typical central widths wide, not a pair"
            return out
        o = np.argsort(x)
        c = np.cumsum(w[o])
        out["offset_mm"] = float(x[o][np.searchsorted(c, 0.5 * c[-1])])
        return out
    raise ValueError(f"unknown midline method {method!r}")


def tooth_centroids(Vd, Fd, classes, min_area_mm2: float = 8.0):
    """(classes present, area-weighted occlusal-plane centroids (n, 2))."""
    bc, area = barycenters(Vd, Fd), face_areas(Vd, Fd)
    cls = [int(c) for c in np.unique(classes) if c > 0 and area[classes == c].sum() >= min_area_mm2]
    cen = np.array([(bc[classes == c, :2] * area[classes == c, None]).sum(0) / area[classes == c].sum() for c in cls])
    return cls, cen.reshape(-1, 2)


def arch_order(centroids: np.ndarray) -> list[int]:
    """Indices of the centroids along the arch: the longest path of their minimum spanning tree."""
    n = len(centroids)
    if n < 3:
        return list(range(n))
    D = squareform(pdist(centroids))
    T = minimum_spanning_tree(D)
    hops = shortest_path(T, directed=False, unweighted=False)
    i, j = np.unravel_index(np.argmax(np.where(np.isfinite(hops), hops, -1)), hops.shape)
    _, pred = shortest_path(T, directed=False, indices=int(i), return_predecessors=True)
    path = [int(j)]
    while path[-1] != i:
        path.append(int(pred[path[-1]]))
    rest = [k for k in range(n) if k not in path]
    for k in rest:                                   # teeth off the path: next to their nearest path tooth
        near = min(range(len(path)), key=lambda q: D[k, path[q]])
        path.insert(near + 1, k)
    return path[::-1]


def arch_end_angle(Vd, Fd, classes, k_end: int = 3) -> dict:
    """Angle (degrees) between the outward directions of the two arch ends, from the last ``k_end`` teeth at each
    end; ``turn_deg``: total turning along the ordered teeth."""
    cls, cen = tooth_centroids(np.asarray(Vd, dtype=np.float64), np.asarray(Fd, dtype=np.int64), classes)
    if len(cls) < 2 * k_end:
        return {"end_angle_deg": None, "turn_deg": None, "n_teeth": len(cls)}
    order = arch_order(cen)
    P = cen[order]
    a = P[0] - P[k_end - 1]                              # outward at the first end
    b = P[-1] - P[-k_end]                                # outward at the last end
    cosang = float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-12))
    seg = np.diff(P, axis=0)
    ang = np.arctan2(seg[:, 1], seg[:, 0])
    turn = float(np.degrees(np.abs(np.angle(np.exp(1j * np.diff(ang)))).sum()))
    return {"end_angle_deg": round(float(np.degrees(np.arccos(np.clip(cosang, -1, 1)))), 1),
            "turn_deg": round(turn, 1), "n_teeth": len(cls)}
