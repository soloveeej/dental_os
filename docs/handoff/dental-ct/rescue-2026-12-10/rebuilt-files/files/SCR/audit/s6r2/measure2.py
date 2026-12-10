"""Literal 2 by operator, returns, and registered integers equal to 2.  usage: measure2.py <package dir>"""
import ast
import re
import sys
from collections import Counter
from pathlib import Path

PKG = Path(sys.argv[1])
SRC = PKG / "src/dentalct"
sys.path.insert(0, str(PKG / "tests"))
MARK = re.compile(r"#\s*numeric:\s*\S")
EXEMPT = {"synthetic.py", "fetch.py", "labels.py"}
DRAWING = {"report.py": {"tooth_section_png", "odontogram_svg"}}
by_op = Counter()
lines = {}
rets = []
for f in sorted(p for p in SRC.rglob("*.py") if "schemas" not in p.parts and p.relative_to(SRC).as_posix() not in EXEMPT):
    rel = f.relative_to(SRC).as_posix()
    src = f.read_text(encoding="utf-8").splitlines()
    tree = ast.parse("\n".join(src))
    drawing = set()
    for fn in ast.walk(tree):
        if isinstance(fn, ast.FunctionDef) and fn.name in DRAWING.get(rel, set()):
            drawing |= set(range(fn.lineno, fn.end_lineno + 1))
    for n in ast.walk(tree):
        if isinstance(n, ast.BinOp):
            for pos, side in (("L", n.left), ("R", n.right)):
                c = side.operand if isinstance(side, ast.UnaryOp) else side
                if isinstance(c, ast.Constant) and type(c.value) is int and abs(c.value) == 2 and c.lineno not in drawing \
                        and not MARK.search(src[c.lineno - 1]):
                    k = f"{type(n.op).__name__}{pos}"
                    by_op[k] += 1
                    lines.setdefault(k, []).append(f"{rel}:{c.lineno} | {src[c.lineno-1].strip()[:100]}")
        if isinstance(n, ast.Return) and n.value is not None:
            c = n.value.operand if isinstance(n.value, ast.UnaryOp) else n.value
            if isinstance(c, ast.Constant) and type(c.value) in (int, float) and abs(c.value) > 1 and c.lineno not in drawing:
                rets.append(f"{rel}:{c.lineno} | {src[c.lineno-1].strip()[:100]}")
for k, v in sorted(lines.items()):
    print(f"== {k}: {len(v)}")
    for h in v:
        print("  ", h)
print("== returns of a number other than 0, +-1:", len(rets))
for r in rets:
    print("  ", r)
