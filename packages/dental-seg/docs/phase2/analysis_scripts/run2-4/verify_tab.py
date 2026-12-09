import csv, sys, statistics as st
R = sys.argv[1]
for v in ["teeth3ds_v1", "teeth3ds_v1_tta", "cand_b", "cand_b_tta"]:
    rows = list(csv.DictReader(open(f"{R}/bench_{v}/per_scan.csv")))
    f = lambda k: st.fmean(float(r[k]) for r in rows if r[k] != "")
    ac = [float(r["all_correct"]) for r in rows]
    rev = [int(r["needs_review"]) for r in rows]
    silent = sum(1 for a, n in zip(ac, rev) if a < 1 and n == 0)
    fa = sum(1 for a, n in zip(ac, rev) if a == 1 and n == 1)
    tp = sum(int(r["det_tp"]) for r in rows); fn = sum(int(r["det_fn"]) for r in rows); fp = sum(int(r["det_fp"]) for r in rows)
    p = tp / (tp + fp); rc = tp / (tp + fn); F1 = 2 * p * rc / (p + rc)
    tsa, tla, tir = f("TSA"), f("exp_neg_TLA"), f("TIR")
    print(f"{v:16s} n={len(rows)} mIoU {f('miou'):.4f} TIA {f('tooth_identification'):.4f} allc {st.fmean(ac):.4f} TIR {tir:.4f} "
          f"ASSD {f('boundary_assd_mm'):.4f} HD95 {f('boundary_hd95_mm'):.4f} F1 {F1:.4f} score {(tsa+tla+tir)/3:.4f} "
          f"rev {sum(rev)} silent {silent} falsealarm {fa} wrong {sum(1 for a in ac if a<1)} sec_med {st.median(float(r['seconds']) for r in rows):.2f}")
