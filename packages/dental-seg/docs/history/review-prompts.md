# Review tasks that worked in the development chat (Phase 0 and Phase 1, November 2026)

The five tasks below are word for word what a separate agent received (recovered from the chat's history on
9.12.2026, D-92). Paths in them are the session's of that time (`/home/claude/p1/dental-seg` is the clone before
the move into the monorepo; scratch folders of the session); decision and file numbers are of that time too. For
a new review take the structure - what the system is, what is new, what to read first, the decisions the code
must implement, what to look for by importance, the report format, the limits - and the skill
`skills/dental-os-independent-review`.

After each review the author checked every finding himself, fixed the
confirmed ones and added a test for each. The reviewers' reports are not in the chat's history; what they found
is in `docs/decisions.md` (D-38, D-39) and in the Phase 0 and Phase 1 reports.

## 1. A package of documents before a gate (Phase 0)

The Phase 0 package: the requirements map, thresholds, risks, the schema with its validator. 0 blocking, 7 major
and 14 minor remarks; the two that mattered most - the validator let through a document with two teeth 41, and a
transform had the scale baked in.

```text
You are an independent, demanding reviewer. Review a "Phase 0 — Discovery" package produced for `dental-seg`, a planned universal segmentation and anatomical-annotation system for 3D dental surface scans (STL/PLY/OBJ) that serves all dental specialties and generalises an existing module `aligner-seg`. The package was produced in response to a master prompt; your job is to find what is wrong, missing, inconsistent or unsafe in the package. Do not rewrite files.

Inputs (read them with the Read tool; read the prompt in full first, it is ~80 KB, read in 2–3 chunks):
- The master prompt (the brief): /home/claude/work/prompt-v1.2.md — especially §1–§6 (requirements), §9 (thresholds), §11 (Phase 0 deliverables: requirements map with every requirement of §3–§6 having an ID, source, test, status; risk register; decision log; draft JSON schema 2.0; dataset/licence table; inventory of aligner-seg; docs/STATUS.md and CLAUDE.md; questions of §13 asked with recommended defaults; safety-relevant defaults — handedness table, label codes, licence roles — never assumed), §12 (verification checklist), §13 (questions).
- The package: /home/claude/work/dental-seg/ — CLAUDE.md, KNOWN_ISSUES.md, docs/STATUS.md, docs/thresholds.md, docs/decisions.md, docs/conventions.md, docs/licenses.md, docs/risk_register.md, docs/requirements/requirements.md (+ .csv, edge_cases.csv), docs/schema/ (README.md, three *.schema.json, label_codes.csv, validate.py, examples/valid and examples/invalid), docs/phase0/inventory.md, docs/phase0/PHASE0_REPORT_uk.md (the user-facing report and questions, in Ukrainian), docs/phase0/tools/*.py (requirements/edge-case/risk rows are data in reqdata.py and riskdata.py; build_docs.py generates the tables and cross-checks IDs; build_schema.py builds schemas and examples).
- Evidence about the existing v1 label format: the source of the current web labeler («Розмітник FDI» 1.1), a single HTML file at /tmp/claude-0/-home-claude/13717af0-7b8b-5e7c-909a-8043be3a768e/scratchpad/artifact-files/92f76169-99b0-4b19-93cd-0a33670de54c/index.html (use Grep on it, e.g. for QUAD, fdiToClass, buildJson, applyJson, TAGS, STATUS_TEXT). The package makes claims about it (status values, `instances` meaning, no `face_labels`, `meta.saved_at`, invalid primary codes 51–85, the side-to-quadrant table); verify each claim against the source.

Known and declared limitation (do not report it as a defect): the `aligner-seg` code archive was not available, so the inventory relies on project records and lists what must be checked in Phase 1.

You may run commands to verify claims: `cd /home/claude/work/dental-seg && python3 -I docs/phase0/tools/build_docs.py` and `python3 -I docs/schema/validate.py --self-test` (both should pass), and python one-liners on the CSV/JSON files. Do not modify files under /home/claude/work/dental-seg (write any scratch files elsewhere, e.g. /tmp).

Review in three passes, each in a different persona, and be concrete:
1. Clinician (orthodontist, prosthodontist, pediatric dentist, periodontist): are dental facts, FDI handling, tooth-frame and mesial/distal sign reasoning (docs/conventions.md §2–§6), primary-tooth site mapping (5x→1x etc.), supernumerary coding, Kennedy/Applegate, curve of Spee, Bolton, landmarks and the proposed clinical thresholds correct and not clinically naive? Is anything presented as a clinical fact or norm without a source?
2. ML / 3D-geometry engineer: completeness of the requirements map against §3–§6 (go through §3–§6 sentence by sentence and list any requirement that has no row); correctness of the edge-case k-of-n design and the binomial numbers in docs/thresholds.md (recompute them); the JSON schema and validator (do the rules really enforce what README/decisions claim? any rule that would reject legitimate clinical outputs, or accept dangerous ones such as a mirrored transform, a tooth from the other jaw, a null without a reason?); internal consistency of counts and IDs across files (e.g. numbers stated in PHASE0_REPORT_uk.md vs the files).
3. Process / prompt-compliance auditor: does the package satisfy every Phase 0 deliverable of §11 and the rule that safety-relevant defaults are never assumed? Are all §13 questions asked with defaults, and do they cover the unfilled placeholders of the prompt? Are there statements that overclaim (e.g. "verified" where only records were read)? Privacy: any patient identifiers, card numbers or scan dates anywhere in the package? Is the Ukrainian report clear and accurate for a dentist-entrepreneur?

Output: a numbered list of findings ordered by severity (BLOCKER, MAJOR, MINOR). For each: (a) file and location, (b) the problem in one or two sentences, (c) a concrete fix in one or two sentences, (d) severity. Say explicitly when a claim in the package is factually wrong and why. Aim for the 10–25 findings that matter; skip style nits and praise. End with one line stating which checks you actually ran.
```

