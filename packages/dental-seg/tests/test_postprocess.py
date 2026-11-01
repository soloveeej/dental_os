import numpy as np

from alignerseg.geometry import barycenters, face_adjacency, face_areas
from alignerseg.metrics import accuracy
from alignerseg.postprocess import (alpha_expansion, check_numbering, cleanup_islands,
                                    graphcut_faces)
from alignerseg.preprocess import PrepConfig, prepare_mesh


def _prepared(jaws, k=0, faces=3000):
    jaw, V, F, cls, Vs, T = jaws[k]
    prep = prepare_mesh(Vs, F, PrepConfig(target_faces=faces), vertex_classes=cls)
    return prep["vertices"].astype(float), prep["faces"].astype(int), prep["labels"].astype(int)


def test_min_cut_is_optimal_on_small_graphs():
    from itertools import product

    from alignerseg.postprocess import min_cut

    rng = np.random.default_rng(7)
    for _ in range(25):
        n = 7
        ei, ej = np.nonzero(np.triu(rng.random((n, n)) < 0.4, 1))
        cap = rng.uniform(0, 1, len(ei))
        src, snk = rng.uniform(0, 2, n), rng.uniform(0, 2, n)

        def cost(x):
            return src[x].sum() + snk[~x].sum() + cap[(~x[ei]) & x[ej]].sum()

        best = min(cost(np.array(b, bool)) for b in product([0, 1], repeat=n))
        assert abs(cost(min_cut(n, src, snk, ei, ej, cap)) - best) < 1e-6


def test_alpha_expansion_matches_brute_force():
    rng = np.random.default_rng(1)
    unary = rng.uniform(0, 2, (5, 3))
    pairs = np.array([[0, 1], [1, 2], [2, 3], [3, 4], [0, 4]])
    w = rng.uniform(0.2, 1.0, 5)
    best = min(
        ((unary[np.arange(5), lab].sum() + (w * (lab[pairs[:, 0]] != lab[pairs[:, 1]])).sum(), tuple(lab))
         for lab in (np.array(np.unravel_index(i, (3,) * 5)) for i in range(3**5))))
    got = alpha_expansion(unary, pairs, w, unary.argmin(1), labels=[0, 1, 2], n_cycles=5)
    e_got = unary[np.arange(5), got].sum() + (w * (got[pairs[:, 0]] != got[pairs[:, 1]])).sum()
    assert e_got <= 2.0 * best[0] + 1e-9  # alpha-expansion is within factor 2 of the optimum


def test_graphcut_and_cleanup_fix_noisy_predictions(jaws):
    V, F, y = _prepared(jaws)
    rng = np.random.default_rng(0)
    logit = np.zeros((len(F), 17))
    logit[np.arange(len(F)), y] = 2.0
    logit += rng.normal(0, 1.0, logit.shape)
    p = np.exp(logit - logit.max(1, keepdims=True))
    p /= p.sum(1, keepdims=True)
    raw = p.argmax(1)
    gc = graphcut_faces(V, F, p, lam=1.0)
    pairs, _ = face_adjacency(F, len(V))
    cl, _ = cleanup_islands(len(F), pairs, gc, face_areas(V, F), min_size=2.0)
    assert accuracy(y, cl) > accuracy(y, raw) + 0.15
    assert accuracy(y, cl) > 0.9


def test_numbering_check_flags_swaps(jaws):
    V, F, y = _prepared(jaws, k=1)
    bc, a = barycenters(V, F), face_areas(V, F)
    assert check_numbering(bc, y, a) == []
    present = [c for c in (3, 5, 4) if (y == c).any()]
    sw = y.copy()
    sw[y == present[0]] = present[-1]
    sw[y == present[-1]] = present[0]
    assert check_numbering(bc, sw, a)


def test_tidy_last_molars():
    from alignerseg.geometry import barycenters, face_adjacency, face_areas, vertex_to_face_labels
    from alignerseg.postprocess import tidy_last_molars
    from alignerseg.synth import generate_jaw

    def jaw(third_molars, seed):
        rng = np.random.default_rng(seed)
        V, F, cls_v, _ = generate_jaw("lower", rng, spacing=0.4, missing_prob=0.0,
                                      third_molar_prob=1.0 if third_molars else 0.0)
        return V, F, vertex_to_face_labels(F, cls_v)

    # a second molar split into "7" + "8" (distal part) is merged back
    V, F, y = jaw(False, 1)
    pairs, ev = face_adjacency(F, len(V))
    c = barycenters(V, F)
    m7 = y == 7
    distal = m7 & (c[:, 1] < np.median(c[m7, 1]))
    split = y.copy()
    split[distal] = 8
    # (synthetic second molars are as big as first molars and their outlines are jagged grid
    #  steps, so the thresholds tuned on clinic scans are loosened here; the logic is tested)
    out, notes = tidy_last_molars(V, F, split, pairs, ev, min_shared_frac=0.15, max_pair_vs_first_molar=1.0)
    assert np.array_equal(out, y) and notes and notes[0]["from"] == 8 and notes[0]["to"] == 7

    # a real third molar is kept
    V, F, y = jaw(True, 2)
    assert (y == 8).any() and (y == 16).any()
    pairs, ev = face_adjacency(F, len(V))
    out, notes = tidy_last_molars(V, F, y, pairs, ev)
    assert np.array_equal(out, y) and not notes

    # a small "8" patch on the gingiva behind the arch becomes gingiva
    V, F, y = jaw(False, 3)
    pairs, ev = face_adjacency(F, len(V))
    c = barycenters(V, F)
    gum = np.nonzero(y == 0)[0]
    far = gum[np.argsort(c[gum, 1])[:1]]                       # most distal gingiva face
    patch = gum[np.linalg.norm(c[gum] - c[far], axis=1) < 1.5]
    assert face_areas(V, F)[patch].sum() < 15.0
    noisy = y.copy()
    noisy[patch] = 8
    out, notes = tidy_last_molars(V, F, noisy, pairs, ev)
    assert np.array_equal(out, y) and notes[0]["to"] == 0
