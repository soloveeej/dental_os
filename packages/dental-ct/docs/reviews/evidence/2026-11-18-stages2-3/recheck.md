> Before it was committed, the synthetic identifiers of the reviewer's probes in this report were replaced with the repository's convention (a word prefix and years 2090-2099; root CLAUDE.md, rule 4). Nothing else changed.

## Recheck of dental-ct stages 2–3 (`wip/dental-ct-stage2` at `76f1129`)

### Verdict
**Not ready for main.** Most findings are fixed in code and pinned by tests. Two new serious problems remain, plus 10 minor ones.

- **Mirror check:** it reports `given_fits_better` for a mirrored scan when the scan and the CBCT hold different teeth on the two sides (6/6 runs). The jaw is then exported unlimited, and the README calls that state "перевірено".
- **Stale cleanup (m5):** it deletes the journal of a renumbering that is still in use, and it leaves behind files made from a renumbering it removed.
- **Mutants:** 64 plus 1 control. 55 killed, 9 survived. Two survivors (H3, B4) are equivalent and I agree with the author's reasoning; the other 7 are test gaps. All 17 of my earlier non-equivalent survivors whose anchor still exists are now killed.

I wrote nothing to the repository or any worktree: `wt_s2` is clean at `76f1129`, and my snapshot's `src` is identical to the worktree. Every pytest and phantom run used a copy, under the shared lock, with `MALLOC_ARENA_MAX=2` and a `--basetemp` in my folder. Mutant copies were deleted after each run.

### Per finding

| # | Status | Code (76f1129) | Test that pins it | Notes |
|---|---|---|---|---|
| S1 | fixed | fusion.py:196-200 (`_with_faces`), 498-507, 938-940 | `test_a_crown_without_faces_neither_switches_the_mirror_check_off_nor_writes_nan` | Mutant NH8 killed |
| S2 | partly | fusion.py:510-553 (margin 543, decision 547-552, copy that does not register 532-534); limits at 776-778, 834-837 | `test_the_mirror_check_says_when_it_cannot_tell`, `test_a_mirrored_copy_that_does_not_register_leaves_the_check_undetermined`, `test_a_mirrored_scan_is_flagged_and_its_jaw_limited` | NH1/3/4/5/7/11/12/13, H5n, H7n killed. Report reasons correct. "No crown to compare" is unreachable in practice: registration needs at least 3 crowns, all of which get fits. New finding N1 |
| S3 | partly | cli.py:617-636; report.py:430-434 | `test_a_confirmed_renumbering_is_applied_journalled_and_reported` | NJ4, NJ5 killed. Gap N3 |
| S4 | fixed in code | pipeline.py:239-250 | `test_a_tooth_on_the_wrong_side_is_not_measured_to_the_canal_of_its_number`, `…keeps_no_possible_contact…` | NS1, NS2 killed. NS3 (the "upper below lower" case) and NS4 (eruption-canal relation of a wrong-side tooth: the third molar near the nerve) survive, so both are untested |
| S5 | fixed | structures.py:309-360; findings.py:283-299 | `test_an_implant_site_without_its_canal_has_no_distance_and_no_length`, `test_an_upper_implant_site_without_its_sinus…`, `test_a_sinus_the_segmentation_did_not_find_flags_the_study` | NS5/7/8, rS6 killed. NS6 (reason when only the canal without a side exists) untested. Cosmetic: with approved parameters the report cell for a not-assessed length shows "—", not «н/в» (report.py:646) |
| S6 | fixed | cli.py:604-610 | `test_a_confirmed_change_the_recheck_blocks_writes_nothing_with_numbers` (C7), `test_a_confirmed_change_whose_map_fails_the_orientation_check_is_blocked` (C6) | rC6, rC7 killed |
| m1 | partly | fusion.py:217-226, 292-311 | `test_a_document_s_free_text_never_reaches_the_outputs`, `test_the_vocabulary_is_dental_seg_s` | ND4–9, ND13, NH10, D1n killed. Residual N5. D2n/D3n survive: no test has units and scale that disagree |
| m2 | fixed | fusion.py:924-936 | `test_a_scan_that_does_not_read_is_named_by_its_place_only` | ND10, ND11 killed |
| m3 | fixed | fusion.py:279-290 | same free-text test (its malformed-document loop) | ND5, ND6 killed |
| m4 | fixed for files | cli.py:633-635 | `test_the_journal_names_the_doctor_the_outputs_do_not_and_a_later_run_removes_it` | NJ7, NJ8 killed. The console still prints the ID (cli.py:615), as confirm-orientation does |
| m5 | partly | journal before map cli.py:633-636; stale removal cli.py:639-646 | same test | NJ2 killed. NJ1 (journal written after the map) survives, although the record says the order is tested. NJ3 (guard that keeps the analysed map) survives. Regressions: N2 |
| m6 | fixed | cli.py:666-673 | same test | NJ6 killed |
| m7 | fixed | report `KEY_UK` | the S4 test (asserts the words) | |
| m8 | fixed | postprocess.py:428-431 | `test_a_number_on_the_wrong_side_reaches_the_flags_the_report_and_the_planner` | |
| m9 | fixed | fusion.py:664-677 | `test_renumbering_refuses_merged_pulps_split_labels_and_other_targets` | NR1, NR2 killed. `split` refuses a label with any stray island; there is no size floor, but it fails safe |
| m10 | recorded as the doctor's decision | help text cli.py:1255-1256; README | — | |
| m11 | partly | fusion.py:784-788, 846-851 | E2 test (asserts `teeth.17` scan_numbering, `teeth.16` scan_crown) | NM1, NM2 killed. Residual N6 |
| m12 | fixed | KD-tree distances | `test_a_lower_tooth_is_measured_to_the_canal_of_its_side` | |

