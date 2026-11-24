"""Audit P2-11 (CONV-10, OUT-51 in part): `dentalseg predict --crowns` writes one STL per labelled tooth,
crowns/<scan_id>_<FDI>.stl, in millimetres in the scan file's frame - the layout `alignerseg predict` writes and
dental-ct's fusion reads (`dentalct analyze` / `dentalct run` with `--scan`). The fusion itself on the dental-ct
phantom pair: the repository's tests/test_seg_ct_fusion.py."""

import numpy as np
import pytest
from scipy.spatial import cKDTree

from alignerseg.canonical import estimate_frame
from alignerseg.export import crown_meshes
from alignerseg.fdi import class_to_fdi
from alignerseg.io import load_mesh, save_ply
from alignerseg.synth import generate_jaw
from dentalseg import pipeline as pl


class Fake:
    """Returns the true labels."""

    def __init__(self, fdi, V, F):
        self.fdi, self.frame = fdi, estimate_frame(V, F)

    def predict(self, V, F, jaw, name="scan", flip_occlusal=False, flip_anterior=False):
        teeth = [{"fdi": int(c), "confidence": 0.95} for c in np.unique(self.fdi) if c]
        return {"labels": self.fdi.copy(), "frame": self.frame,
                "report": {"teeth": teeth, "auto_fixes": [], "flags": [], "orientation": dict(self.frame.quality)}}


@pytest.fixture(scope="module")
def arch(tmp_path_factory):
    d = tmp_path_factory.mktemp("arch")
    V, F, cls, _ = generate_jaw("lower", np.random.default_rng(3))
    save_ply(d / "CROWNSAA_lower.ply", V, F)
    save_ply(d / "CROWNSCM_lower.ply", V / 10.0, F)          # the same arch written in cm
    return d, V, F, class_to_fdi(cls, "lower")


def _crowns(out):
    return {int(p.stem.rsplit("_", 1)[1]): p for p in sorted((out / "crowns").glob("*.stl"))}


def test_one_stl_per_tooth_in_the_scan_frame(arch, tmp_path):
    d, V, F, fdi = arch
    doc = pl.predict_scan(Fake(fdi, V, F), d / "CROWNSAA_lower.ply", tmp_path, crowns=True)
    files = _crowns(tmp_path)
    assert sorted(files) == sorted(int(t["fdi"]) for t in doc["teeth"]) == sorted(int(c) for c in np.unique(fdi) if c)
    assert all(p.name == f"CROWNSAA_lower_{c}.stl" for c, p in files.items())
    ref = crown_meshes(V, F, fdi)                              # a face goes to the tooth holding 2 of its corners
    for code, p in files.items():
        m, (Vr, Fr) = load_mesh(p), ref[code]
        assert len(m.faces) == len(Fr), code
        assert cKDTree(Vr).query(m.vertices)[0].max() < 1e-3, code      # the scan's own vertices: file frame, mm
        assert cKDTree(m.vertices).query(Vr)[0].max() < 1e-3, code


def test_no_crowns_unless_asked_and_the_document_is_the_same(arch, tmp_path):
    d, V, F, fdi = arch
    a = pl.predict_scan(Fake(fdi, V, F), d / "CROWNSAA_lower.ply", tmp_path / "a")
    b = pl.predict_scan(Fake(fdi, V, F), d / "CROWNSAA_lower.ply", tmp_path / "b", crowns=True)
    assert not (tmp_path / "a" / "crowns").exists() and (tmp_path / "b" / "crowns").is_dir()
    for doc in (a, b):
        doc["provenance"].pop("runtime_s", None)
    assert a == b


def test_a_refused_scan_has_no_crowns(arch, tmp_path):
    d, V, F, fdi = arch
    doc = pl.predict_scan(Fake(fdi, V, F), d / "CROWNSCM_lower.ply", tmp_path, crowns=True)   # cm: refused (G-20)
    assert any(f["severity"] == "refuse" for f in doc["quality"]["flags"])
    assert not (tmp_path / "crowns").exists()


def test_a_stated_unit_gives_crowns_in_mm(arch, tmp_path):
    d, V, F, fdi = arch
    pl.predict_scan(Fake(fdi, V, F), d / "CROWNSCM_lower.ply", tmp_path, units="cm", crowns=True)
    files = _crowns(tmp_path)
    assert files
    dist, _ = cKDTree(V).query(load_mesh(next(iter(files.values()))).vertices)
    assert dist.max() < 1e-3                                   # the file's cm read as mm, as the document's geometry


def test_only_tooth_codes_are_written(tmp_path):
    V = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [1, 1, 0], [2, 0, 0], [2, 1, 0]], float)
    F = np.array([[0, 1, 2], [1, 3, 2], [1, 4, 3], [4, 5, 3]])
    labels = np.array([36, 36, 36, 255, 255, 255])            # one tooth face; the rest unlabelled
    paths = pl.write_crowns(tmp_path, "SCANONLY_lower", V, F, labels)
    assert [p.name for p in paths] == ["SCANONLY_lower_36.stl"]
