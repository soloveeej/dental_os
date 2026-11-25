"""Stage 6 of Phase 2 (docs/phase2/PLAN_uk.md §3; runbook docs/phase2/clinic_test_uk.md): the clinic test on the
clinic Mac's CPU. Clinic scans never leave the Mac (G-06); what may leave is the zip of aggregates and per-scan rows
under the anonymised names, after the privacy scan with the deny list of the private tables (NFR-07).

The clinician-reviewed test scans of the collect output go through the product - the code path and the defaults of
``dentalseg predict`` (``cli.predict_one``) - once per network ("route"), and the documents are scored against the
reviewed labels:

* T-01…T-04, T-06: ``bench.score_row`` on the document's labels, as the benchmark scores the 600; means with a 95 %
  CI from a bootstrap over patients; T-03 also by the number of teeth in the reviewed label (thresholds.md).
* OUT-50, bad scan: not every number correct (T-03's ``all_correct``: a reference tooth without a prediction of the
  same number at IoU >= 0.5, or an extra predicted tooth) or a spill beyond X (T-17, ``spill``). X is what every
  document records in ``quality.bad_scan_definition``, provisional until the calibration batch is labelled twice.
* T-14: recall of the bad scans by the flags and precision of the flags - a scan is flagged when any of its flags
  has severity review or refuse - with and without the second route (G-49); also the review / silent / false-alarm
  counts of ``numbering-eval`` (silent: not every number correct and no flag).
* OUT-49: every predicted tooth's confidence against its event (the correct number and IoU >= 0.90 against the
  reviewed label): reliability table and ECE. The documents' confidences are raw (``calibrated: false``) and there
  is no per-scan confidence (``confidence_scan`` null), so this measures what a calibration would start from.
* T-13: jaw flags on the correctly named scans (false alarms) and on the same predictions under the swapped name
  (``pipeline.jaw_check``: the network's positional classes do not depend on the name, G-24) - each should be flagged.
* §9 runtime: seconds per scan as the document records them (the second route included when it runs), against the
  brief's <= 90 s on a CPU for a 1 M-face scan.

At n = 30 every number is indicative (T-21): shown with its CI next to the target, never a pass or a fail."""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from alignerseg.splits import patient_of

EVENT_IOU = 0.90            # OUT-49 (brief §4): a tooth's event is its correct number with IoU >= 0.90
ECE_BINS = 10               # EV-31: equal-width confidence bins of the reliability table (engineering, provisional)
SPILL_PERCENTILE = 99       # T-17: the spill distance is the 99th percentile of a tooth's spill (a robust maximum)
FLAGGING = ("review", "refuse")                     # severities that put a scan in front of a person
JAW_FLAGS = ("jaw_label_conflict", "jaw_label_unverified")
SECOND_ROUTE_FLAG = "second_route_disagrees"
CPU_SECONDS = 90.0          # brief §9 runtime row: <= 90 s on a CPU for a 1 M-face scan
REVIEWED = ("reviewed",)

# what the report shows next to each number: the clinic targets of docs/thresholds.md (T-01…T-06, T-14; a test ties
# these strings to that file). Indicative at n = 30 (T-21): a target is shown, never a verdict.
TARGETS = {
    "miou": ("T-01", "≥ 0.88 clinic"),
    "tooth_identification": ("T-02", "≥ 0.96 clinic"),
    "all_correct": ("T-03", "≥ 90 % overall"),
    "boundary_assd_mm": ("T-04", "≤ 0.15 mm"),
    "boundary_hd95_mm": ("T-04", "≤ 1.0 mm"),
    "tooth_detection": ("T-06", "≥ 0.99 full-arch scans"),
    "flag_recall": ("T-14", "recall ≥ 0.80"),
    "flag_precision": ("T-14", "precision ≥ 0.60"),
}
METRICS = ("miou", "tooth_identification", "all_gt_identified", "all_correct", "boundary_assd_mm",
           "boundary_hd95_mm", "TSA", "exp_neg_TLA", "TIR")
PER_SCAN_FIELDS = ["name", "route", "failed", "error", "jaw", "jaw_reviewed", "n_faces", "seconds", "refused",
                   "deferred", "flagged", "flagged_without_second", "flags", "second_route", "second_route_agrees",
                   "n_gt_teeth", "n_pred_teeth", "missed", "extra", *METRICS, "tooth_miou", "accuracy",
                   "det_tp", "det_fp", "det_fn", "spill_gingival_mm", "spill_interproximal_mm", "bad", "bad_reasons",
                   "jaw_swapped", "jaw_swapped_decision", "jaw_swapped_flagged"]
