"""The gate's own findings on stage 2 (mutants S1 and B4 survived): stronger tests."""
import sys
from pathlib import Path

pkg = Path(sys.argv[1])
p = pkg / "tests" / "test_audit_17_11.py"
s = p.read_text(encoding="utf-8")
a = '''def test_a_lower_tooth_is_measured_to_the_canal_of_its_side(analysis):
    sc = analysis["structures"]["sinus_canal"]
    lower = {int(f): r for f, r in sc.items() if L.jaw_of(int(f)) == "lower"}
    assert lower and all(r["structure"] == "canal" for r in lower.values())
    for f, r in lower.items():
        x = r["closest_point"][0]            # LPS: +x is the patient's left
        assert (x > 0) == (L.side_of(f) == "left"), (f, x)
'''
b = '''def _world(img, zyx: np.ndarray) -> np.ndarray:
    """LPS millimetres of (z, y, x) voxel indices."""
    D = np.array(img.GetDirection()).reshape(3, 3)
    return np.array(img.GetOrigin()) + (zyx[:, ::-1].astype(float) * np.array(img.GetSpacing())) @ D.T


def test_a_lower_tooth_is_measured_to_the_canal_of_its_side(analysis, phantom):
    """P1-04 (M8): each lower tooth's root-to-canal distance is the distance to the canal of its own side, computed
    here from the label map - not to the other side's canal across the arch (the gate's mutant S1 swapped the two
    canals and passed the earlier form of this test, which looked at the root point only)."""
    from scipy.spatial import cKDTree

    arr = sitk.GetArrayFromImage(phantom.labels)
    trees = {v: cKDTree(_world(phantom.labels, np.argwhere(arr == v))) for v in (L.CANAL_LEFT, L.CANAL_RIGHT)}
    sc = analysis["structures"]["sinus_canal"]
    lower = {int(f): r for f, r in sc.items() if L.jaw_of(int(f)) == "lower"}
    assert lower and all(r["structure"] == "canal" for r in lower.values())
    measured = 0
    for f, r in lower.items():
        own = L.CANAL_LEFT if L.side_of(f) == "left" else L.CANAL_RIGHT
        other = L.CANAL_RIGHT if own == L.CANAL_LEFT else L.CANAL_LEFT
        x = r["closest_point"][0]            # LPS: +x is the patient's left
        assert (x > 0) == (L.side_of(f) == "left"), (f, x)
        d_own, d_other = trees[own].query(r["closest_point"])[0], trees[other].query(r["closest_point"])[0]
        v = r.get("min_root_distance_mm")
        if v is not None:
            measured += 1
            assert abs(v - d_own) < 1.0 and v < d_other - 5.0, (f, v, d_own, d_other)
    assert measured                              # some distance is above the resolution limit on the phantom


def test_a_side_without_a_valid_ray_is_not_assessed_never_left_out(analysis, monkeypatch):
    """P1-06 (the gate's mutant B4): at a level where no ray of a side reaches bone without another tooth, the side
    stays in the result, not assessed with its reason - never missing, which would read as nothing to say."""
    from dentalct.analysis import bone as B
    from dentalct.analysis.frame import frame_for

    case, frames = analysis["_case"], analysis["_frames"]
    monkeypatch.setattr(B, "_ray", lambda *a, **k: {"valid": False})
    r = B.thickness_at(case, analysis["teeth"][11], frame_for(frames, 11), 3.0)
    assert set(r) == {"buccal", "lingual"}
    for e in r.values():
        assert e["bone_present"] is None and e.get("thickness_mm") is None
        assert e["not_assessed"]["thickness_mm"] == ["dependency:roots_at_level"]
'''
assert s.count(a) == 1
s = s.replace(a, b)
p.write_text(s, encoding="utf-8")
print("ok")