### New findings

**Serious**

**N1. The three-way rule passes a mirrored scan when the tooth sets differ.** The rule decides by which orientation's crowns land on CBCT tooth surfaces, so a difference between the two tooth sets outweighs anatomy.
- Probe X1b used the default phantom with CBCT label 14 removed (a segmentation miss, or an implant crown placed after the CBCT). Three poses each:
  - (a) full scan without 24: the mirrored scan came out `given_fits_better` 3/3 (0.139 vs 0.335 mm, margin 0.137) and the true scan `mirrored_copy_fits_better` 3/3.
  - (b) partial scan 11–17 and 21–23: the same, 3/3 each.
  - Control (full scan): `undetermined` 6/6.
  - No numbering disagreements appeared, so nothing else signals the problem.
- The mirrored jaw is exported with no `registration` limit, and nothing is said. README:536 calls this state "перевірено".
- Case (a) cannot be separated by any rule on tooth sets: it looks exactly like a correct scan of an unchanged mouth. Case (b) can.
- Fix:
  - Make the result `undetermined` when the scan lacks a crown the CBCT has while it has that crown's contralateral partner (partial coverage, or a tooth present in one dataset only), leaving out teeth the analysis marks unerupted. This keeps the 22-missing-in-both signal.
  - Describe `given_fits_better` as "no sign of mirroring", never as verified, in README, record and report.
  - Record case (a) under H04/H35.
  - Add X1b as tests.

**N2. The m5 stale cleanup removes too much in one case and too little in others** (cli.py:639-646). Probes A, B, C and C2:
- **(A)** Re-analysing the renumbered map in its own folder (`analyze --labels <ID>_labels_scan_numbering.nii.gz --out <same folder>`) deletes that map's journal. The console says "…removed: this analysis keeps the CBCT numbers", which is false. The analysis records no renumbering and has `labels_source: edited_after_model`. The R-REV-04 record is lost while the change it records stays in use.
- **(B)** After a later analysis without confirmation, predict's `segmentation.json` keeps `superseded_by` pointing at the deleted map. `dentalct meshes` on predict's map then exits 2 with "take …_labels_scan_numbering.nii.gz", a file that no longer exists.
- **(C)** After `run --confirm-renumbering --meshes` and then `analyze` without confirmation, `meshes/<ID>_tooth_12.stl` from the renumbered map stays. It is the tooth the analysis now calls 13 (centres 7.4 mm apart).
- **(C2)** Without `--scan`, `fusion/<ID>_planner_scan_frame.json` from the renumbered run stays unchanged. Its provenance names the renumbering event, whose journal is now deleted.
- Fix:
  - Compare digests. If the analysed map equals the journal's `labels_scan_numbering_sha256`, keep the journal and carry the renumbering into provenance.
  - Otherwise remove everything made from that renumbering (the fusion files and meshes of that event) and clear `superseded_by`. Alternatively, refuse to analyse a superseded map without re-confirming.
  - Add tests for A, B and C.

**Minor**

