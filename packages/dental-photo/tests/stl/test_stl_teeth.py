"""Contact points, incisor widths, incisal points and clinical crowns."""
import math
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_stl_synthetic import (CROWN_H, MIRROR_X, Z_UP_TO_Y_UP, arch_cuts, build_jaw,  # noqa: E402
                                random_rigid, tooth_corners)

from photoanalysis.stl import (JawMesh, anatomical_frame, clinical_crown, contact_point,  # noqa: E402
                               incisal_points, incisor_widths, to_ras)

UPPER, LOWER = build_jaw("upper"), build_jaw("lower")
FRAME = anatomical_frame(UPPER, LOWER)
SHIFT_APART = {**{10 + r: (1.0, 0.0, 0.0) for r in range(1, 8)}, **{20 + r: (-1.0, 0.0, 0.0) for r in range(1, 8)}}


def test_contact_point_between_central_incisors():
    cp = contact_point(UPPER, 11, 21)
    assert cp.name == "cp_11_21" and cp.gap_mm == pytest.approx(0.0, abs=1e-9) and cp.n_pairs > 0
    assert np.allclose(cp.point, [0.0, 0.0, 0.5 * CROWN_H], atol=1e-9)  # centre of the shared face
    assert np.allclose(contact_point(UPPER, 21, 11).point, cp.point)
    assert contact_point(build_jaw("upper", missing=(21,)), 11, 21) is None
    with pytest.raises(ValueError):
        contact_point(UPPER, 11, 11)
    with pytest.raises(ValueError):
        contact_point(UPPER, 11, 19)


def test_contact_point_across_a_gap():
    cp = contact_point(build_jaw("upper", gap=0.2), 12, 11)
    assert cp.name == "cp_12_11" and cp.gap_mm == pytest.approx(0.2, abs=1e-9)
    assert np.allclose(cp.point, [8.5, 0.0, 4.0], atol=1e-9)
    assert np.allclose(cp.point_a - cp.point_b, [0.2, 0.0, 0.0], atol=1e-9)


def test_lower_central_contact_gives_the_lower_midline():
    cp = contact_point(LOWER, 41, 31)
    assert cp.name == "cp_41_31" and cp.gap_mm == pytest.approx(0.0, abs=1e-9)
    assert to_ras(FRAME, cp.point)[0] == pytest.approx(0.0, abs=0.01)  # lower midline on the upper one
    shifted = LOWER.transformed(np.r_[np.c_[np.eye(3), [1.2, 0, 0]], [[0, 0, 0, 1]]])
    assert to_ras(FRAME, contact_point(shifted, 41, 31).point)[0] == pytest.approx(1.2, abs=0.01)


def test_incisor_widths_match_the_box_widths():
    widths = incisor_widths(UPPER, FRAME)
    assert set(widths) == {11, 21}
    w11, w21 = widths[11], widths[21]
    for w in (w11, w21):
        assert w.projected_width == pytest.approx(8.5, abs=0.05) and w.md_width_3d == pytest.approx(8.5, abs=0.05)
        assert w.flags == () and not w.contact_from_extreme and w.mesial_gap_mm == pytest.approx(0.0, abs=1e-9)
    assert (w11.mesial_landmark, w11.distal_landmark) == ("cp_11_21", "cp_12_11")
    assert (w21.mesial_landmark, w21.distal_landmark) == ("cp_11_21", "cp_21_22")
    assert w11.distal_point_ras[0] == pytest.approx(8.5, abs=0.02) and w21.distal_point_ras[0] == pytest.approx(-8.5, abs=0.02)
    assert w11.mesial_point_ras[0] == pytest.approx(0.0, abs=1e-6)


@pytest.mark.parametrize("seed", range(3))
def test_widths_are_invariant_to_rigid_transforms(seed):
    t = random_rigid(np.random.default_rng(seed)) @ Z_UP_TO_Y_UP
    up = UPPER.transformed(t)
    moved, ref = incisor_widths(up, anatomical_frame(up)), incisor_widths(UPPER, FRAME)
    for f in (11, 21):
        assert moved[f].projected_width == pytest.approx(ref[f].projected_width, abs=1e-6)
        assert np.allclose(moved[f].mesial_point_ras, ref[f].mesial_point_ras, atol=1e-6)


@pytest.mark.parametrize("deg", [10.0, -15.0, 25.0])
def test_rotated_incisor_projected_width_shrinks_with_cos(deg):
    up = build_jaw("upper", rotations={11: deg})  # neighbours keep touching the rotated faces
    w = incisor_widths(up, anatomical_frame(up))[11]
    assert w.md_width_3d == pytest.approx(8.5, abs=0.01)
    assert w.projected_width == pytest.approx(8.5 * math.cos(math.radians(deg)), abs=0.05)
    assert w.flags == ()


def test_missing_lateral_incisor_falls_back_to_the_extreme_point():
    up = build_jaw("upper", missing=(12,))
    widths = incisor_widths(up, anatomical_frame(up))
    w = widths[11]
    assert w.contact_from_extreme and w.distal_from_extreme and not w.mesial_from_extreme
    assert "NEIGHBOUR_MISSING_12" in w.flags and "DISTAL_FROM_EXTREME" in w.flags and w.distal_gap_mm is None
    assert w.projected_width == pytest.approx(8.5, abs=0.05)  # distal face of the box at x = 8.5
    assert not widths[21].contact_from_extreme


def test_diastema_falls_back_to_the_extreme_points():
    up = build_jaw("upper", offsets=SHIFT_APART)
    widths = incisor_widths(up, anatomical_frame(up))
    for f in (11, 21):
        w = widths[f]
        assert w.mesial_from_extreme and "CONTACT_GAP_EXCEEDED_11_21" in w.flags
        assert w.mesial_gap_mm == pytest.approx(2.0, abs=1e-6)
        assert w.projected_width == pytest.approx(8.5, abs=0.05)


