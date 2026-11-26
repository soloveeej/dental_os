# Second recheck of dental-ct stage 6 (`42d8290..74e0cdd`)

I worked read-only: `git -C /home/claude/wt_s6 status` is clean and HEAD is 74e0cdd. All work is in `/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/review6/recheck2/`. Every pytest, phantom run and probe was its own process under its own acquisition of the shared lock, with `MALLOC_ARENA_MAX=2`, `-o addopts=`, and the copy's `src` and `configs`.

## 1. Verdict

**Ready for main at 74e0cdd, from my side.**
- N1–N5 are fixed and each is pinned by a test.
- All six of my surviving mutants (R2, S3o1, S1o1, S1o2, S1o3, M3o1) are killed now.
- Every baseline test I ran passes.
- The phantom outputs change only by the intended keys.
- Nothing I found produces a wrong value without a reason.

There are two recommendations before landing (R-a, R-b below) and a few nits. The verdict covers 74e0cdd alone: once the stage 2–3 changes are merged in, the merged tree needs its own suite run.

**Your question — strict default or limited variant?**
- **For contact-to-crest and the papilla risk, keep the strict default.** Tarnow's measure and M56 presuppose a contact point, and there is no source for a distance taken from crowns that do not touch. It also matches the package's own resolution semantics: a value at or above the limit is measured.
- **R-a — TAD depths should not inherit that rule.** A TAD site needs the interdental crest, not a contact. Today `tad_sites` takes the crest only from the contact's walk, so every no-contact pair loses its depths. On the phantom, TAD 14–13 and 23–24 lose {2.2, 2.2, 2.4, 2.1}. Walking from the closest crown place to find the crest for TAD sites, even when there is no contact, would restore them without claiming a contact. This is the only part of the limited variant I would make the default.
- **R-b — the boundary sits exactly at the limit, and nothing tests it.**
  - Of the 5 no-contact pairs on the phantom, 4 are one empty voxel apart: 11–21 and 41–31 at 0.8 mm against a 0.8 mm limit, 14–13 and 23–24 at 0.89 mm (a diagonal voxel). Only 37–38, at 3.35 mm, is clearly open.
  - My mutant N1L ("a gap at the limit is still a contact") survives every places and v0 test.
  - The reason text asserts "the crowns do not touch". At one voxel, the image only shows "a gap is measured at this resolution". I suggest that wording. Whether the at-limit case should count as undecided is the doctor's decision that is already recorded.

## 2. Per finding

| Finding | Status | Pinned by | Notes |
|---|---|---|---|
| **N1** | Fixed (strict variant) | `test_audit_17_11_places.py`: `::test_crowns_that_do_not_touch_have_no_contact_to_crest`, `::test_the_contact_lies_on_the_crowns_above_their_cej`, `::test_a_contact_in_bone_is_not_assessed`; `test_v0_fixes.py::test_a_contact_in_bone_or_no_crest_below_it_is_not_assessed` | The crown is now the surface above max(CEJ, crest). A measured gap means `no_contact`, with the verdict record kept. My probe: 41–31's place is now on the crowns, 1.1 mm above both true CEJs (it was −1.4 mm). Every touching pair is unchanged. My N1L survives (see R-b). Gaps: R-a, R-b and N-c. |
| **N2 (a)** | Fixed | `test_numbers_registered.py::test_the_scopes_its_recheck_found_are_read` (plane, implant sites); `test_dentition.py::test_the_germ_sign_s_scope_is_the_registry_s` | The new keys are all 7, the same as v0; dead code removed; new pin; `check-config` passes. Nit: `occlusal_plane_to_position` also changes QA10's plane, but only `germ_to_position`'s note says a change touches a protective check. |
| **N2 (b)** | Fixed, one hole left (N-d) | `::test_no_unmarked_integer_in_slices_arithmetic_or_class_bodies`, `::test_the_rules_see_what_slipped_past_them_in_the_recheck_of_stage_6` | R2 and S3o1 are killed. My S3o2 (`(2 if vox else 0) * vox`) survives. |
| **N2 (c)** | Fixed, with small omissions | — | My AST pass found 199 integers the rules do not read. In the decision modules they are shapes, axes, sizes, file formats, label/FDI codes, exit codes and statistics definitions — as the docstring and README now say. The texts omit conditional expressions and dict keys (N-d). |
| **N2 (d)** | Fixed | `test_numbers_registered.py::test_the_moved_numbers_are_parameters` | `training_grid.inference_rtol` = 0.01. |
| **N3** | Fixed; the no-frame case is open, as recorded | `::test_of_two_pieces_at_one_place_along_the_arch_the_buccal_one_is_the_place`, `::test_a_root_s_closest_point_is_the_apical_end_of_its_closest_part`, `::test_two_roots_closest_place_is_the_apical_end_of_their_closest_parts` | S1o1, S1o2 and S1o3 are each killed by its own test. |
| **N4** | Fixed | `test_nnunet_axes.py::test_a_resumed_session_keeps_the_first_settings_and_adds_its_own`; `::test_model_json_keeps_the_trainer_s_record_of_each_fold` (needs torch) | M3o1 and my N4o1 are killed in the venv. My M3o1b (export writes no record) is killed only with torch, because the export test is skipped in the venv, as stated. |
| **N5** | Fixed | (a) `test_audit_17_11_verdicts.py::test_check_config_names_a_pending_one_and_refuses_an_approved_one`; (c) `test_postprocess.py::test_the_record_without_numbers_keeps_the_pending_reason_of_canal_removed` | My W2 (keep the whole components record, which brings tooth numbers back under rule 3.6) is killed. (b) is in the record. |

