# Delta check of dental-ct stage 6 (`74e0cdd..13bb9a4`)

I worked read-only: `git -C /home/claude/wt_s6 status` is clean and HEAD is 13bb9a4. All work is in `/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/review6/recheck3/`. Every pytest, phantom run and probe was its own process under its own acquisition of the shared lock, with `MALLOC_ARENA_MAX=2`, `-o addopts=`, and the copy's `src` and `configs`.

## Verdict

**Ready for main at 13bb9a4.**
- Every item is fixed, and the tests I ran pass.
- My N1L and S3o2 are killed.
- The phantom outputs change only by the intended keys.
- Privacy is clean.

Two minor points are left; neither blocks landing:
- **RA3 (test gap):** my new mutant RA3 survives. Nothing tests the root guard of the walk that finds the crest kept for a no-contact pair.
- **37–38 next to an impacted 38 (method question for the doctor):** its TAD depths at 2 and 4 mm measure 37's root against 38's crown.

Both are below.

## Per item

| Item | Status | Pinned by | Notes |
|---|---|---|---|
| **R-a** | Fixed | `test_audit_17_11_places.py::test_a_pair_a_gap_apart_keeps_its_crest_for_the_tad_site`, `::test_tad_depths_need_the_crest` | `_place_to_crest_mm` stays internal: no output of mine carries it. 14–13 and 23–24 have 2.2, 2.2, 2.4, 2.1 again. My probe of every no-contact pair puts the kept crest between the two teeth (0.42–0.58 along the line between their centres, 0.45–1.4 mm from each), in bone, 0.9–2.3 mm below both teeth's true CEJ. So it is each pair's interdental crest. The root guard on that walk is not tested (RA3, below). |
| **37–38's crest** | The pair's, with a caveat | — | The crest q lies between the teeth (0.45 along the line), 1.26 and 1.41 mm from them, in bone, 1.5 mm below 37's true CEJ: that is 37's distal crest. But 38 is impacted: its crown tip is 0.9 mm *below* q and its CEJ 5.3 mm below. The 2 mm and 4 mm levels (1.2 mm; n/d with `possible_contact`) therefore measure 37's root against 38's crown, not two roots. v0 measured the same site from a point on 37's crown (n/d, 1.3, 3.1, 6.1). It is not new, but R-a brings it back. Suggestion for the doctor's list: a TAD site next to an unerupted tooth (its eruption status is known) is marked limited or not assessed. |
| **R-b** | Fixed | `::test_a_gap_at_the_resolution_limit_is_no_contact` (1 mm at a 1 mm limit) | My N1L is killed there. The reason text is right in both languages, and `test_schemas.py` passes (2). |
| **N-c** | Fixed; marks consistent | `::test_crowns_cut_at_an_estimated_cej_are_limited`, `::test_what_is_read_from_crowns_cut_at_an_estimated_cej_is_limited_too` | Details below the table. |
| **N-d** | Fixed | `test_numbers_registered.py::test_no_unmarked_integer_in_slices_arithmetic_or_class_bodies` (S3o2 killed), `::test_the_rules_see_what_slipped_past_them_in_the_recheck_of_stage_6` | The rules now read conditional-expression branches, `and`/`or` operands and dict keys, and so do both analysis rules in `test_v0_fixes.py` (8 passed in my selection). The README and the test docstring say the same. |
| **N-e** | Fixed | `::test_a_tad_site_without_its_pair_s_interdental_record_says_so` | The site is not assessed with `dependency:contact_to_crest_mm`. When the record is missing because there is no jaw frame, the deeper cause is the frame, but the record is honest either way. |
| **Scope note** | Fixed | — | It now names `occlusal_plane_to_position` too. |
| **TAD native-voxel mark** | Fixed | `::test_a_tad_depth_with_the_scan_s_own_voxel_unknown_is_limited` | No effect on the phantom, whose voxel is known. |

