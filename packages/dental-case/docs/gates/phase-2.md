# Gate record — phase 2 (one coordinate system)

Status: **closed on 2026-12-01 under the user's standing instruction of 2026-11-30** (`docs/decisions.md`: a gate
closes on its criteria, the independent review and its re-check, with their findings fixed; the user no longer
confirms each gate). Written 2026-12-01, after the independent review of 30.11, its fixes, the re-check of the fixes,
the second re-check, the check of its fixes, its re-check and the targeted re-check of those fixes.

## Criteria (approved with step 0b, `docs/gates/README.md`; numbers answered on 30.11)

| Criterion | Evidence | Status |
| --- | --- | --- |
| Synthetic: every planted substitution, mirroring, stale and undated study is caught — "at most k misses out of n", with decision Р-14 | k = 0 (answered 30.11). Three synthetic cases run with the real dental-ct on its own phantom (below, "Planted faults"): 24 kinds of planted fault, each caught by the test named; 0 missed | done |
| Registration error at known points ≤ [PARAM] mm | answered 30.11: the platform's own arithmetic on dental-ct's numbers reproduces them within their rounding (`frames.POINT_TOL_MM`, 0.01 mm) - measured on the final code at worst 0.000811 mm at the points, 1.157e-06 in the rotation of the round trip, 0.0 mm in its translation, over the 13 registrations of the three cases (146 teeth); dental-ct's own error at its phantom's known transform is reported as the module's number, not bounded by the platform (below) | done |
| The list of deliberate breakages "N of N" | `scripts/breakages_phase2.py`: 190 of 190 caught (below); the earlier phases' on the final code: phase 1a 12 of 12 caught, phase 1b 51 of 51 caught | done |
| Independent review by a separate agent | 30.11: 4 critical, 8 major and 12 minor findings, 21 of its 25 mutations surviving; all fixed on 01.12 (decisions Д-9…Д-20) | done |
| Re-check of the fixes | 01.12, rounds by separate agents until one found nothing critical or major: the re-check (4 major, 8 minor new findings; Д-21…Д-30), the second re-check (1 major, 6 minor; Д-31…Д-33), the check of its fixes (7 minor, 4 nits; Д-34…Д-40), its re-check (2 minor, a gap of the tests, 4 nits; Д-41…Д-44), the targeted re-check (a nit and a gap of the tests; Д-45); every finding fixed | done |
| The user's confirmation | replaced by the standing instruction of 30.11 (`docs/decisions.md`) | — |

Commands and results (2026-12-01, on the final code `54501b7`: each run in a fresh copy of the commit made by
`git archive`, with a fresh `DENTAL_CASE_PHASE2_CACHE`, the repository's environment importing the copy's code
through `PYTHONPATH` (checked); the breakages of phase 2 in one copy, those of phases 1a and 1b in another, since a
breakage changes its copy's source while its tests run; the repository tests also in the clean working tree at the
same commit):

```
DENTAL_CASE_PHASE2_CACHE=<fresh folder> python -m pytest packages/dental-case/tests -q   ->  442 passed in 629.90s (0:10:29)
python -m pytest tests -q                       (the copy)                    ->  80 passed, 2 skipped, 128 warnings in 119.89s (0:01:59)
python -m pytest tests -q                       (the working tree at 54501b7) ->  82 passed, 128 warnings in 133.83s (0:02:13)
python3 -I packages/dental-case/scripts/breakages_phase2.py <copy>            ->  190 of 190 caught
python3 -I packages/dental-case/scripts/breakages_phase1a.py <other copy>     ->  12 of 12 caught
python3 -I packages/dental-case/scripts/breakages_phase1b.py <other copy>     ->  51 of 51 caught
```

A first final run, on `463217d`, caught 189 of the 190 breakages of phase 2 (12 of 12 of phase 1a, 51 of 51 of phase
1b; the package suite 441 passed, the repository tests 80 passed and 2 skipped in the copy, 82 passed in the working
tree): «section 5: an analysis its module withholds arbitrates the side» was held by no test any more, since the same
withholding keeps the registration's numbers out (Д-32) and so no link showed the difference. Commit `54501b7` adds the
test that holds it (`docs/decisions.md`); every run above was made again on that commit.

`DENTAL_CASE_PHASE2_CACHE` keeps the made phantom scans and the three run cases between runs; each test run copies
them and builds the case again with the code under test. The 128 warnings come from the repository's other tests, as
at the phase 1b gate; in a copy made by `git archive` two repository tests skip (`tests/test_guard_private_files.py`:
not a git checkout; `tests/test_seg_photo_contract.py`: dental-photo has no environment there), and in the working
tree both pass. Other packages' tests were not run: no other package changed. Every copy was compared with a fresh archive
of its commit after the runs (no breakage left behind).

How the runs were made: the environment restarted more than once during the phase; a run stopped that way once left
a breakage applied in the working tree (an orchestrator file, found by `git status` and restored with `git checkout`).
Since then every breakage and every final run is made in a copy of the commit, never in the working tree, and the
working tree is checked clean after each.

## What runs in phase 2

| Step | Command | In the synthetic cases of the tests |
| --- | --- | --- |
| a CBCT study | dental-ct `confirm-age`, then `analyze --image --labels --study-id phantom:<study> --out --no-figures --mode research` | done on dental-ct's own phantoms (`dentalct.synthetic.make_phantom`, spacing 0.7 mm, its record beside the renamed volume): the main CBCT, the germ CBCT, and the main phantom in a volume that holds the lower jaw alone |
| each scan visit with each CBCT (the fusion) | the same `analyze` with `--scan <folder>`: per jaw the visit's one PLY mesh and the dental-seg document of that mesh; never `--renumber-from-scan`; once the clinician has declared the stage and the age at both studies | done for the five visits of the main case, the one of the germ case and the two of the field-of-view case; the analysis and planner of each run are the study's own, byte for byte |
| dental-seg | `predict` with a registered model | not run (no registered weights, rule 9): the scans' documents are dental-seg's own, written by `dentalseg import-v1` from the phantom's labels (`--status labeled`; `auto` for one visit) |

## Planted faults (`tests/test_registration.py`; every test parameter set inside the tests, the shipped file sets none)

The main case: the CBCT phantom "asym" (missing 18, 28, 48, 46, 36, 34, 35; 38 erupted) and five scan visits made
from the phantoms' crowns moved by known rigid transforms (`scripts/make_phantom_scans.py`). The germ case: the
same phantom with dental-ct's impacted 38 and a successor germ beyond 44, and one visit. The field-of-view case: the
main phantom in a volume that holds the lower jaw alone, the right visit and a visit of the lower jaw with 43 moved
0.8 mm and 33 moved 2.0 mm along their buccal direction.

