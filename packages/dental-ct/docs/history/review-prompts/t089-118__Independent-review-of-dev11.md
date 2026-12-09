subagent_type: general-purpose
description: Independent review of dev11
run_in_background: True

You are an independent reviewer of a change in the monorepo /home/claude/dental_os (package packages/dental-ct,
version 0.2.0.dev11, uncommitted on top of the remote main). You did not write this code. Your job is to find what is
wrong, missing or unsafe, and to say what is right only where you checked it. Do not trust the author's notes or
docstrings; check the code and run things.

## Read first
- /home/claude/dental_os/CLAUDE.md (repository rules: privacy - no names, IDs, dates or raw paths in code, logs,
  records or docs; never invent clinical thresholds, norms or facts; a check not run is "not run", never "passed").
- The user's answers of 12.11.2026 that this change implements, verbatim (Ukrainian):
  /tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/review11/user_answers_12-11.txt
  They answer four questions the author asked after 0.2.0.dev10; the questions are at the end of the paragraph
  «Відповіді від 11.11.2026» in packages/dental-ct/README.md («Питання до вас (нові)»).
- The change: `git -C /home/claude/dental_os diff HEAD` (packages/dental-ct, plus uv.lock and the root README.md row
  for the version) and the NEW untracked test file packages/dental-ct/tests/test_age_rules_12_11.py (read it from
  disk). Key places: age_units.py (check_export and its line of studies with a unit, _in_unit, _counted, verdict,
  record, _incomplete, record_problems, OLD_RECORD_SCHEMAS, age_needs_birth_date, effective_sidecar, profile_errors),
  volmeta.py (characteristics with age_without_birth_date, AGE_NEEDS_BIRTH_DATE), anonymize.py and migrate.py (where
  the profile flag is passed), doctor_age.py (DECISION_FIELDS, OTHER_FIELDS, _decision_part, source_state), cli.py
  (cmd_age_units, the messages of effective_sidecar's callers), predict.py, configs/devices/*.yaml (the new key and
  comments), README.md (the paragraphs «Тека predict знає свій том», «Перевірка правила апарата», «Вік без дати
  народження» and «Відповіді від 12.11.2026»; the line REVIEW11 is a placeholder for your outcome).
- Earlier context, if you need it: the README's «Стан» section; packages/dental-ct/tests/test_age_rules.py and
  test_age_rules_11_11.py.

## What to check
1. Fidelity to the user's text, answer by answer:
   - Answer 1: studies whose PatientAge has a unit are a separate line in age-units that can stop the rule and never
     help pass a minimum. Check the semantics the author chose: the number held in its own unit (whole days, weeks,
     months, years; a fraction of a year as months) against the age at the study and at the export (the export date
     is the day age-units runs, a decision of 11.11); "at the export" or "neither" stops the rule in the verdict, the
     record (schema v2) and record_problems (check-config and every run); an old v1 record no longer passes; a device
     with no unitless numbers gets the line but no verdict or record. Is any of this unfaithful, too strict or too
     lax? Could a convention of the device (how it counts months or weeks) make "neither" fire wrongly, and is that
     the safe side the user wants?
   - Answer 1, the separate paragraph ("Окремо ..."): the user ADVISED a device-profile flag for when export_check.py
     shows "at the export date". The author implemented it now (patient_age.without_birth_date: read | unreadable,
     both profiles set to read). Judge: is implementing it now consistent with the user's text, or should it have
     waited / gone back to the user? Check the author's design choices: matched by manufacturer and model whatever
     the software version (stricter than the other profile matches); any runtime value but "read" reads as unreadable
     (check-config refuses other values, and refuses an explicit null); a minor's PatientAge without a birth date
     also becomes unreadable (the doctor's age may then lift it - is that a safety regression compared with keeping a
     minor's age, which nothing lifts?); the flag acts in the anonymiser, in migrate's re-reading of an export, and in
     every run through effective_sidecar (also for ages read before the flag was set); a birth date that does not read
     counts as no birth date.
   - Answer 2: compare exactly what predict, analyze and meshes take from the sidecar for decisions, nothing more,
     and add the device strings; a test must hold the compared list against the fields they really read. Check
     DECISION_FIELDS = (study_id, patient, device) against the code paths yourself - including rarer ones (run,
     analyze with --scan / renumbering and fusion, the report, meshes with an edited map, phantoms, the doctor's age,
     confirm-orientation) - and whether "patient" as a whole block compares more than is read (sex?). Is the
     recording test sound: which kinds of reads would it miss (items(), keys(), iteration, `in`, a copy made before
     the read, nested blocks, reads in a path the test does not run)? The test also scans the package's modules for
     the other fields' names; is that scan sound? Is comparing the raw device strings (not the normalised ones
     match_profile uses) right?
   - Answers 3 and 4 ("keep as is"): check nothing in this change altered that behaviour.
