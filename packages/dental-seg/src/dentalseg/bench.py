"""Benchmark harness (Phase 1 gate, CONV-09, T-07, NFR-04).

* Per-scan scores on a fixed, named scan list (``per_scan.csv``), with the list's sha256 recorded so that
  two runs can only be compared on identical lists (``compare.py``).
* Scans come from a folder of mesh + labels pairs (the import output) or, when a listed scan is not
  there, straight from the dataset zips - so scans our import rejected (orientation or side checks) are
  still scored, as the challenge scores them (T-07: "orientation failures counted as failures").
* ``summary.json`` holds our means over the scored scans and the 3DTeethSeg'22 aggregation computed the
  way the official script does it (docs/phase1/official-scorer.md): every listed scan counts, a missing,
  failed or tooth-less prediction counts 0 / 0 / 0, and TSA / exp(-TLA) / TIR are plain means over scans.
* ``reproduce`` compares a summary with published numbers within T-REPRO.

Modes: ``baseline`` runs the predictor as aligner-seg's ``evaluate`` does; ``dentalseg`` adds the
candidate-pose check (IN-13), so the two can be compared scan by scan.
"""

from __future__ import annotations

import csv
import hashlib
import json
import time
from pathlib import Path

import numpy as np

from alignerseg.evaluate import score_scan
from alignerseg.fdi import normalize_jaw
from alignerseg.io import MESH_EXTS, load_mesh, read_labels_json

T_REPRO = {"miou": 0.002, "tooth_identification": 0.003}
PUBLISHED = {   # the frozen baselines' published numbers (CONV-09; docs/phase0/inventory.md, docs/thresholds.md)
    # teeth3ds_v1 on the 591 accepted Teeth3DS+ test scans (the baseline column of docs/thresholds.md)
    "teeth3ds_v1@t3d-test-591": {"miou": 0.885, "tooth_identification": 0.965, "boundary_assd_mm": 0.163,
                                 "boundary_hd95_mm": 1.09, "challenge_score": 0.971},
    # main_v1 (Teeth3DS+ + Poseidon3D x3, fine-tuned from teeth3ds_v1): the same 591 scans and the 34 accepted
    # Poseidon3D test models of its merged split (docs/runpod_main.md, docs/phase0/inventory.md)
    "main_v1@t3d-test-591": {"miou": 0.884, "tooth_identification": 0.965, "boundary_assd_mm": 0.164,
                             "boundary_hd95_mm": 1.10, "challenge_score": 0.9726},
    "main_v1@pos-test-34": {"miou": 0.788, "tooth_identification": 0.917, "boundary_assd_mm": 0.24,
                            "boundary_hd95_mm": 2.1, "challenge_score": 0.965},
}
PUBLISHED_N = {"teeth3ds_v1@t3d-test-591": 591, "main_v1@t3d-test-591": 591, "main_v1@pos-test-34": 34}  # list sizes
METRICS = ("miou", "tooth_miou", "accuracy", "tooth_identification", "all_gt_identified", "all_correct",
           "boundary_assd_mm", "boundary_hd95_mm", "TSA", "exp_neg_TLA", "TIR", "seconds")


def list_sha256(names) -> str:
    return hashlib.sha256("\n".join(sorted(names)).encode()).hexdigest()


ENVIRONMENT_KEYS = ("code_sha256", "torch", "numpy", "device", "mode")


def code_sha256() -> str:
    """sha256 over the source of both packages (paths and contents), so two bench runs can show that the
    same inference, post-processing and scoring code produced them."""
    import alignerseg
    import dentalseg

    h = hashlib.sha256()
    for pkg in (alignerseg, dentalseg):
        root = Path(pkg.__file__).resolve().parent
        for p in sorted(root.rglob("*.py")):
            if "__pycache__" in p.parts:
                continue
            h.update(f"{pkg.__name__}/{p.relative_to(root).as_posix()}".encode() + b"\0" + p.read_bytes() + b"\0")
    return h.hexdigest()


