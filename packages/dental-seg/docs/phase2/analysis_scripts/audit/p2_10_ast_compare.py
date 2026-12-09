"""Audit P2-10, scratch only: compare, by syntax tree (nothing executed), the functions of the official
evaluation.py with the transcription used for the numerical check of 1.11.2026 (compare_official.py).
Docstrings are dropped; everything else (names, constants, operators, order) must match."""
import ast
import sys

def funcs(path):
    tree = ast.parse(open(path, encoding="utf-8").read())
    out = {}
    for node in tree.body:
        if isinstance(node, ast.FunctionDef):
            body = node.body
            if body and isinstance(body[0], ast.Expr) and isinstance(getattr(body[0], "value", None), ast.Constant) \
                    and isinstance(body[0].value.value, str):
                body = body[1:]
            node.body = body
            out[node.name] = ast.dump(node, annotate_fields=False, include_attributes=False)
    return out

official, ours = funcs(sys.argv[1]), funcs(sys.argv[2])
for name in official:
    if name not in ours:
        print(f"{name:36s} not in the transcription")
    else:
        print(f"{name:36s} {'identical' if official[name] == ours[name] else 'DIFFERS'}")
for name in ours:
    if name not in official:
        print(f"{name:36s} only in the transcription")
