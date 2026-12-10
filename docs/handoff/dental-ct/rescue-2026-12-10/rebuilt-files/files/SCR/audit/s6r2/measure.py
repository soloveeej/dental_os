"""Count what candidate extensions of the numbers rule would flag.  usage: measure.py <src/dentalct>"""
import ast
import re
import sys
from pathlib import Path

SRC = Path(sys.argv[1])
MARK = re.compile(r"#\s*numeric:\s*\S")
EXEMPT = {"synthetic.py", "fetch.py", "labels.py"}
hits = {"coll_dict_value": [], "coll_seq_elt": [], "mult2": [], "addsub2": [], "neg_kw_default": [], "pos_arg": []}


def val(c):
    c2 = c.operand if isinstance(c, ast.UnaryOp) and isinstance(c.op, ast.USub) else c
    if isinstance(c2, ast.Constant) and type(c2.value) is int:
        return -c2.value if c2 is not c else c2.value
    return None


for f in sorted(p for p in SRC.rglob("*.py") if "schemas" not in p.parts and p.relative_to(SRC).as_posix() not in EXEMPT):
    rel = f.relative_to(SRC).as_posix()
    src = f.read_text(encoding="utf-8").splitlines()
    tree = ast.parse("\n".join(src))
    def unmarked(n):
        return not MARK.search(src[n.lineno - 1])
    for fn in ast.walk(tree):
        if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            continue
        for n in ast.walk(fn):
            if isinstance(n, ast.Dict):
                for v in n.values:
                    x = val(v)
                    if x is not None and abs(x) > 2 and unmarked(v):
                        hits["coll_dict_value"].append(f"{rel}:{v.lineno} {x}  | {src[v.lineno-1].strip()[:110]}")
            elif isinstance(n, (ast.List, ast.Tuple, ast.Set)):
                for v in n.elts:
                    x = val(v)
                    if x is not None and abs(x) > 2 and unmarked(v):
                        hits["coll_seq_elt"].append(f"{rel}:{v.lineno} {x}  | {src[v.lineno-1].strip()[:110]}")
            elif isinstance(n, ast.Call):
                for a in n.args:
                    x = val(a)
                    if x is not None and abs(x) > 2 and unmarked(a):
                        hits["pos_arg"].append(f"{rel}:{a.lineno} {x}  | {src[a.lineno-1].strip()[:110]}")
    for n in ast.walk(tree):
        if isinstance(n, ast.BinOp):
            for side in (n.left, n.right):
                x = val(side)
                if x is not None and abs(x) == 2 and unmarked(side):
                    if isinstance(n.op, ast.Mult):
                        hits["mult2"].append(f"{rel}:{side.lineno}  | {src[side.lineno-1].strip()[:110]}")
                    elif isinstance(n.op, (ast.Add, ast.Sub)):
                        hits["addsub2"].append(f"{rel}:{side.lineno}  | {src[side.lineno-1].strip()[:110]}")
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            for d in [*n.args.defaults, *[d for d in n.args.kw_defaults if d is not None]]:
                if isinstance(d, ast.UnaryOp) and val(d) is not None and abs(val(d)) > 1 and unmarked(d):
                    hits["neg_kw_default"].append(f"{rel}:{d.lineno} {val(d)}")
        if isinstance(n, ast.keyword) and isinstance(n.value, ast.UnaryOp) and val(n.value) is not None \
                and abs(val(n.value)) > 1 and unmarked(n.value):
            hits["neg_kw_default"].append(f"{rel}:{n.value.lineno} {n.arg}={val(n.value)}")
for k, v in hits.items():
    print(f"== {k}: {len(v)}")
    for h in v:
        print("  ", h)
