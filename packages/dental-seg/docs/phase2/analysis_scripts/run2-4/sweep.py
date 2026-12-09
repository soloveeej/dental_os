"""Diagnostic upper bound: numbering v2's weights chosen on the 600 test scans themselves. Not a result and never
used for a decision: it shows the most v2 could give if its weights were known in advance."""
import itertools, sys
from dataclasses import replace
from pathlib import Path
sys.path.insert(0, "/home/claude/dental_os/packages/dental-seg/src")
from alignerseg.numbering import NumberingConfig  # noqa: E402
from dentalseg import numbering2 as n2  # noqa: E402
N = Path(sys.argv[1])
for route in sys.argv[2:]:
    recs = {route: n2.read_records(N / f"records_{route}_test.jsonl")}
    model = dict(n2.load_model(N / f"model_{route}.json"), config={})
    base = sum(r["all_correct"] == 1.0 for r in n2.evaluate(recs, None, modes=("network",)) if not r["failed"])
    best = []
    for wn, ws, mg in itertools.product((0.0, 0.1, 0.2, 0.4, 0.7), (0.5, 1.0, 2.0, 3.0), (0.5, 1.0, 2.0)):
        cfg = replace(NumberingConfig(), w_net=wn, w_shape=ws, min_gain=mg)
        rows = [r for r in n2.evaluate(recs, model, modes=("v2",), cfg=cfg) if not r["failed"]]
        ac = sum(r["all_correct"] == 1.0 for r in rows)
        best.append((ac, wn, ws, mg, sum(r["renumbered"] for r in rows)))
    best.sort(reverse=True)
    print(route, "network:", base, "| best 5 (every number correct, w_net, w_shape, min_gain, renumbered):", best[:5],
          "| worst:", best[-1])
