"""Round 3 (db7dc99): the recheck's surviving mutants on the new code, and the reviewer's own mutants of the fixes
(complementing the author's N1a-N8a).  One exact replacement each."""
FU, CLI, PR, RE = "fusion.py", "cli.py", "predict.py", "report.py"
PI, ST = "analysis/pipeline.py", "analysis/structures.py"
R = "tests/test_audit_17_11_recheck.py::"
A = "tests/test_audit_17_11.py::"
D = "tests/test_dentition.py::"
T_SETS = R + "test_the_mirror_check_when_the_scan_and_the_cbct_hold_different_teeth"
T_BELOW = R + "test_a_tooth_below_the_occlusal_plane_is_left_out_of_the_tooth_sets"
T_AGAIN = R + "test_the_renumbered_map_analysed_again_keeps_its_journal_and_records_it"
T_LATER = R + "test_a_later_analysis_of_predict_s_map_removes_what_the_renumbering_made"
T_JFIRST = R + "test_the_journal_is_written_before_the_renumbered_map"
T_N3 = R + "test_dental_seg_s_flag_reaches_the_journal_of_a_confirmed_change"
T_N4 = R + "test_dental_seg_s_flag_limits_only_the_jaw_its_document_is_of"
T_N5 = R + "test_a_document_s_schema_and_producer_are_dental_seg_s_or_left_out"
T_N6 = R + "test_every_tooth_of_a_jaw_without_a_registered_scan_is_named_in_the_scan_frame_file"
T_P45 = A + "test_a_reversed_arch_order_limits_its_two_teeth_and_upper_teeth_below_lower_limit_all"
T_S4 = A + "test_a_tooth_on_the_wrong_side_is_not_measured_to_the_canal_of_its_number"
T_S4B = A + "test_a_tooth_on_the_wrong_side_keeps_no_possible_contact_with_the_other_side_s_canal"
T_S5 = A + "test_an_implant_site_without_its_canal_has_no_distance_and_no_length"
T_UNS = A + "test_a_canal_without_a_side_stays_without_one_and_is_measured_limited"
T_DOC = A + "test_the_scan_s_document_refuses_deferred_and_non_millimetre_scans_and_names_its_status"
T_FREE = A + "test_a_document_s_free_text_never_reaches_the_outputs"
T_3WAY = A + "test_the_mirror_check_says_when_it_cannot_tell"
T_MIRROR = A + "test_a_mirrored_scan_is_flagged_and_its_jaw_limited"
T_CLI = A + "test_a_confirmed_renumbering_is_applied_journalled_and_reported"
T_JOUR = D + "test_the_journal_names_the_doctor_the_outputs_do_not_and_a_later_run_removes_it"
T_SUP = D + "test_a_map_renumbered_from_the_scan_supersedes_predict_s"
T_C7 = D + "test_a_confirmed_change_the_recheck_blocks_writes_nothing_with_numbers"
T_REP = "tests/test_report.py"

