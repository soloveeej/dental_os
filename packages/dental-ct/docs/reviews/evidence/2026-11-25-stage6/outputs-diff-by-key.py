"""Leaf-level differences between two sets of dental-ct outputs, counted by the last key of the path (provenance
parameters and the configuration's hash left out)."""
import collections, json, sys
from pathlib import Path

A, B = Path(sys.argv[1]), Path(sys.argv[2])


def leaves(x, path=()):
    if isinstance(x, dict):
        if "provenance" in x and isinstance(x["provenance"], dict):
            x = {**x, "provenance": {k: v for k, v in x["provenance"].items() if k not in ("parameters", "configs")}}
        for k, v in x.items():
            yield from leaves(v, path + (str(k),))
    elif isinstance(x, list) and x and all(isinstance(v, (int, float)) for v in x):
        yield path, tuple(x)
    elif isinstance(x, list):
        for i, v in enumerate(x):
            yield from leaves(v, path + (f"[{i}]",))
    else:
        yield path, x


for f in sorted(A.rglob("*.json")):
    g = B / f.relative_to(A)
    a, b = dict(leaves(json.loads(f.read_text()))), dict(leaves(json.loads(g.read_text())))
    diff = [p for p in set(a) | set(b) if a.get(p) != b.get(p)]
    if not diff:
        print("same   ", f.relative_to(A))
        continue
    by = collections.Counter(next((k for k in reversed(p) if not k.startswith("[") and not k.isdigit()), "?") for p in diff)
    top = collections.Counter(p[0] for p in diff)
    print("DIFFERS", f.relative_to(A), len(diff), "leaves; by key:", dict(by.most_common(12)), "; top:", dict(top))
