import sys
from collections import Counter
from pathlib import Path
import numpy as np
sys.path.insert(0, "/home/claude/dental_os/packages/dental-seg/src")
from dentalseg import numbering2 as n2  # noqa: E402
sys.path.insert(0, str(Path(__file__).parent))
from oracle_lib import oracle_map  # noqa: E402

R = Path(sys.argv[1]); route = sys.argv[2]
names = set(Path(f"{Path(__file__).parent}/numbering_only_{route}.txt").read_text().split())
model = n2.load_model(R / f"model_{route}.json")
kinds = Counter()
for rec in n2.read_records(R / f"records_{route}_test.jsonl"):
    if rec["name"] not in names:
        continue
    om = oracle_map(rec)
    ch = {a: b for a, b in om.items() if a != b}
    old = rec["regions"]["classes"]
    cls, info, flag = n2.final_classes(rec, "v2", model)
    v2ch = n2.class_map_to_fdi(old, cls, rec["jaw"])
    s = n2.scores(rec)
    # kind of error: a shift of consecutive teeth, a swap, one tooth
    k = "shift" if len(ch) >= 2 and all(abs(a - b) == 1 for a, b in ch.items()) else ("one" if len(ch) == 1 else "other")
    kinds[k] += 1
    print(f"{rec['name']:16s} n_gt={s['n_gt_teeth']:2d} missed={s['missed']:12s} extra={s['extra']:8s} fix={' '.join(f'{a}>{b}' for a, b in sorted(ch.items())):28s} "
          f"v2={' '.join(f'{a}>{b}' for a, b in sorted(v2ch.items())) or '-':20s} margin={info.get('margin')!s:.6} gain={info.get('gain')!s:.6} rev={rec['needs_review']} {info.get('reason','')[:40]}")
print(route, dict(kinds))
