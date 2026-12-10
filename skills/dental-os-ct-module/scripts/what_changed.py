"""Which teeth and pairs of the phantom's analysis.json differ between two output sets of phantom_outputs.sh:
the TAD sites and the interdental pairs with the fields that changed, then the list of teeth whose record changed.

    python3 what_changed.py <before> <after>        (the two <out dir> folders, each holding dental-ct/<mode>/...)

It reads the modes research, clinical and small_field; outputs_compare.py compares every JSON of the sets.
Exit status: 0 compared (an empty list means no change); 2 wrong arguments or no analysis.json to compare."""
import json
import sys
from pathlib import Path

if len(sys.argv) != 3:
    print(__doc__)
    sys.exit(2)
A, B = Path(sys.argv[1]), Path(sys.argv[2])
seen = 0
for mode in ("research", "clinical", "small_field"):
    fa, fb = A / f"dental-ct/{mode}/analysis.json", B / f"dental-ct/{mode}/analysis.json"
    if not fa.exists() and not fb.exists():
        continue
    if not fa.exists() or not fb.exists():
        print("==", mode, "- only in", "the second" if fb.exists() else "the first", "set")
        continue
    seen += 1
    a, b = json.loads(fa.read_text(encoding="utf-8")), json.loads(fb.read_text(encoding="utf-8"))
    print("==", mode)
    for sec, key in ((("structures", "tad_sites"), "tad"), (("pairs", "interdental"), "idd")):
        xa = {tuple(p["pair"]): p for p in a.get(sec[0], {}).get(sec[1], [])}
        xb = {tuple(p["pair"]): p for p in b.get(sec[0], {}).get(sec[1], [])}
        for k in sorted(set(xa) | set(xb)):
            pa, pb = xa.get(k, {}), xb.get(k, {})
            if pa == pb:
                continue
            ch = {f: (pa.get(f), pb.get(f)) for f in sorted(set(pa) | set(pb)) if pa.get(f) != pb.get(f)}
            print(key, k, json.dumps(ch, ensure_ascii=False)[:600])
    ta, tb = a.get("teeth", {}), b.get("teeth", {})
    print("teeth changed:", sorted(f for f in set(ta) | set(tb) if ta.get(f) != tb.get(f)))
if not seen:
    print(f"no dental-ct/<mode>/analysis.json found in both {A} and {B}: name the two output folders of phantom_outputs.sh")
    sys.exit(2)
