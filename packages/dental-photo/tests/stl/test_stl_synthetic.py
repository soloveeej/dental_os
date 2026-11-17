"""Synthetic jaws for the STL geometry tests, plus tests of the builders themselves.

Teeth are closed triangle hexahedra ("boxes") along a U-shaped arch in a known design frame that
equals RAS: x -> patient right, y -> anterior, z -> superior. The arch centreline is straight
across the incisors (|x| <= 15 mm), bends back on a 10 mm-radius arc over 80 deg, then continues
straight. Teeth are cut perpendicular to the centreline, so neighbours share their proximal faces
(or face each other across ``gap``) and every contact is the centre of such a face. Upper crowns
fill z in [0, 8] with the occlusal face at z = 0 (pointing down), lower crowns z in [-8, 0]; a thin
gingiva box (label 0) sits 1 mm beyond each crown. Other test modules import these helpers.
"""
from __future__ import annotations

import math
from functools import lru_cache

import numpy as np
import pytest

from photoanalysis.stl.io import JawMesh, derive_instances

UPPER_WIDTHS = {1: 8.5, 2: 6.5, 3: 7.5, 4: 7.0, 5: 6.5, 6: 10.0, 7: 9.0}
LOWER_WIDTHS = {1: 5.5, 2: 6.0, 3: 7.0, 4: 7.0, 5: 7.0, 6: 11.0, 7: 10.0}
STRAIGHT, ARC_R, ARC_PHI = 15.0, 10.0, math.radians(80.0)
THICK, CROWN_H = 8.0, 8.0


# --- meshes -------------------------------------------------------------------------------------
def quad_grid(a, b, c, d, nu, nv):
    """Triangulated bilinear quad; a->b has nu cells, a->d nv cells; normal along (b-a) x (d-a)."""
    s = np.linspace(0.0, 1.0, nu + 1)[:, None, None]
    t = np.linspace(0.0, 1.0, nv + 1)[None, :, None]
    pts = (1 - s) * (1 - t) * a + s * (1 - t) * b + s * t * c + (1 - s) * t * d
    idx = np.arange((nu + 1) * (nv + 1)).reshape(nu + 1, nv + 1)
    i00, i10, i11, i01 = idx[:-1, :-1].ravel(), idx[1:, :-1].ravel(), idx[1:, 1:].ravel(), idx[:-1, 1:].ravel()
    faces = np.concatenate([np.stack([i00, i10, i11], 1), np.stack([i00, i11, i01], 1)])
    return pts.reshape(-1, 3), faces


def hexahedron_mesh(corners, spacing):
    """Closed, outward-wound triangle mesh of a hexahedron P[i, j, k] (i: u, j: v, k: w axis,
    right-handed), every face gridded with cells of about ``spacing`` mm."""
    p = np.asarray(corners, dtype=np.float64)

    def cells(edges):
        return max(1, math.ceil(max(np.linalg.norm(e) for e in edges) / spacing - 1e-9))

    nu = cells([p[1, j, k] - p[0, j, k] for j in (0, 1) for k in (0, 1)])
    nv = cells([p[i, 1, k] - p[i, 0, k] for i in (0, 1) for k in (0, 1)])
    nw = cells([p[i, j, 1] - p[i, j, 0] for i in (0, 1) for j in (0, 1)])
    quads = [(p[0, 0, 0], p[0, 0, 1], p[0, 1, 1], p[0, 1, 0], nw, nv),
             (p[1, 0, 0], p[1, 1, 0], p[1, 1, 1], p[1, 0, 1], nv, nw),
             (p[0, 0, 0], p[1, 0, 0], p[1, 0, 1], p[0, 0, 1], nu, nw),
             (p[0, 1, 0], p[0, 1, 1], p[1, 1, 1], p[1, 1, 0], nw, nu),
             (p[0, 0, 0], p[0, 1, 0], p[1, 1, 0], p[1, 0, 0], nv, nu),
             (p[0, 0, 1], p[1, 0, 1], p[1, 1, 1], p[0, 1, 1], nu, nv)]
    verts, faces, off = [], [], 0
    for a, b, c, d, n1, n2 in quads:
        v, f = quad_grid(a, b, c, d, n1, n2)
        verts.append(v)
        faces.append(f + off)
        off += len(v)
    uniq, inv = np.unique(np.round(np.concatenate(verts), 9), axis=0, return_inverse=True)
    return uniq, inv.reshape(-1)[np.concatenate(faces)]


def box_mesh(size, center=(0.0, 0.0, 0.0), spacing=0.5):
    """Closed triangle mesh of an axis-aligned box."""
    half = 0.5 * np.asarray(size, dtype=np.float64)
    c = np.asarray(center, dtype=np.float64)
    corners = np.array([[[c + half * (2 * np.array([i, j, k]) - 1) for k in (0, 1)] for j in (0, 1)] for i in (0, 1)])
    return hexahedron_mesh(corners, spacing)


