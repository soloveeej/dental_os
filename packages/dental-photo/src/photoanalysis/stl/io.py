"""Reading the tooth-segmentation output of the upstream block (format "teeth3ds_v1").

Per jaw the upstream block delivers one mesh file and one JSON labels file in Teeth3DS format::

    {"id_patient": "K4Q7M2PA",      # optional
     "jaw": "upper" | "lower",
     "labels": [int per vertex],    # 0 = gingiva, otherwise the FDI code (ISO 3950)
     "instances": [int per vertex]} # optional in this reader; derived from labels when absent

Units are millimetres. Nothing here relies on the absolute orientation of the export.

Mesh formats
------------
* OBJ (primary): ``v`` and ``f`` records are read, everything else (vn, vt, g, usemtl, ...) is
  ignored. Face tokens may be ``a``, ``a/b``, ``a//c`` or ``a/b/c``; only the vertex index is used.
  Negative (relative) indices are supported. Polygons are triangulated as a fan around their
  first vertex. Vertex order is the order of the ``v`` records, so labels index them directly.
* STL (binary or ASCII): STL stores every facet corner separately. Corners closer than 1e-6 mm
  are merged into one vertex, and the merged vertices are numbered **in order of first
  appearance in the facet stream** (facet 0 corners 1, 2, 3, then facet 1, ...). The labels file
  of an STL mesh must therefore list one label per merged vertex in exactly that order.
  ``stl_vertex_order(faces)`` returns that order for an indexed mesh written facet by facet;
  facets that become degenerate after merging are dropped (their vertices are kept).
* PLY (ASCII, binary little- or big-endian): the ``vertex`` element's x, y, z in file order (other vertex
  properties are read too and returned by ``read_ply``), faces from the list property ``vertex_indices`` (or
  ``vertex_index``), fan-triangulated. dental-seg's scan de-identifier and its labelled export write PLY.

Labels: besides 0 and the FDI codes, the value ``OTHER`` (99) is accepted: not a tooth and not gingiva - an object
(attachment, bracket, scan body), an artifact, a supernumerary tooth or an unknown region, as dental-seg's v1 export
writes them. It is never a tooth (``present_teeth``) and never a gingival margin (``boundary_vertex_mask``).
The full output of dental-seg (schema ``dental-seg/2.0``, its own codes) is read by ``photoanalysis.stl.seg2``;
``load_jaw`` hands such a document to it (photo audit P2-02).
"""
from __future__ import annotations

import json
import re
import struct
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path
from typing import Any

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

from ..core import fdi as fdi_iso

FORMAT_ID = "teeth3ds_v1"
JAWS = ("upper", "lower")
OTHER = 99      # not a tooth, not gingiva: object, artifact, supernumerary tooth, unknown (dental-seg v1 code 99)
STL_MERGE_TOL_MM = 1e-6
_JAW_QUADRANTS = {"upper": "1, 2, 5, 6", "lower": "3, 4, 7, 8"}
_STL_RECORD = np.dtype([("normal", "<f4", (3,)), ("corners", "<f4", (3, 3)), ("attr", "<u2")])
_ASCII_VERTEX = re.compile(rb"vertex\s+(\S+)\s+(\S+)\s+(\S+)")


def _as_int_array(values: Any, what: str, source: str) -> np.ndarray:
    arr = np.asarray(values)
    if arr.size == 0:
        return np.zeros(0, dtype=np.int64)
    if arr.dtype.kind == "f":
        if not np.all(np.isfinite(arr)) or np.any(arr != np.round(arr)):
            raise ValueError(f"{source}: {what} must be integers")
        return arr.astype(np.int64)
    if arr.dtype.kind not in "iu":
        raise ValueError(f"{source}: {what} must be integers, got values of type {arr.dtype}")
    return arr.astype(np.int64)


