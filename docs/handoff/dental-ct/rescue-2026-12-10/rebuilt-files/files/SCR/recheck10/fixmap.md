# Author's fix map for review 10 (claims to verify, not facts)

Tests named `test_review_*` are in packages/dental-ct/tests/test_age_rules_11_11.py unless said otherwise.

- S1 (hand-numbered map, numbered analysis): doctor_age.update_outputs judges predict's own files
  (`predict_numbered`: mask fdi, or its own map numbered) and the study's analysis files (`_analysis_numbered`: any
  analysis file, unless only a blocked analysis's) separately; analysis files go when they may hold numbers;
  withdraw_numbers runs only where predict's own files hold numbers; "edited" is said where an edited map is
  numbered. Test: test_review_s1_... (also the idempotence: the same age again says nothing). test_age_rules.py's
  edited-map test now stubs the unsided folder's analysis as a blocked one.
- S2 (doctor's age in migrate): update_outputs with doc None takes the age per folder as analyze would: where the
  sidecar block has no age, the doctor's record for the voxels predict read (the folder's copy, or the one next to the
  volume; digests from predict's record) lifts it. Test: test_review_s2_...
- S3 (unmarked v3 read by readers): volmeta.read_sidecar raises OldSidecarError for an unmarked v3;
  anonymize.old_sidecars lists unmarked v3 (the anonymiser refuses the folder). Test: test_review_s3_...
- S4 (migrate under its own configuration only): migrate.needs_a_look passes every study with an age or a blocking
  status; update_outputs judges each folder under the folder's and the command's configuration (adult age: max;
  plausible maximum: min) and looks further only where the age blocks. Test: test_review_s4_...
- S5 (device-rule age outlives its record): age_units.effective_sidecar reads an age with
  age_source header_patient_age_device_rule as unreadable (age None) when the matching profile no longer passes
  unitless_years under the configuration in force; used by predict, analyze, meshes, the doctor's-age check
  (confirm-age / confirm-orientation --age) and migrate (marked sidecars). Test: test_review_s5_...
- m1: source_state compares only `study_id` and `patient` of the sidecars (`_age_part`), and the doctor's record
  without `derived`; the refusal's advice names what differs (sidecar: migrate this folder too / predict again;
  doctor's record: the same age again / predict again). migrate names noted folders outside the folders given when
  this run changed the study's patient block (or withdrew there). Test: test_review_m1_...
- m2: _check_source logs "unchecked" when predict's record is there but no source record. Test: test_review_m2_m10_...
- m3: record_problems refuses a profile without `_dir`. m4: `_incomplete` requires every field age-units writes and
  checks the sums. Test: test_review_m3_m4_...; test_age_rules.py's negatives adjusted to consistent records.
- m5: migrate passes volume_sha256 None (the age is the study's: folders of other voxels are judged too); a folder
  without predict's map under its name loses predict's record / colour table / meshes numbers (withdraw_numbers with a
  missing map: classes and volumes from predict's record, `labels_not_found_at_withdrawal`); migrate notes folders
  judged without their own configuration. Test: test_review_m5_...; test_age_rules.py N4 test updated.
- m6: migrate names the folder of an edited map relative to the working folder (`_where`), also in --dry-run.
  Test: test_review_m6_...
- m7: analyze's late-block branch acts in predict's folder (where its record lies): predict's own map there loses its
  numbers, an edited one there is kept. Test: test_review_m7_...
- m8: withdraw_numbers with keep_map (or no map) writes predict's own classes/volumes as the unnumbered variant gives
  them (`_unnumbered_record`); `_numbered_record` counts an edited map kept with its numbers. Test: test_review_m8_...
- m9: README «Типовий цикл»: `--write age_units_records/`, then the record goes into devices/age_units/ of the
  configuration folder check-config names.
- m10: note_source writes `volume: None` when no relative path exists (another drive); source_state reads it as
  unchecked ("two drives"). Test: test_review_m2_m10_...
- m11: anonymize says once per profile and run that a switched-on rule does not apply and why. Test: test_review_m11_...
- Survivors: A06 and A12 (test_age_units_writes_the_record_... now has a child with two studies and checks the series
  digest), A03 (test_review_a03_...), G04/G05/D05 (test_review_g04_g05_...), C01 (summary line asserted in
  test_migrate_withdraws_...), C07/D10/D12 (test_review_c07_d10_d12_...), R02 (test_age_rules.py edited-map test).
  G09 not tested (a defaced volume taken as the volume now only loses the list next to the real volume).
- Questions 1, 2, 4, 5, 6 of the review were decided the stricter way (as above); question 3 goes to the user.
- Also: `_doc_of`, `_parses`, `volmeta.sidecar_version`, `read_sidecar`, `_numbered_record` catch RecursionError;
  analyze creates --out only after the refusals; migrate's help text.

Author's runs: dental-ct suite 495 passed, 1 skipped, 1 deselected; root 31 passed; check-config ok; ruff F,E9 clean;
guard ok. The author's 79 mutants of the fixed code are running in the background now (one pytest at a time).
