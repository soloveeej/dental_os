Third recheck of dental-ct stage 5 (audit of 17.11.2026: the pod) - only the fixes for your second recheck.

Your second recheck (on 16dada3) found no blocker and raised 5 minor findings and 6 nits (your numbering 1-11). The
fixes are one commit on `wip/dental-ct-stage5`, worktree /home/claude/wt_s5: its subject starts "ct: WIP - stage 5
fixes after the second recheck". `git -C /home/claude/wt_s5 diff 16dada3..<that commit> -- packages/dental-ct` is
the change; nothing else of the stage moved. If a later commit on the branch fills the record's runs, read it too.

What to read first: the gate record `packages/dental-ct/docs/reviews/2026-11-18-audit-stage5.md`, new section
"Повторна перевірка 2" (one row per finding: what was done, or why not), then "Мутанти раунду 3" and the runs.

Please check, read-only as before:
1. Findings 1-6, 9-11: right, complete, pinned by a test? In particular:
   - 1: step 2 runs `env ... -u PYTEST_ADDOPTS` with `--basetemp="$RUN/selftest-tmp"`, removed after a summary line;
     does anything else of the caller's pytest reach it (an ini file, PYTEST_PLUGINS, a conftest outside the
     package), and is a temporary folder in the run's folder right on a pod (its volume, a re-run, a failure)?
   - 2: `selftest.txt` in the FAILED archive;
   - 3: the dry run's last checks are now `check_prediction` in tests/test_nnunet_smoke.py, run by the slow test and
     by `test_the_dry_run_s_last_checks_on_a_numbered_and_a_blocked_map` (a fake model: the phantom's own labels with
     pulp, and the same upside down). Is it strict enough, and true for every map a dry run can give (e.g. a dentition
     block with the orientation confirmed; an anatomy check that could not run)? Do the fast cases test what the slow
     test's noise map meets?
   - 4: `test_start_shows_the_log_of_a_run_that_ended_at_once` (it waits start's 10 s; it accepts either branch if
     start catches the run alive, and relies on the log's line);
   - 6: `[ -f "$PY" ] && [ -x "$PY" ]` after the path is resolved, for every command;
   - 9: the clipping assertions in `test_the_voxel_hash_is_taken_piece_by_piece`;
   - 10: the skip reason, `LINUX_START` on the two tests that launch a pipeline with `start`, the `C.UTF-8` case
     skipped where that locale is missing;
   - 11: on_error at step 8 removes this attempt's model and results archives and its SHA256SUMS, if they exist.
2. Findings 7 and 8 are left as they were, with reasons in the record - do you accept them?
3. The author's mutants of round 3 (the record's table; script and log in
   /tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/mut5e/): make your own for these
   fixes, and re-run your survivors R1f and R3e on the new code.
4. Anything new the fixes opened.
5. The slow dry run: the record's runs section says whether it was run again on the fix commit and with what result.
   You may run it yourself only under the lock and only if you have 45 minutes for it (the command of your second
   recheck, without PYTEST_ADDOPTS: the script now ignores it); it needs about 8 GB of free disk - say if you did not.

Rules as before: work on copies under /tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/review5/recheck3/ (`git archive` snapshots;
the copy's `src` first on an absolute PYTHONPATH, DENTALCT_CONFIG at the copy's `configs`); every pytest under the shared
lock (`flock /tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/pytest.lock ...`), one at a time, `MALLOC_ARENA_MAX=2`; no full suite; only your
own processes; synthetic data only; nothing written to the repository or its worktrees; delete large temporary
folders when done (the session's disk allowance is shared). Python: /home/claude/dental_os/.venv/bin/python (the system
`python3` has torch and nnU-Net, for the dry run only). Report as your final message: verdict (ready for main or not),
a table per finding (fixed / partly / not / accepted, with the test), new findings with severity, the mutant table,
what you did not check.
