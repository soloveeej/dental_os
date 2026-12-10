# -*- coding: utf-8 -*-
"""Synchronise BT <-> hazard links in hazards.py (round-2 finding 28) by rewriting list literals.
Usage: python3 -I r2_link.py <hazards.py>"""
import importlib.util, re, sys
from pathlib import Path
p = Path(sys.argv[1])
spec = importlib.util.spec_from_file_location("hz", p); hz = importlib.util.module_from_spec(spec); spec.loader.exec_module(hz)
BT = {b[0]: [list(b[1]), list(b[2])] for b in hz.BT}
HB = {h["id"]: list(h["bt"]) for h in hz.H}
# removals (finding 23: no shared requirement)
for bt_id, hid in (("BT-21", "H01"), ("BT-62", "H12")):
    if hid in BT[bt_id][0]: BT[bt_id][0].remove(hid)
    if bt_id in HB[hid]: HB[hid].remove(bt_id)
# pair links (finding 28): hazard, BT
LINKS = [("H01","BT-37"),("H01","BT-39"),("H01","BT-36"),("H01","BT-60"),("H02","BT-01"),("H02","BT-60"),
         ("H03","BT-57"),("H03","BT-60"),("H04","BT-60"),("H06","BT-57"),("H06","BT-41"),("H12","BT-59"),
         ("H12","BT-60"),("H14","BT-31"),("H17","BT-60"),("H18","BT-60"),("H23","BT-64"),("H25","BT-12"),
         ("H25","BT-56"),("H25","BT-65"),("H27","BT-40"),("H28","BT-41"),("H30","BT-12"),("H30","BT-52"),
         ("H31","BT-40"),("H32","BT-89"),("H33","BT-32"),("H33","BT-71"),("H33","BT-65")]
for hid, b in LINKS:
    if hid not in BT[b][0]: BT[b][0].append(hid)
# two-way sync: every hazard listed by a BT lists that BT
for b, (hs, _) in BT.items():
    for hid in hs:
        if b not in HB[hid]: HB[hid].append(b)
num = lambda x: int(re.sub(r"\D", "", x))
s = p.read_text(encoding="utf-8")
# rewrite BT hazard lists
for b, (hs, _) in BT.items():
    hs_sorted = sorted(hs, key=num)
    pat = re.compile(r'\("' + re.escape(b) + r'", \[[^\]]*\]')
    new = '("' + b + '", [' + ", ".join(f'"{x}"' for x in hs_sorted) + ']'
    s, n = pat.subn(new, s)
    assert n == 1, (b, n)
# rewrite hazard bt lists
for hid, bts in HB.items():
    m = re.search(r'hz\(id="' + hid + r'"', s); assert m, hid
    start = m.end()
    m2 = re.compile(r'\n   bt=\[[^\]]*\],').search(s, start); assert m2, hid
    new = '\n   bt=[' + ", ".join(f'"{x}"' for x in sorted(bts, key=num)) + '],'
    s = s[:m2.start()] + new + s[m2.end():]
p.write_text(s, encoding="utf-8")
print("links synced")
