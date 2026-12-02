"""The synthetic head: a parametric surface for the package's own tests and the platform's - not a person's face.

A height field over a grid (an ellipsoid's front with a nose, brow, eye sockets, lips and a chin, a little
asymmetric), in three states: `rest`, `smile` (the lower face deformed; nothing above the nose bridge moves) and
`retractor` (the mouth open as a window, behind it the visible side of the teeth of an intraoral scan - the package's
own arch of ellipsoid crowns, or a mesh given by its file). The teeth the face scan shows are never the intraoral
scan's own vertices - two scanners do not sample a crown at the same points: of the package's own arch the face scan
holds a second, coarser tessellation of the same crowns (the two differ by the chord of each facet); of a given mesh,
its vertices moved within its own triangles (a mesh has no ideal surface to sample again: such teeth lie exactly on
the scan, so their residual is the planted noise alone). Each state is exported in its own pose and at a chosen
scale, as a scanner would: an OBJ, an ASCII PLY and a binary STL that carry a comment, an object name and a header
text the import must not keep. `make()` imports the three, writes the picked pairs and the stable region as a person
would give them, and `made.json` - what was planted: the true transforms, the scale, known points.

Frames: the head's own H is LPS-like (+x the head's left, +y back, +z up; the face looks along -y, millimetres); the
scan's frame S is whatever the scan file holds; a state's file frame is `k · (R·h + t)`, mirrored when asked.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np

from . import meshio, scan

STATES = ("retractor", "rest", "smile")
RAW = {"retractor": "retractor.obj", "rest": "rest.ply", "smile": "smile.stl"}
PLANTED_TEXT = "SYNTHETIC-OPERATOR-NAME"          # a text the raw files carry and no output may hold
MOUTH_Z, WINDOW_X, WINDOW_Z = -52.0, 34.0, (-66.0, -38.0)
REGION = ((62.0, 30.0), (28.0, 13.0))             # the stable region's spheres: (z of the centre on the midline, radius)
# How a scanner samples the package's arch: the rings and meridians of each crown's grid, the grid turned about an
# oblique axis by `turn` degrees (so that two samplings share no pole), the step and the first index of the band's
# columns. The face scan's is coarser, turned, and on the odd columns where the intraoral scan's is on the even.
SCAN_SAMPLING = {"lat": 12, "lon": 20, "turn": 0.0, "band_step": 30, "band_first": 0}
FACE_SAMPLING = {"lat": 10, "lon": 17, "turn": 37.0, "band_step": 44, "band_first": 1}
GRID_AXIS = (0.4, 0.7, 0.59)
WITHIN = 0.25                # a given mesh's vertex moved this share of the way to a neighbouring triangle's centre


def _rotation(axis, deg: float) -> np.ndarray:
    a = np.asarray(axis, dtype=np.float64)
    a = a / np.linalg.norm(a)
    K = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
    t = np.deg2rad(deg)
    return np.eye(3) + np.sin(t) * K + (1 - np.cos(t)) * (K @ K)


# ----------------------------------------------------------------------------------------------------------- the arch
def _ellipsoid(rx: float, ry: float, rz: float, lat: int = 12, lon: int = 20, turn: float = 0.0):
    """A closed ellipsoid's vertices and outward triangles. `turn`: the grid of rings and meridians turned by so
    many degrees about `GRID_AXIS` before it is laid on the ellipsoid - the same surface, sampled elsewhere."""
    th = np.linspace(0, np.pi, lat + 1)[1:-1]
    ph = np.linspace(0, 2 * np.pi, lon, endpoint=False)
    ring = np.array([[np.sin(t) * np.cos(p), np.sin(t) * np.sin(p), np.cos(t)] for t in th for p in ph])
    unit = np.vstack([[0, 0, 1], ring, [0, 0, -1]])
    if turn:
        unit = unit @ _rotation(GRID_AXIS, turn).T
    V = unit * [rx, ry, rz]
    F = []
    n = len(ring)
    for j in range(lon):
        F.append([0, 1 + j, 1 + (j + 1) % lon])
        base = 1 + (lat - 2) * lon
        F.append([n + 1, base + (j + 1) % lon, base + j])
    for i in range(lat - 2):
        for j in range(lon):
            a, b = 1 + i * lon + j, 1 + i * lon + (j + 1) % lon
            c, d = a + lon, b + lon
            F += [[a, c, d], [a, d, b]]
    return V, np.array(F, dtype=np.int64)


def arch(symmetric: bool = False, seed: int = 0, sampling: dict | None = None):
    """The package's own upper arch as an intraoral scan would hold it: (vertices, triangles, the anterior and the
    up direction in the scan's frame). Fourteen ellipsoid crowns along a parabola with a gingival band; unless
    `symmetric`, one premolar is missing, a canine is turned and the sizes differ from side to side. `sampling`:
    where the same crowns and band are sampled (`SCAN_SAMPLING` unless given; the shapes do not depend on it)."""
    sampling = sampling or SCAN_SAMPLING
    rng = np.random.default_rng(seed)
    xs = np.linspace(-30, 30, 2401)
    curve = np.stack([xs, 0.05 * xs ** 2 - 25.0], axis=1)
    arc = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(curve, axis=0), axis=1))])
    mid = arc[len(xs) // 2]
    widths = [8.5, 6.5, 7.5, 7.0, 6.5, 10.0, 9.0]              # central incisor ... second molar
    heights = [10.5, 9.5, 10.0, 8.0, 7.5, 7.0, 6.5]
    depths = [7.0, 6.0, 8.0, 9.0, 9.0, 11.0, 10.5]
    Vs, Fs, offset = [], [], 0
    for side in (-1, 1):                                        # -1: the patient's right (x < 0 in LPS)
        at = 0.0
        for i, (w, h, d) in enumerate(zip(widths, heights, depths)):
            centre = mid + side * (at + w / 2)
            at += w
            if not symmetric:
                if side == 1 and i == 3:
                    continue                                    # the left first premolar is missing
                w, h = w * (1 + 0.04 * rng.standard_normal()), h * (1 + 0.04 * rng.standard_normal())
                if side == 1 and i == 0:
                    h += 0.6
            k = int(np.searchsorted(arc, centre))
            k = min(max(k, 1), len(xs) - 2)
            tangent = curve[k + 1] - curve[k - 1]
            turn = np.rad2deg(np.arctan2(tangent[1], tangent[0]))
            if not symmetric and side == -1 and i == 2:
                turn += 15.0                                    # the right canine is turned
            V, F = _ellipsoid(w / 2 * 0.98, d / 2, h / 2, lat=sampling["lat"], lon=sampling["lon"],
                              turn=sampling["turn"])
            V = V @ _rotation([0, 0, 1], turn).T + [curve[k, 0], curve[k, 1], -h / 2]
            Vs.append(V)
            Fs.append(F + offset)
            offset += len(V)
    # the gingival band on the buccal side, above the crowns
    normal = np.stack([0.1 * xs, -np.ones_like(xs)], axis=1)
    normal /= np.linalg.norm(normal, axis=1)[:, None]
    pick = np.arange(sampling["band_first"], len(xs), sampling["band_step"])
    rows = []
    for z, out in ((-1.0, 4.2), (2.5, 5.0), (6.0, 6.2)):
        rows.append(np.column_stack([curve[pick] + out * normal[pick], np.full(len(pick), z)]))
    G = np.vstack(rows)
    n = len(pick)
    gf = []
    for r in range(2):
        for j in range(n - 1):
            a, b, c, d = r * n + j, r * n + j + 1, (r + 1) * n + j, (r + 1) * n + j + 1
            gf += [[a, b, d], [a, d, c]]
    Vs.append(G)
    Fs.append(np.array(gf, dtype=np.int64) + offset)
    V, F = np.vstack(Vs), np.vstack(Fs)
    R = _rotation([0.3, 1.0, 0.2], 25.0)                        # the scan's own frame: any pose
    t = np.array([10.0, -5.0, 30.0])
    return V @ R.T + t, F, R @ np.array([0.0, -1.0, 0.0]), R @ np.array([0.0, 0.0, 1.0])


# ----------------------------------------------------------------------------------------------------------- the head
def _depth(x, z, lips: bool = True):
    """The head's surface y(x, z) in H (more negative is more anterior), and where it exists."""
    arg = 1 - (x / 85.0) ** 2 - ((z + 10.0) / 125.0) ** 2
    y = -95.0 * np.sqrt(np.clip(arg, 0.0, None))
    y -= 22.0 * np.exp(-(((x - 1.5) / 11.0) ** 2 + ((z + 15.0) / 16.0) ** 2))         # the nose, a little to the left
    y -= 4.0 * np.exp(-((z - 28.0) / 7.0) ** 2) * (1 - 0.3 * np.exp(-(x / 12.0) ** 2))     # the brow
    y += 6.0 * np.exp(-(((x - 32.0) / 13.0) ** 2 + ((z - 18.0) / 8.0) ** 2))            # the eye sockets,
    y += 7.0 * np.exp(-(((x + 32.0) / 13.0) ** 2 + ((z - 18.0) / 8.0) ** 2))            # of unequal depth
    y -= 8.0 * np.exp(-((x / 18.0) ** 2 + ((z + 92.0) / 12.0) ** 2))                    # the chin
    y -= 2.5 * np.exp(-(((x - 38.0) / 4.0) ** 2 + ((z + 40.0) / 4.0) ** 2))             # a mark on the left cheek
    if lips:
        y -= 5.0 * np.exp(-((x / 26.0) ** 2 + ((z - MOUTH_Z) / 9.0) ** 2))
    return y, arg > 0.12


