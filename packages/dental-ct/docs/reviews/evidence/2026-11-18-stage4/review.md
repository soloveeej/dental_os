# 1 handbacks: ['2026-11-18T01:57:39.291Z']


######## 2026-11-18T01:57:39.291Z
## message
## Review 3: dental-ct stage 3 (P1-07, P1-08, P2-12), f8c93d3 + d6289aa

**Scope.** I reviewed `wip/dental-ct-stage3` at d6289aa. That commit is f8c93d3 plus the report.py fix that was uncommitted when I started. I checked that d6289aa's `packages/dental-ct` is byte-identical to my snapshot. Everything ran on `git archive` snapshots under `/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/review3/` (`snap/` = f8c93d3, `snapfix/` = d6289aa), using synthetic phantoms only. Nothing in the repository was written.

`report.md` was **not** written: the harness refused the write ("Subagents should return findings as text"). This message is the report. Evidence logs and scripts are in that folder.

### Verdict: 1 critical / 1 serious / 6 minor (+1 issue at f8c93d3 that d6289aa resolves)

---

### C1 (critical): the canal surface is still exported, inside `<ID>_mandible.stl` (P1-08 / R-SEG-13 not met)

**Cause.** `src/dentalct/mesh.py:100` does `m = (solid == v) if L.is_tooth(v) else (arr == v)`. Each bone is meshed from its own label value only, so canal voxels are holes in the bone mask. Marching cubes then writes the canal's wall into the mandible STL as a tunnel. This applies to 3, 4 and 92, and in v2 maps also to 102–105. By the same mechanism 101 would leave a tunnel in the maxilla (not run).

**Effect.** BT-94's wording ("no canal file") is met. R-SEG-13 ("the canal surface (STL, PLY) is not exported at all") and hazards H01/H33 are not. The claims in mesh.py:3-5 and README.md:286-288 ("no canal surface in any mode") are false.

**Evidence** (default phantom, spacing 0.6; scripts in `review3/scripts/`):
```
canal_tunnel.py:  mandible STL vertices within 2.0 mm of the canal centre line: 2499 of 29990
                  (canal voxels given to the mandible: 46 of 29989); no file named canal
canal_section.py: 10 of 10 slices perpendicular to canals 3/4 -> "loops around the canal centre: 2 -> a tunnel,
                  inner loop equivalent diameter 1.92-2.13 mm"; with the canal voxels given to the mandible: 1 loop
canal_tunnel_classes.py: unsided canal (92) 2499 of 29990 vs 46; incisive canal (103) inside the mandible 324 vs 0
```

**Fix.**
- Mesh each bone from the bone plus the canal classes it contains: mandible ← {1, 3, 4, 92, 102, 103, 104, 105}; maxilla ← {2, 101}.
- Fill only canal voxels enclosed by the bone (e.g. within a 1–2 voxel dilation), so no tunnel and no canal-shaped bump remains.
- Add a test that slices the phantom's mandible STL along the canal line and fails on a tunnel.
- Correct the docstring and README.
- Do not close P1-08 until this is done.

### S1 (serious): the new tests do not pin the requirements, and 12 of 31 mutants survive (table below)

- **Canal list is circular.** `tests/test_audit_17_11_outputs.py:107` builds its class list from the module's own `NO_SURFACE`. Dropping a class from `NO_SURFACE` also drops it from the test, so M19–M21 survive. BT-94 therefore does not protect classes 92, 101, 103, 104 and 105.
- **Validation compared with itself.** Line 51 compares the outputs with `PV.VALIDATION`, the constant under test. M06 (`uncertainty_intervals` flipped to true) passes. Refusal of `uncertainty_intervals: true` (M05) and of a block missing one key (M04) is untested.
- **Untested behaviour.** Nothing checks:
  - the blocked report's notice (M18, BT-126);
  - the planner's `qa.numbering_checks` (M10);
  - the changed `meshes` pre-check (M27).

**Fix.**
- Spell the expected values out in the tests: `{3, 4, 92, 101, 102, 103, 104, 105}` and the literal validation block.
- Add `require()` cases for `uncertainty_intervals: true` and for a missing key.
- Assert the notice in a blocked report.
- Assert `qa.numbering_checks` in the P1-12 planner test.
- Add the two `meshes` scenarios from checklist item 4 as tests.

### Minor findings

**M1. `withdraw_numbers()` drops `qa.checks_not_run` from segmentation.json.**
- `predict.py:360` replaces the whole `qa` with `{dentition, orientation}`. After a late block (analyze, confirm-age, migrate), the field that predict.py:271 now writes is lost.
- Evidence, `scripts/withdraw_qa.py`: `before: ['checks_not_run', 'dentition', 'orientation']` → `after: qa keys ['dentition', 'orientation'] | validation kept: True`.
- Fix: keep `checks_not_run`, and add `validation` when an older record lacks it.

