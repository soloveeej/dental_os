"""Integers in conditional expressions and in dict keys inside functions (unmarked, drawing aside)."""
import ast
import re
import sys
from pathlib import Path

SRC = Path(sys.argv[1]) / "src/dentalct"
MARK = re.compile(r"#\s*numeric:\s*\S")
EXEMPT = {"synthetic.py", "fetch.py", "labels.py"}
DRAWING = {"report.py": {"tooth_section_png", "odontogram_svg"}}


def ints(n):
    if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.USub, ast.UAdd)):
        n = n.operand
    return n if isinstance(n, ast.Constant) and type(n.value) is int else None


ifexp, keys = [], []
for f in sorted(p for p in SRC.rglob("*.py") if "schemas" not in p.parts and p.relative_to(SRC).as_posix() not in EXEMPT):
    rel = f.relative_to(SRC).as_posix()
    src = f.read_text(encoding="utf-8").splitlines()
    tree = ast.parse("\n".join(src))
    drawing = set()
    for fn in ast.walk(tree):
        if isinstance(fn, ast.FunctionDef) and fn.name in DRAWING.get(rel, set()):
            drawing |= set(range(fn.lineno, fn.end_lineno + 1))
    for fn in ast.walk(tree):
        if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            continue
        for n in ast.walk(fn):
            if isinstance(n, ast.IfExp):
                for side in (n.body, n.orelse):
                    c = ints(side)
                    if c is not None and abs(c.value) > 1 and c.lineno not in drawing and not MARK.search(src[c.lineno - 1]):
                        ifexp.append(f"{rel}:{c.lineno} {c.value} | {src[c.lineno-1].strip()[:110]}")
            if isinstance(n, ast.Dict):
                for k in n.keys:
                    c = ints(k) if k is not None else None
                    if c is not None and abs(c.value) > 1 and c.lineno not in drawing and not MARK.search(src[c.lineno - 1]):
                        keys.append(f"{rel}:{c.lineno} {c.value} | {src[c.lineno-1].strip()[:110]}")
print("== ints in conditional expressions:", len(set(ifexp)))
for x in sorted(set(ifexp)):
    print("  ", x)
print("== ints as dict keys:", len(set(keys)))
for x in sorted(set(keys)):
    print("  ", x)
