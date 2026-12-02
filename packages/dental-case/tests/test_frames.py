"""Rigid transforms, the graph of a case, the modules' axis conventions and the parameter file (docs/phase2.md,
sections 1-2; PLT-REG-01)."""
import math

import pytest
import yaml

from dentalcase import conventions as C
from dentalcase import frames as F
from dentalcase import params as P


def rot(axis, deg, t=(0.0, 0.0, 0.0)):
    """A rigid transform: a rotation about a unit axis (Rodrigues) and a translation."""
    x, y, z = axis
    n = math.sqrt(x * x + y * y + z * z)
    x, y, z = x / n, y / n, z / n
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    C1 = 1 - c
    R = [[c + x * x * C1, x * y * C1 - z * s, x * z * C1 + y * s],
         [y * x * C1 + z * s, c + y * y * C1, y * z * C1 - x * s],
         [z * x * C1 - y * s, z * y * C1 + x * s, c + z * z * C1]]
    return tuple(tuple(R[i]) + (t[i],) for i in range(3)) + ((0.0, 0.0, 0.0, 1.0),)


POINTS = [(0.0, 0.0, 0.0), (30.0, -20.0, 10.0), (-25.0, 40.0, -15.0)]
A = rot((1, 2, 3), 33.0, (12.0, -4.5, 7.25))
B = rot((-2, 1, 0.5), -71.0, (-3.0, 18.0, 0.5))


def test_a_rotation_with_a_translation_is_rigid_and_its_inverse_undoes_it():
    assert F.is_rigid(A) and F.is_rigid(F.identity())
    assert F.round_trip_error(A, POINTS) < 1e-9
    assert F.max_distance(F.compose(A, F.inverse(A)), F.identity(), POINTS) < 1e-9
    assert F.rotation_deg(A) == pytest.approx(33.0, abs=1e-9)


def test_compose_applies_the_right_matrix_first():
    p = (1.0, 2.0, 3.0)
    assert F.apply(F.compose(A, B), p) == pytest.approx(F.apply(A, F.apply(B, p)))
    assert F.apply(F.compose(A, B), p) != pytest.approx(F.apply(B, F.apply(A, p)))


def test_the_inverse_is_not_the_transpose_of_the_whole_matrix():
    whole_transpose = tuple(tuple(A[j][i] for j in range(4)) for i in range(4))
    assert F.problems(whole_transpose) == ["last_row"]
    assert F.apply(F.inverse(A), F.apply(A, (5.0, 6.0, 7.0))) == pytest.approx((5.0, 6.0, 7.0))


@pytest.mark.parametrize("m, code", [
    ([[1, 0, 0, 0]] * 3, "not_4x4"),
    ([[1, 0, 0], [0, 1, 0], [0, 0, 1], [0, 0, 0]], "not_4x4"),
    ("identity", "not_4x4"),
    ([[True, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]], "not_a_number"),
    ([[1, 0, 0, "0"], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]], "not_a_number"),
    ([[1, 0, 0, None], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]], "not_a_number"),
    ([[1, 0, 0, float("nan")], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]], "not_finite"),
    ([[1, 0, 0, float("inf")], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]], "not_finite"),
    ([[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 2]], "last_row"),
    ([[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0], [0.1, 0, 0, 1]], "last_row"),
    ([[2, 0, 0, 0], [0, 2, 0, 0], [0, 0, 2, 0], [0, 0, 0, 1]], "not_orthonormal"),      # a scale folded in
    ([[1, 0.2, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]], "not_orthonormal"),    # a shear
    ([[-1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]], "reflection"),          # a mirror
])
def test_what_is_not_a_rigid_transform_is_named(m, code):
    assert code in F.problems(m)
    with pytest.raises(ValueError):
        F.matrix(m)


def test_a_scale_folded_in_is_also_no_determinant_one():
    assert set(F.problems([[2, 0, 0, 0], [0, 2, 0, 0], [0, 0, 2, 0], [0, 0, 0, 1]])) == {"not_orthonormal",
                                                                                          "determinant"}


