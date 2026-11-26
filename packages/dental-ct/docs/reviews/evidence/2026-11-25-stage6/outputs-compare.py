"""Compare two sets of dental-ct outputs (before/after a refactor that must change no result): every JSON equal
except provenance.configs.thresholds.yaml and the parameters snapshot, which name the configuration itself."""
import json, sys
from pathlib import Path

A, B = Path(sys.argv[1]), Path(sys.argv[2])


def strip(d):
    d = json.loads(json.dumps(d))
    def walk(x):
        if isinstance(x, dict):
            p = x.get("provenance")
            if isinstance(p, dict):
                p.pop("parameters", None)
                (p.get("configs") or {}).pop("thresholds.yaml", None)
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
    walk(d)
    return d


bad = 0
for f in sorted(A.rglob("*.json")):
    g = B / f.relative_to(A)
    if not g.exists():
        print("missing", g); bad += 1; continue
    a, b = json.loads(f.read_text()), json.loads(g.read_text())
    if strip(a) != strip(b):
        bad += 1
        print("DIFFERS", f.relative_to(A))
        sa, sb = strip(a), strip(b)
        for k in sorted(set(sa) | set(sb)):
            if sa.get(k) != sb.get(k):
                print("   key", k)
    else:
        print("same   ", f.relative_to(A))
print("differences:", bad)
sys.exit(1 if bad else 0)