def environment(device: str = "auto", mode: str = "baseline") -> dict:
    """What produced a bench run besides the model (D-39): runs compared for seed noise must share it."""
    import torch

    from alignerseg.train import pick_device

    dev = pick_device(device)
    name = torch.cuda.get_device_name(dev) if dev.type == "cuda" else dev.type
    return {"code_sha256": code_sha256(), "torch": torch.__version__, "numpy": np.__version__, "device": name,
            "mode": mode}


def same_environment(summary_a: dict, summary_b: dict) -> tuple[bool, dict]:
    """(same?, {key: [a, b]} for every differing key) of two summary.json records; a summary without an
    environment record (older runs) never counts as the same."""
    ea, eb = summary_a.get("environment"), summary_b.get("environment")
    if not isinstance(ea, dict) or not isinstance(eb, dict):
        return False, {"environment": ["recorded" if isinstance(ea, dict) else "not recorded",
                                       "recorded" if isinstance(eb, dict) else "not recorded"]}
    diff = {k: [ea.get(k), eb.get(k)] for k in ENVIRONMENT_KEYS if ea.get(k) != eb.get(k)}
    return not diff, diff


def read_list(path) -> list[str]:
    return [x for x in Path(path).read_text(encoding="utf-8").split() if x]


# ------------------------------------------------------------------ where the scans come from
def scan_sources(data_roots=(), zips=()) -> dict:
    """{name: ("pair", mesh_path, labels_path[, original_json_ref]) | ("zip", obj_ref, json_ref)}; folders win
    over zips. A pair that also exists in the zips keeps the original JSON for the instance diagnostic."""
    out = {}
    for root in data_roots or ():
        for js in sorted(Path(root).rglob("*.json")):
            if js.stem in out:
                continue
            for ext in MESH_EXTS:
                m = js.with_suffix(ext)
                if m.exists():
                    out[js.stem] = ("pair", m, js)
                    break
    if zips:
        from alignerseg.teeth3ds import index_sources

        for name, refs in index_sources(zips).items():
            if "obj" not in refs or "json" not in refs:
                continue
            if name not in out:
                out[name] = ("zip", refs["obj"], refs["json"])
            elif out[name][0] == "pair":
                out[name] = out[name][:3] + (refs["json"],)
    return out


def load_scan(src):
    """(V, F, gt dict with labels / instances / jaw, source kind)."""
    kind = src[0]
    if kind == "pair":
        m = load_mesh(src[1])
        gt = read_labels_json(src[2])
        if len(src) > 3:          # does the import's label-derived instance array equal the original one?
            from alignerseg.teeth3ds import read_member

            orig = json.loads(read_member(src[3])).get("instances")
            mine = gt.get("instances")
            gt["original_instances_differ"] = (None if orig is None or mine is None or len(orig) != len(mine)
                                               else int(np.any(np.asarray(orig) != np.asarray(mine))))
        return m.vertices, m.faces, gt, kind
    from alignerseg.teeth3ds import parse_obj, read_member

    V, F = parse_obj(read_member(src[1]))
    d = json.loads(read_member(src[2]))
    inst = d.get("instances")
    gt = {"labels": np.asarray(d.get("labels", []), dtype=np.int64), "jaw": d.get("jaw"),
          "instances": np.asarray(inst, dtype=np.int64) if inst is not None else None}
    return V, F, gt, kind


