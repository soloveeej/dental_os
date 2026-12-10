You are an independent reviewer of a change in the monorepo /home/claude/dental_os: package packages/dental-ct,
version 0.2.0.dev10, uncommitted on top of commit ba93012 (git HEAD). You did not write this code. The change implements
the user's answers of 11.11.2026 to seven questions about the age rules of the anonymiser, `migrate` and predict's
output folders. Find what is wrong, missing, unsafe or untested; do not trust the author's comments, check the code
and run things.

## Read first
- /home/claude/dental_os/CLAUDE.md (repository rules: privacy, never invent thresholds, a check not run is "not run").
- The user's answers, verbatim (Ukrainian):
  /tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/review10/user_answers_11-11.txt
  In short:
  1. the record of the device rule's check ("a number without a unit is years") is written by `age-units --write`
     itself: device strings, patients per group (adults, children 18-100 months, other children), discrepancies per
     group, group bounds and the minimum with the configuration's hash, dental-ct version, hash of the list of checked
     series (no UIDs, no dates); the profile names the file and its sha256; `check-config` and every run check that
     the device strings match the profile, children >= the current `age_device_rule_min_children`, zero
     discrepancies, the bounds match the current ones - so a larger minimum or other bounds end an old "passed";
  2. the sidecar records which version wrote or rewrote it; `migrate` revisits v3 sidecars without that mark like v2
     (an adult's age without the export becomes `unverified`; with the export, the age is read again);
  3. `migrate` withdraws predict's numbers in the study's folders where the age now blocks, like the doctor's age in
     dev9; `--dry-run` shows what would be withdrawn; an edited map as in 7;
  4. predict records in its folder the volume's relative path and hash; `analyze` and `meshes`: volume found but its
     sidecar or the doctor's record differ from the folder's copies -> refuse with the advice "the same age again or
     predict here again"; volume not found -> work with the copies and say it could not verify;
  5. keep both configurations when an age reaches predict's folder: a block of either holds;
  6. `age-units` counts studies with a birthday between the study date and the export date (the export date is the
     day of the run), requires a number of them (the user proposed 10 as a protective parameter, "рішення ваше"), all
     with the age matching the study date;
  7. a map edited after predict: withdraw numbers from predict's own files (the tooth list in segmentation.json, the
     colour table unless another study's numbered map shares it, meshes, analysis files), leave the edited map
     untouched and name it in the console.
- The change: `git -C /home/claude/dental_os diff HEAD -- packages/dental-ct uv.lock` plus the NEW untracked test file
  packages/dental-ct/tests/test_age_rules_11_11.py (git diff does not show it: read it from disk).
  Key code: age_units.py (record_problems, unitless_years, profile_errors, verdict, record, record_name, check_export
  and its birthday group, export_day), volmeta.py (WRITTEN_BY, written_by, marked, sidecar), migrate.py (the unmarked
  v3 path, written_by on rewrite, blocks_numbering, _withdraw), doctor_age.py (update_outputs with age_status / age /
  age_source / folders / dry_run and keep_map; SOURCE_SCHEMA, source_path, note_source, _plain, source_state),
  predict.py (withdraw_numbers' keep_map and texts, note_source call), cli.py (cmd_age_units --write, cmd_migrate's
  summary, _check_source, _analyze's edited-map branch and the moved mkdir, cmd_meshes), deface.py (the share guard and
  the version mark), params.py and configs/thresholds.yaml (age_device_rule_min_birthday_studies, the start-value
  pin), qa/orientation.py (load_profiles' `_dir`), configs/devices/*.yaml, README.md («Типовий цикл», the age,
  doctor's-age and device-rule paragraphs, «Відповіді від 11.11.2026»; the text "REVIEW10" is a placeholder for your
  review's outcome), tests/test_age_rules.py, tests/test_age_rules_11_11.py, tests/test_dentition.py,
  tests/test_v0_fixes.py.
- Background (already reviewed and committed): the age statuses known / unknown / unreadable / unverified, the
  doctor's age record `<ID>_age.json`, predict's list of its folders next to the volume (`<ID>_predict_outputs.json`),
  `withdraw_numbers` for a block that arrives after predict, the doctor's age reaching predict's folders (dev9).
- Choices the author made that you should judge (not take as given): the export date is the day `age-units` runs;
  the birthday studies are counted only among studies whose PatientAge is a number without a unit; `result: passed`
  is still required in the profile beside the record; the thresholds' sha256 inside the record is informational
  (the bounds and counts are judged, not the hash); the share guard refuses an unmarked sidecar; folders from the
  list that lie outside the folders given to `migrate` lose their numbers but their sidecar copies are not
  rewritten; answer 7 is applied in `analyze` too; `migrate` also withdraws where a minor's age is read again from
  the export (beyond unverified / unreadable); the source record is written for clinic studies only.

## What to check
1. Fidelity to each answer 1-7. Report every deviation, also in the numbers (the band, 36, 10, "patients, not
   studies", "zero discrepancies in every group", "the bounds match the current ones", what the record holds and
   must not hold).
2. Safety: can any path still leave a child's study numbered (a folder `migrate` does not reach, an unmarked sidecar
   that slips through, a record that passes when it should not - edited, copied from another device, written under
   other bounds, a symlink, a path outside the profiles' folder, counts that are not numbers), or withdraw / delete
   something it should not (another study's files, an edited map, files outside predict's folder)? Can a malformed or
   hostile `<ID>_predict_source.json` (absolute path, "..", another study's ID, another volume) bypass the refusal,
   make the commands read or write outside what they should, or crash them with a trace that names a path? Can the
   refusal in analyze / meshes be wrong (refusing a folder that agrees with its volume, e.g. after `migrate` rewrote
   both, or after `confirm-age` reached the folder)?
3. Privacy: nothing with possible patient data, names, IDs from the export, UIDs or dates in the record, the console,
   the source record or the outputs, beyond what the user asked.
4. Consistency: README and docstrings say what the code does; check-config passes on the package configuration;
   the device profiles in configs/devices still pass; the share guard and migrate accept / ignore the new files.
5. Tests: which rules are not pinned by a test? Write your own mutants of the new code (see below).

## How to work
- The repository is READ-ONLY for you. Never edit, create or delete files under /home/claude/dental_os, and never run
  git commands that change anything (no commit, checkout, stash, reset, clean, add). Read-only git is fine.
- Write everything you produce (probes, mutant copies, logs, your report) only under
  /tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/review10/work/
- Mutants: copy packages/dental-ct/src and configs into your work folder, change one thing, run the relevant tests
  with PYTHONPATH pointing at the copy (check with importlib.util.find_spec that the copy is what gets imported),
  e.g. from /home/claude/dental_os:
  `PYTHONPATH=<copy>/src uv run --no-sync pytest packages/dental-ct/tests/test_age_rules_11_11.py -x -p no:cacheprovider -q -W ignore -o addopts= -m "not slow"`.
  Note: the tests find the package's configs relative to the source (check how CONFIGS / config_dir resolve) - make
  sure a mutant of the configs is the one read. Include canaries (a mutant that must fail).
- Run at most ONE pytest process at a time (the machine runs out of memory otherwise). Before each pytest wait until
  `pgrep -x pytest` finds nothing (poll every 30 seconds; `-x` matches the process name, so your own shell loop does
  not count). The full suite `uv run --no-sync pytest packages/dental-ct/tests -p no:cacheprovider -q -W ignore -o addopts= -m "not slow" -p no:logging`
  takes about 11 minutes; root `uv run --no-sync pytest tests -p no:cacheprovider -q -W ignore -o addopts=`;
  `uv run --no-sync dentalct check-config`; `uv run --no-sync ruff check --select F,E9 packages/dental-ct`.
- All test data are synthetic; there is no patient data in the repository. Do not use the network.
- If you cannot write your report file, put the whole report in your final message.

## Report (write it to work/review.md and return it in full as your final message)
- First line: ready to commit / not ready, with counts of findings by severity (critical / serious / minor).
- Findings, most severe first, numbered (C1, S1, m1, ...): what, where (file:line), a concrete failing scenario, a
  suggested fix.
- Fidelity table: each answer 1-7 -> implemented as asked / deviates (how) / not implemented; and your view on each
  of the author's choices listed above.
- Questions for the user that remain (do not answer them yourself).
- Mutants: each with what it changes and killed / survived (and by which test).
- Commands you ran and their summary lines; what you did not check ("not run" is not "passed").
