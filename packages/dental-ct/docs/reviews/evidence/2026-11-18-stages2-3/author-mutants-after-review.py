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
M = [
 ("K0", FU, "    empty crown would turn every fit of the jaw into NaN", "    empty crown would turn each fit of the jaw into NaN", [FACES, TELL, JOUR, C7]),
 ("S1", FU, "    keep = {f: (V, F) for f, (V, F) in crowns.items() if len(F) and len(V)}", "    keep = dict(crowns)", [FACES]),
 ("S2a", FU, "    if diff > margin:\n        out[\"state\"] = \"given_fits_better\"", "    if diff > 0:\n        out[\"state\"] = \"given_fits_better\"", [TELL, MIR]),
 ("S2b", FU, "    elif -diff > margin:", "    elif -diff > 0:", [TELL, MIR]),
 ("S2c", FU, "        out[\"why\"] = \"the mirrored copy does not register: \" + str(info0.get(\"why\"))\n        return out",
  "        out[\"state\"] = \"given_fits_better\"\n        return out", [TELL, MIR]),
 ("S2d", FU, "            elif undetermined:      # the check cannot tell", "            elif False:      # the check cannot tell", [TELL]),
 ("S2e", FU, "    margin = float(min(np.median(g), np.median(c)))", "    margin = 0.0", [TELL, MIR]),
 ("S3", CLI, "                if ((fusion0.get(j) or {}).get(\"handedness\") or {}).get(\"state\") != \"given_fits_better\"",
  "                if ((fusion0.get(j) or {}).get(\"handedness\") or {}).get(\"possibly_mirrored\")", [CLIREN, JOUR]),
 ("S4", PI, "                        set_na(rel, k, \"dependency:numbering_check\")", "                        pass", [WRONG]),
 ("S4b", PI, "                rel.pop(\"suspicion\", None)            # a possible contact", "                pass            # a possible contact", [WRONG]),
 ("S5a", ST, "                        set_na(entry, \"crest_to_canal_mm\", missing)", "                        pass", [SITE]),
 ("S5b", ST, "                if missing:\n                    set_na(entry, \"available_length_mm\", missing)", "                if False:\n                    set_na(entry, \"available_length_mm\", missing)", [SITE]),
 ("S5c", ST, "                        missing = f\"not_found:{STRUCTURE_LABEL[v]}\"\n                        set_na(entry, \"crest_to_sinus_floor_mm\", missing)",
  "                        missing = None", [SITE, SINUS]),
 ("S5d", FI, "                if why.startswith(\"not_found:\"):\n                    sites.setdefault(", "                if False:\n                    sites.setdefault(", [SITE, SINUS]),
 ("S6a", CLI, "        if DQ.blocked(dent2) or OQ.unconfirmed(ori2):", "        if OQ.unconfirmed(ori2):", [C7]),
 ("S6b", CLI, "        if DQ.blocked(dent2) or OQ.unconfirmed(ori2):", "        if DQ.blocked(dent2):", [C6]),
 ("m1a", FU, "    tags = sorted({t for t in (doc.get(\"tags\") or []) if t in SEG_TAGS})", "    tags = sorted({t for t in (doc.get(\"tags\") or []) if isinstance(t, str)})", [VOC, FREE]),
 ("m1b", FU, "                units_detected=units if units in SEG_UNITS or units is None else \"other\",", "                units_detected=units,", [VOC, FREE]),
 ("m1c", FU, "+ (repr(units) if units in SEG_UNITS else \"not given as dental-seg gives them\")", "+ repr(units)", [VOC, FREE]),
 ("m1d", FU, "(f\" ({reason})\" if reason in SEG_DEFERRED_REASONS else \"\")", "(f\" ({reason})\" if isinstance(reason, str) else \"\")", [VOC, FREE]),
 ("m2a", FU, "            raise ScanInputError(f\"{where}: cannot be read ({type(exc).__name__})\") from None", "            raise", [PLACE]),
 ("m2b", FU, "        if not Path(p).exists():\n            raise ScanInputError(f\"{where}: no such file or folder\")\n", "", [PLACE]),
 ("m3", FU, "    if bad:      # a document dental-seg did not write", "    if False:      # a document dental-seg did not write", [VOC]),
 ("m4", CLI, "            renumbering = {\"changes\": changes, \"role\": role, \"event_id\": uuid.uuid4().hex,",
  "            renumbering = {\"changes\": changes, \"confirmed_by\": by, \"role\": role, \"event_id\": uuid.uuid4().hex,", [JOUR, CLIREN]),
 ("m5a", CLI, "            if old.is_file() and old.resolve() != Path(labels_path).resolve():\n                old.unlink()",
  "            if False:\n                old.unlink()", [JOUR]),
 ("m6", CLI, "        if remove_meshes(Path(labels_path).parent, stem):", "        if False:", [JOUR, CLIREN]),
 ("m7", RE, "    \"relation\": \"відношення кореня до структури\", ", "    ", [WRONG, SITE]),
 ("m8", PP, "        return {\"side\": lambda: f\"{c['tooth']} — {side} від середньої лінії пацієнта\",",
  "        return {\"side\": lambda: f\"{c['tooth']} — {side} від середньої лінії\",", [P112]),
 ("m9a", FU, "        if len(src) > 1 and not any(m[\"kind\"] == \"merge\" and m[\"to\"] == to for m in out):  # numeric: two pulps",
  "        if False:  # numeric: two pulps", [REFUSE]),
 ("m9b", FU, "                if n > 1:  # numeric: one tooth is one part", "                if False:  # numeric: one tooth is one part", [REFUSE]),
 ("m11a", FU, "            if entry.get(\"cbct_tooth\") is not None and entry[\"cbct_tooth\"] != f:", "            if False:", [TELL, P112, MIR, SEGF]),
 ("m11b", FU, "                no_pair[g] = [\"dependency:scan_crown\"]", "                pass", [TELL, P112, MIR, SEGF]),
 ("SEG", FU, "                h.update(dental_seg_flag=True, possibly_mirrored=True)      # dental-seg's own sign", "                pass      # dental-seg's own sign", [SEGF]),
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
