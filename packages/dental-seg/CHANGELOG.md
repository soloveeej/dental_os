# Changelog

## 0.2.0.dev0 — the development chat's history folder; the new builder's archive tried end to end (9–10.12.2026)

- **`docs/history/chat-inventory-2026-12-09_uk.md`:** what the development chat and its session held on 9.12.2026
  and where each thing lives now - the cache, the attachments with size and sha256, decisions, the user's typed
  answers word for word (the wording of the Phase 1 gate answers behind G-19…G-24 was in the chat only), numbers
  with their source, commands, errors, open questions, and what was not kept and why. Files with patient
  identifiers are named, not copied.
- **`docs/history/project-note-2026-11-25_uk.md`:** the long project note `claude/dental-seg.md` word for word as
  it stood until 9.12.2026; the note itself is now short and points here and to `docs/STATUS.md`.
- **`docs/history/review-prompts.md`:** the five tasks given to independent reviewers in Phases 0 and 1, word for
  word, with what each review found.
- **`docs/history/claude-docs/`:** the chat's three Claude Docs documents exported to Markdown on 10.12.2026, each under
  a comment with its link, revision and export date: the plan of Phase 2 (revision 18), the instruction for pod run
  2-1 (revision 6), the instruction for the Phase 1 gate on RunPod (revision 25). Compared with the package's own
  files line by line (`docs/history/claude-docs/README.md`): the plan in Claude Docs stopped on 6.11.2026 and calls
  the two decisions of that day G-36 and G-37, which have been G-38 and G-39 since the numbers were shifted on
  8.11.2026; the gate instruction is a different text about the same runs. Nothing was merged and no document was
  corrected; the package's files stay the ones the work follows.
- **`docs/history/runs-2026-12-10/`:** the logs of the checks of 9–10.12.2026 that `docs/phase2/test_run.txt` records
  in words.
- **18.12.2026, the weights collected for the owner; no change to the product.** Every weight file of the trainings,
  ten in all, was found in archives on the owner's Mac and copied, checked by sha256, into one folder there. Four
  were not registered and are in the repository's `models/registry.yaml` now: the seed-43 replicate of the Phase 1
  gate with its two training checkpoints, and the self-training student of 30.10.2026. They are marked
  `restore: on_request`, and the skill's `restore_models.py` puts them back only with `--all`. Two findings for the owner
  are in `docs/STATUS.md` (Next step, item 8): the seed-43 weights, taken for lost in G-41 and K-26, exist; pod run
  2-5 was run on 12–13.11.2026 from the archive of 12.11 and its results were never sent to the chat.
- **G-62, G-63 (the user's answers of 10.12.2026):** the plan in Claude Docs got a note at its top (its revision 19:
  not updated after 6.11.2026, the plan in force is `docs/phase2/PLAN_uk.md`, its G-36 and G-37 are G-38 and G-39);
  the package's two skills stay in `skills/` until the repository's consolidated step.
- **`docs/history/reviews/2026-12-10-skills/`:** the tasks and reports of the three agents that read the package's
  skills (`skills/dental-os-seg`, `dental-os-pod-run`, `dental-os-audit-fix`) without the chat's context, word for
  word - a chat's history keeps an agent's task and never its report. What was fixed after each reading is in
  `docs/phase2/test_run.txt`.
- **`docs/phase2/analysis_scripts/tools/build_pod_zip_old.py`:** the pod archive builder as it ran from 10.11.2026,
  kept as evidence of how the archives of runs 2-4 and 2-5 were made; `scripts/build_pod_archive.py` supersedes it.
- **Tried:** an archive built by `scripts/build_pod_archive.py` at 9f96fc4, extracted, and the run 2-5 script on
  synthetic data from it: 12 steps, exit 0, the privacy scan clean (`docs/phase2/test_run.txt`).
- Documents only: no change to the product, the schema, the tests or the pod scripts.

## 0.2.0.dev0 — the pod archive builder and the chat's analysis scripts in the repository (D-92; 9.12.2026)

- **`scripts/build_pod_archive.py`** builds `dental-seg-runpod-<commit>.zip` and its `SHA256SUMS` file from a commit
  of `main` and the registered model files, then reads the archive back: tracked files byte-identical to the commit,
  nothing unexpected, the models' registered sha256, the privacy guard. It prints the code sha256 the pod will show.
  Until now the builder lived only in the session's scratch folder (written 10.11.2026) and was lost with it.
  - At fd2188b it reproduces what was recorded for the archive of 18.11: 301 tracked files, code sha256
    1d4062319f0e6162, the guard passing on 302 files. The archive sent on 18.11 stays the one to run.
  - `tests/dentalseg/test_ds_pod_archive.py`: 8 tests; three deliberate breakages each fail one.
- **`docs/phase2/analysis_scripts/`:** 19 one-off scripts behind numbers of the run 2-2…2-4 reports and of the audit
  checks, recovered word for word from the chat's history, with a README. Four run again on the run 2-4 archive
  reproduce the report. Evidence only: not maintained, not tested.
