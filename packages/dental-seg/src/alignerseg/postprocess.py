"""Post-processing: graph cut refinement, island clean-up, numbering checks.

Energy minimised by the graph cut (alpha-expansion; min cuts by scipy's Dinic max-flow, BSD
licensed, so no GPL code ends up in a commercial product):

    E(L) = sum_i area_i * (-log p_i(L_i)) + lam * sum_(i,j) len_ij * g_ij * [L_i != L_j]

``g_ij`` is ~1 on flat or convex surface and drops towards 0 on concave creases (gum margin,
interproximal valleys), so boundaries snap to the creases where they belong anatomically.
Areas are in mm^2 and lengths in mm, so the same ``lam`` works at any mesh resolution.
"""

from __future__ import annotations

import numpy as np
from scipy.sparse import coo_matrix, csr_matrix
from scipy.sparse.csgraph import breadth_first_order, connected_components, maximum_flow
from scipy.spatial import cKDTree

from .fdi import arch_index, class_to_fdi
from .geometry import (barycenters, face_adjacency, face_areas, face_normals, unique_edges,
                       vertex_areas, vertex_normals)


# ---------------------------------------------------------------- pairwise weights

def face_pair_weights(V, F, pairs, edge_vertices, crease_deg: float = 20.0) -> np.ndarray:
    n = face_normals(V, F)
    c = barycenters(V, F)
    ni, nj = n[pairs[:, 0]], n[pairs[:, 1]]
    theta = np.arccos(np.clip((ni * nj).sum(1), -1.0, 1.0))
    concave = (ni * (c[pairs[:, 1]] - c[pairs[:, 0]])).sum(1) > 0
    length = np.linalg.norm(V[edge_vertices[:, 0]] - V[edge_vertices[:, 1]], axis=1)
    g = np.where(concave, np.exp(-theta / np.deg2rad(crease_deg)), 1.0)
    return length * g


def vertex_pair_weights(V, F, edges, vnormals=None, crease_deg: float = 20.0) -> np.ndarray:
    """Concave edges are cheap to cut; the bend is measured as the angle between the vertex
    normals (independent of edge length, so stretched triangles do not hide a crease)."""
    vn = vertex_normals(V, F) if vnormals is None else vnormals
    d = V[edges[:, 1]] - V[edges[:, 0]]
    length = np.linalg.norm(d, axis=1)
    n0, n1 = vn[edges[:, 0]], vn[edges[:, 1]]
    theta = np.arccos(np.clip((n0 * n1).sum(1), -1.0, 1.0))
    concave = ((n1 - n0) * d).sum(1) < 0
    g = np.where(concave, np.exp(-theta / np.deg2rad(crease_deg)), 1.0)
    return length * g


# ---------------------------------------------------------------- alpha expansion

def _energy(unary, pairs, w, lab):
    return float(unary[np.arange(len(lab)), lab].sum() + (w * (lab[pairs[:, 0]] != lab[pairs[:, 1]])).sum())


def _to_int_caps(data: np.ndarray, dtype) -> np.ndarray:
    if dtype == np.int64:
        scale = 1e9 / max(float(data.max()), 1e-12)
    else:  # total flow must fit into int32
        scale = (2**31 - 1) / (1.05 * float(data.sum()) + 1e-12)
    return np.round(data * scale).astype(dtype)


