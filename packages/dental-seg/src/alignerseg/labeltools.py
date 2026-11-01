"""Annotation helpers.

* labels -> coloured PLY for correction in MeshLab (vertex colour painting), and back;
* import of datasets that store one label per face (e.g. Poseidon3D) into the Teeth3DS layout.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from .fdi import class_to_fdi, classes_from_colors, colors_for_classes, fdi_to_class, normalize_jaw
from .geometry import face_to_vertex_labels
from .io import load_mesh, read_labels_json, save_obj, save_ply, write_labels_json


def labels_to_ply(mesh_path, labels_json, out_ply) -> None:
    mesh = load_mesh(mesh_path)
    lab = read_labels_json(labels_json)
    jaw = normalize_jaw(lab["jaw"])
    cls = fdi_to_class(lab["labels"], jaw)
    save_ply(out_ply, mesh.vertices, mesh.faces, colors=colors_for_classes(cls), labels=lab["labels"])


def ply_to_labels(edited_ply, jaw: str, out_json, reference_mesh=None, id_patient: str = "") -> dict:
    """Read colours painted in MeshLab and snap them to the palette.

    If MeshLab changed the vertex count, labels are transferred to ``reference_mesh`` by nearest
    vertex so the JSON always matches the original mesh.
    """
    jaw = normalize_jaw(jaw)
    edited = load_mesh(edited_ply)
    if edited.colors is None:
        raise ValueError("the PLY has no vertex colours")
    cls = classes_from_colors(edited.colors)
    V_target = edited.vertices
    if reference_mesh is not None:
        ref = load_mesh(reference_mesh)
        if len(ref.vertices) != len(edited.vertices) or not np.allclose(ref.vertices, edited.vertices, atol=1e-4):
            _, idx = cKDTree(edited.vertices).query(ref.vertices)
            cls = cls[idx]
            V_target = ref.vertices
    fdi = class_to_fdi(cls, jaw)
    write_labels_json(out_json, fdi, jaw, id_patient)
    return {"n_vertices": len(V_target), "teeth": sorted(int(x) for x in np.unique(fdi) if x)}


_LR = re.compile(r"^\s*([LR])\s*([1-8])\s*$", re.IGNORECASE)
_GUM = {"g", "gum", "gingiva", "gingival", "0", "background", "bg"}


def name_to_fdi(name: str, jaw: str) -> int:
    """'R1'..'R8' / 'L1'..'L8' (patient's right/left) and gum names -> FDI."""
    jaw = normalize_jaw(jaw)
    s = str(name).strip()
    if s.lower() in _GUM:
        return 0
    m = _LR.match(s)
    if not m:
        raise ValueError(f"unknown label name {name!r}")
    side, tooth = m.group(1).upper(), int(m.group(2))
    quadrant = {("upper", "R"): 1, ("upper", "L"): 2, ("lower", "L"): 3, ("lower", "R"): 4}[(jaw, side)]
    return quadrant * 10 + tooth


def _read_face_labels(path: Path):
    ext = path.suffix.lower()
    if ext == ".npy":
        return np.load(path, allow_pickle=False).ravel().tolist()
    if ext == ".json":
        d = json.loads(path.read_text())
        if isinstance(d, dict):
            for key in ("labels", "face_labels", "faces"):
                if key in d:
                    return list(d[key])
            raise ValueError(f"no labels list in {path}")
        return list(d)
    tokens = re.split(r"[\s,;]+", path.read_text().strip())
    return [t for t in tokens if t]


def import_face_labels(mesh_path, face_labels_path, jaw: str, out_root, name: str | None = None,
                       label_map: dict | None = None) -> Path:
    """Convert (mesh, one label per face) into <out_root>/<name>/<name>.obj + .json (FDI per vertex).

    ``label_map`` maps raw labels (as strings) to FDI codes or to 'R1'/'L3'/'gingiva' names.
    Without a map, raw labels must be names like 'R1'..'L8' or numeric FDI codes.
    CHECK the left/right convention of a new dataset on a few scans before trusting it.
    """
    jaw = normalize_jaw(jaw)
    mesh = load_mesh(mesh_path)
    raw = _read_face_labels(Path(face_labels_path))
    if len(raw) != len(mesh.faces):
        raise ValueError(f"{len(raw)} face labels for {len(mesh.faces)} faces")
    label_map = {str(k): v for k, v in (label_map or {}).items()}
    cache = {}
    fdi_faces = np.empty(len(raw), dtype=np.int64)
    for i, r in enumerate(raw):
        key = str(r).strip()
        if key not in cache:
            v = label_map.get(key, key)
            try:
                cache[key] = int(float(v))
            except ValueError:
                cache[key] = name_to_fdi(v, jaw)
        fdi_faces[i] = cache[key]
    cls_faces = fdi_to_class(fdi_faces, jaw)
    cls_v = face_to_vertex_labels(len(mesh.vertices), mesh.faces, cls_faces, 17)
    fdi_v = class_to_fdi(np.where(cls_v < 0, 0, cls_v), jaw)
    name = name or f"{Path(mesh_path).stem}_{jaw}"
    out_dir = Path(out_root) / name
    save_obj(out_dir / f"{name}.obj", mesh.vertices, mesh.faces)
    write_labels_json(out_dir / f"{name}.json", fdi_v, jaw, name)
    return out_dir