def validate_labels(labels: Any, jaw: str, *, n_vertices: int | None = None,
                    source: str = "labels", hint: str = "") -> np.ndarray:
    """Check per-vertex labels against the jaw and return them as an int64 array.

    Every label must be 0 (gingiva) or a valid FDI code of the jaw (upper: quadrants 1, 2, 5, 6;
    lower: quadrants 3, 4, 7, 8). Raises ValueError with a message naming the offending values.
    """
    if jaw not in JAWS:
        raise ValueError(f"{source}: jaw must be 'upper' or 'lower', got {jaw!r}")
    arr = _as_int_array(labels, "labels", source)
    if arr.ndim != 1:
        raise ValueError(f"{source}: labels must be a flat list with one integer per vertex")
    if n_vertices is not None and arr.size != n_vertices:
        raise ValueError(f"{source}: {arr.size} labels for {n_vertices} mesh vertices; exactly one "
                         f"label per vertex is required{hint}")
    bad = [int(u) for u in np.unique(arr)
           if u not in (0, OTHER) and not (fdi_iso.is_valid(int(u)) and fdi_iso.arch(int(u)) == jaw)]
    if bad:
        raise ValueError(f"{source}: label values {bad[:12]} are not valid for the {jaw} jaw "
                         f"(allowed: 0 = gingiva, {OTHER} = not a tooth, or an FDI code of quadrants "
                         f"{_JAW_QUADRANTS[jaw]})")
    return arr


def derive_instances(labels: np.ndarray) -> np.ndarray:
    """Instance ids when the labels file has none: 0 for gingiva and OTHER, 1..n per FDI code in ascending order."""
    labels = np.asarray(labels)
    tooth = (labels != 0) & (labels != OTHER)
    teeth = np.unique(labels[tooth])
    out = np.zeros(labels.shape, dtype=np.int64)
    out[tooth] = np.searchsorted(teeth, labels[tooth]) + 1
    return out


