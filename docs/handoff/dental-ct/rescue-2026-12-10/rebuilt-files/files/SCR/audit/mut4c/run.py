"""Stage-4 author mutants that survived the gate (C1c, M1), run again with the tests written for them."""
import json, os, shutil, subprocess, sys
from pathlib import Path

PKG = Path("/home/claude/wt_s3/packages/dental-ct")
OUT = Path(sys.argv[1]).resolve()
PY = "/home/claude/dental_os/.venv/bin/python"
T = "tests/test_audit_17_11_outputs.py"
M = [("C1c", "src/dentalct/mesh.py", "    out = m.copy()\n    out[box] |= c[box] & closed", "    out = m.copy()\n    out[box] |= c[box]",
      [T + "::test_a_canal_outside_the_bone_adds_nothing_to_the_bone_s_mask"]),
     ("M1", "src/dentalct/predict.py", '        info["qa"] = {**(info.get("qa") or {}),\n', '        info["qa"] = {**({}),\n',
      [T + "::test_a_withdrawal_keeps_the_record_s_own_qa"])]
OUT.mkdir(parents=True, exist_ok=True)
log = OUT / "log.jsonl"
for mid, f, a, b, tests in M:
    d = OUT / mid
    shutil.rmtree(d, ignore_errors=True)
    for sub in ("src", "tests", "configs", "docs", "tools", "scripts"):
        if (PKG / sub).exists():
            shutil.copytree(PKG / sub, d / sub, ignore=shutil.ignore_patterns("__pycache__"))
    p = d / f
    s = p.read_text(encoding="utf-8")
    assert s.count(a) == 1, mid
    p.write_text(s.replace(a, b), encoding="utf-8")
    env = dict(os.environ, PYTHONPATH=str(d / "src"), DENTALCT_CONFIG=str(d / "configs"))
    r = subprocess.run([PY, "-m", "pytest", *tests, "-q", "-x", "-p", "no:cacheprovider", "-o", "addopts=", "-W",
                        "ignore", "--tb=line"], cwd=d, env=env, capture_output=True, text=True)
    last = (r.stdout.strip().splitlines() or [""])[-1]
    res = "killed" if r.returncode == 1 else ("SURVIVED" if r.returncode == 0 else f"rc={r.returncode}")
    with open(log, "a") as fh:
        fh.write(json.dumps({"id": mid, "result": res, "summary": last}) + "\n")
    print(mid, res, last)
    shutil.rmtree(d)
