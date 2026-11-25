# Acceptance thresholds — Phase 0 proposal

Status: **accepted as starting values at the Phase 0 gate (1.11.2026, G-11)**; T-20 approved and T-03's reading fixed at the Phase 1 gate (5.11.2026, G-29, G-31). With the 600-scan re-score in hand, Phase 2 gates compare on all 600 official test scans (G-30), and the user kept the absolute targets for them (5.11.2026, G-33) — harder than on the 591. Changes need a new entry in `docs/decisions.md`.

**Engineering constants** — values the code uses that are not acceptance thresholds (graph-cut weights, flag bounds, tolerances) — are listed with their status (decided / measured / provisional / verify) and source in `docs/engineering_constants.csv` (audit P3-07; 30 rows, EV-01…EV-30). `tests/dentalseg/test_ds_constants_register.py` fails when a value changes in the code and not in the register. Most are provisional: chosen by hand, with no measurement behind them.

Status legend: **confirm** — prompt value, feasible, needs the user's OK; **verify** — prompt value whose basis or feasibility is unclear; **calibrate** — set from data in a later phase; **new** — added in Phase 0 because the prompt asks Phase 0 to fix it.

**Baseline used throughout.** `teeth3ds_v1` on 591 of the 600 official Teeth3DS+ test scans (9 excluded at import for failed side/order checks): mIoU 0.885, TIA 0.965, ASSD 0.163 mm, HD95 1.09 mm, 3DTeethSeg'22 score 0.971, 87 % of scans with every number correct. This baseline is optimistic (the excluded scans are the hard ones). **Re-scored at the Phase 1 gate on all 600 with the official aggregation** (failures counted): mIoU 0.8746, TIA 0.9538, ASSD 0.209 mm, HD95 1.39 mm, score 0.9623, every ground-truth tooth identified in 85.8 % of scans (all numbers correct, extra teeth counted, 80.0 %); patient-clean subset of the 600 (227 scans, 118 patients; 226 of the 591 accepted - one of the nine excluded scans is patient-clean; IDs of the same content count as one patient, G-25): mIoU 0.886, TIA 0.964. The published 87 % is the "every ground-truth tooth identified" reading (0.871 on the 591); T-03 counts an extra tooth as an error (G-31): 0.812 on the 591, 0.800 on the 600. The second gate run scored teeth3ds_v1 again on another pod with the same numbers to the fourth decimal, and main_v1 on all 600: mIoU 0.8744, TIA 0.9537, ASSD 0.205 mm, HD95 1.32 mm, score 0.9643, every number correct 0.802. The clinic test (30 scans, 16 patients, about 70 % hard cases) is selected but not yet clinician-reviewed, so it has no baseline yet.

## Metric thresholds (§9 table)