TEETH_FIELDS = ["name", "route", "code", "confidence", "iou", "in_reference", "event"]
LIST_FIELDS = ["name", "patient", "jaw", "status", "tags", "included", "reason"]


def _num(x):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(v) else v


def read_csv(path) -> list[dict]:
    with open(path, newline="", encoding="utf-8-sig") as fh:
        return list(csv.DictReader(fh))


def write_csv(rows: list[dict], path, fields: list[str]) -> None:
    cols = list(fields) + [c for r in rows for c in r if c not in fields]
    cols = list(dict.fromkeys(cols))
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


# --------------------------------------------------------------------------------------------- the test list
def test_list(labels_root, selection_csv, statuses=REVIEWED) -> list[dict]:
    """One row per scan of the selection's test subset (``alignerseg select``: subset ``test``; the other visits of
    the test patients, ``held_out``, are not part of it): included 1 when the collect output holds its labels with
    one of ``statuses`` (the label's effective status, as ``collect`` reads it) and no ``deferred`` tag; otherwise
    0 and the reason. Raises ValueError when the selection has no test scan."""
    from alignerseg.collect import effective_status
    from alignerseg.fdi import normalize_jaw
    from alignerseg.io import read_labels_json

    from .bench import scan_sources

    test = sorted({r["name"] for r in read_csv(selection_csv) if (r.get("subset") or "").strip() == "test"})
    if not test:
        raise ValueError(f"{Path(selection_csv).name} has no scan in subset 'test' (alignerseg select)")
    sources = scan_sources([labels_root])
    rows = []
    for name in test:
        row = {"name": name, "patient": patient_of(name), "jaw": "", "status": "", "tags": "", "included": 0,
               "reason": ""}
        src = sources.get(name)
        if src is None:
            row["reason"] = "not in the collect output (labels not returned or not accepted)"
            rows.append(row)
            continue
        d = read_labels_json(src[2])
        status, _ = effective_status(d.get("meta") or {})
        tags = [t for t in d.get("tags") or []]
        try:
            jaw = normalize_jaw(str(d.get("jaw") or ""))
        except Exception:  # noqa: BLE001 - an unreadable jaw is reported, not guessed
            jaw = ""
        row.update(jaw=jaw, status=status or "none", tags=" ".join(tags))
        if "deferred" in tags:
            row["reason"] = "tagged deferred: outside the MVP (primary teeth, full braces)"
        elif status not in statuses:
            row["reason"] = (f"status {status or 'none'}: not clinician-reviewed" if tuple(statuses) == REVIEWED
                             else f"status {status or 'none'} not among {', '.join(statuses)}")
        else:
            row["included"] = 1
        rows.append(row)
    return rows


