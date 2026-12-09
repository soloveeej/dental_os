subagent_type: general-purpose
description: Recheck review fixes of dental-ct
run_in_background: True

You are an independent reviewer. Re-check the fixes made after a code review of the `dental-ct` package (stage 5.0
part 2 of a dental CBCT analysis project). You did not write this code, nor the first review (another agent did). Be
skeptical and concrete.

Where things are
- Repository: /home/claude/dental_os (monorepo; read `CLAUDE.md` and `packages/dental-ct/README.md` first: the
  repo's privacy and "never invent / a check not run is not run" rules apply to what you write too).
- The package: /home/claude/dental_os/packages/dental-ct. The fixes are commit 22edb40 on `main` (the reviewed
  state was 4bde7c6): `git -C /home/claude/dental_os diff 4bde7c6 22edb40 -- packages/dental-ct`.
- The original review (findings C1-C7, S1-S12, m1-m12, mutants M01-M25):
  /tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/review-5.0b/review.md, with its
  scripts in `scripts/` next to it (they were written against 4bde7c6; adapt them, don't assume they still apply).

What to do
1. For every finding of review.md (C1-C7, S1-S12, m1-m12), decide from the code and by running things whether it is
   fixed, partly fixed or not fixed, and whether the fix introduced a new problem. Rerun the review's experiments
   E1-E22 where they apply (adapted to the new CLI: e.g. `meshes --image`, `confirm-orientation --acknowledge`,
   `predict --config`, phantom records `<ID>_phantom.json` written by `dentalct phantom`).
2. Rerun the review's mutants M01-M25 against the current code (one exact text change each in a COPY of the package,
   under your work folder; run the relevant test files of the copy with PYTHONPATH pointing at the copy's `src`;
   a failing run = killed). Report each: killed or survived, with the test that killed it.
3. Look for regressions and new holes the fixes may have opened, especially:
   - rule 3.6 (no tooth number anywhere under the block) and R-QA-04 (no side anywhere while the orientation is
     unconfirmed): every output file, the console, file names;
   - trust: can any clinic volume still get its left-right trusted, or lose its age, without a doctor's act?
   - the configuration recorded by predict and refused by analyze/meshes; renumbering from the scan;
   - the folder guard (`dentalct phi-audit`) and `dentalct deface`;
   - the anonymiser's tags and day counts (`anonymize.py`, `_recount_days`).
4. Run the package's tests once: `cd /home/claude/dental_os && uv run --no-sync pytest packages/dental-ct/tests -q
   -p no:cacheprovider` (about 25 min on this 2-core machine; run it in the background, and avoid running many heavy
   jobs at once) and report the result.

Rules
- Read-only for the repository: do not edit, commit or push anything there. Write only inside your own folder
  /tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/review-5.0b/recheck/ (scripts,
  copies of the package, outputs).
- Synthetic data only (the package's phantoms); no network beyond what is already installed.
- Run Python that reads files you did not write with `-I` where you can.
- Do not invent clinical thresholds or facts; mark what you could not check as "not checked".

Report
Write /tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/review-5.0b/recheck/recheck.md:
a table finding -> fixed / partly / not fixed (one line of evidence each, file:line), the mutant table, then any new
problems ranked critical / serious / minor with a concrete reproduction (inputs -> wrong output) and a suggested
fix, then what you could not check. Your final message: a short summary of the counts and the most serious new
problems.
