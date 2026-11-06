# Changelog

## 0.2.0.dev0 — Phase 2: CONV-04 v1 in the pipeline (G-38, 6.11.2026)

- `pipeline.jaw_check` runs the jaw check v1: the packaged model `src/dentalseg/data/jawcheck_v1.json` (fitted on
  the ground truth of 1165 Teeth3DS+ training scans, identical to pod run 2-1's fit; dataset manifest inside, no
  scan names) and the two-cue rule of D-43. It adds one more condition: fewer teeth than any training scan.
  - Flags: `jaw_label_conflict`, and the new `jaw_label_unverified` when the name cannot be verified.
  - A check that cannot run leaves the name unverified.
  - v0 stays available as `jaw_check_v0`, which `bench` uses for comparison.
- Schema `2.0.0-draft.3`: flag code `jaw_label_unverified` (`docs/phase0/tools/build_schema.py`, examples
  regenerated).
- `jawcheck.check` applies the rule. `evaluate` uses the frame's front checks when the table has them; `fit` keeps
  scan names out of the model, records the fewest teeth of a training scan, and returns a separate report.
  `package` and `packaged_model` added.
- CLI: `jaw-fit` requires `--licence-note` and writes the dataset manifest, the tables' sha256 and the rule;
  `jaw-eval` lists the reason of every unverified name.
- `bench` adds `jaw_v1` and `jaw_v1_s` per scan and `jaw_check_v1` in the summary; its features table carries
  `front_checks_agree`.
- Tests: the rule's conditions and symmetry, the packaged model on 14 real feature rows of official test scans
  (numbers only), the pipeline flag when the check cannot run.

## 0.2.0.dev0 — Phase 2: pod run 2-1 analysed (6.11.2026)

