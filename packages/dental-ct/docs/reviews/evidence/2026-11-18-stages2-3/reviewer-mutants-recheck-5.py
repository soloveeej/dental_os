"""Round 6 (0221639): the reviewer's round-5 survivors on the new tests (MA1, MA2, MA4, MB2, MN2, MJ3) and new mutants
of the fixes for the fourth recheck (the second pass's match and the chain prefix, the later-event refusal, the
console's mesh line, the moved mkdir).  One exact replacement each."""
FU, CLI, PR, RE = "fusion.py", "cli.py", "predict.py", "report.py"
R = "tests/test_audit_17_11_recheck.py::"
T_S1 = R + "test_a_renumbered_map_renumbered_again_keeps_the_first_renumbering"
T_S1Q = R + "test_a_renumbered_map_of_another_folder_renumbered_again_keeps_its_journal_s_renumbering"
T_M1 = R + "test_a_blocked_analysis_of_the_renumbered_map_records_none_and_its_journal_s_loss_is_said"
T_B3 = R + "test_the_fusion_section_of_a_renumbered_map_without_its_journal_names_no_change"
T_MJ3 = R + "test_a_copy_renumbered_elsewhere_keeps_the_renumbering_the_journal_in_predict_s_folder_holds"
T_MESH = R + "test_a_renumbering_removes_the_study_s_meshes_from_each_of_its_three_folders"
T_MID = R + "test_an_intermediate_map_of_a_chain_is_a_renumbered_map"
T_NOF = R + "test_a_refused_analysis_leaves_no_new_folder"
MESH = "            d.resolve() for d in (out, Path(labels_path).parent, *((seg_dir,) if seg_dir else ()))))"

M = [
    dict(id="Y0", f=FU, old="        # by its place on the command line, never its name or path: a scan's name may carry",
         new="        # by its place on the command line, not its name or path: a scan's name may carry", t=[T_B3],
         note="control (comment)"),
    # round-5 survivors on the new tests
    dict(id="MA1", f=CLI, old=MESH, new="            d.resolve() for d in (out, Path(labels_path).parent)))",
         t=[T_MESH], note="predict's folder left out of the mesh removal"),
    dict(id="MA2", f=CLI, old=MESH, new="            d.resolve() for d in (out, *((seg_dir,) if seg_dir else ()))))",
         t=[T_MESH], note="the analysed map's folder left out of the mesh removal"),
    dict(id="MA4", f=CLI, old=MESH,
         new="            d.resolve() for d in (Path(labels_path).parent, *((seg_dir,) if seg_dir else ()))))",
         t=[T_MESH], note="the output folder left out of the mesh removal"),
    dict(id="MB2", f=CLI,
         old="    if ren_map.is_file() and ren_map.resolve() != Path(labels_path).resolve() and not (",
         new="    if False and ren_map.is_file() and ren_map.resolve() != Path(labels_path).resolve() and not (",
         t=[T_S1Q], note="another renumbered map without its journal does not hold the folder"),
    dict(id="MN2", f=CLI, old='    if scans and confirm and found and found["how"] != "journal":',
         new='    if scans and confirm and found and found["how"] == "predict_record":', t=[T_M1],
         note="a map known by its name alone is renumbered further"),
    dict(id="MJ3", f=CLI, old="    seg_dir = seg_json.parent if seg_json is not None else None          # predict's folder",
         new="    seg_dir = None          # predict's folder", t=[T_MJ3],
         note="a renumbering does not look in predict's folder"),
    # m-E: the second pass and the chain prefix
    dict(id="ME1", f=CLI, old="        for i, e in enumerate(earlier):", new="        for i, e in enumerate(earlier[:1]):",
         t=[T_MID, T_S1], note="only the newest earlier entry matched (an older intermediate map unknown)"),
    dict(id="ME2", f=CLI, old="                older = earlier[i + 1:]", new="                older = []",
         t=[T_MID, T_S1], note="the chain prefix without its older entries"),
    dict(id="ME3", f=CLI, old='                        "folder": folder, "later": doc["event_id"]}',
         new='                        "folder": folder, "later": None}', t=[T_MID],
         note="the later event not named (the general refusal instead)"),
    dict(id="ME5", f=CLI, old='"holds it, and the analysis records the renumbering" if found.get("later") else',
         new='"holds it, and the analysis records the renumbering" if False else', t=[T_MID],
         note="the console does not say it is a map between two renumberings"),
    dict(id="ME7", f=CLI, old="    for folder in dict.fromkeys(folders):             # an intermediate map of a chain",
         new="    for folder in (out.resolve(),):             # an intermediate map of a chain", t=[T_MID],
         note="the second pass looks in the output folder only"),
    # m-F, the moved mkdir
    dict(id="MF2", f=CLI,
         old="""+ ("removed from meshes/ in this folder, in the analysed map's and in predict's; " if removed else "")""",
         new="""+ ("removed from meshes/ in this folder, in the analysed map's and in predict's; " if True else "")""",
         t=[T_MESH, T_S1], note="the console claims a removal when none happened"),
    dict(id="MK2", f=CLI,
         old='''    if scans and confirm and found and found["how"] != "journal":''',
         new='''    out.mkdir(parents=True, exist_ok=True)\n    if scans and confirm and found and found["how"] != "journal":''',
         t=[T_NOF], note="the output folder made before the journal-missing refusal"),
]
