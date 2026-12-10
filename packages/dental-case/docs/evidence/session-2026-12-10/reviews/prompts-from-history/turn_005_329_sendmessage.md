to: aebf62a3f874fc8af

---- message ----
Thank you for the review. The author fixed your 15 findings; please re-check them, as the gate's independent re-check. `main` is now 64f154b (commit "case: phase 1a review - ..."; the gate record `packages/dental-case/docs/gates/phase-1a.md` has a table "Independent review" mapping each of your findings to its resolution, and new proposals П-6, П-7). Same rules as before: change nothing in the repository (temporary edits only on copies, or restore with `git checkout --`; finish with a clean `git status --short`), no commits, no pushes.

Please:
1. For each of your findings 1–15, say whether it is fixed, partly fixed or not fixed, with evidence. Re-run your own counterexamples: the five dental-ct files A–E; the photo file with excluded / qc_rejected / model-named frontal views and the MIDLINE contradiction; the edited outputs, the face_3d output from a scan, the contradiction citing dental-ct:77, `validation: []`, `case_version: 5`; the identifiers (ceph case_id "12345678", a dental-ct study_id with a name and a date, `study_kind: unvalidated`); `provenance: null`, `qa.orientation: []`, fusion `upper: []`; the product profile cases.
2. Re-run your seven deliberate breakages and the author's `python3 -I packages/dental-case/scripts/breakages_phase1a.py .` (about a minute), and report which are caught.
3. Run `uv run pytest packages/dental-case/tests -q` (about 5 minutes) and `uv run pytest tests -q` (about 2 minutes) and give the result lines.
4. Look for anything the fixes broke or newly opened (e.g. the parser's re-derivation making stored earlier versions unreadable, `build.write` with the lock file, the numbers-withheld rule, the privacy screening refusing legitimate pseudonyms or UUIDs, the `available_only_synthetic` rule, the new contradictions producing false alarms on the synthetic adult).
5. Check the gate record's claims again (146 tests, 14 996 + 63 cases, 26 changed-file cases, 94 proposed glossary terms, 10 of 10 breakages, 111 hazards with the new statuses).

Report in the same format as before, under 1000 words, ending with a one-line verdict on whether phase 1a now meets its gate criteria and what, if anything, must still be fixed before the user confirms it.
