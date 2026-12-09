"""EC-01 (teeth 11-13 and <= 10) from the benchmark records, as the edge suite judges it: pass = every number
correct; flagged = the numbering check's own flag (margin under 2). Checked against the suite on the plain runs."""
import json, sys
from pathlib import Path
sys.path.insert(0, "/home/claude/dental_os/packages/dental-seg/src")
from dentalseg import numbering2 as n2  # noqa: E402
N = Path(sys.argv[1]); SL = Path(sys.argv[2])
names = set()
for s in ("teeth_11_13", "teeth_10_or_fewer"):
    names |= set((SL / f"{s}.txt").read_text().split())
for route in sys.argv[3:]:
    out = {"pass": 0, "fail_flagged": 0, "fail_silent": 0}
    for rec in n2.read_records(N / f"records_{route}_test.jsonl"):
        if rec["name"] not in names or rec.get("failed"):
            continue
        ok = n2.scores(rec)["all_correct"] == 1.0
        m = (rec.get("pipeline_v1") or {}).get("margin")
        flag = m is not None and m < 2.0
        out["pass" if ok else ("fail_flagged" if flag else "fail_silent")] += 1
    print(route, sum(out.values()), out)
