"""Run 2-4 records: how many wrong scans are numbering-only errors (a relabelling of whole predicted teeth fixes them),
and what v1 / v2 do with them. Diagnostic on the test records: nothing here is tuned."""
import json, sys
from collections import Counter
from pathlib import Path

import numpy as np
from scipy.optimize import linear_sum_assignment

sys.path.insert(0, "/home/claude/dental_os/packages/dental-seg/src")
from dentalseg import numbering2 as n2  # noqa: E402

R = Path(sys.argv[1])
routes = sys.argv[2:]


def oracle_map(rec):
    c = rec["confusion"]
    gt, pr = [int(x) for x in c["gt"]], [int(x) for x in c["pred"]]
    N = np.asarray(c["n"], float).reshape(len(gt), len(pr))
    gi = [i for i, g in enumerate(gt) if 0 < g < 99]
    pj = [j for j, p in enumerate(pr) if 0 < p < 99]
    if not gi or not pj:
        return {}
    M = N[np.ix_(gi, pj)]
    r, cidx = linear_sum_assignment(-M)
    m = {}
    for a, b in zip(r, cidx):
        if M[a, b] > 0:
            m[pr[pj[b]]] = gt[gi[a]]
    return m


for route in routes:
    recs = n2.read_records(R / f"records_{route}_test.jsonl")
    model = n2.load_model(R / f"model_{route}.json")
    cat = Counter()
    rows = []
    for rec in recs:
        if rec.get("failed") or "confusion" not in rec:
            continue
        net = n2.scores(rec)["all_correct"]
        orc = n2.scores(rec, oracle_map(rec))["all_correct"]
        old = rec["regions"]["classes"] if rec.get("regions") else []
        res = {}
        for mode in ("v1", "v2"):
            cls, info, flag = n2.final_classes(rec, mode, model)
            res[mode] = n2.scores(rec, n2.class_map_to_fdi(old, cls, rec["jaw"]) if cls else {})["all_correct"]
        if net == 1.0:
            cat["right"] += 1
            cat[f"right_v2_broke"] += int(res["v2"] == 0.0)
            cat[f"right_v1_broke"] += int(res["v1"] == 0.0)
        elif orc == 1.0:
            cat["numbering_only"] += 1
            cat["numbering_only_v2_fixed"] += int(res["v2"] == 1.0)
            cat["numbering_only_v1_fixed"] += int(res["v1"] == 1.0)
            rows.append(rec["name"])
        else:
            cat["segmentation"] += 1
            cat["segmentation_v2_fixed"] += int(res["v2"] == 1.0)
    print(route, dict(cat))
    Path(f"/tmp/claude-0/-home-claude/13717af0-7b8b-5e7c-909a-8043be3a768e/scratchpad/an24/numbering_only_{route}.txt").write_text("\n".join(rows) + "\n")
