"""Fusion of the CBCT with intra-oral scans segmented by aligner-seg.

Per jaw:
1. correspondences by FDI number: centre of each scan crown <-> centre of the crown part of the same
   CBCT tooth; RANSAC over triplets tolerates a few mis-numbered teeth (>= 3 shared teeth needed);
2. trimmed point-to-plane ICP of all scan crowns of the jaw against the CBCT crown surfaces;
3. per tooth: residual distance scan crown -> CBCT surface (QA: > 0.3 mm is flagged), and a per-tooth
   ICP from the jaw transform - when teeth moved between the CBCT and the scan (aligner treatment),
   each root follows its own crown;
4. numbering: the scan's FDI number of every CBCT tooth (disagreements are reported; the CBCT map can
   be renumbered from the scan);
5. output in the SCAN frame for the planner: CBCT root surface, scan crown, axis, apex, centre of
   resistance and bone envelope of every tooth.

Transforms map scan coordinates (mm) to CBCT LPS coordinates: p_cbct = R @ p_scan + t.
"""

from __future__ import annotations

import itertools
import re
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import SimpleITK as sitk
from scipy.spatial import cKDTree

from . import labels as L
from .io import load_mesh, save_stl, write_json

QA_MM = 0.3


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
                       T0: np.ndarray, iters: int = 40, max_dist: float = 2.0, keep: float = 0.85,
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
            ok &= (nP * tgt_n[idx]).sum(1) > 0.3
        if ok.sum() < 20:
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
        max_dist = max(0.5, min(max_dist, 4 * float(np.median(d[ok])) + 0.3))
    P = apply(T, src)
    d, _ = tree.query(P)
    info.update(median_mm=float(np.median(d)), p95_mm=float(np.percentile(d, 95)),
                inlier_frac=float(np.mean(d < 0.5)))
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
        for f in sorted(crowns_dir.glob("*.stl")):
            m = _FDI_STL.search(f.stem)
            if not m:
                continue
            fdi = int(m.group("fdi"))
            if not L.is_tooth(fdi):
                continue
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
    import json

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
        sel = (flab == fdi).sum(1) >= 2
        Fs = F[sel]
        used = np.unique(Fs)
        remap = -np.ones(len(V), dtype=np.int64)
        remap[used] = np.arange(len(used))
        out[int(fdi)] = (V[used], remap[Fs])
    return out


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


def cbct_teeth(labels: sitk.Image, analysis: dict | None = None) -> dict[int, CbctTooth]:
    from .mesh import mask_to_mesh

    arr = L.to_v1(sitk.GetArrayFromImage(labels))      # pulp is part of the tooth
    crowns = _crowns_by_tooth(arr)
    out = {}
    for fdi in [int(v) for v in np.unique(arr) if L.is_tooth(v)]:
        m = arr == fdi
        if fdi in crowns:
            m = m | crowns[fdi]
        res = mask_to_mesh(m, labels, smooth_sigma_vox=0.6, taubin_iters=10, target_faces=12000)
        if res is None:
            continue
        V, F = res
        N = _vertex_normals(V, F)
        t = (analysis or {}).get("teeth", {}).get(fdi) or (analysis or {}).get("teeth", {}).get(str(fdi))
        if t and t.get("axis"):
            axis, apex = np.array(t["axis"]), np.array(t["apex"])
            cej_h = float(t.get("_cej_t") or (t.get("cej") or {}).get("height_mm") or 0.6 * t["length_mm"])
        else:
            c = V.mean(0)
            w, vec = np.linalg.eigh(np.cov((V - c).T))
            axis = vec[:, -1]
            occl = np.array([0, 0, -1.0]) if L.jaw_of(fdi) == "upper" else np.array([0, 0, 1.0])
            if axis @ occl < 0:
                axis = -axis
            h = (V - c) @ axis
            apex = c + axis * h.min()
            cej_h = 0.6 * float(h.max() - h.min())
        h = (V - apex) @ axis
        crown_sel = h >= cej_h + 0.5
        out[fdi] = CbctTooth(fdi, V, F, N, crown_sel, axis, apex, cej_h)
    return out