| ID | Metric | Where measured | Baseline | Proposed threshold | Estimator | Status | Notes |
|---|---|---|---|---|---|---|---|
| T-01 | Per-tooth mIoU (and Dice) | Teeth3DS+ test; clinic test; per-scanner and per-case slices | 0.885 (T3D 591) | ≥ 0.90 T3D; ≥ 0.88 clinic; no slice < 0.85 | point estimate with 95 % patient-level bootstrap CI; slices with n < 20 indicative | confirm | Clinic value is indicative until the clinic test grows (T-21). |
| T-02 | Tooth identification accuracy (TIA) | same | 0.965 | ≥ 0.97 T3D; ≥ 0.96 clinic | as T-01 | confirm | |
| T-03 | Scans with every number correct: every ground-truth tooth with its number **and no extra predicted tooth** (G-31, `all_correct`) | same, split by missing teeth | 81.2 % (T3D 591), 80.0 % (all 600); by ground-truth tooth count (591): ≥ 14 teeth 94.2 %, 11–13 teeth (1–3 missing) 63.1 %, ≤ 10 teeth 33.3 % (600: 92.6 %, 62.3 %, 33.3 %) | ≥ 90 % overall; ≥ 80 % with 1–3 missing teeth | as T-01 | confirm; kept on the 600 (G-33) | "Missing" counts against 14 (third molars count as teeth). The strata recorded in Phase 0 (14 teeth 99 %, 12–13 teeth 81 %, ≤ 11 teeth 64 %) do not reproduce under either reading and have no recorded source; the lenient reading gives 0.871 overall and 0.964 / 0.772 / 0.641 in those groups. All 35 scans that the two readings tell apart carry an extra predicted tooth. The 1–3-missing target is 17 points above the baseline. |
| T-04 | Boundary ASSD / HD95 | same | 0.163 mm / 1.09 mm | ≤ 0.15 mm / ≤ 1.0 mm | as T-01 | confirm | Never below the inter-annotator floor (T-23). |
| T-05 | Boundary F-score at 0.2 and 0.5 mm | expert-traced margins (clinic) | none | report; target ≥ 0.80 at 0.2 mm | point estimate, indicative until n ≥ 20 traced scans | verify | No expert traces exist yet; feasibility of 0.80 at 0.2 mm depends on the inter-annotator floor (T-23). |
| T-06 | Tooth detection F1 | all sets | 0.9804 (T3D 600, pod run 2-1; precision 0.9792, recall 0.9816); by ground-truth tooth count ≥ 14 teeth 0.9862, 11–13 teeth 0.9716, ≤ 10 teeth 0.9408 | ≥ 0.99 full-arch scans; ≥ 0.95 partial-arch scans | point estimate | confirm; kept on the 600 (G-33) | Measured by `bench` since Phase 2 (`tooth_detection`: a ground-truth tooth is found when one predicted tooth of any number covers it with vertex IoU ≥ 0.5). "Full arch / partial" are scan types (D-45): every Teeth3DS+ scan is full-arch; partial-arch scans are not measured yet (edge-case crops, clinic). Extra predicted teeth (167 on the 600) cause most T-03 failures. The challenge's TLA is a localisation score, not F1. |
| T-07 | 3DTeethSeg'22 composite | Teeth3DS+ test | 0.971 (591); **0.9623 on all 600** (Phase 1 gate, official aggregation, 0 failed scans); main_v1 0.9730 (591) / 0.9643 (600) | ≥ 0.975 | official challenge code on all 600, orientation failures counted as failures | confirm; kept on the 600 (G-33) | The 600-scan run uses our re-implementation of the official aggregation (equal on 300 synthetic jaws; byte identity with the challenge version unconfirmed, K-20): do not present the winner's 0.954 as beaten outside the team until K-20 is closed. |
| T-08 | Landmarks: mean radial error; success rate within 1 / 2 mm | 3DTeethLand; clinic landmarks | none | MRE ≤ 1.0 mm cusps, ≤ 0.8 mm contact points; SDR@2 mm ≥ 0.95 | point estimate with CI | verify | The challenge reports mAP/mAR over 0–3 mm thresholds (best team mAP 0.785, mAR 0.656 on the hidden test; Ben-Hamadou et al., arXiv 2512.08323, Table 2), not MRE; no published MRE baseline was found. The 100 test scans are hidden, so evaluation uses a patient-level held-out part of the 240 public scans and is not comparable with the leaderboard. Report the official mAP/mAR too (D-21). |
| T-09 | Margin-line deviation (prepared teeth) | expert-traced margins | none | mean ≤ 0.10 mm, 95th percentile ≤ 0.25 mm on `visible` segments; clinician confirmation | point estimate | verify | No traces exist; never below the inter-annotator floor. |
| T-10 | Object detection F1 by type | ProsthoObjects3D, clinic | none | ≥ 0.95 scan bodies/abutments; ≥ 0.90 brackets/attachments | point estimate per type, n ≥ 20 per type | confirm | ProsthoObjects3D gives boxes only (box-level F1); no labelled brackets exist. |
| T-11 | Arch and occlusion metrics vs expert | clinic test, both-arch sets | none | ICC ≥ 0.90; widths within 0.5 mm | ICC(2,1), absolute agreement, single measurement; widths: Bland–Altman 95 % limits of agreement within ±0.5 mm | confirm | ICC form and the "within 0.5 mm" reading are Phase 0 proposals. |
| T-12 | Longitudinal identity; per-tooth registration residual | Basel, clinic pairs | none | 100 % same identity; residual ≤ 0.1 mm RMS per tooth | identity: count; residual: per-tooth RMS excluding object-covered regions | verify | Attachments and brackets change crown surfaces between aligner stages, so covered regions are excluded; Basel has 2 patients only (indicative). |
| T-13 | Orientation, mirror, scale, jaw checks | invariance suite | n/a | rotation 100 % recovered; scale: mm, µm and m copies 100 % recovered, cm and inch copies 100 % refused with an explanation (taken only when stated), never a wrong scale (G-20, D-75); mirror 100 % equivariant numbering; jaw contradictions 100 % flagged | count on ≥ 100 synthetic transforms per type | confirm | Mirror detection is not a metric (it needs cross-references). Scale criterion revised at the Phase 1 gate (G-20): a unit is taken only from the size (mm/µm/m), the user or the file (3MF `unit`); the code does exactly that since D-75 (audit P1-06: inches had still been taken from the size below 50.8 mm, and a 15 mm object stored in cm read as inches). Jaw contradictions: v1 in the pipeline since G-38 (two-cue rule, D-43) — on the 600 official test scans with teeth3ds_v1's predictions, all 600 swapped names flagged (572 conflicts, 28 unverified) and no false conflict, but in-sample for the rule (D-73: formulated after six test misses were seen); independent: Poseidon3D 34 of 34 flagged, 0 false conflicts (run 2-3); the clinic test not run yet; synthetic arches are no test of it (K-37). v0 (G-24) is kept in `bench` for comparison. |
| T-14 | Flags: recall of truly bad scans / precision | clinic test | T3D 591 (28.10, "bad" as defined then): all flags 80 scans, 35 of 56 bad caught (recall 0.63, precision 0.44); numbering flag 28 scans, 20 bad (precision 0.71) | recall ≥ 0.80, precision ≥ 0.60 | point estimate; indicative on 30 scans | confirm | Measured on the clinic test once reviewed (`dentalseg clinic-test`, D-91); "bad" per OUT-50 with X from T-17. |
| T-15 | Edge-case suite | every §6 row | n/a | k-of-n per row (`docs/requirements/edge_cases.csv`, tiers in T-19) | count | new | Rows with n < 20 are unscored (T-22). |
| T-16 | Runtime, full pipeline, 1 M-face scan | performance test | prediction only: 9.5 s on 2 CPU cores; training 0.25 s/scan on A100 | ≤ 20 s GPU; ≤ 90 s CPU | median of 10 runs on named hardware | confirm | Hardware named at the gate (G-13): GPU = A100 SXM on RunPod; CPU = the clinic Mac itself, not the VM inside the Claude app. |

