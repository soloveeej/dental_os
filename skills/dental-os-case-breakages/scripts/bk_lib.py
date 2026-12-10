"""What the breakage tools of this folder share. Not a command: the tools import it.

A breakage script of dental-case (`packages/dental-case/scripts/breakages_phase*.py`) holds a list `M` of entries
`(name, file, old, new[, tests])` and, below it, the loop that applies each one. The tools read the list by RUNNING
the part of the script above the loop (up to the line `ARGS = ` or `CHECK = `, whichever comes first) - as it stands
in the tree or in the commit named. That part only defines names; a script whose head did more would do it here too.
"""
from __future__ import annotations

import atexit
import hashlib
import os
import pathlib
import shutil
import subprocess
import sys

if sys.version_info < (3, 9):
    print("the breakage tools need python3 3.9 or later (they were run with 3.13)", file=sys.stderr)
    raise SystemExit(2)

SCRIPTS = "packages/dental-case/scripts"
SRC = "packages/dental-case/src/dentalcase"
WHOLE_SUITE = ("packages/dental-case/tests", "-k", "not every_combination")     # an entry that names no tests
# The clone's .venv imports the MODULE packages from the clone itself, whatever copy is under test. Not these:
# dental-case and dental-face come from the copy (PYTHONPATH), dental-photo is in no environment of the workspace
NOT_FROM_CLONE = ("dental-case", "dental-face", "dental-photo")


def die(message: str, code: int = 2):
    """Say why on the standard error and stop with the status of a wrong call."""
    print(message, file=sys.stderr)
    raise SystemExit(code)


def repo_root() -> pathlib.Path:
    """The clone: DENTAL_OS_REPO, else the git clone the current folder lies in."""
    named = os.environ.get("DENTAL_OS_REPO")
    if named:
        root = pathlib.Path(named).resolve()
    else:
        done = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True)
        if done.returncode:
            die("not inside a git clone: cd into the clone of dental_os, or set DENTAL_OS_REPO")
        root = pathlib.Path(done.stdout.strip())
    if not (root / SCRIPTS).is_dir():
        die(f"no {SCRIPTS} in {root}: is this the dental_os clone?")
    return root


def venv_python(repo: pathlib.Path) -> str:
    py = repo / ".venv" / "bin" / "python"
    if not py.is_file():
        die(f"no {py}: run 'uv sync --all-packages' in {repo}")
    return str(py)


def script_text(repo: pathlib.Path, script: str, commit: str | None = None) -> str:
    """The text of a breakage script: of the working tree, or of a commit."""
    rel = script if "/" in script else f"{SCRIPTS}/{script}"
    if commit in (None, "-"):
        path = repo / rel
        if not path.is_file():
            die(f"no such script: {path}")
        return path.read_text(encoding="utf-8")
    done = subprocess.run(["git", "-C", str(repo), "show", f"{commit}:{rel}"], capture_output=True, text=True)
    if done.returncode:
        die(f"git show {commit}:{rel} failed: {done.stderr.strip()[:200]}\n(if the script did not exist at that "
            "commit, every entry of it is new: run them all - bk_fresh_run.py … --all)")
    return done.stdout


def read_script(text: str, root: pathlib.Path) -> tuple[list[tuple], tuple]:
    """(entries, fresh) of a breakage script: the entries as (name, file, old, new, tests), and the files whose
    entries the script runs WITHOUT the cache of made cases (its `FRESH`: a breakage of them shapes what the cache
    keeps). `root` is the tree the script's paths are read in."""
    cuts = [text.index(k) for k in ("\nARGS = ", "\nCHECK = ") if k in text]
    if not cuts:
        die("the script has neither an `ARGS = ` nor a `CHECK = ` line: not a breakage script of this layout")
    saved = sys.argv
    sys.argv = ["breakages", str(root)]
    names: dict = {}
    try:
        exec(compile(text[:min(cuts)], "breakages", "exec"), names)
    finally:
        sys.argv = saved
    if "M" not in names:
        die("the script's head defines no list M: not a breakage script of this layout")
    out = []
    for m in names["M"]:
        tests = tuple(m[4]) if len(m) > 4 else WHOLE_SUITE
        out.append((m[0], m[1], m[2], m[3], tests))
    return out, tuple(names.get("FRESH", ()))


def entries(text: str, root: pathlib.Path) -> list[tuple]:
    return read_script(text, root)[0]


def rel_path(file: str) -> str:
    """An entry's file as a path from the root of a tree: a bare name is a source file of dentalcase."""
    return file if "/" in file else f"{SRC}/{file}"


def target(root: pathlib.Path, file: str) -> pathlib.Path:
    return root / rel_path(file)


def test_files(tests: tuple) -> list[str]:
    """The files or folders an entry's tests lie in (the part before `::`; options such as -k and their values no)."""
    out, skip = [], False
    for t in tests:
        if skip:
            skip = False
        elif t in ("-k", "-m"):
            skip = True
        elif not t.startswith("-"):
            out.append(t.split("::")[0])
    return out


