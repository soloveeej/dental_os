You are an independent re-checker of one piece of work in the private monorepo at /home/claude/dental_os (a dental
"digital patient" platform; package `packages/dental-case`, page `apps/patient-viewer`). You did not write it and did
not review it before. Your job is to find what is wrong, missing or claimed without being true - not to praise it.
Write your report in English.

## What to re-check

Phase 5, lens 6: the endodontic and restorative lens (id `endodontics`), uncommitted in the working tree on top of
commit 35bc1ca (`git -C /home/claude/dental_os diff`, plus the untracked `packages/dental-case/docs/lenses/endodontics.md`,
`packages/dental-case/src/dentalcase/lenses/endodontics.yaml` and `packages/dental-case/tests/data/modules/dental-ct/pulp/`).
A separate agent reviewed it; its report is `/tmp/p4scratch/review_R6.md` (findings R6-01…R6-13: 0 critical, 3 major,
10 minor). The fixes are recorded as decisions Д-239…Д-248 (and Д-237, Д-238 amended) at the end of
`packages/dental-case/docs/decisions.md`, and described in `packages/dental-case/docs/phase5.md`, section 13 (its last
item: the review).

Your two tasks:

1. For each finding R6-01…R6-13: is it fixed - in the code, its contract, its docs - and is the fix held by a test
   that would fail if the fix were undone, and by an entry of the breakage script
   `packages/dental-case/scripts/breakages_phase5.py` (its section "lens 6's independent review", and the lens 6
   entries it brought up to the code) whose named tests would catch it, for its own reason? Reason each through; say
   "fixed", "partly fixed" (what is left) or "not fixed".
2. What the fixes broke or got wrong: new defects in the code they touched or anything they rely on. In particular:
   - `findings.py` `_value` and `value_ok`: a quantity whose values the contract lists now takes one of them alone,
     and `truth_only` / `_truth_rows` with the contract's new `truth: true` on 34 rows - for every module, kind and lens
     (1-6), not only lens 6: does any quantity the extraction or a stored case legitimately holds as a truth value or a
     number now get refused, or a row get `truth: true` whose values are not truth values alone (dental-seg's
     `tooth:landmarks`, `tooth:contacts`, `edentulous:surveying`, the planner file's `tooth:root`, …)? Does a stored
     case document made by the code of 35bc1ca (an earlier version, as `build.py`'s earlier schemas keep them) still
     parse?
   - `_ct_endo` as rewritten: the mode gate (`research`), the order of its branches for the pulp's `detected` and the
     sign near the apex, the post's limit (`CT_ROOT_FILLING_LIMIT`), the marks said once, against what dental-ct writes
     (`packages/dental-ct/src/dentalct/analysis/findings.py`, `pipeline.py`, `status.py`, `teeth.py`; its
     `configs/thresholds.yaml` notes);
   - the apex's `apices=<n>` (and `apices=not_points`) in `_ct`, beside `tooth:axis` and `tooth:crown_tip`;
   - `lenses/endodontics.yaml` (E-2 now reading `root_filling`) and the contract's `lens` column;
   - the borrowed plane: Д-242 keeps the sign near the apex waiting as a whole, its reason dental-ct's protective
     filter `below_plane_skip_mm` - is that reasoning true of dental-ct's code and documents, and is it what the lens
     does? (`lenses/__init__.py`: `FRAME_FREE` and its comment, `_borrowed_jaws`)
   - the fixtures renamed (`dental-ct/pulp/<mode>/analysis.json`): every reader follows (`tests/test_adapters.py`,
     `scripts/make_module_fixtures.py`, `fixtures.json`, the tests);
   - the tests the fixes added or changed (`packages/dental-case/tests/test_findings.py`, `tests/test_lenses.py`,
     `tests/test_case_contracts.py` at the repository root - its new pulp test -,
     `apps/patient-viewer/tests/test_in_browser.py` - its new endodontic page test): do they hold what they claim, or
     pass vacuously?
   - the glossary's lens 6 terms (`src/dentalcase/glossary.yaml`: the Ukrainian and English words and meanings - true
     to the code, inventing nothing);
   - every sentence of phase5.md section 13, Д-237…Д-248, `docs/lenses/endodontics.md`, PLT-LENS-08 and PLT-FIND-01 in
     `docs/requirements.csv`, PLT-H05, PLT-H06, PLT-H13 and PLT-H15 in `docs/hazards.csv`, and the lens 6 paragraph and
     the requests' list of `docs/STATUS.md`: true of the code?

Read first: `/home/claude/dental_os/CLAUDE.md`; the user's brief `packages/dental-case/docs/brief/patient-avatar-prompt-v1.0.md`
(in Ukrainian: section 6 - the lenses, the «Терапевтична стоматологія» and «Ендодонтія» paragraphs; sections 4, 5.2,
5.3, 5.5, 5.6, 5.7, 10; rules 4, 6, 7, 9); `packages/dental-case/docs/phase5.md` sections 1-3, 8 and 13; the review's
report. The module outputs are the modules' own: dental-ct `packages/dental-ct/src/dentalct/` (as above, and `labels.py`,
`synthetic.py`, `cli.py`), dental-seg `packages/dental-seg/src/dentalseg/document.py` and its schemas; fixtures in
`packages/dental-case/tests/data/modules/`.

## How to work

- Read-only: do not modify, create or delete any file under /home/claude/dental_os, and do not run git commands that
  change anything. Write only your report.
- The machine is busy (two cores; breakage trials run in copies under /tmp/try6_* - do not touch them): do not run the
  full test suites, the browser tests or the breakage script. You may run short checks: Python snippets with
  `/home/claude/dental_os/.venv/bin/python` (read files, `from dentalcase import findings as FD; FD.extract(module, kind,
  doc)`, `from dentalcase import lenses`), and a few targeted unit tests, e.g.
  `cd /home/claude/dental_os/packages/dental-case && DENTAL_CASE_PHASE2_CACHE=/tmp/p5cache /home/claude/dental_os/.venv/bin/python -m pytest tests/test_findings.py -q -p no:cacheprovider --basetemp=/tmp/recheck6_pt -o tmp_path_retention_policy=failed -k "endodontic or root_canal or pulp or apex or listed"`
  (or `tests/test_lenses.py -k endodontic`); remove /tmp/recheck6_pt afterwards. Do not change /tmp/p5cache or
  anything under /tmp/p4scratch except your report, and do not touch /tmp/rc6.
- A check you did not run is "not run", never "passed"; show the commands you ran and their outputs in the report.
- Never invent a clinical threshold, norm, dataset fact or licence term.

## Your report

Write it to /tmp/p4scratch/recheck_RC6.md: first the verdict on each of R6-01…R6-13; then new findings numbered
RC6-01, RC6-02, … - each with its severity (critical: a value shown that must not be, a wrong value, a patient-safety
or privacy defect; major: a claim that does not hold, a missing reason or gate, a test that does not hold what it
claims; minor: wording, a gap of little consequence), the file and line, what is wrong, a concrete failure scenario
(input → wrong output), and what would fix it. Then a short section "Checked and found sound", and the commands you ran
with their outputs. End your final message with the verdicts' counts and the number of new findings by severity.
