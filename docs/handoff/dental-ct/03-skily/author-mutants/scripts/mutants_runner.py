"""Author mutants of one gate round: each mutant is one exact change (its old text must occur exactly once) in a fresh
copy of the package, followed by the tests named with it; a mutant must make them fail. The control mutant (an
equivalent change, e.g. a reworded comment) must pass.

One JSON line per mutant in <out dir>/log.jsonl: "killed" - a named test failed; "SURVIVED" - every named test passed;
"rc=N" - the run itself failed (no tests collected, an error), which is neither.

Each pytest takes the shared lock itself:  python3 mutants_runner.py <out dir> [ids...]
Environment: PKG_DIR - the package in the stage's worktree (e.g. /home/claude/wt_s6/packages/dental-ct);
AUDIT_DIR - the scratch folder holding pytest.lock; VENV_PY - the repository's .venv python (default
/home/claude/dental_os/.venv/bin/python); CONFIG_ENV - the package's variable naming its configs folder (default
DENTALCT_CONFIG; empty for none).
Keep this script (with its list) and log.jsonl as the stage's evidence:
packages/<pkg>/docs/reviews/evidence/<date>-stage<N>/author-mutants-<round>.py and .jsonl"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

PKG = Path(os.environ["PKG_DIR"])
PY = os.environ.get("VENV_PY", "/home/claude/dental_os/.venv/bin/python")
LOCK = str(Path(os.environ["AUDIT_DIR"]) / "pytest.lock")
CONFIG_ENV = os.environ.get("CONFIG_ENV", "DENTALCT_CONFIG")

# (id, file relative to the package, old text - exactly once, new text, pytest arguments)
M = [
    # the control: an equivalent change that must pass
    ("K0", "src/<pkg_import>/<module>.py", "    # <a comment line of the changed function>",
     "    # <the same comment, reworded>", ["tests/test_<x>.py", "-k", "<name>"]),
    # one line per fix of the round, and for the old code the finding touches
    # ("A1", "src/<pkg_import>/<module>.py", "<old text>", "<new text>", ["tests/test_<x>.py", "-k", "<name>"]),
]

OUT = Path(sys.argv[1]).resolve()
ONLY = set(sys.argv[2:])
OUT.mkdir(parents=True, exist_ok=True)
log = OUT / "log.jsonl"
for mid, f, a, b, tests in M:
    if ONLY and mid not in ONLY:
        continue
    d = OUT / mid
    shutil.rmtree(d, ignore_errors=True)
    for sub in ("src", "tests", "configs", "scripts", "docs", "tools"):
        if (PKG / sub).exists():
            shutil.copytree(PKG / sub, d / sub, ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy(PKG / "pyproject.toml", d / "pyproject.toml")
    p = d / f
    s = p.read_text(encoding="utf-8")
    assert s.count(a) == 1, (mid, s.count(a))
    p.write_text(s.replace(a, b), encoding="utf-8")
    cmd = ["flock", LOCK, PY, "-m", "pytest", *tests, "-q", "-x", "-p", "no:cacheprovider", "-o", "addopts=", "-W",
           "ignore", "-m", "not slow", "--tb=line", f"--basetemp={d}/tmp"]           # the lock per pytest
    env = dict(os.environ, PYTHONPATH=str(d / "src"), MALLOC_ARENA_MAX="2")
    if CONFIG_ENV:
        env[CONFIG_ENV] = str(d / "configs")
    r = subprocess.run(cmd, cwd=d, env=env, capture_output=True, text=True)
    lines = r.stdout.strip().splitlines() or [""]
    failed = [x for x in lines if x.startswith("FAILED ")]
    res = "killed" if r.returncode == 1 else ("SURVIVED" if r.returncode == 0 else f"rc={r.returncode}")
    with open(log, "a") as fh:
        fh.write(json.dumps({"id": mid, "file": f, "tests": " ".join(tests), "result": res, "summary": lines[-1],
                             "failed": failed[:6]}, ensure_ascii=False) + "\n")
    print(mid, res, lines[-1], flush=True)
    shutil.rmtree(d)