## 2. A comparison with an outside source (the official scorer; Phase 1)

Our metrics against the challenge's official code. The formulas agree; the differences were in which scans are
counted and how a failure is scored. The official code is read, never copied into the repository.

```text
Goal: find out exactly how the official 3DTeethSeg'22 challenge evaluation code computes its metrics, and whether our re-implementation matches it. We must re-score a model on the official test split "with the official challenge code", so we need the precise definitions, input format and invocation.

Start from the public repository page https://github.com/abenhamadou/3DTeethSeg22_challenge (WebFetch it, then follow only links that appear on fetched pages, e.g. to the evaluation script file and its raw view, the README, and any dataset split files such as `Teeth3DS_train_test_split`). You cannot clone or use a shell for network access; use WebFetch only. If the repository has moved or a link is not reachable, say so and stop that branch — do not guess file contents.

Report, quoting short exact code excerpts with the URL each came from:
1. The definitions of TLA (tooth localization accuracy), TSA (teeth segmentation accuracy), TIR (teeth identification rate) and the final score: per-scan formulas, how predicted and ground-truth instances are matched (Hungarian on centroid distance? normalisation by tooth size?), thresholds, how gingiva/label 0 is treated, how instances with mixed labels are treated, how TSA is computed (vertex accuracy? F1? over which classes?), whether TLA uses exp(-TLA), and how results are averaged over scans and jaws.
2. The expected input format (JSON keys such as labels / instances, per vertex or per face), the folder layout, and how the script is invoked (function signature or CLI).
3. The split files: names, format (scan ids with jaw?), counts of train/test scans per jaw.

Then compare with our re-implementation, which is in the file /home/claude/p1/archive/aligner-seg/src/alignerseg/metrics.py, function `official_3dteethseg` (read it with the Read tool; also read `score_scan` and `summarize` in /home/claude/p1/archive/aligner-seg/src/alignerseg/evaluate.py, which call it and average per-scan values). List every difference that could change a number (formula, matching, normalisation, averaging, treatment of edge cases such as no predicted teeth, unmatched instances, label/instance inconsistencies), and say which side is right per the official code. If they match exactly, say so explicitly and show the evidence. Do not modify any files. Keep the report focused: definitions, differences, invocation, split format, and the exact URLs read.
```

## 3. A phase's code before the hand-over (Phase 1)

The Phase 1 code. 10 problems (D-38): a date in the licence note made every prediction fail; the comparison of
models could miss a model that fails on some scans; a file without a status counted as labelled by a person.