# ------------------------------------------------------------------ scoring
def tooth_detection(gt_labels, pred_labels, min_iou: float = 0.5) -> dict:
    """T-06, detection regardless of the number: a ground-truth tooth (one code) is found when a predicted tooth
    (one code, any number) covers it with vertex IoU >= ``min_iou``; with IoU above 0.5 a predicted tooth can match
    one ground-truth tooth at most. Teeth only (codes 1..98), objects (99) and gingiva left out."""
    g = np.asarray(gt_labels, dtype=np.int64)
    p = np.asarray(pred_labels, dtype=np.int64)
    gt_ids = [int(c) for c in np.unique(g) if 0 < c < 99]
    pr_ids = [int(c) for c in np.unique(p) if 0 < c < 99]
    if not gt_ids or not pr_ids:
        return {"det_tp": 0, "det_fn": len(gt_ids), "det_fp": len(pr_ids)}
    gi = {c: k for k, c in enumerate(gt_ids)}
    pi = {c: k for k, c in enumerate(pr_ids)}
    both = (g > 0) & (g < 99) & (p > 0) & (p < 99)
    inter = np.zeros((len(gt_ids), len(pr_ids)))
    if both.any():
        pairs, cnt = np.unique(np.stack([g[both], p[both]], 1), axis=0, return_counts=True)
        for (a, b), c in zip(pairs, cnt):
            inter[gi[int(a)], pi[int(b)]] = c
    gs = np.array([(g == c).sum() for c in gt_ids], dtype=float)
    ps = np.array([(p == c).sum() for c in pr_ids], dtype=float)
    iou = inter / np.maximum(gs[:, None] + ps[None, :] - inter, 1.0)
    hit = iou >= min_iou
    tp = int(hit.any(axis=1).sum())
    return {"det_tp": tp, "det_fn": len(gt_ids) - tp, "det_fp": len(pr_ids) - int(hit.any(axis=0).sum())}


def score_row(V, F, gt, pred_labels, return_matches: bool = False) -> dict:
    """Scores on the v1 view of both labellings (OUT-06): regions 100-102/104 count as gingiva, 103, 255 and
    supernumerary 2xx as 99, which ``score_scan`` leaves out - so 2.0 ground truth is never scored as teeth.
    ``return_matches``: also ``tir_matches`` (numbering v2's offline evaluation; not a column)."""
    from .document import v1_codes

    gt_v1 = v1_codes(gt["labels"])
    pred = v1_codes(pred_labels)
    s = score_scan(V, F, gt_v1, pred, gt.get("instances"), return_matches=return_matches)
    s.update(tooth_detection(gt_v1, pred))
    n_pred = len({int(c) for c in np.unique(pred) if 0 < c < 99})
    s["n_pred_teeth"] = n_pred
    s["no_valid_pred_tooth"] = int(n_pred == 0)   # the official script cannot score this scan (cdist error)
    s["all_gt_identified"] = float(s["tooth_identification"] == 1.0) if np.isfinite(s["tooth_identification"]) else float("nan")
    s["all_correct"] = float(s["all_gt_identified"] == 1.0 and not s["extra"]) if np.isfinite(s["all_gt_identified"]) else float("nan")
    return s


def arch_diagnostics(res: dict, jaw: str) -> dict:
    """Per scan for calibrating D-44 (never a verdict): both midline estimates on the final result, whether a
    second pass ran, and the hook measure."""
    from .archshape import arch_end_angle, midline_offset

    out = {}
    d = res.get("decimated")
    if d and d.get("probs") is not None:
        for m in ("incisor_contact", "central_area_median"):
            e = midline_offset(d["vertices"], d["faces"], d["classes"], d["probs"], jaw, m)
            out[f"midline_{m}"] = "" if e["offset_mm"] is None else round(e["offset_mm"], 3)
        a = res["report"].get("arch_shape") or arch_end_angle(d["vertices"], d["faces"], d["classes"])
        out.update(arch_end_angle="" if a["end_angle_deg"] is None else a["end_angle_deg"],
                   arch_turn="" if a["turn_deg"] is None else a["turn_deg"])
    mid = res["report"].get("midline") or {}
    out["midline_second_pass"] = int(bool(mid.get("second_pass")))
    out["midline_shift_mm"] = round(mid["offset_mm"], 3) if mid.get("second_pass") else ""
    return out


