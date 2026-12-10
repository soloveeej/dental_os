You are an independent reviewer. You did not write this code and have not seen it being written. Your job is the
**independent review of "phase 5"** (the finding record and the lenses: a lens framework and its first lens, general
orthodontics with an inventory of teeth across modalities) of a medical research software platform, before it is
committed. Be adversarial and concrete: a finding counts only with a reproduction (a script or a command and its
output). A check you did not run is "not run", never "passed". Do not soften: a gap that would let a clinician read a
missing value as normal, a research value as a fact, or a value the module hid as shown, is a major finding.

## Where things are

- The code under review is a **copy** of the author's working tree: `/tmp/review5` (made with `git archive` of the
  last commit plus the uncommitted changes; it is not a git repository). The last commit before phase 5 is in
  `/tmp/review5_before` (also a copy). `diff -ru /tmp/review5_before /tmp/review5` shows exactly what phase 5 changed
  (ignore `__pycache__`).
- **Never touch `/home/claude/dental_os`** (the author's working tree): do not edit, create, or delete anything
  there, do not run git commands there, do not run tests there. Do not commit or push anything anywhere. Write your
  own scripts and outputs only under `/tmp/review5_scratch` (create it). You may edit files inside `/tmp/review5`
  only to try a deliberate breakage, and must restore them afterwards (check with the diff above).
- Run Python and tests with the author's virtual environment but the copy's code:

      cd /tmp/review5
      export PYTHONPATH=/tmp/review5/packages/dental-case/src:/tmp/review5/packages/dental-face/src
      export DENTAL_CASE_PHASE2_CACHE=/tmp/review5_cache        # made scans and cases; reuse it, never delete it
      /home/claude/dental_os/.venv/bin/python -m pytest packages/dental-case/tests/test_findings.py packages/dental-case/tests/test_lenses.py -q -p no:cacheprovider

  First check that the copy's code is what runs: `/home/claude/dental_os/.venv/bin/python -c "import dentalcase;
  print(dentalcase.__file__)"` must print a path under `/tmp/review5`. The command `dentalcase` is
  `/home/claude/dental_os/.venv/bin/dentalcase` (it inherits `PYTHONPATH`).
- The machine has 2 cores, about 8 GB of memory, and long jobs of the author are running: **never run a whole test
  suite**. Run targeted tests: `test_findings.py` and `test_lenses.py` (about a minute), `test_serve.py -k lens`
  (about a minute), `test_build.py`, `test_vocab_schema.py`; the viewer's two browser lens tests
  (`apps/patient-viewer/tests/test_in_browser.py -k lens`, five to ten minutes; they need the system Python's
  Playwright, already set up through the test itself) at most twice. Always pass `--basetemp=/tmp/review5_pt` (and
  delete it when you are done). Never use `sleep` longer than 100 seconds in one command. Delete nothing under `/tmp`
  that you did not create.
- No network is needed. There are no patient data anywhere here, and none may be used: synthetic data only.

## What to read first

1. `/tmp/review5/CLAUDE.md` and `/tmp/review5/docs/architecture.md` (the repository's rules; rule 4 privacy and
   rule 6 "never invent clinical thresholds" matter most).
2. `/tmp/review5/packages/dental-case/docs/brief/patient-avatar-prompt-v1.0.md` (in Ukrainian) - the user's brief;
   sections 4.4, 4.5, 5.1, 5.2, 5.5, 5.6, 5.7, 5.8 and **6 (the lenses)** govern this phase. Its rule 4: an invented
   threshold, norm, clinical definition, dataset fact, licence term or citation is a critical error, worse than
   "not known".
3. `/tmp/review5/packages/dental-case/docs/phase5.md` - the design (sections 0-7) and **section 8, as built**.
4. `/tmp/review5/packages/dental-case/docs/lenses/orthodontics.md` - the one-page specification of lens 1.
5. `/tmp/review5_scratch_in/decisions_phase5_draft.md` - the decisions of the phase as drafted (they go into
   `docs/decisions.md` with the commit); `docs/decisions.md` for the earlier ones (Д-1…Д-139), `docs/STATUS.md`,
   `docs/requirements.csv` (rows PLT-FIND-01, PLT-LENS-01, PLT-LENS-02, PLT-LENS-03, PLT-INV-01) and
   `docs/hazards.csv` (PLT-H17; H04, H05, H06, H13, H14, H15 are in `docs/hazards-inherited.csv` or `hazards.csv`).

The code of the phase, in `packages/dental-case/src/dentalcase/`: `findings.py` and `findings.yaml` (new),
`lenses/__init__.py` and `lenses/orthodontics.yaml` (new), `adapters.py` (`Read.findings`, `_read`), `build.py`
(findings into the case document), `case.py` (`_finding_problems`), `review.py` (the new decision kind `lens_entry`),
`serve.py` (`GET /api/lenses`, the evidence of a lens entry), `cli.py` (`dentalcase lens`), `vocab.py`,
`schemas/case.schema.json` (0.8.0: `findings`), `glossary.yaml` (0.7.0 draft: the `proposed` lens terms); the viewer
`apps/patient-viewer/web/viewer.js` (`findingText`, `lensDay`, `byResult`, `renderLens`, `applyLensLayers`,
`subjectText`, `renderDecisions`) and `index.html`; tests `packages/dental-case/tests/test_findings.py`,
`test_lenses.py`, `test_serve.py` (the lens tests), `test_build.py`, `apps/patient-viewer/tests/test_in_browser.py`
(the two lens tests) and `browser_check.py`; the deliberate breakages `packages/dental-case/scripts/breakages_phase5.py`
(`python3 -I packages/dental-case/scripts/breakages_phase5.py . --check` checks its texts only; a real run of one
entry inside the copy: `UV_PROJECT_ENVIRONMENT=/home/claude/dental_os/.venv UV_NO_SYNC=1
PYTEST_ADDOPTS=--basetemp=/tmp/review5_pt python3 -I packages/dental-case/scripts/breakages_phase5.py . "<words of
its name>"` with the environment above). The modules' own code and schemas are in `/tmp/review5/packages/dental-ct`,
`dental-ceph`, `dental-seg`, `dental-photo`, `dental-tmj-mri`; the copies of their schemas the platform holds are in
`packages/dental-case/src/dentalcase/module_schemas/`; their fixtures in `packages/dental-case/tests/data/modules/`.

## What to look for

1. **The brief's rules for lenses** (section 6), one by one: a lens creates no measurement around the modules; its
   three parts; what may enter a draft problem list (only module verdicts enabled by approved thresholds, deviations
   from norms the user verified, the user's own entries) and «немає затверджених правил» otherwise; no rule of its own;
   the words; no treatment recommendation; a specification before code; a lens only reads the case document and its
   error changes neither the model nor the other lenses.
2. **The finding record** (brief 5.5) as built: each field, where it lives, whether the page shows what 5.5 requires
   (source, display status, mode, validation, the mark «не валідовано — не для клінічних рішень», the day, the
   review); null values and their reasons; uncertainty never renamed into a probability.
3. **The extractors against the modules' real contracts.** For each module, read its schema and, where the meaning of a
   field is not plain, its own code: is any value taken that the module itself says is not to be shown (a hidden,
   undetermined, not assessable, not implemented, research-only or unreviewed value presented as a plain value)? Is a
   module status misread? Is a value the module gives for a question of lens 1 missed, or one it does not give said
   as given? Are verdict states carried verbatim? Is any side (left/right of a joint, laterality of a photo
   parameter) changed?
4. **Hazards**: a missing value read as normal (H06); an illusion of completeness (H13); a research, unreviewed or not
   validated value shown as a fact (H05); automation bias (H14); one study's mandible position shown as the bite
   (H15); a side swapped (H02); old data shown as current (H04); a lens's own problem rule (PLT-H17).
5. **Privacy** (repository rule 4): can any free text, date, identifier or file name reach a finding, the lens view,
   the CLI's output or the page? Try it with a modified module fixture.
6. **The review layer and the server**: the decision kind `lens_entry` (subject validation, its basis, `stale`,
   revocation, the note's screening, roles, the evidence that must be shown first, a question whose results left);
   `GET /api/lenses` (roles, what it records), `GET /api/evidence` refusing it.
7. **The page**: every word from the glossary in both languages; no text of the case becomes markup; the evidence
   before a decision; the lens's layers; the decisions tab for a lens entry.
8. **Tests and breakages**: does each control have a test that fails when the control is broken? Find controls
   without a breakage in `breakages_phase5.py`, and try at least five breakages of your own on controls you judge
   important (restore the files after each).
9. **The documents' truth**: every claim in `phase5.md` section 8, `orthodontics.md`, the requirement and hazard rows
   above and the decision draft that a reader could check - check it.

## What to deliver

Write `/tmp/review5_scratch/REPORT.md`: numbered findings **R5-01, R5-02, …**, each with a severity (critical: a
patient could be harmed or data leaked; major: a rule of the brief or the repository broken, or a control without a
test; minor: anything else worth fixing), what is wrong, where (file and line), the reproduction (the command and its
output, shortened), and the fix you suggest. Then a list of what you checked and found sound, with the commands you
ran, and a list of what you did not run. Reply with a short summary: the number of findings by severity and their
one-line titles. Do not fix anything in the copy yourself.
