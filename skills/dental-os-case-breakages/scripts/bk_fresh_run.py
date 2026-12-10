"""Run entries of a breakage script in a FRESH COPY of a commit - the evidence that goes into the record.

The copy is made anew from the commit (`git archive`) at every call, so a run that was killed half-way leaves
nothing behind; the entries the output file already reports are not run again, so the same call continues a run
that hit a time limit. The breakage script itself runs there (`python3 -I <copy>/packages/dental-case/scripts/
<script> . <names>`), with the copy's code first on the path, a cache of made scans of the run's own and a passed
test's folder removed. After the run the copy is compared with the commit, file by file: a difference means a
breakage was left in it. The comparison is written into the output file, and a difference fails every later call
with that file.

The copy holds the platform's code (dental-case, dental-face, the viewer); the MODULES' packages are imported from
the clone's environment, that is from the clone's working tree. So the tool refuses to start while a module package
of the clone differs from the commit: the run would not be the commit's code.

Usage:
  python3 -I bk_fresh_run.py <script> <commit> <copy> <out> --names <file>     the exact names, one per line
  python3 -I bk_fresh_run.py <script> <commit> <copy> <out> --all              every entry of the script
  python3 -I bk_fresh_run.py <script> <commit> <copy> <out> <word> [...]       names holding a word (^word: beginning with it)
  add --dry to print what would run and stop; add --tally to print only what <out> reports so far.
  <copy>  a NEW folder OUTSIDE the clone that this tool deletes and makes again at every call (e.g. /tmp/bkA; it
          refuses a folder that holds something and that it did not make itself, and an <out>, names file or cache
          placed inside it); pytest's folders go to <copy>_pt and the cache to <copy>cache (or DENTAL_CASE_PHASE2_CACHE, when set: give each run going at
          the same time a COPY of a cache filled by an unbroken run - a cache another breakage run holds is refused)
  <out>   the output file, appended to: `<name> | caught | ...` or `<name> | NOT CAUGHT | ...` per entry. It belongs
          to ONE commit and one script (its first line says which): a call with another commit is refused - take a
          new file
Start a long run in the background. To stop it, signal THIS tool (`kill -INT <its pid>` or `kill <its pid>`): it
takes SIGINT and SIGTERM itself - also when the shell started it with `&`, where a background process would ignore
SIGINT - passes SIGINT on to the breakage script, which restores the file it broke in `finally`, waits for it and then
compares the copy with the commit. Never SIGKILL (`kill -9`) it and never signal the breakage script or pytest
directly: then nothing restores the file (the next call makes the copy anew all the same).
At most two such runs at once: each keeps gigabytes of temporary files.
Exit 0 every named entry is reported caught and every comparison of the copy says identical; 1 an entry is NOT
CAUGHT or a copy differed from its commit; 2 wrong call, no names, an <out> of another commit or a cache in use;
3 the run ended with entries still unreported (stopped, or a time limit: run the same call again); 4 the code under
test would not be the commit's (the copy's code not first on the path, or a module package of the clone differs from
the commit); 5 the breakage script itself failed (a stale entry, an entry over the script's own time limit: read the
end of <out> - the same call would fail again).
"""
from __future__ import annotations

import hashlib
import os
import pathlib
import re
import shutil
import signal
import subprocess
import sys

sys.dont_write_bytecode = True                # no __pycache__ beside the tools, inside the clone
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import bk_lib  # noqa: E402

ROW = re.compile(r"(.*) \| (caught|NOT CAUGHT) \| ")
HEAD = "# bk_fresh_run: commit "
MARK = ".made_by_bk_fresh_run"                # <copy> + this: written beside a copy this tool made; only such a
                                              # folder is ever deleted (the copy itself stays the commit's tree)
SAME, DIFFERS = "the copy against its commit: identical", "the copy against its commit: DIFFERS"


def reported(out: pathlib.Path) -> dict:
    rows = {}
    if out.is_file():
        for line in out.read_text(encoding="utf-8", errors="replace").splitlines():
            m = ROW.match(line)
            if m:
                rows[m.group(1)] = m.group(2)          # a later line of the same name wins (an entry run again)
    return rows