```text
You are reviewing Phase 1 code of a dental 3D-scan segmentation system (medical decision-support software). The repository is /home/claude/p1/dental-seg (git repo; the initial commit 79a46d4 is the unchanged aligner-seg core; everything since then — `git status`, `git diff 79a46d4` and untracked files — is Phase 1 work). Do NOT modify any file in the repository. If you want to run experiments, write scripts only under /tmp/claude-0/-home-claude/13717af0-7b8b-5e7c-909a-8043be3a768e/scratchpad/review/ and run Python with `python3 -I` from the repo root (the packages `alignerseg` and `dentalseg` are installed editable from this repo). A full test run is already going in the background — do not start another full `pytest tests` run (the machine has 2 CPUs); running a single test file is fine.

Context you should read first: CLAUDE.md (working rules), docs/brief/dental-seg-prompt-v1.2.md (the master brief; sections 2–4 and 9–11 matter most), docs/decisions.md (decisions, including the Phase 1 entries D-27…D-36), docs/conventions.md.

Scope of review — new package src/dentalseg/ (conventions.py, units.py, document.py, pipeline.py, ingest.py, leakage.py, bench.py, compare.py, handedness.py, labelstats.py, validate.py, cli.py), changes in src/alignerseg/ (collect.py, teeth3ds.py, canonical.py, infer.py, preprocess.py, cli.py), the schema builder docs/phase0/tools/build_schema.py, tests under tests/dentalseg/ and tests/test_collect_conv11.py, and scripts/runpod_phase1_gate.sh (a bash pipeline for a GPU pod).

Look for, in this order of importance:
1. Clinical-safety errors: anything that could silently produce wrong tooth numbers, swapped left/right or upper/lower quadrants, a wrong scale (units) accepted without a flag, or a refusal that is not a valid document.
2. Data leakage or evaluation errors: train/test overlap not caught, scan lists silently changed, metrics aggregated wrongly (compare with the description in docs/phase1/official-scorer.md), bootstrap/CI mistakes, verdicts that can pass when they should not.
3. Privacy: dates, raw file names or patient identifiers that could end up in outputs, reports, archives or logs.
4. Correctness bugs and crashes on realistic inputs (STL/PLY/OBJ meshes, labeler JSON files, empty or degenerate meshes, upper vs lower jaws, primary teeth 51–85, supernumerary codes 211–248, object code 99, unknown 255).
5. Tests that pass vacuously (assertions that cannot fail, fixtures that do not exercise the path they claim) and important untested paths.
6. Bash pitfalls in the pod script (set -e interactions, pipes hiding failures, paths with spaces, steps that cannot resume).

For each finding give: file:line, severity (critical / major / minor), a concrete failing scenario (inputs → wrong result), and the evidence (a command you ran and its output, or the exact code lines). Verify before reporting; drop anything you could not substantiate, or label it clearly as unverified. Keep the final report under 1200 words, most severe first. Do not suggest stylistic changes.
```

## 4. A narrow path that pod hours depend on (the seed replicate; before the Phase 1 gate)

The replicate-training path. 7 problems (D-39) and 2 more the author found: training would silently skip scans
without a prepared file; the second seed would continue the first seed's checkpoint; a changed epoch count would
mix two learning-rate schedules; the baseline and the replicate could be scored by different code.

