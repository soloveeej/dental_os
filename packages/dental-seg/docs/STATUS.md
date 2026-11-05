# STATUS — dental-seg

Read this file first in every session; update it before the session ends.

## Phase
**Phase 1 — Core and compatibility: closed** (gate approved 5.11.2026, G-30). **Phase 2 — Segmentation and
numbering v2: plan awaiting the user's approval** (`docs/phase2/PLAN_uk.md`). No Phase 2 work and no pod run
before that approval (G-30, G-01). First task once approved: CONV-04 (G-24).

## Phase 1 gate (two pod runs, 4.11 and 5.11.2026; RTX A6000; 0 failed scans)
- Both baselines reproduce their published numbers through the new harness (T-REPRO, CONV-09 done):
  teeth3ds_v1 on T3D 591 mIoU 0.8850 / TIA 0.9654 (published 0.885 / 0.965; the same on a second pod to the
  fourth decimal); main_v1 on T3D 591 0.8843 / 0.9649 (0.884 / 0.965) and on Poseidon3D 34 0.7877 / 0.9191
  (0.788 / 0.917).
- All 600 official test scans: teeth3ds_v1 score 0.9623, mIoU 0.8746, TIA 0.9538, every number correct 0.800;
  main_v1 score 0.9643 — the two baselines are within T-20 of each other on every metric.
- T-20 approved (G-29), the default of `dentalseg compare`: mIoU 0.008, TIA 0.008, all GT identified 0.032,
  all correct 0.030, ASSD 0.014 mm, HD95 0.117 mm, TSA 0.003, exp(−TLA) 0.020, TIR 0.006 (seeds 43 and 44;
  both below teeth3ds_v1 in mIoU, K-25; measured on the 591, applied to the 600, K-26).
- T-03 counts an extra tooth as an error (G-31): baseline 0.812 (591) / 0.800 (600), target ≥ 90 %;
  1–3 missing teeth 0.631 / 0.623 (target ≥ 80 %).
- CONV-02 passed (G-26), side table `conv-1`, `verified: true`. CONV-04 v0: no false alarm on 600 scans.
- Report: `docs/phase1/PHASE1_REPORT_uk.md`; runbook (completed): `docs/runpod_phase1_gate.md`.

## What exists
- Core: `src/alignerseg` (aligner-seg archive of 1.11.2026, with the Phase 1 changes listed in `CHANGELOG.md`).
- Package `src/dentalseg`: conventions (verified side table), units, documents 2.0 (+ v1 export/import), pipeline,
  ingest checks, leakage assertion, benchmark harness (bench / summarize / compare with the approved T-20
  margins / calibrate-margins / combine-margins), replicate checks, baseline training split, handedness tool
  (criterion G-26), label stats, CLI (`docs/cli.md`), schemas in `src/dentalseg/schemas` (draft `2.0.0-draft.2`).
- Tests: `python3 -m pytest -q -p no:cacheprovider tests` (result in `docs/phase1/test_run_final.txt`); schema
  self-test `python3 -m dentalseg.validate --self-test tests/data/schema`.
- Docs: requirements map with Phase 1 statuses (`docs/requirements/`, overlay `P1` in
  `docs/phase0/tools/reqdata.py`), decisions D-27…D-41 and G-19…G-31, thresholds (T-03, T-20, T-REPRO updated),
  `docs/phase1/`, `docs/phase2/PLAN_uk.md`, `KNOWN_ISSUES.md` K-01…K-27.

## Open
- The Phase 2 plan: candidates (A and B now, C later — proposed), the §9 thresholds re-confirmed against the
  600-scan baseline (G-30), pod run 2-1 (≈ 3.5 h), starting the human tasks (doctor's review of the 30 clinic
  test scans; double labelling of `batch_00_calib` for T-23).
- G-30 records D-27…D-40 as accepted with the gate (as D-01…D-26 at the Phase 0 gate) — the user may correct it.
- Still open from the Phase 0 gate: the facts left blank in `docs/phase0/GATE.md` (GPU hours per month,
  clinic case types, export volume, reviewers, deadline); lawyer's answer on clinic scans (G-06).

## Decisions
`docs/decisions.md`: U-01…U-10; D-01…D-26 accepted at the Phase 0 gate; G-01…G-18 gate answers;
D-27…D-40 proposed in Phase 1 and recorded as accepted with the Phase 1 gate (G-30); G-19…G-24 Phase 1 gate
answers; D-39 (replicate checks); G-25 (duplicates in the official split); G-26 (CONV-02 criterion, verified
table); G-27 (T-20 from three seeds); G-28 (pod run approved); D-40 (main_v1 in the gate); G-29 (T-20
approved); G-30 (Phase 1 gate closed, Phase 2 plan first); G-31 (T-03 reading); D-41 (default margins, closing
note of the gate script).

## Next step
1. The user answers the plan's questions (`docs/phase2/PLAN_uk.md` §7); record them in `docs/decisions.md`.
2. Stage 0 (CPU here) and the CONV-04 code; then ask for pod run 2-1 once its script has passed a synthetic
   smoke run.
