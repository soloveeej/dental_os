You are an independent checker of fixes in the private monorepo at /home/claude/dental_os (a dental "digital patient"
platform; package `packages/dental-case`, page `apps/patient-viewer`). You did not write the work or its fixes. Your
job is to find what is still wrong, what the latest fixes broke, and what is claimed without being true - not to
praise it. Write your report in English.

## What to check

Phase 5, lens 3: the bracket lens ("the inputs of a fixed appliance"), uncommitted work in the working tree on top of
commit 33e7646 (`git -C /home/claude/dental_os diff` and the untracked files `packages/dental-case/docs/lenses/brackets.md`,
`packages/dental-case/src/dentalcase/lenses/brackets.yaml`). It has had two independent checks:

1. A review - `/tmp/p4scratch/review5c.md` (R5C-01…R5C-14) - whose fixes are decisions Д-199…Д-203.
2. A re-check of those fixes - `/tmp/p4scratch/recheck5c.md` (R5C status, and new findings RC5C-01…RC5C-09) - whose
   fixes are decisions Д-204…Д-207 at the end of `packages/dental-case/docs/decisions.md`. The re-check also noted
   that lens 2's breakage run had two entries not caught; Д-207 says new tests now hold them.

Check:
1. For each RC5C finding (and R5C-12, which the re-check found only partly fixed): is it fixed - fully, partly or not?
   Does a test now hold it (one that would fail if the fix were undone)? Is each breakage entry of the new section
   "the re-check of lens 3's fixes" in `packages/dental-case/scripts/breakages_phase5.py` caught by the tests it names
   (read the entry, the code and the test; reason it through; apply a few to a copy and run - see below)?
2. The two lens 2 entries «lens: a planner file's teeth by numbers its study's analysis withholds» and «lens spec: the
   planner's envelope without the scan's link»: are they now caught by the tests they name, and for the right reason?
3. What the latest fixes introduced: new defects, regressions in lenses 1 and 2, behaviour changed beyond what the
   decisions say, a claim in the documents that does not hold of the code.

The main changes since the re-check:
- `findings.py`: `_f(..., numeric=...)` and its use in `_ct_f`, `_ct_pairs` and the planner file's values (a dental-ct
  value with a unit is a finite number or `value_not_taken`); `_below_resolution` and the suspicion's placement in
  `_ct_pairs`; the eruption verdicts of a third molar (`measured_against=<n>`); `_ct_transverse` (a width left out of a
  given jaw and a difference of both given jaws said `no_entry`); the `_ct_pairs` docstring.
- `lenses/__init__.py`: `RESTS_ON` and `_named_teeth`; `JAW_KINDS` with `cbct_planner_scan_frame`; `_uncovered_ct_jaws`
  (a planner file's jaws by its study's analyses; `no_result` `jaws=not_assessed` with none); `aligners.yaml` A-3, A-4
  `jaws: true`.
- `findings.yaml`: `flagged: []` on the Winter class and Pell and Gregory depth rows; row texts.
- Tests: `tests/test_findings.py` (the point's codes, the transverse gaps, a category or truth value where a number
  belongs, the suspicion's level, the third molar's second molar), `tests/test_lenses.py` (the coordinate check, the
  fov test with A-3/A-4 and a planner without its analysis, the transverse gaps on the fused phantom, the eruption
  classes in the draft list, the second molar held back, the two lens 2 tests), `apps/patient-viewer/tests/test_in_browser.py`
  (the bracket lens test's coordinate regex).
- Documents: `docs/decisions.md` (Д-204…Д-207, the corrected intro of Д-199…Д-203), `docs/phase5.md` (opening and
  section 10), `docs/lenses/brackets.md`, `aligners.md`, `orthodontics.md`, `docs/requirements.csv` (PLT-LENS-02,
  -03, -04, -05), `docs/hazards.csv` (PLT-H13), `docs/STATUS.md`, `src/dentalcase/glossary.yaml`
  (`lens_q_bone_torque_expansion`).

Read first: `/home/claude/dental_os/CLAUDE.md`, both reports above, the decisions Д-196…Д-207,
`packages/dental-case/docs/brief/patient-avatar-prompt-v1.0.md` (the user's brief, in Ukrainian: section 6 - the
lenses; sections 4, 5.2, 5.3, 5.5; rules 4, 6, 9), `packages/dental-case/docs/phase5.md` (sections 1-3, 8, 10).

The module outputs are the modules' own: dental-ct (`packages/dental-ct/src/dentalct/analysis/` - `findings.py`
`collect_flags` and `inventory`, `structures.py` `eruption_status`, `transverse`, `tad_sites`, `status.py` `distance`,
`teeth.py`, `bone.py`, `pipeline.py`), dental-seg (`packages/dental-seg/src/dentalseg/document.py`, its schema),
fixtures in `packages/dental-case/tests/data/modules/`. Check every claim about what a module writes or flags against
its code.

## How to work

- Read-only: do not modify, create or delete any file under /home/claude/dental_os, and do not run git commands that
  change anything (no commit, stash, checkout, reset, add). Write only your report.
- The machine is busy (two cores; test runs may be going): do not run the full test suites, the browser tests or the
  breakage script. You may run short checks: Python snippets with `/home/claude/dental_os/.venv/bin/python` (read
  files; build findings from a fixture with `from dentalcase import findings as FD; FD.extract(module, kind, doc)`; a
  lens with `from dentalcase import lenses`; a synthetic case with
  `from dentalcase import synthetic; synthetic.make_case(tmp_dir, modalities, write=False)`), and a few targeted unit
  tests, e.g.
  `cd /home/claude/dental_os/packages/dental-case && DENTAL_CASE_PHASE2_CACHE=/tmp/p5cache /home/claude/dental_os/.venv/bin/python -m pytest tests/test_findings.py -q -p no:cacheprovider --basetemp=/tmp/check5d_pt`
  (or `tests/test_lenses.py -k "<words>"`); remove /tmp/check5d_pt and any folder you made afterwards. Do not change
  /tmp/p5cache. To test whether a breakage is caught, apply its replacement to a copy of the package (e.g. under
  /tmp/check5d_copy: copy `packages/dental-case`, `packages/dental-face` and `apps/patient-viewer`; run with
  `PYTHONPATH=<copy>/packages/dental-case/src:<copy>/packages/dental-face/src` from `<copy>/packages/dental-case`) -
  never in the working tree - and remove the copy afterwards. Run a control (no breakage) first.
- A check you did not run is "not run", never "passed"; show the commands you ran and their outputs in the report.
- Never invent a clinical threshold, norm, dataset fact or licence term.

## Your report

Write it to /tmp/p4scratch/check5d.md: first a table of RC5C-01…RC5C-09 (and R5C-12) - fixed / partly / not, with a
line of evidence each, and the two lens 2 entries - caught / not; then new findings numbered RC5D-01, RC5D-02, … -
each with its severity (critical: a value shown that must not be, a wrong value, a patient-safety or privacy defect;
major: a claim that does not hold, a missing reason or gate, a test that does not hold what it claims, a breakage not
caught; minor: wording, a gap of little consequence), the file and line, what is wrong, a concrete failure scenario
(input → wrong output), and what would fix it. Then a section "Checked and found sound" (short), and the commands you
ran with their outputs. End your final message with the counts: RC5C fixed/partly/not, the two lens 2 entries, and new
findings by severity.
