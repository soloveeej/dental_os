"""Reading teeth3ds_v1 jaws: OBJ and STL (binary, ASCII) round trips and label validation."""
import json
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_stl_synthetic import MIRROR_X, build_jaw, signed_volume  # noqa: E402

from photoanalysis.stl import JawMesh, load_jaw, stl_vertex_order, write_obj, write_stl  # noqa: E402
from photoanalysis.stl.io import merge_corners, read_obj  # noqa: E402


def write_labels(path, labels, jaw, instances=None, id_patient="SYNTH01", **extra):
    doc = {"id_patient": id_patient, "jaw": jaw, "labels": [int(v) for v in labels], **extra}
    if instances is not None:
        doc["instances"] = [int(v) for v in instances]
    path.write_text(json.dumps(doc), encoding="utf-8")
    return path


def test_obj_round_trip(tmp_path):
    up = build_jaw("upper")
    write_obj(tmp_path / "u.obj", up.vertices, up.faces, comment="synthetic")
    loaded = load_jaw(tmp_path / "u.obj", write_labels(tmp_path / "u.json", up.labels, "upper", up.instances))
    assert np.array_equal(loaded.vertices, up.vertices)
    assert np.array_equal(loaded.faces, up.faces)
    assert np.array_equal(loaded.labels, up.labels) and np.array_equal(loaded.instances, up.instances)
    assert loaded.jaw == "upper" and loaded.id_patient == "SYNTH01"
    assert loaded.source["format"] == "teeth3ds_v1" and loaded.source["instances"] == "file"
    assert loaded.vertices.dtype == np.float64 and loaded.faces.dtype == np.int64


def test_obj_polygons_slashes_and_negative_indices(tmp_path):
    text = """# exported by a scanner
o arch
v 0 0 0
v 1 0 0
v 1 1 0
  v 0 1 0 0.5 0.5 0.5
vt 0 0
vn 0 0 1
f 1/1/1 2/1/1 3/1/1 4/1/1
v 0 0 1
f -1//1 1//1 2//1
usemtl tooth
l 1 2
"""
    (tmp_path / "p.obj").write_text(text)
    v, f = read_obj(tmp_path / "p.obj")
    assert v.shape == (5, 3) and np.allclose(v[3], [0, 1, 0])
    assert f.tolist() == [[0, 1, 2], [0, 2, 3], [4, 0, 1]]
    jaw = load_jaw(tmp_path / "p.obj", write_labels(tmp_path / "p.json", [0, 11, 11, 21, 0], "upper"))
    assert jaw.present_teeth() == [11, 21]


@pytest.mark.parametrize("face", ["f 0 1 2", "f 1 2 9", "f 1 2"])
def test_obj_bad_faces_rejected(tmp_path, face):
    (tmp_path / "bad.obj").write_text(f"v 0 0 0\nv 1 0 0\nv 0 1 0\n{face}\n")
    with pytest.raises(ValueError):
        read_obj(tmp_path / "bad.obj")


@pytest.mark.parametrize("binary", [True, False], ids=["binary", "ascii"])
def test_stl_round_trip(tmp_path, binary):
    up = build_jaw("upper", gap=0.2)  # no coincident vertices between teeth
    order = stl_vertex_order(up.faces)
    write_stl(tmp_path / "u.stl", up.vertices, up.faces, binary=binary)
    loaded = load_jaw(tmp_path / "u.stl", write_labels(tmp_path / "u.json", up.labels[order], "upper"))
    assert loaded.n_vertices == up.n_vertices and loaded.source["stl_encoding"] == ("binary" if binary else "ascii")
    assert np.allclose(loaded.vertices, up.vertices[order], atol=1e-4 if binary else 1e-12)
    rank = np.empty(len(order), dtype=np.int64)
    rank[order] = np.arange(len(order))
    assert np.array_equal(loaded.faces, rank[up.faces])
    assert np.array_equal(loaded.labels, up.labels[order])
    assert loaded.source["instances"] == "derived_from_labels" and loaded.source["degenerate_facets_dropped"] == 0


def test_binary_stl_whose_header_starts_with_solid(tmp_path):
    up = build_jaw("lower", gap=0.2)
    write_stl(tmp_path / "l.stl", up.vertices, up.faces)
    raw = bytearray((tmp_path / "l.stl").read_bytes())
    raw[:80] = b"solid exported-by-cad".ljust(80, b" ")
    (tmp_path / "l.stl").write_bytes(bytes(raw))
    loaded = load_jaw(tmp_path / "l.stl", write_labels(tmp_path / "l.json", up.labels[stl_vertex_order(up.faces)], "lower"))
    assert loaded.source["stl_encoding"] == "binary" and loaded.n_vertices == up.n_vertices


def test_stl_label_count_must_follow_merged_vertices(tmp_path):
    up = build_jaw("upper", gap=0.2)
    write_stl(tmp_path / "u.stl", up.vertices, up.faces)
    per_corner = np.repeat(0, 3 * len(up.faces))  # one label per facet corner is not accepted
    with pytest.raises(ValueError, match="merged-vertex order"):
        load_jaw(tmp_path / "u.stl", write_labels(tmp_path / "u.json", per_corner, "upper"))


