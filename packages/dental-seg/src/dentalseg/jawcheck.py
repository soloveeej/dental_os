"""CONV-04 v1: is the stated jaw (upper / lower) consistent with the geometry? (``docs/phase2/conv04.md``)

The canonical frame and the network's positional classes do not use the stated jaw (G-24), so the features below
are the same for a scan and for a copy of it with the other jaw's name: a swapped name only changes which jaw the
features are asked to support. Features are numbers only (no mesh, no patient data):

* per tooth type 1..7 (third molars left out), averaged over the two sides: log mesiodistal width, log
  buccolingual width, log crown height, log(BL / MD); a missing type is NaN plus a missing indicator;
* arch shape: log(intermolar / intercanine width), log(arch depth / intermolar width);
* palate: share of the mesh area that is gingiva inside the arch polygon;
* v0's cue (``alignerseg.pseudo.jaw_from_widths``): log(cost of the lower widths / cost of the upper widths);
* the number of teeth found.

``fit`` learns an L2 logistic regression on ground-truth features of training scans (cross-validated by patient)
and calibrates the decision thresholds on the out-of-fold probabilities; ``decide`` turns P(stated jaw) into
agree / unsure / conflict. No threshold here is a clinical value: every one is learned or calibrated from data.

``check`` applies the decision rule adopted with D-43 (G-38): the name is *unverified* when the frame's two front
checks disagree, when fewer teeth were found than in any training scan, or when the classifier and v0's width fit
alone name different jaws; otherwise the calibrated thresholds decide. The pipeline loads the packaged model
(``data/jawcheck_v1.json``, see ``packaged_model``).
"""

from __future__ import annotations

import csv
import hashlib
import json
import math
from pathlib import Path

import numpy as np

TYPES = tuple(range(1, 8))
PER_TYPE = ("md", "bl", "h", "blmd")
ARCH = ("arch_molar_canine", "arch_depth_molar", "palate_frac", "v0_cost_ratio", "n_teeth")
FEATURES = tuple(f"{p}{k}" for k in TYPES for p in PER_TYPE) + tuple(f"miss{k}" for k in TYPES) + ARCH
JAWS = ("upper", "lower")
SAFETY = 0.02                     # widening of both calibrated thresholds (see docs/phase2/conv04.md)
KIND = "dentalseg.jawcheck/logistic-v1"
RULE = "two-cue-v1"               # D-43 (G-38): front checks, training range, classifier against v0's width fit
PACKAGED = Path(__file__).parent / "data" / "jawcheck_v1.json"


# ------------------------------------------------------------------ features
def _wq(x, w, qs):
    o = np.argsort(x)
    x, w = np.asarray(x)[o], np.asarray(w)[o]
    c = np.cumsum(w)
    if c[-1] <= 0:
        return [float("nan")] * len(qs)
    c = c / c[-1]
    return [float(np.interp(q, c, x)) for q in qs]


def _inside(poly: np.ndarray, pts: np.ndarray) -> np.ndarray:
    """Even-odd rule, vectorised over points; ``poly`` (k, 2) closed implicitly."""
    x, y = pts[:, 0], pts[:, 1]
    inside = np.zeros(len(pts), dtype=bool)
    k = len(poly)
    for i in range(k):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % k]
        cross = (y1 > y) != (y2 > y)
        with np.errstate(divide="ignore", invalid="ignore"):
            xi = x1 + (y - y1) * (x2 - x1) / (y2 - y1)
        inside ^= cross & (x < xi)
    return inside


