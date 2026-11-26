"""Segmentation metrics on a test set: Dice, HD95, ASSD and surface Dice per class, tooth
detection (F1) and FDI identification, apex distance - the acceptance metrics of the plan.  Their tolerances and
cut-offs are ``evaluation_metrics`` of ``configs/thresholds.yaml`` (dental-ct audit of 17.11.2026, P1-11): phase 4's
metrics protocol fixes them."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import numpy as np
import SimpleITK as sitk
from scipy import ndimage

from . import labels as L
from .io import is_volume_file, strip_volume_ext
from .params import Params, load_params


def dice(a: np.ndarray, b: np.ndarray) -> float:
    s = a.sum() + b.sum()
    return float(2.0 * (a & b).sum() / s) if s else float("nan")  # numeric: Dice's definition


def _surface(m: np.ndarray) -> np.ndarray:
    return m & ~ndimage.binary_erosion(m)


def surface_metrics(a: np.ndarray, b: np.ndarray, spacing_zyx, P: Params | None = None) -> dict:
    """HD95, ASSD and normalised surface Dice at ``evaluation_metrics.nsd_tolerance_mm``, on the union bounding box."""
    P = P or load_params()
    tol = float(P["evaluation_metrics"]["nsd_tolerance_mm"])
    if not a.any() or not b.any():
        return {"hd95": float("nan"), "assd": float("nan"), "nsd": 0.0 if (a.any() or b.any()) else float("nan")}
    u = a | b
    sl = ndimage.find_objects(u.astype(np.uint8))[0]
    pad = 3  # numeric: a margin around the union box - any margin of one voxel or more gives the same metrics
    sl = tuple(slice(max(0, s.start - pad), min(n, s.stop + pad)) for s, n in zip(sl, a.shape))
    a, b = a[sl], b[sl]
    sa, sb = _surface(a), _surface(b)
    da = ndimage.distance_transform_edt(~sa, sampling=spacing_zyx)
    db = ndimage.distance_transform_edt(~sb, sampling=spacing_zyx)
    d_ab = db[sa]
    d_ba = da[sb]
    allv = np.concatenate([d_ab, d_ba])
    return {"hd95": float(np.percentile(allv, 95)), "assd": float(allv.mean()),  # numeric: HD95's definition
            "nsd": float(((d_ab <= tol).sum() + (d_ba <= tol).sum()) / max(1, len(allv)))}


def evaluate_case(pred: np.ndarray, gt: np.ndarray, spacing_zyx, surface: bool = True,
                  P: Params | None = None) -> dict:
    """Per class Dice, volumes and (``surface``) the surface metrics; per tooth detection - a tooth of the reference
    from ``tooth_min_mm3`` on is detected when ``detection_overlap_min`` of it lies under predicted teeth, identified
    when its own number's Dice reaches ``identification_dice_min``; a predicted tooth with less than
    ``false_positive_overlap_max`` of it on reference teeth is a false positive (``evaluation_metrics``)."""
    P = P or load_params()
    em = P["evaluation_metrics"]
    min_tooth_mm3 = float(em["tooth_min_mm3"])
    vox = float(np.prod(spacing_zyx))
    classes = sorted({int(v) for v in np.unique(gt) if v} | {int(v) for v in np.unique(pred) if v})
    per = {}
    for v in classes:
        a, b = pred == v, gt == v
        r = {"dice": dice(a, b), "gt_mm3": round(float(b.sum() * vox), 1),
             "pred_mm3": round(float(a.sum() * vox), 1)}
        if surface and (a.any() and b.any()):
            r.update(surface_metrics(a, b, spacing_zyx, P))
        per[v] = r
    # teeth: detection (any tooth label overlaps) and identification (same FDI)
    gt_teeth = [v for v in np.unique(gt) if L.is_tooth(v) and (gt == v).sum() * vox >= min_tooth_mm3]
    pred_teeth = [v for v in np.unique(pred) if L.is_tooth(v) and (pred == v).sum() * vox >= min_tooth_mm3]
    tooth_pred = np.isin(pred, L.PERMANENT_FDI + L.DECIDUOUS_FDI)
    detected, identified, fp = [], [], []
    for v in gt_teeth:
        g = gt == v
        overlap = (g & tooth_pred).sum() / g.sum()
        if overlap >= float(em["detection_overlap_min"]):
            detected.append(int(v))
            if per.get(int(v), {}).get("dice", 0) >= float(em["identification_dice_min"]):
                identified.append(int(v))
    gt_any = np.isin(gt, L.PERMANENT_FDI + L.DECIDUOUS_FDI)
    for v in pred_teeth:
        p = pred == v
        if (p & gt_any).sum() / p.sum() < float(em["false_positive_overlap_max"]):
            fp.append(int(v))
    tp = len(detected)
    fn = len(gt_teeth) - tp
    f1 = 2 * tp / max(1, 2 * tp + fn + len(fp))  # numeric: F1's definition
    return {"classes": per, "teeth": {"gt": [int(x) for x in gt_teeth], "detected": detected,
                                      "identified": identified, "false_positive": fp,
                                      "detection_f1": round(f1, 4),
                                      "identification_rate": round(len(identified) / max(1, tp), 4)}}


def apex_errors(pred_img: sitk.Image, gt_img: sitk.Image, image: sitk.Image | None = None) -> dict:
    from .analysis.context import Case
    from .analysis.teeth import raw_geometry

    ref = image if image is not None else gt_img
    cp = Case(sitk.Cast(ref, sitk.sitkFloat32), pred_img)
    cg = Case(sitk.Cast(ref, sitk.sitkFloat32), gt_img)
    out = {}
    for f in set(cp.teeth) & set(cg.teeth):
        gp, gg = raw_geometry(cp, f), raw_geometry(cg, f)
        if gp is None or gg is None:
            continue
        out[f] = round(float(np.linalg.norm(gp["apex"] - gg["apex"])), 2)
    return out


def _group(name: str) -> str:
    return "full" if name[:1].upper() == "F" else "partial" if name[:1].upper() == "P" else "other"


def evaluate_folder(pred_dir, gt_dir, out_dir, index_coded: bool = False, schema_name: str = "v1",
                    surface: bool = True, apex: bool = True, log=print) -> dict:
    pred_dir, gt_dir, out_dir = Path(pred_dir), Path(gt_dir), Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    schema = L.get_schema(schema_name)
    gts = {strip_volume_ext(p.name).replace("_labels", ""): p for p in gt_dir.iterdir()
           if p.is_file() and is_volume_file(p)}
    rows, per_case = [], {}
    for p in sorted(pred_dir.iterdir()):
        if not (p.is_file() and is_volume_file(p)):
            continue
        cid = strip_volume_ext(p.name).replace("_labels", "")
        if cid not in gts:
            continue
        pi, gi = sitk.ReadImage(str(p)), sitk.ReadImage(str(gts[cid]))
        pa, ga = sitk.GetArrayFromImage(pi), sitk.GetArrayFromImage(gi)
        if index_coded:
            pa, ga = schema.to_fdi(pa), schema.to_fdi(ga)
            pi = sitk.GetImageFromArray(pa)
            pi.CopyInformation(gi)
            gi2 = sitk.GetImageFromArray(ga)
            gi2.CopyInformation(gi)
            gi = gi2
        if pa.shape != ga.shape:
            log(f"[eval] {cid}: shape mismatch {pa.shape} vs {ga.shape}, skipped")
            continue
        sp = np.array(gi.GetSpacing())[::-1]
        r = evaluate_case(pa.astype(np.uint8), ga.astype(np.uint8), sp, surface=surface)
        if apex:
            r["apex_mm"] = apex_errors(pi, gi)
        per_case[cid] = r
        teeth_d = [v["dice"] for k, v in r["classes"].items() if L.is_tooth(k) and k in ga]
        rows.append({"case": cid, "group": _group(cid),
                     "teeth_dice": round(float(np.nanmean(teeth_d)), 4) if teeth_d else None,
                     "detection_f1": r["teeth"]["detection_f1"],
                     "identification": r["teeth"]["identification_rate"],
                     "apex_median_mm": round(float(np.median(list(r["apex_mm"].values()))), 2)
                     if r.get("apex_mm") else None})
        log(f"[eval] {cid}: teeth Dice {rows[-1]['teeth_dice']}, F1 {rows[-1]['detection_f1']}, "
            f"ID {rows[-1]['identification']}")
    # class means over cases
    by_class: dict[int, list] = {}
    for r in per_case.values():
        for k, v in r["classes"].items():
            if v["gt_mm3"] > 0:
                by_class.setdefault(k, []).append(v)
    summary = {"n_cases": len(per_case), "classes": {}}
    for k, vals in sorted(by_class.items()):
        summary["classes"][L.label_name(k)] = {
            m: round(float(np.nanmean([v.get(m, np.nan) for v in vals])), 4)
            for m in ("dice", "hd95", "assd", "nsd")}
    for group in ("all", "full", "partial", "other"):
        sel = [r for r in rows if group == "all" or r["group"] == group]
        if not sel:
            continue
        summary[group] = {m: round(float(np.nanmean([r[m] for r in sel if r[m] is not None])), 4)
                          if any(r[m] is not None for r in sel) else None
                          for m in ("teeth_dice", "detection_f1", "identification", "apex_median_mm")}
        summary[group]["n"] = len(sel)
    groups = {"teeth": [k for k in by_class if L.is_tooth(k)], "jaws": list(L.JAWBONES),
              "canals": list(L.CANALS), "sinuses": list(L.SINUSES),
              "pulp": [k for k in by_class if L.is_pulp(k)],
              "small_canals": [L.INCISIVE_CANAL_LEFT, L.INCISIVE_CANAL_RIGHT, L.LINGUAL_CANAL]}
    summary["groups_dice"] = {}
    for g, ks in groups.items():
        vals = [v["dice"] for k in ks for v in by_class.get(k, [])]
        if vals:
            summary["groups_dice"][g] = round(float(np.nanmean(vals)), 4)
    (out_dir / "metrics.json").write_text(json.dumps({"summary": summary, "cases": per_case},
                                                     indent=1, default=float))
    with open(out_dir / "metrics_cases.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()) if rows else ["case"])
        w.writeheader()
        w.writerows(rows)
    return summary
