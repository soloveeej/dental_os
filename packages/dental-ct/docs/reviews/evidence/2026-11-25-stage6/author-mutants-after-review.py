"""Mutants of the stage 6 fixes after its independent review (round 2): each must fail the tests named with it.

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
TORCH = "/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/runs/torch_pytest.sh"
BONE, TEETH, STRUCT = "src/dentalct/analysis/bone.py", "src/dentalct/analysis/teeth.py", "src/dentalct/analysis/structures.py"
PARAMS, TRACE = "src/dentalct/params.py", "scripts/traceability.py"
PLACES = ["tests/test_audit_17_11_places.py"]
LATE = ["tests/test_v0_fixes.py", "-k", "contact_in_bone_or_no_crest"]
NUMS = ["tests/test_numbers_registered.py"]
M = [
    ("K0", BONE, "# walk from the contact towards the roots until bone", "# walk from the contact to the roots until bone",
     PLACES),
    # B1: TAD depths need the crest
    ("B1a", STRUCT, '        if idd.get("contact_to_crest_mm") is None:\n', '        if False:\n', PLACES),
    ("B1b", STRUCT, '''            set_verdict(res, "suitability", P, ("tad_min_space_mm", "tad_borderline_mm", "tad_suitability_levels_mm"),
                        None)
''', "", PLACES),
    # S1: the place of a tie
    ("S1a", TEETH, "    row = np.asarray(pts, dtype=float)[h >= h.max() - half]\n",
     "    row = np.asarray(pts, dtype=float)\n", PLACES),
    ("S1b", TEETH, "    row = np.asarray(pts, dtype=float)[h >= h.max() - half]\n",
     "    row = np.asarray(pts, dtype=float)[h <= h.min() + half]\n", PLACES),
    ("S1c", TEETH, "    if fr is None or len(row) < 2:  # numeric: one point is its own place\n",
     "    if True:\n", PLACES),
    ("S1d", TEETH, "    mesial = [k for k in range(len(pieces)) if s[k] <= s.min() + half]\n",
     "    mesial = [k for k in range(len(pieces)) if s[k] >= s.max() - half]\n", PLACES),
    ("S1e", BONE, "    if others and case.sample_mask(others, p_contact[None])[0] >= case.inside:\n",
     "    if False:\n", PLACES),
    # M4: a walk through a root
    ("M4a", BONE, "    if len(hit) and hit[0] > 0 and not through_root:\n", "    if len(hit) and hit[0] > 0:\n", LATE),
    ("M4b", BONE, "    left = np.flatnonzero(~in_tooth[:first])", "    left = np.flatnonzero(~in_tooth)", LATE),
    ("M4c", BONE, "    through_root = not len(left) or bool(in_tooth[left[0]:first].any())",
     "    through_root = not len(left)", PLACES),
    ("M4d", BONE, "    in_tooth = case.sample_mask(case.teeth, pts) > case.inside",
     "    in_tooth = case.sample_mask(case.teeth, pts) >= case.inside", PLACES),
    # M3: the papilla's verdict record kept when not assessed
    ("M3d", BONE, '''        set_na(res, "contact_to_crest_mm", why)
        set_verdict(res, "papilla_risk", P, ("black_triangle_risk_mm", "black_triangle_high_mm"), None)
''', '''        set_na(res, "contact_to_crest_mm", why)
''', LATE),
    # S4: the floor of P2-09
    ("S4a", PARAMS, 'floor = round(max(float(r["floor_mm"]), float(r.get("device_phantom_mm") or 0.0)), 2)',
     'floor = round(float(r["floor_mm"]), 2)', ["tests/test_audit_17_11_verdicts.py"]),
    ("S4b", PARAMS, 'floor = round(max(float(r["floor_mm"]), float(r.get("device_phantom_mm") or 0.0)), 2)',
     'floor = max(float(r["floor_mm"]), float(r.get("device_phantom_mm") or 0.0))', ["tests/test_audit_17_11_verdicts.py"]),
    # M1: the installed configuration
    ("M1a", PARAMS, '    for c in (os.environ.get("DENTALCT_CONFIG"), SOURCE_TREE, installed_configs(), INSTALLED):',
     '    for c in (os.environ.get("DENTALCT_CONFIG"), SOURCE_TREE, INSTALLED):', ["tests/test_packaging.py"]),
    ("M1b", PARAMS, '    for c in (os.environ.get("DENTALCT_CONFIG"), SOURCE_TREE, installed_configs(), INSTALLED):',
     '    for c in (os.environ.get("DENTALCT_CONFIG"), installed_configs(), INSTALLED, SOURCE_TREE):',
     ["tests/test_packaging.py"]),
    # M2: traceability
    ("M2a", TRACE, '"hazard": re.compile(r"\\bH\\d{2}\\b")', '"hazard": re.compile(r"\\bH\\d{3}\\b")',
     ["tests/test_traceability.py", "-k", "tree_of_its_own"]),
    ("M2b", TRACE, '"state": "test" if in_test else "test_file" if t else "code" if s else "none"',
     '"state": "test" if t else "code" if s else "none"', ["tests/test_traceability.py", "-k", "tree_of_its_own"]),
    # M3: untested behaviour
    ("M3a", "src/dentalct/qa/orientation.py",
     '        vote = P.pending("orientation_enamel_vote") if basis.get("si") == "enamel" and flips["si"] is not False else []\n',
     "        vote = []\n", ["tests/test_orientation.py", "-k", "one_jaw"]),
    ("M3b", "src/dentalct/nnunet/trainers.py", '''            if self.dentalct_state.get("settings") != now:
                self.dentalct_state.setdefault("settings_on_resume", []).append(
                    {"from_epoch": int(self.current_epoch), **now})
''', '''            self.dentalct_state["settings"] = now
''', ["tests/test_nnunet_axes.py", "-k", "resumed"]),
    ("M3c", "src/dentalct/postprocess.py", '''            if v in CANAL_ISLAND_FIELD:''', '''            if False:''',
     ["tests/test_postprocess.py", "-k", "canal_island"]),
    # S3: numbers
    ("S3a", "src/dentalct/datasets.py", '// int(split["full_fov_val_one_in"])', "// 5", NUMS),
    ("S3b", "src/dentalct/preprocess.py", '    k = int(pad["corner_voxels"])                 # the square read in each corner of a slice\n',
     "    k = 3\n", NUMS),
    ("S3c", "src/dentalct/nnunet/trainers.py", "class nnUNetTrainer_DentalNoLR(nnUNetTrainer):\n    default_epochs = 1000\n",
     "class nnUNetTrainer_DentalNoLR(nnUNetTrainer):\n    default_epochs = 1000\n    patience = 30\n", NUMS),
    ("S3d", "src/dentalct/preprocess.py", '    return {"air": float(s["reference_air_hu"]), "soft": float(s["reference_soft_hu"])}',
     '    return {"air": -1000.0, "soft": float(s["reference_soft_hu"])}', NUMS),
    ("S3e", "src/dentalct/datasets.py", '                     or {**default_reference(P), "p995": None})',
     '                     or {"air": -1000.0, "soft": 0.0, "p995": None})', NUMS),
    ("S3f", "src/dentalct/anonymize.py", "                     for i in range(0, arr.shape[0], INT_CHECK_SLICES))",
     "                     for i in range(0, arr.shape[0], max(1, arr.shape[0] // 8)))", NUMS),
    ("S3g", "src/dentalct/cli.py", "    files = (x for x in p.rglob(\"*\") if x.is_file()) if p.is_dir() else iter([p])",
     "    files = [x for x in p.rglob(\"*\") if x.is_file()][:50] if p.is_dir() else [p]", NUMS),
    ("S3h", "src/dentalct/analysis/findings.py", '    if inner.sum() < rule["min_inner_voxels"] or shell.sum() < rule["min_shell_voxels"]:',
     "    if inner.sum() < 10 or shell.sum() < 30:", ["tests/test_v0_fixes.py", "-k", "integer or number"]),
    # S2: the mirror test of restorations and flags (it failed on its own comparisons until it was fixed: these show
    # it now tells a side error) - the reviewer's X3 and a pair's flag naming its first tooth as the pair
    ("S2a", "src/dentalct/analysis/findings.py", '"centroid": pts.mean(0).round(1).tolist(),',
     '"centroid": (pts.mean(0) + [0.5, 0.0, 0.0]).round(1).tolist(),', ["tests/test_metamorphic.py", "-k",
                                                                        "restorations"]),
    ("S2b", "src/dentalct/analysis/findings.py", '''"attention", a,
                              pair=p["pair"]))''', '''"attention", a,
                              pair=[a, a]))''', ["tests/test_metamorphic.py", "-k", "restorations"]),
    # M5: the slab test's second patch size (torch from the system Python)
    ("M5a", "src/dentalct/predict.py", None, None, ["TORCH", "tests/test_predict_slabs.py"]),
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
    if mid == "M5a":                       # the context capped at 2 slices: right for a patch of 8, wrong for 16
        a = "    margin = max(1, patch0 // int(slabs[\"context_patch_divisor\"]))"
        b = "    margin = min(2, max(1, patch0 // int(slabs[\"context_patch_divisor\"])))"
    assert s.count(a) == 1, (mid, s.count(a))
    p.write_text(s.replace(a, b), encoding="utf-8")
    if tests[0] == "TORCH":
        cmd = ["flock", LOCK, "bash", TORCH, str(d), *tests[1:], "-q", "-p", "no:cacheprovider", "-o", "addopts=", "-W",
               "ignore", "--tb=line", f"--basetemp={d}/tmp"]
        env = dict(os.environ, MALLOC_ARENA_MAX="2")
    else:
        cmd = ["flock", LOCK, PY, "-m", "pytest", *tests, "-q", "-x", "-p", "no:cacheprovider", "-o", "addopts=", "-W",
               "ignore", "-m", "not slow", "--tb=line", f"--basetemp={d}/tmp"]       # the lock per pytest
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