def crown_features(V: np.ndarray, F: np.ndarray, face_classes: np.ndarray) -> dict:
    """Features of one scan from the canonical (decimated) mesh and the positional class of every face
    (0 gingiva, 1..16 teeth, anything else ignored). Returns {feature: float (NaN when not measurable)}."""
    from alignerseg.geometry import barycenters, face_areas
    from alignerseg.numbering import MD_WIDTH_MM, tooth_features

    V = np.asarray(V, dtype=np.float64)
    F = np.asarray(F, dtype=np.int64)
    cls = np.asarray(face_classes, dtype=np.int64)
    out = {f: float("nan") for f in FEATURES}
    for k in TYPES:
        out[f"miss{k}"] = 1.0
    out["n_teeth"] = 0.0
    tf = tooth_features(V, F, np.where((cls >= 0) & (cls <= 16), cls, -1), np.zeros((len(F), 17)))
    if tf is None:
        return out
    area = face_areas(V, F)
    bc = barycenters(V, F)
    classes, cen, masks = list(tf["classes"]), tf["centroid"], tf["masks"]
    n = len(classes)
    out["n_teeth"] = float(n)
    per = {k: {p: [] for p in ("md", "bl", "h")} for k in TYPES}
    for i, c in enumerate(classes):
        k = (c - 1) % 8 + 1
        if k not in per:
            continue
        a, b = cen[max(i - 1, 0)], cen[min(i + 1, n - 1)]
        t = b - a
        t = t / (np.linalg.norm(t) + 1e-9)
        nrm = np.array([-t[1], t[0]])
        m, w = masks[i], area[masks[i]]
        lo, hi = _wq((bc[m, :2] - cen[i]) @ nrm, w, [0.03, 0.97])
        zlo, zhi = _wq(bc[m, 2], w, [0.03, 0.97])
        md = float(tf["width"][i])
        for p, v in (("md", md), ("bl", hi - lo), ("h", zhi - zlo)):
            if np.isfinite(v) and v > 0.2:
                per[k][p].append(math.log(v))
    for k in TYPES:
        vals = {p: (float(np.mean(per[k][p])) if per[k][p] else float("nan")) for p in ("md", "bl", "h")}
        if any(np.isfinite(v) for v in vals.values()):
            out[f"miss{k}"] = 0.0
        for p, v in vals.items():
            out[f"{p}{k}"] = v
        if np.isfinite(vals["md"]) and np.isfinite(vals["bl"]):
            out[f"blmd{k}"] = vals["bl"] - vals["md"]

    def side_centroid(k, side):          # side 0: classes 1..8, side 1: classes 9..16
        pts = [cen[i] for i, c in enumerate(classes) if (c - 1) % 8 + 1 == k and (c > 8) == bool(side)]
        return np.mean(pts, axis=0) if pts else None

    can = [side_centroid(3, s) for s in (0, 1)]
    mol = [side_centroid(6, s) for s in (0, 1)]
    inc = [cen[i] for i, c in enumerate(classes) if (c - 1) % 8 + 1 == 1]
    if all(x is not None for x in can + mol):
        ic, im = np.linalg.norm(can[0] - can[1]), np.linalg.norm(mol[0] - mol[1])
        if ic > 1 and im > 1:
            out["arch_molar_canine"] = math.log(im / ic)
            if inc:
                depth = float(np.mean([p[1] for p in inc]) - (mol[0][1] + mol[1][1]) / 2)
                if depth > 1:
                    out["arch_depth_molar"] = math.log(depth / im)
    if n >= 4:
        poly = np.asarray(cen)
        ging = cls == 0
        inside = _inside(poly, bc[:, :2]) & ging
        out["palate_frac"] = float(area[inside].sum() / max(area.sum(), 1e-9))
    tooth = (np.asarray(classes) - 1) % 8 + 1
    keep = tooth <= 7
    t, w = tooth[keep], np.asarray(tf["width"])[keep]
    if len(t) >= 4 and (t <= 2).any() and (t >= 4).any():
        cost = {}
        for jaw in JAWS:
            r = np.log(np.maximum(w, 0.5) / MD_WIDTH_MM[jaw][t - 1])
            cost[jaw] = float(np.mean((r - np.median(r)) ** 2))
        out["v0_cost_ratio"] = math.log(max(cost["lower"], 1e-6) / max(cost["upper"], 1e-6))
    return out


def features_from_result(res: dict) -> dict:
    """Features of a prediction (``Predictor.predict`` result: the decimated canonical mesh and its classes)."""
    d = res["decimated"]
    return crown_features(d["vertices"], d["faces"], d["classes"])


