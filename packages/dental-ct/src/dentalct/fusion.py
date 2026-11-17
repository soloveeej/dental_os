"""Fusion of the CBCT with intra-oral scans segmented by aligner-seg.

Per jaw:
1. correspondences by FDI number: centre of each scan crown <-> centre of the crown part of the same
   CBCT tooth; RANSAC over triplets tolerates a few mis-numbered teeth (>= 3 shared teeth needed);
2. trimmed point-to-plane ICP of all scan crowns of the jaw against the CBCT crown surfaces;
3. per tooth: residual distance scan crown -> CBCT surface (QA: > 0.3 mm is flagged), and a per-tooth
   ICP from the jaw transform - when teeth moved between the CBCT and the scan (aligner treatment),
   each root follows its own crown;
4. numbering: the scan's FDI number of every CBCT tooth (disagreements are reported; the CBCT map is
   renumbered from the scan only by the changes a doctor confirmed, and never by one that merges two teeth -
   R-FUS-01, R-REV-04; dental-ct audit of 17.11.2026, P1-01);
5. handedness: the scan reflected left-right with its numbers moved to the other side is registered too; when
   that copy fits as well as the scan as given, the scan may be mirrored (a mirrored export with mirrored numbering
   registers as well as a true one on a symmetric arch) and the jaw's teeth are limited (P1-03);
6. the scan as an input: its dental-seg document is read - a deferred scan or one not in millimetres is refused,
   an unreviewed one is reported - and the sha256 of its files go into the outputs (P1-02);
7. output in the SCAN frame for the planner: CBCT root surface, scan crown, axis, apex, centre of
   resistance and bone envelope of every tooth.

Transforms map scan coordinates (mm) to CBCT LPS coordinates: p_cbct = R @ p_scan + t.
"""

from __future__ import annotations

import hashlib
import itertools
import json
import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import SimpleITK as sitk
from scipy.spatial import cKDTree

from . import labels as L
from . import provenance as PV
from .io import load_mesh, save_stl, write_json
from .params import Params, load_params

# numerical discretisation of the registration (not clinical parameters)
ICP_COARSE_MM, ICP_FINE_MM = 3.0, 1.0       # correspondence distance of the two ICP passes
ICP_KEEP_COARSE, ICP_KEEP_FINE = 0.85, 0.9  # trimmed fraction of correspondences
SCAN_POINTS_JAW, SCAN_POINTS_TOOTH = 2500, 3000
MESH_SMOOTH_SIGMA_VOX, MESH_TAUBIN_ITERS, MESH_FACES = 0.6, 10, 12000
VOTE_POINTS = 400
RANK_TOL_MM = 1.0                           # three crown centres must span a plane
ICP_NORMAL_COS = 0.3                        # correspondences with normals this far apart are dropped
ICP_MIN_DIST_MM, ICP_DIST_PAD_MM = 0.5, 0.3 # adaptive correspondence distance: max(0.5, 4 x median + 0.3)
ICP_INLIER_MM = 0.5                         # "inlier" in the ICP report


# ----------------------------------------------------------------------------------------------
# Rigid transforms
# ----------------------------------------------------------------------------------------------

def kabsch(src: np.ndarray, dst: np.ndarray, w=None) -> np.ndarray:
    """4x4 rigid transform minimising |R src + t - dst|^2."""
    w = np.ones(len(src)) if w is None else np.asarray(w, dtype=float)
    w = w / w.sum()
    cs, cd = (src * w[:, None]).sum(0), (dst * w[:, None]).sum(0)
    H = ((src - cs) * w[:, None]).T @ (dst - cd)
    U, _, Vt = np.linalg.svd(H)
    D = np.eye(3)
    D[2, 2] = np.sign(np.linalg.det(Vt.T @ U.T))
    R = Vt.T @ D @ U.T
    T = np.eye(4)
    T[:3, :3] = R
    T[:3, 3] = cd - R @ cs
    return T


def apply(T: np.ndarray, P: np.ndarray) -> np.ndarray:
    return np.asarray(P) @ T[:3, :3].T + T[:3, 3]


def apply_dir(T: np.ndarray, d: np.ndarray) -> np.ndarray:
    return np.asarray(d) @ T[:3, :3].T


def inverse(T: np.ndarray) -> np.ndarray:
    Ti = np.eye(4)
    Ti[:3, :3] = T[:3, :3].T
    Ti[:3, 3] = -T[:3, :3].T @ T[:3, 3]
    return Ti


def rotation_deg(T: np.ndarray) -> float:
    c = (np.trace(T[:3, :3]) - 1) / 2
    return float(np.degrees(np.arccos(np.clip(c, -1, 1))))


def _rot(w: np.ndarray) -> np.ndarray:
    th = np.linalg.norm(w)
    if th < 1e-12:
        return np.eye(3)
    k = w / th
    K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3) + np.sin(th) * K + (1 - np.cos(th)) * K @ K


def icp_point_to_plane(src: np.ndarray, src_n: np.ndarray | None, tgt: np.ndarray, tgt_n: np.ndarray,
                       T0: np.ndarray, iters: int = 40, max_dist: float = ICP_COARSE_MM, keep: float = ICP_KEEP_COARSE,
                       tree: cKDTree | None = None) -> tuple[np.ndarray, dict]:
    tree = tree or cKDTree(tgt)
    T = T0.copy()
    info = {"iterations": 0}
    prev = None
    for it in range(iters):
        P = apply(T, src)
        d, idx = tree.query(P)
        ok = d < max(max_dist, 1e-3)
        if src_n is not None:
            nP = apply_dir(T, src_n)
            ok &= (nP * tgt_n[idx]).sum(1) > ICP_NORMAL_COS
        if ok.sum() < 20:  # numeric: fewest points
            break
        thr = np.quantile(d[ok], keep)
        ok &= d <= thr
        q, n = tgt[idx[ok]], tgt_n[idx[ok]]
        p = P[ok]
        r = ((p - q) * n).sum(1)
        A = np.c_[np.cross(p, n), n]
        x = np.linalg.solve(A.T @ A + 1e-6 * np.eye(6), -A.T @ r)
        dT = np.eye(4)
        dT[:3, :3] = _rot(x[:3])
        dT[:3, 3] = x[3:]
        T = dT @ T
        info["iterations"] = it + 1
        rms = float(np.sqrt(np.mean(r ** 2)))
        if prev is not None and abs(prev - rms) < 1e-5 and np.linalg.norm(x) < 1e-5:
            break
        prev = rms
        max_dist = max(ICP_MIN_DIST_MM, min(max_dist, 4 * float(np.median(d[ok])) + ICP_DIST_PAD_MM))
    P = apply(T, src)
    d, _ = tree.query(P)
    info.update(median_mm=float(np.median(d)), p95_mm=float(np.percentile(d, 95)),
                inlier_frac=float(np.mean(d < ICP_INLIER_MM)))
    return T, info