M = [
    # control: a comment only - must survive
    dict(id="R0", f=FU, old="    # the jaw of the crowns named after each document (<name>.json for <name>_<FDI>.stl): a document's jaw when it",
         new="    # the jaw of crowns named after each document (<name>.json for <name>_<FDI>.stl): a document's jaw when it",
         t=[T_N4], note="control (comment)"),
    # the recheck's survivors, on the new code
    dict(id="NS3", f=PI, old='            (set(teeth) if any(c["kind"] == "jaws" for c in checks) else set())',
         new="            set()", t=[T_P45, T_S4], note="'upper below lower' keeps the relations"),
    dict(id="NS4", f=PI, old='            rels = [structures.get("sinus_canal", {}).get(f), (er.get(f) or {}).get("canal")]',
         new='            rels = [structures.get("sinus_canal", {}).get(f)]', t=[T_S4, T_S4B],
         note="an unerupted wrong-side tooth keeps its canal relation"),
    dict(id="NS6", f=ST, old='                        missing = ("dependency:canal_side" if case.dist_to([L.CANAL_UNSIDED]) is not None',
         new='                        missing = ("dependency:canal_side" if False', t=[T_UNS, T_S5],
         note="an unsided canal read as not found"),
    dict(id="NJ1", f=CLI,
         old=('            write_json(out / f"{stem}_renumbering.json",\n'
              '                       {"schema_version": "ct_renumbering.v1", "study_id": sid.study_id, **renumbering,\n'
              '                        "confirmed_by": by, "software": {"name": "dental-ct", "version": PV.software_version()}})\n'
              '            write_image(new_labels, out / f"{stem}_labels_scan_numbering.nii.gz")\n'),
         new=('            write_image(new_labels, out / f"{stem}_labels_scan_numbering.nii.gz")\n'
              '            write_json(out / f"{stem}_renumbering.json",\n'
              '                       {"schema_version": "ct_renumbering.v1", "study_id": sid.study_id, **renumbering,\n'
              '                        "confirmed_by": by, "software": {"name": "dental-ct", "version": PV.software_version()}})\n'),
         t=[T_JFIRST, T_CLI], note="the map before its journal"),
    dict(id="D2n", f=FU, old='    if units not in (None, "mm") or not scale_ok or (scale is not None and not _is_one(scale)):',
         new='    if not scale_ok or (scale is not None and not _is_one(scale)):', t=[T_FREE, T_DOC],
         note="units not checked (scale only)"),
    dict(id="D3n", f=FU, old='    if units not in (None, "mm") or not scale_ok or (scale is not None and not _is_one(scale)):',
         new='    if units not in (None, "mm") or not scale_ok:', t=[T_FREE, T_DOC], note="scale value not checked"),
    # N1: the tooth sets
    dict(id="R1", f=FU, old='cej_method=cej_method, below_plane=er.get("tip_below_plane_mm") is not None)',
         new="cej_method=cej_method, below_plane=bool(er))", t=[T_BELOW, T_SETS, T_3WAY, T_MIRROR],
         note="every tooth with an eruption entry (every third molar) left out of the sets"),
    dict(id="R2", f=FU, old="    lacking = sorted(g for g in cbct_set - scan_set if L.mirror_fdi(g) in scan_set)",
         new="    lacking = sorted(g for g in cbct_set - scan_set if L.mirror_fdi(g) in scan_set - cbct_set)",
         t=[T_SETS, T_BELOW], note="only a partner the CBCT lacks counts"),
    dict(id="R3", f=FU, old="    mirrored_export = scan_set == {L.mirror_fdi(f) for f in cbct_set}",
         new="    mirrored_export = scan_set <= {L.mirror_fdi(f) for f in cbct_set}", t=[T_SETS],
         note="the exception for any subset of the mirrored CBCT set"),
    dict(id="R4", f=FU, old='        out.update(state="undetermined", possibly_mirrored=False,\n                   why="the scan and the CBCT hold',
         new='        out.update(state="undetermined",\n                   why="the scan and the CBCT hold', t=[T_SETS],
         note="possibly_mirrored left on when the sets overrule"),
    dict(id="R5", f=RE, old='            if sets.get("cbct_teeth_the_scan_lacks"):         # which teeth',
         new="            if False:         # which teeth", t=[T_SETS, T_3WAY, T_N3, T_REP],
         note="the report does not name the teeth the scan lacks"),
    dict(id="R6", f=RE, old='    "the scan and the CBCT hold different teeth on the two sides":\n',
         new='    "the scan and the CBCT hold different teeth on the two sides (x)":\n',
         t=[T_SETS, T_3WAY, T_N3, T_REP], note="the report's words for the tooth sets lost"),
    dict(id="R7", f=FU, old='                why = h.get("why") if not sets else (',
         new='                why = h.get("why") if True else (', t=[T_SETS, T_3WAY, T_N3, T_CLI],
         note="the console does not name the teeth"),
    # N2: an earlier renumbering
    dict(id="R9", f=CLI, old="    elif carried and not is_blocked(result):", new="    elif carried:",
         t=[T_AGAIN, T_LATER, T_JOUR, T_C7], note="a blocked analysis records the carried change (numbers)"),
    dict(id="R10", f=CLI, old='            return None, ["[analyze] this label map is the scan\'s renumbering of an earlier run, but its journal "',
         new='            return {}, ["[analyze] this label map is the scan\'s renumbering of an earlier run, but its journal "',
         t=[T_AGAIN, T_LATER, T_JOUR], note="a renumbered map without its journal reads as renumbered"),
    dict(id="R11", f=CLI, old="            removed_map = f if f == ren_map else removed_map",
         new="            removed_map = removed_map", t=[T_LATER, T_JOUR, T_SUP],
         note="the removed map is not passed (records without an event keep their mark)"),
    dict(id="R12", f=PR, old="            removed_map.parent.resolve() != seg_path.parent.resolve():",
         new="            False:", t=[T_LATER, T_JOUR, T_SUP], note="a record without its event: any folder's map"),
    dict(id="R13", f=CLI, old='unmark_superseded(seg_path, events | {doc.get("event_id")} - {None}, removed_map)',
         new="unmark_superseded(seg_path, events, removed_map)", t=[T_LATER, T_JOUR, T_SUP],
         note="the journal's event not among the removed"),
    dict(id="R18", f=CLI, old='                    "intraoral_scans", "jaws_with_doubtful_scan_side")',
         new='                    "intraoral_scans")', t=[T_AGAIN], note="the carried record without its doubtful jaws"),
    dict(id="R19", f=CLI, old="        record = {k: doc[k] for k in RENUMBERING_KEYS if k in doc}",
         new="        record = dict(doc)", t=[T_AGAIN], note="the carried record with the doctor's ID"),
    dict(id="R31", f=FU, old='(d.get("jaw") is None and\n                                                                          jaw in entry.get("jaws", [])))',
         new='(d.get("jaw") is None))', t=[T_N4, T_MIRROR, T_N3],
         note="a document without a jaw flags every jaw"),
]