| Planted fault | Caught as | Test |
| --- | --- | --- |
| a scan of another anatomy (14, 24 missing; 34, 35 present) under the case's pseudonym | both jaws `pair_inconsistent`, a `tooth_presence` contradiction per tooth with both sources and both days, the visit not merged | `test_a_scan_of_another_anatomy_is_pair_inconsistent_with_a_contradiction_per_tooth`, `test_a_contradicted_or_waiting_pair_is_never_merged` |
| a mirrored scan carrying mirrored numbering | lower jaw `laterality_conflict` and `pair_inconsistent` with a `laterality` contradiction - found also while a contradiction, the module or a missing declaration withholds its numbers, and with the CBCT's analysis refused (Д-35, Д-43); upper `laterality_not_cross_checked` with `mirror_not_excluded`; neither merged; the mirrored numbers the CBCT lacks «не суміщено» | `test_a_mirrored_scan_with_mirrored_numbering_is_never_geometric`, `test_a_side_contradiction_is_found_whatever_withholds_the_numbers`, `test_a_side_contradiction_needs_no_analysis_of_the_cbct` |
| the symmetric upper arch of the right scan | `laterality_not_cross_checked`, `mirror_not_excluded`, not merged (awaiting the clinician) | `test_the_right_scan_is_geometric_in_its_lower_jaw_and_waits_in_its_symmetric_upper_jaw` |
| the shipped parameters (no bound set); one bound set alone; a crown fit without its p95 | every residual, gap and closure «не оцінено»; the identity not assessed (`residual_not_assessed`, Д-31): every pair waits for the clinician, none is merged, no link is `geometric`; the tooth map says «не розміщено в 3D» with the link's reasons and the inventory lists each such registration (Д-37) | `test_unset_parameters_leave_every_link_short_of_geometric`, `test_without_its_crown_fit_assessed_the_identity_is_not`, `test_a_crown_fit_assessed_in_part_leaves_the_identity_not_assessed`, `test_the_tooth_map_and_the_inventory_say_which_registrations_are_not_placed`, `test_a_registration_whose_jaw_another_places_says_so` |
| a scan document nobody reviewed (`auto`) | `scan_document` failed, `approximate` | `test_a_scan_document_no_person_reviewed_keeps_its_links_approximate` |
| a CBCT whose side dental-ct does not confirm | no patient frame, every link semantic, «сторону не підтверджено» | `test_a_cbct_whose_side_dental_ct_does_not_confirm_arbitrates_nothing` |
| side evidence in a chain; two confirmed CBCTs | the chain refused; the patient frame ambiguous, nothing placed | `test_side_evidence_does_not_go_round_in_a_chain`, `test_two_cbcts_whose_sides_their_module_confirms_leave_the_patient_frame_ambiguous` |
| a stale study (older than the test bound) | its layer's age check failed; a pair's gap above its bound fails `time` | `test_the_layers_on_a_day_take_the_latest_dated_study_and_leave_out_the_undated`, `test_the_time_between_the_two_studies_of_a_pair` |
| an undated study, one whose date a contradiction withholds, two studies of one day | «дата невідома», out of the choice; `time` not assessed; no study chosen of a tied day | the layer tests above, `test_a_study_whose_date_a_contradiction_withholds_takes_no_part_in_the_choice`, `test_a_date_a_contradiction_withholds_leaves_the_cbct_layer_too`, `test_the_layers_of_one_day_are_never_a_choice_the_platform_makes` |
| a scan visit or a CBCT without its declared dentition stage or age | the fusion waits; a registration made before compares nothing, places and lists no number, and its numbers are not shown | `test_the_fusion_waits_for_the_scan_visits_stage_and_age`, `test_numbers_without_the_clinicians_stage_and_age_are_compared_placed_and_listed_by_nobody`, `test_no_number_of_a_registration_whose_numbers_are_withheld_is_shown_on_the_page` |
| a registration resting on a result its module withholds whole, one a contradiction withholds, one with no scan result or analysis of the case | compares nothing (identity and common teeth not assessed), in no tooth map, no tooth contradiction, no number on the page (its checks name no tooth); a CBCT whose analysis is withheld defines no patient frame and arbitrates no side; the inventory names what the tooth map leaves out | `test_a_registration_resting_on_numbers_nobody_may_use_compares_none`, `test_the_contradictions_of_a_registration_come_only_from_numbers_that_may_be_used`, `test_the_page_shows_no_number_of_a_registration_a_contradiction_withholds`, `test_the_checks_of_a_registration_whose_numbers_are_withheld_name_no_tooth`, `test_the_inventory_names_what_the_tooth_map_leaves_out`, `test_the_merge_names_no_cbct_it_does_not_rest_on`, `test_a_cbct_whose_analysis_a_contradiction_or_its_module_withholds_defines_no_patient_frame`, `test_an_analysis_its_module_withholds_arbitrates_no_side` |
| a crown fit above its bound (test bound) | `residual` failed, a cause of the identity, `approximate` | `test_a_crown_fit_above_its_bound_keeps_the_edge_approximate_and_is_a_cause` |
| a tooth moved between the studies (field-of-view case: 43 by 0.8 mm, 33 by 2.0 mm) | dental-ct measures 0.80 and 2.03 mm and flags both; 43 drawn with its own transform, `approximate`, with dental-ct's move on the page; 33, on no CBCT tooth, «не суміщено»; with a p95 bound below the jaw's 1.579 mm, `pair_inconsistent` | `test_a_tooth_moved_between_the_studies_is_measured_by_dental_ct_and_never_placed_geometric` |
| a CBCT whose field of view holds one jaw (field-of-view case) | the other jaw not registered and not compared (dental-ct: out of its field of view), not placed; the jaw in view merged (test bounds); a scan tooth the CBCT lacks where dental-ct does not assess the missing teeth is no difference; placed jaws with no tooth: «жоден зуб не суміщено», after a waiting pair's reason (Д-33, Д-39); beside a merge shown through another jaw, the toothless jaw's level with its notice (Д-41) | `test_a_jaw_out_of_the_cbcts_field_of_view_is_not_compared_and_the_other_jaw_is_placed`, `test_a_scan_tooth_the_cbct_lacks_where_dental_ct_does_not_assess_the_missing_teeth_is_no_difference`, `test_the_merge_says_no_tooth_is_registered_when_the_placed_jaws_hold_none`, `test_a_merge_with_nothing_placed_takes_the_first_reason_that_holds`, `test_a_toothless_jaw_beside_a_merge_shown_carries_its_level_and_notice` |
| a cycle above its closure bound | its edges, their registrations and teeth `approximate` | `test_a_cycle_above_its_closure_bound_is_never_geometric` |
| a CBCT in open-mouth position | occlusal values not assessed; the jaws placed «як у дослідженні» with its state | `test_occlusal_values_stay_not_assessed_and_the_jaws_are_placed_as_in_the_cbct` |
| the quadrant dental-ct withholds (germ case); a jaw whose every number it withholds | its teeth «не суміщено» (`numbering_withheld`), out of the identity and of the tooth map's CBCT holders; nothing compared is `not_assessed` (`teeth_compared=0`), the jaw not merged | `test_the_quadrant_dental_ct_withholds_is_neither_placed_nor_compared`, `test_a_jaw_whose_every_number_dental_ct_withholds_is_neither_compared_nor_merged` |
| an impacted CBCT tooth the scan lacks (germ case) | identity `not_assessed`, the jaw not merged | `test_a_below_plane_tooth_of_the_cbct_is_no_cause_and_no_consistency` |
| a contradiction through another fusion of the same scan visit and CBCT; one jaw's dental-seg mirror sign | the jaw stopped; the sign is that jaw's only | `test_a_contradiction_through_another_fusion_of_the_same_pair_stops_the_jaw`, `test_every_registration_of_a_pair_is_weighed_and_a_cbct_contradiction_stops_its_pairs`, `test_one_jaws_mirror_sign_of_dental_seg_is_that_jaws_only` |
| a scan-frame point off by five times the module's rounding; a tooth missing from the scan-frame file | `arithmetic` failed | `test_a_scan_frame_point_off_by_more_than_the_rounding_fails_the_arithmetic`, `test_a_tooth_that_would_be_placed_but_the_arithmetic_did_not_check_fails_it` |
| a document of the other jaw named for a jaw | no pairing, no transform | `test_a_document_of_the_other_jaw_is_never_paired` |
| two meshes of one jaw; an OBJ mesh; a welded document; a visit without a document | the fusion blocked (`inputs_ambiguous`, `scan_mesh_format`, `scan_mesh_welded`, `dependency_not_done`) | `test_two_meshes_of_one_jaw_in_a_visit_are_ambiguous`, `test_a_mesh_dental_ct_would_not_read_as_dental_seg_labelled_it_blocks_its_visit`, `test_a_welded_document_blocks_its_visit`, `test_without_a_dental_seg_document_the_fusion_waits` |
| a fusion run whose analysis is not the study's; whose fusion file is refused; a failed run; a jaw dental-ct could not register | the step failed; a failed run's files stay in the case, refused (`run_failed`), and enter no registration; a jaw that did not register `pair_inconsistent` (`jaw_not_registered`), also when dental-ct withholds its fusion whole for that failure (Д-36) | `test_a_fusion_run_whose_analysis_is_not_the_studys_is_not_taken`, `test_a_fusion_run_whose_fusion_the_platform_refuses_is_no_fusion`, `test_a_failed_fusion_run_stays_in_sight_and_enters_no_registration`, `test_a_jaw_dental_ct_could_not_register_is_a_cause_when_its_fusion_is_withheld_whole` |
| a level, check, outcome, mark or tooth level written into the document | refused by the parser | `test_a_level_check_or_outcome_written_into_the_document_is_refused` |

