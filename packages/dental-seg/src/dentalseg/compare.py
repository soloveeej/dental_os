"""Paired per-scan comparison of two benchmark runs: ``compare.md`` (NFR-04, T-20, T-21).

* The scan lists must be identical (same names; the 30.10.2026 lesson: a "gain" measured on 955 scans,
  364 of them in the teacher's training set, against the teacher's 591). Different lists raise.
* For every metric: mean paired difference (positive = candidate better, also where lower is better),
  95 % confidence interval from a bootstrap that resamples patients (both jaws and every visit of a
  patient move together: they are not independent), and the T-21 verdicts:
  not worse <=> CI lower bound > -margin; better <=> CI lower bound > 0.
* Margins (T-20): the values the user approved at the Phase 1 gate (G-29, ``T20_MARGINS``), one per metric:
  the larger of the seed-to-seed noise bounds of two replicates of teeth3ds_v1 (G-27). A metric without a
  margin (e.g. when ``margins`` is given explicitly without it) gets the verdict "margin pending", never
  "pass". ``START_MARGINS`` are the starting values used before the replicates (and as the calibration floor).
* A scan the candidate fails on (crash, or a metric missing / NaN where the baseline has a value) is a
  candidate failure: it is listed and the candidate is "worse" on every metric, whatever the other
  scans show - a failure is never dropped from the comparison. A scan failed in both runs is listed and
  left out; one failed only in the baseline is listed.
* Slices with fewer than 20 scans are marked indicative and never pass or fail on their own.
* ``calibrate_margins`` proposes margins from a replicate run (same model, second seed): each margin must
  exceed the seed-to-seed difference; the proposal goes to the user (thresholds are the user's decision).
"""

from __future__ import annotations

import csv
import math
from pathlib import Path

import numpy as np

from alignerseg.splits import patient_of

from .bench import list_sha256

METRICS = {   # name -> +1 higher is better, -1 lower is better
    "miou": 1, "tooth_identification": 1, "all_gt_identified": 1, "all_correct": 1,
    "boundary_assd_mm": -1, "boundary_hd95_mm": -1, "TSA": 1, "exp_neg_TLA": 1, "TIR": 1,
}
START_MARGINS = {"miou": 0.003, "boundary_assd_mm": 0.01}     # T-20 starting values (before the replicates)
# T-20 approved by the user at the Phase 1 gate (G-29): per metric the larger of the proposals from the seed-43
# and seed-44 replicates of teeth3ds_v1 against teeth3ds_v1 itself, on the 591 accepted Teeth3DS+ test scans (G-27)
T20_MARGINS = {"miou": 0.008, "tooth_identification": 0.008, "all_gt_identified": 0.032, "all_correct": 0.030,
               "boundary_assd_mm": 0.014, "boundary_hd95_mm": 0.117, "TSA": 0.003, "exp_neg_TLA": 0.020,
               "TIR": 0.006}
BINARY_METRICS = {"all_gt_identified", "all_correct"}           # per-scan 0/1: one scan is the smallest step
MIN_SLICE_N = 20


class ListMismatch(ValueError):
    """Candidate and baseline were not evaluated on the same scans."""


def read_per_scan(path) -> dict:
    with open(path, newline="") as fh:
        return {r["name"]: r for r in csv.DictReader(fh)}


def _num(x):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(v) else v


def cluster_bootstrap(diffs: dict, n_boot: int = 5000, seed: int = 0) -> tuple[float, float, float]:
    """``diffs``: name -> difference. Mean over scans and a 95 % percentile CI resampling patients."""
    by_p = {}
    for name, d in diffs.items():
        by_p.setdefault(patient_of(name), []).append(d)
    groups = list(by_p.values())
    sums = np.array([sum(g) for g in groups], dtype=np.float64)
    counts = np.array([len(g) for g in groups], dtype=np.float64)
    mean = float(sums.sum() / counts.sum())
    if len(groups) < 2:
        return mean, float("nan"), float("nan")
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(groups), size=(n_boot, len(groups)))
    boot = sums[idx].sum(1) / counts[idx].sum(1)
    lo, hi = np.percentile(boot, [2.5, 97.5])
    return mean, float(lo), float(hi)