**M2. fusion.json has `validation` but no QA state.**
- The acceptance asks for "QA state in every JSON". `fusion.py:859-869` writes no `qa` block.
- Fix: add `"qa": planner_qa(analysis)` or the same subset.

**M3. A blocked planner file can name tooth numbers and sides.**
- `pipeline.py:303-304` copies `numbering_checks` whatever the block, and the blocked branch at :323 uses it.
- `is_blocked()` explicitly accepts results "whose checks did not clear it" (the m6 case).
- Evidence, `scripts/blocked_qa_leak.py`: `status: not_assessable | teeth in file: False | qa: {..."numbering_checks": [{"kind": "side", "tooth": 47, "side": "left"}]}`.
- Only reachable through library calls; the CLI decides the block before the numbering checks run.
- Fix: no `numbering_checks` in the blocked branch, plus a test.

**M4. `require()` edge cases** (`provenance.py:117-122`; evidence `scripts/require_edges.py`).
- `for_clinical_decisions: 0` is accepted.
- Extra keys that claim more (e.g. `approved_for_surgical_guides: true`) are accepted.
- A list as `validation` crashes with `TypeError` instead of `ProvenanceError`.
- Fix: refuse a non-dict, require `set(val) == set(VALIDATION)`, and compare type as well as value.

**M5. Removing an earlier version's canal STL** (`mesh.py:88-95`).
- What works: it uses this study's exact names, another study's file stays (tested), and a link is not followed.
- Gaps:
  - (a) A linked or outside `meshes` folder is followed; `predict.remove_meshes` (predict.py:418, review m7) refuses that.
  - (b) It cannot tell its own old file from a doctor's file saved under the same name (e.g. 3D Slicer "Save"). Check that the 80-byte header starts with `dentalct ` before deleting.
  - (c) A link named like a canal STL is kept silently; log it.
  - (d) Folders where meshes are not regenerated keep their old canal STL.

**M6. Documentation.**
- **Extension presented as required.** README.md:286-288 and mesh.py:3-5, 19-20 present the extension (incisive, lingual and nasopalatine canals, mental foramen) as required by R-SEG-13 / Q7 a. R-SEG-13 names only the mandibular canal; 92 is that canal.
  - I see no safety problem with the extension: it is conservative, aligner planning does not need these surfaces, and no model produces 101/102.
  - It is the author's reading, though, and should be recorded for the doctor (with Л-6).
  - The same H33 logic could cover pulp surfaces (guided endodontics); that is the doctor's call.
- **Refusal claim too broad.** README.md:290-293 says an export "without it or with other values is refused" for all five JSON files. Only the planner exports call `require()`; segmentation.json and fusion.json are written unchecked.
- **Old file name.** The README does not say that scan-frame files written before this change still carry `planner_export.v1`.
- **State section not updated.** It does not record stage 3, or that Л-3 is pending: the planner file is still written, with the marking, although approved R-REV-12 / BT-125 say it should not be formed before full review.
- **`volume_reviewed: false`** states as fact something v0 cannot know. Document it as "no tracked full review (R-REV-12)" or rename it (e.g. `volume_review_tracked`).
- **Help text.** The `meshes` help (cli.py:1317) does not say that canals get no surface.

### R1 (resolved by d6289aa)
- At f8c93d3, the blocked report contained "(R-REV-12)", and the leak checker reads "12" as a tooth number.
- On the f8c93d3 snapshot, `test_dentition test_orientation test_fusion test_v0_fixes test_report test_audit_17_11_outputs -m "not slow"` gave **9 failed, 170 passed**. All 9 were `AssertionError: ('…report.html', ['12'])`.
- d6289aa removes the ID from VALIDATION_HTML (report.py:768, used at :454 and :825). The same 9 tests then **pass** (`9 passed in 50.02s`, `run_snapfix_9.log`).
- The fix is right. Per M18, though, no test would notice if the notice itself disappeared.

---

### Checklist answers

