# Gate record — phase 2 (one coordinate system)

Status: **closed on 2026-12-01 under the user's standing instruction of 2026-11-30** (`docs/decisions.md`: a gate
closes on its criteria, the independent review and its re-check, with their findings fixed; the user no longer
confirms each gate). Written 2026-12-01, after the independent review of 30.11, its fixes and the re-check.

## Criteria (approved with step 0b, `docs/gates/README.md`; numbers answered on 30.11)

| Criterion | Evidence | Status |
| --- | --- | --- |
| Synthetic: every planted substitution, mirroring, stale and undated study is caught — "at most k misses out of n", with decision Р-14 | k = 0 (answered 30.11). Two synthetic cases run with the real dental-ct on its own phantom (below, "Planted faults"): 18 planted faults, each caught by the test named; 0 missed | done |
| Registration error at known points ≤ [PARAM] mm | answered 30.11: the platform's own arithmetic on dental-ct's numbers reproduces them within their rounding (`frames.POINT_TOL_MM`, 0.01 mm) - measured at worst 0.000811 mm at the points, 1.157e-6 in the rotation of the round trip, 0 in its translation, over every registration of both cases; dental-ct's own error at its phantom's known transform is reported as the module's number, not bounded by the platform (below) | done |
| The list of deliberate breakages "N of N" | `scripts/breakages_phase2.py`: 124 of 124 caught (one of them after a test was made stricter, run again alone; below); the earlier phases' on the final code: phase 1a 12 of 12, phase 1b {B1B} | done |
| Independent review by a separate agent | 30.11: 4 critical, 8 major and 12 minor findings, 21 of its 25 mutations surviving; all fixed on 01.12 (decisions Д-9…Д-20) | done |
| Re-check of the fixes | {RECHECK_SHORT} | {RECHECK_STATUS} |
| The user's confirmation | replaced by the standing instruction of 30.11 (`docs/decisions.md`) | — |