@dataclass(eq=False)
class JawMesh:
    """One segmented jaw: a triangle mesh (mm) with one FDI label per vertex (0 = gingiva).

    Arrays are copied and made read-only on construction, and the labels are validated.
    """

    vertices: np.ndarray
    faces: np.ndarray
    labels: np.ndarray
    instances: np.ndarray
    jaw: str
    id_patient: str | None = None
    source: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.jaw not in JAWS:
            raise ValueError(f"jaw must be 'upper' or 'lower', got {self.jaw!r}")
        v = np.array(self.vertices, dtype=np.float64)
        if v.ndim != 2 or v.shape[1] != 3 or len(v) == 0:
            raise ValueError("vertices must be a non-empty (N, 3) array")
        if not np.all(np.isfinite(v)):
            raise ValueError("vertices contain NaN or infinite coordinates")
        f = np.array(self.faces)
        f = np.zeros((0, 3), dtype=np.int64) if f.size == 0 else _as_int_array(f, "faces", "mesh")
        if f.ndim != 2 or f.shape[1] != 3:
            raise ValueError("faces must be an (M, 3) array of vertex indices")
        if f.size and (f.min() < 0 or f.max() >= len(v)):
            raise ValueError("a face references a vertex index outside the vertex array")
        labels = validate_labels(self.labels, self.jaw, n_vertices=len(v),
                                 source=str(self.source.get("labels", "labels")))
        inst = _as_int_array(self.instances, "instances", "instances").reshape(-1)
        if inst.size != len(v):
            raise ValueError(f"{inst.size} instance ids for {len(v)} mesh vertices; one per vertex is required")
        for arr in (v, f, labels, inst):
            arr.setflags(write=False)
        self.vertices, self.faces, self.labels, self.instances = v, f, labels, inst

    # --- teeth -----------------------------------------------------------------------------
    @cached_property
    def _label_index(self) -> dict[int, np.ndarray]:
        order = np.argsort(self.labels, kind="stable")
        values, starts = np.unique(self.labels[order], return_index=True)
        bounds = list(starts[1:]) + [len(order)]
        return {int(val): order[s:e] for val, s, e in zip(values, starts, bounds)}

    @property
    def n_vertices(self) -> int:
        return len(self.vertices)

    def present_teeth(self) -> list[int]:
        """FDI codes with at least one vertex, ascending (gingiva and OTHER are not teeth)."""
        return [k for k in sorted(self._label_index) if k not in (0, OTHER)]

    def has_tooth(self, fdi: int) -> bool:
        return int(fdi) not in (0, OTHER) and int(fdi) in self._label_index

    def tooth_indices(self, fdi: int) -> np.ndarray:
        """Vertex indices of one tooth (empty when the tooth is absent)."""
        return self._label_index.get(int(fdi), np.zeros(0, dtype=np.int64))

    def tooth_mask(self, fdi: int) -> np.ndarray:
        return self.labels == int(fdi)

    def tooth_vertices(self, fdi: int) -> np.ndarray:
        """(n, 3) copy of the vertices of one tooth; (0, 3) when the tooth is absent."""
        return self.vertices[self.tooth_indices(fdi)]

    def tooth_centroid(self, fdi: int) -> np.ndarray | None:
        idx = self.tooth_indices(fdi)
        return self.vertices[idx].mean(axis=0) if len(idx) else None

    def gingiva_vertices(self) -> np.ndarray:
        return self.vertices[self._label_index.get(0, np.zeros(0, dtype=np.int64))]

    # --- geometry --------------------------------------------------------------------------
    def face_areas(self) -> np.ndarray:
        tri = self.vertices[self.faces]
        return 0.5 * np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1)

    def face_normals(self) -> np.ndarray:
        """Unit face normals from the winding (right-hand rule); zero for degenerate faces."""
        tri = self.vertices[self.faces]
        n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
        length = np.linalg.norm(n, axis=1, keepdims=True)
        return np.divide(n, length, out=np.zeros_like(n), where=length > 0)

    def vertex_normals(self) -> np.ndarray:
        """Area-weighted unit vertex normals; zero for vertices without faces."""
        tri = self.vertices[self.faces]
        n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
        flat = self.faces.ravel()
        acc = np.stack([np.bincount(flat, weights=np.repeat(n[:, c], 3), minlength=len(self.vertices))
                        for c in range(3)], axis=1)
        length = np.linalg.norm(acc, axis=1, keepdims=True)
        return np.divide(acc, length, out=np.zeros_like(acc), where=length > 0)

    def vertex_areas(self) -> np.ndarray:
        """Barycentric vertex areas (one third of the incident face areas), mm^2."""
        return np.bincount(self.faces.ravel(), weights=np.repeat(self.face_areas() / 3.0, 3),
                           minlength=len(self.vertices))

    @cached_property
    def _edges(self) -> np.ndarray:
        """Unique undirected mesh edges (E, 2), smaller index first."""
        f = self.faces
        e = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]])
        e = np.sort(e, axis=1)
        return np.unique(e, axis=0) if len(e) else np.zeros((0, 2), dtype=np.int64)

    @cached_property
    def _boundary_mask(self) -> np.ndarray:
        e = self._edges
        mask = np.zeros(len(self.vertices), dtype=bool)
        la, lb = self.labels[e[:, 0]], self.labels[e[:, 1]]
        diff = (la != lb) & (la != OTHER) & (lb != OTHER)
        mask[e[diff, 0]] = True
        mask[e[diff, 1]] = True
        mask.setflags(write=False)
        return mask

    def boundary_vertex_mask(self) -> np.ndarray:
        """True for vertices joined by a mesh edge to a vertex with another label, neither of them OTHER (read-only):
        the margins between a tooth and the gingiva or another tooth; the edge of an object on a crown is not one."""
        return self._boundary_mask

    @cached_property
    def _covered_mask(self) -> np.ndarray:
        e = self._edges
        other = self.labels == OTHER
        mask = np.zeros(len(self.vertices), dtype=bool)
        if not other.any() or not len(e):
            mask.setflags(write=False)
            return mask
        n = len(self.vertices)
        both = other[e[:, 0]] & other[e[:, 1]]
        graph = coo_matrix((np.ones(int(both.sum())), (e[both, 0], e[both, 1])), shape=(n, n))
        _, comp = connected_components(graph, directed=False)
        ging = self.labels == 0
        touch = (other[e[:, 0]] & ging[e[:, 1]]) | (other[e[:, 1]] & ging[e[:, 0]])
        at_gingiva = np.zeros(n, dtype=bool)
        at_gingiva[np.unique(np.concatenate([e[touch & other[e[:, 0]], 0], e[touch & other[e[:, 1]], 1]]))] = True
        covering = np.isin(comp, np.unique(comp[at_gingiva])) & other
        tooth = (self.labels != 0) & ~other
        for a, b in ((0, 1), (1, 0)):
            hit = tooth[e[:, a]] & covering[e[:, b]]
            mask[e[hit, a]] = True
        mask.setflags(write=False)
        return mask

    def covered_margin_mask(self) -> np.ndarray:
        """True for tooth vertices joined to an OTHER region (an object, an artifact ...) that also touches the
        gingiva: there the gingival margin lies under the object and the scan does not show it (read-only)."""
        return self._covered_mask

    def transformed(self, matrix: np.ndarray) -> "JawMesh":
        """Copy with vertices mapped by a 4x4 homogeneous affine matrix.

        For an orientation-reversing matrix (det < 0) the faces are re-wound so that the
        normals keep pointing out of the tissue.
        """
        m = np.asarray(matrix, dtype=np.float64)
        if m.shape != (4, 4):
            raise ValueError("matrix must be 4x4 homogeneous")
        v = self.vertices @ m[:3, :3].T + m[:3, 3]
        f = self.faces[:, [0, 2, 1]] if np.linalg.det(m[:3, :3]) < 0 else self.faces
        return JawMesh(v, f, self.labels, self.instances, self.jaw, self.id_patient, dict(self.source))