def bench(predictor, names, sources: dict, out_dir, mode: str = "baseline", log=print, export=None,
          route: str = "", subset: str = "") -> list[dict]:
    """Score ``predictor`` on every listed scan; a scan that cannot be read or predicted is a row with
    ``failed`` = 1 (never a silent drop). ``export``: a ``numbering2.RecordWriter`` that gets the numbering record
    of every scan (stage 4: numbering v2 is fitted and evaluated offline on them)."""
    from .pipeline import predict_with_candidates

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    rows, jaw_rows = [], []
    for k, name in enumerate(names, 1):
        row = {"name": name, "failed": 0, "error": ""}
        if name not in sources:
            row.update(failed=1, error="scan not found")
            rows.append(row)
            log(f"[{k}/{len(names)}] {name}: not found")
            if export is not None:
                from .numbering2 import failed_record

                export.write(failed_record(name, "", route, subset, "scan not found"))
            continue
        try:
            V, F, gt, kind = load_scan(sources[name])
            jaw = normalize_jaw(gt.get("jaw") or name.rsplit("_", 1)[1].rstrip("0123456789"))
            t0 = time.time()
            chosen = "as_estimated"
            if mode == "dentalseg":
                res, n_poses, uncertain, chosen = predict_with_candidates(predictor, V, F, jaw, name)
                row.update(candidate_poses=n_poses, orientation_uncertain=int(uncertain), pose=chosen)
            else:
                res = predictor.predict(V, F, jaw, name)
            row["seconds"] = time.time() - t0
            row.update(source=kind, jaw=jaw)
            if gt.get("original_instances_differ") is not None:
                row["gt_instances_differ_from_original"] = gt["original_instances_differ"]
            s = score_row(V, F, gt, res["labels"], return_matches=export is not None)
            matches = s.pop("tir_matches", None)
            row.update(s)
            row.update(arch_diagnostics(res, jaw))      # D-44: midline estimates and the hook measure
            from .pipeline import jaw_check, jaw_check_v0

            _, g = jaw_check_v0(res, jaw)       # CONV-04 v0: how the width check behaves on correctly named scans
            row.update(jaw_from_widths=g.get("jaw") or "", jaw_widths_best=g.get("best") or "",
                       jaw_widths_ratio=g.get("ratio") if g.get("ratio") is not None else "")
            _, j1 = jaw_check(res, jaw)         # CONV-04 v1 as the pipeline runs it (D-43)
            row.update(jaw_v1=j1.get("decision", ""), jaw_v1_s=j1.get("s", ""))
            q = res["report"].get("orientation", {})
            try:                                # CONV-04 v1: features of the prediction (numbers only)
                from .jawcheck import features_from_result

                jaw_rows.append({"name": name, "jaw": jaw, **features_from_result(res),
                                 "front_checks_agree": int(bool(q.get("front_checks_agree", True)))})
            except Exception as exc:  # noqa: BLE001 - a feature failure never fails the scan
                jaw_rows.append({"name": name, "jaw": jaw, "error": f"{type(exc).__name__}: {str(exc)[:120]}"})
            row.update(front_checks_agree=int(bool(q.get("front_checks_agree", True))),
                       occlusal_method=q.get("occlusal_method", ""), needs_review=int(bool(res["report"].get("needs_review"))),
                       flags=" | ".join(map(str, res["report"].get("flags", [])))[:500])
            if export is not None:                  # a record that fails never changes the scan's scores
                from .numbering2 import failed_record, scan_record

                cues = None
                try:                                # D-69: the partial-scan cues of the prediction
                    from .partial import partial_cues
                    from .units import detect_units

                    frame = res.get("frame")
                    Vc = frame.apply(np.asarray(V, dtype=np.float64)) if frame is not None else None
                    cues = {**partial_cues(V, F, res["labels"], Vc), "u_shape": bool(detect_units(V).full_arch_like)}
                except Exception as exc:  # noqa: BLE001 - a cue never fails the scan or its record
                    log(f"  partial cues of {name} failed: {type(exc).__name__}: {str(exc)[:120]}")
                try:
                    export.write(scan_record(name, jaw, res, route=route, subset=subset, gt=gt, scores=row,
                                             matches=matches, pose=chosen, partial_cues=cues))
                except Exception as exc:  # noqa: BLE001
                    log(f"  numbering record of {name} failed: {type(exc).__name__}: {str(exc)[:120]}")
                    export.write(failed_record(name, jaw, route, subset, f"record: {type(exc).__name__}"))
        except Exception as exc:   # noqa: BLE001 - one bad scan must not stop the benchmark
            row.update(failed=1, error=f"{type(exc).__name__}: {str(exc)[:200]}")
            if export is not None:
                from .numbering2 import failed_record

                export.write(failed_record(name, row.get("jaw", ""), route, subset, row["error"]))
        rows.append(row)
        if row["failed"]:
            log(f"[{k}/{len(names)}] {name}: FAILED {row['error']}")
        else:
            log(f"[{k}/{len(names)}] {name}: mIoU {row['miou']:.3f} TIA {row['tooth_identification']:.3f} "
                f"({row['seconds']:.1f}s, {row['source']})")
    write_rows(rows, out / "per_scan.csv")
    if jaw_rows:
        from .jawcheck import write_table

        write_table(jaw_rows, out / "jaw_features.csv")
    return rows


