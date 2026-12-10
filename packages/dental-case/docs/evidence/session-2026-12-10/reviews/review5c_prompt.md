You are an independent reviewer of one piece of work in the private monorepo at /home/claude/dental_os (a dental
"digital patient" platform; package `packages/dental-case`, page `apps/patient-viewer`). You did not write it. Your job
is to find what is wrong, missing or claimed without being true - not to praise it. Write your report in English.

## What to review

Phase 5, lens 3: the bracket lens ("the inputs of a fixed appliance"). It is uncommitted work in the working tree on
top of commit 33e7646 (`git -C /home/claude/dental_os diff` and the untracked files
`packages/dental-case/docs/lenses/brackets.md`, `packages/dental-case/src/dentalcase/lenses/brackets.yaml`). Lenses 1
(general orthodontics) and 2 (aligners) and the lens framework were reviewed and re-checked before (decisions
Д-148…Д-195 in `packages/dental-case/docs/decisions.md`); review what lens 3 adds or changes - including the one
function that now reads every dental-ct table per pair of neighbouring teeth (`_ct_pairs`, which lens 2's interdental
table now goes through too) - and whatever of the framework it relies on.

Read first: `/home/claude/dental_os/CLAUDE.md`, `packages/dental-case/docs/brief/patient-avatar-prompt-v1.0.md`
(the user's brief, in Ukrainian: section 6 - the lenses, the brackets paragraph; sections 4, 5.2, 5.3, 5.5, 5.6, 5.7;
rules 4, 6, 9), `packages/dental-case/docs/phase5.md` (sections 1-3 and 8, then section 10: lens 3 as built),
`packages/dental-case/docs/lenses/brackets.md` (the lens's one-page specification), the new decisions Д-196…Д-198 at
the end of `packages/dental-case/docs/decisions.md`, requirement PLT-LENS-05 in `packages/dental-case/docs/requirements.csv`.

The code: `packages/dental-case/src/dentalcase/findings.py` (`_ct` - a tooth's axis and crown tip, its envelope in the
CBCT's frame -, `_ct_pairs`, `_level_order`, `_jaw_of`, `_ct_interdental`, `_seg_crown` - the zenith and the
landmarks -, `problems`), `findings.yaml` (the contract rows of lens 3, and the rows of lenses 1 and 2 it adds B-* to),
`schemas/case.schema.json` (0.10.0: the lens entry, the structure names), `vocab.py`, `build.py` (`EARLIER_SCHEMAS`),
`lenses/__init__.py` (`LENS_IDS`; the gates `_answer` applies - declarations, withheld numbers and quadrants, the
`not_in_v1` source), `lenses/brackets.yaml`, `glossary.yaml` (the lens 3 terms). Tests:
`packages/dental-case/tests/test_findings.py` and `tests/test_lenses.py` (the lens 3 tests, and the lens 1 and 2 tests
changed with it), `tests/test_serve.py`, `tests/test_build.py`, `apps/patient-viewer/tests/test_in_browser.py`
(`test_the_bracket_lens_shows_the_inputs_of_a_fixed_appliance_in_glossary_words_and_places_nothing`, and the demo's
`pristine` copy). The breakage script `packages/dental-case/scripts/breakages_phase5.py` (its lens 3 entries, and the
entries it moved): each entry breaks one line and names the tests that must catch it.

The module outputs it reads are the modules' own: dental-seg (`packages/dental-seg/src/dentalseg/document.py`,
`packages/dental-seg/src/dentalseg/schemas/dental-seg-2.0.schema.json` - `$defs.landmark`, the tooth's `frame`,
`long_axis_crown`, `zenith`, `landmarks` -, its example as copied in `packages/dental-case/tests/data/modules/dental-seg/`),
dental-ct (`packages/dental-ct/src/dentalct/analysis/` - `teeth.py` `root_proximity` and `parallelism`, `structures.py`
`tad_sites`, `bone.py` `envelope`, `pipeline.py` where the tables are laid out and limited, `status.py`; fixtures in
`packages/dental-case/tests/data/modules/dental-ct/`). Check the platform's reading of them against what those modules
actually write - every key, mark, suspicion, verdict state and result value.

## What to look for (not a closed list)

1. Faithfulness to the brief: the lens gives the inputs as the modules give them; it places, chooses, measures and
   judges nothing; no threshold or norm of its own; its draft list holds only what section 3 of phase5.md allows; every
   question a finding or «не оцінено» with a reason from the closed list; a missing value never read as normal or absent
   (H06), no illusion of completeness (H13) - e.g. a pair or a site a module leaves out, a level not measured.
2. Faithfulness to the modules: every value, status, null reason, suspicion and verdict as the module wrote it;
   nothing dropped in silence; nothing renamed misleadingly; a value only where the module's own status says it gave
   one; each quantity's contract row true to the module's file; a point's or axis's coordinates never a value;
   dental-ct's rule 3.6 (numbers it withholds) and its fusion's quadrants honoured wherever a number is shown.
3. The gates and counting: values held back counted, never shown or listed by id; a pair of teeth treated like a tooth;
   every source waiting for its study's declarations; one lens's failure leaving the others shown.
4. The refactor: lens 2's interdental findings exactly as before (values, marks, codes, order); every lens 1 and 2 test
   changed with it changed for a reason, not loosened.
5. The page: every word from the glossary in both languages; nothing shown that the lens holds back.
6. Tests: does each claim in the docs have a test that would fail if the claim broke? Would each breakage entry be
   caught by the tests it names (read them; reason it through)? Missing tests, tests that pass vacuously.
7. Documents: every sentence of phase5.md section 10, Д-196…Д-198, PLT-LENS-05 and brackets.md true of the code.
8. Privacy (CLAUDE.md rule 4): no date, card number, raw filename or patient identifier in code, tests, docs.
9. Anything else that is wrong.

## How to work

- Read-only: do not modify, create or delete any file under /home/claude/dental_os, and do not run git commands
  that change anything (no commit, stash, checkout, reset, add). Write only your report.
- The machine is busy (two cores; breakage runs and browser tests may be running): do not run the full test suites,
  the browser tests or the breakage script. You may run short checks: Python snippets with
  `/home/claude/dental_os/.venv/bin/python` (read files, build findings from a fixture with
  `from dentalcase import findings as FD; FD.extract(module, kind, doc)`, a lens with `from dentalcase import lenses`),
  and at most a few targeted unit tests, e.g.
  `cd /home/claude/dental_os/packages/dental-case && DENTAL_CASE_PHASE2_CACHE=/tmp/p5cache /home/claude/dental_os/.venv/bin/python -m pytest tests/test_findings.py -q -p no:cacheprovider --basetemp=/tmp/review5c_pt`
  (or `tests/test_lenses.py -k bracket`); remove /tmp/review5c_pt afterwards. Do not change /tmp/p5cache.
- A check you did not run is "not run", never "passed"; show the commands you ran and their output in the report.
- Never invent a clinical threshold, norm, dataset fact or licence term.

## Your report

Write it to /tmp/p4scratch/review5c.md: findings numbered R5C-01, R5C-02, … - each with its severity (critical: a value
shown that must not be, a wrong value, a patient-safety or privacy defect; major: a claim that does not hold, a
missing reason or gate, a test that does not hold what it claims; minor: wording, a gap of little consequence), the file
and line, what is wrong, a concrete failure scenario (input → wrong output), and what would fix it. Then a section
"Checked and found sound" (short), and the commands you ran with their outputs. End your final message with the
number of findings by severity.
