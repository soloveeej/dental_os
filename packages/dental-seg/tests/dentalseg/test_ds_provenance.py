"""Audit P2-02: with two models (``--checkpoint-base``) a document names the model that labelled its scan - name,
sha256 and licence note - not the first model given. A closed model with a base goes to main_v1 and carries
main_v1's hash; an open scan carries teeth3ds_v1's."""

import hashlib
import json
from importlib.util import find_spec
from pathlib import Path

import numpy as np
import pytest

from alignerseg.canonical import estimate_frame
from alignerseg.fdi import class_to_fdi
from alignerseg.io import save_ply
from alignerseg.synth import add_base, generate_jaw
from dentalseg import pipeline as pl
from dentalseg.validate import validate

ROOT = Path(__file__).resolve().parents[2]
INTRA, BASE = ROOT / "models" / "teeth3ds_v1.pt", ROOT / "models" / "main_v1.pt"
METAS = {"intra_x": {"name": "intra_x", "sha256": "1" * 64, "licence_note": "note of intra_x"},
         "base_y": {"name": "base_y", "sha256": "2" * 64, "licence_note": "note of base_y"}}
GIVEN = {"name": "intra_x+base_y", "sha256": "1" * 64, "licence_note": "the note given for the run"}


class Chooser:
    """Answers with the true labels and names a model in its report, as ``ModelChooser`` does."""

    def __init__(self, fdi, V, F, name):
        self.fdi, self.frame, self.name = fdi, estimate_frame(V, F), name

    def predict(self, V, F, jaw, name="scan", flip_occlusal=False, flip_anterior=False):
        teeth = [{"fdi": int(c), "confidence": 0.95} for c in np.unique(self.fdi) if c]
        rep = {"teeth": teeth, "auto_fixes": [], "flags": [], "orientation": dict(self.frame.quality)}
        if self.name:
            rep["model"] = self.name
        return {"labels": self.fdi.copy(), "frame": self.frame, "report": rep}


@pytest.fixture(scope="module")
def arch(tmp_path_factory):
    d = tmp_path_factory.mktemp("arch")
    V, F, cls, _ = generate_jaw("lower", np.random.default_rng(3))
    save_ply(d / "PROVENAN_lower.ply", V, F)
    return d, V, F, class_to_fdi(cls, "lower")


@pytest.mark.parametrize("used", ["intra_x", "base_y"])
def test_the_document_names_the_model_its_report_names(arch, tmp_path, used):
    d, V, F, fdi = arch
    doc = pl.predict_scan(Chooser(fdi, V, F, used), d / "PROVENAN_lower.ply", tmp_path, model_meta=GIVEN,
                          model_metas=METAS)
    assert validate(doc)[0] == [] and doc["provenance"]["model"] == METAS[used]


def test_a_report_without_a_model_name_keeps_the_note_given(arch, tmp_path):
    d, V, F, fdi = arch
    doc = pl.predict_scan(Chooser(fdi, V, F, None), d / "PROVENAN_lower.ply", tmp_path, model_meta=GIVEN,
                          model_metas=METAS)
    assert doc["provenance"]["model"] == GIVEN


@pytest.mark.skipif(not (INTRA.exists() and BASE.exists()) or find_spec("torch") is None,
                    reason="needs models/teeth3ds_v1.pt, models/main_v1.pt and torch")
def test_cli_a_closed_model_carries_main_v1s_hash_and_an_open_scan_teeth3ds_v1s(tmp_path):
    from dentalseg.cli import main

    V, F, cls, _ = generate_jaw("lower", np.random.default_rng(42))
    Vb, Fb, _ = add_base(V, F, cls, 14.0)                      # a printed model: closed, with a flat base
    save_ply(tmp_path / "in" / "CLOSEDMO_lower.ply", Vb, Fb)
    save_ply(tmp_path / "in" / "OPENSCAN_lower.ply", V, F)
    assert main(["predict", str(tmp_path / "in"), "--out", str(tmp_path / "p"), "--checkpoint", str(INTRA),
                 "--checkpoint-base", str(BASE), "--device", "cpu"]) == 0

    def model_of(name):
        return json.loads((tmp_path / "p" / f"{name}.json").read_text())["provenance"]["model"]

    def sha(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    assert (model_of("CLOSEDMO_lower")["name"], model_of("CLOSEDMO_lower")["sha256"]) == ("main_v1", sha(BASE))
    assert (model_of("OPENSCAN_lower")["name"], model_of("OPENSCAN_lower")["sha256"]) == ("teeth3ds_v1", sha(INTRA))