def write_rows(rows, path) -> None:
    cols = []
    for r in rows:
        cols += [c for c in r if c not in cols]
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)


def _finite(rows, key):
    vals = []
    for r in rows:
        try:
            v = float(r.get(key))
        except (TypeError, ValueError):
            continue
        if np.isfinite(v):
            vals.append(v)
    return vals


def summarize_bench(rows: list[dict], names, list_name: str = "") -> dict:
    scored = [r for r in rows if not int(r.get("failed") or 0)]
    s = {"list": list_name, "n_listed": len(names), "list_sha256": list_sha256(names),
         "n_scored": len(scored), "n_failed": len(rows) - len(scored),
         "failed": sorted(r["name"] for r in rows if int(r.get("failed") or 0))}
    s["n_missing"] = {}
    for m in METRICS:
        vals = _finite(scored, m)
        s[m] = float(np.mean(vals)) if vals else float("nan")
        if len(vals) < len(scored):
            s["n_missing"][m] = len(scored) - len(vals)     # e.g. ASSD of a scan without any predicted tooth
    s["challenge_score"] = float(np.mean([s["TSA"], s["exp_neg_TLA"], s["TIR"]]))
    det = [r for r in scored if str(r.get("det_tp", "")) not in ("", "nan")]
    if det:     # T-06: detection F1 over all teeth of the scored scans (a failed scan: see n_failed)
        tp, fp, fn = (int(sum(float(r[k]) for r in det)) for k in ("det_tp", "det_fp", "det_fn"))
        s["tooth_detection"] = {"scans": len(det), "tp": tp, "fp": fp, "fn": fn,
                                "precision": tp / max(tp + fp, 1), "recall": tp / max(tp + fn, 1),
                                "f1": 2 * tp / max(2 * tp + fp + fn, 1)}
    jw = [r for r in scored if "jaw_from_widths" in r]
    if jw:   # stated jaw is the dataset's jaw: agree = a swapped name would be caught, conflict = false alarm
        s["jaw_width_check"] = {"scans": len(jw),
                                "agree": sum(1 for r in jw if r["jaw_from_widths"] == r.get("jaw")),
                                "unsure": sum(1 for r in jw if not r["jaw_from_widths"]),
                                "conflict": sum(1 for r in jw if r["jaw_from_widths"] and r["jaw_from_widths"] != r.get("jaw"))}
    j1 = [r for r in scored if r.get("jaw_v1")]
    if j1:   # CONV-04 v1 as the pipeline runs it (D-43): conflict = false alarm, unsure = jaw_label_unverified
        s["jaw_check_v1"] = {"scans": len(j1), **{k: sum(1 for r in j1 if r["jaw_v1"] == k)
                                                    for k in ("agree", "unsure", "conflict")}}
    diffs =[int(r["gt_instances_differ_from_original"]) for r in scored
             if str(r.get("gt_instances_differ_from_original", "")) not in ("", "None")]
    if diffs:
        s["gt_instances_differ_from_original"] = {"checked": len(diffs), "differ": int(sum(diffs))}
    # 3DTeethSeg'22 as the official script aggregates: every listed scan; failed, missing or tooth-less = 0
    by = {r["name"]: r for r in rows}
    off = {"TSA": [], "exp_neg_TLA": [], "TIR": []}
    zeroed = []
    for n in names:
        r = by.get(n)
        bad = r is None or int(r.get("failed") or 0) or int(r.get("no_valid_pred_tooth") or 0)
        if bad:
            zeroed.append(n)
        for k in off:
            off[k].append(0.0 if bad else float(r[k]))
    o = {k: float(np.mean(v)) if v else float("nan") for k, v in off.items()}
    o["score"] = float(np.mean([o["TSA"], o["exp_neg_TLA"], o["TIR"]]))
    o["zeroed_scans"] = zeroed
    o["note"] = ("official aggregation: plain means over every listed scan; a missing or failed prediction "
                 "and a prediction without any tooth (the official script stops on it) count 0 / 0 / 0")
    s["official"] = o
    return s


