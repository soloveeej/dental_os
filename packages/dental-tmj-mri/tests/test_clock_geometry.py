"""ADR-0001: clock angle in patient coordinates; anterior is positive for both joints."""

import math

import numpy as np
import pytest

from tmjmri.rules import geometry as g


def _oblique_sagittal_normal(side: str, tilt_deg: float = 20.0) -> np.ndarray:
    """Normal of an oblique-sagittal slice rotated about the vertical axis (LPS)."""
    t = math.radians(tilt_deg)
    sign = 1.0 if side == "R" else -1.0
    return np.array([math.cos(t), sign * math.sin(t), 0.0])


def _point_at(center, up, ant, theta_deg, r=5.0):
    th = math.radians(theta_deg)
    return np.asarray(center) + r * (math.cos(th) * up + math.sin(th) * ant)


@pytest.mark.parametrize("side", ["R", "L"])
@pytest.mark.parametrize("theta", [0.0, 15.0, -15.0, 40.0, -70.0])
def test_angle_round_trip_and_side_independence(side, theta):
    n = _oblique_sagittal_normal(side)
    x0 = -50.0 if side == "R" else 50.0          # LPS: right joint has negative x
    center = np.array([x0, 10.0, -20.0])
    up, ant = g.frame_slice_vertical(n)
    assert ant[1] < 0, "anterior must point to -y (towards the face)"
    p = _point_at(center, up, ant, theta)
    assert g.clock_angle_deg(center, p, up, ant) == pytest.approx(theta, abs=1e-9)


def test_mirrored_left_joint_gives_same_anterior_angle():
    nR = _oblique_sagittal_normal("R")
    upR, antR = g.frame_slice_vertical(nR)
    cR = np.array([-50.0, 5.0, 0.0])
    pR = cR + np.array([0.0, -3.0, 4.0])          # anterior-superior of the centre
    mirror = np.diag([-1.0, 1.0, 1.0])            # left-right mirror in LPS
    nL = mirror @ nR
    upL, antL = g.frame_slice_vertical(nL)
    a_right = g.clock_angle_deg(cR, pR, upR, antR)
    a_left = g.clock_angle_deg(mirror @ cR, mirror @ pR, upL, antL)
    assert a_right > 0 and a_left == pytest.approx(a_right)


def test_clock_strings():
    assert g.angle_to_clock(0) == "12:00"
    assert g.angle_to_clock(15) == "11:30"
    assert g.angle_to_clock(-15) == "12:30"
    assert g.angle_to_clock(90) == "9:00"
    assert g.angle_to_clock(-90) == "3:00"
    for clock in ("11:30", "12:30", "12:00", "10:00", "1:15"):
        assert g.angle_to_clock(g.clock_to_angle(clock)) == clock
    assert g.clock_to_angle("11:30") == pytest.approx(15.0)
    assert g.clock_to_angle("12:30") == pytest.approx(-15.0)


def test_frankfort_and_condyle_eminence_frames():
    n = _oblique_sagittal_normal("R", 0.0)        # true sagittal: normal = +x
    porion = np.array([-50.0, 30.0, 0.0])
    orbitale = np.array([-50.0, -40.0, 0.0])      # FH horizontal in this synthetic head
    up, ant = g.frame_frankfort_perpendicular(n, porion, orbitale)
    assert up == pytest.approx(np.array([0.0, 0.0, 1.0]))
    assert ant == pytest.approx(np.array([0.0, -1.0, 0.0]))
    center = np.array([-50.0, 0.0, 0.0])
    apex = np.array([-50.0, -10.0, -5.0])          # eminence anterior-inferior of the condyle
    up2, _ = g.frame_condyle_eminence(n, center, apex, "perpendicular")
    assert up2[2] > 0 and float(np.dot(up2, apex - center)) == pytest.approx(0.0, abs=1e-9)
    with pytest.raises(g.GeometryError):
        g.frame_condyle_eminence(n, center, apex, "unspecified")


def test_axial_slice_has_no_vertical_reference():
    with pytest.raises(g.GeometryError):
        g.frame_slice_vertical([0.0, 0.0, 1.0])


def test_slice_normal_from_iop():
    # Sagittal: rows along +y (posterior), columns along -z (inferior)
    n = g.slice_normal([0, 1, 0, 0, 0, -1])
    assert abs(n[0]) == pytest.approx(1.0)
