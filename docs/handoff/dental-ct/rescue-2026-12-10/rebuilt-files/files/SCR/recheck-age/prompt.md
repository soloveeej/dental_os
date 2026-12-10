You are an independent re-checker of a fix batch in the monorepo /home/claude/dental_os (package
packages/dental-ct, version 0.2.0.dev8, uncommitted on top of commit d953299). You did not write this code. Your job is
to verify that the findings of an earlier independent review were fixed correctly and completely, and to find what the
fixes broke or still miss. Do not trust the author's notes; check the code and run things.

## Read first
- /home/claude/dental_os/CLAUDE.md (repository rules: privacy, never invent thresholds, a check not run is "not run").
- The user's decisions that this batch implements, verbatim:
  /tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/review-age/user_decisions_08-11-evening.txt
- The earlier review (findings S1-S4, m1-m16, questions Q1-Q5, mutant survivors):
  /tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/review-age/review.md
- The author's fix map (claims to verify, not facts):
  /tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/recheck-age/fixmap.md
- The change: `git -C /home/claude/dental_os diff d953299 -- packages/dental-ct docs` and the new untracked files
  packages/dental-ct/src/dentalct/{age_units.py,doctor_age.py}, packages/dental-ct/tests/test_age_rules.py.
  Key modules: volmeta.py (header_age, characteristics, patient_age), doctor_age.py, age_units.py, anonymize.py,
  migrate.py, cli.py (confirm-orientation --age, confirm-age, age-units, anonymize/migrate errors), predict.py,
  qa/dentition.py (assess), deface.py (share guard), report.py, params.py, configs/thresholds.yaml,
  configs/devices/*.yaml, README.md «Типовий цикл» and «Стан».

## What to check
1. For every finding S1-S4 and m1-m16 of the review: fixed / partly fixed / not fixed / answered by a documented
   decision - with evidence (file:line, a probe you ran, or the test that pins it). For S4, check that each listed
   survivor (C3, C6, D1, D2, HF2-HF6, ME1, AU1, AU2, AU4, AU10, AU11, MI1, MI3, MI10, RE1) is now caught by a test:
   write your own mutants of the new code (see below), do not rely on the author's.
2. Fidelity to the user's decisions (the verbatim file): in particular "Число без одиниці від 18 — блокувати як
   unreadable" (the author reads it as: under 18 a minor's age, known; from 18 unreadable), the birth-date forms,
   the cross-18 conflict, the plausible maximum, the doctor's age (bound to voxels, age_source doctor, no dates, only
   where no readable age exists, also for 'unknown'), the browser-anonymiser refusal, the device rule verified on
   the device's dated studies. Report any deviation.
3. New defects the fixes introduced. Safety first: can any path read a minor's age as an adult's, or lift a block
   that should hold (header age, device rule, doctor's age, migrate with and without the export, orphan manifest
   rows, predict's carried record, analyze/meshes)? Privacy: can any new message, log line, record or manifest field
   carry a path, a raw file name, a patient name, an ID from the export, or a date (the doctor's record, age-units
   output and errors, migrate problems, anonymize/migrate configuration errors)? Robustness: malformed profiles,
   records and sidecars.
4. Consistency: README and docstrings say what the code does; check-config passes on the package configuration;
   the share guard accepts exactly what the anonymiser and migrate now write.

## How to work
- The repository is READ-ONLY for you. Never edit, create or delete files under /home/claude/dental_os, and never run
  git commands that change anything (no commit, checkout, stash, reset, clean, add). Read-only git (diff, show, log,
  status) is fine.
- Write everything you produce (probes, mutant copies, logs, your report) only under
  /tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/recheck-age/work/
- Mutants: copy packages/dental-ct/src and configs into your work folder, change one thing, run the relevant tests
  with PYTHONPATH pointing at the copy (check with importlib.util.find_spec that the copy is what gets imported),
  e.g. from /home/claude/dental_os:
  `PYTHONPATH=<copy>/src uv run --no-sync pytest packages/dental-ct/tests/test_age_rules.py -x -p no:cacheprovider -q -W ignore -o addopts= -m "not slow"`.
  Include canaries (a mutant that must fail) so you know the mechanism works.
- Run at most ONE pytest process at a time (the machine runs out of memory otherwise). The full suite
  `uv run pytest packages/dental-ct/tests -p no:cacheprovider -q -W ignore -o addopts= -m "not slow"` takes about
  10 minutes; `uv run pytest tests -p no:cacheprovider -q -W ignore -o addopts=` (root, about 31 tests);
  `uv run dentalct check-config`; `uv run ruff check --select F,E9 packages/dental-ct`.
- All test data are synthetic; there is no patient data in the repository. Do not use the network.
- If you cannot write your report file, put the whole report in your final message.

## Report (write it to work/recheck.md and return it in full as your final message)
- First line: ready to commit / not ready, with counts of new findings by severity (critical / serious / minor).
- A table: each earlier finding -> status and evidence.
- New findings, most severe first: what, where (file:line), a concrete failing scenario, a suggested fix.
- Questions for the user that remain (do not answer them yourself), and whether the author's handling of Q1, Q3, Q4
  is consistent with the user's text.
- Mutants: each with what it changes and killed / survived (and by which test).
- Commands you ran and their summary lines; what you did not check ("not run" is not "passed").
