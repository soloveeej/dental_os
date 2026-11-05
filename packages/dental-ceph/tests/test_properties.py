"""Invariance properties (decision 30.10, A6): translation, rotation, scale, mirror with orientation
normalisation, anisotropic pixel spacing; determinism of the whole pipeline."""

import json

import numpy as np
import pytest

from dentalceph.geometry import primitives as P
from dentalceph.geometry.frame import PixelFrame
from dentalceph.measure import measure_case
from dentalceph.phantoms import random_tracings, tracing_to_input

from conftest import values

N_SETS = 150


@pytest.fixture(scope="module")
def sets():
    return random_tracings(N_SETS, seed=11)


def _close(a, b, unit, tol=1e-7):
    if a is None or b is None:
        return a is None and b is None
    return abs(a - b) <= tol * (1.0 + abs(a)) if unit != "deg" else abs(P.norm180(a - b)) <= tol


def test_translation_and_rotation_invariance(cfg, sets, rng):
    for pts in sets:
        v0 = values(cfg, pts)
        ang = rng.uniform(-40, 40)
        t = rng.normal(0, 100, 2)
        moved = {k: P.rotate(p, ang) + t for k, p in pts.items()}
        v1 = values(cfg, moved)
        for mid, m in cfg.measurements.items():
            assert _close(v0[mid], v1[mid], m.unit), (mid, v0[mid], v1[mid])


def test_scale_angles_ratios_invariant_lengths_scale(cfg, sets, rng):
    for pts in sets[:60]:
        k = rng.uniform(0.7, 1.4)
        v0, v1 = values(cfg, pts), values(cfg, {c: p * k for c, p in pts.items()})
        for mid, m in cfg.measurements.items():
            if m.unit == "mm":
                assert v1[mid] == pytest.approx(v0[mid] * k, rel=1e-9, abs=1e-9), mid
            else:
                assert _close(v0[mid], v1[mid], m.unit), mid


def _doc_values(cfg, doc):
    out = measure_case(doc, cfg)
    return {k: m["value"] for k, m in out["measurements"].items()}


def test_mirrored_image_gives_same_values(cfg, sets):
    for i, pts in enumerate(sets[:30]):
        a = _doc_values(cfg, tracing_to_input(pts, case_id=f"MIR{i:04d}"))
        b = _doc_values(cfg, tracing_to_input(pts, case_id=f"MIR{i:04d}", mirrored=True))
        for mid, m in cfg.measurements.items():
            assert _close(a[mid], b[mid], m.unit, 1e-6), mid


def test_mirrored_without_normalisation_flips_signs(cfg, sets):
    """Sanity check of the test above: if the mirror were NOT undone, signed measures would flip."""
    pts = sets[0]
    flipped = {k: np.array([-p[0], p[1]]) for k, p in pts.items()}
    v0, v1 = values(cfg, pts), values(cfg, flipped)
    assert v1["Convexity"] == pytest.approx(-v0["Convexity"], abs=1e-9)
    assert v1["SN_GoGn"] == pytest.approx(-v0["SN_GoGn"], abs=1e-9)


def test_anisotropic_spacing_is_undone_by_the_frame(cfg, sets):
    for i, pts in enumerate(sets[:30]):
        iso = _doc_values(cfg, tracing_to_input(pts, case_id=f"ANI{i:04d}", spacing_mm=(0.1, 0.1)))
        ani = _doc_values(cfg, tracing_to_input(pts, case_id=f"ANI{i:04d}", spacing_mm=(0.115, 0.1)))
        for mid, m in cfg.measurements.items():
            assert _close(iso[mid], ani[mid], m.unit, 1e-6), mid


def test_ignoring_anisotropy_would_change_angles(cfg, sets):
    """Pixels of an anisotropic image read as square pixels distort angles (why spacing is kept per axis)."""
    pts = sets[0]
    doc = tracing_to_input(pts, case_id="ANI00000", spacing_mm=(0.115, 0.1))
    wrong = json.loads(json.dumps(doc))
    wrong["scale"]["pixel_spacing_mm"] = [0.1, 0.1]
    wrong["scale"]["imager_pixel_spacing_mm"] = [0.11, 0.11]
    a, b = _doc_values(cfg, doc), _doc_values(cfg, wrong)
    assert abs(a["SNA"] - b["SNA"]) > 0.1


def test_pixel_frame_roundtrip(rng):
    fr = PixelFrame(2000, 1600, spacing_x_mm=0.1, spacing_y_mm=0.12, mirrored=True)
    uv = rng.uniform(0, 1600, size=(100, 2))
    assert np.allclose(fr.to_pixels(fr.to_model(uv)), uv)
    fr2 = PixelFrame.from_dicom_pixel_spacing(2000, 1600, [0.12, 0.1])
    assert fr2.spacing_x_mm == 0.1 and fr2.spacing_y_mm == 0.12


def test_pixel_centre_convention():
    # centre of pixel (0, 0) is (0.5, 0.5) in continuous pixel coordinates
    fr = PixelFrame(10, 10, 1.0, 1.0)
    assert np.allclose(fr.to_model([0.5, 0.5]), [0.5, -0.5])


def test_pipeline_is_deterministic(cfg, typical_doc):
    a = measure_case(typical_doc, cfg, sigma_mm=0.7)
    b = measure_case(typical_doc, cfg, sigma_mm=0.7)
    assert json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)


def test_seed_depends_on_input(cfg, typical_doc):
    a = measure_case(typical_doc, cfg)
    doc = json.loads(json.dumps(typical_doc))
    doc["landmarks"]["S"]["px"][0] += 0.5
    b = measure_case(doc, cfg)
    assert a["uncertainty"]["seed"] != b["uncertainty"]["seed"]
