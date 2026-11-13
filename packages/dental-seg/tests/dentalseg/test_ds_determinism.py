"""NFR-09 (audit P2-04): the same scan run twice on CPU gives byte-identical documents - the 2.0 document with only
``runtime_s`` set aside, the v1 file whole - with a randomly initialised network (no weights needed, so the test runs
wherever torch is) and with teeth3ds_v1 where the file exists. The GPU is not covered: K-27 records last-digit
differences on a few scans there."""

import re
from pathlib import Path

import numpy as np
import pytest

torch = pytest.importorskip("torch")                  # alignerseg.infer imports torch

from alignerseg.io import save_ply  # noqa: E402
from alignerseg.synth import generate_jaw  # noqa: E402
from dentalseg import pipeline as pl  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
CKPT = ROOT / "models" / "teeth3ds_v1.pt"
RUNTIME = re.compile(rb'"runtime_s": [-+0-9.eE]+')
NAME = "DETERMIN_lower"


def _synthetic_checkpoint(path: Path) -> Path:
    """A MeshSegNet with random weights (seed 0) in the checkpoint layout of training (synthetic_smoke.yaml)."""
    from alignerseg.config import load_config
    from alignerseg.models import build_model
    from alignerseg.train import model_meta

    meta = dict(model_meta(load_config(ROOT / "configs" / "synthetic_smoke.yaml")),
                licence_note="synthetic test model with random weights; no data")
    torch.manual_seed(0)
    model = build_model(meta["model"]["name"], num_classes=meta["num_classes"],
                        **{k: v for k, v in meta["model"].items() if k not in ("name", "num_classes")})
    torch.save({"model": model.state_dict(), "meta": meta}, path)
    return path


def _twice(ckpt: Path, tmp_path: Path) -> list[dict]:
    from alignerseg.infer import Predictor

    V, F, _, _ = generate_jaw("lower", np.random.default_rng(7))
    save_ply(tmp_path / f"{NAME}.ply", V, F)
    runs = []
    for k in (1, 2):
        pred = Predictor(ckpt, device="cpu")          # a fresh model each time: nothing is carried over
        out = tmp_path / f"run{k}"
        pl.predict_scan(pred, tmp_path / f"{NAME}.ply", out, model_meta=pl.model_info(pred, ckpt),
                        config={"device": "cpu"})
        runs.append({s: (out / f"{NAME}{s}").read_bytes() for s in (".json", ".v1.json")})
    return runs


def _same(a: dict, b: dict) -> None:
    assert RUNTIME.search(a[".json"]) and RUNTIME.search(b[".json"])          # the one field set aside is there
    assert RUNTIME.sub(b"", a[".json"]) == RUNTIME.sub(b"", b[".json"])
    assert a[".v1.json"] == b[".v1.json"]


def test_the_same_scan_twice_gives_the_same_bytes_with_a_synthetic_network(tmp_path):
    _same(*_twice(_synthetic_checkpoint(tmp_path / "synthetic.pt"), tmp_path))


@pytest.mark.skipif(not CKPT.exists(), reason="needs models/teeth3ds_v1.pt")
def test_the_same_scan_twice_gives_the_same_bytes_with_teeth3ds_v1(tmp_path):
    _same(*_twice(CKPT, tmp_path))