And the right case with every test parameter set: its lower jaw `geometric` (the asymmetric arch: dental-ct's
mirrored copy fits worse), 8 of its 11 teeth `geometric` and the 3 dental-ct flags as moved `approximate`; its upper
jaw not merged; the visit of one jaw `geometric`. With the shipped parameters none of them is merged (Д-31).

## dental-ct's own error at its phantom's known transforms (the module's number, measured on the final code)

The fusion's `transform_scan_to_cbct` composed with the true CBCT → scan transform of `made.json` (the identity if
the module were exact), at the CBCT crown centres of the jaw's own teeth (the two teeth moved on purpose left out;
dental-ct 0.2.0.dev11, spacing 0.7 mm):

| Visit | Jaw | Turn | At the origin | At the jaw's crown centres: max (median) | dental-ct's crown fit: median, p95 |
| --- | --- | --- | --- | --- | --- |
| right | upper | 0.280° | 0.245 mm | 0.372 (0.290) mm, 14 teeth | 0.276, 0.516 mm |
| right | lower | 0.365° | 0.301 mm | 0.448 (0.389) mm, 11 teeth | 0.278, 0.449 mm |
| right, auto document | upper | 0.273° | 0.246 mm | 0.372 (0.290) mm, 14 teeth | 0.277, 0.52 mm |
| right, auto document | lower | 0.366° | 0.301 mm | 0.448 (0.389) mm, 11 teeth | 0.281, 0.447 mm |
| another anatomy | upper | 0.285° | 0.253 mm | 0.384 (0.299) mm, 14 teeth | 0.274, 0.544 mm |
| another anatomy | lower | 0.354° | 0.302 mm | 0.443 (0.387) mm, 11 teeth | 0.279, 0.45 mm |
| one jaw | lower | 0.372° | 0.301 mm | 0.449 (0.389) mm, 11 teeth | 0.28, 0.449 mm |
| germ case | upper | 0.280° | 0.245 mm | 0.372 (0.290) mm, 14 teeth | 0.276, 0.516 mm |
| germ case | lower | 0.415° | 0.292 mm | 0.457 (0.399) mm, 11 teeth | 0.278, 0.448 mm |
| field of view, right | lower | 0.369° | 0.301 mm | 0.448 (0.388) mm, 11 teeth | 0.278, 0.449 mm |
| field of view, two teeth moved (43, 33 left out) | lower | 0.379° | 0.306 mm | 0.458 (0.348) mm, 9 teeth | 0.291, 1.579 mm |

The mirrored visit has no true transform (a reflection is no rigid transform); the upper jaws of the field-of-view
case are out of the volume (no transform). At this grid dental-ct also flags teeth of these scans, which have no true
movement, as "tooth position differs between CBCT and scan" (their own turn 2-10°, its flag above 2°): they are drawn
`approximate`.

## Deliberate breakages (`python3 -I packages/dental-case/scripts/breakages_phase2.py .`)

Each breakage is applied to the source, the tests that hold its control run (stopping at the first failure), and the
file is restored; on the final code (a breakage of the orchestrator, the intake or the manifest runs on cases made
anew; any other on copies of the cached ones):

