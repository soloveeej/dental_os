"""Mutants of the stages 2-3 fixes after their fourth recheck (m-E, m-F, the empty folder of a refused run) and the
recheck's surviving mutants MA1, MA2, MA4, MB2, MN2, MJ3 on the new tests: each must fail the tests named with it; the
control must pass.  Each pytest takes the shared lock itself:  python3 run.py <out dir> [ids...]"""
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
MESH = "            d.resolve() for d in (out, Path(labels_path).parent, *((seg_dir,) if seg_dir else ()))))"
M = [
    ("K0", CLI, "    for folder in dict.fromkeys(folders):             # an intermediate map of a chain (fourth recheck, m-E)",
     "    for folder in dict.fromkeys(folders):             # an intermediate map of the chain (fourth recheck, m-E)",
     [T_MID]),
    # m-E: an intermediate map of a chain
    ("E1", CLI, "    for folder in dict.fromkeys(folders):             # an intermediate map of a chain (fourth recheck, m-E)",
     "    for folder in ():", [T_MID]),
    ("E2", CLI, '    if other and other == (found or {}).get("later"):', "    if False:", [T_MID]),
    ("E3", CLI, "                older = earlier[i + 1:]", "                older = earlier[i:]", [T_MID]),
    # m-F: what the console says of the meshes
    ("F1", CLI, '             + "meshes written anywhere else keep those numbers - write them again from the renumbered map with "',
     '             + "write them again from the renumbered map with "', [T_THREE]),
    # the recheck's survivors on the new tests
    ("MA1", CLI, MESH, "            d.resolve() for d in (out, Path(labels_path).parent)))", [T_THREE]),
    ("MA2", CLI, MESH, "            d.resolve() for d in (out, *((seg_dir,) if seg_dir else ()))))", [T_THREE]),
    ("MA4", CLI, MESH, "            d.resolve() for d in (Path(labels_path).parent, *((seg_dir,) if seg_dir else ()))))",
     [T_THREE]),
    ("MB2", CLI, "    if ren_map.is_file() and ren_map.resolve() != Path(labels_path).resolve() and not (",
     "    if False and ren_map.is_file() and ren_map.resolve() != Path(labels_path).resolve() and not (", [T_OTHER]),
    ("MN2", CLI, '    if scans and confirm and found and found["how"] != "journal":',
     '    if scans and confirm and found and found["how"] == "predict_record":', [T_M1]),
    ("MJ3", CLI, "    seg_dir = seg_json.parent if seg_json is not None else None          # predict's folder",
     "    seg_dir = None          # predict's folder", [T_COPY2]),
    # the empty folder of a refused run
    ("D1", CLI, "    seg_dir = seg_json.parent if seg_json is not None else None          # predict's folder",
     "    seg_dir = seg_json.parent if seg_json is not None else None          # predict's folder\n"
     "    out.mkdir(parents=True, exist_ok=True)", [T_REFUSED]),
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