# --- OBJ ------------------------------------------------------------------------------------
def read_obj(path: str | Path) -> tuple[np.ndarray, np.ndarray]:
    """Vertices (N, 3) float64 and fan-triangulated faces (M, 3) int64 of an OBJ file."""
    vertices: list[tuple[float, float, float]] = []
    faces: list[tuple[int, int, int]] = []
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        for lineno, line in enumerate(fh, 1):
            s = line.lstrip()
            if not s or s[0] not in "vf":
                continue
            parts = s.split()
            if parts[0] == "v":
                if len(parts) < 4:
                    raise ValueError(f"{path}:{lineno}: vertex record needs 3 coordinates")
                vertices.append((float(parts[1]), float(parts[2]), float(parts[3])))
            elif parts[0] == "f":
                n = len(vertices)
                idx = []
                for tok in parts[1:]:
                    i = int(tok.split("/", 1)[0])
                    if i == 0:
                        raise ValueError(f"{path}:{lineno}: OBJ vertex indices are 1-based; 0 is invalid")
                    idx.append(i - 1 if i > 0 else n + i)
                if len(idx) < 3:
                    raise ValueError(f"{path}:{lineno}: face record needs at least 3 vertices")
                faces.extend((idx[0], idx[k], idx[k + 1]) for k in range(1, len(idx) - 1))
    v = np.array(vertices, dtype=np.float64).reshape(-1, 3)
    f = np.array(faces, dtype=np.int64).reshape(-1, 3)
    if f.size and (f.min() < 0 or f.max() >= len(v)):
        raise ValueError(f"{path}: a face references a vertex that is not defined")
    return v, f


def write_obj(path: str | Path, vertices: np.ndarray, faces: np.ndarray, *, comment: str | None = None) -> None:
    """Write an indexed triangle mesh as OBJ (17 significant digits, exact round trip)."""
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        if comment:
            fh.write(f"# {comment}\n")
        np.savetxt(fh, np.asarray(vertices, dtype=np.float64), fmt="v %.17g %.17g %.17g")
        if len(faces):
            np.savetxt(fh, np.asarray(faces, dtype=np.int64) + 1, fmt="f %d %d %d")


