You are an independent reviewer. You did not write this code and have not seen it being written. Your job is a
**re-check of the fixes** made after an earlier independent review of "phase 4" (the 3D face scan) of a medical
research software platform. Be adversarial and concrete: a finding counts only with a reproduction (a script or a
command and its output). A check you did not run is "not run", never "passed".

## Where things are

- The code under review is a **copy** of the repository at the commit of the fixes: `/tmp/recheck4` (made with
  `git archive`; it is not a git repository). The commit before the fixes is in `/tmp/recheck4_before` (also a copy).
  `diff -ru /tmp/recheck4_before /tmp/recheck4` shows exactly what the fixes changed.
- **Never touch `/home/claude/dental_os`** (the author's working tree): do not edit, create, or delete anything
  there, do not run git commands there, do not run tests there. Do not commit or push anything anywhere. Write your
  own scripts and outputs only under `/tmp/recheck4_scratch` (create it). You may edit files inside `/tmp/recheck4`
  only to try a deliberate breakage, and must restore them (or re-extract the copy) afterwards.
- Run Python and tests with the author's virtual environment but the copy's code:

      cd /tmp/recheck4
      export PYTHONPATH=/tmp/recheck4/packages/dental-case/src:/tmp/recheck4/packages/dental-face/src
      export DENTAL_CASE_PHASE2_CACHE=/tmp/recheck4_cache        # made scans, cases and heads; reuse it
      /home/claude/dental_os/.venv/bin/python -m pytest packages/dental-face/tests -q -p no:cacheprovider
      /home/claude/dental_os/.venv/bin/python -m pytest packages/dental-case/tests/test_faces.py -q -p no:cacheprovider

  First check that the copy's code is what runs: `python -c "import dentalcase, dentalface; print(dentalcase.__file__,
  dentalface.__file__)"` must print paths under `/tmp/recheck4`. The command `dentalface` is
  `/home/claude/dental_os/.venv/bin/dentalface` (it inherits `PYTHONPATH`). The machine has 2 cores and other jobs
  are running: prefer targeted runs (`-k`, one test file) over whole suites; the whole dental-case suite takes about
  50 minutes, `tests/test_faces.py` about 4. Never use `sleep` longer than 100 seconds in one command. Pytest's
  temporary folders can grow by gigabytes: delete your own (`/tmp/pytest-of-root/pytest-<n>` of runs you started and
  that have finished) when the disk gets low, and nothing else under `/tmp` that you did not create.
- No network is needed. There are no patient data anywhere here, and none may be used: synthetic data only.

## What to read first

1. `/tmp/recheck4/CLAUDE.md` and `/tmp/recheck4/docs/architecture.md` (the repository's rules; rule 4 privacy and
   rule 6 "never invent clinical thresholds" matter most).
2. `/tmp/recheck4/packages/dental-case/docs/phase4.md` - the design of the phase; **section 10** lists the seventeen
   findings (R4-01…R4-17) of the first review and the decision that answers each; section 4 is the rules as they
   now stand.
