"""Side table, mesial_direction, jaw swap, mirror and anatomical signs (CONV-01..03, OUT-12..14, OUT-30).

The geometric tests derive the expected signs from an anatomical basis and from actually rotating
points of a crown, so they do not re-use the formulas they check."""

import numpy as np
import pytest

from alignerseg import fdi as afdi
from dentalseg import conventions as cv

# patient basis: R = patient's right, A = anterior, S = superior; right-handed (R x A = S)
R, A, S = np.eye(3)


def _tooth_axes(code):
    """Facial (y) and occlusal (z) directions of a tooth, and the direction that is mesial for it."""
    q = cv.quadrant(code)
    t = cv.site(code) % 10
    upper = q in (1, 2, 5, 6)
    right = q in (1, 4, 5, 8)
    z = -S if upper else S
    lateral = R if right else -R
    if t <= 2:            # incisors: facial is anterior, mesial points to the midline
        y, mesial = A, -lateral
    else:                 # posterior teeth: facial is buccal (lateral), mesial is anterior
        y, mesial = lateral, A
    return y, z, mesial


def _rotate(points, rotvec_deg):
    w = np.deg2rad(np.asarray(rotvec_deg, dtype=float))
    th = np.linalg.norm(w)
    if th == 0:
        return np.asarray(points, float)
    k = w / th
    K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    Rm = np.eye(3) + np.sin(th) * K + (1 - np.cos(th)) * K @ K
    return np.asarray(points, float) @ Rm.T


QUAD_EXAMPLES = [11, 16, 21, 26, 31, 36, 41, 46, 51, 55, 61, 65, 71, 75, 81, 85, 211, 226, 238, 241]


def test_side_table_matches_the_trained_mapping():
    tab = cv.side_table()
    # verified by the user at the Phase 1 gate after CONV-02 passed on labelled scans (G-26); the content
    # is the unverified draft's, unchanged
    assert tab["verified"] is True and tab["version"] == "conv-1"
    for jaw in ("upper", "lower"):
        assert tab[jaw]["+x"] == afdi._POS_SIDE_QUADRANT[jaw]
        assert tab[jaw]["-x"] == afdi._NEG_SIDE_QUADRANT[jaw]
    assert tab["lower"] == {"+x": 4, "-x": 3} and tab["upper"] == {"+x": 2, "-x": 1}


@pytest.mark.parametrize("code", QUAD_EXAMPLES)
def test_mesial_direction_follows_geometry(code):
    y, z, mesial = _tooth_axes(code)
    x = np.cross(y, z)                                  # tooth-local frame is right-handed
    assert np.isclose(np.linalg.det(np.stack([x, y, z])), 1.0)
    expected = "+x" if x @ mesial > 0 else "-x"
    assert cv.mesial_direction(code) == expected


def test_mesial_direction_rule_by_quadrant():
    assert [cv.mesial_direction(c) for c in (11, 21, 31, 41, 51, 61, 71, 81)] == ["+x", "-x"] * 4


def test_canonical_side_of_arch_frame_matches_anatomy():
    # arch frame: z occlusal, y anterior, x = y x z -> lower +x = patient's right, upper +x = patient's left
    for jaw, z in (("lower", S), ("upper", -S)):
        x = np.cross(A, z)
        right_is_plus_x = x @ R > 0
        for code in (11, 21, 31, 41, 16, 26, 36, 46):
            if cv.jaw_of(code) != jaw:
                continue
            on_right = cv.quadrant(code) in (1, 4)
            expected = "+x" if on_right == right_is_plus_x else "-x"
            assert cv.canonical_side(code, jaw) == expected, code


def test_positions_round_trip_and_known_values():
    for code in cv.PERMANENT:
        jaw = cv.jaw_of(code)
        assert cv.permanent_code(cv.position(code, jaw), jaw) == code
    assert cv.position(21, "upper") == 1 and cv.position(11, "upper") == 9
    assert cv.position(41, "lower") == 1 and cv.position(31, "lower") == 9
    assert cv.position(55, "upper") == 13 and cv.position(211, "upper") == 9
    with pytest.raises(ValueError):
        cv.position(21, "lower")