# --- STL ------------------------------------------------------------------------------------
def _stl_corners(raw: bytes, path: str | Path) -> tuple[np.ndarray, str]:
    """Facet corners (3 * n_facets, 3) and the detected encoding ('binary' | 'ascii')."""
    n = struct.unpack_from("<I", raw, 80)[0] if len(raw) >= 84 else -1
    looks_ascii = raw[:512].lstrip().lower().startswith(b"solid")
    if n >= 0 and (len(raw) == 84 + 50 * n or (not looks_ascii and len(raw) > 84 + 50 * n)):
        rec = np.frombuffer(raw, dtype=_STL_RECORD, count=n, offset=84)
        return rec["corners"].astype(np.float64).reshape(-1, 3), "binary"
    if not looks_ascii:
        raise ValueError(f"{path}: neither a binary STL (size does not match the facet count) nor an ASCII STL")
    n_loops = len(re.findall(rb"endloop", raw))
    corners = np.array(_ASCII_VERTEX.findall(raw), dtype=np.float64).reshape(-1, 3)
    if len(corners) == 3 * n_loops:
        return corners, "ascii"
    tri: list[np.ndarray] = []  # facets with other than 3 corners: fan-triangulate per loop
    for loop in re.findall(rb"outer\s+loop(.*?)endloop", raw, flags=re.S):
        pts = np.array(_ASCII_VERTEX.findall(loop), dtype=np.float64).reshape(-1, 3)
        tri.extend(np.stack([pts[0], pts[k], pts[k + 1]]) for k in range(1, len(pts) - 1))
    return (np.concatenate(tri) if tri else np.zeros((0, 3))), "ascii"


def merge_corners(corners: np.ndarray, tol: float = STL_MERGE_TOL_MM) -> tuple[np.ndarray, np.ndarray]:
    """Merge points closer than ``tol`` (mm); vertices are numbered by first appearance.

    Returns (unique_vertices, index_of_each_input_point).
    """
    corners = np.asarray(corners, dtype=np.float64)
    if len(corners) == 0:
        return np.zeros((0, 3)), np.zeros(0, dtype=np.int64)
    keys = np.floor(corners / tol + 0.5).astype(np.int64)
    _, first, inverse = np.unique(keys, axis=0, return_index=True, return_inverse=True)
    order = np.argsort(first, kind="stable")
    rank = np.empty(len(order), dtype=np.int64)
    rank[order] = np.arange(len(order))
    idx = rank[inverse.reshape(-1)]
    verts = corners[first[order]]
    pairs = cKDTree(verts).query_pairs(tol, output_type="ndarray")  # neighbours across grid cells
    if len(pairs):
        n = len(verts)
        graph = coo_matrix((np.ones(len(pairs)), (pairs[:, 0], pairs[:, 1])), shape=(n, n))
        n_comp, comp = connected_components(graph, directed=False)
        first_of = np.full(n_comp, n, dtype=np.int64)
        np.minimum.at(first_of, comp, np.arange(n))
        order = np.argsort(first_of, kind="stable")
        rank = np.empty(n_comp, dtype=np.int64)
        rank[order] = np.arange(n_comp)
        idx = rank[comp][idx]
        verts = verts[first_of[order]]
    return verts, idx


def read_stl(path: str | Path, *, merge_tol: float = STL_MERGE_TOL_MM) -> tuple[np.ndarray, np.ndarray, dict[str, Any]]:
    """Vertices, faces and read info of a binary or ASCII STL, with duplicate corners merged."""
    corners, encoding = _stl_corners(Path(path).read_bytes(), path)
    verts, idx = merge_corners(corners, merge_tol)
    faces = idx.reshape(-1, 3)
    keep = (faces[:, 0] != faces[:, 1]) & (faces[:, 1] != faces[:, 2]) & (faces[:, 0] != faces[:, 2])
    info = {"stl_encoding": encoding, "stl_facets": int(len(faces)), "stl_corners": int(len(corners)),
            "merged_vertices": int(len(verts)), "degenerate_facets_dropped": int((~keep).sum()),
            "merge_tol_mm": merge_tol}
    return verts, faces[keep], info


def stl_vertex_order(faces: np.ndarray) -> np.ndarray:
    """Original vertex indices in the order an STL export of ``faces`` numbers them on reading.

    ``labels_for_stl = labels[stl_vertex_order(faces)]``. Valid when no two vertices of the
    indexed mesh coincide within the merge tolerance; unreferenced vertices do not exist in STL.
    """
    flat = np.asarray(faces, dtype=np.int64).ravel()
    uniq, first = np.unique(flat, return_index=True)
    return uniq[np.argsort(first, kind="stable")]


