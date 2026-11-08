"""Mesh defects (IN-11, EC-23): find them, repair what is safe to repair, log every finding, keep the index contract.

Nothing here deletes or reorders a vertex: the document keeps one label per input vertex (IN-08), so the vertex map
is the identity. What the run changes and records:

* faces with an inconsistent winding are re-wound to the majority orientation of their component
  (``faces_reoriented``) - the model then sees outward normals;
* degenerate and duplicate faces, and components too small to be part of the arch, are left out of the analysis
  exactly as ``alignerseg.preprocess.prepare_mesh`` leaves them out (``degenerate_faces_skipped``,
  ``duplicate_faces_skipped``, ``mesh.components.dropped``); the vertices of a dropped component and vertices on
  no face get label 255 (not labelled) instead of the label of the nearest tooth;
* holes (boundary loops other than the scan's border), non-manifold edges and possible double surfaces (faces
  lying on another face without sharing a vertex) are counted, not changed: filling or cutting would invent or
  delete geometry.

``inspect_mesh`` returns the faces the model should see, the vertices to leave unlabelled, the repair log for
``quality.repairs`` ({op, count}) and ``mesh.components`` ({count, dropped: [{faces, reason}]}).
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import breadth_first_order, connected_components
from scipy.spatial import cKDTree

from alignerseg.geometry import components, face_areas, unique_edges
from alignerseg.preprocess import PrepConfig

DOUBLE_SURFACE_MM = 0.05     # barycentres closer than this without a shared vertex: a possible double surface


@dataclass
class MeshInspection:
    faces: np.ndarray                         # what the model should see (re-wound where needed)
    unlabelled: np.ndarray                    # vertex indices that get label 255
    repairs: list = field(default_factory=list)
    components: dict = field(default_factory=lambda: {"count": 1, "dropped": []})
    findings: dict = field(default_factory=dict)


def _edge_table(F):
    """Directed edges of every face (3 per face) grouped by undirected edge."""
    m = len(F)
    d = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
    fid = np.tile(np.arange(m), 3)
    key = np.sort(d, axis=1)
    order = np.lexsort((key[:, 1], key[:, 0]))
    key, d, fid = key[order], d[order], fid[order]
    new = np.ones(len(key), bool)
    new[1:] = np.any(key[1:] != key[:-1], axis=1)
    gid = np.cumsum(new) - 1
    counts = np.bincount(gid)
    return key, d, fid, gid, counts


def reorient(F):
    """(faces with every component wound like its majority, number of faces flipped, edges still inconsistent)."""
    F = np.asarray(F, dtype=np.int64).copy()
    m = len(F)
    if m == 0:
        return F, 0, 0
    key, d, fid, gid, counts = _edge_table(F)
    two = counts[gid] == 2
    idx = np.flatnonzero(two)
    a, b = idx[0::2], idx[1::2]                       # the two rows of each manifold edge (sorted by group)
    f1, f2 = fid[a], fid[b]
    consistent = d[a, 0] == d[b, 1]                   # opposite directions = same orientation
    w = np.where(consistent, 1, 2)                    # stored weight: 1 agree, 2 disagree (0 is "no edge")
    G = coo_matrix((np.concatenate([w, w]), (np.concatenate([f1, f2]), np.concatenate([f2, f1]))), shape=(m, m)).tocsr()
    n_comp, comp = connected_components(G, directed=False)
    parity = np.zeros(m, np.int8)
    sizes = np.bincount(comp, minlength=n_comp)
    roots = np.unique(comp, return_index=True)[1]
    for root in roots[sizes[comp[roots]] > 1]:        # a single face has nothing to agree with
        order, pred = breadth_first_order(G, int(root), directed=False, return_predecessors=True)
        nodes = order[1:]
        wv = np.asarray(G[pred[nodes], nodes]).ravel()
        for node, p_, ww in zip(nodes.tolist(), pred[nodes].tolist(), wv.tolist()):
            parity[node] = parity[p_] ^ (1 if ww == 2 else 0)
    ones = np.bincount(comp, weights=parity, minlength=n_comp)
    minority = np.where(ones <= sizes - ones, 1, 0)   # flip the smaller group of each component
    flip = parity == minority[comp]
    F[flip] = F[flip][:, [0, 2, 1]]
    # edges still disagreeing after re-winding (non-orientable pieces)
    _, d2, _, gid2, counts2 = _edge_table(F)
    idx2 = np.flatnonzero(counts2[gid2] == 2)
    bad = int(np.sum(d2[idx2[0::2], 0] != d2[idx2[1::2], 1]))
    return F, int(flip.sum()), bad


def boundary_loops(F) -> list[int]:
    """Sizes (edges) of the boundary loops, largest first."""
    key, d, fid, gid, counts = _edge_table(np.asarray(F, dtype=np.int64))
    first = np.flatnonzero(np.r_[True, gid[1:] != gid[:-1]])
    bnd = key[first][counts == 1]
    if not len(bnd):
        return []
    verts, inv = np.unique(bnd, return_inverse=True)
    inv = inv.reshape(-1, 2)
    G = coo_matrix((np.ones(len(inv)), (inv[:, 0], inv[:, 1])), shape=(len(verts), len(verts)))
    n, lab = connected_components(G, directed=False)
    sizes = np.bincount(lab[inv[:, 0]], minlength=n)
    return sorted((int(s) for s in sizes if s), reverse=True)


def inspect_mesh(V, F, prep: PrepConfig | None = None) -> MeshInspection:
    V = np.asarray(V, dtype=np.float64)
    F0 = np.asarray(F, dtype=np.int64)
    prep = prep or PrepConfig()
    repairs, findings = [], {}
    # what prepare_mesh will leave out (alignerseg.geometry.clean_mesh, same rules and limits)
    degen = (F0[:, 0] == F0[:, 1]) | (F0[:, 1] == F0[:, 2]) | (F0[:, 0] == F0[:, 2]) | (face_areas(V, F0) <= 1e-10)
    good = np.flatnonzero(~degen)
    _, first = np.unique(np.sort(F0[good], axis=1), axis=0, return_index=True)
    dup = np.ones(len(good), bool)
    dup[first] = False
    kept = good[~dup]
    if degen.any():
        repairs.append({"op": "degenerate_faces_skipped", "count": int(degen.sum())})
    if dup.any():
        repairs.append({"op": "duplicate_faces_skipped", "count": int(dup.sum())})
    Fk = F0[kept]
    dropped, unlabelled = [], []
    n_comp = 1
    if len(Fk):
        comp = components(len(V), unique_edges(Fk))[Fk[:, 0]]
        sizes = np.bincount(comp)
        present = np.flatnonzero(sizes)
        n_comp = max(1, len(present))
        limit = max(prep.min_component_faces, int(prep.min_component_frac * len(Fk)))
        small = present[sizes[present] < min(limit, sizes.max())]
        for c in small:
            dropped.append({"faces": int(sizes[c]), "reason": f"floating piece of {int(sizes[c])} faces (under {limit}): "
                                                              "not analysed, its vertices not labelled"})
        if len(small):
            in_small = np.isin(comp, small)
            arch_vertices = np.unique(Fk[~in_small])
            unlabelled.append(np.setdiff1d(np.unique(Fk[in_small]), arch_vertices))
    on_face = np.zeros(len(V), bool)
    on_face[F0.ravel()] = True
    if (~on_face).any():
        repairs.append({"op": "unreferenced_vertices_unlabelled", "count": int((~on_face).sum())})
        unlabelled.append(np.flatnonzero(~on_face))
    if dropped:
        repairs.append({"op": "floating_pieces_not_analysed", "count": len(dropped)})
    # winding
    F1, n_flip, still = reorient(F0)
    if n_flip:
        repairs.append({"op": "faces_reoriented", "count": n_flip})
    if still:
        repairs.append({"op": "inconsistent_edges_left", "count": still})
    # counted, not changed
    _, _, _, gid, counts = _edge_table(F0[~degen])
    nm = int((counts > 2).sum())
    if nm:
        repairs.append({"op": "non_manifold_edges_found", "count": nm})
    loops = boundary_loops(F0[~degen])
    holes = loops[1:] if loops else []
    if holes:
        repairs.append({"op": "holes_found", "count": len(holes)})
    findings["boundary_loops"] = loops[:20]
    bary = V[F0[kept]].mean(1)
    if len(bary) > 1:
        dist, nn = cKDTree(bary).query(bary, k=2)
        close = dist[:, 1] < DOUBLE_SURFACE_MM
        if close.any():
            a, b = F0[kept][close], F0[kept][nn[close, 1]]
            share = (a[:, :, None] == b[:, None, :]).any(axis=(1, 2))
            n_double = int((~share).sum())
            if n_double:
                repairs.append({"op": "possible_double_surface_faces", "count": n_double})
    un = np.unique(np.concatenate(unlabelled)) if unlabelled else np.zeros(0, np.int64)
    return MeshInspection(faces=F1, unlabelled=un.astype(np.int64), repairs=repairs,
                          components={"count": int(n_comp), "dropped": dropped}, findings=findings)