# --------------------------------------------------------------------------------------------- T-17, OUT-50
def spill(V, F, gt, pred) -> dict:
    """T-17 spill distances (mm). The spill of a predicted tooth is its vertices that are gingiva or another tooth in
    the reviewed label; its distance is the 99th percentile of their distances to the reference boundary of that
    tooth - the tooth-gingiva part and the tooth-tooth part separately. The reference boundary is the midpoints of
    the reference label's edges between that tooth and the gingiva (or another tooth). Both labellings in v1 codes:
    teeth 1..98; a construction (99) in either is not scored. Only teeth the reference also has: an extra or a
    renumbered tooth makes the scan bad through ``all_correct`` already. Returns the per-tooth values and the scan's
    maxima (None when nothing spills)."""
    from alignerseg.geometry import unique_edges

    V = np.asarray(V, dtype=np.float64)
    gt, pred = np.asarray(gt, dtype=np.int64), np.asarray(pred, dtype=np.int64)
    e = unique_edges(np.asarray(F, dtype=np.int64))
    a, b = e[:, 0], e[:, 1]

    def tooth(x):
        return (x > 0) & (x < 99)

    mid = 0.5 * (V[a] + V[b])
    ends = {"gingival": ([], []), "interproximal": ([], [])}       # kind -> (tooth codes, edge indices)
    for x, y in ((a, b), (b, a)):
        gx, gy = gt[x], gt[y]
        for kind, m in (("gingival", tooth(gx) & (gy == 0)), ("interproximal", tooth(gx) & tooth(gy) & (gx != gy))):
            ends[kind][0].append(gx[m])
            ends[kind][1].append(np.flatnonzero(m))
    ref = {}
    for kind, (codes, idx) in ends.items():
        codes, idx = np.concatenate(codes), np.concatenate(idx)
        ref[kind] = {int(c): np.unique(idx[codes == c]) for c in np.unique(codes)}
    scored = (gt != 99) & (pred != 99)
    per = []
    for c in sorted(int(x) for x in np.unique(pred[tooth(pred)]) if (gt == x).any()):
        own = (pred == c) & scored & (gt != c)
        whole = np.union1d(ref["gingival"].get(c, np.zeros(0, int)), ref["interproximal"].get(c, np.zeros(0, int)))
        row = {"code": c}
        for kind, m in (("gingival", own & (gt == 0)), ("interproximal", own & tooth(gt))):
            idx = np.flatnonzero(m)
            edges = ref[kind].get(c)
            edges = edges if edges is not None and len(edges) else whole
            row[f"n_{kind}"] = len(idx)
            if len(idx) and len(edges):
                d, _ = cKDTree(mid[edges]).query(V[idx])
                row[f"{kind}_mm"] = float(np.percentile(d, SPILL_PERCENTILE))
            else:
                row[f"{kind}_mm"] = None
        per.append(row)

    def top(key):
        vals = [p[key] for p in per if p[key] is not None]
        return max(vals) if vals else None

    return {"teeth": per, "gingival_mm": top("gingival_mm"), "interproximal_mm": top("interproximal_mm")}


def bad_scan(row: dict, x_g: float | None = None, x_t: float | None = None) -> tuple:
    """OUT-50: (1 bad / 0 not bad / "" undecidable, reasons). Bad = not every number correct (``all_correct``) or a
    spill beyond X_g (onto the gingiva) or X_t (onto a neighbouring tooth); X defaults to the provisional values every
    document records (T-17, G-11)."""
    from .document import SPILL_GINGIVAL_MM, SPILL_INTERPROXIMAL_MM

    x_g = SPILL_GINGIVAL_MM if x_g is None else x_g
    x_t = SPILL_INTERPROXIMAL_MM if x_t is None else x_t
    ac = _num(row.get("all_correct"))
    if ac is None:
        return "", "undecidable: no tooth in the reviewed label"
    why = []
    if ac < 1:
        parts = []
        if row.get("missed"):
            parts.append(f"reference teeth without a same-number prediction: {row['missed']}")
        if row.get("extra"):
            parts.append(f"extra predicted teeth: {row['extra']}")
        why.append("not every number correct" + (f" ({'; '.join(parts)})" if parts else ""))
    g, t = _num(row.get("spill_gingival_mm")), _num(row.get("spill_interproximal_mm"))
    if g is not None and g > x_g:
        why.append(f"spill onto the gingiva {g:.2f} mm > X_g {x_g} mm")
    if t is not None and t > x_t:
        why.append(f"spill onto a neighbouring tooth {t:.2f} mm > X_t {x_t} mm")
    return int(bool(why)), "; ".join(why)