def compare(baseline_csv, candidate_csv, margins: dict | None = None, n_boot: int = 5000, seed: int = 0,
            eps: float = 1e-9, slice_key: str | None = "jaw", clean_names=None, slices: dict | None = None) -> dict:
    """Paired comparison on the full list; with ``clean_names`` (the patient-clean subset of the benchmark)
    the same comparison on that subset too (G-22): the gate is decided on the full official list, and a
    subset result worse than the margin becomes an open question in the report. ``slices`` (name -> scan
    names, the frozen lists of ``slices.py``): every metric on each slice too, for T-21 ("better on the slice
    it was made for"); a slice under 20 scans is indicative and never decides."""
    base, cand = read_per_scan(baseline_csv), read_per_scan(candidate_csv)
    if set(base) != set(cand):
        only_b, only_c = sorted(set(base) - set(cand)), sorted(set(cand) - set(base))
        raise ListMismatch(f"scan lists differ: {len(only_b)} only in the baseline (e.g. {only_b[:3]}), "
                           f"{len(only_c)} only in the candidate (e.g. {only_c[:3]})")
    margins = dict(T20_MARGINS if margins is None else margins)
    res = _paired(base, cand, sorted(base), margins, n_boot, seed, eps, slice_key)
    if clean_names is not None:
        keep = sorted(set(clean_names) & set(base))
        sub = _paired(base, cand, keep, margins, n_boot, seed, eps, None) if keep else None
        res["clean"] = sub
        res["open_questions"] = ([f"patient-clean subset: {m} not 'not worse' ({sub['metrics'][m]['n']} scans)"
                                  for m in sub["not_worse_failed"]] if sub else [])
    if slices:
        res["named_slices"] = {}
        for k, names in slices.items():
            keep = sorted(set(names) & set(base))
            if keep:
                sub = _paired(base, cand, keep, margins, n_boot, seed, eps, None)
                sub["indicative"] = len(keep) < MIN_SLICE_N
                sub.pop("per_scan", None)
                res["named_slices"][k] = sub
    return res


def _paired(base: dict, cand: dict, names: list, margins: dict, n_boot: int, seed: int, eps: float,
            slice_key: str | None) -> dict:

    def failed(row):
        return bool(int(row.get("failed") or 0))

    both = sorted(n for n in names if failed(base[n]) and failed(cand[n]))
    cand_only = sorted(n for n in names if failed(cand[n]) and not failed(base[n]))
    base_only = sorted(n for n in names if failed(base[n]) and not failed(cand[n]))
    res = {"n": len(names), "list_sha256": list_sha256(names), "patients": len({patient_of(n) for n in names}),
           "failed_in_both": both, "failed_in_candidate_only": cand_only, "failed_in_baseline_only": base_only,
           "metrics": {}, "slices": {}, "per_scan": []}
    skip = set(both) | set(cand_only) | set(base_only)
    for m, sign in METRICS.items():
        diffs, cand_missing, base_missing, both_missing = {}, [], [], []
        for n in names:
            if n in skip:
                continue
            a, b = _num(base[n].get(m)), _num(cand[n].get(m))
            if a is not None and b is not None:
                diffs[n] = sign * (b - a)
            elif a is not None:
                cand_missing.append(n)
            elif b is not None:
                base_missing.append(n)
            else:
                both_missing.append(n)
        if not diffs and not cand_missing:
            continue
        mg = margins.get(m)
        if diffs:
            mean, lo, hi = cluster_bootstrap(diffs, n_boot, seed)
            arr = np.array(list(diffs.values()))
        else:
            mean = lo = hi = float("nan")
            arr = np.zeros(0)
        n_fail = len(cand_only) + len(cand_missing)
        r = {"n": len(diffs), "n_listed": len(names), "mean": mean, "lo": lo, "hi": hi,
             "better": int((arr > eps).sum()), "worse": int((arr < -eps).sum()) + n_fail, "margin": mg,
             "candidate_failures": n_fail, "candidate_missing": cand_missing, "baseline_missing": base_missing,
             "both_missing": both_missing,
             "baseline": float(np.mean([_num(base[n][m]) for n in diffs])) if diffs else float("nan"),
             "candidate": float(np.mean([_num(cand[n][m]) for n in diffs])) if diffs else float("nan")}
        if n_fail:
            r["not_worse"] = False
        elif mg is None or not np.isfinite(lo):
            r["not_worse"] = None
        else:
            r["not_worse"] = bool(lo > -mg)
        r["better_ci"] = bool(not n_fail and np.isfinite(lo) and lo > 0)
        res["metrics"][m] = r
    res["not_worse_failed"] = sorted(m for m, r in res["metrics"].items() if r["not_worse"] is False)
    if slice_key:
        for val in sorted({base[n].get(slice_key, "") for n in names} - {""}):
            sub = [n for n in names if base[n].get(slice_key) == val and n not in skip]
            d = {n: _num(cand[n]["miou"]) - _num(base[n]["miou"]) for n in sub
                 if _num(cand[n].get("miou")) is not None and _num(base[n].get("miou")) is not None}
            if d:
                mean, lo, hi = cluster_bootstrap(d, n_boot, seed)
                res["slices"][f"{slice_key}={val}"] = {"n": len(d), "metric": "miou", "mean": mean, "lo": lo, "hi": hi,
                                                       "indicative": len(d) < MIN_SLICE_N}
    for n in names:
        row = {"name": n}
        for m, sign in METRICS.items():
            a, b = _num(base[n].get(m)), _num(cand[n].get(m))
            row[m] = None if a is None or b is None else sign * (b - a)
        row["failed"] = ("both" if n in both else "candidate" if n in cand_only else
                         "baseline" if n in base_only else "")
        res["per_scan"].append(row)
    return res


