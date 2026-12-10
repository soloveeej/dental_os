"""Run a list of mutants: each mutant is ONE exact change in a fresh copy of the package, followed by the tests
named with it.  A mutant must make its tests fail.  The control mutant (an equivalent change, e.g. a reworded
comment) must pass - without it a run proves nothing.  The working tree is never changed: the copies live in
<out dir>/copies/<id> and are removed after each mutant's run.

    python3 mutants_runner.py <list.py> <out dir> [ids ...]

<list.py> defines  M = [(id, file relative to the package, old text, new text, [pytest arguments]), ...]
The old text must occur in the file exactly once.  A mutant whose id starts with "K0" is a CONTROL; a list may name
its controls itself: CONTROL = {"K0", ...}.  Example: references/mutants-example.py.

One JSON line per mutant in <out dir>/log.jsonl:
  "killed"   - a named test failed (good).  For a control: the copy lacks something, or the test fails without any
               mutant - no "killed" of this list means anything until that is repaired
  "SURVIVED" - every named test passed (for a control: as it must be; for any other: add a test or show that
               the change is equivalent, and write down why)
  "rc=N"     - the run itself broke (no tests collected, a collection error, 124 = the time limit): neither; the
               last lines of its output are in the log line; fix the list and run again
  "not applied (...)" - no such file, or the old text does not occur in it exactly once

Each pytest takes the shared lock itself, so the runner can be queued behind a test run.
The copy holds the package's own folders src, tests, configs, scripts, docs, tools (those that exist) and the files
at its top; the src of the sibling packages of the same tree follow it on PYTHONPATH.  A test that reads anything
else of the repository fails in every copy, the control's too - so run the control first.
log.jsonl is appended to: a second run into the same <out dir> adds its lines after the first one's.
Environment:
  PKG_DIR         the package directory in the tree under test, e.g. <tree>/packages/dental-ct (required)
  REPO, VENV_PY   the clone whose .venv is used, or the python itself (default: the clone this script lies in, else
                  /home/claude/dental_os)
  PYTEST_LOCK     the shared lock (default: pytest.lock in the venv's folder - the one files.sh takes)
  CONFIG_ENV      the package's variable naming its configs folder (default DENTALCT_CONFIG; empty for none)
  MARK            pytest -m (default "not slow")
  MUTANT_TIMEOUT  seconds for one mutant's pytest (default 1800)
Exit status: 0 every mutant asked for ran to "killed" or "SURVIVED" and every control survived (read the results:
a survivor that is not a control is a finding); 1 a mutant was not applied, a run broke or a control was killed -
repair the list or the copy and run again; 2 wrong arguments or environment, or an id that is not in the list.
Keep the list and log.jsonl as the stage's evidence:
packages/<pkg>/docs/reviews/evidence/<date>-<stage>/author-mutants-<round>.py and .jsonl
"""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

if len(sys.argv) < 3 or not os.environ.get("PKG_DIR"):
    print(__doc__)
    sys.exit(2)
if not Path(sys.argv[1]).is_file():
    print(f"no such list: {sys.argv[1]}")
    sys.exit(2)
sys.dont_write_bytecode = True          # the list is imported: leave no __pycache__ beside it
spec = importlib.util.spec_from_file_location("mutants_list", sys.argv[1])
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
M = mod.M
OUT = Path(sys.argv[2]).resolve()
ONLY = set(sys.argv[3:])

PKG = Path(os.environ["PKG_DIR"]).resolve()
if not (PKG / "pyproject.toml").is_file():
    print(f"PKG_DIR is not a package directory: {PKG}")
    sys.exit(2)
if OUT == PKG or PKG in OUT.parents:
    print(f"the out dir must lie outside the package (its copies would be copied into themselves): {OUT}")
    sys.exit(2)


def default_python() -> str:
    if os.environ.get("REPO"):
        return str(Path(os.environ["REPO"]) / ".venv/bin/python")
    for parent in Path(__file__).resolve().parents:
        if (parent / ".git").exists() and (parent / ".venv/bin/python").exists():
            return str(parent / ".venv/bin/python")
    return "/home/claude/dental_os/.venv/bin/python"


PY = str(Path(os.environ.get("VENV_PY") or default_python()).absolute())
if not Path(PY).exists():
    print(f"no Python at {PY}: set REPO or VENV_PY")
    sys.exit(2)
LOCK = str(Path(os.environ.get("PYTEST_LOCK") or Path(PY).parent.parent / "pytest.lock").absolute())
CONFIG_ENV = os.environ.get("CONFIG_ENV", "DENTALCT_CONFIG")
MARK = os.environ.get("MARK", "not slow")
TIMEOUT = os.environ.get("MUTANT_TIMEOUT", "1800")
SIBLINGS = [str(p) for p in sorted(PKG.parent.glob("*/src")) if p.parent != PKG and p.parent.name != "dental-photo"]

