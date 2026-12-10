"""Try entries of a breakage script against the WORKING TREE's code, each in a fresh copy - the tree untouched.

For every name: copy what git tracks or would add from the working tree into a scratch folder, apply that one
entry there, run the tests the entry names (pytest -x) with the copy's code first on the path, print one line

    <name> | caught | <pytest's last line>          or          <name> | NOT CAUGHT | ...

and, unless --quiet, the first failure (the test and its `E` lines): a breakage counts only when the test that
holds its control fails for that control's reason. `-x` stops at the first failing test - when another test fails
first, name the entry's own test after `--`. A skipped test proves nothing: an entry whose tests were skipped is NOT
CAUGHT, and a baseline counts as passing only when a test really passed (`NOT RUN` otherwise). A breakage that is no longer code (a Python file that does not compile,
a script of the page that node refuses) is NOT CAUGHT: its own syntax error is no catch. An entry that gives no
result within the time limit is `NO RESULT` - not reported as tried, and run again at the next call.

Usage:
  python3 -I bk_try.py <script> <name> [--quiet] [-- <pytest target> ...]     one entry by its exact name
  python3 -I bk_try.py <script> --names <file> --out <file> [--quiet]         many: one name per line; the lines
                                                                              go to --out; a name --out already
                                                                              reports is not run again
  python3 -I bk_try.py <script> --baseline -- <pytest target> ...             no entry applied: the targets must pass
The --out file belongs to ONE state of the working tree: its first line holds a fingerprint of the tree, and a call
with a tree that differs (a fix made since) is refused - take a new file, so that every entry is tried on the code
as it is now. Do not change the tree while a list is being tried: each entry copies it anew.
Environment:
  BK_SCRATCH   an absolute folder outside the clone for the copy, pytest's folders and the cache; calls going at
               once may share it - each makes folders of its own there - but never the cache. Without it the tool
               takes ${TMPDIR:-/tmp}/bk-try-<process id> and REMOVES it when it ends
  DENTAL_CASE_PHASE2_CACHE   the cache of made scans and cases to use (default <BK_SCRATCH>/cache). A cache in use
               by another breakage run is refused. Fill it once by an unbroken run (--baseline with the tests that
               need the scans, or the package's suite) and give a COPY of it to every run that goes at the same time.
               With neither variable set the scans are made anew for this one call, under the breakage, and removed
               with the scratch folder: slow, and nothing is kept - the tool says so.
               An entry of a file the script lists in FRESH runs without it, as in the script itself.
  DENTAL_CASE_DEMO_CASE      <dir>/case made by packages/dental-case/scripts/make_demo_case.py: the entries of the
               page copy it instead of making a demo case for every browser test
  BK_TIMEOUT   seconds allowed to one entry's tests (default 3600)
  DENTAL_OS_REPO   the clone (default: the one the current folder lies in)
Exit 0 every entry tried was caught (or the baseline passed); 1 one was NOT CAUGHT or gave NO RESULT (or the baseline
failed); 2 wrong call, no such entry, no names at all, a stale entry, an --out of another tree or a cache in use;
3 the copy's tests would import code from outside the copy; 130 stopped by a signal.
The copy and pytest's folders are removed after each entry; a cache you named stays for the next call. To stop a run, signal
this tool (`kill -INT <its pid>` or `kill <its pid>`): it stops pytest and removes the copy; the working tree was
never touched.
"""
from __future__ import annotations

import atexit
import os
import pathlib
import re
import shutil
import signal
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True                # no __pycache__ beside the tools, inside the clone
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import bk_lib  # noqa: E402

HEAD = "# bk_try: the working tree "


def _stop(signum, frame):
    raise KeyboardInterrupt


def not_code(file: str, broken: str) -> str:
    """Why the broken file is no longer code ('' when it is, or when nothing here can tell)."""
    if file.endswith(".py"):
        try:
            compile(broken, file, "exec")
        except SyntaxError as exc:
            return f"the breakage is not valid Python (line {exc.lineno}: {exc.msg}) - its own syntax error is no catch"
    elif file.endswith(".js") and "/vendor/" not in file and shutil.which("node"):
        with tempfile.TemporaryDirectory() as d:
            probe = pathlib.Path(d) / "x.mjs"
            probe.write_text(broken, encoding="utf-8")
            if subprocess.run(["node", "--check", str(probe)], capture_output=True).returncode:
                return "the breakage is not a script node accepts - its own syntax error is no catch"
    return ""


