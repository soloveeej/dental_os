## Second recheck of dental-ct stages 2–3 (`wip/dental-ct-stage2` at `db7dc99`)

### Verdict
**Not ready for main.** One new serious problem remains (S-1). N11 is not done in the committed landing tree. My mutants also show 11 test gaps.
- **Fixed and pinned by a test:** N4, N6–N10 and the cosmetic.
- **N1 fixed.** The exception is acceptable. The documented residual is narrower than the real one (m-6).
- **N3 and N5 fixed, each with a minor residual** (m-2, m-5).
- **N2 partly fixed.** Probes A, B, C and C2 are fixed and pinned. S-1 is in the same area: a second confirmed renumbering of the renumbered map silently replaces the first journal.

I wrote nothing to the repository or any worktree; `wt_s2` is clean at `db7dc99`.
- My snapshot's `src`, `tests` and `configs` are identical to the worktree.
- Every pytest and phantom run was one process per acquisition of the shared lock, with `MALLOC_ARENA_MAX=2` and `--basetemp` in my folder. There were no OOM kills.
- Mutant copies and temp folders are deleted.
- Two mutant queues ran side by side. Each claimed a mutant before running it, and each pytest still held the lock alone.

### Per finding
| # | Status | Pinned by | Notes |
|---|---|---|---|
| N1 | fixed; exception accepted | `test_the_mirror_check_when_the_scan_and_the_cbct_hold_different_teeth` (3 cases), `test_a_tooth_below_the_occlusal_plane_is_left_out_of_the_tooth_sets` | The exception is needed: without it the audit's own E1 mirrored scan (lacks [12]) would lose "може бути дзеркальним". Both states limit the jaw, so its cost (a true scan flagged in case (a)) is on the safe side. Results in the next section. See m-2, m-6 and survivor R1 |
| N2 | partly | `test_the_renumbered_map_analysed_again_keeps_its_journal_and_records_it`, `test_a_later_analysis_of_predict_s_map_removes_what_the_renumbering_made` | A, B, C, C2 fixed. New: S-1, m-1, m-3, m-4. Survivors R9–R13, R18 |
| N3 | partly | `test_dental_seg_s_flag_reaches_the_journal_of_a_confirmed_change` | One predicate now, but the journal applies it to the first pass and the report to the final fusion (m-2) |
| N4 | fixed | `test_dental_seg_s_flag_limits_only_the_jaw_its_document_is_of` | The fallback for a document without a jaw is untested (R31); it fails safe |
| N5 | fixed, residual | `test_a_document_s_schema_and_producer_are_dental_seg_s_or_left_out` | Date-shaped strings pass (m-5) |
| N6 | fixed | `test_every_tooth_of_a_jaw_without_a_registered_scan_is_named_in_the_scan_frame_file` | |
| N7 | fixed | `test_a_confirmed_renumbering_is_applied_journalled_and_reported` (exit code is a message, so status 1) | |
| N8 | fixed | last part of the N2 (A) test | Misleading after m-3 and S-1 |
| N9 | fixed | NS3: `test_a_reversed_arch_order…`; NS4: `test_a_tooth_on_the_wrong_side_is_not_measured…`; NS6: `test_a_canal_without_a_side…`; NJ1: `test_the_journal_is_written_before_the_renumbered_map`; D2n/D3n: `test_a_document_s_free_text_never_reaches_the_outputs` | All 6 killed in my re-run. NJ3's line is gone. NJ3r is equivalent: in the removal branch the map can never resolve to the analysed file (the first branch takes that case), and the journal is never a label map |
| N10 | fixed | — | 32 tests |
| N11 | **not done** | — | m-7 |
| Cosmetic | fixed | `test_an_implant_site_without_its_canal_has_no_distance_and_no_length` (two «н/в» in the row) | |

### Mirror check on the new code
**X1b**: default phantom with CBCT label 14 removed, 3 poses, true and mirrored scans.

| Case | True scan | Mirrored scan |
|---|---|---|
| (a) scan without 24 | `mirrored_copy_fits_better` 3/3 (the exception; safe) | `given_fits_better` 3/3 (documented residual) |
| (b) partial scan 11–17, 21–23 | `undetermined` 3/3, lacks [24–27] | `undetermined` 3/3, lacks [15–17] (at 76f1129: `given_fits_better` 3/3) |
| (c) full scan (control) | `undetermined` 3/3 | `undetermined` 3/3 |
| (d) as (a), and the scan also lacks 17 and 27 | `undetermined` 3/3 | **`given_fits_better` 3/3** |
| (e) 22-missing phantom, full scan | `given_fits_better` 3/3 | `mirrored_copy_fits_better` 3/3 (the exception keeps E1) |
| (e) same, scan without 27 | `undetermined` 3/3 | `undetermined` 3/3 (a cost the record names) |