## Phase 0 additions

### T-17 Boundary-spill distances (bad-scan definition, OUT-50) — split at the gate (G-11)
Spill of a predicted tooth = its vertices that belong to a neighbouring tooth or to the gingiva in the reviewed label; spill distance = 99th percentile of their distances to the reference boundary of that tooth (a robust maximum that ignores single-vertex noise), computed separately for the two kinds of boundary. A scan is bad if any tooth exceeds either distance.
- **Tooth–gingiva, X_g:** the 95th percentile of the per-tooth tooth–gingiva boundary disagreement between two annotators on `batch_00_calib`; **provisional 1.0 mm** until that batch is labelled twice.
- **Tooth–tooth (interproximal), X_t: 0.5 mm**, or the annotators' 95th-percentile interproximal disagreement if that is larger. The user's bar is no spill onto a neighbouring tooth: 1 mm at a contact is twice a typical anterior IPR (about 0.5 mm) and corrupts widths for Bolton and space analysis.

### T-18 Palatal reference residual (OUT-45)
`palatal_reference_low_confidence` when the pair spans palatal expansion, or when the **mean absolute distance (MAD)** between the two registered surfaces over the palatal reference region exceeds **0.4 mm (provisional)**.
Basis (Heni et al., Clin Oral Investig 2025, 25 growing non-extraction patients, ages about 11–13.5, fixed appliances, ICP superimposition; checked against the article on 1.11.2026): after superimposition the MAD on the reference region had a median of 0.18 mm (IQR 0.12) for area B (medial two-thirds of the third ruga plus 10 mm dorsally), stayed below 0.4 mm for areas A–C in the results (the abstract says below 0.3 mm in most cases), and palatal morphology changed "usually within the 0.5 mm level". A residual above 0.4 mm is therefore outside what the validation saw for the recommended area. The metric is MAD, as in the source, not RMS. Recalibrate in Phase 3 as the 95th percentile of MAD on clinic and Basel pairs without expansion; adults without growth may allow a lower threshold.

### T-19 k-of-n tiers for the edge-case suite (§6)
Every row counts **silent** failures (required behaviour violated and no flag) and **any** failures (flagged or not). Flagged failures are allowed up to `k_any` so the suite cannot be passed by flagging everything; flag quality itself is T-14.