def test_a_module_matrix_rounded_to_six_decimals_is_still_rigid():
    """dental-ct writes its matrices rounded to six decimals: every such matrix is taken, of thousands of rotations
    with translations of a mouth's size; one rounded far coarser is not."""
    import random
    rng = random.Random(20901130)
    for _ in range(3000):
        m = rot((rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-1, 1) + 1e-3), rng.uniform(-180, 180),
                tuple(rng.uniform(-120, 120) for _ in range(3)))
        assert F.is_rigid(tuple(tuple(round(x, 6) for x in r) for r in m))
    off = tuple(tuple(round(x, 2) for x in r) for r in A)
    assert not F.is_rigid(off)


def edge(i, frm, to, m, body="cranium", level="geometric", scale=1.0):
    return F.Edge(i, frm, to, body, m, "test", {}, level, scale)


def test_an_edge_is_rigid_within_one_body_between_two_frames():
    with pytest.raises(ValueError):
        edge("e", "a", "b", [[-1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]])
    with pytest.raises(ValueError):
        edge("e", "a", "b", A, body="both")
    with pytest.raises(ValueError):
        edge("e", "a", "a", A)
    with pytest.raises(ValueError):
        edge("e", "a", "b", A, level="semantic")
    with pytest.raises(ValueError):
        F.Graph([edge("e", "a", "b", A), edge("e", "b", "c", B)])


def test_a_path_walks_edges_both_ways_and_stays_in_its_body():
    g = F.Graph([edge("ab", "a", "b", A), edge("cb", "c", "b", B), edge("am", "a", "c", A, body="mandible")])
    paths = g.paths("a", "c", "cranium")
    assert [[(e.id, fwd) for e, fwd in p] for p in paths] == [[("ab", True), ("cb", False)]]
    m = F.Graph.compose_path(paths[0])
    assert F.max_distance(m, F.compose(F.inverse(B), A), POINTS) < 1e-9
    assert [[e.id for e, _ in p] for p in g.paths("a", "c", "mandible")] == [["am"]]
    assert g.paths("a", "a", "cranium") == []


def test_the_level_of_a_path_is_its_worst_edge():
    g = F.Graph([edge("ab", "a", "b", A), edge("bc", "b", "c", B, level="approximate")])
    assert F.Graph.path_level(g.paths("a", "c", "cranium")[0]) == "approximate"
    assert F.Graph.path_level(g.paths("a", "b", "cranium")[0]) == "geometric"
    assert F.worst([]) == "semantic"


def test_a_cycle_that_closes_has_no_error_and_one_that_does_not_has_its_own():
    closing = F.Graph([edge("ab", "a", "b", A), edge("bc", "b", "c", B), edge("ac", "a", "c", F.compose(B, A))])
    [cyc] = closing.cycles(lambda f: POINTS)
    assert cyc["edges"] == ["ab", "ac", "bc"] and cyc["closure_mm"] < 1e-9 and cyc["points"] == 3
    moved = F.compose(rot((0, 0, 1), 0.0, (0.5, 0.0, 0.0)), F.compose(B, A))      # half a millimetre off
    [cyc] = F.Graph([edge("ab", "a", "b", A), edge("bc", "b", "c", B), edge("ac", "a", "c", moved)]).cycles(
        lambda f: POINTS)
    assert cyc["closure_mm"] == pytest.approx(0.5, abs=1e-9)
    assert F.Graph([edge("ab", "a", "b", A), edge("bc", "b", "c", B), edge("ac", "a", "c", moved)]).cycles(
        lambda f: [])[0]["closure_mm"] is None


def test_an_edge_with_a_scale_is_composed_with_it_and_undone_exactly():
    """Phase 4: dental-face's fit of a face scan to the teeth is a similarity - its scale a number apart, never in
    the matrix; a path through such an edge applies it, and walks it backwards by its exact inverse."""
    s = 1.05
    m, back = F.similarity(A, s), F.inverse_similarity(A, s)
    assert F.is_rigid(A) and not F.is_rigid(m)                      # the stored matrix stays rigid
    for p in POINTS:
        rotated = [F.apply(A, p)[i] - A[i][3] for i in range(3)]              # R · p
        assert F.apply(m, p) == pytest.approx([s * rotated[i] + A[i][3] for i in range(3)])    # s · R · p + t
        assert F.apply(back, F.apply(m, p)) == pytest.approx(p, abs=1e-9)
    g = F.Graph([edge("fs", "face", "scan", A, scale=s), edge("sc", "scan", "ct", B)])
    [path] = g.paths("face", "ct", "cranium")
    assert F.max_distance(F.Graph.compose_path(path), F.compose(B, m), POINTS) < 1e-9
    [home] = g.paths("ct", "face", "cranium")
    assert F.max_distance(F.compose(F.Graph.compose_path(home), F.Graph.compose_path(path)), F.identity(),
                          POINTS) < 1e-9
    assert F.max_distance(F.Graph.compose_path(path), F.compose(B, A), POINTS) > 1.0     # not the rigid parts alone
    for bad in (0.0, -1.0, math.inf, math.nan, True):
        with pytest.raises(ValueError):
            edge("e", "a", "b", A, scale=bad)


