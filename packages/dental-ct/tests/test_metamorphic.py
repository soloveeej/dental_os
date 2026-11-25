"""Metamorphic tests of the analysis (dental-ct audit of 17.11.2026, P2-03; R-MEAS-06, its mirror part).

The phantom's own checks compare the analysis with the generator's parameters - code agreeing with its own
definitions.  These compare the analysis with itself under a change whose effect is known without any number of the
phantom: its mirror image - the volume reflected left-right, every tooth number moved to the other side (16 -> 26),
the left and right canals and sinuses swapped - is the same anatomy of a patient whose sides are exchanged, so
what the analysis says of 16 it must say of 26, of 36's canal what it says of 46's.  Points are compared reflected
(x -> c - x), directions with x negated.

What it can find: whatever depends on the side or on the array's order - a side taken from a number instead of the
anatomy, the sign of the left-right axis, a measurement that depends on which side is scanned first, a tie broken
by the first voxel.  What it cannot: an error that treats both sides alike - every lower tooth measured to the other
side's canal, on both sides, mirrors into itself (the review of stage 6, mutant X1); that one has its own test
(test_audit_17_11.py::test_a_lower_tooth_is_measured_to_the_canal_of_its_side).  The scope: the mirror only - the
other transforms R-MEAS-06 names (translation, rotation, another voxel step, the slices' order) are not tested yet -
and the analysis only, not the fusion; with every parameter pending (verdicts disabled) and with every parameter
approved (verdicts given), the same comparisons.

Compared: every measurement and verdict of every tooth, of each root to its canal or sinus, of each pair of roots and
of neighbouring crowns, of the implant and TAD sites, the eruption, the transverse widths and the airway; the places
where a smallest distance is reached; the restorations, the inventory, the jaws' frames, the dentition and orientation
records and the flags (their codes, teeth or pairs and severity - their free text is not).  The tests found two side errors of
v0, fixed with them: the crowns' contact took the first tooth of the pair in arch order (the patient's right one)
against the whole of the second, so a pair measured differently on the two sides (the contact's height above the crest
given on one side and not the other, the TAD distances apart by up to 1.2 mm); and every place of a smallest distance
was the first voxel in the array's order on the first tooth - a reflection reverses that order and the first tooth.
A place is now :func:`dentalct.analysis.teeth.lowest_place`'s: the lower edge of a contact, the apical end of a root's
closest part (the review of stage 6, S1), the root-proximity height above the pair's own apical level."""
from __future__ import annotations

import math
import re

import numpy as np
import pytest
import SimpleITK as sitk

from dentalct import labels as L

SWAP = {L.CANAL_LEFT: L.CANAL_RIGHT, L.CANAL_RIGHT: L.CANAL_LEFT, L.SINUS_LEFT: L.SINUS_RIGHT,
        L.SINUS_RIGHT: L.SINUS_LEFT, L.INCISIVE_CANAL_LEFT: L.INCISIVE_CANAL_RIGHT,
        L.INCISIVE_CANAL_RIGHT: L.INCISIVE_CANAL_LEFT}
TOL_MM, TOL_DEG = 0.06, 0.2
VECTORS = {"axis"}                       # directions: x -> -x
SIGNED = {"arc_mm"}                      # the position along the arch, negative on the patient's right
SKIP = {"fdi", "name", "flags", "_profile"}          # the number and its words; flags: compared on their own below
# where a smallest distance is reached (lowest_place): compared on their own below
PLACES = {"closest_point", "point", "contact_point", "at_height_above_apex_mm"}
WORDS = {"right": "left", "left": "right", "canal_right": "canal_left", "canal_left": "canal_right",
         "sinus_right": "sinus_left", "sinus_left": "sinus_right"}


def _mirror_value(v: int) -> int:
    if L.is_tooth(v):
        return L.mirror_fdi(v)
    if L.is_pulp(v):
        return L.PULP_OFFSET + L.mirror_fdi(v - L.PULP_OFFSET)
    return SWAP.get(v, v)


def _reflected(img: sitk.Image, relabel: bool = False) -> sitk.Image:
    a = np.ascontiguousarray(sitk.GetArrayFromImage(img)[:, :, ::-1])
    if relabel:
        out = np.zeros_like(a)
        for v in np.unique(a):
            out[a == v] = _mirror_value(int(v))
        a = out
    m = sitk.GetImageFromArray(a)
    m.CopyInformation(img)
    return m