| Tier | Meaning | n_min | k_silent | k_any |
|---|---|---|---|---|
| A | silent failure intolerable: anything that is not a tooth labelled as a tooth (objects, appliances, dentures, tori, artefacts, hallucinated teeth on edentulous ridges), impression processed as a positive, wrong scale/side/jaw, broken index mapping | 20 real or 100 synthetic | 0 | 20 % of n (4 of 20, 20 of 100); 0 where the prompt demands 100 % (EC-24) |
| B | identity and numbering on hard cases | 20 | 1 | 4 |
| C | robustness and quality | 20 | 2 | 6 |
| D | deterministic behaviour (colour ignored, identity from the manifest) | 20 | 0 | 0 |
| M | scored by a slice-metric floor (T-01/T-02) instead of k-of-n (scanner slices, EC-27) | 20 per slice | — | — |
| F | scored by T-14 instead of k-of-n (EC-33) | 30 | — | — |

For public slices larger than n_min, the whole frozen list is used and k scales with the same ratio, written down as integers when the lists are frozen in Phase 1. Synthetic proxies that do not represent the clinical case (for example crowns removed from a dentate arch as an "edentulous" stand-in, EC-11) are smoke tests and do not count toward n.

What 20 scans can and cannot show (binomial; probability that a model with a given true silent-failure rate passes the row):

| True silent-failure rate | P(pass, k ≤ 0 of 20) | P(pass, k ≤ 1 of 20) | P(pass, k ≤ 2 of 20) |
|---|---|---|---|
| 1 % | 0.82 | 0.98 | 1.00 |
| 3 % | 0.54 | 0.88 | 0.98 |
| 5 % | 0.36 | 0.74 | 0.92 |
| 10 % | 0.12 | 0.39 | 0.68 |
| 20 % | 0.01 | 0.07 | 0.21 |

Zero failures in 20 still allows a true rate up to 16.8 % (two-sided 95 % Clopper–Pearson upper bound; 3.6 % for 0 of 100). Rows of 20 therefore rule out gross failure only; the large-set metrics T-01…T-14 carry the fine-grained evidence, and Tier A rows should grow beyond 20 wherever data allow.

