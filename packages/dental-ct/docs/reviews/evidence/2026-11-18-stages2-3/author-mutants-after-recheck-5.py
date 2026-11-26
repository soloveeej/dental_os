"""Mutants of the stages 2-3 tests after their fifth recheck: its survivors ME1, ME2 and MF2 on the three-step chain
test: each must fail the tests named with it; the control must pass.  Each pytest takes the shared lock itself:  python3 run.py <out dir> [ids...]"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

PKG = Path("/home/claude/wt_s2/packages/dental-ct")
PY = "/home/claude/dental_os/.venv/bin/python"
LOCK = "/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/pytest.lock"
CLI = "src/dentalct/cli.py"
R = "tests/test_audit_17_11_recheck.py::"
T_MID = R + "test_an_intermediate_map_of_a_chain_is_a_renumbered_map"
T_THREE = R + "test_a_renumbering_removes_the_study_s_meshes_from_each_of_its_three_folders"
T_COPY2 = R + "test_a_copy_renumbered_elsewhere_keeps_the_renumbering_the_journal_in_predict_s_folder_holds"
T_REFUSED = R + "test_a_refused_analysis_leaves_no_new_folder"
T_OTHER = R + "test_a_renumbered_map_of_another_folder_renumbered_again_keeps_its_journal_s_renumbering"
T_M1 = R + "test_a_blocked_analysis_of_the_renumbered_map_records_none_and_its_journal_s_loss_is_said"
T3 = R + "test_each_intermediate_map_of_a_three_step_chain_carries_the_chain_up_to_it"
MESH = "            d.resolve() for d in (out, Path(labels_path).parent, *((seg_dir,) if seg_dir else ()))))"
M = [
    ("K0", CLI, "    for folder in dict.fromkeys(folders):             # an intermediate map of a chain (fourth recheck, m-E)",
     "    for folder in dict.fromkeys(folders):             # an intermediate map of the chain (fourth recheck, m-E)",
     [T3]),
    ("ME1", CLI, "        for i, e in enumerate(earlier):", "        for i, e in enumerate(earlier[:1]):", [T3]),
    ("ME2", CLI, "                older = earlier[i + 1:]", "                older = []", [T3]),
    ("MF2", CLI,
     """+ ("removed from meshes/ in this folder, in the analysed map's and in predict's; " if removed else "")""",
     """+ ("removed from meshes/ in this folder, in the analysed map's and in predict's; " if True else "")""", [T3]),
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
           "ignore", "-m", "not slow", "--tb=line", f"--basetemp={d}/tmp"]
    env = dict(os.environ, PYTHONPATH=f"{d / 'src'}:{d / 'tests'}", DENTALCT_CONFIG=str(d / "configs"),
               MALLOC_ARENA_MAX="2")
    r = subprocess.run(cmd, cwd=d, env=env, capture_output=True, text=True)
    lines = r.stdout.strip().splitlines() or [""]
    failed = [x for x in lines if x.startswith("FAILED ")]
    res = "killed" if r.returncode == 1 else ("SURVIVED" if r.returncode == 0 else f"rc={r.returncode}")
    with open(log, "a") as fh:
        fh.write(json.dumps({"id": mid, "file": f, "tests": " ".join(tests), "result": res, "summary": lines[-1],
                             "failed": failed[:6]}, ensure_ascii=False) + "\n")
    print(mid, res, lines[-1], flush=True)
    shutil.rmtree(d)