def min_cut(n: int, src_cap: np.ndarray, snk_cap: np.ndarray, ei: np.ndarray, ej: np.ndarray,
            cap: np.ndarray) -> np.ndarray:
    """s-t minimum cut. Node i pays ``src_cap[i]`` if it ends on the sink side, ``snk_cap[i]``
    if on the source side; edge i->j pays ``cap`` when i is source side and j sink side.
    Returns a boolean array: True = sink side."""
    S, T = n, n + 1
    rows = np.concatenate([np.full(n, S), np.arange(n), ei])
    cols = np.concatenate([np.arange(n), np.full(n, T), ej])
    data = np.concatenate([src_cap, snk_cap, cap]).astype(np.float64)
    keep = data > 0
    rows, cols, data = rows[keep], cols[keep], data[keep]
    if len(data) == 0:
        return np.zeros(n, dtype=bool)
    for dtype in (np.int64, np.int32):
        ints = _to_int_caps(data, dtype)
        G = csr_matrix((ints, (rows, cols)), shape=(n + 2, n + 2))
        G.sum_duplicates()
        try:
            res = maximum_flow(G, S, T, method="dinic")
            break
        except (TypeError, ValueError):
            if dtype == np.int32:
                raise
    R = (G - res.flow).tocsr()
    R.data[R.data < 0] = 0
    R.eliminate_zeros()
    reach = breadth_first_order(R, S, directed=True, return_predecessors=False)
    source_side = np.zeros(n + 2, dtype=bool)
    source_side[reach] = True
    return ~source_side[:n]


def alpha_expansion(unary: np.ndarray, pairs: np.ndarray, w: np.ndarray, init: np.ndarray,
                    labels=None, n_cycles: int = 3) -> np.ndarray:
    """Potts-model alpha-expansion. unary: (N, L) costs; pairs: (E, 2); w: (E,) >= 0."""
    N = unary.shape[0]
    lab = np.asarray(init, dtype=np.int64).copy()
    if labels is None:
        labels = np.unique(lab)
    pairs = np.asarray(pairs, dtype=np.int64)
    w = np.asarray(w, dtype=np.float64)
    p0, p1 = pairs[:, 0], pairs[:, 1]
    e_cur = _energy(unary, pairs, w, lab)
    for _ in range(n_cycles):
        improved = False
        for a in labels:
            li, lj = lab[p0], lab[p1]
            A = w * (li != lj)
            B = w * (li != a)
            C = w * (lj != a)
            src = unary[:, a].astype(np.float64).copy()          # cost if node takes label a
            snk = unary[np.arange(N), lab].astype(np.float64)    # cost if node keeps its label
            ci = C - A
            np.add.at(src, p0, np.maximum(ci, 0.0))
            np.add.at(snk, p0, np.maximum(-ci, 0.0))
            np.add.at(snk, p1, C)
            cap = np.maximum(B + C - A, 0.0)
            # shift unaries so that the smaller of the two terminal costs is 0
            m = np.minimum(src, snk)
            switch = min_cut(N, src - m, snk - m, p0, p1, cap)
            if not switch.any():
                continue
            new = np.where(switch, a, lab)
            e_new = _energy(unary, pairs, w, new)
            if e_new < e_cur - 1e-9:
                lab, e_cur, improved = new, e_new, True
        if not improved:
            break
    return lab


def graphcut_faces(V, F, probs: np.ndarray, lam: float = 0.5, crease_deg: float = 20.0,
                   eps: float = 1e-4, min_prob: float = 0.02) -> np.ndarray:
    pairs, ev = face_adjacency(F, len(V))
    w = lam * face_pair_weights(V, F, pairs, ev, crease_deg)
    area = face_areas(V, F)
    unary = -np.log(probs + eps) * area[:, None]
    labels = np.nonzero(probs.max(0) > min_prob)[0]
    return alpha_expansion(unary, pairs, w, probs.argmax(1), labels)


# ---------------------------------------------------------------- clean-up

