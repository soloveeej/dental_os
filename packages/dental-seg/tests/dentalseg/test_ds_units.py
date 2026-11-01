"""Unit detection (IN-06): a unit is accepted only when it is the single plausible reading; cm/inch ties
and implausible sizes are refused, never ranked. Every non-mm result is flagged by the pipeline."""

import numpy as np
import pytest

from alignerseg.synth import generate_jaw
from dentalseg.units import CANDIDATES, declared, detect_units, principal_extents


def _arch(jaw="lower", seed=0):
    V, F, _, _ = generate_jaw(jaw, np.random.default_rng(seed))
    return V, F


def _random_pose(V, seed):
    rng = np.random.default_rng(seed)
    q, _ = np.linalg.qr(rng.normal(size=(3, 3)))
    if np.linalg.det(q) < 0:
        q[:, 0] = -q[:, 0]
    return V @ q.T + rng.normal(scale=200.0, size=3)


def _expected(unit, E):
    """Documented behaviour for a scan of true extent E mm (module docstring): the unit, or None."""
    if unit == "cm" and 20 / 2.54 <= E < 20:
        return "inch"                     # documented residual: objects < 20 mm stored in cm read as inch
    if not 20 <= E <= 130:
        return None
    if unit == "cm":
        return None                       # crown-sized as mm (E >= 35) or a tie with inch (E < 35)
    if unit == "inch":
        return "inch" if E < 20 * 2.54 else None
    return unit


@pytest.mark.parametrize("shape", ["full", "half"])
@pytest.mark.parametrize("unit", list(CANDIDATES))
def test_size_sweep_is_never_wrong_and_refuses_only_where_documented(unit, shape):
    V, _ = _arch("lower", 0)
    if shape == "half":
        V = V[V[:, 0] > 5]
    e0 = principal_extents(V)[0]
    for E in np.arange(10.25, 140.0, 1.5):          # steps avoid landing exactly on a bound
        d = detect_units(V * (E / e0) / CANDIDATES[unit])
        assert d.full_arch_like == (shape == "full")
        if E >= 20:
            assert d.unit in (unit, None), (E, d.reason)             # never a wrong unit in scope
        assert d.unit == _expected(unit, E), (E, d.reason)
        if d.unit is None and 20 <= E <= 130:
            assert "declare the unit" in d.reason


@pytest.mark.parametrize("jaw", ["lower", "upper"])
@pytest.mark.parametrize("seed", [0, 1, 2, 3])
@pytest.mark.parametrize("unit", list(CANDIDATES))
def test_synthetic_arches_and_random_poses(jaw, seed, unit):
    V, _ = _arch(jaw, seed)
    E = principal_extents(V)[0]
    want = _expected(unit, E)
    for k in range(3):
        d = detect_units(_random_pose(V / CANDIDATES[unit], seed * 10 + k))
        assert d.unit == want, (E, d.reason)
        if d.unit is not None:
            assert d.scale_to_mm == CANDIDATES[unit] and d.rescaled == (unit != "mm")


def test_small_mm_objects_are_refused_not_rescaled():
    """A crown or die scan in mm (3.5-20 mm) could pass as a cm or inch arch: refuse."""
    V, _ = _arch("lower", 0)
    e0 = principal_extents(V)[0]
    for E in (4.0, 8.0, 12.0, 19.0):
        d = detect_units(V * (E / e0))
        assert d.unit is None and "crown-sized" in d.reason


def test_declared_unit():
    V, _ = _arch("lower", 0)
    d = declared("inch", V / 25.4)
    assert d.unit == "inch" and d.scale_to_mm == 25.4 and "declared" in d.reason
    with pytest.raises(ValueError):
        declared("furlong", V)


@pytest.mark.parametrize("V", [np.zeros((0, 3)), np.zeros((2, 3)), np.zeros((50, 3)),
                               np.full((10, 3), np.nan)])
def test_degenerate_input_is_refused(V):
    assert detect_units(V).unit is None
