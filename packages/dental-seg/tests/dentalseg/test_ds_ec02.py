"""EC-02 (G-56, audit P2-07): ``tidy_last_molars`` stays on. Every change it makes takes a tooth away, so the scan
gets a review flag (``numbering_uncertain``) naming the change - a real 7 or 8 never goes away silently - and a real
third molar is left alone. The thresholds are not touched here (synthetic crowns are loosened as in
``tests/test_postprocess.py``); the real-scan rows of EC-02 run in the edge-case suite on the pod."""

import numpy as np
import pytest

from alignerseg.fdi import class_to_fdi
from alignerseg.geometry import barycenters, face_adjacency, face_areas, vertex_to_face_labels
from alignerseg.postprocess import tidy_flags, tidy_last_molars
from alignerseg.synth import generate_jaw
from dentalseg.document import map_v1_flags


def _jaw(third_molars: bool, seed: int, jaw: str = "lower"):
    V, F, cls_v, _ = generate_jaw(jaw, np.random.default_rng(seed), spacing=0.4, missing_prob=0.0,
                                  third_molar_prob=1.0 if third_molars else 0.0)
    return V, F, cls_v, vertex_to_face_labels(F, cls_v)


def _split_second_molar(V, F, y):
    """The distal half of the "7" called "8": the network's usual slip at the back of the arch."""
    c = barycenters(V, F)
    m7 = y == 7
    split = y.copy()
    split[m7 & (c[:, 1] < np.median(c[m7, 1]))] = 8
    return split


def _fdi(c, jaw):
    return int(class_to_fdi(np.array([c]), jaw)[0])


@pytest.mark.parametrize("jaw", ["lower", "upper"])
def test_a_real_third_molar_is_kept_and_nothing_is_flagged(jaw):
    V, F, _, y = _jaw(True, 2, jaw)
    assert (y == 8).any() and (y == 16).any()
    pairs, ev = face_adjacency(F, len(V))
    out, notes = tidy_last_molars(V, F, y, pairs, ev)
    assert np.array_equal(out, y) and notes == [] and tidy_flags(notes, jaw) == []


def test_a_merged_split_molar_is_flagged_for_review():
    V, F, _, y = _jaw(False, 1)
    pairs, ev = face_adjacency(F, len(V))
    out, notes = tidy_last_molars(V, F, _split_second_molar(V, F, y), pairs, ev,
                                  min_shared_frac=0.15, max_pair_vs_first_molar=1.0)
    assert np.array_equal(out, y) and [(n["from"], n["to"]) for n in notes] == [(8, 7)]
    (text,) = tidy_flags(notes, "lower")
    assert text.startswith(f"last molars tidied ({_fdi(8, 'lower')} -> {_fdi(7, 'lower')})") and "tooth count" in text
    (flag,) = map_v1_flags([text], {})
    assert (flag["code"], flag["severity"], flag["target"]) == ("numbering_uncertain", "review", "scan")


@pytest.mark.parametrize("jaw", ["lower", "upper"])
def test_the_flag_names_the_teeth_of_either_jaw(jaw):
    notes = [{"from": 8, "to": 7, "reason": "split"}, {"from": 16, "to": 0, "reason": "patch"}]
    (text,) = tidy_flags(notes, jaw)
    assert f"({_fdi(8, jaw)} -> {_fdi(7, jaw)}, {_fdi(16, jaw)} -> gingiva)" in text
    assert {_fdi(8, jaw), _fdi(16, jaw)} == ({18, 28} if jaw == "upper" else {38, 48})


def test_a_patch_turned_to_gingiva_is_flagged_too():
    V, F, _, y = _jaw(False, 3)
    pairs, ev = face_adjacency(F, len(V))
    c = barycenters(V, F)
    gum = np.nonzero(y == 0)[0]
    far = gum[np.argsort(c[gum, 1])[:1]]                       # the most distal gingiva face
    patch = gum[np.linalg.norm(c[gum] - c[far], axis=1) < 1.5]
    assert face_areas(V, F)[patch].sum() < 15.0
    noisy = y.copy()
    noisy[patch] = 8
    out, notes = tidy_last_molars(V, F, noisy, pairs, ev)
    assert np.array_equal(out, y)
    (text,) = tidy_flags(notes, "lower")
    assert f"{_fdi(8, 'lower')} -> gingiva" in text


def test_the_predictor_report_carries_the_flag_and_the_fix():
    """The wiring: ``Predictor._report`` lists the change among the automatic fixes and raises the flag."""
    pytest.importorskip("torch")                      # alignerseg.infer imports torch
    from alignerseg.canonical import estimate_frame
    from alignerseg.fdi import NUM_CLASSES
    from alignerseg.infer import InferConfig, Predictor

    V, F, cls_v, y = _jaw(False, 1)
    p = object.__new__(Predictor)                     # no network: the report is built from given labels
    p.cfg = InferConfig()
    notes = [{"from": 8, "to": 7, "reason": "one crown split in two (test)"}]
    clean = {"tidy": notes, "removed_tooth_pieces": [], "numbering": {}}
    rep = p._report("DEMOTIDY_lower", "lower", V, F, cls_v, class_to_fdi(cls_v, "lower"),
                    np.eye(NUM_CLASSES)[y], y, V, F, estimate_frame(V, F), clean)
    assert any(f.startswith(f"last molars tidied ({_fdi(8, 'lower')} -> {_fdi(7, 'lower')})") for f in rep["flags"])
    assert rep["needs_review"] and any("one crown split in two" in x for x in rep["auto_fixes"])
    clean["tidy"] = []
    rep = p._report("DEMOTIDY_lower", "lower", V, F, cls_v, class_to_fdi(cls_v, "lower"),
                    np.eye(NUM_CLASSES)[y], y, V, F, estimate_frame(V, F), clean)
    assert not any(f.startswith("last molars tidied") for f in rep["flags"])