- **N3 (S3 gap).** A jaw flagged only by dental-seg, with the geometry saying `given_fits_better`, gets a confirmed change recorded with `jaws_with_doubtful_scan_side: []` and no console line. The report says the jaw is doubtful (probe D). The cause is that cli.py:621 tests only `state`. Use `possibly_mirrored or state != "given_fits_better"`, as report.py:406-412 does.
- **N4.** dental-seg's flag is applied per scan path, not per document's jaw (fusion.py:937, 963). With one folder holding both jaws, a flag on the upper document marks the lower jaw too, and the report says "так позначив dental-seg" for it (probe G). Read the document's `jaw` field.
- **N5 (m1 residual).** `schema` and `producer.tool/version` pass any code-like string (fusion.py:297-300). Probe F found `card20910042`, `Testsurname2091` and `card-2091-0042` in `fusion.json` and the scan-frame planner. README:54-56 and 531-532 say only dental-seg codes reach the outputs. Fix: pin `schema` to `dental-seg/<n>.<n>`, the tool to a known set, and the version to a version pattern.
- **N6 (m11 residual).** When a jaw's registration fails (2 crowns), all its CBCT teeth are absent from the scan-frame planner and no reason is given (fusion.py:774-775; probe E). Partial 4-tooth scans hit this too.
- **N7.** The record (line 34) says a refused renumbering exits with code 2. It exits with 1, because `SystemExit` is raised with a message (cli.py:603). The tests do not assert the code.
- **N8.** Analysing predict's superseded map in another folder gives no warning (probe A2). This was there before this stage.
- **N9.** Test gaps, from the real survivors:
  - NS3, NS4 (S4)
  - NS6 (S5)
  - NJ1, NJ3 (m5)
  - D2n, D3n (units versus scale)
- **N10.** The record says `test_audit_17_11.py` has 26 tests; it has 32.
- **N11.** The evidence copy of my first review in `wt_land`'s evidence folder (`review.md`, uncommitted) contains realistic synthetic identifiers I used in probes: a person-like name with a card-like number and two card-like numbers outside the 2090-2099 convention. Replace them with the repo convention (word prefix, years 2090–2099) before committing.
- **Cosmetic:** the report shows "—" rather than «н/в» for a not-assessed implant length (see S5).

### Mirror rule on my e1/e13 cases (X1, 82 runs)
No mirrored scan came out `given_fits_better`, and no true scan was flagged.

| Case | True scan | Mirrored scan |
|---|---|---|
| Phantom with 22 missing, upper jaw (4 poses) | `given_fits_better` | `mirrored_copy_fits_better` |
| Same, with 8 teeth moved 0.6 mm / 4° | same | same |
| Same, with 0.1 mm noise | same | same |
| Same, partial front scan of 5 teeth | same | same |
| Symmetric arches, e13 (a) and (b), moved teeth | `undetermined` | `undetermined` |
| Partial 4-tooth scans | registration error, so no fusion | registration error, so no fusion |

The handedness check costs about 0.5 s per jaw. The only failures are the tooth-set cases in N1.

### Mutants (64 plus 1 control; 55 killed, 9 survived)

| Group | Killed | Survived |
|---|---|---|
| My reruns (19) | rF5, rF6b, rF7, rD4, rD7, rB1, rB5, rB6, rB9, rP4, rP5, rC2, rC3, rC6, rC7, rC8, rS6 | rH3, rB4 (both equivalent) |
| Counterparts of removed anchors (5) | H5n (margin ×2), H7n (report warns on every jaw), D1n (deferred reason alone) | D2n (units unchecked), D3n (scale unchecked) |
| Mirror rule (11) | NH1, NH3, NH4, NH5, NH7, NH8, NH9, NH10, NH11, NH12, NH13 | — |
| Scan document (9) | ND4–ND11, ND13 | — |
| S4/S5 (8) | NS1, NS2, NS5, NS7, NS8 | NS3, NS4, NS6 |
| Pairing (2) | NM1, NM2 | — |
| Journal, stale files, meshes, ID (8) | NJ2, NJ4, NJ5, NJ6, NJ7, NJ8 | NJ1, NJ3 |
| Pulps and splits (2) | NR1, NR2 | — |

Control rK0 passed as it should.

### Not checked
- The full suite, the slow test and the torch tests. The record's "879 passed" was not re-verified.
- Real scan/CBCT pairs. The mirror rule's margin was tried on phantoms only.
- Stages 4–6 and the landing tree.
- Visual report rendering, and the report in research mode.
- Dental-seg 2.0 documents produced by dental-seg itself; I used hand-written ones.

Everything is in `/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/review2/recheck/`:
- `exp/x1_mirror_rule.py`, `exp/x1b_tooth_sets.py`, with output in `out/x1.jsonl` and `out/x1b.jsonl`
- `expcopy/packages/dental-ct/tests/test_review2_recheck.py` and `test_review2_recheck2.py`, with logs `out/x2.log` and `out/x3.log`
- `mut/mutants2.py`, `mut/batch_worker.py` and the results in `mut/log.jsonl`

Nothing new for memory.