def features_from_labels(V, F, fdi_labels, jaw: str, target_faces: int = 16000) -> dict:
    """Features of a scan from its ground truth, in the same frame and decimation as a prediction: the scan is
    prepared as the predictor prepares it and the ground-truth classes are transferred to the decimated faces."""
    from alignerseg.fdi import fdi_to_class
    from alignerseg.preprocess import PrepConfig, prepare_mesh

    from .document import v1_codes

    cls = fdi_to_class(v1_codes(np.asarray(fdi_labels)), jaw)
    prep = prepare_mesh(np.asarray(V), np.asarray(F), PrepConfig(target_faces=int(target_faces)), vertex_classes=cls)
    return crown_features(prep["vertices"], prep["faces"], prep["labels"])


# ------------------------------------------------------------------ tables
def write_table(rows: list[dict], path) -> None:
    """Features CSV; ``front_checks_agree`` (the frame's cue, not a feature) is kept when the rows carry it."""
    cue = ["front_checks_agree"] if any("front_checks_agree" in r for r in rows) else []
    cols = ["name", "jaw"] + list(FEATURES) + cue + (["error"] if any(r.get("error") for r in rows) else [])
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({c: ("" if (isinstance(r.get(c), float) and not np.isfinite(r[c])) else r.get(c, ""))
                        for c in cols})


def read_table(path) -> list[dict]:
    rows = []
    with open(path, newline="") as fh:
        for r in csv.DictReader(fh):
            row = {"name": r["name"], "jaw": r["jaw"], "error": r.get("error") or ""}
            for f in FEATURES:
                v = r.get(f, "")
                row[f] = float(v) if v not in ("", None) else float("nan")
            if r.get("front_checks_agree") not in ("", None):
                row["front_checks_agree"] = r["front_checks_agree"].strip().lower() in ("1", "true")
            rows.append(row)
    return rows


def matrix(rows: list[dict]) -> np.ndarray:
    return np.array([[r[f] for f in FEATURES] for r in rows], dtype=np.float64)


# ------------------------------------------------------------------ model
def _patient(name: str) -> str:
    return name.rsplit("_", 1)[0]


def _fold(name: str, k: int) -> int:
    return int(hashlib.sha1(_patient(name).encode()).hexdigest(), 16) % k


def _standardise(X, mean=None, std=None):
    if mean is None:
        import warnings

        with warnings.catch_warnings():             # a feature missing in every scan: mean 0, std 1 below
            warnings.simplefilter("ignore", RuntimeWarning)
            mean = np.nanmean(X, axis=0)
            std = np.nanstd(X, axis=0)
        mean = np.where(np.isfinite(mean), mean, 0.0)
        std = np.where(np.isfinite(std) & (std > 1e-9), std, 1.0)
    Z = (X - mean) / std
    return np.where(np.isfinite(Z), Z, 0.0), mean, std


def _fit_logistic(Z, y, lam):
    from scipy.optimize import minimize

    n, d = Z.shape

    def loss(wb):
        w, b = wb[:d], wb[d]
        z = Z @ w + b
        # mean log-loss, numerically stable; y in {0, 1}
        l_ = np.mean(np.logaddexp(0.0, z) - y * z) + 0.5 * lam * float(w @ w)
        p = 1.0 / (1.0 + np.exp(-np.clip(z, -40, 40)))
        g = Z.T @ (p - y) / n
        return l_, np.concatenate([g + lam * w, [np.mean(p - y)]])

    r = minimize(loss, np.zeros(d + 1), jac=True, method="L-BFGS-B", options={"maxiter": 2000})
    return r.x[:d], float(r.x[d])


def _proba(Z, w, b):
    return 1.0 / (1.0 + np.exp(-np.clip(Z @ w + b, -40, 40)))