def calibrate_margins(run1_csv, run2_csv, n_boot: int = 5000, seed: int = 0, replicate_check: dict | None = None,
                      environments: tuple[dict, dict] | None = None) -> dict:
    """Seed-to-seed difference of two runs of the same recipe (T-20, G-19). Per metric: the paired mean
    difference with its patient-bootstrap CI; the proposed margin is the larger of the starting value and
    the largest |CI bound|, rounded up to 0.001 (never below 0.001, nor below one scan for per-scan 0/1
    metrics); and, by the user's rule, another seed is needed before T-20
    is approved when |mean difference| exceeds half the proposed margin. Nothing is proposed from a pair
    with failed scans (in either run or both), for a metric with a value missing in either run or both, from a
    replicate that did not repeat the recipe (``replicate_check``), or from two bench runs whose code, library
    versions, device or mode differ (``environments``: their summary.json "environment" records), since any
    of these would be counted as seed noise."""
    import math

    from .bench import same_environment

    r = compare(run1_csv, run2_csv, margins={}, n_boot=n_boot, seed=seed, slice_key=None)
    recipe_ok = True if replicate_check is None else bool(replicate_check.get("valid"))
    env_ok, env_diff = (True, {}) if environments is None else same_environment(*environments)
    out = {"_failures": {"run1_only": r["failed_in_baseline_only"], "run2_only": r["failed_in_candidate_only"],
                         "both": r["failed_in_both"],
                         "note": "failed scans are not seed noise: a margin from a run with failures is not proposed"},
           "_recipe": {"checked": replicate_check is not None, "valid": recipe_ok,
                       "note": "the replicate must differ from the baseline only in the training seed (G-19)"},
           "_environment": {"checked": environments is not None, "same": env_ok, "differences": env_diff,
                            "note": "both runs must be scored by the same code, libraries, device and mode"}}
    clean = not (r["failed_in_baseline_only"] or r["failed_in_candidate_only"] or r["failed_in_both"])
    for m, v in r["metrics"].items():
        noise = max(abs(v["lo"]), abs(v["hi"])) if np.isfinite(v["lo"]) else float("nan")
        start = START_MARGINS.get(m)
        floor = 0.001 if m not in BINARY_METRICS else max(0.001, 1.0 / max(v["n"], 1))   # never a zero margin
        proposed = (math.ceil(max(noise, start or 0.0, floor) * 1000 - 1e-9) / 1000) if np.isfinite(noise) else None
        # a value missing in either run or both (e.g. no boundary when no tooth was predicted) is not seed noise
        missing = {"run1": v["baseline_missing"], "run2": v["candidate_missing"], "both": v["both_missing"]}
        valid = bool(clean and recipe_ok and env_ok and not any(missing.values()) and proposed is not None)
        out[m] = {"seed_to_seed_mean": v["mean"], "ci": [v["lo"], v["hi"]], "noise_bound": noise,
                  "start_margin": start, "proposed_margin": proposed if valid else None, "n": v["n"],
                  "missing_values": missing, "proposal_valid": valid,
                  "start_margin_above_noise": None if start is None else bool(start > noise),
                  "another_seed_needed": (bool(abs(v["mean"]) > proposed / 2) if valid else None)}
    return out