def test_open_contacts_are_flagged_and_measured_between_midpoints():
    up = build_jaw("upper", gap=0.8)
    w = incisor_widths(up, anatomical_frame(up))[11]
    assert "OPEN_CONTACT_11_21" in w.flags and "OPEN_CONTACT_12_11" in w.flags and not w.contact_from_extreme
    assert w.projected_width == pytest.approx(8.5, abs=0.05)


def test_widths_flag_a_failed_side_check():
    up = UPPER.transformed(MIRROR_X)
    assert all("FRAME_SIDE_CHECK_FAILED" in w.flags for w in incisor_widths(up, anatomical_frame(up)).values())
    with pytest.raises(ValueError, match="upper"):
        incisor_widths(LOWER, FRAME)


def test_incisal_points():
    pts = incisal_points(UPPER, FRAME)
    assert sorted(pts) == [11, 12, 13, 21, 22, 23]
    for f, x in ((11, 4.25), (12, 11.75), (21, -4.25), (22, -11.75)):
        assert np.allclose(pts[f], [x, 0.0, 0.0], atol=0.02)  # centre of the incisal (bottom) face
    cuts = arch_cuts("upper")
    canine = tooth_corners(cuts[("right", 2)], cuts[("right", 3)], 0.0, CROWN_H)[:, :, 0].reshape(-1, 3).mean(axis=0)
    assert np.allclose(pts[13], canine, atol=0.02) and np.allclose(pts[23], canine * [-1, 1, 1], atol=0.02)
    t = random_rigid(np.random.default_rng(9))
    up = UPPER.transformed(t)
    moved = incisal_points(up, anatomical_frame(up))
    assert all(np.allclose(moved[f], pts[f], atol=1e-6) for f in pts)
    assert 13 not in incisal_points(build_jaw("upper", missing=(13,)), FRAME)
    with pytest.raises(ValueError):
        incisal_points(LOWER, FRAME)


def scallop(jaw, fdi, *, zenith=7.0, slope=0.5, lingual_drop=1.0):
    """Relabel the cervical part of an anterior tooth as gingiva (label 0) along a scalloped line:
    `zenith` mm from the incisal edge at the mesiodistal centre of the labial (+y) face, `slope` mm
    per mm toward the proximal sides, `lingual_drop` mm lower on the lingual side."""
    idx = jaw.tooth_indices(fdi)
    v = jaw.vertices[idx]
    height = v[:, 2] if jaw.jaw == "upper" else -v[:, 2]  # distance from the incisal edge
    c = v.mean(axis=0)
    line = zenith - slope * np.abs(v[:, 0] - c[0]) - np.where(v[:, 1] > c[1], 0.0, lingual_drop)
    labels = jaw.labels.copy()
    labels[idx[height > line + 1e-9]] = 0
    return JawMesh(jaw.vertices, jaw.faces, labels, jaw.instances, jaw.jaw)


@pytest.mark.parametrize("jaw, fdi, centre_x", [("upper", 11, 4.25), ("upper", 22, -11.75), ("lower", 41, 2.75)])
def test_clinical_crown(jaw, fdi, centre_x):
    mesh = scallop(build_jaw(jaw, spacing=0.25), fdi)
    frame = anatomical_frame(build_jaw("upper", spacing=0.25))
    crown = clinical_crown(mesh, frame, fdi)
    sign = 1.0 if jaw == "upper" else -1.0  # apical = +z upper, -z lower
    assert np.allclose(crown.zenith_ras, [centre_x, 4.0, 7.0 * sign], atol=0.02)
    assert np.allclose(crown.incisal_ras, [centre_x, 0.0, 0.0], atol=0.02)
    assert crown.crown_height_mm == pytest.approx(7.0, abs=0.02)
    assert crown.zenith_side == "labial" and crown.flags == () and crown.n_margin_vertices > 0
    assert clinical_crown(mesh, frame, fdi, labial_only=True).crown_height_mm == pytest.approx(7.0, abs=0.02)


def test_clinical_crown_lingual_zenith_is_flagged():
    mesh = scallop(build_jaw("upper", spacing=0.25), 21, zenith=6.0, lingual_drop=-0.5)
    frame = anatomical_frame(build_jaw("upper", spacing=0.25))
    crown = clinical_crown(mesh, frame, 21)
    assert crown.zenith_side == "lingual" and "ZENITH_LINGUAL" in crown.flags
    assert crown.crown_height_mm == pytest.approx(6.5, abs=0.02)
    labial = clinical_crown(mesh, frame, 21, labial_only=True)
    assert labial.zenith_side == "labial" and labial.crown_height_mm == pytest.approx(6.0, abs=0.02)


def test_clinical_crown_is_invariant_and_handles_missing_data():
    mesh = scallop(build_jaw("upper", spacing=0.25), 11)
    t = random_rigid(np.random.default_rng(2))
    ref = clinical_crown(mesh, anatomical_frame(mesh), 11)
    moved_mesh = mesh.transformed(t)
    moved = clinical_crown(moved_mesh, anatomical_frame(moved_mesh), 11)
    assert np.allclose(moved.zenith_ras, ref.zenith_ras, atol=1e-6) and moved.crown_height_mm == pytest.approx(ref.crown_height_mm)
    assert clinical_crown(UPPER, FRAME, 11) is None  # separate meshes: no gingival margin
    assert clinical_crown(build_jaw("upper", missing=(12,)), FRAME, 12) is None
    with pytest.raises(ValueError, match="13..23"):
        clinical_crown(UPPER, FRAME, 16)
    with pytest.raises(ValueError):
        clinical_crown(LOWER, FRAME, 11)