**X1** (the same 82 runs as round 2): one state changed. The anterior 5-crown mirrored scan on the 22-missing phantom went from `mirrored_copy_fits_better` to `undetermined` (lacks [12]); the jaw is still limited. No mirrored scan passes and no true scan is flagged.

**X3**: lower jaw with 38 impacted, 48 erupted and 32 missing, 3 poses.
- The real analysis marks 38 at 9.0 mm below the plane.
- With the analysis: true `given_fits_better`, mirrored `mirrored_copy_fits_better`.
- Without it, as in the renumbering's first pass: `undetermined` for both.

**Is the eruption record the right source?** Yes. It marks a tooth whose tip is more than min(`below_plane_skip_mm`, `impacted_depth_mm`) below the plane; both are pending at 4 mm.
- A tooth that deep acts as absent for both orientations, so leaving it out of the sets is consistent.
- A shallower tooth the scan missed stays in the sets and makes the result undetermined, which is the safe side.
- With no occlusal plane, nothing is excluded, which is also safe.
- The only gap is the first pass, which has no record (m-2).

**Is the rule silent where it should speak?** Only in the documented class, which is wider than the text says (m-6). The rule also over-speaks: a scan missing one tooth whose partner it holds becomes undetermined. The record already names that cost.

### New findings
**Serious**

**S-1. A second confirmed renumbering of the renumbered map replaces the first journal without a trace** (cli.py:717-734). Probe P5:
- Setup: predict swaps 12↔13 and 22↔23. 12:13,13:12 is confirmed on predict's map (`--by D1`). The console then suggests `--confirm-renumbering 22:23,23:22`, which is confirmed on `<ID>_labels_scan_numbering.nii.gz` (`--by D2`).
- Only the second journal remains. Its `labels_sha256` chains to the first map, but D1 appears in no JSON in the folder.
- The provenance and the report list only 22↔23, while the analysed map also carries 12↔13.
- The console says only "74 fusion files of an earlier renumbering removed".
- This is the R-REV-04 record of a change still in use: the same loss that round 2's N2 (A) fixed on another path.
- Predict's mark also keeps the first event. A later analysis of predict's map removes the map and journal but leaves the mark. The N8 line then tells the user to analyse a map that is gone, and `meshes` exits 2.
- Fix: either
  - keep one journal per event (or a list of events) and carry the chain into provenance and the report, or
  - refuse `--confirm-renumbering` on a renumbered map and ask for all pairs on predict's map.

  In both cases, mark the latest event in predict's record, and add P5 as a test.