# ----------------------------------------------------------------------------------------------
# Inputs
# ----------------------------------------------------------------------------------------------

_FDI_STL = re.compile(r"(?:^|_)(?P<fdi>[1-8][1-8])$")


def load_scan_crowns(path: str | Path) -> dict[int, tuple[np.ndarray, np.ndarray]]:
    """Scan crowns by FDI number from aligner-seg output.

    ``path``: a ``crowns`` folder (``<name>_<FDI>.stl``), a prediction folder containing one, or a
    labelled mesh (``<name>.ply``/``.stl``) with ``<name>.json`` (per-vertex FDI labels)."""
    p = Path(path)
    out: dict[int, tuple[np.ndarray, np.ndarray]] = {}
    if p.is_dir():
        crowns_dir = p / "crowns" if (p / "crowns").is_dir() else p
        for f, _, fdi in _crown_stls(crowns_dir):
            V, F = load_mesh(f)
            if fdi in out:   # several files for one tooth: concatenate
                V0, F0 = out[fdi]
                F = np.vstack([F0, F + len(V0)])
                V = np.vstack([V0, V])
            out[fdi] = (V, F)
        if out:
            return out
        meshes = [q for q in p.iterdir() if q.suffix.lower() in (".ply", ".stl", ".obj")
                  and (q.with_suffix(".json")).exists()]
        for q in meshes:
            out.update(load_scan_crowns(q))
        return out
    labels = json.loads(p.with_suffix(".json").read_text())["labels"]
    import trimesh

    m = trimesh.load(str(p), force="mesh", process=False)
    V, F = np.asarray(m.vertices, dtype=float), np.asarray(m.faces, dtype=np.int64)
    lab = np.asarray(labels)
    if len(lab) != len(V):
        raise ValueError(f"{p.name}: {len(lab)} labels for {len(V)} vertices")
    flab = lab[F]
    for fdi in np.unique(lab):
        if not L.is_tooth(int(fdi)):
            continue
        sel = (flab == fdi).sum(1) >= 2  # numeric: fewest vertices
        Fs = F[sel]
        used = np.unique(Fs)
        remap = -np.ones(len(V), dtype=np.int64)
        remap[used] = np.arange(len(used))
        out[int(fdi)] = (V[used], remap[Fs])
    return out


def _crown_stls(crowns_dir: Path) -> list[tuple[Path, str, int]]:
    """``(file, scan name, FDI)`` of the crown files ``<name>_<FDI>.stl`` of a tooth in ``crowns_dir``."""
    out = []
    for f in sorted(Path(crowns_dir).glob("*.stl")):
        m = _FDI_STL.search(f.stem)
        if m and L.is_tooth(int(m.group("fdi"))):
            out.append((f, f.stem[:m.start()], int(m.group("fdi"))))
    return out


# ----------------------------------------------------------------------------------------------
# The scan as an input: its dental-seg document and the files used (dental-ct audit of 17.11.2026, P1-02)
# ----------------------------------------------------------------------------------------------

UNREVIEWED_STATUSES = ("auto", "draft")       # dental-seg: a model's output or a draft that nobody reviewed
REVIEWED_STATUSES = ("labeled", "reviewed")
_CODE = re.compile(r"^[a-z0-9_.:-]{1,64}$")
_CODE_LIKE = re.compile(r"^[A-Za-z0-9_.:/+-]{1,64}$")      # a schema or a version string, never free text


class ScanInputError(ValueError):
    """A scan the fusion does not take: dental-seg deferred it, or it is not in millimetres."""


def scan_sources(path) -> tuple[list[Path], list[Path]]:
    """The mesh files :func:`load_scan_crowns` reads for ``path`` and the dental-seg documents of that scan: the
    labels JSON next to a labelled mesh, or ``<name>.json`` beside (or in) the ``crowns`` folder."""
    p = Path(path)
    if not p.is_dir():
        doc = p.with_suffix(".json")
        return [p], ([doc] if doc.is_file() else [])
    crowns_dir = p / "crowns" if (p / "crowns").is_dir() else p
    stls = _crown_stls(crowns_dir)
    if stls:
        docs: list[Path] = []
        for _, name, _ in stls:
            for d in (crowns_dir.parent / f"{name}.json", crowns_dir / f"{name}.json"):
                if d.is_file():
                    if d not in docs:
                        docs.append(d)
                    break
        return [f for f, _, _ in stls], docs
    meshes = sorted(q for q in p.iterdir() if q.suffix.lower() in (".ply", ".stl", ".obj")
                    and q.with_suffix(".json").exists())
    return meshes, [q.with_suffix(".json") for q in meshes]


def _is_one(x) -> bool:
    try:
        return abs(float(x) - 1.0) < 1e-9          # numeric: the scale of millimetres
    except (TypeError, ValueError):
        return False