CLEAN_METRICS = ("miou", "tooth_identification", "all_gt_identified", "all_correct", "boundary_assd_mm")


def clean_stats(rows: list[dict], clean_names, n_boot: int = 5000, seed: int = 0) -> dict:
    """Patient-clean subset (no scan of the patient in training): scan and patient counts, and per metric the
    mean with a 95 % CI from a bootstrap over patients (G-22: always reported next to the official rows)."""
    from alignerseg.splits import patient_of

    from .compare import cluster_bootstrap

    keep = set(clean_names)
    sub = [r for r in rows if r["name"] in keep and not int(r.get("failed") or 0)]
    out = {"n_listed": len(keep), "n_scans": len(sub), "n_patients": len({patient_of(r["name"]) for r in sub}),
           "n_failed": sum(1 for r in rows if r["name"] in keep and int(r.get("failed") or 0)), "metrics": {}}
    for m in CLEAN_METRICS:
        vals = {}
        for r in sub:
            try:
                v = float(r.get(m))
            except (TypeError, ValueError):
                continue
            if np.isfinite(v):
                vals[r["name"]] = v
        if vals:
            mean, lo, hi = cluster_bootstrap(vals, n_boot, seed)
            out["metrics"][m] = {"mean": mean, "lo": lo, "hi": hi, "n": len(vals)}
    return out


def reproduce(summary: dict, key: str, published: dict = PUBLISHED, tol: dict = T_REPRO) -> dict:
    """Published value vs this run: within T-REPRO for mIoU and TIA; the others are reported."""
    pub = published[key]
    want_n = PUBLISHED_N.get(key)
    out = {"_published": key,
           "_list": {"n_listed": summary.get("n_listed"), "published_n": want_n,
                     "same_size": want_n is None or summary.get("n_listed") == want_n,
                     "note": "a list of another size is not the list the published numbers were measured on"},
           "_failures": {"n_failed": summary.get("n_failed", 0), "n_missing": summary.get("n_missing", {}),
                         "note": "the published run had no failed scan; any failure fails the reproduction"}}
    for m, v in pub.items():
        got = summary.get(m)
        row = {"published": v, "now": got, "delta": None if got is None else got - v}
        if m in tol:
            # published values carry 3 decimals: allow their rounding (0.0005) on top of the tolerance
            row["tolerance"] = tol[m]
            row["pass"] = got is not None and abs(got - v) <= tol[m] + 0.0005
        out[m] = row
    out["passed"] = (all(r.get("pass", True) for k, r in out.items() if isinstance(r, dict) and not k.startswith("_"))
                     and not summary.get("n_failed") and out["_list"]["same_size"])
    return out


