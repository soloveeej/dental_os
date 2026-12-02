"""Reading a scan's geometry from STL, OBJ or PLY, and the package's own PLY.

Only vertices and triangles are read. A comment, an object or group name, a material or texture reference, a colour,
a normal, a texture coordinate and an STL header are parsed over and dropped, so nothing of them can reach an output
(decision Д-89 of the platform). The type is told from the bytes, never from a name. A polygon is split into a fan of
triangles; an STL's triangle soup is welded by exact equality of coordinates. Nothing else changes the surface: no
vertex is moved, merged by distance or removed.

The package's own surface file is a PLY with one exact header - binary little-endian, double coordinates, 32-bit
indices, no comment line - so that a reader can tell it from any other PLY by its first bytes and its size.
"""
from __future__ import annotations

import re
import struct

import numpy as np


class MeshError(ValueError):
    """A file the package does not read; `code` says why."""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code, self.detail = code, detail


_PLY_TYPES = {"char": "i1", "int8": "i1", "uchar": "u1", "uint8": "u1", "short": "i2", "int16": "i2",
              "ushort": "u2", "uint16": "u2", "int": "i4", "int32": "i4", "uint": "u4", "uint32": "u4",
              "float": "f4", "float32": "f4", "double": "f8", "float64": "f8"}
_OBJ_WORDS = {b"v", b"vn", b"vt", b"vp", b"f", b"l", b"o", b"g", b"s", b"mtllib", b"usemtl"}
OWN_HEADER = re.compile(rb"ply\nformat binary_little_endian 1\.0\nelement vertex ([1-9][0-9]{0,9})\n"
                        rb"property double x\nproperty double y\nproperty double z\n"
                        rb"element face ([1-9][0-9]{0,9})\nproperty list uchar int vertex_indices\nend_header\n")
_FACE = np.dtype([("n", "u1"), ("v", "<i4", (3,))])


def file_type(raw: bytes) -> str:
    """`ply`, `stl`, `obj` or `unknown`, from the bytes alone."""
    head = raw[:65536]
    if head[:4] in (b"ply\n", b"ply\r"):
        return "ply"
    if len(raw) >= 84 and len(raw) == 84 + 50 * struct.unpack("<I", raw[80:84])[0]:
        return "stl"
    stripped = head.lstrip()
    if stripped[:5].lower() == b"solid" and b"facet" in head:
        return "stl"
    try:
        text = head.decode("utf-8")
    except UnicodeDecodeError:
        text = head[:head.rfind(b"\n") + 1].decode("utf-8", errors="replace")
    lines = text.splitlines()
    if len(head) < len(raw) and lines:
        lines = lines[:-1]                          # the last line of the part read may be cut
    words = [ln.split(maxsplit=1)[0] for ln in lines if ln.strip()]
    # an OBJ: every line of its first part starts with a word of the format, a vertex among them, and the file has
    # a face line somewhere (a large export holds its faces after all its vertices)
    if "v" in words and all(w.encode() in _OBJ_WORDS or w.startswith("#") for w in words) \
            and ("f" in words or b"\nf " in raw or b"\nf\t" in raw):
        return "obj"
    return "unknown"


# --------------------------------------------------------------------------------------------------------------- PLY
def _ply_header(raw: bytes):
    end = raw.find(b"end_header")
    if end < 0:
        raise MeshError("ply_header")
    nl = raw.find(b"\n", end)
    if nl < 0:
        raise MeshError("ply_header")
    lines = raw[:end].decode("ascii", errors="replace").splitlines()
    if not lines or lines[0].strip() != "ply":
        raise MeshError("ply_header")
    fmt, elements = None, []
    for ln in lines[1:]:
        w = ln.split()
        if not w or w[0] in ("comment", "obj_info"):
            continue                                  # never kept
        if w[0] == "format" and len(w) == 3:
            fmt = w[1]
        elif w[0] == "element" and len(w) == 3 and w[2].isdigit():
            elements.append({"name": w[1], "count": int(w[2]), "props": []})
        elif w[0] == "property" and elements:
            if len(w) == 5 and w[1] == "list" and w[2] in _PLY_TYPES and w[3] in _PLY_TYPES:
                elements[-1]["props"].append(("list", _PLY_TYPES[w[2]], _PLY_TYPES[w[3]], w[4]))
            elif len(w) == 3 and w[1] in _PLY_TYPES:
                elements[-1]["props"].append(("scalar", _PLY_TYPES[w[1]], None, w[2]))
            else:
                raise MeshError("ply_header", "property")
        else:
            raise MeshError("ply_header", "line")
    if fmt not in ("ascii", "binary_little_endian", "binary_big_endian"):
        raise MeshError("ply_header", "format")
    return fmt, elements, nl + 1