def write_stl(path: str | Path, vertices: np.ndarray, faces: np.ndarray, *, binary: bool = True,
              name: str = "photoanalysis") -> None:
    """Write a triangle mesh as binary or ASCII STL (facet order = face order)."""
    v = np.asarray(vertices, dtype=np.float64)
    f = np.asarray(faces, dtype=np.int64)
    tri = v[f]
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    length = np.linalg.norm(n, axis=1, keepdims=True)
    n = np.divide(n, length, out=np.zeros_like(n), where=length > 0)
    if binary:
        rec = np.zeros(len(f), dtype=_STL_RECORD)
        rec["normal"], rec["corners"] = n, tri
        header = f"binary STL {name}".encode("ascii", "replace")[:80].ljust(80, b" ")
        Path(path).write_bytes(header + struct.pack("<I", len(f)) + rec.tobytes())
        return
    fmt = ("facet normal %.9g %.9g %.9g\n outer loop\n  vertex %.17g %.17g %.17g\n"
           "  vertex %.17g %.17g %.17g\n  vertex %.17g %.17g %.17g\n endloop\nendfacet")
    with open(path, "w", encoding="ascii", newline="\n") as fh:
        fh.write(f"solid {name}\n")
        if len(f):
            np.savetxt(fh, np.hstack([n, tri.reshape(-1, 9)]), fmt=fmt)
        fh.write(f"endsolid {name}\n")


# --- PLY ------------------------------------------------------------------------------------
_PLY_TYPES = {"char": "i1", "int8": "i1", "uchar": "u1", "uint8": "u1", "short": "i2", "int16": "i2",
              "ushort": "u2", "uint16": "u2", "int": "i4", "int32": "i4", "uint": "u4", "uint32": "u4",
              "float": "f4", "float32": "f4", "double": "f8", "float64": "f8"}
_PLY_FORMATS = {"ascii": None, "binary_little_endian": "<", "binary_big_endian": ">"}
_FACE_LISTS = ("vertex_indices", "vertex_index")


def _ply_header(raw: bytes, path) -> tuple[str, list[dict[str, Any]], int]:
    """The format, the elements ``[{name, count, props: [(name, type | ("list", count type, item type))]}]`` and the
    offset of the body."""
    end = raw.find(b"end_header")
    if not raw.startswith(b"ply") or end < 0:
        raise ValueError(f"{path}: not a PLY file (no 'ply' magic or no 'end_header')")
    nl = raw.find(b"\n", end)
    body = nl + 1 if nl >= 0 else len(raw)
    fmt, elements = None, []
    try:
        for line in raw[:end].decode("ascii", "replace").splitlines()[1:]:
            t = line.split()
            if not t or t[0] in ("comment", "obj_info"):
                continue
            if t[0] == "format":
                fmt = t[1]
            elif t[0] == "element":
                elements.append({"name": t[1], "count": int(t[2]), "props": []})
            elif t[0] == "property":
                if t[1] == "list":
                    elements[-1]["props"].append((t[4], ("list", _PLY_TYPES[t[2]], _PLY_TYPES[t[3]])))
                else:
                    elements[-1]["props"].append((t[2], _PLY_TYPES[t[1]]))
    except (IndexError, KeyError, ValueError) as exc:
        raise ValueError(f"{path}: unreadable PLY header ({exc!r})") from None
    if fmt not in _PLY_FORMATS:
        raise ValueError(f"{path}: unsupported PLY format {fmt!r}")
    return fmt, elements, body


