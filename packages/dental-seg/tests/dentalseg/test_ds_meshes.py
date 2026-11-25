"""OUT-51 (D-89): `dentalseg predict --meshes` writes the brief's mesh exports beside the document - the labelled PLY
(<scan_id>_segmented.ply: per-vertex `label` = the v1 code the labeler and `alignerseg pack` read, `code` = the 2.0
code, the labeler's colours), one STL per tooth (crowns/) and per object (objects/), in mm in the scan's frame - and
the document references them (teeth[].crown_mesh, objects[].mesh). A deferred labelling exports nothing."""

import hashlib

import numpy as np
import pytest
from scipy.spatial import cKDTree

from alignerseg.canonical import estimate_frame
from alignerseg.collect import pack_batches
from alignerseg.export import crown_meshes
from alignerseg.fdi import PALETTE, class_to_fdi, fdi_to_class
from alignerseg.io import load_mesh, save_ply
from alignerseg.synth import generate_jaw
from dentalseg import document as dm
from dentalseg import pipeline as pl
from dentalseg.validate import validate


class Fake:
    """Returns the given labels (FDI per vertex; 99 for an object)."""

    def __init__(self, labels, V, F):
        self.labels, self.frame = labels, estimate_frame(V, F)

    def predict(self, V, F, jaw, name="scan", flip_occlusal=False, flip_anterior=False):
        teeth = [{"fdi": int(c), "confidence": 0.95} for c in np.unique(self.labels) if 0 < c < 99]
        return {"labels": self.labels.copy(), "frame": self.frame,
                "report": {"teeth": teeth, "auto_fixes": [], "flags": [], "orientation": dict(self.frame.quality)}}


def read_ply(path):
    """Our binary PLY: the header's vertex properties, then the faces."""
    raw = path.read_bytes()
    end = raw.index(b"end_header\n") + len(b"end_header\n")
    head = raw[:end].decode("ascii").splitlines()
    nv = int(next(h for h in head if h.startswith("element vertex")).split()[-1])
    nf = int(next(h for h in head if h.startswith("element face")).split()[-1])
    kind = {"float": "<f4", "uchar": "u1", "int": "<i4"}
    props = [(h.split()[2], kind[h.split()[1]]) for h in head if h.startswith("property") and "list" not in h]
    vert = np.frombuffer(raw, dtype=props, count=nv, offset=end)
    face = np.frombuffer(raw, dtype=[("n", "u1"), ("v", "<i4", (3,))], count=nf, offset=end + vert.nbytes)
    return vert, face["v"]


@pytest.fixture(scope="module")
def arch(tmp_path_factory):
    d = tmp_path_factory.mktemp("arch")
    V, F, cls, _ = generate_jaw("lower", np.random.default_rng(3))
    save_ply(d / "MESHESAA_lower.ply", V, F)
    fdi = class_to_fdi(cls, "lower")
    with_object = fdi.copy()
    gum = np.flatnonzero(fdi == 0)
    with_object[gum[: len(gum) // 6]] = 99                     # a piece of the gingiva labelled as an object
    return d, V, F, fdi, with_object


def test_the_labelled_ply_reads_as_the_labeler_reads_it(arch, tmp_path):
    d, V, F, _, labels = arch
    doc = pl.predict_scan(Fake(labels, V, F), d / "MESHESAA_lower.ply", tmp_path, meshes=True)
    vert, faces = read_ply(tmp_path / "MESHESAA_lower_segmented.ply")
    assert len(vert) == len(V) and np.array_equal(faces, load_mesh(d / "MESHESAA_lower.ply").faces)
    assert np.allclose(np.c_[vert["x"], vert["y"], vert["z"]], V, atol=1e-4)            # mm, the file's frame
    assert vert["label"].tolist() == dm.to_v1(doc)["labels"] and vert["code"].tolist() == doc["labels"]
    rgb = np.c_[vert["red"], vert["green"], vert["blue"]]
    tooth = (vert["label"] > 0) & (vert["label"] != 99)
    assert np.array_equal(rgb[tooth], PALETTE[fdi_to_class(vert["label"][tooth], "lower")])
    assert (rgb[vert["label"] == 99] == pl.PROSTHESIS_RGB).all() and (rgb[vert["label"] == 0] == PALETTE[0]).all()


def test_one_stl_per_tooth_and_per_object_referenced_from_the_document(arch, tmp_path):
    d, V, F, _, labels = arch
    doc = pl.predict_scan(Fake(labels, V, F), d / "MESHESAA_lower.ply", tmp_path, meshes=True)
    assert validate(doc)[0] == []
    for t in doc["teeth"]:
        ref = t["crown_mesh"]
        assert ref["file"] == f"crowns/MESHESAA_lower_{t['code']}.stl" and "crown_mesh" not in t["null_reasons"]
        assert hashlib.sha256((tmp_path / ref["file"]).read_bytes()).hexdigest() == ref["sha256"]
    (obj,) = doc["objects"]
    assert obj["mesh"]["file"] == "objects/MESHESAA_lower_object1.stl" and "mesh" not in obj["null_reasons"]
    assert hashlib.sha256((tmp_path / obj["mesh"]["file"]).read_bytes()).hexdigest() == obj["mesh"]["sha256"]
    Vr, Fr = crown_meshes(V, F, np.where(labels == 99, 99, 0))[99]     # the faces two of whose corners are 99
    m = load_mesh(tmp_path / obj["mesh"]["file"])
    assert len(m.faces) == len(Fr) and cKDTree(Vr).query(m.vertices)[0].max() < 1e-3


def test_without_meshes_nothing_is_written_or_referenced(arch, tmp_path):
    d, V, F, _, labels = arch
    doc = pl.predict_scan(Fake(labels, V, F), d / "MESHESAA_lower.ply", tmp_path)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["MESHESAA_lower.json", "MESHESAA_lower.v1.json"]
    assert all(t["crown_mesh"] is None and t["null_reasons"]["crown_mesh"] == "not_requested" for t in doc["teeth"])
    assert doc["objects"][0]["mesh"] is None and doc["objects"][0]["null_reasons"]["mesh"] == "not_requested"


def test_a_deferred_labelling_exports_no_meshes(arch, tmp_path, monkeypatch):
    d, V, F, fdi, _ = arch
    real = pl.predict_with_candidates

    def too_close(*a, **k):                                    # the two best poses too close: deferred
        res, n, _, chosen = real(*a, **k)
        return res, n, True, chosen

    monkeypatch.setattr(pl, "predict_with_candidates", too_close)
    doc = pl.predict_scan(Fake(fdi, V, F), d / "MESHESAA_lower.ply", tmp_path, meshes=True, crowns=True)
    assert doc["meta"]["deferred_reason"] == "orientation_uncertain" and validate(doc)[0] == []
    assert sorted(p.name for p in tmp_path.iterdir()) == ["MESHESAA_lower.json", "MESHESAA_lower.v1.json"]
    assert all(t["null_reasons"]["crown_mesh"] == "scan_deferred" for t in doc["teeth"])


def test_alignerseg_pack_takes_the_segmented_ply_as_a_prelabel(arch, tmp_path):
    d, V, F, _, labels = arch
    pl.predict_scan(Fake(labels, V, F), d / "MESHESAA_lower.ply", tmp_path / "pred", meshes=True)
    rows = [{"name": "MESHESAA_lower", "jaw": "lower", "subset": "test", "order": "1"}]
    index = pack_batches(rows, tmp_path / "pred", tmp_path / "batches")
    assert [r["name"] for r in index] == ["MESHESAA_lower"] and (tmp_path / "batches" / "batch_01.zip").exists()
