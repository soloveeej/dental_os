# STATUS — dental-seg

Read this file first in every session; update it before the session ends.

**How the test counts here reproduce (audit P3-05):** `-m "not slow"` unless said. "With torch" means torch
installed and `models/teeth3ds_v1.pt` and `models/main_v1.pt` present with their registered sha256 (the model tests
skip without them, never fail); run from `packages/dental-seg` (`python3 -m pytest -q tests`). "Without torch" is the
monorepo's default environment: `uv run pytest packages/dental-seg/tests -m "not slow"` from the root (torch-only
tests skip). "Repository" is `uv run pytest tests` at the root. A pod archive carries no monorepo registry, so three
registry tests skip there.

## Phase
**Phase 1 — Core and compatibility: closed** (gate approved 5.11.2026, G-30). **Phase 2 — Segmentation and
numbering v2: in progress** — plan approved 5.11.2026 (`docs/phase2/PLAN_uk.md`, G-32…G-35): candidates A and B
(C decided after run 2-3), the absolute §9 targets on the 600 scans, human tasks in parallel. Pod run 2-1 done
(5.11.2026) and analysed (6.11.2026): `docs/phase2/run1_results_uk.md`; D-43…D-45 proposed; D-43 adopted (G-38):
CONV-04 v1 runs in the pipeline with the new flag `jaw_label_unverified` (schema `2.0.0-draft.3`).
Stage 0, the D-44 fixes and candidates A and B built on CPU (8.11.2026, D-46…D-53); pod run 2-2 (pilots, D-54)
approved in full (G-40); on a new pod ≈ 5.5 h, approved (G-41: the user's pods are erased when they stop). The work
of 6–8.11, made outside the monorepo, is now on its `main` (IDs shifted: G-38…G-41, K-29…K-33; G-42: the packaged
jaw model and its fixture stay in git). Pod run 2-2 done (8–9.11.2026): the first attempt stopped at step 5 before
any training (fixed as D-55); the second (code b73518b, same pod) ran through in 4 h 40 min. Analysed 9.11.2026:
`docs/phase2/run2_results_uk.md`. Candidate B is the one to train; A gets no full training (D-56, proposed); the
D-44 second pass stays off (D-58). Run 2-3 approved (9.11.2026, G-43, G-44): B only, a 4 h training, with the
edge-case suite and Poseidon3D, ≈ 8.5 h; script `scripts/runpod_phase2_run3.sh`, runbook `docs/runpod_phase2_run3.md`.
Pod run 2-3 done (9–10.11.2026, run 2-2's pod, 6 h 45 min) and analysed (10.11.2026):
`docs/phase2/run3_results_uk.md`; D-59…D-62. B does not replace teeth3ds_v1 (D-59): better on mIoU, every number
correct, boundaries and silent errors, but not worse fails on TIA and TIR. Stage 4 (numbering v2) starts on CPU on
both networks' outputs (D-62); candidate C not now, revisited after the clinic test (D-61, G-45).
Stage 4 on CPU (10.11.2026, D-63): numbering v2 built and tested on synthetic arches, evaluated offline from records
the pod exports; pod run 2-4 approved with the mirror augmentation (G-46, ≈ 3.5–4.5 h): script
`scripts/runpod_phase2_run4.sh`, runbook `docs/runpod_phase2_run4.md`, design `docs/phase2/stage4_numbering_v2_uk.md`.
Pod run 2-4 done (11–12.11.2026, NVIDIA A40, 3 h 21 min; the first attempt stopped before step 1 on a script bug,
fixed in 77e770d) and analysed (12.11.2026): `docs/phase2/run4_results_uk.md`. D-64…D-67 adopted by the user
(12.11.2026, G-47…G-50): numbering v2 stays off (no gain); mirror augmentation on by default in `predict` for
teeth3ds_v1 (not worse on all nine metrics, better on seven; `--tta-mirror auto`, while `bench` and `edge-suite` keep
`off`); two routes as an option measured on the clinic test; stage 4 goes on with small fragments and partial scans,
then boundaries. Small fragments done on CPU (12.11.2026, D-68: the rule built, off by default, measured from the run
2-4 records: +12 / −0 scans with every number correct on teeth3ds_v1; it goes through the pipeline on the next pod
first, G-51); partial scans:
the EC-18 records analysed, a cue from the mesh proposed (D-69), `docs/phase2/stage4_fragments_uk.md`.

## The independent audit of 8.11.2026 (main @ eaad433): fixes from 12.11.2026
The report and the task are outside the repository (the user's files). Order (the user's): P0-01 → P1-01 → P1-04 →
P1-03 → P1-02 → P1-06 → P1-07 with the determinism and EC-02 tests → P2-02, P2-03 → P2-01 → the human part of Phase 2
(G-35). No new pod run before P1-01, P1-04 and P1-03 are closed (the user's rule). Decisions Л-1…Л-5 are the user's.
- **P0-01 — done (D-71, 13.11.2026):** synthetic names in dental-seg, dental-ct and the repository's tests; the guard
  reads contents. `grep -rnE "[0-9]{3,}_[0-9]{14}" packages/ docs/` is empty; a planted raw name fails the guard's
  tests. **History rewritten (G-53, the user's answer Л-5):** no commit holds the old names any more; old hashes map
  to new ones in the repository's `docs/history-rewrite-map.txt` (root `CLAUDE.md` rule 10 says how older clones
  recover). K-36 closed.
- **The user's answers of 13.11:** pod run 2-5 held until P1-01, P1-04 and P1-03 are closed (G-54); children's scans
  — an input for the dentition stage or age and a flag (G-55, P1-02), then: a refusal document for a declared mixed
  or primary dentition, and the stage only, no age (G-57); `tidy_last_molars` stays on with a review flag whenever it
  changes the tooth count (G-56, P2-07).
- **P1-01 — done (already on `main` since 8.11; checked 13.11):** commits 2eeab3b (run 2-1 analysed, D-43…D-45),
  6d5cf6f (CONV-04 v1 in the pipeline, flag `jaw_label_unverified`, G-38), 376c995 (stage 0, D-46…D-54), merge 3066107
  (IDs shifted past main's: the audit's G-36 is G-38 here; G-36 here is the shared anchor date); schema
  `2.0.0-draft.3` (`document.SCHEMA_DRAFT`). `dentalseg predict` with teeth3ds_v1 on a real Teeth3DS+ sample (the
  challenge repository's example, a training scan) named as it is: no jaw flag; the same file named as the other
  jaw: `jaw_label_conflict` (both cues, P 1.00) — `jaw_label_unverified` is for cues that disagree or a check that
  cannot run (tests `test_jaw_check_v1_*`, 5 passed). On synthetic arches the rule is not meaningful (K-37).
- **P1-04 — done (D-72, 13.11.2026):** `dentalseg register-models` writes, on the pod and before the archives are
  packed, a registry entry and sha256 for every model file of the run into the run folder (so the results archive
  carries them); the run 2-5 script ends with the archives' sha256 (`SHA256SUMS_phase2_run5.txt`) and asks for
  `shasum -a 256 -c` on the Mac before the pod stops (smoke run of step 12: `results_phase2_run5.zip: OK`). The
  repository's `models/registry.yaml` gained `archives:` — the twelve results and models archives sent in the chat,
  with sha256; every model inside them, and teeth3ds_v1 / main_v1 in the code archive and on disk, equals its
  registry entry. The Phase 1 seed-replicate weights are lost (K-26, G-41): nothing to register.
- **P1-03 — done (D-73, 13.11.2026):** the packaged jaw model already holds its rule (`two-cue-v1`), thresholds and
  the training list's sha256 (1165 scans, 5 folds); thresholds came from out-of-fold training probabilities only.
  The two-cue rule was formulated after six misses on the 600 were seen, so every 600-scan jaw result is now
  marked in-sample (conv04.md, thresholds.md T-13, here); T-13 rests on Poseidon3D (34 of 34, run 2-3) and the
  clinic test (not run yet).
- **P1-02 — done (D-74, 13.11.2026):** the dentition stage is declared — for a run (`--dentition`) or per scan in a
  list of rows `name,dentition` (`--dentition-list`). In `dentalseg predict` a scan declared mixed or primary gets a
  refusal document (`primary_permanent_ambiguous`, deferred `primary_or_supernumerary`, no teeth, no numbers, a row
  in `refusals.csv`); the network does not run on it. `alignerseg prelabel` gives it no pre-labels, `alignerseg
  select` leaves it out. A run with nothing declared prints a note. Technician's instruction: `docs/data-protocol.md`
  §4 and §6, `docs/labeling-guidelines.md`. The audit's "synthetic arch with primary widths" became a synthetic arch
  declared mixed or primary: nothing reads widths (no sourced thresholds, G-55). Still open as K-38: a child's scan
  nobody declared is numbered as permanent. For P2-01: H15's mitigation now has this test.
- **P1-06 — done (D-75, 13.11.2026):** the size gives mm, µm or m only; cm and inch are taken only when stated
  (`--units`, `units_declared`), as G-20 and T-13 say. A 15 mm object stored in cm was read as a 38 mm arch in
  inches; now it is refused, and the refusal shows the cm and inch readings side by side. K-13, IN-06 updated.
- **P1-07 — done (D-76, 13.11.2026):** one table from 2.0 codes down to v1 (`dentalseg.v1map`), used by the code and
  by `build_schema.py`; `test_ds_v1map.py` checks every code of `label_codes.csv`, the rule itself and each code's
  training role against `fdi_to_class`. The audit's breakage B12 (artifact -> gingiva) passed every test before and
  fails 4 now. Two stale role texts in the CSV corrected; no mapping changed.
- **P2-04 — done (D-77, 13.11.2026):** `test_ds_determinism.py` — the same scan twice on CPU gives byte-identical
  documents (`runtime_s` aside), with a random-weight network and with teeth3ds_v1. GPU and training not covered
  (K-27, K-33).
- **P2-07 — done (D-78, G-56, 13.11.2026):** `tidy_last_molars` stays on with its thresholds; every change it makes
  takes a tooth away and now raises one review flag (`numbering_uncertain`, "last molars tidied (38 -> 37): the
  tooth count changed, check"). EC-02 test on synthetic arches: a real third molar kept and not flagged; a split
  second molar merged and flagged; a patch removed and flagged. The code archive of 18.11 for pod run 2-5 has the
  flag (G-61); the one of 13.11 (cde830b) did not.
- **P2-02 — done (D-79, 13.11.2026):** with `--checkpoint-base` a document's `provenance.model` is the model that
  labelled its scan (a synthetic closed model with a base: main_v1's name and sha256; an open scan: teeth3ds_v1's).
- **P2-03 — done (D-80, 13.11.2026):** the product path measured components and repairs since D-49 (376c995); now a
  refusal and an import of labels, which measure nothing of the mesh or the scene, write `components`, `repairs`,
  `scene_type` and `partial` null with a reason instead of "one component, no repairs, an open scan". Schema
  `2.0.0-draft.4` (`document.SCHEMA_DRAFT`).
- **P2-01 — done (D-81, 13.11.2026):** the risk register has statuses with evidence (open 27, mitigated 12, closed 3;
  none verified on real data yet), H15 and P02 brought up to date, new P17 and P18; `build_docs.py` checks the
  evidence and prints the count per status. Refreshed at every gate from now on.
- **The user's answers of 13.11, second round:** Л-2 — an unverifiable jaw keeps the review flag, a contradicting
  `--jaw` gets a refusal document (G-58); Л-3 — the side check on 5–10 clinic scans with the clinician's dental
  chart, on the Mac (G-59); no children among the 30 test and 10 calibration scans of 29.10, so the selection stays
  (G-60).
- **P1-05 — done (D-82, 13.11.2026):** a `--jaw` that contradicts the scan id gets a refusal document
  (`jaw_label_conflict`, refuse), no longer an exception; T-13 on unseen lists: Poseidon3D 34 of 34, the clinic test
  not run yet.
- **Step 10, the human part of Phase 2 (G-35), with what each person does:**
  - two annotators label `batch_00_calib` independently (T-23 noise floor) - `docs/data-protocol.md` §6–7;
  - the technician labels the 30 test scans (`batch_01`, `batch_02`), then the clinician reviews them (status
    `reviewed`; K-08) - the clinic test (stage 6) waits for this;
  - the clinician's side check on 5–10 scans with dental charts (G-59): `docs/phase2/side_check_clinic_uk.md`; it
    closes P2-05;
  - the batches of 29.10 stay as they are (G-60). Children's scans from now on: `dentition.csv` (D-74).
- **The user's answer of 18.11:** pod run 2-5 had not started, so its code archive is rebuilt from `main` with the
  fixes above; plan and estimate unchanged (G-61). The archives of 12.11 and 13.11 are withdrawn.
- **P2-08 — done (D-83, 18.11.2026):** 227 patient-clean scans are those of the 600, 226 those of the 591 accepted
  (one of the nine scans excluded at import is patient-clean); both lists merge same-content IDs (G-25). The
  documents now name the list.
- **P2-09 — done before this round (8.11.2026, after the audited `main`):** one anchor date per patient in the
  shared `ids.csv` (`anchor_date`, `days_from_anchor`), contract in the repository's `docs/architecture.md`;
  commits ed41900 and 4f3a904; `uv run pytest tests/test_anchor_contract.py`: 23 passed (18.11.2026).
- **P2-10 — done (D-84, 18.11.2026):** the official scorer's version is recorded (commit 6220bfa, sha256 of
  `evaluation.py`, `jsonloader.py` and the split files, `docs/phase1/official-scorer.md`); the split files are
  those the pods used; the formulas match ours by syntax tree and numerically. Published only on 8.6.2023,
  after the challenge: identity with the 2022 container only the organisers could confirm (K-20). Its MIT
  `LICENSE` was removed on 21.10.2026; `docs/licenses.md` no longer says it runs on the pod (it never did).
- **P3-05 — done (18.11.2026):** the next step above is current (updated at the end of every session), and the
  test counts say under which conditions they reproduce (the note at the top of this file).
- **P3-06 — done before this round:** the project note's "Як продовжити" points to the repository, not to a zip
  (since 13.11; checked 18.11).
- **P3-02 — done (18.11.2026):** T-REPRO in `docs/thresholds.md` says what the code does: tolerance + 0.0005, the
  rounding of the three published decimals (in effect ±0.0025 mIoU, ±0.0035 TIA); a boundary test
  (`test_t_repro_allows_the_rounding_of_the_published_three_decimals`).
- **P3-03 — done (D-85, 18.11.2026):** every `torch.load` reads with `weights_only=True` (training's export and
  resume, `replicate`); a static test fails on any other; the slow training tests pass with it (3 passed).
- **P3-08 — done (18.11.2026):** IN-06's text, test and target say what G-20 and D-75 say (mm, µm and m from the
  size; cm and inch only when stated, otherwise a refusal with both readings); `docs/requirements` regenerated.
- **P3-07 — done (D-86, 18.11.2026):** `docs/engineering_constants.csv`, 29 rows with status and source (decided 6,
  measured 1, provisional 21, verify 1); a test fails when a value changes in the code and not in the register.
- **P2-11 — done (D-87, 18.11.2026):** `dentalseg predict --crowns` writes `crowns/<scan_id>_<FDI>.stl` (mm, the
  scan file's frame), the layout dental-ct's fusion reads (`dentalct analyze` / `run --scan`; the root
  `docs/architecture.md` corrected the command's name on 25.11); CONV-10 on the dental-ct phantom pair (the repository's
  `tests/test_seg_ct_fusion.py`): the fusion of these crowns equals the v1 path's and recovers the move. A real
  clinic pair not run. OUT-51's labelled PLY and per-object meshes: built on 25.11 (`--meshes`, D-89), and a
  deferred labelling now exports no crowns or meshes.
- **Open:** P2-05 (the side check), P2-06 (the user's: seed replicates or a note), P2-12 (the user's: the
  permission letters), P3-04 (the user's: the Wheeler edition) (P3-01 went with P1-07).

## Stage 4 on CPU: small fragments, partial scans (12.11.2026; D-68, D-69)
- **Small-fragment rule** (`--min-tooth-fraction T`, default 0 = off): a predicted tooth with fewer full-resolution
  vertices than T × the scan's median predicted tooth becomes gingiva, listed as an automatic fix. Offline:
  `numbering-eval --fragments T` (mode `network+frag`; mIoU, TIA, every number correct exact; TIR approximate).
- **Run 2-4 records, T = 0.1:** teeth3ds_v1 every number correct 80.0 → 82.0 % (+12 / −0); with mirror augmentation
  82.2 → 83.8 % (+11 / −1); arches with 11–13 teeth +5.0 / +4.1 points; no metric worse than its T-20 margin; B +0,
  B with mirror +1; validation unchanged. The test rows were seen while choosing T: indicative.
- **D-68 → G-51 (adopted):** the pipeline runs with T = 0.1 on the next pod (all metrics exact, with the merge
  variant); it is turned on by default if it passes there. Until then it stays off.
- **EC-18:** the six silent crops of teeth3ds_v1 (ANT 1, DIS 3, QUA 2) all carry other review codes in the product,
  but not `partial_scan` / `numbering_uncertain`, which EC-18 requires. The records cannot tell a DIS crop from a full
  arch without second molars. **D-69 (proposed):** a partial cue from the mesh before numbering — tooth labels on the
  open boundary, teeth on one side only — calibrated on full and cropped training scans on the next pod.
- **Tests:** 5 new (`test_ds_fragments.py`, `test_ds_numbering2.py`); with torch 479 passed (`-m "not slow"`);
  without torch 448 passed, 28 skipped; repository 31 passed.
- **D-69 in code:** `dentalseg.partial` measures the cues (open boundary through a tooth's label over its size, teeth
  per side by code and by geometry) with every pipeline prediction and records them, with the U-shape cue, in the
  `bench` and `edge-suite` records. No thresholds yet (`PARTIAL_CUE_THRESHOLDS = None`): `partial_scan` is still "not
  U-shaped". `dentalseg partial-cues` writes the calibration data (training scans, whole and cropped as EC-18 does).
  Tests: 7 new (`test_ds_partial.py`); with torch 486 passed; without torch 454 passed, 29 skipped; repository 31.

## Decisions on run 2-4 (12.11.2026; G-47…G-50)
- **G-48 in code:** `dentalseg predict --tta-mirror auto` (the default) runs mirror augmentation only for the model file
  it was adopted for — teeth3ds_v1, by sha256 (`pipeline.MIRROR_TTA_ADOPTED`); main_v1, B or a retrained model run
  without it unless `--tta-mirror on`. `bench` and `edge-suite` default to `off` (earlier run scripts keep their
  meaning); a run measuring the pipeline as adopted passes `--tta-mirror auto`. The resolved setting enters the
  documents' `config_sha256` and the bench summary (`inference`).
- **Tests:** 11 new (`tests/dentalseg/test_ds_tta_default.py`); with torch 474 passed (`-m "not slow"`); without torch
  445 passed, 26 skipped; repository 31 passed.
- G-47: numbering v2 stays off; G-49: two routes as an option before the clinic test (built 25.11.2026, D-88:
  `--second-route`); G-50: next step below.

## Pod run 2-4 (11–12.11.2026; NVIDIA A40, 96 CPUs; 462 tests passed on the pod; analysed 12.11.2026)
- **Run:** code 77e770d (code sha256 7cadc41747807b82, models as in the registry), 3 h 21 min, no training. Leakage
  NONE; the candidate split equals the frozen one; slices 16 of 16 identical; privacy scan 0 errors.
- **Four variants on the 600** (every number correct / silent errors / reviews): teeth3ds_v1 80.0 % / 43 / 88;
  with mirror augmentation 82.2 % / 32 / 98; B 82.7 % / 35 / 86; B with mirror 84.5 % / 22 / 108.
- **Mirror augmentation on teeth3ds_v1** (D-65): not worse on all nine T-20 metrics, better on seven (mIoU 0.8748 →
  0.8790, ASSD 0.200 → 0.185 mm, HD95 1.35 → 1.28 mm); jaw rule 575 / 25 / 0 with 600 of 600 swaps flagged (in-sample for the rule, D-73); EC-24
  mirror and EC-25 20 of 20 passed; +6 % time per scan on the pod's GPU. Not run with it: EC-18, EC-23, EC-20 and
  the real-scan rows; main_v1.
- **B still does not replace teeth3ds_v1:** B with mirror fails ASSD against the pipeline as it is (CI lower bound
  −0.0145, margin 0.014), and TIR and ASSD against teeth3ds_v1 with mirror; on its predictions the jaw rule has 2
  false conflicts and 2 missed swaps; B fails EC-23 (8 silent).
- **Numbering v2: no gain** (D-64): every number correct −3…+3 scans per variant; validation renumbered nothing at
  any grid point; weights chosen on the 600 themselves at most +5; the model alone 97.3 % / 99.0 % exact on
  ground-truth arches; about three quarters of the wrong scans are segmentation errors.
- **Two routes** (D-66): silent errors 43 → 25 with B beside teeth3ds_v1, 32 → 18 with the mirror; 28–33 more reviews.
- **Small fragments** (D-67): a predicted tooth under 0.1 of the scan's median tooth becomes gingiva: +12 / −0 scans
  (teeth3ds_v1), +11 / −1 (with mirror); indicative only, the test rows were seen.
- **Edge-case suite, first full run:** teeth3ds_v1 passes EC-23 and EC-25; EC-01, EC-02, EC-18, EC-20 and EC-24 fail
  for both networks; B fails EC-23 and EC-25 too.
- **K-27:** against run 2-3, B is identical on 600 of 600 scans, teeth3ds_v1 on 593 (the rest ≤ 4.4e-5).
- **Fixed here:** the offline edge check matched cases by name only and reported 9 false differences; it now matches
  row, kind and name (test). Tests: with torch 463 passed (`-m "not slow"`); without torch 435 passed, 25 skipped;
  repository 31 passed (`docs/phase2/test_run.txt`).

## Stage 4 on CPU (10.11.2026; D-63)
- **Numbering v2** (`alignerseg.numbering.FittedTerms`): v1's search along the arch, with terms fitted on ground truth.
  - Crown shape: log md, bl and height per jaw and type, after the patient's scale.
  - Missing-tooth frequencies: between present teeth, and the last tooth of a side.
  - The network's weight and the change threshold, tuned on validation scans the network did not train on.
- **Offline evaluation** (`dentalseg.numbering2`, commands `numbering-gt`, `-fit`, `-tune`, `-eval`):
  - from records that `bench` / `edge-suite --export-numbering` write on the pod;
  - mIoU, TIA, every number correct, accuracy and TIR are exact after any relabelling of whole teeth;
  - every scan is checked: the network mode equals the benchmark, its review equals the pipeline's, and v1
    replayed equals the pipeline's proposals;
  - two routes' disagreement as a review flag (candidate D); the edge rows judged as the suite judges them.
- **First look** (coarse model from run 2-1's jaw table, checked on the 600's ground truth):
  - shape alone gives the right type for 78.5 % (upper) and 77.7 % (lower) of side-averaged teeth;
  - neighbours (4 / 5, 6 / 7, lower 1 / 2, upper 2 / 3) are where it fails;
  - a first molar is almost never taken for a premolar.
- **Off by default in the pipeline:** `--numbering-model`, `--renumber apply`. Mirror augmentation is on by default
  in `predict` for teeth3ds_v1 since G-48 (`--tta-mirror auto`).
- **Tests:** 24 new (`tests/dentalseg/test_ds_numbering2.py`); with torch `-m "not slow"` 435 passed; without torch
  406 passed, 25 skipped; repository 31 passed.
- **Run 2-4 smoke** on synthetic data (CPU, the real models): 11 steps, exit 0, 14 min. Records replay the pipeline on
  every scan of both networks and both augmented variants. Privacy scan: 0 errors (`docs/phase2/test_run.txt`).

## Pod run 2-3 (9–10.11.2026; RTX A6000; 409 tests passed on the pod; analysed 10.11.2026)
- **B, full training:** 241 epochs in 3 h 54 min, best val mIoU 0.9294 (epoch 181); the curve is flat from about
  epoch 150. Model `cand_b.pt` (sha256 2394a93a…) in `models_phase2_run3.zip` on the Mac, in the root registry.
- **B against teeth3ds_v1 on the 600** (pipeline, same code, same pod).
  - **Better:** mIoU 0.875 → 0.884, every number correct 80.0 → 82.7 %, HD95 1.35 → 1.02 mm, score 0.963 → 0.968,
    silent errors 43 → 35.
  - **Not worse fails:** TIA 0.954 → 0.952 (CI lower bound −0.0087, margin 0.008) and TIR 0.961 → 0.958
    (−0.0092 against 0.006).
  - **By slice:** full arches all better (mIoU 0.918, every number correct 94.8 %); arches with missing teeth lose
    TIA through shifted numbers (K-34).
- **Jaw rule.** Independent test on Poseidon3D (main_v1, 34 models): 0 false conflicts, 34 of 34 swaps flagged. On B's
  predictions: 1 false conflict and 1 missed swap on one failed scan (K-35).
- **Edge-case suite** stopped in EC-18 on a bug (fixed, D-60). Completed rows: EC-24 fails for both (mirror: 1 / 4
  silent); EC-25 passes for teeth3ds_v1, fails for B (3 silent). The full suite goes into the next pod run.
- **Privacy scan:** 9 false errors (float digits) and 2 GB of edge documents in the archive; both fixed (D-60).
- **K-27:** teeth3ds_v1 reproduces on a third pod (503 of 508 scans identical to 1e-6, the rest ≤ 4.4e-5).

## Pod run 2-2 (8–9.11.2026; RTX A6000; 408 tests passed on the pod; analysed 9.11.2026)
- **Split.** With every fingerprint (1765 of 1765) the rebuilt candidate split equals the frozen one; none of the 9
  test scans the import excluded has a copy under another ID. Crops for A: 15 185 from 1138 scans, 0 failed.
- **Pilots (60 min each, same split).**
  - **B (point transformer):** 59 s per epoch, 61 epochs, val mIoU 0.909 (best).
  - **Baseline recipe (MeshSegNet):** 281 s per epoch, 12 epochs, val mIoU 0.829.
  - **At epoch 12:** B 0.849, baseline 0.827.
  - **A (crop refiner):** 313 s per epoch, binary crop mIoU 0.984.
- **Early look (72 test scans: 23 frame failures + 49 good frames; not a verdict).**
  - **B against teeth3ds_v1:** ASSD 0.335 vs 0.500 mm and HD95 2.19 vs 3.73 mm, both significant. Every number
    correct on 10 of the 23 frame failures vs 5.
  - **B on good frames and clean scans:** numbering not yet on par, n.s. (good frames: TIA −0.010; clean scans: TIA
    −0.019).
  - **A:** worse on 64 of 72 scans (mIoU −0.0055). A's vertex → face → vertex path caps even a perfect refiner at
    mIoU 0.990 (synthetic), and its simulated training prior did not transfer.
- **D-44 second pass** (teeth3ds_v1, 600): it ran on 92 scans and changed nothing that matters (TIA 0.9538 → 0.9537;
  midline group 0.828 → 0.827). The hook measure on predictions fails (missing on 3 of 6 hooks). Hence D-58.
- **Privacy scan:** 0 errors. Five false dates inside sha256 digests were fixed in the scan (digit runs inside hex
  runs of ≥ 16 characters are ignored; the validator is unchanged).
- **Pilot models:** in `models_phase2_run2.zip` on the Mac, recorded in the root `models/registry.yaml`.

## Pod run 2-1 (5.11.2026; RTX A6000, new volume, 1 h 42 min; 355 tests passed on the pod)
- teeth3ds_v1 on the 600 reproduced its Phase 1 numbers: score 0.9623, mIoU 0.8746, TIA 0.9538, every number
  correct 0.800.
- T-06 first baseline (D-45): detection F1 0.9804 (P 0.9792, R 0.9816; 147 missed, 167 extra teeth); all Teeth3DS+
  scans are full-arch scans, target ≥ 0.99 not met (≥ 14 teeth: 0.9862). Extra predicted teeth are in 78 of the
  102 wrong-number scans among the 577 with a good frame — the main T-03 lever.
- CONV-04 v1 (`docs/phase2/conv04.md`): out-of-fold accuracy 1.0 on 1165 training scans; on predictions the 0.5
  cut misses 6 of 600 swapped names. The two-cue rule (D-43) flags all 600, no false conflict, 27 correct scans
  unverified (4.5 %; 9 without another review flag). Adopted (G-38) and in the pipeline, with one more condition
  (fewer teeth than any training scan): 572 agree, 28 unverified, 0 conflicts, 600 of 600 swaps flagged (in-sample for the rule, D-73).
  Formulated after seeing the misses: independent test on Poseidon3D 34 and the clinic's 30.
- CONV-05 (`docs/phase2/conv05.md`, `conv05_groups.csv`): the 99 renders reviewed — 32 hook-shaped arches (the
  network segments almost nothing: 6 test scans mIoU 0.035), 54 mirror axes 2–9 mm off the central incisors (13
  test scans TIA 0.828), 8 crowding cases with a right frame, 5 without a central incisor. Fixed, they would lift
  TIA 0.954 → 0.968; fix direction for the candidates (D-44).
- K-26 not run: the seed-43/44 checkpoints are gone, because the user's pods are erased when they stop (G-41). K-26
  stays open as a caveat: verdicts on the 600 are also shown on the 591 and per scan for the 9 added scans.

## Stage 0, D-44 and candidates (8.11.2026, CPU; D-46…D-54)
- K-24 merged for the candidates: frozen split `docs/phase2/splits` (train 1078, val 60, test 600; 27 copies dropped),
  rebuilt and checked on the pod before any training.
- Frozen slices `docs/phase2/slices` (600, 591, clean 218, tooth counts, third molars, jaws, the four CONV-05
  groups); `compare --slices`, `slice-report`.
- Edge-case suite (`edge-suite`): EC-24, EC-25, EC-18, EC-23, EC-20 generated; EC-01, EC-02, EC-07, EC-31 from
  slices; per-row verdicts against n_min / k (EC-07 and EC-31 unscored: too few real cases, K-31).
- Mesh defects logged in every document, winding repaired, floating pieces and loose vertices labelled 255 (IN-11).
- Privacy scan of artefacts (`privacy-scan`, NFR-07).
- D-44: optional second pass re-centred on the incisors, hook measure (report only), z-rotation augmentation;
  provisional limits (K-30).
- Candidate B: point transformer from the papers, in the training / inference / bench machinery like MeshSegNet.
- Candidate A: teeth3ds_v1 + a crop refiner at full resolution (simulated stage-1 prior for training).
- Run 2-2 script `scripts/runpod_phase2_run2.sh`, runbook `docs/runpod_phase2_run2.md`: ≈ 5.5 h on a new pod (≈ 3.8 h
  without the baseline-recipe pilot and the D-44 pass); synthetic smoke run passed (12 steps, exit 0, privacy scan
  clean).
- The privacy scan's first findings were dates in our own licence notes (packaged jaw model, import summary, run
  2-2 note): removed, the permission's date stays in `docs/licenses.md`.
- Tests in the monorepo: 408 passed with torch (slow included); without torch 377 passed, 25 skipped (the
  monorepo's default). Point-transformer training is not bit-reproducible (K-33; seeding complete,
  nondeterministic kernels).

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
  jaw check v1 (`jawcheck`, CONV-04; in `pipeline.jaw_check` with the packaged model `data/jawcheck_v1.json`, G-38),
  frame diagnostics (`framediag`, CONV-05),
  ingest checks, leakage assertion, benchmark harness (bench / summarize / compare with the approved T-20
  margins / calibrate-margins / combine-margins; tooth detection T-06), replicate checks, baseline training split,
  handedness tool (criterion G-26), label stats, CLI (`docs/cli.md`), schemas in `src/dentalseg/schemas` (draft
  `2.0.0-draft.5`: draft 3 added the flag `jaw_label_unverified`, G-38; draft 4 the unmeasured fields as null with
  a reason, D-80; draft 5 the second route, D-88); numbering v2 fitting and offline evaluation (`numbering2`, D-63).
- Tests: `python3 -m pytest -q -p no:cacheprovider tests` (see `docs/phase2/test_run.txt`; without torch the
  torch-only tests skip; Phase 1's record in `docs/phase1/test_run_final.txt`); schema self-test
  `python3 -m dentalseg.validate --self-test tests/data/schema`.
- Docs: requirements map with Phase 1 statuses and the Phase 2 notes (`docs/requirements/`, overlay in
  `docs/phase0/tools/reqdata.py`), decisions D-27…D-69 and G-19…G-51, thresholds (T-03, T-06, T-20, T-REPRO
  updated), `docs/phase1/`, `docs/phase2/` (plan, CONV-04, CONV-05, results of runs 2-1…2-4, stage 4 numbering v2),
  `KNOWN_ISSUES.md` K-01…K-35.

## Open
- The hook-shaped arches — a clinician's look later (G-39): scanning distortion or
  real shape.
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
shared ID table and the monorepo, 8.11.2026); D-42 (CONV-04 v1 design, run 2-1 tools); D-43 (jaw rule; adopted with
G-38); D-44 (frame failures, fix direction — proposed); D-45 (T-06 strata, first baseline — proposed); G-38 (jaw
check v1 and the flag `jaw_label_unverified` adopted); G-39 (hook-shaped arches: the clinician looks later);
D-46…D-53 (stage 0, D-44 code, candidates A and B); D-54 (run 2-2); D-55 (run 2-2 stopped at step 5; fix); G-40
(run 2-2 approved in full); G-41 (K-26: old volumes gone; every pod starts from scratch); G-42 (the packaged jaw model
and its fixture stay in git); D-56 (A: no full training — proposed); D-57 (run 2-3: B only, ≈ 8.5 h — proposed);
D-58 (the D-44 second pass stays off; the hook from the scan's geometry); G-43 (A: no full training); G-44 (run 2-3
approved: B for 4 h, the edge-case suite and Poseidon3D, ≈ 8.5 h); D-59 (teeth3ds_v1 stays; B is the second route);
D-60 (fixes after run 2-3); D-61 (candidate C not now); D-62 (stage 4 on CPU, both networks); G-45 (C revisited
after the clinic test); D-63 (numbering v2 built on CPU, offline evaluation; run 2-4); G-46 (run 2-4 approved with
the mirror augmentation); D-64…D-67 (run 2-4: numbering v2 not adopted, mirror augmentation for teeth3ds_v1, two
routes as an option, stage 4 next); G-47…G-50 (all four adopted: numbering v2 stays off, mirror augmentation on
by default in `predict` for teeth3ds_v1, two routes as an option for the clinic test, stage 4 next: fragments and
partial scans, then boundaries); D-68 (the small-fragment rule, off by default, through the pipeline on the next
pod; adopted with G-51); D-69 (a partial cue from the mesh — proposed).

## Next step
0. The audit fixes (section above): steps 1–9 of the user's order are done (13.11.2026: P0-01, P1-01, P1-04, P1-03,
   P1-02, P1-06, P1-07 with the determinism and EC-02 tests, P2-02, P2-03, P2-01), and P1-05 after the answer Л-2
   (G-58); on 18.11 every finding that needs no decision (P2-08…P2-11, P3-02, P3-03, P3-05…P3-08). Step 10, the
   human part of Phase 2 (G-35), is with the people named in the section above; the side check (G-59) closes P2-05.
   Waiting for the user: P2-06 (seed replicates, pod hours, or keep with a note), P2-12 (the permission letters),
   P3-04 (the Wheeler edition behind the crown widths); K-20's question to the challenge's organisers if wanted.
1. Stage 4 on CPU (G-50):
   - the partial cue of D-69: done in code (measured and recorded, no thresholds); its calibration on full and
     cropped training scans (`partial-cues`) and the records of the 600 and EC-18 with the cues run on the pod; the
     thresholds then come from the user's choice in the trade-off table;
   - the boundaries: the full-resolution refinement (graph cut in a band, concave edges cheap) has been in the code
     since Phase 1 but off and never measured on real scans; it is now on the command line (`--refine-full`,
     `--refine-lam`, `--band-mm`), as is the fragment merge variant (`--min-tooth-merge`);
   - **pod run 2-5 approved in full, with Poseidon3D (12.11.2026, G-52; ≈ 3–4 h); held on 13.11 (G-54) and released
     the same day once P1-01, P1-04 and P1-03 were closed; not started, and on 18.11 its code archive was rebuilt from
     `main` with the audit fixes (G-61): `dental-seg-runpod-fd2188b.zip`, sha256
     bc0c3297af7370886cb13cd343a30597d8a465b0cc4408f5f6352ace8e13a107 (also in
     `SHA256SUMS_dental-seg-runpod-fd2188b.txt`, sent with it on 18.11), the 301 files of `packages/dental-seg` at
     fd2188b byte for byte plus `COMMIT` and models teeth3ds_v1 and main_v1 (sha256 as in the registry); `env.txt` of
     the run must show `code commit fd2188b` and `code sha256 1d4062319f0e6162`. The run ends with
     SHA256SUMS_phase2_run5.txt (D-72). The archives of 12.11 (8d728b0) and 13.11 (cde830b, sha256
     7d1cd1c672a012ef…) are withdrawn.** Then: `scripts/runpod_phase2_run5.sh`,
     runbook `docs/runpod_phase2_run5.md`. On the validation scans: the pipeline, drop, merge, four boundary
     settings, the one for the 600 chosen there by the lowest ASSD. On the 600: pipeline, drop, merge, the chosen
     setting. Beside it: the edge-case suite in full with the mirror augmentation (G-48's "not run" rows), the
     partial-scan calibration data and cues (D-69), offline checks, main_v1 on Poseidon3D without and with the
     augmentation. Smoke run from the extracted archive of 18.11 on synthetic data (`SMOKE=1`, CPU): all 12 steps in
     14 min, exit 0; its self-tests 555 passed, 3 skipped (the monorepo's registry is not in the archive); the
     records replay the pipeline; the results archive holds the same 211 files as the smoke run of 12.11.
2. Two routes (G-49): **built (25.11.2026, D-88)** - `dentalseg predict --second-route models/cand_b.pt`, off by
   default: B's numbering against the pipeline's by the measure of run 2-4 (different numbers in a pair of tooth
   regions, a sizeable tooth only one network found, another pose); a disagreement, or a second route that cannot
   run, is the review flag `second_route_disagrees`; `provenance.second_route` names B and its verdict (schema
   `2.0.0-draft.5`, rule R25). The pipeline's output does not change (checked on a public Teeth3DS+ scan, real
   teeth3ds_v1 and B: identical documents but for the route; 2 scans in 27 s without it, 94 s with it, on this
   2-CPU container). B's registry role names the option. Measured on the clinic test (stage 6): reviews added,
   silent errors removed, time on the Mac. The pod archive of 18.11 stays valid: everything since is off by default
   or documentation.
3. OUT-51 built (25.11.2026, D-89): `dentalseg predict --meshes` writes `<scan_id>_segmented.ply` (v1 `label`, 2.0
   `code`, the labeler's colours - its own three.js loader reads it; `alignerseg pack` takes it), one STL per tooth
   and per object, referenced from the document (`teeth[].crown_mesh`, `objects[].mesh`; no schema change). For the
   clinic test this lets the doctor open the product's output in the labeler. A deferred labelling exports nothing.
3a. Fixed (25.11.2026, D-90): `dentalseg predict` with its default `--device auto` (or `cuda`, `mps`) wrote no
   document - the option went into `provenance.device`, which allows `cpu` or `gpu` only; every check so far ran
   with `--device cpu`. The document now names the device that ran (`pipeline.document_device`).
4. The platform `packages/dental-case` (from 25.11.2026) reads dental-seg's documents as files and will keep a copy
   of the schema - now `2.0.0-draft.5`. Its request to dental-seg, ЗК-13 (the declared dentition stage written into
   the document), is described in `packages/dental-case/docs/phase0/step0a-report.md` but not sent yet: such
   requests are taken when the user passes them on (its decision Р-8).
5. Stage 6, the clinic test: **tooling built (25.11.2026, D-91)** - `dentalseg clinic-test` on the clinic Mac's CPU,
   runbook `docs/phase2/clinic_test_uk.md`. It takes the test scans that the doctor reviewed (status `reviewed`) from
   the collect output, runs each network through the product (`teeth3ds_v1` with `--second-route models/cand_b.pt`,
   and B as a candidate), scores the documents against the reviewed labels (T-01…T-04, T-06, OUT-50, T-14 with and
   without the second route, OUT-49, T-13 under the swapped name, runtime) and writes a zip for the chat only after a
   clean privacy scan with the deny list of `ids.csv` and `scans_private.csv`. Tried here on synthetic arches and on
   the public Teeth3DS+ example: ≈ 65 s per 1 M-face scan for teeth3ds_v1 with the second route, ≈ 35 s for B on
   this 2-CPU container. Two things for the user when the numbers come: X of T-17 (on the public scan the spill
   passed X_t = 0.5 mm at 4 of 14 teeth of a good segmentation, so the report also gives T-14 against wrong numbers
   alone), and the boundary measures favour teeth3ds_v1, whose pre-labels the reviewed labels began from. Waits for
   the doctor's review of the 30 scans (K-08); until then `--statuses reviewed labeled` is a trial of the tooling.
   Candidate C: not now (G-45); revisited after the clinic test.
6. Every pod starts from scratch (G-41): ≈ 0.9 h for tests, data and import, and the models worth keeping are
   downloaded before it stops. Models on the Mac: teeth3ds_v1, main_v1, the run 2-2 pilots, B (`cand_b.pt`), and,
   found on 18.12.2026 (item 8), the seed-43 replicate of the Phase 1 gate and the self-training student of 30.10.
7. Nothing of the development chat lives only in its session any more (9.12.2026, D-92):
   - the pod code archive is built by `scripts/build_pod_archive.py` (commit of `main`, registered models, checks,
     `SHA256SUMS`, the code sha256 to expect in `env.txt`); until then the builder was a scratch file;
   - the one-off analysis scripts of runs 2-2…2-4 and of the audit checks are in `docs/phase2/analysis_scripts/`
     (evidence, with a README; four of them run again on the run 2-4 archive);
   - how to work on this package - first steps in a new chat, the working cycle, the traps met so far - is the
     repository's skill `skills/dental-os-seg`; pod runs, audit fixes and independent reviews have their own
     (`skills/dental-os-pod-run`, `skills/dental-os-audit-fix`, `skills/dental-os-independent-review`). A skill says
     how to work; the state stays in this file.
   - A new session has no weights: `models/*.pt` come back from the owner's archives by sha256
     (`skills/dental-os-seg/scripts/restore_models.py`).
   - `docs/history/` keeps what was in the chat only: `chat-inventory-2026-12-09_uk.md` - what the chat and its
     session held on 9.12.2026 and where each thing lives now (the attachments with their sha256, the user's typed
     answers word for word, the Phase 1 gate answers behind G-19…G-24 among them, what was already in the repository
     and what moved into it); `project-note-2026-11-25_uk.md` - the long project note as it stood before it was
     shortened; `review-prompts.md` - the five review tasks of Phases 0 and 1. Files that hold patient identifiers
     (the audit report and the audit task as attached, the old code archive, the chat's own history) are named in
     the inventory and were copied nowhere.
   - The independent-review skill is the repository's shared one (another module's chat wrote it the same day);
     dental-seg's experience was added to it, and the three skills of this package are held by the repository's
     `tests/test_seg_skills.py`.
   - The skills were read three times by agents that had none of the chat's context (9–10.12.2026): their tasks
     and reports are in `docs/history/reviews/2026-12-10-skills/`, what was fixed after each in
     `docs/phase2/test_run.txt`. A fourth reading, after the last fixes, was not run.
   - 10.12.2026, the owner's request to lift everything of the chat into the repository: the transfer package of
     4.12.2026 is unpacked in the repository's `docs/handoff/dental-seg/` (start with its `MANIFEST.md`); the chat's
     three Claude Docs documents are exported to `docs/history/claude-docs/`; the logs of the last checks are in
     `docs/history/runs-2026-12-10/`. No change to the product. Found while exporting: the plan in Claude Docs stopped
     on 6.11.2026 and calls the two decisions of that day G-36 and G-37 - since 8.11.2026 they are G-38 and G-39
     (`docs/history/claude-docs/README.md`). The owner chose a note at the top of the document (G-62); it was added
     the same day (the document's revision 19). `docs/phase2/PLAN_uk.md` is the plan the work follows.
   - The package's two skills stay in `skills/` until the repository's consolidated step (G-63): the request's place
     for them, `.claude/skills/`, needs changes to the repository's `tests/test_seg_skills.py`, to the root README
     and to other modules' skills; the trial that lists them is in the repository's
     `docs/handoff/dental-seg/lift-2026-12-10/`.
   - The new builder's archive was tried end to end: built at 9f96fc4, extracted, the run 2-5 script on synthetic
     data from it - all 12 steps, exit 0 (`docs/phase2/test_run.txt`). It is a trial archive; the one to run stays
     the archive of 18.11 named in item 1.
8. 18.12.2026, the owner asked for every weight file of the trainings. All ten were found in archives in the owner's
   `~/Downloads` and copied, each checked by sha256, into `~/Downloads/dental-seg-weights-2026-12-18/` (with
   `SHA256SUMS.txt` and a README): the six registered files and four that were not registered - the seed-43
   replicate of the Phase 1 gate (`model_seed43.pt` and its two training checkpoints, in `phase1-gate-run.zip`) and
   the self-training student of 30.10.2026 (in `results_selftrain_20261030_0910.zip`). The repository's
   `models/registry.yaml` has them now. By the runs' configurations and the registry no scan of the clinic is in
   any of the ten. Nothing was trained and no product file changed. The four new entries carry `restore: on_request`:
   `skills/dental-os-seg/scripts/restore_models.py` still puts back only the three models the code and the tests use,
   and the research weights with `--all`. Two things found on the way, both for the owner:
   - **The seed-43 weights exist.** G-41 and K-26 took the checkpoints of both replicates for lost. Seed 43's model
     can be scored on the 600 with an inference run, without a new training; seed 44's was not found. P2-06 (new
     replicates, or the margins kept with a note) can be decided with this in hand.
   - **Pod run 2-5 was run on 12–13.11.2026.** `results_phase2_run5.zip` lies in the owner's `~/Downloads`
     (8 479 463 bytes, sha256 `84ae441cb87ea6633bab0d8af0106fc50f1fdae6673299f513bd48207b2e985d`): all 12 steps,
     507 tests passed on the pod, code commit `8d728b0` - the archive of 12.11, withdrawn since; G-61 was answered
     on the understanding that the pod had not started. The chat never received the archive and has not analysed
     it. To decide: analyse these results as a run of the code of 12.11, or run 2-5 again from the archive of
     18.11 (`fd2188b`). That archive, `dental-seg-runpod-fd2188b.zip`, was not in the owner's `~/Downloads` on
     18.12.2026.
