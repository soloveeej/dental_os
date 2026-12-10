"""Apply one mutant of mutants_stage2.py to a copy and show the test output's tail."""
import os, shutil, subprocess, sys, re
from pathlib import Path
src = Path(sys.argv[1]).read_text(encoding="utf-8")
ns = {}
exec(src.split("def run():")[0].replace("OUT = Path(sys.argv[1])", "OUT = None").replace("ONLY = set(sys.argv[2:])", "ONLY = set()"), ns)
mid, out = sys.argv[2], Path(sys.argv[3])
PKG = ns["PKG"]
for m in ns["M"]:
    if m[0] != mid:
        continue
    _, f, a, b, tests = m
    d = out / mid
    if d.exists():
        shutil.rmtree(d)
    d.mkdir(parents=True)
    for k in ("src", "configs", "tools", "tests", "docs", "scripts", "README.md", "pyproject.toml"):
        s = PKG / k
        (shutil.copytree(s, d / k, ignore=shutil.ignore_patterns("__pycache__", "*.egg-info")) if s.is_dir() else shutil.copy2(s, d / k))
    p = d / f
    t = p.read_text(encoding="utf-8")
    assert t.count(a) == 1
    p.write_text(t.replace(a, b), encoding="utf-8")
    env = dict(os.environ, PYTHONPATH=str(d / "src"), DENTALCT_CONFIG=str(d / "configs"))
    r = subprocess.run([ns["PY"], "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", "-o", "addopts=", "-W", "ignore",
                        *[str(d / t) for t in tests]], capture_output=True, text=True, cwd=d, env=env)
    print("rc", r.returncode)
    print(r.stdout[-2500:])
    print(r.stderr[-1500:])
    shutil.rmtree(d)
