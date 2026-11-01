# Known issues (Phase 1, 1.11.2026)

Closed or changed in Phase 1 are marked; the evidence is in `docs/phase1/PHASE1_REPORT_uk.md`.

| ID | Issue | Effect | Where tracked |
|---|---|---|---|
| K-01 | Side-to-quadrant table known only from code (labeler 1.1, `fdi.py`); strong indirect evidence (import side checks passed on 1756 of 1800 Teeth3DS+ scans) but no per-scan measurement yet. **Phase 1:** measurement tool `dentalseg verify-handedness` ready; run on the pod pending | nothing may rely on it until CONV-02 passes and the user sets `verified` | CONV-02, D-16, H02 |
| K-02 | 44 of 1800 Teeth3DS+ scans failed side/order checks at import (41 lower jaws); some Poseidon3D lower jaws excluded for the same pattern | orientation heuristic fails on some lower scans; baseline optimistic | CONV-05, H08, P05 |
| K-03 | Baseline scored on 591 of 600 Teeth3DS+ test scans. **Phase 1:** the harness scores all 600 (rejected scans read from the zips); pod run pending | numbers not comparable with 3DTeethSeg'22 until the 600-scan run exists | T-07, P05, D-34 |
| K-04 | Labeler 1.1 cannot label primary teeth, supernumeraries, regions or typed objects | pediatric, object, torus and supernumerary rows have no labels | D-20, P14 |
| K-05 | Labeler 1.1 writes `meta.saved_at` (date) and `meta.source_file`. **Closed in Phase 1:** `collect` strips both from everything written for the pod | — | D-06, D-32, IN-25 |
| K-06 | No labelled data for pediatric (51–85), edentulous, preparation, periodontal and bracket cases | those rows are no_data/unscored; outputs must not be claimed | P07, EC-05, EC-11, EC-15 |
| K-07 | Permission letters not filed; product-use scope unknown for Tsinghua, TeethAlign3D, STSR | these sources train research weights only | D-17, P03 |
| K-08 | Clinic test (30 scans) not clinician-reviewed; inter-annotator floor not measured | clinic metrics, flag metrics and boundary thresholds cannot be measured yet | NFR-16, T-23 |
| K-09 | ~~Code archive not read in Phase 0~~ **Closed:** archive received and inventoried (`docs/phase1/inventory-check.md`) | — | P16 |
| K-10 | 3DTeethLand test labels hidden; landmark thresholds without a published MRE baseline | landmark results not comparable with the leaderboard | D-21, T-08 |
| K-11 | Labeler 1.1 resets the status to `labeled` on load. **Phase 1:** `collect` downgrades unedited `labeled` files to `auto` (CONV-11); the active-time threshold is not calibrated, so every unedited file is downgraded, including ones a technician checked and found correct | a correct but unedited pre-label is not used for training until it is edited or marked `reviewed` | CONV-11, D-32, H24 |
| K-12 | Labeler welds STL itself (three.js). **Phase 1:** identical to dental-seg for scanner STL (golden test, D-33); corners closer than ~2e-6 mm can weld differently and are flagged `weld_ambiguous` | labels made on such an STL must come with the labeler's PLY | D-07, D-33 |
| K-13 | Units: size alone recovers mm, µm and m, but not cm and only small inch scans (D-28); IN-06 / T-13 ask for 100 % | cm and most inch files are refused until the unit is declared (`--units`) | IN-06, T-13, D-28 |
| K-14 | Scene v0 detects only closed models with a base, non-U-shaped (partial) scans and several pieces; impressions, edentulism and software processing are not detected (null with a reason) | ModelChooser still decides from the frame cue alone | IN-10, D-36 |
| K-15 | Leakage by content catches identical files and identical geometry in any pose or format, not re-meshed or decimated copies | a dataset that re-publishes another's scans after re-meshing would pass | NFR-02, D-36 |
| K-16 | The official Teeth3DS+ split is per scan: in the benchmark a test jaw can belong to a patient whose other jaw is in training | the published T3D numbers carry this cross-jaw leakage; the harness reports a patient-clean subset next to them | D-34, T-01 |
| K-17 | teeth3ds_v1 and main_v1 were trained with validation scans chosen by scan, so val shared patients with train (model selection only; the test is unaffected). Fixed for new runs (validation by patient) | their best-epoch choice was made on a slightly optimistic validation score | D-34, NFR-02 |
| K-18 | The definition behind the published "87 % of scans with every number correct" is not recorded | the harness reports two readings (all GT teeth identified; and no extra tooth) | T-03, D-34 |
| K-19 | Candidate-pose plausibility and its 0.05 margin are uncalibrated engineering values | an orientation decision can still be wrong when both poses look plausible; such scans are deferred | IN-13, D-29 |
| K-20 | Official scorer: raw file and history not fetched (robots.txt); split files and `jsonloader.py` not read | byte identity with the challenge version unconfirmed; the gate run records the sha256 of the split files it used | T-07, docs/phase1/official-scorer.md |
| K-21 | The scan-id check enforces D-26 (an ID of letters and digits with at least one letter), not that the ID is a pseudonym: a file named after a surname alone (`Ivanov_lower`) passes and the name ends up in the outputs. `dentalseg predict` notes names that do not look like anonymiser IDs, and refuses ids with separators, dates or digits only | run `alignerseg anonymize` before anything else, as the data protocol says | IN-25, D-26 |
