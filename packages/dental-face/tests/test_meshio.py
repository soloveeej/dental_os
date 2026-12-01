"""Reading STL, OBJ and PLY by content, geometry only; the package's own PLY."""
import struct

import numpy as np
import pytest

from dentalface import meshio, synthetic

V = np.array([[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0], [0.5, 0.5, 1]], dtype=np.float64)
F = np.array([[0, 1, 4], [1, 2, 4], [2, 3, 4], [3, 0, 4]], dtype=np.int64)


def soup(V_, F_):
    """The triangles as a sorted list of sorted corner coordinates: what two readings of one surface share."""
    return sorted(sorted(map(tuple, np.round(V_[f], 6).tolist())) for f in F_)


def ply(fmt, V_=V, F_=F, comment=True, extra=False):
    order = {"binary_little_endian": "<", "binary_big_endian": ">"}.get(fmt)
    head = ["ply", f"format {fmt} 1.0"] + (["comment made by SOMEONE-NAMED", "obj_info secret"] if comment else [])
    head += [f"element vertex {len(V_)}", "property float x", "property float y", "property float z"]
    head += ["property uchar red"] if extra else []
    head += [f"element face {len(F_)}", "property list uchar int vertex_indices"]
    head += ["property list uchar float texcoord"] if extra else []
    head += ["end_header"]
    raw = ("\n".join(head) + "\n").encode("ascii")
    if order is None:
        rows = [" ".join(f"{x:.9g}" for x in v) + (" 7" if extra else "") for v in V_.tolist()]
        rows += [f"{len(f)} " + " ".join(map(str, f)) + (" 2 0.5 0.5" if extra else "") for f in F_.tolist()]
        return raw + ("\n".join(rows) + "\n").encode("ascii")
    for v in V_.tolist():
        raw += struct.pack(order + "3f", *v) + (b"\x07" if extra else b"")
    for f in F_.tolist():
        raw += struct.pack(order + "B" + f"{len(f)}i", len(f), *f)
        raw += struct.pack(order + "B2f", 2, 0.5, 0.5) if extra else b""
    return raw


def obj(V_=V, F_=F):
    lines = ["# a comment naming SOMEONE-NAMED", "mtllib skin.mtl", "o SOMEONE-NAMED", "vt 0.5 0.5", "vn 0 0 1"]
    lines += [f"v {x} {y} {z}" for x, y, z in V_.tolist()] + ["usemtl skin", "s 1"]
    lines += ["f " + " ".join(f"{i + 1}/1/1" for i in f) for f in F_.tolist()]
    return ("\n".join(lines) + "\n").encode("utf-8")


def stl_ascii(V_=V, F_=F):
    out = ["solid SOMEONE-NAMED"]
    for f in F_.tolist():
        out += ["facet normal 0 0 0", "outer loop"] + [f"vertex {V_[i][0]} {V_[i][1]} {V_[i][2]}" for i in f]
        out += ["endloop", "endfacet"]
    return ("\n".join(out + ["endsolid"]) + "\n").encode("ascii")


@pytest.mark.parametrize("raw,kind", [
    (ply("ascii"), "ply"), (ply("binary_little_endian"), "ply"), (ply("binary_big_endian"), "ply"),
    (ply("ascii", extra=True), "ply"), (ply("binary_little_endian", extra=True), "ply"),
    (obj(), "obj"), (stl_ascii(), "stl"), (synthetic._stl(V, F), "stl")])
def test_every_format_reads_the_same_surface(raw, kind):
    assert meshio.file_type(raw) == kind
    V2, F2, k = meshio.read(raw)
    assert k == kind and soup(V2, F2) == soup(V, F)


def test_a_polygon_becomes_a_fan_and_obj_indices_may_count_back():
    quad = ("v 0 0 0\nv 1 0 0\nv 1 1 0\nv 0 1 0\nf 1 2 3 4\n").encode()
    V2, F2, _ = meshio.read(quad)
    assert F2.tolist() == [[0, 1, 2], [0, 2, 3]]
    back = ("v 0 0 0\nv 1 0 0\nv 1 1 0\nf -3 -2 -1\n").encode()
    assert meshio.read(back)[1].tolist() == [[0, 1, 2]]


