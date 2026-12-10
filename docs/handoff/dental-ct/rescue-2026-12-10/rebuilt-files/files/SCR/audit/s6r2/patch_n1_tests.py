"""Round 2 of stage 6, N1's expectations on the phantom: 37-38's crowns do not touch above their CEJ (no_contact; a
contact in bone gets a small map of its own), and the borrowed plane's pair is one whose crowns touch (31-32; 41-31 is
0.8 mm apart).  usage: patch_n1_tests.py <package dir>"""
import sys
from pathlib import Path

PKG = Path(sys.argv[1])


def patch(rel, pairs):
    p = PKG / rel
    s = p.read_text(encoding="utf-8")
    for a, b in pairs:
        assert s.count(a) == 1, (rel, a[:100], s.count(a))
        s = s.replace(a, b)
    p.write_text(s, encoding="utf-8")


patch("tests/test_v0_fixes.py", [
    ('''    """The full run of stage 6 of the audit of 17.11.2026 (the test above failed): with the symmetric contact the crowns'
    contact of 37 and the third molar below its crest lay in bone and read 0.0 mm; a pair whose walk towards the roots
    meets no bone had no value and no word (v0 too).  Both are not assessed, and so is the papilla's verdict; so is a
    walk that runs through a root before any bone (review of stage 6, M4: 13-12 and 22-23 read 14.8 mm through the
    canine's root once the contact sat at its lower edge); every measured pair stays above 0 and short of the walk's
    end."""
    inter = {tuple(p["pair"]): p for p in to_json(analysis)["pairs"]["interdental"]}
    for pair, why in (((37, 38), "contact_in_bone"), ((13, 12), "walk_in_root"), ((22, 23), "walk_in_root")):''',
     '''    """The full run of stage 6 of the audit of 17.11.2026 (the test above failed): with the symmetric contact the crowns'
    contact of 37 and the third molar below its crest lay in bone and read 0.0 mm; a pair whose walk towards the roots
    meets no bone had no value and no word (v0 too).  Both are not assessed, and so is the papilla's verdict; so is a
    walk that runs through a root before any bone (review of stage 6, M4: 13-12 and 22-23 read 14.8 mm through the
    canine's root once the contact sat at its lower edge); every measured pair stays above 0 and short of the walk's
    end.  Since the recheck of stage 6 (N1) a pair's crowns are the teeth above their CEJ: the impacted 38's crown and
    37's are 3.4 mm apart - the teeth touch only below a CEJ - so 37-38 has no contact (no_contact); a contact in bone
    has its own map (test_audit_17_11_places.py)."""
    inter = {tuple(p["pair"]): p for p in to_json(analysis)["pairs"]["interdental"]}
    for pair, why in (((37, 38), "no_contact"), ((13, 12), "walk_in_root"), ((22, 23), "walk_in_root")):'''),
    ('''    """S7: a jaw with too few teeth borrows the opposing plane; its frame-dependent values are limited."""
    from dentalct.analysis import analyze_case

    arr = sitk.GetArrayFromImage(phantom.labels).copy()
    for f in L.PERMANENT_FDI:
        if L.jaw_of(f) == "lower" and f not in (31, 41):''',
     '''    """S7: a jaw with too few teeth borrows the opposing plane; its frame-dependent values are limited.  Two lower
    teeth whose crowns touch (31-32: the crowns of 41 and 31 are 0.8 mm apart on the phantom, no contact - the recheck
    of stage 6, N1)."""
    from dentalct.analysis import analyze_case

    arr = sitk.GetArrayFromImage(phantom.labels).copy()
    for f in L.PERMANENT_FDI:
        if L.jaw_of(f) == "lower" and f not in (31, 32):'''),
    ('''    idd = next(d for d in r["pairs"]["interdental"] if d["pair"] == [41, 31])
    assert idd["contact_to_crest_mm"] is not None and idd["limited"]["contact_to_crest_mm"] == why
    par = next(p for p in r["pairs"]["parallelism"] if p["pair"] == [41, 31])''',
     '''    idd = next(d for d in r["pairs"]["interdental"] if set(d["pair"]) == {31, 32})
    assert idd["contact_to_crest_mm"] is not None and idd["limited"]["contact_to_crest_mm"] == why
    par = next(p for p in r["pairs"]["parallelism"] if set(p["pair"]) == {31, 32})'''),
])
patch("tests/test_audit_17_11_places.py", [(
    '''def _two_rooted_molar():''',
    '''def test_a_contact_in_bone_is_not_assessed():
    """The recheck of stage 6, N1: the phantom's 37-38 no longer gives a contact in bone (its crowns do not touch above
    their CEJ), so a small map keeps that branch: 45's prong meets 44 across one voxel of bone, 1 mm - below the limit
    of a device that resolves 1.2 mm, so the crowns may touch - and the place of their contact lies in the bone: the
    walk to the crest starts there, not assessed (contact_in_bone), never 0.0 mm."""
    P = load_params()
    P = P.with_changes("resolution_limit_mm", value={**P["resolution_limit_mm"], "device_phantom_mm": 1.2})
    lbl = np.zeros((70, 30, 34), np.uint8)
    lbl[:20] = L.MANDIBLE
    lbl[12:20, 10:20, 7:13] = 44
    lbl[20:60, 10:20, 5:15] = 44
    lbl[12:20, 10:20, 20:26] = 45
    lbl[20:60, 10:20, 18:28] = 45
    lbl[21:24, 10:20, 16:18] = 45                         # the prong, one voxel short of 44
    lbl[21:24, 10:20, 15] = L.MANDIBLE                    # bone between them
    case = Case(_image(_hu(lbl)), _image(lbl), "probe", params=P)
    r = interdental(case, _tooth(44), _tooth(45), _LowerFrame())
    assert r["contact_gap_mm"] is None and "space_mm" not in r, r
    assert r["contact_to_crest_mm"] is None and r["not_assessed"]["contact_to_crest_mm"] == ["contact_in_bone"], r
    assert r["papilla_risk"] is None and r["not_assessed"]["papilla_risk"] == ["dependency:contact_to_crest_mm"]


def _two_rooted_molar():''')])
print("ok")
