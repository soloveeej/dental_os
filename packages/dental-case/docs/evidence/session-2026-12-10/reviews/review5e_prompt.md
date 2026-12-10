You are an independent reviewer of one piece of work in the private monorepo at /home/claude/dental_os (a dental
"digital patient" platform; package `packages/dental-case`, page `apps/patient-viewer`). You did not write it. Your job
is to find what is wrong, missing or claimed without being true - not to praise it. Write your report in English.

## What to review

Phase 5, lens 4: the implant lens ("implantology and augmentation"; id `implants`). It is uncommitted work in the
working tree on top of commit 24aff6e (`git -C /home/claude/dental_os diff` and the untracked files
`packages/dental-case/docs/lenses/implants.md`, `packages/dental-case/src/dentalcase/lenses/implants.yaml`). Lenses 1
(general orthodontics), 2 (aligners) and 3 (brackets) and the lens framework were reviewed and re-checked before
(decisions Д-148…Д-210 in `packages/dental-case/docs/decisions.md`); review what lens 4 adds or changes - two new
readers of dental-ct tables (`_ct_implant_sites`, `_ct_sinus_canal`), dental-seg's saddles in the reading of the
edentulous block, the widened pattern of a listed value (`LISTED` in findings.py and the schema's value pattern), the
contract rows - and whatever of the framework it relies on.

Read first: `/home/claude/dental_os/CLAUDE.md`, `packages/dental-case/docs/brief/patient-avatar-prompt-v1.0.md`
(the user's brief, in Ukrainian: section 6 - the lenses, the implantology and the augmentation paragraphs; sections 4,
5.2, 5.3, 5.5, 5.6, 5.7, 10; rules 4, 6, 9), `packages/dental-case/docs/phase5.md` (sections 1-3 and 8, then section 11:
lens 4 as built), `packages/dental-case/docs/lenses/implants.md` (the lens's one-page specification), the new decisions
Д-211…Д-213 at the end of `packages/dental-case/docs/decisions.md`, requirements PLT-LENS-06 and PLT-FIND-01 in
`packages/dental-case/docs/requirements.csv`, hazard PLT-H13 in `docs/hazards.csv`, and `docs/STATUS.md` (its lens 4
paragraph and the requests ЗК-32…ЗК-34).

The code: `packages/dental-case/src/dentalcase/findings.py` (`_ct_implant_sites`, `_ct_sinus_canal`, `_fdi`,
`CT_SITE_TO`, `CT_ROOT_TO`, `LISTED`, the saddles in the dental-seg edentulous reading, and what these use:
`_ct_verdicts`, `_ct_marks`, `_ct_absent`, `_below_resolution`, `_f`, `_refused`, `listed`, `value_ok`), `findings.yaml`
(the contract rows of lens 4, and the rows of earlier lenses it adds I-* to), `schemas/case.schema.json` (0.11.0: the
lens entry, the structure names, the value pattern), `vocab.py`, `build.py` (`EARLIER_SCHEMAS`), `lenses/__init__.py`
(`LENS_IDS`; the gates `_answer` applies - declarations, jaws, withheld numbers and quadrants, numbering, the
`not_in_v1` source), `lenses/implants.yaml`, `glossary.yaml` (the lens 4 terms). Tests:
`packages/dental-case/tests/test_findings.py` and `tests/test_lenses.py` (the lens 4 tests, and earlier tests changed
with it), `tests/test_build.py`, `apps/patient-viewer/tests/test_in_browser.py`
(`test_the_implant_lens_shows_the_inputs_of_an_implant_site_in_glossary_words_and_proposes_nothing`). The breakage
script `packages/dental-case/scripts/breakages_phase5.py` (its lens 4 entries, and the earlier entries it changed): each
entry breaks one line and names the tests that must catch it.

The module outputs it reads are the modules' own: dental-ct (`packages/dental-ct/src/dentalct/analysis/structures.py`
`implant_sites` and `sinus_and_canal` and what they call, `pipeline.py` where the tables are laid out, limited and
blocked, `status.py`, `findings.py` `collect_flags` and its verdicts; fixtures in
`packages/dental-case/tests/data/modules/dental-ct/`), dental-seg (`packages/dental-seg/src/dentalseg/document.py` - the
edentulous block and its `saddles` -, `packages/dental-seg/src/dentalseg/schemas/dental-seg-2.0.schema.json`, its
example as copied in `packages/dental-case/tests/data/modules/dental-seg/`). Check the platform's reading of them against
what those modules actually write - every key, mark, suspicion, verdict state, result value and unit, and every case
where a module writes no entry.

## What to look for (not a closed list)

1. Faithfulness to the brief: the lens gives the inputs as the modules give them; it proposes no implant axis,
   diameter or length, places, chooses and judges nothing; no threshold, margin, classification or norm of its own
   (the brief: «Запаси й вердикти — лише після затвердження порогів»; augmentation: «Класифікації й пороги — [PARAM] з
   джерелом; без них лінза дає лише виміри»); what the lens does not assess named plainly (bone density - CBCT gives no
   Hounsfield units); its draft list holds only what section 3 of phase5.md allows; every question a finding or «не
   оцінено» with a reason from the closed list; a missing value never read as normal or absent (H06), no illusion of
   completeness (H13) - e.g. a missing tooth with no site, a level not measured, a root the module does not relate.
2. Faithfulness to the modules: every value, state, null reason, suspicion and verdict as the module wrote it; nothing
   dropped in silence; nothing renamed misleadingly; a value only where the module's own status says it gave one; each
   quantity's contract row (values, flagged values, sources) true to the module's file; a point's coordinates never a
   value; dental-ct's rule 3.6 (numbers it withholds) and its blocked outputs honoured wherever a number is shown; a
   lower site's distance to the canal and an upper site's distance to the sinus floor never swapped.
3. The gates and counting: values held back counted, never shown or listed by id; every source waiting for its study's
   declarations; a jaw a study does not cover said; one lens's failure leaving the others shown.
4. The earlier lenses: every finding they read exactly as before (values, marks, codes, order) unless a decision says
   why; every earlier test changed with lens 4 changed for a reason, not loosened.
5. The page: every word from the glossary in both languages; nothing shown that the lens holds back.
6. Tests: does each claim in the docs have a test that would fail if the claim broke? Would each breakage entry be
   caught by the tests it names (read them; reason it through)? Missing tests, tests that pass vacuously.
7. Documents: every sentence of phase5.md section 11, Д-211…Д-213, PLT-LENS-06, the implant line of PLT-FIND-01 and
   PLT-H13, and implants.md true of the code.
8. Privacy (CLAUDE.md rule 4; brief section 10): no date, card number, raw filename or patient identifier in code, tests,
   docs; nothing of a face.
9. Anything else that is wrong.

## How to work

- Read-only: do not modify, create or delete any file under /home/claude/dental_os, and do not run git commands
  that change anything (no commit, stash, checkout, reset, add). Write only your report.
- The machine is busy (two cores; breakage runs may be running): do not run the full test suites, the browser tests or
  the breakage script. You may run short checks: Python snippets with `/home/claude/dental_os/.venv/bin/python` (read
  files, build findings from a fixture with `from dentalcase import findings as FD; FD.extract(module, kind, doc)`, a
  lens with `from dentalcase import lenses`), and at most a few targeted unit tests, e.g.
  `cd /home/claude/dental_os/packages/dental-case && DENTAL_CASE_PHASE2_CACHE=/tmp/p5cache /home/claude/dental_os/.venv/bin/python -m pytest tests/test_findings.py -q -p no:cacheprovider --basetemp=/tmp/review5e_pt -k "implant or sinus or saddle"`
  (or `tests/test_lenses.py -k implant`); remove /tmp/review5e_pt afterwards. Do not change /tmp/p5cache or anything
  under /tmp/p4scratch except your report, and do not touch /tmp/try_bk_root, /tmp/bk7A or /tmp/bk7B.
- A check you did not run is "not run", never "passed"; show the commands you ran and their output in the report.
- Never invent a clinical threshold, norm, dataset fact or licence term.

## Your report

Write it to /tmp/p4scratch/review5e.md: findings numbered R5E-01, R5E-02, … - each with its severity (critical: a value
shown that must not be, a wrong value, a patient-safety or privacy defect; major: a claim that does not hold, a
missing reason or gate, a test that does not hold what it claims; minor: wording, a gap of little consequence), the file
and line, what is wrong, a concrete failure scenario (input → wrong output), and what would fix it. Then a section
"Checked and found sound" (short), and the commands you ran with their outputs. End your final message with the
number of findings by severity.
