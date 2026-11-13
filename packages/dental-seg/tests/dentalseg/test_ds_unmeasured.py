"""Audit P2-03: a document claims nothing it did not measure. The product path measures the mesh's components and
repairs (D-49) and classifies the scene; a refusal and an import do neither, so there these fields are null with a
reason (schema draft 4) instead of "one component, no repairs, an open scan, not partial"."""

import numpy as np
import pytest

from alignerseg.canonical import estimate_frame
from alignerseg.fdi import class_to_fdi
from alignerseg.io import save_ply
from alignerseg.synth import generate_jaw
from dentalseg import document as dm
from dentalseg import pipeline as pl
from dentalseg.validate import validate


class Fake:
    """Returns the true labels and counts its calls."""

    def __init__(self, fdi, V, F):
        self.fdi, self.frame, self.calls = fdi, estimate_frame(V, F), 0

    def predict(self, V, F, jaw, name="scan", flip_occlusal=False, flip_anterior=False):
        self.calls += 1
        teeth = [{"fdi": int(c), "confidence": 0.95} for c in np.unique(self.fdi) if c]
        return {"labels": self.fdi.copy(), "frame": self.frame,
                "report": {"teeth": teeth, "auto_fixes": [], "flags": [], "orientation": dict(self.frame.quality)}}


@pytest.fixture(scope="module")
def arch(tmp_path_factory):
    d = tmp_path_factory.mktemp("arch")
    V, F, cls, _ = generate_jaw("lower", np.random.default_rng(3))
    save_ply(d / "MEASURED_lower.ply", V, F)
    save_ply(d / "INCMUNIT_lower.ply", V / 10.0, F)          # the same arch in cm: refused until the unit is stated
    return d, V, F, class_to_fdi(cls, "lower")


def _unmeasured(doc, reason):
    assert doc["mesh"]["components"] is None and doc["mesh"]["null_reasons"]["components"] == reason
    assert doc["quality"]["repairs"] is None and doc["null_reasons"]["quality.repairs"] == reason
    assert doc["scene"]["scene_type"] is None and doc["scene"]["null_reasons"]["scene_type"] == reason
    assert doc["scene"]["partial"] is None and doc["scene"]["null_reasons"]["partial"] == reason
    assert validate(doc)[0] == []


def test_the_product_path_measures_them(arch, tmp_path):
    d, V, F, fdi = arch
    doc = pl.predict_scan(Fake(fdi, V, F), d / "MEASURED_lower.ply", tmp_path)
    assert doc["mesh"]["components"] == {"count": 1, "dropped": []} and doc["quality"]["repairs"] == []
    assert doc["scene"]["scene_type"] == "open_scan" and doc["scene"]["partial"] is False
    assert "components" not in doc["mesh"]["null_reasons"] and "quality.repairs" not in doc["null_reasons"]
    assert not {"scene_type", "partial"} & set(doc["scene"]["null_reasons"])


@pytest.mark.parametrize("how", ["units", "dentition"])
def test_a_refusal_measures_nothing_and_says_so(arch, tmp_path, how):
    d, V, F, fdi = arch
    m = Fake(fdi, V, F)
    if how == "units":
        doc = pl.predict_scan(m, d / "INCMUNIT_lower.ply", tmp_path)
    else:
        doc = pl.predict_scan(m, d / "MEASURED_lower.ply", tmp_path, dentition="mixed")
    assert m.calls == 0 and any(f["severity"] == "refuse" for f in doc["quality"]["flags"])
    _unmeasured(doc, "not_applicable")


def test_an_import_does_not_inspect_and_says_so(arch):
    _, V, F, fdi = arch
    doc = dm.from_v1({"jaw": "lower", "labels": fdi.tolist(), "meta": {"status": "labeled"}}, V, F,
                     scan_id="IMPORTED_lower", frame=estimate_frame(V, F))
    _unmeasured(doc, "not_implemented_in_this_version")
    assert dm.to_v1(doc)["labels"] == fdi.tolist()           # the v1 view does not change
