"""The quality facts of a surface and the closest point on it."""
import numpy as np
import pytest

from dentalface import mesh, meshio, synthetic


def grid(nx=6, nz=6, without=()):
    """A flat patch of nx × nz cells of side 1; `without`: cells (i, j) left out."""
    xs, zs = np.meshgrid(np.arange(nx + 1.0), np.arange(nz + 1.0), indexing="ij")
    V = np.stack([xs.ravel(), np.zeros(xs.size), zs.ravel()], axis=1)
    idx = np.arange(xs.size).reshape(xs.shape)
    F = []
    for i in range(nx):
        for j in range(nz):
            if (i, j) in without:
                continue
            a, b, c, d = idx[i, j], idx[i + 1, j], idx[i, j + 1], idx[i + 1, j + 1]
            F += [[a, b, d], [a, d, c]]
    return V, np.array(F, dtype=np.int64)


def reference_closest(p, a, b, c):
    """The closest point of a triangle by another route: the foot on the plane when it lies inside, else the
    nearest of the closest points on the three sides."""
    n = np.cross(b - a, c - a)
    n = n / np.linalg.norm(n)
    foot = p - ((p - a) @ n) * n
    inside = all(np.cross(v - u, foot - u) @ n >= -1e-12 for u, v in ((a, b), (b, c), (c, a)))
    if inside:
        return foot
    best = None
    for u, v in ((a, b), (b, c), (c, a)):
        t = np.clip((p - u) @ (v - u) / ((v - u) @ (v - u)), 0, 1)
        q = u + t * (v - u)
        if best is None or np.linalg.norm(p - q) < np.linalg.norm(p - best):
            best = q
    return best


def test_the_closest_point_of_a_triangle_agrees_with_another_route():
    rng = np.random.default_rng(1)
    A, B, C = (rng.normal(size=(4000, 3)) for _ in range(3))
    P = rng.normal(size=(4000, 3)) * 2
    Q = mesh.closest_on_triangles(P, A, B, C)
    ref = np.array([reference_closest(p, a, b, c) for p, a, b, c in zip(P, A, B, C)])
    assert np.abs(np.linalg.norm(P - Q, axis=1) - np.linalg.norm(P - ref, axis=1)).max() < 1e-9
    assert np.abs(Q - ref).max() < 1e-7


def test_the_closest_point_of_a_surface_is_that_of_its_closest_triangle():
    Vs, Fs, _, _ = synthetic.arch()
    surface = mesh.Surface(Vs, Fs, k=6)
    rng = np.random.default_rng(2)
    pick = rng.choice(len(surface.F), 300, replace=False)
    P = Vs[surface.F[pick]].mean(axis=1) + rng.normal(scale=0.2, size=(300, 3))
    Q, d, tri = surface.closest(P)
    f = surface.F                    # against every triangle (the triangle routine is held by the test above)
    brute = np.array([np.linalg.norm(mesh.closest_on_triangles(np.tile(p, (len(f), 1)), Vs[f[:, 0]], Vs[f[:, 1]],
                                                                Vs[f[:, 2]]) - p, axis=1).min() for p in P])
    assert np.abs(d - brute).max() < 1e-9
    assert np.allclose(np.linalg.norm(P - Q, axis=1), d)
    # beyond the upper bound: no closest point, never a distance made up
    Q2, d2, tri2 = surface.closest(P + 500.0, upper=5.0)
    assert np.all(np.isinf(d2)) and np.all(tri2 == -1) and np.all(np.isnan(Q2))


def test_a_whole_patch_has_one_part_no_hole_and_its_rim_is_no_hole():
    f = mesh.facts(*grid())
    assert (f["parts"], f["holes"], f["open_boundaries"]) == (1, 0, 0)
    assert f["edges_of_more_than_two_triangles"] == 0 and f["triangles_without_area"] == 0
    assert f["extent"] == [6.0, 0.0, 6.0]


def test_a_missing_cell_is_a_hole_with_its_length():
    f = mesh.facts(*grid(without={(2, 3)}))
    assert f["holes"] == 1 and f["largest_hole_length"] == pytest.approx(4.0)
    f = mesh.facts(*grid(without={(1, 1), (4, 4)}))
    assert f["holes"] == 2


def test_separate_parts_are_counted_and_each_keeps_its_own_rim():
    V1, F1 = grid(3, 3)
    V2, F2 = grid(3, 3, without={(1, 1)})
    f = mesh.facts(np.vstack([V1, V2 + [10, 0, 0]]), np.vstack([F1, F2 + len(V1)]))
    assert (f["parts"], f["holes"]) == (2, 1)


def test_an_edge_of_three_triangles_and_a_triangle_without_area_are_counted():
    V, F = grid(2, 2)
    V = np.vstack([V, [[0.5, 1.0, 0.5]]])
    edges, counts = mesh.edge_table(F)
    shared = edges[counts == 2][0]
    fin = np.vstack([F, [[shared[0], shared[1], len(V) - 1]]])
    assert mesh.facts(V, fin)["edges_of_more_than_two_triangles"] == 1
    flat = np.vstack([F, [[0, 1, 1]], [[0, 1, 2]]])           # a repeated corner; three points on one line
    assert mesh.facts(V, flat)["triangles_without_area"] == 2


def test_a_welded_stl_has_the_topology_of_its_surface():
    V, F = grid(4, 4, without={(1, 2)})
    V2, F2, _ = meshio.read(synthetic._stl(V, F))
    a, b = mesh.facts(V, F), mesh.facts(V2, F2)
    assert {k: b[k] for k in ("parts", "holes", "triangles", "vertices")} == \
        {k: a[k] for k in ("parts", "holes", "triangles", "vertices")}


def test_a_triangle_at_the_boundary_is_marked_and_one_inside_is_not():
    V, F = grid(6, 6)
    s = mesh.Surface(V, F)
    centre = V[s.F].mean(axis=1)
    inner = (centre[:, 0] > 1) & (centre[:, 0] < 5) & (centre[:, 2] > 1) & (centre[:, 2] < 5)   # not the outer cells
    assert not s.rim[inner].any() and s.rim[~inner].all()
