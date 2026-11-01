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


def test_frankfort_frame():
    n = _oblique_sagittal_normal("R", 0.0)        # true sagittal: normal = +x
    porion = np.array([-50.0, 30.0, 0.0])
    orbitale = np.array([-50.0, -40.0, 0.0])      # FH horizontal in this synthetic head
    up, ant = g.frame_frankfort_perpendicular(n, porion, orbitale)
    assert up == pytest.approx(np.array([0.0, 0.0, 1.0]))
    assert ant == pytest.approx(np.array([0.0, -1.0, 0.0]))


def test_condylar_centre_from_superior_contour():
    # Decision 2026-10-31: centre of the circle fitted to the superior contour of the head.
    n = _oblique_sagittal_normal("R", 0.0)
    centre, r = np.array([-50.0, 2.0, -18.0]), 5.0
    up, ant = g.frame_slice_vertical(n)
    contour = [centre + r * (math.cos(math.radians(t)) * up + math.sin(math.radians(t)) * ant)
               for t in range(-70, 71, 10)]        # upper arc only
    c_fit, r_fit = g.fit_circle(contour, n)
    assert c_fit == pytest.approx(centre, abs=1e-6) and r_fit == pytest.approx(r, abs=1e-6)
    with pytest.raises(g.GeometryError):
        g.fit_circle(contour[:2], n)


def _eminence_scene():
    """True sagittal right joint: fossa roof above, eminence base anterior-inferior."""
    n = _oblique_sagittal_normal("R", 0.0)
    centre = np.array([-50.0, 0.0, 0.0])
    fossa = np.array([-50.0, 0.0, 8.0])            # 12:00 point of the fossa roof
    base = np.array([-50.0, -8.0, 0.0])            # lowest posterior point of the eminence base
    return n, centre, fossa, base


def test_eminence_slope_perpendicular_through_centre():
    # Construction of 2026-10-31 (superseded on 2026-11-01, still selectable): vertex = centre.
    n, centre, fossa, base = _eminence_scene()
    f = g.frame_eminence_slope_perpendicular(n, fossa, base, centre, construction="through_condyle_centre")
    slope = base - fossa
    assert float(np.dot(f.up, slope)) == pytest.approx(0.0, abs=1e-9) and f.up[2] > 0
    assert f.vertex == pytest.approx(centre)
    # slope runs down and forward at 45 deg, so its perpendicular leans 45 deg forward:
    # a posterior band straight above the centre is 45 deg BEHIND this reference
    pb = centre + np.array([0.0, 0.0, 5.0])
    assert f.angle_deg(pb) == pytest.approx(-45.0)


def _shaefer_scene():
    """Right joint, condyle seated posteriorly, so the centre is off the perpendicular."""
    n, _, fossa, base = _eminence_scene()
    return n, np.array([-50.0, 3.0, -1.0]), 5.0, fossa, base


def test_shaefer_reference_point_is_where_the_midpoint_perpendicular_meets_the_condyle():
    # Shaefer et al. 2012, section 2.1 (decision 2026-11-01): perpendicular from the midpoint of
    # the fossa-eminence line; reference point = its intersection with the condylar surface.
    n, centre, r, fossa, base = _shaefer_scene()
    f = g.frame_eminence_slope_perpendicular(n, fossa, base, centre, condyle_radius_mm=r,
                                             construction="segment_midpoint")
    mid = (fossa + base) / 2.0
    assert np.linalg.norm(f.vertex - centre) == pytest.approx(r)                  # on the surface
    assert np.linalg.norm(np.cross(f.vertex - mid, f.up)) == pytest.approx(0.0, abs=1e-9)  # on (b)
    assert float(np.dot(f.up, base - fossa)) == pytest.approx(0.0, abs=1e-9) and f.up[2] > 0
    assert float(np.dot(f.vertex - centre, f.up)) > 0                              # superior surface
    assert f.vertex[1] < centre[1]                                                 # anterior part
    # section 2.4.1: the angle between (b) and the line to the posterior band, > 0 = anterior
    on_b = f.vertex + 3.0 * f.up
    assert f.angle_deg(on_b) == pytest.approx(0.0, abs=1e-9)
    assert f.angle_deg(on_b + 0.5 * f.anterior) > 0 > f.angle_deg(on_b - 0.5 * f.anterior)


