"""A triangle surface: the facts of its quality and the closest point on it.

Quality facts are counted, never judged by a threshold (decision Д-93 of the platform): boundary loops, separate
parts, edges of more than two triangles, triangles without area. Of each connected part with a boundary, its longest
loop is taken as the part's rim (a face scan is an open surface); every other loop is a hole.
"""
from __future__ import annotations

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree


def edge_table(F: np.ndarray):
    """(the undirected edges k×2, how many triangles hold each)."""
    e = np.sort(np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]), axis=1)
    e = e[e[:, 0] != e[:, 1]]                       # an edge of a triangle that names a vertex twice is no edge
    edges, counts = np.unique(e, axis=0, return_counts=True)
    return edges, counts


def areas(V: np.ndarray, F: np.ndarray) -> np.ndarray:
    a, b, c = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    return 0.5 * np.linalg.norm(np.cross(b - a, c - a), axis=1)


def boundary_loops(V: np.ndarray, edges: np.ndarray, counts: np.ndarray):
    """The loops of the boundary edges (those of one triangle): [(vertices in order, length, closed)]. A walk that
    cannot close - a boundary vertex with an odd number of boundary edges - ends open."""
    b = edges[counts == 1]
    at: dict[int, list[int]] = {}
    for i, (u, v) in enumerate(b.tolist()):
        at.setdefault(u, []).append(i)
        at.setdefault(v, []).append(i)
    used = np.zeros(len(b), dtype=bool)
    loops = []
    for start in range(len(b)):
        if used[start]:
            continue
        used[start] = True
        first, here = int(b[start, 0]), int(b[start, 1])
        walk = [first, here]
        closed = False
        while True:
            step = next((i for i in at[here] if not used[i]), None)
            if step is None:
                closed = here == first
                break
            used[step] = True
            u, v = int(b[step, 0]), int(b[step, 1])
            here = v if u == here else u
            if here == first:
                closed = True
                break
            walk.append(here)
        pts = V[np.array(walk + ([first] if closed else []))]
        loops.append((walk, float(np.linalg.norm(np.diff(pts, axis=0), axis=1).sum()), closed))
    return loops


def facts(V: np.ndarray, F: np.ndarray) -> dict:
    """The quality facts of a surface (lengths in the file's own units)."""
    edges, counts = edge_table(F)
    n = len(V)
    graph = coo_matrix((np.ones(len(edges)), (edges[:, 0], edges[:, 1])), shape=(n, n))
    _, label = connected_components(graph, directed=False)
    parts = np.unique(label[F[:, 0]])
    loops = boundary_loops(V, edges, counts)
    by_part: dict[int, list[float]] = {}
    for walk, length, _ in loops:
        by_part.setdefault(int(label[walk[0]]), []).append(length)
    holes = [x for lengths in by_part.values() for x in sorted(lengths)[:-1]]     # all but each part's rim
    ar = areas(V, F)
    lo, hi = V[np.unique(F)].min(axis=0), V[np.unique(F)].max(axis=0)
    lengths = np.linalg.norm(V[edges[:, 0]] - V[edges[:, 1]], axis=1)
    return {"vertices": int(n), "triangles": int(len(F)), "parts": int(len(parts)),
            "holes": int(len(holes)), "largest_hole_length": float(max(holes)) if holes else 0.0,
            "open_boundaries": int(sum(not closed for _, _, closed in loops)),
            "edges_of_more_than_two_triangles": int((counts > 2).sum()),
            "triangles_without_area": int((ar == 0).sum()),
            "vertices_in_no_triangle": int(n - len(np.unique(F))),
            "extent": [float(x) for x in (hi - lo)], "mean_edge": float(lengths.mean()) if len(lengths) else 0.0}


def closest_on_triangles(P, A, B, C):
    """The closest point of each triangle (A[i], B[i], C[i]) to P[i] (C. Ericson, Real-Time Collision Detection,
    5.1.5: the region of the point decides - a vertex, an edge or the face). Triangles with area only."""
    ab, ac, ap = B - A, C - A, P - A
    d1, d2 = np.einsum("ij,ij->i", ab, ap), np.einsum("ij,ij->i", ac, ap)
    bp = P - B
    d3, d4 = np.einsum("ij,ij->i", ab, bp), np.einsum("ij,ij->i", ac, bp)
    cp = P - C
    d5, d6 = np.einsum("ij,ij->i", ab, cp), np.einsum("ij,ij->i", ac, cp)
    vc, vb, va = d1 * d4 - d3 * d2, d5 * d2 - d1 * d6, d3 * d6 - d5 * d4
    Q = np.empty_like(P)
    left = np.ones(len(P), dtype=bool)

    def take(mask, values):
        m = left & mask
        Q[m] = values[m] if values.shape == P.shape else values
        left[m] = False

    with np.errstate(divide="ignore", invalid="ignore"):
        take((d1 <= 0) & (d2 <= 0), A)
        take((d3 >= 0) & (d4 <= d3), B)
        take((vc <= 0) & (d1 >= 0) & (d3 <= 0), A + (d1 / (d1 - d3))[:, None] * ab)
        take((d6 >= 0) & (d5 <= d6), C)
        take((vb <= 0) & (d2 >= 0) & (d6 <= 0), A + (d2 / (d2 - d6))[:, None] * ac)
        take((va <= 0) & (d4 - d3 >= 0) & (d5 - d6 >= 0),
             B + ((d4 - d3) / ((d4 - d3) + (d5 - d6)))[:, None] * (C - B))
        denom = va + vb + vc
        inside = A + (vb / denom)[:, None] * ab + (vc / denom)[:, None] * ac
    Q[left] = inside[left]
    return Q


