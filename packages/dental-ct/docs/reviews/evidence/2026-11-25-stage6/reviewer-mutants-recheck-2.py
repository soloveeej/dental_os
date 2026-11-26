"""Reviewer's mutants for the second recheck of stage 6 (tip 74e0cdd): exact replacements in a copy of
packages/dental-ct, then the named tests of the copy, each test target its own process under its own acquisition of
the shared lock; a target "torch:<test>" runs with torch from the system Python (runs/torch_pytest.sh).
Usage: rc2_mutants.py <out dir> [ids...]"""
import json, os, re, shutil, subprocess, sys
from pathlib import Path

SRC = Path("/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/review6/recheck2/trees/74e0cdd/packages/dental-ct")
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
 # ---- the first recheck's survivors, on the new code
 "R2": ([("src/dentalct/postprocess.py", "    cut = island_cutoffs(P)\n", "    cut = {**island_cutoffs(P), L.MANDIBLE: 300}\n")],
        NUM, "an integer cut-off in a dict literal inside a function"),
 "S3o1": ([("src/dentalct/analysis/status.py", 'cand = {"voxels": float(v["voxels"]) * vox,', 'cand = {"voxels": 2 * vox,')],
          NUM + V0N, "the protective resolution_limit_mm.voxels (2) bypassed by the literal 2"),
 "S1o1": ([("src/dentalct/analysis/teeth.py", "    first = [k for k, o in zip(mesial, off) if o >= off.max() - half]",
            "    first = [k for k, o in zip(mesial, off) if o <= off.min() + half]")], PLACES,
          "of pieces alike in arc position, the lingual one instead of the buccal one"),
 "S1o2": ([("src/dentalct/analysis/structures.py",
            "place = lowest_place(R[d_root == nearest], -np.array(t[\"axis\"]), case.spacing_zyx, fr)",
            "place = lowest_place(R[d_root == nearest], np.array(t[\"axis\"]), case.spacing_zyx, fr)")], PLACES,
          "a root's closest point: the coronal end"),
 "S1o3": ([("src/dentalct/analysis/teeth.py", "    p = lowest_place(case.to_world(mids + off), -axis, case.spacing_zyx, fr)",
            "    p = lowest_place(case.to_world(mids + off), axis, case.spacing_zyx, fr)")], PLACES,
          "root proximity's place: the coronal end"),
 "M3o1": ([("src/dentalct/nnunet/model.py",
            '**({"settings_on_resume": state["settings_on_resume"]} if state.get("settings_on_resume") else {})}',
            '**({})}')], ["tests/test_nnunet_axes.py"],
          "model.json's training record without the resumed sessions' settings (the record function)"),
 "M3o1b": ([("src/dentalct/nnunet/model.py",
             'meta.setdefault("training", {})[f] = training_record(json.loads(state.read_text(encoding="utf-8")))',
             'meta.setdefault("training", {})[f] = {}')], ["tests/test_nnunet_axes.py", "torch:tests/test_nnunet_axes.py"],
           "export_model no longer writes the record into model.json (venv and torch)"),
 # ---- own mutants of the round-2 fixes
 "N1L": ([("src/dentalct/analysis/bone.py", "    if gap is not None:\n        # the crowns do not touch",
           "    if gap is not None and gap > case.res.limit_mm:\n        # the crowns do not touch")], PLACES + V0P,
         "a gap at the resolution limit itself (one empty voxel) counted as a contact again"),
 "S3o2": ([("src/dentalct/analysis/status.py", 'cand = {"voxels": float(v["voxels"]) * vox,',
            'cand = {"voxels": (2 if vox else 0) * vox,')], NUM + V0N,
          "the protective voxels behind a conditional expression"),
 "W2": ([("src/dentalct/predict.py", 'out["postprocess"]["components"] = {"params_pending": list(pending)}',
          'out["postprocess"]["components"] = dict(pp.get("components") or {})')],
        ["tests/test_postprocess.py::test_the_record_without_numbers_keeps_the_pending_reason_of_canal_removed"],
        "under rule 3.6 the whole components record kept - tooth numbers with it"),
 "N4o1": ([("src/dentalct/nnunet/trainers.py", "for k, v in changes[-1].items() if k != \"from_epoch\"}",
            "for k, v in changes[0].items() if k != \"from_epoch\"}")], ["tests/test_nnunet_axes.py"],
          "the settings in force taken from the first change instead of the last"),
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
