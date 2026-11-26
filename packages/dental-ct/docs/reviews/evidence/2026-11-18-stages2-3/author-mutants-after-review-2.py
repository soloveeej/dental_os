"""Author mutants for the stages 2-3 fixes after the independent review (dental-ct audit of 17.11.2026): one exact
change per mutant on a copy of the package; the named tests run under the shared lock.  OUT is made absolute."""
import json, os, shutil, subprocess, sys
from pathlib import Path

PKG = Path("/home/claude/wt_s2/packages/dental-ct")
OUT = Path(sys.argv[1]).resolve()
ONLY = set(sys.argv[2:])
LOCK = "/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/pytest.lock"
PY = "/home/claude/dental_os/.venv/bin/python"
A = "tests/test_audit_17_11.py::"
D = "tests/test_dentition.py::"
FU, CLI, PI, ST, FI, RE, PP = ("src/dentalct/fusion.py", "src/dentalct/cli.py", "src/dentalct/analysis/pipeline.py",
                               "src/dentalct/analysis/structures.py", "src/dentalct/analysis/findings.py",
                               "src/dentalct/report.py", "src/dentalct/postprocess.py")
VOC = A + "test_the_vocabulary_is_dental_seg_s"
PLACE = A + "test_a_scan_that_does_not_read_is_named_by_its_place_only"
FACES = A + "test_a_crown_without_faces_neither_switches_the_mirror_check_off_nor_writes_nan"
TELL = A + "test_the_mirror_check_says_when_it_cannot_tell"
SEGF = A + "test_dental_seg_s_own_mirror_flag_limits_the_jaw"
WRONG = A + "test_a_tooth_on_the_wrong_side_is_not_measured_to_the_canal_of_its_number"
SITE = A + "test_an_implant_site_without_its_canal_has_no_distance_and_no_length"
SINUS = A + "test_a_sinus_the_segmentation_did_not_find_flags_the_study"
REFUSE = A + "test_renumbering_refuses_merged_pulps_split_labels_and_other_targets"
MIR = A + "test_a_mirrored_scan_is_flagged_and_its_jaw_limited"
DOC = A + "test_the_scan_s_document_refuses_deferred_and_non_millimetre_scans_and_names_its_status"
FREE = A + "test_a_document_s_free_text_never_reaches_the_outputs"
P112 = A + "test_a_number_on_the_wrong_side_reaches_the_flags_the_report_and_the_planner"
CLIREN = A + "test_a_confirmed_renumbering_is_applied_journalled_and_reported"
C7 = D + "test_a_confirmed_change_the_recheck_blocks_writes_nothing_with_numbers"
C6 = D + "test_a_confirmed_change_whose_map_fails_the_orientation_check_is_blocked"
JOUR = D + "test_the_journal_names_the_doctor_the_outputs_do_not_and_a_later_run_removes_it"
ARGS = D + "test_the_confirmation_arguments_are_checked"
S2C = A + "test_a_mirrored_copy_that_does_not_register_leaves_the_check_undetermined"
M = [
 ("S2c", FU, "        out[\"why\"] = \"the mirrored copy does not register: \" + str(info0.get(\"why\"))\n        return out",
  "        out[\"state\"] = \"given_fits_better\"\n        return out", [S2C, TELL, MIR]),
 ("S2c2", RE, "            how = UNDETERMINED_UK.get(why) or (", "            how = UNDETERMINED_UK[\"the two orientations fit within a crown's own fit\"] or (", [S2C]),
 ("r1B4", "src/dentalct/analysis/bone.py", '            entry = {"bone_present": None}\n            set_na(entry, "thickness_mm", "dependency:roots_at_level")\n        out[side] = entry\n', '            continue\n        out[side] = entry\n', [A + "test_a_ray_that_ends_inside_bone_gives_at_least_its_length"]),
 ("r1B4n", "src/dentalct/analysis/bone.py", '            entry = {"bone_present": None}\n            set_na(entry, "thickness_mm", "dependency:roots_at_level")\n        out[side] = entry\n', '            continue\n        out[side] = entry\n', [A + "test_a_side_without_a_valid_ray_is_not_assessed_never_left_out"]),
 ("S4b2", PI, "                rel.pop(\"suspicion\", None)            # a possible contact", "                pass            # a possible contact", [A + "test_a_tooth_on_the_wrong_side_keeps_no_possible_contact_with_the_other_side_s_canal"]),
 ("S5c2", ST, "                        missing = f\"not_found:{STRUCTURE_LABEL[v]}\"\n                        set_na(entry, \"crest_to_sinus_floor_mm\", missing)", "                        missing = None", [A + "test_an_upper_implant_site_without_its_sinus_has_no_distance_and_no_length"]),
 ("m3b", FU, "    if bad:      # a document dental-seg did not write", "    if False:      # a document dental-seg did not write", [FREE]),
 ("S6b2", CLI, "        if DQ.blocked(dent2) or OQ.unconfirmed(ori2):", "        if DQ.blocked(dent2):", [C6]),
 ("m7b", RE, "    \"relation\": \"відношення кореня до структури\", ", "    ", [WRONG]),
 ("m8b", PP, "        return {\"side\": lambda: f\"{c['tooth']} — {side} від середньої лінії пацієнта\",", "        return {\"side\": lambda: f\"{c['tooth']} — {side} від середньої лінії\",", [P112]),
 ("m11a2", FU, "            if entry.get(\"cbct_tooth\") is not None and entry[\"cbct_tooth\"] != f:", "            if False:", [A + "test_e2_the_scan_s_wrong_number_changes_nothing_and_merging_is_refused"]),
 ("m11b2", FU, "                no_pair[g] = [\"dependency:scan_crown\"]", "                pass", [A + "test_e2_the_scan_s_wrong_number_changes_nothing_and_merging_is_refused"]),
 ("r1S1", ST, '            v = L.CANAL_RIGHT if L.side_of(f) == "right" else L.CANAL_LEFT\n            out[f] = relation_or_not_assessed(case, t, v, "canal")\n', '            v = L.CANAL_LEFT if L.side_of(f) == "right" else L.CANAL_RIGHT\n            out[f] = relation_or_not_assessed(case, t, v, "canal")\n', [A + "test_a_lower_tooth_is_measured_to_the_canal_of_its_side"]),
]
OUT.mkdir(parents=True, exist_ok=True)
log = OUT / "log.jsonl"
done = {json.loads(l)["id"] for l in log.read_text().splitlines()} if log.exists() else set()
for mid, f, a, b, tests in M:
    if mid in done or (ONLY and mid not in ONLY):
        continue
    d = OUT / mid
    if d.exists():
        shutil.rmtree(d)
    for sub in ("src", "scripts", "tests", "configs", "docs", "tools"):
        if (PKG / sub).exists():
            shutil.copytree(PKG / sub, d / sub)
    p = d / f
    s = p.read_text(encoding="utf-8")
    n = s.count(a)
    if n != 1:
        raise SystemExit(f"{mid}: anchor found {n} times")
    p.write_text(s.replace(a, b), encoding="utf-8")
    env = dict(os.environ, PYTHONPATH=str(d / "src"), DENTALCT_CONFIG=str(d / "configs"), MALLOC_ARENA_MAX="2")
    r = subprocess.run(["flock", LOCK, "timeout", "1500", "nice", "-n", "10", PY, "-m", "pytest", *tests, "-q", "-x",
                        "-p", "no:cacheprovider", "-o", "addopts=", "-W", "ignore", "-m", "not slow", "-p",
                        "no:logging", "--tb=line"], cwd=d, env=env, capture_output=True, text=True)
    lines = r.stdout.strip().splitlines()
    last = (lines or [""])[-1]
    where = next((x for x in lines if x.startswith(("/", "E "))), "")
    res = "killed" if r.returncode == 1 else ("SURVIVED" if r.returncode == 0 else f"rc={r.returncode}")
    with open(log, "a") as fh:
        fh.write(json.dumps({"id": mid, "result": res, "summary": last, "where": where[:240]}) + "\n")
    print(mid, res, last, flush=True)
    shutil.rmtree(d)
