import numpy as np

from alignerseg.fdi import NUM_CLASSES, class_to_fdi, fdi_to_class
from alignerseg.numbering import MD_WIDTH_MM, NumberingConfig, renumber_teeth


def _arch(jaw, missing=(), open_space=True, scale=0.92, depth=7.0, wide=None):
    """Flat synthetic arch in the canonical frame: one rectangle of triangles per tooth along
    y = 30 - 0.035 x^2, laid out from the midline; missing teeth leave a space (open_space)
    or none. Returns V, F, face classes (true numbering)."""
    xs = np.linspace(0, 60, 6001)
    ys = 30 - 0.035 * xs ** 2
    s = np.concatenate([[0], np.cumsum(np.hypot(np.diff(xs), np.diff(ys)))])
    V, F, lab = [], [], []
    quadrants = {"upper": (1, 2), "lower": (3, 4)}[jaw]    # -x side first, then +x side (fdi.py)
    for side, quad in zip((-1, 1), quadrants):
        pos = 0.15
        for tooth in range(1, 9):
            fdi = quad * 10 + tooth
            w = MD_WIDTH_MM[jaw][tooth - 1] * scale * (wide.get(fdi, 1.0) if wide else 1.0)
            if fdi in missing:
                pos += (w + 0.3) if open_space else 0.0
                continue
            if tooth == 8:
                break                                        # no third molars
            a, b = pos, pos + w
            pos = b + 0.3
            ts = np.linspace(a, b, 6)
            for k in range(5):
                (x0, y0), (x1, y1) = [(np.interp(t, s, xs), np.interp(t, s, ys)) for t in ts[k:k + 2]]
                nx, ny = -(y1 - y0), (x1 - x0)
                nn = np.hypot(nx, ny)
                nx, ny = nx / nn * depth / 2, ny / nn * depth / 2
                quad_pts = [(x0 - nx, y0 - ny), (x1 - nx, y1 - ny), (x1 + nx, y1 + ny), (x0 + nx, y0 + ny)]
                base = len(V)
                V += [(side * px, py, 1.0) for px, py in quad_pts]
                F += [(base, base + 1, base + 2), (base, base + 2, base + 3)]
                lab += [int(fdi_to_class(np.array([fdi]), jaw)[0])] * 2
    base = len(V)                                             # a little gingiva far away
    V += [(-5, -40, 0), (5, -40, 0), (0, -30, 0)]
    F += [(base, base + 1, base + 2)]
    lab += [0]
    return np.array(V, float), np.array(F), np.array(lab)


def _net(lab, shift=None, conf=0.85):
    """Network-like probabilities; ``shift`` {true class: predicted class} imitates the error."""
    probs = np.full((len(lab), NUM_CLASSES), 0.002)
    out = lab.copy()
    for c in np.unique(lab):
        m = lab == c
        tgt = (shift or {}).get(int(c), int(c))
        out[m] = tgt
        probs[m, tgt] += conf
        probs[m, c] += 1 - conf if tgt != c else 0.1
    return out, probs / probs.sum(1, keepdims=True)


def _fdis(lab, jaw):
    return sorted(int(x) for x in np.unique(class_to_fdi(lab[lab > 0], jaw)))


def _cls(jaw, mapping):
    return {int(fdi_to_class(np.array([a]), jaw)[0]): int(fdi_to_class(np.array([b]), jaw)[0])
            for a, b in mapping.items()}


def test_full_arch_is_kept():
    for jaw in ("upper", "lower"):
        V, F, true = _arch(jaw)
        lab, probs = _net(true)
        out, _, info = renumber_teeth(V, F, lab, probs, jaw)
        assert not info["applied"] and np.array_equal(out, lab)
        assert info["margin"] > 4


def test_missing_premolar_with_space_and_shifted_numbers():
    V, F, true = _arch("upper", missing={14})
    lab, probs = _net(true, _cls("upper", {15: 14, 16: 15, 17: 16}))
    assert _fdis(lab, "upper") == [11, 12, 13, 14, 15, 16, 21, 22, 23, 24, 25, 26, 27]
    out, new_probs, info = renumber_teeth(V, F, lab, probs, "upper")
    assert info["applied"]
    assert _fdis(out, "upper") == [11, 12, 13, 15, 16, 17, 21, 22, 23, 24, 25, 26, 27]
    assert np.array_equal(out, true)
    assert np.array_equal(new_probs.argmax(1), out)          # probabilities follow the labels


def test_missing_tooth_with_correct_numbers_is_kept():
    V, F, true = _arch("upper", missing={14})
    lab, probs = _net(true)
    out, _, info = renumber_teeth(V, F, lab, probs, "upper")
    assert not info["applied"] and np.array_equal(out, lab)


def test_unerupted_second_molars_premolars_called_molars():
    V, F, true = _arch("lower", missing={37, 47})
    lab, probs = _net(true, _cls("lower", {35: 36, 36: 37, 45: 46, 46: 47}))
    out, _, info = renumber_teeth(V, F, lab, probs, "lower")
    assert info["applied"] and np.array_equal(out, true)


def test_merged_teeth_are_left_alone():
    V, F, true = _arch("upper", wide={16: 2.0})
    lab, probs = _net(true)
    out, _, info = renumber_teeth(V, F, lab, probs, "upper")
    assert not info["applied"] and "wide" in info["reason"]


def test_min_gain_keeps_network_when_unsure():
    V, F, true = _arch("upper", missing={14})
    lab, probs = _net(true, _cls("upper", {15: 14, 16: 15, 17: 16}))
    out, _, info = renumber_teeth(V, F, lab, probs, "upper", NumberingConfig(min_gain=1e6))
    assert not info["applied"] and np.array_equal(out, lab) and info["gain"] > 0


def test_inconsistent_order_with_sweeping_changes_is_not_applied():
    V, F, true = _arch("lower")
    mirror = {c: (c + 8 if c <= 8 else c - 8) for c in range(1, 17)}   # sides swapped
    lab, probs = _net(true, mirror, conf=0.99)
    out, _, info = renumber_teeth(V, F, lab, probs, "lower")
    assert not info["applied"] and np.array_equal(out, lab)
