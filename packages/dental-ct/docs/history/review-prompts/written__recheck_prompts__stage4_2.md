Second recheck of your review of dental-ct stage 4 (audit of 17.11.2026: P1-07, P1-08, P2-12) - the fixes for your
recheck's findings F1-F7.

You rechecked `wip/dental-ct-stage3` at af8e686. The fixes are on the same branch (worktree /home/claude/wt_s3):
`git -C /home/claude/wt_s3 log --oneline af8e686..HEAD` lists them, `git -C /home/claude/wt_s3 diff af8e686..HEAD --
packages/dental-ct` is the change. (If the branch was rebased onto the new tip of `wip/dental-ct-stage2` meanwhile, the
stage's own commits are the ones after that tip; the record names them.) Your recheck report is saved as the stage's
evidence (/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/recheck_stage4.md).

What to read first: the gate record `packages/dental-ct/docs/reviews/2026-11-18-audit-stage4.md` - section "Повторна
перевірка" has one row per finding of yours with what was done; "Мутанти автора" ends with the mutants of these fixes
and your survivors re-run (script and log: .../scratchpad/audit/mut4d/); "Прогони" the runs, with the memory probe
(your perf_big.py, copied to .../scratchpad/audit/mut4d/perf/).

Please check, read-only as before:
1. Each of F1-F7: right, complete, pinned by a test (name it)? In particular:
   - F1 (`mesh.bone_with_canals`): the half-width over the canal voxels' box one voxel wider (exact, since every voxel
     of that rim is no canal); the closing per canal class over its box widened by 2R (exact at the class's voxels,
     since the closing there depends on bone within 2R only); a box with no voxel farther than R from bone is closed
     whole (scipy's distance transform of an array without background measures to a point just outside the array's
     first corner).
     `test_the_fill_in_boxes_is_the_whole_volume_s_and_adds_only_canal_voxels` compares it voxel for voxel with your
     whole-volume computation on the phantom, the phantom with one canal relabelled 103, a canal leaving a block of
     bone, and a thick canal across the bone's surface. Is the exactness argument right (array edges, two canal
     classes that touch, a canal class in two separate pieces)? Re-run your C1 scenarios (S0-S8) and your 360^3 probe
     on the new code: time and memory now?
   - F2: N03, N4567 (every class literal, in its own bone and not in the other), N0910.
   - F3-F7: as in the record.
2. Your surviving mutants (N03, N4567, N0910, and M28/M30 if you still hold them equivalent or redundant): re-run them
   on the new code; and make your own for the fixes (my F1b - the closing widened by R, not 2R - may be one the shapes
   cannot tell apart; say whether you agree).
3. Anything new: a silent path the fixes opened, a text claiming more than the code holds, privacy (repo rule 4).

Rules as before: work on copies under
/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/review3c/ (`git archive` snapshots;
the copy's `src` first on an absolute PYTHONPATH, DENTALCT_CONFIG at the copy's `configs`); every pytest or phantom
script under the shared lock (`flock /tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/pytest.lock
...`), one process per lock, `MALLOC_ARENA_MAX=2`; no full suite; synthetic data only; nothing written to the
repository or its worktrees; delete large temporary folders when done. Python: /home/claude/dental_os/.venv/bin/python.
Report as your final message: verdict (ready for main or not), a table per finding (fixed / partly / not / accepted,
with the test), new findings with severity, the mutant table, what you did not check.
