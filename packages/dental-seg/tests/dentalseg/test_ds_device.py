"""D-90: ``provenance.device`` takes the schema's values, cpu or gpu, from the device the predictor resolved. Passed
through, ``--device auto`` (predict's default) made every document invalid: ``dentalseg predict`` without
``--device cpu`` wrote no document at all, and edge-suite's documents said cpu on a GPU pod."""

import json
from types import SimpleNamespace

import numpy as np
import pytest

from alignerseg.canonical import estimate_frame
from alignerseg.fdi import class_to_fdi
from alignerseg.io import save_ply
from alignerseg.synth import generate_jaw
from dentalseg import cli
from dentalseg.pipeline import document_device
from dentalseg.validate import validate


def _dev(kind):
    return SimpleNamespace(device=SimpleNamespace(type=kind))


@pytest.mark.parametrize("pred, requested, want", [
    (_dev("cpu"), "auto", "cpu"), (_dev("cuda"), "auto", "gpu"), (_dev("mps"), "mps", "gpu"),
    (SimpleNamespace(intraoral=_dev("cuda")), "auto", "gpu"),        # ModelChooser (--checkpoint-base)
    (SimpleNamespace(stage1=_dev("cpu")), "auto", "cpu"),            # candidate A's two stages
    (object(), "auto", "cpu"), (object(), "cuda", "gpu"), (object(), None, "cpu")])
def test_the_document_names_the_device_that_ran(pred, requested, want):
    assert document_device(pred, requested) == want


class Stand:
    """A stand-in network on a resolved device."""

    def __init__(self, labels, kind):
        self.labels, self.device = labels, SimpleNamespace(type=kind)

    def predict(self, V, F, jaw, name="scan", flip_occlusal=False, flip_anterior=False):
        frame = estimate_frame(V, F)
        teeth = [{"fdi": int(c), "confidence": 0.9} for c in np.unique(self.labels) if c]
        return {"labels": self.labels.copy(), "frame": frame,
                "report": {"teeth": teeth, "auto_fixes": [], "flags": [], "orientation": dict(frame.quality)}}


@pytest.mark.parametrize("kind, want", [("cpu", "cpu"), ("cuda", "gpu")])
def test_predict_with_its_default_device_writes_a_valid_document(tmp_path, monkeypatch, kind, want):
    V, F, cls, _ = generate_jaw("lower", np.random.default_rng(5))
    save_ply(tmp_path / "DEVICEAA_lower.ply", V, F)
    net = Stand(class_to_fdi(np.asarray(cls), "lower"), kind)
    monkeypatch.setattr(cli, "_predictor", lambda a: (net, {"name": "net", "sha256": "0" * 64, "licence_note": "t"},
                                                       {"tta_mirror": False, "tta_mirror_base": None}))
    assert cli.main(["predict", str(tmp_path / "DEVICEAA_lower.ply"), "--out", str(tmp_path / "out"),
                     "--checkpoint", "net.pt"]) == 0                   # --device left at its default, auto
    doc = json.loads((tmp_path / "out" / "DEVICEAA_lower.json").read_text(encoding="utf-8"))
    assert doc["provenance"]["device"] == want and validate(doc)[0] == []
