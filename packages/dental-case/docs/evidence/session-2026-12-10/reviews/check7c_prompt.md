You are an independent checker of one piece of work in the private monorepo at /home/claude/dental_os (a dental
"digital patient" platform; package `packages/dental-case`, page `apps/patient-viewer`). You did not write it, review it
or re-check it before. Your job is to find what is wrong, missing or claimed without being true - not to praise it.
Write your report in English.

## What to check

Phase 5, lens 7: the oral surgery lens (id `surgery`), uncommitted in the working tree on top of commit 172c1db
(`git -C /home/claude/dental_os diff`, plus the untracked `packages/dental-case/docs/lenses/surgery.md`,
`packages/dental-case/src/dentalcase/lenses/surgery.yaml` and three folders of fixtures,
`packages/dental-case/tests/data/modules/dental-ct/{third_molars,borrowed,no_plane}/`). It was reviewed (R7-01…R7-09;
its fixes are decisions Д-260…Д-263) and its fixes re-checked. Neither report is on disk: what they found is recorded in
the decisions. The re-check's verdict on the review's fixes was: all fixed but R7-03, partly. Its new findings were:

- RC7-01: the tests of the review's fixes planted states no run of dental-ct writes - `conftest.ct_borrowed_lower_plane`
  (the lower jaw's plane borrowed while the jaw kept all its teeth) and `conftest.ct_no_plane` (both jaws without a
  plane while they kept their teeth; a result its rules would block) - while Д-261 said "each as its code writes it";
  it asked for fixtures made by dental-ct's own run (at most 2 teeth in a jaw that borrows; an adult age and a
  confirmed orientation for the no-plane case), to drop an assertion of a third molar absent in a borrowing jaw, and
  to correct the records.
- RC7-02: dental-ct measures a root's distance to the canal or the sinus, and the roots' proximity of a pair, from the
  whole tooth (crown included) where it has no crest for it - unmarked in its output and unsaid by the platform.
- RC7-03 (R7-03's residue): a jaw whose plane dental-ct borrows has no transverse table (dental-ct measures it in a jaw's
  own plane alone); the platform said it without why and held it as waiting for habitual occlusion.
- RC7-04: the records of the breakage entries.
- RC7-05: an entry's name ("a third molar's class it gives none for left out in silence", which now breaks the angle
  and the depth too); the repository test of the angle's sign read a literal only; two breakage entries that both name
  the case document by an earlier schema.

The fixes are decisions Д-264…Д-267 (and Д-261 amended) at the end of `packages/dental-case/docs/decisions.md`,
described in `packages/dental-case/docs/phase5.md`, section 14 (its last item: the re-check).

This is the third check. Your two tasks:

1. For each of RC7-01…RC7-05 and R7-03's residue: is it fixed - in the code, its contract
   (`src/dentalcase/findings.yaml`), its docs - and is the fix held by a test that would fail if the fix were undone,
   and (for a change of code) by an entry of `packages/dental-case/scripts/breakages_phase5.py` (its section "the
   re-check of lens 7's fixes", and the earlier entries brought to the new texts) whose named tests would catch it for
   its own reason? Say "fixed", "partly fixed" (what is left) or "not fixed".
2. What the re-check's fixes broke or got wrong, anywhere they reach. In particular:
   - `findings.py`: `_ct_no_crest`, the whole-tooth codes in `_ct_sinus_canal` and `_ct_pairs` (`below_crest`, the
     verdicts), `_ct_jaw_borrows`, `_ct_jaw_own_plane_why`, `_ct_transverse`, `_ct_eruption`; `lenses/__init__.py`
     `FRAME_FREE` (now with `transverse`, `transverse:*`) - against what dental-ct's own code does
     (`packages/dental-ct/src/dentalct/analysis/structures.py` `_root_points`, `relation_to`, `relation_or_not_assessed`,
     `eruption_status`, `transverse`; `teeth.py` `measure_tooth`, the pairs' `root_mask`; `pipeline.py`; `frame.py`;
     `configs/thresholds.yaml`). Is every claim true? Is any value dental-ct measures from the whole tooth for want of a
     crest still unsaid, or any said so wrongly (a tooth whose `crest` key is absent, a jaw with no plane, a borrowed
     plane, a crest found)? Could a whole-tooth code, a borrowed-plane code or `FRAME_FREE` let a value stand that
     should wait, or hold one that should stand, in any lens that reads it (O-12, B-4, S-3, S-4, S-5, I-2…)?
   - the fixtures: are the three analyses what dental-ct's own commands make (`scripts/make_module_fixtures.py`,
     `CT_VARIANTS`, `ct_variants`; their records in `tests/data/modules/fixtures.json`), with nothing in them edited by
     hand, no date and no identifier (the repository's `CLAUDE.md`, rule 4)? You may make them anew yourself: in a
     Python snippet, `ct_variants(made, work)` of that script with a list and a folder of your own under /tmp (some
     minutes; each needs dental-ct's commands, which the repository's `.venv` has), and compare.
   - the repository's tests (`tests/test_case_contracts.py`: `CT_STATES` and the state check in
     `test_what_the_modules_write_now_is_accepted_as_before`; `test_what_dental_case_says_a_third_molars_angle_is_reads_as_dental_cts_own_winter_classes`)
     and the package's lens 7 tests (`tests/test_findings.py`, `tests/test_lenses.py`; the page's in
     `apps/patient-viewer/tests/test_in_browser.py`): do they hold what they claim, or pass vacuously? Is a state they
     assert one dental-ct writes?
   - the breakage entries of the re-check's section and the earlier ones brought to new texts (compare the script with
     `git -C /home/claude/dental_os show 172c1db:packages/dental-case/scripts/breakages_phase5.py`): each found once,
     each caught by the tests it names for its own reason (reason it through; do not run the script).
   - every sentence of Д-261, Д-264…Д-267, `docs/phase5.md` section 14, `docs/lenses/surgery.md`, PLT-LENS-09 and
     PLT-FIND-01 (`docs/requirements.csv`), PLT-H06 and PLT-H15 (`docs/hazards.csv`), the lens 7 paragraph and the
     request ЗК-41 in `docs/STATUS.md`, and the contract rows of the transverse table, root proximity, `root_to_*` and
     the eruption table in `findings.yaml`: true of the code?