# --------------------------------------------------------------------------------------------- one document
def score_document(doc: dict, V, F, gt: dict) -> tuple[dict, list[dict]]:
    """The per-scan row (without name and route) and the per-tooth rows of one 2.0 document against the reviewed
    labels ``gt`` (``read_labels_json``) of the same mesh. A refused document is a failure: listed, not scored."""
    from alignerseg.fdi import normalize_jaw

    from .bench import score_row
    from .document import v1_codes
    from .v1map import v1_code

    flags = (doc.get("quality") or {}).get("flags") or []
    codes = sorted({f["code"] for f in flags if f.get("severity") in FLAGGING})
    refused = sorted({f["code"] for f in flags if f.get("severity") == "refuse"})
    route = (doc.get("provenance") or {}).get("second_route")
    try:
        jaw_ref = normalize_jaw(str(gt.get("jaw") or ""))
    except Exception:  # noqa: BLE001
        jaw_ref = ""
    row = {"jaw": doc.get("jaw", ""), "jaw_reviewed": jaw_ref, "n_faces": len(F),
           "seconds": round(float((doc.get("provenance") or {}).get("runtime_s") or 0.0), 2),
           "refused": " ".join(refused), "deferred": (doc.get("meta") or {}).get("deferred_reason") or "",
           "flagged": int(bool(codes)), "flagged_without_second": int(bool(set(codes) - {SECOND_ROUTE_FLAG})),
           "flags": " ".join(codes), "second_route": (route or {}).get("name", ""),
           "second_route_agrees": "" if route is None else int(bool(route.get("agrees")))}
    if refused:
        row.update(failed=1, error=f"refused ({' '.join(refused)}): no labelling to score")
        return row, []
    labels = np.asarray(doc["labels"], dtype=np.int64)
    if len(labels) != len(gt["labels"]):
        raise ValueError(f"{len(labels)} predicted labels for {len(gt['labels'])} reviewed ones: not the same mesh")
    s = score_row(V, F, gt, labels)
    row.update({k: v for k, v in s.items() if k != "tir_matches"})
    g1, p1 = v1_codes(gt["labels"]), v1_codes(labels)
    sp = spill(V, F, g1, p1)
    row.update(spill_gingival_mm="" if sp["gingival_mm"] is None else round(sp["gingival_mm"], 3),
               spill_interproximal_mm="" if sp["interproximal_mm"] is None else round(sp["interproximal_mm"], 3))
    row["bad"], row["bad_reasons"] = bad_scan(row)
    skip = (g1 == 99) | (p1 == 99)
    teeth = []
    for t in doc.get("teeth") or []:
        c = v1_code(int(t["code"]))
        if not 0 < c < 99:
            continue
        conf = ((t.get("confidence") or {}).get("value"))
        P, G = (p1 == c) & ~skip, (g1 == c) & ~skip
        union = int((P | G).sum())
        iou = float((P & G).sum() / union) if union else 0.0
        teeth.append({"code": c, "confidence": "" if conf is None else round(float(conf), 4), "iou": round(iou, 4),
                      "in_reference": int(G.any()), "event": int(iou >= EVENT_IOU)})
    return row, teeth


def safe_error(exc, *paths) -> str:
    """An error message for the rows that may leave the Mac: the folders of ``paths`` (the Mac's own paths, which
    can carry a user name) removed, dates scrubbed, cut to 160 characters."""
    from .privacy import scrub

    msg = str(exc)
    for p in paths:
        if p:
            p = Path(p)
            for x in sorted({str(p), str(p.resolve()), str(p.parent), str(p.parent.resolve())}, key=len, reverse=True):
                if len(x) > 1:
                    msg = msg.replace(x, "<folder>")
    return f"{type(exc).__name__}: {scrub(msg, 160)}"


def score_route(docs_dir, sources: dict, names, route: str, swapped: dict | None = None) -> tuple[list, list]:
    """Per-scan and per-tooth rows of one route: the documents in ``docs_dir`` against the reviewed labels
    (``sources``: ``bench.scan_sources`` of the collect output). A scan without a document, or one that cannot be
    scored, is a failed row - never dropped. ``swapped``: name -> the jaw check under the swapped name."""
    from .bench import load_scan

    rows, teeth = [], []
    for name in names:
        row = {"name": name, "route": route, "failed": 0, "error": ""}
        try:
            p = Path(docs_dir) / f"{name}.json"
            if not p.exists():
                raise FileNotFoundError("no document: the prediction failed (see the run's log)")
            doc = json.loads(p.read_text(encoding="utf-8"))
            V, F, gt, _ = load_scan(sources[name])
            r, t = score_document(doc, V, F, gt)
            row.update(r)
            teeth += [{"name": name, "route": route, **x} for x in t]
        except Exception as exc:  # noqa: BLE001 - one bad scan is a failed row, never a stopped test
            row.update(failed=1, error=safe_error(exc, docs_dir, *(sources.get(name) or ())[1:3]))
        sw = (swapped or {}).get(name)
        if sw:
            row.update(jaw_swapped=sw["jaw"], jaw_swapped_decision=sw["decision"], jaw_swapped_flagged=sw["flagged"])
        rows.append(row)
    return rows, teeth


def swapped_jaw_check(res: dict, jaw: str) -> dict:
    """T-13 on a clinic prediction: the jaw check (CONV-04 v1, as ``predict_scan`` runs it) under the other jaw's
    name. The positional classes do not depend on the name (G-24), so this is the check a swapped name would get."""
    from .pipeline import jaw_check

    other = "lower" if jaw == "upper" else "upper"
    flag, out = jaw_check(res, other)
    return {"jaw": other, "decision": out.get("decision", ""), "flagged": int(flag is not None)}


