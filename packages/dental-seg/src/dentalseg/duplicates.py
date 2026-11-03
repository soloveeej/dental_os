"""Scans of the same content under different names, and how their labels compare (G-25).

The gate run of 3.11.2026 found 23 groups of byte-identical meshes under different IDs among the 1756
accepted Teeth3DS+ scans: the same scan published, and annotated, more than once; 12 of the 591 accepted test
scans have such a copy in teeth3ds_v1's training data, and in 5 groups the copies carry different tooth
numbers. Byte-identical meshes share their vertex order, so their labels compare vertex by vertex; a
same-geometry match stored in another file does not, and is listed without that comparison.

The vertex agreement between two annotations of one mesh is also a floor for what any model can show on
those scans: the ground truth itself differs there.
"""

from __future__ import annotations

import csv
from pathlib import Path

import numpy as np

from .bench import load_scan
from .leakage import content_groups

FIELDS = ["group", "name", "subset", "sha256", "n_vertices", "teeth", "same_file_as_first",
          "vertices_differing_from_first", "tooth_vertex_disagreement", "tooth_set_differs_from_first"]


def _teeth(labels) -> str:
    return " ".join(str(int(c)) for c in sorted(set(np.asarray(labels).tolist()) - {0}))


def duplicate_labels(prints: dict, split: dict, sources: dict, subsets=("train", "val", "test")) -> list[dict]:
    """One row per scan of every same-content group; the first scan of a group is its reference."""
    where = {n: s for s in subsets for n in split.get(s, [])}
    rows = []
    for k, group in enumerate(content_groups(where, prints), 1):
        labels = {}
        for n in group:
            if n in sources:
                _, _, gt, _ = load_scan(sources[n])
                labels[n] = np.asarray(gt["labels"], dtype=np.int64)
        ref = group[0]
        for n in group:
            same_file = prints[n].sha256 == prints[ref].sha256
            row = {"group": k, "name": n, "subset": where.get(n, ""), "sha256": prints[n].sha256[:16],
                   "n_vertices": len(labels[n]) if n in labels else "", "teeth": _teeth(labels[n]) if n in labels else "",
                   "same_file_as_first": same_file, "vertices_differing_from_first": "",
                   "tooth_vertex_disagreement": "", "tooth_set_differs_from_first": ""}
            if n in labels and ref in labels:
                row["tooth_set_differs_from_first"] = _teeth(labels[n]) != _teeth(labels[ref])
                if same_file and len(labels[n]) == len(labels[ref]):
                    a, b = labels[n], labels[ref]
                    diff = a != b
                    tooth = (a > 0) | (b > 0)
                    row["vertices_differing_from_first"] = int(diff.sum())
                    row["tooth_vertex_disagreement"] = round(float(diff[tooth].mean()) if tooth.any() else 0.0, 5)
            rows.append(row)
    return rows


def summarize(rows: list[dict]) -> dict:
    groups = {}
    for r in rows:
        groups.setdefault(r["group"], []).append(r)
    cross = [g for g in groups.values() if len({r["subset"] for r in g}) > 1]
    with_test = [g for g in cross if any(r["subset"] == "test" for r in g)]
    tests = sorted({r["name"] for g in with_test for r in g if r["subset"] == "test"})
    numbering = [g for g in groups.values() if any(r["tooth_set_differs_from_first"] is True for r in g)]
    dis = [r["tooth_vertex_disagreement"] for r in rows if isinstance(r["tooth_vertex_disagreement"], float)
           and r["name"] != groups[r["group"]][0]["name"]]
    return {"groups": len(groups), "scans": len(rows), "groups_across_subsets": len(cross),
            "test_scans_with_a_copy_elsewhere": tests, "groups_with_other_tooth_numbers": len(numbering),
            "copies_compared": len(dis),
            "tooth_vertex_disagreement": ({"median": float(np.median(dis)), "max": float(np.max(dis))} if dis else None)}


def write(rows: list[dict], out) -> None:
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
