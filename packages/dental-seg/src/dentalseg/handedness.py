"""Side-to-quadrant table measured on labelled scans (CONV-02, IN-15).

For every labelled scan the canonical frame is estimated exactly as the import does (clean_mesh +
estimate_frame), the annotators' teeth are moved into it, and the sign of canonical x is read for the
two central incisors and for each quadrant as a whole (mean x of all its teeth). The table
(``schemas/side_table.json``) predicts: upper +x -> quadrant 2, lower +x -> quadrant 4.

A scan is *checked* only when its frame can test the table (criterion G-26):

* the frame's orientation cues agree (front checks agree, occlusal side certain), and
* the frame's midline (x = 0) passes between the two central incisors: their mean x have opposite signs.

The second condition does not use the table, so it cannot hide a mirror: under a wrong table the two
centrals still lie on opposite sides, only the other way round, and the scan counts as a disagreement.
It removes frames whose midline is displaced or whose front points the wrong way; those are listed as
frame failures (CONV-05), never counted for or against the table. CONV-02 passes when every checked
scan agrees with the table (quadrants and centrals) and at least 50 scans per jaw were checked. The
first gate run used the cues alone; that reading is kept in the summary (``cues_only``).

The table's ``verified`` flag is changed only by the user after reading the report - never by this code.
"""

from __future__ import annotations

import csv
import math

import numpy as np

from alignerseg.canonical import estimate_frame
from alignerseg.fdi import normalize_jaw
from alignerseg.geometry import clean_mesh

from . import conventions as cv

MIN_PER_JAW = 50
CRITERION = ("G-26: checked = orientation cues agree and the frame's midline passes between the central "
             "incisors; pass = every checked scan agrees and >= 50 checked per jaw")


def _num(v):
    """A finite float from a measured value or a CSV cell, else None."""
    if v is None or v == "":
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _judge(row: dict, jaw: str) -> dict:
    """Agreement with the current table and the G-26 frame check, from the measured x values."""
    tab = cv.side_table()[jaw]
    xp, xn = _num(row.get(f"x_q{tab['+x']}")), _num(row.get(f"x_q{tab['-x']}"))
    a, b = _num(row.get(f"x_{10 * tab['+x'] + 1}")), _num(row.get(f"x_{10 * tab['-x'] + 1}"))
    cues = int(_num(row.get("front_checks_agree")) == 1 and _num(row.get("occlusal_uncertain")) == 0)
    out = {"cues_agree": cues,
           "quadrants_agree": "" if xp is None or xn is None else int(xp > 0 > xn),
           "centrals_agree": "" if a is None or b is None else int(a > 0 > b),
           # table-free frame check: the midline passes between the two central incisors
           "midline_between_centrals": "" if a is None or b is None else int(a * b < 0)}
    out["checked"] = int(cues == 1 and out["midline_between_centrals"] == 1)
    return out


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
    for quad in sorted({tab["+x"], tab["-x"]}):
        m = (labels // 10 == quad) & (labels % 10 >= 1) & (labels % 10 <= 8)
        row[f"x_q{quad}"] = float(X[m].mean()) if m.any() else float("nan")
    for code in (10 * tab["-x"] + 1, 10 * tab["+x"] + 1):   # the central incisors the table places on -x / +x
        m = labels == code
        row[f"x_{code}"] = float(X[m].mean()) if m.any() else float("nan")
    row.update(_judge(row, jaw))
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


def read_rows(path) -> list[dict]:
    """Rows of a ``handedness.csv`` written by an earlier run (re-judged by ``summarize``)."""
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def summarize(rows) -> dict:
    """CONV-02 under criterion G-26. Rows come from ``measure`` or from a CSV of an earlier run; the
    agreement is judged again here from the measured x values, with the current table."""
    out = {"criterion": CRITERION,
           "table": {k: v for k, v in cv.side_table().items() if k in ("version", "verified", "upper", "lower")}}
    ok = True
    judged = []
    for x in rows:
        jaw = x.get("jaw")
        if x.get("error") or jaw not in ("upper", "lower"):
            judged.append(dict(x))
        else:
            judged.append(dict(x, **_judge(x, jaw)))
    for jaw in ("upper", "lower"):
        r = [x for x in judged if x.get("jaw") == jaw and not x.get("error")]
        cues = [x for x in r if x["cues_agree"] == 1]
        checked = [x for x in cues if x["checked"] == 1 and x["quadrants_agree"] != ""]
        dis = [x["name"] for x in checked if x["quadrants_agree"] != 1]
        cues_q = [x for x in cues if x["quadrants_agree"] != ""]
        cues_c = [x for x in cues if x["centrals_agree"] != ""]
        out[jaw] = {"scans": len(r), "checked": len(checked), "agree": len(checked) - len(dis),
                    "disagree": dis,
                    # among checked scans a centrals disagreement can only be the mirror pattern
                    "centrals_disagree": [x["name"] for x in checked if x["centrals_agree"] != 1],
                    "unchecked_cues_disagree": len(r) - len(cues),
                    "unchecked_frame_midline_misses_centrals": [x["name"] for x in cues
                                                                if x["midline_between_centrals"] == 0],
                    "unchecked_central_incisor_missing": [x["name"] for x in cues
                                                          if x["midline_between_centrals"] == ""],
                    "cues_only": {"checked": len(cues_q),
                                  "quadrants_disagree": [x["name"] for x in cues_q if x["quadrants_agree"] != 1],
                                  "centrals_disagree": [x["name"] for x in cues_c if x["centrals_agree"] != 1]}}
        ok &= len(checked) >= MIN_PER_JAW and not dis and not out[jaw]["centrals_disagree"]
    out["errors"] = [x["name"] for x in judged if x.get("error")]
    out["conv02_pass"] = bool(ok)
    return out


def summary_lines(s: dict) -> list[str]:
    lines = []
    for jaw in ("upper", "lower"):
        j = s[jaw]
        c = j["cues_only"]
        lines.append(f"{jaw}: {j['agree']} of {j['checked']} checked scans agree with the table; centrals disagree: "
                     f"{len(j['centrals_disagree'])} | not checked: cues disagree {j['unchecked_cues_disagree']}, "
                     f"frame midline misses the central incisors {len(j['unchecked_frame_midline_misses_centrals'])}, "
                     f"a central incisor missing {len(j['unchecked_central_incisor_missing'])}")
        lines.append(f"  cues-only reading: {c['checked'] - len(c['quadrants_disagree'])} of {c['checked']} agree; "
                     f"centrals disagree: {len(c['centrals_disagree'])}")
    lines.append(f"CONV-02 ({s['criterion'].split(':')[0]}): " + ("PASS" if s["conv02_pass"] else "NOT PASSED")
                 + f"; table {s['table']['version']}, verified={s['table']['verified']} "
                   "(the table's 'verified' flag is changed by the user only)")
    return lines
