"""Mutants of the stage 5 fixes after its third recheck (round 4: its nits) and the recheck's two survivors on the
new code: each must fail the tests named with it; the control must pass.

Run under the shared lock, one pytest at a time:  python3 run.py <out dir> [ids...]"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

PKG = Path("/home/claude/wt_s5/packages/dental-ct")
PY = "/home/claude/dental_os/.venv/bin/python"
SH, PRED, DS = "scripts/runpod_ct.sh", "src/dentalct/predict.py", "src/dentalct/datasets.py"
POD = ["tests/test_pod_script.py"]
SMOKE = ["tests/test_nnunet_smoke.py", "-m", "not slow"]
HASH = ["tests/test_datasets.py", "-k", "voxel_hash"]
M = [
    ("K0", SH, "# the training logs, if any: without", "# the training logs, when there are any: without", POD),
    # nit 1: no plugin reaches the self-test
    ("P1", SH, "        -u PYTEST_PLUGINS PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 \\\n",
     "        PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 \\\n", POD),
    ("P2", SH, "        -u PYTEST_PLUGINS PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 \\\n", "        -u PYTEST_PLUGINS \\\n", POD),
    # nit 2: the listing of the training logs inside its substitution
    ("P3", SH, '$(cd "$RUN" && { ls training_log_*.txt 2>/dev/null || true; })',
     '$(cd "$RUN" && ls training_log_*.txt 2>/dev/null)', POD),
    # nit 3: the recheck's survivors S2 and S5
    ("S2", SH, '[ -f "$PY" ] && [ -x "$PY" ] ||', '[ -f "$PY" ] ||', POD),
    ("S5", SH, '    for f in "${model_zip:-}" "${res:-}" "${stamp:+$WS/SHA256SUMS_${TAG}_$stamp.txt}"; do',
     '    for f in "${model_zip:-}" "${res:-}"; do', POD),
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
    env = dict(os.environ, PYTHONPATH=str(d / "src"), DENTALCT_CONFIG=str(d / "configs"), MALLOC_ARENA_MAX="2")
    r = subprocess.run([PY, "-m", "pytest", *tests, "-q", "-p", "no:cacheprovider", "-o", "addopts=", "-W", "ignore",
                        "--tb=line", f"--basetemp={d}/tmp"], cwd=d, env=env, capture_output=True, text=True)
    lines = r.stdout.strip().splitlines() or [""]
    failed = [x for x in lines if x.startswith("FAILED ")]
    res = "killed" if r.returncode == 1 else ("SURVIVED" if r.returncode == 0 else f"rc={r.returncode}")
    with open(log, "a") as fh:
        fh.write(json.dumps({"id": mid, "file": f, "tests": " ".join(tests), "result": res, "summary": lines[-1],
                             "failed": failed[:6]}, ensure_ascii=False) + "\n")
    print(mid, res, lines[-1], flush=True)
    shutil.rmtree(d)
