Second recheck of dental-ct stage 5 (audit of 17.11.2026: the pod - P1-09, P2-01, P2-07, P2-08, P2-11, P3-03,
P3-06, P3-07, P3-08).

Your recheck was of `4c796e3..a10a7a7` and raised R1-R7. The fixes for them are one commit; the branch
`wip/dental-ct-stage5` was since rebased onto the fixed stages 2-4, so the hashes changed: a9790f7, c29b3da, 6f98a22,
3576e29 (= your a10a7a7), c492503 (the fixes for R1-R7, was 5b6977f), 44a877c (the gate record); worktree
/home/claude/wt_s5. `git diff 70430e1..44a877c -- packages/dental-ct` is this stage alone, `git diff 3576e29..c492503`
the fixes since your recheck.

What to read first: the gate record `packages/dental-ct/docs/reviews/2026-11-18-audit-stage5.md` - "Повторна
перевірка" has one row per R1-R7 with what was done; "Мутанти раунду 2" the author's mutants (23, all killed).

Please check, read-only as before:
1. R1-R7: right, complete, pinned by a test? In particular: R1 (`is_pipeline` reads /proc/<pid>/cmdline, else `ps`;
   `trap 'rm -f "$PIDF"' EXIT`; a stale run.pid neither blocks `start` nor lets `stop` kill another process); R2 (the
   gate counts IDs with `dentalct/testlist.py`, the import's own reader; a BOM-only or blank list refused in the
   gate, the CLI and `make_splits`, under the C and the UTF-8 locale); R3 (`voxel_sha256` in slabs of 1<<22 voxels;
   the digest unchanged); R4 (the pipeline's wiring on a fake pod: stub python, planner and trainer); R5
   (`finish_outputs` before `mark_done 8`); R6 (a relative PYTHON whose folder is missing -> exit 2); R7 (the record's
   yes/no field «так»; the gate runs `env -u DENTALCT_LICENCES_MD`).
2. Your 15 surviving mutants: re-run the non-equivalent ones on the new code.
3. Anything new the fixes opened (the fake pod's stubs hiding a real call, a locale or a shell portability problem).

Rules as before: copies under
/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/review5/ (absolute PYTHONPATH to the
copy's `src`, DENTALCT_CONFIG at the copy's `configs`); every pytest under the shared lock
(`flock /tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/pytest.lock ...`), one at a
time, `MALLOC_ARENA_MAX=2`; no full suite; do not run `test_nnunet_smoke.py` (the author runs it); only your own
processes for the PID scenarios; nothing written to the repository or its worktrees. Python:
/home/claude/dental_os/.venv/bin/python. Report as your final message: verdict (ready for main or not), a table per
R1-R7 (fixed / partly / not, with the test), new findings with severity, the mutant table, what you did not check.
