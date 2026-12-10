"""Where the analysis.json files of two output sets of phantom_outputs.sh differ: which pairs, sites and teeth.

    python3 what_changed.py <before> <after>        (the two <out dir> folders, each holding dental-ct/.../analysis.json)

For every analysis.json found in either set: each list of records under "pairs" and "structures" (interdental pairs,
root proximity, mini-screw sites, implant sites ...) record by record - keyed by its "pair", else its "fdi", else its
place in the list - with the fields that changed; the other parts of "structures" by their changed keys; then the
teeth whose record changed.  A file, a part or a record present on one side only is said so.  The parts are found by
what the files hold, not by a fixed list.  outputs_compare.py compares every leaf of every JSON, the other top-level
keys too; this script only names where in the analysis.
Exit status: 0 compared (a file with nothing printed under it but "teeth changed: []" has no change in these
parts); 2 wrong arguments or no analysis.json present in both sets."""
import collections
import json
import sys
from pathlib import Path

if len(sys.argv) != 3:
    print(__doc__)
    sys.exit(2)
A, B = Path(sys.argv[1]), Path(sys.argv[2])


def side(in_second: bool) -> str:
    return "only in the second set" if in_second else "only in the first set"


def changed_keys(a: dict, b: dict) -> list:
    return sorted(k for k in set(a) | set(b) if (k in a) != (k in b) or (k in a and a[k] != b[k]))


def records(items: list) -> dict:
    out, seen = {}, collections.Counter()
    for i, rec in enumerate(items):
        if isinstance(rec, dict) and "pair" in rec:
            key = "pair " + "-".join(map(str, rec["pair"]))
        elif isinstance(rec, dict) and "fdi" in rec:
            key = f"fdi {rec['fdi']}"
        else:
            key = f"[{i}]"
        seen[key] += 1
        out[key if seen[key] == 1 else f"{key} #{seen[key]}"] = rec
    return out


rels = sorted({p.relative_to(A) for p in A.rglob("analysis.json")} | {p.relative_to(B) for p in B.rglob("analysis.json")})
both = 0
for rel in rels:
    fa, fb = A / rel, B / rel
    if not fa.exists() or not fb.exists():
        print("==", rel, "-", side(fb.exists()))
        continue
    both += 1
    a, b = json.loads(fa.read_text(encoding="utf-8")), json.loads(fb.read_text(encoding="utf-8"))
    print("==", rel)
    for sec in ("pairs", "structures"):
        sa, sb = a.get(sec), b.get(sec)
        if not isinstance(sa, dict) or not isinstance(sb, dict):
            print(f"{sec}: not a table of parts on both sides" + (" - and it differs" if sa != sb else ""))
            continue
        for part in sorted(set(sa) | set(sb)):
            if part not in sa or part not in sb:
                print(f"{sec}/{part}: {side(part in sb)}")
                continue
            xa, xb = sa[part], sb[part]
            if xa == xb:
                continue
            if isinstance(xa, list) and isinstance(xb, list):
                ra, rb = records(xa), records(xb)
                for key in sorted(set(ra) | set(rb)):
                    if key not in ra or key not in rb:
                        print(f"{sec}/{part} {key}: {side(key in rb)}")
                    elif ra[key] != rb[key] and isinstance(ra[key], dict) and isinstance(rb[key], dict):
                        fields = {f: (ra[key].get(f, "<absent>"), rb[key].get(f, "<absent>"))
                                  for f in changed_keys(ra[key], rb[key])}
                        print(f"{sec}/{part} {key}:", json.dumps(fields, ensure_ascii=False)[:600])
                    elif ra[key] != rb[key]:
                        print(f"{sec}/{part} {key}: differs")
            elif isinstance(xa, dict) and isinstance(xb, dict):
                print(f"{sec}/{part}: changed keys {changed_keys(xa, xb)}")
            else:
                print(f"{sec}/{part}: differs")
    ta, tb = a.get("teeth"), b.get("teeth")
    if isinstance(ta, dict) and isinstance(tb, dict):
        print("teeth changed:", changed_keys(ta, tb))
    else:
        print("teeth: not a table on both sides" + (" - and it differs" if ta != tb else ""))
if not both:
    print(f"no analysis.json present in both {A} and {B}: name the two output folders of phantom_outputs.sh")
    sys.exit(2)