def calibrate(p_upper: np.ndarray, y_upper: np.ndarray, safety: float = SAFETY) -> dict:
    """Thresholds on s = P(stated jaw) from out-of-fold probabilities: every swapped copy below t_v (flagged),
    no correctly named scan below t_c (no false conflict); both widened by ``safety``."""
    s_correct = np.where(y_upper == 1, p_upper, 1.0 - p_upper)
    s_swapped = 1.0 - s_correct
    t_v = min(1.0, float(s_swapped.max()) + safety)
    t_c = max(0.0, float(s_correct.min()) - safety)
    if t_c > t_v:                       # fully separated with room: one cut in the middle of the gap
        t_c = t_v = (t_c + t_v) / 2
    return {"t_conflict": round(t_c, 4), "t_verified": round(t_v, 4), "safety": safety,
            "min_s_correct": round(float(s_correct.min()), 4), "max_s_swapped": round(float(s_swapped.max()), 4)}


def decide(s: float, t_conflict: float, t_verified: float) -> str:
    """agree / unsure / conflict for s = P(stated jaw)."""
    if s < t_conflict:
        return "conflict"
    if s < t_verified:
        return "unsure"
    return "agree"


def fit(rows: list[dict], folds: int = 5, lams=(1e-3, 1e-2, 1e-1, 1.0), safety: float = SAFETY) -> dict:
    """Fit on ground-truth feature rows (jaw = the true jaw). Cross-validation by patient chooses the strength
    and gives the out-of-fold probabilities the thresholds are calibrated on."""
    rows = [r for r in rows if r["jaw"] in JAWS and not r.get("error")]
    if len(rows) < 20 or len({r["jaw"] for r in rows}) < 2:
        raise ValueError("jaw-fit needs at least 20 scans of both jaws")
    X = matrix(rows)
    y = np.array([1.0 if r["jaw"] == "upper" else 0.0 for r in rows])
    fold = np.array([_fold(r["name"], folds) for r in rows])
    best = None
    for lam in lams:
        oof = np.zeros(len(rows))
        for f in range(folds):
            tr, te = fold != f, fold == f
            if not te.any() or len(set(y[tr])) < 2:
                continue
            Ztr, mu, sd = _standardise(X[tr])
            w, b = _fit_logistic(Ztr, y[tr], lam)
            oof[te] = _proba(_standardise(X[te], mu, sd)[0], w, b)
        ll = float(np.mean(-(y * np.log(np.clip(oof, 1e-9, 1)) + (1 - y) * np.log(np.clip(1 - oof, 1e-9, 1)))))
        acc = float(np.mean((oof >= 0.5) == (y == 1)))
        if best is None or ll < best["cv_logloss"]:
            best = {"lam": lam, "cv_logloss": ll, "cv_accuracy": acc, "oof": oof}
    Z, mu, sd = _standardise(X)
    w, b = _fit_logistic(Z, y, best["lam"])
    th = calibrate(best["oof"], y, safety)
    s_correct = np.where(y == 1, best["oof"], 1 - best["oof"])
    dec = [decide(float(s), th["t_conflict"], th["t_verified"]) for s in s_correct]
    names = sorted(r["name"] for r in rows)
    # the training scans that set the thresholds (lowest out-of-fold support for their true jaw): one broken or
    # mislabelled scan widens the "unsure" band for everyone, so they are listed for inspection - in the fit
    # report only ("_report" is never saved: scan names stay out of model files)
    hard = sorted(zip(s_correct, (r["name"] for r in rows)))[:10]
    n_teeth = X[:, FEATURES.index("n_teeth")]
    return {
        "kind": KIND, "features": list(FEATURES),
        "mean": mu.tolist(), "std": sd.tolist(), "weights": w.tolist(), "bias": b,
        "lambda": best["lam"], "thresholds": th,
        "training": {"n": len(rows), "upper": int(y.sum()), "lower": int(len(y) - y.sum()), "folds": folds,
                     "names_sha256": hashlib.sha256("\n".join(names).encode()).hexdigest(),
                     "cv_logloss": round(best["cv_logloss"], 4), "cv_accuracy": round(best["cv_accuracy"], 4),
                     "cv_correct_names": {k: dec.count(k) for k in ("agree", "unsure", "conflict")},
                     "hardest_s_true_jaw": [round(float(v), 4) for v, _ in hard],
                     "n_teeth_min": float(np.nanmin(n_teeth)) if np.isfinite(n_teeth).any() else None},
        "_report": {"hardest": [{"name": nm, "s_true_jaw": round(float(v), 4)} for v, nm in hard]},
    }


