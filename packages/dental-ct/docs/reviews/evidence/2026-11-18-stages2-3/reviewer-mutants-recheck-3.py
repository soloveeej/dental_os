"""Round 4 (e5b72e6): the reviewer's survivors re-run (R1, R5, R6, R7, R9, R11, R12, R31), the moved ones in the
reviewer's own form (R10', R13', R18', R19'), and new mutants of the fixes for the second recheck.  One exact
replacement each."""
FU, CLI, PR, RE = "fusion.py", "cli.py", "predict.py", "report.py"
R = "tests/test_audit_17_11_recheck.py::"
T_SETS = R + "test_the_mirror_check_when_the_scan_and_the_cbct_hold_different_teeth"
T_BELOW = R + "test_a_tooth_below_the_occlusal_plane_is_left_out_of_the_tooth_sets"
T_AGAIN = R + "test_the_renumbered_map_analysed_again_keeps_its_journal_and_records_it"
T_LATER = R + "test_a_later_analysis_of_predict_s_map_removes_what_the_renumbering_made"
T_N4 = R + "test_dental_seg_s_flag_limits_only_the_jaw_its_document_is_of"
T_S1 = R + "test_a_renumbered_map_renumbered_again_keeps_the_first_renumbering"
T_S1Q = R + "test_a_renumbered_map_of_another_folder_renumbered_again_keeps_its_journal_s_renumbering"
T_M1 = R + "test_a_blocked_analysis_of_the_renumbered_map_records_none_and_its_journal_s_loss_is_said"
T_M4 = R + "test_a_copy_of_the_renumbered_map_elsewhere_is_known_by_predict_s_record"
T_M3 = R + "test_a_mark_of_an_earlier_version_goes_only_with_the_renumbered_map_in_predict_s_folder"
T_R13 = R + "test_predict_s_mark_goes_by_the_journal_s_own_event"
T_M2 = R + "test_the_report_names_the_jaw_the_journal_names_and_the_first_pass_is_said_as_such"
T_R1 = R + "test_an_erupted_third_molar_counts_in_the_tooth_sets"
T_R57 = R + "test_the_console_and_the_report_name_the_teeth_the_scan_lacks"
T_R31 = R + "test_a_flagged_document_without_a_jaw_flags_only_the_jaws_of_its_own_scan"
T_M5 = R + "test_a_date_shaped_schema_or_version_is_left_out"

M = [
    dict(id="N0", f=CLI, old="            # the map renumbered now may be a renumbered map itself: its journal's",
         new="            # the map renumbered now may itself be a renumbered map: its journal's", t=[T_M5],
         note="control (comment)"),
    # the survivors whose lines stayed
    dict(id="R1", f=FU, old='cej_method=cej_method, below_plane=er.get("tip_below_plane_mm") is not None)',
         new="cej_method=cej_method, below_plane=bool(er))", t=[T_R1, T_BELOW],
         note="every tooth with an eruption entry left out of the sets"),
    dict(id="R5", f=RE, old='            if sets.get("cbct_teeth_the_scan_lacks"):         # which teeth',
         new="            if False:         # which teeth", t=[T_R57], note="the report does not name the teeth"),
    dict(id="R6", f=RE, old='    "the scan and the CBCT hold different teeth on the two sides":\n',
         new='    "the scan and the CBCT hold different teeth on the two sides (x)":\n', t=[T_R57],
         note="the report's words for the tooth sets lost"),
    dict(id="R7", f=FU, old='                why = h.get("why") if not sets else (',
         new='                why = h.get("why") if True else (', t=[T_R57], note="the console does not name the teeth"),
    dict(id="R9", f=CLI, old="    elif carried and not is_blocked(result):", new="    elif carried:", t=[T_M1],
         note="a blocked analysis records the carried change"),
    dict(id="R11", f=CLI, old="            removed_map = f if f == ren_map else removed_map",
         new="            removed_map = removed_map", t=[T_M3], note="the removed map is not passed on"),
    dict(id="R12", f=PR, old="            removed_map.parent.resolve() != seg_path.parent.resolve():", new="            False:",
         t=[T_M3], note="an old mark goes with a map of that name in any folder"),
    dict(id="R31", f=FU, old='(d.get("jaw") is None and\n                                                                          jaw in entry.get("jaws", [])))',
         new='(d.get("jaw") is None))', t=[T_R31], note="a document without a jaw flags every jaw"),
    # the moved ones, in the reviewer's own form
    dict(id="R10b", f=CLI, old='    if found:\n        record = {"journal": "not_found"',
         new='    if False:\n        record = {"journal": "not_found"', t=[T_M1, T_M4],
         note="a renumbered map without its journal is recorded as not renumbered"),
    dict(id="R13b", f=CLI, old='(events | _chain_events(doc)) - {(record or {}).get("event_id")}',
         new='(events | {doc.get("event_id")}) - {(record or {}).get("event_id")}', t=[T_R13, T_S1, T_LATER],
         note="unmark by the journal's own event only, not its chain"),
    dict(id="R18b", f=CLI, old='"intraoral_scans", "jaws_with_doubtful_scan_side", "earlier", "journal", "known_by")',
         new='"intraoral_scans", "earlier", "journal", "known_by")', t=[T_AGAIN, T_M2],
         note="the record without its doubtful jaws"),
    dict(id="R19b", f=CLI, old="        record = _public_renumbering(doc)", new="        record = dict(doc)",
         t=[T_AGAIN], note="the carried record is the whole journal (the doctor's ID)"),
    # new mutants of the fixes
    dict(id="S1c", f=CLI, old=', *[e for e in prior.get("earlier") or [] if isinstance(e, dict)]]', new="]",
         t=[T_S1, T_S1Q], note="a third renumbering drops the first (older entries not carried)"),
    dict(id="S1e", f=CLI,
         old='            (seg_info or {}).get("superseded_by_event") in _chain_events({"earlier": renumbering.get("earlier")})',
         new="            False", t=[T_S1, T_S1Q], note="predict's mark updated by the digest only"),
    dict(id="S1s", f=CLI, old='            or (seg_info or {}).get("superseded_by_sha256") in {labels_sha, raw_sha}):',
         new="            or False):", t=[T_S1, T_S1Q], note="predict's mark updated by the event only"),
    dict(id="S1h", f=CLI,
         old='    return {doc.get("event_id"), *(e.get("event_id") for e in earlier if isinstance(e, dict))} - {None}',
         new='    return {doc.get("event_id")} - {None}', t=[T_S1, T_S1Q, T_LATER, T_R13],
         note="a journal's events without its earlier ones"),
    dict(id="Ehere", f=CLI,
         old='        if doc.get("event_id") and (here or doc.get("labels_scan_numbering_sha256") in digests):',
         new='        if doc.get("event_id") and doc.get("labels_scan_numbering_sha256") in digests:', t=[T_AGAIN],
         note="the journal found by digest only (an edited renumbered map loses it)"),
    dict(id="Wnf", f=RE, old='                   if e.get("journal") == "not_found" else',
         new="                   if False else", t=[T_S1, T_M1, T_M4],
         note="the report's words for an earlier renumbering without its journal"),
    dict(id="Cnf", f=CLI, old='            elif before:\n                chain = [{"journal": "not_found"',
         new='            elif False:\n                chain = [{"journal": "not_found"', t=[T_S1, T_S1Q, T_M1, T_M4],
         note="a renumbered map known without its journal, renumbered again: no earlier entry"),
]