def _deform(P: np.ndarray, state: str) -> np.ndarray:
    """A state's change of the lower face; nothing at or above z = -20 moves."""
    if state == "rest":
        return P
    x, z = P[:, 0], P[:, 2]
    gate = np.clip((-20.0 - z) / 10.0, 0.0, 1.0)
    Q = P.copy()
    if state == "smile":
        w = np.exp(-((z + 52.0) / 20.0) ** 2) * gate
        Q[:, 0] += 0.10 * x * w
        Q[:, 2] += 3.0 * w * np.clip(np.abs(x) / 30.0, 0.0, 1.0)
        Q[:, 1] += 3.0 * w * (1 - np.exp(-(x / 30.0) ** 2))
    else:                                                       # retractor: the cheeks pulled aside and forward
        w = np.exp(-((z + 50.0) / 25.0) ** 2) * gate
        Q[:, 0] += 0.15 * x * w
        Q[:, 1] -= 2.0 * w
    return Q


def head(state: str, step: float = 2.0, hole_centres=()):
    """(vertices in H, triangles) of the head surface in a state, without teeth; in `retractor` the mouth is an open
    window. `hole_centres`: (x, z) of discs of 5 mm cut out of the surface."""
    xs = np.arange(-76.0, 76.0 + step / 2, step)
    zs = np.arange(-116.0, 96.0 + step / 2, step)
    X, Z = np.meshgrid(xs, zs, indexing="ij")
    Y, valid = _depth(X, Z, lips=state != "retractor")
    cell = valid[:-1, :-1] & valid[1:, :-1] & valid[:-1, 1:] & valid[1:, 1:]
    cx, cz = (X[:-1, :-1] + X[1:, 1:]) / 2, (Z[:-1, :-1] + Z[1:, 1:]) / 2
    if state == "retractor":
        cell &= ~((np.abs(cx) <= WINDOW_X) & (cz >= WINDOW_Z[0]) & (cz <= WINDOW_Z[1]))
    for hx, hz in hole_centres:
        cell &= (cx - hx) ** 2 + (cz - hz) ** 2 > 25.0
    index = np.arange(X.size).reshape(X.shape)
    i, j = np.where(cell)
    v00, v10, v01, v11 = index[i, j], index[i + 1, j], index[i, j + 1], index[i + 1, j + 1]
    F = np.concatenate([np.stack([v00, v10, v11], axis=1), np.stack([v00, v11, v01], axis=1)])
    used = np.unique(F)
    remap = np.full(X.size, -1, dtype=np.int64)
    remap[used] = np.arange(len(used))
    P = np.stack([X.reshape(-1), Y.reshape(-1), Z.reshape(-1)], axis=1)[used]
    return _deform(P, state), remap[F]


