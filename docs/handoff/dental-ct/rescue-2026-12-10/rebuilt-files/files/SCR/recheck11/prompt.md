You are an independent re-checker of a fix batch in the monorepo /home/claude/dental_os (package packages/dental-ct,
version 0.2.0.dev11, uncommitted on top of the remote main). You did not write this code. Your job is to verify that the
findings of an earlier independent review were fixed correctly and completely, and to find what the fixes broke or
still miss. Do not trust the author's notes; check the code and run things.

## Read first
- /home/claude/dental_os/CLAUDE.md (repository rules: privacy, never invent thresholds, a check not run is "not run").
- The user's answers of 12.11.2026 that this batch implements, verbatim (Ukrainian):
  /tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/review11/user_answers_12-11.txt
  (they answer the four questions at the end of «Відповіді від 11.11.2026» in packages/dental-ct/README.md).
- The earlier review (findings S1, S2, m1-m11, five questions, 12 mutant survivors, probes):
  /tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/review11/work/review.md
  and its probes in /tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/review11/work/probes/
  (they ran on a copy of the code before the fixes, work/base; a probe that now behaves differently is expected where a
  finding was fixed - read them as scenarios).
- The change: `git -C /home/claude/dental_os diff HEAD` (packages/dental-ct, uv.lock, the root README.md row) plus the
  NEW untracked test file packages/dental-ct/tests/test_age_rules_12_11.py (read it from disk). Key places:
  age_units.py (age_needs_birth_date, effective_sidecar, profile_errors, check_export and its line of studies with a
  unit per manufacturer and model, verdict, record, _incomplete, record_problems), volmeta.py (characteristics with
  age_without_birth_date, AGE_NEEDS_BIRTH_DATE), anonymize.py, migrate.py, doctor_age.py (DECISION_FIELDS - now
  field -> keys -, OTHER_FIELDS, OTHER_KEYS, _decision_part, source_state), cli.py (cmd_age_units, effective_sidecar's
  callers), predict.py, configs/devices/*.yaml, README.md (the paragraphs «Тека predict знає свій том», «Перевірка
  правила апарата», «Вік без дати народження», «Відповіді від 12.11.2026» with the review paragraph and the new
  questions; the lines MUT11B and RECHECK11 are placeholders for the author's mutants and your outcome).

## The author's fixes, as claims to verify (not facts)
- S1: under the flag a PatientAge without a birth date under the adult age stays a minor's age (in characteristics
  and in effective_sidecar); only ages from the adult age on become unreadable. The user's text literally said
  "unreadable"; the author kept the stricter reading and put it to the user as question 1.
- S2: a sidecar or header that names no device (no manufacturer or no model) is flagged by any profile that names a
  device and sets the flag; a profile at `verify` names no device.
- m1: an explicit null value reads as unreadable at run time; absent or "read" reads as read.
- m2, m3: the refusal compares the study, patient.{age, age_source, age_status} (not the sex) and the device strings
  normalised (strip, lower case); the advice names another study, another age, other device strings.
- m4: the recording test notes nested keys and whole reads (items/keys/values, except predict's copy written by
  io.write_json), wraps effective_sidecar's copy, runs predict, analyze, analyze with --renumber-from-scan --scan,
  meshes, meshes on an edited map, predict under the flag and predict with a device-rule age; the AST scan skips only
  anonymize.py, migrate.py, deface.py and volmeta's sidecar/read_sidecar/marked.
- m5: tests for the survivors M05, M10, M12, M16, M18, M19, M29, M36, M37, M38, M39, M40 (M45 through m4).
- m6: the line of studies with a unit is one tally per manufacturer and model (any software version).
- m7: the console note advises the flag when export_check.py shows the export date or rounding up.
- m8: a profile with only the flag passes check-config; m10: the flag with unitless_number_is_years: true is a
  check-config error. m9 is left as question 5. m11: texts.

## What to check
1. For every finding S1, S2, m1-m11: fixed / partly fixed / not fixed / left as a question - with evidence (file:line, a
   probe you ran, or the test that pins it). For the review's survivors, check each is now caught: write your own
   mutants of the fixed code (see below), do not rely on the author's.
2. New defects the fixes introduced. Safety first: can any path now leave a child's study numbered that the rules
   should block, or let the doctor's age lift a minor's header age (S1), or let the flag fail open (S2: unknown device
   strings in other places - the anonymiser reading a header without Manufacturer or Model, migrate's re-reading, the
   per-run check of a defaced copy), or block / refuse where it must not (the S2 rule now blocking an adult's
   PatientAge on every device whose sidecar lacks strings once any profile sets the flag - is that proportionate and
   said clearly?; the comparison refusing on a key no decision reads)? Is effective_sidecar's order (the flag, then the
   device rule, minors kept) right in every combination (flag on/off, rule holding/ended, minor/adult, device
   known/unknown)? Are the console texts consistent and free of patient data?
3. The recording test: would it still miss a decision read in some path (e.g. a read through iteration of a block, a
   read inside effective_sidecar after its copy, a read in confirm-orientation or the report)? Is the whitelist of
   io.write_json too broad (could a decision hide inside a write)? Is the AST scan sound?
4. Consistency: README and docstrings say what the code does; check-config passes on the package configuration; the
   device profiles' comments; migrate's and confirm-age's messages; the questions to the user in the README match
   the open points.

## How to work
- The repository is READ-ONLY for you. Never edit, create or delete files under /home/claude/dental_os, and never run
  git commands that change anything (no commit, checkout, stash, reset, clean, add). Read-only git is fine. Do not run
  `uv sync` or `uv lock`; use `uv run --no-sync`.
- Write everything you produce (probes, mutant copies, logs, your report) only under
  /tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/recheck11/work/
- Mutants: copy the package (src, configs, tests and tools - a test reads tools/) into your work folder, change one
  thing, run the relevant tests with PYTHONPATH pointing at the copy's src (check with importlib.util.find_spec that
  the changed module is the copy's: `dentalct` is a namespace package, so check the submodule, e.g.
  find_spec('dentalct.age_units').origin) and make sure the configuration read is the copy's when you mutate configs.
  Include canaries (mutants that must fail).
- Run at most ONE pytest process at a time: before each pytest wait until `pgrep -x pytest` finds nothing (poll every
  20 seconds); the author runs mutants too and waits the same way. The full suite
  `uv run --no-sync pytest packages/dental-ct/tests -p no:cacheprovider -q -W ignore -o addopts= -m "not slow" -p no:logging`
  takes about 13 minutes (run it from /home/claude/dental_os); tests/test_age_rules_12_11.py takes about 2 minutes.
  Also: `uv run --no-sync dentalct check-config`; `uv run --no-sync ruff check --select F,E9 packages/dental-ct`.
- All test data are synthetic; there is no patient data in the repository. Do not use the network.
- If you cannot write your report file, put the whole report in your final message.

## Report (write it to work/recheck.md and return it in full as your final message)
- First line: ready to commit / not ready, with counts of new findings by severity (critical / serious / minor).
- A table: each earlier finding -> status and evidence.
- Your view on the author's decisions that go beyond the user's words (S1's stricter reading, S2's rule for unknown
  devices, m2/m3, m6, m10) and whether the five questions in the README are the right ones to put to the user.
- New findings, most severe first, numbered (N1, N2, ...): what, where (file:line), a concrete failing scenario, a
  suggested fix.
- Mutants: each with what it changes and killed / survived (and by which test).
- Commands you ran and their summary lines; what you did not check ("not run" is not "passed").
