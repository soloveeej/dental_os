"""Mutants of the stage 6 fixes after its recheck (round 3: N1 ... N5 and the recheck's survivors R2, S3o1, S1o1 ...
S1o3, M3o1): each must fail the tests named with it; the control must pass.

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
BONE, TEETH, STRUCT = "src/dentalct/analysis/bone.py", "src/dentalct/analysis/teeth.py", "src/dentalct/analysis/structures.py"
PRED, FRAME, DENT = "src/dentalct/predict.py", "src/dentalct/analysis/frame.py", "src/dentalct/qa/dentition.py"
PLACES = "tests/test_audit_17_11_places.py"
NUMS = ["tests/test_numbers_registered.py"]
SCOPES = ["tests/test_numbers_registered.py", "-k", "scopes_its_recheck"]
M = [
    ("K0", BONE, "# walk from the contact towards the roots until bone", "# walk from the contact to the roots until bone",
     [PLACES, "-k", "do_not_touch or above_their_cej"]),
    # N1: the contact lies on the crowns, a measured gap is no contact
    ("N1a", BONE, '        floor = max((v for v in (t.get("_cej_t"), t.get("_crest_t")) if v is not None), default=0.0)\n',
     '        floor = t.get("_crest_t") or 0.0\n', [PLACES, "-k", "above_their_cej"]),
    ("N1b", BONE, '''        res["space_mm"] = round(gap, 1)
        set_na(res, "contact_to_crest_mm", "no_contact")
        set_verdict(res, "papilla_risk", P, ("black_triangle_risk_mm", "black_triangle_high_mm"), None)
        set_na(res, "papilla_risk", "dependency:contact_to_crest_mm")
        return res
''', '''        res["space_mm"] = round(gap, 1)
''', [PLACES, "-k", "do_not_touch"]),
    ("N1c", BONE, '''        set_na(res, "contact_to_crest_mm", "no_contact")
        set_verdict(res, "papilla_risk", P, ("black_triangle_risk_mm", "black_triangle_high_mm"), None)
        set_na(res, "papilla_risk", "dependency:contact_to_crest_mm")
''', '''        set_na(res, "contact_to_crest_mm", "no_contact")
        set_verdict(res, "papilla_risk", P, ("black_triangle_risk_mm", "black_triangle_high_mm"), None)
''', [PLACES, "-k", "do_not_touch"]),
    # N2(b): the recheck's survivors of the numbers rule, and the holes it named
    ("R2", "src/dentalct/postprocess.py", "    cut = island_cutoffs(P)\n", "    cut = {**island_cutoffs(P), L.MANDIBLE: 300}\n",
     NUMS),
    ("S3o1", "src/dentalct/analysis/status.py", '"voxels": float(v["voxels"]) * vox', '"voxels": 2 * vox', NUMS),
    ("Nneg", PRED, "        image = resample(image, sp_xyz, default_value=air)\n",
     "        image = resample(image, sp_xyz, default_value=-1000)\n", NUMS),
    ("Ndiv", PRED, 'max(1, patch0 // int(slabs["min_core_patch_divisor"])))', "max(1, patch0 // 2))", NUMS),
    # N2(a, d): the scopes and the grid's tolerance from the registry
    ("Sc1", FRAME, "    cand = [f for f in geo if L.jaw_of(f) == jaw and L.position(f) <= to]\n",
     "    cand = [f for f in geo if L.jaw_of(f) == jaw and L.position(f) <= 7]  # numeric: FDI position\n", SCOPES),
    ("Sc2", STRUCT, '''            present = {p: q * 10 + p for p in range(1, to + 1) if q * 10 + p in teeth}  # numeric: FDI code
            for p in range(1, to + 1):''', '''            present = {p: q * 10 + p for p in range(1, 8) if q * 10 + p in teeth}  # numeric: FDI code
            for p in range(1, 8):''', SCOPES),
    ("Sc3", DENT, '"germ": f in L.PERMANENT_FDI and L.position(f) <= germ_to',
     '"germ": f in L.PERMANENT_FDI and L.position(f) <= 7  # numeric: FDI position',
     ["tests/test_dentition.py", "-k", "germ_sign_s_scope"]),
    ("Rt", PRED, 'rtol=float(P["training_grid"]["inference_rtol"])', "rtol=0.01", NUMS),
    # N3: the recheck's survivors of the tie's place
    ("S1o1", TEETH, "    first = [k for k, o in zip(mesial, off) if o >= off.max() - half]\n",
     "    first = [k for k, o in zip(mesial, off) if o <= off.min() + half]\n", [PLACES, "-k", "buccal"]),
    ("S1o2", STRUCT, '    place = lowest_place(R[d_root == nearest], -np.array(t["axis"]), case.spacing_zyx, fr)\n',
     '    place = lowest_place(R[d_root == nearest], np.array(t["axis"]), case.spacing_zyx, fr)\n',
     [PLACES, "-k", "root_s_closest_point_is_the_apical"]),
    ("S1o3", TEETH, "    p = lowest_place(case.to_world(mids + off), -axis, case.spacing_zyx, fr)\n",
     "    p = lowest_place(case.to_world(mids + off), axis, case.spacing_zyx, fr)\n", [PLACES, "-k", "two_roots_closest"]),
    # N4: the resumed sessions' settings
    ("M3o1", "src/dentalct/nnunet/model.py",
     '''            **({"settings_on_resume": state["settings_on_resume"]} if state.get("settings_on_resume") else {})}''',
     "            }", ["tests/test_nnunet_axes.py", "-k", "resumed_session"]),
    ("M3o2", "src/dentalct/nnunet/trainers.py",
     '''            in_force = {k: v for k, v in changes[-1].items() if k != "from_epoch"} if changes else \\
                self.dentalct_state.get("settings")''',
     '''            in_force = self.dentalct_state.get("settings")''', ["tests/test_nnunet_axes.py", "-k", "resumed_session"]),
    # N5(c): the pending reason of canal removed, without numbers
    ("W1", PRED, '''        pending = (pp.get("components") or {}).get("params_pending")
        if pending:
            out["postprocess"]["components"] = {"params_pending": list(pending)}
''', "", ["tests/test_postprocess.py", "-k", "without_numbers"]),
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
