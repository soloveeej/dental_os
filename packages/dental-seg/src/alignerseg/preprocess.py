"""Scan preparation shared by training and inference.

raw mesh -> clean -> canonical frame -> decimate -> (labels transferred by nearest neighbours)

The prepared scan is stored as ``<name>.npz`` with the decimated mesh in the canonical frame,
per-face class labels (see fdi.py) and the canonical transform.
"""

from __future__ import annotations

import csv
import json
import traceback
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from .canonical import CanonicalFrame, estimate_frame
from .fdi import IGNORE, NUM_CLASSES, fdi_to_class, normalize_jaw
from .geometry import barycenters, clean_mesh, vertex_to_face_labels
from .io import (UNREVIEWED_STATUSES, find_labeled_scans, jaw_from_name, label_status, load_mesh,
                 read_labels_json)


@dataclass
class PrepConfig:
    target_faces: int = 16000
    min_component_faces: int = 50
    min_component_frac: float = 0.001
    crown_frac: float = 0.35
    deciduous: str = "ignore"  # or "position"


def decimate(V: np.ndarray, F: np.ndarray, target_faces: int):
    if len(F) <= target_faces:
        return V.copy(), F.copy()
    import fast_simplification

    reduction = 1.0 - target_faces / len(F)
    Vd, Fd = fast_simplification.simplify(V.astype(np.float32), F.astype(np.int32),
                                          target_reduction=reduction, agg=7)
    return np.asarray(Vd, dtype=np.float64), np.asarray(Fd, dtype=np.int64)


def transfer_labels(src_points: np.ndarray, src_labels: np.ndarray, dst_points: np.ndarray,
                    k: int = 5, num_classes: int = NUM_CLASSES) -> np.ndarray:
    """Majority vote of the k nearest source points (labels >= -1)."""
    tree = cKDTree(src_points)
    k = min(k, len(src_points))
    _, idx = tree.query(dst_points, k=k)
    idx = idx.reshape(len(dst_points), -1)
    lab = src_labels[idx] + 1
    votes = np.zeros((len(dst_points), num_classes + 1), dtype=np.int32)
    rows = np.repeat(np.arange(len(dst_points)), idx.shape[1])
    np.add.at(votes, (rows, lab.ravel()), 1)
    return votes.argmax(1) - 1


def prepare_mesh(V: np.ndarray, F: np.ndarray, cfg: PrepConfig,
                 vertex_classes: np.ndarray | None = None,
                 face_classes: np.ndarray | None = None,
                 flip_occlusal: bool = False, flip_anterior: bool = False, x_shift_mm: float = 0.0):
    """Clean, orient and decimate one scan. ``x_shift_mm`` moves the canonical origin along the canonical x axis
    (dental-seg D-44: a second pass re-centred on the incisors); 0 keeps the estimated frame.

    Returns a dict with the decimated canonical mesh (``vertices``, ``faces``), per-face
    ``labels`` (classes, IGNORE where unknown, or None), the ``frame`` and bookkeeping.
    """
    Vc, Fc, vmap, fmap = clean_mesh(V, F, cfg.min_component_faces, cfg.min_component_frac)
    frame = estimate_frame(Vc, Fc, crown_frac=cfg.crown_frac, flip_occlusal=flip_occlusal,
                           flip_anterior=flip_anterior)
    if x_shift_mm:
        from .canonical import CanonicalFrame

        frame = CanonicalFrame(R=frame.R, center=frame.center + float(x_shift_mm) * frame.R[0],
                               quality=dict(frame.quality, x_shift_mm=float(x_shift_mm)))
    Vcan = frame.apply(Vc)
    Vd, Fd = decimate(Vcan, Fc, cfg.target_faces)
    labels = None
    if vertex_classes is not None or face_classes is not None:
        if face_classes is not None:
            src_face = np.asarray(face_classes, dtype=np.int64)[fmap]
        else:
            src_face = vertex_to_face_labels(Fc, np.asarray(vertex_classes, dtype=np.int64)[vmap])
        labels = transfer_labels(barycenters(Vcan, Fc), src_face, barycenters(Vd, Fd))
    return {
        "vertices": Vd.astype(np.float32),
        "faces": Fd.astype(np.int32),
        "labels": None if labels is None else labels.astype(np.int16),
        "frame": frame,
        "clean_vertex_map": vmap,
        "clean_face_map": fmap,
        "n_faces_raw": int(len(F)),
    }


def save_prepared(path, prep: dict, jaw: str, name: str, meta: dict | None = None) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    frame: CanonicalFrame = prep["frame"]
    arrays = {
        "vertices": prep["vertices"],
        "faces": prep["faces"],
        "R": frame.R.astype(np.float64),
        "center": frame.center.astype(np.float64),
        "jaw": np.array(jaw),
        "name": np.array(name),
        "meta": np.array(json.dumps({**(meta or {}), "quality": frame.quality})),
    }
    if prep["labels"] is not None:
        arrays["labels"] = prep["labels"]
    np.savez_compressed(path, **arrays)


def load_prepared(path) -> dict:
    d = np.load(path, allow_pickle=False)
    out = {k: d[k] for k in d.files}
    out["jaw"] = str(out["jaw"])
    out["name"] = str(out["name"])
    out["meta"] = json.loads(str(out["meta"]))
    return out


