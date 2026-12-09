"""What makes the wrong scans wrong (benchmark records): missed teeth, extra teeth or both; for extra teeth, what the
extra region sits on (gingiva or a ground-truth tooth) and how big it is (vertices, share of its scan's tooth vertices)."""
import sys
from collections import Counter
from pathlib import Path
import numpy as np
sys.path.insert(0, "/home/claude/dental_os/packages/dental-seg/src")
from dentalseg import numbering2 as n2  # noqa: E402
N = Path(sys.argv[1])
for route in sys.argv[2:]:
    cat, sizes, onto = Counter(), [], Counter()
    for rec in n2.read_records(N / f"records_{route}_test.jsonl"):
        if rec.get("failed") or "confusion" not in rec:
            continue
        s = n2.scores(rec)
        if s["all_correct"] == 1.0:
            continue
        missed, extra = bool(s["missed"]), bool(s["extra"])
        cat["missed and extra" if missed and extra else "missed only" if missed else "extra only"] += 1
        if extra and not missed:
            c = rec["confusion"]
            gt, pr = [int(x) for x in c["gt"]], [int(x) for x in c["pred"]]
            M = np.asarray(c["n"], float).reshape(len(gt), len(pr))
            teeth_v = M[[i for i, g in enumerate(gt) if 0 < g < 99]].sum()
            for code in map(int, s["extra"].split()):
                col = M[:, pr.index(code)]
                sizes.append(col.sum() / max(teeth_v, 1))
                top = gt[int(np.argmax(col))]
                onto["gingiva" if top == 0 else "object" if top == 99 else "a ground-truth tooth"] += 1
    sz = np.array(sizes)
    q = np.percentile(sz, [10, 50, 90]) if len(sz) else []
    print(f"{route}: wrong {sum(cat.values())} {dict(cat)}; extra-only regions {len(sz)}: on {dict(onto)}; "
          f"size as share of tooth vertices p10/p50/p90 {np.round(q, 4).tolist()}")