def _ply_binary_rows(raw: bytes, offset: int, el: dict, order: str):
    """The rows of one element of a binary PLY: (columns of its scalar properties, its lists' values, new offset)."""
    n, props = el["count"], el["props"]
    if not any(p[0] == "list" for p in props):
        dt = np.dtype([(f"p{i}", order + p[1]) for i, p in enumerate(props)])
        if offset + n * dt.itemsize > len(raw):
            raise MeshError("ply_truncated")
        rows = np.frombuffer(raw, dt, n, offset)
        return {p[3]: rows[f"p{i}"] for i, p in enumerate(props)}, {}, offset + n * dt.itemsize
    if n == 0:
        return {}, {}, offset
    # every row of the same length as the first (the usual case: all triangles): one structured read, then checked
    counts, at = [], offset
    for p in props:
        if p[0] == "scalar":
            at += np.dtype(p[1]).itemsize
        else:
            size = np.dtype(p[1]).itemsize
            if at + size > len(raw):
                raise MeshError("ply_truncated")
            c = int(np.frombuffer(raw, order + p[1], 1, at)[0])
            counts.append(c)
            at += size + c * np.dtype(p[2]).itemsize
    fields, k = [], 0
    for i, p in enumerate(props):
        if p[0] == "scalar":
            fields.append((f"p{i}", order + p[1]))
        else:
            fields.append((f"c{i}", order + p[1]))
            fields.append((f"p{i}", order + p[2], (counts[k],)))
            k += 1
    dt = np.dtype(fields)
    if offset + n * dt.itemsize <= len(raw):
        rows = np.frombuffer(raw, dt, n, offset)
        k, uniform = 0, True
        for i, p in enumerate(props):
            if p[0] == "list":
                uniform = uniform and bool(np.all(rows[f"c{i}"] == counts[k]))
                k += 1
        if uniform:
            return ({p[3]: rows[f"p{i}"] for i, p in enumerate(props) if p[0] == "scalar"},
                    {p[3]: rows[f"p{i}"] for i, p in enumerate(props) if p[0] == "list"}, offset + n * dt.itemsize)
    lists = {p[3]: [] for p in props if p[0] == "list"}      # rows of different lengths: one by one
    at = offset
    for _ in range(n):
        for p in props:
            size = np.dtype(p[1]).itemsize
            if at + size > len(raw):
                raise MeshError("ply_truncated")
            if p[0] == "scalar":
                at += size
                continue
            c = int(np.frombuffer(raw, order + p[1], 1, at)[0])
            at += size
            width = np.dtype(p[2]).itemsize
            if at + c * width > len(raw):
                raise MeshError("ply_truncated")
            lists[p[3]].append(np.frombuffer(raw, order + p[2], c, at))
            at += c * width
    return {}, lists, at


def _read_ply(raw: bytes):
    fmt, elements, offset = _ply_header(raw)
    names = [e["name"] for e in elements]
    if "vertex" not in names or "face" not in names:
        raise MeshError("ply_elements")
    V = F = None
    if fmt == "ascii":
        lines = raw[offset:].splitlines()
        at = 0
        for el in elements:
            rows = lines[at:at + el["count"]]
            if len(rows) < el["count"]:
                raise MeshError("ply_truncated")
            at += el["count"]
            if el["name"] == "vertex":
                V = _ascii_vertices(rows, el)
            elif el["name"] == "face":
                F = _polygons(_ascii_faces(rows, el))
    else:
        order = "<" if fmt == "binary_little_endian" else ">"
        for el in elements:
            cols, lists, offset = _ply_binary_rows(raw, offset, el, order)
            if el["name"] == "vertex":
                if not all(k in cols for k in "xyz"):
                    raise MeshError("ply_elements", "vertex")
                V = np.stack([cols[k].astype(np.float64) for k in "xyz"], axis=1)
            elif el["name"] == "face":
                name = next((k for k in ("vertex_indices", "vertex_index") if k in lists), None)
                if name is None:
                    raise MeshError("ply_elements", "face")
                F = _polygons(lists[name])
    if V is None or F is None:
        raise MeshError("ply_elements")
    return V, F


