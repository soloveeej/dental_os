"""The independent reviewer's surviving mutants of stages 2-3 (review2/mut/mutants.py) re-run by the author on the
fixed branch (wt_s2), each with its own tests and the new tests of its area.  Mutants whose anchor the fixes removed
are not run (listed in the record).  One change per copy of the package, the shared lock, OUT absolute."""
import json, os, runpy, shutil, subprocess, sys
from pathlib import Path

PKG = Path("/home/claude/wt_s2/packages/dental-ct")
REV = Path("/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/review2/mut/mutants.py")
OUT = Path(sys.argv[1]).resolve()
ONLY = set(sys.argv[2:])
LOCK = "/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/pytest.lock"
PY = "/home/claude/dental_os/.venv/bin/python"
A, D, V = "tests/test_audit_17_11.py::", "tests/test_dentition.py::", "tests/test_v0_fixes.py::"
REFUSE = A + "test_renumbering_refuses_merged_pulps_split_labels_and_other_targets"
TELL = A + "test_the_mirror_check_says_when_it_cannot_tell"
MIR = A + "test_a_mirrored_scan_is_flagged_and_its_jaw_limited"
DOC = A + "test_the_scan_s_document_refuses_deferred_and_non_millimetre_scans_and_names_its_status"
FREE = A + "test_a_document_s_free_text_never_reaches_the_outputs"
VOC = A + "test_the_vocabulary_is_dental_seg_s"
PROF = A + "test_an_unknown_level_of_the_bone_profile_is_never_filled_from_a_neighbour"
RAY = A + "test_a_ray_that_ends_inside_bone_gives_at_least_its_length"
NORAY = A + "test_a_side_without_a_valid_ray_is_not_assessed_never_left_out"
PROFV0 = V + "test_bone_margin_and_fenestration_on_a_drawn_profile"
P112 = A + "test_a_number_on_the_wrong_side_reaches_the_flags_the_report_and_the_planner"
OWN = A + "test_the_phantom_s_own_numbering_passes_the_checks"
WRONG = A + "test_a_tooth_on_the_wrong_side_is_not_measured_to_the_canal_of_its_number"
ARGS = D + "test_the_confirmation_arguments_are_checked"
C6 = D + "test_a_confirmed_change_whose_map_fails_the_orientation_check_is_blocked"
JOUR = D + "test_the_journal_names_the_doctor_the_outputs_do_not_and_a_later_run_removes_it"
SINUS = A + "test_a_sinus_the_segmentation_did_not_find_flags_the_study"
E3 = A + "test_a_canal_the_segmentation_did_not_find_leaves_its_teeth_not_assessed_and_flags_the_study"
EXTRA = {"K0": [], "F5": [REFUSE], "F6b": [REFUSE], "F7": [REFUSE], "H3": [TELL, MIR], "D4": [DOC, VOC, FREE],
         "D7": [DOC, VOC], "S6": [SINUS, E3], "B1": [PROF, NORAY], "B4": [PROF, NORAY], "B5": [PROF, NORAY],
         "B9": [PROF, NORAY], "P4": [P112, WRONG], "P5": [P112, WRONG], "C2": [ARGS], "C3": [ARGS], "C6": [C6],
         "C8": [JOUR]}
UNIQUE = {"S6": ('            if why.startswith("not_found:"):\n                missing.setdefault(',
                 '            if why.startswith("not_found:canal"):\n                missing.setdefault(')}
ns = runpy.run_path(str(REV))
OUT.mkdir(parents=True, exist_ok=True)
log = OUT / "log.jsonl"
done = {json.loads(l)["id"] for l in log.read_text().splitlines()} if log.exists() else set()
for m in ns["M"]:
    mid = m["id"]
    if mid not in EXTRA or mid in done or (ONLY and mid not in ONLY):
        continue
    old, new = UNIQUE.get(mid, (m["old"], m["new"]))
    d = OUT / mid
    if d.exists():
        shutil.rmtree(d)
    for sub in ("src", "scripts", "tests", "configs", "docs", "tools"):
        if (PKG / sub).exists():
            shutil.copytree(PKG / sub, d / sub)
    p = d / "src" / "dentalct" / m["f"]
    s = p.read_text(encoding="utf-8")
    n = s.count(old)
    if n != 1:
        with open(log, "a") as fh:
            fh.write(json.dumps({"id": mid, "result": f"anchor x{n}", "summary": "", "where": ""}) + "\n")
        shutil.rmtree(d)
        continue
    p.write_text(s.replace(old, new), encoding="utf-8")
    tests = list(dict.fromkeys([*m["t"], *EXTRA[mid]]))
    env = dict(os.environ, PYTHONPATH=str(d / "src"), DENTALCT_CONFIG=str(d / "configs"), MALLOC_ARENA_MAX="2")
    r = subprocess.run(["flock", LOCK, "timeout", "1500", "nice", "-n", "10", PY, "-m", "pytest", *tests, "-q", "-x",
                        "-p", "no:cacheprovider", "-o", "addopts=", "-W", "ignore", "-m", "not slow", "-p",
                        "no:logging", "--tb=line"], cwd=d, env=env, capture_output=True, text=True)
    lines = r.stdout.strip().splitlines()
    last = (lines or [""])[-1]
    where = next((x for x in lines if x.startswith(("/", "E "))), "")
    res = "killed" if r.returncode == 1 else ("SURVIVED" if r.returncode == 0 else f"rc={r.returncode}")
    with open(log, "a") as fh:
        fh.write(json.dumps({"id": mid, "result": res, "summary": last, "where": where[:240],
                             "tests": [t.split("::")[-1] for t in tests]}) + "\n")
    print(mid, res, last, flush=True)
    shutil.rmtree(d)
