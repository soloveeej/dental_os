# Gate record — phase 2 (one coordinate system)

Status: **closed on 2026-12-01 under the user's standing instruction of 2026-11-30** (`docs/decisions.md`: a gate
closes on its criteria, the independent review and its re-check, with their findings fixed; the user no longer
confirms each gate). Written 2026-12-01, after the independent review of 30.11, its fixes, the re-check of the fixes,
the second re-check and {RECHECK3_SHORT_HEAD}.

## Criteria (approved with step 0b, `docs/gates/README.md`; numbers answered on 30.11)

| Criterion | Evidence | Status |
| --- | --- | --- |
| Synthetic: every planted substitution, mirroring, stale and undated study is caught — "at most k misses out of n", with decision Р-14 | k = 0 (answered 30.11). Three synthetic cases run with the real dental-ct on its own phantom (below, "Planted faults"): {N_PLANTED} planted faults, each caught by the test named; 0 missed | done |
| Registration error at known points ≤ [PARAM] mm | answered 30.11: the platform's own arithmetic on dental-ct's numbers reproduces them within their rounding (`frames.POINT_TOL_MM`, 0.01 mm) - measured on the final code at worst {W_POINT} mm at the points, {W_ROT} in the rotation of the round trip, {W_T} mm in its translation, over the {N_REGS} registrations of the three cases ({N_TEETH} teeth); dental-ct's own error at its phantom's known transform is reported as the module's number, not bounded by the platform (below) | done |
| The list of deliberate breakages "N of N" | `scripts/breakages_phase2.py`: {B2} (below); the earlier phases' on the final code: phase 1a {B1A}, phase 1b {B1B} | done |
| Independent review by a separate agent | 30.11: 4 critical, 8 major and 12 minor findings, 21 of its 25 mutations surviving; all fixed on 01.12 (decisions Д-9…Д-20) | done |
| Re-check of the fixes | 01.12, three rounds by separate agents: the re-check (4 major, 8 minor new findings; Д-21…Д-30), the second re-check (1 major, 6 minor; Д-31…Д-33), {RECHECK3_SHORT}; every finding fixed | done |
| The user's confirmation | replaced by the standing instruction of 30.11 (`docs/decisions.md`) | — |

Commands and results (2026-12-01, on the final code `{FINAL}`, each in a fresh copy of the commit made by
`git archive`, with a fresh `DENTAL_CASE_PHASE2_CACHE`; the copy's own `.venv` is the repository's):

```
{COMMANDS}
```

`DENTAL_CASE_PHASE2_CACHE` keeps the made phantom scans and the three run cases between runs; each test run copies
them and builds the case again with the code under test. The 128 warnings come from the repository's other tests, as
at the phase 1b gate; in a copy made by `git archive` two repository tests skip ({SKIPS}). Other packages' tests were
not run: no other package changed.