@pytest.fixture(scope="module", params=["pending", "approved"])
def mirror(request, phantom):
    """The phantom's analysis and its mirror image's - with every parameter pending, and with every one approved (the
    verdicts given: review of stage 6, S2); ``c``: x' = c - x maps a point to its reflection."""
    from dentalct.analysis import analyze_case

    approved = request.param == "approved"
    analysis = request.getfixturevalue("analysis_approved" if approved else "analysis")
    params = request.getfixturevalue("approved_params") if approved else None
    img = phantom.labels
    assert np.allclose(np.array(img.GetDirection()).reshape(3, 3), np.eye(3))       # x is the array's last axis
    c = 2 * img.GetOrigin()[0] + (img.GetSize()[0] - 1) * img.GetSpacing()[0]
    mir = analyze_case(_reflected(phantom.hu), _reflected(phantom.labels, relabel=True), "phantom:mirror",
                       trust_phantom_id=True, log=lambda *a: None, params=params)
    if approved:                     # the verdicts are given on both sides: compared below, not null on null
        assert any(v.get("status") == "enabled" for v in _verdicts(analysis)), "no verdict given"
    return analysis, mir, c


def _verdicts(res) -> list[dict]:
    out = []

    def walk(x):
        if isinstance(x, dict):
            out.extend(v for v in (x.get("verdicts") or {}).values() if isinstance(v, dict))
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
    walk(res)
    return out


def _get(d: dict, fdi: int):
    """An entry keyed by tooth number: int keys in memory, text keys in JSON."""
    return d.get(fdi, d.get(str(fdi)))


def _mirror_text(x: str) -> str:
    """A text with a side in it, the other side's (``not_found:canal_right`` -> ``not_found:canal_left``)."""
    head, sep, tail = x.rpartition(":")
    return head + sep + WORDS.get(tail, tail) if sep else WORDS.get(x, x)


def _is_point(v) -> bool:
    return isinstance(v, list) and len(v) == 3 and all(isinstance(x, (int, float)) and not isinstance(x, bool)
                                                       for x in v)


def _diff(p, q, c: float, path: tuple, out: list, places: bool | None = False) -> None:
    """Every difference between ``p`` (of a tooth or structure) and ``q`` (of its mirror) other than the reflection;
    ``places``: False - the places of a smallest distance left out, True - only those compared, None - everything."""
    key = next((k for k in reversed(path) if isinstance(k, str)), "")
    if key in SKIP or (places is False and key in PLACES):
        return
    leaf = not isinstance(p, dict) and not (isinstance(p, list) and any(
        isinstance(x, (dict, list)) and not _is_point(x) for x in p))
    if places is True and leaf and key not in PLACES:
        return
    if isinstance(p, dict) and isinstance(q, dict):
        for k in sorted(set(p) | set(q), key=str):
            _diff(p.get(k), q.get(k), c, path + (k,), out, places)
    elif _is_point(p) and _is_point(q):
        want = [-p[0], p[1], p[2]] if key in VECTORS else [c - p[0], p[1], p[2]]
        if not np.allclose(want, q, atol=TOL_MM if key not in VECTORS else 0.01):
            out.append((path, p, q))
    elif isinstance(p, list) and isinstance(q, list):
        if len(p) != len(q):
            out.append((path, p, q))
        elif p and all(_is_point(x) for x in p + q):      # several apices: the same set, reflected
            a = sorted((round(c - x[0], 1), x[1], x[2]) for x in p)
            b = sorted((round(x[0], 1), x[1], x[2]) for x in q)
            if not np.allclose(a, b, atol=TOL_MM + 0.05):
                out.append((path, p, q))
        else:
            for i, (x, y) in enumerate(zip(p, q)):
                _diff(x, y, c, path + (i,), out, places)
    elif isinstance(p, str) and isinstance(q, str):
        if _mirror_text(p) != q:
            out.append((path, p, q))
    elif isinstance(p, (int, float)) and isinstance(q, (int, float)) and not isinstance(p, bool):
        want = -p if key in SIGNED else p
        if not math.isclose(float(want), float(q), abs_tol=TOL_DEG if key.endswith("_deg") else TOL_MM):
            out.append((path, p, q))
    elif p != q:
        out.append((path, p, q))