def scan_document(doc_path) -> tuple[dict, list[str], list[str]]:
    """What the fusion takes from a dental-seg document (``dental-seg/2.0``, or the labels JSON of ``alignerseg
    predict``): ``(info, problems, warnings)`` - problems refuse the scan (deferred by dental-seg, not in
    millimetres), warnings are codes the report shows (``status:auto``, ``status:draft``, ``status_unknown``,
    ``orientation_uncertain``).  No name or path of the scan is kept."""
    raw = Path(doc_path).read_bytes()
    info: dict = {"sha256": hashlib.sha256(raw).hexdigest()}
    try:
        doc = json.loads(raw)
    except ValueError:
        return info, ["its dental-seg document does not read as JSON"], []
    if not isinstance(doc, dict):
        return info, ["its dental-seg document is not a JSON object"], []

    def obj(d, key):
        v = d.get(key)
        return v if isinstance(v, dict) else {}

    meta, mesh, quality = obj(doc, "meta"), obj(doc, "mesh"), obj(doc, "quality")
    producer = obj(meta, "producer")
    tags = sorted({t for t in (doc.get("tags") or []) if isinstance(t, str) and _CODE.match(t)})
    codes = {f.get("code") for f in (quality.get("flags") or []) if isinstance(f, dict)}
    status = meta.get("status") if isinstance(meta.get("status"), str) and _CODE.match(meta["status"]) else None
    info.update(schema=doc.get("schema") if isinstance(doc.get("schema"), str) and _CODE_LIKE.match(doc["schema"])
                else None, status=status, tags=tags,
                producer={k: producer.get(k) for k in ("tool", "version")
                          if isinstance(producer.get(k), str) and _CODE_LIKE.match(producer[k])} or None,
                units_detected=mesh.get("units_detected"), scale_to_mm=mesh.get("scale_to_mm"))
    problems, warnings = [], []
    reason = meta.get("deferred_reason")
    if "deferred" in tags or reason:
        problems.append("dental-seg deferred this scan" +
                        (f" ({reason})" if isinstance(reason, str) and _CODE.match(reason) else ""))
    units, scale = mesh.get("units_detected"), mesh.get("scale_to_mm")
    if units not in (None, "mm") or (scale is not None and not _is_one(scale)):
        problems.append(f"it is not in millimetres (units {units!r}, scale_to_mm {scale!r}): the fusion takes scans "
                        "in millimetres only")
    if status in UNREVIEWED_STATUSES:
        warnings.append(f"status:{status}")
    elif status not in REVIEWED_STATUSES:
        warnings.append("status_unknown")
    if "orientation_uncertain" in tags or "orientation_uncertain" in codes:
        warnings.append("orientation_uncertain")
    return info, problems, warnings


def scan_input(path) -> tuple[dict, list[str]]:
    """``(entry, problems)`` of one ``--scan`` path: the sha256 of the files the fusion reads, what its dental-seg
    documents say, and the warning codes (``no_document`` when there is none: status, tags and units unchecked)."""
    files, docs = scan_sources(path)
    entry: dict = {"files_sha256": sorted(PV.file_digest(f) for f in files), "documents": [], "warnings": []}
    problems: list[str] = []
    for d in docs:
        info, prob, warn = scan_document(d)
        entry["documents"].append(info)
        problems += prob
        entry["warnings"] += [w for w in warn if w not in entry["warnings"]]
    if not docs:
        entry["warnings"].append("no_document")
    return entry, problems


def _vertex_normals(V: np.ndarray, F: np.ndarray) -> np.ndarray:
    fn = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
    vn = np.zeros_like(V)
    for k in range(3):
        np.add.at(vn, F[:, k], fn)
    n = np.linalg.norm(vn, axis=1, keepdims=True)
    return vn / np.maximum(n, 1e-12)


def _subsample(V, N, k, rng):
    if len(V) <= k:
        return V, N
    idx = rng.choice(len(V), k, replace=False)
    return V[idx], N[idx]


@dataclass
class CbctTooth:
    fdi: int
    V: np.ndarray            # full tooth surface (LPS)
    F: np.ndarray
    N: np.ndarray
    crown_sel: np.ndarray    # vertices of the exposed crown part
    axis: np.ndarray
    apex: np.ndarray
    cej_h: float
    boundary_estimated: bool = True        # crown/root boundary not from a CEJ found on the enamel (R-FUS-02)
    cej_method: str = "none"


def _crowns_by_tooth(arr: np.ndarray) -> dict[int, np.ndarray]:
    """Prosthetic crowns (label 9) assigned to the tooth they sit on (largest shared surface): the
    scan sees the restoration, so registration and the clinical crown must include it."""
    from scipy import ndimage

    out: dict[int, np.ndarray] = {}
    if not (arr == L.CROWN).any():
        return out
    lab, n = ndimage.label(arr == L.CROWN, structure=np.ones((3, 3, 3), dtype=bool))
    for c in range(1, n + 1):
        comp = lab == c
        ring = ndimage.binary_dilation(comp, iterations=2) & ~comp
        neigh = arr[ring]
        neigh = neigh[np.isin(neigh, L.PERMANENT_FDI + L.DECIDUOUS_FDI)]
        if neigh.size:
            f = int(np.bincount(neigh).argmax())
            out[f] = out[f] | comp if f in out else comp
    return out


def cbct_teeth(labels: sitk.Image, analysis: dict | None = None, params: Params | None = None) -> dict[int, CbctTooth]:
    """CBCT tooth surfaces with the crown part used for the registration.  The crown/root boundary comes
    from the CEJ of the analysis; when that CEJ was estimated, or there is no analysis, the boundary is
    marked ``boundary_estimated`` (R-FUS-02)."""
    from .mesh import mask_to_mesh

    P = params or load_params()
    arr = L.to_v1(sitk.GetArrayFromImage(labels))      # pulp is part of the tooth
    crowns = _crowns_by_tooth(arr)
    out = {}
    for fdi in [int(v) for v in np.unique(arr) if L.is_tooth(v)]:
        m = arr == fdi
        if fdi in crowns:
            m = m | crowns[fdi]
        res = mask_to_mesh(m, labels, smooth_sigma_vox=MESH_SMOOTH_SIGMA_VOX, taubin_iters=MESH_TAUBIN_ITERS,
                           target_faces=MESH_FACES)
        if res is None:
            continue
        V, F = res
        N = _vertex_normals(V, F)
        t = (analysis or {}).get("teeth", {}).get(fdi) or (analysis or {}).get("teeth", {}).get(str(fdi))
        cej_method = "none"
        if t and t.get("axis"):
            axis, apex = np.array(t["axis"]), np.array(t["apex"])
            cej = t.get("cej") or {}
            cej_method = cej.get("method") or "none"
            cej_h = float(t.get("_cej_t") or cej.get("height_mm") or P["crown_root_split_fraction"] * t["length_mm"])
        else:
            c = V.mean(0)
            w, vec = np.linalg.eigh(np.cov((V - c).T))
            axis = vec[:, -1]
            occl = np.array([0, 0, -1.0]) if L.jaw_of(fdi) == "upper" else np.array([0, 0, 1.0])  # numeric
            if axis @ occl < 0:
                axis = -axis
            h = (V - c) @ axis
            apex = c + axis * h.min()
            cej_h = P["crown_root_split_fraction"] * float(h.max() - h.min())
        h = (V - apex) @ axis
        crown_sel = h >= cej_h + P["fusion_crown_margin_mm"]
        out[fdi] = CbctTooth(fdi, V, F, N, crown_sel, axis, apex, cej_h, boundary_estimated=cej_method != "enamel",
                             cej_method=cej_method)
    return out


