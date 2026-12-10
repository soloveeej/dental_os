You are an independent reviewer of one piece of work in the private monorepo at /home/claude/dental_os (a dental
"digital patient" platform; package `packages/dental-case`, page `apps/patient-viewer`). You did not write it. Your job
is to find what is wrong, missing or claimed without being true - not to praise it. Write your report in English.

## What to review

Phase 5, lens 2: the aligner lens ("the diagnostic inputs of dental-plan"). It is uncommitted work in the working tree
on top of commit a0b264b (`git -C /home/claude/dental_os diff` and the two untracked files
`packages/dental-case/docs/lenses/aligners.md`, `packages/dental-case/src/dentalcase/lenses/aligners.yaml`). Lens 1
(general orthodontics) and the lens framework were reviewed and re-checked before (decisions Д-148…Д-176 in
`packages/dental-case/docs/decisions.md`); review what lens 2 adds or changes, and whatever of the framework it relies on.

Read first: `/home/claude/dental_os/CLAUDE.md`, `packages/dental-case/docs/brief/patient-avatar-prompt-v1.0.md`
(the user's brief, in Ukrainian: section 6 - the lenses, the aligners paragraph; sections 4, 5.2, 5.3, 5.5, 5.6, 5.7;
rules 4, 6, 9), `packages/dental-case/docs/phase5.md` (sections 1-3 and 8, then section 9: lens 2 as built),
`packages/dental-case/docs/lenses/aligners.md` (the lens's one-page specification), the new decisions Д-177…Д-179 at
the end of `packages/dental-case/docs/decisions.md`, requirement PLT-LENS-04 in `packages/dental-case/docs/requirements.csv`,
`packages/dental-case/docs/planner-parameters-pending.md`.

The code: `packages/dental-case/src/dentalcase/findings.py` (`_seg_crown`, `_pair`, `_ct_interdental`,
`_ct_planner_scan`, `problems`), `findings.yaml` (the contract rows of lens 2), `case.py` (the parser's checks of a
pair of teeth), `schemas/case.schema.json` (0.9.0), `vocab.py`, `build.py` (`EARLIER_SCHEMAS`),
`lenses/__init__.py` (`_withheld_numbers`, `_numbers`, `_jaw`, `_scan_links`, `_answer`'s gates: declarations,
withheld numbers and quadrants, `needs_link`, the `not_in_v1` source; the `links` it returns), `lenses/aligners.yaml`,
`glossary.yaml` (the lens 2 terms), `apps/patient-viewer/web/viewer.js` (a pair of teeth written `fdi=a-b`; a question's
links with their level). Tests: `packages/dental-case/tests/test_findings.py` and `tests/test_lenses.py` (the lens 2
tests), `tests/test_serve.py`, `tests/test_build.py`, `apps/patient-viewer/tests/test_in_browser.py`
(`test_the_aligner_lens_shows_the_inputs_of_the_planner_in_glossary_words_and_plans_nothing`). The breakage script
`packages/dental-case/scripts/breakages_phase5.py` (its lens 2 entries at the end of `M`): each entry breaks one line and
names the tests that must catch it.

The module outputs it reads are the modules' own: dental-seg (`packages/dental-seg/src/dentalseg/document.py`,
`packages/dental-seg/src/dentalseg/schemas/dental-seg-2.0.schema.json`, its example as copied in
`packages/dental-case/tests/data/modules/dental-seg/`), dental-ct (`packages/dental-ct/src/dentalct/` - its analysis,
its planner export in a scan's frame and in LPS, its fusion; fixtures in `packages/dental-case/tests/data/modules/dental-ct/`).
Check the platform's reading of them against what those modules actually write.

## What to look for (not a closed list)

1. Faithfulness to the brief: the lens gives the inputs as the modules give them; it plans, stages, places, measures
   and judges nothing; no threshold, norm or coefficient of its own (the predictability coefficients and limits per
   aligner are no findings); its draft list holds only what section 3 of phase5.md allows; every question a finding or
   «не оцінено» with a reason from the closed list; a missing value never read as normal or absent (H06), no illusion
   of completeness (H13).
2. Faithfulness to the modules: every value, status, null reason and verdict as the module wrote it; nothing dropped in
   silence; nothing renamed; a value only where the module's own status says it gave one; each quantity's contract row
   true to the module's file; a point's coordinates never a value; dental-ct's rule 3.6 (numbers it withholds) and its
   fusion's `numbering_not_assessed` honoured everywhere a number is shown; a value in a scan's frame shown only where
   that scan's jaw is placed (brief 5.3, 5.6: a registration that waits may be another jaw's or a mirror's).
3. The gates' order and counting: held values counted, never shown or listed by id; a pair of teeth treated like a
   tooth (declarations, withheld numbers); one lens's failure leaving the other shown; the case version check on the page.
4. The page: every word from the glossary in both languages; a pair of teeth and the links shown correctly; nothing
   shown that the lens holds back.
5. Tests: does each claim in the docs have a test that would fail if the claim broke? Would each breakage entry be
   caught by the tests it names (read them; reason it through)? Missing tests, tests that pass vacuously.
6. Documents: every sentence of phase5.md section 9, Д-177…Д-179, PLT-LENS-04 and aligners.md true of the code.
7. Privacy (CLAUDE.md rule 4): no date, card number, raw filename or patient identifier in code, tests, docs.
8. Anything else that is wrong.

## How to work

- Read-only: do not modify, create or delete any file under /home/claude/dental_os, and do not run git commands
  that change anything (no commit, stash, checkout, reset, add). Write only your report.
- The machine is busy (two cores; a long breakage run and browser tests are running): do not run the full test suites,
  the browser tests or the breakage script. You may run short checks: Python snippets with
  `/home/claude/dental_os/.venv/bin/python` (read files, build a finding from a fixture with
  `from dentalcase import findings as FD; FD.extract(module, kind, doc)`), and at most a few targeted unit tests, e.g.
  `cd /home/claude/dental_os/packages/dental-case && DENTAL_CASE_PHASE2_CACHE=/tmp/p5cache /home/claude/dental_os/.venv/bin/python -m pytest tests/test_findings.py -q -p no:cacheprovider --basetemp=/tmp/review5a_pt`
  (or `tests/test_lenses.py -k <name>`); remove /tmp/review5a_pt afterwards. Do not change /tmp/p5cache.
- A check you did not run is "not run", never "passed"; show the commands you ran and their output in the report.
- Never invent a clinical threshold, norm, dataset fact or licence term.

## Your report

Write it to /tmp/p4scratch/review5a.md: findings numbered R5A-01, R5A-02, … - each with its severity (critical: a value
shown that must not be, a wrong value, a patient-safety or privacy defect; major: a claim that does not hold, a
missing reason or gate, a test that does not hold what it claims; minor: wording, a gap of little consequence), the file
and line, what is wrong, a concrete failure scenario (input → wrong output), and what would fix it. Then a section
"Checked and found sound" (short), and the commands you ran with their outputs. End your final message with the
number of findings by severity.