# ----------------------------------------------------------------------------------------------
# Registration
# ----------------------------------------------------------------------------------------------

def initial_by_fdi(scan: dict, cbct: dict[int, CbctTooth], inlier_mm: float = 2.5):
    common = sorted(set(scan) & set(cbct))
    if len(common) < 3:
        return None, {"common_teeth": common, "why": "fewer than 3 teeth numbered in both"}
    src = np.array([scan[f][0].mean(0) for f in common])
    dst = np.array([cbct[f].V[cbct[f].crown_sel].mean(0) if cbct[f].crown_sel.any() else
                    cbct[f].V.mean(0) for f in common])
    best = None
    triplets = list(itertools.combinations(range(len(common)), 3))
    if len(triplets) > 3000:
        rng = np.random.default_rng(0)
        triplets = [triplets[i] for i in rng.choice(len(triplets), 3000, replace=False)]
    for tri in triplets:
        tri = list(tri)
        if np.linalg.matrix_rank(src[tri] - src[tri].mean(0), tol=1.0) < 2:
            continue
        T = kabsch(src[tri], dst[tri])
        res = np.linalg.norm(apply(T, src) - dst, axis=1)
        inl = res < inlier_mm
        score = (inl.sum(), -res[inl].sum())
        if best is None or score > best[0]:
            best = (score, inl)
    if best is None or best[1].sum() < 3:
        return None, {"common_teeth": common, "why": "no consistent set of 3 teeth"}
    inl = best[1]
    T = kabsch(src[inl], dst[inl])
    res = np.linalg.norm(apply(T, src) - dst, axis=1)
    return T, {"common_teeth": common, "inliers": [f for f, i in zip(common, inl) if i],
               "outliers": [f for f, i in zip(common, inl) if not i],
               "centroid_rms_mm": round(float(np.sqrt(np.mean(res[inl] ** 2))), 2)}