def p_upper(model: dict, feats: dict) -> float:
    x = np.array([[feats.get(f, float("nan")) for f in model["features"]]], dtype=np.float64)
    Z, _, _ = _standardise(x, np.asarray(model["mean"]), np.asarray(model["std"]))
    return float(_proba(Z, np.asarray(model["weights"]), float(model["bias"]))[0])


def v0_jaw(feats: dict) -> str | None:
    """The jaw that the mesiodistal crown widths alone fit better (the sign of v0's cost ratio), or None."""
    v = feats.get("v0_cost_ratio", float("nan"))
    if v is None or not np.isfinite(v) or v == 0:
        return None
    return "upper" if v > 0 else "lower"


def check(model: dict, feats: dict, stated: str, front_checks_agree: bool = True) -> dict:
    """The decision for a stated jaw under the rule of D-43 (G-38), in this order:

    1. unsure when the frame's two front checks disagree: the positional classes the features rest on are
       unreliable;
    2. unsure when fewer teeth were found than in any training scan: the classifier would extrapolate;
    3. unsure when the classifier (all features) and v0's width fit alone name different jaws; when v0 has no
       answer, the classifier decides alone;
    4. otherwise the calibrated thresholds on s = P(stated jaw): conflict / unsure / agree.

    Returns {p_upper, s, likely, v0, decision, reason, rule}. A scan is unsure under both names or under neither,
    so missed swaps and false conflicts come in equal numbers."""
    p = p_upper(model, feats)
    s = p if stated == "upper" else 1.0 - p
    likely = "upper" if p >= 0.5 else "lower"
    v0 = v0_jaw(feats)
    n = feats.get("n_teeth", float("nan"))
    n_min = model.get("training", {}).get("n_teeth_min")
    out = {"p_upper": round(p, 4), "s": round(s, 4), "likely": likely, "v0": v0 or "", "rule": RULE}
    if not front_checks_agree:
        out.update(decision="unsure", reason="the frame's two front checks disagree")
    elif n_min is not None and not (np.isfinite(n) and n >= n_min):
        out.update(decision="unsure",
                   reason=f"{0 if not np.isfinite(n) else int(n)} teeth found, fewer than in any training scan "
                          f"({int(n_min)})")
    elif v0 and v0 != likely:
        out.update(decision="unsure",
                   reason=f"the crowns and the arch point to the {likely} jaw, the crown widths alone to the {v0} jaw")
    else:
        th = model["thresholds"]
        d = decide(s, th["t_conflict"], th["t_verified"])
        out.update(decision=d, reason="" if d != "unsure" else f"P of the stated jaw {s:.2f} is in the calibrated band")
    return out


def evaluate(model: dict, rows: list[dict]) -> dict:
    """Correctly named scans and their swapped copies (the same features, the other jaw's name), under the rule
    of ``check``; a row's ``front_checks_agree`` is used when the table has it (bench's tables since D-43)."""
    other = {"upper": "lower", "lower": "upper"}
    res = {"correct": {"agree": 0, "unsure": 0, "conflict": 0}, "swapped": {"agree": 0, "unsure": 0, "conflict": 0},
           "n": 0, "missed_swaps": [], "false_conflicts": [], "per_scan": [], "rule": RULE,
           "front_checks_known": 0}
    for r in rows:
        if r["jaw"] not in JAWS or r.get("error"):
            res.setdefault("skipped", []).append(r["name"])
            continue
        cue = r.get("front_checks_agree")             # True/False from a table, 1/0 from bench's rows, or absent
        res["front_checks_known"] += cue is not None
        agree = True if cue is None else bool(int(cue))
        a = check(model, r, r["jaw"], front_checks_agree=agree)
        b = check(model, r, other[r["jaw"]], front_checks_agree=agree)
        res["n"] += 1
        res["correct"][a["decision"]] += 1
        res["swapped"][b["decision"]] += 1
        if b["decision"] == "agree":
            res["missed_swaps"].append(r["name"])
        if a["decision"] == "conflict":
            res["false_conflicts"].append(r["name"])
        res["per_scan"].append({"name": r["name"], "jaw": r["jaw"], "p_upper": a["p_upper"],
                                "correct": a["decision"], "swapped": b["decision"], "reason": a["reason"]})
    n = max(res["n"], 1)
    res["swapped_flagged_rate"] = round((res["swapped"]["unsure"] + res["swapped"]["conflict"]) / n, 4)
    res["correct_flagged_rate"] = round((res["correct"]["unsure"] + res["correct"]["conflict"]) / n, 4)
    return res