def test_shaefer_construction_is_not_the_through_centre_one():
    n, centre, r, fossa, base = _shaefer_scene()
    mid_f = g.frame_eminence_slope_perpendicular(n, fossa, base, centre, condyle_radius_mm=r,
                                                 construction="segment_midpoint")
    cen_f = g.frame_eminence_slope_perpendicular(n, fossa, base, centre, construction="through_condyle_centre")
    # the line (b) through the reference point lies anterior of the parallel through the centre
    offset = float(np.dot(mid_f.vertex - centre, cen_f.anterior))
    assert offset > 0.5
    pb = centre + 6.0 * cen_f.up + 0.5 * offset * cen_f.anterior    # between the two lines
    assert cen_f.angle_deg(pb) > 0 > mid_f.angle_deg(pb)


def test_shaefer_angle_does_not_depend_on_the_side():
    n, centre, r, fossa, base = _shaefer_scene()
    mirror = np.diag([-1.0, 1.0, 1.0])
    pb = centre + np.array([0.0, -2.0, 5.5])
    right = g.frame_eminence_slope_perpendicular(n, fossa, base, centre, condyle_radius_mm=r,
                                                 construction="segment_midpoint").angle_deg(pb)
    left = g.frame_eminence_slope_perpendicular(mirror @ n, mirror @ fossa, mirror @ base, mirror @ centre,
                                                condyle_radius_mm=r,
                                                construction="segment_midpoint").angle_deg(mirror @ pb)
    assert left == pytest.approx(right) and right != pytest.approx(0.0)


def test_shaefer_construction_refuses_what_it_cannot_build():
    n, centre, r, fossa, base = _shaefer_scene()
    with pytest.raises(g.GeometryError):          # the radius is needed
        g.frame_eminence_slope_perpendicular(n, fossa, base, centre, construction="segment_midpoint")
    with pytest.raises(g.GeometryError):          # the perpendicular misses a tiny condyle
        g.frame_eminence_slope_perpendicular(n, fossa, base, centre + np.array([0.0, 20.0, 0.0]),
                                             condyle_radius_mm=1.0, construction="segment_midpoint")
    with pytest.raises(g.GeometryError):
        g.frame_eminence_slope_perpendicular(n, fossa, base, centre, construction="other")
    with pytest.raises(TypeError):                # no default construction
        g.frame_eminence_slope_perpendicular(n, fossa, base, centre)


def _plane_basis(n):
    """In-plane (anterior, superior) unit vectors, computed here independently of the module."""
    n = np.asarray(n, float) / np.linalg.norm(n)
    sup = np.array([0.0, 0.0, 1.0]) - n[2] * n
    sup /= np.linalg.norm(sup)
    ant = np.array([0.0, -1.0, 0.0]) - (-n[1]) * n
    ant -= np.dot(ant, sup) * sup
    return ant / np.linalg.norm(ant), sup


def _shaefer_2d(F, E, r, P):
    """Shaefer et al. 2012 in 2-D (anterior, superior) coordinates, condylar centre at (0, 0):
    perpendicular from the midpoint of F-E, superior intersection with the circle, angle of P
    there between the perpendicular and the line to P (positive = anterior)."""
    F, E, P = (np.asarray(v, float) for v in (F, E, P))
    s = (E - F) / np.linalg.norm(E - F)
    up = np.array([-s[1], s[0]])                       # rotated towards superior
    M = (F + E) / 2.0
    b, c = float(np.dot(M, up)), float(np.dot(M, M)) - r * r
    if b * b - c < 0:
        return None, None                              # (b) misses the condyle
    V = M + (-b + math.sqrt(b * b - c)) * up
    d = P - V
    return V, math.degrees(math.atan2(float(np.dot(d, s)), float(np.dot(d, up))))