def _ascii_vertices(rows, el):
    idx = {p[3]: i for i, p in enumerate(el["props"]) if p[0] == "scalar"}
    if any(p[0] == "list" for p in el["props"]) or not all(k in idx for k in "xyz"):
        raise MeshError("ply_elements", "vertex")
    try:
        table = np.array([r.split() for r in rows], dtype=np.float64) if rows else np.zeros((0, len(idx)))
    except ValueError:
        raise MeshError("ply_numbers") from None
    if table.ndim != 2 or table.shape[1] < len(el["props"]):
        raise MeshError("ply_numbers")
    return table[:, [idx["x"], idx["y"], idx["z"]]]


def _ascii_faces(rows, el):
    out = []
    for r in rows:
        w, at, found = r.split(), 0, None
        try:
            for p in el["props"]:
                if p[0] == "scalar":
                    at += 1
                    continue
                c = int(w[at])
                vals = w[at + 1:at + 1 + c]
                if len(vals) != c:
                    raise ValueError
                if p[3] in ("vertex_indices", "vertex_index"):
                    found = np.array(vals, dtype=np.int64)
                at += 1 + c
        except (ValueError, IndexError, OverflowError):     # an index too long for any mesh is no number of one
            raise MeshError("ply_numbers") from None
        if found is None:
            raise MeshError("ply_elements", "face")
        out.append(found)
    return out


def _polygons(polys) -> np.ndarray:
    """Triangles of polygons: a fan from each polygon's first vertex; a polygon of fewer than three is dropped."""
    if isinstance(polys, np.ndarray) and polys.ndim == 2:
        k = polys.shape[1]
        if k < 3:
            return np.zeros((0, 3), dtype=np.int64)
        p = polys.astype(np.int64)
        return np.concatenate([p[:, [0, i, i + 1]] for i in range(1, k - 1)], axis=1).reshape(-1, 3)
    out = [np.stack([np.full(len(p) - 2, p[0]), p[1:-1], p[2:]], axis=1) for p in polys if len(p) >= 3]
    return np.concatenate(out).astype(np.int64) if out else np.zeros((0, 3), dtype=np.int64)


# --------------------------------------------------------------------------------------------------------------- OBJ
def _read_obj(raw: bytes):
    verts, polys = [], []
    for ln in raw.replace(b"\\\n", b" ").replace(b"\\\r\n", b" ").splitlines():
        w = ln.split()
        if not w:
            continue
        if w[0] == b"v":
            try:
                verts.append((float(w[1]), float(w[2]), float(w[3])))
            except (ValueError, IndexError):
                raise MeshError("obj_numbers") from None
        elif w[0] == b"f":
            try:
                idx = [int(t.split(b"/", 1)[0]) for t in w[1:]]
            except ValueError:
                raise MeshError("obj_numbers") from None
            if 0 in idx:
                raise MeshError("obj_numbers", "index 0")
            n = len(verts)                         # a negative index counts back from the vertices read so far
            try:
                polys.append(np.array([i - 1 if i > 0 else n + i for i in idx], dtype=np.int64))
            except OverflowError:                  # an index too long for any mesh is no number of one
                raise MeshError("obj_numbers") from None
        # every other line - names, materials, normals, texture coordinates, comments - is dropped
    return np.array(verts, dtype=np.float64).reshape(-1, 3), _polygons(polys)


# --------------------------------------------------------------------------------------------------------------- STL
_STL = np.dtype([("normal", "<f4", (3,)), ("v", "<f4", (3, 3)), ("attr", "<u2")])
_STL_VERTEX = re.compile(rb"vertex\s+(\S+)\s+(\S+)\s+(\S+)")


def _weld(P: np.ndarray):
    """The triangles of a soup of points (three per triangle): points with exactly equal coordinates are one."""
    V, inverse = np.unique(P, axis=0, return_inverse=True)
    return V.astype(np.float64), np.asarray(inverse).reshape(-1, 3).astype(np.int64)


