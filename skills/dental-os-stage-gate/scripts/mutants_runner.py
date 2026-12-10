"""Run a list of mutants: each mutant is ONE exact change in a fresh copy of the package, followed by the tests
named with it.  A mutant must make its tests fail.  The control mutant (an equivalent change, e.g. a reworded
comment) must pass - without it a run proves nothing.  The working tree is never changed: the copies live in
<out dir>/copies/<id> and are removed after each mutant's run.

    python3 mutants_runner.py <list.py> <out dir> [ids ...]

<list.py> defines  M = [(id, file relative to the package, old text, new text, [pytest arguments]), ...]
The old text must occur in the file exactly once.  Example: references/mutants-example.py.

One JSON line per mutant in <out dir>/log.jsonl:
  "killed"   - a named test failed (good)
  "SURVIVED" - every named test passed (for the control: as it must be; for any other: add a test or show that
               the change is equivalent, and write down why)
  "rc=N"     - the run itself broke (no tests collected, a collection error): neither; fix the list and run again

Each pytest takes the shared lock itself, so the runner can be queued behind a test run.
The copy holds the package's own folders (src, tests, configs, scripts, docs, tools) and the files at its top; a
test that reads something else of the repository fails in every copy, the control's too - so run the control first:
if K0 does not survive, the copy lacks something and no "killed" of that list means anything.
log.jsonl is appended to: a second run into the same <out dir> adds its lines after the first one's.
Environment:
  PKG_DIR     the package directory in the tree under test, e.g. <tree>/packages/dental-ct (required)
  AUDIT_DIR   the session's working folder holding pytest.lock (required)
  VENV_PY     python of the repository's .venv (default: .venv of the clone this script lies in, else of
              /home/claude/dental_os)
  CONFIG_ENV  the package's variable naming its configs folder (default DENTALCT_CONFIG; empty for none)
  MARK        pytest -m (default "not slow")
Exit status: 0 the list was run (read the results); 2 wrong arguments or environment.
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

if len(sys.argv) < 3 or not os.environ.get("PKG_DIR") or not os.environ.get("AUDIT_DIR"):
    print(__doc__)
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


def default_python() -> str:
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / ".git").exists() and (parent / ".venv/bin/python").exists():
            return str(parent / ".venv/bin/python")
    return "/home/claude/dental_os/.venv/bin/python"


PY = os.environ.get("VENV_PY") or default_python()
if not Path(PY).exists():
    print(f"no Python at {PY}: set VENV_PY")
    sys.exit(2)
AUDIT = Path(os.environ["AUDIT_DIR"]).resolve()
AUDIT.mkdir(parents=True, exist_ok=True)
LOCK = str(AUDIT / "pytest.lock")
CONFIG_ENV = os.environ.get("CONFIG_ENV", "DENTALCT_CONFIG")
MARK = os.environ.get("MARK", "not slow")

ids = [m[0] for m in M]
assert len(set(ids)) == len(ids), "two mutants share an id"
OUT.mkdir(parents=True, exist_ok=True)
Path(LOCK).touch()
log = OUT / "log.jsonl"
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
    s = p.read_text(encoding="utf-8")
    if s.count(a) != 1:
        print(mid, f"NOT APPLIED: the old text occurs {s.count(a)} times in {f}", flush=True)
        with open(log, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"id": mid, "file": f, "result": f"not applied ({s.count(a)} matches)"}) + "\n")
        shutil.rmtree(d)
        continue
    p.write_text(s.replace(a, b), encoding="utf-8")
    cmd = ["flock", LOCK, PY, "-m", "pytest", *tests, "-q", "-x", "-p", "no:cacheprovider", "-o", "addopts=", "-W",
           "ignore", "-m", MARK, "--tb=line", f"--basetemp={d}/tmp"]            # the lock per pytest
    env = dict(os.environ, PYTHONPATH=str(d / "src"), MALLOC_ARENA_MAX="2")
    if CONFIG_ENV:
        env[CONFIG_ENV] = str(d / "configs")
    r = subprocess.run(cmd, cwd=d, env=env, capture_output=True, text=True)
    lines = r.stdout.strip().splitlines() or [""]
    failed = [x for x in lines if x.startswith("FAILED ")]
    res = "killed" if r.returncode == 1 else ("SURVIVED" if r.returncode == 0 else f"rc={r.returncode}")
    with open(log, "a", encoding="utf-8") as fh:
        fh.write(json.dumps({"id": mid, "file": f, "tests": " ".join(tests), "result": res, "summary": lines[-1],
                             "failed": failed[:6]}, ensure_ascii=False) + "\n")
    print(mid, res, lines[-1], flush=True)
    shutil.rmtree(d)
