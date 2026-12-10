"""Round 3 of stage 6, tests: R-a (the TAD sites' crest of a pair a gap apart), R-b (a gap at the limit), N-c (an
estimated CEJ marks the pair), N-d (conditional expressions and dict keys in the numbers rule), N-e (the TAD test).
usage: tests.py <package dir>"""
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


patch("tests/test_audit_17_11_places.py", [
    ('''from dentalct.analysis.structures import relation_to
''', '''from dentalct.analysis.structures import relation_to, tad_sites
'''),
    ('''def test_the_contact_lies_on_the_crowns_above_their_cej():''',
     '''def test_a_gap_at_the_resolution_limit_is_no_contact():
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


def test_crowns_cut_at_an_estimated_cej_are_limited():
    """The second recheck of stage 6, N-c: where a pair's crowns are cut is its teeth's CEJ; an estimated CEJ (a
    fallback) makes the pair's gap and its distance to the crest limited (cej_not_found), never values as sure as
    the others."""
    def estimated(fdi):
        return {**_tooth(fdi), "_cej_t": (20 - 12) * SP, "_cej_estimated": True}
    r = interdental(_pair([21]), estimated(44), _tooth(45), _LowerFrame())
    assert r["contact_to_crest_mm"] == pytest.approx(0.75, abs=0.1) and \\
        r["limited"]["contact_to_crest_mm"] == ["cej_not_found"], r
    gap = interdental(_pair([]), estimated(44), _tooth(45), _LowerFrame())
    assert gap["limited"]["contact_gap_mm"] == ["cej_not_found"] and "contact_to_crest_mm" not in gap["limited"], gap


def test_the_contact_lies_on_the_crowns_above_their_cej():'''),
    ('''def test_tad_depths_need_the_crest(analysis):
    """Review of stage 6, B1: the TAD levels are depths below the interdental crest - a pair whose contact-to-crest is
    not determined (37-38 on the test phantom: the contact lies in bone) gets no inter-radicular distance at any level
    and no suitability, each with the dependency, never distances below the contact point itself."""
    idd = {tuple(p["pair"]): p for p in analysis["pairs"]["interdental"]}
    tad = {tuple(p["pair"]): p for p in analysis["structures"]["tad_sites"]}
    without = [k for k, v in idd.items() if v.get("contact_to_crest_mm") is None and k in tad]
    assert (37, 38) in without''',
     '''def test_tad_depths_need_the_crest(analysis):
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
        assert any(v is not None for v in tad[k]["inter_radicular_mm"].values()), tad[k]'''),
])
patch("tests/test_numbers_registered.py", [
    ('''an integer other than 0 and +-1 inside a function says why on its line as a slice's bound or step, as an operand of
arithmetic - 2 aside only as a divisor (a half) or an exponent (a square); an FDI code (``q * 10 + p``), a unit factor
and a divisor alike say why -, given to a name (``k = 3``; the author's mutant S3b) or held in a collection: a dict's
value, a list's, a tuple's or a set's element, a subscript's index aside (``{..., L.MANDIBLE: 300}``; the recheck's
R2).  So does a number in a class's body (a trainer's epochs); 100 and 1000 are no tolerance either (a percent or a
unit factor says so).''',
     '''an integer other than 0 and +-1 inside a function says why on its line as a slice's bound or step, as an operand of
arithmetic - 2 aside only as a divisor (a half) or an exponent (a square); an FDI code (``q * 10 + p``), a unit factor
and a divisor alike say why -, given to a name (``k = 3``; the author's mutant S3b) or held in a collection: a dict's
key or value, a list's, a tuple's or a set's element, a subscript's index aside (``{..., L.MANDIBLE: 300}``; the
recheck's R2).  A conditional expression's branches are read where it stands (``(2 if vox else 0) * vox``; the second
recheck's S3o2).  So does a number in a class's body (a trainer's epochs); 100 and 1000 are no tolerance either (a
percent or a unit factor says so).'''),
    ('''def _integer_findings(rel: str, text: str) -> list[str]:''',
     '''def _alternatives(node):
    """The node, or each branch of a conditional expression (second recheck of stage 6, N-d)."""
    if isinstance(node, ast.IfExp):
        yield from _alternatives(node.body)
        yield from _alternatives(node.orelse)
    else:
        yield node


def _flagged(node, drawing: set[int], src: list[str]) -> list[tuple[int, int]]:
    """The integer literals ``node`` stands for - itself, or a conditional expression's branches - other than 0 and
    +-1, their sign read, on lines that neither draw nor say why: ``(line, value)`` each."""
    out = []
    for alt in _alternatives(node):
        c = _int(alt)
        if c is not None and abs(c[1]) > 1 and c[0] not in drawing and not MARK.search(src[c[0] - 1]):
            out.append(c)
    return out


def _integer_findings(rel: str, text: str) -> list[str]:'''),
    ('''            if isinstance(n, (ast.Assign, ast.AnnAssign, ast.AugAssign)) and n.value is not None \\
                    and _counts(n.value, drawing, src):                     # given to a name (k = 3)
                found.append(f"{rel}:{n.value.lineno} assigned {_int(n.value)[1]!r}")
            items = n.values if isinstance(n, ast.Dict) else \\
                n.elts if isinstance(n, (ast.List, ast.Tuple, ast.Set)) and id(n) not in indices else []
            found += [f"{rel}:{v.lineno} in a collection {_int(v)[1]!r}" for v in items if _counts(v, drawing, src)]''',
     '''            if isinstance(n, (ast.Assign, ast.AnnAssign, ast.AugAssign)) and n.value is not None:
                found += [f"{rel}:{line} assigned {value!r}"                   # given to a name (k = 3)
                          for line, value in _flagged(n.value, drawing, src)]
            items = [k for k in n.keys if k is not None] + n.values if isinstance(n, ast.Dict) else \\
                n.elts if isinstance(n, (ast.List, ast.Tuple, ast.Set)) and id(n) not in indices else []
            found += [f"{rel}:{line} in a collection {value!r}" for v in items
                      for line, value in _flagged(v, drawing, src)]'''),
    ('''            for side in (n.left, n.right):
                # 2 is a half as a divisor, a square as an exponent; anywhere else it says why (recheck, S3o1)
                if _counts(side, drawing, src) and not (side is n.right and isinstance(n.op, (ast.Div, ast.Pow))
                                                        and _int(side)[1] == 2):
                    found.append(f"{rel}:{side.lineno} arithmetic {_int(side)[1]!r}")''',
     '''            for side in (n.left, n.right):
                # 2 is a half as a divisor, a square as an exponent; anywhere else it says why (recheck, S3o1)
                found += [f"{rel}:{line} arithmetic {value!r}" for line, value in _flagged(side, drawing, src)
                          if not (side is n.right and isinstance(n.op, (ast.Div, ast.Pow)) and value == 2)]'''),
    ('''                if _counts(d, drawing, src):
                    found.append(f"{rel}:{d.lineno} default {_int(d)[1]!r}")
    for k in ast.walk(tree):                                        # integer keyword arguments
        if isinstance(k, ast.keyword) and k.arg not in FORMATS and _counts(k.value, drawing, src):
            found.append(f"{rel}:{k.value.lineno} {k.arg}={_int(k.value)[1]!r}")''',
     '''                found += [f"{rel}:{line} default {value!r}" for line, value in _flagged(d, drawing, src)]
    for k in ast.walk(tree):                                        # integer keyword arguments
        if isinstance(k, ast.keyword) and k.arg not in FORMATS:
            found += [f"{rel}:{line} {k.arg}={value!r}" for line, value in _flagged(k.value, drawing, src)]'''),
    ('''        for part in [node.left, *node.comparators]:
            c = part.operand if isinstance(part, ast.UnaryOp) else part''',
     '''        for c in [a for part in [node.left, *node.comparators] for a in _alternatives(part)]:
            c = c.operand if isinstance(c, ast.UnaryOp) else c'''),
    ('''    """Recheck of stage 6, N2(b): a number in a collection inside a function (its mutant R2), a 2 that is no half or
    square (S3o1: ``2 * vox``) and a negative integer as a keyword argument or a default went unseen.  The rules read
    them now; a half, a square, a subscript's index and a marked line stay unread."""
    code = """
def f(P, vox, x, k=-3):
    cut = {**island_cutoffs(P), L.MANDIBLE: 300}
    limit = 2 * vox
    n = 2
    mid = len(x) // 2
    shift = x - 2
    y = sample(x, cval=-1000)
    keep = [11, 21]
    half, square, column, item = x / 2, x ** 2, x[:, 2], x[2]
    return {"a": 2}, (3, 3), 3 * x  # numeric: a marked line says why
"""
    found = sorted(x.removeprefix("probe.py:") for x in _integer_findings("probe.py", code)
                   + _module_findings("probe.py", code))
    assert found == ["2 default -3", "3 in a collection 300", "4 arithmetic 2", "5 assigned 2", "6 arithmetic 2",
                     "7 arithmetic 2", "8 cval=-1000", "9 in a collection 11", "9 in a collection 21"]''',
     '''    """Recheck of stage 6, N2(b): a number in a collection inside a function (its mutant R2), a 2 that is no half or
    square (S3o1: ``2 * vox``) and a negative integer as a keyword argument or a default went unseen; its second
    recheck, N-d: so did a conditional expression's branches (S3o2: ``(2 if vox else 0) * vox``) and a dict's keys.
    The rules read them now; a half, a square, a subscript's index and a marked line stay unread."""
    code = """
def f(P, vox, x, k=-3):
    cut = {**island_cutoffs(P), L.MANDIBLE: 300}
    limit = 2 * vox
    n = 2
    mid = len(x) // 2
    shift = x - 2
    y = sample(x, cval=-1000)
    keep = [11, 21]
    guarded = (2 if vox else 0) * vox
    table = {300: x, 1: x}
    m = 3 if x else 1
    if x > (4 if vox else 1):
        pass
    half, square, column, item = x / 2, x ** 2, x[:, 2], x[2]
    return {"a": 2}, (3, 3), 3 * x  # numeric: a marked line says why
"""
    found = sorted(x.removeprefix("probe.py:") for x in _integer_findings("probe.py", code)
                   + _module_findings("probe.py", code))
    assert found == ["10 arithmetic 2", "11 in a collection 300", "12 assigned 3", "13 compared with 4",
                     "2 default -3", "3 in a collection 300", "4 arithmetic 2", "5 assigned 2", "6 arithmetic 2",
                     "7 arithmetic 2", "8 cval=-1000", "9 in a collection 11", "9 in a collection 21"]'''),
])
patch("README.md", [(
    '''    замовчуванням та іменовані аргументи (зі знаком), цілі в зрізах, в арифметиці (2 — лише як дільник чи степінь), у
    колекціях і дані імені у функції, тіла класів; позначка `# numeric` — лише з причиною; позиційних аргументів''',
    '''    замовчуванням та іменовані аргументи (зі знаком), цілі в зрізах, в арифметиці (2 — лише як дільник чи степінь), у
    колекціях (і ключах словників), гілках умовних виразів і дані імені у функції, тіла класів; позначка `# numeric` —
    лише з причиною; позиційних аргументів''')])
print("ok")