# --------------------------------------------------------------------------------------------- statistics
def clopper_pearson(k: int, n: int, alpha: float = 0.05) -> tuple[float, float]:
    """Exact two-sided (1 - alpha) interval of a rate k / n (T-21's example: 27 of 30 gives 0.735 … 0.979)."""
    from scipy.stats import beta

    if n <= 0:
        return float("nan"), float("nan")
    lo = 0.0 if k == 0 else float(beta.ppf(alpha / 2, k, n - k + 1))
    hi = 1.0 if k == n else float(beta.ppf(1 - alpha / 2, k + 1, n - k))
    return lo, hi


def rate(k: int, n: int) -> dict:
    lo, hi = clopper_pearson(k, n)
    return {"k": int(k), "n": int(n), "rate": k / n if n else float("nan"), "lo": lo, "hi": hi}


def ece(conf, event, bins: int = ECE_BINS) -> tuple[float, list[dict]]:
    """Expected calibration error over equal-width confidence bins and the reliability table (per bin: teeth, mean
    confidence, observed rate of the event)."""
    conf = np.clip(np.asarray(conf, dtype=np.float64), 0.0, 1.0)
    ev = np.asarray(event, dtype=np.float64)
    if not len(conf):
        return float("nan"), []
    idx = np.minimum((conf * bins).astype(int), bins - 1)
    total, table = 0.0, []
    for k in range(bins):
        m = idx == k
        row = {"from": k / bins, "to": (k + 1) / bins, "n": int(m.sum())}
        if m.any():
            row.update(confidence=float(conf[m].mean()), observed=float(ev[m].mean()))
            total += m.sum() / len(conf) * abs(row["confidence"] - row["observed"])
        table.append(row)
    return float(total), table


def ece_bootstrap(conf, event, groups, n_boot: int = 2000, seed: int = 0) -> tuple[float, float]:
    """95 % CI of the ECE from a bootstrap over patients (the teeth of a patient move together)."""
    conf, event = np.asarray(conf, dtype=np.float64), np.asarray(event, dtype=np.float64)
    by = {}
    for i, g in enumerate(groups):
        by.setdefault(g, []).append(i)
    idx = [np.asarray(v) for v in by.values()]
    if len(idx) < 2:
        return float("nan"), float("nan")
    rng = np.random.default_rng(seed)
    vals = []
    for _ in range(n_boot):
        pick = np.concatenate([idx[j] for j in rng.integers(0, len(idx), len(idx))])
        vals.append(ece(conf[pick], event[pick])[0])
    lo, hi = np.percentile(vals, [2.5, 97.5])
    return float(lo), float(hi)


def _strata(n):
    if n >= 14:
        return "≥ 14 teeth"
    if n >= 11:
        return "11–13 teeth (1–3 missing)"
    return "≤ 10 teeth"