**N-c, the new marks:**
- **Reason code:** `cej_not_found` is the package's form for a value read from a tooth's own estimated CEJ (teeth.py's convention, root filling, fusion's root boundary). `dependency:cej_<fdi>` is used where another tooth's CEJ matters (Pell–Gregory), and it would not pass the planner export's reason pattern, which allows only the `m-`, `seg:` and `frame:` dependency forms. So `cej_not_found` is the right choice. It does not say which tooth's CEJ; the tooth's own `cej.status` does.
- **Verdict marks:** they follow `pipeline.limit_borrowed`: the papilla risk and suitability are marked only when they are not null. On the phantom both verdicts are disabled, so they are null and carry no mark.
- **Marked without need (conservative):** 17–16, 16–15 and their TAD sites are marked, although their values equal those of the crest-only cut at 42d8290 (4.3 and 4.7; TAD unchanged): the estimated CEJ of 16 removed none of their ties. This is acceptable. A sharper rule would mark a pair only when ties below the estimated cut were removed.
- **Nits:**
  - `space_mm` (the rounded gap) is not marked when `contact_gap_mm` is.
  - Native-voxel limits do not reach verdicts (root proximity, TAD suitability), while frame and CEJ limits do. This asymmetry is pre-existing.

## Mutants (exact replacements in a copy of 13bb9a4; each test target its own locked process)

| ID | Change | Tests | Result |
|---|---|---|---|
| K0 | control (comment) | numbers | survived (8 passed) |
| S3o2 | `(2 if vox else 0) * vox` for the protective voxels | numbers; 3 v0 number rules | killed |
| N1L | a gap at the limit counted as a contact again | places; 4 v0 tests | killed (at-limit test) |
| RA3 | the no-contact pair's crest taken without the walk's root guard (and from a place in bone) | places; 4 v0 tests | **survived** — the phantom's no-contact walks pass the guard anyway. A test with no contact and a tooth piece under the closest place (`_pair([], root_at=...)`) would pin it. Minor. |

## Runs and outputs

**Baseline at 13bb9a4:**

| Test target | Result |
|---|---|
| `test_audit_17_11_places.py` | 20 passed |
| `test_numbers_registered.py` | 8 passed |
| `test_v0_fixes.py`, 8 selected (contact, borrowed plane, 3 analysis number rules, TAD distance, check-config, no-zero) | 8 passed |
| `test_schemas.py` | 2 passed |
| `test_metamorphic.py` | 14 passed |

**Phantom outputs vs 74e0cdd** (my `gen.sh`, copy confirmed): only `analysis.json` differs, 33/33/11 leaves (research/clinical/small field). The changes:
- `contact_to_crest_mm` of 17–16 and 16–15 marked `cej_not_found`, and their TAD sites likewise;
- TAD 14–13 and 23–24 regain their depths;
- TAD 37–38 gets 1.2, n/d (below resolution), 2.2, 4.7 with `possible_contact` (small field: 1.5, n/d, 2.1, 4.9);
- the reasons digest.

Fusion and planner files differ only by that digest. Against 16dada3: 208/208/72 leaves, the same keys.

**Privacy (repo rule 4):** clean. The diff and the commit message contain no IDs, filenames or patient dates. The one audit-note filename in the record (`claude/audit-dental-ct-2026-11-17*.md`) predates this commit and carries the audit date.

## Not checked

- The full suite, and the merged tree with stages 2–5.
- The author's run logs (I read the record's summary only) and real scans.
- I did not repeat the second recheck's tests outside the files listed.

**Files** (all under `/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/review6/recheck3/`):
- Scripts, in `scripts/`: `q.sh`, `rc3_mutants.py`, `probe_crest_r3.py`
- Logs and outputs, in `out/`:
  - test and mutant runs: `base.log`, `mut/log.jsonl`
  - probe: `log_probe.txt`
  - output comparison: `compare_74_13_full.txt`, `ph_13bb9a4/keep/`

Mutant copies are deleted; the folder is 8.3 MB. No new memory items.
