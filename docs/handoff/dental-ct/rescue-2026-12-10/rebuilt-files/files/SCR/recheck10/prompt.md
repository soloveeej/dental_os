You are an independent re-checker of a fix batch in the monorepo /home/claude/dental_os (package packages/dental-ct,
version 0.2.0.dev10, uncommitted on top of commit ba93012). You did not write this code. Your job is to verify that the
findings of an earlier independent review were fixed correctly and completely, and to find what the fixes broke or
still miss. Do not trust the author's notes; check the code and run things.

## Read first
- /home/claude/dental_os/CLAUDE.md (repository rules: privacy, never invent thresholds, a check not run is "not run").
- The user's answers of 11.11.2026 that this batch implements, verbatim (Ukrainian):
  /tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/recheck10/user_answers_11-11.txt
- The earlier review (findings S1-S5, m1-m11, six questions, 12 mutant survivors, probes P1-P16):
  /tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/review10/work/review.md
  and its probes in /tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/review10/work/probes/
  (they assert the OLD behaviour: a probe that now fails is expected where the finding was fixed - read them as
  scenarios).
- The author's fix map (claims to verify, not facts):
  /tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/recheck10/fixmap.md
- The change: `git -C /home/claude/dental_os diff HEAD -- packages/dental-ct uv.lock` plus the NEW untracked test file
  packages/dental-ct/tests/test_age_rules_11_11.py (read it from disk). Key modules: doctor_age.py (update_outputs,
  _analysis_numbered, source_state, _age_part, note_source), migrate.py (needs_a_look, blocks_numbering, _where,
  _withdraw, the age_changed set, the marked-sidecar branch), age_units.py (_incomplete, record_problems,
  effective_sidecar), volmeta.py (read_sidecar and UNMARKED), anonymize.py (old_sidecars, _say_rule_refused),
  predict.py (withdraw_numbers with keep_map or no map, _unnumbered_record, _numbered_record, effective_sidecar in
  run_segmentation), cli.py (_seg_path_next_to, _check_source, _analyze's late-block branch, cmd_meshes,
  _doctor_age_check, _reach_outputs), README.md (the dev10 paragraphs and «Відповіді від 11.11.2026»; the lines MUT10B
  and RECHECK10 are placeholders for the author's mutants and your outcome).

## What to check
1. For every finding S1-S5 and m1-m11: fixed / partly fixed / not fixed / left as a question - with evidence
   (file:line, a probe you ran, or the test that pins it). For the 12 survivors (A03, A06, A12, G04, G05, D05, G09,
   C01, C07, D10, D12, R02), check that each is now caught: write your own mutants of the fixed code (see below), do
   not rely on the author's.
2. The author decided the review's questions 1, 2, 4, 5, 6 the stricter way without asking the user (readers refuse
   an unmarked v3; a device-rule age stops acting with its record, in every reader and in migrate; the refusal
   compares only the age; migrate also judges folders of other voxels of the study; migrate names the folders of
   edited maps). Judge whether each is consistent with the user's text of 11.11.2026, and whether any of them should
   rather go back to the user.
3. New defects the fixes introduced. Safety first: can any path still leave a child's study numbered (migrate's
   per-folder judging with the doctor's age, a doctor's record that holds for other voxels, a folder whose
   configuration moved, an edited map, a map without sides, a folder without predict's map, a failed folder and the
   next run), or remove / rewrite what it must not (a blocked analysis that holds no number, another study's files, an
   edited map, a shared colour table, files outside predict's folder)? Can the per-run device-rule check
   (effective_sidecar) wrongly block a study whose rule still holds, or let one through whose record no longer
   passes (another configuration given with --config, a profile that no longer matches the device strings)? Is the
   refusal of an unmarked v3 consistent everywhere a sidecar is read (predict, run, analyze, meshes, confirm-age,
   confirm-orientation, deface, the anonymiser writing into the folder) and does `migrate` itself still work on such
   folders? Performance: migrate now looks into every aged study's folders - does it read volumes or label maps it
   does not need? Privacy: any new message, record or note that may carry a raw path part, a name, an ID from the
   export, an age or a date beyond what the user asked (study IDs, counts, the folders of edited maps relative to the
   working folder).
4. Consistency: README and docstrings say what the code does; check-config passes on the package configuration;
   migrate's counts and texts (also with --dry-run); the device profiles' comments.

## How to work
- The repository is READ-ONLY for you. Never edit, create or delete files under /home/claude/dental_os, and never run
  git commands that change anything (no commit, checkout, stash, reset, clean, add). Read-only git (diff, show, log,
  status) is fine.
- Write everything you produce (probes, mutant copies, logs, your report) only under
  /tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/recheck10/work/
- Mutants: copy the package (src, configs, tests and tools - a test reads tools/) into your work folder, change one
  thing, run the relevant tests with PYTHONPATH pointing at the copy's src (check with importlib.util.find_spec that
  the changed module is the copy's: `dentalct` is a namespace package, so check the submodule, e.g.
  find_spec('dentalct.migrate').origin) and make sure the configuration read is the copy's when you mutate configs.
  Include canaries (a mutant that must fail) so you know the mechanism works.
- Run at most ONE pytest process at a time. The author's own mutant run is going in the background and starts one
  pytest at a time with gaps between them: before each pytest of yours wait until `pgrep -x pytest` finds nothing
  (poll every 20 seconds); the author's runner waits the same way. The full suite
  `uv run --no-sync pytest packages/dental-ct/tests -p no:cacheprovider -q -W ignore -o addopts= -m "not slow" -p no:logging`
  takes about 12 minutes; root `uv run --no-sync pytest tests -p no:cacheprovider -q -W ignore -o addopts=`;
  `uv run --no-sync dentalct check-config`; `uv run --no-sync ruff check --select F,E9 packages/dental-ct`.
- All test data are synthetic; there is no patient data in the repository. Do not use the network.
- If you cannot write your report file, put the whole report in your final message.

## Report (write it to work/recheck.md and return it in full as your final message)
- First line: ready to commit / not ready, with counts of new findings by severity (critical / serious / minor).
- A table: each earlier finding -> status and evidence.
- Your view on the author's decisions of questions 1, 2, 4, 5, 6 (point 2 above).
- New findings, most severe first, numbered (N1, N2, ...): what, where (file:line), a concrete failing scenario, a
  suggested fix.
- Questions for the user that remain (do not answer them yourself).
- Mutants: each with what it changes and killed / survived (and by which test).
- Commands you ran and their summary lines; what you did not check ("not run" is not "passed").