def summarize_route(rows: list[dict], teeth: list[dict], n_boot: int = 5000, seed: int = 0) -> dict:
    """Everything the report shows for one route (see the module docstring)."""
    from .compare import cluster_bootstrap

    def failed(r):
        return bool(int(r.get("failed") or 0))

    scored = [r for r in rows if not failed(r)]
    s = {"n_listed": len(rows), "n_scored": len(scored), "n_patients": len({patient_of(r["name"]) for r in scored}),
         "failed": [{"name": r["name"], "error": r.get("error", "")} for r in rows if failed(r)],
         "deferred": sorted(r["name"] for r in scored if r.get("deferred")), "metrics": {}}
    for m in METRICS:
        vals = {r["name"]: v for r in scored if (v := _num(r.get(m))) is not None}
        if vals:
            mean, lo, hi = cluster_bootstrap(vals, n_boot, seed)
            s["metrics"][m] = {"mean": mean, "lo": lo, "hi": hi, "n": len(vals)}
    strata = {}
    for r in scored:
        n, ac = _num(r.get("n_gt_teeth")), _num(r.get("all_correct"))
        if n is not None and ac is not None:
            strata.setdefault(_strata(int(n)), []).append(ac)
    s["all_correct_by_teeth"] = {k: rate(int(sum(v)), len(v)) for k, v in sorted(strata.items())}
    det = [r for r in scored if _num(r.get("det_tp")) is not None]
    if det:
        tp, fp, fn = (int(sum(_num(r[k]) for r in det)) for k in ("det_tp", "det_fp", "det_fn"))
        s["tooth_detection"] = {"scans": len(det), "tp": tp, "fp": fp, "fn": fn,
                                "precision": tp / max(tp + fp, 1), "recall": tp / max(tp + fn, 1),
                                "f1": 2 * tp / max(2 * tp + fp + fn, 1)}
    # T-14 and the numbering-eval picture
    known = [r for r in scored if str(r.get("bad")) in ("0", "1")]
    bad = [r for r in known if str(r["bad"]) == "1"]
    s["bad"] = {"n": len(known), "bad": len(bad), "undecidable": len(scored) - len(known),
                "spill_only": sum(1 for r in bad if _num(r.get("all_correct")) == 1.0)}
    s["flags"] = {}
    for key, label in (("flagged", "all flags"), ("flagged_without_second", "without the second route")):
        if key == "flagged_without_second" and not any(r.get("second_route") for r in scored):
            continue
        fl = [r for r in known if int(r.get(key) or 0)]
        tp = [r for r in bad if int(r.get(key) or 0)]
        wrong = [r for r in scored if _num(r.get("all_correct")) == 0.0]
        right = [r for r in scored if _num(r.get("all_correct")) == 1.0]
        fl_n = [r for r in wrong + right if int(r.get(key) or 0)]
        tp_n = [r for r in wrong if int(r.get(key) or 0)]
        s["flags"][key] = {"label": label, "flagged": len(fl), "recall": rate(len(tp), len(bad)),
                           "precision": rate(len(tp), len(fl)),
                           # the same against the numbers alone (T-03): what is left when the spill of the
                           # provisional X marks nearly every scan bad
                           "recall_numbers": rate(len(tp_n), len(wrong)), "precision_numbers": rate(len(tp_n), len(fl_n)),
                           "review": sum(1 for r in scored if int(r.get(key) or 0)),
                           "silent": sum(1 for r in wrong if not int(r.get(key) or 0)),
                           "false_alarm": sum(1 for r in right if int(r.get(key) or 0))}
    by_code = {}
    for r in scored:
        for c in (r.get("flags") or "").split():
            d = by_code.setdefault(c, {"scans": 0, "bad": 0})
            d["scans"] += 1
            d["bad"] += int(str(r.get("bad")) == "1")
    s["flag_codes"] = dict(sorted(by_code.items()))
    # OUT-49
    tt = [t for t in teeth if _num(t.get("confidence")) is not None]
    if tt:
        conf = [float(t["confidence"]) for t in tt]
        ev = [int(t["event"]) for t in tt]
        e, table = ece(conf, ev)
        lo, hi = ece_bootstrap(conf, ev, [patient_of(t["name"]) for t in tt], seed=seed)
        s["confidence"] = {"teeth": len(tt), "events": int(sum(ev)), "ece": e, "lo": lo, "hi": hi, "table": table,
                           "mean_confidence": float(np.mean(conf)), "observed": float(np.mean(ev))}
    # T-13
    named = [r for r in scored if r.get("jaw") and r.get("jaw") == r.get("jaw_reviewed")]
    misnamed = [r for r in scored if r.get("jaw_reviewed") and r.get("jaw") != r.get("jaw_reviewed")]
    sw = [r for r in rows if str(r.get("jaw_swapped_flagged")) in ("0", "1")]
    s["jaw"] = {"named_right": len(named),
                "conflict": sum(1 for r in named if "jaw_label_conflict" in (r.get("flags") or "").split()),
                "unverified": sum(1 for r in named if "jaw_label_unverified" in (r.get("flags") or "").split()),
                "named_wrong": len(misnamed),
                "named_wrong_flagged": sum(1 for r in misnamed if set(JAW_FLAGS) & set((r.get("flags") or "").split())),
                "swapped": len(sw), "swapped_flagged": sum(1 for r in sw if str(r["jaw_swapped_flagged"]) == "1"),
                "swapped_conflict": sum(1 for r in sw if r.get("jaw_swapped_decision") == "conflict"),
                "swapped_unverified": sum(1 for r in sw if r.get("jaw_swapped_decision") == "unsure")}
    secs = [(float(r["seconds"]), int(r["n_faces"])) for r in scored if _num(r.get("seconds")) is not None]
    if secs:
        t = np.array([x for x, _ in secs])
        s["runtime"] = {"scans": len(secs), "median_s": float(np.median(t)), "max_s": float(t.max()),
                        "over_cpu_target": int((t > CPU_SECONDS).sum()),
                        "median_faces": int(np.median([f for _, f in secs])), "max_faces": max(f for _, f in secs)}
    return s