3. `/tmp/recheck4/packages/dental-case/docs/decisions.md` - decisions Д-88…Д-125 (the last section, "2026-12-02 —
   phase 4: the first run of the breakages, the independent review and its fixes", is what you are checking).
4. `/tmp/recheck4/packages/dental-case/docs/brief/patient-avatar-prompt-v1.0.md` (in Ukrainian) - the user's brief;
   sections 4.3, 4.4, 5.3-5.8, 8, 10 and 13 govern this phase. Its rule 4: an invented threshold, norm, clinical
   definition, dataset fact, licence term or citation is a critical error, worse than "not known".
5. `/tmp/recheck4/packages/dental-face/README.md` (the new package), `/tmp/recheck4/packages/dental-case/docs/STATUS.md`,
   `docs/requirements.csv` (rows PLT-FACE-01, PLT-FACE-02, PLT-SEC-03, PLT-ID-01, PLT-REG-01) and `docs/hazards.csv`
   (PLT-H01, H02, H03, H10) in the same folder.

The code of the phase: `packages/dental-face/src/dentalface/` (all of it; `deid.py` is new), in
`packages/dental-case/src/dentalcase/`: `faces.py`, `adapters.py` (the dental-face part), `frames.py` and
`registration.py` (cycles), `review.py`, `confirmations.py`, `capabilities.py` (`_face_limits`, contradictions),
`scene.py`, `page.py`, `build.py`, `views.py`, `vocab.py`, `params.yaml`, `glossary.yaml`,
`schemas/case.schema.json`; the viewer `apps/patient-viewer/web/viewer.js`; the guard
`scripts/guard_private_files.py`; tests in `packages/dental-face/tests`, `packages/dental-case/tests/test_faces.py`,
`test_frames.py`, `test_registration.py`, `tests/phantom_faces.py`, `apps/patient-viewer/tests`, and the repository
tests `tests/test_anchor_contract.py`, `tests/test_guard_private_files.py`, `tests/test_face_surfaces.py`,
`tests/test_case_contracts.py`; the deliberate breakages `packages/dental-case/scripts/breakages_phase4.py`
(`python3 -I packages/dental-case/scripts/breakages_phase4.py . --check` only checks its texts; a real run of one
entry: `... breakages_phase4.py . "<words of its name>"` inside the copy with the environment above plus
`UV_PROJECT_ENVIRONMENT=/home/claude/dental_os/.venv UV_NO_SYNC=1`).

## What to do

A. **For each of R4-01…R4-17, try to make the original defect happen again** against the new code, with your own
   script or command - not by reading a test and believing it. Use the heads in the cache
   (`/tmp/recheck4_cache/faces/<name>/…`, made by `packages/dental-case/tests/phantom_faces.py`) and the helpers of
   the tests where that saves time, and make your own inputs where a finding needs one (e.g. a head exported in
   centimetres with a declared calibration; marks ten times too large; a result under another pseudonym; a
   registration file edited by hand; two results of one surface with different states; a result without its
   surface; a failed attempt beside a good registration; a second registration that opens a cycle). Say for each:
   fixed / not fixed / partly, with the evidence.
B. **Look for what the fixes broke or left open.** The new and changed logic is where defects are likeliest:
   - `dentalface/deid.py` and the `import --ids` path: the shared ID table, the anchor date, locks, the private
     table, what is written where; can a patient's name, a date, a path or a case name end up in anything the
     import writes beside the tables, in its stdout/stderr, or in the case document? Can a refused import leave
     rows or files behind? Does a second import of the same file, the same case under another spelling, a file
     inside the output folder, a table that is a symlink, behave as the contract in `docs/architecture.md` says?
   - the four scale states (`faces.scale_states`) and what each allows: can any path make a face scan's frame
     millimetres, or its link geometric, without what decisions Д-112 and Д-113 require? Try combinations of
     declarations, registrations, clinician decisions (`review.decide`), stale decisions, contradictions.
   - the identity rule: can any face pair read "consistent", any face edge "geometric", any way at all?
   - cycles (`frames.Graph.cycles`, `registration.cycles`, the "not weighed" rule): can a cycle through an
     approximate edge still lower a scan's own geometric edge, or can a truly open cycle of geometric edges now
     escape being weighed? Is every simple loop found once, measured on the loop?
   - the adapter's consistency rules for `face_registration.v1` (`_face_contradicts_itself`): can a file that
     dental-face itself writes be refused (false positive - run dental-face on unusual but legitimate inputs)? Can
     a self-contradicting file still pass?
   - the region's size check, the contradictions (`face_state`, laterality sources), the queue
     (`confirmations._face_items`), `review.asked`/`basis`/`weighed_registrations`, the scene, the page and the
     viewer's words for a registration that did not hold and for each scale state.
   - the guard's pinned surfaces: can a face surface file get past `scripts/guard_private_files.py`?
C. **Documents against code.** Find statements in `decisions.md` (Д-112…Д-125), `phase4.md`, `requirements.csv`,
   `hazards.csv`, the READMEs and `docs/architecture.md` that the code does not do, numbers that are not measured
   (measure a few yourself: the residuals, scales and shares quoted in `phase4.md` section 9 and in dental-face's
   README), and anything said to be tested that no test holds.
D. **Rule 4 and rule 6.** Is there any number acting as a clinical threshold, bound or norm that has a value in
   shipped code or parameters without a source? (`params.yaml` must hold ten face parameters, all `pending`, no
   value. Constants inside code that act as acceptance bounds count too - list them and say what each is.)
   Check the one literature citation that the fixes touched (decision Д-88/Д-125) only for internal consistency.
E. **Tests and breakages.** Find controls no test holds: pick at least fifteen entries of
   `scripts/breakages_phase4.py` across its sections (prefer the ones added after the review, at the end of the
   list) and actually run them; then invent at least ten breakages of your own in the new code (for example in
   `deid.py`, `scale_states`, `_face_contradicts_itself`, `cycles`, `weighed_registrations`, the viewer's caption)
   and see whether the tests catch them. A breakage not caught is a finding.
F. **Privacy.** Grep what the tests and commands write (case documents, pages, logs, stdout) for anything that is
   an identifier, a date outside the synthetic years, a path of the machine, or a name.

## What to return

A report in English, as your final message (it is read by the author, not by the user):

1. A table of R4-01…R4-17: fixed / not fixed / partly - with one line of evidence each (the script under
   `/tmp/recheck4_scratch` and what it printed).
2. New findings, most severe first. For each: an id (RC4-01…), severity (critical / major / minor / nit), what is
   wrong, why it matters, the exact reproduction (script path, command, output), and where in the code. Do not
   propose large redesigns; say what rule is broken.
3. What you checked and found in order (briefly), and what you did **not** check or could not run.
4. The breakages you ran: name → caught / not caught (with the test output's last line).

Do not soften: if something is wrong, say so plainly; if you could not find a defect in an area, say what you tried.
