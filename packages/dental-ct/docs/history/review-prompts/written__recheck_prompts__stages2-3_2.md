Second recheck of your review of dental-ct stages 2-3 (audit of 17.11.2026: P1-01 ... P1-06, P1-12, P3-01, P3-02) -
the fixes for your recheck's findings N1-N11.

You rechecked `wip/dental-ct-stage2` at 76f1129. The fixes are on the same branch (worktree /home/claude/wt_s2), on top
of 76f1129: `git -C /home/claude/wt_s2 log --oneline 76f1129..HEAD` lists them, `git -C /home/claude/wt_s2 diff
76f1129..HEAD -- packages/dental-ct` is the change. Your recheck report is saved as the stage's evidence
(/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/recheck_stages2-3.md).

What to read first: the gate record `packages/dental-ct/docs/reviews/2026-11-18-audit-stages2-3.md` - section
"Повторна перевірка" has one row per finding of yours with what was done; "Мутанти автора" now ends with the mutants of
these fixes and your survivors re-run (script and log: .../scratchpad/audit/mut2r/); "Відкрите після етапу" what is
left and why. The new tests are `tests/test_audit_17_11_recheck.py`; NS3, NS4, NS6, D2n, D3n and the cosmetic are
pinned in `tests/test_audit_17_11.py`.

Please check, read-only as before:
1. Each of N1-N11 and the cosmetic: right, complete, pinned by a test (name it)? In particular:
   - N1 (`fusion.handedness`): a scan that lacks a CBCT crown while holding that crown's partner makes a decided state
     `undetermined` with the teeth named (`tooth_sets`); teeth with an eruption record `tip_below_plane_mm` are left out
     (`CbctTooth.below_plane`, from the analysis - none on the first, renumbering pass); one exception: a scan whose
     tooth set is exactly the CBCT's mirrored stays `mirrored_copy_fits_better`. This deviates from your proposed fix
     (which had no exception): without it the audit's own E1 (22 missing in scan and CBCT, the scan mirrored) would
     become `undetermined` - still limited, but no longer "may be mirrored"; the price is your case (a) true scan
     (CBCT without 14, scan without 24) staying "possibly mirrored" (a false alarm on the safe side). Is that
     acceptable? Your case (a) mirrored scan stays `given_fits_better` - recorded as a residual under H04 and H35
     (docs/ct-analysis/phase3-hazards.csv), in the README and the docstring; `given_fits_better` is described as "no
     sign of mirroring" everywhere. Re-run your X1b (and X1) cases on the new code. Is the "eruption record" the right
     source for "teeth the analysis marks unerupted", and is the rule silent anywhere it should speak (a partial scan
     of a symmetric arch decided by anatomy alone now also becomes `undetermined` - intended)?
   - N2 (`cli._earlier_renumbering`, `_remove_fusion_of_other_events`, `predict.unmark_superseded`): the map analysed is
     the renumbering (same file, or its digest in the journal) -> the journal stays, the analysis records the
     renumbering (`confirmed_in: earlier_run`, `labels_changed_since` when edited after), the report says it when no
     scan is fused; any other map -> the renumbered map, its journal, the study's fusion files naming a renumbering
     event (all of that set), the study's meshes in `out/meshes` go, and predict's record loses `superseded_by` (it now
     records `superseded_by_event`); a new confirmed renumbering removes the fusion files of an earlier event. Your
     probes A, B, C, C2 are tests now. Is anything still left behind or removed that should not be (a blocked
     analysis, a folder that is not predict's, an old record without the event)?
   - N3, N4, N5, N6, N8: as in the record's table.
2. Your surviving mutants (NS3, NS4, NS6, NJ1, NJ3, D2n, D3n): re-run them on the new code (NJ3's line is gone - the
   carried branch takes the map analysed; the stale loop's guard is unreachable, my mutant NJ3r says so); and make your
   own for the fixes.
3. Anything new: a silent path the fixes opened, a text claiming more than the code holds, privacy (repo rule 4).

Rules as before: work on copies under
/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/review2/recheck2/ (`git archive`
snapshots; the copy's `src` first on an absolute PYTHONPATH, DENTALCT_CONFIG at the copy's `configs`); every pytest or
phantom analysis under the shared lock (`flock
/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/pytest.lock ...`), one at a time,
`MALLOC_ARENA_MAX=2`; no full suite; synthetic data only (scan names with a word prefix, years 2090-2099 - never a
person-like name); nothing written to the repository or its worktrees; delete large temporary folders when done.
Python: /home/claude/dental_os/.venv/bin/python. Report as your final message: verdict (ready for main or not), a table
per finding (fixed / partly / not / accepted, with the test), new findings with severity, the mutant table, what you
did not check.
