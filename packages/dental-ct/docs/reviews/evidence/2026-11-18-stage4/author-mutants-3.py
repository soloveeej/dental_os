"""Mutants of the stage-4 fixes after its recheck (F1, F2, F6) and the recheck's survivors on the new code (N03,
N4567, N0910): each must fail the tests named with it; the control must pass.

Run under the shared lock, one pytest at a time:  python3 run.py <out dir> [ids...]"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

PKG = Path("/home/claude/wt_s3/packages/dental-ct")
PY = "/home/claude/dental_os/.venv/bin/python"
T = "tests/test_audit_17_11_outputs.py"
MESH, PRED, PROV = "src/dentalct/mesh.py", "src/dentalct/predict.py", "src/dentalct/provenance.py"


def t(k):
    return [T, "-k", k]


FILL = t("whole_volume_s or own_bone or all_near_bone or outside_the_bone or no_tunnel")
M = [
    ("K0", MESH, "    objs = ndimage.find_objects(np.where(c, arr, 0))                 # one box per canal class present",
     "    objs = ndimage.find_objects(np.where(c, arr, 0))                 # a box per canal class present", FILL),
    # F1: the boxes
    ("F1a", MESH, "    box = _grown(ndimage.find_objects(c.astype(np.uint8))[0], (1, 1, 1), arr.shape)",
     "    box = _grown(ndimage.find_objects(c.astype(np.uint8))[0], (0, 0, 0), arr.shape)", FILL),
    ("F1b", MESH, "    pad = [int(np.ceil(2 * R / s)) + 2 for s in sp]", "    pad = [int(np.ceil(R / s)) + 2 for s in sp]",
     FILL),
    ("F1c", MESH, "    pad = [int(np.ceil(2 * R / s)) + 2 for s in sp]", "    pad = [1 for s in sp]", FILL),
    ("F1d", MESH, "        closed = ndimage.distance_transform_edt(dilated, sampling=sp) > R if not dilated.all() else dilated",
     "        closed = ndimage.distance_transform_edt(dilated, sampling=sp) > R", FILL),
    ("F1e", MESH, "    R = float(ndimage.distance_transform_edt(c[box], sampling=sp).max()) + float(sp.max())",
     "    R = float(ndimage.distance_transform_edt(c[box], sampling=sp).max())", FILL),
    # F2: the recheck's survivors
    ("N03", MESH, "        out[b] |= (arr[b] == v) & closed", "        out[b] |= closed", FILL),
    ("G5", MESH, "        out[b] |= (arr[b] == v) & closed", "        out[b] |= c[b] & closed", FILL),
    ("N4", MESH, "             L.MAXILLA: (L.NASOPALATINE_CANAL,)}", "             L.MAXILLA: ()}", FILL),
    ("N5", MESH, "                          L.INCISIVE_CANAL_RIGHT, L.LINGUAL_CANAL, L.MENTAL_FORAMEN),",
     "                          L.INCISIVE_CANAL_RIGHT, L.LINGUAL_CANAL),", FILL),
    ("N0910a", PRED, '    info.setdefault("validation", dict(PV.VALIDATION))', "    pass", t("withdrawal")),
    ("N0910b", PRED, '    info.setdefault("qa", {}).setdefault("checks_not_run", list(PV.QA_NOT_RUN))', "    pass",
     t("withdrawal")),
    # F6: a key of any type
    ("F6", PROV, "for k in sorted(set(val) - set(VALIDATION), key=repr)]", "for k in sorted(set(val) - set(VALIDATION))]",
     t("says_more")),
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
    cmd = [PY, "-m", "pytest", *tests, "-q", "-x", "-p", "no:cacheprovider", "-o", "addopts=", "-W", "ignore",
           "-m", "not slow", "--tb=line", f"--basetemp={d}/tmp"]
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
