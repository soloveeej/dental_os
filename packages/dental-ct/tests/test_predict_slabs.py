"""Prediction in overlapping slabs gives exactly the labels of a single pass - for a network whose field of view fits in
the context each slab keeps.

The first test proves the stitching (a network that labels each voxel by itself); the second the equivalence for a
network that sees its neighbours (dental-ct audit of 17.11.2026, P2-02): a stack of 3x3x3 convolutions whose field
reaches as far as the slab's context gives the single pass's labels exactly, and one voxel further it does not - at
the first and last slice of an inner slab only - so a smaller overlap (none at all, say) fails here; for two patch
sizes, so a context fixed in slices instead of following the patch fails too (the review of stage 6, M5, its mutant
S5).  The context is pinned to the registry's: a larger one, though harmless to the labels, fails here as well - a
change of the method's memory and time is meant to be seen.  What this does not prove: the same for nnU-Net, whose
field is wider than the context and which places its own windows inside a slab - its slab and single-pass labels
are compared nowhere yet (the audit asked for it on the dry run's model; open)."""
import numpy as np
import pytest

torch = pytest.importorskip("torch")  # optional extra `train`; the suite must collect without it

from dentalct.params import load_params  # noqa: E402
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


def _net(reach: int, n_cls: int, seed: int):
    """``reach`` 3x3x3 convolutions (zero padding): the logit of a voxel depends on the voxels within ``reach``
    slices of it, so a slab's own edge changes the logits up to ``reach`` slices inside it."""
    torch.manual_seed(seed)
    layers = []
    for i in range(reach):
        layers.append(torch.nn.Conv3d(1 if i == 0 else 6, n_cls if i == reach - 1 else 6, 3, padding=1))
        if i < reach - 1:
            layers.append(torch.nn.Tanh())
    net = torch.nn.Sequential(*layers).double().eval()
    return lambda part: net(torch.from_numpy(part).double()[None])[0]


@pytest.mark.parametrize("patch0", [8, 16])
def test_slabs_match_a_single_pass_for_a_network_that_sees_its_neighbours(patch0):
    P = load_params()
    n_cls = 5
    margin = max(1, patch0 // int(P["prediction_slabs"]["context_patch_divisor"]))     # the context the slabs keep
    data = np.random.default_rng(1).normal(size=(1, 53, 9, 11))
    budget = (16 + 2 * margin) * 9 * 11                                   # slabs of 16 slices and their context
    seen = []

    def slabs(fn):
        return predict_index(lambda part: (seen.append(part.shape[1]), fn(part))[1], data, patch0, budget,
                             log=lambda *a: None)

    exact = _net(margin, n_cls, seed=0)
    whole = predict_index(exact, data, patch0, 10 ** 9, log=lambda *a: None)
    assert len(np.unique(whole)) >= 3                                     # no trivial argmax
    assert np.array_equal(slabs(exact), whole)
    assert len(seen) == 4 and max(seen) == 16 + 2 * margin                # three inner edges, all with their context
    # one slice further than the context: the single pass differs, and only at the edges of the kept parts
    wide = _net(margin + 1, n_cls, seed=0)
    ref = predict_index(wide, data, patch0, 10 ** 9, log=lambda *a: None)
    diff = np.flatnonzero((slabs(wide) != ref).any(axis=(1, 2)))
    edges = {15, 16, 31, 32, 47, 48}                                      # last and first slice at each inner edge
    assert len(diff) and set(diff.tolist()) <= edges, diff
