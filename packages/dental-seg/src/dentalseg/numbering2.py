"""Numbering v2 (Phase 2 stage 4; D-62, D-63): fitting and offline evaluation.

The pipeline checks every numbering along the arch (``alignerseg.numbering``): the tooth regions of the
segmentation are ordered along the arch and given the best increasing sequence of arch positions. Version 1 scores
a numbering by the network's probabilities, crown widths against textbook averages, the spaces between teeth and a
hand-set cost per missing tooth; applied, it gave no gain on the Teeth3DS+ test, so it only flags. Run 2-3 showed
where both networks fail: shifted numbers where teeth are missing (K-34). Version 2 keeps the search and fits the
evidence on ground truth (``alignerseg.numbering.FittedTerms``):

- crown shape: a Gaussian per jaw and tooth type of log mesiodistal width, log buccolingual width and log crown
  height, after the patient's own scale;
- how often each tooth is missing between present teeth, and how often each tooth is the last one of a side;
- the network's weight and the decision margin, tuned on validation scans the network did not train on.

A second network ("route", candidate D of the plan) adds a review signal: a scan whose two routes disagree on a
tooth's number goes to review.

Everything here works on *records*, numbers exported per scan on the pod, with no meshes:

- ``scan_record``: per tooth region of a prediction (decimated canonical mesh, arch order) the network's class,
  area, centroid, mean class probabilities, mesiodistal and buccolingual width, height and the space to the next
  region; the pipeline's flags; and with ground truth, the full-resolution confusion of the codes (v1 view, as the
  benchmark scores) and the 3DTeethSeg tooth matches;
- ``gt_record``: the same regions from the ground truth (fitting);
- ``edge_record``: an edge-case run, with the confusion between the base run's and the case's labels on
  corresponding vertices.

A renumbering relabels whole regions, so every score that depends on the numbers alone follows from the records:
mIoU, TIA, every number correct, vertex accuracy and TIR (from the matches). Boundaries, TSA and TLA do not change.
Exact as long as the relabelling is one-to-one; when a renumbered tooth takes the number of a region too small to
be renumbered (under 8 mm2), the two merge, and the pipeline's full-resolution labels can differ from the
relabelled ones on vertices between them. The network mode is checked against the benchmark's own scores on every
scan, and v1 replayed from the records against the pipeline's own proposals.
"""

from __future__ import annotations

import csv
import itertools
import json
import math
from dataclasses import replace
from pathlib import Path

import numpy as np

from alignerseg.fdi import NUM_CLASSES, class_to_fdi
from alignerseg.numbering import (FITTED_KIND, NumberingConfig, decide_numbering, decide_numbering_v2, model_config,
                                  tooth_features)

RECORD_KIND = "dentalseg.numbering-record/1"
MODES = ("network", "v1", "v2", "v2_flag")
V1_FLAG_PREFIXES = ("numbering changed automatically", "numbering uncertain")
NUMBERING_CODE = "numbering_uncertain"      # the document code of both v1 messages (document._FLAG_RULES)
TYPES = tuple(range(1, 9))
JAWS = ("upper", "lower")
CHI2_3_999 = 16.266                          # chi-square, 3 degrees of freedom, 0.999 quantile
FIXED_METRICS = ("boundary_assd_mm", "boundary_hd95_mm", "TSA", "exp_neg_TLA", "det_tp", "det_fn", "det_fp")
CHECK_METRICS = ("miou", "tooth_miou", "accuracy", "tooth_identification", "all_gt_identified", "all_correct", "TIR",
                 "n_pred_teeth")
LICENCE_NOTE = ("fitted on ground truth of Teeth3DS+ training scans only (CC BY-NC-ND 4.0; used under Udini's "
                "written permission, docs/licenses.md); research use until adopted")


def _rl(x, nd: int) -> list:
    return np.round(np.asarray(x, dtype=np.float64), nd).tolist()


# ------------------------------------------------------------------ records (written on the pod)
def regions_of(V, F, classes, probs, min_tooth_mm2: float = 8.0) -> dict | None:
    """Tooth regions of a labelled decimated canonical mesh, in arch order from the +x end, exactly as
    ``alignerseg.numbering`` sees them (``tooth_features``)."""
    cls = np.asarray(classes, dtype=np.int64)
    tf = tooth_features(np.asarray(V, dtype=np.float64), np.asarray(F, dtype=np.int64),
                        np.where((cls >= 0) & (cls < NUM_CLASSES), cls, -1), np.asarray(probs, dtype=np.float64),
                        min_tooth_mm2)
    if tf is None:
        return None
    return {"classes": [int(c) for c in tf["classes"]], "area_mm2": _rl(tf["area"], 2),
            "centroid": _rl(tf["centroid"], 3), "probs": _rl(tf["probs"], 5), "width_mm": _rl(tf["width"], 3),
            "bl_mm": _rl(tf["bl"], 3), "h_mm": _rl(tf["h"], 3), "gap_mm": _rl(tf["gap"], 3)}


def confusion(gt_labels, pred_labels) -> dict:
    """Vertex counts per (ground-truth code, predicted code), both in the v1 view the benchmark scores (OUT-06)."""
    from .document import v1_codes

    g, p = v1_codes(np.asarray(gt_labels)), v1_codes(np.asarray(pred_labels))
    if len(g) != len(p):
        raise ValueError(f"{len(g)} ground-truth labels for {len(p)} predicted")
    return _cross(g, p, "gt", "pred")


def _cross(a, b, ka: str, kb: str) -> dict:
    a, b = np.asarray(a, dtype=np.int64), np.asarray(b, dtype=np.int64)
    ca, cb = sorted(int(x) for x in np.unique(a)), sorted(int(x) for x in np.unique(b))
    n = np.zeros((len(ca), len(cb)), dtype=np.int64)
    if len(a):
        pairs, cnt = np.unique(np.stack([a, b], 1), axis=0, return_counts=True)
        ia, ib = {c: k for k, c in enumerate(ca)}, {c: k for k, c in enumerate(cb)}
        for (x, y), c in zip(pairs, cnt):
            n[ia[int(x)], ib[int(y)]] = int(c)
    return {ka: ca, kb: cb, "n": n.tolist()}


def review_other(flags) -> bool:
    """A review flag that is not one of the v1 numbering check's own messages."""
    return any(not str(f).startswith(V1_FLAG_PREFIXES) for f in flags or [])