def signed_volume(verts, faces):
    tri = verts[faces]
    return float(np.einsum("ij,ij->i", tri[:, 0], np.cross(tri[:, 1], tri[:, 2])).sum() / 6.0)


# --- arch -----------------------------------------------------------------------------------------
def arch_point(s):
    """Right half of the arch centreline at arc length s from the midline: point, unit tangent."""
    if s <= STRAIGHT:
        return np.array([s, 0.0]), np.array([1.0, 0.0])
    s2, la = s - STRAIGHT, ARC_R * ARC_PHI
    if s2 <= la:
        phi = s2 / ARC_R
        return (np.array([STRAIGHT + ARC_R * math.sin(phi), ARC_R * (math.cos(phi) - 1.0)]),
                np.array([math.cos(phi), -math.sin(phi)]))
    end = np.array([STRAIGHT + ARC_R * math.sin(ARC_PHI), ARC_R * (math.cos(ARC_PHI) - 1.0)])
    t = np.array([math.cos(ARC_PHI), -math.sin(ARC_PHI)])
    return end + (s2 - la) * t, t


def rot2(v, deg):
    a = math.radians(deg)
    return np.array([math.cos(a) * v[0] - math.sin(a) * v[1], math.sin(a) * v[0] + math.cos(a) * v[1]])


def arch_cuts(jaw, rotations=()):
    """Cut lines {key: (point, direction along the cut)}; key 'mid' or (side, rank) = distal cut."""
    widths = UPPER_WIDTHS if jaw == "upper" else LOWER_WIDTHS
    cuts = {"mid": (np.zeros(2), np.array([0.0, 1.0]))}
    s = 0.0
    for r in range(1, 8):
        s += widths[r]
        p, t = arch_point(s)
        cuts[("right", r)] = (p, np.array([-t[1], t[0]]))
        cuts[("left", r)] = (p * [-1.0, 1.0], np.array([t[1], t[0]]))
    for (side, r), deg in rotations:  # rotate a tooth about the vertical axis through its centre
        km, kd = ("mid" if r == 1 else (side, r - 1)), (side, r)
        centre = 0.5 * (cuts[km][0] + cuts[kd][0])
        for k in (km, kd):
            p, d = cuts[k]
            cuts[k] = (centre + rot2(p - centre, deg), rot2(d, deg))
    return cuts


def tooth_corners(cut_m, cut_d, z0, z1, gap=0.0, shrink=1.0):
    (pm, dm), (pd, dd) = cut_m, cut_d
    u = (pd - pm) / np.linalg.norm(pd - pm)

    def along(d):  # direction along the cut with (u, v, z) right-handed
        return d if u[0] * d[1] - u[1] * d[0] > 0 else -d

    def inward(d):  # unit normal of the cut pointing distally
        m = np.array([d[1], -d[0]])
        return m if m @ u > 0 else -m

    pm, pd = pm + 0.5 * gap * inward(dm), pd - 0.5 * gap * inward(dd)
    foot = np.array([[p + (j - 0.5) * THICK * along(d) for j in (0, 1)] for p, d in ((pm, dm), (pd, dd))])
    foot = foot.mean(axis=(0, 1)) + shrink * (foot - foot.mean(axis=(0, 1)))
    return np.array([[[np.r_[foot[i, j], z] for z in (z0, z1)] for j in (0, 1)] for i in (0, 1)])


