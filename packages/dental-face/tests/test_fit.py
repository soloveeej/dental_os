"""The similarity of point pairs and its guards (the fit to a surface is held by test_register.py)."""
import numpy as np
import pytest

from dentalface import fit as FIT
from dentalface import params as P
from dentalface.synthetic import _rotation


def test_umeyama_recovers_a_known_similarity():
    rng = np.random.default_rng(0)
    pts = rng.normal(size=(40, 3)) * [30, 10, 5]
    R, t, s = _rotation([1, 2, 3], 37.0), np.array([5.0, -7.0, 11.0]), 1.07
    S = FIT.umeyama(pts, s * pts @ R.T + t)
    assert S.scale == pytest.approx(s, abs=1e-12) and np.allclose(S.R, R) and np.allclose(S.t, t)
    rigid = FIT.umeyama(pts, pts @ R.T + t, with_scale=False)
    assert rigid.scale == 1.0 and np.allclose(rigid.R, R)


def test_umeyama_never_gives_a_reflection():
    rng = np.random.default_rng(1)
    pts = rng.normal(size=(60, 3)) * [30, 10, 5]
    S = FIT.umeyama(pts, pts @ FIT.MIRROR)                    # the mirror image has no proper fit
    assert np.linalg.det(S.R) == pytest.approx(1.0)
    assert np.linalg.norm(S.apply(pts) - pts @ FIT.MIRROR, axis=1).max() > 1.0


@pytest.mark.parametrize("n,code", [(2, "too_few_pairs"), (3, "pairs_collinear")])
def test_too_few_or_collinear_pairs_are_no_start(n, code):
    line = np.outer(np.arange(n, dtype=float), [1.0, 2.0, 0.5])
    with pytest.raises(FIT.FitError) as e:
        FIT.start_from_pairs(line, line + 1.0, P.load())
    assert e.value.code == code


def test_points_too_large_to_square_are_refused_without_a_warning():
    """Finite numbers whose squares are not: the fit refuses them in its own word. Before, numpy warned of an
    overflow first - a line with the path of the package's source on the command's screen (the re-check of
    phase 4) - and what came after was the library's to decide."""
    import warnings
    pts = np.array([[0.0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]])
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        # the moving points' own squares, or their products with the fixed ones, are no finite numbers
        for moving, fixed in ((pts * 1e200, pts), (pts * 1e200, pts * 1e200), (pts * 1e150, pts * 1e200)):
            with pytest.raises(FIT.FitError) as e:
                FIT.umeyama(moving, fixed)
            assert e.value.code == "points_degenerate"
        # large is not too large: numbers that can be squared are fitted as any others
        assert FIT.umeyama(pts, pts * 1e100).scale == pytest.approx(1e100)


def test_points_in_one_place_are_refused():
    same = np.ones((5, 3))
    with pytest.raises(FIT.FitError) as e:
        FIT.umeyama(same, same)
    assert e.value.code == "points_coincide"


def test_the_verdict_of_the_two_copies():
    ok = lambda c: {"registered": True, "cost": c, "reason": None}  # noqa: E731
    no = lambda r: {"registered": False, "cost": None, "reason": r}  # noqa: E731
    assert FIT.verdict(ok(0.1), ok(0.3), 0.8) == "given_fits_better"
    assert FIT.verdict(ok(0.3), ok(0.1), 0.8) == "mirrored_copy_fits_better"
    assert FIT.verdict(ok(0.10), ok(0.11), 0.8) == "undetermined"
    assert FIT.verdict(ok(0.1), no("too_few_points"), 0.8) == "given_fits_better"
    assert FIT.verdict(no("too_few_points"), ok(0.1), 0.8) == "mirrored_copy_fits_better"
    # a copy whose fit did not settle says nothing
    assert FIT.verdict(ok(0.1), no("not_converged"), 0.8) == "undetermined"
    assert FIT.verdict(no("not_converged"), ok(0.1), 0.8) == "undetermined"
    assert FIT.verdict(no("too_few_points"), no("too_few_points"), 0.8) == "undetermined"