def test_shaefer_construction_matches_an_independent_2d_computation_on_oblique_slices():
    rng = np.random.default_rng(20261101)
    checked = 0
    for _ in range(300):
        side = rng.choice(["R", "L"])
        tilt, roll = math.radians(rng.uniform(-35, 35)), math.radians(rng.uniform(-15, 15))
        sign = 1.0 if side == "R" else -1.0
        n = np.array([math.cos(tilt) * math.cos(roll), sign * math.sin(tilt), math.sin(roll)])
        if rng.random() < 0.5:
            n = -n                                     # either orientation of the normal
        ant, sup = _plane_basis(n)
        r = rng.uniform(3.5, 7.5)
        F2 = np.array([rng.uniform(-1.5, 1.5), r + rng.uniform(1.5, 5.0)])
        E2 = F2 + np.array([rng.uniform(6.0, 13.0), -rng.uniform(4.0, 11.0)])
        P2 = np.array([rng.uniform(-4.0, 4.0), r + rng.uniform(0.5, 3.0)])
        V2, angle2 = _shaefer_2d(F2, E2, r, P2)
        if V2 is None or V2[1] <= 0 or np.linalg.norm(P2 - V2) < 0.2:
            continue                                   # not constructible / degenerate: tested elsewhere
        centre = np.array([sign * -50.0, rng.uniform(-5, 5), rng.uniform(-25, -15)])
        lift = lambda q, off=0.0: centre + q[0] * ant + q[1] * sup + off * n      # noqa: E731
        offs = rng.uniform(-1.5, 1.5, size=3)         # landmarks slightly off the slice plane
        f = g.frame_eminence_slope_perpendicular(n, lift(F2, offs[0]), lift(E2, offs[1]), centre,
                                                 condyle_radius_mm=r, construction="segment_midpoint")
        assert f.vertex == pytest.approx(lift(V2), abs=1e-9)
        assert f.angle_deg(lift(P2, offs[2])) == pytest.approx(angle2, abs=1e-9)
        checked += 1
    assert checked > 250


def test_shaefer_construction_refuses_implausible_geometry():
    n, centre, r, fossa, base = _shaefer_scene()
    with pytest.raises(g.GeometryError, match="anterior and inferior"):     # base behind the fossa point
        g.frame_eminence_slope_perpendicular(n, base, fossa, centre, condyle_radius_mm=r,
                                             construction="segment_midpoint")
    with pytest.raises(g.GeometryError, match="anterior and inferior"):     # vertical (a): (b) undefined
        g.frame_eminence_slope_perpendicular(n, fossa, fossa - np.array([0.0, 0.0, 8.0]), centre,
                                             condyle_radius_mm=r, construction="segment_midpoint")
    with pytest.raises(g.GeometryError, match="superior surface"):          # meets the lower half only
        g.frame_eminence_slope_perpendicular(n, fossa, base, np.array([-50.0, 1.0, 4.5]),
                                             condyle_radius_mm=r, construction="segment_midpoint")
    with pytest.raises(g.GeometryError):                                     # axial slice: no 12:00
        g.frame_eminence_slope_perpendicular([0.0, 0.0, 1.0], fossa, base, centre, condyle_radius_mm=r,
                                             construction="segment_midpoint")


def test_secondary_frame_follows_the_rules_param():
    from importlib import resources

    import yaml

    from tmjmri.rules import RuleSet, criteria, load_rules

    n, centre, r, fossa, base = _shaefer_scene()
    rules = load_rules()
    assert rules.param("secondary_construction") == "segment_midpoint"
    f = criteria.secondary_frame(rules, n, fossa, base, centre, r)
    assert np.linalg.norm(f.vertex - centre) == pytest.approx(r)
    raw = yaml.safe_load(resources.files("tmjmri.rules").joinpath("tmj_rules.yaml").read_text(encoding="utf-8"))
    raw["params"]["secondary_construction"]["value"] = "through_condyle_centre"
    old = criteria.secondary_frame(RuleSet(raw), n, fossa, base, centre, r)
    assert old.vertex == pytest.approx(centre)


def test_axial_slice_has_no_vertical_reference():
    with pytest.raises(g.GeometryError):
        g.frame_slice_vertical([0.0, 0.0, 1.0])


def test_slice_normal_from_iop():
    # Sagittal: rows along +y (posterior), columns along -z (inferior)
    n = g.slice_normal([0, 1, 0, 0, 0, -1])
    assert abs(n[0]) == pytest.approx(1.0)
