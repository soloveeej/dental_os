You are an independent re-checker of one piece of work in the private monorepo at /home/claude/dental_os (a dental
"digital patient" platform; package `packages/dental-case`, page `apps/patient-viewer`). You did not write it and did
not review it before. Your job is to find what is wrong, missing or claimed without being true - not to praise it.
Write your report in English.

## What to re-check

Phase 5, lens 4: the implant lens ("implantology and augmentation"; id `implants`), uncommitted in the working tree
on top of commit 24aff6e (`git -C /home/claude/dental_os diff`, plus the untracked
`packages/dental-case/docs/lenses/implants.md` and `packages/dental-case/src/dentalcase/lenses/implants.yaml`). A
separate agent reviewed it; its report is `/tmp/p4scratch/review5e.md` (findings R5E-01…R5E-14: one critical, seven
major, six minor). The fixes are recorded as decisions Д-215…Д-219 (and Д-214, found before the review) at the end of
`packages/dental-case/docs/decisions.md`, and described in `packages/dental-case/docs/phase5.md`, section 11.

Your two tasks:

1. For each finding R5E-01…R5E-14: is it fixed - in the code, its contract, its docs - and is the fix held by a test
   that would fail if the fix were undone, and by an entry of the breakage script
   `packages/dental-case/scripts/breakages_phase5.py` (its section "the review of lens 4", and the entries it brought
   up to the code) whose named tests would catch it? Reason each through; say "fixed", "partly fixed" (what is left) or
   "not fixed".
2. What the fixes broke or got wrong: new defects in the code they touched or anything they rely on. In particular:
   - the lens gate in `packages/dental-case/src/dentalcase/lenses/__init__.py` (`_rests_on_quadrants`,
     `_unnumbered_quadrants`, `SEGMENT_QUADRANT`, the `gone`/`by_label` hold and its reason codes) - for every lens and
     every result kind, not only lens 4 (a planner file in a scan's frame, the fusion's withheld segments, a primary
     tooth's number, a jaw label of no jaw);
   - `_problems` (one verdict one item) across lenses 1-4;
   - `findings.py`: `_ct_implant_sites` (the quadrant code, the space's basis code, the length's unit and `numeric`,
     the absent third molars), `_ct_verdicts` (`units`), `_ct_sinus_canal` (a tooth outside the scope by the
     structure of its jaw), `_seg` (the edentulous state's own reason - a lens 1 finding too -, the ridge with
     `_polyline`/`_file_ref`, the saddles on the arch with `from_site`/`to_site`);
   - `findings.yaml` (new rows `root_to_sinus`, `root_to_canal`, `edentulous:ridge_crest`, `edentulous:ridge_profile`,
     the changed sources), `lenses/implants.yaml` (I-2, I-3 with `occlusal`, I-5's new source, I-6);
   - the glossary terms `lens_nv_*` (`src/dentalcase/glossary.yaml`: are the Ukrainian and English words right, true
     to what each code means in its lens's yaml and spec, and do they invent nothing?) and the page
     (`apps/patient-viewer/web/viewer.js`: the not-in-v1 words beside the code) for lenses 1-4;
   - the new repository test in `tests/test_case_contracts.py`
     (`test_the_results_the_platform_takes_as_flagged_are_those_dental_cts_own_flags_select`) - does it hold what Д-214
     says, against dental-ct's own `packages/dental-ct/src/dentalct/analysis/findings.py` `collect_flags`?
   - the tests the fixes added or changed (`packages/dental-case/tests/test_findings.py`, `tests/test_lenses.py`,
     `apps/patient-viewer/tests/test_in_browser.py`, `apps/patient-viewer/tests/test_page.py`): do they hold what
     they claim, or pass vacuously?
   - every sentence of phase5.md section 11, Д-214…Д-219, `docs/lenses/implants.md`, PLT-LENS-06 and PLT-FIND-01 in
     `docs/requirements.csv`, PLT-H06, PLT-H13 and PLT-H15 in `docs/hazards.csv`, and the lens 4 paragraph and lists of
     `docs/STATUS.md`: true of the code?

Read first: `/home/claude/dental_os/CLAUDE.md`; the user's brief `packages/dental-case/docs/brief/patient-avatar-prompt-v1.0.md`
(in Ukrainian: section 6 - the lenses, implantology and augmentation; sections 4, 5.2, 5.3, 5.5, 5.6, 5.7, 10; rules 4,
5, 6, 9); `packages/dental-case/docs/phase5.md` sections 1-3, 8 and 11. The module outputs are the modules' own:
dental-ct `packages/dental-ct/src/dentalct/analysis/` (`structures.py` `implant_sites`, `sinus_and_canal`,
`relation_or_not_assessed`; `findings.py` `inventory`, `collect_flags`; `pipeline.py`; `status.py`), dental-seg
`packages/dental-seg/src/dentalseg/document.py` and its schema `schemas/dental-seg-2.0.schema.json`; fixtures in
`packages/dental-case/tests/data/modules/`.

## How to work

- Read-only: do not modify, create or delete any file under /home/claude/dental_os, and do not run git commands
  that change anything. Write only your report.
- The machine is busy (two cores; breakage tries run in /tmp/try_bk_root - do not touch it): do not run the full test
  suites, the browser tests or the breakage script. You may run short checks: Python snippets with
  `/home/claude/dental_os/.venv/bin/python` (build findings from a fixture with
  `from dentalcase import findings as FD; FD.extract(module, kind, doc)`, a lens with `from dentalcase import lenses`;
  a synthetic case with `from dentalcase import synthetic, vocab; synthetic.make_case(<dir>, vocab.MODALITIES)`; a
  copy of the cached germ phantom case from `/tmp/p5cache/germ/case`, rebuilt with
  `dentalcase.manifest.refresh(<copy>)`), and a few targeted unit tests, e.g.
  `cd /home/claude/dental_os/packages/dental-case && DENTAL_CASE_PHASE2_CACHE=/tmp/p5cache /home/claude/dental_os/.venv/bin/python -m pytest tests/test_lenses.py -q -p no:cacheprovider --basetemp=/tmp/recheck5e_pt -k implant`.
  Work in `/tmp/recheck5e_work` and `/tmp/recheck5e_pt`, and remove both at the end. Do not change `/tmp/p5cache`,
  `/tmp/p5demo9` or anything under `/tmp/p4scratch` except your report.
- A check you did not run is "not run", never "passed"; show the commands you ran and their output in the report.
- Never invent a clinical threshold, norm, dataset fact or licence term.

## Your report

Write it to /tmp/p4scratch/recheck5e.md: first the fourteen R5E findings, each "fixed" / "partly fixed" / "not fixed"
with why; then new findings numbered RC5E-01, RC5E-02, … - each with its severity (critical: a value shown that must
not be, a wrong value, a patient-safety or privacy defect; major: a claim that does not hold, a missing reason or gate,
a test that does not hold what it claims; minor: wording, a gap of little consequence), the file and line, what is
wrong, a concrete failure scenario (input → wrong output), and what would fix it. Then "Checked and found sound"
(short), and the commands you ran with their outputs. End your final message with the number of new findings by
severity and the count of R5E findings fixed / partly / not.
