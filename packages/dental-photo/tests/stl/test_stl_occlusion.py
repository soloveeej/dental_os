"""Occlusion check: common frame and posterior contact of the upper and lower meshes."""
import sys
import time
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_stl_synthetic import (Z_UP_TO_Y_UP, axis_rotation, box_mesh, build_jaw, homogeneous,  # noqa: E402
                                random_rigid)

from photoanalysis.stl import (REASON_CODES, JawMesh, OcclusionParams, anatomical_frame,  # noqa: E402
                               closest_points_on_triangles, occlusion_check, posterior_teeth)
from photoanalysis.stl.occlusion import _normals_and_areas, _signed_distances  # noqa: E402

UPPER, LOWER = build_jaw("upper"), build_jaw("lower")
FRAME = anatomical_frame(UPPER)


def check(lower, upper=UPPER, params=None):
    frame = FRAME if upper is UPPER else anatomical_frame(upper)
    return occlusion_check(upper, lower, frame, params)


def shifted(jaw, dz):
    return jaw.transformed(homogeneous(t=(0.0, 0.0, dz)))


def test_synthetic_occlusion_is_ok():
    res = check(LOWER)
    assert res.ok and res.reason is None and res.metrics["failed_checks"] == []
    p = OcclusionParams()
    for side in ("right", "left"):
        m = res.metrics[side]
        assert m["evaluated"] and m["n_contact_vertices"] >= p.min_contact_vertices
        assert m["contact_area_mm2"] > 200.0  # overlapping occlusal faces, ~250 mm^2 per side
        assert m["min_gap_mm"] == pytest.approx(0.0, abs=1e-9)
        assert m["robust_penetration_mm"] == pytest.approx(0.0, abs=1e-9)
    assert res.metrics["right"]["teeth_upper"] == [14, 15, 16, 17]
    assert res.metrics["left"]["teeth_lower"] == [34, 35, 36, 37]
    assert res.metrics["lower_axis_deviation_deg"] < 1.0 and res.metrics["lower_below_upper_mm"] > 0
    assert res.metrics["params"]["contact_tol_mm"] == 0.3 and res.metrics["runtime_ms"] > 0


def test_lower_moved_down_has_no_contact():
    res = check(shifted(LOWER, -3.0))
    assert not res.ok and res.reason == "NO_CONTACT_RIGHT"
    assert res.metrics["failed_checks"] == ["NO_CONTACT_RIGHT", "NO_CONTACT_LEFT"]
    for side in ("right", "left"):
        assert res.metrics[side]["n_contact_vertices"] == 0
        assert res.metrics[side]["min_gap_mm"] == pytest.approx(3.0, abs=0.01)


def test_lower_moved_up_interpenetrates():
    res = check(shifted(LOWER, 1.5))
    assert not res.ok and res.reason == "INTERPENETRATION"
    assert res.metrics["right"]["robust_penetration_mm"] == pytest.approx(1.5, abs=0.05)
    assert res.metrics["left"]["penetration_area_mm2"] > 100.0


@pytest.mark.parametrize("dz, ok", [(0.3, True), (0.7, False)])
def test_penetration_threshold(dz, ok):
    res = check(shifted(LOWER, dz))
    assert res.ok is ok
    assert res.metrics["right"]["robust_penetration_mm"] == pytest.approx(dz, abs=0.02)
    if not ok:
        assert res.reason == "INTERPENETRATION"


def test_arches_far_apart_are_different_frames():
    res = check(shifted(LOWER, -8.0))
    assert res.reason == "DIFFERENT_FRAMES"
    assert any("apart" in e for e in res.metrics["different_frames_evidence"])


def test_lower_above_the_upper_is_different_frames():
    res = check(shifted(LOWER, 20.0))
    assert res.reason == "DIFFERENT_FRAMES"
    assert "lower arch is not below the upper along z" in res.metrics["different_frames_evidence"]


@pytest.mark.parametrize("seed", range(5))
def test_randomly_rotated_lower(seed):
    rng = np.random.default_rng(seed)
    c = LOWER.vertices.mean(axis=0)
    rot = axis_rotation(rng.normal(size=3), rng.uniform(60.0, 180.0))
    res = check(LOWER.transformed(homogeneous(t=c) @ homogeneous(rot) @ homogeneous(t=-c)))
    assert not res.ok and res.reason in {"DIFFERENT_FRAMES", "NO_CONTACT_RIGHT", "NO_CONTACT_LEFT"}


def test_lower_exported_with_another_up_axis():
    res = check(LOWER.transformed(Z_UP_TO_Y_UP))
    assert res.reason == "DIFFERENT_FRAMES"
    assert res.metrics["lower_axis_deviation_deg"] == pytest.approx(90.0, abs=1.0)


def test_missing_posterior_teeth():
    res = check(LOWER, build_jaw("upper", missing=(14, 15, 16, 17)))
    assert res.reason == "MISSING_POSTERIOR_TEETH"
    assert res.metrics["right"]["evaluated"] is False and res.metrics["left"]["evaluated"] is True


