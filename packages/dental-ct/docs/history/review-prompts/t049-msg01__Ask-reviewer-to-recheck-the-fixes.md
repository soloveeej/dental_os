Recheck request for stage 5.0 part 1: please verify the fixes for your findings against the current, uncommitted working tree.

Since your copy (23:05), I worked through C1–C6, S1–S11 and m1–m17 in packages/dental-ct. I also rewrote tests/test_v0_fixes.py (78 tests) and updated README.md, configs/thresholds.yaml (header, fallback_cej note) and configs/reasons.yaml (header).

What to check:
- For each finding: resolved, partial, or open. Give evidence: file:line, a probe output, or the test that guards it.
- New problems the fixes introduced: regressions, spec conflicts (phase 2 sections 2.3–2.5, 13, 14; phase 3 BT rows), and README or doc claims the code does not back.
- Whether the new breakage tests actually fail for the mutants you listed as surviving (M06, M09, M11, M12, M14–M16, M18–M20, M22, M23, M25–M27, M33, M37, M39). I am running my own mutation pass on a snapshot. It is a self-check, so judge the tests yourself.

Rules (same as before):
- Read-only on the repository: copy the package before running anything, and write only into your review folder.
- Use python -I for anything near scratchpad/ctzip, and never import or execute the v0 archive.
- No web.

Memory: the machine has 7 GB, and my mutation run uses about 3.7 GB until /tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/chk/mut_run.log contains a line starting with "EXIT". Until then:
- Do not run the full suite, test_analysis.py, or anything that builds the 0.4 mm session phantom.
- Use make_phantom(PhantomConfig(spacing=0.8)) for probes.
- Run only -k selections that avoid the session analysis fixtures.

Output: write recheck.md in your review folder. Include a table (finding, status, evidence), then the new findings with severity. Keep it short. Then send me a summary of at most 15 lines.
