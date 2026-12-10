"""Round 2 of stage 6, N3: tests of the buccal tie-break and of the apical end of a root's closest part (relation_to,
root_proximity) - the recheck's surviving mutants S1o1, S1o2, S1o3.  usage: patch_n3.py <package dir>"""
import sys
from pathlib import Path

p = Path(sys.argv[1]) / "tests/test_audit_17_11_places.py"
s = p.read_text(encoding="utf-8")


def rep(a, b):
    global s
    assert s.count(a) == 1, (a[:100], s.count(a))
    s = s.replace(a, b)


rep('''at different heights give the lower one, never a place between them; a root's closest point lies on a root, the
mesial one of two alike; a contact point inside another tooth is no contact of the pair, nor are crowns a measured gap
apart, and the contact lies on the crowns above their CEJ (the recheck of stage 6, N1); and a walk to the crest that
runs through a root, or a TAD site without its crest, gives no number (B1, M4)."""''',
    '''at different heights give the lower one, never a place between them; a root's closest point lies on a root, the
mesial one of two alike, the buccal one of two at one place along the arch, at the apical end of the closest part - a
root's to a structure and a pair of roots' alike (the recheck of stage 6, N3); a contact point inside another tooth is
no contact of the pair, nor are crowns a measured gap apart, and the contact lies on the crowns above their CEJ (the
recheck of stage 6, N1); and a walk to the crest that runs through a root, or a TAD site without its crest, gives no
number (B1, M4)."""''')
rep('''from dentalct.analysis.structures import relation_to
''', '''from dentalct.analysis.structures import relation_to
from dentalct.analysis.teeth import lowest_place, root_proximity
''')
rep('''def test_tad_depths_need_the_crest(analysis):''',
    '''class _BuccalFrame:
    """Every place at the same point of the arch; the buccal side is +y."""

    def arc(self, p):
        return 0.0, float(p[1])


def test_of_two_pieces_at_one_place_along_the_arch_the_buccal_one_is_the_place():
    """The recheck of stage 6, N3 (its mutant S1o1): the lowest row holds two pieces at the same place along the arch,
    a buccal and a lingual one (an upper molar's buccal and palatal roots, equally close); the place is the buccal
    piece's - a point of a root, never the gap between them; the higher tie does not count."""
    pts = np.array([[5.0, 8.0, 1.0], [5.5, 8.0, 1.0], [5.0, 2.0, 1.0], [5.5, 2.0, 1.0], [5.0, 5.0, 3.0]])
    assert lowest_place(pts, np.array([0.0, 0.0, -1.0]), (SP, SP, SP), _BuccalFrame()) == \\
        pytest.approx([5.25, 8.0, 1.0])


def _parallel_roots():
    """A lower 44 and 45 whose roots run side by side 2 mm apart from their apices (z 12) up to the crest (z 29.5),
    and a canal beside 45's root over its whole length: along each root, every facing voxel is equally close."""
    lbl = np.zeros((50, 30, 34), np.uint8)
    lbl[:30] = L.MANDIBLE
    lbl[12:30, 12:18, 8:12] = 44                         # root
    lbl[30:45, 10:20, 6:14] = 44                         # crown
    lbl[12:30, 12:18, 16:20] = 45
    lbl[30:45, 10:20, 16:24] = 45
    lbl[5:30, 13:17, 25:27] = L.CANAL_RIGHT
    case = Case(_image(_hu(lbl)), _image(lbl), "probe3", params=load_params())
    teeth = {f: {"fdi": f, "apex": [x * SP, 15 * SP, 12 * SP], "axis": [0.0, 0.0, 1.0], "_crest_t": (29.5 - 12) * SP}
             for f, x in ((44, 10), (45, 18))}
    return case, teeth, lbl


def test_a_root_s_closest_point_is_the_apical_end_of_its_closest_part():
    """The recheck of stage 6, N3 (its mutant S1o2): 45's root faces the canal equally closely from its apex to the
    crest; the closest point is the apical end of that strip (z 12), never its coronal end (z 29)."""
    case, teeth, lbl = _parallel_roots()
    r = relation_to(case, teeth[45], [L.CANAL_RIGHT], "canal", _LowerFrame(mid=40.0))
    z, y, x = np.round(np.array(r["closest_point"])[::-1] / SP, 1)
    assert (z, x) == (12, 19) and 13 <= y <= 16 and r["min_root_distance_mm"] == pytest.approx(3.0), r


def test_two_roots_closest_place_is_the_apical_end_of_their_closest_parts():
    """The recheck of stage 6, N3 (its mutant S1o3): 44's and 45's roots face each other 2.5 mm apart (between the
    voxel centres) from their apices to the crest; the place is the apical end, at the apices' height, never 8.5 mm
    above them at the crest."""
    case, teeth, lbl = _parallel_roots()
    r = root_proximity(case, teeth[44], teeth[45], _LowerFrame(mid=40.0))
    assert r["min_root_distance_mm"] == pytest.approx(2.5) and r["at_height_above_apex_mm"] == 0.0, r
    assert r["point"][2] == pytest.approx(12 * SP) and r["point"][0] == pytest.approx(13.5 * SP), r


def test_tad_depths_need_the_crest(analysis):''')
p.write_text(s, encoding="utf-8")
print("ok")
