"""Where a smallest distance is placed, on small maps whose answer is known (the review of stage 6 of the dental-ct
audit of 17.11.2026, S1, its probes; P2-03).  A crowns' contact is measured from its lower edge - Tarnow 1992 measured
from the lower edge of the contact point (phase 1, M56) - wherever along it the crowns touch, and two separate contacts
at different heights give the lower one, never a place between them; a root's closest point lies on a root, the
mesial one of two alike, the buccal one of two at one place along the arch, at the apical end of the closest part - a
root's to a structure and a pair of roots' alike (the recheck of stage 6, N3); a contact point inside another tooth is
no contact of the pair, nor are crowns a measured gap apart, and the contact lies on the crowns above their CEJ (the
recheck of stage 6, N1); and a walk to the crest that runs through a root, or a TAD site without its crest, gives no
number (B1, M4)."""
from __future__ import annotations

import numpy as np
import pytest
import SimpleITK as sitk

from dentalct import labels as L
from dentalct.analysis.bone import interdental
from dentalct.analysis.context import Case
from dentalct.analysis.structures import relation_to, tad_sites
from dentalct.analysis.teeth import lowest_place, root_proximity
from dentalct.params import load_params

SP = 0.5


def _image(arr) -> sitk.Image:
    im = sitk.GetImageFromArray(arr)
    im.SetSpacing((SP, SP, SP))
    im.SetOrigin((0.0, 0.0, 0.0))
    im.SetDirection(np.eye(3).flatten().tolist())
    return im


def _hu(lbl):
    return np.where(lbl == L.MANDIBLE, 1200.0, np.where(lbl > 0, 2000.0, 0.0)).astype(np.float32)


class _LowerFrame:
    """A lower jaw's frame: its occlusal side is +z (superior, LPS); the midline at x = ``mid`` mm, the patient's
    left beyond it; buccal away from the midline."""
    occlusal = np.array([0.0, 0.0, 1.0])

    def __init__(self, mid: float = 0.0):
        self.mid = mid

    def arc(self, p):
        return float(p[0] - self.mid), 0.0


def _pair(contacts: list[int], prong: int = 3, between: bool = False, root_at: int | None = None, params=None,
          native="image"):
    """(z, y, x) map: mandible below z = 20; tooth 44 (crown x 5..14) and tooth 45 (crown x 18..27) whose prongs
    reach x = 15..17, next to 44's crown, at the heights ``contacts``; ``between``: no prongs, a retained 85 fills
    x = 15..17 between the two crowns instead; ``root_at``: a piece of another tooth (85) three voxels high at that
    height under the contact, in the gum between the two; ``native``: the scan's own voxel (None: unknown)."""
    lbl = np.zeros((70, 30, 34), np.uint8)
    lbl[:20] = L.MANDIBLE
    lbl[12:20, 10:20, 7:13] = 44
    lbl[20:60, 10:20, 5:15] = 44
    lbl[12:20, 10:20, 20:26] = 45
    lbl[20:60, 10:20, 18:28] = 45
    if between:
        lbl[20:40, 10:20, 15:18] = 85
    if root_at is not None:
        lbl[root_at:root_at + 3, 10:20, 15:18] = 85
    for z0 in contacts:
        lbl[z0:z0 + prong, 10:20, 15:18] = 45
    return Case(_image(_hu(lbl)), _image(lbl), "probe", params=params or load_params(), native_voxel_mm=native)


def _tooth(fdi):
    apex_z, crest_z = 12 * SP, 19.5 * SP                 # the bone's top between index 19 and 20
    return {"fdi": fdi, "apex": [0.0, 0.0, apex_z], "axis": [0.0, 0.0, 1.0], "_crest_t": crest_z - apex_z}


@pytest.mark.parametrize("contacts", [[21], [21, 36], [21, 50], [36, 21]])
def test_the_contact_is_measured_from_its_lower_edge(contacts):
    """One contact over 1.5 mm of height (z 21..23), or two separate ones (a rotated or tipped neighbour): the
    distance to the crest is the lowest contact's lower edge's, 0.75 mm here (v0 0.8 from the first voxel in the
    array's order; the mean of every tied pair gave 1.3, 5.0 and 8.5 mm - a place where the crowns do not touch)."""
    r = interdental(_pair(contacts), _tooth(44), _tooth(45), _LowerFrame())
    assert r["contact_point"][2] == pytest.approx(21 * SP, abs=0.01), r
    assert r["contact_to_crest_mm"] == pytest.approx(0.75, abs=0.1), r
    assert r["contact_gap_mm"] is None or r["contact_gap_mm"] == pytest.approx(SP, abs=0.01)