def scan_record(name: str, jaw: str, res: dict, route: str = "", subset: str = "", gt: dict | None = None,
                scores: dict | None = None, matches=None, pose: str = "as_estimated",
                partial_cues: dict | None = None) -> dict:
    """The record of one prediction (``Predictor.predict`` result, renumbering in "flag" mode): the regions as the
    network numbered them, the pipeline's own numbering check, its flags and, with ground truth, the confusion of
    the final labels, the 3DTeethSeg matches and the benchmark's scores (``scores``: the ``score_row`` row)."""
    from .privacy import scrub

    num = res.get("numbering") or {}
    if num.get("applied"):
        raise ValueError("numbering records need the pipeline's renumbering in 'flag' mode (the network's numbers)")
    d = res["decimated"]
    cls = d.get("classes_before_renumber")
    rep = res.get("report") or {}
    flags = [scrub(f, 200) for f in rep.get("flags", [])][:40]
    rec = {"kind": RECORD_KIND, "name": name, "jaw": jaw, "route": route, "subset": subset, "failed": 0,
           "pose": pose,
           "regions": regions_of(d["vertices"], d["faces"], d["classes"] if cls is None else cls, d["probs"]),
           "pipeline_v1": {"proposed": [[int(o), int(n)] for o, n in (num.get("proposed") or [])],
                           "margin": _finite_or_none(num.get("margin")), "gain": _finite_or_none(num.get("gain")),
                           "reason": str(num.get("reason") or "")},
           "flags": flags, "needs_review": int(bool(rep.get("needs_review"))),
           "review_other": int(review_other(flags)), "partial": 0}
    if scores is not None:
        rec["bench"] = {k: _finite_or_none(scores.get(k)) for k in CHECK_METRICS}
        rec["fixed"] = {k: _finite_or_none(scores.get(k)) for k in FIXED_METRICS}
        for k in ("jaw_v1", "orientation_uncertain"):
            if k in scores:
                rec[k] = scores[k]
    if gt is not None:
        rec["confusion"] = confusion(gt["labels"], res["labels"])
    if matches is not None:
        rec["tir_matches"] = [[int(g), int(p), int(bool(c))] for g, p, c in matches]
    if partial_cues is not None:
        rec["partial_cues"] = partial_cues
    return rec


def failed_record(name: str, jaw: str, route: str, subset: str, error: str) -> dict:
    from .privacy import scrub

    return {"kind": RECORD_KIND, "name": name, "jaw": jaw, "route": route, "subset": subset, "failed": 1,
            "error": scrub(error, 200)}


def gt_record(name: str, jaw: str, V, F, labels, subset: str = "train") -> dict:
    """Regions of the ground truth on the decimated canonical mesh (``prepare_mesh`` output, or a preprocessed
    training file): per-tooth shape samples for fitting; the classes are the truth."""
    lab = np.asarray(labels, dtype=np.int64)
    onehot = np.zeros((len(lab), NUM_CLASSES))
    ok = (lab >= 0) & (lab < NUM_CLASSES)
    onehot[np.flatnonzero(ok), lab[ok]] = 1.0
    return {"kind": RECORD_KIND, "name": name, "jaw": jaw, "route": "ground_truth", "subset": subset, "failed": 0,
            "regions": regions_of(V, F, lab, onehot)}


def gt_records_from_prepared(files, subset: str = "train", log=print) -> list[dict]:
    """GT records from preprocessed training files (``alignerseg preprocess``: decimated canonical mesh + labels)."""
    from alignerseg.preprocess import load_prepared

    out = []
    for k, f in enumerate(files, 1):
        d = load_prepared(f)
        if "labels" not in d:
            log(f"{Path(f).stem}: no labels, skipped")
            continue
        out.append(gt_record(d["name"], d["jaw"], d["vertices"], d["faces"], d["labels"], subset))
        if k % 200 == 0:
            log(f"{k}/{len(files)} ground-truth records")
    return out


def _finite_or_none(x):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def _jsonable(o):
    if isinstance(o, np.generic):
        return o.item()
    if isinstance(o, np.ndarray):
        return o.tolist()
    raise TypeError(type(o).__name__)


