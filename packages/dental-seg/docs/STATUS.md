# STATUS — dental-seg

Read this file first in every session; update it before the session ends.

## Phase
**Phase 1 — Core and compatibility: closed** (gate approved 5.11.2026, G-30). **Phase 2 — Segmentation and
numbering v2: in progress** — plan approved 5.11.2026 (`docs/phase2/PLAN_uk.md`, G-32…G-35): candidates A and B
(C decided after run 2-3), the absolute §9 targets on the 600 scans, pod run 2-1 approved (≈ 3.5 h; started only
after its script passes a synthetic smoke run), human tasks in parallel. First task: CONV-04 (G-24), with stage 0.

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
- Repository: `packages/dental-seg` of the `dental_os` monorepo (github.com/soloveeej/dental_os, since 5.11.2026);
  rules of the root `CLAUDE.md` apply on top of this package's. Weights `models/*.pt` are gitignored: copy them
  from the archive copies listed in the root `models/registry.yaml` (9 tests skip without them).
- Package `src/dentalseg`: conventions (verified side table), units, documents 2.0 (+ v1 export/import), pipeline,
  jaw check v1 tools (`jawcheck`, CONV-04), frame diagnostics (`framediag`, CONV-05),
  ingest checks, leakage assertion, benchmark harness (bench / summarize / compare with the approved T-20
  margins / calibrate-margins / combine-margins), replicate checks, baseline training split, handedness tool
  (criterion G-26), label stats, CLI (`docs/cli.md`), schemas in `src/dentalseg/schemas` (draft `2.0.0-draft.2`).
- Tests: `python3 -m pytest -q -p no:cacheprovider tests` (356 passed, `docs/phase2/test_run.txt`; without torch the
  torch-only tests skip; Phase 1's record in
  `docs/phase1/test_run_final.txt`); schema
  self-test `python3 -m dentalseg.validate --self-test tests/data/schema`.
- Docs: requirements map with Phase 1 statuses (`docs/requirements/`, overlay `P1` in
  `docs/phase0/tools/reqdata.py`), decisions D-27…D-41 and G-19…G-31, thresholds (T-03, T-20, T-REPRO updated),
  `docs/phase1/`, `docs/phase2/PLAN_uk.md`, `KNOWN_ISSUES.md` K-01…K-27.

## Open
- Human tasks started (G-35): the clinic's 30 test scans labelled by the technician and reviewed by the clinician;
  `batch_00_calib` labelled twice, independently (T-23). Both on the clinic Mac (G-06).
- G-30 records D-27…D-40 as accepted with the gate (as D-01…D-26 at the Phase 0 gate) — the user may correct it.
- Still open from the Phase 0 gate: the facts left blank in `docs/phase0/GATE.md` (GPU hours per month,
  clinic case types, export volume, reviewers, deadline); lawyer's answer on clinic scans (G-06).
- Scan dates (the user's note, 8.11.2026): `anonymize` takes a scan's date from the Primescan / Connect file name
  (`<card>_<YYYYMMDDhhmmss>_UpperJaw.stl`) and otherwise from a date in the case folder's name. On 2–3 patients whose
  scan dates are known, check in the clinic that this is the date of the scan, not of the export (`anonymize
  --dry-run` prints each file's date in the clinic console only); otherwise, after a bulk export, the scan-to-CBCT
  interval is wrong whatever the anchor. Not checked yet.

## Shared ID table (8.11.2026)
G-36 (user's answer, R-ANON-07 of dental-ct): one anchor date per patient in `ids.csv` for all modules (a row
`jaw = anchor`, new column `anchor_date`), set once and never moved; `manifest.csv` has `days_from_anchor`
(negative for a scan older than the anchor; an earlier manifest is rewritten whole by the next run). Tests:
`tests/test_anonymize.py` (20 passed; the whole suite `-m "not slow"`: 342 passed, 21 skipped without torch) and the
repository's `tests/test_anchor_contract.py` (scan, CBCT and cephalogram of one patient anonymised separately give
the right intervals; the three copies of the rules, the locks, races, a BOM table and a linked table behave alike).
One run at a time holds the shared table (`ids.csv.lock`, with a token of its run); an anchor another tool set
meanwhile is taken, never doubled; a race stops the whole run. Phase 2 work is unaffected. The brief
(`docs/brief/dental-seg-prompt-v1.2.md`, the copy of the project doc) carries the user's text of 8.11.2026 (G-37):
the seven columns of the shared table, `days_from_anchor` instead of the scan date, and the code in the monorepo.

## Decisions
`docs/decisions.md`: U-01…U-10; D-01…D-26 accepted at the Phase 0 gate; G-01…G-18 gate answers;
D-27…D-40 proposed in Phase 1 and recorded as accepted with the Phase 1 gate (G-30); G-19…G-24 Phase 1 gate
answers; D-39 (replicate checks); G-25 (duplicates in the official split); G-26 (CONV-02 criterion, verified
table); G-27 (T-20 from three seeds); G-28 (pod run approved); D-40 (main_v1 in the gate); G-29 (T-20
approved); G-30 (Phase 1 gate closed, Phase 2 plan first); G-31 (T-03 reading); D-41 (default margins, closing
note of the gate script); G-32…G-35 (Phase 2 plan approved: candidates, thresholds on the 600, pod run 2-1,
human tasks); G-36 (one anchor date per patient in the shared ID table, 8.11.2026); G-37 (the brief records the
shared ID table and the monorepo, 8.11.2026).

## Next step
1. The user starts pod run 2-1 (`docs/runpod_phase2_run1.md`; approved, ≈ 3.5 h, G-34) and sends
   `results_phase2_run1.zip`.
2. Then: fit the jaw check here from `jaw/features_train_gt.csv`, read its evaluation on the 600 (ground truth and
   predictions; swapped copies), propose the "unverified jaw" flag with its price (D-42); study the CONV-05 renders
   and frame numbers; K-26 numbers against the approved margins. Meanwhile, stage 0 on CPU (K-24 merge before
   splitting, the detection metric T-06, the edge-case suite framework).