| Breakage | Caught |
| --- | --- |
| frames: a mirror (determinant -1) taken as rigid | caught |
| frames: the orthonormality check off | caught |
| frames: the last-row check off | caught |
| frames: the finiteness check off | caught |
| frames: the inverse made the transpose of the whole matrix | caught |
| frames: a module's round trip given the forward matrix twice | caught |
| frames: a path walks across the two bodies | caught |
| params: a test value allowed in the shipped file | caught |
| registration: an unset residual bound read as passed | caught |
| registration: the closure check off | caught |
| registration: a closure with its bound unset read as passed | caught |
| registration: a cycle does not lower its registration (review C3) | caught |
| registration: a cycle closed at the other body's teeth | caught |
| registration: a level raised with a check missing | caught |
| registration: a level written in the document is not compared | caught |
| section 5: fewer than three common teeth pass | caught |
| section 5: the common teeth counted with the numbers dental-ct withholds (re-check 1) | caught |
| section 5: the documents given not part of the hashes check (re-check gap 7) | caught |
| section 5: a fusion without the scan's document passes | caught |
| section 5: a document nobody reviewed passes | caught |
| section 5: a scan in other units passes | caught |
| section 5: a warning of dental-ct the platform does not know passes | caught |
| section 5: the scan files read are not compared with those given | caught |
| section 5: the documents read are not compared with those given | caught |
| section 5: a fusion the platform did not run passes its hashes | caught |
| section 5: an undetermined mirror check passes | caught |
| section 5: dental-ct's orientation warning ignored | caught |
| section 5: dental-seg's and dental-ct's mirror flags ignored | caught |
| section 5: dental-seg's flags not read pass the mirror check | caught |
| section 5: an unconfirmed CBCT side passes | caught |
| section 5: an analysis its module withholds arbitrates the side | caught |
| section 5: a crown fit above its bound passes | caught |
| section 5: an inconsistent pair passes its identity | caught |
| section 5: the arithmetic's problems pass | caught |
| section 5: a tooth the arithmetic did not check passes it | caught |
| section 5: a point beyond the modules' rounding is not a problem | caught |
| section 5: a scan-frame tooth missing from the fusion is not a problem | caught |
| section 5: a point missing from the planner is not a problem | caught |
| section 6: the tooth sets not compared | caught |
| section 6: dental-ct's numbering disagreements ignored | caught |
| section 6: a below-plane tooth counted as missing from the scan | caught |
| section 6: a below-plane tooth missing from the scan read as consistent | caught |
| section 6: a scan tooth whose absence dental-ct does not assess counted as a difference (Д-21) | caught |
| section 6: a scan tooth dental-ct cannot see read as consistent (Д-21) | caught |
| section 6: a jaw dental-ct cannot see read as a difference (Д-21) | caught |
| section 6: an analysis without what the comparison needs compared | caught |
| section 6: numbers compared without the clinician's stage and age (re-check 2) | caught |
| section 6: nothing left to compare read as consistent (re-check 1) | caught |
| section 6: a jaw that did not register is no cause (re-check gap 5) | caught |
| section 6: the identity assessed without its crown fit (Д-31) | caught |
| section 6: numbers nobody may use compared (second re-check 2) | caught |
| section 6: a registration with no scan result or analysis compared (second re-check 2) | caught |
| section 6: a result its module withholds whole compared (second re-check 3) | caught |
| section 6: a result a contradiction withholds compared (second re-check 2) | caught |
| section 5: the common teeth assessed on numbers nobody may use (second re-check 2) | caught |
| section 6: tooth contradictions from a result a declaration contradiction withholds (second re-check 2) | caught |
| section 6: the declarations' contradictions not passed to the registrations' (second re-check 2) | caught |
| page: a registration's numbers shown while they are withheld (second re-check 1) | caught |
| page: the residuals of the numbers dental-ct withholds shown (second re-check 1) | caught |
| capabilities: no tooth registered said to be data missing (second re-check 5) | caught |
| section 5: a withheld registration's arithmetic names its teeth (third check 1) | caught |
| section 5: a jaw that did not register counts its common teeth while its numbers are withheld (third check 1) | caught |
| section 6: tooth contradictions from a result its module withholds whole (third check 6) | caught |
| section 6: a side contradiction dropped with the numbers (third check 2) | caught |
| section 6: a jaw dental-ct could not register hidden by its fusion's withholding (third check 3) | caught |
| section 5: a crown fit without its p95 assessed (third check 6) | caught |
| section 5: a crown fit with one bound unset passes (third check 6) | caught |
| page: the tooth map says nothing of a registration whose jaw is not placed (third check 4) | caught |
| capabilities: the inventory lists a registration not placed without its link (third check 4) | caught |
| capabilities: the inventory leaves a registration out without a word (third check 4) | caught |
| capabilities: the inventory reads not the CBCT's declarations (third check 7) | caught |
| capabilities: the inventory names not a CBCT analysis a contradiction withholds (third check 7) | caught |
| capabilities: the inventory names not a CBCT analysis its module withholds (third check 7) | caught |
| capabilities: a toothless jaw's level not named (third check 5) | caught |
| capabilities: no tooth registered said before a pair that waits (third check 6) | caught |
| capabilities: a toothless jaw's level counts not for the notices (last check 1) | caught |
| capabilities: the merge names a CBCT it does not rest on (last check 2) | caught |
| capabilities: the inventory names a registration that holds no tooth (last check 4) | caught |
| section 6: a side contradiction waits for the CBCT's analysis (last check 3) | caught |
| capabilities: a toothless geometric jaw's level counts not for the notices (targeted re-check M1) | caught |
| capabilities: the inventory leaves out a registration whose teeth are all not registered (targeted re-check M2) | caught |
| section 6: a side contradiction of a jaw dental-ct could not register (targeted re-check 1) | caught |
| section 6: the numbers dental-ct withholds compared (review C4) | caught |
| section 6: a tooth difference merged without a contradiction | caught |
| section 6: a numbering contradiction names neither study | caught |
| section 6: a contradiction across a registration withholds the studies' own results | caught |
| section 7: laterality_not_cross_checked read as agreed | caught |
| section 7: a side derived from a cross-check arbitrates | caught |
| section 7: a side mark on a set whose side is not confirmed | caught |
| section 7 (П-16): the patient frame from a CBCT whose side is not confirmed | caught |
| section 7 (П-16): the patient frame from an analysis its module withholds (re-check gap 3) | caught |
| section 7 (П-16): the patient frame from an analysis a contradiction withholds (re-check 6) | caught |
| section 7: one jaw's mirror sign of dental-seg given to both jaws (re-check 5) | caught |
| section 7: a mirror warning of the scan path no document carries given to no jaw (re-check 5) | caught |
| section 7: dental-seg's own mirror flags make no laterality contradiction (re-check gap 2) | caught |
| section 7 (П-16): the first of two confirmed CBCTs taken | caught |
| teeth: a tooth that is not registered drawn in place | caught |
| teeth: a tooth above its jaw's level | caught |
| teeth: a crown on another CBCT tooth placed | caught |
| teeth: a crown on no CBCT tooth placed | caught |
| teeth: a flag the platform does not know ignored | caught |
| teeth: a crown fit dental-ct flags alone placed | caught |
| teeth: a tooth dental-ct finds moved placed at its jaw's level | caught |
| teeth: what dental-ct limits of a tooth read as nothing | caught |
| teeth: a number dental-ct withholds placed | caught |
| teeth: the quadrants of dental-ct's fusion not read | caught |
| tooth map: the numbers dental-ct withholds listed | caught |
| links: a stopped pair merged | caught |
| links: a pair a contradiction withholds merged | caught |
| links: a pair that waits for the clinician merged | caught |
| links: a contradiction of another visit stops every pair of the CBCT | caught |
| links: a link contradiction through another fusion of the pair ignored (re-check 4) | caught |
| links: only the best edge's registration of the pair weighed (re-check 4) | caught |
| links: a contradiction on the scan's own result does not stop its pair (re-check gap 1) | caught |
| links: a CBCT a contradiction withholds linked as one whose side is not confirmed (re-check 6) | caught |
| tooth map: the numbers of a study without its stage and age listed (re-check 2) | caught |
| tooth map: the numbers of a result a contradiction withholds listed (re-check 6) | caught |
| tooth map: a result its module withholds whole holds its numbers (re-check gap 4) | caught |
| tooth map: a registration without its studies' stage and age listed (re-check 2) | caught |
| time: a layer on the very day of its study left out (re-check gap 6) | caught |
| registration: a planner file without points paired (re-check 7) | caught |
| capabilities: a jaw placed with none of its teeth makes the merge (re-check 1) | caught |
| capabilities: a merge without its scan visits' stage and age (re-check 2) | caught |
| orchestrator: a fusion run without the scan visit's stage and age (re-check 2) | caught |
| manifest: a failed run's files taken (re-check 3) | caught |
| build: a failed run's file taken (re-check 3) | caught |
| manifest: the intake's module files not part of what a run starts from (re-check 8) | caught |
| page: a document its parser refuses shown (re-check 9) | caught |
| page: the residuals not shown (re-check 10) | caught |
| links: the builder derives before it finds the contradictions | caught |
| links: every scan link said to agree | caught |
| links: an ambiguous scan frame placed | caught |
| links: an approximate edge taken before a geometric one | caught |
| links: a CBCT with no accepted result linked as one with a result | caught |
| frames: a scan frame of two meshes defined | caught |
| frames: dental-seg's unsettled orientation read as settled | caught |
| pairing: another module version's analysis paired | caught |
| pairing: a document of the other jaw paired | caught |
| parser: a pairing of another volume let through | caught |
| parser: a jaw of a fusion left out of the registrations | caught |
| section 3: an edge across both bodies (the lower jaw on the cranium) | caught |
| section 3: the occlusion of a visit linked as geometric | caught |
| section 3: the jaws placed as in the bite, not in the CBCT's own mandible state | caught |
| section 8: the gap between a pair not bounded (review M8) | caught |
| section 8: a date a contradiction withholds read | caught |
| section 8: an undated study chosen for a day | caught |
| section 8: a date a contradiction withholds still chosen for a layer | caught |
| section 8: one of two studies of a day chosen silently | caught |
| section 8: an undeclared day guessed | caught |
| section 8: the photo's own day against the declaration not compared | caught |
| section 9: a contradiction across a registration does not withhold what reads the links | caught |
| section 9: the tooth inventory read without the link contradictions | caught |
| section 9: a CBCT's age contradiction leaves its fusion shown | caught |
| section 9: a jaw short of geometric not marked on the output | caught |
| section 9: teeth capped below a geometric jaw not marked on the output | caught |
| section 9: the merge shown with no jaw placed | caught |
| parser: the structure of the registrations not checked | caught |
| parser: other parameters not making a document stale | caught |
| adapters: a transform that is not rigid read | caught |
| adapters: dental-seg's two frames not compared | caught |
| adapters: a tooth flag the platform does not know read as a move | caught |
| adapters: the mesh a document labels not read | caught |
| adapters: dental-seg's units not read | caught |
| adapters: dental-seg's orientation always settled | caught |
| adapters: dental-seg's mirror flags not read | caught |
| adapters: dental-ct's dental_seg_flag not read | caught |
| adapters: dental-ct's possibly_mirrored not read | caught |
| adapters: dental-ct's inventory not read (Д-21) | caught |
| adapters: an analysis without an inventory read as one that assesses both jaws (Д-21) | caught |
| adapters: every tooth of the eruption record below the plane | caught |
| adapters: the numbers dental-ct withholds not read | caught |
| adapters: a warning of dental-ct copied as written | caught |
| adapters: what dental-ct limits of a tooth not read | caught |
| orchestrator: --renumber-from-scan let through | caught |
| orchestrator: the module's own document taken as a person's | caught |
| orchestrator: a document of another mesh staged | caught |
| orchestrator: a welded document staged | caught |
| orchestrator: a mesh of another format than PLY staged | caught |
| orchestrator: one of two meshes of a jaw taken | caught |
| orchestrator: a visit fused without every jaw's document | caught |
| orchestrator: the scan files given not recorded | caught |
| orchestrator: a fusion run's analysis not compared with the study's | caught |
| orchestrator: a fusion run keeps the study's analysis a second time | caught |
| orchestrator: the fusion runs before the study's own analysis is done | caught |
| orchestrator: a fusion run whose fusion is refused taken as done | caught |
| manifest: a day or a mandible state declared after a run drops its results | caught |
| intake: a module's result joins a study of another modality | caught |
| page: an approximate or geometric level shown without its mark | caught |
| page: the patient frame's own CBCT marked as a registration | caught |
| page: a stale case document shown | caught |

