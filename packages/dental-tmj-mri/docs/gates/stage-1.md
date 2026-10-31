# Stage 1 — gate record

Date: 2026-10-31; independent review and fixes 2026-11-01. Started on the clinician's
instruction after gate 0 ("переходь до етапу 1 згідно нашого плану"). Status: **part A
(everything that does not need data) done; gate open — no labelled TMJ cohort has arrived.**
Design: ADR-0009.

## Deliverables (docs/plan.md, stage 1)

| Deliverable | Where | Status |
|---|---|---|
| One importer per dataset (format → NIfTI + JSON tech tags + mapped labels) | `tmjmri dataset import`; manifests in `src/tmjmri/datasets/manifests/` | Done as three adapters (DICOM + joint table, 2D exports + image labels, NIfTI + masks) driven by one manifest per dataset; templates ready; IXI manifest written (layout unverified, face policy undecided) |
| Data cards | `data_card.json` (schema) + `data_card.md` per import | Done |
| `tmjmri inventory` reports | `inventory.json` per DICOM import | Done |
| PHI audit reports | data card `phi` block: scan of every shareable file (source strings, NIfTI header text, sidecar keys); DICOM audit of the source reported separately; OCR of written pixels with `--ocr` | Done; suspected burned-in text excludes the item; OCR required before a 2D dataset passes |
| DVC tracking | content hashes in the data card | **Replaced** by content hashes — decision requested (ADR-0009, decision 8) |
| Defacing or exclusion of series showing the face | `deid/face.py`, applied per volume in the import | Done (cut plane from the joints of the same study; one-joint and no-reference rules; exclusion when the face cannot be placed) |
| Splitting Enhanced MR objects with per-frame TE / orientation | — | Conditional: built when a cohort needs it |
| Reformatting 3D isotropic series to oblique-sagittal / coronal | `ingest/reformat.py` | Done; the oblique planes need the condyle axis from stage (а) |
| Patient-level splits | `datasets/splits.py`; `splits.json` per import | Done (stable hash thresholds — patients added later never move; external centres held out; balance per stratum reported; leakage check on the written records) |

Found and fixed on the way: dcm2niix writes the acquisition time into the NIfTI `descrip`
field even with `-ba y`; every output NIfTI is now scrubbed, also in the stage-0
`tmjmri convert` (ADR-0009, decision 6; risk R9).

## Independent review (2026-11-01)

A reviewer who had not written the code checked it against six requirements (no identifiers
in the shareable folder or the terminal; blank NIfTI header text; no face; unknown values
stop the import; masks exact; LPS/RAS correct) with scenario scripts. It found 11 problems
plus minor ones. All were fixed before the first stage-1 commit; each fix has a test.

| # | Finding | Fix | Test |
|---|---|---|---|
| 1 | **Blocker.** Face volumes kept when one or no joint was known | No joint reference → the face cannot be placed → volume excluded; one joint → only a sagittal slab over that joint is kept, everything else that reaches forward is defaced | `test_without_joint_reference_the_face_cannot_be_placed_and_the_volume_is_excluded`, `test_one_known_joint_keeps_only_a_sagittal_slab_over_it` |
| 2 | **Blocker.** Patient refs recomputable: the salt was built from the manifest id and seed | Random secret salt per import in `<id>.private/salt.txt`; `--salt-file` reuses it | `test_refs_use_a_secret_salt_and_can_be_kept_across_imports` |
| 3 | **Blocker.** DICOM photographs and screen captures without patient geometry exported | Only MR / Enhanced MR objects with patient geometry are imported | `test_non_mr_dicom_objects_are_excluded` |
| 4 | Burned-in text detected by OCR but still published | Suspected items excluded; local copy and review sheet in `.private`; without OCR the card says the pixels were not screened | `test_ocr_excludes_images_with_burned_in_text` |
| 5 | Mask values rounded (1.6 → disc), NaN silently excluded | Masks must hold finite integers, otherwise the import stops | `test_non_integer_masks_stop_the_import` |
| 6 | The mask's own affine ignored (disc moved 29 mm with a flipped axis) | Flips and permutations reoriented exactly; any other mismatch excludes the item and removes its image; labels are never resampled | `test_mask_with_flipped_axis_is_reoriented_exactly`, `test_mask_off_the_image_grid_excludes_the_item_and_its_image` |
| 7 | Joint reference pooled across visits (cut plane moved 35 mm forward) | Reference per study; same-side centres more than 20 mm apart → no reference | `test_joint_reference_refuses_pooled_visits`, `test_face_bearing_series_are_defaced_with_the_reference_of_their_own_study` |
| 8 | Source paths in terminal tracebacks; crashes exited with the "PHI leak" code | Unexpected errors print only the error type (exit 7); unmapped values only say a local error note was written | `test_cli_failure_prints_no_source_paths` |
| 9 | Free text copied to shareable files (`keep_only` fields, attributes without a map) | Every regex/table attribute needs a value map (patient key, age and field strength excepted; numbers parsed); `keep_only` needs a map; every shareable file is scanned for source strings | `test_unmapped_source_text_is_refused`, `test_output_scan_finds_source_strings_and_header_text` |
| 10 | 4D or colour volumes aborted the import (cine series) | QA tiles reduce extra dimensions | `test_4d_volume_does_not_abort_the_import` |
| 11 | `tmjmri convert` left unscrubbed files when a later series failed | Scrub after every series and on failure | `test_convert_scrubs_files_when_a_later_series_fails` |
| — | Minor: NIfTI without orientation accepted; the PHI gate counted the source audit, not the output; splits moved when patients were added; missing PatientID silently split by study; a table side guessed from an arbitrary row; EXIF orientation ignored, one 2D orientation per dataset | Excluded; output scan counts, source audit reported separately; stable thresholds; gate reason `patient_grouping_uncertain`; only values all rows agree on; EXIF applied and orientation per side | `test_nifti_without_orientation_is_excluded`, `test_adding_patients_never_moves_existing_ones`, `test_missing_patient_id_blocks_the_gate`, `test_exif_orientation_and_per_side_orientation` |