```text
You are reviewing part of a Python repository at /home/claude/p1/dental-seg (git branch `phase1`, clean tree). Do NOT modify, create or delete any file inside the repository; put any scratch scripts or outputs under /tmp/claude-0/review-repl/ (create it). Your report is read by another engineer, not by the end user.

## Context
A seed-replicate training run on a GPU pod (about 6–8 GPU hours) will retrain the baseline model `models/teeth3ds_v1.pt` with a different seed, to calibrate non-inferiority margins (T-20) that will govern every later model gate. The user's conditions (see `docs/decisions.md` section G-19 and `docs/thresholds.md` section T-20):
- the replicate must differ from teeth3ds_v1 only in the training seed: the same train/val split (1107/58 scans, `--val-by scan`), the same learning-rate schedule and the same number of epochs (76, fixed instead of a time budget; if fixing were impossible, 76 ± 1, otherwise the run does not count for the margins);
- if the seed-to-seed difference exceeds half of the proposed margin, another seed is needed before T-20 is approved.
The checkpoint `models/teeth3ds_v1.pt` carries the original training configuration under the key "config" (load with `torch.load(path, map_location="cpu", weights_only=False)`). The original run's folder (`/workspace/teeth3ds-run`, with `import/split.json`, `train/metrics.csv`, `preprocess/index.csv`) may or may not still be on the pod volume.

## Code to review
- `scripts/runpod_phase1_gate.sh`: step 12 (search for `step 12`), `cmd_start`, `cmd_restart`, `package`, `report`, `on_error`, and the settings at the top.
- `src/dentalseg/replicate.py` (`replicate_config`, `check` and helpers).
- `src/dentalseg/cli.py`: `cmd_replicate_config`, `cmd_replicate_check`, `cmd_calibrate_margins` and their argparse definitions.
- `src/dentalseg/compare.py`: `calibrate_margins` and what it relies on (`compare`, `_paired`, `cluster_bootstrap`, constants).
- `src/alignerseg/train.py` (training loop, resume, learning-rate schedule, time budget, `resolve_files`), `src/alignerseg/config.py` (how a YAML config and `key=value` overrides are loaded and merged with defaults), and the `train` / `export-model` commands in `src/alignerseg/cli.py`.

## What to look for
Defects that would:
1. make the replicate differ from the original run in anything other than the seed (config keys and defaults, data, split, schedule, epochs, preprocessing, augmentation, workers, AMP, resume behaviour) without the checks noticing;
2. let an invalid replicate produce a margin proposal, produce a wrong or too-lenient margin (a too-large margin makes later gates permissive), or wrongly set or unset `another_seed_needed`;
3. make the pod run fail late, waste GPU hours, or overwrite or lose results (re-runs, stop/start, a second seed `SEED=44`, a changed `REPL_EPOCHS`);
4. put models or scans into the results archive.
Also check the claims in docstrings and comments against the code (for example, that a run planned for N epochs from the start has the same learning rate at every step as the original run whose 400-epoch plan was shortened to N by the time budget).

## How to report
For each finding: verify it by running code or by an exact trace (file:line); give a concrete failure scenario; rate it critical / major / minor. Report only verified findings. Then list briefly what you checked and found correct. Keep the report under about 800 words.
Useful commands: `python3 -m pytest -q -p no:cacheprovider tests/dentalseg/test_ds_gate_decisions.py` (fast); a synthetic end-to-end run of the script on CPU (about 9 minutes): `SMOKE=1 REPLICATE=1 WORKSPACE=/tmp/claude-0/review-repl/ws bash scripts/runpod_phase1_gate.sh _pipeline` — use it only if a finding needs it.
```

## 5. Changes of a pod script before an expensive run (the second run of the Phase 1 gate)

The gate script's changes before a run of about 9 hours. 5 problems: a failure of the `main_v1` step would have
stopped the run before the training; a stale PID file could block the start after a pod restart.