def fuse_jaw(scan: dict, cbct: dict[int, CbctTooth], jaw: str, per_tooth: bool = True,
             seed: int = 0) -> dict:
    rng = np.random.default_rng(seed)
    scan_j = {f: v for f, v in scan.items() if L.jaw_of(f) == jaw}
    cbct_j = {f: v for f, v in cbct.items() if L.jaw_of(f) == jaw}
    out: dict = {"jaw": jaw, "scan_teeth": sorted(scan_j), "cbct_teeth": sorted(cbct_j)}
    if not scan_j or not cbct_j:
        out["error"] = "no teeth of this jaw in the scan or in the CBCT"
        return out
    T0, info0 = initial_by_fdi(scan_j, cbct_j)
    out["initial"] = info0
    if T0 is None:
        out["error"] = info0.get("why")
        return out
    # source: scan crowns; target: CBCT surfaces of the jaw (crown parts first)
    src, src_n = [], []
    for f, (V, F) in scan_j.items():
        N = _vertex_normals(V, F)
        v, n = _subsample(V, N, 2500, rng)
        src.append(v)
        src_n.append(n)
    src, src_n = np.vstack(src), np.vstack(src_n)
    tgt = np.vstack([t.V[t.crown_sel] if t.crown_sel.sum() > 50 else t.V for t in cbct_j.values()])
    tgt_n = np.vstack([t.N[t.crown_sel] if t.crown_sel.sum() > 50 else t.N for t in cbct_j.values()])
    tree = cKDTree(tgt)
    T, info = icp_point_to_plane(src, src_n, tgt, tgt_n, T0, max_dist=3.0, tree=tree)
    T, info = icp_point_to_plane(src, src_n, tgt, tgt_n, T, max_dist=1.0, keep=0.9, tree=tree)
    out["transform_scan_to_cbct"] = T.round(6).tolist()
    out["icp"] = {k: (round(v, 3) if isinstance(v, float) else v) for k, v in info.items()}
    # per-tooth residual and per-tooth refinement
    teeth = {}
    for f, (V, F) in scan_j.items():
        entry: dict = {}
        N = _vertex_normals(V, F)
        P = apply(T, V)
        if f in cbct_j:
            ct = cbct_j[f]
            tr = cKDTree(ct.V)
            d, _ = tr.query(P)
            entry["residual_median_mm"] = round(float(np.median(d)), 3)
            entry["residual_p95_mm"] = round(float(np.percentile(d, 95)), 3)
            if per_tooth:
                v, n = _subsample(V, N, 3000, rng)
                Tt, it = icp_point_to_plane(v, n, ct.V, ct.N, T, max_dist=1.0, keep=0.9, tree=tr)
                dT = Tt @ inverse(T)
                # motion of the tooth between CBCT and scan, measured at its crown centre
                c = apply(T, V.mean(0)[None])[0]
                entry["tooth_transform_scan_to_cbct"] = Tt.round(6).tolist()
                entry["moved_mm"] = round(float(np.linalg.norm(apply(dT, c[None])[0] - c)), 2)
                entry["rotated_deg"] = round(rotation_deg(dT), 2)
                entry["residual_after_tooth_icp_mm"] = round(it["median_mm"], 3)
            flags = []
            if entry["residual_median_mm"] > QA_MM:
                flags.append(f"crown fit {entry['residual_median_mm']} mm > {QA_MM} mm")
            if entry.get("moved_mm", 0) > 0.5 or entry.get("rotated_deg", 0) > 2.0:
                flags.append("tooth position differs between CBCT and scan")
            entry["flags"] = flags
        # numbering from the scan: which CBCT tooth does this crown sit on?
        votes = {}
        tr_all = {g: cKDTree(t.V) for g, t in cbct_j.items()}
        for g, trg in tr_all.items():
            d, _ = trg.query(P[:: max(1, len(P) // 400)])
            votes[g] = float(np.mean(d < 0.6))
        g_best = max(votes, key=votes.get) if votes else None
        entry["cbct_tooth"] = g_best if g_best is not None and votes[g_best] > 0.3 else None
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
    return out


def renumber_from_scan(labels: sitk.Image, fusion: dict) -> tuple[sitk.Image, list]:
    """Relabel CBCT teeth with the scan's FDI numbers where they disagree."""
    arr = sitk.GetArrayFromImage(labels)
    changes = []
    for jaw in ("upper", "lower"):
        for d in (fusion.get(jaw) or {}).get("numbering_disagreements", []):
            changes.append([d["cbct"], d["scan"]])
    out = L.renumber_teeth(arr, dict(changes)) if changes else arr.copy()   # pulp follows its tooth
    img = sitk.GetImageFromArray(out)
    img.CopyInformation(labels)
    return img, changes


# ----------------------------------------------------------------------------------------------
# Export for the planner (scan frame)
# ----------------------------------------------------------------------------------------------

def export_scan_frame(fusion: dict, cbct: dict[int, CbctTooth], scan: dict, analysis: dict | None,
                      out_dir, case_id: str) -> dict:
    out_dir = Path(out_dir)
    teeth_out = {}
    for jaw in ("upper", "lower"):
        fj = fusion.get(jaw) or {}
        if "transform_scan_to_cbct" not in fj:
            continue
        Tj = np.array(fj["transform_scan_to_cbct"])
        for f, entry in fj.get("teeth", {}).items():
            f = int(f)
            if f not in cbct:
                continue
            Tt = np.array(entry.get("tooth_transform_scan_to_cbct", Tj))
            Ti = inverse(Tt)
            ct = cbct[f]
            h = (ct.V - ct.apex) @ ct.axis
            keep_v = h <= ct.cej_h + 1.0
            Fk = ct.F[keep_v[ct.F].all(1)]
            used = np.unique(Fk)
            remap = -np.ones(len(ct.V), dtype=np.int64)
            remap[used] = np.arange(len(used))
            root_V = apply(Ti, ct.V[used])
            save_stl(out_dir / f"{case_id}_{f}_root.stl", root_V, remap[Fk],
                     header=f"dentalct root {f} scan frame")
            save_stl(out_dir / f"{case_id}_{f}_tooth_cbct.stl", apply(Ti, ct.V), ct.F,
                     header=f"dentalct tooth {f} from CBCT, scan frame")
            if f in scan:
                save_stl(out_dir / f"{case_id}_{f}_crown.stl", *scan[f], header=f"scan crown {f}")
            t = ((analysis or {}).get("teeth", {}) or {}).get(f) or {}
            item = {"transform_cbct_to_scan": Ti.round(6).tolist(),
                    "axis": apply_dir(Ti, ct.axis).round(4).tolist(),
                    "apex": apply(Ti, ct.apex[None])[0].round(3).tolist(),
                    "files": {"root": f"{case_id}_{f}_root.stl",
                              "tooth_cbct": f"{case_id}_{f}_tooth_cbct.stl",
                              "crown": f"{case_id}_{f}_crown.stl" if f in scan else None}}
            for key in ("center_of_resistance", "crown_tip"):
                if t.get(key):
                    item[key] = apply(Ti, np.array(t[key])[None])[0].round(3).tolist()
            if t.get("apices"):
                item["apices"] = [apply(Ti, np.array(p)[None])[0].round(3).tolist() for p in t["apices"]]
            if (t.get("cej") or {}).get("point"):
                item["cej"] = apply(Ti, np.array(t["cej"]["point"])[None])[0].round(3).tolist()
            for key in ("root_length_mm", "n_roots"):
                if t.get(key) is not None:
                    item[key] = t[key]
            if t.get("bone", {}).get("envelope"):
                item["envelope_mm"] = t["bone"]["envelope"]
            item["qa_flags"] = entry.get("flags", [])
            teeth_out[str(f)] = item
    planner = {"coordinate_system": "intra-oral scan (as exported), millimetres",
               "case_id": case_id, "teeth": teeth_out,
               "note": "roots, apices and centres of resistance come from the CBCT and follow the "
                       "per-tooth registration of each crown"}
    write_json(out_dir / f"{case_id}_planner_scan_frame.json", planner)
    return planner


def fuse(labels: sitk.Image, scan_paths: list, out_dir, case_id: str, analysis: dict | None = None,
         per_tooth: bool = True, log=print) -> dict:
    scan: dict[int, tuple] = {}
    for p in scan_paths:
        scan.update(load_scan_crowns(p))
    if not scan:
        raise ValueError("no numbered scan crowns found (expected aligner-seg 'crowns' output)")
    cbct = cbct_teeth(labels, analysis)
    result = {"case_id": case_id, "scan_teeth": sorted(scan), "cbct_teeth": sorted(cbct)}
    for jaw in ("upper", "lower"):
        if not any(L.jaw_of(f) == jaw for f in scan):
            continue
        r = fuse_jaw(scan, cbct, jaw, per_tooth=per_tooth)
        result[jaw] = r
        if "error" in r:
            log(f"[fusion] {jaw}: {r['error']}")
        else:
            log(f"[fusion] {jaw}: {len(r['teeth'])} crowns, fit median {r['crown_fit_median_mm']} mm, "
                f"p95 {r['crown_fit_p95_mm']} mm; numbering disagreements: "
                f"{r['numbering_disagreements'] or 'none'}")
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    result["planner"] = export_scan_frame(result, cbct, scan, analysis, out_dir, case_id)
    write_json(out_dir / f"{case_id}_fusion.json", {k: v for k, v in result.items() if k != "planner"})
    return result