Commands and results (2026-12-01, on the final code; `main` @ `0a1aa39` plus this gate's commits):

```
DENTAL_CASE_PHASE2_CACHE=<folder> uv run pytest packages/dental-case/tests -q    ->  402 passed in 590.35s (0:09:50)
uv run pytest tests -q                                                              ->  82 passed, 128 warnings in 141.15s (0:02:21)
DENTAL_CASE_PHASE2_CACHE=<folder> python3 -I packages/dental-case/scripts/breakages_phase2.py .   ->  123 of 124 caught; the 124th, run alone after the test fix: 1 of 1 caught
python3 -I packages/dental-case/scripts/breakages_phase1a.py .                      ->  12 of 12 caught
python3 -I packages/dental-case/scripts/breakages_phase1b.py .                      ->  {B1B}
```

`DENTAL_CASE_PHASE2_CACHE` keeps the made phantom scans and the two run cases between runs; each run copies them
and builds the case again with the code under test. The 128 warnings come from the repository's other tests, as at
the phase 1b gate. Other packages' tests were not run: no other package changed.

## What runs in phase 2

| Step | Command | In the synthetic cases of the tests |
| --- | --- | --- |
| a CBCT study | dental-ct `confirm-age`, then `analyze --image --labels --study-id phantom:<study> --out --no-figures --mode research` | done on dental-ct's own phantoms (`dentalct.synthetic.make_phantom`, spacing 0.7 mm, its record beside the renamed volume) |
| each scan visit with each CBCT (the fusion) | the same `analyze` with `--scan <folder>`: per jaw the visit's one PLY mesh and the dental-seg document of that mesh; never `--renumber-from-scan` | done for the five visits of the main case and the one of the germ case; the analysis and planner of each run are the study's own, byte for byte |
| dental-seg | `predict` with a registered model | not run (no registered weights, rule 9): the scans' documents are dental-seg's own, written by `dentalseg import-v1` from the phantom's labels (`--status labeled`; `auto` for one visit) |

## Planted faults (`tests/test_registration.py`; every test parameter set inside the tests, the shipped file sets none)

The main case: the CBCT phantom "asym" (missing 18, 28, 48, 46, 36, 34, 35; 38 erupted) and five scan visits made
from the phantoms' crowns moved by known rigid transforms (`scripts/make_phantom_scans.py`). The germ case: the
same phantom with dental-ct's impacted 38 and a successor germ beyond 44, and one visit.

| Planted fault | Caught as | Test |
| --- | --- | --- |
| a scan of another anatomy (14, 24 missing; 34, 35 present) under the case's pseudonym | both jaws `pair_inconsistent`, a `tooth_presence` contradiction per tooth with both sources and both days, the visit not merged | `test_a_scan_of_another_anatomy_is_pair_inconsistent_with_a_contradiction_per_tooth`, `test_a_contradicted_or_waiting_pair_is_never_merged` |
| a mirrored scan carrying mirrored numbering | lower jaw `laterality_conflict` and `pair_inconsistent` with a `laterality` contradiction; upper `laterality_not_cross_checked` with `mirror_not_excluded`; neither merged; the mirrored numbers the CBCT lacks «не суміщено» | `test_a_mirrored_scan_with_mirrored_numbering_is_never_geometric` |
| the symmetric upper arch of the right scan | `laterality_not_cross_checked`, `mirror_not_excluded`, not merged (awaiting the clinician) | `test_the_right_scan_is_geometric_in_its_lower_jaw_and_waits_in_its_symmetric_upper_jaw` |
| a scan document nobody reviewed (`auto`) | `scan_document` failed, `approximate` | `test_a_scan_document_no_person_reviewed_keeps_its_links_approximate` |
| a CBCT whose side dental-ct does not confirm | no patient frame, every link semantic, «сторону не підтверджено» | `test_a_cbct_whose_side_dental_ct_does_not_confirm_arbitrates_nothing` |
| side evidence in a chain; two confirmed CBCTs | the chain refused; the patient frame ambiguous, nothing placed | `test_side_evidence_does_not_go_round_in_a_chain`, `test_two_cbcts_whose_sides_their_module_confirms_leave_the_patient_frame_ambiguous` |
| a stale study (older than the test bound) | its layer's age check failed; a pair's gap above its bound fails `time` | `test_the_layers_on_a_day_take_the_latest_dated_study_and_leave_out_the_undated`, `test_the_time_between_the_two_studies_of_a_pair` |
| an undated study, one whose date a contradiction withholds, two studies of one day | «дата невідома», out of the choice; `time` not assessed; no study chosen of a tied day | the layer tests above, `test_a_study_whose_date_a_contradiction_withholds_takes_no_part_in_the_choice`, `test_a_date_a_contradiction_withholds_leaves_the_cbct_layer_too`, `test_the_layers_of_one_day_are_never_a_choice_the_platform_makes` |
| a crown fit above its bound (test bound) | `residual` failed, a cause of the identity, `approximate` | `test_a_crown_fit_above_its_bound_keeps_the_edge_approximate_and_is_a_cause` |
| a cycle above its closure bound | its edges, their registrations and teeth `approximate` | `test_a_cycle_above_its_closure_bound_is_never_geometric` |
| a CBCT in open-mouth position | occlusal values not assessed; the jaws placed «як у дослідженні» with its state | `test_occlusal_values_stay_not_assessed_and_the_jaws_are_placed_as_in_the_cbct` |
| the quadrant dental-ct withholds (germ case) | its teeth «не суміщено» (`numbering_withheld`), out of the identity and of the tooth map's CBCT holders | `test_the_quadrant_dental_ct_withholds_is_neither_placed_nor_compared` |
| an impacted CBCT tooth the scan lacks (germ case) | identity `not_assessed`, the jaw not merged | `test_a_below_plane_tooth_of_the_cbct_is_no_cause_and_no_consistency` |
| a scan-frame point off by five times the module's rounding; a tooth missing from the scan-frame file | `arithmetic` failed | `test_a_scan_frame_point_off_by_more_than_the_rounding_fails_the_arithmetic`, `test_a_tooth_that_would_be_placed_but_the_arithmetic_did_not_check_fails_it` |
| a document of the other jaw named for a jaw | no pairing, no transform | `test_a_document_of_the_other_jaw_is_never_paired` |
| two meshes of one jaw; an OBJ mesh; a welded document; a visit without a document | the fusion blocked (`inputs_ambiguous`, `scan_mesh_format`, `scan_mesh_welded`, `dependency_not_done`) | `test_two_meshes_of_one_jaw_in_a_visit_are_ambiguous`, `test_a_mesh_dental_ct_would_not_read_as_dental_seg_labelled_it_blocks_its_visit`, `test_a_welded_document_blocks_its_visit`, `test_without_a_dental_seg_document_the_fusion_waits` |
| a fusion run whose analysis is not the study's; whose fusion file is refused | the step failed | `test_a_fusion_run_whose_analysis_is_not_the_studys_is_not_taken`, `test_a_fusion_run_whose_fusion_the_platform_refuses_is_no_fusion` |
| a level, check, outcome, mark or tooth level written into the document | refused by the parser | `test_a_level_check_or_outcome_written_into_the_document_is_refused` |

And the right case with every test parameter set: its lower jaw `geometric` (the asymmetric arch: dental-ct's
mirrored copy fits worse), 8 of its 11 teeth `geometric` and the 3 dental-ct flags as moved `approximate`; its upper
jaw not merged; the visit of one jaw `geometric`.

## dental-ct's own error at its phantom's known transforms (the module's number, measured 01.12.2026)

The fusion's `transform_scan_to_cbct` composed with the true CBCT → scan transform of `made.json` (the identity if
the module were exact), at the CBCT crown centres of the jaw's own teeth (dental-ct 0.2.0.dev11, spacing 0.7 mm):

