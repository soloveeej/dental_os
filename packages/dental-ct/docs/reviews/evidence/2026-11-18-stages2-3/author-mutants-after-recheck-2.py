"""Mutants of the stages 2-3 fixes after their second recheck (S-1, m-1 ... m-5) and the recheck's survivors whose
lines stayed (R1, R5, R6, R7, R9, R11, R12, R31) or moved (R10 -> B2, R13 -> E1, R18 -> K1, R19 -> K2): each must fail
the tests named with it; the control must pass.  Each pytest takes the shared lock itself:
python3 run.py <out dir> [ids...]"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

PKG = Path("/home/claude/wt_s2/packages/dental-ct")
PY = "/home/claude/dental_os/.venv/bin/python"
LOCK = "/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/pytest.lock"
CLI, PR, RE, FU = "src/dentalct/cli.py", "src/dentalct/predict.py", "src/dentalct/report.py", "src/dentalct/fusion.py"
R = "tests/test_audit_17_11_recheck.py::"
T_CHAIN = R + "test_a_renumbered_map_renumbered_again_keeps_the_first_renumbering"
T_BLOCK = R + "test_a_blocked_analysis_of_the_renumbered_map_records_none_and_its_journal_s_loss_is_said"
T_CHAIN2 = R + "test_a_renumbered_map_of_another_folder_renumbered_again_keeps_its_journal_s_renumbering"
T_COPY = R + "test_a_copy_of_the_renumbered_map_elsewhere_is_known_by_predict_s_record"
T_OLD = R + "test_a_mark_of_an_earlier_version_goes_only_with_the_renumbered_map_in_predict_s_folder"
T_EVENT = R + "test_predict_s_mark_goes_by_the_journal_s_own_event"
T_FIRST = R + "test_the_report_names_the_jaw_the_journal_names_and_the_first_pass_is_said_as_such"
T_ERUPT = R + "test_an_erupted_third_molar_counts_in_the_tooth_sets"
T_WORDS = R + "test_the_console_and_the_report_name_the_teeth_the_scan_lacks"
T_JAWLESS = R + "test_a_flagged_document_without_a_jaw_flags_only_the_jaws_of_its_own_scan"
T_DATES = R + "test_a_date_shaped_schema_or_version_is_left_out"
T_AGAIN = R + "test_the_renumbered_map_analysed_again_keeps_its_journal_and_records_it"
T_LATER = R + "test_a_later_analysis_of_predict_s_map_removes_what_the_renumbering_made"

M = [
    ("K0", CLI, "# renumberings the renumbered map had been through before it, newest first (second recheck of stages 2-3, S-1)",
     "# renumberings the renumbered map went through before it, newest first (second recheck of stages 2-3, S-1)",
     [T_DATES]),
    # S-1: the chain
    ("C1", CLI, '                        **({"earlier": chain} if chain else {}),\n', "", [T_CHAIN]),
    ("C2", CLI, '                renumbering["earlier"] = _public_renumbering({"earlier": chain})["earlier"]',
     "                pass", [T_CHAIN]),
    ("C3", CLI, '        out["earlier"] = [{k: e[k] for k in RENUMBERING_KEYS if k in e and k != "earlier"}',
     '        out["earlier"] = [dict(e)', [T_CHAIN]),
    ("C4", CLI, "    elif renumbered and seg_path is not None and (", "    elif False and (", [T_CHAIN]),
    ("C5", CLI, '''        mark_superseded(labels_path, f"{stem}_labels_scan_numbering.nii.gz", renumbering["event_id"],
                        renumbering["labels_scan_numbering_sha256"])''',
     '''        mark_superseded(labels_path, f"{stem}_labels_scan_numbering.nii.gz", renumbering["event_id"],
                        None)''', [T_COPY, T_CHAIN]),
    ("C8", CLI, "    for folder in dict.fromkeys((out.resolve(), analysed.parent)):",
     "    for folder in (out.resolve(),):", [T_CHAIN2]),
    ("C7", RE, '        if ren.get("earlier"):\n            H.append', '        if False:\n            H.append', [T_CHAIN]),
    # m-1: a blocked analysis, a map without its journal
    ("B1", CLI, "        if blocked:\n            return record, [head", "        if False:\n            return record, [head",
     [T_BLOCK]),
    ("B2", CLI, "    if is_file or by_mark:", "    if by_mark:", [T_BLOCK]),
    ("B3", RE, '    if ren and ren.get("journal") == "not_found":', '    if False:', [T_BLOCK]),
    # m-2: the report by the record, the first pass said
    ("F1", RE, '        recorded = "jaws_with_doubtful_scan_side" in ren', "        recorded = False", [T_FIRST]),
    ("F2", CLI, '    return line.replace("[fusion]", "[fusion, first pass on the map\'s own numbers]", 1)',
     "    return line", [T_FIRST]),
    # m-3: a mark of an earlier version
    ("O3", CLI, '''                     "map, or confirm the renumbering again"
                     + ("" if mark.get("superseded_by_event") else''', '''                     "map, or confirm the renumbering again"
                     + ("" if True else''', [T_OLD]),
    ("O4", CLI, '''             + ("" if seg_info.get("superseded_by_event") else''', '''             + ("" if True else''',
     [T_OLD]),
    # m-4: predict's record knows the renumbered map
    ("P1", CLI, '    by_mark = mark.get("superseded_by_sha256") in digests and mark.get("superseded_by_event")',
     "    by_mark = False", [T_COPY]),
    # m-5: dates
    ("V1", FU, 'SEG_VERSION = re.compile(r"^0\\.\\d{1,3}\\.\\d{1,3}([-.]?(a|b|rc|dev|post|test)\\d{0,3})?$")',
     'SEG_VERSION = re.compile(r"^\\d{1,3}\\.\\d{1,3}\\.\\d{1,3}([-.]?(a|b|rc|dev|post|test)\\d{0,3})?$")', [T_DATES]),
    ("V2", FU, '    info.update(schema=doc.get("schema") if doc.get("schema") in SEG_SCHEMAS else None,',
     '    info.update(schema=doc.get("schema") if str(doc.get("schema")).startswith("dental-seg/") else None,',
     [T_DATES]),
    # the recheck's survivors, on the new code
    ("R1", FU, 'cej_method=cej_method, below_plane=er.get("tip_below_plane_mm") is not None)',
     "cej_method=cej_method, below_plane=bool(er))", [T_ERUPT]),
    ("R5", RE, '            if sets.get("cbct_teeth_the_scan_lacks"):         # which teeth',
     "            if False:         # which teeth", [T_WORDS]),
    ("R6", RE, '    "the scan and the CBCT hold different teeth on the two sides":\n',
     '    "the scan and the CBCT hold different teeth on the two sides (x)":\n', [T_WORDS]),
    ("R7", FU, '                why = h.get("why") if not sets else (', '                why = h.get("why") if True else (',
     [T_WORDS]),
    ("R9", CLI, "    elif carried and not is_blocked(result):", "    elif carried:", [T_BLOCK]),
    ("R11", CLI, "            removed_map = f if f == ren_map else removed_map", "            removed_map = removed_map",
     [T_OLD]),
    ("R12", PR, "            removed_map.parent.resolve() != seg_path.parent.resolve():", "            False:", [T_OLD]),
    ("R31", FU, '(d.get("jaw") is None and\n                                                                          jaw in entry.get("jaws", [])))',
     '(d.get("jaw") is None))', [T_JAWLESS]),
    ("E1", CLI, "    if removed and unmark_superseded(seg_path, (events | _chain_events(doc)) - {(record or {}).get(\"event_id\")},",
     "    if removed and unmark_superseded(seg_path, events - {(record or {}).get(\"event_id\")},", [T_EVENT]),
    ("K1", CLI, '                    "intraoral_scans", "jaws_with_doubtful_scan_side", "earlier", "journal", "known_by")',
     '                    "intraoral_scans", "earlier", "journal", "known_by")', [T_AGAIN]),
    ("K2", CLI, "    out = {k: doc[k] for k in RENUMBERING_KEYS if k in doc}", "    out = dict(doc)", [T_AGAIN, T_CHAIN]),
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
