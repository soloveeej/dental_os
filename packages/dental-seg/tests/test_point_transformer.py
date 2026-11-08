"""Candidate B (dental-seg Phase 2): the point transformer family - hierarchy, network, training and inference."""

import numpy as np
import pytest

torch = pytest.importorskip("torch")

from alignerseg.dataset import FeatureConfig  # noqa: E402
from alignerseg.models import build_model, model_io  # noqa: E402
from alignerseg.models.point_transformer import grid_subsample, pt_collate, pt_sample  # noqa: E402
from alignerseg.preprocess import PrepConfig, prepare_mesh  # noqa: E402

PT = {"name": "point_transformer", "channels": [16, 24, 32, 48], "blocks": [1, 1, 1, 1], "groups": [2, 4, 4, 8],
      "levels": 4, "stride": 4, "k": 8}


def _samples(jaws, faces=1500):
    io = model_io("point_transformer", PT)
    out = []
    for k in (0, 1):
        jaw, V, F, cls, Vs, T = jaws[k]
        prep = prepare_mesh(Vs, F, PrepConfig(target_faces=faces), vertex_classes=cls)
        out.append(io.sample(prep["vertices"].astype(float), prep["faces"].astype(int), FeatureConfig(),
                             prep["labels"]))
    return out


def test_grid_subsample_hits_the_target():
    P = np.random.default_rng(0).uniform(0, 50, (4000, 3))
    for target in (1000, 250, 60):
        idx = grid_subsample(P, target)
        assert abs(len(idx) - target) <= max(3, target // 10) and len(np.unique(idx)) == len(idx)


def test_hierarchy_and_collate_offsets(jaws):
    s = _samples(jaws)
    assert s[0]["n_levels"] == 4 and len(s[0]["p1"]) < len(s[0]["p0"]) / 3
    b = pt_collate(s)
    n0 = len(s[0]["p0"])
    k0 = b["knn0"].numpy()
    assert (k0[:n0] < n0).all() and (k0[n0:] >= n0).all()          # neighbours never cross scans
    n1 = len(s[0]["p1"])
    assert (b["up0"].numpy()[:n0] < n1).all() and (b["up0"].numpy()[n0:] >= n1).all()
    assert np.allclose(b["upw0"].numpy().sum(1), 1.0, atol=1e-5)
    assert b["segs"].tolist() == [[0, n0], [n0, n0 + len(s[1]["p0"])]]


def test_forward_backward_and_batch_independence(jaws):
    s = _samples(jaws)
    io = model_io("point_transformer", PT)
    m = build_model(num_classes=17, **PT)
    b = io.collate(s)
    out = io.forward(m, b, torch.device("cpu"))
    assert out.shape == (len(b["x"]), 17)
    out.float().logsumexp(-1).mean().backward()
    assert all(p.grad is not None for p in m.parameters() if p.requires_grad)
    m.eval()
    with torch.no_grad():
        both = io.forward(m, io.collate(s), torch.device("cpu"))
        alone = io.forward(m, io.collate(s[:1]), torch.device("cpu"))
    assert torch.allclose(both[: len(s[0]["x"])], alone, atol=1e-4)


@pytest.mark.slow
def test_tiny_training_and_prediction(tmp_path):
    from alignerseg.config import load_config
    from alignerseg.infer import InferConfig, Predictor
    from alignerseg.io import load_mesh
    from alignerseg.preprocess import preprocess_dataset
    from alignerseg.splits import make_split, write_split
    from alignerseg.synth import write_dataset
    from alignerseg.train import train

    raw, proc = tmp_path / "raw", tmp_path / "proc"
    names = write_dataset(raw, n_patients=4, seed=5, spacing=0.7)
    preprocess_dataset(raw, proc, PrepConfig(target_faces=1200), workers=1)
    split = make_split(names, val_frac=0.25, test_frac=0.25, seed=0)
    write_split(tmp_path / "split.json", split)
    overrides = [f"data.processed_dirs=['{proc}']", f"data.split_file={tmp_path / 'split.json'}",
                 "data.target_faces=1200", "train.epochs=2", "train.batch_size=2", "train.num_workers=0",
                 "train.amp=none", f"train.out_dir={tmp_path / 'run'}", "train.log_every=0",
                 "augment.rotate_z_deg=30"]
    overrides += [f"model.{k}={v}" for k, v in PT.items()]
    res = train(load_config(None, overrides))
    assert (tmp_path / "run" / "best.pt").exists() and res["last_epoch"] == 2
    pred = Predictor(tmp_path / "run" / "best.pt", device="cpu", cfg=InferConfig())
    assert pred.meta["model"]["name"] == "point_transformer"
    scan = next(raw.rglob(f"{split['test'][0]}.obj"))
    mesh = load_mesh(scan)
    out = pred.predict(mesh.vertices, mesh.faces, "upper" if "upper" in scan.stem else "lower", scan.stem)
    assert len(out["labels"]) == len(mesh.vertices) and out["decimated"]["probs"].shape[1] == 17
