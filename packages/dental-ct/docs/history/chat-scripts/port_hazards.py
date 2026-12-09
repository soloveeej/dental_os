"""Carry the hazard texts that audit stages 2-3 (commit c2643df) added straight to phase3-hazards.csv into the build
data p3/hazards.py, so that the build gives back the committed table.  Every such change appends text to `causes`,
`control_protective` (build field `protect`) or `residual_risk` (`residual`) of one hazard.
usage: python3 -I port_hazards.py <repository> <p3/hazards.py> [<revision with the old table> default 9674e5f]"""
import csv
import io
import re
import subprocess
import sys
from pathlib import Path

repo, target = sys.argv[1], Path(sys.argv[2])
old_rev = sys.argv[3] if len(sys.argv) > 3 else "9674e5f"
REL = "packages/dental-ct/docs/ct-analysis/phase3-hazards.csv"


def rows(rev):
    t = subprocess.run(["git", "-C", repo, "show", f"{rev}:{REL}"], capture_output=True, text=True, check=True).stdout
    return {r["id"]: r for r in csv.DictReader(io.StringIO(t.lstrip("﻿")))}


a, b = rows(old_rev), rows("HEAD")
s = target.read_text(encoding="utf-8")
field = {"causes": "causes", "control_protective": "protect", "residual_risk": "residual"}
n = 0
for hid in a:
    for col in a[hid]:
        old, new = a[hid][col], b[hid][col]
        if old == new:
            continue
        assert col in field, f"{hid}: column {col} changed - not a text this script carries"
        assert new.startswith(old), f"{hid}.{col}: the change is not an appended text"
        m = re.search(r'(?ms)^hz\(id="%s".*?(?=^hz\(id=|\Z)' % re.escape(hid), s)
        assert m, hid
        block = m.group(0)
        lit = f'{field[col]}="{old}"'
        assert block.count(lit) == 1, f"{hid}.{col}: {block.count(lit)} matches"
        assert '"' not in new[len(old):] and "\\" not in new[len(old):], f"{hid}.{col}: the added text needs escaping"
        s = s[:m.start()] + block.replace(lit, f'{field[col]}="{new}"') + s[m.end():]
        n += 1
        print(f"carried {hid}.{col}: +{len(new) - len(old)} characters")
target.write_text(s, encoding="utf-8")
print("fields carried:", n)