def _ply_binary_element(raw: bytes, off: int, el: dict[str, Any], e: str) -> tuple[dict[str, Any], int]:
    props = el["props"]
    lists = [i for i, (_, t) in enumerate(props) if isinstance(t, tuple)]
    if not lists:
        dt = np.dtype([(n, e + t) for n, t in props])
        arr = np.frombuffer(raw, dtype=dt, count=el["count"], offset=off)
        return {n: arr[n] for n, _ in props}, off + dt.itemsize * el["count"]
    if el["count"] == 0:
        return {n: (np.zeros((0, 0), dtype=np.int64) if isinstance(t, tuple) else np.zeros(0)) for n, t in props}, off
    # fast path: every list of the element has the length of the first record's (triangles, as dental-seg writes)
    sizes, pos = {}, off
    for i, (n, t) in enumerate(props):
        if isinstance(t, tuple):
            c = int(np.frombuffer(raw, dtype=e + t[1], count=1, offset=pos)[0])
            sizes[i] = c
            pos += np.dtype(t[1]).itemsize + c * np.dtype(t[2]).itemsize
        else:
            pos += np.dtype(t).itemsize
    fields = []
    for i, (n, t) in enumerate(props):
        if isinstance(t, tuple):
            fields += [(f"__n_{n}", e + t[1]), (n, e + t[2], (sizes[i],))]
        else:
            fields.append((n, e + t))
    dt = np.dtype(fields)
    if off + dt.itemsize * el["count"] <= len(raw):
        arr = np.frombuffer(raw, dtype=dt, count=el["count"], offset=off)
        if all((arr[f"__n_{props[i][0]}"] == sizes[i]).all() for i in lists):
            return {n: arr[n] for n, _ in props}, off + dt.itemsize * el["count"]
    out: dict[str, list] = {n: [] for n, _ in props}                       # slow path: lists of mixed lengths
    for _ in range(el["count"]):
        for n, t in props:
            if isinstance(t, tuple):
                c = int(np.frombuffer(raw, dtype=e + t[1], count=1, offset=off)[0])
                off += np.dtype(t[1]).itemsize
                out[n].append(np.frombuffer(raw, dtype=e + t[2], count=c, offset=off))
                off += c * np.dtype(t[2]).itemsize
            else:
                out[n].append(np.frombuffer(raw, dtype=e + t, count=1, offset=off)[0])
                off += np.dtype(t).itemsize
    return {n: (v if isinstance(t, tuple) else np.asarray(v)) for (n, t), v in zip(props, out.values())}, off


def read_ply(path: str | Path) -> tuple[np.ndarray, np.ndarray, dict[str, np.ndarray]]:
    """Vertices (N, 3) float64, fan-triangulated faces (M, 3) int64 and the other vertex properties
    (``{name: (N,) array}``, e.g. dental-seg's ``label`` and ``code``) of an ASCII or binary PLY file."""
    raw = Path(path).read_bytes()
    fmt, elements, off = _ply_header(raw, path)
    data: dict[str, dict[str, Any]] = {}
    try:
        if fmt == "ascii":
            tokens = raw[off:].split()
            k = 0
            for el in elements:
                cols: dict[str, list] = {n: [] for n, _ in el["props"]}
                for _ in range(el["count"]):
                    for n, t in el["props"]:
                        if isinstance(t, tuple):
                            c = int(tokens[k])
                            cols[n].append(np.array(tokens[k + 1:k + 1 + c], dtype=np.float64).astype(np.int64))
                            k += 1 + c
                        else:
                            cols[n].append(float(tokens[k]) if t[0] == "f" else int(tokens[k]))
                            k += 1
                data[el["name"]] = {n: (v if isinstance(t, tuple) else
                                        np.asarray(v, dtype=np.float64 if t[0] == "f" else np.int64))
                                    for (n, t), v in zip(el["props"], cols.values())}
        else:
            e = _PLY_FORMATS[fmt]
            for el in elements:
                data[el["name"]], off = _ply_binary_element(raw, off, el, e)
    except (IndexError, ValueError, TypeError) as exc:
        raise ValueError(f"{path}: the PLY body does not match its header ({exc!r})") from None
    vertex = data.get("vertex")
    if vertex is None or not all(c in vertex for c in "xyz"):
        raise ValueError(f"{path}: a PLY mesh needs a 'vertex' element with x, y, z")
    verts = np.stack([np.asarray(vertex[c], dtype=np.float64) for c in "xyz"], axis=1)
    face = data.get("face", {})
    name = next((n for n in _FACE_LISTS if n in face), None)
    tri: list[np.ndarray] = []
    if name is not None:
        polys = face[name]
        if isinstance(polys, np.ndarray) and polys.ndim == 2 and polys.shape[1] == 3:
            tri = [np.asarray(polys, dtype=np.int64)]
        else:
            for poly in polys:
                poly = np.asarray(poly, dtype=np.int64)
                if len(poly) < 3:
                    raise ValueError(f"{path}: a PLY face needs at least 3 vertices")
                tri.append(np.stack([np.full(len(poly) - 2, poly[0]), poly[1:-1], poly[2:]], axis=1))
    faces = np.concatenate(tri) if tri else np.zeros((0, 3), dtype=np.int64)
    if faces.size and (faces.min() < 0 or faces.max() >= len(verts)):
        raise ValueError(f"{path}: a PLY face references a vertex that is not defined")
    props = {n: np.asarray(v) for n, v in vertex.items() if n not in ("x", "y", "z")}
    return verts, faces, props


