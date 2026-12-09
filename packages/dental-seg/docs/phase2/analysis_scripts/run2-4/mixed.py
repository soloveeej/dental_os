"""Do the numbering-only errors sit in arches whose ground truth has a molar-sized 'premolar' (a deciduous second
molar in a premolar position: Teeth3DS+ has no deciduous codes, PED-07)? md of ground-truth types 4/5 vs type 6."""
import sys
from pathlib import Path
import numpy as np
sys.path.insert(0, "/home/claude/dental_os/packages/dental-seg/src")
from dentalseg import numbering2 as n2  # noqa: E402
N = Path(sys.argv[1]); A = Path(sys.argv[2])
gts = {r["name"]: r for r in n2.read_records(N / "gt_test.jsonl")}


def big_premolar(rec):
    reg = rec["regions"]
    t = (np.asarray(reg["classes"]) - 1) % 8 + 1
    md = np.asarray(reg["width_mm"])
    pm = md[(t == 4) | (t == 5)]
    m6 = md[t == 6]
    return bool(len(pm) and len(m6) and pm.max() >= 0.9 * m6.mean())


def no_second_molar(rec):
    t = (np.asarray(rec["regions"]["classes"]) - 1) % 8 + 1
    return not np.any(t == 7)


all_flags = [big_premolar(r) for r in gts.values() if r.get("regions")]
print(f"all test arches with ground truth: {len(all_flags)}, molar-sized premolar {sum(all_flags)}")
for route in sys.argv[3:]:
    names = (A / f"numbering_only_{route}.txt").read_text().split()
    have = [gts[n] for n in names if n in gts and gts[n].get("regions")]
    bp = sum(big_premolar(r) for r in have)
    ns = sum(no_second_molar(r) for r in have)
    print(f"{route}: numbering-only {len(names)} (ground truth for {len(have)}): molar-sized premolar {bp}, no second molar {ns}")
