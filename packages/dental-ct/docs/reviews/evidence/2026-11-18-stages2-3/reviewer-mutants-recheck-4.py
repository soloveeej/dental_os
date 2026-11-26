"""Round 5 (be2dce6): the reviewer's survivors whose lines remain (S1c, S1e, S1h, R13b) and new mutants of the fixes for
the third recheck (the mesh removal's folders, the refusals, the journal search in predict's folder,
_other_renumbering_here's branches).  One exact replacement each."""
FU, CLI, PR, RE = "fusion.py", "cli.py", "predict.py", "report.py"
R = "tests/test_audit_17_11_recheck.py::"
T_AGAIN = R + "test_the_renumbered_map_analysed_again_keeps_its_journal_and_records_it"
T_LATER = R + "test_a_later_analysis_of_predict_s_map_removes_what_the_renumbering_made"
T_S1 = R + "test_a_renumbered_map_renumbered_again_keeps_the_first_renumbering"
T_S1Q = R + "test_a_renumbered_map_of_another_folder_renumbered_again_keeps_its_journal_s_renumbering"
T_M1 = R + "test_a_blocked_analysis_of_the_renumbered_map_records_none_and_its_journal_s_loss_is_said"
T_M4 = R + "test_a_copy_of_the_renumbered_map_elsewhere_is_known_by_predict_s_record"
T_R13 = R + "test_predict_s_mark_goes_by_the_journal_s_own_event"
T_B3 = R + "test_the_fusion_section_of_a_renumbered_map_without_its_journal_names_no_change"
MESH = "                d.resolve() for d in (out, Path(labels_path).parent, *((seg_dir,) if seg_dir else ())))):"

M = [
    dict(id="Z0", f=FU, old="        # by its place on the command line, never its name or path: a scan's name may carry",
         new="        # by its place on the command line, not its name or path: a scan's name may carry", t=[T_B3],
         note="control (comment)"),
    # survivors whose lines remain
    dict(id="S1c", f=CLI, old=', *[e for e in prior.get("earlier") or [] if isinstance(e, dict)]]', new="]",
         t=[T_S1], note="a third renumbering drops the first"),
    dict(id="S1e", f=CLI,
         old='            (seg_info or {}).get("superseded_by_event") in _chain_events({"earlier": renumbering.get("earlier")}):',
         new="            False:", t=[T_S1], note="predict's mark not moved along the chain"),
    dict(id="S1h", f=CLI,
         old='    return {doc.get("event_id"), *(e.get("event_id") for e in earlier if isinstance(e, dict))} - {None}',
         new='    return {doc.get("event_id")} - {None}', t=[T_S1, T_R13, T_LATER],
         note="a journal's events without its earlier ones"),
    dict(id="R13b", f=CLI, old='(events | _chain_events(doc)) - {(record or {}).get("event_id")}',
         new='(events | {doc.get("event_id")}) - {(record or {}).get("event_id")}', t=[T_S1, T_R13, T_LATER],
         note="unmark by the journal's own event only"),
    # S-A: the mesh removal's folders
    dict(id="MA1", f=CLI, old=MESH, new="                d.resolve() for d in (out, Path(labels_path).parent))):",
         t=[T_S1, T_S1Q], note="predict's folder left out of the mesh removal"),
    dict(id="MA2", f=CLI, old=MESH, new="                d.resolve() for d in (out, *((seg_dir,) if seg_dir else ())))):",
         t=[T_S1, T_S1Q], note="the renumbered map's folder left out of the mesh removal"),
    dict(id="MA4", f=CLI, old=MESH,
         new="                d.resolve() for d in (Path(labels_path).parent, *((seg_dir,) if seg_dir else ())))):",
         t=[T_S1, T_S1Q, T_LATER], note="the output folder left out of the mesh removal"),
    # m-B: _other_renumbering_here
    dict(id="MB1", f=CLI, old='    if doc.get("event_id") and doc["event_id"] != own:\n        return doc["event_id"]',
         new='    if False:\n        return doc["event_id"]', t=[T_S1Q], note="another event's journal does not hold the folder"),
    dict(id="MB2", f=CLI,
         old="    if ren_map.is_file() and ren_map.resolve() != Path(labels_path).resolve() and not (",
         new="    if False and ren_map.is_file() and ren_map.resolve() != Path(labels_path).resolve() and not (",
         t=[T_S1Q, T_AGAIN], note="another renumbered map without its journal does not hold the folder"),
    dict(id="MB4", f=CLI, old='            own and doc.get("event_id") == own):', new="            False):",
         t=[T_AGAIN, T_S1Q], note="a copy of the renumbered map refused in its own folder"),
    # m-A: the refusal and the journal search in predict's folder
    dict(id="MN2", f=CLI, old='    if scans and confirm and found and found["how"] != "journal":',
         new='    if scans and confirm and found and found["how"] == "predict_record":', t=[T_M4, T_M1],
         note="a map known by its name alone is renumbered further"),
    dict(id="MJ2", f=CLI, old="                                  Path(seg_path).parent if seg_path is not None else None)",
         new="                                  None)", t=[T_M4], note="an analysis does not look in predict's folder"),
    dict(id="MJ3", f=CLI, old="    seg_dir = seg_json.parent if seg_json is not None else None          # predict's folder",
         new="    seg_dir = None          # predict's folder", t=[T_M4, T_S1Q, T_S1],
         note="a renumbering does not look in predict's folder (journal, meshes)"),
]