def place_teeth(Vs: np.ndarray, anterior, up):
    """The rigid transform that seats a scan's upper arch behind the head's mouth: (R, t) with h = R·s + t."""
    a = np.asarray(anterior, dtype=np.float64)
    a = a / np.linalg.norm(a)
    u = np.asarray(up, dtype=np.float64)
    u = u - (u @ a) * a
    u = u / np.linalg.norm(u)
    left = np.cross(u, a)                       # x (left) = y (back) × z (up), with back = -anterior
    R = np.stack([left, -a, u])
    X = Vs @ R.T
    front = X[X[:, 1] < X[:, 1].min() + 5.0]
    y_face, _ = _depth(np.array(0.0), np.array(MOUTH_Z), lips=False)
    t = np.array([-np.median(front[:, 0]), float(y_face) + 6.0 - X[:, 1].min(), MOUTH_Z - np.median(front[:, 2])])
    return R, t


def visible_teeth(Vh: np.ndarray, F: np.ndarray):
    """The triangles of the teeth (in H) a scanner in front of the open mouth would see: the most anterior ones over
    each half-millimetre of the window."""
    c = Vh[F].mean(axis=1)
    inside = (np.abs(Vh[F][:, :, 0]) <= WINDOW_X - 2.0).all(axis=1) & \
        (Vh[F][:, :, 2] >= WINDOW_Z[0] + 2.0).all(axis=1) & (Vh[F][:, :, 2] <= WINDOW_Z[1] - 2.0).all(axis=1)
    ix = np.floor((c[:, 0] + WINDOW_X) / 0.5).astype(np.int64)
    iz = np.floor((c[:, 2] - WINDOW_Z[0]) / 0.5).astype(np.int64)
    key = ix * 100000 + iz
    front = {}
    for k, y in zip(key[inside].tolist(), c[inside, 1].tolist()):
        if k not in front or y < front[k]:
            front[k] = y
    keep = inside & np.array([inside[n] and c[n, 1] <= front[key[n]] + 1.0 for n in range(len(F))])
    return keep


