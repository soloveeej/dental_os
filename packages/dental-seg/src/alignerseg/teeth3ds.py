"""Import Teeth3DS+ (3DTeethSeg'22, Ben-Hamadou et al.; OSF project xctdy) into the common layout
``<name>/<name>.ply + <name>.json`` (FDI label per vertex).

LICENSE: Teeth3DS+ is CC BY-NC-ND 4.0 (public licence: non-commercial). This project uses it
under the permission Udini (contact@udini.ai) gave the project owner on 28.10.2026 to use it for
product development; keep the written permission with the project documents and cite the
authors (arXiv:2210.06094, arXiv:2305.18277).

Archive layout (7 zip parts, data_part_1..7.zip, merged into one tree): ``.../<ID>/<ID>_<upper|lower>.obj`` with
``<ID>_<jaw>.json`` = {"id_patient", "jaw", "labels": FDI per vertex (0 = gingiva), "instances"}.
The OBJ files keep vertices no face uses, and trimesh drops those, which would shift the labels;
so the OBJ is parsed here with the file's vertex order intact.

Official split: Teeth3DS_train_test_split/ in the project's OSF storage (copy in
github.com/abenhamadou/3DTeethSeg22_challenge, dataset/Teeth3DS_split): training_upper/lower.txt
(600 + 600 scans) and testing_upper/lower.txt (300 + 300).

The data parts are not in the project's own OSF storage listing (it holds only the split files
and the licence), so they are fetched by their short OSF ids, the ones torch_geometric's
Teeth3DS loader uses.
"""

from __future__ import annotations

import csv
import json
import re
import time
import zipfile
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from .canonical import estimate_frame
from .geometry import barycenters, clean_mesh, face_areas, vertex_to_face_labels
from .io import instances_from_labels, save_ply, write_labels_json

SCAN_RE = re.compile(r"(?:^|/)(?P<name>(?P<id>[A-Za-z0-9\-]+)_(?P<jaw>upper|lower))\.(?P<ext>obj|json)$", re.I)
SPLIT_FILES = ("training_upper.txt", "training_lower.txt", "testing_upper.txt", "testing_lower.txt")
OSF_NODE = "xctdy"
OSF_PARTS = {  # local name -> short OSF id (osf.io/<id>/), as in torch_geometric.datasets.Teeth3DS (PyG 2.7)
    "data_part_1.zip": "qhprs", "data_part_2.zip": "4pwnr", "data_part_3.zip": "frwdp",
    "data_part_4.zip": "2arn4", "data_part_5.zip": "xrz5f", "data_part_6.zip": "23hgq",
    "data_part_7.zip": "u83ad",
}
OSF_SPLIT_DIR = "Teeth3DS_train_test_split"
_QUADRANTS = {"upper": (1, 2), "lower": (3, 4)}


class ImportError_(ValueError):
    pass


# ------------------------------------------------------------------ archives

def index_sources(paths) -> dict:
    """{scan name: {"obj": (source, member), "json": (source, member)}} over zip files and folders."""
    items: dict = {}
    for p in sorted(Path(x) for x in paths):
        if p.is_dir():
            members = [(str(p), str(f.relative_to(p)).replace("\\", "/")) for f in sorted(p.rglob("*")) if f.is_file()]
        elif zipfile.is_zipfile(p):
            with zipfile.ZipFile(p) as z:
                members = [(str(p), n) for n in z.namelist() if not n.endswith("/")]
        else:
            continue
        for src, member in members:
            if "__MACOSX" in member:
                continue
            m = SCAN_RE.search(member)
            if not m:
                continue
            name = f"{m['id']}_{m['jaw'].lower()}"
            items.setdefault(name, {}).setdefault(m["ext"].lower(), (src, member))
    return items


def read_member(ref) -> bytes:
    src, member = ref
    p = Path(src)
    if p.is_dir():
        return (p / member).read_bytes()
    with zipfile.ZipFile(p) as z:
        return z.read(member)