def cleanup_islands(n_nodes: int, pairs: np.ndarray, labels: np.ndarray, sizes: np.ndarray,
                    min_size: float, n_iter: int = 4):
    """Each tooth label keeps only its largest connected piece; small gum islands are absorbed.

    ``sizes`` are per-node weights (face or vertex areas). Pieces that are removed take the
    label they share the longest border with. Returns (labels, report).
    """
    labels = labels.copy()
    report = {"removed_tooth_pieces": [], "absorbed_gum_islands": 0}
    for _ in range(n_iter):
        same = labels[pairs[:, 0]] == labels[pairs[:, 1]]
        sp = pairs[same]
        g = coo_matrix((np.ones(len(sp)), (sp[:, 0], sp[:, 1])), shape=(n_nodes, n_nodes))
        _, comp = connected_components(g, directed=False)
        comp_size = np.bincount(comp, weights=sizes)
        comp_label = np.zeros(comp.max() + 1, dtype=np.int64)
        comp_label[comp] = labels
        drop = np.zeros(len(comp_size), bool)
        for lab in np.unique(comp_label):
            ids = np.nonzero(comp_label == lab)[0]
            if lab == 0:
                drop[ids[comp_size[ids] < min_size]] = True
            elif len(ids) > 1:
                keep = ids[np.argmax(comp_size[ids])]
                for c in ids:
                    if c != keep:
                        drop[c] = True
                        if comp_size[c] > 0.25 * comp_size[keep]:
                            report["removed_tooth_pieces"].append(int(lab))
        if not drop.any():
            break
        cross = comp[pairs[:, 0]] != comp[pairs[:, 1]]
        a, b = comp[pairs[cross, 0]], comp[pairs[cross, 1]]
        la, lb = labels[pairs[cross, 0]], labels[pairs[cross, 1]]
        votes = {}
        for ca, cb, lab_b in ((a, b, lb), (b, a, la)):
            sel = drop[ca]
            for c, l in zip(ca[sel], lab_b[sel]):
                d = votes.setdefault(int(c), {})
                d[int(l)] = d.get(int(l), 0) + 1
        changed = False
        for c, d in votes.items():
            own = comp_label[c]
            cand = {k: v for k, v in d.items() if k != own}
            if cand:
                labels[comp == c] = max(cand, key=cand.get)
                changed = True
                if own == 0:
                    report["absorbed_gum_islands"] += 1
        if not changed:
            break
    report["removed_tooth_pieces"] = sorted(set(report["removed_tooth_pieces"]))
    return labels, report


def tidy_last_molars(V: np.ndarray, F: np.ndarray, labels: np.ndarray, pairs: np.ndarray,
                     edge_vertices: np.ndarray, min_shared_frac: float = 0.2,
                     max_pair_vs_first_molar: float = 0.9, small_mm2: float = 15.0,
                     tiny_mm2: float = 8.0):
    """Fix the network's usual slips at the back of the arch (face labels, positional classes).

    On each side (third molar = class 8 / 16, second = 7 / 15, first = 6 / 14):
    - "8" shares a long border with "7" (>= ``min_shared_frac`` of its outline) and the two
      together are smaller than a first molar: one crown split in two -> merged into "7".
      A real third molar next to a second molar makes the pair 1.4-2 first molars in area;
      split crowns measured 0.5-0.65 on clinic scans (Primescan, 27.10.2026).
    - "8" smaller than ``small_mm2`` that hardly touches "7": a patch on the gingiva -> gingiva.
    - any tooth region smaller than ``tiny_mm2`` that touches no other tooth -> gingiva.
    Returns (labels, notes): one {"from", "to", "reason"} per change (classes; 0 = gingiva)."""
    labels = labels.copy()
    area = face_areas(V, F)
    elen = np.linalg.norm(V[edge_vertices[:, 0]] - V[edge_vertices[:, 1]], axis=1)
    notes = []

    def border(a, b=None):
        la, lb = labels[pairs[:, 0]], labels[pairs[:, 1]]
        if b is None:
            return float(elen[(la == a) != (lb == a)].sum())
        return float(elen[((la == a) & (lb == b)) | ((la == b) & (lb == a))].sum())

    first = [float(area[labels == c].sum()) for c in (6, 14) if (labels == c).any()]
    ref = float(np.median(first)) if first else None
    for c6, c7, c8 in ((6, 7, 8), (14, 15, 16)):
        m8 = labels == c8
        if not m8.any():
            continue
        a7, a8 = float(area[labels == c7].sum()), float(area[m8].sum())
        perim = border(c8)
        frac = border(c7, c8) / perim if perim > 0 else 0.0
        if a7 > 0 and frac >= min_shared_frac and ref is not None and a7 + a8 <= max_pair_vs_first_molar * ref:
            labels[m8] = c7
            notes.append({"from": c8, "to": c7, "reason": f"one crown split in two (shared border {frac:.0%}, "
                                                          f"together {(a7 + a8) / ref:.2f} of a first molar)"})
        elif a8 < small_mm2 and frac < 0.1:
            labels[m8] = 0
            notes.append({"from": c8, "to": 0, "reason": f"{a8:.0f} mm2 patch on the gingiva"})
    for c in [int(x) for x in np.unique(labels) if x > 0]:
        m = labels == c
        a = float(area[m].sum())
        if a < tiny_mm2:
            la, lb = labels[pairs[:, 0]], labels[pairs[:, 1]]
            touch = ((la == c) & (lb > 0) & (lb != c)) | ((lb == c) & (la > 0) & (la != c))
            if not touch.any():
                labels[m] = 0
                notes.append({"from": c, "to": 0, "reason": f"{a:.0f} mm2 isolated patch"})
    return labels, notes


