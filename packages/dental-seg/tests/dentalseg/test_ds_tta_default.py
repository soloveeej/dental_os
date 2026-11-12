"""Mirror test-time augmentation as adopted (D-65, G-48): on by default in ``predict`` for the measured teeth3ds_v1
file only; ``bench`` and ``edge-suite`` keep ``off`` so that earlier run scripts measure what they measured."""

import argparse
import re
from importlib.util import find_spec
from pathlib import Path

import pytest

from dentalseg import cli
from dentalseg.pipeline import MIRROR_TTA_ADOPTED, mirror_tta_for

PKG = Path(__file__).resolve().parents[2]
MODELS = PKG / "models"
REGISTRY = PKG.parents[1] / "models" / "registry.yaml"      # monorepo root; absent on pods (package only)
T3D_SHA = "001fe09d8d3135549b66c378ab6398c63d77cac1a116886760c93d0fcaba6436"


def test_mirror_augmentation_is_adopted_per_model_file():
    assert mirror_tta_for(T3D_SHA, "auto") is True
    assert mirror_tta_for("0" * 64, "auto") is False          # another or a retrained model: not measured with it
    assert mirror_tta_for(None, "auto") is False
    assert mirror_tta_for("0" * 64, "on") is True and mirror_tta_for(T3D_SHA, "off") is False
    with pytest.raises(ValueError):
        mirror_tta_for(T3D_SHA, "yes")
    assert set(MIRROR_TTA_ADOPTED) == {T3D_SHA}


@pytest.mark.skipif(not REGISTRY.exists(), reason="the monorepo's model registry is not here (pod archive)")
def test_the_adopted_hash_is_the_registered_teeth3ds_v1():
    text = REGISTRY.read_text(encoding="utf-8")
    block = re.search(r"id: dental-seg/teeth3ds_v1\n(.*?)(?:\n\s*\n|\Z)", text, re.S)
    assert block, "teeth3ds_v1 missing from models/registry.yaml"
    sha = re.search(r"sha256:\s*([0-9a-f]{64})", block.group(1))
    assert sha and sha.group(1) == T3D_SHA


@pytest.mark.parametrize("argv, want", [
    (["predict", "scan.ply", "--out", "o", "--checkpoint", "c.pt"], "auto"),
    (["predict", "scan.ply", "--out", "o", "--checkpoint", "c.pt", "--tta-mirror", "off"], "off"),
    (["bench", "--list", "l.txt", "--out", "o", "--checkpoint", "c.pt"], "off"),
    (["bench", "--list", "l.txt", "--out", "o", "--checkpoint", "c.pt", "--tta-mirror", "--mode", "dentalseg"], "on"),
    (["bench", "--list", "l.txt", "--out", "o", "--checkpoint", "c.pt", "--tta-mirror", "auto"], "auto"),
    (["edge-suite", "--slices", "s", "--out", "o", "--checkpoint", "c.pt"], "off"),
    (["edge-suite", "--slices", "s", "--out", "o", "--checkpoint", "c.pt", "--tta-mirror"], "on"),
])
def test_tta_mirror_defaults_per_command(monkeypatch, argv, want):
    seen = []
    for name in ("cmd_predict", "cmd_bench", "cmd_edge_suite"):
        monkeypatch.setattr(cli, name, lambda a: seen.append(a) or 0)
    assert cli.main(argv) == 0
    assert seen[0].tta_mirror == want


def test_a_namespace_without_the_option_means_auto():
    assert cli._tta_choice(argparse.Namespace()) == "auto"
    assert cli._tta_choice(argparse.Namespace(tta_mirror=True)) == "on"
    assert cli._tta_choice(argparse.Namespace(tta_mirror=False)) == "off"
    assert cli._tta_choice(argparse.Namespace(tta_mirror="off")) == "off"


def _tta(inf):
    return {k: inf[k] for k in ("tta_mirror", "tta_mirror_base")}


def _ns(**kw):
    base = dict(checkpoint=str(MODELS / "teeth3ds_v1.pt"), checkpoint_base=None, device="cpu", tta_mirror="auto",
                refiner=None, renumber=None, numbering_model=None)
    return argparse.Namespace(**(base | kw))


@pytest.mark.skipif(find_spec("torch") is None or not all((MODELS / f).exists() for f in
                                                            ("teeth3ds_v1.pt", "main_v1.pt", "cand_b.pt")),
                    reason="needs torch and models/teeth3ds_v1.pt, main_v1.pt, cand_b.pt")
def test_predictor_turns_the_augmentation_on_only_for_the_adopted_model():
    from dentalseg.document import sha256_file

    if sha256_file(MODELS / "teeth3ds_v1.pt") != T3D_SHA:
        pytest.skip("models/teeth3ds_v1.pt is not the registered file")
    pred, meta, inf = cli._predictor(_ns(checkpoint_base=str(MODELS / "main_v1.pt")))
    assert _tta(inf) == {"tta_mirror": True, "tta_mirror_base": False}  # main_v1: not measured with it yet
    assert pred.intraoral.cfg.tta_mirror is True and pred.base.cfg.tta_mirror is False
    assert meta["name"] == "teeth3ds_v1+main_v1" and set(meta) == {"name", "sha256", "licence_note"}
    _, _, inf = cli._predictor(_ns(checkpoint_base=str(MODELS / "main_v1.pt"), tta_mirror="off"))
    assert _tta(inf) == {"tta_mirror": False, "tta_mirror_base": False}
    _, _, inf = cli._predictor(_ns(checkpoint_base=str(MODELS / "main_v1.pt"), tta_mirror="on"))
    assert _tta(inf) == {"tta_mirror": True, "tta_mirror_base": True}
    pred, _, inf = cli._predictor(_ns(checkpoint=str(MODELS / "cand_b.pt")))
    assert inf["tta_mirror"] is False and pred.cfg.tta_mirror is False  # B + mirror was not adopted