def save_model(model: dict, path) -> None:
    """Writes the model; keys starting with "_" (the fit report with scan names) are never saved."""
    Path(path).write_text(json.dumps({k: v for k, v in model.items() if not k.startswith("_")}, indent=1) + "\n")


def load_model(path) -> dict:
    m = json.loads(Path(path).read_text())
    if m.get("kind") != KIND or list(m.get("features", [])) != list(FEATURES):
        raise ValueError(f"{path}: not a jaw-check model for this feature set")
    return m


def package(model: dict, licence_note: str, source: dict) -> dict:
    """The form the pipeline loads: the model plus its dataset manifest (``licence_note``, rule 8 of CLAUDE.md),
    where its training table came from and the decision rule; never scan names."""
    if not licence_note or not licence_note.strip():
        raise ValueError("a packaged jaw model needs its licence note (dataset manifest)")
    m = {k: v for k, v in model.items() if not k.startswith("_")}
    m.update(rule=RULE, licence_note=licence_note.strip(), source=dict(source))
    return m


_PACKAGED_CACHE: dict = {}


def packaged_model() -> dict:
    """The jaw model shipped with the package (``data/jawcheck_v1.json``), loaded once."""
    if "m" not in _PACKAGED_CACHE:
        m = load_model(PACKAGED)
        if m.get("rule") != RULE or not m.get("licence_note"):
            raise ValueError(f"{PACKAGED}: not a packaged model for rule {RULE}")
        _PACKAGED_CACHE["m"] = m
    return _PACKAGED_CACHE["m"]


# ------------------------------------------------------------------ ground-truth features of many scans
def _gt_one(job) -> dict:
    from alignerseg.fdi import normalize_jaw

    from .bench import load_scan

    name, src, target_faces = job
    row = {"name": name, "jaw": ""}
    try:
        V, F, gt, _ = load_scan(src)
        jaw = normalize_jaw(gt.get("jaw") or name.rsplit("_", 1)[1].rstrip("0123456789"))
        row["jaw"] = jaw
        row.update(features_from_labels(V, F, gt["labels"], jaw, target_faces))
    except Exception as exc:  # noqa: BLE001 - one bad scan must not stop the table
        row["error"] = f"{type(exc).__name__}: {str(exc)[:160]}"
    return row


def gt_feature_rows(names, sources: dict, target_faces: int = 16000, workers: int = 1, log=print) -> list[dict]:
    """Ground-truth features of every listed scan (rows with ``error`` when a scan could not be read)."""
    jobs = [(n, sources[n], target_faces) for n in names if n in sources]
    if workers > 1:
        from concurrent.futures import ProcessPoolExecutor

        with ProcessPoolExecutor(workers) as ex:
            rows = list(ex.map(_gt_one, jobs, chunksize=4))
    else:
        rows = [_gt_one(j) for j in jobs]
    rows += [{"name": n, "jaw": "", "error": "scan not found"} for n in names if n not in sources]
    bad = [r for r in rows if r.get("error")]
    log(f"jaw features from the ground truth: {len(rows) - len(bad)} scans" + (f", {len(bad)} failed" if bad else ""))
    return rows