def tidy_flags(notes: list[dict], jaw: str) -> list[str]:
    """dental-seg G-56 (audit P2-07): ``tidy_last_molars`` stays on, but every change it makes takes a tooth away (a
    class merged into its neighbour, or turned to gingiva), so a scan it changed gets one review flag naming the
    changes: whoever reviews the scan checks the last molars (EC-02: a real 7 or 8 never goes away silently)."""
    if not notes:
        return []

    def fdi(c):
        return int(class_to_fdi(np.array([c]), jaw)[0]) if c else "gingiva"

    moves = ", ".join(f"{fdi(n['from'])} -> {fdi(n['to'])}" for n in notes)
    return [f"last molars tidied ({moves}): the tooth count changed, check"]


def drop_small_teeth(lab_v: np.ndarray, fraction: float, min_teeth: int = 3,
                     edges: np.ndarray | None = None) -> tuple[np.ndarray, list[dict]]:
    """Predicted teeth smaller than ``fraction`` x the scan's median predicted tooth (vertex counts of the final
    full-resolution classes) become gingiva (dental-seg stage 4, G-50: a fragment, not a tooth). Nothing changes with
    fewer than ``min_teeth`` predicted teeth or ``fraction`` <= 0. The rule reads the same counts as the offline
    evaluation from the numbering records (`dentalseg.numbering2.small_teeth_map`).
    With the mesh's ``edges`` (the merge variant, D-68) a fragment instead joins the label it touches most along its
    border, when that is a tooth not dropped itself; gingiva otherwise.
    Returns (labels, notes): one {"class", "n_vertices", "median", "into"} per dropped class (``into`` 0: gingiva)."""
    lab_v = np.asarray(lab_v)
    classes, counts = np.unique(lab_v[lab_v > 0], return_counts=True)
    if fraction <= 0 or len(classes) < min_teeth:
        return lab_v, []
    med = float(np.median(counts))
    small = [(int(c), int(n)) for c, n in zip(classes, counts) if n < fraction * med]
    if not small:
        return lab_v, []
    gone = {c for c, _ in small}
    into = {c: 0 for c in gone}
    if edges is not None and len(edges):
        a, b = lab_v[edges[:, 0]], lab_v[edges[:, 1]]
        for c in gone:
            m = (a == c) ^ (b == c)                          # edges across the fragment's border
            other = np.where(a[m] == c, b[m], a[m])
            other = other[(other > 0) & ~np.isin(other, list(gone))]
            if len(other):
                vals, cnt = np.unique(other, return_counts=True)
                into[c] = int(vals[np.argmax(cnt)])
    out = lab_v.copy()
    for c in gone:
        out[lab_v == c] = into[c]
    return out, [{"class": c, "n_vertices": n, "median": med, "into": into[c]} for c, n in small]


