# STATUS — dental-seg

Read this file first in every session; update it before the session ends.

## Phase
**Phase 1 — Core and compatibility: gate run done, two steps left** (4 Nov 2026). The Phase 0 gate was
approved on 1.11.2026 (answers in `docs/phase0/GATE.md`, decisions G-01…G-18). The Phase 1 gate condition
(the baselines reproduce their published numbers through the new harness) is met for teeth3ds_v1 and not yet
run for main_v1 (omitted from the first gate script; now step 12, D-40). The T-20 margins wait for a second
replicate (seed 44, G-27). Both were approved as one pod start (G-28, ≈9 h): `scripts/runpod_phase1_gate.sh`,
runbook `docs/runpod_phase1_gate.md` (section "Цей запуск"). Report: `docs/phase1/PHASE1_REPORT_uk.md`.

## Gate run on the pod (3–4.11.2026; code d7de0b47, RTX A6000, 0 failed scans)
- teeth3ds_v1 reproduced on the 591 accepted Teeth3DS+ test scans: mIoU 0.8850 (published 0.885), TIA 0.9654
  (0.965), ASSD 0.1631, HD95 1.093, score 0.9709 — T-REPRO passed.
- All 600 official test scans (official aggregation): score 0.9623, mIoU 0.8746, TIA 0.9538; patient-clean subset
  (227 scans, 118 patients): mIoU 0.886, TIA 0.964; without the 12 duplicated test scans: score 0.9624 — neither
  overlap inflates the numbers measurably. The published "87 %" is "every GT tooth identified" (0.871; K-18).
- dental-seg pipeline vs aligner-seg (600): not worse anywhere; one import-rejected scan corrected.
- CONV-04 v0 jaw check: 0 false alarms on 600 correctly named scans; confident on 501.
- CONV-02: passed under criterion G-26 (upper 888/888, lower 821/821; no mirror pattern); table `conv-1`,
  `verified: true` (set by the user). 71 frames with the midline outside the central incisors + 14 with
  disagreeing cues → CONV-05.
- PED-07: no primary or supernumerary codes in Teeth3DS+.
- Seed-43 replicate valid; worse than teeth3ds_v1 on every metric (K-25); proposed margins mIoU 0.008, TIA 0.008,
  ASSD 0.014 mm, HD95 0.117 mm …; the half-margin rule fired for ASSD and HD95 → seed 44 (G-27).

## What exists
- Core: `src/alignerseg` (aligner-seg archive of 1.11.2026, with the Phase 1 changes listed in `CHANGELOG.md`).
- Package `src/dentalseg`: conventions (verified side table), units, documents 2.0 (+ v1 export/import), pipeline,
  ingest checks, leakage assertion, benchmark harness (bench / summarize / compare / calibrate-margins /
  combine-margins), replicate checks, baseline training split, handedness tool (criterion G-26), label stats,
  CLI (`docs/cli.md`), schemas in `src/dentalseg/schemas` (draft `2.0.0-draft.2`).
- Tests: `python3 -m pytest -q -p no:cacheprovider tests` (result in the Phase 1 report); schema self-test
  `python3 -m dentalseg.validate --self-test tests/data/schema`.
- Docs: requirements map with Phase 1 statuses (`docs/requirements/`, overlay `P1` in
  `docs/phase0/tools/reqdata.py`), decisions D-27…D-40 and G-19…G-28, `docs/phase1/`, `KNOWN_ISSUES.md` K-01…K-25.
- Tests 348 passed locally (`docs/phase1/test_run_final.txt`). The gate script was smoke-tested from scratch, as a
  continuation of a volume made by the previous script version (the user's pod), and with a failing main_v1 step.
  An independent review of the main_v1/T-20 change set found five problems, all fixed (D-40): the ERR trap would
  have stopped the run when main_v1 failed; split-count mismatches and lists of another size passed silently; an
  invalid replicate blocked later combinations; Poseidon3D got the Teeth3DS+ leakage allowances; a stale PID file
  could block `start`.

## Open
- The pod start approved by G-28: main_v1 (step 12) + seed 44 (step 13); then the user approves T-20
  (`margins_t20.json`) and the Phase 1 gate closes.
- Still open from the Phase 0 gate: the facts left blank in `docs/phase0/GATE.md` (GPU hours per month,
  clinic case types, export volume, reviewers, deadline); lawyer's answer on clinic scans (G-06).

## Decisions
`docs/decisions.md`: U-01…U-10; D-01…D-26 accepted at the Phase 0 gate; G-01…G-18 gate answers;
D-27…D-38 proposed in Phase 1; G-19…G-24 Phase 1 gate answers; D-39 (replicate checks); G-25 (duplicates
in the official split); G-26 (CONV-02 criterion, verified table); G-27 (T-20 from three seeds); G-28 (pod
run approved); D-40 (main_v1 in the gate, step numbers).

## Next step
1. The user extracts the new archive and runs `SEED=44 REPLICATE=1 bash /workspace/dental-seg/scripts/runpod_phase1_gate.sh`
   on the same volume (≈9 h), then sends `results_phase1_gate.zip`.
2. Fill the report: main_v1 reproduction (`main_v1/bench_t3d_accepted`, `main_v1/bench_pos_test`), T-20 from
   `margins_t20.json` (if the run was on a new volume: combine the two archives' proposals with `combine-margins`).
3. User approves T-20 → Phase 1 gate closed → Phase 2, starting with CONV-04 (and T-03's definition, K-18).
