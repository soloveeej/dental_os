"""ProsthoObjects3D (Zenodo 10.5281/zenodo.18488594, Tehran University of Medical Sciences, CC BY 4.0):
608 intraoral scans of patients in fixed prosthodontic treatment, STL + JSON with an axis-aligned box
per prosthetic object (crown, endocrown, scan body, healing abutment) + MetaData.csv (scan ID,
restoration ID, class, tooth type, quadrant UR/UL/LR/LL, tooth number). There is no tooth
segmentation, so the scans are labelled by a model (pseudo-labels) and the boxes add what the model
cannot know:

* scan bodies and healing abutments are not teeth: a tooth region the model put (mostly) inside such
  a box becomes gingiva (0 = "not a tooth" for the model), a neighbour reaching into the box is left
  out of the loss there (-1);
* a crown or endocrown box must hold the tooth with the box's FDI number: otherwise the model's
  numbering is wrong on that scan and the scan is not used;
* vertices the model is unsure of (probability below ``conf_min``, or graph cut and network
  disagree) are left out of the loss (-1, which ``fdi_to_class`` turns into IGNORE).

``import_prostho``  zips / folders + MetaData.csv -> scans/<name>.stl (links) + objects/<name>.json
``pseudo_labels``   import -> <out>/<P3Dxxxx>/<name>.stl + .json (meta.status "auto": ``preprocess``
                    needs ``--include-unreviewed``), every ``holdout_every``-th scan kept for eval
``eval_objects``    a model on the held-out scans: share of scan bodies / healing abutments NOT taken
                    for a tooth, share of crowns with the right number
"""

from __future__ import annotations

import csv
import json
import os
import re
import shutil
from pathlib import Path

import numpy as np

QUADRANT_FDI = {"UR": 1, "UL": 2, "LL": 3, "LR": 4}
CONSTRUCTIONS = {"scan_body", "healing_abutment"}
TOOTH_LIKE = {"crown", "endocrown"}
INDEX_FIELDS = ["name", "scan", "jaw", "stl", "n_objects", "n_constructions", "n_crowns", "error"]
PSEUDO_FIELDS = ["name", "accepted", "reason", "n_teeth", "constructions", "construction_teeth_removed",
                 "crowns", "crowns_ok", "ignored_pct", "flags", "seconds", "error"]


def norm_class(s) -> str:
    t = re.sub(r"[^a-z]", "", str(s or "").lower())
    return {"scanbody": "scan_body", "healingabutment": "healing_abutment"}.get(t, t)


def read_metadata(path) -> dict[int, list[dict]]:
    """MetaData.csv -> {scan_id: [{rid, cls, tooth_type, quadrant, number, fdi, jaw}, ...]}."""
    rows = list(csv.reader(open(path, newline="", encoding="utf-8-sig")))
    if rows and not str(rows[0][0]).strip().isdigit():
        rows = rows[1:]                                          # header
    out: dict[int, list[dict]] = {}
    for r in rows:
        if len(r) < 6 or not r[0].strip().isdigit():
            continue
        q = r[4].strip().upper()
        num = int(r[5]) if r[5].strip().isdigit() else 0
        fdi = QUADRANT_FDI.get(q, 0) * 10 + num if q in QUADRANT_FDI and 1 <= num <= 8 else 0
        out.setdefault(int(r[0]), []).append({
            "rid": int(r[1]) if r[1].strip().isdigit() else None, "cls": norm_class(r[2]),
            "tooth_type": r[3].strip(), "quadrant": q, "number": num, "fdi": fdi,
            "jaw": "upper" if q.startswith("U") else "lower" if q.startswith("L") else ""})
    for v in out.values():
        v.sort(key=lambda x: (x["rid"] is None, x["rid"] or 0))
    return out


def _vec3(v):
    """[x, y, z] from a list, or a dict keyed x / y / z in any spelling ('x', 'X', 'x_min', 'maxZ' ...)."""
    if isinstance(v, dict):
        by_axis = {}
        for key, val in v.items():
            ax = [w for w in _words(key) if w in ("x", "y", "z")]
            if len(ax) == 1:
                by_axis.setdefault(ax[0], val)
        if len(by_axis) != 3:
            return None
        v = [by_axis[a] for a in ("x", "y", "z")]
    try:
        a = np.asarray(v, dtype=np.float64)
    except (TypeError, ValueError):
        return None
    return a if a.shape == (3,) and np.isfinite(a).all() else None


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


