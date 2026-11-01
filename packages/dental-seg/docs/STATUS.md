# STATUS — dental-seg

Read this file first in every session; update it before the session ends.

## Phase
**Phase 1 — Core and compatibility: local work done, gate run pending** (1 Nov 2026). The Phase 0 gate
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
  `KNOWN_ISSUES.md` K-01…K-21. An independent code review found ten problems; all fixed with regression
  tests (D-38, `tests/dentalseg/test_ds_safety.py`).

## Open questions (for the Phase 1 gate; details in the report)
1. Approve the pod run of the gate (and, separately, the seed replicate).
2. cm / inch files: "declare the unit" acceptable, or another cue in Phase 2 (K-13, D-28)?
3. Branch A `draft` still needed (D-35)? Send the branch A archive if found.
4. Teeth3DS+ benchmark on the official per-scan split, reported next to a patient-clean subset (D-34)?
5. CONV-11 before the threshold is calibrated: unedited files never train (D-32)?
Still open from the Phase 0 gate: the facts left blank in `docs/phase0/GATE.md` (GPU hours per month,
clinic case types, export volume, reviewers, deadline); lawyer's answer on clinic scans (G-06).

## Decisions
`docs/decisions.md`: U-01…U-10; D-01…D-26 accepted at the Phase 0 gate; G-01…G-18 gate answers;
D-27…D-38 proposed in Phase 1.

## Next step
1. After approval: run `scripts/runpod_phase1_gate.sh` on a GPU pod; the user sends back `results_phase1_gate.zip`.
2. Fill the report with the numbers: reproduction (T-REPRO), 600-scan official score (T-07), CONV-02 measurement,
   PED-07 counts, compare.md of the candidate-pose pipeline; on the user's decision set `verified: true` in
   the side table (`docs/phase0/tools/build_schema.py` SIDE_TABLE → regenerate).
3. Replicate run → propose the T-20 margins → user approves → Phase 1 gate closed → Phase 2.
