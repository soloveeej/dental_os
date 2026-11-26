# Recheck of dental-ct stage 6 fixes (`f7da4dd..42d8290`, branch `wip/dental-ct-stage6`)

I worked read-only. `git -C /home/claude/wt_s6 status` is clean and HEAD is still 42d8290. All work is under `/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/review6/recheck/` (a `git archive` snapshot is in `trees/42d8290`). Every pytest, phantom analysis and probe ran as its own process under its own acquisition of the shared lock, with `MALLOC_ARENA_MAX=2`, the copy's `src` first and `DENTALCT_CONFIG` set to the copy's configs. I wrote no report file, because my rules forbid it; this message is the report.

## 1. Verdict

**Not ready for main yet, but close.**
- No blocker is left. B1 and S1–S4 are fixed, and M1–M7 are fixed or accepted.
- Every baseline test I ran passes. The phantom outputs change only where the fixes intend.
- **One new should-fix needs a decision before landing (N1).** For two teeth that do not touch, the "contact" now falls onto their roots. On the phantom, pair 41–31 reads contact-to-crest **0.3 mm**, with no reason, in both research and clinical outputs. Either fix it, or record it in "Відкрите" and mark the value.
- Everything else below is minor and can follow.

## 2. Per finding

| Finding | Status | Pinned by | Notes |
|---|---|---|---|
| **B1** | Fixed | `tests/test_audit_17_11_places.py::test_tad_depths_need_the_crest` | My L1 (B1 undone) is killed there; `test_v0_fixes.py::test_tad_distance_is_as_measured` alone would not catch it. Phantom: TAD sites 13–12, 22–23 and 37–38 have every level null with `dependency:contact_to_crest_mm`, suitability null, and the verdict record kept. A pre-existing silent path remains: `structures.py:392` (`if "contact_point" not in idd: continue`). |
| **S1** | Fixed (residuals in N1, N3) | `test_audit_17_11_places.py`: `::test_the_contact_is_measured_from_its_lower_edge[4 cases]`, `::test_a_retained_tooth_between_the_crowns_is_no_contact_of_the_pair`, `::test_a_root_s_closest_point_lies_on_the_mesial_root_of_two_alike` | My S1o5 and S1o6 are killed. Answers to your four questions are below the table. |
| **M4** | Fixed; leaving the walk direction open is honest | `::test_a_walk_to_the_crest_that_meets_a_tooth_again_gives_no_number` (re-entry); `test_v0_fixes.py::test_a_contact_in_bone_or_no_crest_below_it_is_not_assessed` (never leaves the tooth, phantom 13–12/22–23) | My M4o1 (guard sees only the pair's own teeth) is killed by the synthetic test. My M4o2 (drop "never leaves") is killed only by the phantom test. More below. |
| **S2** | Fixed | `test_metamorphic.py::test_restorations_inventory_frames_qa_and_flags_are_the_mirror_s[pending/approved]` | X3, my X4 (frame origin +0.5 mm) and my X5 (possible-contact flag raised on the patient's left only) are all killed in both parameter sets. X1 passes the mirror tests (14 passed), as the docstring and README now state, and is killed by `test_audit_17_11.py::test_a_lower_tooth_is_measured_to_the_canal_of_its_side`. Pair flag: see below. |
| **S3** | Partly — every item I listed is fixed; holes in the new rule remain (N2) | `test_numbers_registered.py`: `::test_no_unmarked_integer_in_slices_arithmetic_or_class_bodies` (R1, R3 killed), `::test_no_unregistered_number_in_any_module` (R7 killed), `::test_the_moved_numbers_are_parameters`, `::test_a_float_volume_is_stored_as_integers_only_when_every_slice_holds_integers`, `::test_a_dicom_export_is_refused_however_many_other_files_come_first` | The new registry keys and records have start values equal to f7da4dd's literals, checked one by one, all `pending`/`verify`. The −1000/0 copies now come from `default_reference(P)`. Answers to your questions are below the table. |
| **S4** | Fixed | `test_audit_17_11_verdicts.py::test_the_device_s_resolution_counts_as_the_floor_does` | `round(max(floor_mm, device_phantom_mm), 2)` is a sound lower bound: rounding is monotone and every case's limit is at least that maximum. One nit: N5(a). |
| **M1** | Fixed, verified | `test_packaging.py::test_the_install_s_record_finds_its_configs_under_any_prefix`, `::test_the_source_tree_comes_before_an_installed_copy` (K1 killed) | Offline `pip install --prefix <pfx> --no-deps --no-build-isolation --no-index` now works. From an unrelated folder, `config_dir()` returns `<pfx>/share/dental-ct/configs` and `dentalct check-config` prints `ok: <pfx>/share/dental-ct/configs`. The system Python's own dental-ct was untouched (pip: "Not uninstalling … outside environment"). |
| **M2** | Fixed | `test_traceability.py::test_what_the_script_finds_on_a_tree_of_its_own` | Counts reproduced exactly (`--check` rc 0): v1 22/171 in a test function, 12 only in test files, 12 only in code; BT 5/129; H 0/36, with 3 only in code. T1 and my M2o1 (judge by the innermost function) are killed. The evidence folder is still only promised for the landing commit. |
| **M3** | Fixed, one gap (N4) | Enamel reason: `test_orientation.py::test_a_one_jaw_volume_is_judged_up_down_by_its_grey_values` (O1 killed). Trainer: `test_nnunet_axes.py::test_a_resumed_session_keeps_the_first_settings_and_adds_its_own`. Canal island: `test_postprocess.py::test_a_canal_island_removed_by_a_pending_cut_off_is_recorded`. Papilla record: the v0 contact test and the places tests. | Copying `settings_on_resume` into model.json is untested (my M3o1 survives). |
| **M5** | Fixed | `test_predict_slabs.py::test_slabs_match_a_single_pass_for_a_network_that_sees_its_neighbours[8/16]` | Run with torch 2.15 from the system Python: S5 is killed, and S4 is killed as intended (the context is pinned exactly). |
| **M6** | Accepted | — | All four items are in "Відкрите", plus the pair-flag convention. |
| **M7** | Fixed | — | The author's "14" is right: `git grep -nE "#\s*numeric\s*$"` at 16dada3 gives 14. My "15" was wrong. |

**S1, your questions:**
- **Mirror invariance:** invariant by reading. The arch is sampled symmetrically about its vertex, and `s` is measured from the incisors' midpoint, so |s| and the buccal offset (+ outside on both sides) do not change under the mirror. Heights along a mirrored direction do not change either. Only the half-voxel tie windows could flip on float noise. In practice the metamorphic tests pass: 14 passed, with parameters pending and approved.
- **Tilted direction:** the chosen row has the right height. With a tilt of 5° or more, the row shrinks towards the end of the lower edge. Probe on a 5 mm patch: 11 points at 0°, 6 at 5°, 2 at 15° and 30°, so the place moves 2.25 mm along the edge, and the walk starts from there. On the phantom, every point of each row gives the same walk result.
- **Mesial choice:** in `relation_to` every piece is made of root voxels, so the chosen piece is always a root's.
- **Whole lowest row, buccal and lingual piece at one height:** the measured height is right (0.8 mm in my probe, the same as for one contact). The reported point lies midway between the two pieces, on 44's wall. That is cosmetic.

**M4, the guard:**
- It handles a start inside the touching crowns.
- The strict `>` is needed; the author's M4d shows that `>=` breaks the clean case.
- It counts every tooth, not only the pair's.
- My probe: tilting the occlusal normal 15° mesio-distally already turns a clean single contact into `walk_in_root`; tilted the other way it reads 0.8 mm. On real scans, "not determined" may therefore be frequent. That is useful input for the direction decision.

**S2, the pair flag:**
- Comparing pair flags by pair is the right test.
- If the code convention is changed: the mesial tooth (smaller FDI position) is side-independent for every pair except 11–21 and 31–41. For those two, no single tooth can be side-independent, so the flag would carry the pair only.
- Leaving it open is acceptable, since both the text and `data.pair` name both teeth.
- A latent fragility: bridges' `abutments` would be compared unreflected. The phantom has no bridge.

**S3, your questions:**
- **R5:** agreed that it passes by design. The trainer cannot read the registry, and `dentalct_settings()` records `num_epochs` in model.json's `training`.
- **`evaluate.py` margin marker:** true; any margin, even 0, gives the same metrics.
- **`mesh.py` crop margin:** right. `max(3, ceil(4σ))` is always at least scipy's kernel radius `int(4σ+0.5)`, so the surface equals the uncropped one, and it is 3 voxels at both σ 0.6 and 0.5. My equivalence run gives an identical mesh.
- **Exempting 2:** not safe as is. Eleven registered integers equal 2, two of them protective (`resolution_limit_mm.voxels`, `orientation_enamel_vote.min_votes`). My S3o1 replaces `float(v["voxels"]) * vox` with `2 * vox` and passes every number test.

## 3. New findings

**N1 — should-fix, decide before landing.**
- **What happens:** `bone.interdental` takes the tied crown pairs from each tooth's surface above its own **crest** (`analysis/bone.py:322–326`), which includes the root between the CEJ and the crest. `lowest_place` (`bone.py:333`) now picks the lowest of them.
- **Phantom 41–31:** the crowns are 0.8 mm apart (`contact_gap_mm` 0.8, `space_mm` 0.8), so they do not touch. There are 52 tied pairs along 7.6 mm of parallel proximal surfaces.
  - The lowest row sits 1.4 mm below **both** teeth's true CEJ (the phantom's ToothSpec; the analysis's own CEJ gives −1.3).
  - `contact_to_crest_mm` is 0.3, with no reason. History: v0 7.5 (a walk through 41's root), f7da4dd 11.4, small field 5.3 → 0.3.
- **The reference does not apply:** Tarnow and M56 measure from the contact point of the crowns; this pair has no contact point. The same can happen on real scans wherever neighbouring labels touch below the CEJ.
- **Not every pair:** every touching pair on the phantom stays on the crowns, 2.3–5.9 mm above the true CEJ.
- **Fix options:**
  - take ties only above both teeth's CEJ (`_cej_t` with its fallback);
  - and/or mark contact-to-crest and the papilla risk as not assessed when the gap is measured (no contact);
  - or record it as open with this example.
- No test catches it.

**N2 — minor: S3 residuals.**
- **(a) Scopes still written as literals:**
  - `analysis/frame.py:87` (`L.position(f) <= 7  # numeric: FDI position`) leaves third molars out of the occlusal plane that every frame measurement uses.
  - `analysis/structures.py:252–253` (`range(1, 8)`) gives implant sites only for missing teeth 1–7. It is a positional argument, which the rule does not read. `:275 if p > 7` is dead code.
  - `qa/dentition.py:54 GERM_POSITIONS = 7` carries a clinical reason in its marker.
  - These are the same kind of decision as `tooth_scope`.
- **(b) Holes in the rule:**
  - Collection literals inside functions are not read (R2 survives).
  - The literal 2 is exempt (S3o1 survives).
  - Negative integer keyword arguments and defaults are not unwrapped (`_counts` takes `-3` as a unary operation, not a constant).
- **(c) Texts that claim more than the code:**
  - The test docstring ("positional arguments … nothing that decides a result") and the README ("там знаки після коми, форми, осі") are contradicted by (a).
  - So is the record's "межі FDI-позицій — тепер записи".
- **(d)** `predict.py:155 rtol=0.01` (the model's grid within 1 %) is the same kind of number as the registered `training_grid.resample_below_factor`.

**N3 — minor: S1 test gaps and fallback.**
- No test pins the buccal tie-break (my S1o1 survives).
- No test pins the apical end for `relation_to` (`structures.py:63`) or root proximity (`teeth.py:457`); S1o2 and S1o3 survive. The test molar's ties are all at one height, and the mirror is symmetric whichever direction is used.
- Without any jaw frame (fewer than 3 crown tips in both jaws, as in small-FOV scans), `lowest_place` falls back to the mean of all pieces. My probe puts a two-rooted molar's closest point in the furcation again (the label there is mandible).

**N4 — minor: M3.**
- Copying `settings_on_resume` into model.json is untested (`nnunet/model.py:297`; M3o1).
- A resumed session that returns to the first session's settings adds nothing, so the record suggests the changed settings ran to the end.

**N5 — nits.**
- **(a)** `params.py:573` still labels the limit "resolution_limit_mm.floor_mm = {floor}" when it comes from `device_phantom_mm`.
- **(b)** The record's list of differing keys omits `suspicion`. TAD 37–38's `possible_contact` disappears together with its levels, in research and small field. This is consistent with B1, but it is not listed.
- **(c)** Under rule 3.6, `predict._without_numbers` (`predict.py:518`) withholds the canal island's pending reason, although it names no tooth.

**Privacy (repo rule 4):** clean. The diff (44 files) and the five commit messages contain only audit and stage dates, literature years, and synthetic names such as `probe` and `slice.dcm`. No IDs and no real filenames.

## 4. Mutants (one or more exact replacements in a copy of 42d8290; each test target is its own locked process)

| ID | Change | Tests | Result |
|---|---|---|---|
| K0 | control (a comment) | numbers | survived (6 passed) |
| R1 | `// 5` for the split's divisor | numbers | killed |
| R2 | `{**island_cutoffs(P), L.MANDIBLE: 300}` | numbers | **survived** |
| R3 | `[:10]` | numbers | killed |
| R5 | `default_epochs = 800` | numbers | survived (by design) |
| R7 | air `-1000.0` in `default_reference` | numbers | killed |
| X1 | lower teeth measured to the other canal | metamorphic; canal-side test | mirror 14 passed (as stated); own test killed |
| X3 | restoration centroid +0.5 mm in x | metamorphic | killed |
| T1 | `H\d{3}`, table regenerated | traceability | killed |
| K1 | installed copies before the source tree | packaging; v0 configs test | killed |
| O1 | enamel vote reason dropped | orientation | killed |
| L1 | B1 undone (`if False:` + `or 0.0`) | places; v0 TAD test | killed (places) |
| S5 / S4 | context capped at 2 / one more slice | predict_slabs (torch) | killed / killed (intended) |
| S1o1 | lingual piece instead of buccal | places; metamorphic | **survived** |
| S1o2 | `relation_to`: coronal end | places; metamorphic | **survived** |
| S1o3 | root proximity: coronal end | places; metamorphic | **survived** |
| S1o5 | lowest row one voxel deep | places | killed (5 failed) |
| S1o6 | mesial by signed arc position | places | killed |
| M4o1 | guard sees only the pair's teeth | places; v0 contact test | killed (places) |
| M4o2 | "never leaves" condition dropped | places; v0 contact test | killed (v0 test only) |
| X4 | frame origin +0.5 mm in x | metamorphic | killed |
| X5 | possible-contact flag on the left only | metamorphic | killed |
| S3o1 | `2 * vox` for the protective resolution voxels | numbers; 2 v0 number rules | **survived** |
| M2o1 | test place judged by the innermost function | traceability | killed |
| M3o1 | model.json without `settings_on_resume` | nnunet_axes | **survived** |

The background mutant runner hit the session's 2-hour limit after S1o1, so I reran S1o2 and S1o3 separately. No run died without a summary line.

## 5. Runs

**Baseline at 42d8290 (my copy):**

| Test target | Result |
|---|---|
| `test_audit_17_11_places.py` | 8 passed |
| `test_numbers_registered.py` | 6 passed |
| `test_audit_17_11_verdicts.py` | 7 passed |
| `test_packaging.py` | 5 passed |
| `test_traceability.py` | 2 passed |
| `test_orientation.py` | 25 passed |
| `test_postprocess.py` | 6 passed |
| `test_nnunet_axes.py` | 14 passed |
| `test_v0_fixes.py`, 6 selected | 6 passed |
| `test_predict_slabs.py` (torch) | 3 passed |
| `test_metamorphic.py` | 14 passed in 117 s |

**Phantom outputs, 16dada3 vs tip** (my `gen.sh`; `dentalct.__path__` confirmed for both trees):
- Fusion, planner (both), planner scan frame and blocked outputs: only the `reasons.yaml` digest differs.
- `analysis.json`: 194 / 194 / 69 differing leaves (my per-leaf count; the record's 135/135/51 counts in another unit).
  - Keys: `contact_point`, `point`, `closest_point`, `at_height_above_apex_mm`, `contact_to_crest_mm`.
  - Also: `papilla_risk` plus its verdict record (23–24 has one now), `inter_radicular_mm`, `suitability` and their not-assessed entries.
  - Also: `suspicion` (TAD 37–38) and the reasons digest.
- The parameter snapshot differs only by additions.
- The upper jaw is now symmetric pair by pair. In the lower jaw, 42–41 reads 11.6 mm and 31–32 reads 5.9 mm; that is the phantom's built-in dehiscence at 41.

**Other runs:**
- Non-analysis modules (equivalence check: post-processing, standardisation, orientation, crop, metrics, mesh): arrays identical; the JSON differs only by the intended `params_pending` (5.4 mm³ of canal removed).
- AST pass: 560 literals the rules do not flag (223 of them behind markers), triaged into N2.

## 6. Not checked

- The full suite (excluded by the rules).
- The slow dry run, and the nnU-Net slab-vs-single-pass comparison (still open).
- `pip install --user`; it uses the same RECORD mechanism as `--prefix`.
- Tip runs of test files beyond those listed (`test_analysis.py`, the rest of `test_audit_17_11.py`, `test_audit_17_11_outputs.py`, `test_dentition.py`). The author's full suite at cb5c94f/1e7586e covers them; after it, only `mesh.py`, `evaluate.py`, `test_numbers_registered.py` and docs changed.
- The evidence folder, which is not on the branch.
- Real scans, and the clinical or method decisions (direction of the walk, scopes, N1).

**Files** (all under `/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/review6/recheck/`):
- Scripts, in `scripts/`: `q.sh`, `rc_mutants.py`, `rc_slab_mutants.py`, `probe_places.py`, `probe_contacts_phantom.py`, `ast_pass2.py`, `equiv_rc.sh`
- Logs and outputs, in `out/`:
  - test runs: `base.log`, `mut_run.txt`, `mut/log.jsonl`, `slabmut/slabs.jsonl`
  - output comparison: `compare_16_42_full.txt`, `ph_16dada3/keep/`, `ph_42d8290/keep/`
  - probes: `probe_places.txt`, `probe_contacts_phantom.txt`
  - equivalence and AST pass: `equiv.log`, `ast2_unflagged.tsv`

Mutant copies and the large `.npz` arrays are deleted. No new memory items.
