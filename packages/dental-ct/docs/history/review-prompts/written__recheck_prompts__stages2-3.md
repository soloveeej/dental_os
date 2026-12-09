Recheck of your review of dental-ct stages 2-3 (audit of 17.11.2026: P1-01 ... P1-06, P1-12, P3-01, P3-02).

You reviewed `wip/dental-ct-audit-17-11` at 0389a32 (stage 2 then). The fixes are on branch `wip/dental-ct-stage2`,
tip 65131da (commits 6ba168d, 9ed5687, 16eba5f, 65131da on top of the stage-1 commit; worktree
/home/claude/wt_s2). Stages 4 and 5 sit on top of it in other branches - not part of this recheck.

What to read first: the gate record `packages/dental-ct/docs/reviews/2026-11-18-audit-stages2-3.md` - section
"Незалежний огляд" has one row per finding of yours (S1-S6, m1-m12) with what was done; "Мутанти автора" has the
author's mutants (round 1 and round 2) and the rerun of your 25 survivors on the fixed branch.

Please check, read-only as before:
1. Each of S1-S6 and m1-m12: is the fix right and complete; does a test pin it (name the test); did the fix break
   something next to it. In particular: the three-way mirror check (`fusion.handedness`: the margin is the better
   orientation's median crown fit; "undetermined" also when the mirrored copy does not register or no crown can be
   compared; the jaw limited with `handedness_undetermined`); the report's reasons for "undetermined"; S3 (a
   confirmed renumbering in a doubtful jaw is applied and recorded - `jaws_with_doubtful_scan_side` - the refusal is
   left to the doctor's decision); the journal written before the map and the stale renumbering files removed (m5);
   wrong-side relations not assessed (S4); implant sites without their canal or sinus (S5); the C6/C7 tests (S6).
2. Your surviving mutants (review2/mut/mutants.py, log.jsonl): re-run the ones whose anchor still exists against the
   new tests; say which are now killed, which survive and whether the survivors matter. The author's rerun is in
   /tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/rev2re/out/log.jsonl - you
   may compare, but run your own.
3. Anything new: a silent path the fixes opened, a text that names a patient's file or a doctor's ID, a claim of the
   README or the record that the code does not hold.

Rules as before: work on copies under
/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/review2/ (the copy's `src` first on
PYTHONPATH, absolute paths, DENTALCT_CONFIG pointing at the copy's `configs`); every pytest under the shared lock
(`flock /tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/pytest.lock ...`), one at a
time, `MALLOC_ARENA_MAX=2`; no full suite; synthetic data only; nothing written to the repository or its worktrees.
Python: /home/claude/dental_os/.venv/bin/python. Report as your final message: verdict (ready for main or not), a
table per finding (fixed / partly / not, with the test), new findings with severity, the mutant table, what you did
not check.
