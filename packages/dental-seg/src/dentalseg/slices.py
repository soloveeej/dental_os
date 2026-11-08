"""Frozen evaluation lists and slices of the official Teeth3DS+ test set (Phase 2, stage 0).

Every list is a plain text file of scan names next to ``slices.json`` (name -> description, definition, count,
sha256 of the sorted list). The lists are built once from the import report, the fingerprint index and the
CONV-05 groups, and kept in the repository, so that every candidate and the baseline are measured on the same
scans (NFR-04). ``slice_report`` summarises one benchmark run per slice; ``compare`` takes the same lists
(``compare_slices``) for the T-21 question "better on the slice it was made for".

Counts of ground-truth teeth include third molars. "1-3 missing teeth" in T-03 is the 11-13 slice (G-31).
"""

from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

from .leakage import clean_test_scans

THIRD_MOLARS = {"18", "28", "38", "48"}
CONV05_GROUPS = ("hook_shaped_arch", "midline_through_central", "teeth_out_of_arch_line", "central_incisor_missing")
SLICE_METRICS = ("miou", "tooth_identification", "all_correct", "boundary_assd_mm", "boundary_hd95_mm")


def _sha(names) -> str:
    return hashlib.sha256("\n".join(sorted(names)).encode()).hexdigest()


def build_slices(official_test, accepted_test, report_rows: list[dict], official_train=(), prints: dict | None = None,
                 conv05_rows: list[dict] | None = None) -> dict:
    """name -> {"names": [...], "description": ..., "definition": ...}; every slice is a subset of the 600."""
    test = sorted(set(official_test))
    by = {r["name"]: r for r in report_rows}
    missing = [n for n in test if n not in by]
    if missing:
        raise ValueError(f"{len(missing)} official test scans have no import-report row, e.g. {missing[:3]}")
    teeth = {n: set(by[n]["teeth"].split()) for n in test}
    n_teeth = {n: int(by[n]["n_teeth"]) for n in test}
    out = {
        "test_600": (test, "the official Teeth3DS+ test set (G-30: gates are decided here)", "official list"),
        "test_591": (sorted(set(accepted_test) & set(test)), "official test scans accepted at import",
                     "official list minus the import exclusions"),
    }
    if official_train:
        clean = clean_test_scans({"train": sorted(official_train), "test": test}, prints)
        out["test_clean"] = (sorted(clean), "patient-clean test scans (G-22)",
                             "no scan of the patient (copies unified by fingerprint where known) in the official "
                             "training part")
    out["teeth_14plus"] = ([n for n in test if n_teeth[n] >= 14], "14 or more ground-truth teeth",
                           "import report n_teeth >= 14 (third molars counted)")
    out["teeth_11_13"] = ([n for n in test if 11 <= n_teeth[n] <= 13], "11-13 ground-truth teeth (T-03: 1-3 missing)",
                          "import report n_teeth 11..13")
    out["teeth_10_or_fewer"] = ([n for n in test if n_teeth[n] <= 10], "10 or fewer ground-truth teeth",
                                "import report n_teeth <= 10")
    out["third_molars"] = ([n for n in test if teeth[n] & THIRD_MOLARS], "a third molar in the ground truth (EC-02)",
                           "any of 18 28 38 48 labelled")
    out["no_third_molars"] = ([n for n in test if not teeth[n] & THIRD_MOLARS], "no third molar in the ground truth",
                              "none of 18 28 38 48 labelled")
    out["upper"] = ([n for n in test if n.endswith("_upper")], "upper jaws", "name suffix")
    out["lower"] = ([n for n in test if n.endswith("_lower")], "lower jaws", "name suffix")
    if conv05_rows is not None:
        S = set(test)
        rows = [r for r in conv05_rows if r["name"] in S]
        for g in CONV05_GROUPS:
            out[f"frame_{g}"] = (sorted(r["name"] for r in rows if r["group"] == g),
                                 f"CONV-05 group {g} (docs/phase2/conv05.md)", "conv05_groups.csv, official test only")
        out["frame_failures"] = (sorted(r["name"] for r in rows),
                                 "every CONV-05 frame failure in the test set", "conv05_groups.csv, official test only")
        out["frame_ok"] = (sorted(S - {r["name"] for r in rows}), "test scans outside the CONV-05 list",
                           "official test minus conv05_groups.csv")
    return {k: {"names": sorted(v[0]), "description": v[1], "definition": v[2]} for k, v in out.items()}


def write_slices(slices: dict, out_dir, sources: dict | None = None) -> dict:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    manifest = {"kind": "dentalseg.slices/v1", "sources": dict(sources or {}), "slices": {}}
    for k, v in slices.items():
        (out / f"{k}.txt").write_text("".join(n + "\n" for n in v["names"]), encoding="utf-8")
        manifest["slices"][k] = {"n": len(v["names"]), "sha256": _sha(v["names"]),
                                 "description": v["description"], "definition": v["definition"]}
    (out / "slices.json").write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")
    return manifest


def read_slices(path) -> dict:
    """name -> sorted names, checked against the manifest's counts and hashes."""
    d = Path(path)
    man = json.loads((d / "slices.json").read_text(encoding="utf-8"))
    out = {}
    for k, m in man["slices"].items():
        names = sorted(x for x in (d / f"{k}.txt").read_text(encoding="utf-8").split() if x)
        if len(names) != m["n"] or _sha(names) != m["sha256"]:
            raise ValueError(f"slice {k}: the list does not match slices.json (edited by hand?)")
        out[k] = names
    return out


def read_rows(per_scan) -> list[dict]:
    with open(per_scan, newline="") as fh:
        return list(csv.DictReader(fh))


def slice_report(rows: list[dict], slices: dict) -> list[dict]:
    """One row per slice: listed, scored, mean metrics, T-03 rate, detection F1 (T-06)."""
    from .bench import summarize_bench

    by = {r["name"]: r for r in rows}
    out = []
    for k, names in slices.items():
        sub = [by[n] for n in names if n in by]
        s = summarize_bench(sub, names, k)
        det = s.get("tooth_detection") or {}
        out.append({"slice": k, "listed": len(names), "in_run": len(sub), "scored": s["n_scored"],
                    **{m: s[m] for m in SLICE_METRICS}, "detection_f1": det.get("f1", float("nan"))})
    return out


def write_slice_report(rows: list[dict], path, run_name: str = "") -> None:
    fmt = lambda x, nd=4: "–" if x != x else f"{x:.{nd}f}"                   # noqa: E731 (NaN -> dash)
    lines = [f"# Slices{(' — ' + run_name) if run_name else ''}", "",
             "| slice | listed | in run | scored | mIoU | TIA | every number correct | ASSD mm | HD95 mm | detection F1 |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        lines.append(f"| {r['slice']} | {r['listed']} | {r['in_run']} | {r['scored']} | {fmt(r['miou'])} | "
                     f"{fmt(r['tooth_identification'])} | {fmt(r['all_correct'], 3)} | {fmt(r['boundary_assd_mm'], 3)} | "
                     f"{fmt(r['boundary_hd95_mm'], 3)} | {fmt(r['detection_f1'])} |")
    lines += ["", "Slices under 20 scans are indicative only (compare.py, MIN_SLICE_N)."]
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")
