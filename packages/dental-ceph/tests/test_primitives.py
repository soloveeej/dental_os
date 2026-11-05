import math

import numpy as np
import pytest

from dentalceph.geometry import primitives as P


def d(deg):
    return np.array([math.cos(math.radians(deg)), math.sin(math.radians(deg))])


def test_norm180_range():
    a = P.norm180(np.array([-180.0, 180.0, 190.0, -190.0, 540.0, 0.0]))
    assert list(a) == [180.0, 180.0, -170.0, 170.0, 180.0, 0.0]


def test_angle3_and_vector_angle():
    assert P.angle3([1, 0], [0, 0], [0, 1]) == pytest.approx(90.0)
    assert P.angle3([1, 0], [0, 0], [-1, 0]) == pytest.approx(180.0)
    assert P.vector_angle([0, 0], [1, 0], [0, 0], [1, 1]) == pytest.approx(45.0)


def test_line_angle_sign_mandibular_plane_below_sn():
    # SN rising 7 deg forward, mandibular plane falling 25 deg forward → + 32
    s, n = np.zeros(2), 70 * d(7)
    go, gn = np.array([0.0, -80.0]), np.array([0.0, -80.0]) + 70 * d(-25)
    assert P.line_angle(s, n, go, gn) == pytest.approx(32.0)
    assert P.line_angle(go, gn, s, n) == pytest.approx(-32.0)


def test_sdist_above_back_to_front_line_is_positive():
    assert P.sdist([5, 2], [0, 0], [10, 0]) == pytest.approx(2.0)
    assert P.sdist([5, -2], [0, 0], [10, 0]) == pytest.approx(-2.0)
    # top-to-bottom line: positive = in front
    assert P.sdist([3, -5], [0, 0], [0, -10]) == pytest.approx(3.0)


def test_proj_and_perp_dist():
    assert P.proj_dist([5, 1], [2, 0], [0, 0], [10, 0]) == pytest.approx(3.0)
    assert P.perp_dist([0, 0], [0, 2], [0, 0], [10, 0]) == pytest.approx(2.0)


@pytest.mark.parametrize("tip_dir,expected", [(-70, 21.0), (-90, 1.0), (-100, -9.0)])
def test_tilt_upper_incisor_crown_forward_is_positive(tip_dir, expected):
    # line N→A going down at 269 deg; upper incisor apex above, tip below
    n, a = np.zeros(2), 60 * d(269)
    apex = np.array([0.0, -50.0])
    tip = apex + 23 * d(tip_dir)
    u, nn = P.line_frame(n, a)
    assert P.tilt(u, nn, apex, tip) == pytest.approx(expected, abs=1e-9)


@pytest.mark.parametrize("tip_dir,expected", [(65, 22.0), (87, 0.0), (100, -13.0)])
def test_tilt_lower_incisor_same_sign_convention(tip_dir, expected):
    # line N→B going down at 267 deg; lower incisor apex below, tip above
    n, b = np.zeros(2), 100 * d(267)
    apex = np.array([0.0, -90.0])
    tip = apex + 21 * d(tip_dir)
    u, nn = P.line_frame(n, b)
    assert P.tilt(u, nn, apex, tip) == pytest.approx(expected, abs=1e-9)


def test_perpendicular_down_frame_points_forward_for_horizontal_line():
    u, n = P.perpendicular_down_frame([0, 0], [10, 0])
    assert np.allclose(u, [0, -1]) and np.allclose(n, [1, 0])


def test_signed_supplement_convex_and_concave():
    g, pog = np.array([0.0, 60.0]), np.array([0.0, -60.0])
    assert P.signed_supplement(g, [10.0, 0.0], pog) == pytest.approx(180 - P.angle3(g, [10.0, 0.0], pog))
    assert P.signed_supplement(g, [10.0, 0.0], pog) > 0
    assert P.signed_supplement(g, [-10.0, 0.0], pog) < 0


def test_intersection_and_parallel_lines():
    x = P.intersection([0, 0], [1, 1], [0, 1], [1, 0])
    assert np.allclose(x, [0.5, 0.5])
    assert np.all(np.isnan(P.intersection([0, 0], [1, 0], [0, 1], [1, 1])))


def test_projection():
    assert np.allclose(P.projection([3, 4], [0, 0], [10, 0]), [3, 0])


def test_batch_shapes():
    rng = np.random.default_rng(1)
    p, q, r = (rng.normal(size=(50, 2)) for _ in range(3))
    out = P.angle3(p, q, r)
    assert out.shape == (50,)
    ref = [P.angle3(p[i], q[i], r[i]) for i in range(50)]
    assert np.allclose(out, ref)


def test_degenerate_line_gives_nan_not_exception():
    assert np.isnan(P.incl([1, 1], [1, 1]))
    assert np.isnan(P.angle3([0, 0], [0, 0], [1, 0]))