def write_summary(summary: dict, out_dir, repro: dict | None = None) -> None:
    out = Path(out_dir)
    (out / "summary.json").write_text(json.dumps(summary | ({"reproduce": repro} if repro else {}), indent=1))
    lines = [f"# Benchmark: {summary['list']} ({summary['n_scored']} of {summary['n_listed']} scans scored)", "",
             f"List sha256 `{summary['list_sha256'][:16]}…`; failed: {summary['n_failed']}; missing values "
             f"(left out of the means below, zero in the official aggregation): {summary.get('n_missing') or 'none'}", "",
             "| Metric | Mean over scored scans |", "| --- | --- |"]
    for m in METRICS:
        lines.append(f"| {m} | {summary[m]:.4f} |")
    o = summary["official"]
    lines += ["", f"3DTeethSeg'22, official aggregation over all {summary['n_listed']} listed scans: TSA {o['TSA']:.4f}, "
              f"exp(-TLA) {o['exp_neg_TLA']:.4f}, TIR {o['TIR']:.4f}, score **{o['score']:.4f}**; "
              f"scored as 0: {len(o['zeroed_scans'])}.", ""]
    if summary.get("leakage"):
        lk = summary["leakage"]
        lines += [f"Leakage assertion against `{lk['checked_against']}`: {lk['checked']}; "
                  f"{lk['test_scans_whose_patient_is_in_training']} listed scans have a patient with another scan "
                  "in training" + (f" (allowed: {lk['patient_overlap_allowed']})." if lk["patient_overlap_allowed"] else ".")]
        if lk.get("test_scans_with_same_content_in_training"):
            lines.append(f"{lk['test_scans_with_same_content_in_training']} listed scans have the same content under "
                         f"another name in training (allowed: {lk.get('content_duplicates_allowed')}; "
                         "`same_content_in_training.txt`); they are outside the patient-clean subset.")
        lines.append("")
    if summary.get("patient_clean"):
        pc = summary["patient_clean"]
        lines += [f"## Patient-clean subset (no scan of the patient in training, IDs with the same scan content counting "
                  f"as one patient; reported next to the official rows, G-22, G-25)", "", f"{pc['n_scans']} scans scored of {pc['n_listed']} ({pc['n_patients']} patients, "
                  f"{pc['n_failed']} failed). 95 % CI: bootstrap over patients.", "",
                  "| Metric | n | Mean | 95 % CI |", "| --- | --- | --- | --- |"]
        for m, v in pc["metrics"].items():
            lines.append(f"| {m} | {v['n']} | {v['mean']:.4f} | {v['lo']:.4f} … {v['hi']:.4f} |")
        lines.append("")
    if summary.get("tooth_detection"):
        d = summary["tooth_detection"]
        lines += [f"Tooth detection (T-06, any number, IoU >= 0.5) on {d['scans']} scored scans: F1 {d['f1']:.4f} "
                  f"(precision {d['precision']:.4f}, recall {d['recall']:.4f}; {d['tp']} found, {d['fn']} missed, "
                  f"{d['fp']} extra).", ""]
    if summary.get("jaw_width_check"):
        j = summary["jaw_width_check"]
        lines += [f"Jaw check from crown widths (CONV-04 v0) on {j['scans']} correctly named scans: agrees {j['agree']} "
                  f"(a swapped name would be flagged), unsure {j['unsure']}, contradicts {j['conflict']} (false alarms).", ""]
    if summary.get("jaw_check_v1"):
        j = summary["jaw_check_v1"]
        lines += [f"Jaw check v1 (CONV-04, D-43) on {j['scans']} correctly named scans: agrees {j['agree']}, "
                  f"unverified {j['unsure']} (flag jaw_label_unverified), contradicts {j['conflict']} (false alarms).", ""]
    if repro:
        lines += [f"## Reproduction of published numbers (T-REPRO): {repro.get('_published', '')}", "",
                  "| Metric | Published | Now | Δ | Pass |",
                  "| --- | --- | --- | --- | --- |"]
        for m, r in repro.items():
            if isinstance(r, dict) and not m.startswith("_"):
                lines.append(f"| {m} | {r['published']} | {r['now']:.4f} | {r['delta']:+.4f} | "
                             f"{'yes' if r.get('pass') else ('no' if 'pass' in r else 'report')} |")
        fl = repro.get("_failures", {})
        ls = repro.get("_list", {})
        if ls and not ls.get("same_size", True):
            lines += ["", f"**The list has {ls['n_listed']} scans, the published run {ls['published_n']}**: not the same "
                          "list, so not a reproduction."]
        lines += ["", f"Failed scans: {fl.get('n_failed', 0)}; missing values: {fl.get('n_missing') or 'none'}.",
                  "", f"Reproduced: **{'yes' if repro['passed'] else 'no'}**", ""]
    (out / "summary.md").write_text("\n".join(lines), encoding="utf-8")
