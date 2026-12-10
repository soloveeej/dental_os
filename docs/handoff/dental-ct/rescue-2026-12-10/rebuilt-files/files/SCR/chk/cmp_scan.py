"""Numbers inside comparisons (ast.Compare) of the current sources, without a '# numeric' marker."""
import ast, re, sys
from pathlib import Path
SRC = Path(sys.argv[1])
MARK = re.compile(r"#\s*numeric\s*$")
files = sorted((SRC / "analysis").glob("*.py")) + [SRC / "fusion.py", SRC / "report.py"]
for f in files:
    lines = f.read_text().splitlines()
    tree = ast.parse("\n".join(lines))
    for node in ast.walk(tree):
        if isinstance(node, ast.Compare):
            for part in [node.left] + node.comparators:
                p = part.operand if isinstance(part, ast.UnaryOp) else part
                if isinstance(p, ast.Constant) and isinstance(p.value, (int, float)) and not isinstance(p.value, bool) \
                        and p.value != 0 and not MARK.search(lines[p.lineno - 1]):
                    print(f"{f.name}:{p.lineno}: {p.value!r}: {lines[p.lineno-1].strip()[:120]}")