def test_unilateral_open_bite():
    res = check(build_jaw("lower", offsets={f: (0.0, 0.0, -2.0) for f in (34, 35, 36, 37)}))
    assert res.reason == "NO_CONTACT_LEFT" and res.metrics["failed_checks"] == ["NO_CONTACT_LEFT"]
    assert res.metrics["right"]["n_contact_vertices"] > 0


def test_inward_wound_upper_mesh_is_handled():
    inverted = JawMesh(UPPER.vertices, UPPER.faces[:, [0, 2, 1]], UPPER.labels, UPPER.instances, "upper")
    res = check(LOWER, inverted)
    assert res.ok and any("wound inward" in n for n in res.metrics["notes"])
    assert check(shifted(LOWER, 1.5), inverted).reason == "INTERPENETRATION"


@pytest.mark.parametrize("seed", range(3))
def test_result_is_invariant_to_a_common_rigid_transform(seed):
    t = random_rigid(np.random.default_rng(seed)) @ Z_UP_TO_Y_UP
    up, lo = UPPER.transformed(t), LOWER.transformed(t)
    res, ref = occlusion_check(up, lo, anatomical_frame(up, lo)), check(LOWER)
    assert res.ok
    for side in ("right", "left"):
        assert res.metrics[side]["n_contact_vertices"] == ref.metrics[side]["n_contact_vertices"]
        assert res.metrics[side]["contact_area_mm2"] == pytest.approx(ref.metrics[side]["contact_area_mm2"])


def test_primary_molars_are_posterior():
    labels = UPPER.labels.copy()
    labels[UPPER.labels == 14], labels[UPPER.labels == 15] = 54, 55
    mixed = JawMesh(UPPER.vertices, UPPER.faces, labels, UPPER.instances, "upper")
    assert posterior_teeth(mixed, "right") == [16, 17, 54, 55]
    assert posterior_teeth(mixed, "right", include_primary=False) == [16, 17]
    assert check(LOWER, mixed).ok


def test_jaw_order_is_checked():
    with pytest.raises(ValueError, match=r"\(upper, lower\)"):
        occlusion_check(LOWER, UPPER, FRAME)


def test_params_are_documented_as_starting_values():
    assert "starting values; calibrate on the clinic's scans (spec 6.5)" in OcclusionParams.__doc__
    assert REASON_CODES == ("DIFFERENT_FRAMES", "MISSING_POSTERIOR_TEETH", "INTERPENETRATION",
                            "NO_CONTACT_RIGHT", "NO_CONTACT_LEFT")


def _reference_closest(p, a, b, c):
    """Independent closest point: plane projection if inside, else the nearest edge point."""
    n = np.cross(b - a, c - a)
    q = p - ((p - a) @ n) / (n @ n) * n
    inside = all(np.cross(v1 - v0, q - v0) @ n >= 0 for v0, v1 in ((a, b), (b, c), (c, a)))
    if inside:
        return q
    best = None
    for v0, v1 in ((a, b), (b, c), (c, a)):
        t = np.clip((p - v0) @ (v1 - v0) / ((v1 - v0) @ (v1 - v0)), 0.0, 1.0)
        cand = v0 + t * (v1 - v0)
        if best is None or np.linalg.norm(p - cand) < np.linalg.norm(p - best):
            best = cand
    return best


def test_closest_points_on_triangles_match_a_reference():
    rng = np.random.default_rng(0)
    a, b, c = rng.normal(size=(3, 400, 3))
    p = 2.0 * rng.normal(size=(400, 3))
    q, w = closest_points_on_triangles(p, a, b, c)
    ref = np.array([_reference_closest(*args) for args in zip(p, a, b, c)])
    assert np.allclose(q, ref, atol=1e-9)
    assert np.allclose(w.sum(axis=1), 1.0) and np.all(w >= -1e-12)


def test_signed_distance_is_negative_inside():
    verts, faces = box_mesh((4.0, 4.0, 4.0), spacing=0.5)
    normals, _ = _normals_and_areas(verts, faces)
    pts = np.array([[0.1, 0.2, 1.5], [0.3, -0.2, 2.6], [2.2, 2.3, 0.0], [0.0, 0.0, 0.0]])
    d = _signed_distances(pts, verts, faces, normals, OcclusionParams())
    assert d == pytest.approx([-0.5, 0.6, np.hypot(0.2, 0.3), -2.0], abs=1e-9)


def test_runtime_for_150k_vertex_meshes():
    up, lo = build_jaw("upper", spacing=0.2), build_jaw("lower", spacing=0.2)
    assert up.n_vertices > 140_000 and lo.n_vertices > 140_000
    frame = anatomical_frame(up)
    best = np.inf
    for _ in range(2):  # fresh meshes: nothing cached
        u = JawMesh(up.vertices, up.faces, up.labels, up.instances, "upper")
        lw = JawMesh(lo.vertices, lo.faces, lo.labels, lo.instances, "lower")
        t0 = time.perf_counter()
        res = occlusion_check(u, lw, frame)
        best = min(best, time.perf_counter() - t0)
    assert res.ok and best < 1.0