# ---------------------------------------------------------------- numbering check

def check_numbering(points: np.ndarray, classes: np.ndarray, weights: np.ndarray | None = None) -> list[str]:
    """Teeth must follow the arch order (8..1 on +x, then 9..16 on -x) and sit on their side."""
    issues = []
    present = [int(c) for c in np.unique(classes) if c > 0]
    if len(present) < 2:
        return ["fewer than 2 teeth found"]
    w = np.ones(len(points)) if weights is None else weights
    cent = {}
    for c in present:
        m = classes == c
        cent[c] = (points[m] * w[m, None]).sum(0) / w[m].sum()
    ys = np.array([p[1] for p in cent.values()])
    yc = ys.mean()
    phi = {c: np.arctan2(p[0], p[1] - yc) for c, p in cent.items()}
    order = sorted(present, key=lambda c: -phi[c])
    idx = arch_index(np.array(order))
    bad = [(order[k], order[k + 1]) for k in range(len(order) - 1) if idx[k] >= idx[k + 1]]
    if bad:
        issues.append("teeth out of arch order: " + ", ".join(f"{a}/{b}" for a, b in bad))
    for c, p in cent.items():
        tooth = c if c <= 8 else c - 8
        if tooth >= 2 and ((c <= 8 and p[0] < 0) or (c > 8 and p[0] > 0)):
            issues.append(f"class {c} lies on the wrong side of the midline")
    return issues


# ---------------------------------------------------------------- full resolution

def interpolate_to_vertices(points: np.ndarray, src_points: np.ndarray, src_probs: np.ndarray,
                            k: int = 4) -> np.ndarray:
    tree = cKDTree(src_points)
    k = min(k, len(src_points))
    d, idx = tree.query(points, k=k)
    d, idx = d.reshape(len(points), -1), idx.reshape(len(points), -1)
    w = 1.0 / (d + 1e-3)
    w /= w.sum(1, keepdims=True)
    return (src_probs[idx] * w[..., None]).sum(1)


def refine_vertices(V, F, labels: np.ndarray, probs: np.ndarray, lam: float = 0.5,
                    band_mm: float = 1.0, crease_deg: float = 20.0, eps: float = 1e-4) -> np.ndarray:
    """Graph cut on the full-resolution vertex graph, restricted to a band around boundaries."""
    edges = unique_edges(F)
    diff = labels[edges[:, 0]] != labels[edges[:, 1]]
    if not diff.any():
        return labels
    bverts = np.unique(edges[diff].ravel())
    d, _ = cKDTree(V[bverts]).query(V)
    band = d < band_mm
    nodes = np.nonzero(band)[0]
    local = -np.ones(len(V), dtype=np.int64)
    local[nodes] = np.arange(len(nodes))
    w_all = lam * vertex_pair_weights(V, F, edges, crease_deg=crease_deg)
    area = vertex_areas(V, F)
    unary = -np.log(probs[nodes] + eps) * area[nodes, None]
    in0, in1 = band[edges[:, 0]], band[edges[:, 1]]
    inner = in0 & in1
    pairs = np.stack([local[edges[inner, 0]], local[edges[inner, 1]]], 1)
    w = w_all[inner]
    # edges to fixed vertices outside the band become unary terms
    for a_in, b_out in ((0, 1), (1, 0)):
        sel = band[edges[:, a_in]] & ~band[edges[:, b_out]]
        i_loc = local[edges[sel, a_in]]
        fixed = labels[edges[sel, b_out]]
        ww = w_all[sel]
        unary_add = np.repeat(ww[:, None], unary.shape[1], axis=1)
        unary_add[np.arange(len(fixed)), fixed] = 0.0
        np.add.at(unary, i_loc, unary_add)
    cand = np.unique(np.concatenate([labels[nodes], np.nonzero(probs[nodes].max(0) > 0.05)[0]]))
    out = labels.copy()
    out[nodes] = alpha_expansion(unary, pairs, w, labels[nodes], cand)
    return out
