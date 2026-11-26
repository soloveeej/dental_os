"""Mutants of the stage 5 fixes after its second recheck (round 3): each must fail the tests named with it.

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
    # control: a comment only - expected to survive
    ("K0", SH, "# a Python that is not there stops every command here", "# a missing Python stops every command here", POD),
    # finding 1: the caller's pytest options, the self-test's temporary folder
    ("A1", SH, "-u DENTALCT_LICENCES_MD -u PYTEST_ADDOPTS \\", "-u DENTALCT_LICENCES_MD \\", POD),
    ("A2", SH, '-p no:cacheprovider --basetemp="$st_tmp" "$CODE/tests"', '-p no:cacheprovider "$CODE/tests"', POD),
    ("A3", SH, '    rm -rf -- "$st_tmp"\n', "", POD),
    # finding 2: selftest.txt in the archive for the chat
    ("A4", SH, "run.log import_report.txt selftest.txt metrics ditto", "run.log import_report.txt metrics ditto", POD),
    # finding 6: a Python that is not there
    ("A5", SH, '[ -f "$PY" ] && [ -x "$PY" ] || { echo "PYTHON=$PY: такого виконуваного файлу немає"; exit 2; }\n', "",
     POD),
    ("A6", SH, '[ -f "$PY" ] && [ -x "$PY" ] ||', '[ -x "$PY" ] ||', POD),
    # finding 11: a failed step 8 leaves no archives without checksums
    ("A7", SH, 'if [ -n "$f" ] && [ -f "$f" ]; then rm -f -- "$f";', 'if [ -n "$f" ] && [ -f "$f" ]; then :;', POD),
    ("A8", SH, '  if [ "$now" = 8 ]; then', '  if [ "$now" = 7 ]; then', POD),
    # finding 4 (R1f): start shows the log of a run that ended at once
    ("A9", SH, 'echo "Запуск уже завершився. Останні рядки журналу:"; tail -n 20 "$LOG" 2>/dev/null || true',
     'echo "Запуск уже завершився."', POD),
    # finding 3: the dry run's last checks, both branches, without the dry run
    ("B1", PRED, "        colours = [v for v in colours if not L.numbered_values([v]) and not (unsided and L.sided_values([v]))]\n",
     "        colours = [v for v in colours if not (unsided and L.sided_values([v]))]\n", SMOKE),
    ("B2", PRED, 'res.info["mask_variant"] = "unnumbered_unsided" if unsided else "unnumbered" if blocked else "fdi"',
     'res.info["mask_variant"] = "unnumbered" if blocked else "fdi"', SMOKE),
    ("B3", PRED, "        lbl = _unnumbered_image(lbl, unsided)\n", "        lbl = _unnumbered_image(lbl, False)\n", SMOKE),
    ("B4", PRED, "    colours = [int(v) for v in model.index_to_value if v]\n",
     "    colours = [int(v) for v in model.index_to_value if v and not L.is_pulp(int(v))]\n", SMOKE),
    ("B5", PRED, "    blocked = DQ.blocked(dent) or unsided\n", "    blocked = DQ.blocked(dent)\n", SMOKE),
    # finding 9: values outside int16 clipped in every type
    ("C1", DS, "        a = np.clip(np.nan_to_num(np.round(a), copy=False, nan=0.0), _INT16.min, _INT16.max)\n",
     "        a = np.nan_to_num(np.round(a), copy=False, nan=0.0)\n", HASH),
    ("C2", DS, "        a = np.minimum(a, _INT16.max)\n", "        a = a\n", HASH),
    ("C3", DS, "        a = np.clip(a, _INT16.min, _INT16.max)\n", "        a = a\n", HASH),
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
