"""Segmentation metrics.

* ``miou`` / ``accuracy``: class-level overlap (any resolution, per vertex or per face).
* ``tooth_identification``: strict per-tooth check used for the MVP gate: a GT tooth counts as
  identified when the prediction with the SAME FDI label overlaps it with IoU >= 0.5.
* ``boundary_distance``: tooth/gingiva boundary error in mm (ASSD and HD95). This is the line
  the aligner trim line is built from.
* ``official_3dteethseg``: faithful re-implementation of the 3DTeethSeg'22 challenge metrics
  (TLA, TSA, TIR) so numbers can be compared with published results.
"""

from __future__ import annotations

import numpy as np
from scipy.optimize import linear_sum_assignment
from scipy.spatial import cKDTree
from scipy.spatial.distance import cdist

from .geometry import unique_edges


def confusion(gt: np.ndarray, pred: np.ndarray, n: int) -> np.ndarray:
    gt = np.asarray(gt, dtype=np.int64)
    pred = np.asarray(pred, dtype=np.int64)
    valid = (gt >= 0) & (pred >= 0)
    idx = gt[valid] * n + pred[valid]
    return np.bincount(idx, minlength=n * n).reshape(n, n)


def iou_per_class(gt, pred, n: int) -> np.ndarray:
    cm = confusion(gt, pred, n)
    tp = np.diag(cm).astype(np.float64)
    denom = cm.sum(0) + cm.sum(1) - tp
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(denom > 0, tp / denom, np.nan)


def miou(gt, pred, n: int = 17, include_background: bool = True) -> float:
    iou = iou_per_class(gt, pred, n)
    if not include_background:
        iou = iou[1:]
    return float(np.nanmean(iou)) if np.isfinite(iou).any() else float("nan")


def accuracy(gt, pred) -> float:
    gt = np.asarray(gt)
    valid = gt >= 0
    return float((gt[valid] == np.asarray(pred)[valid]).mean()) if valid.any() else float("nan")


def miou_fdi(gt_fdi, pred_fdi, include_gingiva: bool = True) -> float:
    """mIoU directly on FDI codes (classes present in GT or prediction)."""
    gt_fdi = np.asarray(gt_fdi, dtype=np.int64)
    pred_fdi = np.asarray(pred_fdi, dtype=np.int64)
    codes = np.union1d(np.unique(gt_fdi), np.unique(pred_fdi))
    ious = []
    for c in codes:
        if c == 0 and not include_gingiva:
            continue
        g, p = gt_fdi == c, pred_fdi == c
        u = np.logical_or(g, p).sum()
        if u:
            ious.append(np.logical_and(g, p).sum() / u)
    return float(np.mean(ious)) if ious else float("nan")


def per_tooth_iou(gt_fdi, pred_fdi) -> dict:
    gt_fdi = np.asarray(gt_fdi)
    pred_fdi = np.asarray(pred_fdi)
    out = {}
    for c in np.unique(gt_fdi):
        if c == 0:
            continue
        g, p = gt_fdi == c, pred_fdi == c
        out[int(c)] = float(np.logical_and(g, p).sum() / np.logical_or(g, p).sum())
    return out


def tooth_identification(gt_fdi, pred_fdi, iou_threshold: float = 0.5) -> dict:
    ious = per_tooth_iou(gt_fdi, pred_fdi)
    gt_teeth = set(ious)
    pred_teeth = set(int(c) for c in np.unique(pred_fdi) if c != 0)
    hits = sum(v >= iou_threshold for v in ious.values())
    return {
        "rate": hits / len(gt_teeth) if gt_teeth else float("nan"),
        "n_gt_teeth": len(gt_teeth),
        "identified": int(hits),
        "missed": sorted(int(c) for c, v in ious.items() if v < iou_threshold),
        "extra": sorted(pred_teeth - gt_teeth),
    }


def boundary_vertices(F: np.ndarray, binary: np.ndarray) -> np.ndarray:
    e = unique_edges(F)
    diff = binary[e[:, 0]] != binary[e[:, 1]]
    return np.unique(e[diff].ravel())