## Independent review (01.12.2026) and what was done

A separate agent that wrote none of the code reviewed steps 3-5 of phase 2 read-only, on copies of the repository, on
01.12.2026 from 00:35 to about 01:30 Kyiv time (30.11 in UTC, the date the fixes' commit gives). It ran the 62
breakages of that day (62 of 62 caught) and 25 mutations of its own, of which 21 survived the tests, and reproduced its
findings with scripts on dental-ct's own phantoms (a germ phantom, a visit of one jaw, two meshes of one jaw, an OBJ
mesh). Every finding was fixed on 01.12 (decisions Д-9…Д-20, commit `f3df94e`); every surviving mutation is a breakage
of `scripts/breakages_phase2.py` now.

| No. | Finding | Severity | Fix |
| --- | --- | --- | --- |
| C1 | A pair the modules contradict (`pair_inconsistent`, `laterality_conflict`) or one waiting for the clinician kept an approximate link with a path: the avatar would draw a scan the modules disagree with | critical | Д-9: such a pair, and one an unresolved contradiction stops, keeps a semantic link with its reasons and no path |
| C2 | Teeth dental-ct flags as moved or limits in the scan's frame were placed `geometric`; the mark's words claimed a move | critical | Д-10: placed with their own transform, never above `approximate`; a crown fit flagged alone or a crown on no CBCT tooth «не суміщено»; the mark says what dental-ct says |
| C3 | A cycle above its closure bound lowered its edges, not their registrations and teeth | critical | a registration's level is never above its transform's after the cycles; a tooth never above its jaw |
| C4 | Teeth whose numbers dental-ct withholds (its rule 3.6 quadrant, a limited number) were placed and compared | critical | Д-13: «не суміщено» (`numbering_withheld`), out of the identity and of the tooth map's CBCT holders |
| M5, M6 | The dental-ct contract refused a planner file with `not_assessed` and a fusion of one jaw - dental-ct's own outputs | major | Д-12: contract 0.3.0 |
| M7 | Two meshes of one jaw in a visit: the last by name was fused | major | Д-11: `inputs_ambiguous`; only a PLY is fused |
| M8 | No time condition on a pair | major | Д-15: the `time` check (`scan_cbct_max_gap_days`, unset) |
| M9 | A stale case document was shown | major | Д-18: the page refuses it |
| M10 | dental-ct's `given_fits_better` read as «mirror excluded» and «side agrees» | major | Д-16: the words say what dental-ct's check says; `mirror_not_excluded` a mark of the pair |
| M11 | The tooth inventory available despite unresolved tooth contradictions; the merge for a fusion whose scan the case did not hold | major | Д-17: both read the links |
| M12 | 21 of the review's 25 mutations survived | major | each is a breakage now; the tests made stricter |
| minor | Fail-closed reading (dental-seg's flags or orientation missing, an unknown warning or limit of dental-ct's); the scan's units in the document check; a fusion step whose fusion file is refused; a CBCT frame from a refused result; dental-seg's canonical frame with an unsettled orientation; cycle points across the bodies; the parser's checks of the jaws and of the pairing (volume, labels, module version); two studies of one day chosen silently; the merge's limits; the run basis | minor | Д-19, Д-20 and the fixes named there |