**The 21 new markers:** every reason is honest. They cover connectivity and neighbourhoods, quadrant and FDI tables, the first molars of the transverse width, array shapes and slice axes, the four sectors, the STL record, border and crop margins (result-independent), severity and rank orders, uint8 counts, and a diameter from an area. The two rewritten lines (the parabola's vertex, the slab context) are right. I found no copies of registered values.

## 3. New findings

- **N-a — minor: TAD depths are tied to the contact.** See R-a. Recorded in "Відкрите", but the TAD loss is not inherent in N1.
- **N-b — minor: the no-contact boundary and its wording.** See R-b. Also, `tools/schemas/reasons.py` says "(вище межі розрізнення)", but a gap exactly at the limit also counts as measured.
- **N-c — minor: the crown cut uses an estimated CEJ.** `bone.py:330` takes `_cej_t` even when the CEJ is a fallback, whose status is `limited` and from which nothing is to be measured (R-LMK-01). The pair's values carry no `limited` mark.
  - On the phantom, 16 is crowned (CEJ `crest+1.5mm`), so 17–16 and 16–15 are cut at an estimate. Their values did not change.
  - A "typical crown height" fallback placed above a low contact could move the contact or turn it into `no_contact` without a mark.
  - Suggestion: mark the pair `limited` (`cej_not_found`) when either CEJ is estimated.
- **N-d — nit: hole in the number rule.** Conditional expressions are not read, so S3o2 survives (`(2 if vox else 0) * vox` for the protective resolution voxels). Dict keys are not read either. Neither docstring nor README says so.
- **N-e — nits: stale and pre-existing text.**
  - The docstring of `test_tad_depths_need_the_crest` still says 37–38's "contact lies in bone"; it is `no_contact` now.
  - The silent skip `structures.py:392` (`if "contact_point" not in idd: continue`) is pre-existing.

**Privacy (repo rule 4):** clean. The round-2 diff and the three commit messages contain only audit dates and synthetic names (`probe`, `Dataset990_probe`). No IDs and no filenames.

## 4. Mutants (exact replacements in a copy of 74e0cdd; each test target its own locked process)

| ID | Change | Tests | Result |
|---|---|---|---|
| K0 | control (comment) | numbers | survived (8 passed) |
| R2 | `{**island_cutoffs(P), L.MANDIBLE: 300}` | numbers | killed |
| S3o1 | `2 * vox` for the protective voxels | numbers; 2 v0 number rules | killed |
| S3o2 | `(2 if vox else 0) * vox` | same | **survived** |
| S1o1 | lingual piece instead of buccal | places | killed |
| S1o2 | `relation_to`: coronal end | places | killed |
| S1o3 | root proximity: coronal end | places | killed |
| M3o1 | record without `settings_on_resume` | nnunet_axes | killed |
| M3o1b | export writes `{}` as the record | nnunet_axes (venv; torch) | killed with torch only |
| N4o1 | settings in force taken from the first change | nnunet_axes | killed |
| W2 | whole components record kept under rule 3.6 | postprocess (`_without_numbers` test) | killed |
| N1L | a gap at the limit counted as a contact again | places; 4 v0 tests | **survived** |

## 5. Runs

**Baseline at 74e0cdd:**

| Test target | Result |
|---|---|
| `test_audit_17_11_places.py` | 14 passed |
| `test_numbers_registered.py` | 8 passed |
| `test_v0_fixes.py`, 7 selected (contact, borrowed plane, both analysis number rules, TAD distance, check-config, no-zero) | 7 passed |
| `test_dentition.py`, 2 germ tests | 2 passed |
| `test_nnunet_axes.py` (venv) | 14 passed, 1 skipped |
| `test_nnunet_axes.py` (torch 2.15, copy confirmed) | 15 passed |
| `test_postprocess.py` | 7 passed |
| `test_audit_17_11_verdicts.py` | 7 passed |
| `test_metamorphic.py` | 14 passed |

**Phantom outputs** (my `gen.sh`; `dentalct.__path__` = copy):
- **vs 42d8290:** only `analysis.json` differs, 39/39/12 leaves (research/clinical/small field). Changes, all as the record says:
  - `no_contact` for 41–31, 14–13, 11–21, 23–24 and 37–38;
  - 37–38's gap 2.56 → 3.35 mm (was `contact_in_bone`);
  - 41–31's contact point 2.4 mm higher;
  - TAD 14–13 and 23–24 levels null with `dependency:contact_to_crest_mm`.
  - Fusion and planner files: only the reasons digest differs. The N2 scopes and the tolerance change no output.
- **vs 16dada3:** 220/220/74 leaves, the same keys.

**Probe of 41–31 and the TAD sites** (round-2 crown cut): see N1, R-a and N-c.

## 6. Not checked

- The full suite (excluded by the rules) and the slow dry run.
- The merged tree with the stage 2–3 changes (it does not exist yet).
- Most other test files at the tip beyond those listed; the author's full suite reports 939 passed, 0 failed.
- Real scans. The doctor's decisions themselves (walk direction, scopes, the no-contact policy).
- I did not rerun `pip --prefix`; packaging did not change in this round.

**Files** (all under `/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/review6/recheck2/`):
- Scripts, in `scripts/`: `q.sh`, `rc2_mutants.py`, `probe_pairs_r2.py`, `ast_pass3.py`
- Logs and outputs, in `out/`:
  - test and mutant runs: `base.log`, `mutA/log.jsonl`, `mutB/log.jsonl`
  - probe: `log_probe.txt`
  - output comparison: `compare_42_74_full.txt`, `compare_16_74.txt`, `ph_74e0cdd/keep/`
  - AST pass: `ast3_unread.tsv`

Mutant copies are deleted; the folder is 8.7 MB. No new memory items.