@lru_cache(maxsize=64)
def _build(jaw, spacing, gap, missing, rotations, offsets, gingiva):
    quads = (1, 2) if jaw == "upper" else (4, 3)
    z0, z1 = (0.0, CROWN_H) if jaw == "upper" else (-CROWN_H, 0.0)
    gz = (z1 + 1.0, z1 + 2.0) if jaw == "upper" else (z0 - 2.0, z0 - 1.0)
    side_of = {quads[0]: "right", quads[1]: "left"}
    cuts = arch_cuts(jaw, tuple(((side_of[fdi // 10], fdi % 10), deg) for fdi, deg in rotations))
    shifts = dict(offsets)
    verts, faces, labels, off = [], [], [], 0
    for side, q in zip(("right", "left"), quads):
        for r in range(1, 8):
            fdi = 10 * q + r
            if fdi in missing:
                continue
            cm, cd = cuts["mid" if r == 1 else (side, r - 1)], cuts[(side, r)]
            parts = [(tooth_corners(cm, cd, z0, z1, gap), spacing, fdi)]
            if gingiva:
                parts.append((tooth_corners(cm, cd, gz[0], gz[1], gap, shrink=0.8), max(spacing, 1.0), 0))
            for corners, h, label in parts:
                v, f = hexahedron_mesh(corners, h)
                verts.append(v + np.asarray(shifts.get(fdi, (0.0, 0.0, 0.0))))
                faces.append(f + off)
                labels.append(np.full(len(v), label))
                off += len(v)
    lab = np.concatenate(labels)
    return JawMesh(np.concatenate(verts), np.concatenate(faces), lab, derive_instances(lab), jaw, "SYNTH01")


def build_jaw(jaw="upper", *, spacing=0.5, gap=0.0, missing=(), rotations=None, offsets=None, gingiva=True):
    """Synthetic jaw in the RAS design frame.

    rotations: {fdi: degrees about +z through the tooth centre} (neighbours follow the cut faces);
    offsets: {fdi: (dx, dy, dz)} translation of a tooth and its gingiva box.
    """
    return _build(jaw, float(spacing), float(gap), tuple(sorted(missing)),
                  tuple(sorted((rotations or {}).items())),
                  tuple(sorted((k, tuple(v)) for k, v in (offsets or {}).items())), bool(gingiva))


def cut_centre(jaw, key, rotations=()):
    """Analytic contact point (RAS) of a shared cut face of a gap-free jaw (incisal half for z)."""
    p, _ = arch_cuts(jaw, rotations)[key]
    return np.r_[p, 0.5 * CROWN_H if jaw == "upper" else -0.5 * CROWN_H]


# --- transforms -----------------------------------------------------------------------------------
def homogeneous(rot=None, t=(0.0, 0.0, 0.0)):
    m = np.eye(4)
    if rot is not None:
        m[:3, :3] = rot
    m[:3, 3] = t
    return m


def axis_rotation(axis, deg):
    a = np.asarray(axis, dtype=np.float64)
    a = a / np.linalg.norm(a)
    k = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
    th = math.radians(deg)
    return np.eye(3) + math.sin(th) * k + (1 - math.cos(th)) * (k @ k)


def random_rotation(rng):
    w, x, y, z = (q := rng.normal(size=4)) / np.linalg.norm(q)
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def random_rigid(rng):
    return homogeneous(random_rotation(rng), rng.uniform(-60.0, 60.0, size=3))


Z_UP_TO_Y_UP = homogeneous(axis_rotation((1, 0, 0), -90.0))  # (x, y, z) -> (x, z, -y): superior -> +Y
MIRROR_X = homogeneous(np.diag([-1.0, 1.0, 1.0]))
SWAP_YZ = homogeneous(np.array([[1.0, 0, 0], [0, 0, 1.0], [0, 1.0, 0]]))


def angle_deg(a, b):
    a, b = np.asarray(a, float), np.asarray(b, float)
    return math.degrees(math.acos(np.clip(a @ b / (np.linalg.norm(a) * np.linalg.norm(b)), -1.0, 1.0)))


# --- tests of the builders ------------------------------------------------------------------------
def _edge_use(faces):
    e = np.sort(np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]]), axis=1)
    return np.unique(e, axis=0, return_counts=True)[1]


def test_box_mesh_is_closed_and_outward():
    v, f = box_mesh((10.0, 8.0, 7.0), (1.0, 2.0, 3.0), spacing=0.5)
    assert signed_volume(v, f) == pytest.approx(560.0)
    assert np.all(_edge_use(f) == 2)  # every edge shared by exactly two triangles
    assert len(v) - len(_edge_use(f)) + len(f) == 2  # Euler characteristic of a sphere


def test_hexahedron_wedge_volume_and_closure():
    cuts = arch_cuts("upper")
    corners = tooth_corners(cuts[("right", 3)], cuts[("right", 4)], 0.0, CROWN_H)
    v, f = hexahedron_mesh(corners, 0.5)
    assert np.all(_edge_use(f) == 2)
    foot = corners[:, :, 0, :2]
    quad = np.array([foot[0, 0], foot[1, 0], foot[1, 1], foot[0, 1]])
    area = 0.5 * abs(np.dot(quad[:, 0], np.roll(quad[:, 1], -1)) - np.dot(quad[:, 1], np.roll(quad[:, 0], -1)))
    assert signed_volume(v, f) == pytest.approx(area * CROWN_H)


def test_synthetic_jaws_have_valid_labels():
    up, lo = build_jaw("upper"), build_jaw("lower")
    assert up.present_teeth() == [11, 12, 13, 14, 15, 16, 17, 21, 22, 23, 24, 25, 26, 27]
    assert lo.present_teeth() == [31, 32, 33, 34, 35, 36, 37, 41, 42, 43, 44, 45, 46, 47]
    assert np.all(up.tooth_vertices(16)[:, 2] >= 0) and np.all(lo.tooth_vertices(46)[:, 2] <= 0)
    assert up.tooth_centroid(16)[0] > 0 and up.tooth_centroid(26)[0] < 0  # patient right = +x

