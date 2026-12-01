"""The synthetic head: what it plants is what it says (not a person's face; a parametric surface)."""
import json

import numpy as np

from dentalface import meshio, scan, synthetic
from dentalface.mesh import Surface


def test_the_same_seed_gives_the_same_files(tmp_path):
    a, b = synthetic.make(tmp_path / "a", noise=0.1, seed=7), synthetic.make(tmp_path / "b", noise=0.1, seed=7)
    assert a == b
    for name in ("made.json", "pairs_teeth.json", "region.json", "retractor/face.ply", "rest/face_scan.json",
                 "raw/smile.stl", "teeth_upper.ply"):
        assert (tmp_path / "a" / name).read_bytes() == (tmp_path / "b" / name).read_bytes(), name
    c = synthetic.make(tmp_path / "c", noise=0.1, seed=8)
    assert c["states"]["rest"]["surface_sha256"] != a["states"]["rest"]["surface_sha256"]


def test_the_planted_transform_takes_the_shown_teeth_onto_the_scan(clean):
    root, made = clean
    V, F = meshio.read_own((root / "retractor" / scan.SURFACE_FILE).read_bytes())
    teeth = V[made["states"]["retractor"]["head_vertices"]:]             # the teeth follow the head's own vertices
    T = np.array(made["face_to_scan"]["matrix"])
    on_scan = made["face_to_scan"]["scale"] * teeth @ T[:3, :3].T + T[:3, 3]
    Vs, Fs, _ = meshio.read((root / "teeth_upper.ply").read_bytes())
    _, d, _ = Surface(Vs, Fs).closest(on_scan)
    assert len(teeth) > 500 and d.max() < 1e-6          # the OBJ holds nine significant digits


def test_nothing_above_the_nose_bridge_moves_between_the_states(clean):
    root, made = clean
    kp = made["known_points"]["upper_face"]
    for state in ("rest", "smile"):
        T = np.array(made[f"{state}_to_retractor"]["matrix"])
        there = np.array(kp[f"{state}_file"]) @ T[:3, :3].T + T[:3, 3]
        assert np.abs(there - np.array(kp["retractor_file"])).max() < 1e-9
    rest, smile = synthetic.head("rest")[0], synthetic.head("smile")[0]
    upper = rest[:, 2] >= -20.0
    assert np.array_equal(rest[upper], smile[upper]) and not np.allclose(rest[~upper], smile[~upper])


def test_the_scale_and_the_mirror_are_planted_as_said(tmp_path):
    made = synthetic.make(tmp_path / "s", scale=0.1)
    a = scan.load(tmp_path / "s" / "rest")[0]["surface"]["extent"]
    ref = synthetic.make(tmp_path / "r")
    b = scan.load(tmp_path / "r" / "rest")[0]["surface"]["extent"]
    assert made["face_to_scan"]["scale"] == 10.0 and np.allclose(sorted(np.array(a) * 10), sorted(b), rtol=0.2)
    mirrored = synthetic.make(tmp_path / "m", mirrored=True)
    assert "face_to_scan" not in mirrored and mirrored["states"]["retractor"]["mirrored"] is True
    assert mirrored["states"]["rest"]["mirrored"] is False and ref["states"]["retractor"]["mirrored"] is False


def test_the_head_is_not_symmetric_and_the_arch_only_when_asked():
    P, _ = synthetic.head("rest")
    left, right = P[P[:, 0] > 1.0], P[P[:, 0] < -1.0]
    mirrored_right = right * [-1.0, 1.0, 1.0]
    key = lambda A: {(round(x, 3), round(z, 3)): y for x, y, z in A.tolist()}  # noqa: E731
    a, b = key(left), key(mirrored_right)
    shared = set(a) & set(b)
    assert len(shared) > 1000 and max(abs(a[k] - b[k]) for k in shared) > 1.0
    V, F, _, _ = synthetic.arch(symmetric=True)
    assert len(V) > len(synthetic.arch()[0])                  # the given arch lacks a tooth


def test_a_given_scan_needs_its_directions(tmp_path):
    Vs, Fs, anterior, up = synthetic.arch()
    teeth = meshio.write_own(Vs, Fs)
    made = synthetic.make(tmp_path / "given", teeth=teeth, anterior=anterior, up=up)
    assert not (tmp_path / "given" / "teeth_upper.ply").exists() and made["scan_sha256"]
    try:
        synthetic.make(tmp_path / "none", teeth=teeth)
    except ValueError:
        pass
    else:
        raise AssertionError("a scan without its directions was taken")
    assert json.loads((tmp_path / "given" / "made.json").read_text())["synthetic"] is True
