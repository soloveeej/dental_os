"""Mesh and label I/O.

* OBJ is parsed by a small order-preserving reader: Teeth3DS labels index OBJ vertices, so the
  vertex order must never change.
* STL (triangle soup) vertices are merged on load; face order is preserved.
* PLY and other formats go through trimesh with ``process=False``.
* Labels use the Teeth3DS JSON layout: ``{"id_patient", "jaw", "labels", "instances"}`` with one
  FDI code per vertex (0 = gingiva).
"""

from __future__ import annotations

import json
import struct
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .geometry import merge_duplicate_vertices

MESH_EXTS = (".obj", ".ply", ".stl", ".off")


@dataclass
class Mesh:
    vertices: np.ndarray  # (n, 3) float64, millimetres
    faces: np.ndarray  # (m, 3) int64
    colors: np.ndarray | None = None  # (n, 3) uint8 vertex colours if present


def _read_obj(path: Path) -> Mesh:
    verts, cols, faces = [], [], []
    with open(path, "r", errors="ignore") as fh:
        for line in fh:
            if line.startswith("v "):
                p = line.split()
                verts.append(p[1:4])
                if len(p) >= 7:
                    cols.append(p[4:7])
            elif line.startswith("f "):
                idx = [int(tok.split("/")[0]) for tok in line.split()[1:]]
                for k in range(1, len(idx) - 1):
                    faces.append((idx[0], idx[k], idx[k + 1]))
    V = np.asarray(verts, dtype=np.float64).reshape(-1, 3)
    F = np.asarray(faces, dtype=np.int64).reshape(-1, 3)
    F = np.where(F > 0, F - 1, len(V) + F)
    C = None
    if cols and len(cols) == len(verts):
        C = np.asarray(cols, dtype=np.float64)
        if C.max() <= 1.0:
            C = C * 255.0
        C = np.clip(np.round(C), 0, 255).astype(np.uint8)
    return Mesh(V, F, C)


def _from_trimesh(m, ext: str) -> Mesh:
    V = np.asarray(m.vertices, dtype=np.float64)
    F = np.asarray(m.faces, dtype=np.int64)
    C = None
    try:
        if m.visual.kind == "vertex":
            C = np.asarray(m.visual.vertex_colors)[:, :3].astype(np.uint8)
    except Exception:  # pragma: no cover - visuals are optional
        C = None
    if ext == ".stl":
        V, F = merge_duplicate_vertices(V, F)
        C = None
    return Mesh(V, F, C)


def load_mesh(path) -> Mesh:
    path = Path(path)
    ext = path.suffix.lower()
    if ext == ".obj":
        return _read_obj(path)
    import trimesh

    return _from_trimesh(trimesh.load(path, process=False, force="mesh"), ext)


def load_mesh_bytes(data: bytes, ext: str) -> Mesh:
    """Load a mesh held in memory (e.g. a member of a zip archive). Face order is preserved."""
    import io as _io

    import trimesh

    ext = ext.lower() if ext.startswith(".") else "." + ext.lower()
    m = trimesh.load(_io.BytesIO(data), file_type=ext[1:], process=False, force="mesh")
    return _from_trimesh(m, ext)


def save_obj(path, V: np.ndarray, F: np.ndarray) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as fh:
        np.savetxt(fh, V, fmt="v %.6f %.6f %.6f")
        np.savetxt(fh, F + 1, fmt="f %d %d %d")


def save_ply(path, V: np.ndarray, F: np.ndarray, colors: np.ndarray | None = None,
             labels: np.ndarray | None = None, extra: dict | None = None) -> None:
    """Binary little-endian PLY with no comments or other metadata. ``extra``: more per-vertex integer
    properties, ``{name: values}``, written after ``label`` (readers that do not know them skip them)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = [("x", "<f4"), ("y", "<f4"), ("z", "<f4")]
    header = ["ply", "format binary_little_endian 1.0", f"element vertex {len(V)}",
              "property float x", "property float y", "property float z"]
    if colors is not None:
        fields += [("red", "u1"), ("green", "u1"), ("blue", "u1")]
        header += ["property uchar red", "property uchar green", "property uchar blue"]
    if labels is not None:
        fields += [("label", "<i4")]
        header += ["property int label"]
    for name in extra or {}:
        fields += [(name, "<i4")]
        header += [f"property int {name}"]
    header += [f"element face {len(F)}", "property list uchar int vertex_indices", "end_header"]
    vert = np.zeros(len(V), dtype=fields)
    vert["x"], vert["y"], vert["z"] = V[:, 0], V[:, 1], V[:, 2]
    if colors is not None:
        vert["red"], vert["green"], vert["blue"] = colors[:, 0], colors[:, 1], colors[:, 2]
    if labels is not None:
        vert["label"] = labels
    for name, values in (extra or {}).items():
        vert[name] = values
    face = np.zeros(len(F), dtype=[("n", "u1"), ("v", "<i4", (3,))])
    face["n"] = 3
    face["v"] = F
    with open(path, "wb") as fh:
        fh.write(("\n".join(header) + "\n").encode("ascii"))
        fh.write(vert.tobytes())
        fh.write(face.tobytes())


def save_stl(path, V: np.ndarray, F: np.ndarray) -> None:
    """Binary STL with a neutral header (no patient or software information)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tri = V[F].astype(np.float32)
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    rec = np.zeros(len(F), dtype=[("n", "<f4", (3,)), ("v", "<f4", (3, 3)), ("attr", "<u2")])
    rec["n"] = n
    rec["v"] = tri
    with open(path, "wb") as fh:
        fh.write(b"binary STL".ljust(80, b" "))
        fh.write(struct.pack("<I", len(F)))
        fh.write(rec.tobytes())


