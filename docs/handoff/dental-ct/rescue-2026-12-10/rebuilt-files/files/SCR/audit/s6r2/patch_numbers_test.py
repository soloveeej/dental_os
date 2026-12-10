"""Round 2 of stage 6, N2(b, c): the numbers rule reads collections, the literal 2 outside a half and a square, and
negative integers; per-module checks a self-test can run on a snippet.  usage: patch_numbers_test.py <package dir>"""
import sys
from pathlib import Path

p = Path(sys.argv[1]) / "tests/test_numbers_registered.py"
s = p.read_text(encoding="utf-8")


def rep(a, b):
    global s
    assert s.count(a) == 1, (a[:100], s.count(a))
    s = s.replace(a, b)


rep('''* a float inside a function, a number compared with, and an integer default or keyword argument (other than 0 and
  1: iterations, points sampled, a floor) is read from the registry - unless its line says ``# numeric: <why>`` (a
  unit, a format, a definition, a sign; a marker without its reason does not count);
* a module that makes no result is named below with its reason, and so is a function that only draws.

Since the review of stage 6 (S3), over every module but the exempt ones, the analysis included: an integer other than
0 and +-1 as a slice's bound or step, an integer other than 0, +-1 and 2 (a half, a double, a square) as an operand of
arithmetic - an FDI code (``q * 10 + p``), a unit factor and a divisor alike say why on their line - or given to a
name inside a function (``k = 3``; the author's mutant S3b), and a number in a class's body (a trainer's epochs); 100
and 1000 are no tolerance either (a percent or a unit factor says so).
Positional arguments of calls are not checked: the second pass found decimals, shapes, axes and formats there, nothing
that decides a result.
''', '''* a float inside a function, a number compared with, and an integer default or keyword argument (other than 0 and
  +-1, its sign read: iterations, points sampled, a floor) is read from the registry - unless its line says
  ``# numeric: <why>`` (a unit, a format, a definition, a sign; a marker without its reason does not count);
* a module that makes no result is named below with its reason, and so is a function that only draws.

Since the review of stage 6 (S3) and its recheck (N2), over every module but the exempt ones, the analysis included,
an integer other than 0 and +-1 inside a function says why on its line as a slice's bound or step, as an operand of
arithmetic - 2 aside only as a divisor (a half) or an exponent (a square); an FDI code (``q * 10 + p``), a unit factor
and a divisor alike say why -, given to a name (``k = 3``; the author's mutant S3b) or held in a collection: a dict's
value, a list's, a tuple's or a set's element, a subscript's index aside (``{..., L.MANDIBLE: 300}``; the recheck's
R2).  So does a number in a class's body (a trainer's epochs); 100 and 1000 are no tolerance either (a percent or a
unit factor says so).
Not read: positional arguments of calls, a subscript's index and a returned number.  The recheck's pass and the
author's over them found decimals, shapes, axes, formats, label and FDI codes, exit codes and the definitions of
statistics (a median, a 95th percentile); the one scope among them - the implant sites' ``range(1, 8)`` - is now
``tooth_scope``, like the occlusal plane's and the germ sign's 7, which stood behind markers.
''')

