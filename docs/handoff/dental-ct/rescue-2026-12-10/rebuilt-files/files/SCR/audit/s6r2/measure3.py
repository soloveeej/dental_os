"""The literal 2 given to a name or held in a collection inside a function; collections' other numbers.
usage: measure3.py <package dir>"""
import ast
import re
import sys
from pathlib import Path

SRC = Path(sys.argv[1]) / "src/dentalct"
MARK = re.compile(r"#\s*numeric:\s*\S")
EXEMPT = {"synthetic.py", "fetch.py", "labels.py"}
DRAWING = {"report.py": {"tooth_section_png", "odontogram_svg"}}
assign2, coll2, coll = [], [], []
for f in sorted(p for p in SRC.rglob("*.py") if "schemas" not in p.parts and p.relative_to(SRC).as_posix() not in EXEMPT):
    rel = f.relative_to(SRC).as_posix()
    src = f.read_text(encoding="utf-8").splitlines()
    tree = ast.parse("\n".join(src))
    drawing = set()
    for fn in ast.walk(tree):
        if isinstance(fn, ast.FunctionDef) and fn.name in DRAWING.get(rel, set()):
            drawing |= set(range(fn.lineno, fn.end_lineno + 1))
    def ok(c):
        return c.lineno not in drawing and not MARK.search(src[c.lineno - 1])
    def num(c):
        c = c.operand if isinstance(c, ast.UnaryOp) and isinstance(c.op, ast.USub) else c
        return c if isinstance(c, ast.Constant) and type(c.value) is int else None
    for fn in ast.walk(tree):
        if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            continue
        for n in ast.walk(fn):
            if isinstance(n, (ast.Assign, ast.AnnAssign, ast.AugAssign)) and n.value is not None:
                c = num(n.value)
                if c is not None and abs(c.value) == 2 and ok(c):
                    assign2.append(f"{rel}:{c.lineno} | {src[c.lineno-1].strip()[:100]}")
            vals = n.values if isinstance(n, ast.Dict) else n.elts if isinstance(n, (ast.List, ast.Tuple, ast.Set)) else []
            for v in vals:
                c = num(v)
                if c is not None and abs(c.value) > 1 and ok(c):
                    (coll2 if abs(c.value) == 2 else coll).append(f"{rel}:{c.lineno} {c.value} | {src[c.lineno-1].strip()[:100]}")
print("== assigned 2:", len(assign2)); [print("  ", x) for x in sorted(set(assign2))]
print("== 2 in a collection:", len(coll2)); [print("  ", x) for x in sorted(set(coll2))]
print("== other numbers in a collection (drawing aside):", len(coll)); [print("  ", x) for x in sorted(set(coll))]
