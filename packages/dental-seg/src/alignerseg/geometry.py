"""Small, dependency-light mesh utilities (numpy / scipy only)."""

from __future__ import annotations

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components


def face_normals(V: np.ndarray, F: np.ndarray, normalize: bool = True) -> np.ndarray:
    tri = V[F]
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    if normalize:
        n = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    return n


def face_areas(V: np.ndarray, F: np.ndarray) -> np.ndarray:
    return 0.5 * np.linalg.norm(face_normals(V, F, normalize=False), axis=1)


def barycenters(V: np.ndarray, F: np.ndarray) -> np.ndarray:
    return V[F].mean(axis=1)


def vertex_normals(V: np.ndarray, F: np.ndarray) -> np.ndarray:
    n = face_normals(V, F, normalize=False)  # area weighted
    vn = np.zeros_like(V, dtype=np.float64)
    for k in range(3):
        np.add.at(vn, F[:, k], n)
    return vn / np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), 1e-12)


def vertex_areas(V: np.ndarray, F: np.ndarray) -> np.ndarray:
    a = face_areas(V, F) / 3.0
    out = np.zeros(len(V), dtype=np.float64)
    for k in range(3):
        np.add.at(out, F[:, k], a)
    return out


def unique_edges(F: np.ndarray) -> np.ndarray:
    e = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]], axis=0)
    e = np.sort(e, axis=1)
    return np.unique(e, axis=0)


def face_adjacency(F: np.ndarray, n_vertices: int | None = None):
    """Pairs of faces sharing an edge and the two vertex ids of that edge."""
    F = np.asarray(F, dtype=np.int64)
    m = len(F)
    if n_vertices is None:
        n_vertices = int(F.max()) + 1 if m else 0
    e = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]], axis=0)
    e = np.sort(e, axis=1)
    fid = np.tile(np.arange(m), 3)
    key = e[:, 0] * np.int64(n_vertices) + e[:, 1]
    order = np.argsort(key, kind="stable")
    key, fid, e = key[order], fid[order], e[order]
    same = key[1:] == key[:-1]
    pairs = np.stack([fid[:-1][same], fid[1:][same]], axis=1)
    edge_vertices = e[:-1][same]
    keep = pairs[:, 0] != pairs[:, 1]
    return pairs[keep], edge_vertices[keep]


def components(n_nodes: int, pairs: np.ndarray) -> np.ndarray:
    if len(pairs) == 0:
        return np.arange(n_nodes)
    g = coo_matrix((np.ones(len(pairs)), (pairs[:, 0], pairs[:, 1])), shape=(n_nodes, n_nodes))
    _, lab = connected_components(g, directed=False)
    return lab


def merge_duplicate_vertices(V: np.ndarray, F: np.ndarray, decimals: int = 6):
    """Merge exactly coincident vertices (STL triangle soups). Face order is preserved."""
    key = np.round(V, decimals)
    _, first, inverse = np.unique(key, axis=0, return_index=True, return_inverse=True)
    inverse = inverse.reshape(-1)
    # keep the original order of first occurrences so indices stay stable
    order = np.argsort(first)
    remap = np.empty_like(order)
    remap[order] = np.arange(len(order))
    V2 = V[first[order]]
    F2 = remap[inverse[F]]
    return V2, F2


def clean_mesh(V: np.ndarray, F: np.ndarray, min_component_faces: int = 50,
               min_component_frac: float = 0.001):
    """Drop degenerate / duplicate faces, tiny floating pieces and unreferenced vertices.

    Returns ``V2, F2, vmap, fmap`` where ``vmap[i]`` is the original index of new vertex i
    and ``fmap[j]`` the original index of new face j.
    """
    V = np.asarray(V, dtype=np.float64)
    F = np.asarray(F, dtype=np.int64)
    fidx = np.arange(len(F))
    ok = (F[:, 0] != F[:, 1]) & (F[:, 1] != F[:, 2]) & (F[:, 0] != F[:, 2])
    ok &= face_areas(V, F) > 1e-10
    F, fidx = F[ok], fidx[ok]
    _, uniq = np.unique(np.sort(F, axis=1), axis=0, return_index=True)
    uniq = np.sort(uniq)
    F, fidx = F[uniq], fidx[uniq]
    if len(F):
        comp = components(len(V), unique_edges(F))[F[:, 0]]
        sizes = np.bincount(comp)
        limit = max(min_component_faces, int(min_component_frac * len(F)))
        keep = sizes[comp] >= min(limit, sizes.max())
        F, fidx = F[keep], fidx[keep]
    used = np.unique(F)
    remap = -np.ones(len(V), dtype=np.int64)
    remap[used] = np.arange(len(used))
    return V[used], remap[F], used, fidx


def submesh(V: np.ndarray, F: np.ndarray, face_mask: np.ndarray):
    Fs = F[face_mask]
    used = np.unique(Fs)
    remap = -np.ones(len(V), dtype=np.int64)
    remap[used] = np.arange(len(used))
    return V[used], remap[Fs], used


def vertex_to_face_labels(F: np.ndarray, vlab: np.ndarray) -> np.ndarray:
    lab = vlab[F]
    out = lab[:, 0].copy()
    use1 = (lab[:, 1] == lab[:, 2]) & (lab[:, 0] != lab[:, 1])
    out[use1] = lab[use1, 1]
    return out


def face_to_vertex_labels(n_vertices: int, F: np.ndarray, flab: np.ndarray, n_classes: int) -> np.ndarray:
    """Each vertex takes the most frequent label of its incident faces (labels >= -1)."""
    votes = np.zeros((n_vertices, n_classes + 1), dtype=np.int32)
    for k in range(3):
        np.add.at(votes, (F[:, k], flab + 1), 1)
    return votes.argmax(1) - 1
