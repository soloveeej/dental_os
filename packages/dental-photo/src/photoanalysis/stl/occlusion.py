"""Are the upper and lower meshes in one coordinate system and in occlusion?

Exports do not guarantee it (iTero keeps occlusion only with "Files per Arch (Arches oriented in
occlusion)", TRIOS asks for Y-up or Z-up, Medit can export several bite variants), so this is
checked on the geometry before anything compares the two arches.

Per patient side the lower posterior crown vertices (34-37 / 44-47, primary 74/75/84/85) are
measured against the upper posterior crown surface of the same side (14-17 / 24-27, primary
54/55/64/65): signed distance to the nearest triangle (exact point-triangle distance for the
vertices near the surface, nearest-vertex distance otherwise), negative inside the upper crown,
judged with barycentric-interpolated, area-weighted vertex normals built from the face winding.
"""
from __future__ import annotations

import time
from dataclasses import asdict, dataclass
from typing import Any

import numpy as np
from scipy.spatial import cKDTree

from ..core import fdi as fdi_iso
from .frame import AnatomicalFrame, _angle_deg, arch_axes
from .io import JawMesh

# priority order: the first failing check becomes the reason
REASON_CODES = ("DIFFERENT_FRAMES", "MISSING_POSTERIOR_TEETH", "INTERPENETRATION",
                "NO_CONTACT_RIGHT", "NO_CONTACT_LEFT")
SIDES = ("right", "left")


@dataclass(frozen=True)
class OcclusionParams:
    """Thresholds of the occlusion check: starting values; calibrate on the clinic's scans (spec 6.5)."""

    contact_tol_mm: float = 0.3           # |signed distance| <= tol counts as contact
    min_contact_vertices: int = 20        # per side
    min_contact_area_mm2: float = 2.0     # per side
    max_penetration_mm: float = 0.5       # robust penetration depth allowed per side
    penetration_area_mm2: float = 1.0     # robust depth = depth exceeded over at least this area
    far_apart_mm: float = 5.0             # closest approach of the arches above this -> different frames
    max_axis_deviation_deg: float = 30.0  # lower vs upper occlusal normal / anteroposterior axis
    exact_radius_mm: float = 1.0          # exact point-triangle distance below this vertex distance
    exact_min_points: int = 256           # ... and always for the closest vertices of a side
    k_candidates: int = 6                 # nearest upper vertices whose triangles are tested
    include_primary_molars: bool = True


@dataclass(frozen=True, eq=False)
class OcclusionCheck:
    ok: bool
    reason: str | None    # first failing check in REASON_CODES order, None when ok
    metrics: dict[str, Any]


def posterior_teeth(jaw: JawMesh, side: str, include_primary: bool = True) -> list[int]:
    """Present posterior teeth of one patient side (premolars and first/second molars)."""
    out = []
    for f in jaw.present_teeth():
        if fdi_iso.patient_side(f) != side:
            continue
        r = fdi_iso.tooth_index(f)
        if (not fdi_iso.is_primary(f) and 4 <= r <= 7) or (include_primary and fdi_iso.is_primary(f) and r >= 4):
            out.append(f)
    return out