class RecordWriter:
    """Records appended one JSON line at a time (a crash keeps what was written)."""

    def __init__(self, path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.fh = open(path, "w", encoding="utf-8")

    def write(self, rec: dict) -> None:
        self.fh.write(json.dumps(rec, default=_jsonable, separators=(",", ":")) + "\n")
        self.fh.flush()

    def close(self) -> None:
        self.fh.close()


def read_records(path) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def write_records(records, path) -> None:
    w = RecordWriter(path)
    for r in records:
        w.write(r)
    w.close()


def features(regions: dict | None) -> dict | None:
    """The arrays ``alignerseg.numbering`` reads, from a record's regions."""
    if not regions:
        return None
    n = len(regions["classes"])
    return {"classes": np.asarray(regions["classes"], dtype=np.int64),
            "area": np.asarray(regions["area_mm2"], dtype=np.float64),
            "centroid": np.asarray(regions["centroid"], dtype=np.float64).reshape(n, 2),
            "probs": np.asarray(regions["probs"], dtype=np.float64).reshape(n, NUM_CLASSES),
            "width": np.asarray(regions["width_mm"], dtype=np.float64),
            "gap": np.asarray(regions["gap_mm"], dtype=np.float64),
            "bl": np.asarray(regions.get("bl_mm") or [np.nan] * n, dtype=np.float64),
            "h": np.asarray(regions.get("h_mm") or [np.nan] * n, dtype=np.float64)}


# ------------------------------------------------------------------ scores after a relabelling
def _relabel(codes, code_map):
    return [int((code_map or {}).get(int(c), int(c))) for c in codes]


def _merge_cols(N: np.ndarray, codes: list) -> tuple[np.ndarray, list]:
    out_codes = sorted(set(codes))
    M = np.zeros((N.shape[0], len(out_codes)))
    for j, c in enumerate(codes):
        M[:, out_codes.index(c)] += N[:, j]
    return M, out_codes


def scores(rec: dict, code_map: dict | None = None) -> dict:
    """The benchmark's scores of a record (``bench.score_row``) after relabelling the predicted codes with
    ``code_map`` ({old FDI code: new}); boundary, TSA, TLA and detection copied (a relabelling leaves them)."""
    conf = rec["confusion"]
    gt = [int(c) for c in conf["gt"]]
    N = np.asarray(conf["n"], dtype=np.float64).reshape(len(gt), len(conf["pred"]))
    M, pr = _merge_cols(N, _relabel(conf["pred"], code_map))
    n_pred = len({c for j, c in enumerate(pr) if 0 < c < 99 and M[:, j].sum() > 0})
    keep_r = [i for i, c in enumerate(gt) if c != 99]           # objects / prostheses are not scored (score_scan)
    keep_c = [j for j, c in enumerate(pr) if c != 99]
    M = M[np.ix_(keep_r, keep_c)]
    gt, pr = [gt[i] for i in keep_r], [pr[j] for j in keep_c]
    row, col = M.sum(1), M.sum(0)
    g_ix = {c: i for i, c in enumerate(gt) if row[i] > 0}
    p_ix = {c: j for j, c in enumerate(pr) if col[j] > 0}

    def iou(c):
        inter = M[g_ix[c], p_ix[c]] if c in g_ix and c in p_ix else 0.0
        u = (row[g_ix[c]] if c in g_ix else 0.0) + (col[p_ix[c]] if c in p_ix else 0.0) - inter
        return inter / u if u > 0 else float("nan")

    teeth = sorted(c for c in g_ix if c != 0)
    ious = {c: iou(c) for c in teeth}
    missed = sorted(c for c, v in ious.items() if v < 0.5)
    extra = sorted(c for c in p_ix if c != 0 and c not in g_ix)
    union = sorted(set(g_ix) | set(p_ix))
    total = M.sum()
    diag = sum(M[g_ix[c], p_ix[c]] for c in g_ix if c in p_ix)
    tia = (len(teeth) - len(missed)) / len(teeth) if teeth else float("nan")
    all_gt = float(tia == 1.0) if teeth else float("nan")
    out = {"miou": float(np.mean([iou(c) for c in union])) if union else float("nan"),
           "tooth_miou": (float(np.mean([iou(c) for c in union if c != 0])) if any(c != 0 for c in union)
                          else float("nan")),
           "accuracy": float(diag / total) if total else float("nan"),
           "tooth_identification": tia, "n_gt_teeth": len(teeth),
           "missed": " ".join(map(str, missed)), "extra": " ".join(map(str, extra)),
           "all_gt_identified": all_gt,
           "all_correct": float(all_gt == 1.0 and not extra) if teeth else float("nan"),
           "n_pred_teeth": n_pred}
    m = rec.get("tir_matches")
    if m is not None:
        hits = sum(1 for g, p, close in m if close and int(g) == int((code_map or {}).get(int(p), int(p))))
        out["TIR"] = hits / len(m) if m else 0.0
    out.update(dict(rec.get("fixed") or {}))
    return out


def small_teeth_map(rec: dict, fraction: float, code_map: dict | None = None, min_teeth: int = 3) -> dict:
    """The pipeline's small-tooth rule (``alignerseg.postprocess.drop_small_teeth``, stage 4, G-50) on a record:
    after ``code_map``, a predicted tooth with fewer full-resolution vertices than ``fraction`` x the scan's median
    predicted tooth becomes gingiva; nothing with fewer than ``min_teeth`` teeth. Returns the combined map
    {old code: new code} (``code_map`` included). Exact for the label scores; TIR, boundaries, TSA and TLA need the
    geometry (copied, as for any relabelling)."""
    conf = rec["confusion"]
    pred = [int(c) for c in conf["pred"]]
    N = np.asarray(conf["n"], dtype=np.float64).reshape(len(conf["gt"]), len(pred))
    M, codes = _merge_cols(N, _relabel(pred, code_map))
    size = {c: float(M[:, j].sum()) for j, c in enumerate(codes) if 0 < c < 99 and M[:, j].sum() > 0}
    new = {c: int((code_map or {}).get(c, c)) for c in pred}
    if fraction > 0 and len(size) >= min_teeth:
        med = float(np.median(list(size.values())))
        small = {c for c, v in size.items() if v < fraction * med}
        new = {c: (0 if n in small else n) for c, n in new.items()}
    return {c: n for c, n in new.items() if c != n}


def check_scores(rec: dict, tol: float = 1e-9) -> list[str]:
    """Differences between the record's own scores (no relabelling) and the benchmark's: [] when they agree."""
    if "confusion" not in rec or "bench" not in rec:
        return []
    s = scores(rec)
    bad = []
    for k in CHECK_METRICS:
        a, b = s.get(k), rec["bench"].get(k)
        a = None if a is None or (isinstance(a, float) and math.isnan(a)) else float(a)
        if (a is None) != (b is None) or (a is not None and abs(a - float(b)) > tol):
            bad.append(f"{k}: here {a}, bench {b}")
    return bad


def class_map_to_fdi(old_classes, new_classes, jaw: str) -> dict:
    """{old FDI code: new FDI code} for a renumbering of positional classes (regions keep their vertices)."""
    o = class_to_fdi(np.asarray(old_classes, dtype=np.int64), jaw)
    n = class_to_fdi(np.asarray(new_classes, dtype=np.int64), jaw)
    return {int(a): int(b) for a, b in zip(o, n) if a != b}


# ------------------------------------------------------------------ fitting the model
def _type_side(classes):
    c = np.asarray(classes, dtype=np.int64)
    return (c - 1) % 8 + 1, (c > 8).astype(np.int64)


def _robust_gauss(Z: np.ndarray, ridge: float = 1e-4):
    """Mean and covariance with one trimming pass (Mahalanobis beyond the chi-square 0.999 quantile)."""
    Z = np.asarray(Z, dtype=np.float64).reshape(-1, 3)
    Z = Z[np.all(np.isfinite(Z), axis=1)]
    if len(Z) < 10:
        return None, None, int(len(Z)), 0
    mu, C = Z.mean(0), np.cov(Z.T) + ridge * np.eye(3)
    d = Z - mu
    keep = np.einsum("ni,ij,nj->n", d, np.linalg.inv(C), d) <= CHI2_3_999
    if keep.sum() >= 10:
        mu, C = Z[keep].mean(0), np.cov(Z[keep].T) + ridge * np.eye(3)
    return mu.tolist(), C.tolist(), int(keep.sum()), int((~keep).sum())


def _scan_scales(per_scan, mu_md: dict) -> list[float]:
    out = []
    for t, z in per_scan:
        off = [z[i, 0] - mu_md[int(t[i])] for i in range(len(t))
               if np.isfinite(z[i, 0]) and np.isfinite(mu_md[int(t[i])])]
        out.append(float(np.median(off)) if off else 0.0)
    return out


def _fill_type8(mean: dict, cov: dict, note: list, jaw: str) -> None:
    mean[8] = (np.asarray(mean[7]) + np.array([math.log(0.95), math.log(0.95), 0.0])).tolist()
    cov[8] = (2.0 * np.asarray(cov[7])).tolist()
    note.append(f"{jaw}: too few third molars to fit; type 8 = type 7 with widths x0.95 and covariance x2")


def fit_from_gt_records(records: list[dict], source: str = "", exclude=()) -> dict:
    """The numbering v2 model from ground-truth regions (``gt_record``): per jaw and type a robust Gaussian of
    (log md, log bl, log h) after each scan's scale (median offset of its log md from the type means, refined
    twice); per type the probability of being missing between present teeth of a side, and per side the
    distribution of the last present tooth (0 = none). Counts are smoothed (missing: +0.5 / +1; last: +1 each)."""
    ex = set(exclude)
    note: list = []
    model = {"kind": FITTED_KIND, "source": source or "ground-truth regions", "licence_note": LICENCE_NOTE,
             "assumptions": note, "config": {}, "jaws": {}, "n_scans": 0}
    for jaw in JAWS:
        R = [r for r in records if r.get("jaw") == jaw and r.get("regions") and r.get("name") not in ex]
        if not R:
            continue
        per_scan, absent, present, last = [], dict.fromkeys(TYPES, 0), dict.fromkeys(TYPES, 0), dict.fromkeys(range(9), 0)
        for r in R:
            f = features(r["regions"])
            t, side = _type_side(f["classes"])
            per_scan.append((t, np.log(np.maximum(np.stack([f["width"], f["bl"], f["h"]], 1), 0.2))))
            have = [{int(x) for x, s in zip(t, side) if s == sd} for sd in (0, 1)]
            for sd in (0, 1):
                mine, other = have[sd], have[1 - sd]
                last[max(mine) if mine else 0] += 1
                for k in TYPES:
                    if any(x > k for x in mine) and (any(x < k for x in mine) or other):
                        (present if k in mine else absent)[k] += 1
        mu_md = {k: float(np.nanmean([z[i, 0] for t, z in per_scan for i in range(len(t)) if t[i] == k] or [np.nan]))
                 for k in TYPES}
        for _ in range(2):
            s = _scan_scales(per_scan, mu_md)
            mu_md = {k: float(np.nanmean([z[i, 0] - si for (t, z), si in zip(per_scan, s) for i in range(len(t))
                                          if t[i] == k] or [np.nan])) for k in TYPES}
        s = _scan_scales(per_scan, mu_md)
        mean, cov, n_type, n_trim = {}, {}, {}, {}
        for k in TYPES:
            Z = [z[i] - si for (t, z), si in zip(per_scan, s) for i in range(len(t)) if t[i] == k]
            mean[k], cov[k], n_type[k], n_trim[k] = _robust_gauss(np.array(Z) if Z else np.zeros((0, 3)))
        if mean[8] is None and mean[7] is not None:
            _fill_type8(mean, cov, note, jaw)
        missing = [k for k in TYPES if mean[k] is None]
        if missing:
            raise ValueError(f"{jaw}: too few ground-truth teeth of types {missing} to fit")
        n_last = sum(last.values())
        model["jaws"][jaw] = {
            "mean": {str(k): mean[k] for k in TYPES}, "cov": {str(k): cov[k] for k in TYPES},
            "p_missing_inner": {str(k): (absent[k] + 0.5) / (absent[k] + present[k] + 1.0) for k in TYPES},
            "p_last": {str(k): (last[k] + 1.0) / (n_last + 9.0) for k in range(9)},
            "n_scans": len(R), "n_per_type": {str(k): n_type[k] for k in TYPES},
            "n_trimmed": {str(k): n_trim[k] for k in TYPES},
            "counts_missing_inner": {str(k): [absent[k], absent[k] + present[k]] for k in TYPES},
            "counts_last": {str(k): last[k] for k in range(9)}}
        model["n_scans"] += len(R)
    return model


def fit_from_jaw_table(rows: list[dict], source: str = "", exclude=()) -> dict:
    """A first model from the jaw check's ground-truth table (``jaw/features_train_gt.csv`` of pod run 2-1): per scan
    and type 1..7 the log md, bl and h averaged over both sides, ``miss<k>`` = 1 when the type is missing on both
    sides. Coarser than ``fit_from_gt_records``: no third molars, no per-side counts, no end distribution (v1's
    hand-set ``missing_end`` stays). For checking the machinery and how well shape tells the types, before run 2-4."""
    ex = set(exclude)
    note = ["type 8 = type 7 with widths x0.95 and covariance x2 (no third molars in the table)",
            "p_missing_inner from 'missing on both sides' (the per-side frequency is not in the table)",
            "no end distribution: v1's hand-set missing_end"]
    model = {"kind": FITTED_KIND, "source": source or "jaw-check ground-truth table", "licence_note": LICENCE_NOTE,
             "assumptions": note, "config": {}, "jaws": {}, "n_scans": 0}
    for jaw in JAWS:
        R = [r for r in rows if str(r.get("jaw")) == jaw and r.get("name") not in ex]
        if not R:
            continue
        X = np.array([[[_num(r.get(f"{d}{k}")) for d in ("md", "bl", "h")] for k in range(1, 8)] for r in R])
        mu_md = np.nanmean(X[:, :, 0], axis=0)
        for _ in range(3):
            s = np.nanmedian(X[:, :, 0] - mu_md[None, :], axis=1)
            s = np.where(np.isfinite(s), s, 0.0)
            mu_md = np.nanmean(X[:, :, 0] - s[:, None], axis=0)
        Z = X - s[:, None, None]
        mean, cov, n_type, n_trim, p_in = {}, {}, {}, {}, {}
        for k in range(1, 8):
            mean[k], cov[k], n_type[k], n_trim[k] = _robust_gauss(Z[:, k - 1, :])
            miss = np.array([_num(r.get(f"miss{k}")) for r in R])
            miss = miss[np.isfinite(miss)]
            p_in[k] = float((miss.sum() + 0.5) / (len(miss) + 1.0))
        _fill_type8(mean, cov, [], jaw)
        p_in[8] = 0.5
        model["jaws"][jaw] = {"mean": {str(k): mean[k] for k in TYPES}, "cov": {str(k): cov[k] for k in TYPES},
                              "p_missing_inner": {str(k): p_in[k] for k in TYPES}, "p_last": None,
                              "n_scans": len(R), "n_per_type": {str(k): n_type.get(k, 0) for k in TYPES},
                              "n_trimmed": {str(k): n_trim.get(k, 0) for k in TYPES}}
        model["n_scans"] += len(R)
    return model


def _num(v) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return float("nan")


def save_model(model: dict, path) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(model, indent=1) + "\n", encoding="utf-8")