def copy_working_tree(repo: pathlib.Path, dst: pathlib.Path | None) -> tuple[int, str]:
    """Copy what git tracks or would add (not what it ignores) from the working tree into the new folder `dst`.
    Returns how many files and a fingerprint of them (every path and content). With `dst` None nothing is copied:
    the fingerprint of the working tree as it is now."""
    if dst is not None and dst.exists():
        shutil.rmtree(dst)
    listed = subprocess.run(["git", "-C", str(repo), "ls-files", "-co", "--exclude-standard", "-z"],
                            capture_output=True, check=True).stdout.split(b"\0")
    n, h = 0, hashlib.sha256()
    for raw in sorted(listed):
        if not raw:
            continue
        rel = raw.decode("utf-8", "surrogateescape")
        src = repo / rel
        if not src.exists() and not src.is_symlink():
            continue                      # deleted in the working tree, not yet in the index
        if dst is not None:
            out = dst / rel
            out.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, out, follow_symlinks=False)
        h.update(raw + b"\0")
        h.update(hashlib.sha256(os.readlink(src).encode() if src.is_symlink() else src.read_bytes()).digest())
        n += 1
    return n, h.hexdigest()[:16]


def copy_commit(repo: pathlib.Path, commit: str, dst: pathlib.Path) -> None:
    """Make `dst` anew as the tree of a commit (`git archive`): nothing of an earlier run stays in it."""
    if dst.exists():
        shutil.rmtree(dst)
    dst.mkdir(parents=True)
    archive = subprocess.Popen(["git", "-C", str(repo), "archive", commit], stdout=subprocess.PIPE)
    done = subprocess.run(["tar", "-x", "-C", str(dst)], stdin=archive.stdout)
    archive.stdout.close()
    if archive.wait() or done.returncode:
        die(f"git archive {commit} into {dst} failed")


def modules_differ(repo: pathlib.Path, commit: str) -> list[str]:
    """Files of the module packages in the clone's working tree that differ from the commit (their documents
    aside: a folder docs/ or a *.md file changes no behaviour). The clone's .venv imports those packages from the
    clone, not from a copy: a copy is the commit's code only while this is empty."""
    dirs = sorted(str(p.relative_to(repo)) for p in (repo / "packages").iterdir()
                  if p.is_dir() and p.name not in NOT_FROM_CLONE)
    done = subprocess.run(["git", "-C", str(repo), "diff", "--name-only", commit, "--", *dirs],
                          capture_output=True, text=True)
    if done.returncode:
        die(f"git diff {commit} failed: {done.stderr.strip()[:200]}")
    new = subprocess.run(["git", "-C", str(repo), "ls-files", "-o", "--exclude-standard", "--", *dirs],
                         capture_output=True, text=True).stdout          # a file git does not track yet
    return [line for line in (done.stdout + new).splitlines()
            if line and "/docs/" not in line and not line.endswith(".md")]


def env_for(copy: pathlib.Path, repo: pathlib.Path, cache: str | None) -> dict:
    """The environment in which pytest, and the commands the tests start, take the COPY's code, not the clone's.
    `cache`: the folder of made scans and cases, or None for a run that must make its cases anew."""
    env = dict(os.environ)
    env["PYTHONPATH"] = f"{copy}/packages/dental-case/src:{copy}/packages/dental-face/src"
    env.pop("DENTAL_CASE_PHASE2_CACHE", None)
    if cache:
        env["DENTAL_CASE_PHASE2_CACHE"] = cache
    env["UV_PROJECT_ENVIRONMENT"] = str(repo / ".venv")      # `uv run` inside a breakage script: the clone's venv,
    env["UV_NO_SYNC"] = "1"                                  # not a new one synced into the copy
    return env


def hold_cache(cache: str) -> None:
    """Take the cache for this process. A breakage run rewrites what the cache keeps as it goes (a kept case or the
    made heads are made anew whenever the entry breaks what they are keyed by), so two runs at once must never share
    one: the second is refused. The mark `<cache>.lock` is removed when this process ends."""
    lock = pathlib.Path(cache.rstrip("/") + ".lock")
    lock.parent.mkdir(parents=True, exist_ok=True)
    if lock.is_file():
        try:
            pid = int(lock.read_text().strip())
            os.kill(pid, 0)
            if pid != os.getpid():
                die(f"the cache {cache} is in use by process {pid} (another breakage run): give this run a cache of its "
                    f"own - `cp -a {cache} <new folder>` and DENTAL_CASE_PHASE2_CACHE=<new folder>")
        except (ValueError, ProcessLookupError):
            pass                                     # the mark of a run that is gone
        except PermissionError:
            die(f"the cache {cache} is in use by another user's process: give this run a cache of its own")
    lock.write_text(str(os.getpid()))
    atexit.register(lambda: lock.unlink(missing_ok=True))


def imported_from(py: str, env: dict, cwd: pathlib.Path) -> str:
    done = subprocess.run([py, "-c", "import dentalcase, dentalface; print(dentalcase.__file__, dentalface.__file__)"],
                          capture_output=True, text=True, env=env, cwd=cwd)
    return (done.stdout + done.stderr).strip()


def last_line(stdout: str, stderr: str = "") -> str:
    tail = [line for line in stdout.splitlines() if " passed" in line or " failed" in line or " error" in line
            or " skipped" in line or "no tests ran" in line]
    return tail[-1].strip() if tail else (stdout + stderr)[-200:].strip().replace("\n", " ")
