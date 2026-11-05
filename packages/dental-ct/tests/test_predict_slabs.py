"""Prediction in overlapping slabs gives exactly the labels of a single pass."""
import numpy as np
import pytest

torch = pytest.importorskip("torch")  # optional extra `train`; the suite must collect without it

from dentalct.predict import logits_budget_voxels, predict_index  # noqa: E402


def test_slabs_match_a_single_pass():
    rng = np.random.default_rng(0)
    n_cls = 7
    codes = rng.integers(0, n_cls, size=(53, 9, 11)).astype(np.float32)
    data = codes[None]
    calls = []

    def logits(part):
        calls.append(part.shape[1])
        c = part[0].astype(np.int64)
        return torch.from_numpy(np.eye(n_cls, dtype=np.float32)[c].transpose(3, 0, 1, 2).copy())

    whole = predict_index(logits, data, patch0=8, max_voxels=10 ** 9, log=lambda *a: None)
    assert calls == [53]
    calls.clear()
    parts = predict_index(logits, data, patch0=8, max_voxels=20 * 9 * 11, log=lambda *a: None)
    assert len(calls) > 2 and max(calls) <= 20
    assert np.array_equal(whole, codes.astype(np.uint8)) and np.array_equal(parts, whole)
    assert logits_budget_voxels(78, gb=2.0) == int(2e9 / 156)