def load_model(path) -> dict:
    m = json.loads(Path(path).read_text(encoding="utf-8"))
    if m.get("kind") != FITTED_KIND:
        raise ValueError(f"not a numbering v2 model: {m.get('kind')!r}")
    return m


def type_confusion(model: dict, rows: list[dict]) -> dict:
    """How well crown shape alone tells the tooth type: per jaw, the type the model's Gaussians give the
    (side-averaged) md, bl and h of each type of a jaw-table row, after the row's scale. Rows: types 1..7 (true),
    columns: types 1..8 (given)."""
    from alignerseg.numbering import FittedTerms

    out = {}
    for jaw in JAWS:
        if jaw not in model.get("jaws", {}):
            continue
        terms = FittedTerms(model, jaw)
        C = np.zeros((7, 8), dtype=np.int64)
        for r in rows:
            if str(r.get("jaw")) != jaw:
                continue
            X = np.array([[_num(r.get(f"{d}{k}")) for d in ("md", "bl", "h")] for k in range(1, 8)])
            ok = np.all(np.isfinite(X), axis=1)
            if ok.sum() < 3:
                continue
            types = np.arange(1, 8)[ok]
            s = float(np.median(X[ok, 0] - terms.mean[types - 1, 0]))
            feat = {"classes": types, "width": np.exp(X[ok, 0]), "bl": np.exp(X[ok, 1]), "h": np.exp(X[ok, 2])}
            for k, best in zip(types, terms.shape_loglik(feat, math.exp(s)).argmax(1) + 1):
                C[k - 1, best - 1] += 1
        out[jaw] = C.tolist()
    return out


