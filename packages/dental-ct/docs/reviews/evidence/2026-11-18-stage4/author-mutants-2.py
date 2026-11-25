"""Stage-4 author mutants that survived the gate (C1c, M1, M4c, M5b; M5c new), run again with the tests written for them."""
import json, os, shutil, subprocess, sys
from pathlib import Path

PKG = Path("/home/claude/wt_s3/packages/dental-ct")
OUT = Path(sys.argv[1]).resolve()
PY = "/home/claude/dental_os/.venv/bin/python"
T = "tests/test_audit_17_11_outputs.py"
M = [("C1c", "src/dentalct/mesh.py", "    out = m.copy()\n    out[box] |= c[box] & closed", "    out = m.copy()\n    out[box] |= c[box]",
      [T + "::test_a_canal_outside_the_bone_adds_nothing_to_the_bone_s_mask"]),
     ("M1", "src/dentalct/predict.py", '        info["qa"] = {**(info.get("qa") or {}),\n', '        info["qa"] = {**({}),\n',
      [T + "::test_a_withdrawal_keeps_the_record_s_own_qa"]),
     ("M4c", "src/dentalct/provenance.py",
      '    if val is not None and not isinstance(val, dict):\n        val = {}\n        missing.append("validation (not an object)")\n',
      "", [T + "::test_an_export_that_says_more_than_v0_has_is_refused"]),
     ("M5b", "src/dentalct/mesh.py", "        if not folder.is_symlink() and not old.is_symlink() and old.is_file()",
      "        if not old.is_symlink() and old.is_file()",
      [T + "::test_an_earlier_canal_surface_goes_only_from_the_folder_itself_and_never_as_a_link"]),
     ("M5c", "src/dentalct/mesh.py", "        if not folder.is_symlink() and not old.is_symlink() and old.is_file()",
      "        if not folder.is_symlink() and old.is_file()",
      [T + "::test_an_earlier_canal_surface_goes_only_from_the_folder_itself_and_never_as_a_link"])]
ONLY = set(sys.argv[2:])
OUT.mkdir(parents=True, exist_ok=True)
log = OUT / "log.jsonl"
for mid, f, a, b, tests in M:
    if ONLY and mid not in ONLY:
        continue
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
    r = subprocess.run(["flock", "/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/pytest.lock",
                        PY, "-m", "pytest", *tests, "-q", "-x", "-p", "no:cacheprovider", "-o", "addopts=", "-W",
                        "ignore", "--tb=line"], cwd=d, env=env, capture_output=True, text=True)
    last = (r.stdout.strip().splitlines() or [""])[-1]
    res = "killed" if r.returncode == 1 else ("SURVIVED" if r.returncode == 0 else f"rc={r.returncode}")
    with open(log, "a") as fh:
        fh.write(json.dumps({"id": mid, "result": res, "summary": last}) + "\n")
    print(mid, res, last)
    shutil.rmtree(d)