- Documentation only; no code change. Results of pod run 2-1 (5.11.2026) in `docs/phase2/run1_results_uk.md`.
- CONV-04 v1 results and the proposed two-cue rule in `docs/phase2/conv04.md` (D-43, for the user's decision).
- The 99 frame failures in four groups, with the fix direction: `docs/phase2/conv05.md` and
  `docs/phase2/conv05_groups.csv` (D-44).
- T-06 reading and first baseline (D-45, `docs/thresholds.md`).
- `KNOWN_ISSUES.md`: K-22 and K-26 updated, K-29 added. Requirement notes for CONV-04 and CONV-05 updated.

## 0.2.0.dev0 — the recheck of the anchor review (G-36, 8.11.2026)

- `alignerseg anonymize`, the shared ID table: an anchor that another tool set after this run read the table is
  taken instead of a second one, and the anchor row is never appended twice (a race used to leave two anchors and
  stop every module); a race stops the whole run with an honest message (the scan it stopped on is not written - its
  anchor now comes before the file - and the scans done keep their manifest rows); the table is read as
  `utf-8-sig` (a table saved by Excel with a BOM used to give the patient a second ID and a second `anon_id`
  column); a symbolic link to the table stays a link (the table it points to is rewritten) and the lock sits next to
  that table; the lock holds a token of its run, is removed only while it is still the run's own and is not left
  behind when its content cannot be written.

## 0.2.0.dev0 — one anchor date per patient in the shared ID table (G-36, 8.11.2026)

- `alignerseg anonymize`: the manifest's days count from the patient's anchor date (`days_from_anchor`; was
  `days_from_first_scan`), which the shared ID table keeps for every module: one row per patient, `jaw = anchor`,
  the date in the new 7th column `anchor_date`, set once (the earliest scan date known when the patient first needs
  it; for a new patient, the first registered dated scan) and never moved. An older scan found later gets negative
  days; days already written stay. A table of an earlier version gets the column once; an earlier manifest is
  rewritten whole by the next run. A table whose anchors cannot be trusted (two different anchors of a patient, an
  unreadable one, an anchor date on a file row) stops the run before anything is written, with a message instead of
  a traceback. One run at a time writes the shared table: the run holds `ids.csv.lock` next to it and stops when
  another run holds it; adding the new column rewrites the table through a temporary file. The same rules live in
  `dentalct.anchor` and `dentalceph.deid`; `tests/test_anchor_contract.py` of the repository holds the three copies
  together.

## 0.2.0.dev0 — into the dental_os monorepo (5.11.2026)

- The package now lives at `packages/dental-seg` of `github.com/soloveeej/dental_os` with its history;
  import names, CLIs and layout unchanged. Pod archives are built from this directory
  (`git archive --format=zip --prefix=dental-seg/ HEAD:packages/dental-seg`), weights added separately.
- Tests collect and pass without torch: the seven tests that need it (`test_export_licence`,
  `test_unlabeled::test_mirror_probabilities_swap_back`, four replicate/schedule tests in
  `test_ds_gate_decisions`, two training-split tests in `test_ds_gate2`,
  `test_ds_safety::test_model_outputs_of_the_core_are_marked_auto`) skip with
  `pytest.importorskip("torch")`, as `test_model` and `test_end_to_end` already did. No behaviour change.

## 0.2.0.dev0 — Phase 2, stage 1: CONV-04 v1 tools and pod run 2-1 (5.11.2026)

- `dentalseg.jawcheck` (CONV-04 v1, D-42): numbers-only crown and arch features, an L2 logistic regression
  cross-validated by patient, thresholds calibrated so that every swapped training copy is flagged and no
  correctly named one gets a conflict; CLI `jaw-features`, `jaw-fit`, `jaw-eval`. `bench` writes
  `jaw_features.csv` for its predictions.
- `dentalseg.framediag` (CONV-05): frame numbers and renders in the estimated frame; CLI `frame-diagnostics`;
  the 99 frame failures of the Phase 1 gate listed in `docs/phase2/conv05_scans.csv`.
- `bench`: tooth detection regardless of the number (T-06; per-scan `det_tp`, `det_fn`, `det_fp`; F1 in the summary).
- `scripts/runpod_phase2_run1.sh` (run 2-1, G-34) with its runbook `docs/runpod_phase2_run1.md`.

## 0.2.0.dev0 — Phase 1 closed (5.11.2026)

- Second gate run (5.11.2026, code 7186891, a new volume, 0 failed scans): main_v1 reproduced on T3D 591
  and Poseidon3D 34 (T-REPRO); teeth3ds_v1 scored again with the first run's numbers; seed-44 replicate
  valid. Numbers in `docs/phase1/PHASE1_REPORT_uk.md`.
- T-20 approved by the user (G-29): `compare.T20_MARGINS` (mIoU 0.008, TIA 0.008, all GT identified 0.032,
  all correct 0.030, ASSD 0.014 mm, HD95 0.117 mm, TSA 0.003, exp(−TLA) 0.020, TIR 0.006) is the default
  of `dentalseg compare`; `START_MARGINS` stay the floor of `calibrate-margins`.
- T-03 reading fixed (G-31): an extra predicted tooth fails the scan (`all_correct`); baseline and strata
  in `docs/thresholds.md`; K-18 closed.
- Phase 1 gate closed (G-30); Phase 2 starts with its plan for approval (`docs/phase2/PLAN_uk.md`).
- Gate script: after a second replicate the closing note points to `combine-margins` instead of asking
  for another seed (G-27, D-41).
- Known issues K-26 (margins measured on the 591, applied to the 600) and K-27 (GPU non-determinism
  across pods) added.

## 0.2.0.dev0 — Phase 1 gate run and its answers (4.11.2026)

- Gate run results (3–4.11.2026): teeth3ds_v1 reproduced on T3D 591 (T-REPRO passed), all 600 scored
  (score 0.9623), seed-43 replicate valid; numbers in `docs/phase1/PHASE1_REPORT_uk.md`.
- CONV-02 criterion G-26 (`dentalseg.handedness`): a scan counts when its cues agree and the frame's
  midline passes between the central incisors; frame failures listed; `verify-handedness --from-csv`
  judges an earlier measurement again. CONV-02 passed (888/888, 821/821); side table `conv-1`,
  `verified: true` (set by the user); a position against the table is now an error (W06 at error level;
  the validator self-test counts it so).
- T-20 from several replicates (G-27): `dentalseg combine-margins` (largest valid proposal per metric);
  the gate script writes `margins_t20.json` once two replicates exist.
- main_v1 in the gate (D-40): step 12 reproduces main_v1 on T3D 591/600 and Poseidon3D 34
  (`dentalseg training-split`, published keys `main_v1@t3d-test-591`, `main_v1@pos-test-34`); the
  replicate is step 13 and the archive step 14, markers of the earlier numbering are honoured; the
  reproduction summary names the published key; step 1 prints the code's sha256 and commit.
- `check-leakage --report-only`: the two informational leakage reports of step 6 no longer print
  "the job must not start".
- After an independent review of these changes (D-40): the ERR trap is lifted around step 12, so its
  failure no longer stops the replicate; `training-split` exits 2 on counts other than the recorded ones
  and the step reports it; `reproduce` fails a list of another size; `combine-margins` leaves invalid
  replicates out; main_v1's leakage step adds two checks without allowances across the datasets; a stale
  PID file no longer blocks `start`; `/workspace/results_main` is a second place for main_v1's split.

## 0.2.0.dev0 — Phase 1, core and compatibility (1.11.2026, before the gate)

New package `dentalseg` on top of the aligner-seg core (`alignerseg`, unchanged in behaviour unless listed).

- Conventions in code (`dentalseg.conventions`): side table read from the packaged `side_table.json`
  (still `verified: false`), positions, mesial direction, jaw swap and mirror, anatomical translation
  and rotation signs (D-24, G-18), sign written in words.
- Units (`dentalseg.units`, D-28): mm first, crown-sized mm refused, single other unit accepted, cm/inch
  ties refused, declared units; metres added (as the anonymiser).
- Schema 2.0 draft 2 (D-27): new flag codes, nullable fields for what Phase 1 does not assess, rule R24,
  numpy fast path in the validator (validation of a 44 k-vertex scan 7.5 s → 0.05 s).
- Documents (`dentalseg.document`): builder, v1 export (D-31) and v1 import; refusals as documents (D-30).
- Pipeline (`dentalseg.pipeline`): face-count and unit gates, candidate poses with deferral (D-29), STL
  weld ambiguity check (D-33), scene v0 (D-36), both files written per scan.
- Leakage assertion (`dentalseg.leakage`, NFR-02): names, patients, sha256 and pose-free geometry.
- Benchmark harness (`dentalseg.bench`, `dentalseg.compare`, D-34): every listed scan scored, official
  3DTeethSeg'22 aggregation, reproduction check, `compare.md` with patient bootstrap and T-21 verdicts,
  margin proposal from a replicate run.
- CONV-02 tool (`dentalseg.handedness`), label statistics (`dentalseg.labelstats`, PED-07, replaces
  branch A's `label-stats`).
- CLI `dentalseg` (`docs/cli.md`); pod script `scripts/runpod_phase1_gate.sh` (`docs/runpod_phase1_gate.md`).

Changes in the aligner-seg core:
- `collect`: unedited `labeled` files count as pre-labels (CONV-11, `--min-active-seconds-unedited`);
  `saved_at` and `source_file` stripped from everything written for the pod (D-06, D-32).
- `import-teeth3ds` / `teeth3ds.make_split`: validation carved by patient (`--val-by scan` reproduces the
  old split; D-34). `splits.split_from_teeth3ds` follows.
- `scripts/runpod_clinic.sh` refuses to run on clinic data until `CLINIC_PODS_APPROVED=1` (G-06, D-37);
  `collect --zip` says the archive stays on the clinic Mac.
- `export-model --licence-note` writes the dataset manifest into `meta.licence_note` (NFR-05).
- `canonical.estimate_frame(..., flip_anterior=False)`, passed through `prepare_mesh`,
  `Predictor.predict` and `ModelChooser.predict`; the determinant guard reports itself in the warnings.

After the independent review (D-38): dates scrubbed from outside text; `compare` counts candidate
failures and missing values as worse and exits 2 on a failed not-worse test; `bench` content check via
`--leakage-index`; no guessed label status on import; core `predict`/`evaluate` write status `auto`;
no raw file names in messages; R12 finds dates next to "_"; scoring on the v1 view; gate-script fixes.

Phase 1 gate answers (G-19…G-24): seed replicate from the checkpoint's own config with fixed epochs
(`replicate-config`, `replicate-check`, half-margin rule in `calibrate-margins`, never a zero margin);
flag `units_declared` and the refusal journal `refusals.csv`; patient-clean subset with CIs in `bench` and
`compare --clean-list` with open questions; `collect --review-per-batch` (doctor's sample of unedited files);
`jaw_label_conflict` from crown widths (CONV-04 v0, no renumbering).

After the gate answers (D-39): `replicate-check` reads the original run's `metrics.csv` before training and
stops unless the original trained exactly the requested epochs to the end of its schedule (`--checkpoint`
gives the floor `min_lr`); the replicate's own schedule must finish; epochs compared by number;
`calibrate-margins` proposes no margin for a metric with a value missing in either run; every train/val
scan of the replicate must have its preprocessed file, matching the original run's `preprocess/index.csv`
when it is on the volume. A failed pre-check skips the replicate and still packages the gate results; every
replicate file and training folder carries its seed, so `SEED=44` never resumes seed 43's checkpoint; with the
gate done, `REPLICATE=1` without `restart` runs only the replicate.

After an independent review of the replicate path (D-39, items 7–12): the original run folder is used only if its
`metrics.csv` carries the checkpoint's best epoch and val mIoU; the whole learning-rate schedule is checked
(`replicate.expected_lrs`): the original must follow a fixed plan, the replicate its own; an earlier attempt of
the seed with another plan, the baseline's own seed and a different epoch count (tolerance 0) are refused; the
model file is written atomically; bench summaries record their environment (code sha256, torch, numpy,
device, mode), `same-environment` compares two, `calibrate-margins --env1/--env2` refuses different ones and the
gate script re-scores the baseline when they differ; failures and gaps in both runs also block a margin; the
closing message names an invalid replicate or `another_seed_needed` with the next seed's command.

After the first gate run on the pod (G-25, 3.11.2026): Teeth3DS+ holds the same scan under two IDs (23 groups,
12 test scans with a copy in training). `check-leakage` and `bench --allow-content-duplicates REASON` list these
instead of refusing them, for official benchmark lists only; the patient-clean subset counts IDs of one content as
one patient; `duplicate-labels` reports every group and how its copies' labels differ; the gate script passes
the allowance, writes the reports in step 6 and re-runs its self-tests when the code changed.

Tests: see the Phase 1 report for counts; new tests under `tests/dentalseg/` and
`tests/test_collect_conv11.py`; golden STL weld arrays from three.js 0.160.0 in `tests/data/weld/`
(`tools/weld_golden.mjs`).
