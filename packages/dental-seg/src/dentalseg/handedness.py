"""Side-to-quadrant table measured on labelled scans (CONV-02, IN-15).

For every labelled scan the canonical frame is estimated exactly as the import does (clean_mesh +
estimate_frame), the annotators' teeth are moved into it, and the sign of canonical x is read for the
two central incisors and for each quadrant as a whole (mean x of all its teeth). The table
(``schemas/side_table.json``) predicts: upper +x -> quadrant 2, lower +x -> quadrant 4. A scan is
*checked* only when the frame's orientation cues agree (front checks agree, occlusal side certain);
CONV-02 passes when every checked scan agrees and at least 50 scans per jaw were checked. The table's
``verified`` flag is changed only by the user after reading the report - never by this code.
"""

from __future__ import annotations

import csv
from pathlib import Path

import numpy as np

from alignerseg.canonical import estimate_frame
from alignerseg.fdi import normalize_jaw
from alignerseg.geometry import clean_mesh

from . import conventions as cv

MIN_PER_JAW = 50


def measure(V, F, labels, jaw: str) -> dict:
    jaw = normalize_jaw(jaw)
    labels = np.asarray(labels, dtype=np.int64)
    Vc, Fc, vmap, _ = clean_mesh(np.asarray(V, float), np.asarray(F, np.int64))
    frame = estimate_frame(Vc, Fc)
    q = frame.quality
    X = frame.apply(np.asarray(V, float))[:, 0]
    tab = cv.side_table()[jaw]
    row = {"jaw": jaw, "front_checks_agree": int(bool(q.get("front_checks_agree", True))),
           "occlusal_uncertain": int(bool(q.get("occlusal_uncertain", False))),
           "occlusal_method": q.get("occlusal_method", "")}
    row["checked"] = int(row["front_checks_agree"] and not row["occlusal_uncertain"])
    for quad in sorted({tab["+x"], tab["-x"]}):
        m = (labels // 10 == quad) & (labels % 10 >= 1) & (labels % 10 <= 8)
        row[f"x_q{quad}"] = float(X[m].mean()) if m.any() else float("nan")
    neg_c, pos_c = 10 * tab["-x"] + 1, 10 * tab["+x"] + 1      # the central incisors the table places on -x / +x
    for code in (neg_c, pos_c):
        m = labels == code
        row[f"x_{code}"] = float(X[m].mean()) if m.any() else float("nan")
    xp, xn = row[f"x_q{tab['+x']}"], row[f"x_q{tab['-x']}"]
    row["quadrants_agree"] = "" if not (np.isfinite(xp) and np.isfinite(xn)) else int(xp > 0 > xn)
    a, b = row[f"x_{pos_c}"], row[f"x_{neg_c}"]
    row["centrals_agree"] = "" if not (np.isfinite(a) and np.isfinite(b)) else int(a > 0 > b)
    return row


def _measure_one(job) -> dict:
    from .bench import load_scan

    name, src = job
    row = {"name": name}
    try:
        V, F, gt, _ = load_scan(src)
        row.update(measure(V, F, gt["labels"], gt.get("jaw") or name.rsplit("_", 1)[1].rstrip("0123456789")))
    except Exception as exc:  # noqa: BLE001 - one bad scan must not stop the measurement
        row["error"] = f"{type(exc).__name__}: {str(exc)[:160]}"
    return row


def run(names, sources: dict, out_csv, workers: int = 1, log=print) -> dict:
    jobs = [(n, sources[n]) for n in names if n in sources]
    missing = [{"name": n, "error": "scan not found"} for n in names if n not in sources]
    if workers > 1:
        from concurrent.futures import ProcessPoolExecutor

        with ProcessPoolExecutor(workers) as ex:
            rows = list(ex.map(_measure_one, jobs, chunksize=4))
    else:
        rows = [_measure_one(j) for j in jobs]
    rows += missing
    cols = []
    for r in rows:
        cols += [c for c in r if c not in cols]
    with open(out_csv, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
    log(f"measured {len(rows) - len(missing)} scans ({len(missing)} not found)")
    return summarize(rows)


def summarize(rows) -> dict:
    out = {"table": {k: v for k, v in cv.side_table().items() if k in ("version", "verified", "upper", "lower")}}
    ok = True
    for jaw in ("upper", "lower"):
        r = [x for x in rows if x.get("jaw") == jaw]
        checked = [x for x in r if x.get("checked") == 1 and x.get("quadrants_agree") != ""]
        dis = [x["name"] for x in checked if x["quadrants_agree"] != 1]
        cen = [x for x in checked if x.get("centrals_agree") != ""]
        out[jaw] = {"scans": len(r), "checked": len(checked), "agree": len(checked) - len(dis),
                    "disagree": dis, "centrals_checked": len(cen),
                    "centrals_disagree": [x["name"] for x in cen if x["centrals_agree"] != 1],
                    "unchecked_cues_disagree": len(r) - len([x for x in r if x.get("checked") == 1])}
        ok &= len(checked) >= MIN_PER_JAW and not dis and not out[jaw]["centrals_disagree"]
    out["errors"] = [x["name"] for x in rows if x.get("error")]
    out["conv02_pass"] = bool(ok)
    return out
