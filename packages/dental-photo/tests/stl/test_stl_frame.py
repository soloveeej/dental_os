"""Anatomical RAS frame: recovery of the design frame, invariance, side check, fallbacks."""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_stl_synthetic import (MIRROR_X, SWAP_YZ, Z_UP_TO_Y_UP, angle_deg, axis_rotation,  # noqa: E402
                                build_jaw, homogeneous, random_rigid)

from photoanalysis.stl import SIDE_CHECK_REASON, JawMesh, anatomical_frame, to_ras  # noqa: E402

E = np.eye(3)


def axes_of(frame):
    return frame.x_right, frame.y_anterior, frame.z_superior


def assert_axes(frame, rot=np.eye(3), tol_deg=2.0):
    for expected, got in zip(E, axes_of(frame)):
        assert angle_deg(rot @ expected, got) < tol_deg


def test_design_frame_is_recovered():
    frame = anatomical_frame(build_jaw("upper"), build_jaw("lower"))
    assert_axes(frame, tol_deg=0.1)
    assert np.allclose(frame.origin_scan, 0.0, atol=0.01)
    q = frame.quality
    assert q["side_check"] is True and q["side_check_reason"] is None and q["side_violations"] == []
    assert q["z_sign_source"] == "gingiva" and q["z_confirmed_by_lower"] is True
    assert q["origin_method"] == "contact_11_21" and q["contact_11_21_gap_mm"] == pytest.approx(0.0, abs=1e-9)
    assert q["anterior_reference"] == [11, 21] and q["posterior_reference"] == [17, 27]
    assert q["provisional_axis"] == "pca_arch" and q["plane_excluded_teeth"] == []
    assert 0.0 <= q["plane_rms_mm"] < 1.0 and q["plane_n_points"] > 0
    rot = frame.rotation
    assert np.allclose(rot @ rot.T, np.eye(3), atol=1e-12) and np.linalg.det(rot) == pytest.approx(1.0)
    assert np.allclose(np.cross(frame.y_anterior, frame.z_superior), frame.x_right)


@pytest.mark.parametrize("seed", range(6))
@pytest.mark.parametrize("y_up", [False, True], ids=["z_up", "y_up"])
def test_frame_is_invariant_to_rigid_transforms_and_export_convention(seed, y_up):
    up, lo = build_jaw("upper"), build_jaw("lower")
    reference = anatomical_frame(up, lo)
    t = random_rigid(np.random.default_rng(seed)) @ (Z_UP_TO_Y_UP if y_up else np.eye(4))
    up_t, lo_t = up.transformed(t), lo.transformed(t)
    frame = anatomical_frame(up_t, lo_t)
    assert_axes(frame, t[:3, :3])  # recovered axes within 2 deg of the transformed design axes
    assert frame.side_check and frame.quality["z_confirmed_by_lower"]
    assert np.allclose(frame.origin_scan, t[:3, :3] @ reference.origin_scan + t[:3, 3], atol=1e-6)
    assert np.allclose(to_ras(frame, up_t.vertices), to_ras(reference, up.vertices), atol=1e-6)


def test_mirrored_mesh_fails_the_side_check_without_flipping():
    up = build_jaw("upper")
    frame = anatomical_frame(up.transformed(MIRROR_X))  # x -> -x, labels unchanged, faces re-wound
    assert frame.quality["side_check"] is False
    assert frame.quality["side_check_reason"] == SIDE_CHECK_REASON
    assert frame.quality["side_violations"] == up.present_teeth()
    assert angle_deg(frame.x_right, E[0]) < 0.1  # x still follows the geometry (y x z)
    assert any(SIDE_CHECK_REASON in note for note in frame.quality["notes"])


def test_plain_axis_swap_is_a_mirror_and_is_detected():
    assert anatomical_frame(build_jaw("upper").transformed(SWAP_YZ)).side_check is False


def test_wrong_fdi_labels_fail_the_side_check():
    up = build_jaw("upper")
    labels = up.labels.copy()
    labels[up.labels == 16], labels[up.labels == 26] = 26, 16
    frame = anatomical_frame(JawMesh(up.vertices, up.faces, labels, up.instances, "upper"))
    assert frame.side_check is False and frame.quality["side_violations"] == [16, 26]