How the runs were made: the environment restarted twice during the phase; a run stopped that way once left a
breakage applied in the working tree (an orchestrator file, found by `git status` and restored with `git checkout`).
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
| a mirrored scan carrying mirrored numbering | lower jaw `laterality_conflict` and `pair_inconsistent` with a `laterality` contradiction; upper `laterality_not_cross_checked` with `mirror_not_excluded`; neither merged; the mirrored numbers the CBCT lacks «не суміщено» | `test_a_mirrored_scan_with_mirrored_numbering_is_never_geometric` |
| the symmetric upper arch of the right scan | `laterality_not_cross_checked`, `mirror_not_excluded`, not merged (awaiting the clinician) | `test_the_right_scan_is_geometric_in_its_lower_jaw_and_waits_in_its_symmetric_upper_jaw` |
| the shipped parameters (no bound set) | every residual, gap and closure «не оцінено»; the identity not assessed (`residual_not_assessed`, Д-31): every pair waits for the clinician, none is merged, no link is `geometric` | `test_unset_parameters_leave_every_link_short_of_geometric`, `test_without_its_crown_fit_assessed_the_identity_is_not` |
| a scan document nobody reviewed (`auto`) | `scan_document` failed, `approximate` | `test_a_scan_document_no_person_reviewed_keeps_its_links_approximate` |
| a CBCT whose side dental-ct does not confirm | no patient frame, every link semantic, «сторону не підтверджено» | `test_a_cbct_whose_side_dental_ct_does_not_confirm_arbitrates_nothing` |
| side evidence in a chain; two confirmed CBCTs | the chain refused; the patient frame ambiguous, nothing placed | `test_side_evidence_does_not_go_round_in_a_chain`, `test_two_cbcts_whose_sides_their_module_confirms_leave_the_patient_frame_ambiguous` |
| a stale study (older than the test bound) | its layer's age check failed; a pair's gap above its bound fails `time` | `test_the_layers_on_a_day_take_the_latest_dated_study_and_leave_out_the_undated`, `test_the_time_between_the_two_studies_of_a_pair` |
| an undated study, one whose date a contradiction withholds, two studies of one day | «дата невідома», out of the choice; `time` not assessed; no study chosen of a tied day | the layer tests above, `test_a_study_whose_date_a_contradiction_withholds_takes_no_part_in_the_choice`, `test_a_date_a_contradiction_withholds_leaves_the_cbct_layer_too`, `test_the_layers_of_one_day_are_never_a_choice_the_platform_makes` |
| a scan visit or a CBCT without its declared dentition stage or age | the fusion waits; a registration made before compares nothing, places and lists no number, and its numbers are not shown | `test_the_fusion_waits_for_the_scan_visits_stage_and_age`, `test_numbers_without_the_clinicians_stage_and_age_are_compared_placed_and_listed_by_nobody`, `test_no_number_of_a_registration_whose_numbers_are_withheld_is_shown_on_the_page` |
| a registration resting on a result its module withholds whole, one a contradiction withholds, one with no scan result of the case | compares nothing (identity and common teeth not assessed), in no tooth map, no tooth contradiction; a CBCT whose analysis is withheld defines no patient frame | `test_a_registration_resting_on_numbers_nobody_may_use_compares_none`, `test_the_contradictions_of_a_registration_come_only_from_numbers_that_may_be_used`, `test_a_cbct_whose_analysis_a_contradiction_or_its_module_withholds_defines_no_patient_frame` |
| a crown fit above its bound (test bound) | `residual` failed, a cause of the identity, `approximate` | `test_a_crown_fit_above_its_bound_keeps_the_edge_approximate_and_is_a_cause` |
| a tooth moved between the studies (field-of-view case: 43 by 0.8 mm, 33 by 2.0 mm) | dental-ct measures 0.80 and 2.03 mm and flags both; 43 drawn with its own transform, `approximate`, with dental-ct's move on the page; 33, on no CBCT tooth, «не суміщено»; with a p95 bound below the jaw's 1.579 mm, `pair_inconsistent` | `test_a_tooth_moved_between_the_studies_is_measured_by_dental_ct_and_never_placed_geometric` |
| a CBCT whose field of view holds one jaw (field-of-view case) | the other jaw not registered and not compared (dental-ct: out of its field of view), not placed; the jaw in view merged (test bounds); a scan tooth the CBCT lacks where dental-ct does not assess the missing teeth is no difference | `test_a_jaw_out_of_the_cbcts_field_of_view_is_not_compared_and_the_other_jaw_is_placed`, `test_a_scan_tooth_the_cbct_lacks_where_dental_ct_does_not_assess_the_missing_teeth_is_no_difference`, `test_the_merge_says_no_tooth_is_registered_when_the_placed_jaws_hold_none` |
| a cycle above its closure bound | its edges, their registrations and teeth `approximate` | `test_a_cycle_above_its_closure_bound_is_never_geometric` |
| a CBCT in open-mouth position | occlusal values not assessed; the jaws placed «як у дослідженні» with its state | `test_occlusal_values_stay_not_assessed_and_the_jaws_are_placed_as_in_the_cbct` |
| the quadrant dental-ct withholds (germ case); a jaw whose every number it withholds | its teeth «не суміщено» (`numbering_withheld`), out of the identity and of the tooth map's CBCT holders; nothing compared is `not_assessed` (`teeth_compared=0`), the jaw not merged | `test_the_quadrant_dental_ct_withholds_is_neither_placed_nor_compared`, `test_a_jaw_whose_every_number_dental_ct_withholds_is_neither_compared_nor_merged` |
| an impacted CBCT tooth the scan lacks (germ case) | identity `not_assessed`, the jaw not merged | `test_a_below_plane_tooth_of_the_cbct_is_no_cause_and_no_consistency` |
| a contradiction through another fusion of the same scan visit and CBCT; one jaw's dental-seg mirror sign | the jaw stopped; the sign is that jaw's only | `test_a_contradiction_through_another_fusion_of_the_same_pair_stops_the_jaw`, `test_every_registration_of_a_pair_is_weighed_and_a_cbct_contradiction_stops_its_pairs`, `test_one_jaws_mirror_sign_of_dental_seg_is_that_jaws_only` |
| a scan-frame point off by five times the module's rounding; a tooth missing from the scan-frame file | `arithmetic` failed | `test_a_scan_frame_point_off_by_more_than_the_rounding_fails_the_arithmetic`, `test_a_tooth_that_would_be_placed_but_the_arithmetic_did_not_check_fails_it` |
| a document of the other jaw named for a jaw | no pairing, no transform | `test_a_document_of_the_other_jaw_is_never_paired` |
| two meshes of one jaw; an OBJ mesh; a welded document; a visit without a document | the fusion blocked (`inputs_ambiguous`, `scan_mesh_format`, `scan_mesh_welded`, `dependency_not_done`) | `test_two_meshes_of_one_jaw_in_a_visit_are_ambiguous`, `test_a_mesh_dental_ct_would_not_read_as_dental_seg_labelled_it_blocks_its_visit`, `test_a_welded_document_blocks_its_visit`, `test_without_a_dental_seg_document_the_fusion_waits` |
| a fusion run whose analysis is not the study's; whose fusion file is refused; a failed run | the step failed; a failed run's files stay in the case, refused (`run_failed`), and enter no registration | `test_a_fusion_run_whose_analysis_is_not_the_studys_is_not_taken`, `test_a_fusion_run_whose_fusion_the_platform_refuses_is_no_fusion`, `test_a_failed_fusion_run_stays_in_sight_and_enters_no_registration` |
| a level, check, outcome, mark or tooth level written into the document | refused by the parser | `test_a_level_check_or_outcome_written_into_the_document_is_refused` |

And the right case with every test parameter set: its lower jaw `geometric` (the asymmetric arch: dental-ct's
mirrored copy fits worse), 8 of its 11 teeth `geometric` and the 3 dental-ct flags as moved `approximate`; its upper
jaw not merged; the visit of one jaw `geometric`. With the shipped parameters none of them is merged (Д-31).

## dental-ct's own error at its phantom's known transforms (the module's number, measured on the final code)

The fusion's `transform_scan_to_cbct` composed with the true CBCT → scan transform of `made.json` (the identity if
the module were exact), at the CBCT crown centres of the jaw's own teeth (the two teeth moved on purpose left out;
dental-ct 0.2.0.dev11, spacing 0.7 mm):

{KNOWN_TABLE}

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
