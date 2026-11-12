"""Stage 4 (G-50): the small-tooth rule in the pipeline. A predicted tooth under a fraction of the scan's median tooth
becomes gingiva, only when asked (off by default); the report lists it as an automatic fix."""

from importlib.util import find_spec
from pathlib import Path

import numpy as np
import pytest

from alignerseg.fdi import class_to_fdi
from alignerseg.synth import generate_jaw

CKPT = Path(__file__).resolve().parents[2] / "models" / "teeth3ds_v1.pt"
needs_model = pytest.mark.skipif(not CKPT.exists() or find_spec("torch") is None,
                                 reason="needs models/teeth3ds_v1.pt and torch")


@pytest.fixture(scope="module")
def scan():
    V, F, _, _ = generate_jaw("lower", np.random.default_rng(3))
    return V, F


def _with_fragment(monkeypatch):
    """Full-resolution labels get a fragment: 3 gingiva vertices take a class the scan does not have."""
    from alignerseg.infer import Predictor

    orig = Predictor._full_resolution
    seen = {}

    def patched(self, V, F, Vc, Vd, Fd, lab_d, probs, clean_rep):
        lab_v = orig(self, V, F, Vc, Vd, Fd, lab_d, probs, clean_rep).copy()
        free = [c for c in range(1, 17) if not (lab_v == c).any() and not (lab_d == c).any()]
        gum = np.flatnonzero(lab_v == 0)
        assert free and len(gum) >= 3
        seen["class"] = free[0]
        lab_v[gum[:3]] = free[0]
        return lab_v

    monkeypatch.setattr(Predictor, "_full_resolution", patched)
    return seen


@needs_model
def test_the_rule_drops_a_fragment_only_when_asked(scan, monkeypatch):
    from alignerseg.infer import InferConfig, Predictor

    V, F = scan
    seen = _with_fragment(monkeypatch)
    off = Predictor(CKPT, device="cpu").predict(V, F, "lower", "AAAAAAAA_lower")
    c = seen["class"]
    assert (off["classes"] == c).sum() == 3                       # default: the rule is off, the fragment stays
    assert not any("a fragment" in x for x in off["report"]["auto_fixes"])

    on = Predictor(CKPT, device="cpu", cfg=InferConfig(min_tooth_fraction=0.1)).predict(V, F, "lower",
                                                                                         "AAAAAAAA_lower")
    code = int(class_to_fdi(np.array([c]), "lower")[0])
    assert not (on["classes"] == c).any() and not (on["labels"] == code).any()
    assert not (on["decimated"]["classes"] == c).any() and float(on["decimated"]["probs"][:, c].max()) == 0.0
    fixes = [x for x in on["report"]["auto_fixes"] if "a fragment" in x]
    assert len(fixes) == 1 and fixes[0].startswith(f"{code} -> gingiva: 3 vertices")
    assert all(t["fdi"] != code for t in on["report"]["teeth"])
    kept = (off["classes"] != c)                                 # every other vertex keeps its label
    assert (on["classes"][kept] == off["classes"][kept]).all()


@needs_model
def test_documents_record_the_rule_in_their_config(scan, tmp_path):
    from dentalseg.cli import main

    from alignerseg.io import save_ply

    V, F = scan
    save_ply(tmp_path / "AAAAAAAA_lower.ply", V, F)
    import json

    for frac, name in ((0.0, "a"), (0.1, "b")):
        assert main(["predict", str(tmp_path / "AAAAAAAA_lower.ply"), "--out", str(tmp_path / name), "--checkpoint",
                     str(CKPT), "--device", "cpu", "--min-tooth-fraction", str(frac)]) == 0
    a = json.loads((tmp_path / "a" / "AAAAAAAA_lower.json").read_text())
    b = json.loads((tmp_path / "b" / "AAAAAAAA_lower.json").read_text())
    assert a["provenance"]["config_sha256"] != b["provenance"]["config_sha256"]


@needs_model
def test_the_merge_variant_and_the_boundary_options_reach_the_predictor(scan, monkeypatch):
    import argparse

    from dentalseg import cli

    a = argparse.Namespace(checkpoint=str(CKPT), checkpoint_base=None, device="cpu", tta_mirror="off", refiner=None,
                           renumber=None, numbering_model=None, min_tooth_fraction=0.1, min_tooth_merge=True,
                           refine_full=True, refine_lam=0.7, band_mm=0.5)
    pred, _, inf = cli._predictor(a)
    assert (pred.cfg.min_tooth_fraction, pred.cfg.min_tooth_merge, pred.cfg.refine_full) == (0.1, True, True)
    assert (pred.cfg.refine_lam, pred.cfg.band_mm) == (0.7, 0.5)
    assert inf["min_tooth_merge"] is True and inf["refine_full"] is True and inf["band_mm"] == 0.5
    _, _, inf = cli._predictor(argparse.Namespace(checkpoint=str(CKPT), device="cpu"))
    assert inf["refine_full"] is False and inf["min_tooth_fraction"] == 0.0 and inf["refine_lam"] == 0.3

    V, F = scan
    seen = _with_fragment(monkeypatch)
    r = pred.predict(V, F, "lower", "AAAAAAAA_lower")
    c = seen["class"]
    assert not (r["classes"] == c).any()                       # merged or dropped, never kept
    assert any("a fragment" in x for x in r["report"]["auto_fixes"])
