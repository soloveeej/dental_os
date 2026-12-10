You are an independent reviewer of one piece of work in the private monorepo at /home/claude/dental_os (a dental
"digital patient" platform; package `packages/dental-case`, page `apps/patient-viewer`). You did not write it. Your job
is to find what is wrong, missing or claimed without being true - not to praise it. Write your report in English.

## What to review

Phase 5, lens 6: the endodontic and restorative lens ("endodontics and restorative dentistry: the diagnostic inputs of
a tooth's treatment"; id `endodontics`). It is uncommitted work in the working tree on top of commit 35bc1ca
(`git -C /home/claude/dental_os diff` and the untracked files `packages/dental-case/docs/lenses/endodontics.md`,
`packages/dental-case/src/dentalcase/lenses/endodontics.yaml`, `packages/dental-case/tests/data/modules/dental-ct/pulp/`).
Lenses 1-5 and the lens framework were reviewed and re-checked before (decisions Д-148…Д-234 in
`packages/dental-case/docs/decisions.md`); review what lens 6 adds or changes - the new reader of dental-ct's endodontic
values (`_ct_endo` and what it reads: a tooth's `root_filling`, `pulp`, `periapical`, its `apex`), their definitions
(`CT_ENDO_MEANING`), the contract rows, the borrowed-plane list (`FRAME_FREE`, now with the pulp), the new fixtures made
by dental-ct's own commands, the lens file - and whatever of the framework it relies on.

Read first: `/home/claude/dental_os/CLAUDE.md`, `packages/dental-case/docs/brief/patient-avatar-prompt-v1.0.md`
(the user's brief, in Ukrainian: section 6 - the lenses, the «Терапевтична стоматологія» and «Ендодонтія» paragraphs;
sections 4, 5.2, 5.3, 5.5, 5.6, 5.7, 10; rules 4, 6, 7, 9), `packages/dental-case/docs/phase5.md` (sections 1-3 and 8,
then section 13: lens 6 as built), `packages/dental-case/docs/lenses/endodontics.md` (the lens's one-page specification),
the new decisions Д-235…Д-238 at the end of `packages/dental-case/docs/decisions.md`, requirements PLT-LENS-08 and
PLT-FIND-01 in `packages/dental-case/docs/requirements.csv`, hazards PLT-H05, PLT-H06, PLT-H13 and PLT-H15 in
`packages/dental-case/docs/hazards.csv`, and `packages/dental-case/docs/STATUS.md` (its lens 6 paragraph and request ЗК-40).

The code: `packages/dental-case/src/dentalcase/findings.py` (`_ct_endo`, `CT_ENDO_MEANING`, `CT_ROOT_CANAL_FILLING`,
`CT_CBCT_POINTS` and their use in `_ct`; what they use: `_ct_marks`, `_f`, `_refused`, `_value`, `listed`, `value_ok`),
`findings.yaml` (the contract rows of lens 6 - `tooth:apex`, `root_filling*`, `pulp*`, `periapical:relative_drop` - and the
rows of earlier lenses it adds E-1, E-2 or E-6 to), `schemas/case.schema.json` (0.13.0), `vocab.py`, `build.py`
(`EARLIER_SCHEMAS`), `lenses/__init__.py` (`LENS_IDS`; `FRAME_FREE` and the reasoning in its comment; the gates `_answer`
applies - declarations, jaws, withheld and marked numbers, the borrowed plane, the `not_in_v1` source - and `_inventory`),
`lenses/endodontics.yaml`, `glossary.yaml` (the lens 6 terms), `scripts/make_module_fixtures.py` (`ct_pulp`) with the
fixtures it made (`tests/data/modules/dental-ct/pulp/`, `tests/data/modules/fixtures.json`). Tests:
`packages/dental-case/tests/test_findings.py` and `tests/test_lenses.py` (the lens 6 tests, and earlier tests changed
with it - e.g. the jaw tests now naming the endodontic lens), `tests/test_build.py`,
`apps/patient-viewer/tests/test_in_browser.py`
(`test_the_endodontic_lens_shows_the_inputs_of_a_tooths_treatment_in_glossary_words_and_diagnoses_nothing`). The
breakage script `packages/dental-case/scripts/breakages_phase5.py` (its lens 6 section at the end of `M`, and the earlier
entries it changed): each entry breaks one line and names the tests that must catch it.

The module outputs it reads are the modules' own: dental-ct (`packages/dental-ct/src/dentalct/analysis/findings.py` -
`root_filling`, `pulp_info`, `periapical_lucency`, `collect_flags` -, `pipeline.py` where they are written per tooth and
where clinical mode marks them not assessed, `status.py`, `teeth.py` (the apex, the CEJ, the axis), `frame.py`, its
parameters and their states, its label schemas v1/v2, `synthetic.py` (`PhantomConfig.pulp_labels`), its `cli.py`
(`cmd_phantom`), its docs and contract; fixtures in `packages/dental-case/tests/data/modules/dental-ct/`), and dental-seg
(`packages/dental-seg/src/dentalseg/document.py` - a tooth's `restoration`, the `objects` -, its schema and example as
copied in `packages/dental-case/tests/data/modules/dental-seg/`). Check the platform's reading of them against what those
modules actually write - every key, kind, mark, reason, verdict, flag and unit, what each number is (the definitions the
platform attaches as `basis=`/`sign=` codes must be what dental-ct's code computes), and every case where a module
writes no entry.

## What to look for (not a closed list)

1. Faithfulness to the brief: «Виявлення карієсу жоден модуль не робить: лінза показує «не оцінено», а не здогад»;
   «Довжина кореня з КПКТ — не робоча довжина»; «Ознаки біля верхівки кореня в dental-ct — лише режим research». The
   lens diagnoses nothing (no caries, lesion, periapical disease, pulp state, "treated"/"untreated" verdict), proposes no
   treatment, has no threshold or norm of its own; its draft list holds only what section 3 of phase5.md allows; every
   question a finding or «не оцінено» with a reason from the closed list; a missing entry never read as normal or absent
   (H06: no root filling entry is not «not treated», no periapical entry is not «no lesion»), no illusion of completeness
   (H13); dental-ct's experimental signs shown only from a research-mode result and marked experimental (H05).
2. Faithfulness to the modules: every value, kind, null reason and mark as dental-ct wrote it; nothing dropped in
   silence; nothing renamed misleadingly; the contract's listed kinds of a root filling exactly those its code writes; a
   value only where the module's own status says it gave one; the grey values never read; a point's coordinates never
   a value; dental-ct's rule 3.6 (numbers it withholds or marks) honoured wherever a number is shown.
3. The borrowed plane (Д-232, Д-236): is the pulp truly dental-ct's segmentation's alone - does `pulp_info` use the
   apex, the axis, the CEJ or the jaw's frame, and is each of those frame-free? Do a root filling (its root part split at
   the CEJ) and the sign near the apex (whether a tooth is looked at: its crown tip against the plane) truly rest on the
   plane? A value wrongly in or out of `FRAME_FREE` is a defect either way (shown where it must wait, or held without
   reason).
4. The gates and counting: values held back counted, never shown or listed by id; every source waiting for its study's
   declarations; a jaw a study does not cover said; one lens's failure leaving the others shown.
5. The earlier lenses: every finding they read exactly as before (values, marks, codes, order) unless a decision says
   why; every earlier test changed with lens 6 changed for a reason, not loosened. The brief's rule 7: no module's code
   changed.
6. The fixtures: made by dental-ct's own commands as `make_module_fixtures.py` says (the phantom's record written as its
   `phantom` command writes it), nothing hand-edited; `fixtures.json` true of them.
7. The page: every word from the glossary in both languages; nothing shown that the lens holds back.
8. Tests: does each claim in the docs have a test that would fail if the claim broke? Would each breakage entry be
   caught by the tests it names, for its own reason (read them; reason it through)? Missing tests, tests that pass
   vacuously.
9. Documents: every sentence of phase5.md section 13, Д-235…Д-238, PLT-LENS-08, the lens 6 part of PLT-FIND-01 and of
   the hazards, the STATUS paragraph and endodontics.md true of the code.
10. Privacy (CLAUDE.md rule 4; brief section 10): no date, card number, raw filename or patient identifier in code,
    tests, docs or fixtures; nothing of a face.
11. Anything else that is wrong.

## How to work

- Read-only: do not modify, create or delete any file under /home/claude/dental_os, and do not run git commands that
  change anything (no commit, stash, checkout, reset, add). Write only your report.
- The machine is busy (two cores; breakage trials are running in copies under /tmp): do not run the full test suites,
  the browser tests or the breakage script. You may run short checks: Python snippets with
  `/home/claude/dental_os/.venv/bin/python` (read files, build findings from a fixture with
  `from dentalcase import findings as FD; FD.extract(module, kind, doc)`, a lens with `from dentalcase import lenses`),
  and at most a few targeted unit tests, e.g.
  `cd /home/claude/dental_os/packages/dental-case && DENTAL_CASE_PHASE2_CACHE=/tmp/p5cache /home/claude/dental_os/.venv/bin/python -m pytest tests/test_findings.py -q -p no:cacheprovider --basetemp=/tmp/review6_pt -o tmp_path_retention_policy=failed -k "endodontic or root_canal or pulp or apex"`
  (or `tests/test_lenses.py -k endodontic`); remove /tmp/review6_pt afterwards. Do not change /tmp/p5cache or anything
  under /tmp/p4scratch except your report, and do not touch /tmp/rc6 or the trial copies under /tmp (`/tmp/try6_*`).
- A check you did not run is "not run", never "passed"; show the commands you ran and their output in the report.
- Never invent a clinical threshold, norm, dataset fact or licence term.

## Your report

Write it to /tmp/p4scratch/review_R6.md: findings numbered R6-01, R6-02, … - each with its severity (critical: a value
shown that must not be, a wrong value, a patient-safety or privacy defect; major: a claim that does not hold, a missing
reason or gate, a test that does not hold what it claims; minor: wording, a gap of little consequence), the file and
line, what is wrong, a concrete failure scenario (input → wrong output), and what would fix it. Then a section "Checked
and found sound" (short), and the commands you ran with their outputs. End your final message with the number of
findings by severity.