# ------------------------------------------------------------------ the modes
def final_classes(rec: dict, mode: str, model: dict | None = None, cfg: NumberingConfig | None = None):
    """(classes per region after ``mode``, info, numbering review flag): 'network' keeps the network's numbers
    (flag: the pipeline's own margin), 'v1' and 'v2' renumber (flag: a change or a margin under
    ``ambiguous_margin``), 'v2_flag' keeps the numbers and flags what v2 would change or finds ambiguous."""
    reg = rec.get("regions")
    if not reg:
        return [], {"reason": "no regions"}, False
    cls = [int(c) for c in reg["classes"]]
    if mode == "network":
        m = (rec.get("pipeline_v1") or {}).get("margin")
        return cls, {"margin": m}, bool(m is not None and m < NumberingConfig().ambiguous_margin)
    feat = features(reg)
    if mode == "v1":
        c = replace(cfg or NumberingConfig(), free_ends=False)
        info, new = decide_numbering(feat, rec["jaw"], c)
    elif mode in ("v2", "v2_flag"):
        if model is None:
            raise ValueError("mode v2 needs a model")
        c = model_config(model, cfg, partial=bool(rec.get("partial")))
        info, new = decide_numbering_v2(feat, rec["jaw"], model, c)
    else:
        raise ValueError(f"unknown mode {mode!r}")
    m = info.get("margin")
    ambiguous = m is not None and np.isfinite(m) and m < c.ambiguous_margin
    changed = new is not None and [int(x) for x in new] != cls
    if mode == "v2_flag":
        return cls, info, bool(ambiguous or changed)
    return (cls if new is None else [int(x) for x in new]), info, bool(ambiguous or changed)


def match_regions(ra: dict, rb: dict, max_mm: float = 4.0) -> list[tuple[int, int]]:
    """Pairs of regions of two routes on the same scan (same canonical frame), by centroid, at most ``max_mm``."""
    from scipy.optimize import linear_sum_assignment

    A = np.asarray(ra["centroid"], dtype=np.float64).reshape(-1, 2)
    B = np.asarray(rb["centroid"], dtype=np.float64).reshape(-1, 2)
    if not len(A) or not len(B):
        return []
    D = np.linalg.norm(A[:, None, :] - B[None, :, :], axis=2)
    r, c = linear_sum_assignment(D)
    return [(int(i), int(j)) for i, j in zip(r, c) if D[i, j] <= max_mm]


def disagreement(rec_a: dict, classes_a, rec_b: dict, classes_b, min_area_mm2: float = 20.0) -> dict:
    """Do two routes agree on the numbering? ``classes_*``: each route's final class per region. Disagreement: a
    matched pair of regions with different numbers, a sizeable tooth only one route found, or different poses (the
    regions are then not in one frame)."""
    if (rec_a.get("pose") or "as_estimated") != (rec_b.get("pose") or "as_estimated"):
        return {"disagree": True, "reason": "different poses", "conflicts": [], "unmatched": 0}
    ra, rb = rec_a.get("regions"), rec_b.get("regions")
    if not ra or not rb:
        return {"disagree": bool(ra) != bool(rb), "reason": "no regions in a route", "conflicts": [], "unmatched": 0}
    pairs = match_regions(ra, rb)
    conflicts = [(int(classes_a[i]), int(classes_b[j])) for i, j in pairs if int(classes_a[i]) != int(classes_b[j])]
    ia, jb = {i for i, _ in pairs}, {j for _, j in pairs}
    unmatched = (sum(1 for i, a in enumerate(ra["area_mm2"]) if i not in ia and a >= min_area_mm2)
                 + sum(1 for j, a in enumerate(rb["area_mm2"]) if j not in jb and a >= min_area_mm2))
    reason = "numbers differ" if conflicts else ("a tooth found by one route only" if unmatched else "")
    return {"disagree": bool(conflicts or unmatched), "reason": reason, "conflicts": conflicts, "unmatched": unmatched}


# ------------------------------------------------------------------ evaluation on the benchmark records
def model_for(model, route: str):
    """A model, or {route: model} (each route's network tuned on its own validation scans)."""
    if model is None or model.get("kind") == FITTED_KIND:
        return model
    return model.get(route)


def evaluate(records_by_route: dict, model: dict | None = None, modes=MODES, cfg: NumberingConfig | None = None,
             cfg_v1: NumberingConfig | None = None, fragments: float = 0.0) -> list[dict]:
    """One row per (route, mode, scan): the scores after the mode, whether it renumbered, and the review it would
    get (``needs_review``: the pipeline's other flags plus the mode's own numbering flag). With two routes also
    ``disagree`` and ``needs_review_routes`` (candidate D). Failed scans are rows with ``failed`` = 1. ``model``: one
    model or {route: model}. A mode ``<mode>+frag`` applies the small-tooth rule (``small_teeth_map``, fraction
    ``fragments``) after ``<mode>``; its review keeps the recorded flags (approximate: a dropped tooth's own flags,
    e.g. low confidence, would go)."""
    if any(m.endswith("+frag") for m in modes) and fragments <= 0:
        raise ValueError("a +frag mode needs fragments > 0")
    finals, rows = {}, []
    for route, recs in records_by_route.items():
        mdl = model_for(model, route)
        route_modes = [m for m in modes if not m.startswith("v2") or mdl is not None]
        for rec in recs:
            if "confusion" not in rec and not rec.get("failed"):
                continue
            for mode in route_modes:
                base = {"route": route, "mode": mode, "name": rec["name"], "jaw": rec.get("jaw", ""),
                        "failed": int(bool(rec.get("failed")))}
                if rec.get("failed"):
                    rows.append({**base, "error": rec.get("error", "")})
                    continue
                num_mode, frag = (mode[:-5], True) if mode.endswith("+frag") else (mode, False)
                cls, info, flag = final_classes(rec, num_mode, mdl, cfg_v1 if num_mode == "v1" else cfg)
                old = (rec.get("regions") or {}).get("classes") or []
                cmap = class_map_to_fdi(old, cls, rec["jaw"]) if cls else {}
                full = small_teeth_map(rec, fragments, cmap) if frag else cmap
                dropped = sorted(c for c, n in full.items() if n == 0 and cmap.get(c, c) != 0)
                review = bool(rec.get("review_other")) or flag
                finals[(route, mode, rec["name"])] = (rec, cls)
                m = info.get("margin")
                rows.append({**base, **scores(rec, full), "renumbered": int(bool(cmap)),
                             "changes": " ".join(f"{a}>{b}" for a, b in sorted(cmap.items())),
                             "fragments": " ".join(map(str, dropped)),
                             "margin": "" if m is None or not np.isfinite(m) else round(float(m), 3),
                             "needs_review": int(review)})
    routes = list(records_by_route)
    if len(routes) == 2:
        for r in rows:
            if r["failed"]:
                continue
            other = routes[1] if r["route"] == routes[0] else routes[0]
            mine, theirs = finals.get((r["route"], r["mode"], r["name"])), finals.get((other, r["mode"], r["name"]))
            if mine is None or theirs is None:
                r["disagree"], r["needs_review_routes"] = "", r["needs_review"]
                continue
            d = disagreement(mine[0], mine[1], theirs[0], theirs[1])
            r["disagree"] = int(d["disagree"])
            r["needs_review_routes"] = int(r["needs_review"] or d["disagree"])
    return rows


