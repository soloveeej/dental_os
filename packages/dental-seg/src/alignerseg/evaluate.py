"""Full-resolution evaluation on a held-out split, with the MVP acceptance gate."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import numpy as np

from .fdi import PROSTHESIS, normalize_jaw
from .io import instances_from_labels, load_mesh, read_labels_json, write_labels_json
from .metrics import (accuracy, boundary_distance, miou_fdi, official_3dteethseg,
                      tooth_identification)
from .preprocess import read_index

GATE = {"miou": 0.90, "tooth_identification": 0.95, "boundary_assd_mm": 0.20}


def score_scan(V, F, gt_fdi, pred_fdi, gt_instances=None, return_matches: bool = False) -> dict:
    """Scores of one scan (per-vertex FDI labels). A construction marked in either labelling
    (``PROSTHESIS``: removable denture, abutments) is not scored: the vertex measures leave it out,
    the boundary and the 3DTeethSeg measures see it as gingiva in both labellings. ``return_matches``: also the
    3DTeethSeg tooth matches (``tir_matches``: ground-truth label, predicted label, close), for TIR after a
    relabelling of whole teeth."""
    gt_fdi = np.asarray(gt_fdi)
    pred_fdi = np.asarray(pred_fdi)
    skip = (gt_fdi == PROSTHESIS) | (pred_fdi == PROSTHESIS)
    if skip.any():
        gt_v, pred_v = gt_fdi[~skip], pred_fdi[~skip]
        gt_fdi, pred_fdi = np.where(skip, 0, gt_fdi), np.where(skip, 0, pred_fdi)
        if gt_instances is not None and len(gt_instances) == len(skip):
            gt_instances = np.where(skip, 0, np.asarray(gt_instances))
    else:
        gt_v, pred_v = gt_fdi, pred_fdi
    if gt_instances is not None and len(gt_instances) != len(gt_fdi):
        gt_instances = None               # e.g. an empty list in a hand-made JSON
    tid = tooth_identification(gt_v, pred_v)
    bd = boundary_distance(V, F, gt_fdi, pred_fdi)
    gi = gt_instances if gt_instances is not None else instances_from_labels(gt_fdi)
    off = official_3dteethseg(V, gt_fdi, gi, pred_fdi, instances_from_labels(pred_fdi), return_matches=return_matches)
    extra = {"tir_matches": off["matches"]} if return_matches else {}
    return {
        **extra,
        "miou": miou_fdi(gt_v, pred_v),
        "tooth_miou": miou_fdi(gt_v, pred_v, include_gingiva=False),
        "accuracy": accuracy(gt_v, pred_v),
        "tooth_identification": tid["rate"],
        "n_gt_teeth": tid["n_gt_teeth"],
        "missed": " ".join(map(str, tid["missed"])),
        "extra": " ".join(map(str, tid["extra"])),
        "boundary_assd_mm": bd["assd_mm"],
        "boundary_hd95_mm": bd["hd95_mm"],
        "TSA": off["TSA"], "exp_neg_TLA": off["exp_neg_TLA"], "TIR": off["TIR"],
    }


def summarize(rows: list[dict], gate: dict = GATE) -> dict:
    def mean(k):
        vals = [r[k] for r in rows if isinstance(r.get(k), (int, float)) and np.isfinite(r[k])]
        return float(np.mean(vals)) if vals else float("nan")

    s = {k: mean(k) for k in ("miou", "tooth_miou", "accuracy", "tooth_identification",
                              "boundary_assd_mm", "boundary_hd95_mm", "TSA", "exp_neg_TLA", "TIR",
                              "seconds")}
    s["challenge_score"] = float(np.mean([s["TSA"], s["exp_neg_TLA"], s["TIR"]]))
    s["n_scans"] = len(rows)
    s["needs_review_share"] = mean("needs_review")
    s["gate"] = {
        "miou": {"value": s["miou"], "threshold": gate["miou"], "pass": s["miou"] >= gate["miou"]},
        "tooth_identification": {"value": s["tooth_identification"],
                                 "threshold": gate["tooth_identification"],
                                 "pass": s["tooth_identification"] >= gate["tooth_identification"]},
        "boundary_assd_mm": {"value": s["boundary_assd_mm"], "threshold": gate["boundary_assd_mm"],
                             "pass": s["boundary_assd_mm"] <= gate["boundary_assd_mm"]},
    }
    s["gate_passed"] = all(v["pass"] for v in s["gate"].values())
    return s


def _gt_class_per_tooth(res: dict, gt_fdi, jaw: str):
    """Ground-truth class (majority) of each tooth region the numbering step looked at."""
    from scipy.spatial import cKDTree

    from .fdi import fdi_to_class
    from .geometry import barycenters

    feats = (res.get("numbering") or {}).get("features")
    if not feats:
        return None
    d = res["decimated"]
    _, idx = cKDTree(res["canonical_vertices"]).query(barycenters(d["vertices"], d["faces"]))
    gt_cls = fdi_to_class(np.asarray(gt_fdi)[idx], jaw)
    out = []
    for c in feats["classes"]:
        vals = gt_cls[(d["classes_before_renumber"] == c) & (gt_cls >= 0)]
        out.append(int(np.bincount(vals, minlength=17).argmax()) if len(vals) else -1)
    return out


def evaluate(checkpoint, processed_dirs, split_file, subset: str, out_dir, infer_cfg=None,
             limit: int | None = None, render_worst: int = 4, device: str = "auto") -> dict:
    """Metrics with the full post-processing; the same pass also scores the labels before the
    renumbering step (``summary_no_renumber.json``) and dumps what the numbering step saw
    (``numbering_features.jsonl``) so that it can be tuned offline."""
    from .infer import InferConfig, Predictor
    from .render import render_panels
    from .geometry import vertex_to_face_labels
    from .fdi import fdi_to_class

    out = Path(out_dir)
    (out / "predictions").mkdir(parents=True, exist_ok=True)
    index = {}
    for d in processed_dirs:
        for r in read_index(d):
            index[r["name"]] = r
    with open(split_file) as fh:
        names = json.load(fh)[subset]
    names = [n for n in names if n in index][: limit or None]
    if not names:
        raise RuntimeError(f"no scans of subset {subset!r} found in the processed index")
    cfg = infer_cfg or InferConfig()
    cfg.keep_unrenumbered = True
    pred = Predictor(checkpoint, device=device, cfg=cfg)
    rows, alt_rows, keep = [], [], {}
    dump = open(out / "numbering_features.jsonl", "w")
    for k, name in enumerate(names, 1):
        r = index[name]
        mesh = load_mesh(r["mesh_path"])
        gt = read_labels_json(r["labels_path"])
        jaw = normalize_jaw(gt.get("jaw") or r["jaw"])
        res = pred.predict(mesh.vertices, mesh.faces, jaw, name)
        row = {"name": name, "jaw": jaw}
        row.update(score_scan(mesh.vertices, mesh.faces, gt["labels"], res["labels"], gt["instances"]))
        num = res.get("numbering") or {}
        alt = dict(row)
        if res.get("labels_no_renumber") is not None:
            alt.update(score_scan(mesh.vertices, mesh.faces, gt["labels"], res["labels_no_renumber"],
                                  gt["instances"]))
        row["seconds"] = alt["seconds"] = res["report"]["timings"]["total_s"]
        row["needs_review"] = alt["needs_review"] = float(res["report"]["needs_review"])
        row["front_checks_agree"] = res["report"]["orientation"].get("front_checks_agree")
        row["renumbered"] = int(bool(num.get("applied")))
        row["numbering_gain"] = num.get("gain")
        row["numbering_margin"] = num.get("margin")
        row["miou_no_renumber"] = alt["miou"]
        row["tooth_identification_no_renumber"] = alt["tooth_identification"]
        row["flags"] = " | ".join(res["report"]["flags"])
        rows.append(row)
        alt_rows.append(alt)
        feats = num.get("features")
        if feats:
            rec = {"name": name, "jaw": jaw, "gt_classes": _gt_class_per_tooth(res, gt["labels"], jaw),
                   "applied": bool(num.get("applied")), "changes": num.get("changes", []),
                   "gain": num.get("gain"), "margin": num.get("margin"), "features": feats}
            dump.write(json.dumps(rec) + "\n")
            dump.flush()
        write_labels_json(out / "predictions" / f"{name}.json", res["labels"], jaw, name,
                          meta={"status": "auto"})                # model output: never trains unreviewed
        keep[name] = (res["canonical_vertices"], mesh.faces, gt["labels"], res["labels"], jaw)
        note = f"  renumbered (mIoU {alt['miou']:.3f} before)" if row["renumbered"] else ""
        print(f"[{k}/{len(names)}] {name}: mIoU {row['miou']:.3f}  teeth id {row['tooth_identification']:.3f}"
              f"  boundary {row['boundary_assd_mm']:.3f} mm  ({row['seconds']:.1f}s){note}", flush=True)
    dump.close()
    with open(out / "per_scan.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    summary = summarize(rows)
    summary_alt = summarize(alt_rows)
    summary["renumbered_scans"] = int(sum(r["renumbered"] for r in rows))
    with open(out / "summary.json", "w") as fh:
        json.dump(summary, fh, indent=2)
    with open(out / "summary_no_renumber.json", "w") as fh:
        json.dump(summary_alt, fh, indent=2)
    _write_markdown(out / "summary.md", summary, subset, summary_alt)
    ranked = sorted(rows, key=lambda r: r["miou"])
    mid = len(ranked) // 2
    typical = ranked[max(0, mid - render_worst // 2): mid + (render_worst + 1) // 2]
    for folder, chosen in (("worst", ranked[:render_worst]), ("typical", typical)):
        for row in chosen:
            Vc, F, g, p, jaw = keep[row["name"]]
            render_panels(out / folder / f"{row['name']}.png", [
                (Vc, F, vertex_to_face_labels(F, fdi_to_class(g, jaw)), "ground truth", vertex_to_face_labels(F, g)),
                (Vc, F, vertex_to_face_labels(F, fdi_to_class(p, jaw)), f"prediction (mIoU {row['miou']:.3f})",
                 vertex_to_face_labels(F, p))], suptitle=row["name"])
    return summary


def _write_markdown(path, s: dict, subset: str, alt: dict | None = None) -> None:
    lines = [f"# Evaluation on `{subset}` ({s['n_scans']} scans)", "",
             "| Metric | Value | MVP threshold | Pass |", "| --- | --- | --- | --- |"]
    names = {"miou": "mIoU", "tooth_identification": "Tooth identification (IoU >= 0.5, same FDI)",
             "boundary_assd_mm": "Tooth/gingiva boundary ASSD, mm"}
    for k, v in s["gate"].items():
        op = "<=" if k == "boundary_assd_mm" else ">="
        lines.append(f"| {names[k]} | {v['value']:.3f} | {op} {v['threshold']} | {'yes' if v['pass'] else 'no'} |")
    lines += ["", f"Boundary HD95: {s['boundary_hd95_mm']:.3f} mm. Mean time per scan: {s['seconds']:.1f} s. "
              f"Scans flagged for review: {100 * s['needs_review_share']:.0f}%.",
              "", f"3DTeethSeg'22 metrics: TSA {s['TSA']:.4f}, exp(-TLA) {s['exp_neg_TLA']:.4f}, "
              f"TIR {s['TIR']:.4f}, score {s['challenge_score']:.4f}.", ""]
    if alt is not None:
        lines += [f"Renumbering from crown widths and spaces (when applied) changed {s.get('renumbered_scans', 0)} of "
                  f"{s['n_scans']} scans. Without it: mIoU {alt['miou']:.3f}, tooth identification "
                  f"{alt['tooth_identification']:.3f}, score {alt['challenge_score']:.4f} "
                  f"(with it: {s['miou']:.3f}, {s['tooth_identification']:.3f}, {s['challenge_score']:.4f}).", ""]
    Path(path).write_text("\n".join(lines))


def compare_labels(mesh_path, a_json, b_json) -> dict:
    """Agreement between two annotations of the same scan (e.g. two technicians)."""
    mesh = load_mesh(mesh_path)
    a, b = read_labels_json(a_json), read_labels_json(b_json)
    return score_scan(mesh.vertices, mesh.faces, a["labels"], b["labels"], a["instances"])
