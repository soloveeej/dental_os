"""Check the D-44 claims of run2_results_uk.md: run 2-2 second pass vs run 2-1 teeth3ds_v1 on the 600."""
import csv
import statistics as st
import sys
from pathlib import Path

new_p, old_p, slices = (Path(x) for x in sys.argv[1:4])


def rows(p):
    with open(p, newline="") as f:
        return {r["name"]: r for r in csv.DictReader(f)}


new, old = rows(new_p), rows(old_p)
print("rows", len(new), len(old), "same names", set(new) == set(old))


def fl(r, k):
    v = r.get(k, "")
    try:
        return float(v)
    except ValueError:
        return float("nan")


sp = [n for n, r in new.items() if r["midline_second_pass"] == "1"]
shifts = sorted(abs(fl(new[n], "midline_shift_mm")) for n in sp)
q = st.quantiles(shifts, n=10)
print("second pass", len(sp), "median", round(st.median(shifts), 2), "p90", round(q[8], 2), "max", round(max(shifts), 2))
after = [abs(fl(new[n], "midline_central_area_median")) for n in sp]
after = [a for a in after if a == a]
print("after pass |central_area_median|: n", len(after), "max", round(max(after), 3), "median", round(st.median(after), 3))
big = sorted(((round(a, 2), n) for n, a in ((n, abs(fl(new[n], "midline_central_area_median"))) for n in sp) if a == a and a > 0.7), reverse=True)
print("after > 0.7 mm:", len(big), big[:5])


def load(name):
    return [x.strip() for x in (slices / f"{name}.txt").read_text().splitlines() if x.strip() and not x.startswith("#")]


for sl in ("frame_midline_through_central", "frame_ok", "frame_failures", "test_600"):
    names = load(sl)
    s2 = [n for n in names if n in sp]
    d_tia = [fl(new[n], "tooth_identification") - fl(old[n], "tooth_identification") for n in names]
    d_ac = [fl(new[n], "all_correct") - fl(old[n], "all_correct") for n in names]
    d_m = [fl(new[n], "miou") - fl(old[n], "miou") for n in names]
    print(f"{sl}: n {len(names)} second-pass {len(s2)}",
          "TIA better/worse", sum(d > 1e-9 for d in d_tia), sum(d < -1e-9 for d in d_tia),
          "all_correct +/-", sum(d > 0 for d in d_ac), sum(d < 0 for d in d_ac),
          "mIoU better/worse(>0.001)", sum(d > 0.001 for d in d_m), sum(d < -0.001 for d in d_m),
          "mean TIA old/new", round(st.mean(fl(old[n], 'tooth_identification') for n in names), 4),
          round(st.mean(fl(new[n], 'tooth_identification') for n in names), 4),
          "all_correct old/new", sum(fl(old[n], 'all_correct') for n in names), sum(fl(new[n], 'all_correct') for n in names))
    if sl == "frame_midline_through_central":
        print("  shifts in slice:", sorted(round(abs(fl(new[n], "midline_shift_mm")), 1) for n in s2))

no = [n for n in new if n not in sp]
dm = sorted(((abs(fl(new[n], "miou") - fl(old[n], "miou")), n) for n in no), reverse=True)
print("no second pass:", len(no), "largest |dmIoU|:", [(round(d, 4), n) for d, n in dm[:4]])
print("  changed > 0.001:", sum(d > 0.001 for d, _ in dm))
for d, n in dm[:2]:
    print("  ", n, "pose old/new", old[n].get("pose"), new[n].get("pose"), "mIoU", round(fl(old[n], "miou"), 3), round(fl(new[n], "miou"), 3))
hook = load("frame_hook_shaped_arch")
print("hook arch_end_angle (pred):", [new[n]["arch_end_angle"] for n in hook])
ok_angles = [fl(new[n], "arch_end_angle") for n in load("frame_ok")]
ok_angles = [a for a in ok_angles if a == a]
print("frame_ok arch_end_angle max", max(ok_angles), "n", len(ok_angles))
for k in ("miou", "tooth_identification", "all_correct"):
    print(k, "600 old/new", round(st.mean(fl(old[n], k) for n in old), 4), round(st.mean(fl(new[n], k) for n in new), 4))
