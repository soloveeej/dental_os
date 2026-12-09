import csv, sys, statistics as st
from pathlib import Path
R, SL = Path(sys.argv[1]), Path(sys.argv[2])
def rows(p): return {r["name"]: r for r in csv.DictReader(open(p, newline=""))}
a, b = rows(R / "bench_base/per_scan.csv"), rows(R / "bench_b/per_scan.csv")
def f(r, k):
    try: return float(r[k])
    except (ValueError, KeyError): return float("nan")
def codes(r, k): return [int(x) for x in (r.get(k) or "").split()]
names = sorted(a)
clean = set(x.strip() for x in (SL / "test_clean.txt").read_text().splitlines() if x.strip() and not x.startswith("#"))
ff = set(x.strip() for x in (SL / "frame_failures.txt").read_text().splitlines() if x.strip() and not x.startswith("#"))
for label, sub in (("600", names), ("clean", [n for n in names if n in clean]), ("frame_ok", [n for n in names if n not in ff])):
    dt = [f(b[n], "tooth_identification") - f(a[n], "tooth_identification") for n in sub]
    miss_a = sum(len(codes(a[n], "missed")) for n in sub); miss_b = sum(len(codes(b[n], "missed")) for n in sub)
    ext_a = sum(len(codes(a[n], "extra")) for n in sub); ext_b = sum(len(codes(b[n], "extra")) for n in sub)
    ngt = sum(f(a[n], "n_gt_teeth") for n in sub) if "n_gt_teeth" in a[sub[0]] else float("nan")
    print(f"{label}: n {len(sub)}  TIA better/worse {sum(d>1e-9 for d in dt)}/{sum(d<-1e-9 for d in dt)}  "
          f"missed teeth (wrong or not found) base {miss_a} B {miss_b}  extra codes base {ext_a} B {ext_b}  gt teeth {ngt:.0f}")
# biggest TIA losses for B
worst = sorted(names, key=lambda n: f(b[n], "tooth_identification") - f(a[n], "tooth_identification"))[:15]
print("largest TIA losses (B - base):")
for n in worst:
    print(f"  {n:16s} TIA {f(a[n],'tooth_identification'):.3f} -> {f(b[n],'tooth_identification'):.3f}  mIoU {f(a[n],'miou'):.3f} -> {f(b[n],'miou'):.3f}"
          f"  missed {a[n]['missed'] or '-'} -> {b[n]['missed'] or '-'}  {'CLEAN' if n in clean else ''}{' FF' if n in ff else ''}  flags B: {b[n].get('flags','')[:80]}")
best = sorted(names, key=lambda n: f(b[n], "tooth_identification") - f(a[n], "tooth_identification"))[-8:]
print("largest TIA gains:")
for n in best:
    print(f"  {n:16s} TIA {f(a[n],'tooth_identification'):.3f} -> {f(b[n],'tooth_identification'):.3f}  missed {a[n]['missed'] or '-'} -> {b[n]['missed'] or '-'}  {'CLEAN' if n in clean else ''}{' FF' if n in ff else ''}")
