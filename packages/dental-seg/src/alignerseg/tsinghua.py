"""Import the Tsinghua pre/post-orthodontic dataset (Scientific Data 2024, "A 3D dental model dataset
with pre/post-orthodontic treatment for automatic tooth alignment"; Zenodo 11392406) into the common
layout ``<case>/<name>.ply|.stl + <name>.json`` (FDI label per vertex).

Used with the permission the authors gave the project owner (29.10.2026). The public terms (Data Use
Agreement) allow academic research only.

Layout (the paper's "Data Records" and the authors' own loader, github.com/lcshhh/TADPM,
data_preprocess/get_mesh.py):

    <root>/<case>/ori/U_Ori.stl   U_Ori.json   L_Ori.stl   L_Ori.json      pre-treatment, iTero
    <root>/<case>/final/U_Final.stl ...                                    planned post-treatment setup
    other spellings the loader accepts: *upper*.stl / *lower*.stl, upper_pred_landmarks.json
    JSON  {"segmentation": {"11": {"vertices": [[x, y, z], ...]}, ...}, ...}
          FDI keys (upper jaw 28..21 11..18, lower 48..41 31..38); extracted teeth are absent

The labels are the coordinates of each tooth's vertices. Like the authors' loader they are matched
to the mesh vertices by nearest neighbour; unlike it, the distance is checked: labels that do not
lie on the mesh (another coordinate frame, a remeshed model) reject the scan.

Names: ``TSH<case>_upper`` / ``_lower`` for the pre-treatment scans; with ``include_final`` the
planned setups become ``TSH<case>_upper2`` / ``_lower2`` (the same patient for the split). The planned
setups are not scans (the paper: digital simulations from the aligner platform), so by default they
are left out of segmentation training.
"""

from __future__ import annotations

import csv
import json
import os
import re
import shutil
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from .canonical import estimate_frame
from .fdi import fdi_to_class
from .geometry import barycenters, clean_mesh, face_areas, vertex_to_face_labels
from .io import instances_from_labels, load_mesh, save_ply, write_labels_json
from .poseidon3d import geometric_check
from .splits import make_split

STAGES = {"ori": "ori", "pre": "ori", "before": "ori", "final": "final", "post": "final", "after": "final"}
_JAW_WORD = (("upper", re.compile(r"upper|maxill|oberkiefer", re.I)),
             ("lower", re.compile(r"lower|mandib|unterkiefer", re.I)))
_JAW_LETTER = (("upper", re.compile(r"(?:^|[^A-Za-z])U(?:[^a-z]|$)")),
               ("lower", re.compile(r"(?:^|[^A-Za-z])L(?:[^a-z]|$)")))
QUADRANTS = {"upper": (1, 2), "lower": (3, 4)}
MATCH_TOL_MM = 0.02           # a label point counts as "on the mesh" within this distance
MAX_MEDIAN_MM = 0.05          # above this the labels belong to another frame / mesh
MIN_MATCHED = 0.95            # share of label points that must lie on the mesh


class FormatError(ValueError):
    pass


def jaw_of(stem: str) -> str | None:
    for jaw, rx in _JAW_WORD:
        if rx.search(stem):
            return jaw
    for jaw, rx in _JAW_LETTER:
        if rx.search(stem):
            return jaw
    return None


def _case_id(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9]", "", name) or "X"


def _has_segmentation(path: Path) -> bool:
    try:
        with open(path, encoding="utf-8") as fh:
            return isinstance(json.load(fh).get("segmentation"), (dict, list))
    except Exception:  # noqa: BLE001 - not a labels file
        return False


def _labels_for(stl: Path, jaw: str, jsons: list[Path]) -> Path | None:
    same = stl.with_suffix(".json")
    cands = ([same] if same.exists() else []) + \
        [j for j in jsons if j != same and jaw_of(j.stem) == jaw and "landmark" not in j.name.lower()] + \
        [j for j in jsons if j != same and jaw_of(j.stem) == jaw and "landmark" in j.name.lower()]
    for c in cands:
        if _has_segmentation(c):
            return c
    return None