ids = [m[0] for m in M]
if len(set(ids)) != len(ids):
    print("two mutants of the list share an id")
    sys.exit(2)
unknown = sorted(ONLY - set(ids))
if unknown:
    print("not in the list:", ", ".join(unknown), "| the list has:", ", ".join(ids))
    sys.exit(2)
CONTROL = set(getattr(mod, "CONTROL", [i for i in ids if i.startswith("K0")]))
OUT.mkdir(parents=True, exist_ok=True)
try:
    Path(LOCK).touch()
except OSError:
    print(f"cannot write the lock {LOCK}: set PYTEST_LOCK to a file you can write")
    sys.exit(2)
log = OUT / "log.jsonl"
results = {}


def note(entry: dict) -> None:
    with open(log, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    results[entry["id"]] = entry["result"]


for mid, f, a, b, tests in M:
    if ONLY and mid not in ONLY:
        continue
    d = OUT / "copies" / mid                    # the runner's own folder: made here, removed after the mutant's run
    shutil.rmtree(d, ignore_errors=True)
    for sub in ("src", "tests", "configs", "scripts", "docs", "tools"):
        if (PKG / sub).exists():
            shutil.copytree(PKG / sub, d / sub, ignore=shutil.ignore_patterns("__pycache__"))
    for top in PKG.iterdir():                   # pyproject.toml, README.md and the other files at the package's top
        if top.is_file():
            shutil.copy(top, d / top.name)
    p = d / f
    count = p.read_text(encoding="utf-8").count(a) if p.is_file() else None
    if count != 1:
        why = "no such file" if count is None else f"{count} matches of the old text"
        print(mid, f"NOT APPLIED: {why} - {f}", flush=True)
        note({"id": mid, "file": f, "result": f"not applied ({why})"})
        shutil.rmtree(d)
        continue
    p.write_text(p.read_text(encoding="utf-8").replace(a, b), encoding="utf-8")
    cmd = ["flock", LOCK, "timeout", TIMEOUT, PY, "-m", "pytest", *tests, "-q", "-x", "-p", "no:cacheprovider", "-o",
           "addopts=", "-W", "ignore", "-m", MARK, "--tb=line", f"--basetemp={d}/tmp"]     # the lock per pytest
    env = dict(os.environ, PYTHONPATH=os.pathsep.join([str(d / "src"), *SIBLINGS]), MALLOC_ARENA_MAX="2")
    if CONFIG_ENV:
        env[CONFIG_ENV] = str(d / "configs")
    r = subprocess.run(cmd, cwd=d, env=env, capture_output=True, text=True)
    lines = r.stdout.strip().splitlines() or [""]
    failed = [x for x in lines if x.startswith("FAILED ")]
    res = "killed" if r.returncode == 1 else ("SURVIVED" if r.returncode == 0 else f"rc={r.returncode}")
    entry = {"id": mid, "file": f, "tests": " ".join(tests), "result": res, "summary": lines[-1], "failed": failed[:6]}
    if mid in CONTROL:
        entry["control"] = True
    if res.startswith("rc="):
        entry["tail"] = (r.stdout + r.stderr)[-800:]
    note(entry)
    tags = [tag for tag, on in (("(the time limit)", r.returncode == 124), ("(control)", mid in CONTROL)) if on]
    print(" ".join(part for part in (mid, res, lines[-1], *tags) if part), flush=True)
    shutil.rmtree(d)

broke = sorted(i for i, res in results.items() if res.startswith(("rc=", "not applied")))
dead_controls = sorted(i for i, res in results.items() if i in CONTROL and res != "SURVIVED")
survivors = sorted(i for i, res in results.items() if res == "SURVIVED" and i not in CONTROL)
print(f"run {len(results)}: killed {sum(res == 'killed' for res in results.values())}, "
      f"SURVIVED {sum(res == 'SURVIVED' for res in results.values())} "
      f"(controls {sum(1 for i in results if i in CONTROL and results[i] == 'SURVIVED')}), not applied or broke {len(broke)}")
if not CONTROL & set(results):
    print("note: no control mutant in this run (an id that starts with K0): without it a 'killed' may mean a broken copy")
if dead_controls:
    print("CONTROL DID NOT SURVIVE:", ", ".join(dead_controls), "- no 'killed' of this run proves anything")
if survivors:
    print("survived, not a control:", ", ".join(survivors), "- a test or a written reason why the change is equivalent")
if broke:
    print("not applied or broke:", ", ".join(broke), "- repair the list and run these again")
sys.exit(1 if broke or dead_controls else 0)