def _read_stl(raw: bytes):
    if len(raw) >= 84 and len(raw) == 84 + 50 * struct.unpack("<I", raw[80:84])[0]:
        tris = np.frombuffer(raw, _STL, struct.unpack("<I", raw[80:84])[0], 84)     # the 80-byte header is not read
        return _weld(tris["v"].reshape(-1, 3))
    try:
        P = np.array(_STL_VERTEX.findall(raw), dtype=np.float64)
    except ValueError:
        raise MeshError("stl_numbers") from None
    if len(P) == 0 or len(P) % 3:
        raise MeshError("stl_numbers")
    return _weld(P)


# ----------------------------------------------------------------------------------------------------------- reading
def read(raw: bytes, max_vertices: int | None = None, max_triangles: int | None = None):
    """(vertices float64 n×3, triangles int64 m×3, the file's type) of an STL, OBJ or PLY. Refused: a type the
    package does not know, a file its header does not describe, a coordinate that is not a finite number, an index
    out of range, no triangle at all, more than the given limits."""
    kind = file_type(raw)
    if kind == "unknown":
        raise MeshError("type_unknown")
    V, F = {"ply": _read_ply, "obj": _read_obj, "stl": _read_stl}[kind](raw)
    if len(F) == 0 or len(V) == 0:
        raise MeshError("no_triangles")
    if (max_vertices is not None and len(V) > max_vertices) or (max_triangles is not None and len(F) > max_triangles):
        raise MeshError("too_large")
    if not np.all(np.isfinite(V)) or not squares_finite(V):
        raise MeshError("not_finite")
    if F.min() < 0 or F.max() >= len(V):
        raise MeshError("index_out_of_range")
    return np.ascontiguousarray(V, dtype=np.float64), np.ascontiguousarray(F, dtype=np.int64), kind


def squares_finite(points) -> bool:
    """Can these coordinates be squared and summed at all? A number written in a file may be finite and still too
    large for any length, area or fit to be computed of it: such a file is refused as one whose numbers are not
    finite, before a computation overflows (and a library warns with the path of its source). Four times the sum of
    the squares: the squared distance of two points is at most that."""
    with np.errstate(over="ignore", invalid="ignore"):
        return bool(np.isfinite(4.0 * (np.asarray(points, dtype=np.float64) ** 2).sum()))


# ------------------------------------------------------------------------------------------------------ the own file
def write_own(V: np.ndarray, F: np.ndarray) -> bytes:
    """The package's own PLY of a surface: its exact header, the vertices as doubles, the triangles as 32-bit
    indices. Nothing else is in the file."""
    V = np.asarray(V, dtype=np.float64)
    F = np.asarray(F, dtype=np.int64)
    if V.ndim != 2 or V.shape[1] != 3 or F.ndim != 2 or F.shape[1] != 3 or len(V) == 0 or len(F) == 0:
        raise MeshError("no_triangles")
    if len(V) >= 2 ** 31 or not np.all(np.isfinite(V)) or F.min() < 0 or F.max() >= len(V):
        raise MeshError("index_out_of_range")
    header = (f"ply\nformat binary_little_endian 1.0\nelement vertex {len(V)}\nproperty double x\nproperty double y\n"
              f"property double z\nelement face {len(F)}\nproperty list uchar int vertex_indices\nend_header\n")
    faces = np.empty(len(F), dtype=_FACE)
    faces["n"] = 3
    faces["v"] = F
    return header.encode("ascii") + V.astype("<f8").tobytes() + faces.tobytes()


def own_counts(raw: bytes) -> tuple[int, int] | None:
    """(vertices, triangles) when `raw` is the package's own PLY - its exact header and exactly the size the header
    says - else None."""
    m = OWN_HEADER.match(raw[:512])
    if m is None:
        return None
    n, k = int(m.group(1)), int(m.group(2))
    return (n, k) if len(raw) == m.end() + 24 * n + _FACE.itemsize * k else None


def read_own(raw: bytes):
    """(vertices, triangles) of the package's own PLY; anything else is refused (`not_own_surface`)."""
    counts = own_counts(raw)
    if counts is None:
        raise MeshError("not_own_surface")
    n, k = counts
    start = OWN_HEADER.match(raw[:512]).end()
    V = np.frombuffer(raw, "<f8", 3 * n, start).reshape(n, 3).astype(np.float64)
    faces = np.frombuffer(raw, _FACE, k, start + 24 * n)
    F = faces["v"].astype(np.int64)
    if not np.all(faces["n"] == 3) or not np.all(np.isfinite(V)) or F.min() < 0 or F.max() >= n:
        raise MeshError("not_own_surface")
    return V, F
