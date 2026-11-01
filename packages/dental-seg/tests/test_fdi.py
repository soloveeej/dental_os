import numpy as np

from alignerseg.fdi import (IGNORE, PALETTE, arch_index, class_to_fdi, classes_from_colors,
                            colors_for_classes, fdi_to_class)

UPPER = [0] + [q * 10 + t for q in (1, 2) for t in range(1, 9)]
LOWER = [0] + [q * 10 + t for q in (3, 4) for t in range(1, 9)]


def test_round_trip_both_jaws():
    for jaw, codes in (("upper", UPPER), ("lower", LOWER)):
        cls = fdi_to_class(codes, jaw)
        assert sorted(cls.tolist()) == list(range(17))
        assert class_to_fdi(cls, jaw).tolist() == codes


def test_sides_follow_canonical_frame():
    # +x side: patient's right on the lower jaw (4x), patient's left on the upper jaw (2x)
    assert fdi_to_class([41, 31], "lower").tolist() == [1, 9]
    assert fdi_to_class([21, 11], "upper").tolist() == [1, 9]


def test_foreign_and_deciduous_codes():
    assert fdi_to_class([21, 99, 55], "lower").tolist() == [IGNORE, IGNORE, IGNORE]
    assert fdi_to_class([55, 65], "upper", deciduous="position").tolist() == [13, 5]


def test_arch_index_order():
    order = [8, 7, 6, 5, 4, 3, 2, 1, 9, 10, 11, 12, 13, 14, 15, 16]
    assert arch_index(order).tolist() == list(range(16))


def test_colour_round_trip_with_paint_noise():
    cls = np.arange(17)
    col = colors_for_classes(cls).astype(int) + np.random.default_rng(0).integers(-20, 21, (17, 3))
    assert classes_from_colors(np.clip(col, 0, 255)).tolist() == cls.tolist()
    assert len({tuple(c) for c in PALETTE}) == 17