def summarize(rows: list[dict]) -> list[dict]:
    """Per (route, mode): means of the scores, renumbered scans and the review picture. ``silent``: not every number
    correct and no review flag; ``false_alarm``: every number correct and flagged."""
    out = []
    order = {m: i for i, m in enumerate(MODES)}
    for key in sorted({(r["route"], r["mode"]) for r in rows}, key=lambda k: (k[0], order.get(k[1], 9))):
        allr = [r for r in rows if (r["route"], r["mode"]) == key]
        rs = [r for r in allr if not r["failed"]]

        def mean(k, rs=rs):
            v = [float(r[k]) for r in rs if isinstance(r.get(k), (int, float)) and r[k] == r[k]]
            return float(np.mean(v)) if v else float("nan")

        wrong = [r for r in rs if r.get("all_correct") == 0.0]
        right = [r for r in rs if r.get("all_correct") == 1.0]
        d = {"route": key[0], "mode": key[1], "n": len(rs), "failed": len(allr) - len(rs)}
        for k in ("miou", "tooth_identification", "all_gt_identified", "all_correct", "TIR", "accuracy"):
            d[k] = mean(k)
        d.update(renumbered=sum(r["renumbered"] for r in rs), fragment_scans=sum(1 for r in rs if r.get("fragments")),
                 not_all_correct=len(wrong),
                 review=sum(r["needs_review"] for r in rs), silent=sum(1 for r in wrong if not r["needs_review"]),
                 false_alarm=sum(1 for r in right if r["needs_review"]))
        if any(r.get("needs_review_routes") not in ("", None) for r in rs):
            d.update(review_routes=sum(int(r.get("needs_review_routes") or 0) for r in rs),
                     silent_routes=sum(1 for r in wrong if not int(r.get("needs_review_routes") or 0)),
                     false_alarm_routes=sum(1 for r in right if int(r.get("needs_review_routes") or 0)),
                     disagree=sum(int(r.get("disagree") or 0) for r in rs))
        out.append(d)
    return out