# ----------------------------------------------------------------------------------------------
# Registration
# ----------------------------------------------------------------------------------------------

def initial_by_fdi(scan: dict, cbct: dict[int, CbctTooth], inlier_mm: float):
    common = sorted(set(scan) & set(cbct))
    if len(common) < 3:  # numeric: fewest points
        return None, {"common_teeth": common, "why": "fewer than 3 teeth numbered in both"}
    src = np.array([scan[f][0].mean(0) for f in common])
    dst = np.array([cbct[f].V[cbct[f].crown_sel].mean(0) if cbct[f].crown_sel.any() else
                    cbct[f].V.mean(0) for f in common])
    best = None
    triplets = list(itertools.combinations(range(len(common)), 3))
    if len(triplets) > 3000:  # numeric: subsampling
        rng = np.random.default_rng(0)
        triplets = [triplets[i] for i in rng.choice(len(triplets), 3000, replace=False)]
    for tri in triplets:
        tri = list(tri)
        if np.linalg.matrix_rank(src[tri] - src[tri].mean(0), tol=RANK_TOL_MM) < 2:  # numeric: matrix rank
            continue
        T = kabsch(src[tri], dst[tri])
        res = np.linalg.norm(apply(T, src) - dst, axis=1)
        inl = res < inlier_mm
        score = (inl.sum(), -res[inl].sum())
        if best is None or score > best[0]:
            best = (score, inl)
    if best is None or best[1].sum() < 3:  # numeric: fewest points
        return None, {"common_teeth": common, "why": "no consistent set of 3 teeth"}
    inl = best[1]
    T = kabsch(src[inl], dst[inl])
    res = np.linalg.norm(apply(T, src) - dst, axis=1)
    return T, {"common_teeth": common, "inliers": [f for f, i in zip(common, inl) if i],
               "outliers": [f for f, i in zip(common, inl) if not i],
               "centroid_rms_mm": round(float(np.sqrt(np.mean(res[inl] ** 2))), 2)}


def _register_jaw(scan_j: dict, cbct_j: dict[int, CbctTooth], P: Params, rng) -> tuple:
    """``(T, initial info, icp info)`` of one jaw: RANSAC by FDI number, then the two trimmed ICP passes of all
    scan crowns against the CBCT crown surfaces; ``T`` is None when the numbers give no consistent start."""
    T0, info0 = initial_by_fdi(scan_j, cbct_j, P["fusion_initial_inlier_mm"])
    if T0 is None:
        return None, info0, None
    # source: scan crowns; target: CBCT surfaces of the jaw (crown parts first)
    src, src_n = [], []
    for f, (V, F) in scan_j.items():
        N = _vertex_normals(V, F)
        v, n = _subsample(V, N, SCAN_POINTS_JAW, rng)
        src.append(v)
        src_n.append(n)
    src, src_n = np.vstack(src), np.vstack(src_n)
    tgt = np.vstack([t.V[t.crown_sel] if t.crown_sel.sum() > 50 else t.V for t in cbct_j.values()])  # numeric: fewest points
    tgt_n = np.vstack([t.N[t.crown_sel] if t.crown_sel.sum() > 50 else t.N for t in cbct_j.values()])  # numeric: fewest points
    tree = cKDTree(tgt)
    T, info = icp_point_to_plane(src, src_n, tgt, tgt_n, T0, max_dist=ICP_COARSE_MM, keep=ICP_KEEP_COARSE, tree=tree)
    T, info = icp_point_to_plane(src, src_n, tgt, tgt_n, T, max_dist=ICP_FINE_MM, keep=ICP_KEEP_FINE, tree=tree)
    return T, info0, info


def mirrored_scan(scan_j: dict) -> dict:
    """The scan reflected left-right (x -> -x; the faces turned, so the normals stay outward) with every number moved
    to the other side (16 -> 26): what a mirrored export carrying mirrored numbering is to its true scan."""
    flip = np.array([-1.0, 1.0, 1.0])            # numeric: the reflection x -> -x
    return {L.mirror_fdi(f): (np.asarray(V) * flip, np.asarray(F)[:, ::-1].copy()) for f, (V, F) in scan_j.items()}


def _surface_fit(scan_j: dict, tree: cKDTree, T: np.ndarray) -> float:
    """Mean over the scan crowns of the median distance from each crown to the nearest CBCT tooth surface of the
    jaw, whatever its number."""
    return float(np.mean([np.median(tree.query(apply(T, V))[0]) for V, F in scan_j.values()]))