# --------------------------------------------------------------------------------------------- the report
def _f(x, nd=4):
    v = _num(x)
    return "—" if v is None else f"{v:.{nd}f}"


def _pct(r: dict) -> str:
    if not r["n"]:
        return "— (none)"
    return f"{r['k']} / {r['n']} = {100 * r['rate']:.0f} % ({100 * r['lo']:.0f}…{100 * r['hi']:.0f} %)"


def write_report(report: dict, out_dir) -> Path:
    """``clinic_test.md`` (and ``clinic_test.json``) from the dict ``run`` assembles; no dates, no paths."""
    out = Path(out_dir)
    (out / "clinic_test.json").write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")
    lt = report["list"]
    L = [f"# Clinic test (Phase 2, stage 6): {lt['included']} scans of {lt['patients']} patients", ""]
    if tuple(report["statuses"]) != REVIEWED:
        L += [f"**Not the clinic test: labels with status {', '.join(report['statuses'])} are included, not only "
              "the clinician-reviewed ones (K-08). A trial of the tooling, nothing more.**", ""]
    L += ["Indicative at n = 30 (T-21): every number is shown with its 95 % CI next to the target; none passes or "
          "fails a gate on its own. Means: 95 % CI from a bootstrap over patients; rates: exact (Clopper–Pearson).", "",
          f"Test subset of the selection: {lt['selected']} scans; in the collect output: {lt['collected']}; scored "
          f"here: {lt['included']}. Left out: " + (", ".join(f"{v} {k}" for k, v in lt["left_out"].items()) or "none")
          + " (`list.csv`).", "",
          f"Bad scan (OUT-50): not every number correct, or a spill beyond X_g {report['x_g_mm']} mm (onto the "
          f"gingiva) or X_t {report['x_t_mm']} mm (onto a neighbouring tooth) - X provisional (T-17, G-11) until "
          "`batch_00_calib` is labelled twice. Flagged: any flag of severity review or refuse.", ""]
    for name, r in report["routes"].items():
        s = r["summary"]
        L += [f"## Route `{name}`", "", f"Network `{r['model']}` (sha256 `{r['sha256'][:16]}…`)"
              + (f", second route `{r['second_route']}`" if r.get("second_route") else "")
              + f"; mirror augmentation: {r['tta_mirror']}. {s['n_scored']} of {s['n_listed']} scans scored "
              f"({s['n_patients']} patients); failed or refused: {len(s['failed'])}; deferred labelling "
              f"(orientation_uncertain): {len(s['deferred'])}.", "",
              "| Measure | Value | 95 % CI | n | Target (thresholds.md) |", "| --- | --- | --- | --- | --- |"]
        for m in METRICS:
            v = s["metrics"].get(m)
            if v:
                tid, target = TARGETS.get(m, ("", ""))
                L.append(f"| {tid + ' ' if tid else ''}{m} | {_f(v['mean'])} | {_f(v['lo'])} … {_f(v['hi'])} | "
                         f"{v['n']} | {target} |")
        d = s.get("tooth_detection")
        if d:
            L.append(f"| T-06 tooth detection F1 | {_f(d['f1'])} | — | {d['scans']} | {TARGETS['tooth_detection'][1]} |")
        L += ["", "Every number correct (T-03) by the teeth in the reviewed label: "
              + ("; ".join(f"{k}: {_pct(v)}" for k, v in s["all_correct_by_teeth"].items()) or "—")
              + " (targets: ≥ 90 % overall, ≥ 80 % with 1–3 missing teeth).", ""]
        b = s["bad"]
        L += [f"**Bad scans (OUT-50):** {b['bad']} of {b['n']} ({b['spill_only']} by the spill alone; "
              f"undecidable: {b['undecidable']}).", "", "| Flags (T-14) | Flagged | Recall of bad scans | Precision | "
              "Recall of wrong numbers | Precision | Silent (wrong number, no flag) | False alarm (all correct, flagged) |",
              "| --- | --- | --- | --- | --- | --- | --- | --- |"]
        for v in s["flags"].values():
            L.append(f"| {v['label']} | {v['flagged']} | {_pct(v['recall'])} | {_pct(v['precision'])} | "
                     f"{_pct(v['recall_numbers'])} | {_pct(v['precision_numbers'])} | {v['silent']} | {v['false_alarm']} |")
        L += ["", "Targets: recall ≥ 0.80, precision ≥ 0.60 (T-14). By flag code (scans / of them bad): "
              + (", ".join(f"`{c}` {v['scans']} / {v['bad']}" for c, v in s["flag_codes"].items()) or "no flags") + ".",
              ""]
        c = s.get("confidence")
        if c:
            L += [f"**Tooth confidence (OUT-49, raw - the documents carry `calibrated: false`):** {c['teeth']} teeth, "
                  f"event (correct number and IoU ≥ {EVENT_IOU}) in {c['events']}; mean confidence {_f(c['mean_confidence'], 3)}"
                  f" against an observed rate of {_f(c['observed'], 3)}; ECE {_f(c['ece'], 3)} ({_f(c['lo'], 3)} … "
                  f"{_f(c['hi'], 3)}), {ECE_BINS} equal bins (EV-31). No per-scan confidence exists yet "
                  "(`confidence_scan` null): its calibration is not measured.", "",
                  "| Confidence | Teeth | Mean confidence | Observed |", "| --- | --- | --- | --- |"]
            L += [f"| {t['from']:.1f}–{t['to']:.1f} | {t['n']} | {_f(t.get('confidence'), 3)} | {_f(t.get('observed'), 3)} |"
                  for t in c["table"] if t["n"]]
            L.append("")
        j = s["jaw"]
        L += [f"**Jaw (T-13):** named as reviewed: {j['named_right']} - false conflicts {j['conflict']}, unverified "
              f"{j['unverified']}; named otherwise than the reviewed label: {j['named_wrong']}, flagged "
              f"{j['named_wrong_flagged']}; the same predictions under the swapped name: {j['swapped_flagged']} of "
              f"{j['swapped']} flagged ({j['swapped_conflict']} conflicts, {j['swapped_unverified']} unverified; "
              "target 100 %).", ""]
        rt = s.get("runtime")
        if rt:
            L += [f"**Runtime:** median {rt['median_s']:.1f} s, at most {rt['max_s']:.1f} s per scan on "
                  f"{report['device']} (median {rt['median_faces']} faces, at most {rt['max_faces']}); over "
                  f"{CPU_SECONDS:.0f} s: {rt['over_cpu_target']} (§9: ≤ 90 s CPU for a 1 M-face scan)"
                  + ("; the second route's time included" if r.get("second_route") else "") + ".", ""]
        if s["failed"]:
            L += ["Failed or refused: " + "; ".join(f"`{x['name']}` {x['error']}" for x in s["failed"]) + ".", ""]
        if s["deferred"]:
            L += ["Deferred: " + ", ".join(f"`{x}`" for x in s["deferred"]) + ".", ""]
    for name, cmp_ in report.get("comparisons", {}).items():
        L += [f"## `{name}` against `{cmp_['baseline']}` (paired, indicative)", "",
              "Δ = candidate − baseline, positive = candidate better; 95 % CI from a bootstrap over patients. At "
              "n = 30 the T-20 margins of the 600 do not apply as a gate (`compare_" + name + ".md`). The reviewed "
              "labels began as the pre-labels of `alignerseg prelabel` (teeth3ds_v1; main_v1 for closed models; "
              "data-protocol §4): where a pre-label's boundary was acceptable it stayed, so the boundary measures and "
              "spills favour the network that pre-labelled.", "",
              "| Metric | Baseline | Candidate | Δ | 95 % CI | Scans better / worse |", "| --- | --- | --- | --- | --- | --- |"]
        for m, v in cmp_["metrics"].items():
            L.append(f"| {m} | {_f(v['baseline'])} | {_f(v['candidate'])} | {_f(v['mean'])} | {_f(v['lo'])} … "
                     f"{_f(v['hi'])} | {v['better']} / {v['worse']} |")
        L.append("")
    pv = report.get("privacy")
    if pv:
        L += [f"Privacy scan (NFR-07) of the files in the zip: {pv['errors']} errors, {pv['warnings']} warnings; deny "
              f"list: {pv['deny_entries']} entries from {pv['deny_sources']} (`privacy.md`).", ""]
    L += [f"Code `{report['code_version']}`; list sha256 `{report['list_sha256'][:16]}…`.", ""]
    path = out / "clinic_test.md"
    path.write_text("\n".join(L), encoding="utf-8")
    return path
