"""Label statistics of a labelled dataset (PED-07; replaces branch A's ``label-stats``, D-27).

Read-only: walks every labels JSON under the given roots (Teeth3DS+ layout, labeler and dental-seg v1
files; dental-seg 2.0 documents are read through their ``labels`` too) and counts, per code, how many
files contain it and how many vertices carry it; plus statuses, tags and the primary (51-85),
supernumerary (211-248) and unknown (255) codes that decide the pediatric rows. Output holds counts
only - no scan names - so it can leave the pod.
"""

from __future__ import annotations

import collections
import csv
import json
import zipfile
from pathlib import Path

import numpy as np

from . import conventions as cv


def _members(root):
    """(name, bytes reader) of every JSON under a folder or inside a zip file."""
    root = Path(root)
    if root.is_file() and zipfile.is_zipfile(root):
        with zipfile.ZipFile(root) as z:
            for n in sorted(z.namelist()):
                if n.lower().endswith(".json") and "__MACOSX" not in n and not Path(n).name.startswith("."):
                    yield n, z.read(n)
        return
    for p in sorted(root.rglob("*.json")):
        if p.name.startswith(".") or "__MACOSX" in p.parts:
            continue
        try:
            yield str(p), p.read_bytes()
        except OSError:
            continue


def iter_label_files(root):
    """Folders or zip files (e.g. the Teeth3DS+ data parts, read in place)."""
    for name, data in _members(root):
        try:
            d = json.loads(data.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            continue
        if isinstance(d, dict) and isinstance(d.get("labels"), list) and d["labels"]:
            yield name, d


def label_stats(roots) -> dict:
    files = 0
    per_code_files, per_code_vertices = collections.Counter(), collections.Counter()
    statuses, tags, jaws = collections.Counter(), collections.Counter(), collections.Counter()
    invalid = collections.Counter()
    files_primary = 0
    for root in roots:
        for _, d in iter_label_files(root):
            try:
                lab = np.asarray(d["labels"], dtype=np.int64)
            except (TypeError, ValueError):
                invalid["non-integer labels"] += 1
                continue
            files += 1
            codes, counts = np.unique(lab, return_counts=True)
            files_primary += int(bool(((codes >= 51) & (codes <= 85)).any()))
            for c, n in zip(codes.tolist(), counts.tolist()):
                per_code_files[c] += 1
                per_code_vertices[c] += n
                if not cv.is_valid_code(c):
                    invalid[f"code {c}"] += 1
            meta = d.get("meta") if isinstance(d.get("meta"), dict) else {}
            statuses[str(meta.get("status", "") or "none")] += 1
            for t in d.get("tags") or []:
                tags[str(t)] += 1
            jaws[str(d.get("jaw", "") or "none")] += 1
    primary = sorted(c for c in per_code_files if 51 <= c <= 85)
    return {"files": files, "per_code_files": dict(per_code_files), "per_code_vertices": dict(per_code_vertices),
            "statuses": dict(statuses), "tags": dict(tags), "jaws": dict(jaws), "invalid": dict(invalid),
            "files_with_primary": files_primary,
            "primary_codes": primary,
            "supernumerary_codes": sorted(c for c in per_code_files if 211 <= c <= 248)}


def write_stats(stats: dict, out_csv) -> None:
    with open(out_csv, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["code", "files", "vertices"])
        for c in sorted(stats["per_code_files"]):
            w.writerow([c, stats["per_code_files"][c], stats["per_code_vertices"][c]])


def summary_lines(stats: dict) -> list[str]:
    pf = stats["per_code_files"]
    lines = [f"label files: {stats['files']}",
             f"files with primary codes 51-85: {stats['files_with_primary']}",
             "primary codes: " + (", ".join(f"{c}:{pf[c]}" for c in stats["primary_codes"]) or "none"),
             "supernumerary codes: " + (", ".join(f"{c}:{pf[c]}" for c in stats["supernumerary_codes"]) or "none"),
             "status: " + ", ".join(f"{k}:{v}" for k, v in sorted(stats["statuses"].items())),
             "tags: " + (", ".join(f"{k}:{v}" for k, v in sorted(stats["tags"].items())) or "none"),
             "jaw: " + ", ".join(f"{k}:{v}" for k, v in sorted(stats["jaws"].items()))]
    if stats["invalid"]:
        lines.append("INVALID: " + ", ".join(f"{k}:{v}" for k, v in sorted(stats["invalid"].items())))
    return lines
