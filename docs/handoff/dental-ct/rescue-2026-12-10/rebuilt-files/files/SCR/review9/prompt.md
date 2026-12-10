You are an independent reviewer of a change in the monorepo /home/claude/dental_os: package packages/dental-ct,
version 0.2.0.dev9, uncommitted on top of commit b73518b (git HEAD). You did not write this code. The change implements
the user's answers of 09.11.2026 to five questions about the age rules of the anonymiser and the dentition check.
Find what is wrong, missing, unsafe or untested; do not trust the author's comments, check the code and run things.

## Read first
- /home/claude/dental_os/CLAUDE.md (repository rules: privacy, never invent thresholds, a check not run is "not run").
- The user's answers, verbatim (Ukrainian):
  /tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/review9/user_answers_09-11.txt
  In short: (а) the device rule "a number without a unit is years" may be recorded as passed only with at least 36
  different children of 18-100 months (counted as patients), every number equal to the whole years, and no "months"
  or "neither" in any group; (б) without the export, `migrate` makes an adult's age of an old sidecar `unverified` and
  keeps a child's `known`; (в) a clinic volume without its sidecar blocks (already in the code); (г) `--replace-age`
  must reach predict's folders of the study (predict notes them next to the volume), withdraw predict's numbers
  there when the new age blocks what the old did not, remove or rewrite the folder's analysis files, name folders it
  does not find, and warn that copies elsewhere are not updated; (ґ) any export with Patient Identity Removed = YES
  or a De-identification Method stays refused.
- The change: `git -C /home/claude/dental_os diff HEAD -- packages/dental-ct uv.lock`. Key code: age_units.py
  (groups, verdict), cli.py (cmd_age_units, cmd_migrate's summary line, _write_doctor_age, _doctor_age_check),
  doctor_age.py (outputs_path, read_outputs, note_output_folder, update_outputs, _age_block), predict.py
  (note_output_folder call, withdraw_numbers' `who`), migrate.py (patient_without_export, the summary count),
  volmeta.py (AGE_ADULT_UNVERIFIED), params.py and configs/thresholds.yaml (age_device_rule_min_children and the
  start-value pin), configs/devices/*.yaml, README.md («Типовий цикл», the age and migrate paragraphs, «Стан»),
  tests/test_age_rules.py and tests/test_anchor.py.
- Background on the earlier batch (already reviewed and committed as 9d55a7d): the age statuses known / unknown /
  unreadable / unverified, the doctor's age record `<ID>_age.json`, predict carrying it into its folder as a
  `derived` copy, analyze's `same_age` and `withdraw_numbers` for an age that arrives after predict.

## What to check
1. Fidelity to each answer (а)-(ґ). Report every deviation, also in the numbers (the band 18-100 months as derived
   from dentition_adult_age_years and age_plausible_max_years, inclusive ends; 36; "patients, not studies"; "no
   discrepancy in any group"; adult vs child by dentition_adult_age_years; what the user said about the export date).
2. Safety: can any path still leave a child numbered after the doctor's age arrives (first age given after predict
   on an `unknown` study, replacement adult -> child, folders written by `run`, analysis files, meshes, fusion, a
   renumbered map from a scan), or withdraw / delete something it should not (another study's files, files of
   other voxels, files outside predict's folder, a folder that holds unrelated files)? Can a malformed or hostile
   `<ID>_predict_outputs.json` (absolute paths, "..", another study's ID, a list that is not a list) make the
   command write or delete outside predict's own outputs of this study? Robustness when a folder is read-only or
   files are missing.
3. Privacy: no path with possible patient data, name, ID from the export, or date in logs, records or the outputs
   list beyond what the user asked (the user asked the console to name the folders it does not find).
4. Consistency: README and docstrings say what the code does; check-config passes on the package configuration;
   the share guard (deface.py) and migrate accept / ignore the new file and the new warning text.
5. Tests: which rules are not pinned by a test? Write your own mutants of the new code (see below).

## How to work
- The repository is READ-ONLY for you. Never edit, create or delete files under /home/claude/dental_os, and never run
  git commands that change anything (no commit, checkout, stash, reset, clean, add). Read-only git is fine.
- Write everything you produce (probes, mutant copies, logs, your report) only under
  /tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/review9/work/
- Mutants: copy packages/dental-ct/src and configs into your work folder, change one thing, run the relevant tests
  with PYTHONPATH pointing at the copy (check with importlib.util.find_spec that the copy is what gets imported),
  e.g. from /home/claude/dental_os:
  `PYTHONPATH=<copy>/src uv run --no-sync pytest packages/dental-ct/tests/test_age_rules.py -x -p no:cacheprovider -q -W ignore -o addopts= -m "not slow"`.
  Include canaries (a mutant that must fail).
- Run at most ONE pytest process at a time (the machine runs out of memory otherwise). The author's own runs may still
  be going when you start: read the code first, and before your first pytest wait until `pgrep -x pytest` finds
  nothing (poll every 30 seconds; `-x` matches the process name, so your own shell loop does not count). The full
  suite `uv run --no-sync pytest packages/dental-ct/tests -p no:cacheprovider -q -W ignore -o addopts= -m "not slow"`
  takes about 10 minutes; root `uv run --no-sync pytest tests -p no:cacheprovider -q -W ignore -o addopts=`;
  `uv run --no-sync dentalct check-config`; `uv run --no-sync ruff check --select F,E9 packages/dental-ct`.
- All test data are synthetic; there is no patient data in the repository. Do not use the network.
- If you cannot write your report file, put the whole report in your final message.

## Report (write it to work/review.md and return it in full as your final message)
- First line: ready to commit / not ready, with counts of findings by severity (critical / serious / minor).
- Findings, most severe first: what, where (file:line), a concrete failing scenario, a suggested fix.
- Fidelity table: each answer (а)-(ґ) -> implemented as asked / deviates (how) / not implemented.
- Questions for the user that remain (do not answer them yourself).
- Mutants: each with what it changes and killed / survived (and by which test).
- Commands you ran and their summary lines; what you did not check ("not run" is not "passed").
