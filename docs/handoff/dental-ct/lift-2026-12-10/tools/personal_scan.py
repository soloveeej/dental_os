#!/usr/bin/env python3
"""Count the lines of files that match given kinds of personal strings, without printing the text.

usage: personal_scan.py <patterns.json> <folder-or-file> [...]   -> file, kind, number of lines
patterns.json maps a kind to a regular expression (read case-blind): the names and places that must not be copied
are themselves such a list, so the file lies outside the repository and is not lifted with this script.  Two kinds
are built in: an e-mail address and a number shaped like a Ukrainian phone number.
It finds layouts, not meaning; the repository's guard stays the judge of what may enter git.
"""
import json, pathlib, re, sys

KINDS = {kind: re.compile(rx, re.I) for kind, rx in json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8")).items()}
KINDS["email"] = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
KINDS["phone"] = re.compile(r"(?<![\d.])(?:\+?38)?0\d{2}[ -]?\d{3}[ -]?\d{2}[ -]?\d{2}(?![\d.])")
rows = []
for arg in sys.argv[2:]:
    root = pathlib.Path(arg)
    files = [root] if root.is_file() else sorted(p for p in root.rglob("*") if p.is_file())
    for p in files:
        try:
            text = p.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            rows.append((str(p), "not-utf8", 1))
            continue
        for kind, rx in KINDS.items():
            n = sum(1 for line in text.splitlines() if rx.search(line))
            if n:
                rows.append((str(p.relative_to(root)) if root.is_dir() else p.name, kind, n))
for r in rows:
    print("\t".join(map(str, r)))
print(f"# files with a hit: {len({r[0] for r in rows})}", file=sys.stderr)