## Re-check of the fixes (01.12.2026) and what was done

The same agent re-checked the fixes on a copy of `f3df94e`: the package's fast suite 401 passed, the combination
test passed, the repository tests 80 passed and 2 skipped (a copy is no git checkout; dental-photo has no environment
there); 17 of the 124 breakages, all caught; 10 mutations of its own, 3 caught. It found C2, C3, M5-M8, M10, M11 and
most minor points fixed, C1, C4, M9, M12 and two minor points partly fixed, and 4 major and 8 minor new findings.
Planting the variants of the brief's section 11 that phase 2 had not planted found one more (Д-21). All were fixed on
01.12 (decisions Д-21…Д-30, commit `e5482b3`):

| No. | Finding | Severity | Fix |
| --- | --- | --- | --- |
| 1 | With every number of a jaw withheld by dental-ct the identity passed and the jaw was merged, resting only on numbers nobody assesses | major | Д-24: nothing compared is `not_assessed` (`teeth_compared=0`); the common teeth count only the numbers not withheld; a jaw placed with none of its teeth makes no merge |
| 2 | The scan's numbers were used and shown without the scan visit's declared stage and age | major | Д-25: the fusion step waits for them; a registration compares nothing and waits; the tooth map lists no number of such a study; the merge names the missing declaration |
| 3 | A failed fusion step still entered the case and placed the jaw | major | Д-26: a failed run's files stay in the case refused (`run_failed`) |
| 4 | A contradiction through another fusion of the same scan visit and CBCT did not stop the jaw | major | Д-27: two fusions of one pair are one pair; the link weighs every registration of the pair |
| 5 | One jaw's dental-seg mirror sign was applied to both jaws (dental-ct reads both jaws as one scan path) | minor | Д-28: the jaw's own, as dental-ct attributes it |
| 6 | The patient frame and the CBCT's link rested on an analysis an unresolved contradiction withholds; the tooth map listed its numbers | minor | Д-29 |
| 7 | The builder crashed on dental-ct's own `not_assessable` planner file beside a fusion | minor | Д-30: such a planner pairs with nothing (`planner_without_points`) |
| 8 | The run basis missed the dental-seg documents a fusion step reads | minor | Д-30: it holds every module file the intake took |
| 9 | The page validated nothing but staleness | minor | Д-30: it refuses a document its parser refuses |
| 10 | The page did not show the residuals per tooth the brief asks for (5.3) | minor | Д-30: each registration's crown fit and each tooth's residual |
| 11 | «пара узгоджена» claimed more than a comparison of tooth sets | minor | «розбіжностей у зубах не знайдено» |
| 12 | Seven of its mutations survived: no test held the scan-side stop, dental-seg's own mirror flags in the contradictions, the module's block of the patient frame's analysis, the tooth map without a withheld result, an unregistered jaw as a cause, a layer on its study's own day, the documents given in the hashes check | minor | each is a test and a breakage now |
| Д-21 | (found by planting a small field of view) A CBCT of one jaw made every pair `pair_inconsistent` with a contradiction per tooth out of view - a claim dental-ct does not make | major | what dental-ct's inventory does not assess is no difference: `not_assessed`, for the clinician |

## Second re-check (01.12.2026) and what was done

A second separate agent, which wrote none of the code, re-checked the fixes on a copy of `e5482b3`: the package's fast
suite 418 passed, every combination passed, the repository tests 80 passed and 2 skipped (not applicable to a copy);
39 of the 157 breakages of phase 2 (all those of the re-check and of Д-21, and six others), 12 of 12 of phase 1a and
the 8 of phase 1b that touch the changed code - all caught; 9 mutations of its own, 2 caught; the outputs of the 764
synthetic cases of the combination test the same as before but for the intended changes. It found no false merge, items
1, 3-9 and 11-12 of the re-check and Д-21…Д-23 fixed, items 2 and 10 partly, and 1 major and 6 minor new findings. All
were fixed on 01.12 (decisions Д-31…Д-33, commit `32da9ec`; the root `docs/architecture.md`, `b939baf`):

| No. | Finding | Fix |
| --- | --- | --- |
| 1-4 | A registration's numbers were used where they are withheld: the page listed by number the teeth of a registration whose numbers the tooth map withheld, and the residuals of the numbers dental-ct withholds; a fusion that a contradiction or its module withholds, or with no scan result of the case, compared its numbers and read «розбіжностей у зубах не знайдено» | Д-32: `registration.numbers_withheld` - no number of such a registration is compared, counted as a common tooth, listed in the tooth map or shown (the page gives how many teeth, and why); its tooth contradictions come only from numbers that may be used, from what was observed (Д-23); the residuals per tooth leave out the numbers dental-ct withholds |
| 5 | A merge whose placed jaws hold no tooth said «бракує даних» | Д-33: «жоден зуб не суміщено» (`no_tooth_registered`) |
| 6 | The descriptions of what a run starts from did not say what a later module file of the intake does | the manifest's and the designs' text |
| 7 | The requirement of the synthetic variants did not say exactly what is planted | `requirements.csv`, PLT-SYN-01 |
| — | Seven of its nine mutations survived | each is a test and a breakage now |
| Д-31 | With the bounds unset the identity read «розбіжностей у зубах не знайдено» on the tooth sets alone: a pair of another patient with the same teeth would have been placed `approximate`, and the visit with a crown moved 2 mm was | the crown fit is one of the identity's cross-checks (brief 4.3): while it is not assessed the identity is `not_assessed` (`residual_not_assessed`) and the pair waits for the clinician; with the shipped parameters no scan is merged until the clinician confirms the pair (phase 3) or the user sets the bounds |

## Check of the second re-check's fixes (01.12.2026) and what was done