def differences(repo: pathlib.Path, commit: str, copy: pathlib.Path) -> list[str]:
    """Files of the copy that differ from the commit's, are missing, or were added (pycache and pytest's own aside)."""
    listed = subprocess.run(["git", "-C", str(repo), "ls-tree", "-r", "-z", commit], capture_output=True,
                            check=True).stdout
    want = {}
    for line in listed.decode("utf-8", "surrogateescape").split("\0"):
        if not line:
            continue
        meta, path = line.split("\t", 1)
        mode, kind, blob = meta.split()
        if kind == "blob" and mode != "120000":
            want[path] = blob
    bad = []
    for path, blob in want.items():
        p = copy / path
        if not p.is_file():
            bad.append(f"missing: {path}")
            continue
        data = p.read_bytes()
        if hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest() != blob:
            bad.append(f"differs: {path}")
    for p in copy.rglob("*"):
        rel = p.relative_to(copy).as_posix()
        if p.is_file() and not p.is_symlink() and rel not in want and "__pycache__" not in p.parts \
                and ".pytest_cache" not in p.parts and not rel.endswith(".egg-info/SOURCES.txt") and ".egg-info/" not in rel:
            bad.append(f"added: {rel}")
    return bad


def _stop(signum, frame):
    raise KeyboardInterrupt