def test_a_cycle_whose_first_frame_holds_no_point_is_measured_at_one_that_does():
    """A face scan's frame holds no point of the data's own: a loop through it is walked from the scan it passes."""
    s = 0.1                                                           # a face file in centimetres
    to_scan = F.compose(F.inverse(B), A)                              # a -> ct -> b, as a rigid transform of the scans
    face_a = rot((0, 1, 0), 12.0, (5.0, 0.0, -2.0))
    # the face placed on scan a by `face_a` at scale s; on scan b exactly where scan a's edge puts it
    Sa = F.similarity(face_a, s)
    Sb = F.compose(to_scan, Sa)
    R = tuple(tuple(Sb[i][j] / s for j in range(3)) + (Sb[i][3],) for i in range(3)) + ((0.0, 0.0, 0.0, 1.0),)
    assert F.is_rigid(R)
    closing = [edge("fa", "face:f", "scan:a", face_a, scale=s), edge("fb", "face:f", "scan:b", R, scale=s),
               edge("a", "scan:a", "study:ct", A), edge("b", "scan:b", "study:ct", B)]
    points = lambda f: POINTS if f.startswith("scan:") else []   # noqa: E731
    # the one loop of four edges, found from the face frame (it sorts first): measured at the first scan it passes
    [cyc] = F.Graph(closing).cycles(points)
    assert (cyc["edges"], cyc["from"], cyc["at"], cyc["points"]) == (["a", "b", "fa", "fb"], "face:f", "scan:a", 3)
    assert cyc["closure_mm"] < 1e-6
    # half a millimetre off in one face edge: the loop shows it, in the scan's millimetres
    off = F.compose(rot((0, 0, 1), 0.0, (0.5, 0.0, 0.0)), R)
    moved = [closing[0], edge("fb", "face:f", "scan:b", off, scale=s), closing[2], closing[3]]
    assert F.Graph(moved).cycles(points)[0]["closure_mm"] == pytest.approx(0.5, abs=1e-6)
    # each edge's own scale is applied: with one of the two left out the same loop is far off (with both left out it
    # would close again - a scale common to both face edges cancels round the loop)
    one = [edge("fa", "face:f", "scan:a", face_a), closing[1], closing[2], closing[3]]
    assert F.Graph(one).cycles(points)[0]["closure_mm"] > 1.0
    # a loop found between two frames without points is measured at a third that has them; one with none has no number
    g, h = rot((1, 0, 0), 20.0, (1.0, 2.0, 3.0)), rot((0, 0, 1), -40.0, (0.0, 5.0, 0.0))
    tri = [edge("gs", "face:g", "scan:a", g), edge("hs", "face:h", "scan:a", h),
           edge("gh", "face:g", "face:h", F.compose(F.inverse(h), g))]
    [cyc] = F.Graph(tri).cycles(points)
    assert (cyc["from"], cyc["to"], cyc["at"], cyc["points"]) == ("face:g", "face:h", "scan:a", 3)
    assert cyc["closure_mm"] < 1e-9
    [cyc] = F.Graph(tri).cycles(lambda f: [])
    assert (cyc["at"], cyc["points"], cyc["closure_mm"]) == ("face:g", 0, None)
    # where the loop's first frame holds points the closure is still one turn round the loop from there: a scale on
    # the way is undone by its own inverse, never left in the number (a difference of two paths' ends would be read
    # in the far frame's units)
    everywhere = F.Graph(moved).cycles(lambda f: POINTS)[0]
    assert everywhere["at"] == "face:f" and everywhere["closure_mm"] == pytest.approx(0.5 / s, rel=1e-6)