def main(argv: list[str]) -> int:
    signal.signal(signal.SIGINT, _stop)       # also when the shell started this with `&` (SIGINT ignored there)
    signal.signal(signal.SIGTERM, _stop)
    own, targets = (argv[:argv.index("--")], argv[argv.index("--") + 1:]) if "--" in argv else (argv, [])
    quiet = "--quiet" in own
    baseline = "--baseline" in own
    own = [a for a in own if a not in ("--quiet", "--baseline")]
    names_file = out_file = None
    rest = []
    while own:
        a = own.pop(0)
        if a in ("--names", "--out") and own:
            names_file, out_file = (own.pop(0), out_file) if a == "--names" else (names_file, own.pop(0))
        else:
            rest.append(a)
    if not rest or (baseline and (len(rest) != 1 or not targets)) or (names_file and (len(rest) != 1 or not out_file)) \
            or (not baseline and not names_file and len(rest) != 2):
        print(__doc__)
        return 2
    repo = bk_lib.repo_root()
    py = bk_lib.venv_python(repo)
    listed, fresh = bk_lib.read_script(bk_lib.script_text(repo, rest[0]), repo)
    found = {e[0]: e for e in listed}
    if baseline:
        names = [None]
    elif names_file:
        names = [n for n in pathlib.Path(names_file).read_text(encoding="utf-8").splitlines() if n.strip()]
        if not names:
            print(f"{names_file} holds no name: nothing to try (no entry is new or changed? then say so, do not report a run)")
            return 2
    else:
        names = [rest[1]]
    missing = [n for n in names if n is not None and n not in found]
    if missing:
        print("no entry of that exact name:", *missing, sep="\n  ")
        return 2
    scratch = pathlib.Path(os.environ.get("BK_SCRATCH") or f"{os.environ.get('TMPDIR', '/tmp')}/bk-try-{os.getpid()}")
    if not scratch.is_absolute() or scratch.resolve() == repo or repo in scratch.resolve().parents:
        print(f"BK_SCRATCH must be an absolute folder outside the clone, not {scratch}")
        return 2
    if out_file and (pathlib.Path(out_file).resolve() == repo or repo in pathlib.Path(out_file).resolve().parents):
        print(f"--out must lie outside the clone (a file inside it changes the tree it reports on), not {out_file}")
        return 2
    copy, basetemp = scratch / f"tree-{os.getpid()}", scratch / f"pt-{os.getpid()}"
    cache = os.environ.get("DENTAL_CASE_PHASE2_CACHE") or str(scratch / "cache")
    if not os.environ.get("BK_SCRATCH"):
        atexit.register(shutil.rmtree, scratch, True)          # a scratch folder of this call's own goes with it
        if not os.environ.get("DENTAL_CASE_PHASE2_CACHE"):
            print("no cache given (DENTAL_CASE_PHASE2_CACHE, BK_SCRATCH): the scans this call needs are made anew, "
                  "under the breakage, and removed with it", flush=True)
    bk_lib.hold_cache(cache)
    limit = int(os.environ.get("BK_TIMEOUT") or 3600)
    done, stamp = {}, None                    # what --out already reports: name -> verdict
    if out_file and pathlib.Path(out_file).is_file():
        for line in pathlib.Path(out_file).read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith(HEAD):
                stamp = line[len(HEAD):].split()[0]
            m = re.match(r"(.*) \| (caught|NOT CAUGHT) \| ", line)
            if m:
                done[m.group(1)] = m.group(2)
        if done and stamp is None:
            print(f"{out_file} reports entries but does not say for which tree: take a new --out file")
            return 2
    other = (f"{out_file} was made for another state of the working tree ({{}}, now {{}}): the entries it reports were "
             "tried on other code - take a new --out file and try the list again")
    if out_file:
        _, now = bk_lib.copy_working_tree(repo, None)
        if stamp is None:
            stamp = now
            with open(out_file, "a", encoding="utf-8") as fh:
                fh.write(f"{HEAD}{now} {rest[0]}\n")
        elif stamp != now:
            print(other.format(stamp, now))
            return 2
    worst = 0
    for name in names:
        if name in done:
            continue
        _, mark = bk_lib.copy_working_tree(repo, copy)
        if out_file and stamp != mark:
            shutil.rmtree(copy, ignore_errors=True)
            print("the working tree changed while the list was being tried. " + other.format(stamp, mark))
            return 2
        file = found[name][1] if name is not None else None
        env = bk_lib.env_for(copy, repo, None if file in fresh else cache)
        where = bk_lib.imported_from(py, env, copy)
        if where.count(str(copy)) != 2:
            shutil.rmtree(copy, ignore_errors=True)
            print(f"the copy's tests would not run the copy's code: {where}")
            return 3
        tests = list(targets)
        reason = ""
        if name is not None:
            _, file, old, new, own_tests = found[name]
            path = bk_lib.target(copy, file)
            text = path.read_text(encoding="utf-8") if path.is_file() else ""
            if text.count(old) != 1:
                shutil.rmtree(copy, ignore_errors=True)
                print(f"{name} | STALE | its old text is found {text.count(old)} times in {file}")
                return 2
            broken = text.replace(old, new)
            reason = not_code(file, broken)
            path.write_text(broken, encoding="utf-8")
            tests = tests or list(own_tests)
        run = None
        if not reason:
            try:
                run = subprocess.run([py, "-m", "pytest", *tests, "-q", "-x", "-rs", "-p", "no:cacheprovider",
                                      f"--basetemp={basetemp}", "-o", "tmp_path_retention_policy=failed", "--tb=short"],
                                     cwd=copy, env=env, capture_output=True, text=True, timeout=limit)
            except subprocess.TimeoutExpired:
                reason = f"no result within {limit} s (BK_TIMEOUT)"
            except KeyboardInterrupt:
                shutil.rmtree(copy, ignore_errors=True)
                shutil.rmtree(basetemp, ignore_errors=True)
                print(f"stopped by a signal while trying: {name or 'baseline'} (not reported; the copy is removed)",
                      flush=True)
                return 130
        if run is None:
            verdict, last = ("NO RESULT" if "BK_TIMEOUT" in reason else "NOT CAUGHT"), reason
            worst = 1
        else:
            last = bk_lib.last_line(run.stdout, run.stderr)
            if name is None:
                ran = " passed" in last                 # pytest ends with 0 when every test was skipped, 5 when none
                verdict = "passes" if run.returncode == 0 and ran else "NOT RUN" if run.returncode in (0, 5) else "FAILS"
                worst = max(worst, 0 if verdict == "passes" else 1)
            else:
                caught = run.returncode != 0 and ("failed" in last or "error" in last)
                verdict = "caught" if caught else "NOT CAUGHT"
                worst = max(worst, 0 if caught else 1)
        if name is not None and verdict != "NO RESULT":
            done[name] = verdict
        lines = [f"{name or 'baseline'} | {verdict} | {last}"]
        if run is not None and not quiet:
            shown = [line for line in run.stdout.splitlines() if line.startswith(("FAILED ", "ERROR ", "SKIPPED "))][:3]
            shown += [line for line in run.stdout.splitlines() if line.startswith("E  ")][:4]
            lines += ["    " + line[:300] for line in shown]
        text_out = "\n".join(lines)
        print(text_out, flush=True)
        if out_file:
            with open(out_file, "a", encoding="utf-8") as fh:
                fh.write(text_out + "\n")
        shutil.rmtree(copy, ignore_errors=True)
        shutil.rmtree(basetemp, ignore_errors=True)
    if not baseline:                          # the status is of the whole list, the lines of earlier calls included
        missed = [n for n in names if done.get(n) != "caught"]
        if len(names) > 1 or out_file:
            print(f"{len(names) - len(missed)} of {len(names)} caught" + (f"; not caught or without a result: {len(missed)}" if missed else ""))
        return 1 if missed else 0
    return worst


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