# ------------------------------------------------------------------------------------------------------------ export
def _obj(V, F) -> bytes:
    lines = [f"# {PLANTED_TEXT} exported for a test", "mtllib texture_of_the_scan.mtl", f"o {PLANTED_TEXT}",
             "usemtl skin"]
    lines += [f"v {x:.9g} {y:.9g} {z:.9g}" for x, y, z in V.tolist()]
    lines += [f"f {a + 1}/{a + 1} {b + 1}/{b + 1} {c + 1}/{c + 1}" for a, b, c in F.tolist()]
    return ("\n".join(lines) + "\n").encode("utf-8")


def _ply_ascii(V, F) -> bytes:
    head_ = ["ply", "format ascii 1.0", f"comment {PLANTED_TEXT}", f"element vertex {len(V)}", "property float x",
             "property float y", "property float z", "property uchar red", f"element face {len(F)}",
             "property list uchar int vertex_indices", "end_header"]
    body = [f"{x:.9g} {y:.9g} {z:.9g} 200" for x, y, z in V.tolist()] + [f"3 {a} {b} {c}" for a, b, c in F.tolist()]
    return ("\n".join(head_ + body) + "\n").encode("ascii")


def _stl(V, F) -> bytes:
    tris = np.zeros(len(F), dtype=meshio._STL)
    tris["v"] = V[F].astype("<f4")
    return PLANTED_TEXT.encode("ascii").ljust(80, b" ") + np.uint32(len(F)).tobytes() + tris.tobytes()


_WRITERS = {"retractor": _obj, "rest": _ply_ascii, "smile": _stl}


def within_the_surface(V: np.ndarray, F: np.ndarray) -> np.ndarray:
    """The vertices of a mesh moved within its own surface: each a share `WITHIN` of the way to the centre of the
    first triangle that holds it. The triangles keep their vertices, so the mesh keeps its form; no vertex is where
    it was, and each still lies on a triangle of the mesh as given."""
    first = np.full(len(V), len(F), dtype=np.int64)
    np.minimum.at(first, F.reshape(-1), np.repeat(np.arange(len(F)), 3))
    used = first < len(F)
    out = V.astype(np.float64).copy()
    out[used] += WITHIN * (V[F[first[used]]].mean(axis=1) - V[used])
    return out


def _farthest(P: np.ndarray, n: int) -> list[int]:
    chosen = [int(np.argmin(P[:, 0]))]
    d = np.linalg.norm(P - P[chosen[0]], axis=1)
    while len(chosen) < n:
        chosen.append(int(np.argmax(d)))
        d = np.minimum(d, np.linalg.norm(P - P[chosen[-1]], axis=1))
    return chosen