def handedness(scan_j: dict, cbct_j: dict[int, CbctTooth], T: np.ndarray, P: Params, seed: int = 0) -> dict:
    """Whether the scan of a jaw may be mirrored (dental-ct audit of 17.11.2026, P1-03).  A mirrored export with
    mirrored numbering registers by its numbers as well as the true scan wherever the arch is symmetric; only the
    asymmetry between the two sides tells them apart - a tooth missing on one side, a restoration, a rotated or
    crowded tooth - and no number of the scan can.  So the mirrored copy of the scan (:func:`mirrored_scan`) is
    registered too, and both are measured without their numbers: the distance of every crown to the nearest CBCT
    tooth surface of the jaw (a wrong CBCT number cannot sway it).  When the copy fits at least as well, the scan as
    given is not shown to be the right way round - ``possibly_mirrored``.  On a symmetric arch the two fit alike and
    the check cannot tell (the flag may then stand on a true scan: the safe side); that is also where a mirrored scan
    misplaces the least.  ``T``: the jaw transform of the scan as given."""
    tree = cKDTree(np.vstack([t.V for t in cbct_j.values()]))
    given = _surface_fit(scan_j, tree, T)
    out: dict = {"checked": True, "possibly_mirrored": False, "crown_fit_mean_mm": round(given, 3)}
    mirror = mirrored_scan(scan_j)
    Tm, info0, _ = _register_jaw(mirror, cbct_j, P, np.random.default_rng(seed))
    if Tm is None:
        out["mirrored_copy"] = info0.get("why")      # its numbers give no consistent start: the scan stands
        return out
    copy = _surface_fit(mirror, tree, Tm)
    out.update(mirrored_copy_crown_fit_mean_mm=round(copy, 3), possibly_mirrored=bool(copy <= given))
    return out


