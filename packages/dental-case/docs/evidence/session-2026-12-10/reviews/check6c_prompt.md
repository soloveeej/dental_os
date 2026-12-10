You are an independent checker of one piece of work in the private monorepo at /home/claude/dental_os (a dental
"digital patient" platform; package `packages/dental-case`, page `apps/patient-viewer`). You did not write it, review it
or re-check it before. Your job is to find what is wrong, missing or claimed without being true - not to praise it.
Write your report in English.

## What to check

Phase 5, lens 6: the endodontic and restorative lens (id `endodontics`), uncommitted in the working tree on top of
commit 35bc1ca (`git -C /home/claude/dental_os diff`, plus the untracked `packages/dental-case/docs/lenses/endodontics.md`,
`packages/dental-case/src/dentalcase/lenses/endodontics.yaml` and `packages/dental-case/tests/data/modules/dental-ct/pulp/`).
It was reviewed (`/tmp/p4scratch/review_R6.md`: R6-01…R6-13) and its fixes re-checked (`/tmp/p4scratch/recheck_RC6.md`:
the verdicts and new findings RC6-01…RC6-05). The fixes of the re-check are decisions Д-249…Д-252 (and Д-242, Д-235,
Д-238 amended) at the end of `packages/dental-case/docs/decisions.md`, described in `packages/dental-case/docs/phase5.md`,
section 13 (its last item: the re-check).

This is the third check. Your two tasks:

1. For each of RC6-01…RC6-05, and for the residues the re-check left on R6-02 and R6-05: is it fixed - in the code, its
   contract, its docs - and is the fix held by a test that would fail if the fix were undone, and (for a change of
   code) by an entry of `packages/dental-case/scripts/breakages_phase5.py` (its section "the re-check of lens 6's fixes",
   and the earlier entries brought to the new texts) whose named tests would catch it for its own reason? Say "fixed",
   "partly fixed" (what is left) or "not fixed".
2. What the re-check's fixes broke or got wrong, anywhere they reach. In particular:
   - `findings.py` `value_ok` (the forms of a value asked before dental-ct's units), `_form_rows`, `truth_only`,
     `none_only`, and the contract's `truth: true` (41 rows) and `none: true` (17 rows) in `findings.yaml`: is every
     marked row truly written in that form alone by the extractor, for every module and kind, and every unit and value
     the extractor writes still taken? Is any row of one form left unmarked, or any absence row whose finding can carry a
     unit? Does the contract's header say what the code does?
   - `_ct_endo`: the filter-not-applied note on the sign near the apex (`below_plane_skip_mm=not_applied`, with the
     tooth's reasons) against what dental-ct's `analysis/pipeline.py`, `teeth.py` and `frame.py` write for a jaw with no
     plane, a borrowed plane and its own plane; the crown kind's mark; the canal end's note. Is each said where the
     page shows it (`apps/patient-viewer/web/viewer.js`: a shown finding's codes; a reason row's codes - and how the
     lens gathers the reasons of a question's findings into rows: `lenses/__init__.py`)? Could a note be read as said of
     findings it is not of?
   - Д-249's choice (a sign from a jaw with no plane shown, said so; a borrowed jaw's held, Д-242): consistent with each
     other, with H15 and with dental-ct's code? Is the reasoning recorded true?
   - the tests the fixes added or changed (`packages/dental-case/tests/test_findings.py`, `tests/test_lenses.py`,
     `apps/patient-viewer/tests/test_in_browser.py`): do they hold what they claim, or pass vacuously?
   - the breakage entries of the re-check's section and the six earlier entries brought to new texts: each found once,
     each caught by the tests it names for its own reason (reason it through; do not run the script).
   - every sentence of phase5.md section 13, Д-235, Д-238, Д-242, Д-249…Д-252, `docs/lenses/endodontics.md`,
     PLT-LENS-08 and PLT-FIND-01 (`docs/requirements.csv`), PLT-H05, PLT-H13 and PLT-H15 (`docs/hazards.csv`), the
     lens 6 paragraph of `docs/STATUS.md` and the glossary's lens 6 meanings (`src/dentalcase/glossary.yaml`): true of the
     code?

Read first: `/home/claude/dental_os/CLAUDE.md`; the user's brief `packages/dental-case/docs/brief/patient-avatar-prompt-v1.0.md`
(in Ukrainian: section 6, the «Ендодонтія» and «Терапевтична стоматологія» paragraphs; sections 4, 5.5, 5.7, 10; rules 4,
6, 7, 9); `packages/dental-case/docs/phase5.md` sections 1-3, 8 and 13; the review's and the re-check's reports. The
module outputs are the modules' own: dental-ct `packages/dental-ct/src/dentalct/` and its `configs/thresholds.yaml`,
dental-seg `packages/dental-seg/src/dentalseg/document.py`; fixtures in `packages/dental-case/tests/data/modules/`.

## How to work

- Read-only: do not modify, create or delete any file under /home/claude/dental_os, and do not run git commands that
  change anything. Write only your report.
- The machine is busy (two cores; breakage trials run in copies under /tmp/try6_* - do not touch them): do not run the
  full test suites, the browser tests or the breakage script. You may run short checks: Python snippets with
  `/home/claude/dental_os/.venv/bin/python` (read files, `from dentalcase import findings as FD; FD.extract(module, kind,
  doc)`, `from dentalcase import lenses`), and a few targeted unit tests, e.g.
  `cd /home/claude/dental_os/packages/dental-case && DENTAL_CASE_PHASE2_CACHE=/tmp/p5cache /home/claude/dental_os/.venv/bin/python -m pytest tests/test_findings.py -q -p no:cacheprovider --basetemp=/tmp/check6c_pt -o tmp_path_retention_policy=failed -k "endodontic or root_canal or pulp or apex or listed or sign"`
  (or `tests/test_lenses.py -k "endodontic or no_plane"`); remove /tmp/check6c_pt afterwards. Do not change /tmp/p5cache
  or anything under /tmp/p4scratch except your report, and do not touch /tmp/rc6.
- A check you did not run is "not run", never "passed"; show the commands you ran and their outputs in the report.
- Never invent a clinical threshold, norm, dataset fact or licence term.

## Your report

Write it to /tmp/p4scratch/check3_RC6C.md: first the verdicts; then new findings numbered RC6C-01, RC6C-02, … - each
with its severity (critical: a value shown that must not be, a wrong value, a patient-safety or privacy defect; major: a
claim that does not hold, a missing reason or gate, a test that does not hold what it claims; minor: wording, a gap of
little consequence), the file and line, what is wrong, a concrete failure scenario (input → wrong output), and what
would fix it. Then a short section "Checked and found sound", and the commands you ran with their outputs. End your
final message with the verdicts' counts and the number of new findings by severity.