def _matrix(R, t) -> list:
    m = np.eye(4)
    m[:3, :3], m[:3, 3] = R, t
    return [[float(x) for x in row] for row in m]


def make(out_dir, *, teeth: bytes | None = None, anterior=None, up=None, scale: float = 1.0, mirrored: bool = False,
         holes: int = 0, noise: float = 0.0, pick_noise: float = 0.3, seed: int = 0, step: float = 2.0,
         symmetric_arch: bool = False, case_id: str = "SYNTHFC1", days_from_anchor: int | None = None) -> dict:
    """Make the synthetic head under `out_dir` and return what was planted (also written as `made.json`):

        teeth_upper.ply                         the intraoral scan (the package's arch) unless `teeth` is given
        raw/retractor.obj, rest.ply, smile.stl  the three states as exported files
        retractor/, rest/, smile/               each imported: face_scan.json, face.ply
        pairs_teeth.json                        picked pairs, the retractor surface with the scan
        pairs_rest.json, pairs_smile.json       picked pairs, each state with the retractor surface
        region.json                             the stable region marked on the retractor surface

    `scale`: the files' units per millimetre (1.05: a scale wrong by five per cent; 0.1: centimetres). `mirrored`:
    the retractor file is a mirror image. `noise`, `pick_noise`: standard deviations in millimetres of the surface
    points and of the picked points. `days_from_anchor`: a day for every state's result (none by default)."""
    out_dir = Path(out_dir)
    (out_dir / "raw").mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(seed)
    if teeth is None:
        Vs, Fs, anterior, up = arch(symmetric=symmetric_arch, seed=seed)
        teeth = meshio.write_own(Vs, Fs)
        (out_dir / "teeth_upper.ply").write_bytes(teeth)
        # the same crowns as the face scanner samples them: in the scan's frame, at other points
        Vt, Ft, _, _ = arch(symmetric=symmetric_arch, seed=seed, sampling=FACE_SAMPLING)
        sampling = "second_tessellation_of_the_crowns"
    else:
        if anterior is None or up is None:
            raise ValueError("a given scan needs its anterior and up directions")
        Vs, Fs, _ = meshio.read(teeth)
        Vt, Ft = within_the_surface(Vs, Fs), Fs
        sampling = "vertices_moved_within_the_scan_surface"
    scan_sha = hashlib.sha256(teeth).hexdigest()
    R_hs, t_hs = place_teeth(Vs, anterior, up)
    Vh = Vt @ R_hs.T + t_hs                     # the teeth the face scan shows, in the head's frame
    keep = visible_teeth(Vh, Ft)
    if keep.sum() < 50:
        raise ValueError("the scan shows too little through the mouth window")
    seen = np.unique(Ft[keep])
    remap = np.full(len(Vt), -1, dtype=np.int64)
    remap[seen] = np.arange(len(seen))
    hole_centres = [(float(rng.uniform(-45, 45)), float(rng.uniform(45, 75))) for _ in range(holes)]
    made = {"schema": "dental-face/phantom/0.1", "synthetic": True, "case_id": case_id, "seed": seed,
            "scale_file_units_per_mm": float(scale), "mirrored": bool(mirrored), "noise_mm": float(noise),
            "pick_noise_mm": float(pick_noise), "holes": int(holes), "scan_sha256": scan_sha,
            "teeth_sampling": sampling, "states": {}}
    poses, surfaces = {}, {}
    for n_state, state in enumerate(STATES):
        P, F = head(state, step, hole_centres)
        n_head = len(P)
        if state == "retractor":
            F = np.vstack([F, remap[Ft[keep]] + n_head])
            P = np.vstack([P, Vh[seen]])
        if noise:
            P = P + noise * np.random.default_rng([seed, 100 + n_state]).standard_normal(P.shape)
        R = _rotation(rng.standard_normal(3), float(rng.uniform(5, 20)))
        t = rng.uniform(-40, 40, 3)
        flip = mirrored and state == "retractor"
        to_file = (lambda H, R=R, t=t, flip=flip: (scale * (H @ R.T + t)) * ([-1.0, 1.0, 1.0] if flip else 1.0))
        Vf = to_file(P)
        Ff = F[:, [0, 2, 1]] if flip else F
        raw = _WRITERS[state](Vf, Ff)
        (out_dir / "raw" / RAW[state]).write_bytes(raw)
        doc, ply = scan.import_scan(raw, state=state, source="other", case_id=case_id, study_id=f"face-{state}",
                                    synthetic=True, days_from_anchor=days_from_anchor)
        scan.write(out_dir / state, doc, ply)
        poses[state] = (R, t, to_file)
        surfaces[state] = doc["surface"]["sha256"]
        made["states"][state] = {"raw": f"raw/{RAW[state]}", "folder": state, "surface_sha256": surfaces[state],
                                 "pose_head_to_file_mm": _matrix(R, t), "mirrored": bool(flip),
                                 "head_vertices": int(n_head)}
    # the truths (none for a mirrored file: a mirror image is no similarity of the head)
    R_x, t_x, to_retractor = poses["retractor"]
    if not mirrored:
        R_fs = R_hs.T @ R_x.T
        made["face_to_scan"] = {"scale": 1.0 / scale, "matrix": _matrix(R_fs, -R_hs.T @ (R_x.T @ t_x + t_hs))}
        for state in ("rest", "smile"):
            R_a, t_a, _ = poses[state]
            R_ab = R_x @ R_a.T
            made[f"{state}_to_retractor"] = {"scale": 1.0, "matrix": _matrix(R_ab, scale * (t_x - R_ab @ t_a))}
    # known points: teeth the retractor file shows, and points of the upper face, in every frame they have
    teeth_pick = seen[_farthest(Vh[seen], 4)]
    xz = np.array([[0.0, 62.0], [-25.0, 55.0], [25.0, 55.0], [0.0, 28.0], [0.0, -15.0], [-50.0, -10.0], [50.0, -10.0]])
    upper = np.column_stack([xz[:, 0], _depth(xz[:, 0], xz[:, 1])[0], xz[:, 1]])
    made["known_points"] = {
        "teeth": {"scan": Vt[teeth_pick].tolist(), "retractor_file": to_retractor(Vh[teeth_pick]).tolist()},
        "upper_face": {"scan": ((upper - t_hs) @ R_hs).tolist(),
                       **{f"{s}_file": poses[s][2](upper).tolist() for s in STATES}}}
    # the pairs a person would pick: on a mirrored file, the tooth that looks the same - its mirror image's
    def picked(P):
        return (P + pick_noise * rng.standard_normal(P.shape)).tolist()

    apparent = teeth_pick
    if mirrored:
        apparent = seen[[int(np.argmin(np.linalg.norm(Vh[seen] - h * [-1.0, 1.0, 1.0], axis=1)))
                         for h in Vh[teeth_pick]]]
    pairs = {"format": "face_pairs.v1", "moving_sha256": surfaces["retractor"], "fixed_sha256": scan_sha,
             "pairs": [{"moving": m, "fixed": f} for m, f in zip(
                 [[scale * v for v in p] for p in picked(to_retractor(Vh[apparent]) / scale)], picked(Vt[teeth_pick]))]}
    (out_dir / "pairs_teeth.json").write_text(json.dumps(pairs, indent=1) + "\n", encoding="utf-8")
    region_pts = upper[:4]
    for state in ("rest", "smile"):
        to_state = poses[state][2]
        doc = {"format": "face_pairs.v1", "moving_sha256": surfaces[state], "fixed_sha256": surfaces["retractor"],
               "pairs": [{"moving": m, "fixed": f} for m, f in zip(
                   [[scale * v for v in p] for p in picked(to_state(region_pts) / scale)],
                   [[scale * v for v in p] for p in picked(to_retractor(region_pts) / scale)])]}
        (out_dir / f"pairs_{state}.json").write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    centres = np.array([[0.0, float(_depth(np.array(0.0), np.array(z))[0]), z] for z, _ in REGION])
    region = {"format": "face_region.v1", "name": "forehead_glabella", "surface_sha256": surfaces["retractor"],
              "spheres": [{"centre": c, "radius": scale * r}
                          for c, (_, r) in zip(to_retractor(centres).tolist(), REGION)]}
    (out_dir / "region.json").write_text(json.dumps(region, indent=1) + "\n", encoding="utf-8")
    (out_dir / "made.json").write_text(json.dumps(made, indent=1) + "\n", encoding="utf-8")
    return made
