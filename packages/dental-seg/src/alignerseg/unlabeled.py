"""Scans without tooth labels (Bite2Text, Bits2Bites, STSR 2025, ...) for self-training.

``import_unlabeled`` walks an extracted release and keeps the jaw scans:

* every mesh file (.stl / .ply / .obj / .off) except names that are clearly not a jaw scan
  (aligners, crowns, landmarks, segmentation outputs: ``exclude``);
* scans of one case are grouped by their path with the jaw words taken out
  (``<case>/ios/2026-02-25_864300143_UpperJaw.stl`` and ``..._LowerJaw.stl`` -> one case);
* the jaw comes from the file name (UpperJaw / LowerJaw, upper / lower, maxilla / mandible,
  Oberkiefer / Unterkiefer, OK / UK, a lone U / L), else from a folder name, else it is the
  opposite of the other scan of a two-scan case; otherwise it stays unknown and the teacher
  decides from the crown widths (``pseudo.jaw_from_widths``);
* names ``<PREFIX><case>_<jaw>`` (``B2T0001_upper``, ``B2T0001_lower``; ``_upper2`` for a second
  scan of that jaw, ``_unknown1`` when the jaw is unknown), so ``splits.patient_of`` keeps a case
  together; the original path is in ``index.csv``;
* exact duplicates (same vertex and face count, area and bounding box: a dataset shipped inside
  another, say) are kept once.

The meshes are linked, not copied: ``<out>/scans/<name><ext>`` -> the original file.
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import shutil
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

from .io import MESH_EXTS

# file-name words (whole tokens of the stem; folder names are not checked) that mark meshes
# which are not jaw scans: aligners, crowns, landmarks, segmentation outputs, masks
EXCLUDE_TOKENS = frozenset({"aligner", "aligners", "crown", "crowns", "tooth", "landmark", "landmarks",
                            "bracket", "brackets", "attachment", "attachments", "seg", "segmentation",
                            "segmented", "label", "labels", "mask", "gt", "pred", "prediction"})
INDEX_FIELDS = ["name", "source", "case", "jaw", "jaw_source", "mesh", "original", "n_vertices",
                "n_faces", "extent_mm", "signature", "duplicate_of", "error"]

_JAW_WORDS = (("upper", re.compile(r"upper|maxill|oberkiefer|superior", re.I)),
              ("lower", re.compile(r"lower|mandib|unterkiefer|inferior", re.I)))
# lone tokens between separators (or at the ends): U / L, OK / UK (German Ober- / Unterkiefer)
_TOKEN = re.compile(r"[A-Za-z]+")
_UP_TOKENS = {"u", "ok"}
_LOW_TOKENS = {"l", "uk"}
_STRIP = re.compile(r"(upper|lower)[ _-]?jaw|maxillary|maxilla|mandibular|mandible|oberkiefer|"
                    r"unterkiefer|upper|lower|superior|inferior", re.I)


def stem_tokens(s: str) -> set[str]:
    """Lower-case words of a name, camel case split: 'scan_UpperJaw2' -> {scan, upper, jaw}."""
    out = set()
    for t in _TOKEN.findall(s):
        out |= {x.lower() for x in (re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+", t) or [t])}
    return out


def jaw_from_text(s: str) -> str | None:
    """Jaw named in a file or folder name, or None."""
    hits = {jaw for jaw, rx in _JAW_WORDS if rx.search(s)}
    if len(hits) == 1:
        return hits.pop()
    if hits:
        return None                                  # both words: no decision
    toks = {t.lower() for t in _TOKEN.findall(s)}   # whole tokens only ('U', not the 'u' in 'scan')
    up, low = bool(toks & _UP_TOKENS), bool(toks & _LOW_TOKENS)
    if up != low:
        return "upper" if up else "lower"
    return None


def strip_jaw(s: str) -> str:
    """The name with its jaw words / tokens removed (to group the two scans of a case)."""
    s = _STRIP.sub("", s)
    parts = re.split(r"([^A-Za-z0-9]+)", s)
    keep = [p for p in parts if p.lower() not in _UP_TOKENS | _LOW_TOKENS]
    s = "".join(keep)
    return re.sub(r"[^A-Za-z0-9]+", "_", s).strip("_").lower()


def find_meshes(roots, exclude: str = "") -> list[tuple[Path, Path]]:
    """(root, mesh) for every candidate scan under the roots, in path order. Files whose name has
    one of ``EXCLUDE_TOKENS`` are skipped, and so are relative paths matching ``exclude``."""
    rx = re.compile(exclude, re.I) if exclude else None
    out = []
    for root in [Path(r) for r in (roots if isinstance(roots, (list, tuple)) else [roots])]:
        files = [root] if root.is_file() else sorted(p for p in root.rglob("*") if p.is_file())
        for p in files:
            rel = p.relative_to(root) if root.is_dir() else Path(p.name)
            if p.suffix.lower() not in MESH_EXTS or "__MACOSX" in rel.parts or p.name.startswith("._"):
                continue
            if stem_tokens(p.stem) & EXCLUDE_TOKENS or (rx and rx.search(str(rel))):
                continue
            out.append((root, p))
    return out


def describe(path) -> dict:
    """Vertex / face counts, extent and a geometry signature of one mesh."""
    from .geometry import face_areas
    from .io import load_mesh

    m = load_mesh(path)
    V, F = np.asarray(m.vertices, dtype=np.float64), np.asarray(m.faces, dtype=np.int64)
    if len(F) == 0:
        raise ValueError("no faces")
    lo, hi = V.min(0), V.max(0)
    area = float(face_areas(V, F).sum())
    key = f"{len(V)}|{len(F)}|{round(area, 0)}|" + "|".join(f"{x:.2f}" for x in np.r_[lo, hi])
    return {"n_vertices": len(V), "n_faces": len(F), "extent_mm": round(float((hi - lo).max()), 1),
            "signature": hashlib.sha1(key.encode()).hexdigest()[:16]}


def _describe_job(path):
    try:
        return describe(path)
    except Exception as exc:  # noqa: BLE001 - one unreadable file must not stop the import
        return {"error": f"{type(exc).__name__}: {exc}"}


def _link(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists() or dst.is_symlink():
        dst.unlink()
    try:
        os.symlink(Path(src).resolve(), dst)
    except OSError:
        shutil.copyfile(src, dst)


def import_unlabeled(roots, out_dir, prefix: str, source: str = "", exclude: str = "",
                     workers: int = 4, min_faces: int = 2000, extent_mm=(20.0, 150.0),
                     known=(), log=print) -> list[dict]:
    """``known``: earlier import folders; a scan already imported there counts as a duplicate."""
    if not re.fullmatch(r"[A-Z][A-Z0-9]{1,5}", prefix):
        raise ValueError("prefix: 2-6 capital letters / digits starting with a letter (e.g. B2T)")
    out = Path(out_dir)
    (out / "scans").mkdir(parents=True, exist_ok=True)
    found = find_meshes(roots, exclude)
    if not found:
        raise FileNotFoundError(f"no mesh files (.stl/.ply/.obj/.off) under {roots}")

    # case grouping and jaw from names
    items = []
    root_index = {}
    for root, p in found:
        rel = p.relative_to(root) if root.is_dir() else Path(p.name)
        jaw, how = jaw_from_text(p.stem), "name"
        if jaw is None:
            for part in reversed(rel.parts[:-1]):
                jaw = jaw_from_text(part)
                if jaw:
                    how = "folder"
                    break
        key = "/".join([strip_jaw(x) for x in rel.parts[:-1]] + [strip_jaw(p.stem)])
        ri = root_index.setdefault(str(root), len(root_index))   # cases numbered in the order of the roots
        items.append({"root": root, "path": p, "rel": str(rel), "key": (ri, key),
                      "jaw": jaw or "", "jaw_source": how if jaw else ""})
    cases = defaultdict(list)
    for it in items:
        cases[it["key"]].append(it)
    for members in cases.values():
        if len(members) == 2:
            a, b = members
            for x, y in ((a, b), (b, a)):
                if not x["jaw"] and y["jaw"]:
                    x["jaw"], x["jaw_source"] = ("lower" if y["jaw"] == "upper" else "upper"), "pair"

    # geometry (parallel) + duplicates
    paths = [it["path"] for it in items]
    if workers > 1 and len(paths) > 8:
        import multiprocessing as mp
        with mp.get_context("spawn").Pool(min(workers, len(paths))) as pool:
            desc = pool.map(_describe_job, paths, chunksize=4)
    else:
        desc = [_describe_job(p) for p in paths]
    width = max(4, len(str(len(cases))))
    rows = [(k, it) for k, key in enumerate(sorted(cases), start=1)
            for it in sorted(cases[key], key=lambda x: (x["jaw"] or "~", x["rel"]))]
    by_path = {str(p): d for p, d in zip(paths, desc)}
    result, first_of = [], {}
    for kd in known or ():
        for r in read_index(kd):
            if r.get("signature"):
                first_of.setdefault(r["signature"], r["name"])
    numbered = Counter()
    for k, it in rows:
        d = by_path[str(it["path"])]
        jaw = it["jaw"] or "unknown"
        numbered[(k, jaw)] += 1
        n = numbered[(k, jaw)]
        suffix = (f"{jaw}{n if n > 1 else ''}" if jaw != "unknown" else f"unknown{n}")
        name = f"{prefix}{k:0{width}d}_{suffix}"
        row = {"name": name, "source": source or prefix.lower(), "case": f"{prefix}{k:0{width}d}",
               "jaw": it["jaw"], "jaw_source": it["jaw_source"], "mesh": "", "original": it["rel"],
               "duplicate_of": "", "error": d.get("error", "")}
        row.update({f: d.get(f, "") for f in ("n_vertices", "n_faces", "extent_mm", "signature")})
        if not row["error"]:
            if int(row["n_faces"]) < min_faces:
                row["error"] = f"only {row['n_faces']} faces (not a jaw scan?)"
            elif not (extent_mm[0] <= float(row["extent_mm"]) <= extent_mm[1]):
                row["error"] = f"extent {row['extent_mm']} mm (not a single jaw scan in mm?)"
        if not row["error"]:
            sig = row["signature"]
            if sig in first_of:
                row["duplicate_of"] = first_of[sig]
                row["error"] = f"duplicate of {first_of[sig]}"
            else:
                first_of[sig] = name
                dst = out / "scans" / f"{name}{it['path'].suffix.lower()}"
                _link(it["path"], dst)
                row["mesh"] = str(dst)
        result.append(row)

    with open(out / "index.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=INDEX_FIELDS, extrasaction="ignore")
        w.writeheader()
        w.writerows(result)
    ok = [r for r in result if not r["error"]]
    summary = {
        "source": source or prefix.lower(), "files": len(result), "imported": len(ok),
        "cases": len({r["case"] for r in ok}),
        "jaw_source": dict(Counter(r["jaw_source"] or "unknown" for r in ok)),
        "jaws": dict(Counter(r["jaw"] or "unknown" for r in ok)),
        "duplicates": sum(bool(r["duplicate_of"]) for r in result),
        "errors": dict(Counter(re.sub(r"\d+(\.\d+)?", "N", r["error"]) for r in result
                               if r["error"] and not r["duplicate_of"])),
        "examples_jaw_unknown": [r["original"] for r in ok if not r["jaw"]][:10],
        "examples": [r["original"] for r in ok][:5],
    }
    (out / "import_summary.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False))
    log(f"{summary['source']}: {len(ok)} of {len(result)} scans imported ({summary['cases']} cases; "
        f"jaw from {summary['jaw_source']}; {summary['duplicates']} duplicates) -> {out}")
    return result


def read_index(import_dir) -> list[dict]:
    with open(Path(import_dir) / "index.csv", newline="") as fh:
        return [r for r in csv.DictReader(fh) if not r.get("error")]
