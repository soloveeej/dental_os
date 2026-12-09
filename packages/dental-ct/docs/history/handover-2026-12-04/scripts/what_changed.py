"""What changed in the phantom's analysis.json between two output sets, pair by pair (TAD sites and interdental)."""
import json
import sys
from pathlib import Path

A, B = Path(sys.argv[1]), Path(sys.argv[2])
for mode in ("research", "clinical", "small_field"):
    fa, fb = A / f"dental-ct/{mode}/analysis.json", B / f"dental-ct/{mode}/analysis.json"
    if not fa.exists():
        continue
    a, b = json.loads(fa.read_text()), json.loads(fb.read_text())
    print("==", mode)
    for sec, key in ((("structures", "tad_sites"), "tad"), (("pairs", "interdental"), "idd")):
        xa = {tuple(p["pair"]): p for p in a[sec[0]].get(sec[1], [])}
        xb = {tuple(p["pair"]): p for p in b[sec[0]].get(sec[1], [])}
        for k in sorted(set(xa) | set(xb)):
            pa, pb = xa.get(k, {}), xb.get(k, {})
            if pa == pb:
                continue
            ch = {f: (pa.get(f), pb.get(f)) for f in sorted(set(pa) | set(pb)) if pa.get(f) != pb.get(f)}
            print(key, k, json.dumps(ch, ensure_ascii=False)[:600])
    ta = {f: t for f, t in a.get("teeth", {}).items()}
    tb = {f: t for f, t in b.get("teeth", {}).items()}
    nt = [f for f in set(ta) | set(tb) if ta.get(f) != tb.get(f)]
    print("teeth changed:", sorted(nt))