def test_a_ply_whose_faces_differ_in_length_is_read_row_by_row():
    polys = [[0, 1, 4], [1, 2, 3, 4]]
    for fmt in ("ascii", "binary_little_endian", "binary_big_endian"):
        _, F2, _ = meshio.read(ply(fmt, F_=np.array(polys, dtype=object)))
        assert F2.tolist() == [[0, 1, 4], [1, 2, 3], [1, 3, 4]]


def test_a_large_obj_whose_faces_come_after_its_first_part_is_still_an_obj():
    n = 4000
    grid = np.stack([np.arange(n), np.zeros(n), np.zeros(n)], axis=1).astype(float)
    raw = ("".join(f"v {x:.6f} {y:.6f} {z:.6f}\n" for x, y, z in grid.tolist()) + "f 1 2 3\n").encode()
    assert len(raw) > 65536 and meshio.file_type(raw) == "obj"


@pytest.mark.parametrize("raw,code", [
    (b"not a mesh at all\n", "type_unknown"),
    (b"v 0 0 0\nv 1 0 0\nv nan 1 0\nf 1 2 3\n", "not_finite"),
    (b"v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 9\n", "index_out_of_range"),
    (b"v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2\n", "no_triangles"),
    (b"v 0 0 0\nv 1 0 0\nv 0 1 0\nf 0 1 2\n", "obj_numbers"),
    (ply("binary_little_endian")[:-5], "ply_truncated"),
    (b"ply\nformat ascii 1.0\nelement vertex 1\nproperty float x\nend_header\n0\n", "ply_elements"),
])
def test_what_is_not_a_surface_is_refused(raw, code):
    with pytest.raises(meshio.MeshError) as e:
        meshio.read(raw)
    assert e.value.code == code


def test_a_surface_above_the_limits_is_refused():
    with pytest.raises(meshio.MeshError) as e:
        meshio.read(obj(), max_vertices=4)
    assert e.value.code == "too_large"
    with pytest.raises(meshio.MeshError):
        meshio.read(obj(), max_triangles=3)


def test_the_own_file_has_one_exact_header_and_nothing_but_geometry():
    for raw in (obj(), ply("ascii"), stl_ascii()):
        V2, F2, _ = meshio.read(raw)
        own = meshio.write_own(V2, F2)
        assert own.startswith(b"ply\nformat binary_little_endian 1.0\nelement vertex ")
        assert b"SOMEONE" not in own and b"comment" not in own and b"skin" not in own
        assert meshio.own_counts(own) == (len(V2), len(F2))
        V3, F3 = meshio.read_own(own)
        assert np.array_equal(V3, V2) and np.array_equal(F3, F2)
        assert meshio.write_own(V3, F3) == own


@pytest.mark.parametrize("change", ["comment", "float", "longer", "shorter", "count"])
def test_another_ply_is_not_the_own_file(change):
    own = meshio.write_own(V, F)
    other = {"comment": own.replace(b"ply\n", b"ply\ncomment x\n", 1),
             "float": ply("binary_little_endian", comment=False),
             "longer": own + b"\x00", "shorter": own[:-1],
             "count": own.replace(b"element vertex 5", b"element vertex 6")}[change]
    assert meshio.own_counts(other) is None
    with pytest.raises(meshio.MeshError) as e:
        meshio.read_own(other)
    assert e.value.code == "not_own_surface"


def test_the_own_file_of_a_face_count_that_is_not_three_or_an_index_out_of_range_is_refused():
    own = bytearray(meshio.write_own(V, F))
    start = len(own) - 13 * len(F)
    own[start] = 4                                            # a face that says it has four corners
    with pytest.raises(meshio.MeshError):
        meshio.read_own(bytes(own))
    own = bytearray(meshio.write_own(V, F))
    own[start + 1:start + 5] = struct.pack("<i", 99)
    with pytest.raises(meshio.MeshError):
        meshio.read_own(bytes(own))
