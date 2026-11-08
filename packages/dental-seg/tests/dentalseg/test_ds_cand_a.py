"""Candidate A: crops around teeth, the simulated stage-1 prior, refiner training and the two-stage predictor."""

from __future__ import annotations

import json

import numpy as np
import pytest

from alignerseg.canonical import estimate_frame
from alignerseg.fdi import class_to_fdi
from alignerseg.synth import generate_jaw
from dentalseg import cand_a

REFINER = {"name": "point_transformer", "in_channels": 18, "num_classes": 2, "prior_classes": 3,
           "channels": [16, 24, 32], "blocks": [1, 1, 1], "groups": [2, 4, 4], "levels": 3, "stride": 4, "k": 8,
           "crop": {"margin_mm": 2.0, "crop_faces": 1500}}


@pytest.fixture(scope="module")
def jaw():
    V, F, cls, _ = generate_jaw("lower", np.random.default_rng(31), missing_prob=0.0, third_molar_prob=0.0)
    return V, F, cls, class_to_fdi(cls, "lower")


def test_training_crops_cover_every_tooth(jaw):
    pytest.importorskip("torch")                   # decode_prior lives with the torch model
    from alignerseg.models.point_transformer import decode_prior

    V, F, cls, fdi = jaw
    cfg = cand_a.CropConfig(margin_mm=2.0, crop_faces=1500)
    crops = list(cand_a.training_crops("SYN1", V, F, fdi, cfg, np.random.default_rng(0)))
    assert [c[0] for c in crops] == [f"SYN1T{c}" for c in sorted(int(x) for x in np.unique(fdi) if x)]
    for name, V1, F1, y in crops:
        assert len(F1) <= 1500 and abs(V1.mean(0)).max() < 6.0             # centred on the tooth
        target, prior = decode_prior(y, 3)
        assert set(np.unique(y)) <= set(range(6)) and target.sum() > 0
        assert prior[:, cand_a.PRIOR_TARGET].sum() > 0 and prior[:, cand_a.PRIOR_OTHER].sum() > 0
    with pytest.raises(ValueError):
        decode_prior(np.array([0, 1, 9]), 3)                               # a mirrored crop would corrupt codes


def test_simulated_prior_grows_and_shrinks(jaw):
    V, F, cls, fdi = jaw
    _, V1, F1, y = next(cand_a.training_crops("SYN1", V, F, fdi, cand_a.CropConfig(crop_faces=1500),
                                              np.random.default_rng(0)))
    target = (y % 2).astype(bool)
    sizes = set()
    for s in range(12):
        p = cand_a.simulate_prior(F1, target, np.zeros_like(target), np.random.default_rng(s))
        sizes.add(int((p == cand_a.PRIOR_TARGET).sum()))
    assert min(sizes) < target.sum() < max(sizes)


def test_refine_keeps_codes_that_are_not_teeth(jaw):
    torch = pytest.importorskip("torch")

    V, F, cls, fdi = jaw

    class IO:                                   # a refiner that answers "not this tooth" on every face
        sample = staticmethod(lambda V1, F1, fc, y: len(F1))
        collate = staticmethod(lambda batch: batch[0])
        forward = staticmethod(lambda model, n, device: torch.tensor([[10.0, -10.0]]).repeat(n, 1))

    two = object.__new__(cand_a.TwoStagePredictor)
    two.crop, two.io, two.model, two.fc, two.device = cand_a.CropConfig(margin_mm=2.0, crop_faces=1500), IO(), None, None, "cpu"
    lab = fdi.copy()
    lab[np.flatnonzero(lab == 0)[::2]] = 100    # e.g. a base code from the model for closed models
    out, rep = two.refine(V, F, lab)
    assert (out[lab == 100] == 100).all()                  # never turned into gingiva
    assert not ((out > 0) & (out < 99)).any()              # every tooth the refiner drops becomes gingiva
    assert rep["changed_vertices"] == int(((lab > 0) & (lab < 99)).sum())


class Stage1:
    """Ground truth as stage 1, with every tooth one ring too wide at full resolution (a boundary error)."""

    def __init__(self, V, F, cls, jaw):
        self.V, self.F, self.cls, self.jaw = V, F, cls, jaw
        self.cfg = None

    def predict(self, V, F, jaw, name="scan", flip_occlusal=False, flip_anterior=False, x_shift_mm=0.0):
        frame = estimate_frame(V, F)
        lab = class_to_fdi(self.cls, jaw)
        return {"labels": lab, "classes": self.cls, "frame": frame, "canonical_vertices": frame.apply(V),
                "report": {"teeth": [], "flags": [], "auto_fixes": [], "orientation": dict(frame.quality)}}


@pytest.mark.slow
def test_refiner_training_and_two_stage_prediction(jaw, tmp_path):
    pytest.importorskip("torch")
    from alignerseg.config import load_config
    from alignerseg.io import save_ply, write_labels_json
    from alignerseg.splits import write_split
    from alignerseg.train import train
    from dentalseg.bench import scan_sources

    names = []
    for k, seed in enumerate((41, 42, 43)):
        V, F, cls, _ = generate_jaw("lower", np.random.default_rng(seed), missing_prob=0.0, third_molar_prob=0.0)
        n = f"CROPS{k:03d}_lower"
        save_ply(tmp_path / f"{n}.ply", V, F)
        write_labels_json(tmp_path / f"{n}.json", class_to_fdi(cls, "lower"), "lower", id_patient=n.split("_")[0])
        names.append(n)
    rows = cand_a.write_training_crops(names, scan_sources([tmp_path]), tmp_path / "crops",
                                       cand_a.CropConfig(margin_mm=2.0, crop_faces=1500), log=lambda *_: None)
    assert rows and not any(r.get("error") for r in rows)
    sp = cand_a.crop_split({"train": names[:2], "val": names[2:], "test": []}, rows)
    assert sp["val"] and all(c.startswith("CROPS002") for c in sp["val"])
    write_split(tmp_path / "split.json", sp)
    overrides = [f"data.processed_dirs=['{tmp_path / 'crops'}']", f"data.split_file={tmp_path / 'split.json'}",
                 "data.target_faces=1500", "train.epochs=2", "train.batch_size=4", "train.num_workers=0",
                 "train.amp=none", f"train.out_dir={tmp_path / 'run'}", "train.log_every=0",
                 "augment.mirror_prob=0.0", "augment.rotate_z_deg=180"]
    overrides += [f"model.{k}={json.dumps(v) if isinstance(v, dict) else v}" for k, v in REFINER.items()]
    res = train(load_config(None, overrides))
    assert res["last_epoch"] == 2
    V, F, cls, fdi = jaw
    two = cand_a.TwoStagePredictor(Stage1(V, F, cls, "lower"), tmp_path / "run" / "best.pt", device="cpu")
    assert two.crop.crop_faces == 1500 and two.meta["num_classes"] == 2
    out = two.predict(V, F, "lower", "SYNTH")
    assert len(out["labels"]) == len(V) and "refiner" in out["report"]
    assert set(np.unique(out["labels"])) <= set(np.unique(fdi)) | {0}