2. Safety first. Can any path now leave a child's study numbered that the rules should block (a with-unit study at
   the export date that does not stop the rule; the flag not applying where it should - verify strings, empty
   strings, another profile for the same device, a defaced copy, migrate's per-folder judging; the order of the flag
   and the device rule in effective_sidecar), or refuse / block where it must not (the comparison refusing on a field
   no decision reads; effective_sidecar now loading profiles for every header age)? Is every caller of
   effective_sidecar's new "why" clause consistent (predict, analyze, meshes, confirm-age / confirm-orientation
   --age, migrate)?
3. Privacy: new console lines, the record v2, manifest warnings, README - any name, ID, UID, date, raw path or age
   of a patient beyond counts?
4. Consistency: README and docstrings say what the code does; check-config passes on the package configuration; the
   device profiles' comments; the age-units help text; messages that tests assert.
5. Tests: do the new tests prove what they claim (would they fail if the feature were broken)? Write your own
   mutants of the new code (see below) and report survivors.

## How to work
- The repository is READ-ONLY for you. Never edit, create or delete files under /home/claude/dental_os, and never run
  git commands that change anything (no commit, checkout, stash, reset, clean, add). Read-only git is fine. Do not run
  `uv sync` or `uv lock` (they change the environment and the lock file); use `uv run --no-sync`.
- Write everything you produce (probes, mutant copies, logs, your report) only under
  /tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/review11/work/
- Mutants: copy the package (src, configs, tests and tools - a test reads tools/) into your work folder, change one
  thing, run the relevant tests with PYTHONPATH pointing at the copy's src. `dentalct` is a namespace package: check
  that the changed module is the copy's with importlib.util.find_spec('dentalct.<module>').origin, and when you
  mutate configs make sure the configuration read is the copy's. Include canaries (mutants that must fail).
- Run at most ONE pytest process at a time, and before each pytest wait until `pgrep -x pytest` finds nothing (poll
  every 20 seconds): the author runs mutants too, one pytest at a time, waiting the same way. The full suite
  `uv run --no-sync pytest packages/dental-ct/tests -p no:cacheprovider -q -W ignore -o addopts= -m "not slow" -p no:logging`
  takes about 13 minutes (run it from /home/claude/dental_os); single files are faster
  (tests/test_age_rules_12_11.py about 60 s). Also: `uv run --no-sync dentalct check-config`;
  `uv run --no-sync ruff check --select F,E9 packages/dental-ct`.
- All test data are synthetic; there is no patient data in the repository. Do not use the network.
- If you cannot write your report file, put the whole report in your final message.

## Report (write it to work/review.md and return it in full as your final message)
- First line: ready to commit / not ready, with counts of findings by severity (critical / serious / minor).
- Findings, most severe first, numbered (S1, S2, ... for serious and critical; m1, m2, ... for minor): what, where
  (file:line), a concrete failing scenario (a probe you ran, with its output), a suggested fix.
- Your view on the author's choices listed in point 1 that were not the user's explicit words, and which of them
  should go back to the user as questions (do not answer them yourself).
- Mutants: each with what it changes and killed / survived (and by which test).
- Commands you ran and their summary lines; what you did not check ("not run" is not "passed").