rep('''def test_no_unregistered_number_in_any_module():
    found = []
    for f in _modules():
        rel = f.relative_to(SRC).as_posix()
        src = f.read_text(encoding="utf-8").splitlines()
        tree = ast.parse("\\n".join(src))
        allowed = CONSTANTS.get(rel, {})
        drawing = _drawing_lines(rel, tree)
        for node in tree.body:                                      # module-level constants
            if isinstance(node, (ast.Assign, ast.AnnAssign)) and node.value is not None and _numbers(node.value):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                names = {t.id for t in targets if isinstance(t, ast.Name)} | \\
                    {e.id for t in targets if isinstance(t, ast.Tuple) for e in t.elts if isinstance(e, ast.Name)}
                if not names <= set(allowed) and not MARK.search(src[node.lineno - 1]):
                    found.append(f"{rel}:{node.lineno} module constant {sorted(names)}")
        for fn in ast.walk(tree):                                   # floats inside functions
            if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
                continue
            for c in ast.walk(fn):
                if isinstance(c, ast.Constant) and isinstance(c.value, float) and abs(c.value) not in TRIVIAL \\
                        and c.lineno not in drawing and not MARK.search(src[c.lineno - 1]):
                    found.append(f"{rel}:{c.lineno} {c.value!r}")
        for node in ast.walk(tree):                                 # numbers compared with
            if not isinstance(node, ast.Compare):
                continue
            for part in [node.left, *node.comparators]:
                c = part.operand if isinstance(part, ast.UnaryOp) else part
                if isinstance(c, ast.Constant) and isinstance(c.value, (int, float)) and not isinstance(c.value, bool) \\
                        and abs(c.value) > 1e-3 and abs(c.value) != 1 and c.lineno not in drawing \\
                        and not MARK.search(src[c.lineno - 1]):
                    found.append(f"{rel}:{c.lineno} compared with {c.value!r}")
        for fn in ast.walk(tree):                                   # integer defaults
            if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
                for d in [*fn.args.defaults, *[d for d in fn.args.kw_defaults if d is not None]]:
                    if _counts(d, drawing, src):
                        found.append(f"{rel}:{d.lineno} default {d.value!r}")
        for k in ast.walk(tree):                                    # integer keyword arguments
            if isinstance(k, ast.keyword) and k.arg not in FORMATS and _counts(k.value, drawing, src):
                found.append(f"{rel}:{k.value.lineno} {k.arg}={k.value.value!r}")
    assert not found, "numbers outside configs/thresholds.yaml:\\n" + "\\n".join(sorted(set(found)))
''', '''def _module_findings(rel: str, text: str) -> list[str]:
    """One module's unregistered, unmarked numbers under the rules of the first bullets above: module-level constants,
    floats inside functions, numbers compared with, integer defaults and keyword arguments."""
    src = text.splitlines()
    tree = ast.parse("\\n".join(src))
    allowed = CONSTANTS.get(rel, {})
    drawing = _drawing_lines(rel, tree)
    found = []
    for node in tree.body:                                          # module-level constants
        if isinstance(node, (ast.Assign, ast.AnnAssign)) and node.value is not None and _numbers(node.value):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            names = {t.id for t in targets if isinstance(t, ast.Name)} | \\
                {e.id for t in targets if isinstance(t, ast.Tuple) for e in t.elts if isinstance(e, ast.Name)}
            if not names <= set(allowed) and not MARK.search(src[node.lineno - 1]):
                found.append(f"{rel}:{node.lineno} module constant {sorted(names)}")
    for fn in ast.walk(tree):                                       # floats inside functions
        if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            continue
        for c in ast.walk(fn):
            if isinstance(c, ast.Constant) and isinstance(c.value, float) and abs(c.value) not in TRIVIAL \\
                    and c.lineno not in drawing and not MARK.search(src[c.lineno - 1]):
                found.append(f"{rel}:{c.lineno} {c.value!r}")
    for node in ast.walk(tree):                                     # numbers compared with
        if not isinstance(node, ast.Compare):
            continue
        for part in [node.left, *node.comparators]:
            c = part.operand if isinstance(part, ast.UnaryOp) else part
            if isinstance(c, ast.Constant) and isinstance(c.value, (int, float)) and not isinstance(c.value, bool) \\
                    and abs(c.value) > 1e-3 and abs(c.value) != 1 and c.lineno not in drawing \\
                    and not MARK.search(src[c.lineno - 1]):
                found.append(f"{rel}:{c.lineno} compared with {c.value!r}")
    for fn in ast.walk(tree):                                       # integer defaults
        if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            for d in [*fn.args.defaults, *[d for d in fn.args.kw_defaults if d is not None]]:
                if _counts(d, drawing, src):
                    found.append(f"{rel}:{d.lineno} default {_int(d)[1]!r}")
    for k in ast.walk(tree):                                        # integer keyword arguments
        if isinstance(k, ast.keyword) and k.arg not in FORMATS and _counts(k.value, drawing, src):
            found.append(f"{rel}:{k.value.lineno} {k.arg}={_int(k.value)[1]!r}")
    return found


def test_no_unregistered_number_in_any_module():
    found = [x for f in _modules() for x in _module_findings(f.relative_to(SRC).as_posix(),
                                                              f.read_text(encoding="utf-8"))]
    assert not found, "numbers outside configs/thresholds.yaml:\\n" + "\\n".join(sorted(set(found)))
''')

