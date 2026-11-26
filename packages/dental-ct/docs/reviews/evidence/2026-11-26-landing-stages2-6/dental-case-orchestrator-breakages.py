"""Two breakages of the orchestrator's phantom verdict after dental-ct's stages 2-6 outputs, each in a copy of
packages/dental-case (src, tests) of the landing tree; the named tests of the copy must fail.
usage: breakages.py <out dir>"""
import json, os, shutil, subprocess, sys
from pathlib import Path
WT = Path("/home/claude/wt_land")
LOCK = "/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/pytest.lock"
OUT = Path(sys.argv[1]); OUT.mkdir(parents=True, exist_ok=True)
T = "tests/test_orchestrate.py"
M = [
    ("O0 control", '    orientation check trusted left-right by the record), and it ran the study as a phantom.',
     '    orientation check trusted left-right by the record) and it ran the study as a phantom.',
     [f"{T}::test_only_dental_ct_s_analysis_gives_its_phantom_verdict",
      f"{T}::test_with_another_phantoms_record_dental_ct_runs_but_nothing_enters_the_case"]),
    ("O1 a text orientation read as a record again", "    if not isinstance(ori, dict):\n        return False\n", "",
     [f"{T}::test_only_dental_ct_s_analysis_gives_its_phantom_verdict"]),
    ("O2 the planner files' qa taken for the verdict", "    if not isinstance(ori, dict):\n        return False\n",
     "    if not isinstance(ori, dict):\n        return doc.get(\"study_kind\") == \"phantom\"\n",
     [f"{T}::test_only_dental_ct_s_analysis_gives_its_phantom_verdict"]),
]
pp = [str(p) for p in sorted((WT / "packages").glob("*/src")) if "dental-photo" not in str(p) and "dental-case" not in str(p)]
for name, old, new, tests in M:
    d = OUT / name.split()[0]
    shutil.rmtree(d, ignore_errors=True)
    for sub in ("src", "tests"):
        shutil.copytree(WT / "packages/dental-case" / sub, d / sub, ignore=shutil.ignore_patterns("__pycache__"))
    for extra in ("pyproject.toml",):
        shutil.copy(WT / "packages/dental-case" / extra, d / extra)
    p = d / "src/dentalcase/orchestrate.py"
    s = p.read_text(encoding="utf-8"); assert s.count(old) == 1, name
    p.write_text(s.replace(old, new), encoding="utf-8")
    env = dict(os.environ, PYTHONPATH=":".join([str(d / "src")] + pp), MALLOC_ARENA_MAX="2",
               DENTALCT_CONFIG=str(WT / "packages/dental-ct/configs"))
    r = subprocess.run(["flock", LOCK, "/home/claude/dental_os/.venv/bin/python", "-m", "pytest", *tests, "-q", "-x",
                        "-p", "no:cacheprovider", "-o", "addopts=", "-W", "ignore", "--tb=line"], cwd=d, env=env,
                       capture_output=True, text=True)
    last = (r.stdout.strip().splitlines() or [""])[-1]
    res = "caught" if r.returncode == 1 else ("not caught" if r.returncode == 0 else f"rc={r.returncode}")
    print(name, "|", res, "|", last, flush=True)
    with open(OUT / "log.jsonl", "a") as fh:
        fh.write(json.dumps({"id": name, "result": res, "summary": last}) + "\n")
    shutil.rmtree(d)