def fuse_jaw(scan: dict, cbct: dict[int, CbctTooth], jaw: str, per_tooth: bool = True,
             seed: int = 0, params: Params | None = None) -> dict:
    P = params or load_params()
    flag_fit = P["fusion_crown_fit_flag_mm"]
    flag_move = P["fusion_moved_flag"]
    vote = P["fusion_numbering_vote"]
    rng = np.random.default_rng(seed)
    scan_j = {f: v for f, v in scan.items() if L.jaw_of(f) == jaw}
    cbct_j = {f: v for f, v in cbct.items() if L.jaw_of(f) == jaw}
    out: dict = {"jaw": jaw, "scan_teeth": sorted(scan_j), "cbct_teeth": sorted(cbct_j)}
    if not scan_j or not cbct_j:
        out["error"] = "no teeth of this jaw in the scan or in the CBCT"
        return out
    T, info0, info = _register_jaw(scan_j, cbct_j, P, rng)
    out["initial"] = info0
    if T is None:
        out["error"] = info0.get("why")
        return out
    out["transform_scan_to_cbct"] = T.round(6).tolist()
    out["icp"] = {k: (round(v, 3) if isinstance(v, float) else v) for k, v in info.items()}
    # per-tooth residual and per-tooth refinement
    teeth = {}
    for f, (V, F) in scan_j.items():
        entry: dict = {}
        N = _vertex_normals(V, F)
        Ps = apply(T, V)
        if f in cbct_j:
            ct = cbct_j[f]
            tr = cKDTree(ct.V)
            d, _ = tr.query(Ps)
            entry["residual_median_mm"] = round(float(np.median(d)), 3)
            entry["residual_p95_mm"] = round(float(np.percentile(d, 95)), 3)
            if per_tooth:
                v, n = _subsample(V, N, SCAN_POINTS_TOOTH, rng)
                Tt, it = icp_point_to_plane(v, n, ct.V, ct.N, T, max_dist=ICP_FINE_MM, keep=ICP_KEEP_FINE, tree=tr)
                dT = Tt @ inverse(T)
                # motion of the tooth between CBCT and scan, measured at its crown centre
                c = apply(T, V.mean(0)[None])[0]
                entry["tooth_transform_scan_to_cbct"] = Tt.round(6).tolist()
                entry["moved_mm"] = round(float(np.linalg.norm(apply(dT, c[None])[0] - c)), 2)
                entry["rotated_deg"] = round(rotation_deg(dT), 2)
                entry["residual_after_tooth_icp_mm"] = round(it["median_mm"], 3)
            flags = []
            if entry["residual_median_mm"] > flag_fit:
                flags.append(f"crown fit {entry['residual_median_mm']} mm > {flag_fit} mm")
            if entry.get("moved_mm", 0) > flag_move["moved_mm"] or entry.get("rotated_deg", 0) > flag_move["rotated_deg"]:
                flags.append("tooth position differs between CBCT and scan")
            entry["flags"] = flags
        # numbering from the scan: which CBCT tooth does this crown sit on?
        votes = {}
        tr_all = {g: cKDTree(t.V) for g, t in cbct_j.items()}
        for g, trg in tr_all.items():
            d, _ = trg.query(Ps[:: max(1, len(Ps) // VOTE_POINTS)])
            votes[g] = float(np.mean(d < vote["distance_mm"]))
        g_best = max(votes, key=votes.get) if votes else None
        entry["cbct_tooth"] = g_best if g_best is not None and votes[g_best] > vote["min_fraction"] else None
        entry["numbering_agrees"] = entry["cbct_tooth"] == f
        teeth[f] = entry
    out["teeth"] = teeth
    out["numbering_disagreements"] = [
        {"scan": f, "cbct": e["cbct_tooth"]} for f, e in teeth.items()
        if e.get("cbct_tooth") is not None and e["cbct_tooth"] != f]
    good = [e["residual_median_mm"] for e in teeth.values() if "residual_median_mm" in e]
    out["crown_fit_median_mm"] = round(float(np.median(good)), 3) if good else None
    out["crown_fit_p95_mm"] = round(float(np.percentile(
        [e["residual_p95_mm"] for e in teeth.values() if "residual_p95_mm" in e], 95)), 3) if good else None
    out["handedness"] = handedness(scan_j, cbct_j, T, P, seed=seed)
    return out


class RenumberingError(ValueError):
    """A renumbering from the scan that is not applied: not confirmed as proposed, or merging teeth (R-FUS-01)."""


def proposed_renumbering(fusion: dict) -> dict[int, int]:
    """``{CBCT number: scan number}`` of every CBCT tooth whose scan crown carries another number - a proposal only
    (R-FUS-01: a number changes only when a doctor confirms it)."""
    return {int(d["cbct"]): int(d["scan"]) for jaw in ("upper", "lower")
            for d in (fusion.get(jaw) or {}).get("numbering_disagreements", [])}


def renumbering_problems(values, mapping: dict[int, int], fusion: dict | None = None) -> list[dict]:
    """Why ``mapping`` ``{old: new}`` cannot be applied to a label map holding ``values`` (:func:`problem_text` reads
    them): ``not_in_map`` (a number that is no tooth of the map), ``not_a_tooth`` (no tooth number), ``other_jaw``,
    ``merge`` (two teeth would end with one number - a change that merges teeth, dental-ct audit of 17.11.2026, P1-01),
    and ``shared`` (two scan crowns sit on the CBCT number to change: the label holds two teeth, and the change would
    move both).  A jaw whose scan may be mirrored (P1-03) is no problem here: a mirrored scan with mirrored numbering
    agrees with the CBCT numbers, and the flag stands on a symmetric arch whatever the scan - the doctor who confirms a
    change has checked the scan's numbers; the flag limits the jaw's teeth in the scan frame and the report says it."""
    present = sorted({int(v) for v in values if L.is_tooth(int(v))})
    out: list[dict] = []
    for old, new in sorted(mapping.items()):
        if old not in present:
            out.append({"kind": "not_in_map", "tooth": old})
        if not L.is_tooth(new):
            out.append({"kind": "not_a_tooth", "tooth": new})
        elif L.is_tooth(old) and L.jaw_of(old) != L.jaw_of(new):
            out.append({"kind": "other_jaw", "from": old, "to": new})
    ends: dict[int, list[int]] = {}
    for v in present:
        ends.setdefault(mapping.get(v, v), []).append(v)
    for to, src in sorted(ends.items()):
        if len(src) > 1:  # numeric: two teeth
            out.append({"kind": "merge", "teeth": src, "to": to})
    claims: dict[int, list[int]] = {}
    for jaw in ("upper", "lower"):
        for f, e in (((fusion or {}).get(jaw) or {}).get("teeth") or {}).items():
            if e.get("cbct_tooth") is not None:
                claims.setdefault(int(e["cbct_tooth"]), []).append(int(f))
    for old in sorted(mapping):
        if len(claims.get(old, [])) > 1:  # numeric: two scan crowns
            # two scan crowns sit on one CBCT number: the label holds two teeth, and a change moves both
            out.append({"kind": "shared", "tooth": old, "scan": sorted(claims[old])})
    return out


def problem_text(p: dict, lang: str = "en") -> str:
    """A renumbering problem of :func:`renumbering_problems` in words."""
    k = p.get("kind")
    if lang == "uk":
        jaw = {"upper": "верхньої", "lower": "нижньої"}.get(p.get("jaw"), "")
        return {"not_in_map": lambda: f"зуба {p.get('tooth')} у розмітці КПКТ немає",
                "not_a_tooth": lambda: f"{p.get('tooth')} — не номер зуба",
                "other_jaw": lambda: f"{p.get('from')} → {p.get('to')} переносить зуб на іншу щелепу",
                "merge": lambda: "зуби " + " і ".join(str(t) for t in p.get("teeth", [])) +
                                 f" стали б одним зубом {p.get('to')}",
                "shared": lambda: f"на зуб {p.get('tooth')} КПКТ лягають коронки скану "
                                  + " і ".join(str(t) for t in p.get("scan", [])) + " — під одним номером два зуби",
                "mirrored": lambda: f"скан {jaw} щелепи може бути дзеркальним — його номери не підстава для зміни",
                }.get(k, lambda: str(k))()
    return {"not_in_map": lambda: f"{p.get('tooth')} is not a tooth of the CBCT map",
            "not_a_tooth": lambda: f"{p.get('tooth')} is not a tooth number",
            "other_jaw": lambda: f"{p.get('from')} -> {p.get('to')} moves a tooth to the other jaw",
            "merge": lambda: "teeth " + " and ".join(str(t) for t in p.get("teeth", [])) +
                             f" would all become {p.get('to')}: the change would merge two teeth into one",
            "shared": lambda: f"scan crowns {' and '.join(str(t) for t in p.get('scan', []))} both sit on CBCT tooth "
                              f"{p.get('tooth')}: the label holds two teeth and a change would move both",
            "mirrored": lambda: f"the {p.get('jaw')} scan may be mirrored: its numbers are no ground for a change",
            }.get(k, lambda: str(k))()


def numbering_proposal(labels: sitk.Image, fusion: dict) -> dict:
    """The scan's proposal for the CBCT numbers and why it could not be applied as it stands."""
    mapping = proposed_renumbering(fusion)
    values = np.unique(sitk.GetArrayFromImage(labels))
    return {"changes": [[o, n] for o, n in sorted(mapping.items())],
            "problems": renumbering_problems(values, mapping, fusion) if mapping else []}


def renumber_from_scan(labels: sitk.Image, fusion: dict, confirmed: dict[int, int]) -> tuple[sitk.Image, list]:
    """Relabel CBCT teeth with the scan's FDI numbers - only by the changes a doctor confirmed (R-FUS-01, R-REV-04),
    each of them one the scan proposes, and none that merges two teeth or comes from a scan that may be mirrored
    (dental-ct audit of 17.11.2026, P1-01).  Raises :class:`RenumberingError` otherwise; the pulp follows its tooth."""
    if not confirmed:
        raise RenumberingError("no confirmed change")
    proposal = proposed_renumbering(fusion)
    stray = sorted((o, n) for o, n in confirmed.items() if proposal.get(o) != n)
    if stray:
        raise RenumberingError("not what the scan proposes now: " + ", ".join(f"{o} -> {n}" for o, n in stray) +
                               " (the scan proposes " + (", ".join(f"{o} -> {n}" for o, n in sorted(proposal.items()))
                                                         or "no change") + ")")
    arr = sitk.GetArrayFromImage(labels)
    problems = renumbering_problems(np.unique(arr), confirmed, fusion)
    if problems:
        raise RenumberingError("; ".join(problem_text(q) for q in problems))
    img = sitk.GetImageFromArray(L.renumber_teeth(arr, confirmed))
    img.CopyInformation(labels)
    return img, [[o, n] for o, n in sorted(confirmed.items())]


# ----------------------------------------------------------------------------------------------
# Export for the planner (scan frame)
# ----------------------------------------------------------------------------------------------

POINT_KEYS = ("center_of_resistance", "crown_tip", "cej", "crest")


def export_scan_frame(fusion: dict, cbct: dict[int, CbctTooth], scan: dict, analysis: dict,
                      out_dir, file_stem: str, params: Params | None = None) -> dict:
    """Planner file in the SCAN frame and per-tooth STL.  Every value comes from the CBCT planner export of
    the analysis, so it carries the same statuses: the envelope is null until approved and reviewed
    (R-MIG-01), lengths from an estimated CEJ are null (R-MIG-02), and a crown/root boundary not taken from
    a CEJ found on the enamel is marked ``boundary_estimated`` in the file and in the STL header (R-FUS-02)."""
    from .analysis.pipeline import planner_export, to_json

    P = params or load_params()
    base = to_json(planner_export(analysis))
    ruo = " RUO" if base.get("research_use_only") else ""
    out_dir = Path(out_dir)
    teeth_out = {}
    withheld = {k.split(".", 1)[1] for k in (base.get("not_assessed") or {}) if k.startswith("teeth.")}
    for jaw in ("upper", "lower"):
        fj = fusion.get(jaw) or {}
        if "transform_scan_to_cbct" not in fj:
            continue
        mirrored = bool((fj.get("handedness") or {}).get("possibly_mirrored"))
        Tj = np.array(fj["transform_scan_to_cbct"])
        for f, entry in fj.get("teeth", {}).items():
            f = int(f)
            if f not in cbct or str(f) in withheld:      # a number that may be a primary tooth's: not exported
                continue
            Tt = np.array(entry.get("tooth_transform_scan_to_cbct", Tj))
            Ti = inverse(Tt)
            ct = cbct[f]
            h = (ct.V - ct.apex) @ ct.axis
            keep_v = h <= ct.cej_h + P["fusion_root_above_cej_mm"]
            Fk = ct.F[keep_v[ct.F].all(1)]
            used = np.unique(Fk)
            remap = -np.ones(len(ct.V), dtype=np.int64)
            remap[used] = np.arange(len(used))
            root_V = apply(Ti, ct.V[used])
            note = " boundary_estimated" if ct.boundary_estimated else ""
            save_stl(out_dir / f"{file_stem}_{f}_root.stl", root_V, remap[Fk],
                     header=f"dentalct root {f} scan frame{note}{ruo}")
            save_stl(out_dir / f"{file_stem}_{f}_tooth_cbct.stl", apply(Ti, ct.V), ct.F,
                     header=f"dentalct tooth {f} from CBCT, scan frame{ruo}")
            if f in scan:
                save_stl(out_dir / f"{file_stem}_{f}_crown.stl", *scan[f], header=f"scan crown {f}{ruo}")
            files = {"root": f"{file_stem}_{f}_root.stl", "tooth_cbct": f"{file_stem}_{f}_tooth_cbct.stl",
                     "crown": f"{file_stem}_{f}_crown.stl" if f in scan else None}
            hashes = {k: PV.file_digest(out_dir / v) for k, v in files.items() if v}
            t = base["teeth"].get(str(f)) or {}
            item = {"transform_cbct_to_scan": Ti.round(6).tolist(),
                    "axis": apply_dir(Ti, ct.axis).round(4).tolist(),
                    "apex": apply(Ti, ct.apex[None])[0].round(3).tolist(),
                    "files": {**files, "sha256": hashes,
                              "root_boundary": "estimated" if ct.boundary_estimated else "cej_enamel"},
                    "boundary_estimated": ct.boundary_estimated, "cej_method": ct.cej_method,
                    "cej_status": t.get("cej_status")}
            for key in POINT_KEYS:
                if t.get(key):
                    item[key] = apply(Ti, np.array(t[key])[None])[0].round(3).tolist()
            if t.get("apices"):
                item["apices"] = [apply(Ti, np.array(p)[None])[0].round(3).tolist() for p in t["apices"]]
            for key in ("root_length_mm", "n_roots", "envelope_mm"):
                item[key] = t.get(key)
            na = dict(t.get("not_assessed") or {})
            lim = dict(t.get("limited") or {})
            if ct.boundary_estimated:
                lim["root_boundary"] = ["cej_not_found"]
            # the protective QA flags of the registration limit the tooth's geometry in the scan frame
            qa = []
            if any(x.startswith("crown fit") for x in entry.get("flags", [])):
                qa += ["low_confidence", *P.pending("fusion_crown_fit_flag_mm")]
            if "tooth position differs between CBCT and scan" in entry.get("flags", []):
                qa += ["low_confidence", *P.pending("fusion_moved_flag")]
            if mirrored:      # the jaw's scan may be mirrored: its crowns may sit on the other side's roots (P1-03)
                qa += ["possibly_mirrored"]
            if qa:
                lim["registration"] = sorted(set(qa))
            if na:
                item["not_assessed"] = na
            if lim:
                item["limited"] = lim
            item["qa_flags"] = entry.get("flags", [])
            teeth_out[str(f)] = item
    planner = {"coordinate_system": "intra-oral scan (as exported), millimetres", "teeth": teeth_out,
               **({"not_assessed": base["not_assessed"]} if base.get("not_assessed") else {}),
               "review": base.get("review"),
               "note": "roots, apices and centres of resistance come from the CBCT and follow the "
                       "per-tooth registration of each crown"}
    head = {k: base.get(k) for k in ("schema_version", "study_id", "patient_pseudo_id", "case_id", "study_kind")}
    planner = {**head, **planner, "provenance": with_scans(base.get("provenance"), fusion.get("scan_inputs"))}
    planner["schema_version"] = PV.SCHEMA["planner_scan_frame"]
    if base.get("research_use_only"):
        planner["research_use_only"] = base["research_use_only"]
    PV.require(planner, "planner export (scan frame)")
    write_json(out_dir / f"{file_stem}_planner_scan_frame.json", planner)
    return planner


def with_scans(provenance: dict | None, scan_inputs) -> dict | None:
    """A copy of ``provenance`` whose inputs name the intra-oral scans the fusion read (sha256 of the files and of the
    dental-seg documents, their schema, status, tags and producer; warning codes) - which scan the roots were joined
    to (dental-ct audit of 17.11.2026, P1-02).  The analysis' own provenance is left as it is."""
    if provenance is None:
        return None
    out = dict(provenance)
    out["inputs"] = {**(provenance.get("inputs") or {}), "intraoral_scans": list(scan_inputs or [])}
    return out


SCAN_WARNINGS = {
    "no_document": "no dental-seg document next to it: its status, tags and units are not checked",
    "status:auto": "status auto: dental-seg's numbering that nobody reviewed",
    "status:draft": "status draft: dental-seg's numbering that nobody reviewed",
    "status_unknown": "its document states no known status",
    "orientation_uncertain": "dental-seg could not settle its orientation: its numbering may be mirrored",
}


def fuse(labels: sitk.Image, scan_paths: list, out_dir, case_id: str, analysis: dict | None = None,
         per_tooth: bool = True, log=print, params: Params | None = None, export_planner: bool = True,
         dentition: dict | None = None, orientation: dict | None = None) -> dict:
    """Register the scan crowns to the CBCT per jaw and check the numbering.  ``case_id`` is the file stem of
    the study's outputs.  With ``analysis`` the planner file in the scan frame and the STL are written too;
    without it (the first pass that only takes the numbering from the scan) there is no planner export: its
    crown/root boundaries and statuses come from the analysis.  ``dentition`` / ``orientation``: the study's
    ``qa`` records for the pass without the analysis - required: the dentition needs the age and the orientation
    the device and the confirmation, so the caller passes both (the CLI does); a missing one blocks (fail-safe,
    S6)."""
    from .analysis.pipeline import is_blocked
    from .qa import dentition as DQ
    from .qa import orientation as OQ

    P = params or load_params()
    # rule 3.6 (R-FUS-06): a primary, mixed or undetermined dentition - nothing is fused or exported; the planner
    # file of the analysis carries the status.  Without the analysis the check runs on the label map itself.
    if analysis is not None:
        dent = (analysis.get("qa") or {}).get("dentition")
    else:
        dent = dentition                      # None: not checked - DQ.blocked(None) is a block
    unsided = analysis is None and OQ.unconfirmed(orientation)
    if (analysis is not None and is_blocked(analysis)) or DQ.blocked(dent) or unsided:
        log("[fusion] rule 3.6 or an unconfirmed orientation: the numbering is blocked - no registration, no files")
        why = list(((analysis or {}).get("blocked") or {}).get("reasons") or [])
        if not why:
            why = (list((dent or {}).get("reasons") or ["mixed_dentition"]) if DQ.blocked(dent) else []) + \
                (["orientation_unconfirmed"] if unsided or (analysis is not None and OQ.unconfirmed(
                    (analysis.get("qa") or {}).get("orientation"))) else [])
        return {"blocked": {"rule": "3.6", "reasons": why}, "planner": None}
    scan: dict[int, tuple] = {}
    scan_inputs = []
    for i, p in enumerate(scan_paths, 1):
        entry, problems = scan_input(p)
        if problems:      # by its place on the command line: a scan's name may carry the patient's card number
            raise ScanInputError(f"scan {i} of {len(scan_paths)}: " + "; ".join(problems))
        for w in entry["warnings"]:
            log(f"[fusion] scan {i}: {SCAN_WARNINGS.get(w, w)}")
        scan_inputs.append(entry)
        scan.update(load_scan_crowns(p))
    if not scan:
        raise ValueError("no numbered scan crowns found (expected aligner-seg 'crowns' output)")
    cbct = cbct_teeth(labels, analysis, params=P)
    result = {"scan_teeth": sorted(scan), "cbct_teeth": sorted(cbct),
              "boundary_estimated": sorted(f for f, t in cbct.items() if t.boundary_estimated),
              "scan_inputs": scan_inputs}
    for jaw in ("upper", "lower"):
        if not any(L.jaw_of(f) == jaw for f in scan):
            continue
        r = fuse_jaw(scan, cbct, jaw, per_tooth=per_tooth, params=P)
        result[jaw] = r
        if "error" in r:
            log(f"[fusion] {jaw}: {r['error']}")
        else:
            log(f"[fusion] {jaw}: {len(r['teeth'])} crowns, fit median {r['crown_fit_median_mm']} mm, "
                f"p95 {r['crown_fit_p95_mm']} mm; numbering disagreements: "
                f"{r['numbering_disagreements'] or 'none'}")
            if r["handedness"].get("possibly_mirrored"):
                log(f"[fusion] {jaw}: the scan reflected left-right, its numbers moved to the other side, fits as well "
                    f"as the scan as given ({r['handedness'].get('mirrored_copy_crown_fit_mean_mm')} vs "
                    f"{r['handedness'].get('crown_fit_mean_mm')} mm): the scan may be mirrored - its teeth are "
                    "limited and its numbers change nothing (check the scan's export)")
    result["numbering_proposal"] = numbering_proposal(labels, result)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    result["planner"] = None
    if analysis is not None:
        if export_planner:
            result["planner"] = export_scan_frame(result, cbct, scan, analysis, out_dir, case_id, params=P)
        head = {k: analysis.get(k) for k in ("study_id", "patient_pseudo_id", "case_id", "study_kind")}
        if analysis.get("research_use_only"):
            head["research_use_only"] = analysis["research_use_only"]
        doc = {"schema_version": PV.SCHEMA["fusion"], **head,
               **{k: v for k, v in result.items() if k != "planner"},
               "provenance": with_scans(analysis.get("provenance"), scan_inputs)}
        withheld = sorted(((analysis.get("qa") or {}).get("dentition") or {}).get("segments") or {})
        if withheld:
            # the registration used every crown; these quadrants' numbers are not assessed (an adult with a sign):
            # marked here as in segmentation.json, and left out of the scan-frame export (m-7)
            doc["numbering_not_assessed"] = withheld
    else:
        doc = {"schema_version": PV.SCHEMA["fusion"], "case_id": case_id,
               **{k: v for k, v in result.items() if k != "planner"},
               "provenance": {"software": {"name": "dental-ct", "version": PV.software_version()},
                              "inputs": {"labels_sha256": PV.image_digest(labels),
                                         "intraoral_scans": scan_inputs},
                              "configs": {"thresholds.yaml": P.sha256}, "parameters": P.snapshot(),
                              "note": "numbering pass without the analysis: no planner export"}}
    write_json(out_dir / f"{case_id}_fusion.json", doc)
    return result