rep('''def _int_over(node, limit: int) -> bool:
    return isinstance(node, ast.Constant) and type(node.value) is int and abs(node.value) > limit


def test_no_unmarked_integer_in_slices_arithmetic_or_class_bodies():
    """Review of stage 6, S3 (its mutants R1-R3, R5): the rules above saw no integer in a slice (``[:50]`` files read,
    ``[:10]`` teeth), in arithmetic (``// 5`` for a registered divisor) or in a class's body (a trainer's 1000 epochs);
    nor (the author's mutant S3b, round 2) an integer given to a name inside a function (``k = 3`` for a registered
    corner).  Every module of src/dentalct but the exempt ones, the analysis too; a drawing function's lines are not
    read."""
    found = []
    for f in sorted(p for p in SRC.rglob("*.py") if "schemas" not in p.parts
                    and p.relative_to(SRC).as_posix() not in EXEMPT):
        rel = f.relative_to(SRC).as_posix()
        src = f.read_text(encoding="utf-8").splitlines()
        tree = ast.parse("\\n".join(src))
        drawing = _drawing_lines(rel, tree)

        def unmarked(c) -> bool:
            return c.lineno not in drawing and not MARK.search(src[c.lineno - 1])
        for fn in ast.walk(tree):                   # an integer given to a name inside a function (0, +-1, 2 aside)
            if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                for n in ast.walk(fn):
                    if isinstance(n, (ast.Assign, ast.AnnAssign, ast.AugAssign)) and n.value is not None:
                        c = n.value.operand if isinstance(n.value, ast.UnaryOp) else n.value
                        if _int_over(c, 2) and unmarked(c):
                            found.append(f"{rel}:{c.lineno} assigned {c.value!r}")
        for n in ast.walk(tree):
            if isinstance(n, ast.Slice):
                found += [f"{rel}:{c.lineno} slice {c.value!r}" for part in (n.lower, n.upper, n.step)
                          if part is not None for c in ast.walk(part) if _int_over(c, 1) and unmarked(c)]
            elif isinstance(n, ast.BinOp):
                for side in (n.left, n.right):
                    c = side.operand if isinstance(side, ast.UnaryOp) else side
                    if _int_over(c, 2) and unmarked(c):
                        found.append(f"{rel}:{c.lineno} arithmetic {c.value!r}")
            elif isinstance(n, ast.ClassDef):
                allowed = CONSTANTS.get(rel, {})
                for b in n.body:                            # 0 and +-1: an identity's defaults (scale 1, offset 0)
                    if isinstance(b, (ast.Assign, ast.AnnAssign)) and b.value is not None and \\
                            [v for v in _numbers(b.value) if abs(v) not in (0, 1)]:
                        targets = b.targets if isinstance(b, ast.Assign) else [b.target]
                        names = {f"{n.name}.{t.id}" for t in targets if isinstance(t, ast.Name)}
                        if not names <= set(allowed) and not MARK.search(src[b.lineno - 1]):
                            found.append(f"{rel}:{b.lineno} class constant {sorted(names)}")
    assert not found, "numbers outside configs/thresholds.yaml:\\n" + "\\n".join(sorted(set(found)))


def _counts(node, drawing: set[int], src: list[str]) -> bool:
    """An integer literal other than 0 and +-1 on a line that neither draws nor says why it is no parameter."""
    return isinstance(node, ast.Constant) and type(node.value) is int and abs(node.value) > 1 \\
        and node.lineno not in drawing and not MARK.search(src[node.lineno - 1])
''', '''def _int(node) -> tuple[int, int] | None:
    """An integer literal with its sign (``-3`` is a unary minus on 3; recheck of stage 6, N2): its line and value."""
    sign = 1
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        sign, node = (-1 if isinstance(node.op, ast.USub) else 1), node.operand
    if isinstance(node, ast.Constant) and type(node.value) is int:
        return node.lineno, sign * node.value
    return None


def _integer_findings(rel: str, text: str) -> list[str]:
    """One module's unmarked integers inside functions - in slices, arithmetic, assignments and collections - and the
    numbers of its classes' bodies, under the rules since the review of stage 6 above."""
    src = text.splitlines()
    tree = ast.parse("\\n".join(src))
    drawing = _drawing_lines(rel, tree)
    found = []
    indices = {id(n.slice) for n in ast.walk(tree) if isinstance(n, ast.Subscript)}      # x[:, 2]: an index
    for fn in ast.walk(tree):
        if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            continue
        for n in ast.walk(fn):
            if isinstance(n, (ast.Assign, ast.AnnAssign, ast.AugAssign)) and n.value is not None \\
                    and _counts(n.value, drawing, src):                     # given to a name (k = 3)
                found.append(f"{rel}:{n.value.lineno} assigned {_int(n.value)[1]!r}")
            items = n.values if isinstance(n, ast.Dict) else \\
                n.elts if isinstance(n, (ast.List, ast.Tuple, ast.Set)) and id(n) not in indices else []
            found += [f"{rel}:{v.lineno} in a collection {_int(v)[1]!r}" for v in items if _counts(v, drawing, src)]
    for n in ast.walk(tree):
        if isinstance(n, ast.Slice):
            found += [f"{rel}:{c.lineno} slice {c.value!r}" for part in (n.lower, n.upper, n.step) if part is not None
                      for c in ast.walk(part) if isinstance(c, ast.Constant) and _counts(c, drawing, src)]
        elif isinstance(n, ast.BinOp):
            for side in (n.left, n.right):
                # 2 is a half as a divisor, a square as an exponent; anywhere else it says why (recheck, S3o1)
                if _counts(side, drawing, src) and not (side is n.right and isinstance(n.op, (ast.Div, ast.Pow))
                                                        and _int(side)[1] == 2):
                    found.append(f"{rel}:{side.lineno} arithmetic {_int(side)[1]!r}")
        elif isinstance(n, ast.ClassDef):
            allowed = CONSTANTS.get(rel, {})
            for b in n.body:                                # 0 and +-1: an identity's defaults (scale 1, offset 0)
                if isinstance(b, (ast.Assign, ast.AnnAssign)) and b.value is not None and \\
                        [v for v in _numbers(b.value) if abs(v) not in (0, 1)]:
                    targets = b.targets if isinstance(b, ast.Assign) else [b.target]
                    names = {f"{n.name}.{t.id}" for t in targets if isinstance(t, ast.Name)}
                    if not names <= set(allowed) and not MARK.search(src[b.lineno - 1]):
                        found.append(f"{rel}:{b.lineno} class constant {sorted(names)}")
    return found


def test_no_unmarked_integer_in_slices_arithmetic_or_class_bodies():
    """Review of stage 6, S3 (its mutants R1-R3, R5): the rules above saw no integer in a slice (``[:50]`` files read,
    ``[:10]`` teeth), in arithmetic (``// 5`` for a registered divisor) or in a class's body (a trainer's 1000 epochs);
    nor (the author's mutant S3b, round 2) an integer given to a name inside a function (``k = 3`` for a registered
    corner); nor (its recheck, N2: R2, S3o1) one held in a collection (``{**island_cutoffs(P), L.MANDIBLE: 300}``) or
    a 2 that is no half or square (``2 * vox`` for the registered resolution voxels - eleven registered integers are
    2).  Every module of src/dentalct but the exempt ones, the analysis too; a drawing function's lines are not read."""
    found = [x for f in sorted(p for p in SRC.rglob("*.py") if "schemas" not in p.parts
                               and p.relative_to(SRC).as_posix() not in EXEMPT)
             for x in _integer_findings(f.relative_to(SRC).as_posix(), f.read_text(encoding="utf-8"))]
    assert not found, "numbers outside configs/thresholds.yaml:\\n" + "\\n".join(sorted(set(found)))


def test_the_rules_see_what_slipped_past_them_in_the_recheck_of_stage_6():
    """Recheck of stage 6, N2(b): a number in a collection inside a function (its mutant R2), a 2 that is no half or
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
                     "7 arithmetic 2", "8 cval=-1000", "9 in a collection 11", "9 in a collection 21"]


def _counts(node, drawing: set[int], src: list[str]) -> bool:
    """An integer literal other than 0 and +-1, its sign read, on a line that neither draws nor says why it is no
    parameter."""
    c = _int(node)
    return c is not None and abs(c[1]) > 1 and c[0] not in drawing and not MARK.search(src[c[0] - 1])
''')

rep('''                    "structure_sampling": ("tad_min_root_points", "airway_min_slices")}.items():''',
    '''                    "structure_sampling": ("tad_min_root_points", "airway_min_slices"),
                    # the scopes and the grid's tolerance its recheck found as literals (N2)
                    "tooth_scope": ("sinus_from_position", "canal_from_position", "tad_pair_from_position",
                                    "occlusal_plane_to_position", "implant_site_to_position", "germ_to_position"),
                    "training_grid": ("spacing_mm", "resample_below_factor", "inference_rtol")}.items():''')
p.write_text(s, encoding="utf-8")
print("ok")