def stl_ascii_bytes(V: np.ndarray, F: np.ndarray, name: str = "mesh") -> bytes:
    """ASCII STL (used to mimic datasets distributed in this format)."""
    tri = V[F]
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    rows = np.concatenate([n, tri.reshape(-1, 9)], axis=1)
    body = "".join(
        "facet normal {:e} {:e} {:e}\n  outer loop\n"
        "    vertex {:f} {:f} {:f}\n    vertex {:f} {:f} {:f}\n    vertex {:f} {:f} {:f}\n"
        "  endloop\nendfacet\n".format(*r) for r in rows)
    return f"solid {name}\n{body}endsolid {name}\n".encode("ascii")


def save_mesh(path, V: np.ndarray, F: np.ndarray, colors: np.ndarray | None = None) -> None:
    ext = Path(path).suffix.lower()
    if ext == ".obj":
        save_obj(path, V, F)
    elif ext == ".stl":
        save_stl(path, V, F)
    else:
        save_ply(path, V, F, colors=colors)


# meta.status of a labels JSON: "auto" (model pre-labels, never reviewed), "draft" (a technician
# has not finished), "labeled", "reviewed" (checked by a doctor). The labeler writes the last three.
UNREVIEWED_STATUSES = ("auto", "draft")


def read_labels_json(path) -> dict:
    """Teeth3DS layout; an optional ``face_labels`` list (FDI per face) is passed through, and so
    are the labeler's ``tags`` and ``meta`` (status, who labelled, time spent)."""
    with open(path) as fh:
        d = json.load(fh)
    labels = np.asarray(d.get("labels", []), dtype=np.int64)
    inst = d.get("instances")
    instances = np.asarray(inst, dtype=np.int64) if inst is not None else None
    fl = d.get("face_labels")
    face_labels = np.asarray(fl, dtype=np.int64) if fl is not None else None
    meta = d.get("meta") if isinstance(d.get("meta"), dict) else {}
    tags = [str(t) for t in d.get("tags", []) if isinstance(t, str)] if isinstance(d.get("tags"), list) else []
    return {"id_patient": d.get("id_patient", ""), "jaw": d.get("jaw"),
            "labels": labels, "instances": instances, "face_labels": face_labels,
            "meta": meta, "tags": tags}


def instances_from_labels(labels: np.ndarray) -> np.ndarray:
    labels = np.asarray(labels, dtype=np.int64)
    inst = np.zeros_like(labels)
    for k, lab in enumerate(sorted(int(x) for x in np.unique(labels) if x > 0), start=1):
        inst[labels == lab] = k
    return inst


def write_labels_json(path, labels_fdi: np.ndarray, jaw: str, id_patient: str = "",
                      instances: np.ndarray | None = None,
                      face_labels: np.ndarray | None = None, tags: list | None = None,
                      meta: dict | None = None) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    labels_fdi = np.asarray(labels_fdi, dtype=np.int64)
    if instances is None:
        instances = instances_from_labels(labels_fdi)
    d = {"id_patient": id_patient, "jaw": jaw,
         "labels": labels_fdi.tolist(), "instances": np.asarray(instances).astype(int).tolist()}
    if face_labels is not None:
        d["face_labels"] = np.asarray(face_labels, dtype=np.int64).tolist()
    if tags is not None:
        d["tags"] = list(tags)
    if meta is not None:
        d["meta"] = meta
    with open(path, "w") as fh:
        json.dump(d, fh)


def label_status(lab: dict) -> str:
    """Status of a labels JSON read by :func:`read_labels_json` ('' for plain datasets)."""
    return str((lab.get("meta") or {}).get("status", "") or "")


def find_labeled_scans(root) -> list[tuple[Path, Path]]:
    """Find (mesh, labels.json) pairs with the same stem anywhere under ``root``."""
    root = Path(root)
    pairs = []
    for js in sorted(root.rglob("*.json")):
        for ext in MESH_EXTS:
            mesh = js.with_suffix(ext)
            if mesh.exists():
                pairs.append((mesh, js))
                break
    return pairs


def jaw_from_name(name: str) -> str | None:
    s = name.lower()
    if any(k in s for k in ("upper", "maxill", "верх", "oberkiefer")):
        return "upper"
    if any(k in s for k in ("lower", "mandib", "нижн", "низ", "unterkiefer")):
        return "lower"
    return None