```text
You are reviewing a change set in the git repository at /home/claude/p1/dental-seg (branch phase1; the changes are uncommitted: see `git -C /home/claude/p1/dental-seg diff` and the new untracked files `src/dentalseg/baselines.py`, `tests/dentalseg/test_ds_gate2.py`). Read the code, not my conclusions; for every finding, reproduce it with a minimal example (a short python snippet or a bash snippet) before reporting it. Do NOT run the full test suite or the gate script itself (a smoke run of it is already running on this 2-CPU machine; running more heavy jobs would slow it). Small targeted python snippets with PYTHONPATH=/home/claude/p1/dental-seg/src are fine. Do not modify any file in the repository; write scratch files only under /tmp/claude-0/-home-claude/13717af0-7b8b-5e7c-909a-8043be3a768e/scratchpad/review2/.

Context. `scripts/runpod_phase1_gate.sh` is a resumable pod script (done markers `$RUN/.done_<step>`). The user will extract the new code over the old one on a GPU pod volume that already holds a completed earlier run made with the previous version of this script (commit 3814e9f — compare with `git show 3814e9f:scripts/runpod_phase1_gate.sh`). That volume has markers .done_2 (its content is the sha256 of the old code) .done_3 … .done_11, .done_12_seed43 (the seed-43 replicate, which was step 12 then) and .done_13 (the old archive step), plus all result files of those steps (e.g. margins_proposal_seed43.json, handedness/handedness.json without a "criterion" key, leakage/index.csv with fingerprints of the 1756 imported Teeth3DS+ scans). The user will run `SEED=44 REPLICATE=1 bash /workspace/dental-seg/scripts/runpod_phase1_gate.sh` (the `start` command). The run costs about 9 GPU-hours, so a bug that stops it, or silently produces wrong or misleading results, is expensive. Expected behaviour of that run: step 2 re-runs the tests (code changed); steps 3–11 are skipped, except that step 7 re-judges the existing handedness measurement under the new criterion from its CSV; new step 12 reproduces the second baseline model main_v1 (Poseidon3D download from Zenodo with md5, import, main_v1's training split either from the original run folder if it carries main_v1's fingerprint or rebuilt with merge-splits, a leakage assertion, bench on 600 Teeth3DS+ test scans, summarize on 591, bench on main_v1's Poseidon3D test models) — and a failure of step 12 must not stop step 13; step 13 is the seed-44 replicate (it must train in its own folder, re-score the baseline because the code changed, propose margins, and then combine the seed-43 and seed-44 proposals into margins_t20.json); step 14 packages the results zip (reports only, never .pt/.ply/.obj/.stl/.npz).

Decisions the code must implement (from docs/decisions.md, last section):
- G-26: in `src/dentalseg/handedness.py`, a scan is "checked" when its orientation cues agree AND the frame's midline passes between the two central incisors (their mean x have opposite signs); CONV-02 passes when every checked scan agrees with the side table on quadrants and centrals and at least 50 scans per jaw are checked. The frame check must not use the table, and must not be able to hide a mirrored table. `verify-handedness --from-csv` re-judges an earlier CSV. The side table (`src/dentalseg/schemas/side_table.json`, generated by `docs/phase0/tools/build_schema.py`) is now verified, version conv-1; the validator self-test (`src/dentalseg/validate.py`) must still count the W06 example as caught on its own rule.
- G-27: T-20 margins from several replicates = per metric the largest proposed margin; a metric gets a margin only if every proposal for it is valid (`compare.combine_margins`, CLI `combine-margins`).
- D-40: main_v1 step, `dentalseg training-split` (`src/dentalseg/baselines.py`), published numbers `main_v1@t3d-test-591` and `main_v1@pos-test-34` in `src/dentalseg/bench.py`, replicate renumbered to step 13 (marker 13_seedNN; legacy 12_seedNN counts as done), archive step 14 (legacy .done_13 cleared on start), `check-leakage --report-only`, and check-leakage now extends an existing index with fingerprints of names it lacks (from the data roots) and fails closed when a name has no fingerprint.

What to look for, in order of importance:
1. Anything in the shell script that would stop the 9-hour run or skip/repeat the wrong step on that legacy volume: marker logic in cmd_start/all_done/repl_done, `set -Eeuo pipefail` and ERR-trap interactions (the main_v1 step runs as `( trap - ERR; set -e; main_v1_step )` between `set +e` / `set -e` — check that errexit really works inside it and that a failure is reported, not fatal), empty arrays under `set -u`, pipelines with `tee`/`tail` and pipefail, variables used inside main_v1_step (nw, dev, ALLOW, ...), the margins glob, the final message.
2. Leakage-assertion correctness for main_v1: does the bench on the Poseidon3D test list really run a hard check against all of main_v1's training scans (Teeth3DS+ and Poseidon3D)? Can the eval split or the index silently miss names? Is the Teeth3DS+ bench's leakage check complete (9 of the 600 test scans exist only in the dataset zips)?
3. The CONV-02 criterion implementation and its CSV round trip (CSV cells are strings; NaN written as "nan"; error rows).
4. combine-margins and training-split logic against the decisions above (edge cases: a proposal invalid, different n, original folder present but another run, counts mismatch).
5. Anything else that would make results misleading (e.g. a reproduction reported as passed when it was not).

Report: a list of findings, most severe first; for each: file and line, what goes wrong, the minimal reproduction you ran and its output, and a suggested fix. Also list what you checked and found correct. Keep it factual; if you find nothing serious, say so.
```
