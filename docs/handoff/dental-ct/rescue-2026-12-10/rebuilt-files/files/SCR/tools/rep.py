# -*- coding: utf-8 -*-
"""Exact-string replacements in a text file.
Usage: python3 -I rep.py <file> <pairs.json>
pairs.json: [[old, new], ...]; each old must occur exactly once."""
import json, sys
from pathlib import Path
p = Path(sys.argv[1])
s = p.read_text(encoding="utf-8")
pairs = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
bad = []
for old, new in pairs:
    n = s.count(old)
    if n != 1:
        bad.append((old[:90], n))
        continue
    s = s.replace(old, new)
if bad:
    print("NOT APPLIED:", bad)
    sys.exit(1)
p.write_text(s, encoding="utf-8")
print(f"ok: {len(pairs)} replacements in {p.name}")
