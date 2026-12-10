# Recheck brief — fixes of the anchor review (R-ANON-07)

You are a second, independent reviewer. A first reviewer's report is in
`/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/review-anchor/review.md` (its probes and
mutants are under `.../review-anchor/work/`; you may reuse them). The author has since changed the code to answer it.
Your job: for every finding (S1–S4, M1–M10) say fixed / partly / not fixed, with evidence; re-run the 13 surviving
mutants (B1, B3, B4, C5, D5, D6, E6, E7, E8, F2–F5) against the new code; and look for NEW problems the fixes made.

## Rules for you (same as the first review)
- The repository `/home/claude/dental_os` is READ-ONLY for you: never edit, stage, commit or push there.
- Write only inside `/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/review-anchor/recheck/`
  (your report `recheck.md`, scratch copies and mutants under `recheck/work/`).
- Mutants: copy the package source into `recheck/work/`, point `PYTHONPATH` at the copy, check the copy is the one
  imported, run only the relevant test files from `/home/claude/dental_os` with `uv run pytest ... -p no:cacheprovider`.
- A full test run of all four suites may be running in the background (CPU contention is expected; that is fine).
- No network, synthetic data only, never invent clinical facts. A check not run is "not run".

## What changed since the first review (uncommitted working tree)
- Lock: every writer of `ids.csv` (dental-ct anonymize and migrate, aligner-seg anonymize, dental-ceph import) holds
  `ids.csv.lock` (O_CREAT|O_EXCL) for its whole run; location checks run before taking it; after appending an anchor
  each tool re-reads the table and stops the WHOLE run if another anchor is there (`check_written`; ct `fatal`,
  ceph `FATAL_CODES`).
- dental-ct anonymize registers each study (ID-table and private rows) BEFORE writing its files (was: at run end).
- `dentalct migrate` re-reads the patient block from the export named in `cbct_private.csv` (same series UID and
  sha256 of the files) with the current rules; without the export: age kept; no age -> `unreadable` if the manifest
  says so, `unknown` if it says "no unit", else the new status `unverified` (blocks numbering, basis
  `age_unverified`); recursion into sub-folders; problems for unreadable JSON and name/ID mismatch (no raw names);
  "nothing of an earlier format" notes; `_append_row` adds missing columns first; generic exceptions show the type.
- `volmeta.read_sidecar(..., foreign_ok)`: `OldSidecarError` / `ForeignSidecarError`; foreign JSON beside a
  phantom/public volume reads as no sidecar; messages name the file only if its name is a study ID.
- aligner-seg's header rewrite goes through a temporary file; CONV-08 text updated; docs.
- New/changed tests: `packages/dental-ct/tests/test_anchor.py`, `test_dentition.py::test_an_unreadable_header_age_*`,
  `test_deface.py::test_guard_takes_negative_days_and_checks_the_age_status`, lock tests in
  `packages/dental-seg/tests/test_anonymize.py` and `packages/dental-ceph/tests/test_deid.py`.

## Look especially at
1. The lock: can it be left behind by a normal error path, deleted by a run that did not take it, or taken
   in a dry run? Are there writers of `ids.csv` that do not take it? Does a refused run now create nothing?
2. Registration before writing (ct): re-runs, a study that fails after registration, duplicates, the "same study
   and series with other voxels" refusal, tags.
3. `migrate`'s export re-read: wrong series picked, zip handling, temp files left, privacy of console lines,
   `unverified` everywhere it must be accepted (guard, sidecar(), dentition, report) and nowhere else.
4. Anything the first reviewer listed under "not checked" that the fixes now touch.

## Report format (`recheck/recheck.md`, under ~200 lines)
- Table: finding id -> fixed / partly / not fixed, evidence (test or probe), remark.
- Mutants: the 13 re-run + any new ones you add for the fixes: id, change, killed by / SURVIVED.
- New findings ranked Critical / Serious / Minor with file:line, scenario, suggested fix.
- Commands run and outcomes; what you did not check.