### T-20 Non-inferiority margins (non-regression gate, NFR-04)
Calibrated in Phase 1 before any gate: retrain the baseline with a second seed, evaluate both runs on identical lists, set each margin above the seed-to-seed difference. Starting values to confirm against that run: mIoU 0.003, ASSD 0.01 mm. TIA and all-numbers-correct margins come from the replicate run only (on 591 scans a 1-point margin for all-numbers-correct cannot be shown once more than about 13 scans differ between two runs).
Replicate conditions (G-19): only the seed differs — the same split (1107/58, `--val-by scan`), the configuration stored in the baseline checkpoint, the same learning-rate schedule and a fixed 76 epochs (76 ± 1 if the count could not be fixed; otherwise the run does not count). Proposed margin per metric = the larger of the starting value and the largest |bound| of the 95 % CI of the seed-to-seed difference, rounded up to 0.001 and never below 0.001, nor below one scan for the per-scan all-numbers-correct rates. If |seed-to-seed mean| exceeds half the proposed margin, another seed is run before T-20 is approved. No margin is proposed after failed scans or for a metric with a value missing (in either run or both), from a replicate whose recipe check failed, or from two runs scored with different code, libraries, device or mode (D-39: before training the original run is identified by the checkpoint's best epoch and must follow a fixed-epoch schedule; after training the replicate must follow its own).
Gate run (4.11.2026), seed 43 against teeth3ds_v1 (seed 42) on the 591 accepted scans, recipe and environment checks passed — proposed margins: mIoU 0.008, TIA 0.008, all teeth identified 0.032, all numbers correct 0.022, ASSD 0.014 mm, HD95 0.117 mm, TSA 0.003, exp(−TLA) 0.018, TIR 0.006 (`margins_proposal_seed43.json`). The starting values (mIoU 0.003, ASSD 0.01 mm) are below the seed noise. The half-margin rule fired for ASSD and HD95, so (G-27) seed 44 was run under the same conditions and T-20 = the larger of the two proposals per metric (a metric gets a margin only if both are valid), with no further seed.
Second gate run (5.11.2026), seed 44 against teeth3ds_v1, same checks passed — proposed: mIoU 0.006, TIA 0.006, all teeth identified 0.024, all numbers correct 0.030, ASSD 0.010 mm, HD95 0.046 mm, TSA 0.001, exp(−TLA) 0.020, TIR 0.006 (`margins_proposal_seed44.json`).

**Approved by the user (5.11.2026, G-29) — the default of `dentalseg compare`:**

| Metric | Margin | From | Seed-to-seed mean difference, seed 43 / seed 44 (negative = the replicate is worse) |
|---|---|---|---|
| mIoU | 0.008 | seed 43 | −0.0036 / −0.0021 |
| TIA | 0.008 | seed 43 | −0.0039 / −0.0020 |
| every ground-truth tooth identified | 0.032 | seed 43 | −0.0118 / +0.0051 |
| every number correct (T-03) | 0.030 | seed 44 | 0.0000 / +0.0085 |
| ASSD | 0.014 mm | seed 43 | −0.0094 / −0.0034 mm |
| HD95 | 0.117 mm | seed 43 | −0.077 / −0.012 mm |
| TSA | 0.003 | seed 43 | −0.0014 / −0.0007 |
| exp(−TLA) | 0.020 | seed 44 | −0.0038 / +0.0084 |
| TIR | 0.006 | seed 43 | −0.0017 / −0.0020 |

Measured on the 591 accepted scans (n = 591, no failed scan, the same environment in each pair) and applied to the 600 as well. Seed 43's ASSD and HD95 differences stay above half of their margins; G-27 settles that no further seed is run. A Phase 2 candidate trained with another seed is therefore compared under margins that include about this much seed noise (K-25).

### T-21 Estimator rule (point estimate or confidence bound)
- Absolute thresholds on the public test sets (≥ 500 scans): point estimate, 95 % CI always reported.
- "Better on the targeted slice": the lower bound of the 95 % CI of the paired per-scan difference must be above 0.
- "Not worse": the lower bound of the 95 % CI of the paired difference must be above −margin (T-20).
- Slices with n < 20 and every per-scan rate on the 30-scan clinic test: **indicative** — shown with CI, never pass or fail a gate alone (27 of 30 correct has a 95 % CI of 73–98 %, exact (Clopper–Pearson); about 140 scans give ±5 points at 90 %).

### T-22 Gate rule for unscored rows
A phase gate may pass with unscored rows (n below n_min) only if each such row is listed in `KNOWN_ISSUES.md` and the corresponding output is disabled, or carries `estimated` and a flag, in that release. An unscored row is never reported as passed.

### T-23 Inter-annotator floor
No boundary threshold (T-04, T-05, T-09) may sit below the measured inter-annotator floor. Measure it on `batch_00_calib` (two technicians, independently) before any boundary gate; report mean and 95th-percentile per-tooth boundary disagreement.

### T-REPRO Reproducibility tolerance
A second run with the same seed reproduces mIoU within ±0.002 and TIA within ±0.003 (§9). **As the code applies it** (`bench.reproduce`, `T_REPRO`; audit P3-02): a value passes when |now − published| ≤ tolerance + 0.0005, because the published values carry three decimals and their rounding (half a unit of the third decimal) is allowed on top — in effect ±0.0025 for mIoU and ±0.0035 for TIA; the other metrics are reported, not gated; the list must have the published size and no failed scan. Test: `test_t_repro_allows_the_rounding_of_the_published_three_decimals`. Applied in Phase 1 to the frozen baselines evaluated again through the new harness (CONV-09), all passed with 0 failed scans and list sizes equal to the published runs':

| Baseline, list | mIoU now (published, Δ) | TIA now (published, Δ) | ASSD, HD95 mm | Score |
|---|---|---|---|---|
| teeth3ds_v1, T3D 591 (4.11 and again 5.11, another pod) | 0.8850 (0.885, −0.0000) | 0.9654 (0.965, +0.0004) | 0.1631, 1.093 | 0.9709 (0.971) |
| main_v1, T3D 591 (5.11) | 0.8843 (0.884, +0.0003) | 0.9649 (0.965, −0.0001) | 0.1635, 1.101 | 0.9730 (0.9726) |
| main_v1, Poseidon3D 34 (5.11) | 0.7877 (0.788, −0.0003) | 0.9191 (0.917, +0.0021) | 0.238, 2.095 | 0.9658 (0.965) |