def test_a_retained_tooth_between_the_crowns_is_no_contact_of_the_pair():
    """44 and 45 with a retained 85 between them: the place of their smallest distance lies inside 85 - no gap, no
    contact-to-crest, no papilla, each with its reason (v0 measured 0.3 mm from 44's surface; the mean, 10.5 mm
    through 85)."""
    r = interdental(_pair([], between=True), _tooth(44), _tooth(45), _LowerFrame())
    for k in ("contact_gap_mm", "contact_to_crest_mm"):
        assert r[k] is None and r["not_assessed"][k] == ["other_tooth_between"], r
    assert r["papilla_risk"] is None and r["not_assessed"]["papilla_risk"] == ["dependency:contact_to_crest_mm"]
    assert "papilla_risk" in r["verdicts"] and "space_mm" not in r


def test_a_walk_to_the_crest_that_meets_a_tooth_again_gives_no_number():
    """Review of stage 6, M4: the walk from the contact (z 36) leaves the crowns, runs through the gum and meets a
    piece of another tooth (z 25..27) before the bone: the bone below it is no crest of this pair - not assessed
    (walk_in_root); without that piece the same pair is measured, 8.25 mm (from the contact's lower edge to the bone's
    top between index 19 and 20)."""
    r = interdental(_pair([36], root_at=25), _tooth(44), _tooth(45), _LowerFrame())
    assert r["contact_to_crest_mm"] is None and r["not_assessed"]["contact_to_crest_mm"] == ["walk_in_root"], r
    r0 = interdental(_pair([36]), _tooth(44), _tooth(45), _LowerFrame())
    assert r0["contact_to_crest_mm"] == pytest.approx(8.25, abs=0.1), r0


def test_crowns_that_do_not_touch_have_no_contact_to_crest():
    """The recheck of stage 6, N1: 44 and 45 2 mm apart, nothing between them - a measured gap is no contact: the gap
    and the space are given; the contact-to-crest distance and the papilla risk are not assessed (no_contact), never a
    distance from the lowest of the tied places (on the phantom 41-31, 0.8 mm apart, read 0.3 mm from their roots)."""
    r = interdental(_pair([]), _tooth(44), _tooth(45), _LowerFrame())
    assert r["contact_gap_mm"] == pytest.approx(2.0, abs=0.01) and r["space_mm"] == pytest.approx(2.0, abs=0.05), r
    assert r["contact_to_crest_mm"] is None and r["not_assessed"]["contact_to_crest_mm"] == ["no_contact"], r
    assert r["papilla_risk"] is None and r["not_assessed"]["papilla_risk"] == ["dependency:contact_to_crest_mm"]
    assert "papilla_risk" in r["verdicts"]


def test_a_gap_at_the_resolution_limit_is_no_contact():
    """The second recheck of stage 6, R-b (its mutant N1L): 45's prong one empty voxel short of 44 - 1 mm between the
    voxel centres, the limit of this map (2 voxels of 0.5 mm) - is a gap seen at this resolution, no contact; one
    voxel closer, the crowns touch (the tests above)."""
    lbl = np.zeros((70, 30, 34), np.uint8)
    lbl[:20] = L.MANDIBLE
    lbl[12:20, 10:20, 7:13] = 44
    lbl[20:60, 10:20, 5:15] = 44
    lbl[12:20, 10:20, 20:26] = 45
    lbl[20:60, 10:20, 18:28] = 45
    lbl[21:24, 10:20, 16:18] = 45
    case = Case(_image(_hu(lbl)), _image(lbl), "probe", params=load_params())
    assert case.res.limit_mm == pytest.approx(2 * SP)
    r = interdental(case, _tooth(44), _tooth(45), _LowerFrame())
    assert r["contact_gap_mm"] == pytest.approx(2 * SP) and r["not_assessed"]["contact_to_crest_mm"] == ["no_contact"]


