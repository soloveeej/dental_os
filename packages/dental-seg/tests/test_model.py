import numpy as np
import pytest

torch = pytest.importorskip("torch")

from alignerseg.dataset import AugmentConfig, FeatureConfig, build_sample, collate  # noqa: E402
from alignerseg.models import build_model  # noqa: E402
from alignerseg.models.meshsegnet import build_adjacency, neighbor_mean  # noqa: E402
from alignerseg.preprocess import PrepConfig, prepare_mesh  # noqa: E402


def _batch(jaws, faces=1500):
    samples = []
    for k in (0, 1):
        jaw, V, F, cls, Vs, T = jaws[k]
        prep = prepare_mesh(Vs, F, PrepConfig(target_faces=faces), vertex_classes=cls)
        samples.append(build_sample(prep["vertices"].astype(float), prep["faces"].astype(int),
                                    FeatureConfig(), prep["labels"]))
    return collate(samples)


def test_neighbor_mean_matches_dense(jaws):
    b = _batch(jaws)
    n = len(b["x"])
    A = build_adjacency(b["nbr_s"], n)
    h = torch.randn(1, 4, n)
    got = neighbor_mean(A, h)[0].t().numpy()
    nbr = b["nbr_s"].numpy()
    for i in (0, 17, n - 1):
        idx = nbr[i][nbr[i] >= 0]
        assert np.allclose(got[i], h[0].t().numpy()[idx].mean(0), atol=1e-5)
    # neighbours never cross scans
    segs = b["segs"].numpy()
    first = nbr[: segs[0, 1]]
    assert (first[first >= 0] < segs[0, 1]).all()


def test_forward_backward_and_batch_independence(jaws):
    b = _batch(jaws)
    m = build_model("meshsegnet", num_classes=17)
    logits = m(b["x"], b["nbr_s"], b["nbr_l"], b["segs"])
    assert logits.shape == (len(b["x"]), 17)
    logits.sum().backward()
    assert all(p.grad is not None for p in m.parameters() if p.requires_grad)
    m.eval()
    with torch.no_grad():
        e = int(b["segs"][0, 1])
        single = m(b["x"][:e], b["nbr_s"][:e], b["nbr_l"][:e], b["segs"][:1])
        both = m(b["x"], b["nbr_s"], b["nbr_l"], b["segs"])[:e]
    assert torch.allclose(single, both, atol=1e-4)


def test_augmentation_keeps_labels_aligned(jaws):
    from alignerseg.dataset import augment

    jaw, V, F, cls, Vs, T = jaws[0]
    prep = prepare_mesh(Vs, F, PrepConfig(target_faces=1500), vertex_classes=cls)
    rng = np.random.default_rng(0)
    ac = AugmentConfig(crop_prob=1.0)
    V2, F2, y2 = augment(prep["vertices"], prep["faces"].astype(int), prep["labels"].astype(int), ac, rng)
    assert len(F2) == len(y2) <= len(prep["faces"])