The reviewer's scenario scripts were re-run after the fixes: one-joint and two-visit studies
are defaced with nothing left in front of the cut plane, refs cannot be recomputed, photographs
are excluded, masks stop or land with 0 mm shift, cine series import, failures print no paths.

Readings taken during the fixes (the clinician may change them):
- OCR also fires on texture, so it can exclude a real image; the excluded items stay on the
  local machine with a review sheet (`.private/qa_ocr_excluded.png`).
- Splits are stable rather than exactly balanced; the balance per stratum is in the data card.
- `tmjmri convert` (stage 0) is for local use only: its outputs are not face-checked; anything
  that leaves the machine goes through `tmjmri dataset import`.
- The leakage check sees patient keys only: one person under two record numbers is not
  detectable (R18).

## Gate criteria

| Criterion | Status |
|---|---|
| ≥ 1 labelled TMJ cohort imported | **Open** — none received (requests: «наукова робота») |
| 100 % of its series classified | Checked automatically per import (data card `classification_check`); passes on synthetic cohorts |
| Zero PHI leaks | Checked automatically per import (output scan); passes on synthetic cohorts |

Each import writes a `gate_stage1` block (met / reasons) into its data card.

## Self-check (prompt §14)

| Question | Answer |
|---|---|
| Thresholds or norms with a source or a [PARAM]? | No clinical threshold was added. Engineering heuristics (face cut plane 35 mm, slab 60 mm, joint spread 20 mm, over-joint margin 5 mm, split ratios, minimum length of searched strings) are labelled "ours" in code and in ADR-0009 |
| Indeterminate / not assessable states? | Unmapped values stop the import; reduction is not derived without a clean closed/open pair (reason recorded); external labels keep `opening_adequacy = not_assessable`; mm outputs not assessable when a 2D dataset has no pixel size; a face that cannot be placed excludes the volume |
| Side checked? | DICOM: stage-0 resolution, a conflict makes the series unclassified; a table side is used only when all rows of the patient agree; 2D / NIfTI: side declared by the dataset and compared with detection where possible |
| No PHI in code, logs, tests, examples? | Synthetic data only; shareable outputs hold refs salted with a secret kept in `.private`, no paths or patient keys, and are scanned after writing (tested); terminal output holds no identifiers, also on unexpected errors (tested) |
| Tests pass, versions pinned, reproducible? | 219 tests pass on Python 3.11 (locked versions) and 3.13; pyflakes clean; lock regenerated with the new `data` extra (same pinned versions); seeds, manifest hash and content hash in every data card |
| Limitations and decision-support label? | Data cards carry limitations and gate reasons; no report format changed |
| No accuracy claims without data? | None |
| Section 4 unchanged? | Unchanged; label targets are the rule domains |

## Decisions requested

1. IXI face policy (ADR-0009): exempt public data / use only after TMJ cropping in stage (а) /
   do not use.
2. DVC replaced by content hashes (ADR-0009, decision 8).
3. Open from gate 0: the four clinical follow-up points (clinical-definitions, last section),
   ADR-0007, risk scales, GitHub repository.