def boundary_distance(V: np.ndarray, F: np.ndarray, gt_fdi, pred_fdi) -> dict:
    """Tooth/gingiva boundary error (mm): symmetric mean surface distance and HD95."""
    gb = boundary_vertices(F, np.asarray(gt_fdi) > 0)
    pb = boundary_vertices(F, np.asarray(pred_fdi) > 0)
    if len(gb) == 0 or len(pb) == 0:
        return {"assd_mm": float("nan"), "hd95_mm": float("nan")}
    d_pg, _ = cKDTree(V[gb]).query(V[pb])
    d_gp, _ = cKDTree(V[pb]).query(V[gb])
    return {"assd_mm": float((d_pg.mean() + d_gp.mean()) / 2.0),
            "hd95_mm": float(max(np.percentile(d_pg, 95), np.percentile(d_gp, 95)))}


def official_3dteethseg(vertices, gt_labels, gt_instances, pred_labels, pred_instances,
                        return_matches: bool = False) -> dict:
    """Per-jaw TLA / TSA / TIR exactly as in the 3DTeethSeg'22 evaluation script. ``return_matches``: also the
    matched (ground-truth label, predicted label, centroid within half the tooth size) triples, from which TIR
    follows for any relabelling of whole predicted teeth (dental-seg numbering v2 is evaluated that way)."""
    V = np.asarray(vertices, dtype=np.float64)
    gt_labels = np.asarray(gt_labels).copy()
    gt_inst = np.asarray(gt_instances).copy()
    pred_labels = np.asarray(pred_labels).copy()
    pred_inst = np.asarray(pred_instances).copy()
    pred_dict = {}
    for pi in np.unique(pred_inst):
        if pi == 0:
            continue
        lab = np.unique(pred_labels[pred_inst == pi])
        if len(lab) == 1:
            pred_dict[int(pi)] = {"label": int(lab[0]), "centroid": V[pred_inst == pi].mean(0)}
        else:
            pred_labels[pred_inst == pi] = 0
            pred_inst[pred_inst == pi] = 0
    gt_dict = {}
    for gi in np.unique(gt_inst):
        if gi == 0:
            continue
        pts = V[gt_inst == gi]
        c = pts.mean(0)
        gt_dict[int(gi)] = {"label": int(np.unique(gt_labels[gt_inst == gi])[0]), "centroid": c,
                            "size": np.sqrt(((c - pts) ** 2).sum(0))}
    gk, pk = list(gt_dict), list(pred_dict)
    match = {}
    if gk and pk:
        M = cdist([gt_dict[k]["centroid"] for k in gk], [pred_dict[k]["centroid"] for k in pk])
        r, c = linear_sum_assignment(M)
        match = {gk[i]: pk[j] for i, j in zip(r, c)}
    tla = 0.0
    for k, g in gt_dict.items():
        if k in match:
            tla += np.linalg.norm((g["centroid"] - pred_dict[match[k]]["centroid"]) / g["size"])
        else:
            tla += 5 * np.linalg.norm(g["size"])
    tla = tla / max(len(gt_dict), 1)
    tsa = float(((gt_inst != 0) == (pred_inst != 0)).mean())
    tir_hits = 0
    matches = []
    for k, p in match.items():
        d = np.linalg.norm((gt_dict[k]["centroid"] - pred_dict[p]["centroid"]) / gt_dict[k]["size"])
        if d < 0.5 and gt_dict[k]["label"] == pred_dict[p]["label"]:
            tir_hits += 1
        matches.append((gt_dict[k]["label"], pred_dict[p]["label"], bool(d < 0.5)))
    tir = tir_hits / len(match) if match else 0.0
    out = {"TLA": float(tla), "exp_neg_TLA": float(np.exp(-tla)), "TSA": tsa, "TIR": float(tir)}
    if return_matches:
        out["matches"] = sorted(matches)
    return out