def _replicate_ok(p: dict) -> tuple[bool, str]:
    if not p["_recipe"]["valid"]:
        return False, "not a pure seed replicate (recipe check failed)"
    if not p["_environment"]["same"]:
        return False, "the two runs were scored in different environments"
    if any(p["_failures"][x] for x in ("run1_only", "run2_only", "both")):
        return False, "failed scans"
    return True, ""


def combine_margins(proposals: dict) -> dict:
    """T-20 from several replicates (G-27): ``proposals`` = {label: calibrate_margins output}, each made against
    the same baseline on the same list (e.g. seed 42 vs 43 and 42 vs 44). A replicate that is not valid as a
    whole (recipe check failed, different evaluation environments, failed scans) is left out and listed - it
    measured something other than seed noise. Over the valid ones (at least two), the margin of a metric is the
    largest proposed margin, and a metric gets one only when every valid replicate proposes one for it, on the
    same number of scans; the half-margin rule is not applied again (no further seed, by the user's decision)."""
    labels = sorted(proposals)
    status = {k: _replicate_ok(proposals[k]) for k in labels}
    valid = [k for k in labels if status[k][0]]
    metrics = [m for m in proposals[labels[0]] if not m.startswith("_")]
    out = {"_rule": "G-27: margin = the largest proposed margin over the valid seed replicates (at least two); a "
                    "metric gets one only if every valid replicate proposes one; no further seed",
           "_replicates": {k: {"used": status[k][0], "excluded_because": status[k][1] or None,
                               "recipe_valid": proposals[k]["_recipe"]["valid"],
                               "environment_same": proposals[k]["_environment"]["same"],
                               "failed_scans": sum(len(proposals[k]["_failures"][x]) for x in ("run1_only", "run2_only", "both"))}
                           for k in labels},
           "_enough_replicates": len(valid) >= 2}
    for m in metrics:
        rows = {k: proposals[k].get(m) for k in valid}
        ns = {r["n"] for r in rows.values() if r}
        ok = (len(valid) >= 2 and all(r is not None and r.get("proposal_valid") for r in rows.values())
              and len(ns) == 1)
        out[m] = {"margin": max(r["proposed_margin"] for r in rows.values()) if ok else None, "valid": ok,
                  "n": ns.pop() if len(ns) == 1 else sorted(ns),
                  "start_margin": next((proposals[k][m].get("start_margin") for k in labels if proposals[k].get(m)), None),
                  "proposed": {k: (proposals[k].get(m) or {}).get("proposed_margin") for k in labels},
                  "seed_to_seed_mean": {k: (proposals[k].get(m) or {}).get("seed_to_seed_mean") for k in labels},
                  "ci": {k: (proposals[k].get(m) or {}).get("ci") for k in labels}}
    return out


def _fmt(x, nd=4):
    return "—" if x is None or (isinstance(x, float) and not np.isfinite(x)) else f"{x:+.{nd}f}"


