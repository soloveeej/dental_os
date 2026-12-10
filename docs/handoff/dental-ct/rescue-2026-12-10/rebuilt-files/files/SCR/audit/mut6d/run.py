"""Mutants of the two fixes the full runs of stage 6 found: each must fail its named tests (shared lock)."""
import json, os, shutil, subprocess, sys
from pathlib import Path
PKG = Path("/home/claude/wt_s6/packages/dental-ct")
OUT = Path(sys.argv[1]).resolve()
B = "src/dentalct/analysis/bone.py"
V = "tests/test_v0_fixes.py::test_a_contact_in_bone_or_no_crest_below_it_is_not_assessed"
Z = "tests/test_v0_fixes.py::test_no_zero_and_nothing_below_the_limit_in_the_outputs"
D = "tests/test_dentition.py::test_block_leaves_no_tooth_number_anywhere"
M = [("K0", B, "    # the contact lies in bone (no crest below it)", "    # the contact lies in the bone (no crest below it)", [V]),
     ("C1", B, "    if len(hit) and hit[0] > 0:", "    if len(hit):", [V, Z]),
     ("C2", B, 'set_na(res, "contact_to_crest_mm", "contact_in_bone" if len(hit) else "crest_not_found")',
      'set_na(res, "contact_to_crest_mm", "crest_not_found" if len(hit) else "contact_in_bone")', [V]),
     ("C3", B, '        set_na(res, "papilla_risk", "dependency:contact_to_crest_mm")\n', "", [V]),
     ("C4", B, '        set_na(res, "contact_to_crest_mm", "contact_in_bone" if len(hit) else "crest_not_found")\n'
              '        set_na(res, "papilla_risk", "dependency:contact_to_crest_mm")\n', "        pass\n", [V]),
     ("T1", "configs/thresholds.yaml", "    value: {plane_trim_mm: 2.0, scale_min: 0.85, scale_max: 1.2, scale_steps: 15, position_sd_mm: 2.5, large_volume_ratio: 1.45, small_volume_ratio: 0.6, volume_cost: 2.0}",
      "    value: {plane_trim_mm: 2.0, scale_min: 0.85, scale_max: 1.2, scale_steps: 15, position_sd_mm: 2.5, large_volume_ratio: 1.45, small_volume_ratio: 0.6, volume_cost: 2.0, molar_note: 0}",
      [D + "[mixed-None]"])]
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
    shutil.copy(PKG / "pyproject.toml", d / "pyproject.toml")
    p = d / f
    s = p.read_text(encoding="utf-8")
    assert s.count(a) == 1, mid
    p.write_text(s.replace(a, b), encoding="utf-8")
    env = dict(os.environ, PYTHONPATH=str(d / "src"), DENTALCT_CONFIG=str(d / "configs"), MALLOC_ARENA_MAX="2")
    r = subprocess.run(["flock", "/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/pytest.lock",
                        "/home/claude/dental_os/.venv/bin/python", "-m", "pytest", *tests, "-q", "-x", "-p",
                        "no:cacheprovider", "-o", "addopts=", "-W", "ignore", "--tb=line",
                        f"--basetemp={d}/tmp"], cwd=d, env=env, capture_output=True, text=True)
    last = (r.stdout.strip().splitlines() or [""])[-1]
    res = "killed" if r.returncode == 1 else ("SURVIVED" if r.returncode == 0 else f"rc={r.returncode}")
    with open(log, "a") as fh:
        fh.write(json.dumps({"id": mid, "result": res, "summary": last}) + "\n")
    print(mid, res, last, flush=True)
    shutil.rmtree(d)
