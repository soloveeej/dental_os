"""The new rules of test_numbers_registered.py (slices, arithmetic, class bodies) and the floats 100 / 1000, run
standalone: prints each unmarked hit as file:line: text."""
import ast, re, sys
from pathlib import Path
SRC = Path(sys.argv[1])
MARK = re.compile(r"#\s*numeric:\s*\S")
EXEMPT = {"synthetic.py", "fetch.py", "labels.py"}
DRAWING = {"report.py": {"tooth_section_png", "odontogram_svg"}}
hits = set()
for f in sorted(SRC.rglob("*.py")):
    rel = f.relative_to(SRC).as_posix()
    if rel in EXEMPT or "schemas" in f.parts:
        continue
    src = f.read_text(encoding="utf-8").splitlines()
    tree = ast.parse("\n".join(src))
    drawing = set()
    for fn in ast.walk(tree):
        if isinstance(fn, ast.FunctionDef) and fn.name in DRAWING.get(rel, set()):
            drawing |= set(range(fn.lineno, fn.end_lineno + 1))
    def un(c):
        return c.lineno not in drawing and not MARK.search(src[c.lineno - 1])
    def iover(c, k):
        return isinstance(c, ast.Constant) and type(c.value) is int and abs(c.value) > k
    for n in ast.walk(tree):
        if isinstance(n, ast.Slice):
            for part in (n.lower, n.upper, n.step):
                if part is not None:
                    for c in ast.walk(part):
                        if iover(c, 1) and un(c):
                            hits.add((rel, c.lineno))
        elif isinstance(n, ast.BinOp):
            for side in (n.left, n.right):
                c = side.operand if isinstance(side, ast.UnaryOp) else side
                if iover(c, 2) and un(c):
                    hits.add((rel, c.lineno))
        if isinstance(n, ast.Constant) and type(n.value) is float and abs(n.value) in (100.0, 1000.0) and un(n):
            hits.add((rel, n.lineno))
for rel, ln in sorted(hits):
    print(f"{rel}:{ln}: {(SRC / rel).read_text(encoding='utf-8').splitlines()[ln - 1].strip()[:150]}")
