"""Mutants of the stage 6 fixes after its second recheck, part 2: the author's survivor Nd2 (an integer threshold
behind a conditional expression in a comparison of the analysis - the analysis' own comparison rule did not read it)
and the operands of and / or, after both number rules read them; each must fail the tests named with it; the control
must pass.

Each pytest takes the shared lock itself:  python3 run.py <out dir> [ids...]"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

PKG = Path("/home/claude/wt_s6/packages/dental-ct")
PY = "/home/claude/dental_os/.venv/bin/python"
LOCK = "/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/pytest.lock"
BONE, STRUCT = "src/dentalct/analysis/bone.py", "src/dentalct/analysis/structures.py"
PLACES = "tests/test_audit_17_11_places.py"
NUMS = ["tests/test_numbers_registered.py"]
M = [
    ("K0b", STRUCT, "    # the crest: under the contact, or", "    # the crest - under the contact, or",
     NUMS + ["tests/test_v0_fixes.py::test_no_number_in_a_comparison"]),
    ("Nd2", STRUCT, 'if len(sa) < smp["tad_min_root_points"] or len(sb) < smp["tad_min_root_points"]:',
     'if len(sa) < (3 if smp else 0) or len(sb) < smp["tad_min_root_points"]:', NUMS + ["tests/test_v0_fixes.py::test_no_number_in_a_comparison"]),
    ("Nd3", STRUCT, 'if len(sa) < smp["tad_min_root_points"] or len(sb) < smp["tad_min_root_points"]:',
     'if len(sa) < (smp.get("fewest") or 3) or len(sb) < smp["tad_min_root_points"]:', NUMS + ["tests/test_v0_fixes.py::test_no_number_in_a_comparison"]),
    ("Nd4", "src/dentalct/postprocess.py", 'L.position(f) <= scope["to_position"]]',
     'L.position(f) <= (scope.get("to") or 7)]', NUMS),
    ("Nd5", STRUCT, '                set_limited(res, "suitability", "cej_not_found")\n',
     '                set_limited(res, "suitability", "cej_not_found")\n                n = smp.get("k") or 3\n', NUMS),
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
    env = dict(os.environ, PYTHONPATH=str(d / "src"), DENTALCT_CONFIG=str(d / "configs"), MALLOC_ARENA_MAX="2")
    r = subprocess.run(cmd, cwd=d, env=env, capture_output=True, text=True)
    lines = r.stdout.strip().splitlines() or [""]
    failed = [x for x in lines if x.startswith("FAILED ")]
    res = "killed" if r.returncode == 1 else ("SURVIVED" if r.returncode == 0 else f"rc={r.returncode}")
    with open(log, "a") as fh:
        fh.write(json.dumps({"id": mid, "file": f, "tests": " ".join(tests), "result": res, "summary": lines[-1],
                             "failed": failed[:6]}, ensure_ascii=False) + "\n")
    print(mid, res, lines[-1], flush=True)
    shutil.rmtree(d)
