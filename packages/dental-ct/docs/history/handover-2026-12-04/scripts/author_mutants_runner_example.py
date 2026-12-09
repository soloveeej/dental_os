"""Mutants of the stage 6 fixes after its second recheck (round 4: R-a, R-b and its survivor N1L, N-c, N-d and its
survivor S3o2, N-e, and the native-voxel mark found while fixing them): each must fail the tests named with it; the
control must pass.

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
    ("K0", BONE, "    # the walk leaves the crowns and runs through the gum to the septum;",
     "    # the walk leaves the crowns, runs through the gum to the septum;",
     [PLACES, "-k", "gap_apart or resolution_limit or estimated"]),
    # R-a: the crest of a pair a gap apart, for its TAD site
    ("Ra1", STRUCT, '        if crest_mm is None:\n            crest_mm = idd.get("_place_to_crest_mm")\n', "",
     [PLACES, "-k", "gap_apart"]),
    ("Ra2", BONE, '        if crest_mm is not None:\n            res["_place_to_crest_mm"] = crest_mm\n', "",
     [PLACES, "-k", "gap_apart"]),
    # R-b: the reviewer's survivor N1L - a gap at the limit counted as a contact again
    ("N1L", BONE, "    if gap is not None:\n        # a gap seen at this resolution",
     "    if gap is not None and gap > case.res.limit_mm:\n        # a gap seen at this resolution",
     [PLACES, "-k", "resolution_limit"]),
    # N-c: an estimated CEJ marks what is read from where the crowns are cut
    ("Nc1", BONE, "        if estimated:                       # the crowns cut at an estimated CEJ (second recheck, N-c)\n"
                  '            set_limited(res, "contact_to_crest_mm", "cej_not_found")\n', "",
     [PLACES, "-k", "estimated_cej_are_limited"]),
    ("Nc2", BONE, '        if estimated:\n            set_limited(res, "contact_gap_mm", "cej_not_found")\n', "",
     [PLACES, "-k", "estimated_cej_are_limited"]),
    ("Nc3", BONE, 'estimated = bool(a.get("_cej_estimated") or b.get("_cej_estimated"))',
     'estimated = bool(b.get("_cej_estimated"))', [PLACES, "-k", "estimated_cej"]),
    ("Nc4", BONE, '        if estimated and res["papilla_risk"] is not None:   # from that distance: limited alike\n'
                  '            set_limited(res, "papilla_risk", "cej_not_found")\n', "", [PLACES, "-k", "what_is_read"]),
    ("Nc5", STRUCT, '            if any(v is not None for v in res["inter_radicular_mm"].values()):\n'
                    '                set_limited(res, "inter_radicular_mm", "cej_not_found")\n', "",
     [PLACES, "-k", "what_is_read"]),
    ("Nc6", STRUCT, '            if res.get("suitability") is not None:\n'
                    '                set_limited(res, "suitability", "cej_not_found")\n', "", [PLACES, "-k", "what_is_read"]),
    ("Nc7", STRUCT, '        if ta.get("_cej_estimated") or tb.get("_cej_estimated"):',
     '        if tb.get("_cej_estimated"):', [PLACES, "-k", "what_is_read"]),
    # the native voxel's mark on the TAD levels (found while fixing the second recheck)
    ("Nv", STRUCT, '                set_limited(res, f"inter_radicular_mm.{key}", *level["limited"]["v"])\n',
     "                pass\n", [PLACES, "-k", "own_voxel_unknown"]),
    # N-d: the reviewer's survivor S3o2 (a number behind a conditional expression), and one in a comparison
    ("S3o2", "src/dentalct/analysis/status.py", '"voxels": float(v["voxels"]) * vox', '"voxels": (2 if vox else 0) * vox',
     NUMS),
    ("Nd2", STRUCT, 'if len(sa) < smp["tad_min_root_points"] or len(sb) < smp["tad_min_root_points"]:',
     'if len(sa) < (3 if smp else 0) or len(sb) < smp["tad_min_root_points"]:', NUMS),
    # N-e: a pair without its interdental record left out without a word again
    ("Ne", STRUCT, '        res = {"pair": [a, b], "inter_radicular_mm": {}}\n',
     '        if "contact_point" not in idd:\n            continue\n        res = {"pair": [a, b], "inter_radicular_mm": {}}\n',
     [PLACES, "-k", "without_its_pair"]),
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
