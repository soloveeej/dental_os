# Fix map for review 9 (the author's claims - verify them, do not trust them)

Code: packages/dental-ct, 0.2.0.dev9, uncommitted on b73518b. Line numbers drift; search by name.

| finding | what the author says was done | where | test that should pin it |
|---|---|---|---|
| S1 | update_outputs: each folder in its own try (OSError, RuntimeError, ValueError, KeyError, TypeError) -> `failed` as "path (ExceptionType)", the rest go on; the console names each; the same age given again ("kept") runs the propagation again | doctor_age.update_outputs; cli._doctor_age_check (kept path), cli._reach_outputs | test_a_folder_that_fails_is_named_and_the_same_age_again_finishes_the_rest |
| S2 | predict notes each folder with the configuration it ran under (`config`: resolved path or null); a folder is judged under its own configuration if it still loads and matches the record's provenance.configs, and under the command's; a block of either holds; a folder whose own configuration is not found / not matching is named; --config help | doctor_age._judges, note_output_folder; predict.py (note call); cli --config help | test_a_folder_is_judged_under_the_configuration_predict_ran_under |
| S3 | the "what lies elsewhere" warning always printed (copies of predict folders: predict again; analyses / meshes elsewhere: analyze / meshes again); a missing folder: predict again if moved; read_outputs gives a state (ok / absent / unreadable / foreign) and the console says what a non-ok state means | cli._reach_outputs; doctor_age.read_outputs | test_without_a_list_of_this_study_s_folders_the_console_says_so; test_the_list_of_predict_s_folders_is_this_study_s_and_keeps_entries_with_a_path; test_a_late_age_of_the_doctor_reaches_predict_s_folders |
| S4 | withdraw only predict's own map (labels file digest == record's labels_sha256); an edited map: not rewritten, its record untouched, its analysis files removed, the folder named | doctor_age.update_outputs | test_an_edited_map_keeps_its_numbers_and_a_map_without_sides_has_none_to_withdraw |
| m1 | a map without sides (orientation unconfirmed): skipped - nothing withdrawn, analysis files kept; _age_block includes a block under an unknown age (basis age_unknown) | doctor_age.update_outputs, _age_block | same test; test_an_age_block_and_what_the_console_shows_of_a_noted_folder |
| m2 | age-units: patient keys = PatientID (spaces removed, casefold) and normalised name + ISO birth date; union-find; counting fewer is the safe side | age_units._keys, patient_count | test_age_units_counts_a_child_once_and_leaves_out_exports_de_identified_elsewhere |
| m3 | age-units skips studies of exports de-identified elsewhere (counted apart, noted) | age_units.check_export; cli.cmd_age_units | same test |
| m4 | band label and the minimum from the configuration in force (age-units --config) | age_units.band_label, verdict; cli.cmd_age_units | test_age_units_judges_under_the_configuration_given; test_the_check_of_the_device_rule_needs_children_of_18_to_100_months_and_no_discrepancy |
| m5 | not changed: a question for the user (Q1 below) | - | - |
| m6 | exact names only: ANALYSIS_FILES + fusion regex; meshes by `{stem}_{label_name(v)}.stl`; the colour table is kept while another study's numbered map (segmentation.json mask_variant fdi) shares the folder | doctor_age.analysis_files; predict.withdraw_numbers | late-age test (lists `mine` / `theirs`, colours) |
| m7 | a linked fusion folder or meshes folder is not followed | doctor_age._inside, analysis_files; predict.withdraw_numbers | unit test above (fusion); S1 test (meshes link) |
| m8 | noted paths shown with non-printable characters as "?" | cli._shown | unit test above |
| m9 | "other voxels" folders get a remedy (predict again); the elsewhere warning is always printed | cli._reach_outputs | test_a_lifted_age_block_tells_to_predict_again_and_other_voxels_are_left |
| m10 | migrate counts each unverified study once (a set): sidecars, exports read again (also for orphan rows), orphan rows from the row; a dry run says "would be written" | migrate._migrate, read_again | v2 test (dry run), orphan test, de-identified test |
| m11 | not changed: a question for the user (Q2) | - | - |
| m12 | the list is written only for clinic and phantom studies | predict.py | (no test with an open-dataset name) |
| m13 | README: check-config sentence, deleted files, list states, unsided maps, configuration; `who` = confirm-orientation for confirm-orientation --age (log prefix and numbers_withdrawn text); superseded_by dropped on withdrawal; the replace-age test docstring. Placeholders REVIEW9_RESULT and the «Перевірено» numbers are filled at commit; the root README table is a separate root: commit | README.md, cli, predict | late-age test (superseded_by) |
| m14 | tests for the 15 survivors (AU7, CL3, CL8, DA1, DA2, DA8, DA11, DA13 -> 018Y in the lifted-block test, DA14, DA15, DA16, MI3, MI6, VM1 in test_deface, PA1 in test_v0_fixes) | tests | the author's mutants: scratchpad/fixcheck/mutants_age5.py, results5.json |

Questions left for the user (not answered by the author): Q1 (m5) should check-config enforce the 36-children check
through a structured record; Q2 (m11) was dev8's migrate run on clinic data; Q3 should migrate's unverified also
withdraw numbers in predict folders; Q4 moved / copied predict folders - warning enough or refuse; Q5 which
configuration decides (the author: both, a block of either holds); Q7 count studies exported later than their study
date.