- No change to the product, the schema or the pod scripts.

## 0.2.0.dev0 — stage 6 tooling: `dentalseg clinic-test` on the clinic Mac (D-91; 25.11.2026)

- **`dentalseg clinic-test`** (`dentalseg/clinic.py`): the selection's test scans that the collect output holds with
  clinician-reviewed labels and no `deferred` tag (`list.csv` says why any other is left out) through the product,
  once per route (the pipeline's network with its second route; each `--candidate NAME=CHECKPOINT`); the documents
  scored against the reviewed labels - T-01…T-04, T-06, OUT-50's bad scan (`spill` per T-17, `bad_scan`), T-14 with
  and without the second route and against the wrong numbers alone, OUT-49's reliability table and ECE, T-13 under the
  swapped name, runtime; paired comparison (indicative); resumes a stopped run; `clinic_test_results.zip` only after a
  clean privacy scan. Runbook `docs/phase2/clinic_test_uk.md`.
- **`dentalseg predict --list`**; the predict loop is shared (`cli.predict_files`, `predict_setup`, `predict_one`,
  `build_parser`) - predict's behaviour unchanged.
- **`privacy-scan --deny-table`** (`privacy.deny_values_from_tables`): the deny list from `ids.csv` and
  `scans_private.csv`.
- **Docs:** EV-31 (10 bins), EV-32 (0.90, the 99th percentile, 90 s); T-21's example corrected to 73–98 % (exact);
  OUT-49, OUT-50, NFR-07, NFR-10 notes; K-08.
- **Tests:** `tests/dentalseg/test_ds_clinic.py` (15).

## 0.2.0.dev0 — `dentalseg predict` wrote no document with its default `--device auto` (D-90; 25.11.2026)

- **Fixed:** `provenance.device` takes `cpu` or `gpu` from the device the predictor resolved
  (`pipeline.document_device`); the option itself (`auto`, `cuda`, `mps`) made every document invalid, so only
  `--device cpu` wrote any. Edge-suite's documents now name the device that ran (they said `cpu` on GPU pods).
- **Tests:** `tests/dentalseg/test_ds_device.py` (10).

## 0.2.0.dev0 — OUT-51: `dentalseg predict --meshes`; a deferred labelling exports nothing (D-89; 25.11.2026)

- **`--meshes`** (`pipeline.write_meshes`, `segmented_ply`): `<scan_id>_segmented.ply` (per-vertex `label` = v1 code,
  `code` = 2.0 code, the labeler's colours), `crowns/<scan_id>_<FDI>.stl`, `objects/<scan_id>_object1.stl`; the
  document references them with sha256 (`teeth[].crown_mesh`, `objects[].mesh`); no schema change.
- **A deferred labelling** (`orientation_uncertain`) writes no crowns or meshes, `--crowns` included; the document
  says `scan_deferred`.
- **`alignerseg.io.save_ply`:** optional extra integer vertex properties (`extra`).
- **Tests:** `tests/dentalseg/test_ds_meshes.py` (5). OUT-51 done in `docs/requirements`.

## 0.2.0.dev0 — G-49: the second route, `dentalseg predict --second-route` (D-88; schema 2.0.0-draft.5; 25.11.2026)

- **`--second-route CHECKPOINT`** (off by default; `pipeline.second_opinion`): a second network's numbering against
  the pipeline's by run 2-4's measure (`numbering2.disagreement`); a disagreement, or a route that cannot run, is the
  review flag `second_route_disagrees` (pairs in FDI); the pipeline's labels never change; refused with
  `--renumber apply`.
- **Schema `2.0.0-draft.5`:** flag code `second_route_disagrees`; `provenance.second_route` ({name, sha256,
  licence_note, agrees} or null: `not_requested`, `not_applicable`); rule R25; invalid examples I39-I42.
- **`docs/engineering_constants.csv`:** EV-30 (4 mm, 20 mm²). The fusion is named as it is: `dentalct analyze` /
  `run --scan` (there is no `dentalct fusion`).
- **Tests:** `tests/dentalseg/test_ds_second_route.py` (6).

## 0.2.0.dev0 — audit P2-11: `dentalseg predict --crowns` for the CT fusion (D-87; 18.11.2026)

- **`dentalseg predict --crowns`** (`pipeline.write_crowns`): `crowns/<scan_id>_<FDI>.stl`, one STL per labelled
  tooth in mm in the scan file's frame - what `dentalct fusion` reads; off by default, a refused scan has none.
- **Tests:** `tests/dentalseg/test_ds_crowns.py` (5); CONV-10 on the dental-ct phantom pair in the repository's
  `tests/test_seg_ct_fusion.py`. CONV-10 and OUT-51 partial in `docs/requirements`.

## 0.2.0.dev0 — audit P3-07: the engineering constants registered (D-86; 18.11.2026)

- **`docs/engineering_constants.csv`:** 29 rows (EV-01…EV-29) with value, use, status (decided / measured /
  provisional / verify) and source; `docs/thresholds.md` points to it. No value changed.
- **Tests:** `tests/dentalseg/test_ds_constants_register.py` (3): complete rows, known statuses, every snippet in
  its file.

## 0.2.0.dev0 — audit P3-08: IN-06 says what G-20 decided (18.11.2026)

- **`docs/phase0/tools/reqdata.py` → `docs/requirements`:** IN-06's text, test and target: mm, µm and m from the
  size; cm and inch only when stated (`units_declared`); never a wrong unit (T-13).

## 0.2.0.dev0 — audit P3-03: checkpoints read with weights_only=True (D-85; 18.11.2026)

- **`alignerseg.train`** (`export_model`, resume) and **`dentalseg.replicate`:** `torch.load(..., weights_only=True)`.
- **Tests:** `tests/test_weights_only.py` (2): every `torch.load` in `src` passes `weights_only=True`.

## 0.2.0.dev0 — audit P3-02: T-REPRO as the code applies it (18.11.2026)

- **`docs/thresholds.md`:** a value reproduces within tolerance + 0.0005 (the published three decimals' rounding).
- **Tests:** `test_t_repro_allows_the_rounding_of_the_published_three_decimals` (0.0024 passes, 0.0026 fails for
  mIoU; 0.0034 / 0.0036 for TIA; ungated metrics only reported).

## 0.2.0.dev0 — audit P3-05, P3-06: the test counts say their conditions (18.11.2026)

- **`docs/STATUS.md`:** a note at the top says how its test counts reproduce (torch, the two models, which
  command, the pod archive's three registry skips). P3-06 was already fixed in the project note.

## 0.2.0.dev0 — audit P2-10: the official scorer's version recorded (D-84; 18.11.2026)

- **`docs/phase1/official-scorer.md`:** the challenge repository's commit and the sha256 of `evaluation.py`,
  `jsonloader.py` and the four split files read (the split files equal the pods'); the file's history (published
  8.6.2023, unchanged) and licence history (root MIT `LICENSE` removed 21.10.2026); its functions compared with
  ours by syntax tree and numerically. Nothing of it copied or run.
- **`docs/licenses.md`:** no longer says the script runs on the pod. K-20 updated.

## 0.2.0.dev0 — audit P2-08: the patient-clean counts name their list (D-83; 18.11.2026)

- **`docs/thresholds.md`, K-16, `docs/phase1/PHASE1_REPORT_uk.md`:** 227 patient-clean scans of the 600, 226 of the
  591 accepted (checked on the gate archives; both merge same-content IDs, G-25). No code changed.
- **P2-09** was fixed on 8.11 (ed41900, 4f3a904; `tests/test_anchor_contract.py`): recorded in `docs/STATUS.md`.

## 0.2.0.dev0 — pod run 2-5: the code archive rebuilt from main after the audit fixes (G-61; 18.11.2026)

- **`docs/runpod_phase2_run5.md`:** run only the archive of 18.11 (`dental-seg-runpod-<commit>.zip`, its sha256 in
  the `SHA256SUMS_…` file sent with it, checked with `shasum -a 256 -c` on the Mac before the upload); the archives
  of 12.11 and 13.11 are withdrawn. Plan and estimate unchanged (G-52). The review flag of G-56 is new in this run.
- No code changed.

## 0.2.0.dev0 — audit P1-05: a contradicting --jaw gets a refusal document; the clinic side check (D-82, G-58…G-60; 13.11.2026)

- **`predict_scan`:** a `--jaw` that contradicts the scan id gets a refusal document (`jaw_label_conflict`, severity
  refuse; the scan id's jaw kept) instead of an exception; an unverifiable jaw keeps its review flag (G-58).
- **`docs/phase2/side_check_clinic_uk.md`:** the clinician's side check on 5–10 clinic scans with dental charts (G-59).
- **Tests:** `test_a_jaw_that_contradicts_the_scan_id_gets_a_refusal_document`.

## 0.2.0.dev0 — audit P2-01: the risk register refreshed (D-81; 13.11.2026)

- **`docs/phase0/tools/riskdata.py`:** statuses open / mitigated / verified / closed with an `evidence` column; 12
  rows mitigated, 3 closed, 27 open; H15 and P02 brought up to date; new P17 (state split between chats and the
  repository) and P18 (a rule chosen on the test set).
- **`build_docs.py`:** checks the statuses, that every status other than open has evidence and that every ID and
  file the evidence names exists; prints the count per status. `docs/risk_register.csv|md` regenerated.

## 0.2.0.dev0 — audit P2-03: no unmeasured claims in refusals and imports; schema draft 4 (D-80; 13.11.2026)

- **Schema `2.0.0-draft.4`:** `mesh.components`, `quality.repairs`, `scene.scene_type` and `scene.partial` may be null
  with a reason; invalid examples I36-I38 (a null without its reason, R09).
- **`document.build`:** these four are null unless the caller measured them (`unmeasured=` names the reason); a
  refusal passes `not_applicable`, an import of labels gets `not_implemented_in_this_version`. The product path
  (`predict_scan`) still measures all four.
- **Tests:** `tests/dentalseg/test_ds_unmeasured.py` (4).

## 0.2.0.dev0 — audit P2-02: the model that labelled the scan in its provenance (D-79; 13.11.2026)

- **`predict_scan(..., model_metas=)`:** with a model chooser (`--checkpoint-base`), `provenance.model` is the model
  the report names for the scan (name, sha256, licence note); `dentalseg predict` and `edge-suite` pass the notes.
- **Tests:** `tests/dentalseg/test_ds_provenance.py` (4).

## 0.2.0.dev0 — audit P2-07 / G-56: a review flag whenever tidy_last_molars takes a tooth away; the EC-02 test (D-78; 13.11.2026)

- **`alignerseg.postprocess.tidy_flags`:** one flag text per tidied scan ("last molars tidied (38 -> 37): the tooth
  count changed, check"); `Predictor._report` adds it, so `needs_review` turns on. The step and its thresholds stay.
- **dental-seg:** the text maps to `numbering_uncertain` (review, scan); no schema change.
- **Tests:** `tests/dentalseg/test_ds_ec02.py` (7).

## 0.2.0.dev0 — audit P2-04: a determinism test (D-77; 13.11.2026)

- **Tests:** `tests/dentalseg/test_ds_determinism.py` (2): the same scan twice on CPU gives byte-identical documents
  (`runtime_s` aside; v1 files whole), with a random-weight network and with teeth3ds_v1. No code changed.

## 0.2.0.dev0 — audit P1-07: one v1 table, checked code by code (D-76; 13.11.2026)

- **`dentalseg.v1map`:** the one table from 2.0 codes down to v1, used by `dentalseg.document` (`v1_code`,
  `v1_codes`) and by `build_schema.py` (the `v1_code` column of `schemas/label_codes.csv`). No mapping changed.
- **`schemas/label_codes.csv`:** two stale role texts corrected (side table verified since G-26; primary codes are
  IGNORE in training); `v1_code` unchanged.
- **Tests:** `tests/dentalseg/test_ds_v1map.py` (4): every code of the CSV, the rule itself, each code's training
  role against `fdi_to_class`. The audit's breakage B12 now fails them.

## 0.2.0.dev0 — audit P1-06: cm and inch only when stated (D-75; 13.11.2026)

- **`dentalseg.units.detect_units`:** the size is read only as mm, µm or m; inches are no longer taken from the size
  (they were below 50.8 mm), so a 15 mm object stored in cm is refused instead of read as a 38 mm arch in inches.
  The refusal gives the size read as cm and as inch side by side and asks for `--units`. G-20, T-13 and the code
  now agree; K-13, IN-06 and `docs/cli.md` updated.
- **Tests:** `test_ds_units.py`: the 15 mm case, arches in inches refused until stated, the size sweep with "never a
  wrong unit" at every size.

## 0.2.0.dev0 — audit P1-02: children's scans, the declared dentition stage (D-74, G-55, G-57; 13.11.2026)

- **`alignerseg.dentition`:** the stages `permanent`, `mixed`, `primary` and the list of rows `name,dentition` (comma
  or semicolon, Excel's BOM; errors give the row, never the name).
- **`dentalseg predict --dentition STAGE | --dentition-list CSV`:** a scan declared mixed or primary gets a refusal
  document - `primary_permanent_ambiguous` (refuse), deferred `primary_or_supernumerary`, no teeth, no numbers - and
  a row in `refusals.csv`; the network does not run on it. `predict_scan(..., dentition=)`; the stage enters the
  config of a numbered document; a run with nothing declared prints a note; a bad list exits 2 before the model
  loads.
- **`alignerseg prelabel --dentition | --dentition-list`:** no pre-labels for such a scan, a "refused: ..." row in
  `summary.csv` (same columns); **`alignerseg select --dentition-list`** leaves declared scans out, also those
  pre-labelled before the list existed.
- **Technician's instruction:** `docs/data-protocol.md` §4 and §6, `docs/labeling-guidelines.md`; `docs/cli.md`;
  K-38 (an undeclared child's scan is still numbered as permanent); IN-22 noted.
- **Tests:** `tests/dentalseg/test_ds_dentition.py` (8), `tests/test_dentition.py` (9), `tests/test_selection.py`
  (+1).

## 0.2.0.dev0 — audit P1-03: the jaw rule's results on the 600 marked in-sample (D-73; 13.11.2026)

- **Documents only, no model change:** every jaw result on the 600 official test scans (runs 2-1 to 2-5) is marked
  in-sample for the two-cue rule, which was formulated after six misses there were seen; its classifier and
  thresholds come from out-of-fold training probabilities only (`docs/phase2/conv04.md`, `docs/thresholds.md` T-13,
  STATUS, K-35). T-13's jaw criterion rests on lists the rule has not seen: Poseidon3D (34 of 34 swaps flagged, run
  2-3) and the clinic test (not run yet). K-37: synthetic arches are no test of the rule.

## 0.2.0.dev0 — audit P1-04: pod outputs sealed on the pod (D-72; 13.11.2026)

- **`dentalseg register-models`** (`dentalseg.podseal`): registry entries and sha256 for every model file of a pod run,
  written before the archives are packed; the licence note and training summary come from the model's metadata;
  a model without a licence note exits 2.
- **`scripts/runpod_phase2_run5.sh`:** step 12 writes the registry entries into the run folder, packs the results and
  ends with `SHA256SUMS_phase2_run5.txt` and the `shasum -a 256 -c` check for the Mac; the diagnostic archive of a
  stopped run gets its sha256 too. Runbook updated.
- **Tests:** `test_ds_podseal.py` (5).

## 0.2.0.dev0 — audit P0-01: synthetic scan names only; the repository guard reads file contents (D-71; 13.11.2026)

- **Privacy (P0):** the names of real exports are gone from the package — card numbers with scan times in the
  anonymiser's docstring, its tests and `docs/data-protocol.md`, a patient's surname with a scan time and two patients'
  initials in `test_real_export_quirks`, the surname in a code comment. In their place synthetic names of the same
  shape: a word prefix (`demo_…`) and scan times in 2090–2099; placeholders in the documents. The schema's invalid
  example I35 uses a synthetic name too (`build_schema.py`, regenerated).
- **Guard:** the repository's pre-commit guard now refuses text files holding a card number with a scan time, a name
  or initials with a scan time, or a card number with a date (D-71); a year 2090–2099 marks a synthetic example.
- **History:** rewritten on the user's decision (G-53, audit Л-5): no commit holds the old names; old hashes map to
  new ones in the repository's `docs/history-rewrite-map.txt`. K-36 closed.
- **Tests:** `tests/test_anonymize.py` rewritten on synthetic names (20 passed); repository tests +14 (45 passed).

## 0.2.0.dev0 — stage 4: merge variant, boundary refinement on the command line, pod run 2-5 script (D-70; 12.11.2026)

- **`drop_small_teeth(..., edges=)`:** the merge variant. A fragment joins the label it touches most along its border
  when that is a tooth not dropped itself, gingiva otherwise.
  - `InferConfig.min_tooth_merge`, `--min-tooth-merge`.
  - The decimated labels and probabilities follow the same target; the automatic fix names it.
- **`--refine-full`, `--refine-lam`, `--band-mm`** on `predict`, `bench` and `edge-suite`: the full-resolution
  boundary refinement, which was in the core but off. Default unchanged (off), recorded in the documents' config and
  the bench summary.
- **`scripts/runpod_phase2_run5.sh`** and runbook `docs/runpod_phase2_run5.md` (proposed, D-70): boundaries,
  fragments, partial-scan cues, the edge-case suite with the mirror augmentation, main_v1 on Poseidon3D.
  - Bench variants run as `_bench:<variant>@<val|test>`; the boundary setting for the 600 is chosen on the
    validation scans by a fixed rule.
- **Tests:**
  - 1 more in `test_ds_numbering2.py` (merge);
  - 1 more in `test_ds_fragments.py` (options reach the predictor);
  - the run-script lint and the `ctx` test cover the new script.

## 0.2.0.dev0 — stage 4: partial-scan cues from the mesh, measured and recorded (D-69; 12.11.2026)

- **`dentalseg.partial`**:
  - `partial_cues`: the open boundary through each tooth's label over the tooth's size (`cut`, `cut_max`), teeth per
    side by code and by geometry, boundary lengths;
  - `cue_partial` with calibrated thresholds — none yet (`PARTIAL_CUE_THRESHOLDS = None`).
- **Where the cues go:**
  - the pipeline passes them to `classify_scene`; the partial flag stays "not U-shaped" until thresholds exist;
  - with `keep_result`, documents carry them as `_partial_cues`;
  - `bench` and `edge-suite` records carry them, with the U-shape cue, as `partial_cues`.
- **`dentalseg partial-cues`**: calibration data from training scans with their ground truth, whole and cropped as
  EC-18 crops the test scans, with a summary of how often candidate levels fire on full scans and on each crop kind.
- **Tests:** `tests/dentalseg/test_ds_partial.py` (7); records of `bench` and `edge-suite` checked for the cues.

## 0.2.0.dev0 — stage 4 on CPU: the small-fragment rule (off by default), partial scans analysed (D-68, D-69; 12.11.2026)

- **`alignerseg.postprocess.drop_small_teeth`**: after full resolution, a predicted tooth with fewer vertices than a
  fraction of the scan's median predicted tooth becomes gingiva (nothing below three teeth).
  - `InferConfig.min_tooth_fraction` (default 0 = off); `Predictor.predict` updates the decimated labels and
    probabilities too and lists each drop among the automatic fixes.
  - `--min-tooth-fraction` on `predict`, `bench` and `edge-suite`; recorded in the documents' config and the bench
    summary.
- **`numbering2.small_teeth_map`** and `numbering-eval --fragments T` (mode `network+frag`): the same rule on the
  records, exact for mIoU, TIA and every number correct; `summarize` counts the scans with a dropped tooth.
- **Measured** on the run 2-4 records (note `docs/phase2/stage4_fragments_uk.md`): teeth3ds_v1 +12 / −0 scans with
  every number correct at 0.1. Proposed for the next pod run (D-68); a partial cue from the mesh proposed for EC-18
  (D-69).
- **Tests:**
  - `tests/dentalseg/test_ds_fragments.py` (2, with the real model);
  - 3 more in `tests/dentalseg/test_ds_numbering2.py`.

## 0.2.0.dev0 — mirror test-time augmentation on by default for teeth3ds_v1 (G-48; 12.11.2026)

- **Decisions:** the user adopted D-64…D-67 (G-47…G-50). Numbering v2 stays off; two routes become an option for
  the clinic test; stage 4 goes on with small fragments and partial scans, then boundaries.
- **`--tta-mirror auto|on|off`** on `predict`, `bench` and `edge-suite` (a bare flag still means `on`).
  - `auto` turns the augmentation on only for the model files it was adopted for:
    `pipeline.MIRROR_TTA_ADOPTED`, keyed by sha256 — the registered teeth3ds_v1.
  - Default: `auto` in `predict`, the product path. In `bench` and `edge-suite` the default stays `off`, so earlier
    run scripts measure what they measured.
  - With `--checkpoint-base` each model gets its own setting; main_v1 stays off until measured.
- **Records:**
  - `predict` puts the resolved setting into the documents' config (`config_sha256`);
  - `bench` writes it per model into the summary (`inference.tta_mirror`, `inference.tta_mirror_base`);
  - `edge-suite` names it in its report title.
- **`_predictor`** returns the resolved inference options as a third value.
- **Tests:** `tests/dentalseg/test_ds_tta_default.py`, 11 tests:
  - the adoption per model file; the adopted hash equals the registry's teeth3ds_v1;
  - the defaults per command;
  - the real models: teeth3ds_v1 on, main_v1 and B off under `auto`.

## 0.2.0.dev0 — run 2-4 analysed; offline edge check matches cases by row (12.11.2026)

- **Run 2-4 results** (`docs/phase2/run4_results_uk.md`; D-64…D-67 proposed in `docs/decisions.md`).
  - Numbering v2: no gain on the 600 or on validation; proposed not to adopt (D-64).
  - Mirror test-time augmentation on teeth3ds_v1: not worse on all nine metrics, better on seven; proposed for
    adoption (D-65).
  - Two routes as an option for the clinic test (D-66); small fragments, partial scans and boundaries next (D-67).
- **Fix:** `numbering2.edge_checks` matched the offline edge rows to the suite's outcomes by case name only. A real
  scan can be a case of several rows (EC-01, EC-07, EC-31), so the check reported 9 false differences on the run 2-4
  records. It now matches row, kind and name. Test
  `test_edge_checks_keep_rows_apart_when_a_scan_is_in_several`.

## 0.2.0.dev0 — run 2-4 script: stopped at once on a real pod (11.11.2026)

- **What happened.** The first attempt of pod run 2-4 (archive `main` @ 2e14eaf) stopped before step 1.
  - `ctx` in `scripts/runpod_phase2_run4.sh` ended on `[ "$threads" -lt 2 ] && threads=2`.
  - With 8 or more CPUs that test is false, so the function returned 1, and `set -e` stopped the run.
  - The smoke run had 2 CPUs, where the test is true, so it could not show this. Nothing ran on the pod.
- **Fix.** `ctx` uses `if` statements and returns 0.
- **New tests** (`tests/dentalseg/test_ds_runscripts.py`):
  - no function of a pod script ends on a conditional assignment;
  - `ctx` of every pod script returns 0 with 1, 2, 8 and 96 CPUs, with and without the augmentation.
  - Both fail on the old script, with 8 and 96 CPUs.
- **Smoke run** repeated with `nproc` faked to 96.

## 0.2.0.dev0 — stage 4 on CPU: numbering v2, offline evaluation, pod run 2-4 script (D-63; 10.11.2026)

- **Numbering v2** (`alignerseg.numbering`): `FittedTerms` replaces the hand-set terms with a fitted model.
  - Shape: per jaw and type a Gaussian of log md, bl and crown height after the patient's scale.
  - Missing teeth: per type the frequency between present teeth; per side the last tooth.
  - `decide_numbering` takes the terms; `renumber_teeth(..., model=)`.
  - `tooth_features` also measures bl and height as the jaw check does.
  - `NumberingConfig` gains `w_shape`, `shape_cap`, the bounds of the missing cost and `free_ends` (partial scans).
- **`dentalseg.numbering2`**:
  - records of predictions, ground truth and edge cases;
  - exact rescoring after a relabelling of whole teeth;
  - fitting from ground truth (or, coarser, from the jaw check's table) and tuning on validation records;
  - the modes network / v1 / v2 / v2_flag; two routes' disagreement as a review flag;
  - edge rows judged offline;
  - checks that the records reproduce the pipeline.
- **New commands:** `numbering-gt`, `numbering-fit`, `numbering-tune`, `numbering-eval`.
- **New options:**
  - `bench` / `edge-suite --export-numbering` (records; the scores and verdicts are unchanged);
  - `edge-suite --kinds`;
  - `--tta-mirror`, `--renumber`, `--numbering-model` on the model commands.
- **Supporting changes:**
  - `official_3dteethseg(return_matches=)`, `score_scan` / `score_row(return_matches=)`;
  - `predict_scan(keep_result=)`;
  - `edgesuite.corresponding` (one place for the vertex correspondence of relative checks);
  - `InferConfig.numbering_model` (off by default).
- **Privacy scan:** `.jsonl` files are read, as strictly as `.json`. Test.
- `scripts/runpod_phase2_run4.sh` (runbook `docs/runpod_phase2_run4.md`), 11 steps:
  - both networks with and without mirror augmentation, in parallel, on their validation scans and the 600, with
    records;
  - ground-truth records of the training scans;
  - comparisons; the full edge-case suite;
  - numbering v2 offline;
  - the archive.
- Tests: `tests/dentalseg/test_ds_numbering2.py` (24, synthetic arches). `numbering-eval --gt-check`: the model alone
  on held-out ground-truth arches; the run 2-4 script also exports the test scans' ground truth for it (never for
  fitting).
- Design and the first look at real numbers: `docs/phase2/stage4_numbering_v2_uk.md`.
- G-46: run 2-4 approved with the mirror augmentation (≈ 3.5–4.5 h).

## 0.2.0.dev0 — run 2-3 results; edge-suite and privacy-scan fixes (10.11.2026)

- Run 2-3 analysed (`docs/phase2/run3_results_uk.md`):
  - D-59: teeth3ds_v1 stays the pipeline's network, and B becomes the second route;
  - D-61: candidate C not now — adopted (G-45: revisited after the clinic test);
  - D-62: stage 4 starts on CPU.
- `edge-suite`: `tooth_check` reads the scorer's extra teeth as a list of codes. It stopped on two or more and wrote
  a single code as a count. It now returns the count and the codes, and the messages name the codes (D-60). Test.
- `privacy-scan`: digits after the decimal point of a number are not a date. Run 2-3's 9 false errors came from
  coordinates in edge-case documents. A date after a word, an underscore or with separators is still found; the
  validator is unchanged. Test.
- `scripts/runpod_phase2_run3.sh`: the per-case edge documents leave the results folder whether the suite finished
  or not, and the archive skips `edge_*/docs`.
- Known issues: K-34 (B's numbering where teeth are missing; mirror and density stability) and K-35 (the jaw rule on
  B's predictions) added; K-22 and K-27 updated with run 2-3.

## 0.2.0.dev0 — pod run 2-3 script: candidate B's full training (G-43, G-44; 9.11.2026)

- `scripts/runpod_phase2_run3.sh` (runbook `docs/runpod_phase2_run3.md`), 13 steps:
  - candidate B trains for 4 h on the candidate split, resuming after a break;
  - B and teeth3ds_v1 run on the 600 through the pipeline with the same code, each after its leakage assertion;
    B's assertion allows no shared content;
  - comparison with the T-20 margins on the frozen slices; the 9 added test scans per scan; the packaged jaw
    check on both models' predictions;
  - the edge-case suite (generated rows and EC-07) on both models;
  - main_v1 on Poseidon3D's 34 test models, the jaw rule's independent test;
  - two renders;
  - the privacy scan, `results_phase2_run3.zip` and `models_phase2_run3.zip`.
- The frozen slices are rebuilt from the run's import and compared (a report, never a stop).
- A failure in the edge-case suite, Poseidon3D or the renders is recorded and the run goes on.
- On a new pod after a late failure, step 6 takes B's model from a downloaded `models_phase2_run3.zip` placed in
  `/workspace` instead of training again.
- Decisions: G-43 (A gets no full training), G-44 (run 2-3 approved, ≈ 8.5 h); D-57 corrected — the Poseidon3D
  test runs main_v1.
- `alignerseg import-poseidon3d` and `import-tsinghua`: the first line of `format_report.txt` no longer carries the
  run's date and time (D-06). The smoke run's privacy scan warned on it. Tests check both reports.

## 0.2.0.dev0 — run 2-2 results; the privacy scan ignores digit runs inside digests (9.11.2026)

- Run 2-2 analysed (`docs/phase2/run2_results_uk.md`):
  - candidate B is the one to train;
  - A gets no full training (D-56, proposed);
  - the D-44 second pass stays off (D-58);
  - run 2-3 proposed: B only, ≈ 8.5 h (D-57).
- `dentalseg privacy-scan`: a date-like digit run inside a hex run of 16 or more characters (a sha256 or md5 digest)
  is not reported. Five such false warnings came from `leakage/index.csv`. The validator's rule R12 is unchanged.
- Test: digit runs inside digests are not dates, and a real date next to a digest still is.
- Known issues: K-32 closed; K-19, K-29 and K-30 updated with run 2-2.

## 0.2.0.dev0 — run 2-2 stopped at step 5; the leakage check fingerprints excluded test scans from the zips (D-55)

- `dentalseg check-leakage --zips`: scans missing from the folders (such as test scans the import excluded) are
  fingerprinted from the dataset zips.
- `dentalseg candidate-split --expect`: exits 4 when the fingerprints the frozen split lacked alone explain the
  difference. The rebuilt split then replaces the frozen one; any other difference still exits 3.
- Run 2-2, step 5 passes the zips to the leakage check, and steps 6–9 use the split that step 5 built.
- `alignerseg synth --format teeth3ds-zip --mislabel-test N`: test scans whose labels are mirrored left to right,
  which the import rejects. Run 2-2's smoke run uses one, so it now covers this path.
- Tests: the zips in the leakage check; exits 0, 3 and 4 of `candidate-split`; the import rejects the
  mislabelled test scan, which stays in the official test list.

## 0.2.0.dev0 — the work of 6–8.11 brought into the monorepo (8.11.2026)

- The five commits made outside the monorepo since its import (run 2-1 analysed, CONV-04 v1 in the pipeline, stage 0
  with the D-44 fixes and candidates A and B, the run 2-2 approval, the answer on K-26) applied on top of `main`.
  The IDs they had given are shifted past the ones `main` already held: decisions G-38…G-41 (were G-36…G-39),
  known issues K-29…K-33 (were K-28…K-32).
- The packaged jaw model `src/dentalseg/data/jawcheck_v1.json` and the fixture
  `tests/data/jawcheck/t3d_test_gt_rows.csv` stay in git as an explicit exception to the repository's rule on
  weights and datasets (the user's answer, 8.11.2026; root `docs/architecture.md`).

## 0.2.0.dev0 — Phase 2: stage 0, the D-44 fixes, candidates A and B, run 2-2 script (8.11.2026)

- **Stage 0:**
  - the candidate split with same-content IDs merged before splitting (`candidate-split`, `candsplit.py`; frozen
    in `docs/phase2/splits`, D-46);
  - frozen slices of the test set (`slices`, `slice-report`, `compare --slices`; `docs/phase2/slices`, D-47);
  - the edge-case suite (`edge-suite`, `edgesuite.py`; catalogue `data/edge_cases.json` generated by `build_docs.py`,
    D-48);
  - mesh defects found, logged and safely repaired in every prediction (`repair.py`; `quality.repairs`,
    `mesh.components`, labels 255 for floating pieces and vertices on no face; vertex map null with reason
    `not_applicable`, D-49);
  - the automated privacy scan (`privacy-scan`, D-50). Its first findings were on our own artefacts, so licence
    notes now carry no date: the packaged jaw model `data/jawcheck_v1.json` (note text only, the model is
    unchanged), the Teeth3DS+ import summary, and run 2-2's note. The permission's date stays in
    `docs/licenses.md`.
- **D-44 (D-51):**
  - optional second pass re-centred on the dental midline (`--midline-pass`; `archshape.py`;
    `prepare_mesh` / `Predictor.predict` take `x_shift_mm`);
  - the hook measure in reports and bench rows;
  - `augment.rotate_z_deg` (0 by default, so the baseline recipe is unchanged).
- **Model families (D-52):** `alignerseg.models.model_io` gives each family its sample, collate and forward
  functions. Training (`num_classes` from the config), inference and `PreparedScans` use it; MeshSegNet's path is
  unchanged.
- **Candidate B (D-52):** point transformer (`alignerseg/models/point_transformer.py`),
  `configs/candidate_b_pt.yaml`.
- **Candidate A (D-53):**
  - crop refiner (`cand_a.py`, `cand-a-crops`, `--refiner`);
  - crop priors as combined labels (`decode_prior`);
  - `configs/candidate_a_refiner.yaml`.
- **Pod run 2-2 (D-54):** `scripts/runpod_phase2_run2.sh`, `docs/runpod_phase2_run2.md`. Pods start from scratch
  (G-41), so:
  - step 12 also writes `models_phase2_run2.zip` with the pilots' models;
  - step 1 stops at once without `models/teeth3ds_v1.pt`;
  - without `.git` the commit is read from `COMMIT` in the repository's pod archive.
- **Tests:** stage 0 (split, slices), edge suite, repair, privacy scan, arch shape and second pass, point
  transformer, candidate A. Where they need torch, the new tests skip without it, as the monorepo's tests do.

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