1. **Validation state in every JSON.** segmentation.json, analysis.json, planner.json (normal and blocked), planner_scan_frame.json and fusion.json all carry `validation`.
   - The values are accurate and invent nothing: no interval exists anywhere in v0 output, and there is no validation record. See M6 on `volume_reviewed`.
   - Outputs without it are records, which is acceptable: renumbering.json (the doctor's journal), sidecars, the orientation/age/phantom records, and training or evaluation files.
   - `require()` refuses a missing block, a missing key or a different value on all three planner paths: pipeline.py:327 (blocked), :375 (normal), fusion.py:765 (scan frame), with the analysis checked first at :316.
   - No CLI path bypasses it: cli.py:668 runs before analysis.json, the fusion step and the report. Gaps: M1, M2, M4.
2. **`qa` block.**
   - Normal studies: status, the 8 checks not run, dentition type, orientation status, and failed numbering checks.
   - Blocked studies: no numbers or sides through the CLI; see M3 for the library path.
   - `numbering_checks` holds no coordinates, so copying it into the scan-frame file mixes no frames.
3. **Report text** (both builders) is accurate. It appears once at the top of the page. If R-REV-12's "on every page" means printed pages, it needs a print header or footer.
4. **Canal surfaces.**
   - No path writes a file named after a canal. The only per-structure writer is `export_meshes`, used by `predict --meshes`, `run --meshes` and the `meshes` command. Fusion STL are teeth only, and there is no PLY writer. See C1 for the mandible.
   - Removal of old files: see M5.
   - The `meshes` pre-check change is safe, because the checks after it still decide (`scripts/meshes_precheck.py`, orientation confirmed, adult):
     - A, no teeth and canal 92: exit 2, 0 STL. Rule 3.6 refuses it, since `ADULT_BLOCKING` includes `no_teeth`.
     - B, numbered map whose canal has no side: exit 0, 34 STL, no canal STL. This is new behaviour; the old pre-check refused it.
5. **Rename.** Nothing in the repo still expects `planner_export.v1` for the scan-frame file. Tests and the migrate.py docstring are updated. The v3 spec converts v0 planner files by file name, and `planner_export.v2` covers both files through its `frame` field. Only files already written keep the old name.
6. **Mutants:** table below.
7. **Nits.**
   - The VALIDATION field names differ from the v3 schema's (`segmentation.sirona_validated`, `registry_status`).
   - STL headers carry no "not validated" mark.
   - Several lines exceed 120 characters: provenance.py:4 (191), :7 (155), pipeline.py:302 (124).

### Mutants (copies of d6289aa, each pytest under the shared flock, `timeout 900 nice -n 10 -x`)

Baseline: the 9 tests below pass on d6289aa (`9 passed in 93.17s`).
- NEW = test_audit_17_11_outputs.py (4 tests)
- BLOCK = test_dentition::test_block_leaves_no_tooth_number_anywhere (2 cases)
- ORI = test_orientation::test_unconfirmed_orientation_leaves_no_number_and_no_side
- FUS = test_fusion::test_fusion_recovers_transform
- P112 = test_audit_17_11::test_a_number_on_the_wrong_side_reaches_the_flags_the_report_and_the_planner

| id | mutation | tests | result |
|---|---|---|---|
| M01 | stamp() without validation | NEW | killed |
| M02 | require() as before the change | NEW | killed |
| M03 | require(): wrong values not checked | NEW | killed |
| M04 | require(): block missing one key accepted | NEW | **survived** |
| M05 | require(): uncertainty_intervals not compared | NEW | **survived** |
| M06 | VALIDATION uncertainty_intervals = True | NEW | **survived** |
| M07 | VALIDATION volume_reviewed = True | NEW | killed |
| M08 | CBCT planner (normal) without qa | NEW | killed |
| M09 | CBCT planner (blocked) without qa | NEW | killed (unlocked first attempt was OOM-killed = not run; rerun under the lock) |
| M10 | planner_qa drops numbering_checks | NEW+P112 | **survived** |
| M11 | planner_qa checks_not_run empty | NEW | killed |
| M12 | planner_qa status None | NEW | killed |
| M13 | scan-frame qa None | NEW | killed |
| M14 | fusion.json without validation | NEW | killed |
| M15 | segmentation.json without validation | NEW | killed |
| M16 | segmentation qa without checks_not_run | NEW | killed |
| M17 | normal report without the notice | NEW | killed |
| M18 | blocked report without the notice | NEW+BLOCK+ORI | **survived** |
| M19 | NO_SURFACE without 92 | NEW+ORI | **survived** |
| M20 | NO_SURFACE without 105 | NEW | **survived** |
| M21 | NO_SURFACE without 101/103/104 | NEW | **survived** |
| M22 | NO_SURFACE without 3 | NEW+ORI | killed |
| M23 | canal values not filtered | NEW+ORI | killed |
| M24 | old canal STL not removed | NEW | killed |
| M25 | every study's canal STL removed | NEW | killed |
| M26 | canal-named symlink unlinked | NEW | survived (benign) |
| M27 | pre-check refuses 92 again | NEW+ORI | **survived** |
| M28 | pre-check removed | NEW+ORI | survived (the later checks still refuse) |
| M29 | scan-frame named planner_export.v1 again | NEW+FUS | killed |
| M30 | no require() on the scan-frame planner | NEW | survived (redundant guard) |
| M31 | VALIDATION state "validated" | NEW | killed |

**19 killed, 12 survived.** Results are in `review3/mutants.tsv` and `review3/mut/*.log`.

### Not checked
- The full suite, run with one pytest at a time on a shared, OOM-prone machine. Not run: test_age_rules*, test_audit_17_11 (except one test), test_schemas, test_postprocess and the slow tests.
- Real CBCT data, and how a planner or guide-design tool displays the mandible STL (inferred from the geometry).
- Behaviour on macOS's case-insensitive file system.
- The audit text and the project's claude/*.md notes, which I cannot access here; I used the translation in the brief.

Nothing new for memory.