def test_a_pair_a_gap_apart_keeps_its_crest_for_the_tad_site():
    """The second recheck of stage 6, R-a: a TAD site needs the interdental crest, not a contact - 44 and 45 2 mm apart
    have no contact (no contact-to-crest, no papilla), yet the crest under the place where they come closest gives the
    site its depths: 4 mm between the roots 2 mm below the crest."""
    case = _pair([])
    t44, t45 = _tooth(44), _tooth(45)
    r = interdental(case, t44, t45, _LowerFrame())
    assert r["contact_to_crest_mm"] is None and r["_place_to_crest_mm"] is not None, r
    (site,) = tad_sites(case, {44: t44, 45: t45}, [(44, 45)], {"44-45": r})
    assert site["inter_radicular_mm"]["2"] == pytest.approx(4.0), site


def test_the_crest_kept_for_a_tad_site_needs_a_walk_clear_of_other_teeth():
    """The delta check of stage 6, its mutant RA3: for crowns a gap apart - here 45's prong one empty voxel short of 44
    at z 36..38, a gap at the limit - the crest kept for the TAD site is found by the contact's walk with its guard: a
    piece of another tooth under the place (z 25..27) gives no crest, and the site's depths are not assessed; without
    the piece the crest is 8.25 mm below the place."""
    def gap_pair(piece: bool) -> Case:
        lbl = np.zeros((70, 30, 34), np.uint8)
        lbl[:20] = L.MANDIBLE
        lbl[12:20, 10:20, 7:13] = 44
        lbl[20:60, 10:20, 5:15] = 44
        lbl[12:20, 10:20, 20:26] = 45
        lbl[20:60, 10:20, 18:28] = 45
        lbl[36:39, 10:20, 16:18] = 45
        if piece:
            lbl[25:28, 10:20, 15:18] = 85
        return Case(_image(_hu(lbl)), _image(lbl), "probe", params=load_params())

    for piece in (True, False):
        case = gap_pair(piece)
        t44, t45 = _tooth(44), _tooth(45)
        r = interdental(case, t44, t45, _LowerFrame())
        assert r["contact_point"][2] == pytest.approx(36 * SP, abs=0.01), r
        assert r["not_assessed"]["contact_to_crest_mm"] == ["no_contact"], r
        (site,) = tad_sites(case, {44: t44, 45: t45}, [(44, 45)], {"44-45": r})
        if piece:
            assert r.get("_place_to_crest_mm") is None, r
            assert all(v is None for v in site["inter_radicular_mm"].values()), site
        else:
            assert r["_place_to_crest_mm"] == pytest.approx(8.25, abs=0.1), r


def test_a_tad_site_without_its_pair_s_interdental_record_says_so():
    """The second recheck of stage 6, N-e: a TAD pair whose interdental record is missing (its crowns had no surface
    above their CEJ and crest) was left out without a word; now its levels and suitability are not assessed, with the
    dependency."""
    case = _pair([21])
    (site,) = tad_sites(case, {44: _tooth(44), 45: _tooth(45)}, [(44, 45)], {})
    assert all(v is None for v in site["inter_radicular_mm"].values()) and site["inter_radicular_mm"], site
    assert site["not_assessed"]["suitability"] == ["dependency:contact_to_crest_mm"] and "suitability" in site["verdicts"]


def test_crowns_cut_at_an_estimated_cej_are_limited():
    """The second recheck of stage 6, N-c: where a pair's crowns are cut is its teeth's CEJ; an estimated CEJ (a
    fallback) makes the pair's gap and its distance to the crest limited (cej_not_found), never values as sure as
    the others."""
    def estimated(fdi):
        return {**_tooth(fdi), "_cej_t": (20 - 12) * SP, "_cej_estimated": True}
    r = interdental(_pair([21]), estimated(44), _tooth(45), _LowerFrame())
    assert r["contact_to_crest_mm"] == pytest.approx(0.75, abs=0.1) and \
        r["limited"]["contact_to_crest_mm"] == ["cej_not_found"], r
    gap = interdental(_pair([]), estimated(44), _tooth(45), _LowerFrame())
    assert gap["limited"]["contact_gap_mm"] == gap["limited"]["space_mm"] == ["cej_not_found"], gap
    assert "contact_to_crest_mm" not in gap["limited"], gap