_MIN_W, _MAX_W = {"min", "minimum", "lo", "low", "lower"}, {"max", "maximum", "hi", "high", "upper"}
_CEN_W = {"centroid", "center", "centre", "centerpoint", "centroidcoordinates", "position", "pos", "location", "loc"}
_DIM_W = {"dimension", "dimensions", "dims", "dim", "size", "sizes", "extent", "extents", "length", "lengths"}
_BOX_W = {"bbox", "boundingbox", "box", "aabb", "bounds", "boundingboxcoordinates", "bb"}
_AXES = ("x", "y", "z")


def _words(key) -> list[str]:
    """'Min X' -> ['min', 'x']; 'bbox_minX' -> ['bbox', 'min', 'x']; 'centroidZ' -> ['centroid', 'z']."""
    out = []
    for t in re.findall(r"[A-Za-z]+", str(key)):
        out += [w.lower() for w in (re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+", t) or [t])]
    # 'minx' / 'xmin' / 'cx' glued together
    fixed = []
    for w in out:
        m = re.fullmatch(r"(min|max|minimum|maximum)([xyz])|([xyz])(min|max|minimum|maximum)", w)
        if m:
            fixed += [m.group(1) or m.group(4), m.group(2) or m.group(3)]
        else:
            fixed.append(w)
    return fixed


def _flat_numbers(v) -> list[float] | None:
    try:
        a = np.asarray(v, dtype=np.float64).ravel()
    except (TypeError, ValueError):
        return None
    return a.tolist() if a.size and np.isfinite(a).all() else None


def _box_from_dict(o: dict):
    """(lo, hi) from one dict, or None."""
    k = {re.sub(r"[^a-z]", "", str(key).lower()): key for key in o}
    for a, b in (("min", "max"), ("minxyz", "maxxyz"), ("bboxmin", "bboxmax"), ("minimum", "maximum"),
                 ("mincoords", "maxcoords"), ("minpoint", "maxpoint"), ("mincoordinates", "maxcoordinates"),
                 ("minbound", "maxbound"), ("minbounds", "maxbounds"), ("mincorner", "maxcorner")):
        if a in k and b in k:
            lo, hi = _vec3(o[k[a]]), _vec3(o[k[b]])
            if lo is not None and hi is not None:
                return lo, hi
    # per-axis scalars: 'Min X', 'x_min', 'MinimumY', 'bbox_max_z' ...; centroid / dimension per axis
    per = {"min": {}, "max": {}, "cen": {}, "dim": {}}
    vecs = {"cen": None, "dim": None}
    for key, v in o.items():
        w = _words(key)
        ax = [x for x in w if x in _AXES]
        kind = ("min" if set(w) & _MIN_W else "max" if set(w) & _MAX_W else
                "cen" if set(w) & _CEN_W or "".join(w) in _CEN_W else
                "dim" if set(w) & _DIM_W or "".join(w) in _DIM_W else None)
        if kind is None:
            continue
        if len(ax) == 1 and _num(v) is not None:
            per[kind][ax[0]] = _num(v)
        elif not ax and kind in vecs and _vec3(v) is not None:
            vecs[kind] = _vec3(v)
        elif not ax and kind in ("min", "max") and _vec3(v) is not None:
            per[kind].update(dict(zip(_AXES, _vec3(v))))
    if len(per["min"]) == 3 and len(per["max"]) == 3:
        return np.array([per["min"][a] for a in _AXES]), np.array([per["max"][a] for a in _AXES])
    c = vecs["cen"] if vecs["cen"] is not None else (
        np.array([per["cen"][a] for a in _AXES]) if len(per["cen"]) == 3 else None)
    d = vecs["dim"] if vecs["dim"] is not None else (
        np.array([per["dim"][a] for a in _AXES]) if len(per["dim"]) == 3 else None)
    if c is not None and d is not None:
        return c - np.abs(d) / 2, c + np.abs(d) / 2
    # one key with the whole box: [xmin, ymin, zmin, xmax, ymax, zmax], [[min], [max]] or 8 corners
    for key, v in o.items():
        if re.sub(r"[^a-z]", "", str(key).lower()) not in _BOX_W:
            continue
        if isinstance(v, dict):
            r = _box_from_dict(v)
            if r is not None:
                return r
            continue
        f = _flat_numbers(v)
        if f is None:
            continue
        if len(f) == 6:
            lo, hi = np.array(f[:3]), np.array(f[3:])
            if (lo <= hi).all():
                return lo, hi
            lo, hi = np.array(f[0::2]), np.array(f[1::2])          # [xmin, xmax, ymin, ymax, zmin, zmax]
            if (lo <= hi).all():
                return lo, hi
        elif len(f) == 24:                                          # 8 corners
            pts = np.array(f).reshape(8, 3)
            return pts.min(0), pts.max(0)
    return None


def read_boxes(obj) -> list[dict]:
    """Every axis-aligned box in a ProsthoObjects3D JSON as {min, max, rid, cls} (format-tolerant:
    min/max vectors, per-axis min/max scalars, centroid + dimensions, a 6-number or 8-corner box)."""
    out: list[dict] = []

    def walk(o, parent_key=None):
        if isinstance(o, dict):
            r = _box_from_dict(o)
            if r is not None:
                lo, hi = r
                k = {re.sub(r"[^a-z]", "", str(key).lower()): key for key in o}
                rid = next((int(_num(o[k[n]])) for n in ("restorationid", "restorationnumber", "rid", "objectid", "id",
                                                         "restorationno", "restoration", "objectno", "objectnumber",
                                                         "number", "index")
                            if n in k and _num(o[k[n]]) is not None), None)
                if rid is None and _num(parent_key) is not None:      # {"7": {...box...}}
                    rid = int(_num(parent_key))
                cls = next((norm_class(o[k[n]]) for n in ("classlabel", "class", "cls", "label", "type", "category",
                                                          "name", "objectclass", "classname", "objecttype")
                            if n in k and isinstance(o[k[n]], str)), None)
                out.append({"min": np.minimum(lo, hi), "max": np.maximum(lo, hi), "rid": rid, "cls": cls})
                return
            for key, v in o.items():
                walk(v, key)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    walk(obj)
    return out


def describe_json(o, depth: int = 0, max_len: int = 400) -> str:
    """A short picture of a JSON's structure (keys and types, first list element) for error reports."""
    def d(x, lvl):
        if lvl > 4:
            return "…"
        if isinstance(x, dict):
            items = list(x.items())[:8]
            return "{" + ", ".join(f"{k!s}: {d(v, lvl + 1)}" for k, v in items) + (", …" if len(x) > 8 else "") + "}"
        if isinstance(x, list):
            return f"[{len(x)}× " + (d(x[0], lvl + 1) if x else "") + "]"
        if isinstance(x, (int, float)):
            return "num"
        return f"'{str(x)[:20]}'" if isinstance(x, str) else type(x).__name__
    return d(o, depth)[:max_len]


def link_objects(boxes: list[dict], meta_rows: list[dict]) -> list[dict]:
    """Boxes of one scan + its MetaData rows -> objects {rid, cls, fdi, min, max}: by restoration
    ID, else in order when the counts agree, else the box's own class (no FDI)."""
    by_rid = {r["rid"]: r for r in meta_rows if r["rid"] is not None}
    objs = []
    in_order = len(boxes) == len(meta_rows) and not all(b["rid"] in by_rid for b in boxes)
    for j, b in enumerate(boxes):
        r = by_rid.get(b["rid"]) if b["rid"] in by_rid else (meta_rows[j] if in_order else None)
        objs.append({"rid": r["rid"] if r else b["rid"], "cls": (r["cls"] if r else None) or b["cls"] or "",
                     "fdi": r["fdi"] if r else 0, "min": b["min"].tolist(), "max": b["max"].tolist()})
    return objs


def find_scan_files(roots) -> list[tuple[int, Path, Path | None]]:
    """(scan id, STL, JSON) under the extracted release; the id is the first number in the STL
    name (or in its folder's name)."""
    out = []
    for root in [Path(r) for r in (roots if isinstance(roots, (list, tuple)) else [roots])]:
        for stl in sorted(root.rglob("*")):
            if stl.suffix.lower() != ".stl" or not stl.is_file() or "__MACOSX" in stl.parts:
                continue
            m = re.search(r"\d+", stl.stem) or re.search(r"\d+", stl.parent.name)
            if not m:
                continue
            js = stl.with_suffix(".json")
            if not js.exists():
                cands = [p for p in stl.parent.glob("*.json") if re.search(r"\d+", p.stem) and
                         int(re.search(r"\d+", p.stem).group()) == int(m.group())]
                js = cands[0] if cands else None
            out.append((int(m.group()), stl, js))
    return out


def _link(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists() or dst.is_symlink():
        dst.unlink()
    try:
        os.symlink(Path(src).resolve(), dst)
    except OSError:
        shutil.copyfile(src, dst)


def scan_name(scan: int, jaw: str) -> str:
    return f"P3D{scan:04d}_{jaw}"


def import_prostho(roots, metadata_csv, out_dir, log=print) -> list[dict]:
    meta = read_metadata(metadata_csv)
    out = Path(out_dir)
    (out / "scans").mkdir(parents=True, exist_ok=True)
    (out / "objects").mkdir(parents=True, exist_ok=True)
    rows = []
    files = find_scan_files(roots)
    if not files:
        raise FileNotFoundError(f"no STL scans under {roots}")
    seen = set()
    for scan, stl, js in files:
        mrows = meta.get(scan, [])
        jaws = {r["jaw"] for r in mrows if r["jaw"]}
        jaw = jaws.pop() if len(jaws) == 1 else ""
        name = scan_name(scan, jaw or "unknown")
        row = {"name": name, "scan": scan, "jaw": jaw, "stl": str(stl), "error": ""}
        try:
            if scan in seen:
                raise ValueError(f"scan {scan} appears twice (second file ignored)")
            seen.add(scan)
            if not mrows:
                raise ValueError("no MetaData rows for this scan")
            if not jaw:
                raise ValueError(f"objects in both jaws or no quadrant: {sorted({r['quadrant'] for r in mrows})}")
            if js is None:
                raise FileNotFoundError("no JSON with the boxes")
            data = json.loads(Path(js).read_text())
            objs = link_objects(read_boxes(data), mrows)
            if not objs:
                raise ValueError(f"no boxes in the JSON: {describe_json(data)}")
            _link(stl, out / "scans" / f"{name}.stl")
            (out / "objects" / f"{name}.json").write_text(json.dumps(
                {"name": name, "scan": scan, "jaw": jaw, "objects": objs, "source": str(stl)}))
            row.update(n_objects=len(objs), n_constructions=sum(o["cls"] in CONSTRUCTIONS for o in objs),
                       n_crowns=sum(o["cls"] in TOOTH_LIKE and o["fdi"] > 0 for o in objs))
        except Exception as exc:  # noqa: BLE001 - one odd scan must not stop the import
            row["error"] = f"{type(exc).__name__}: {exc}"
            log(f"{name}: {row['error']}")
        rows.append(row)
    with open(out / "prostho_index.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=INDEX_FIELDS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    log(f"ProsthoObjects3D: {sum(not r['error'] for r in rows)} of {len(rows)} scans imported -> {out}")
    return rows


def read_index(import_dir) -> list[dict]:
    with open(Path(import_dir) / "prostho_index.csv", newline="") as fh:
        return [r for r in csv.DictReader(fh) if not r.get("error")]


def holdout_names(import_dir, every: int = 10) -> list[str]:
    names = sorted(r["name"] for r in read_index(import_dir))
    return names[::every] if every else []


# ----------------------------------------------------------------------------------------------
# rules
# ----------------------------------------------------------------------------------------------

def in_box(V: np.ndarray, obj: dict, margin: float = 0.3) -> np.ndarray:
    lo, hi = np.asarray(obj["min"]) - margin, np.asarray(obj["max"]) + margin
    return np.all((V >= lo) & (V <= hi), axis=1)


def apply_object_rules(V, labels, conf, objects, conf_min: float = 0.9, margin: float = 0.3,
                       inside_frac: float = 0.5, min_crown_vertices: int = 30, base=None):
    """Pseudo-labels from model labels (FDI per vertex) + confidence + the scan's objects.
    ``base``: labels already thinned out by the caller (-1 = left out), else ``labels`` with the
    vertices below ``conf_min`` left out. Returns (labels with -1 = left out of the loss, info)."""
    lab = np.asarray(labels, dtype=np.int64).copy()
    if base is None:
        out = lab.copy()
        out[np.asarray(conf) < conf_min] = -1
    else:
        out = np.asarray(base, dtype=np.int64).copy()
    info = {"constructions": 0, "construction_teeth_removed": 0, "crowns": 0, "crowns_ok": 0,
            "crowns_bad": [], "boxes_hit": 0}
    for o in objects:
        inside = in_box(V, o, margin)
        if inside.any():
            info["boxes_hit"] += 1
        if o["cls"] in CONSTRUCTIONS:
            info["constructions"] += 1
            for L in np.unique(lab[inside]):
                if L <= 0:
                    continue
                region = lab == L
                if (region & inside).sum() >= inside_frac * region.sum():
                    out[region] = 0                     # the "tooth" is the construction itself
                    info["construction_teeth_removed"] += 1
                else:
                    out[region & inside] = -1           # a neighbour reaching into the box
            out[inside & (lab == 0) & (out == -1)] = 0  # gum around the construction: keep it gum
        elif o["cls"] in TOOTH_LIKE and o.get("fdi"):
            info["crowns"] += 1
            vals = lab[inside & (lab > 0)]
            if len(vals) >= min_crown_vertices:
                top = int(np.bincount(vals).argmax())
                if top == o["fdi"]:
                    info["crowns_ok"] += 1
                else:
                    info["crowns_bad"].append(f"{o['fdi']}->{top}")
            else:
                info["crowns_bad"].append(f"{o['fdi']}->none")
    return out, info


_BAD_FLAGS = ("numbering uncertain", "out of arch order", "wrong side of the midline", "teeth found",
              "orientation:")


def accept(labels_out, info, flags, min_teeth: int = 6, max_ignored: float = 0.15) -> tuple[bool, str]:
    teeth = [t for t in np.unique(labels_out) if t > 0]
    ignored = float((labels_out == -1).mean())
    if info["crowns_bad"]:
        return False, "crown numbers: " + " ".join(info["crowns_bad"])
    bad = [f for f in flags if any(b in f for b in _BAD_FLAGS)]
    if bad:
        return False, bad[0][:80]
    if len(teeth) < min_teeth:
        return False, f"only {len(teeth)} teeth"
    if ignored > max_ignored:
        return False, f"{ignored:.0%} of the vertices uncertain"
    if info["boxes_hit"] == 0:
        return False, "no box touches the mesh (other coordinate frame?)"
    return True, ""


def vertex_confidence(res: dict) -> np.ndarray:
    """Per original vertex: the network's probability of the final label (0 where graph cut
    and network disagree)."""
    from .geometry import barycenters
    from .postprocess import interpolate_to_vertices

    d = res["decimated"]
    p = interpolate_to_vertices(res["canonical_vertices"], barycenters(d["vertices"], d["faces"]), d["probs"])
    cls = res["classes"]
    conf = p[np.arange(len(cls)), np.clip(cls, 0, p.shape[1] - 1)]
    conf[p.argmax(1) != cls] = 0.0
    return conf


# ----------------------------------------------------------------------------------------------
# pseudo-labels and evaluation: the generic runner in pseudo.py with the object rules
# ----------------------------------------------------------------------------------------------

def object_stats(V, lab, objects) -> dict:
    """Model labels (FDI per vertex) against the boxes: scan bodies / healing abutments not taken
    for a tooth, crowns with the right number."""
    lab = np.asarray(lab)
    row = {"constructions": 0, "constructions_ok": 0, "crowns": 0, "crowns_ok": 0}
    for o in objects:
        inside = in_box(np.asarray(V), o)
        if o["cls"] in CONSTRUCTIONS:
            row["constructions"] += 1
            false_tooth = any((lab == L).sum() >= 30 and ((lab == L) & inside).sum() >= 0.5 * (lab == L).sum()
                              for L in np.unique(lab[inside]) if L > 0)
            row["constructions_ok"] += int(not false_tooth)
        elif o["cls"] in TOOTH_LIKE and o.get("fdi"):
            row["crowns"] += 1
            vals = lab[inside & (lab > 0)]
            row["crowns_ok"] += int(len(vals) >= 30 and int(np.bincount(vals).argmax()) == o["fdi"])
    return row


def pseudo_labels(import_dir, checkpoint, out_dir, holdout_every: int = 10, conf_min: float = 0.9,
                  workers: int = 1, device: str = "auto", limit=None, min_teeth: int = 6, log=print) -> list[dict]:
    """Pseudo-labels for every imported scan except the held-out ones (``holdout.txt``); see
    ``pseudo.run_pseudo``. Fewer teeth are accepted than for other sources (implants)."""
    from .pseudo import PseudoConfig, run_pseudo

    cfg = PseudoConfig(conf_min=conf_min, min_teeth=min_teeth, holdout_every=holdout_every)
    return run_pseudo(import_dir, checkpoint, out_dir, cfg, workers=workers, device=device, limit=limit, log=log)


def eval_objects(import_dir, checkpoint, names, out_json=None, workers: int = 1, device: str = "auto") -> dict:
    """A model on the held-out scans: share of scan bodies / healing abutments NOT taken for a
    tooth, share of crowns with the right number, share of flagged scans."""
    from .pseudo import eval_holdout

    s = eval_holdout(import_dir, checkpoint, names, out_json, workers=workers, device=device)
    s.setdefault("constructions_not_teeth", None)
    s.setdefault("crown_numbers_right", None)
    return s
