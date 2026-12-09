Recheck of your review 3 of dental-ct (audit of 17.11.2026: P1-07, P1-08, P2-12 - the README calls this stage 4).

You reviewed `wip/dental-ct-stage3` at d6289aa (f8c93d3 + the report fix). The branch was since rebased onto the
fixed stages 2-3; its commits are now 7cadf3d (stage), a54ab83 (the blocked report's fix you saw as d6289aa),
0cb038c (the fixes after your review), 70430e1 (gate record and README); tip 70430e1, worktree /home/claude/wt_s3.
`git diff 65131da..70430e1 -- packages/dental-ct` is this stage alone.

What to read first: the gate record `packages/dental-ct/docs/reviews/2026-11-18-audit-stage4.md` - one row per
finding of yours (C1, S1, M1-M6, R1) with what was done, and the author's mutants (your survivors made again on the
fixed code, and new ones for each fix).

Please check, read-only as before:
1. C1: the bone is meshed with the canal voxels it encloses (`mesh.bone_with_canals`: a closing by a ball one voxel
   wider than the canal's own largest half-width, only canal voxels added) - is there still a tunnel (your
   canal_tunnel.py / canal_section.py on the new code), a bump outside the bone, or any canal class left out
   (3, 4, 92, 101-105; 101 in the maxilla)? Does the new test fail without the fill?
2. S1 and M1-M6: right, complete, pinned by a test? In particular `require()` (same keys, same values of the same
   type, nothing more, not an object -> refused), the blocked planner file without `numbering_checks`, fusion.json's
   `qa`, `withdraw_numbers` keeping the rest of `qa`, the removal of an earlier canal STL (only a dental-ct header,
   not a link, not in a linked folder; the rest kept with a log line), `volume_review_recorded`.
3. Your 12 surviving mutants (review3/mutants.tsv): re-run them on the new code with the new tests.
4. Anything new, including the README and the record: a claim the code does not hold.

Rules as before: copies under
/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/review3/ (`git archive` snapshots,
the copy's `src` first on an absolute PYTHONPATH, DENTALCT_CONFIG at the copy's `configs`); every pytest under the
shared lock (`flock /tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/pytest.lock
...`), one at a time, `MALLOC_ARENA_MAX=2`; no full suite; synthetic data only; nothing written to the repository or
its worktrees. Python: /home/claude/dental_os/.venv/bin/python. Report as your final message: verdict (ready for
main or not), a table per finding (fixed / partly / not, with the test), new findings with severity, the mutant
table, what you did not check.