def test_what_is_read_from_crowns_cut_at_an_estimated_cej_is_limited_too(approved_params):
    """The second recheck of stage 6, N-c, followed: the papilla risk read from the distance to the crest of crowns cut
    at an estimated CEJ, and the TAD site whose depths start at that crest, are limited (cej_not_found) as that
    distance is - the dependents of a borrowed plane are limited alike; with both CEJs found, none is.  The site is
    judged at 2 mm here: this map's roots end above the 4 mm level."""
    def estimated(fdi):
        return {**_tooth(fdi), "_cej_t": (20 - 12) * SP, "_cej_estimated": True}
    case = _pair([21], params=approved_params.with_changes("tad_suitability_levels_mm", value=[2.0]))
    for t44 in (estimated(44), _tooth(44)):
        t45, marked = _tooth(45), bool(t44.get("_cej_estimated"))
        r = interdental(case, t44, t45, _LowerFrame())
        assert r["papilla_risk"] is not None, r
        assert (r.get("limited") or {}).get("papilla_risk") == (["cej_not_found"] if marked else None), r
        (site,) = tad_sites(case, {44: t44, 45: t45}, [(44, 45)], {"44-45": r})
        assert site["inter_radicular_mm"]["2"] == pytest.approx(4.0) and site["suitability"] is not None, site
        lim = site.get("limited") or {}
        want = ["cej_not_found"] if marked else None
        assert lim.get("inter_radicular_mm") == want and lim.get("suitability") == want, site


def test_a_tad_depth_with_the_scan_s_own_voxel_unknown_is_limited():
    """Found while fixing the second recheck of stage 6: the distances between the roots of a TAD site lost the mark
    every other distance gets when the scan's own voxel is unknown (dependency:native_voxel) - their record was a
    scratch one; now each measured level keeps it, and a scan whose voxel is known gives none."""
    for native, want in ((None, ["dependency:native_voxel"]), ("image", None)):
        case = _pair([21], native=native)
        t44, t45 = _tooth(44), _tooth(45)
        r = interdental(case, t44, t45, _LowerFrame())
        (site,) = tad_sites(case, {44: t44, 45: t45}, [(44, 45)], {"44-45": r})
        measured = [k for k, v in site["inter_radicular_mm"].items() if v is not None]
        assert measured, site
        assert all((site.get("limited") or {}).get(f"inter_radicular_mm.{k}") == want for k in measured), site


def test_the_contact_lies_on_the_crowns_above_their_cej():
    """The recheck of stage 6, N1: the labels of 44 and 45 touch below their CEJ (z 21..23, where roots would be) and
    above it (z 36..38): the contact is the crowns', its lower edge at z 36; the walk from it down meets the labels
    touching below the CEJ - no septum there: not determined (walk_in_root), never 0.75 mm from where the labels touch
    (the CEJ below z 21: that place is the crowns' contact again)."""
    def with_cej(fdi, z):
        return {**_tooth(fdi), "_cej_t": (z - 12) * SP}
    r = interdental(_pair([21, 36]), with_cej(44, 30), with_cej(45, 30), _LowerFrame())
    assert r["contact_point"][2] == pytest.approx(36 * SP, abs=0.01), r
    assert r["contact_to_crest_mm"] is None and r["not_assessed"]["contact_to_crest_mm"] == ["walk_in_root"], r
    r = interdental(_pair([21, 36]), with_cej(44, 20), with_cej(45, 20), _LowerFrame())
    assert r["contact_point"][2] == pytest.approx(21 * SP, abs=0.01), r
    assert r["contact_to_crest_mm"] == pytest.approx(0.75, abs=0.1), r


def test_a_contact_in_bone_is_not_assessed():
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


def _two_rooted_molar():
    """A lower right first molar (46) whose mesial and distal roots end at the same height, equally close to the
    canal under both; the midline far on the patient's left (+x), so the root at larger x is the mesial one."""
    lbl = np.zeros((50, 30, 30), np.uint8)
    lbl[:30] = L.MANDIBLE
    lbl[12:30, 12:18, 6:10] = 46                         # distal root (further from the midline)
    lbl[12:30, 12:18, 18:22] = 46                        # mesial root
    lbl[30:45, 10:20, 5:23] = 46                         # crown
    lbl[5:7, 13:17, :] = L.CANAL_RIGHT
    case = Case(_image(_hu(lbl)), _image(lbl), "probe2", params=load_params())
    t = {"fdi": 46, "apex": [14 * SP, 15 * SP, 12 * SP], "axis": [0.0, 0.0, 1.0], "_crest_t": (29.5 - 12) * SP}
    return case, t, lbl