def test_the_mirror_image_is_analysed_as_the_same_patient_with_the_sides_exchanged(mirror):
    """R-MEAS-06, its mirror part: the mirror image is the same patient with the sides exchanged - every tooth there,
    under the other side's number, and the orientation judged alike."""
    a, m, _ = mirror
    assert not a.get("blocked") and not m.get("blocked")
    assert sorted(int(f) for f in m["teeth"]) == sorted(L.mirror_fdi(int(f)) for f in a["teeth"])
    assert m["qa"]["orientation"]["status"] == a["qa"]["orientation"]["status"]


def test_every_tooth_measures_as_its_mirror(mirror):
    a, m, c = mirror
    bad: list = []
    for f, t in a["teeth"].items():
        _diff(t, _get(m["teeth"], L.mirror_fdi(int(f))), c, (int(f),), bad)
    assert not bad, bad[:25]


def test_each_root_measures_to_the_canal_and_sinus_of_its_mirror(mirror):
    a, m, c = mirror
    bad: list = []
    theirs = m["structures"].get("sinus_canal") or {}
    for f, r in (a["structures"].get("sinus_canal") or {}).items():
        _diff(r, _get(theirs, L.mirror_fdi(int(f))), c, ("sinus_canal", int(f)), bad)
    assert not bad, bad[:25]


def test_each_pair_of_roots_measures_as_its_mirror(mirror):
    a, m, c = mirror

    def by_pair(res, mirrored: bool):
        return {frozenset(L.mirror_fdi(int(x)) if mirrored else int(x) for x in p["pair"]): p
                for p in (res.get("pairs") or {}).get("root_proximity") or []}

    left, right = by_pair(a, True), by_pair(m, False)
    assert left and set(left) == set(right)
    bad: list = []
    for k, p in left.items():
        _diff({x: y for x, y in p.items() if x != "pair"}, {x: y for x, y in right[k].items() if x != "pair"}, c,
              ("root_proximity", tuple(sorted(k))), bad)
    assert not bad, bad[:25]


def test_each_site_pair_and_structure_measures_as_its_mirror(mirror):
    """The implant and TAD sites, the contacts and parallelism of neighbours, the eruption of third molars, the
    transverse widths and inclinations and the airway: each as its mirror's (a sign taken from the arch position, a
    structure of the wrong side or a left-right axis breaks it)."""
    a, m, c = mirror
    sa, sm = a["structures"], m["structures"]
    bad: list = []

    def keyed(items, mirrored: bool, by: str):
        if by == "fdi":
            return {L.mirror_fdi(int(x["fdi"])) if mirrored else int(x["fdi"]): x for x in items or []}
        return {frozenset(L.mirror_fdi(int(f)) if mirrored else int(f) for f in x["pair"]): x for x in items or []}

    lists = {"implant_sites": (sa.get("implant_sites"), sm.get("implant_sites"), "fdi"),
             "tad_sites": (sa.get("tad_sites"), sm.get("tad_sites"), "pair")}
    for kind in ("interdental", "parallelism"):
        lists[kind] = ((a.get("pairs") or {}).get(kind), (m.get("pairs") or {}).get(kind), "pair")
    for kind, (mine, theirs, by) in lists.items():
        left, right = keyed(mine, True, by), keyed(theirs, False, by)
        assert left and set(left) == set(right), kind
        for k, x in left.items():
            _diff({n: v for n, v in x.items() if n not in ("pair", "fdi")},
                  {n: v for n, v in right[k].items() if n not in ("pair", "fdi")}, c, (kind, str(k)), bad)
            if kind == "interdental":         # the contact point: the mean of every closest pair's midpoints
                _diff({"contact": x["contact_point"]}, {"contact": right[k]["contact_point"]}, c, (kind, str(k)), bad)
    for f, e in (sa.get("eruption") or {}).items():
        _diff(e, _get(sm.get("eruption") or {}, L.mirror_fdi(int(f))), c, ("eruption", int(f)), bad)
    for jaw, t in (sa.get("transverse") or {}).items():
        u = (sm.get("transverse") or {}).get(jaw) or {}
        assert sorted(L.mirror_fdi(int(f)) for f in t.get("molars") or []) == sorted(int(f) for f in u.get("molars") or [])
        mine = {L.mirror_fdi(int(f)): v for f, v in (t.get("inclination_deg") or {}).items()}
        _diff(mine, {int(f): v for f, v in (u.get("inclination_deg") or {}).items()}, c,
              ("transverse", jaw, "inclination_deg"), bad)
        _diff({k: v for k, v in t.items() if k not in ("molars", "inclination_deg")},
              {k: v for k, v in u.items() if k not in ("molars", "inclination_deg")}, c, ("transverse", jaw), bad)
    _diff(sa.get("airway"), sm.get("airway"), c, ("airway",), bad)
    assert not bad, bad[:25]


