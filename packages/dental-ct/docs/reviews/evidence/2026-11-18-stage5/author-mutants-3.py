"""Mutants of the self-test fix (the slow dry run's finding): each must fail tests/test_pod_script.py."""
import json, os, shutil, subprocess, sys
from pathlib import Path
PKG = Path("/home/claude/wt_s5/packages/dental-ct")
OUT = Path(sys.argv[1]).resolve()
F = "scripts/runpod_ct.sh"
M = [("K0", "# only - the package's addopts carry another", "# only - the package's addopts carry one more"),
     ("Q1", '"$PY" -m pytest -q -o addopts= -m "not slow"', '"$PY" -m pytest -q -m "not slow"'),
     ("Q2", '    if [ -z "$selftest" ]; then\n      echo "[selftest] pytest не надрукував підсумку - перевірте $RUN/selftest.txt"; false\n    fi\n', ""),
     ("Q3", '| tail -n 1 || true)"', '| tail -n 1)"')]
OUT.mkdir(parents=True, exist_ok=True)
log = OUT / "log.jsonl"
for mid, a, b in M:
    d = OUT / mid
    shutil.rmtree(d, ignore_errors=True)
    for sub in ("src", "tests", "configs", "scripts", "docs", "tools"):
        if (PKG / sub).exists():
            shutil.copytree(PKG / sub, d / sub, ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy(PKG / "pyproject.toml", d / "pyproject.toml")
    p = d / F
    s = p.read_text(encoding="utf-8")
    assert s.count(a) == 1, mid
    p.write_text(s.replace(a, b), encoding="utf-8")
    env = dict(os.environ, PYTHONPATH=str(d / "src"), DENTALCT_CONFIG=str(d / "configs"), MALLOC_ARENA_MAX="2")
    r = subprocess.run(["/home/claude/dental_os/.venv/bin/python", "-m", "pytest", "tests/test_pod_script.py", "-q",
                        "-x", "-p", "no:cacheprovider", "-o", "addopts=", "-W", "ignore", "--tb=line"],
                       cwd=d, env=env, capture_output=True, text=True)
    last = (r.stdout.strip().splitlines() or [""])[-1]
    res = "killed" if r.returncode == 1 else ("SURVIVED" if r.returncode == 0 else f"rc={r.returncode}")
    with open(log, "a") as fh:
        fh.write(json.dumps({"id": mid, "result": res, "summary": last}) + "\n")
    print(mid, res, last, flush=True)
    shutil.rmtree(d)
