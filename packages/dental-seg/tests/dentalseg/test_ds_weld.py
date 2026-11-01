"""STL weld identity with labeler 1.1 (K-12, IN-01, D-07).

The golden arrays in tests/data/weld/*.three.* were written by the labeler's own code path run with
three.js 0.160.0 from npm (tools/weld_golden.mjs: STLLoader.parse, drop normal/colour,
mergeVertices(g, 1e-6)). Regenerate them with that script; never edit them by hand.
"""

from pathlib import Path

import numpy as np
import pytest

from alignerseg.io import load_mesh
from dentalseg.ingest import near_duplicate_pairs

DATA = Path(__file__).resolve().parents[1] / "data" / "weld"


def _golden(stem):
    pos = np.fromfile(DATA / f"{stem}.three.pos.f32", dtype="<f4").reshape(-1, 3)
    idx = np.fromfile(DATA / f"{stem}.three.idx.u32", dtype="<u4").reshape(-1, 3).astype(np.int64)
    return pos, idx


@pytest.mark.parametrize("stem", ["chunk_binary", "chunk_ascii", "chunk_near_duplicates"])
def test_python_weld_equals_the_labeler_weld(stem):
    """Same vertex array (order and values) and same faces as the labeler, so labels stay index-identical."""
    mesh = load_mesh(DATA / f"{stem}.stl")
    pos, idx = _golden(stem)
    assert len(mesh.vertices) == len(pos)
    assert np.array_equal(mesh.vertices.astype(np.float32), pos)
    assert np.array_equal(mesh.faces, idx)


def test_scanner_style_stl_has_no_ambiguous_pairs():
    for stem in ("chunk_binary", "chunk_ascii"):
        assert near_duplicate_pairs(load_mesh(DATA / f"{stem}.stl").vertices) == 0


def test_divergent_corner_pair_is_detected():
    """Two corners 0.9e-6 mm apart around x = 0: three.js truncates (x * 1e6 + 0.5) and merges them, numpy
    rounds to 6 decimals and keeps them apart. The vertex arrays differ, and the check reports the pair."""
    mesh = load_mesh(DATA / "pair_divergent.stl")
    pos, _ = _golden("pair_divergent")
    assert (len(pos), len(mesh.vertices)) == (4, 5)
    assert near_duplicate_pairs(mesh.vertices) == 1
    assert near_duplicate_pairs(load_mesh(DATA / "chunk_near_duplicates.stl").vertices) > 0