def closest_points_on_triangles(p: np.ndarray, a: np.ndarray, b: np.ndarray,
                                c: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Closest point on triangle (a, b, c) to p, row-wise (Ericson, Real-Time Collision Detection 5.1.5).

    Returns the points (K, 3) and their barycentric weights (K, 3) for (a, b, c).
    """
    def dot(u, v):
        return np.einsum("ij,ij->i", u, v)

    ab, ac = b - a, c - a
    d1, d2 = dot(ab, p - a), dot(ac, p - a)
    d3, d4 = dot(ab, p - b), dot(ac, p - b)
    d5, d6 = dot(ab, p - c), dot(ac, p - c)
    va, vb, vc = d3 * d6 - d5 * d4, d5 * d2 - d1 * d6, d1 * d4 - d3 * d2
    w = np.empty((len(p), 3))
    with np.errstate(divide="ignore", invalid="ignore"):
        denom = va + vb + vc
        inv = np.where(denom != 0, 1.0 / denom, 0.0)
        w[:, 1], w[:, 2] = vb * inv, vc * inv
        w[:, 0] = 1.0 - w[:, 1] - w[:, 2]
        regions = (  # later entries take precedence, as in the sequential algorithm
            ((va <= 0) & (d4 - d3 >= 0) & (d5 - d6 >= 0), (d4 - d3) / ((d4 - d3) + (d5 - d6)), (1, 2)),
            ((vb <= 0) & (d2 >= 0) & (d6 <= 0), d2 / (d2 - d6), (0, 2)),
            ((d6 >= 0) & (d5 <= d6), None, 2),
            ((vc <= 0) & (d1 >= 0) & (d3 <= 0), d1 / (d1 - d3), (0, 1)),
            ((d3 >= 0) & (d4 <= d3), None, 1),
            ((d1 <= 0) & (d2 <= 0), None, 0),
        )
        for mask, t, idx in regions:
            if not mask.any():
                continue
            w[mask] = 0.0
            if t is None:
                w[mask, idx] = 1.0
            else:
                tm = np.nan_to_num(t[mask])
                w[mask, idx[0]], w[mask, idx[1]] = 1.0 - tm, tm
    return w[:, :1] * a + w[:, 1:2] * b + w[:, 2:3] * c, w


def _signed_distances(points: np.ndarray, verts: np.ndarray, faces: np.ndarray,
                      normals: np.ndarray, p: OcclusionParams) -> np.ndarray:
    """Signed distance of points to the surface (verts, faces); negative behind the normals."""
    tree = cKDTree(verts)
    d0, nn = tree.query(points)
    side = np.einsum("ij,ij->i", points - verts[nn], normals[nn])
    d = np.where(side < 0, -d0, d0)
    if len(faces) == 0:
        return d
    refine = d0 < p.exact_radius_mm
    n_min = min(p.exact_min_points, len(d0))
    if n_min:
        refine[np.argpartition(d0, n_min - 1)[:n_min]] = True
    q_idx = np.nonzero(refine)[0]
    k = min(p.k_candidates, len(verts))
    nbr = tree.query(points[q_idx], k=k)[1].reshape(len(q_idx), k).ravel()
    flat = faces.ravel()  # vertex -> incident faces (CSR)
    order = np.argsort(flat, kind="stable")
    face_of = order // 3
    counts = np.bincount(flat, minlength=len(verts))
    indptr = np.concatenate([[0], np.cumsum(counts)])
    lens = counts[nbr]
    total = int(lens.sum())
    qrep = np.repeat(np.repeat(np.arange(len(q_idx)), k), lens)
    pos = np.repeat(indptr[nbr], lens) + np.arange(total) - np.repeat(np.cumsum(lens) - lens, lens)
    key = np.unique(qrep.astype(np.int64) * len(faces) + face_of[pos])
    qrep, cand = key // len(faces), key % len(faces)
    pts = points[q_idx][qrep]
    tri = faces[cand]
    q, w = closest_points_on_triangles(pts, verts[tri[:, 0]], verts[tri[:, 1]], verts[tri[:, 2]])
    diff = pts - q
    dist = np.linalg.norm(diff, axis=1)
    srt = np.lexsort((dist, qrep))
    first = np.ones(len(srt), dtype=bool)
    first[1:] = qrep[srt][1:] != qrep[srt][:-1]
    best = srt[first]
    nrm = np.einsum("ij,ijk->ik", w[best], normals[tri[best]])
    sgn = np.einsum("ij,ij->i", diff[best], nrm)
    d[q_idx[qrep[best]]] = np.where(sgn < 0, -dist[best], dist[best])
    return d


def _side_metrics(d: np.ndarray, areas: np.ndarray, p: OcclusionParams) -> dict[str, Any]:
    contact = np.abs(d) <= p.contact_tol_mm
    order = np.argsort(d)
    k = min(int(np.searchsorted(np.cumsum(areas[order]), p.penetration_area_mm2)), len(d) - 1)
    return {"n_lower_vertices": int(len(d)),
            "n_contact_vertices": int(contact.sum()),
            "contact_area_mm2": float(areas[contact].sum()),
            "min_gap_mm": float(np.abs(d).min()),
            "min_signed_distance_mm": float(d.min()),
            "p01_signed_mm": float(np.percentile(d, 1)),
            "p05_signed_mm": float(np.percentile(d, 5)),
            "robust_penetration_mm": max(0.0, -float(d[order][k])),
            "penetration_area_mm2": float(areas[d < -p.max_penetration_mm].sum())}


def _indices(jaw: JawMesh, teeth: list[int]) -> np.ndarray:
    return np.sort(np.concatenate([jaw.tooth_indices(f) for f in teeth]))


def _submesh(jaw: JawMesh, idx: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Vertices idx and the faces lying entirely on them, re-indexed."""
    keep = np.zeros(jaw.n_vertices, dtype=bool)
    keep[idx] = True
    remap = np.full(jaw.n_vertices, -1, dtype=np.int64)
    remap[idx] = np.arange(len(idx))
    return jaw.vertices[idx], remap[jaw.faces[keep[jaw.faces].all(axis=1)]]


def _normals_and_areas(verts: np.ndarray, faces: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Area-weighted unit vertex normals (from the winding) and barycentric vertex areas."""
    a = verts[faces[:, 0]]
    e1, e2 = verts[faces[:, 1]] - a, verts[faces[:, 2]] - a
    n = np.stack([e1[:, 1] * e2[:, 2] - e1[:, 2] * e2[:, 1], e1[:, 2] * e2[:, 0] - e1[:, 0] * e2[:, 2],
                  e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0]], axis=1)
    third = np.sqrt((n * n).sum(axis=1)) / 6.0
    nv = len(verts)
    acc = np.zeros((nv, 3))
    areas = np.zeros(nv)
    for k in range(3):
        for c in range(3):
            acc[:, c] += np.bincount(faces[:, k], weights=n[:, c], minlength=nv)
        areas += np.bincount(faces[:, k], weights=third, minlength=nv)
    length = np.linalg.norm(acc, axis=1, keepdims=True)
    return np.divide(acc, length, out=np.zeros_like(acc), where=length > 0), areas


def occlusion_check(upper: JawMesh, lower: JawMesh, frame: AnatomicalFrame,
                    params: OcclusionParams | None = None) -> OcclusionCheck:
    """Decide whether the two meshes share one frame and are in occlusion (see module docstring)."""
    t0 = time.perf_counter()
    p = params or OcclusionParams()
    if upper.jaw != "upper" or lower.jaw != "lower":
        raise ValueError(f"occlusion_check needs (upper, lower), got ({upper.jaw}, {lower.jaw})")
    notes: list[str] = []
    up_post = {s: posterior_teeth(upper, s, p.include_primary_molars) for s in SIDES}
    lo_post = {s: posterior_teeth(lower, s, p.include_primary_molars) for s in SIDES}
    sides: dict[str, dict[str, Any]] = {}
    work: dict[str, tuple] = {}
    orient = 0.0
    for s in SIDES:
        info: dict[str, Any] = {"teeth_upper": up_post[s], "teeth_lower": lo_post[s]}
        if not (up_post[s] and lo_post[s]):
            sides[s] = {**info, "evaluated": False}
            continue
        u_idx, l_idx = _indices(upper, up_post[s]), _indices(lower, lo_post[s])
        u_verts, u_faces = _submesh(upper, u_idx)
        normals, _ = _normals_and_areas(u_verts, u_faces)
        labels = upper.labels[u_idx]
        for f in up_post[s]:  # outward normals point away from the crown centroid on average
            m = labels == f
            orient += float(np.einsum("ij,ij->", u_verts[m] - u_verts[m].mean(axis=0), normals[m]))
        l_verts, l_faces = _submesh(lower, l_idx)
        work[s] = (u_verts, u_faces, normals, l_verts, _normals_and_areas(l_verts, l_faces)[1])
        sides[s] = {**info, "evaluated": True, "n_upper_vertices": int(len(u_idx))}
    flip = orient < 0
    if flip:
        notes.append("upper mesh faces are wound inward; normals flipped for the inside test")
    for s, (u_verts, u_faces, normals, l_verts, l_areas) in work.items():
        d = _signed_distances(l_verts, u_verts, u_faces, -normals if flip else normals, p)
        sides[s].update(_side_metrics(d, l_areas, p))

    evidence: list[str] = []
    dev_z = dev_y = None
    try:
        lax = arch_axes(lower)
        dev_y = _angle_deg(lax.y_anterior, frame.y_anterior)
        dev_z = _angle_deg(lax.z_superior, frame.z_superior)
        if not lax.sign_resolved:
            dev_z = min(dev_z, 180.0 - dev_z)
            notes.append("lower jaw has no gingiva: occlusal normals compared without sign")
    except ValueError as exc:
        notes.append(f"lower arch axes unavailable: {exc}")
    if dev_z is not None and dev_z > p.max_axis_deviation_deg:
        evidence.append(f"lower occlusal plane {dev_z:.1f} deg from the upper")
    if dev_y is not None and dev_y > p.max_axis_deviation_deg:
        evidence.append(f"lower anteroposterior axis {dev_y:.1f} deg from the upper")
    z, o = frame.z_superior, frame.origin_scan
    zu = float(((upper.vertices[_indices(upper, (up_post["right"] + up_post["left"]) or upper.present_teeth())] - o) @ z).mean())
    zl = float(((lower.vertices[_indices(lower, (lo_post["right"] + lo_post["left"]) or lower.present_teeth())] - o) @ z).mean())
    if zu - zl <= 0:
        evidence.append("lower arch is not below the upper along z")
    evaluated = [s for s in SIDES if sides[s]["evaluated"]]
    min_gap = min((sides[s]["min_gap_mm"] for s in evaluated), default=None)
    if min_gap is not None and min_gap > p.far_apart_mm:
        evidence.append(f"posterior segments {min_gap:.1f} mm apart (> {p.far_apart_mm} mm)")

    failed = ["DIFFERENT_FRAMES"] if evidence else []
    if len(evaluated) < len(SIDES):
        failed.append("MISSING_POSTERIOR_TEETH")
    if any(sides[s]["robust_penetration_mm"] > p.max_penetration_mm for s in evaluated):
        failed.append("INTERPENETRATION")
    for s in evaluated:
        if sides[s]["n_contact_vertices"] < p.min_contact_vertices or sides[s]["contact_area_mm2"] < p.min_contact_area_mm2:
            failed.append(f"NO_CONTACT_{s.upper()}")
    if not frame.side_check:
        notes.append("frame side check failed; patient sides may be swapped")
    reason = next((code for code in REASON_CODES if code in failed), None)
    metrics = {"right": sides["right"], "left": sides["left"], "failed_checks": failed,
               "different_frames_evidence": evidence, "lower_axis_deviation_deg": dev_z,
               "lower_ap_deviation_deg": dev_y, "lower_below_upper_mm": zu - zl,
               "min_gap_overall_mm": min_gap, "frame_side_check": frame.side_check,
               "params": asdict(p), "notes": notes, "runtime_ms": 1000.0 * (time.perf_counter() - t0)}
    return OcclusionCheck(not failed, reason, metrics)
