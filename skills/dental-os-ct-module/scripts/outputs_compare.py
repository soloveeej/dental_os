"""Compare two sets of dental-ct outputs (phantom_outputs.sh): the same phantom analysed with the code of two trees.
The sets hold the JSON outputs only (analysis, planner, fusion): a report, figures or meshes are not compared here.

    python3 outputs_compare.py <before> <after>                  one line per JSON: same / DIFFERS + its top keys
    python3 outputs_compare.py <before> <after> --by-key         for each differing JSON: how many leaves differ,
                                                                 counted by the last key of their path
    python3 outputs_compare.py <before> <after> --show 20        ... and the first 20 differing leaves of each

A leaf is a value at the end of a path: a number, a text, null, a list of numbers, an empty list or an empty table.
A key present on one side only differs from every value, null included.
What names the configuration itself is left out: provenance.parameters and the hashes in provenance.configs; so is
the event id of a confirmation (…/confirmed_by/event), which every run makes anew.
A refactor that must change no result: exit status 0 means every JSON is the same.
A change that must change results: read --by-key and check that ONLY the expected keys differ.
Exit status: 0 every JSON is the same; 1 a JSON differs or is missing on one side; 2 wrong arguments or no JSON at all
in one of the folders (then nothing was compared).
Generate both sets in the same environment: the fusion's numbers differ in the 4th decimal between environments
(seen 09.12.2026: the committed platform fixtures against a fresh run of the same code).
"""
import collections
import json
import sys
from pathlib import Path

argv, args, SHOW, BY_KEY = sys.argv[1:], [], 0, False
while argv:
    a = argv.pop(0)
    if a == "--by-key":
        BY_KEY = True
    elif a == "--show" and argv and argv[0].isdigit():
        SHOW, BY_KEY = int(argv.pop(0)), True
    elif a.startswith("--"):
        print(f"unknown option {a}\n\n{__doc__}")
        sys.exit(2)
    else:
        args.append(a)
if len(args) != 2:
    print(__doc__)
    sys.exit(2)
A, B = Path(args[0]), Path(args[1])
ABSENT = "<absent>"                     # shown for a key that one of the two sides does not have


def leaves(x, path=()):
    if isinstance(x, dict):
        if isinstance(x.get("provenance"), dict):
            x = {**x, "provenance": {k: v for k, v in x["provenance"].items() if k not in ("parameters", "configs")}}
        if not x:
            yield path, {}
        for k, v in x.items():
            yield from leaves(v, path + (str(k),))
    elif isinstance(x, list) and x and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in x):
        yield path, tuple(x)
    elif isinstance(x, list):
        if not x:
            yield path, []
        for i, v in enumerate(x):
            yield from leaves(v, path + (f"[{i}]",))
    elif path[-2:] == ("confirmed_by", "event"):
        return                                   # the event id of a confirmation is made anew by every run
    else:
        yield path, x


def differ(a: dict, b: dict, p: tuple) -> bool:
    return (p in a) != (p in b) or (p in a and a[p] != b[p])


files_a = {p.relative_to(A) for p in A.rglob("*.json")}
files_b = {p.relative_to(B) for p in B.rglob("*.json")}
for folder, found in ((A, files_a), (B, files_b)):
    if not found - {Path("fixtures.json")}:
        print(f"no JSON under {folder}: nothing was compared")
        sys.exit(2)
bad = 0
for rel in sorted(files_a | files_b):
    if rel.name == "fixtures.json":
        continue
    if rel not in files_b:
        print(f"only in the first   {rel}")
        bad += 1
        continue
    if rel not in files_a:
        print(f"only in the second  {rel}")
        bad += 1
        continue
    a = dict(leaves(json.loads((A / rel).read_text(encoding="utf-8"))))
    b = dict(leaves(json.loads((B / rel).read_text(encoding="utf-8"))))
    diff = sorted(p for p in set(a) | set(b) if differ(a, b, p))
    if not diff:
        print(f"same                {rel}")
        continue
    bad += 1
    top = collections.Counter(p[0] if p else "(the whole file)" for p in diff)
    if not BY_KEY:
        print(f"DIFFERS             {rel}   top keys: {', '.join(sorted(top))}")
        continue
    by = collections.Counter(next((k for k in reversed(p) if not k.startswith("[") and not k.isdigit()), "?")
                             for p in diff)
    print(f"DIFFERS             {rel}   {len(diff)} of {len(set(a) | set(b))} leaves; by key: {dict(by.most_common(12))}; "
          f"top: {dict(top)}")
    for p in diff[:SHOW]:
        print(f"      {'/'.join(p)[:100]}: {a.get(p, ABSENT)!r} -> {b.get(p, ABSENT)!r}"[:260])
print(f"files that differ or are missing: {bad}")
sys.exit(1 if bad else 0)
