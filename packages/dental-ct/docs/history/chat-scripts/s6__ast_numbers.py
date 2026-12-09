"""Numbers in src/dentalct outside the analysis test's scope: module constants, floats in functions, numbers in
comparisons, integer defaults of function arguments.  Prints file:line kind value."""
import ast, re, sys
from pathlib import Path

SRC = Path(sys.argv[1])
MARK = re.compile(r"#\s*numeric\b")
TRIVIAL = {0.0, 1e-3, 1e-5, 1e-6, 1e-8, 1e-9, 1e-12, 100.0, 1000.0}
scope_done = {p.resolve() for p in list((SRC / "analysis").glob("*.py")) + list((SRC / "qa").glob("*.py")) + [SRC / "fusion.py"]}
rows = []
for f in sorted(SRC.rglob("*.py")):
    if f.resolve() in scope_done:
        continue
    src = f.read_text(encoding="utf-8").splitlines()
    tree = ast.parse("\n".join(src))
    rel = f.relative_to(SRC).as_posix()
    for node in tree.body:
        if isinstance(node, (ast.Assign, ast.AnnAssign)) and node.value is not None:
            consts = [c.value for c in ast.walk(node.value) if isinstance(c, ast.Constant)
                      and isinstance(c.value, (int, float)) and not isinstance(c.value, bool)]
            if consts:
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                names = [getattr(t, "id", "?") for t in targets]
                rows.append((rel, node.lineno, "module", f"{names} {consts[:8]}", MARK.search(src[node.lineno - 1]) is not None))
    for fn in ast.walk(tree):
        if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for d in fn.args.defaults + fn.args.kw_defaults:
                if isinstance(d, ast.Constant) and isinstance(d.value, (int, float)) and not isinstance(d.value, bool) and d.value not in (0, 1):
                    rows.append((rel, d.lineno, "default", f"{fn.name}: {d.value!r}", MARK.search(src[d.lineno - 1]) is not None))
        if not isinstance(fn, (ast.FunctionDef, ast.Lambda, ast.AsyncFunctionDef)):
            continue
        for c in ast.walk(fn):
            if isinstance(c, ast.Constant) and isinstance(c.value, float) and abs(c.value) not in TRIVIAL:
                rows.append((rel, c.lineno, "float", repr(c.value), MARK.search(src[c.lineno - 1]) is not None))
    for node in ast.walk(tree):
        if isinstance(node, ast.Compare):
            for part in [node.left, *node.comparators]:
                c = part.operand if isinstance(part, ast.UnaryOp) else part
                if isinstance(c, ast.Constant) and isinstance(c.value, (int, float)) and not isinstance(c.value, bool) and abs(c.value) > 1e-3 and c.value != 1:
                    rows.append((rel, c.lineno, "compare", repr(c.value), MARK.search(src[c.lineno - 1]) is not None))
seen = set()
for r in sorted(rows):
    key = r[:4]
    if key in seen:
        continue
    seen.add(key)
    print(f"{r[0]}:{r[1]} {r[2]} {r[3]}{'  [marked]' if r[4] else ''}")