def test_a_root_s_closest_point_lies_on_the_mesial_root_of_two_alike():
    """Both roots equally close to the canal: the closest point is the apical end of the mesial one - a point of a
    root, the same on either side of the patient (the mean of every tied voxel lay in the furcation, in bone)."""
    case, t, lbl = _two_rooted_molar()
    r = relation_to(case, t, [L.CANAL_RIGHT], "canal", _LowerFrame(mid=40.0))
    p = np.array(r["closest_point"])
    z, y, x = np.round(p[::-1] / SP).astype(int)
    assert lbl[z, y, x] == 46 and 18 <= x <= 21 and z == 12, (r, (z, y, x))
    mirrored = relation_to(case, t, [L.CANAL_RIGHT], "canal", _LowerFrame(mid=-40.0))   # the midline on the right
    z, y, x = np.round(np.array(mirrored["closest_point"])[::-1] / SP).astype(int)
    assert lbl[z, y, x] == 46 and 6 <= x <= 9, mirrored                                # now the other root is mesial


class _BuccalFrame:
    """Every place at the same point of the arch; the buccal side is +y."""

    def arc(self, p):
        return 0.0, float(p[1])


def test_of_two_pieces_at_one_place_along_the_arch_the_buccal_one_is_the_place():
    """The recheck of stage 6, N3 (its mutant S1o1): the lowest row holds two pieces at the same place along the arch,
    a buccal and a lingual one (an upper molar's buccal and palatal roots, equally close); the place is the buccal
    piece's - a point of a root, never the gap between them; the higher tie does not count."""
    pts = np.array([[5.0, 8.0, 1.0], [5.5, 8.0, 1.0], [5.0, 2.0, 1.0], [5.5, 2.0, 1.0], [5.0, 5.0, 3.0]])
    assert lowest_place(pts, np.array([0.0, 0.0, -1.0]), (SP, SP, SP), _BuccalFrame()) == \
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


def test_tad_depths_need_the_crest(analysis):
    """Review of stage 6, B1: the TAD levels are depths below the interdental crest - a pair without a crest found
    (13-12 and 22-23 on the test phantom: the walk runs through the canine's root) gets no inter-radicular distance at
    any level and no suitability, each with the dependency, never distances below the contact point itself.  A pair
    a gap apart has no contact, yet its crest under the place where the crowns come closest gives its depths (the
    second recheck of stage 6, R-a: 14-13 and 23-24, 0.89 mm apart)."""
    idd = {tuple(p["pair"]): p for p in analysis["pairs"]["interdental"]}
    tad = {tuple(p["pair"]): p for p in analysis["structures"]["tad_sites"]}
    without = [k for k, v in idd.items() if v.get("contact_to_crest_mm") is None
               and v.get("_place_to_crest_mm") is None and k in tad]
    assert {(13, 12), (22, 23)} <= set(without), without
    for k in ((14, 13), (23, 24)):
        assert idd[k]["not_assessed"]["contact_to_crest_mm"] == ["no_contact"] and idd[k]["_place_to_crest_mm"]
        assert any(v is not None for v in tad[k]["inter_radicular_mm"].values()), tad[k]
    for k in without:
        t = tad[k]
        assert t["inter_radicular_mm"] and all(v is None for v in t["inter_radicular_mm"].values()), t
        for level in t["inter_radicular_mm"]:
            assert t["not_assessed"][f"inter_radicular_mm.{level}"] == ["dependency:contact_to_crest_mm"], t
        assert t["suitability"] is None and t["not_assessed"]["suitability"] == ["dependency:contact_to_crest_mm"]
        assert "suitability" in t["verdicts"]
    measured = [tad[k] for k, v in idd.items() if v.get("contact_to_crest_mm") is not None and k in tad]
    assert measured and any(v is not None for t in measured for v in t["inter_radicular_mm"].values())