A third separate agent, which wrote none of the code, checked Д-31…Д-33 (`32da9ec`, `b939baf`) against `e5482b3` on
copies of both: the package's fast suite 425 passed, every combination passed, the repository tests 80 passed and 2
skipped, the older commit's fast suite 418 passed; the 11 new breakages and 10 others of phase 2, 12 of 12 of phase
1a and the 4 of phase 1b that touch the changed files - all caught; 12 mutations of its own, 5 caught (one survivor
equivalent). Over the 15 059 synthetic cases of the combination test and the three cases with the real dental-ct,
every difference from `e5482b3` is one Д-31 or Д-32 intends. It found Д-31 fixed, Д-32 partly, Д-33 fixed in its code,
no critical or major problem, and 7 minor findings and 4 nits. All were fixed on 01.12 (decisions Д-34…Д-40, commit
`bd21b0d`):

| No. | Finding | Fix |
| --- | --- | --- |
| 1 | A registration whose numbers are withheld still showed a tooth number on the page, through the arithmetic's codes; a jaw that did not register still counted its common teeth | Д-34: its checks name no tooth - the arithmetic's teeth counted per kind, no count of common teeth |
| 2 | The registrations' contradictions dropped a side contradiction with the numbers when a contradiction or the module withheld a result, but not when a declaration was missing; a tooth inventory `e5482b3` withheld became available | Д-35: a side contradiction rests on the modules' verdicts on the side, never on a number: found whatever withholds the numbers (PLT-H02) |
| 3 | A fusion dental-ct withholds whole because every jaw failed hid «the jaw did not register» (identity `not_assessed` instead of `pair_inconsistent`) | Д-36: that verdict uses no number and stays a cause; other reasons to withhold the numbers still hold |
| 4 | With the shipped parameters every pair waits (Д-31), yet the tooth map read «на своєму місці» for their teeth and the inventory said nothing | Д-37: «суміщено» (dental-ct carries the tooth), drawn only where its jaw's link is placed through the registration; the tooth map says «не розміщено в 3D» with the link's reasons; the inventory lists the registrations not placed and those it leaves out |
| 5 | Д-33's words claimed the toothless jaw's transform passed its checks; the order of the reasons was only in a docstring | Д-39: placed whole at its link's level (`level=`), the order stated and tested |
| 6 | Six of its mutations survived on paths the decisions name (a bound set alone, a crown fit without its p95, no CBCT analysis, the module's whole withholding in the contradictions, the page's withholding by a contradiction or the module, the order of Д-33) | each is a test and a breakage now |
| 7 | The inventory said nothing when the CBCT's part of the tooth map was withheld (also at `e5482b3`) | Д-38: it reads the CBCT studies' declarations and names an analysis a contradiction or its module withholds |
| nits | `held` had an empty default; the design named only "a bound unset"; a module's blocks may hold numbers otherwise withheld; one survivor equivalent | `held` required; "no crown fit written" named; Д-40: a module's blocks shown as written; nothing to change |

Found while running the suites for these fixes: the intake test made its sample archives twice with the clock's time in
their headers, so their hashes could differ across a second (`test_no_file_disappears` failed in two of four runs);
the samples now carry a fixed time (commit `bd21b0d`).

## Re-check of Д-34…Д-40 (01.12.2026) and what was done

The same agent re-checked those fixes (`bd21b0d`) against `32da9ec` on fresh copies: the fast suite 433 passed, every
combination passed, the repository tests 80 passed and 2 skipped; the 15 breakages of the check, the 6 whose texts
moved and 6 others of phase 2, 12 of 12 of phase 1a and the 4 of phase 1b that touch the changed files - all caught;
its earlier 12 mutations caught but the equivalent one, 3 of 8 new ones caught. Over the 15 059 synthetic cases and the
three cases with the real dental-ct every difference was one Д-37 or Д-38 intends; no valid case crashed or was
refused. It found the 7 findings and the 4 nits fixed or decided, no critical or major problem, and 2 minor problems,
1 minor gap of the tests and 4 nits. All were fixed on 01.12 (decisions Д-41…Д-44, commit `4172a3e`):

