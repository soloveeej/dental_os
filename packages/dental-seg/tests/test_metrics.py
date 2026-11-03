import numpy as np

from alignerseg.fdi import class_to_fdi
from alignerseg.io import instances_from_labels
from alignerseg.metrics import (boundary_distance, miou, miou_fdi, official_3dteethseg,
                                tooth_identification)


def test_perfect_prediction(jaws):
    jaw, V, F, cls, Vs, T = jaws[0]
    fdi = class_to_fdi(cls, jaw)
    assert miou(cls, cls) == 1.0
    assert miou_fdi(fdi, fdi) == 1.0
    assert tooth_identification(fdi, fdi)["rate"] == 1.0
    bd = boundary_distance(V, F, fdi, fdi)
    assert bd["assd_mm"] == 0.0
    off = official_3dteethseg(V, fdi, instances_from_labels(fdi), fdi, instances_from_labels(fdi))
    assert off["TSA"] == 1.0 and off["TIR"] == 1.0 and off["TLA"] == 0.0


def test_swapped_teeth_lose_identification(jaws):
    jaw, V, F, cls, Vs, T = jaws[0]
    fdi = class_to_fdi(cls, jaw)
    teeth = [c for c in np.unique(fdi) if c]
    a, b = teeth[0], teeth[1]
    pred = fdi.copy()
    pred[fdi == a], pred[fdi == b] = b, a
    tid = tooth_identification(fdi, pred)
    assert tid["identified"] == len(teeth) - 2
    assert sorted(tid["missed"]) == sorted([int(a), int(b)])


def test_boundary_shift_is_measured_in_mm(jaws):
    jaw, V, F, cls, Vs, T = jaws[0]
    fdi = class_to_fdi(cls, jaw)
    # grow every tooth by its one-ring: boundary moves by about one edge length (~0.55 mm)
    from alignerseg.geometry import unique_edges

    e = unique_edges(F)
    grown = fdi.copy()
    for i, j in ((0, 1), (1, 0)):
        m = (fdi[e[:, i]] > 0) & (fdi[e[:, j]] == 0)
        grown[e[m, j]] = fdi[e[m, i]]
    bd = boundary_distance(V, F, fdi, grown)
    assert 0.2 < bd["assd_mm"] < 1.0
