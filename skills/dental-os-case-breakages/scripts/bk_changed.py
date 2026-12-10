"""Print the names of the entries of a breakage script that a piece of work calls for.

Without --touched: the entries that are NEW OR CHANGED between two versions of the script - an entry is changed when
its file, old text, new text or tests differ. These are the entries a fresh-copy run after a piece of work must
report, no more and no fewer.
With --touched: those, and every entry that GUARDS what changed between the two trees - an entry whose own file, or
a file (or folder) its tests lie in, differs between them, though the entry itself is as it was. Use it when code or
tests changed and the question is whether the old entries are still caught. An entry that names no tests is held by
the whole suite and is selected by any change under packages/dental-case/tests.

Usage: python3 -I bk_changed.py <old-commit> <new-commit|-> <script> [--page | --code] [--touched]
  `-` in place of the new commit: the working tree (with what git would add).
  --page   only the entries of the viewer's script (a file ending in .js); --code only the others.
One name per line on the standard output - nothing when there is none; the count goes to the standard error.
Reads only; runs the head of the script (the part above its loop) as it stands in each version.
Exit 0 printed (even when none), 2 wrong call.
"""
from __future__ import annotations

import pathlib
import subprocess
import sys

sys.dont_write_bytecode = True                # no __pycache__ beside the tools, inside the clone
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import bk_lib  # noqa: E402

args = [a for a in sys.argv[1:] if not a.startswith("--")]
flags = [a for a in sys.argv[1:] if a.startswith("--")]
if len(args) != 3 or any(f not in ("--page", "--code", "--touched") for f in flags):
    print(__doc__)
    sys.exit(2)
repo = bk_lib.repo_root()
old_commit, new_commit, script = args
old = {e[0]: e[1:] for e in bk_lib.entries(bk_lib.script_text(repo, script, old_commit), repo)}
new = {e[0]: e[1:] for e in bk_lib.entries(bk_lib.script_text(repo, script, new_commit), repo)}
changed = [n for n in new if old.get(n) != new[n]]
names = list(changed)
if "--touched" in flags:
    ends = [old_commit] if new_commit == "-" else [old_commit, new_commit]
    done = subprocess.run(["git", "-C", str(repo), "diff", "--name-only", "-z", *ends], capture_output=True)
    if done.returncode:
        bk_lib.die(f"git diff {' '.join(ends)} failed: {done.stderr.decode(errors='replace').strip()[:200]}")
    paths = {x.decode("utf-8", "surrogateescape") for x in done.stdout.split(b"\0") if x}
    if new_commit == "-":
        more = subprocess.run(["git", "-C", str(repo), "ls-files", "-o", "--exclude-standard", "-z"],
                              capture_output=True, check=True).stdout
        paths |= {x.decode("utf-8", "surrogateescape") for x in more.split(b"\0") if x}
    own_script = script if "/" in script else f"{bk_lib.SCRIPTS}/{script}"
    paths.discard(own_script)                 # the script's own change is what `changed` already says

    def touched(entry: tuple) -> bool:
        file, _, _, tests = entry
        spots = [bk_lib.rel_path(file), *bk_lib.test_files(tests)]
        return any(p == s or p.startswith(s.rstrip("/") + "/") for s in spots for p in paths)

    names += [n for n in new if n not in changed and touched(new[n])]
if "--page" in flags:
    names = [n for n in names if new[n][0].endswith(".js")]
if "--code" in flags:
    names = [n for n in names if not new[n][0].endswith(".js")]
if names:
    print("\n".join(names))
gone = [n for n in old if n not in new]
print(f"{len(names)} of {len(new)} selected ({len([n for n in names if n in changed])} new or changed"
      + (f", {len([n for n in names if n not in changed])} guarding what changed" if "--touched" in flags else "")
      + f"); {len(gone)} removed since {old_commit}", file=sys.stderr)