@pytest.mark.parametrize("code,swapped", [(11, 31), (21, 41), (18, 38), (27, 47), (55, 75), (63, 83), (211, 231), (248, 228)])
def test_jaw_swap_maps_1_3_and_2_4(code, swapped):
    assert cv.jaw_swap(code) == swapped
    assert cv.jaw_swap(swapped) == code


@pytest.mark.parametrize("code,mirrored", [(11, 21), (36, 46), (55, 65), (74, 84), (211, 221)])
def test_mirror_maps_left_right(code, mirrored):
    assert cv.mirror_code(code) == mirrored
    assert cv.mirror_code(mirrored) == code


def test_mirror_and_jaw_swap_commute_on_all_teeth():
    for code in cv.TOOTH_CODES:
        assert cv.mirror_code(cv.jaw_swap(code)) == cv.jaw_swap(cv.mirror_code(code))
        assert cv.quadrant(cv.mirror_code(code)) != cv.quadrant(code)


@pytest.mark.parametrize("code", QUAD_EXAMPLES)
def test_translation_signs_follow_geometry(code):
    y, z, mesial = _tooth_axes(code)
    x = np.cross(y, z)
    for step_anat, key in ((mesial, "mesial_mm"), (y, "buccal_mm"), (z, "extrusion_mm")):
        delta_local = np.array([step_anat @ x, step_anat @ y, step_anat @ z])
        out = cv.anatomical_translation(delta_local, code)
        assert out[key] == pytest.approx(1.0)
        assert sum(abs(v) for v in out.values()) == pytest.approx(1.0)


@pytest.mark.parametrize("code", QUAD_EXAMPLES)
def test_rotation_signs_follow_geometry(code):
    """Rotate real crown points and read the anatomical meaning from their displacement."""
    s = cv.mesial_sign(code)
    tip_point = np.array([0.0, 0.0, 5.0])          # incisal/occlusal end of the crown (local frame)
    mesial_edge = np.array([s * 4.0, 0.0, 0.0])     # mesial edge (x * mesial_sign > 0)
    for axis in range(3):
        w = np.zeros(3)
        w[axis] = 3.0
        got = cv.anatomical_rotation(w, code)
        moved_tip = _rotate([tip_point], w)[0] - tip_point
        moved_edge = _rotate([mesial_edge], w)[0] - mesial_edge
        mesial_move = s * moved_tip[0]               # + if the crown tip moved mesially
        facial_move = moved_tip[1]                   # + if the crown tip moved facially
        edge_facial = moved_edge[1]                  # + if the mesial edge moved facially
        assert np.sign(got["tip_deg"]) == np.sign(round(mesial_move, 9))
        assert np.sign(got["torque_deg"]) == np.sign(round(facial_move, 9))
        assert np.sign(got["rotation_deg"]) == np.sign(round(edge_facial, 9))


def test_supernumerary_and_primary_records():
    assert cv.fdi_designation(211) is None and cv.nearest_fdi(211) == 11
    assert cv.fdi_designation(11) == 11 and cv.nearest_fdi(11) is None
    assert cv.dentition(55) == "primary" and cv.dentition(16) == "permanent"
    assert cv.site(85) == 45 and cv.site(248) == 48
    assert not cv.is_tooth(19) and not cv.is_tooth(56) and not cv.is_tooth(255)
    assert cv.is_valid_code(104) and not cv.is_valid_code(105) and not cv.is_valid_code(249)


def test_describe_rotation_states_the_sign_in_words():
    assert cv.describe_rotation(12) == "+12.0°, mesial edge facial"
    assert cv.describe_rotation(-3.5) == "-3.5°, mesial edge oral"
    assert cv.describe_rotation(12, "uk") == "+12.0°, мезіальний край вестибулярно"