def test_lower_jaw_only_confirms_the_vertical_sign():
    up, lo = build_jaw("upper"), build_jaw("lower")
    alone = anatomical_frame(up)
    assert alone.quality["z_confirmed_by_lower"] is None
    above = anatomical_frame(up, lo.transformed(homogeneous(t=(0.0, 0.0, 30.0))))
    assert above.quality["z_confirmed_by_lower"] is False
    assert any("not below" in note for note in above.quality["notes"])
    assert np.allclose(above.scan_to_ras, alone.scan_to_ras)


def test_upper_without_gingiva_takes_the_sign_from_the_lower_jaw():
    up, lo = build_jaw("upper", gingiva=False), build_jaw("lower")
    t = random_rigid(np.random.default_rng(11))
    frame = anatomical_frame(up.transformed(t), lo.transformed(t))
    assert frame.quality["z_sign_source"] == "lower_jaw" and frame.side_check
    assert_axes(frame, t[:3, :3])
    with pytest.raises(ValueError, match="no gingiva"):
        anatomical_frame(up)


def test_argument_jaws_are_checked():
    up, lo = build_jaw("upper"), build_jaw("lower")
    with pytest.raises(ValueError, match="upper jaw first"):
        anatomical_frame(lo)
    with pytest.raises(ValueError, match="lower jaw"):
        anatomical_frame(up, up)


def test_origin_fallback_when_a_central_incisor_is_missing():
    frame = anatomical_frame(build_jaw("upper", missing=(21,)))
    assert frame.quality["origin_method"] == "incisal_points_11_22"
    assert frame.quality["anterior_reference"] == [12, 22] and frame.side_check
    assert np.allclose(frame.origin_scan, [0.5 * (4.25 - 11.75), 0.0, 0.0], atol=0.01)
    assert_axes(frame, tol_deg=0.5)


def test_origin_fallback_for_a_midline_diastema():
    shift = {**{10 + r: (1.0, 0.0, 0.0) for r in range(1, 8)}, **{20 + r: (-1.0, 0.0, 0.0) for r in range(1, 8)}}
    frame = anatomical_frame(build_jaw("upper", offsets=shift))
    assert frame.quality["origin_method"] == "incisal_points_11_21"
    assert frame.quality["contact_11_21_gap_mm"] == pytest.approx(2.0, abs=1e-6)
    assert np.allclose(frame.origin_scan, 0.0, atol=0.01) and frame.side_check


def test_anterior_segment_only():
    up = build_jaw("upper", missing=(14, 15, 16, 17, 24, 25, 26, 27))
    t = random_rigid(np.random.default_rng(5))
    frame = anatomical_frame(up.transformed(t))
    assert frame.quality["provisional_axis"] == "gingiva_to_crown"
    assert frame.quality["posterior_reference"] == [13, 23] and frame.side_check
    assert_axes(frame, t[:3, :3])


def test_outlier_tooth_is_dropped_from_the_occlusal_plane():
    up = build_jaw("upper", offsets={23: (0.0, 0.0, -3.0)})  # 23 extruded by 3 mm
    tilt = homogeneous(axis_rotation((0.3, 1.0, 0.2), 17.0))
    frame = anatomical_frame(up.transformed(tilt))
    assert frame.quality["plane_excluded_teeth"] == [23]
    assert angle_deg(frame.z_superior, tilt[:3, :3] @ E[2]) < 0.1


def test_too_few_teeth():
    with pytest.raises(ValueError, match="at least 3"):
        anatomical_frame(build_jaw("upper", missing=tuple(f for f in range(12, 28) if f % 10 in range(1, 8) and f != 21)))


def test_point_mapping_helpers():
    t = random_rigid(np.random.default_rng(3))
    frame = anatomical_frame(build_jaw("upper").transformed(t))
    pts = np.random.default_rng(4).normal(size=(5, 3))
    ras = to_ras(frame, pts)
    assert ras.shape == (5, 3) and to_ras(frame, pts[0]).shape == (3,)
    assert np.allclose(frame.from_ras(ras), pts)
    assert np.allclose(frame.ras_to_scan @ frame.scan_to_ras, np.eye(4))
    assert np.allclose(frame.vectors_to_ras(frame.z_superior), [0, 0, 1])
    assert np.allclose(frame.to_ras(frame.origin_scan), 0.0)