def discover(root) -> list[dict]:
    """Every STL in an ``ori`` / ``final`` folder, with its jaw and labels file."""
    root = Path(root)
    dirs = [p for p in [root, *root.rglob("*")] if p.is_dir() and p.name.lower() in STAGES
            and "__MACOSX" not in p.parts]
    entries, cid_of, taken = [], {}, set()
    for d in sorted(dirs):
        stage = STAGES[d.name.lower()]
        case = d.parent.name
        if str(d.parent) not in cid_of:          # one id per case folder, unique after cleaning the name
            base = cid = _case_id(case)
            k = 2
            while cid in taken:
                cid, k = f"{base}x{k}", k + 1
            cid_of[str(d.parent)] = cid
            taken.add(cid)
        cid = cid_of[str(d.parent)]
        files = sorted(d.iterdir())
        jsons = [f for f in files if f.suffix.lower() == ".json"]
        for stl in (f for f in files if f.suffix.lower() == ".stl"):
            jaw = jaw_of(stl.stem)
            entry = {"case": case, "case_id": cid, "stage": stage, "jaw": jaw or "", "stl": str(stl),
                     "json": ""}
            if jaw:
                js = _labels_for(stl, jaw, jsons)
                entry["json"] = str(js) if js else ""
            suffix = "" if stage == "ori" else "2"
            entry["name"] = f"TSH{cid}_{jaw}{suffix}" if jaw else f"TSH{cid}_unknown_{stl.stem}"
            entries.append(entry)
    return entries


def _as_tooth_dict(seg) -> dict:
    """``{"11": {...}}`` as released; also accepts ``[{"label": 11, "vertices": [...]}, ...]``."""
    if isinstance(seg, dict):
        return seg
    if isinstance(seg, list):
        out = {}
        for item in seg:
            if not isinstance(item, dict):
                raise FormatError("'segmentation' is a list of non-objects")
            key = next((item[k] for k in ("label", "fdi", "tooth", "id", "name") if k in item), None)
            if key is None:
                raise FormatError(f"tooth entry without a number: keys {sorted(item)[:8]}")
            out[str(key)] = item
        return out
    raise FormatError(f"'segmentation' is a {type(seg).__name__}")


def labels_from_coordinates(V: np.ndarray, seg, tol: float = MATCH_TOL_MM):
    """Per-vertex FDI labels from ``{"11": {"vertices": [[x, y, z], ...]}, ...}`` (or plain lists)."""
    seg = _as_tooth_dict(seg)
    tree = cKDTree(V)
    labels = np.zeros(len(V), dtype=np.int64)
    owner_count = np.zeros(len(V), dtype=np.int32)
    dists, bad_keys, per_tooth = [], [], {}
    for key, val in seg.items():
        try:
            fdi = int(str(key).strip())
        except ValueError:
            bad_keys.append(str(key))
            continue
        pts = val.get("vertices", val.get("points")) if isinstance(val, dict) else val
        pts = np.asarray(pts if pts is not None else [], dtype=np.float64).reshape(-1, 3)
        if not len(pts):
            continue
        dd, idx = tree.query(pts)
        ok = dd <= tol
        labels[idx[ok]] = fdi
        owner_count[idx[ok]] += 1
        dists.append(dd)
        per_tooth[fdi] = int(ok.sum())
    d = np.concatenate(dists) if dists else np.zeros(0)
    stats = {"label_points": int(len(d)),
             "matched_frac": float((d <= tol).mean()) if len(d) else 0.0,
             "median_mm": float(np.median(d)) if len(d) else float("nan"),
             "p99_mm": float(np.percentile(d, 99)) if len(d) else float("nan"),
             "shared_vertices": int((owner_count > 1).sum()), "bad_keys": bad_keys, "per_tooth": per_tooth}
    return labels, stats