def test_the_place_of_a_smallest_distance_is_the_mirror_s_too(mirror):
    """The closest point of a root to its canal or sinus, and the place and height of two roots' closest approach:
    the mirror's (v0 took the first closest voxel in the array's order, on the first tooth of the pair)."""
    a, m, c = mirror
    bad: list = []
    theirs = m["structures"].get("sinus_canal") or {}
    for f, r in (a["structures"].get("sinus_canal") or {}).items():
        _diff(r, _get(theirs, L.mirror_fdi(int(f))), c, ("sinus_canal", int(f)), bad, places=True)
    pairs = {frozenset(int(x) for x in p["pair"]): p for p in (m.get("pairs") or {}).get("root_proximity") or []}
    for p in (a.get("pairs") or {}).get("root_proximity") or []:
        q = pairs[frozenset(L.mirror_fdi(int(x)) for x in p["pair"])]
        _diff({k: v for k, v in p.items() if k != "pair"}, {k: v for k, v in q.items() if k != "pair"}, c,
              ("root_proximity", tuple(p["pair"])), bad, places=True)
    assert not bad, bad[:25]


SIDE = re.compile(r"(?<![a-z])(left|right)(?![a-z])")


def _swap_sides(x: str) -> str:
    """``lower_left`` -> ``lower_right``: a side word in a name or text, the other side's."""
    return SIDE.sub(lambda m: "right" if m.group(1) == "left" else "left", x)


def _sided(x, swap: bool = True):
    """A record with every side word in its keys and text swapped (``swap``), its lists in a fixed order (their order
    is the array's or the arch's, which a reflection reverses)."""
    def side(v):
        return _swap_sides(v) if swap and isinstance(v, str) else v
    if isinstance(x, dict):
        return {side(k): _sided(v, swap) for k, v in x.items()}
    if isinstance(x, list):
        return sorted((_sided(v, swap) for v in x), key=repr)
    return side(x)


def _teeth(xs) -> list[int]:
    return sorted(L.mirror_fdi(int(f)) for f in xs or [])


def _flags(res) -> list[tuple]:
    """The flags of the analysis and of every tooth as (code, severity, tooth, pair): who and what, not the words - a
    tooth's own flag is a line of text (teeth.py), on that tooth.  A pair's flag is compared by its pair: the tooth it
    names is the pair's first in arch order (the patient's right first) - the distal one on the right, the mesial one
    on the left, and of a midline pair (31-41) no single tooth could be the mirror's (the stage 6 record, "Відкрите")."""
    out = []
    for f, tooth in [(f, None) for f in res.get("flags") or []] + \
            [(g, int(k)) for k, t in res["teeth"].items() for g in t.get("flags") or []]:
        if isinstance(f, str):
            out.append((f, None, tooth, None))
            continue
        pair = (f.get("data") or {}).get("pair")
        out.append((f.get("code"), f.get("severity"), None if pair else f.get("fdi") or tooth,
                    tuple(sorted(pair)) if pair else None))
    return sorted(out, key=repr)