def parse_obj(data: bytes) -> tuple[np.ndarray, np.ndarray]:
    """Vertices in file order (extra values such as colours ignored) and triangles (0-based).
    Accepts ``f a b c``, ``f a/t/n ...``, negative (relative) indices and polygons (fan)."""
    vs, fs = [], []
    for line in data.splitlines():
        if line.startswith(b"v "):
            p = line.split()
            vs.append((float(p[1]), float(p[2]), float(p[3])))
        elif line.startswith(b"f "):
            idx = []
            for tok in line.split()[1:]:
                i = int(tok.split(b"/")[0])
                idx.append(i - 1 if i > 0 else len(vs) + i)
            for k in range(1, len(idx) - 1):
                fs.append((idx[0], idx[k], idx[k + 1]))
    V = np.asarray(vs, dtype=np.float64).reshape(-1, 3)
    F = np.asarray(fs, dtype=np.int64).reshape(-1, 3)
    if len(F) and (F.min() < 0 or F.max() >= len(V)):
        raise ImportError_("face index outside the vertex list")
    return V, F


# ------------------------------------------------------------------ checks

def label_problems(labels: np.ndarray, jaw: str) -> list[str]:
    probs = []
    codes = set(int(x) for x in np.unique(labels))
    bad = sorted(c for c in codes if c != 0 and not (c // 10 in _QUADRANTS[jaw] and 1 <= c % 10 <= 8))
    if bad:
        probs.append(f"codes not of the {jaw} jaw: {bad[:8]}")
    if len(codes - {0}) < 4:
        probs.append(f"only {len(codes - {0})} teeth")
    return probs


def _import_one(args):
    name, refs, out_dir = args
    t0 = time.time()
    jaw = name.rsplit("_", 1)[1]
    row = {"name": name, "jaw": jaw}
    try:
        if "obj" not in refs or "json" not in refs:
            raise ImportError_("mesh or label file missing")
        V, F = parse_obj(read_member(refs["obj"]))
        meta = json.loads(read_member(refs["json"]))
        labels = np.asarray(meta.get("labels", []), dtype=np.int64)
        if len(labels) != len(V):
            raise ImportError_(f"{len(labels)} labels for {len(V)} vertices")
        if str(meta.get("jaw", jaw)).lower() != jaw:
            raise ImportError_(f"json says jaw={meta.get('jaw')}")
        reasons = label_problems(labels, jaw)
        # orientation + sides: the same lenient geometric check as the Poseidon3D import
        from .poseidon3d import geometric_check

        Vc, Fc, vmap, fmap = clean_mesh(V, F)
        frame = estimate_frame(Vc, Fc)
        fdi_faces = vertex_to_face_labels(F, labels)
        chk = geometric_check(frame.apply(barycenters(V, F)), face_areas(V, F), fdi_faces, jaw)
        reasons += chk["reasons"]
        q = frame.quality
        row.update({"n_vertices": len(V), "n_faces": len(F), "n_teeth": chk["n_teeth"],
                    "teeth": " ".join(map(str, chk["teeth_fdi"])), "gum_frac": round(chk["gum_frac"], 3),
                    "occlusal_method": q.get("occlusal_method", ""), "arch_width_mm": round(q["arch_width"], 1),
                    "ok": not reasons, "reasons": "; ".join(reasons)})
        if not reasons:
            d = Path(out_dir) / name
            save_ply(d / f"{name}.ply", V, F)
            write_labels_json(d / f"{name}.json", labels, jaw, str(meta.get("id_patient") or name.rsplit("_", 1)[0]),
                              instances_from_labels(labels))
    except Exception as exc:  # noqa: BLE001 - one bad scan must not stop the import
        row.update({"ok": False, "reasons": f"{type(exc).__name__}: {exc}"})
    row["seconds"] = round(time.time() - t0, 1)
    return row


# ------------------------------------------------------------------ download

def fetch_split_osf(split_dir, node: str = OSF_NODE, api: str | None = None, log=print) -> list[Path]:
    """The four official split files from the project's OSF storage into ``split_dir``."""
    from .download import OSF_API, DownloadError, download, osf_list

    d = Path(split_dir)
    d.mkdir(parents=True, exist_ok=True)
    want = {f for f in SPLIT_FILES if not (d / f).exists() or (d / f).stat().st_size == 0}
    if want:
        listing = osf_list(node, api or OSF_API, log=log, provider="osfstorage", children=False)
        pat = re.compile(rf"(?:^|/){re.escape(OSF_SPLIT_DIR)}/([^/]+)$")
        for f in listing:
            m = pat.search(f["path"])
            if not (m and m[1] in want and f["url"]):
                continue
            dest = d / m[1]
            download([f["url"]], dest, md5=f["md5"], workers=1, log=lambda s: None)
            if len(dest.read_text(errors="replace").split()) < 10:
                dest.unlink()
                raise DownloadError(f"{m[1]} from OSF looks empty")
            want.discard(m[1])
        if want:
            raise DownloadError(f"not in the OSF storage of {node}: {OSF_SPLIT_DIR}/{', '.join(sorted(want))}")
    out = [d / f for f in SPLIT_FILES]
    log(f"  split files ({OSF_SPLIT_DIR}): " + ", ".join(f"{p.name} {len(p.read_text().split())}" for p in out))
    return out


def download_teeth3ds(zips_dir, split_dir=None, node: str = OSF_NODE, api: str | None = None,
                      osf_base: str = "https://osf.io", max_gb: float = 30.0, workers: int = 6,
                      log=print) -> list[Path]:
    """Teeth3DS+ from OSF: the official split files (optional; a failure there is only noted, since
    the GitHub copy or a random split by patient can stand in) and the 7 data parts."""
    from .download import OSF_API, DownloadError, osf_download_files

    if split_dir is not None:
        try:
            fetch_split_osf(split_dir, node, api, log)
        except DownloadError as exc:
            log(f"  split files not taken from OSF ({exc})")
    return osf_download_files(OSF_PARTS, zips_dir, api=api or OSF_API, osf_base=osf_base, max_gb=max_gb,
                              workers=workers, log=log)


# ------------------------------------------------------------------ split

def official_split(split_dir) -> dict | None:
    """{scan name: "train" | "test"} from the official Teeth3DS split files, if present."""
    if split_dir is None:
        return None
    d = Path(split_dir)
    out = {}
    for fname in SPLIT_FILES:
        f = d / fname
        if not f.exists():
            return None
        subset = "train" if fname.startswith("training") else "test"
        for line in f.read_text().split():
            out[line.strip()] = subset
    return out or None


def make_split(names: list[str], split_dir=None, val_frac: float = 0.05, test_frac: float = 0.33,
               seed: int = 42, val_by: str = "patient") -> tuple[dict, str]:
    """Train / val / test. ``val_by="patient"`` (default since dental-seg Phase 1) keeps both jaws of a
    patient in one subset; ``"scan"`` reproduces the split of the runs before it (teeth3ds_v1, main_v1),
    whose validation scans could share a patient with training scans (leakage found by NFR-02)."""
    if val_by not in ("patient", "scan"):
        raise ValueError(f"val_by must be 'patient' or 'scan', not {val_by!r}")
    rng = np.random.default_rng(seed)
    assign = official_split(split_dir)
    source = "official Teeth3DS split"
    if assign is None:
        source = "random by patient (official split files not found)"
        patients = sorted({n.rsplit("_", 1)[0] for n in names})
        rng.shuffle(patients)
        n_test = int(round(test_frac * len(patients)))
        test_p = set(patients[:n_test])
        assign = {n: ("test" if n.rsplit("_", 1)[0] in test_p else "train") for n in names}
    train = sorted(n for n in names if assign.get(n, "train") == "train")
    if val_by == "scan":
        rng.shuffle(train)
        val = set(train[: max(1, int(round(val_frac * len(train))))])
    else:
        pats = sorted({n.rsplit("_", 1)[0] for n in train})
        rng.shuffle(pats)
        val_p = set(pats[: max(1, int(round(val_frac * len(pats))))])
        val = {n for n in train if n.rsplit("_", 1)[0] in val_p}
    split = {"train": [], "val": [], "test": []}
    for n in sorted(names):
        s = assign.get(n, "train")
        split["val" if n in val else s].append(n)
    return split, source


# ------------------------------------------------------------------ main entry

def import_teeth3ds(sources, out_dir, report_dir, split_dir=None, workers: int = 4,
                    limit: int | None = None, render: bool = True, val_by: str = "patient") -> dict:
    out_dir, report_dir = Path(out_dir), Path(report_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    report_dir.mkdir(parents=True, exist_ok=True)
    items = index_sources(sources)
    names = sorted(items)[: limit or None]
    if not names:
        raise ImportError_(f"no <ID>_<upper|lower>.obj/.json pairs found in {list(map(str, sources))}")
    jobs = [(n, items[n], str(out_dir)) for n in names]
    with ProcessPoolExecutor(max(1, workers)) as ex:
        rows = list(ex.map(_import_one, jobs, chunksize=4))
    cols = ["name", "jaw", "ok", "n_vertices", "n_faces", "n_teeth", "teeth", "gum_frac", "occlusal_method",
            "arch_width_mm", "seconds", "reasons"]
    with open(report_dir / "import_report.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    accepted = [r["name"] for r in rows if r.get("ok")]
    excluded = [r for r in rows if not r.get("ok")]
    with open(report_dir / "excluded.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["name", "reasons"], extrasaction="ignore")
        w.writeheader()
        w.writerows(excluded)
    split, source = make_split(accepted, split_dir, val_by=val_by)
    with open(report_dir / "split.json", "w") as fh:
        json.dump(split, fh, indent=1)
    reasons = Counter(re.sub(r"[0-9 ,]+", " ", r["reasons"].split(";")[0]).strip()[:80] for r in excluded)
    summary = {"scans_found": len(names), "accepted": len(accepted), "excluded": len(excluded),
               "upper": sum(n.endswith("_upper") for n in accepted), "lower": sum(n.endswith("_lower") for n in accepted),
               "split": {k: len(v) for k, v in split.items()}, "split_source": source, "val_by": val_by,
               "occlusal_method": dict(Counter(r.get("occlusal_method") or "error" for r in rows)),
               "top_exclusion_reasons": dict(reasons.most_common(6)),
               "license": "Teeth3DS+ CC BY-NC-ND 4.0; product use under Udini's permission (docs/licenses.md)"}
    with open(report_dir / "import_summary.json", "w") as fh:
        json.dump(summary, fh, indent=1)
    if render:
        _render_examples(out_dir, rows, report_dir)
    return summary


def _render_examples(out_dir, rows, report_dir, n: int = 4):
    from .io import read_labels_json
    from .render import render_panels

    ok = [r["name"] for r in rows if r.get("ok")]
    picks = [x for x in ok if x.endswith("_upper")][: n // 2] + [x for x in ok if x.endswith("_lower")][: n // 2]
    for name in picks:
        try:
            d = Path(out_dir) / name
            from .io import load_mesh

            m = load_mesh(d / f"{name}.ply")
            V, F = np.asarray(m.vertices), np.asarray(m.faces)
            lab = np.asarray(read_labels_json(d / f"{name}.json")["labels"])
            jaw = name.rsplit("_", 1)[1]
            from .fdi import fdi_to_class

            fdi_f = vertex_to_face_labels(F, lab)
            Vc, Fc, _, _ = clean_mesh(V, F)
            frame = estimate_frame(Vc, Fc)
            render_panels(Path(report_dir) / "renders" / f"ok_{name}.png",
                          [(frame.apply(V), F, fdi_to_class(fdi_f, jaw), name, fdi_f)], size=5.5, side_view=True)
        except Exception:  # noqa: BLE001 - renders are a convenience
            continue