class Surface:
    """The closest point of a triangle surface to a query point. The triangles searched are those at the `k` nearest
    vertices: on a scan's even mesh that is the closest triangle; where it is not, the distance found is that to a
    triangle a little farther, never a shorter one. Triangles without area are not searched. `rim[t]` says that
    triangle `t` touches the surface's boundary: a point whose closest triangle is such lies at or beyond the edge
    of what the surface covers."""

    def __init__(self, V: np.ndarray, F: np.ndarray, k: int = 6, valence_cap: int = 48):
        keep = areas(V, F) > 0
        self.V, self.F = V, F[keep]
        if len(self.F) == 0:
            raise ValueError("a surface without a triangle of area")
        edges, counts = edge_table(self.F)
        on_boundary = np.zeros(len(V), dtype=bool)
        on_boundary[np.unique(edges[counts == 1])] = True
        self.rim = on_boundary[self.F].any(axis=1)
        nrm = np.cross(V[self.F[:, 1]] - V[self.F[:, 0]], V[self.F[:, 2]] - V[self.F[:, 0]])
        self.normals = nrm / np.linalg.norm(nrm, axis=1)[:, None]
        self.used = np.unique(self.F)
        self.tree = cKDTree(V[self.used])
        self.k = min(k, len(self.used))
        local = np.full(len(V), -1, dtype=np.int64)
        local[self.used] = np.arange(len(self.used))
        tri = np.repeat(np.arange(len(self.F)), 3)
        vert = local[self.F.reshape(-1)]
        order = np.argsort(vert, kind="stable")
        tri, vert = tri[order], vert[order]
        start = np.searchsorted(vert, np.arange(len(self.used)))
        valence = np.diff(np.append(start, len(vert)))
        width = int(min(valence.max(), valence_cap))
        table = np.full((len(self.used), width), -1, dtype=np.int64)
        for j in range(width):                       # the triangles at each vertex, padded with -1
            has = valence > j
            table[has, j] = tri[start[has] + j]
        self.at_vertex = table
        centre = V[self.used].mean(axis=0)
        self.rms_radius = float(np.sqrt(((V[self.used] - centre) ** 2).sum(axis=1).mean()))

    def closest(self, P: np.ndarray, upper: float = np.inf, chunk: int = 4096):
        """(closest points, distances, triangle indices) for the points of `P`; a point with no vertex of the
        surface within `upper` gets an infinite distance and the triangle -1."""
        n = len(P)
        Q = np.full((n, 3), np.nan)
        dist = np.full(n, np.inf)
        which = np.full(n, -1, dtype=np.int64)
        if n == 0:
            return Q, dist, which
        _, idx = self.tree.query(P, k=self.k, distance_upper_bound=upper if np.isfinite(upper) else np.inf)
        idx = idx.reshape(n, -1)
        near = np.where((idx < len(self.used)).any(axis=1))[0]
        for s in range(0, len(near), chunk):
            rows = near[s:s + chunk]
            vi = idx[rows]
            ok_v = vi < len(self.used)
            cand = self.at_vertex[np.where(ok_v, vi, 0)]                       # rows × k × width
            cand = np.where(ok_v[:, :, None], cand, -1).reshape(len(rows), -1)
            ok = cand >= 0
            t = np.where(ok, cand, 0)
            pts = np.repeat(P[rows], cand.shape[1], axis=0)
            f = self.F[t.reshape(-1)]
            q = closest_on_triangles(pts, self.V[f[:, 0]], self.V[f[:, 1]], self.V[f[:, 2]])
            d = np.linalg.norm(q - pts, axis=1).reshape(len(rows), -1)
            d[~ok] = np.inf
            best = d.argmin(axis=1)
            r = np.arange(len(rows))
            dist[rows] = d[r, best]
            which[rows] = cand[r, best]
            Q[rows] = q.reshape(len(rows), -1, 3)[r, best]
        beyond = dist > upper
        dist[beyond], which[beyond] = np.inf, -1
        Q[beyond] = np.nan
        return Q, dist, which
