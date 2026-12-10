# Fix map — review of dental-ct 0.2.0.dev8 age rules (review-age/review.md), uncommitted on top of d953299

Each finding of the review, what was changed and where, and the test that pins it.  Written by the main session for
the recheck; the recheck verifies each line against the code and the tests (do not trust this file).

## Serious
- S1 (bare number under 18). volmeta.header_age: state `unitless_minor` for a bare n < adult_years (the parameter
  dentition_adult_age_years) -> `0NNY`, [AGE_NO_UNIT]; characteristics adds MINOR_IN_YEARS, status known; the
  conflict check treats it as a minor's age. migrate.patient_without_export keeps an old age under the adult age even
  with AGE_NO_UNIT (with AGE_NO_UNIT + MINOR_IN_YEARS); from the adult age on with AGE_NO_UNIT -> unreadable.
  doctor_age.parse refuses a bare number under 18 too ("with its unit").  Tests: test_anonymize
  test_patient_characteristics ("15", "17", "18"), test_age_rules (anonymiser M7, v2 migration M6,
  test_without_the_export_migrate_keeps_only_what_a_record_says, test_the_doctor_s_age_must_read "15").
- S2 (doctor's age replaced silently / predict copies). cli._doctor_age_check: an existing record needs
  --replace-age (same age for the same voxels: kept); _write_doctor_age says "run predict / run again"; new command
  confirm-age; predict copies the record only when age_source == "doctor".  Tests:
  test_a_recorded_age_changes_only_with_replace_age_and_then_predict_again,
  test_predict_carries_the_doctor_s_record_only_when_its_age_decided, the voxel test (stale record of the same age).
- S3 (device rule trace). volmeta: AGE_DEVICE_RULE warning, age_source header_patient_age_device_rule (AGE_SOURCES);
  deface guard accepts AGE_SOURCES; age_units counts adults and minors apart (by the dates' whole years vs
  dentition_adult_age_years), a note when no dated minor; device YAML comments: the check must cover minors, the
  numbers are the user's (Q2 open).  Tests: device-rule test (sources, manifest warnings), age-units tests,
  test_deface test_guard_takes_this_version_s_age_sources_and_warnings.
- S4 (tests for the survivors + defence). New tests for C3, C6, D1, D2, HF2-HF6, ME1, AU1, AU2, AU4, AU10, AU11,
  MI1 (now S1), MI3, MI10, RE1; qa.dentition.assess: an age given that does not read as AS -> blocked,
  basis age_unreadable; volmeta.patient_age accepts only an AS doctor's age.

## Minor
- m1 deface._AGE_WARNINGS from volmeta.AGE_WARNINGS without OLD_AGE_WARNINGS.
- m2 no "; " inside the age warnings (test in test_deface).
- m3 migrate: orphan manifest rows (sidecar not in the folders): re-read from the export, else
  patient_without_export on the row itself + a problem; rows of v3 sidecars (`current`) unchanged; a manifest is
  selected also by earlier warning texts (_old_manifest).
- m4 documented (migrate docstring, README), question Q5 to the user.
- m5 volmeta._unitless_sides (bare n: n years and n months, each if plausible).
- m6 age_units.unitless_years / _mapping: non-mapping sections read as no rule.
- m7 profile_errors: isinstance bool; _set requires a str; unitless_check must be a mapping.
- m8 age-units: missing path -> rc 2 without the path; a study counted once (StudyInstanceUID); dates via
  io.dicom_dates (study, series, acquisition); placeholder dates (over the maximum) give no age; catch-all handler
  (type only).
- m9 anonymize.deidentified_elsewhere: PatientIdentityRemoved YES, DeidentificationMethod, or its code sequence.
- m10 cli: --age / confirm-age refused for a clinic volume without the anonymiser's sidecar.
- m11 new command confirm-age.
- m12 cmd_anonymize / cmd_migrate show a ConfigError's text.
- m13 README «Перевірено» - to be updated with the final suite numbers (pending).
- m14, m15 observations (unchanged).
- m16 recorded in dental-seg docs/STATUS.md (d953299).

## Questions left to the user
- Q2: how many dated studies, and how many minors among them, a passed device-rule check needs.
- Q5: an age from the dates in a pre-upgrade sidecar without its export: known (now) or unverified.
- Q1 followed the user's text ("від 18"); Q3 conservative (refuse without a sidecar); Q4 the months reading.