def test_a_cycle_is_measured_only_at_a_frame_of_the_loop():
    """The review of phase 4, R4-07. A loop b-c-d hanging off a frame `a` that sorts before them: `a` holds points
    and is no part of the loop - another dataset, lying elsewhere. The loop's closure is read at the points of a
    frame the loop passes, never at `a`'s: the same half-millimetre shift is half a millimetre there, while a turn
    of the loop read at a far dataset's points would grow with their distance."""
    turn = rot((0, 0, 1), 1.0, (0.0, 0.0, 0.0))                       # the loop is open by one degree
    off = F.compose(turn, F.compose(B, F.inverse(A)))
    g = F.Graph([edge("ab", "a", "b", A), edge("bc", "b", "c", B), edge("bd", "b", "d", A), edge("dc", "d", "c", off)])
    far = [(1000.0 + x, y, z) for x, y, z in POINTS]                  # the dataset beside the loop lies a metre away
    points = lambda f: far if f == "a" else (POINTS if f == "c" else [])   # noqa: E731
    [cyc] = g.cycles(points)
    assert (cyc["edges"], cyc["from"], cyc["to"], cyc["at"], cyc["points"]) == (["bc", "bd", "dc"], "b", "c", "c", 3)
    here = cyc["closure_mm"]
    assert 0.0 < here < 2.0                                           # a degree, at the loop's own points
    # read at the far dataset's points the same loop would look many times worse: that is not the loop's error
    there = F.max_distance(F.compose(F.inverse(B), F.compose(off, A)), F.identity(), [F.apply(A, p) for p in far])
    assert there > 5 * here
    # with points nowhere on the loop there is no number, whatever a frame beside it holds
    [none] = g.cycles(lambda f: far if f == "a" else [])
    assert (none["points"], none["closure_mm"], none["at"]) == (0, None, "b")


def test_two_loops_that_share_a_frame_are_two_cycles_and_never_one_walk_of_both():
    """A figure of eight: two triangles that meet in one frame. Each loop is a cycle of its own, found once; a walk
    through both is no third cycle (it would be measured as one and mark the edges of both)."""
    tri = lambda x, y, z: [edge(x + y, x, y, A), edge(y + z, y, z, B), edge(x + z, x, z, F.compose(B, A))]  # noqa: E731
    g = F.Graph(tri("a", "b", "m") + tri("m", "p", "q"))
    found = sorted(c["edges"] for c in g.cycles(lambda f: POINTS))
    assert found == [["ab", "am", "bm"], ["mp", "mq", "pq"]]
    assert all(c["closure_mm"] < 1e-9 for c in g.cycles(lambda f: POINTS))


def test_a_cycle_never_crosses_the_bodies():
    g = F.Graph([edge("ab", "a", "b", A), edge("bc", "b", "c", B), edge("ac", "a", "c", A, body="mandible")])
    assert g.cycles(lambda f: POINTS) == []


def test_two_edges_between_the_same_frames_are_a_cycle_and_a_shared_edge_counts_once():
    two = F.Graph([edge("x", "a", "b", A), edge("y", "a", "b", B)])
    [cyc] = two.cycles(lambda f: POINTS)
    assert cyc["edges"] == ["x", "y"] and cyc["closure_mm"] > 1.0
    # a triangle b-c-d hanging off a: the loop is found once, by the edges only one path walks
    g = F.Graph([edge("ab", "a", "b", A), edge("bc", "b", "c", B), edge("bd", "b", "d", A),
                 edge("dc", "d", "c", F.compose(B, F.inverse(A)))])
    assert [c["edges"] for c in g.cycles(lambda f: POINTS)] == [["bc", "bd", "dc"]]


# --- conventions: every sign (brief 5.3) ---

@pytest.mark.parametrize("convention, direction, v", [
    ("lps", "left", (1, 0, 0)), ("lps", "right", (-1, 0, 0)), ("lps", "anterior", (0, -1, 0)),
    ("lps", "posterior", (0, 1, 0)), ("lps", "superior", (0, 0, 1)), ("lps", "inferior", (0, 0, -1)),
    ("ras", "left", (-1, 0, 0)), ("ras", "right", (1, 0, 0)), ("ras", "anterior", (0, 1, 0)),
    ("ras", "posterior", (0, -1, 0)), ("ras", "superior", (0, 0, 1)), ("ras", "inferior", (0, 0, -1)),
    ("seg_canonical_lower", "right", (1, 0, 0)), ("seg_canonical_lower", "anterior", (0, 1, 0)),
    ("seg_canonical_lower", "superior", (0, 0, 1)), ("seg_canonical_lower", "left", (-1, 0, 0)),
    ("seg_canonical_upper", "left", (1, 0, 0)), ("seg_canonical_upper", "anterior", (0, 1, 0)),
    ("seg_canonical_upper", "inferior", (0, 0, 1)), ("seg_canonical_upper", "right", (-1, 0, 0)),
    ("ceph_reference_3d", "anterior", (1, 0)), ("ceph_reference_3d", "superior", (0, 1)),
    ("ceph_reference_3d", "posterior", (-1, 0)), ("ceph_reference_3d", "inferior", (0, -1)),
])
def test_every_sign_of_every_convention(convention, direction, v):
    assert C.vector(convention, direction) == v
    assert C.direction(convention, v) == direction


