"""Parse (never import) v0 and current sources; report where the listed numbers occur as literals."""
import ast, sys, re
from pathlib import Path

V0 = Path(sys.argv[1]); CUR = Path(sys.argv[2])
sys.path.insert(0, str(CUR.parents[1] / "tests"))
src = (CUR.parents[1] / "tests" / "test_v0_fixes.py").read_text()
tree = ast.parse(src)
V0_NUMBERS = None
for node in tree.body:
    if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "V0_NUMBERS":
        V0_NUMBERS = ast.literal_eval(node.value)
MARK = re.compile(r"#\s*numeric\s*$")

def lits(path, fname):
    lines = path.read_text().splitlines()
    t = ast.parse("\n".join(lines))
    fns = {n.name: n for n in t.body if isinstance(n, ast.FunctionDef)}
    if fname not in fns:
        return None
    out = []
    for c in ast.walk(fns[fname]):
        if isinstance(c, ast.Constant) and isinstance(c.value, (int, float, str)) and not isinstance(c.value, bool):
            out.append((c.lineno, c.value, bool(MARK.search(lines[c.lineno - 1]))))
    return out

for rel, fns in V0_NUMBERS.items():
    for fname, numbers in fns.items():
        v0 = lits(V0 / rel, fname)
        if v0 is None:
            print(f"{rel}:{fname}: NOT IN v0"); continue
        for x in numbers:
            hits = [ln for ln, v, _ in v0 if type(v) is type(x) and v == x]
            if not hits:
                print(f"{rel}:{fname}: {x!r} not a literal in v0")