| No. | Finding | Fix |
| --- | --- | --- |
| 1 | A toothless jaw's `level=approximate` came without «наближено»'s notice when the merge was shown through another jaw | Д-41: its level counts for the merge's notices |
| 2 | Д-38 changed the merge too (both rows read the links): the merge named a second CBCT none of its fusions rests on | Д-42: the matrix names the output that reads the tooth map (`reads_tooth_map`, matrix 0.3.0); the merge names its own fusions' studies, as before |
| 3 | With the CBCT's analysis refused, a pair dental-ct finds mirrored gave no side contradiction (already so before) | Д-43: found whenever dental-seg's result of the scan and dental-ct's fusion are in the case (for a jaw dental-ct registered, Д-45) |
| 4, 6 | The inventory named a withholding for a jaw dental-ct could not register (a registration holding no tooth), and its words did not match exactly what it lists | Д-44: a registration that holds no tooth is nothing of the tooth map; the inventory names the registrations of its own scans |
| 5 | The meanings of «суміщено» and of `withheld_by_module` said more than the code holds | corrected |
| 7 | Five of its new mutations survived (another reason than the fusion's withholding for a jaw that did not register; two codes of one tooth; a jaw placed through another registration, in the inventory and on the page; Д-38 kept to the inventory) | each is a test and a breakage now (187 breakages) |

## Targeted re-check of Д-41…Д-44 (01.12.2026) and what was done

The same agent re-checked those fixes (`4172a3e`) against `bd21b0d` on a fresh copy: the fast suite 438 passed, every
combination passed, the repository tests 80 passed and 2 skipped; the 4 breakages of the round, the 2 whose texts
moved and 3 others - all caught; its 8 earlier mutations all caught now, 1 of 4 new ones caught. Over the 15 059
synthetic cases and the three cases with the real dental-ct the only difference was the one Д-44 intends; finding a
side contradiction without the CBCT's analysis added no contradiction, withheld output or refusal anywhere. It found
every item fixed, no critical or major problem, a nit and a gap of the tests, fixed on 01.12 (commit `604067f`):

| No. | Finding | Fix |
| --- | --- | --- |
| 1 | The words of Д-43 left out that the jaw must be registered (as the code has always held), and no test held it | Д-45: the words of the decision, the design and the code say so; a test and a breakage |
| 2 | Two paths held by no test: a toothless jaw at the geometric level counts for the merge's notices; a registration whose teeth are all «не суміщено» still holds teeth for the inventory | a test and a breakage each (190 breakages) |

The review closes here: its last two rounds found no critical or major problem, and everything they found is fixed
and held by a test and a breakage. These last fixes were checked by the author's tests, by their breakages and by the
checker's own reproduction scripts, not by another round of the agent.

## Glossary 0.4.0

The terms proposed with phase 2 (96 of them, `src: proposed`) are approved with this gate under the user's
instruction of 30.11 (`docs/decisions.md`, 2026-12-01): glossary 0.4.0, 276 terms, status `approved`. The
description of one approved term, the notice «номери зубів не показано», was widened (its words unchanged, Д-32). The
words a clinician reads most on the page of phase 2: «ознак дзеркалення не знайдено» (no sign of mirroring found -
dental-ct's mirrored copy fits worse; no verified side), «дзеркальну копію не виключено», «розбіжностей у зубах не
знайдено», «пара неузгоджена», «ідентичність не оцінено», «чекає на рішення лікаря», «нерозв'язана суперечність»,
«положення зуба на КПКТ і скані різне», «модуль обмежує суміщення зуба», «номер зуба модуль не оцінює або обмежує»,
«суміщено», «не суміщено», «не розміщено в 3D», «жоден зуб не суміщено», «межі не валідовано», «залишок посадки
коронок, мм», «залишки по зубах, мм», «зсув, мм», «поворот, °». Any word may be changed later: a changed word makes a new
glossary version.

## Checks before the gate (brief, section 13)

| Check | Evidence | Status |
| --- | --- | --- |
| Every requirement has an ID, a test and a status; none «done by assumption» | `docs/requirements.csv`: the 12 rows of phase 2 tested (PLT-VAL-01 named its tests); PLT-SYN-01 partial with what is planted and what is not | done |
| All tests of the platform and the packages touched passed; the repository's too | above, "Commands and results"; no other package changed | done |
| No number without its source and status; no clinical threshold the user did not approve | `params.yaml`: every bound `pending`, `value: null`; the tests set theirs inside the tests; dental-ct's numbers are dental-ct's (its pending parameters named as such) | done |
| Blocks and refusals of the modules reach the screen unchanged; no `null` shown as normal | the registrations keep dental-ct's flags, limits, errors and withheld quadrants as codes; a module's blocks are shown as written (Д-40); every null has a reason (the parser) | done |
| No `not_validated` value without its mark; a test with dental-ct in `clinical` mode | «не валідовано» on every output, «межі не валідовано» on a geometric registration; `test_capabilities.py::test_mode_is_clinical_only_when_every_source_says_so` | done |
| Side: right and left only on confirmed sets; a mirrored input and a CBCT with unconfirmed orientation tested; no automatic mirroring | PLT-LAT-01…04 (the planted faults above); a side contradiction found whatever withholds the numbers (Д-35, Д-43, Д-45); nothing is mirrored | done |
| Identity and time: a substitution, a stale and an undated study caught on synthetic data | the planted faults above | done |
| Every layer in 3D is a reference set or geometric with its residual recorded; approximate only marked and without measurements | the links and their levels (phase 2); the 3D scene itself is phase 3 | done for phase 2 |
| No identifiers in logs, reports and previews; pages work without network | `tests/test_privacy.py`, the guard (`scripts/guard_private_files.py`); `tests/test_page.py` | done |
| The `product` profile holds no non-commercial module or weights | `tests/test_profiles.py` | done |
| `docs/STATUS.md`, the decision log, `docs/architecture.md`, the project note and `claude/index.md` updated | this gate's commits | done |
| Read with the eyes of five specialists | below | done |

## Read with the eyes of five specialists (brief, section 13)

| Who | Would object to | What changed | What stays |
| --- | --- | --- | --- |
| Orthodontist | a scan of another patient's anatomy or a mirrored scan drawn on the CBCT; a tooth that moved between the CBCT and the scan drawn as if it had not; numbers of a child's visit used without its stage | a pair the modules contradict or a check cannot settle is not merged; without its crown fit assessed no pair is taken for one patient (Д-31); a tooth dental-ct finds in another position is drawn with its own transform, «наближено», with dental-ct's move and turn on the page (planted: 0.8 and 2 mm, dental-ct measures 0.80 and 2.03 mm); the numbers of a visit wait for its stage and age, and are shown nowhere meanwhile | every bound is unset, so on a real case no scan is merged with a CBCT until the clinician confirms the pair (phase 3) or the user sets the bounds; at the phantom's grid dental-ct flags unmoved teeth too (turn 2-10°); occlusal values stay not assessed (dental-seg's occlusion phases are not built) |
| Implant surgeon | CBCT roots joined to scan crowns where dental-ct withholds a number or cannot see the jaw; the side of the volume | withheld numbers are neither placed nor compared; a jaw out of the CBCT's field of view is not compared and not placed; the merge is shown only for the jaws placed, with what keeps each from geometric; the tooth map says which registrations are not placed in 3D, and why | no planning; the side of a symmetric arch waits for the clinician, and the clinician's confirmation is phase 3 (the queue); dental-ct's own error at its phantom's known transform is up to 0.46 mm at the crown centres - the bound is the user's to set |
| Prosthodontist | a crown matched to the wrong CBCT tooth; a restoration read as a missing tooth | a crown on another CBCT tooth, or on none, is «не суміщено»; a CBCT tooth below the occlusal plane the scan lacks makes the identity not assessed, never a difference | dental-ct's depth for «below the plane» is its pending parameter (4.0 mm): the phantom's restored 16 sits at exactly that depth; occlusion not assessed |
| 3D registration engineer | a transform that is not rigid; a composition error; cycles; a frame across the two bodies; a fit statistic one tooth sets | rigid 4×4 only (det +1, tolerances from dental-ct's 6-digit rounding); paths within a body; a cycle lowers its registrations; the platform reproduces dental-ct's numbers to 0.0008 mm; the p95 bound is described as dental-ct defines it (one moved crown sets it) | the platform runs no registration of its own; the mirror check reads an asymmetry both studies show and cannot tell on a symmetric arch; no 3D scene yet |
| Regulatory specialist | thresholds invented; a check shown passed that was not run; decisions made without the user; what a module did not say claimed | every bound a [PARAM], unset, «не оцінено», and the identity with it (Д-31); each check with its codes; every decision of the gate recorded with its reason (Д-1…Д-45) under the user's instruction of 30.11; what dental-ct does not assess is not turned into a finding (Д-21); a module's blocks shown as written (Д-40) | no clinical validation (synthetic data only, brief rule 9); the hazards are `in test`, none closed; the user's own confirmation of the gate and of glossary 0.4.0 is replaced by the instruction |

## Limits of phase 2

- Every bound is a parameter with no value (no source, brief rule 4): on a real case no residual, closure or gap is
  assessed, no identity either (Д-31), so no scan is merged with a CBCT and no link is `geometric` until the clinician
  confirms a pair (phase 3) or the user sets the bounds.
- The clinician's confirmations (side, identity, the cause of a difference) do not exist in v1 yet: a pair that waits
  for the clinician is not merged until the confirmation queue of phase 3.
- dental-seg's real run is not shown (no registered weights): the scans' documents are dental-seg's own, written by
  `dentalseg import-v1` from the phantom's labels.
- Only a PLY scan is fused (an STL waits for ЗК-19); a small field of view is honoured as dental-ct's inventory says
  it; where dental-ct lists a tooth out of a partial field of view as missing, the platform shows that as dental-ct
  says it (a change request to dental-ct, ЗК-20: tell missing from out of view by the volume's extent).
- A child's primary teeth and an edentulous jaw are not planted (dental-ct's phantom builds permanent teeth and
  successor germs only).
- Synthetic data only (brief rule 9); ЗК-01…ЗК-20 are not sent to the module chats (Р-8).