@pytest.mark.parametrize("convention", ["lps", "ras", "seg_canonical_lower", "seg_canonical_upper",
                                        "ceph_reference_3d"])
def test_each_direction_reaches_lps_as_the_same_patient_direction(convention):
    for d in C.DIRECTIONS:
        try:
            v = C.vector(convention, d)
        except ValueError:
            assert convention == "ceph_reference_3d" and d in ("left", "right")    # a plane has no such axis
            continue
        assert C.to_lps(convention, v) == tuple(float(x) for x in C.vector("lps", d))


def test_the_three_dimensional_conventions_are_right_handed():
    for conv in ("lps", "ras", "seg_canonical_lower", "seg_canonical_upper"):
        assert F.det3(C.rotation_to_lps(conv)) == 1
    assert C.rotation_to_lps("ras") == ((-1, 0, 0), (0, -1, 0), (0, 0, 1))
    with pytest.raises(ValueError):
        C.rotation_to_lps("ceph_reference_3d")


def test_the_canonical_frame_of_dental_seg_names_its_jaw():
    assert C.seg_canonical("lower") == "seg_canonical_lower"
    with pytest.raises(ValueError):
        C.seg_canonical("both")


def test_a_vector_off_the_axes_has_no_direction():
    assert C.direction("lps", (1, 1, 0)) is None and C.direction("lps", (2, 0, 0)) is None
    assert C.direction("lps", (1, 0)) is None


# --- the parameter file ---

def test_every_shipped_parameter_is_pending_with_no_value():
    p = P.load()
    assert p.origin == "file" and p.values
    for name, (status, value) in p.values.items():
        assert (status, value) == ("pending", None), name
        assert p.value(name) is None
    assert P.Params.unset_reason("cycle_closure_mm") == "not_assessed:param_not_set:cycle_closure_mm"
    with pytest.raises(P.ParamsError):
        p.value("no_such_parameter")


def _file(tmp_path, **record):
    doc = {"schema": P.SCHEMA, "params": {"x_mm": {"status": "pending", "value": None, "unit": "mm",
                                                   "source": None, "used_by": "t", **record}}}
    path = tmp_path / "params.yaml"
    path.write_text(yaml.safe_dump(doc), encoding="utf-8")
    return path


@pytest.mark.parametrize("record", [
    {"status": "test", "value": 1.0},                        # a test value never lives in the file
    {"status": "pending", "value": 1.0},
    {"status": "approved", "value": 1.0},                     # no source, no approval
    {"status": "approved", "value": float("nan"), "source": "s", "approved_by": "u", "approved_at": "d"},
    {"status": "approved", "value": True, "source": "s", "approved_by": "u", "approved_at": "d"},
    {"status": "set"},
    {"extra": 1},
])
def test_a_file_with_a_value_that_is_not_approved_is_refused(tmp_path, record):
    with pytest.raises(P.ParamsError):
        P.load(_file(tmp_path, **record))


def test_an_approved_value_with_its_source_is_read(tmp_path):
    p = P.load(_file(tmp_path, status="approved", value=0.5, source="a record", approved_by="the user",
                     approved_at="a decision"))
    assert p.value("x_mm") == 0.5


def test_a_test_value_is_made_inside_a_test_only():
    p = P.Params.for_test(cycle_closure_mm=0.25)
    assert p.origin == "test" and p.value("cycle_closure_mm") == 0.25
    assert p.value("scan_cbct_crown_fit_median_mm") is None
    with pytest.raises(P.ParamsError):
        P.Params.for_test(nonexistent=1.0)