def _convert_one(args):
    e, out_dir, mesh_mode = args
    t0 = time.time()
    row = {"name": e["name"], "case": e["case"], "case_id": e["case_id"], "stage": e["stage"], "jaw": e["jaw"],
           "ok": False, "reasons": "", "stl": e["stl"]}
    try:
        if not e["jaw"]:
            raise FormatError("jaw not in the file name (expected U / L / upper / lower)")
        if not e["json"]:
            raise FormatError("no labels JSON with a 'segmentation' entry next to the STL")
        mesh = load_mesh(e["stl"])
        V, F = mesh.vertices, mesh.faces
        with open(e["json"], encoding="utf-8") as fh:
            d = json.load(fh)
        labels, st = labels_from_coordinates(V, d["segmentation"])
        jaw = e["jaw"]
        codes = [c for c in st["per_tooth"] if st["per_tooth"][c] > 0]
        quads = Counter(c // 10 for c in codes)
        own = sum(quads[q] for q in QUADRANTS[jaw])
        other_jaw = "lower" if jaw == "upper" else "upper"
        if codes and sum(quads[q] for q in QUADRANTS[other_jaw]) > own:
            row["jaw_note"] = f"file name says {jaw}, labels are {other_jaw} teeth: using {other_jaw}"
            jaw = other_jaw
        row.update({"jaw": jaw, "n_vertices": len(V), "n_faces": len(F),
                    "label_points": st["label_points"], "matched_frac": round(st["matched_frac"], 4),
                    "median_mm": round(st["median_mm"], 5), "p99_mm": round(st["p99_mm"], 4),
                    "shared_vertices": st["shared_vertices"],
                    "teeth": " ".join(map(str, sorted(codes)))})
        reasons = []
        if st["bad_keys"]:
            reasons.append(f"keys that are not FDI codes: {st['bad_keys'][:6]}")
        if not st["label_points"] or not np.isfinite(st["median_mm"]) or st["median_mm"] > MAX_MEDIAN_MM:
            reasons.append(f"labels are not on this mesh (median distance {st['median_mm']:.3f} mm)")
        elif st["matched_frac"] < MIN_MATCHED:
            reasons.append(f"only {100 * st['matched_frac']:.1f}% of the label points lie on the mesh")
        wrong = [c for c in codes if c // 10 not in QUADRANTS[jaw]]
        if wrong:
            reasons.append(f"teeth of the other jaw: {wrong}")
        Vc, Fc, _, _ = clean_mesh(V, F)
        frame = estimate_frame(Vc, Fc)
        fdi_faces = vertex_to_face_labels(F, labels)
        chk = geometric_check(frame.apply(barycenters(V, F)), face_areas(V, F), fdi_faces, jaw)
        q = frame.quality
        row.update({"gum_frac": round(chk["gum_frac"], 3), "n_teeth": chk["n_teeth"],
                    "occlusal_method": q.get("occlusal_method", ""),
                    "arch_width_mm": round(q["arch_width"], 1), "symmetry_mm": round(q["symmetry_mm"], 2)})
        reasons += chk["reasons"]
        if not reasons:
            dst = Path(out_dir) / f"TSH{e['case_id']}"
            dst.mkdir(parents=True, exist_ok=True)
            name = e["name"] if jaw == e["jaw"] else e["name"].replace(f"_{e['jaw']}", f"_{jaw}")
            row["name"] = name
            if mesh_mode == "link":
                target = dst / f"{name}.stl"
                if target.is_symlink() or target.exists():
                    target.unlink()
                try:
                    os.symlink(os.path.abspath(e["stl"]), target)
                except OSError:
                    shutil.copyfile(e["stl"], target)
            else:
                save_ply(dst / f"{name}.ply", V, F)
            write_labels_json(dst / f"{name}.json", labels, jaw, f"TSH{e['case_id']}", instances_from_labels(labels),
                              meta={"source": "tsinghua", "case": e["case"], "stage": e["stage"]})
        row["ok"] = not reasons
        row["reasons"] = "; ".join(reasons)
    except Exception as exc:  # noqa: BLE001 - one bad case must not stop the import
        row.update({"ok": False, "reasons": f"{type(exc).__name__}: {exc}"})
    row["seconds"] = round(time.time() - t0, 1)
    return row


REPORT_FIELDS = ["name", "case", "stage", "jaw", "ok", "n_vertices", "n_faces", "n_teeth", "teeth", "gum_frac",
                 "label_points", "matched_frac", "median_mm", "p99_mm", "shared_vertices", "occlusal_method",
                 "arch_width_mm", "symmetry_mm", "jaw_note", "seconds", "reasons", "stl"]


def describe_case(entries: list[dict], n: int = 2) -> list[str]:
    """Report lines with the structure of the first labels files (for format questions)."""
    lines = []
    for e in [x for x in entries if x["json"]][:n]:
        try:
            with open(e["json"], encoding="utf-8") as fh:
                d = json.load(fh)
            seg = _as_tooth_dict(d.get("segmentation", {}))
            k0 = next(iter(seg), None)
            v0 = seg.get(k0) if k0 is not None else None
            inner = sorted(v0.keys()) if isinstance(v0, dict) else type(v0).__name__
            lines.append(f"{Path(e['json']).name}: top keys {sorted(d.keys())[:12]}; segmentation keys "
                         f"{list(seg)[:20]}; entry '{k0}': {inner}")
        except Exception as exc:  # noqa: BLE001
            lines.append(f"{e['json']}: unreadable ({type(exc).__name__}: {exc})")
    return lines


def import_tsinghua(src, out_dir, report_dir, workers: int = 4, include_final: bool = False,
                    limit: int | None = None, mesh_mode: str = "ply", val_frac: float = 0.05,
                    test_frac: float = 0.1, seed: int = 42, render: bool = True) -> dict:
    out_dir, report_dir = Path(out_dir), Path(report_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    report_dir.mkdir(parents=True, exist_ok=True)
    found = discover(src)
    entries = [e for e in found if include_final or e["stage"] == "ori"][: limit or None]
    head = [f"Tsinghua import - {time.strftime('%Y-%m-%d %H:%M')}", f"source: {src}",
            f"STL files found: {len(found)} (ori {sum(e['stage'] == 'ori' for e in found)}, "
            f"final {sum(e['stage'] == 'final' for e in found)}); cases: {len({e['case_id'] for e in found})}; "
            f"importing {len(entries)} ({'with' if include_final else 'without'} the planned setups)",
            f"without a jaw in the name: {sum(not e['jaw'] for e in entries)}; "
            f"without a labels JSON: {sum(bool(e['jaw']) and not e['json'] for e in entries)}"]
    head += describe_case(entries)
    (report_dir / "format_report.txt").write_text("\n".join(head) + "\n")
    if not entries:
        raise FormatError(f"no STL in an ori/final folder under {src}; see {report_dir / 'format_report.txt'}")
    with ProcessPoolExecutor(max(1, workers)) as ex:
        rows = list(ex.map(_convert_one, [(e, str(out_dir), mesh_mode) for e in entries], chunksize=2))
    with open(report_dir / "import_report.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=REPORT_FIELDS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    accepted = [r for r in rows if r["ok"]]
    excluded = [r for r in rows if not r["ok"]]
    with open(report_dir / "excluded.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["name", "case", "stage", "reasons"], extrasaction="ignore")
        w.writeheader()
        w.writerows(excluded)
    split = make_split([r["name"] for r in accepted], val_frac=val_frac, test_frac=test_frac, seed=seed)
    with open(report_dir / "split.json", "w") as fh:
        json.dump(split, fh, indent=1)

    def stat(key, rows_):
        vals = [float(r[key]) for r in rows_ if r.get(key) not in (None, "")]
        return round(float(np.median(vals)), 4) if vals else None

    why = Counter(re.sub(r"[0-9.]+", "#", s.strip()) for r in excluded for s in r["reasons"].split(";") if s.strip())
    summary = {"stl_found": len(found), "imported": len(entries), "accepted": len(accepted),
               "excluded": len(excluded), "cases": len({e["case_id"] for e in entries}),
               "accepted_by_stage": dict(Counter(r["stage"] for r in accepted)),
               "accepted_by_jaw": dict(Counter(r["jaw"] for r in accepted)),
               "median_label_distance_mm": stat("median_mm", accepted),
               "median_matched_frac": stat("matched_frac", accepted),
               "median_gum_frac": stat("gum_frac", accepted), "median_faces": stat("n_faces", accepted),
               "median_teeth": stat("n_teeth", accepted),
               "occlusal_method": dict(Counter(r.get("occlusal_method") or "error" for r in rows)),
               "jaw_fixed_from_labels": sum(bool(r.get("jaw_note")) for r in rows),
               "exclusion_reasons": dict(why.most_common(12)),
               "split": {k: len(v) for k, v in split.items()},
               "split_note": "by case folder (patient ids are not in the release; a patient with several "
                             "cases may appear in two parts)"}
    with open(report_dir / "import_summary.json", "w") as fh:
        json.dump(summary, fh, indent=1, ensure_ascii=False)
    if render:
        _render_examples(accepted, excluded, out_dir, report_dir)
    return summary


def _render_examples(accepted, excluded, out_dir, report_dir, n: int = 4):
    from .io import read_labels_json
    from .render import render_panels

    picks = [(r, "ok") for r in accepted[:n]] + [(r, "excluded") for r in excluded[:n]]
    for r, tag in picks:
        try:
            if tag == "ok":
                base = Path(out_dir) / f"TSH{r['case_id']}" / r["name"]
                mesh_path = next(p for p in (base.with_suffix(".ply"), base.with_suffix(".stl")) if p.exists())
                mesh = load_mesh(mesh_path)
                labels = read_labels_json(base.with_suffix(".json"))["labels"]
            else:
                mesh = load_mesh(r["stl"])
                labels = np.zeros(len(mesh.vertices), dtype=np.int64)
            V, F = mesh.vertices, mesh.faces
            Vc, Fc, _, _ = clean_mesh(V, F)
            frame = estimate_frame(Vc, Fc)
            fdi_f = vertex_to_face_labels(F, labels)
            render_panels(Path(report_dir) / "renders" / f"{tag}_{r['name']}.png",
                          [(frame.apply(V), F, fdi_to_class(fdi_f, r["jaw"] or "upper"),
                            f"{r['name']} ({tag})", fdi_f)], size=5.5, side_view=True)
        except Exception:  # noqa: BLE001 - renders are a convenience
            continue