def test_merge_tolerance_and_first_appearance_order():
    pts = np.array([[5.0, 0, 0], [0.0, 0, 0], [5.0 + 4e-7, 0, 0], [0.49999e-6, 1, 0], [0.50001e-6, 1, 0],
                    [0.0, 1e-4, 0]])
    verts, idx = merge_corners(pts, 1e-6)
    assert idx.tolist() == [0, 1, 0, 2, 2, 3]  # jitter and grid-cell straddling merge, 0.1 mm does not
    assert np.allclose(verts[0], [5, 0, 0]) and np.allclose(verts[3], [0, 1e-4, 0])


def test_label_count_mismatch(tmp_path):
    up = build_jaw("upper")
    write_obj(tmp_path / "u.obj", up.vertices, up.faces)
    with pytest.raises(ValueError, match=f"{up.n_vertices - 1} labels for {up.n_vertices} mesh vertices"):
        load_jaw(tmp_path / "u.obj", write_labels(tmp_path / "u.json", up.labels[:-1], "upper"))


@pytest.mark.parametrize("jaw, bad", [("upper", 36), ("lower", 11), ("upper", 19), ("upper", 98),
                                      ("upper", -1), ("lower", 56), ("upper", 255)])
def test_labels_must_be_fdi_of_the_jaw(tmp_path, jaw, bad):
    up = build_jaw(jaw)
    labels = up.labels.copy()
    labels[5] = bad
    write_obj(tmp_path / "j.obj", up.vertices, up.faces)
    with pytest.raises(ValueError, match=rf"\[{bad}\] are not valid for the {jaw} jaw"):
        load_jaw(tmp_path / "j.obj", write_labels(tmp_path / "j.json", labels, jaw))


def test_labels_file_structure(tmp_path):
    up = build_jaw("upper")
    write_obj(tmp_path / "u.obj", up.vertices, up.faces)
    labels = [int(v) for v in up.labels]
    cases = [{"labels": labels}, {"jaw": "maxilla", "labels": labels}, {"jaw": "upper"},
             {"jaw": "upper", "labels": labels[:-1] + [11.5]},
             {"jaw": "upper", "labels": labels, "instances": [0] * 3}]
    for doc in cases:
        (tmp_path / "u.json").write_text(json.dumps(doc))
        with pytest.raises(ValueError):
            load_jaw(tmp_path / "u.obj", tmp_path / "u.json")
    (tmp_path / "u.json").write_text("{not json")
    with pytest.raises(ValueError, match="not valid JSON"):
        load_jaw(tmp_path / "u.obj", tmp_path / "u.json")
    with pytest.raises(ValueError, match="unsupported mesh format"):
        load_jaw(tmp_path / "u.off", write_labels(tmp_path / "u.json", labels, "upper"))


def test_instances_derived_when_absent(tmp_path):
    up = build_jaw("upper")
    write_obj(tmp_path / "u.obj", up.vertices, up.faces)
    (tmp_path / "u.json").write_text(json.dumps({"jaw": "Upper", "labels": [int(v) for v in up.labels]}))
    jaw = load_jaw(tmp_path / "u.obj", tmp_path / "u.json")
    assert jaw.id_patient is None and jaw.jaw == "upper"
    assert np.all((jaw.instances == 0) == (jaw.labels == 0))
    assert len(np.unique(jaw.instances[jaw.labels != 0])) == len(jaw.present_teeth())


def test_jaw_mesh_helpers_and_immutability():
    up = build_jaw("upper", missing=(12,))
    assert 12 not in up.present_teeth() and not up.has_tooth(12) and up.has_tooth(11)
    assert up.tooth_vertices(12).shape == (0, 3) and up.tooth_centroid(12) is None
    assert np.array_equal(up.tooth_vertices(11), up.vertices[up.tooth_mask(11)])
    assert len(up.gingiva_vertices()) > 0
    with pytest.raises(ValueError):
        up.vertices[0, 0] = 1.0
    with pytest.raises(ValueError, match="jaw must be"):
        JawMesh(up.vertices, up.faces, up.labels, up.instances, "maxilla")
    with pytest.raises(ValueError, match="outside the vertex array"):
        JawMesh(up.vertices, up.faces + up.n_vertices, up.labels, up.instances, "upper")


def test_reflection_rewinds_faces():
    up = build_jaw("upper")
    mirrored = up.transformed(MIRROR_X)
    for f in (11, 26):
        idx = np.nonzero(mirrored.labels == f)[0]
        remap = np.full(up.n_vertices, -1)
        remap[idx] = np.arange(len(idx))
        faces = remap[mirrored.faces[np.isin(mirrored.faces, idx).all(axis=1)]]
        assert signed_volume(mirrored.vertices[idx], faces) > 0  # still outward-wound
    assert np.allclose(mirrored.vertices[:, 0], -up.vertices[:, 0])