# --- labels + mesh --------------------------------------------------------------------------
def _read_labels_json(path: Path) -> dict[str, Any]:
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"{path}: labels file is not valid JSON ({exc})") from exc
    if not isinstance(doc, dict):
        raise ValueError(f"{path}: labels file must be a JSON object")
    if not isinstance(doc.get("labels"), list):
        raise ValueError(f"{path}: 'labels' must be a list with one integer per vertex")
    jaw = doc.get("jaw")
    if not isinstance(jaw, str) or jaw.strip().lower() not in JAWS:
        raise ValueError(f"{path}: 'jaw' must be 'upper' or 'lower', got {jaw!r}")
    if "instances" in doc and not isinstance(doc["instances"], list):
        raise ValueError(f"{path}: 'instances' must be a list with one integer per vertex")
    return doc


def load_jaw(mesh_path: str | Path, labels_path: str | Path) -> JawMesh:
    """Load one jaw of the upstream segmentation output: a Teeth3DS-style labels file ("teeth3ds_v1", also
    dental-seg's v1 export ``<scan_id>.v1.json``) or dental-seg's 2.0 document (``photoanalysis.stl.seg2``).

    The mesh format follows the file suffix (.obj, .stl, .ply). For STL the labels must follow the
    merged-vertex order (module docstring). Raises ValueError on any inconsistency; a dental-seg document that
    dental-seg itself refused or deferred raises ``seg2.ScanNotUsable``.
    """
    mesh_path, labels_path = Path(mesh_path), Path(labels_path)
    try:
        head = json.loads(labels_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError):
        head = None
    if isinstance(head, dict) and str(head.get("schema", "")).startswith("dental-seg/"):
        from .seg2 import load_seg2_jaw

        return load_seg2_jaw(labels_path, mesh_path)
    doc = _read_labels_json(labels_path)
    jaw = doc["jaw"].strip().lower()
    suffix = mesh_path.suffix.lower()
    info: dict[str, Any] = {}
    if suffix == ".obj":
        verts, faces = read_obj(mesh_path)
        hint = ""
    elif suffix == ".stl":
        verts, faces, info = read_stl(mesh_path)
        hint = (f" (STL: {info['stl_corners']} facet corners were merged into {info['merged_vertices']} "
                f"vertices; labels must follow the merged-vertex order of first appearance)")
    elif suffix == ".ply":
        verts, faces, _ = read_ply(mesh_path)
        hint = ""
    else:
        raise ValueError(f"{mesh_path}: unsupported mesh format {suffix!r} (expected .obj, .stl or .ply)")
    labels = validate_labels(doc["labels"], jaw, n_vertices=len(verts), source=str(labels_path), hint=hint)
    if "instances" in doc:
        instances = _as_int_array(doc["instances"], "instances", str(labels_path))
        if instances.size != len(verts):
            raise ValueError(f"{labels_path}: {instances.size} instance ids for {len(verts)} mesh vertices{hint}")
        info["instances"] = "file"
    else:
        instances = derive_instances(labels)
        info["instances"] = "derived_from_labels"
    source = {"format": FORMAT_ID, "mesh": str(mesh_path), "labels": str(labels_path),
              "mesh_format": suffix[1:], **info}
    id_patient = doc.get("id_patient")
    return JawMesh(verts, faces, labels, instances, jaw,
                   None if id_patient is None else str(id_patient), source)
