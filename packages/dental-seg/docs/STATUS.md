# STATUS — dental-seg

Read this file first in every session; update it before the session ends.

## Phase
**Phase 1 — Core and compatibility: local work done, gate answers implemented, pod run pending** (1 Nov 2026). The Phase 0 gate
was approved on 1.11.2026 (answers in `docs/phase0/GATE.md`, decisions G-01…G-18). Phase 1 code, tests
and documents are in place; the gate condition (baselines reproduce their published numbers through the
new harness) needs a pod run that the user must approve (G-01): `scripts/runpod_phase1_gate.sh`,
runbook `docs/runpod_phase1_gate.md` (≈2–3 GPU-hours; the seed replicate for the T-20 margins ≈7 h more).
Report: `docs/phase1/PHASE1_REPORT_uk.md`.

## What exists
- Core: `src/alignerseg` (aligner-seg archive of 1.11.2026, with the Phase 1 changes listed in `CHANGELOG.md`).
- New package `src/dentalseg`: conventions, units, documents 2.0 (+ v1 export/import), pipeline, ingest checks,
  leakage assertion, benchmark harness (bench / summarize / compare / calibrate-margins), handedness tool,
  label stats, CLI (`docs/cli.md`), schemas in `src/dentalseg/schemas` (draft `2.0.0-draft.2`).
- Tests: `python3 -m pytest -q -p no:cacheprovider tests` (result in the Phase 1 report); schema self-test
  `python3 -m dentalseg.validate --self-test tests/data/schema`.
- Docs: requirements map with Phase 1 statuses (`docs/requirements/`, overlay `P1` in
  `docs/phase0/tools/reqdata.py`), decisions D-27…D-38, `docs/phase1/` (archive check, official scorer),
  `KNOWN_ISSUES.md` K-01…K-24. An independent code review found ten problems; all fixed with regression
  tests (D-38, `tests/dentalseg/test_ds_safety.py`).

## Gate answers (1.11.2026, G-19…G-24) — implemented
Pod runs approved (the replicate must differ from teeth3ds_v1 only in the seed: 1107/58 split, stored config,
fixed 76 epochs; half-margin rule); cm/inch refused unless stated (`units_declared`, `refusals.csv`); branch A
`draft` not restored; gates on the official split with the patient-clean subset always next to it; unedited
files never train, the doctor checks 2–3 per delivery (`doctor_review_sample.csv`); jaw contradiction flag from
crown widths (CONV-04 v0, no renumbering). Refinement D-39: `teeth3ds_v1.pt` records only its best epoch (76), so
the replicate first checks the original run's `metrics.csv` (when still on the pod volume) and does not train if
the original's epoch count differs; it also refuses to train if a train/val scan lacks its preprocessed file or the
preprocessed data differ from the original run's. A failed pre-check skips the replicate and still packages the gate
results; every replicate file and training folder carries its seed (`SEED=44` never resumes seed 43). An independent
review of the replicate path found seven problems, all fixed (D-39 items 7–12): the original folder is identified by
the checkpoint's best epoch and val mIoU, the whole learning-rate schedule is checked before and after training,
and the baseline is re-scored when the code or hardware of its bench differs from the replicate's.

## First pod run (3.11.2026)
Stopped at step 6 by the leakage assertion: Teeth3DS+ holds 23 groups of byte-identical scans under
different IDs; 12 of the 591 accepted test scans have a copy in teeth3ds_v1's training data, and copies carry
different labels. The user chose to treat them like patient overlap (G-25): allowed for the official lists only,
reported, outside the patient-clean subset. Steps 1–5 passed (tests 327 passed; data md5; split 1107/58/591).
The pod keeps steps 1–5; with the new archive the run continues from step 6 (step 2 re-runs on the new code).

## Open
- Results of the pod runs (the user restarts with the new archive: `docs/runpod_phase1_gate.md`).
- Still open from the Phase 0 gate: the facts left blank in `docs/phase0/GATE.md` (GPU hours per month,
  clinic case types, export volume, reviewers, deadline); lawyer's answer on clinic scans (G-06).

## Decisions
`docs/decisions.md`: U-01…U-10; D-01…D-26 accepted at the Phase 0 gate; G-01…G-18 gate answers;
D-27…D-38 proposed in Phase 1; G-19…G-24 Phase 1 gate answers; D-39 (replicate checks, per-seed files, margin refusals; items 7–12 after an independent review of the replicate path);
G-25 (the same scan under two IDs in the official Teeth3DS+ split).

## Next step
1. The user runs `REPLICATE=1 bash scripts/runpod_phase1_gate.sh` on a GPU pod (both runs approved, G-19; ≈2–3 h + ≈6–8 h) and sends back `results_phase1_gate.zip`.
2. Fill the report with the numbers: reproduction (T-REPRO), 600-scan official score (T-07), CONV-02 measurement,
   PED-07 counts, compare.md of the candidate-pose pipeline; on the user's decision set `verified: true` in
   the side table (`docs/phase0/tools/build_schema.py` SIDE_TABLE → regenerate).
3. Replicate: `replicate_check_seed43.json` valid → `margins_proposal_seed43.json` (another seed, `SEED=44`, if `another_seed_needed`) → user approves T-20 → Phase 1 gate closed → Phase 2, starting with CONV-04.