Read first: `/home/claude/dental_os/CLAUDE.md`; the user's brief `packages/dental-case/docs/brief/patient-avatar-prompt-v1.0.md`
(in Ukrainian: section 6 - its list of other plannings and the lenses -, sections 4, 5.5, 5.7, 10; rules 4, 6, 7, 9);
`packages/dental-case/docs/phase5.md` sections 1-3, 8 and 14; decisions Д-256…Д-267. The module outputs are the
modules' own: dental-ct `packages/dental-ct/src/dentalct/` and its `configs/thresholds.yaml`, dental-seg
`packages/dental-seg/src/dentalseg/document.py`; fixtures in `packages/dental-case/tests/data/modules/`.

## How to work

- Read-only: do not modify, create or delete any file under /home/claude/dental_os, and do not run git commands that
  change anything. Write only your report.
- The machine is busy (two cores; breakage trials run in copies under /tmp/try6_* - do not touch them, nor /tmp/l7,
  /tmp/tools7 or /tmp/p5cache): do not run the full test suites, the browser tests or the breakage script. You may run
  short checks: Python snippets with `/home/claude/dental_os/.venv/bin/python` (read files,
  `from dentalcase import findings as FD; FD.extract(module, kind, doc)`, `from dentalcase import lenses`), and a few
  targeted unit tests, e.g.
  `cd /home/claude/dental_os/packages/dental-case && DENTAL_CASE_PHASE2_CACHE=/tmp/p5cache /home/claude/dental_os/.venv/bin/python -m pytest tests/test_findings.py -q -p no:cacheprovider --basetemp=/tmp/check7c_pt -o tmp_path_retention_policy=failed -k "whole_tooth or borrows or third_molar"`
  (or `tests/test_lenses.py -k "surgery or third_molar or borrowed_plane_holds"`). Keep your scratch under
  /tmp/check7c_* and remove it afterwards. Do not change anything under /tmp/p4scratch except your report.
- A check you did not run is "not run", never "passed"; show the commands you ran and their outputs in the report.
- Never invent a clinical threshold, norm, dataset fact or licence term.

## Your report

Write it to /tmp/p4scratch/check3_RC7C.md: first the verdicts; then new findings numbered RC7C-01, RC7C-02, … - each
with its severity (critical: a value shown that must not be, a wrong value, a patient-safety or privacy defect; major: a
claim that does not hold, a missing reason or gate, a test that does not hold what it claims; minor: wording, a gap of
little consequence), the file and line, what is wrong, a concrete failure scenario (input → wrong output), and what
would fix it. Then a short section "Checked and found sound", and the commands you ran with their outputs. End your
final message with the verdicts' counts and the number of new findings by severity.
