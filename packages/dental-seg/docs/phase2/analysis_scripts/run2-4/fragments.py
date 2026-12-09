"""Small predicted tooth regions to gingiva: a predicted tooth code with fewer vertices than t x the median of the
scan's predicted teeth becomes gingiva. Exact from the records (a relabelling of whole regions). t is read on the
validation records; the test rows are shown beside it, not used to choose."""
import sys
from pathlib import Path
import numpy as np
sys.path.insert(0, "/home/claude/dental_os/packages/dental-seg/src")
from dentalseg import numbering2 as n2  # noqa: E402
N = Path(sys.argv[1])


def rule(rec, t):
    c = rec["confusion"]
    pr = [int(x) for x in c["pred"]]
    M = np.asarray(c["n"], float).reshape(len(c["gt"]), len(pr))
    size = {p: M[:, j].sum() for j, p in enumerate(pr) if 0 < p < 99}
    if len(size) < 3:
        return {}
    med = float(np.median(list(size.values())))
    return {p: 0 for p, v in size.items() if v < t * med}


for route in sys.argv[2:]:
    for subset in ("val", "test"):
        recs = [r for r in n2.read_records(N / f"records_{route}_{subset}.jsonl") if not r.get("failed") and "confusion" in r]
        base = [n2.scores(r) for r in recs]
        line = [f"{route:16s} {subset:4s} n={len(recs):3d} all_correct {sum(s['all_correct'] == 1.0 for s in base):3d}"]
        for t in (0.05, 0.1, 0.15, 0.2, 0.3):
            new = [n2.scores(r, rule(r, t)) for r in recs]
            fixed = sum(a["all_correct"] == 0.0 and b["all_correct"] == 1.0 for a, b in zip(base, new))
            broke = sum(a["all_correct"] == 1.0 and b["all_correct"] == 0.0 for a, b in zip(base, new))
            tia = np.mean([b["tooth_identification"] for b in new]) - np.mean([a["tooth_identification"] for a in base])
            miou = np.mean([b["miou"] for b in new]) - np.mean([a["miou"] for a in base])
            line.append(f"t={t}: +{fixed}/-{broke} TIA {tia:+.4f} mIoU {miou:+.4f}")
        print(" | ".join(line))
