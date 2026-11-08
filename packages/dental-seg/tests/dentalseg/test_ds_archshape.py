"""D-44: midline estimators, the hook measure, the second pass and the z-rotation augmentation."""

from __future__ import annotations

import numpy as np
import pytest

from alignerseg.dataset import AugmentConfig, augment
from alignerseg.geometry import vertex_to_face_labels
from alignerseg.synth import generate_jaw
from dentalseg import archshape as ash
from dentalseg import pipeline as pl


@pytest.fixture(scope="module")
def jaw():
    V, F, cls, _ = generate_jaw("lower", np.random.default_rng(21), missing_prob=0.0, third_molar_prob=0.0)
    return V, F, vertex_to_face_labels(F, cls)


def _onehot(fc):
    p = np.full((len(fc), 17), 0.01)
    p[np.arange(len(fc)), fc] = 0.84
    return p / p.sum(1, keepdims=True)


def test_tooth_types_merge_sides():
    p = np.zeros((3, 17))
    p[0, 0] = 1.0
    p[1, 1], p[1, 9], p[1, 0] = 0.3, 0.3, 0.4     # a central incisor whose side is uncertain
    p[2, 12], p[2, 0] = 0.6, 0.4
    assert ash.tooth_types(p).tolist() == [0, 1, 4]


@pytest.mark.parametrize("method", ["incisor_contact", "central_area_median"])
def test_midline_estimators_find_a_shifted_midline(jaw, method):
    V, F, fc = jaw
    est0 = ash.midline_offset(V, F, fc, _onehot(fc), "lower", method)
    assert abs(est0["offset_mm"]) < 0.8                      # synthetic arches are built around x = 0
    shifted = V + np.array([3.5, 0.0, 0.0])                    # the frame misses the dental midline by 3.5 mm
    est = ash.midline_offset(shifted, F, fc, _onehot(fc), "lower", method)
    assert abs(est["offset_mm"] - 3.5 - est0["offset_mm"]) < 0.3


def test_central_area_median_refuses_a_single_incisor(jaw):
    V, F, fc = jaw
    fc2 = fc.copy()
    fc2[fc2 == 9] = 10                                          # one central incisor relabelled
    est = ash.midline_offset(V, F, fc2, _onehot(fc2), "lower", "central_area_median")
    assert est["offset_mm"] is None and "not a pair" in est["reason"]
    assert ash.midline_offset(V, F, fc2, _onehot(fc2), "lower", "incisor_contact")["offset_mm"] is None


def test_hook_measure(jaw):
    V, F, fc = jaw
    u = ash.arch_end_angle(V, F, fc)
    assert u["n_teeth"] == 14 and u["end_angle_deg"] < 60
    # bend the +x posterior segment by 90 degrees around its canine: a hook
    cen = {c: V[np.unique(F[fc == c])].mean(0) for c in (3,)}
    pivot = cen[3]
    post = np.isin(np.arange(len(V)), np.unique(F[np.isin(fc, [4, 5, 6, 7])]))
    R = np.array([[0.0, -1.0, 0.0], [1.0, 0.0, 0.0], [0.0, 0.0, 1.0]])
    Vh = V.copy()
    Vh[post] = (V[post] - pivot) @ R.T + pivot
    h = ash.arch_end_angle(Vh, F, fc)
    assert h["end_angle_deg"] > u["end_angle_deg"] + 45
    order = ash.arch_order(np.array([[0, 0], [1, 0.1], [2, 0], [3, 0.1], [1.5, 1.0]], float))
    assert order[0] in (0, 3) and sorted(order) == [0, 1, 2, 3, 4]


class Recorder:
    """Returns a result whose midline sits at x = +3 mm until the frame is shifted by that much."""

    def __init__(self, jaw):
        self.V, self.F, self.fc = jaw
        self.calls = []

    def predict(self, V, F, jaw, name="scan", flip_occlusal=False, flip_anterior=False, x_shift_mm=0.0):
        self.calls.append(x_shift_mm)
        Vd = self.V + np.array([3.0 - x_shift_mm, 0.0, 0.0])
        return {"labels": np.zeros(1, np.int64), "report": {"teeth": [], "flags": [], "orientation": {}},
                "decimated": {"vertices": Vd, "faces": self.F, "classes": self.fc, "probs": _onehot(self.fc)}}


def test_second_pass_runs_only_when_asked_and_needed(jaw):
    m = Recorder(jaw)
    try:
        res, *_ = pl.predict_with_candidates(m, None, None, "lower", "X")
        assert m.calls == [0.0] and "midline" not in res["report"] and res["report"]["arch_shape"]["n_teeth"] == 14
        pl.MIDLINE.update(method="central_area_median", min_shift_mm=1.0)
        m.calls.clear()
        res, *_ = pl.predict_with_candidates(m, None, None, "lower", "X")
        assert len(m.calls) == 2 and abs(m.calls[1] - 3.0) < 0.8
        assert res["report"]["midline"]["second_pass"] and "re-centred" in res["report"]["auto_fixes"][0]
        pl.MIDLINE.update(min_shift_mm=5.0)                     # a smaller offset than the limit: one pass
        m.calls.clear()
        res, *_ = pl.predict_with_candidates(m, None, None, "lower", "X")
        assert len(m.calls) == 1 and res["report"]["midline"]["second_pass"] is False
    finally:
        pl.MIDLINE.update(method=None, min_shift_mm=1.0)


def test_z_rotation_augmentation():
    V = np.array([[10.0, 0.0, 0.0], [0.0, 10.0, 1.0], [0.0, 0.0, 2.0]])
    F, y = np.array([[0, 1, 2]]), np.array([3])
    ac = AugmentConfig(rotate_deg=0.0, scale=0.0, translate_mm=0.0, jitter_mm=0.0, crop_prob=0.0, rotate_z_deg=90.0)
    angles = []
    for s in range(20):
        V2, _, _ = augment(V, F, y, ac, np.random.default_rng(s))
        assert np.allclose(V2[:, 2], V[:, 2]) and np.allclose(np.linalg.norm(V2[:, :2], axis=1), np.linalg.norm(V[:, :2], axis=1))
        angles.append(np.degrees(np.arctan2(V2[0, 1], V2[0, 0])))
    assert max(np.abs(angles)) <= 90.0 + 1e-6 and np.ptp(angles) > 60
    V3, _, _ = augment(V, F, y, AugmentConfig(rotate_deg=0.0, scale=0.0, translate_mm=0.0, jitter_mm=0.0, crop_prob=0.0),
                       np.random.default_rng(0))
    assert np.allclose(V3, V)                                   # off by default: the baseline recipe is unchanged