def _process_one(args):
    mesh_path, labels_path, out_dir, cfg_dict = args
    cfg = PrepConfig(**cfg_dict)
    name = Path(mesh_path).stem
    try:
        lab = read_labels_json(labels_path) if labels_path else None
        jaw = (lab or {}).get("jaw") or jaw_from_name(name)
        if jaw is None:
            raise ValueError("jaw unknown (put 'upper'/'lower' in the JSON or the file name)")
        jaw = normalize_jaw(jaw)
        mesh = load_mesh(mesh_path)
        vcls = fcls = None
        if lab is not None:
            if len(lab["labels"]) != len(mesh.vertices):
                raise ValueError(f"{len(lab['labels'])} labels for {len(mesh.vertices)} vertices")
            fl = lab.get("face_labels")
            if fl is not None and len(fl) == len(mesh.faces):
                # per-face ground truth (e.g. Poseidon3D) is used as is: no vertex round trip
                fcls = fdi_to_class(fl, jaw, deciduous=cfg.deciduous)
            else:
                vcls = fdi_to_class(lab["labels"], jaw, deciduous=cfg.deciduous)
        prep = prepare_mesh(mesh.vertices, mesh.faces, cfg, vertex_classes=vcls, face_classes=fcls)
        meta = {"mesh_path": str(mesh_path), "labels_path": str(labels_path or "")}
        save_prepared(Path(out_dir) / f"{name}.npz", prep, jaw, name, meta)
        q = prep["frame"].quality
        n_ign = int((prep["labels"] == IGNORE).sum()) if prep["labels"] is not None else 0
        return {"name": name, "jaw": jaw, "mesh_path": str(mesh_path),
                "labels_path": str(labels_path or ""), "n_faces_raw": prep["n_faces_raw"],
                "n_faces": int(len(prep["faces"])), "ignored_faces": n_ign,
                "arch_width": round(q["arch_width"], 1), "symmetry_mm": round(q["symmetry_mm"], 2),
                "warnings": "; ".join(q["warnings"]), "error": ""}
    except Exception as exc:  # keep going, report at the end
        return {"name": name, "error": f"{type(exc).__name__}: {exc}",
                "trace": traceback.format_exc(limit=3)}


def review_skip_reason(labels_path, include_unreviewed: bool = False) -> str:
    """Why a labels JSON must not be used for training ('' = use it): model pre-labels nobody
    reviewed (meta.status 'auto'), unfinished drafts, scans the technician deferred."""
    lab = read_labels_json(labels_path)
    status = label_status(lab)
    if status in UNREVIEWED_STATUSES and not include_unreviewed:
        return f"status '{status}' (not reviewed; --include-unreviewed to use it)"
    if "deferred" in lab.get("tags", []):
        return "tag 'deferred' (deciduous / supernumerary teeth: outside the MVP)"
    return ""


def preprocess_dataset(data_root, out_dir, cfg: PrepConfig, workers: int = 4,
                       unlabeled: bool = False, include_unreviewed: bool = False) -> list[dict]:
    """Prepare every scan under ``data_root``.

    Labeled data: mesh + same-stem JSON (Teeth3DS layout). Labels whose ``meta.status`` is
    'auto' (model pre-labels) or 'draft', and scans tagged 'deferred', are skipped unless
    ``include_unreviewed`` (the first two) and listed in ``skipped.csv``.
    ``unlabeled=True`` prepares every mesh file without labels (e.g. for auto-labeling).
    """
    data_root, out_dir = Path(data_root), Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    skipped = []
    if unlabeled:
        from .io import MESH_EXTS

        jobs = [(str(p), None, str(out_dir), asdict(cfg)) for p in sorted(data_root.rglob("*"))
                if p.suffix.lower() in MESH_EXTS]
    else:
        jobs = []
        for m, j in find_labeled_scans(data_root):
            why = review_skip_reason(j, include_unreviewed)
            if why:
                skipped.append({"name": Path(m).stem, "labels_path": str(j), "reason": why})
            else:
                jobs.append((str(m), str(j), str(out_dir), asdict(cfg)))
    if skipped:
        with open(out_dir / "skipped.csv", "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=["name", "labels_path", "reason"])
            w.writeheader()
            w.writerows(skipped)
    if not jobs:
        raise FileNotFoundError(f"no scans found under {data_root}" +
                                (f" ({len(skipped)} skipped, see skipped.csv)" if skipped else ""))
    if workers > 1:
        with ProcessPoolExecutor(workers) as ex:
            rows = list(ex.map(_process_one, jobs, chunksize=1))
    else:
        rows = [_process_one(j) for j in jobs]
    ok = [r for r in rows if not r.get("error")]
    bad = [r for r in rows if r.get("error")]
    with open(out_dir / "index.csv", "w", newline="") as fh:
        cols = ["name", "jaw", "mesh_path", "labels_path", "n_faces_raw", "n_faces",
                "ignored_faces", "arch_width", "symmetry_mm", "warnings"]
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(ok)
    if bad:
        with open(out_dir / "errors.csv", "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=["name", "error"], extrasaction="ignore")
            w.writeheader()
            w.writerows(bad)
    return rows


def read_index(processed_dir) -> list[dict]:
    with open(Path(processed_dir) / "index.csv", newline="") as fh:
        return list(csv.DictReader(fh))
