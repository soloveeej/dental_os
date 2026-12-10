"""List the entries of a breakage script whose old text is not found exactly once - all of them, not the first.

The script's own `--check` stops at the first such entry; after a change of the code many entries can be stale at
once, and each must be rewritten on the line as it reads now.

Usage: python3 -I bk_stale.py <script> [<tree>]
  <script>  breakages_phase5.py, or a path from the root of the tree
  <tree>    the tree whose files are read (default: the clone the current folder lies in, or DENTAL_OS_REPO)
Changes nothing; it runs the head of the script (the part above its loop) to read the list. Prints
`<times found> | <name>` for each stale entry, then `N of M stale`.
Exit 0 none is stale, 1 some are, 2 wrong call.
"""
from __future__ import annotations

import pathlib
import sys

sys.dont_write_bytecode = True                # no __pycache__ beside the tools, inside the clone
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import bk_lib  # noqa: E402

if len(sys.argv) not in (2, 3):
    print(__doc__)
    sys.exit(2)
repo = bk_lib.repo_root()
tree = pathlib.Path(sys.argv[2]).resolve() if len(sys.argv) == 3 else repo
text = bk_lib.script_text(tree, sys.argv[1])
found = bk_lib.entries(text, tree)
bad = 0
seen = {}
for name, file, old, new, tests in found:
    path = bk_lib.target(tree, file)
    n = path.read_text(encoding="utf-8").count(old) if path.is_file() else -1
    if n != 1:
        bad += 1
        print(f"{'no such file' if n < 0 else n} | {name}")
    seen[name] = seen.get(name, 0) + 1
for name, n in seen.items():
    if n > 1:
        bad += 1
        print(f"name used {n} times | {name}")
print(f"{bad} of {len(found)} stale")
sys.exit(1 if bad else 0)