def test_restorations_inventory_frames_qa_and_flags_are_the_mirror_s(mirror):
    """Review of stage 6, S2: what the tests above left out - a restoration placed on the wrong side (its mutant X3), a
    tooth missing on the wrong side in the inventory, a jaw's frame or arch, the dentition and orientation records, a
    flag raised on the other side's tooth."""
    a, m, c = mirror
    bad: list = []
    ra, rm = a.get("restorations") or {}, m.get("restorations") or {}
    assert set(ra) == set(rm)
    for kind in ra:
        def mine(r):                    # the teeth as a tuple: three tooth numbers are no point to reflect
            return {**r, "centroid": [c - r["centroid"][0], *r["centroid"][1:]],
                    **{k: tuple(_teeth(r[k])) for k in ("touches_teeth",) if k in r},
                    **({"on_tooth": L.mirror_fdi(int(r["on_tooth"]))} if r.get("on_tooth") else {})}

        def key(r):
            return tuple(round(x) for x in r["centroid"])
        left = sorted((mine(r) for r in ra[kind]), key=key)
        right = sorted(({**r, **{k: tuple(sorted(int(f) for f in r[k])) for k in ("touches_teeth",) if k in r}}
                        for r in rm[kind]), key=key)
        assert len(left) == len(right), kind
        for i, (x, y) in enumerate(zip(left, right)):
            _diff({k: v for k, v in x.items() if k != "centroid"}, {k: v for k, v in y.items() if k != "centroid"}, c,
                  ("restorations", kind, i), bad, places=None)
            if not np.allclose(x["centroid"], y["centroid"], atol=TOL_MM):
                bad.append((("restorations", kind, i, "centroid"), x["centroid"], y["centroid"]))
    ia, im = a.get("inventory") or {}, m.get("inventory") or {}
    assert set(ia) == set(im)
    for k in ia:
        if isinstance(ia[k], list) and all(isinstance(f, int) for f in ia[k]):
            if _teeth(ia[k]) != sorted(im[k]):
                bad.append((("inventory", k), ia[k], im[k]))
        elif ia[k] != im[k]:
            bad.append((("inventory", k), ia[k], im[k]))
    for jaw, f in (a.get("frames") or {}).items():
        if not isinstance(f, dict):
            _diff(f, (m.get("frames") or {}).get(jaw), c, ("frames", jaw), bad, places=None)
            continue
        g = m["frames"][jaw]
        for k in ("normal_superior", "posterior"):                     # directions: x negated
            if not np.allclose([-f[k][0], *f[k][1:]], g[k], atol=0.01):
                bad.append((("frames", jaw, k), f[k], g[k]))
        if not np.allclose([f["left"][0], -f["left"][1], -f["left"][2]], g["left"], atol=0.01):
            bad.append((("frames", jaw, "left"), f["left"], g["left"]))  # the patient's left: still +x
        if not np.allclose([c - f["origin"][0], *f["origin"][1:]], g["origin"], atol=TOL_MM):
            bad.append((("frames", jaw, "origin"), f["origin"], g["origin"]))
        if f.get("arch") or g.get("arch"):                              # v = a u^2 + b u + c, u = the left axis
            fa, ga = f["arch"], g["arch"]
            if not np.allclose([fa["a"], -fa["b"], fa["c"]], [ga["a"], ga["b"], ga["c"]], atol=0.01):
                bad.append((("frames", jaw, "arch"), fa, ga))
        if _teeth(f.get("teeth_used")) != sorted(g.get("teeth_used") or []):
            bad.append((("frames", jaw, "teeth_used"), f.get("teeth_used"), g.get("teeth_used")))
        if f.get("jaw") != g.get("jaw") or not math.isclose(f["plane_rms_mm"], g["plane_rms_mm"], abs_tol=TOL_MM):
            bad.append((("frames", jaw), f.get("plane_rms_mm"), g.get("plane_rms_mm")))
    qa, qm = a.get("qa") or {}, m.get("qa") or {}
    for k in ("status", "dentition", "orientation"):          # the mirror's, its sides swapped back
        if _sided(qa.get(k), swap=False) != _sided(qm.get(k)):
            bad.append((("qa", k), qa.get(k), qm.get(k)))
    mine = sorted(((code, sev, L.mirror_fdi(f) if f else f, tuple(sorted(L.mirror_fdi(x) for x in p)) if p else p)
                   for code, sev, f, p in _flags(a)), key=repr)
    if mine != _flags(m):
        bad.append((("flags",), mine, _flags(m)))
    assert not bad, bad[:25]