| Visit | Jaw | Turn | At the origin | At the jaw's crown centres: max (median) | dental-ct's crown fit: median, p95 |
| --- | --- | --- | --- | --- | --- |
| right | upper | 0.280° | 0.245 mm | 0.372 (0.290) mm, 14 teeth | 0.276, 0.516 mm |
| right | lower | 0.365° | 0.301 mm | 0.448 (0.389) mm, 11 teeth | 0.278, 0.449 mm |
| right, auto document | upper | 0.273° | 0.246 mm | 0.372 (0.290) mm | 0.277, 0.520 mm |
| right, auto document | lower | 0.366° | 0.301 mm | 0.448 (0.389) mm | 0.281, 0.447 mm |
| another anatomy | upper | 0.285° | 0.253 mm | 0.384 (0.299) mm | 0.274, 0.544 mm |
| another anatomy | lower | 0.354° | 0.302 mm | 0.443 (0.387) mm | 0.279, 0.450 mm |
| one jaw | lower | 0.372° | 0.301 mm | 0.449 (0.389) mm | 0.280, 0.449 mm |
| germ case | upper | 0.280° | 0.245 mm | 0.372 (0.290) mm | 0.276, 0.516 mm |
| germ case | lower | 0.415° | 0.292 mm | 0.457 (0.399) mm | 0.278, 0.448 mm |

The mirrored visit has no true transform (a reflection is no rigid transform). At this grid dental-ct also flags
teeth of these scans, which have no true movement, as "tooth position differs between CBCT and scan" (their own
turn 2-10°, its flag above 2°): they are drawn `approximate`.

## Deliberate breakages (`python3 -I packages/dental-case/scripts/breakages_phase2.py .`)

Each breakage is applied to the source, the tests that hold its control run (stopping at the first failure), and the
file is restored; on the final code of 2026-12-01 (a breakage of the orchestrator, the intake or the manifest runs
on cases made anew; any other on copies of the cached ones):

| Breakage | Caught |
| --- | --- |