**Minor**
- **m-1 (N2, blocked re-analysis; P1b).** The renumbered map was analysed while blocked (a child's age in both sidecar copies, rule 3.6).
  - The console said "its journal stays and the analysis records the renumbering". Then the blocked removal (cli.py:795-797) deleted the journal.
  - With the sidecar restored, the next analysis said the journal "is not there" and wrote `labels_renumbered_from_scan: false` for the renumbered map. The report says nothing.
  - Deleting the journal is a recorded open decision (m5). The false console line and the false provenance afterwards are not recorded.
  - At cli.py:464-466 the analysed file is known to be the renumbered map, so record it as renumbered with the journal missing.
- **m-2 (N1/N3, first pass; P2, 2 of 2 seeds).** 42↔43 confirmed in a lower jaw with 38 impacted and 48 erupted.
  - The journal and the analysis provenance say `jaws_with_doubtful_scan_side: ["lower"]`: the first pass has no eruption record, so 38 counts as lacking.
  - `fusion.json` says lower `given_fits_better`. The report has no "Зміну підтверджено…" line, because report.py:443 recomputes from the final fusion.
  - The console prints the first pass's "lower … cannot be told (… lacks 38 …) – its teeth are limited", which the outputs do not do.
  - This errs on the safe side, but the documents disagree. If the doctor decides S3 as "refuse", such jaws would be refused wrongly.
  - Fix: have the report use the record's list, or update the record after the final fusion. Label the first-pass console lines as such.
- **m-3 (N2, old record; P3).** Records written by main have `superseded_by` without an event.
  - With the renumbering in another folder, the analysis there removes the map and journal but leaves the mark, because predict.py:484-485 requires the same folder.
  - The N8 line then misleads and `meshes` exits 2 naming a missing file. The README's "запис predict більше не каже…" does not hold here or in S-1.
  - Records with the event work in another folder.
- **m-4 (N2; P1 i).** A copy of the renumbered map analysed into a folder without its journal gets `labels_renumbered_from_scan: false`, no record and no console line. This predates the stage. Fix: put the renumbered map's digest in predict's mark, or write "unknown".
- **m-5 (N5 residual; P4).** `14.03.92`, `31.12.95` and `209.104.2` pass SEG_VERSION (fusion.py:233), and `dental-seg/14.03` passes SEG_SCHEMA. A dd.mm.yy date in a hand-edited or foreign document reaches both fusion files. Fix: allow-list dental-seg's versions, or drop the version.
- **m-6 (N1 wording).** The README, H04/H35, the docstring and the record describe the residual as the mirrored scan's set "equal to the CBCT's". In X1b (d) the mirrored scan passes 3/3 although the sets differ.
  - The real class: the scan and the CBCT each lack a tooth the other has, on opposite sides, while every tooth they share has its partner in the scan.
- **m-7 (N11 not done).** `wt_land`, branch `wip/ct-land-stages2-5`, commit `3794c9b`, holds the only committed version of `packages/dental-ct/docs/reviews/evidence/2026-11-18-stages2-3/review.md`.
  - Lines 123, 124 and 128 still hold my first review's person-like name with a card number, the card number with a 2024 date, and the card-like file name.
  - The record says every evidence copy was replaced.
- **m-8 (test gaps).** 11 survivors, listed below.
  - The one that matters is R9: nothing pins cli.py:786. Without that guard, a blocked analysis would carry the renumbering's tooth numbers into its provenance (rule 3.6).
  - Next is R1: the test uses a hand-written eruption record, so "any eruption entry counts as below the plane" goes unnoticed.

### Mutants (22: 1 control, 6 re-runs, 15 new; 10 killed, 11 survived)
| Group | Killed | Survived |
|---|---|---|
| My round-2 survivors (6) | NS3, NS4, NS6, NJ1, D2n, D3n | — |
| N1 rule (4) | R2 (only partners missing from the CBCT count), R3 (exception for any subset), R4 (`possibly_mirrored` kept) | R1 (`below_plane` = any eruption entry) |
| N1 words (3) | — | R5 (report omits the teeth), R6 (report's reason text), R7 (console omits the teeth) |
| N2 (7) | R19 (whole journal, with the doctor's ID, in the record) | R9 (blocked analysis keeps the carried record), R10 (no journal → recorded as renumbered), R11 (removed map not passed on), R12 (old record: any folder), R13 (journal's event not used), R18 (record without its doubtful jaws) |
| N4 (1) | — | R31 (a document with no jaw flags every jaw) |
| Control R0 (comment) | — | passed, as it should |

No survivor is equivalent. R2 shows that my own round-2 wording, if narrowed to partners missing from the CBCT, would miss the mirrored partial scan. The author's broader rule is right. The P5/P1b/P2/P3 probes rendered the N1 report and console wording correctly, so R5–R7 are gaps in the tests only.

### Not checked
- The full suite, the slow test and the torch tests. The record's file-by-file runs were not re-run; only my mutants' targeted tests ran.
- Real scan/CBCT pairs, and documents produced by dental-seg itself.
- The landing tree beyond the evidence file, and stages 4–6.
- Visual report rendering.

Everything is in `/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/review2/recheck2/`:
- Experiments: `exp/x1_r3.py`, `exp/x1b_r3.py`, `exp/cmp_x1.py`, with output in `out/x1.jsonl` and `out/x1b.jsonl`.
- Probes: `probe/packages/dental-ct/tests/test_review3_probes.py`, with output in `out/probes.jsonl`, `out/probes.log` and `out/probes1b.log`. The first P1 failed by design (no sidecar means the source check refuses), so P1b replaced it.
- Mutants: `mut/mutants3.py`, `mut/run_mut2.py`, results in `out/mut.jsonl`.

Nothing new for memory.