def write_per_scan(rows: list[dict], out_dir) -> list[Path]:
    """``per_scan_<route>_<mode>.csv`` in the benchmark's columns, for ``dentalseg compare`` and the slices."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    paths = []
    for route, mode in sorted({(r["route"], r["mode"]) for r in rows}):
        rs = sorted((r for r in rows if r["route"] == route and r["mode"] == mode), key=lambda r: r["name"])
        cols = []
        for r in rs:
            cols += [c for c in r if c not in cols and c not in ("route", "mode")]
        p = out / f"per_scan_{route}_{mode}.csv"
        with open(p, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
            w.writeheader()
            w.writerows(rs)
        paths.append(p)
    return paths


def replay_checks(records_by_route: dict) -> dict:
    """Two checks that the records reproduce the pipeline: the network mode's scores equal the benchmark's on every
    scan, the network mode's review is the pipeline's, and v1 replayed from the exported features proposes what the
    pipeline proposed."""
    out = {}
    for route, recs in records_by_route.items():
        bad_scores, bad_v1, bad_review, n = [], [], [], 0
        for rec in recs:
            if rec.get("failed") or "confusion" not in rec:
                continue
            n += 1
            diff = check_scores(rec)
            if diff:
                bad_scores.append(f"{rec['name']}: {'; '.join(diff[:3])}")
            _, _, flag = final_classes(rec, "network")
            if int(bool(rec.get("review_other")) or flag) != int(rec.get("needs_review", 0)):
                bad_review.append(rec["name"])
            reg = rec.get("regions")
            if reg:
                _, new = decide_numbering(features(reg), rec["jaw"], NumberingConfig())
                got = [] if new is None else [[int(o), int(x)] for o, x in zip(reg["classes"], new) if o != x]
                want = (rec.get("pipeline_v1") or {}).get("proposed") or []
                if sorted(map(tuple, got)) != sorted(map(tuple, want)):
                    bad_v1.append(f"{rec['name']}: replay {got}, pipeline {want}")
        out[route] = {"n": n, "scores_differ": bad_scores, "v1_differs": bad_v1, "review_differs": bad_review}
    return out


# ------------------------------------------------------------------ tuning on validation records
DEFAULT_GRID = {"w_net": (0.4, 0.7, 1.0), "w_shape": (0.5, 1.0, 1.5), "min_gain": (1.0, 2.0, 3.0)}


def tune(model: dict, val_by_route: dict, grid: dict | None = None, min_scans: int = 2,
         base: NumberingConfig | None = None) -> dict:
    """The weights of numbering v2 on validation records (scans each route's network did not train on). A grid point
    scores the number of scans with every number correct, summed over the routes, then TIA. The default point (v1's
    values) stays unless another is better by at least ``min_scans`` scans and not lower in TIA: the validation
    lists are small and a one-scan difference is noise. Returns the table and the chosen values."""
    grid = grid or DEFAULT_GRID
    base = base or NumberingConfig()
    keys = list(grid)
    bare = dict(model, config={})
    table = []
    for values in itertools.product(*(grid[k] for k in keys)):
        rows = [r for r in evaluate(val_by_route, bare, modes=("v2",), cfg=replace(base, **dict(zip(keys, values))))
                if not r["failed"]]
        table.append({**dict(zip(keys, values)), "n": len(rows),
                      "all_correct": int(sum(r["all_correct"] == 1.0 for r in rows)),
                      "tia": float(np.mean([r["tooth_identification"] for r in rows])) if rows else float("nan"),
                      "renumbered": int(sum(r["renumbered"] for r in rows))})
    ref_rows = [r for r in evaluate(val_by_route, None, modes=("network", "v1")) if not r["failed"]]
    reference = {mode: {"all_correct": int(sum(r["all_correct"] == 1.0 for r in ref_rows if r["mode"] == mode)),
                        "tia": float(np.mean([r["tooth_identification"] for r in ref_rows if r["mode"] == mode]
                                             or [np.nan]))} for mode in ("network", "v1")}
    default = {k: getattr(base, k) for k in keys}
    d_row = next((t for t in table if all(t[k] == default[k] for k in keys)), None)
    best = max(table, key=lambda t: (t["all_correct"], t["tia"]))
    chosen = d_row or best
    if d_row is not None and best is not d_row and best["all_correct"] - d_row["all_correct"] >= min_scans \
            and best["tia"] >= d_row["tia"] - 1e-12:
        chosen = best
    return {"grid": table, "reference": reference, "default": default, "chosen": {k: chosen[k] for k in keys},
            "rule": f"default unless better by at least {min_scans} scans with every number correct, TIA not lower"}


def review_curve(model: dict, records_by_route: dict, margins=(0.5, 1.0, 2.0, 3.0, 4.0)) -> list[dict]:
    """The review / silent-error trade-off of v2's ambiguity margin (``ambiguous_margin``): for the user's choice."""
    out = []
    for route, recs in records_by_route.items():
        mdl = model_for(model, route)
        if mdl is None:
            continue
        bare = dict(mdl, config={})             # the tuned values come in through cfg, the margin varied
        for m in margins:
            cfg = replace(model_config(mdl), ambiguous_margin=float(m))
            for d in summarize(evaluate({route: recs}, bare, modes=("v2",), cfg=cfg)):
                out.append({"ambiguous_margin": m, **{k: d[k] for k in ("route", "n", "review", "silent", "false_alarm")}})
    return out


def prior_check(gt_records: list[dict], model, cfg: NumberingConfig | None = None) -> dict:
    """How far the model alone (shape, missing-tooth frequencies, spaces; no network) numbers ground-truth arches:
    per jaw, the share of arches whose best numbering is the true one, the share of teeth given their true number,
    and the most frequent wrong numberings (as FDI changes). Ground truth of scans the model was not fitted on."""
    out = {}
    for jaw in JAWS:
        R = [r for r in gt_records if r.get("jaw") == jaw and r.get("regions")]
        mdl = model_for(model, jaw) if isinstance(model, dict) and jaw in model else model
        if not R or mdl is None or jaw not in mdl.get("jaws", {}):
            continue
        c = replace(model_config(mdl, cfg), w_net=0.0, min_gain=0.0)
        exact, teeth, right, wrong, skipped = 0, 0, 0, {}, 0
        for r in R:
            feat = features(r["regions"])
            info, _ = decide_numbering_v2(feat, jaw, mdl, c)
            best = (info.get("features") or {}).get("best_classes")
            truth = [int(x) for x in feat["classes"]]
            if best is None:                  # fewer than 3 teeth, too many regions, a region too wide
                skipped += 1
                continue
            teeth += len(truth)
            right += sum(int(a == b) for a, b in zip(best, truth))
            if list(best) == truth:
                exact += 1
            else:
                key = " ".join(f"{a}>{b}" for a, b in sorted(class_map_to_fdi(truth, best, jaw).items()))
                wrong[key] = wrong.get(key, 0) + 1
        out[jaw] = {"n": len(R) - skipped, "skipped": skipped, "exact": exact, "teeth": teeth, "teeth_right": right,
                    "most_frequent_errors": sorted(wrong.items(), key=lambda kv: -kv[1])[:8]}
    return out


# ------------------------------------------------------------------ edge-case records
def _regions_of_result(res: dict):
    d = (res or {}).get("decimated") or {}
    if not d:
        return None
    cls = d.get("classes_before_renumber")
    return regions_of(d["vertices"], d["faces"], d["classes"] if cls is None else cls, d["probs"])


def edge_record(case, doc: dict, base_doc: dict | None, route: str, outcome: dict) -> dict:
    """The record of one edge-case run (``edgesuite.run_cases``): the case's regions, its document's review codes,
    and what the offline check needs: the cross table of the base run's and the case's labels on corresponding
    vertices (mirror, density, mesh defects), or the confusion against the case's ground truth (crops, real slices)."""
    from . import edgesuite as es

    res = doc.get("_result") or {}
    rec = {"kind": RECORD_KIND, "name": case.case_id, "jaw": doc.get("jaw", ""), "route": route, "subset": "edge",
           "ec": case.ec, "case_kind": case.kind, "base": case.base, "failed": 0,
           "pose": doc.get("_pose") or "as_estimated", "regions": _regions_of_result(res),
           "pipeline_v1": {"margin": _finite_or_none((res.get("numbering") or {}).get("margin"))},
           "review_codes": sorted(es.review_codes(doc)), "refused": int(es.refused(doc)),
           "partial": int(bool((doc.get("scene") or {}).get("partial"))),
           "outcome_pipeline": outcome.get("outcome", ""), "detail_pipeline": str(outcome.get("detail", ""))[:200]}
    if doc.get("_partial_cues") is not None:
        rec["partial_cues"] = doc["_partial_cues"]
    labels = np.asarray(doc.get("labels") or [], dtype=np.int64)
    usable = not es.refused(doc) and len(labels) == len(case.V)
    relative = case.kind in ("mirror", "subdivide", "decimate") or case.ec == "EC-23"
    if relative and usable and base_doc is not None and not es.refused(base_doc):
        theirs, mine = es.corresponding(case, labels, base_doc)
        rec["pair"] = _cross(theirs, mine, "base", "case")
    elif not relative and usable and case.gt is not None and case.kind not in ("units", "jaw_swap", "impression"):
        rec["confusion"] = confusion(case.gt, labels)
    return rec


def edge_base_record(name: str, doc: dict, route: str) -> dict:
    from . import edgesuite as es

    res = doc.get("_result") or {}
    return {"kind": RECORD_KIND, "name": name, "jaw": doc.get("jaw", ""), "route": route, "subset": "edge_base",
            "failed": 0, "pose": doc.get("_pose") or "as_estimated", "regions": _regions_of_result(res),
            "pipeline_v1": {"margin": _finite_or_none((res.get("numbering") or {}).get("margin"))},
            "review_codes": sorted(es.review_codes(doc)), "refused": int(es.refused(doc))}


def _majority(N: np.ndarray, rows: list, cols: list) -> dict:
    """Code of the base -> majority code of the case (``edgesuite._majority_map`` from a cross table)."""
    return {c: int(cols[int(np.argmax(N[i]))]) for i, c in enumerate(rows) if 0 < c < 255 and N[i].sum() > 0}


def _relabelled_pair(pair: dict, map_base: dict, map_case: dict):
    N = np.asarray(pair["n"], dtype=np.float64).reshape(len(pair["base"]), len(pair["case"]))
    M, cols = _merge_cols(N, _relabel(pair["case"], map_case))
    Mt, rows = _merge_cols(M.T, _relabel(pair["base"], map_base))
    return Mt.T, rows, cols


def evaluate_edges(records: list[dict], model: dict | None = None, modes=MODES, cfg: NumberingConfig | None = None,
                   route: str = "") -> list[dict]:
    """Edge-case outcomes after each mode, judged as ``edgesuite.judge`` does: mirror (numbers mirrored) and density
    or mesh defects (numbers kept) against the base run after the same mode; crops and real slices against ground
    truth. The review codes are the document's with the v1 numbering code replaced by the mode's. Cases whose
    verdict does not depend on the numbers (units, jaw name, impressions, refusals) keep the pipeline's outcome."""
    from . import edgesuite as es

    model = model_for(model, route) if route else model
    modes = [m for m in modes if not m.startswith("v2") or model is not None]
    bases = {r["name"]: r for r in records if r.get("subset") == "edge_base"}
    out = []
    for rec in (r for r in records if r.get("subset") == "edge"):
        for mode in modes:
            row = {"route": route or rec.get("route", ""), "mode": mode, "ec": rec["ec"], "kind": rec["case_kind"],
                   "case": rec["name"], "base": rec.get("base", "")}
            if "pair" not in rec and "confusion" not in rec:
                out.append({**row, "outcome": rec["outcome_pipeline"], "detail": "pipeline outcome (not numbering)"})
                continue
            if rec["ec"] == "EC-23" and rec["outcome_pipeline"] == "fail_silent" \
                    and "without a repair log" in rec.get("detail_pipeline", ""):
                out.append({**row, "outcome": "fail_silent", "detail": "labels lost without a repair log"})
                continue
            cls, _, flag = final_classes(rec, mode, model, cfg)
            old = (rec.get("regions") or {}).get("classes") or []
            map_case = class_map_to_fdi(old, cls, rec["jaw"]) if cls else {}
            codes = set(rec.get("review_codes") or []) - {NUMBERING_CODE}
            if flag:
                codes.add(NUMBERING_CODE)
            if "pair" in rec:
                b = bases.get(rec["base"])
                if b is None:
                    out.append({**row, "outcome": "not_scored", "detail": "no base record"})
                    continue
                bcls, _, _ = final_classes(b, mode, model, cfg)
                bold = (b.get("regions") or {}).get("classes") or []
                map_base = class_map_to_fdi(bold, bcls, b["jaw"]) if bcls else {}
                maj = _majority(*_relabelled_pair(rec["pair"], map_base, map_case))
                if rec["case_kind"] == "mirror":
                    bad = sorted(c for c, k in maj.items() if int(es.mirror_fdi([c])[0]) != k)
                    want = es.NUMBERING_FLAGS
                else:
                    bad = sorted(c for c, k in maj.items() if k != c)
                    want = None
                ok, detail = not bad, ("consistent with the base run" if not bad else f"numbers differ for {bad}")
            else:
                s = scores(rec, map_case)
                ok = s["all_correct"] == 1.0
                detail = "numbering correct" if ok else f"missed {s['missed']}, extra {s['extra']}"
                want = ({NUMBERING_CODE} if rec["ec"] == "EC-01" else
                        {"partial_scan", NUMBERING_CODE} if rec["ec"] == "EC-18" else None)
                if rec["ec"] == "EC-18" and not ok and rec.get("partial"):
                    out.append({**row, "outcome": "fail_flagged", "detail": "partial scan detected; " + detail})
                    continue
            if ok:
                outcome = "pass"
            else:
                outcome = "fail_flagged" if (codes & set(want) if want else codes) else "fail_silent"
            out.append({**row, "outcome": outcome, "detail": detail})
    return out


def edge_summary(rows: list[dict]) -> list[dict]:
    """Per (route, mode, EC row): the suite's own verdict (``edgesuite.score``) on the offline outcomes."""
    from . import edgesuite as es

    out = []
    for route, mode in sorted({(r["route"], r["mode"]) for r in rows}):
        rs = [{"ec": r["ec"], "kind": r["kind"], "outcome": r["outcome"]} for r in rows
              if r["route"] == route and r["mode"] == mode]
        out += [{"route": route, "mode": mode, **s} for s in es.score(rs)]
    return out


def edge_checks(records: list[dict], rows: list[dict]) -> list[str]:
    """Cases whose offline outcome in the network mode differs from the pipeline's: [] when the records reproduce
    the suite."""
    # a real scan can be a case of several rows (EC-01, EC-07, EC-31 share scans): key by row and case
    want = {(r["ec"], r["case_kind"], r["name"]): r.get("outcome_pipeline") for r in records
            if r.get("subset") == "edge"}
    out = []
    for r in rows:
        w = want.get((r["ec"], r["kind"], r["case"]))
        if r["mode"] == "network" and w and r["outcome"] != w:
            out.append(f"{r['ec']} {r['case']}: offline {r['outcome']}, pipeline {w}")
    return out


# ------------------------------------------------------------------ report
def _f(x, nd: int = 4) -> str:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return str(x)
    return "-" if math.isnan(v) else f"{v:.{nd}f}"


def write_report(path, summary: list[dict], checks: dict | None = None, edge: list[dict] | None = None,
                 edge_diff: list[str] | None = None, model: dict | None = None,
                 title: str = "Numbering v2: offline evaluation", prior: dict | None = None) -> None:
    L = [f"# {title}", ""]
    models = {"": model} if model and model.get("kind") == FITTED_KIND else dict(model or {})
    for route, m in models.items():
        L += [f"Model{' of ' + route if route else ''}: {m.get('source', '')}; {m.get('n_scans', 0)} ground-truth "
              f"scans; tuned values {json.dumps(m.get('config') or {}, sort_keys=True)}.", ""]
        if m.get("assumptions"):
            L += ["Assumptions: " + "; ".join(m["assumptions"]) + ".", ""]
    if checks:
        L += ["## Records against the pipeline", "",
              "| route | scans | network-mode scores = benchmark | network-mode review = pipeline | "
              "v1 replayed = pipeline's proposals |", "|---|---|---|---|---|"]

        def cnt(x):
            return "all" if not x else f"{len(x)} differ"

        for route, c in checks.items():
            L.append(f"| {route} | {c['n']} | {cnt(c['scores_differ'])} | {cnt(c.get('review_differs'))} | "
                     f"{cnt(c['v1_differs'])} |")
        L.append("")
    L += ["## Benchmark scans", "",
          "`silent`: not every number correct and no review flag; `false alarm`: every number correct, yet flagged. "
          "With two routes, `+routes` adds their disagreement as a review flag.", "",
          "| route | mode | n | mIoU | TIA | every number correct | TIR | renumbered | review | silent | false alarm | "
          "+routes review | +routes silent | +routes false alarm |", "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for d in summary:
        L.append(f"| {d['route']} | {d['mode']} | {d['n']} | {_f(d['miou'])} | {_f(d['tooth_identification'])} | "
                 f"{_f(d['all_correct'])} | {_f(d['TIR'])} | {d['renumbered']} | {d['review']} | {d['silent']} | "
                 f"{d['false_alarm']} | {d.get('review_routes', '-')} | {d.get('silent_routes', '-')} | "
                 f"{d.get('false_alarm_routes', '-')} |")
    frag = [d for d in summary if d["mode"].endswith("+frag")]
    if frag:
        L += ["", "`+frag`: the small-tooth rule after the mode (a predicted tooth under the given fraction of the "
              "scan's median tooth becomes gingiva). mIoU, TIA and every number correct are exact; TIR is approximate "
              "(the tooth matching is not redone); the review keeps the recorded flags. Scans with a dropped tooth: "
              + "; ".join(f"{d['route']} {d['mode']} {d['fragment_scans']}" for d in frag) + "."]
    if edge:
        L += ["", "## Edge-case rows", "", "| route | mode | row | n | pass | flagged | silent | status |",
              "|---|---|---|---|---|---|---|---|"]
        for e in edge:
            L.append(f"| {e['route']} | {e['mode']} | {e['ec']} | {e['n']} | {e['pass']} | {e['fail_flagged']} | "
                     f"{e['fail_silent']} | {e['status']} |")
        if edge_diff is not None:
            L += ["", f"Network mode against the suite's own outcomes: {'all equal' if not edge_diff else str(len(edge_diff)) + ' differ'}."]
    if prior:
        L += ["", "## The model alone on held-out ground truth (no network)", "",
              "| jaw | arches | numbering exact | teeth right | most frequent errors |", "|---|---|---|---|---|"]
        for jaw, d in prior.items():
            errs = "; ".join(f"{k} ({v})" for k, v in d["most_frequent_errors"][:4])
            L.append(f"| {jaw} | {d['n']} | {d['exact']} ({d['exact'] / max(d['n'], 1):.1%}) | "
                     f"{d['teeth_right']} of {d['teeth']} | {errs} |")
    Path(path).write_text("\n".join(L) + "\n", encoding="utf-8")