def write_compare_md(res: dict, path, baseline_name: str, candidate_name: str) -> None:
    L = [f"# compare: {candidate_name} vs {baseline_name}", "",
         f"Identical scan lists: **yes** ({res['n']} scans, {res['patients']} patients, list sha256 "
         f"`{res['list_sha256'][:16]}…`). Failed only in the candidate: **{len(res['failed_in_candidate_only'])}**"
         f" (each makes the candidate worse on every metric); only in the baseline: "
         f"{len(res['failed_in_baseline_only'])}; in both (left out): {len(res['failed_in_both'])}.", "",
         ("**Not worse failed on: " + ", ".join(res["not_worse_failed"]) + "**" if res["not_worse_failed"]
          else "No metric failed its not-worse test (metrics without a margin are pending)."), "",
         "Differences are candidate − baseline, signed so that positive = candidate better. 95 % CI: bootstrap "
         "over patients. Not worse: CI lower bound > −margin; better: CI lower bound > 0 (T-21).", "",
         "| Metric | n compared / listed | Baseline | Candidate | Δ mean | 95 % CI | Margin | Not worse | Better | Scans better / worse |",
         "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for m, r in res["metrics"].items():
        nw = ("**no** (candidate failures)" if r["candidate_failures"] else
              "margin pending" if r["not_worse"] is None else ("yes" if r["not_worse"] else "**no**"))
        L.append(f"| {m} | {r['n']} / {r['n_listed']} | {r['baseline']:.4f} | {r['candidate']:.4f} | {_fmt(r['mean'])} | "
                 f"{_fmt(r['lo'])} … {_fmt(r['hi'])} | {r['margin'] if r['margin'] is not None else '—'} | {nw} | "
                 f"{'yes' if r['better_ci'] else 'no'} | {r['better']} / {r['worse']} |")
    if "clean" in res:
        c = res["clean"]
        L += ["", "## Patient-clean subset (G-22)", ""]
        if c is None:
            L.append("No scan of the list is patient-clean.")
        else:
            L += [f"{c['n']} scans, {c['patients']} patients with no scan in training. The gate is decided on the full "
                  "official list above; a metric that is not 'not worse' here is an open question for the report.", "",
                  "| Metric | n | Baseline | Candidate | Δ mean | 95 % CI | Not worse |", "| --- | --- | --- | --- | --- | --- | --- |"]
            for m, r in c["metrics"].items():
                nw = ("**no**" if r["not_worse"] is False else "margin pending" if r["not_worse"] is None else "yes")
                L.append(f"| {m} | {r['n']} | {r['baseline']:.4f} | {r['candidate']:.4f} | {_fmt(r['mean'])} | "
                         f"{_fmt(r['lo'])} … {_fmt(r['hi'])} | {nw} |")
        if res.get("open_questions"):
            L += ["", "**Open questions:** " + "; ".join(res["open_questions"]) + "."]
    if res["slices"]:
        L += ["", "## Slices (mIoU)", "", "| Slice | n | Δ mean | 95 % CI | |", "| --- | --- | --- | --- | --- |"]
        for k, s in res["slices"].items():
            L.append(f"| {k} | {s['n']} | {_fmt(s['mean'])} | {_fmt(s['lo'])} … {_fmt(s['hi'])} | "
                     f"{'indicative (n < 20)' if s['indicative'] else ''} |")
    if res.get("named_slices"):
        L += ["", "## Frozen slices (docs/phase2/slices)", "",
              "Each slice compared like the full list; under 20 scans indicative only. Δ = candidate − baseline, "
              "positive = better; 'better' = CI lower bound > 0 (T-21).", "",
              "| Slice | n | mIoU Δ (CI) | TIA Δ (CI) | every number correct Δ (CI) | ASSD Δ mm (CI) | better on | |",
              "| --- | --- | --- | --- | --- | --- | --- | --- |"]
        for k, sub in res["named_slices"].items():
            def cell(m):
                r = sub["metrics"].get(m)
                return "—" if r is None else f"{_fmt(r['mean'])} ({_fmt(r['lo'])} … {_fmt(r['hi'])})"
            better = ", ".join(m for m, r in sub["metrics"].items() if r["better_ci"]) or "—"
            L.append(f"| {k} | {sub['n']} | {cell('miou')} | {cell('tooth_identification')} | {cell('all_correct')} | "
                     f"{cell('boundary_assd_mm')} | {better} | {'indicative' if sub['indicative'] else ''} |")
    L += ["", "## Per-scan deltas (worst mIoU change first)", "",
          "| Scan | mIoU | TIA | all correct | ASSD mm | |", "| --- | --- | --- | --- | --- | --- |"]
    rows = sorted(res["per_scan"], key=lambda r: (r["miou"] is None, r["miou"] if r["miou"] is not None else 0))
    for r in rows:
        L.append(f"| {r['name']} | {_fmt(r['miou'])} | {_fmt(r['tooth_identification'])} | "
                 f"{_fmt(r['all_correct'], 0)} | {_fmt(r['boundary_assd_mm'])} | "
                 f"{('failed: ' + r['failed']) if r['failed'] else ''} |")
    Path(path).write_text("\n".join(L) + "\n", encoding="utf-8")