def main(argv: list[str]) -> int:
    # a handler of our own: a process the shell started with `&` inherits SIGINT ignored, and Python then never
    # raises KeyboardInterrupt; with a handler here the breakage script (a child) starts with the default again
    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)
    flags = {a for a in argv if a in ("--dry", "--tally", "--all")}
    args = [a for a in argv if a not in flags]
    names_file = None
    if "--names" in args:
        i = args.index("--names")
        if i + 1 >= len(args):
            print(__doc__)
            return 2
        names_file = args[i + 1]
        del args[i:i + 2]
    if len(args) < 4 or (not names_file and "--all" not in flags and len(args) == 4):
        print(__doc__)
        return 2
    script, commit, copy, out = args[0], args[1], pathlib.Path(args[2]).resolve(), pathlib.Path(args[3]).resolve()
    words = args[4:]
    repo = bk_lib.repo_root()
    if copy == repo or repo in copy.parents or copy in repo.parents or (copy / ".git").exists():
        print(f"<copy> must be a scratch folder outside the clone, not {copy}")
        return 2
    if out == repo or repo in out.parents:
        print(f"<out> must lie outside the clone, not {out}")
        return 2
    if copy.exists() and any(copy.iterdir()) and not pathlib.Path(str(copy) + MARK).is_file():
        print(f"{copy} exists and was not made by this tool: it would be deleted - name a new folder for the copy")
        return 2
    inside = [str(p) for p in (out, pathlib.Path(names_file).resolve() if names_file else None,
                               pathlib.Path(os.environ["DENTAL_CASE_PHASE2_CACHE"]).resolve()
                               if os.environ.get("DENTAL_CASE_PHASE2_CACHE") else None)
              if p is not None and (p == copy or copy in p.parents)]
    if inside:
        print(f"these lie inside <copy>, which is deleted and made anew at every call: {', '.join(inside)}")
        return 2
    full = subprocess.run(["git", "-C", str(repo), "rev-parse", "--verify", "-q", f"{commit}^{{commit}}"],
                          capture_output=True, text=True)
    if full.returncode:
        print(f"not a commit of this clone: {commit}")
        return 2
    sha = full.stdout.strip()
    stamp = f"{HEAD}{sha} script {pathlib.PurePosixPath(script).name}"
    heads = [line for line in out.read_text(encoding="utf-8", errors="replace").splitlines()
             if line.startswith(HEAD)] if out.is_file() else []
    if (heads and heads[0] != stamp) or (out.is_file() and not heads and reported(out)):
        print(f"{out} belongs to another run ({heads[0][2:] if heads else 'it names no commit'}), this call is for "
              f"commit {sha[:12]}: take a new output file")
        return 2
    every = [e[0] for e in bk_lib.entries(bk_lib.script_text(repo, script, commit), repo)]
    if names_file:
        names = [n for n in pathlib.Path(names_file).read_text(encoding="utf-8").splitlines() if n.strip()]
        unknown = [n for n in names if n not in every]
        if unknown:
            print(f"not entries of {script} at {commit}:", *unknown, sep="\n  ")
            return 2
    elif "--all" in flags:
        names = every
    else:
        names = [n for n in every if any(n.startswith(w[1:]) if w.startswith("^") else w in n for w in words)]
    if not names:
        print("no entry is named: nothing to run (no entry is new or changed? then say so, do not report a run)")
        return 2
    rows = reported(out)
    todo = [n for n in names if n not in rows]
    print(f"{len(names)} named, {len(names) - len(todo)} already reported in {out.name}, {len(todo)} to run", flush=True)
    if "--tally" in flags or "--dry" in flags or not todo:
        if "--dry" in flags:
            print("\n".join(todo))
        return finish(names, out)
    moved = bk_lib.modules_differ(repo, sha)
    if moved:
        print(f"the clone's module packages differ from {sha[:12]} in {len(moved)} file(s) (the first: {moved[0]}); the "
              "copy's tests import the modules from the clone, so this would not be a run of the commit's code. Bring "
              "the clone to the commit, or run on the commit the clone stands at")
        return 4
    # the script selects by a word held in a name: a name that is part of another runs that one too - say so
    for n in todo:
        extra = [x for x in every if n in x and x != n and x not in todo]
        if extra:
            print(f"also selected by {n!r}: {extra}", flush=True)
    if not shutil.which("uv"):
        print("no `uv` on the path: the breakage script starts its tests with `uv run` - say so to the user")
        return 2
    cache = os.environ.get("DENTAL_CASE_PHASE2_CACHE") or f"{copy}cache"
    bk_lib.hold_cache(cache)
    bk_lib.copy_commit(repo, sha, copy)
    pathlib.Path(str(copy) + MARK).write_text(sha + "\n", encoding="utf-8")
    env = bk_lib.env_for(copy, repo, cache)
    env["PYTEST_ADDOPTS"] = f"--basetemp={copy}_pt -o tmp_path_retention_policy=failed"
    where = bk_lib.imported_from(bk_lib.venv_python(repo), env, copy)
    if where.count(str(copy)) != 2:
        print(f"the copy's tests would not run the copy's code: {where}")
        return 4
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("a", encoding="utf-8") as fh:
        if not heads:
            fh.write(stamp + "\n")
        fh.write(f"a call on {sha[:12]}: {len(todo)} to run, the cache {cache}\n")
        fh.flush()
        child = subprocess.Popen([sys.executable, "-I", f"{bk_lib.SCRIPTS}/{pathlib.PurePosixPath(script).name}", ".", *todo],
                                 cwd=copy, env=env, stdout=fh, stderr=subprocess.STDOUT)
        stopped = False
        while True:
            try:
                rc = child.wait()
                break
            except KeyboardInterrupt:                 # a second signal while waiting changes nothing: wait on
                if not stopped:
                    child.send_signal(signal.SIGINT)  # the script restores its file in `finally`
                    stopped = True
        fh.write(f"the breakage script's exit {rc}" + (" (stopped by a signal)" if stopped else "") + "\n")
        bad = differences(repo, sha, copy)
        fh.write((SAME if not bad else f"{DIFFERS} in {len(bad)} file(s)") + f" ({sha[:12]})\n")
        for line in bad[:50]:
            fh.write("  " + line + "\n")
    if stopped:
        print("stopped by a signal: the entries not reported yet run at the next call", flush=True)
    status = finish(names, out)
    if rc and not stopped and status in (0, 3):
        print(f"the breakage script itself ended with code {rc} (a stale entry? its own time limit?): read the end of "
              f"{out}", flush=True)
        return 5
    return status


def finish(names: list[str], out: pathlib.Path) -> int:
    """What <out> says of the named entries, and of every comparison of a copy with the commit made so far."""
    rows = reported(out)
    lines = out.read_text(encoding="utf-8", errors="replace").splitlines() if out.is_file() else []
    compared = [line for line in lines if line.startswith((SAME, DIFFERS))]
    differed = [line for line in compared if line.startswith(DIFFERS)]
    caught = [n for n in names if rows.get(n) == "caught"]
    missed = [n for n in names if rows.get(n) == "NOT CAUGHT"]
    left = [n for n in names if n not in rows]
    print(f"{len(caught)} of {len(names)} caught; NOT CAUGHT: {len(missed)}; not reported yet: {len(left)}")
    for n in missed:
        print("  NOT CAUGHT: " + n)
    print(f"comparisons of the copy with its commit: {len(compared)} made, {len(differed)} with a difference"
          + ("" if compared or left else " - NONE made though every entry is reported: this file is not a whole run"))
    for line in differed:
        print("  " + line)
    if missed or differed:
        return 1
    return 3 if left or not compared else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
