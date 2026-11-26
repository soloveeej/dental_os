"""Reviewer's mutants for the delta check of stage 6 (tip 13bb9a4): exact replacements in a copy of
packages/dental-ct, then the named tests of the copy, each test target its own process under its own acquisition of
the shared lock; a target "torch:<test>" runs with torch from the system Python (runs/torch_pytest.sh).
Usage: rc2_mutants.py <out dir> [ids...]"""
import json, os, re, shutil, subprocess, sys
from pathlib import Path

SRC = Path("/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/review6/recheck3/trees/13bb9a4/packages/dental-ct")
A = "/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit"
LOCK = A + "/pytest.lock"
PY = "/home/claude/dental_os/.venv/bin/python"
TORCH = A + "/runs/torch_pytest.sh"
OUT = Path(sys.argv[1]).resolve()
NUM = ["tests/test_numbers_registered.py"]
V0N = ["tests/test_v0_fixes.py::test_no_unregistered_numbers_in_the_analysis_code",
       "tests/test_v0_fixes.py::test_no_unregistered_integer_argument_in_the_analysis_code"]
META = ["tests/test_metamorphic.py"]
PLACES = ["tests/test_audit_17_11_places.py"]
V0P = ["tests/test_v0_fixes.py::test_a_contact_in_bone_or_no_crest_below_it_is_not_assessed",
       "tests/test_v0_fixes.py::test_a_borrowed_occlusal_plane_limits_the_tooth",
       "tests/test_v0_fixes.py::test_no_zero_and_nothing_below_the_limit_in_the_outputs",
       "tests/test_v0_fixes.py::test_tad_distance_is_as_measured"]
M = {
 "N1L": ([("src/dentalct/analysis/bone.py", "    if gap is not None:\n        # a gap seen at this resolution",
           "    if gap is not None and gap > case.res.limit_mm:\n        # a gap seen at this resolution")], PLACES + V0P,
         "a gap at the resolution limit itself (one empty voxel) counted as a contact again"),
 "S3o2": ([("src/dentalct/analysis/status.py", 'cand = {"voxels": float(v["voxels"]) * vox,',
            'cand = {"voxels": (2 if vox else 0) * vox,')], NUM + V0N + ["tests/test_v0_fixes.py::test_no_number_in_a_comparison"],
          "the protective voxels behind a conditional expression"),
 "RA3": ([("src/dentalct/analysis/bone.py", "        if crest_mm is not None:\n            res[\"_place_to_crest_mm\"] = crest_mm",
           "        if len(hit):\n            res[\"_place_to_crest_mm\"] = round(float(r[hit[0]]), 1)")], PLACES + V0P,
         "the crest kept for a no-contact pair's TAD site taken without the walk's root guard (and from a place in bone)"),
 "K0": ([("src/dentalct/params.py", "# the copy a non-editable install puts next to the environment",
          "# the copy that a non-editable install puts next to the environment")], NUM, "control: a comment"),
}
ONLY = sys.argv[2:]
OUT.mkdir(parents=True, exist_ok=True)
log = OUT / "log.jsonl"
for mid in (ONLY or list(M)):
    reps, tests, why = M[mid]
    d = OUT / mid
    shutil.rmtree(d, ignore_errors=True)
    for sub in ("src", "tests", "configs", "docs", "tools", "scripts"):
        shutil.copytree(SRC / sub, d / sub, ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy(SRC / "pyproject.toml", d / "pyproject.toml")
    for f, a, b in reps:
        p = d / f
        s = p.read_text(encoding="utf-8")
        assert s.count(a) == 1, (mid, f, s.count(a))
        p.write_text(s.replace(a, b), encoding="utf-8")
    env = dict(os.environ, PYTHONPATH=str(d / "src"), DENTALCT_CONFIG=str(d / "configs"), MALLOC_ARENA_MAX="2")
    results = []
    for t in tests:
        torch = t.startswith("torch:")
        t = t.removeprefix("torch:")
        common = [t, "-q", "-p", "no:cacheprovider", "-o", "addopts=", "-W", "ignore", "-m", "not slow", "-p",
                  "no:logging", "--tb=line", f"--basetemp={d}/tmp"]
        cmd = ["flock", LOCK, "timeout", "1500", "nice", "-n", "10"] + \
            ([TORCH, str(d)] + common if torch else [PY, "-m", "pytest"] + common)
        r = subprocess.run(cmd, cwd=d, env=env, capture_output=True, text=True)
        lines = [l for l in r.stdout.strip().splitlines() if l.strip()]
        summ = next((l for l in reversed(lines) if re.search(r"\d+ (passed|failed|error|skipped)", l)),
                    "NO SUMMARY rc=%d" % r.returncode)
        fails = [l for l in lines if l.startswith(("FAILED", "ERROR")) or (".py:" in l and "Error" in l)][:4]
        results.append({"test": ("torch:" if torch else "") + t, "rc": r.returncode, "summary": summ,
                        "first_failures": fails, "head": lines[:1] if torch else []})
    killed = any(x["rc"] == 1 for x in results)
    broken = any(x["rc"] not in (0, 1, None) for x in results)
    res = "killed" if killed else ("ERROR" if broken else "survived")
    with open(log, "a") as fh:
        fh.write(json.dumps({"id": mid, "why": why, "result": res, "runs": results}, ensure_ascii=False) + "\n")
    print(mid, res, [x["summary"] for x in results], flush=True)
    shutil.rmtree(d)
