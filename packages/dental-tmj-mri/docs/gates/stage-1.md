# Stage 1 — gate record

Date: 2026-10-31; independent review and fixes 2026-11-01; the clinician's decisions on the
open items applied 2026-11-01 (ADR-0010); clarification 3 (decided 2026-11-03) applied
2026-11-05 (ADR-0011); the decisions of 2026-11-05 (evening) applied the same day (ADR-0012);
the decisions of 2026-11-06 applied the same day (ADR-0013); the four sets of decisions of
2026-11-08 (ADR-0014, ADR-0015, ADR-0016 and ADR-0017), the decisions of 2026-11-09 (ADR-0018)
and of 2026-11-10 (ADR-0019): each in its own section below. Stage R has its own record
(`stage-R.md`).
Started on the clinician's instruction after gate 0
("переходь до етапу 1 згідно нашого плану"). Status: **part A (everything that does not need
data) done; gate open — no labelled TMJ cohort has arrived.** Design: ADR-0009.

## Deliverables (docs/plan.md, stage 1)

| Deliverable | Where | Status |
|---|---|---|
| One importer per dataset (format → NIfTI + JSON tech tags + mapped labels) | `tmjmri dataset import`; manifests in `src/tmjmri/datasets/manifests/` | Done as three adapters (DICOM + joint table, 2D exports + image labels, NIfTI + masks) driven by one manifest per dataset; templates ready; IXI manifest written (layout unverified, face policy undecided) |
| Data cards | `data_card.json` (schema) + `data_card.md` per import | Done |
| `tmjmri inventory` reports | `inventory.json` per DICOM import | Done |
| PHI audit reports | data card `phi` block: scan of every shareable file (source strings, NIfTI header text, sidecar keys); DICOM audit of the source reported separately; OCR of written pixels with `--ocr` | Done; suspected burned-in text excludes the item; OCR required before a 2D dataset passes |
| DVC tracking | content hashes: source archive, date and checksum, importer commit, `files.sha256` and the dataset hash in the data card; salt in a key store; `model_card.schema.json`; `tmjmri dataset verify` | **Replaced** by content hashes — accepted 2026-11-01 with four conditions, all implemented and tested (ADR-0009, decision 8; ADR-0010) |
| Defacing or exclusion of series showing the face | `deid/face.py`, applied per volume in the import | Done (cut plane from the joints of the same study; one-joint and no-reference rules; exclusion when the face cannot be placed); no exemption for public data; IXI only as TMJ crops, blocked until a confirmed joint localization exists (2026-11-01) |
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
| 2 | **Blocker.** Patient refs recomputable: the salt was built from the manifest id and seed | Random secret salt (at first in `<id>.private/`; since 2026-11-01 in a key store apart from the data, reused by every re-import) | `test_refs_use_a_secret_salt_and_can_be_kept_across_imports` |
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

## Decisions of 2026-11-01 (ADR-0010)

The clinician answered every open item (`docs/inputs/decisions-2026-11-01.md`):

1. **IXI** — option (б): no exemption for public data; IXI only as TMJ crops from a joint
   localization the QA sheet confirms (any method). Face policy `public_source_exempt` removed;
   IXI manifest `crop_to_joints`, import blocked (exit 5) until a localization exists.
2. **Content hashes instead of DVC** — accepted with conditions, all implemented:
   - data card: what the source was received as (`--archive`; kind, size, SHA-256; file names
     stay local), the date received (`--received`), how many source files were found in it,
     the importer commit, its clean state and a hash of the package; otherwise the gate is
     not met;
   - a re-import of the same source gives the same `files.sha256` and the same split (tested
     for 2D, NIfTI and DICOM sources on different dates, `tests/test_datasets_provenance.py`);
     `provenance.json` binds the data card to the dataset hash;
   - the salt of the refs is in a key store apart from the data (`datasets/keys.py`);
   - model cards record each dataset by its hash (`model_card.schema.json`,
     `integrity.dataset_reference`, `integrity.verify_model_card`).
   A second independent review of these changes found 13 problems (the archive file name
   reaching the shareable card; the card not bound to the dataset hash; a wrong commit
   reported as clean; any file accepted as the archive; masks not cut with a defaced image;
   and smaller ones); all fixed and tested (ADR-0009, "Independent review").
3. **Clinical follow-ups of gate 0** — rules 0.3.0, clinical-definitions v2.1: the secondary
   12:00 method uses the construction of Shaefer et al. 2012 (the angle is measured at the
   reference point where the perpendicular from the midpoint meets the condyle — the former
   `segment_midpoint` option measured it at the condylar centre and was corrected);
   `apex_tolerance_mm` branches confirmed and its basis recorded; Tanaka DOI confirmed; two of
   our rules approved.
4. ADR-0007 accepted. 5. Risk scales approved as preliminary (to be merged with dental-ct's).
6. The clinician creates the GitHub repository.

## The second review of 2026-11-01, problem by problem (recorded 2026-11-25)

The independent audit of 2026-11-18 (section 10, item 5) asked for this table, as for the first
review: the second review's 13 problems were recorded only in prose. The reviewer's own list was
not kept — not in the repository, in the commit of that day (`887a927`) or in this record; ADR-0009
and the commit name five problems "and smaller ones". The rows below are those five, then the
fixes as the work list of that session named them, in one line: "archive names private;
provenance hashed and checked; git state robust; received files cover the source; masks defaced;
canonical content hashes and tool versions; key-store hardening; geometry guards, wiring and
oblique tests; dataset_reference gate; symlinks; 2D FOV and QA gate; nits". How these fixes fall
onto the reviewer's 13 numbers cannot be checked now, so the rows carry no numbers. Every
safeguard has a break in `tests/mutation/safeguards.py` (`r2-01` … `r2-35`, origin "second
independent review of 2026-11-01" or, for the gate conditions it hardened, "decision 2026-11-01,
item 2"); tests are in `tests/test_datasets_provenance.py` unless named otherwise.

| Problem (as recorded) | Fix | Test | Breaks |
|---|---|---|---|
| The received archive's file name (free text) reached the shareable data card | The card shows `received_N`, the checksum, the size, the kind and the name the manifest declares; the file name stays in `.private/received_files.csv` | `test_received_file_names_stay_local_and_must_cover_the_source` | `r2-01` |
| The data card was not covered by the dataset hash: a forged card passed verification | `provenance.json`, one of the hashed files, holds what defines the import; `dataset verify` refuses a card that disagrees with it or names another `files.sha256` | `test_a_forged_data_card_is_detected`, `test_the_card_and_provenance_are_bound_to_the_dataset_hash` | `r2-02` … `r2-04` |
| An installed copy of the package, or a git setting hiding untracked files, was reported as a clean commit | `git_state`: no commit unless the package is tracked in the checkout; untracked files counted whatever the local settings; an unknown or dirty commit keeps the gate open | `test_git_state_sees_untracked_files_and_ignored_copies`, `test_gate_needs_the_source_archive_date_and_a_clean_importer_commit` | `r2-05` … `r2-08` |
| Any file was accepted as "the archive" | Every source file must be found, by content, among the members of the received files; checksums a manifest declares must match; otherwise the gate stays open and a local list names the files not covered | `test_received_file_names_stay_local_and_must_cover_the_source`, `test_archive_checksum_declared_by_the_manifest_is_matched_by_checksum`, `test_gate_needs_the_source_archive_date_and_a_clean_importer_commit` | `r2-09` … `r2-12` |
| Masks were not cut where their image was defaced | The mask is cut at the same plane, filled with `ignore` | `test_mask_is_cut_where_its_image_is_defaced` | `a15-35` |
| Canonical content hashes | `.gz` files hashed over their content, `.png` files over their pixels, so another zlib or encoder gives the same dataset hash | `test_hashes_are_taken_over_content_not_compressed_bytes`, `test_png_content_hash_is_taken_over_the_pixels` | `r2-13`, `r2-14` |
| Tool versions | Python, numpy, nibabel, pydicom, Pillow, FreeType, zlib, dcm2niix and tesseract versions in the data card; they explain a difference and are not part of the dataset hash | `test_dicom_reimport_gives_the_same_file_checksums_and_split`; `tests/test_audit_1118_p3.py::test_p3_02_dcm2niix_is_pinned_and_the_pinned_one_is_run` | `p302-02` (the dcm2niix that is run); the other versions are records, not safeguards |
| Key-store hardening | The key folder private (700) and not a link; the salt file private (600), not a link and a valid salt; the dataset id a plain name; the folder apart from the data and from the code repository | `test_key_store_refuses_links_shared_folders_and_the_code_repository`, `test_key_store_refuses_a_linked_folder_a_damaged_salt_and_an_unusable_name`, `test_salt_lives_in_the_key_store_apart_from_the_data` | `r2-15` … `r2-22` |
| Geometry guards, wiring and oblique tests | The 12:00 construction refuses an eminence base that is not anterior and inferior of the fossa point, and an axial slice; it places no reference point when the perpendicular misses the condyle, meets only its lower half or the radius is unknown; it agrees with an independent 2D computation on random oblique slices | `tests/test_clock_geometry.py` (the Shaefer tests) | `r2-32` … `r2-35`; the reviewer's own mutants `rev2-07`, `rev2-08`, `rev2-10`, `rev2-12` |
| The model-card gate (`dataset_reference`) | A dataset whose stage-1 gate is open is refused unless every open reason is one a model may accept (`no_tmj_labels` only); a model card entry matches its folder by hash, id and manifest | `test_dataset_reference_refuses_an_unmet_gate_unless_the_reason_is_accepted`, `test_dataset_hash_is_verified_and_recorded_in_model_cards` | `r2-27` … `r2-29` |
| Symbolic links | A link or a special file in a dataset folder, or a folder that is a link, is refused; the local-only folder is locked down without following links | `test_dataset_hash_is_verified_and_recorded_in_model_cards`, `test_the_card_and_provenance_are_bound_to_the_dataset_hash`, `test_the_local_only_folder_is_locked_down_without_following_links` | `r2-23` … `r2-26` |
| 2D field of view and the QA gate | A 2D export wider than the limit of its plane is excluded (200 mm; 240 mm for coronal and axial images since decision 2026-11-03, item 4); the QA sheet never decides an import | `test_2d_field_of_view_limit_depends_on_the_plane`, `test_2d_pixel_above_0_7_mm_excludes_and_the_qa_sheet_never_blocks`, `test_a_failing_qa_sheet_never_decides_an_import` | `r2-30`, `r2-31` |
| The smaller ones ("nits") | Not itemised in the work list; nothing to map | — | — |

Run on 2026-11-25 (`run.py --only r2-01 … r2-35`): caught 35 of 35; `a15-35` caught. The tests
`test_the_card_and_provenance_are_bound_to_the_dataset_hash`, `test_png_content_hash_is_taken_over_the_pixels`,
`test_key_store_refuses_a_linked_folder_a_damaged_salt_and_an_unusable_name`,
`test_the_local_only_folder_is_locked_down_without_following_links` and
`test_a_failing_qa_sheet_never_decides_an_import`, and the new assertions of
`test_dataset_reference_refuses_an_unmet_gate_unless_the_reason_is_accepted` (a reason a model may not
accept is refused also when it is the open one) and `test_dataset_hash_is_verified_and_recorded_in_model_cards`
(an entry matches its folder by id and manifest, not by hash alone) were written in the same pass where,
by reading the tests, none asserted the fix; they catch 12 of the 35 breaks. Whether those 12 were caught
before is not known: the breaks were not run without the new tests.

## Gate criteria

| Criterion | Status |
|---|---|
| ≥ 1 labelled TMJ cohort imported | **Open** — none received (requests: «наукова робота») |
| 100 % of its series classified (carried over from gate 0, criterion 2, which could not be tested there) | **Open** on real data — no cohort received. Checked automatically per import (data card `classification_check`); passes on synthetic cohorts |
| Zero PHI leaks | **Open** on real data — no cohort received. Checked automatically per import (output scan); passes on synthetic cohorts |

Each import writes a `gate_stage1` block (met / reasons) into its data card. Since 2026-11-01
the block also requires the received archive or files and their date
(`source_archive_not_recorded`), every source file found in them
(`source_not_from_received_files`), received files matching the checksums a manifest declares
(`received_file_not_declared_by_manifest`) and a known, clean importer commit
(`importer_commit_unknown`, `importer_uncommitted_changes`). Since 2026-11-05 (ADR-0011) the
split proportions must lie within ±5 percentage points of the ratios
(`split_proportions_outside_tolerance`), and nothing waits for a person: the reason
`qa_sheet_not_verified` of 2D datasets is gone (automatic checks; the QA sheet is for optional
viewing). A DUA source with identifying data does not get a data card at all: the version is
quarantined (exit 8).

## Clarification 3 (decided 2026-11-03, applied 2026-11-05; ADR-0011)

The clinician's answers to the twelve points of 2026-11-03 and items 13–14 of 2026-11-05
(`docs/inputs/answers-2026-11-03.md`, `docs/inputs/decisions-2026-11-05.md`):

- **Clinical (rules 0.4.0, clinical-definitions v2.2):** Table 2 of Ahmad & Schiffman 2016 as the
  source of the disc definitions (assumption 6 confirmed) and of the binary effusion criterion
  (Westesson & Brooks only as fallback); the secondary perpendicular translated to the condylar
  centre with Shaefer's point recorded; DCS-05 (method conflict → indeterminate, provisional);
  the PB line as our reading with the tangent control; assumptions 17–19 and the register rule;
  pseudocyst size by the structure of the criteria; Larheim names confirmed secondarily.
- **2D datasets:** automatic checks only; width limit 200 mm (oblique-sagittal) / 240 mm
  (coronal, axial); a pixel > 0.7 mm excludes; unknown pixel → `mm_unavailable`, outside the
  mm-metric test sets.
- **Source PHI:** a DUA version with identifying data is quarantined (nothing written, a local
  record and a draft notice to the owner), unless the DUA allows de-identification by us; in a
  public dataset the affected items are excluded and a draft notice to the platform is written.
- **OCR:** two passes (the second at twice the resolution must find the word at the same place);
  text in the joint box excludes, text only on the margins keeps the crop to the box (mask
  cropped with it); local records hold keyed hashes, never the text; review copies optional.
- **Splits:** external test = a whole held-out centre or scanner; ±5 % proportions; balance by
  adding patients only.
- **Cloud folder:** marked by `tmjmri dataset cloud-init`; `convert`, `dataset import` and
  `examples` refuse it; `tmjmri dataset export` is its only writer and re-runs a PHI audit and a
  face check itself (the joint reference is now recorded with every face decision).
- **Risk:** acceptability matrix on the dental-ct template with the seven hazards and the gate
  rule for critical and high hazards (`docs/risk-analysis.md`).
- **Joint localization (IXI):** baseline built — affine registration to a whole-head template
  with joint boxes defined once (`tmjmri localize define`), automatic QA, crops of the boxes
  only, deterministic (re-import gives the same `files.sha256`, tested). Still blocked: the three
  QA thresholds are pending [PARAM]s, no whole-head template is available in this environment
  (nilearn's is brain-only, template hosts unreachable), and the SynthRAD2025 CT path needs its
  data and a mandible model.
- **Consents:** all cohort authors consented to any use (reported 2026-11-05); recorded in
  `docs/data-licenses.md` and the cohort templates.
- **Independent review of these changes (2026-11-05):** 3 blockers (export of a dataset whose
  pixels were not screened; burned-in annotation treated as fixed under recipient
  de-identification; links and `..` into the cloud folder), 4 major (other writers into the
  cloud folder; check-level identifiers and dates not quarantining; nine safeguards without a
  failing test; `crop_to_joints` ignored for DICOM) and minor ones — all fixed with tests; a
  mutation run removing 22 safeguards is caught by the tests (ADR-0011).

## Decisions of 2026-11-05, evening (ADR-0012)

- **Joint box:** axes confirmed; centre on the temporal bone (`crop.temporal_anchor`,
  assumption 27); "entirely inside the volume" for 3D only — a 2D acquisition (MRAcquisitionType
  or the manifest attribute) is checked in-plane (assumption 28). The acquisition type now
  reaches the item attributes, the sidecar and the localizer (it did not before: the
  attribute was declared in the manifest schema but never read).
- **Invariant:** no defacing cut crosses a joint box (assumption 26); the cut is measured from
  the most anterior joint; a cut that would enter a box is refused and the volume excluded.
- **2D without a pixel size:** published → kept unmeasured; unpublished → width estimated from
  the condylar head of its mask, ≤ 140 mm; the reference head size is pending, so unpublished
  ones are excluded for now; the exporter recomputes the rule (head re-measured on the
  written mask, "unmeasured" also from the card).
- **Severities and safety metric:** H1 S4, H6 outside the scale, H8 S4 (R22); safety gate of
  stage (а) — ≤ 2 % of DDwoR output as `normal` or `ddwr` — enforced on model cards
  (`validation.py`, `integrity.verify_model_card`; assumption 30).
- **Consent:** de-identification on our side allowed for the requested cohorts
  (`recipient_deidentification: allowed` in the templates).

## Decisions of 2026-11-06 (ADR-0013)

- **No anatomical scale:** the condyle measure, its reference size and the 140 mm estimate are
  removed; an unpublished 2D dataset without a pixel size is refused before anything is read
  (exit 5); register item 29 withdrawn.
- **H5 — the DICOM vouches for the scale:** `mm_scale` per series in the inventory (0.3.0):
  original MR image (SOP class, ImageType ORIGINAL) and PixelSpacing, matrix and orientation
  identical in every frame (assumption 31); the translation gate is not assessable without it;
  import `mm_outputs` only for such DICOM series, 2D and NIfTI sources `mm_unavailable`
  (assumption 32).
- **Never 1.0:** DICOM series without PixelSpacing excluded from the import; an image of
  unknown size written with the unit "unknown" and read back as such (assumption 33); the
  face check excludes and the exporter refuses a volume of unknown size; the assembler gives
  no translation category and drops the mm values of a series without its pixel size (before:
  the minimum tolerance was used).
- **Box centre:** anterior-posterior midway between the fossa roof and the eminence apex,
  superior-inferior at the apex (assumption 27 narrowed to left-right).
- **Safety metric:** per patient, consensus or surgical reference (manifest
  `labels.reference_standard`, data card 0.2.0), a miss = `ddwor = false`, point estimate ≤ 2 %
  and one-sided 95 % exact upper bound ≤ 5 % (59 / 93 / 124 reproduced); model card 0.3.0;
  tmj_flags 0.4.0 with `null_means: not_cleared` (the planner's side is a gate of the
  integration).

## Decisions of 2026-11-08 (ADR-0014)

- **Tolerances of H5:** UIDs exactly (SOP class, FrameOfReferenceUID), numeric tags within a
  tolerance — orientation 0.5°, pixel size 1 % (of the series median), slice step 5 % (per
  stack, and against SpacingBetweenSlices); a frame without a position fails the slice-step
  check (assumption 31 corrected).
- **NIfTI from DICOM:** manifest `source.dicom_tags` maps each NIfTI to its dcm2niix JSON or
  DICOM tags; mm outputs when provenance (MR, ORIGINAL) and orientation agree, and pixel size,
  matrix and slice step when the JSON has them (assumption 37); only those keys are read,
  nothing of the JSON is written out.
- **2D:** written in pixel units; the declared size counts only on a raster of the declared
  image matrix and only for the width check (assumption 36); an unpublished image with another
  raster is excluded; an unpublished dataset needs both size and matrix; the exporter
  recomputes the width from the sidecar. The 0.7 mm rule is kept (question to the clinician).
- **Angles with square pixels assumed:** rules 0.5.0, band 7° on such slices
  (`angle_uncertainty_deg_aspect_assumed`), flag `aspect_assumed_square` per slice (findings
  0.4.0), in item records and sidecars; data card 0.3.0 `acceptance` — false for 2D datasets,
  refused by the safety gate (assumption 35); clinical definitions v2.5.
- **Box centre:** the 3D midpoint confirmed (already implemented; assumption 27 holds only the
  stand-in until stage (а)).
- **Repository:** the monorepo `dental_os`, `packages/dental-tmj-mri`; the work of 2026-11-06
  and 2026-11-08 delivered as a patch series (`git am -3`, prefix `tmj:`).
- **Found on the way:** a frame without ImagePositionPatient broke the inventory of a
  bilateral series (TypeError; the indices into the slice positions were used as indices into
  the frames, which could also move a joint centre); fixed and tested.

## Decisions of 2026-11-08, evening (ADR-0015)

- **The 0.7 mm rule stays:** the declared 2D size enters both gates (width, 0.7 mm), never a
  mm output (assumption 32 now the clinician's).
- **Sizes per axis of a 2D export:** manifest `pixel_spacing_mm: {horizontal, vertical}`
  (needs `image_matrix`); images on the declared matrix resampled to square pixels along the
  coarser axis (image linearly, mask to the nearest pixel); width from both sizes, 0.7 mm on
  the coarser; another raster excluded even when published; the flag and the 7° band stay;
  the exporter recomputes the expected raster (assumption 35).
- **Post-processing of NIfTI:** the in-plane size verified directly (PixelSpacing and
  Rows/Columns) or through `ReconMatrixPE` along the phase-encoding axis; pixdim against the
  affine; qform against sform; any sign → `mm_unavailable` unless the manifest records the
  documented post-processing (then kept, the signs listed per item, a limitation in the data
  card); provenance and orientation never waived (assumption 37). Data requests ask for
  PixelSpacing and Rows/Columns of every series.

## Decisions of 2026-11-08, 22:05 (ADR-0016)

- **Model grid for 2D:** an export of known size is written on the 0.4 mm grid of the model
  input (the image linearly, the mask to the nearest pixel), still in pixel units with the grid
  in its sidecar; the width check uses the declared sizes on the declared matrix; the exporter
  accepts the width only for a written raster that is the declared matrix on the grid.
- **Published images off the matrix:** kept without a size (unmeasured, `mm_unavailable`, no
  0.7 mm rule — the rule applies per image only where the size is known); angles as usual on a
  raster proportional to the matrix (sizes per axis made square by their ratio), none on a
  raster that is not (`angles_assessable: false`; the assembler drops any angle and reads the
  posterior band as not identified; findings 0.5.0). Unpublished ones are excluded as before.
- **The whole NIfTI transform:** a qform and an sform of opposite handedness (qfac against the
  sign of det(sform)) stop the series for every NIfTI source (H3); a code other than 1 is a sign
  of post-processing; clinical definitions v2.7 (§4.2).

## Decisions of 2026-11-08, 23:19 (ADR-0017)

- **A turn stops like a mirror:** a qform and an sform that point an axis in different
  directions stop the series (`qform_sform_rotated`, S4); only the DICOM orientation and
  position tags of that series lift a stop — the transform in use fits them and the other does
  not — never documentation. A turn about the centre of the volume fits both and stays stopped.
- **The side from X only in a confirmed scanner space:** sides from coordinates for DICOM only
  (manifest, now tested); the crops of a whole head carry a side only when the series' tags
  confirm its scanner space, otherwise `JointSide` is null and the card says so.
- **The anatomical check:** every series a read comes from needs the roof of the fossa ≥ 3 mm
  above the centre of the condyle and the apex of the eminence ≥ 3 mm in front of the roof, or
  it is not processed; missing landmarks count as not checked (assumption 38); clinical
  definitions v2.8 (§4.1).
- **The path without a size keeps the 0.7 mm rule:** any declared size > 0.7 mm excludes the
  dataset's images on any raster; sizes per axis without the matrix are allowed and give no
  angles (§4.2).

## Decisions of 2026-11-09 (ADR-0018)

- **One DICOM slice with its pixels proves a transform:** not the central slice; exactly one
  pair (slice of the file along any axis, one of 8 in-plane orientations) at r ≥ 0.999; the
  pair agrees with exactly one transform; the slice passes the PHI audit (and is audited with
  the source). A resampled volume stays stopped. The proven transform — the qform included —
  is used for the geometry, the mm check and the written file; proofs naming different
  transforms prove nothing; the tags prove a transform when exactly one fits them.
- **The cross-series check:** a series without the eminence apex passes the anatomical check
  when its own transform is strictly more similar than every false variant (three mirrors,
  three turns, and our inversion) to a sagittal series that passed in full, same frame of
  reference, closed mouth; a violated condition always stops; otherwise no mediolateral
  component (§4.1, §4.4).
- **The side's source on every report:** findings 0.6.0 carry «Бік визначено за заголовками
  зображень.» (§4.14); a mirror the same for the whole study is a residual risk of H3,
  verified at the level of a cohort with independent side data (plan, validation).

## Decisions of 2026-11-10 (ADR-0019)

- **Every series against the others of its frame of reference:** pairs in different mouth
  states on the temporal bone above the condyle; any pair that does not match stops every
  series of the group, no majority vote; only a DICOM slice with its pixels releases a series;
  a series without a partner is processed but its joint enters no acceptance test (findings
  0.7.0 `acceptance_eligible`).
- **The margin and the overlap (provisional, rules 0.6.0):** (NMI_own − max NMI_alt) /
  (NMI_own − 1) ≥ 0.10 over eight candidates; ≥ 5 000 voxels with data in both series holding
  the condylar centre (the fossa roof across mouth states), else not made; calibrated on series
  that passed every check with the false variants applied to them.
- **The slice beyond the stop:** a slice proves a file whose header raises no stop, and stops
  one whose voxels it contradicts.

## Self-check (prompt §14)

| Question | Answer |
|---|---|
| Thresholds or norms with a source or a [PARAM]? | 2026-11-10: the new numbers are the clinician's and provisional (margin 0.10, overlap 5 000 voxels; rules 0.6.0, listed in every report), to be calibrated; the calibration's proposal (the middle of the separating interval) and thresholds above 0 are ours (assumption 38). 2026-11-09: the new number is the clinician's (r ≥ 0.999 of the slice proof); the agreement of a slice with a transform reuses the 1 % of the smallest voxel (our reading, assumption 37); the 32 bins of the mutual information are ours (engineering); no margin and no minimal overlap of the cross-series check are set — none was given (open, ADR-0018). 2026-11-08, 23:19: the new number is the clinician's (3 mm of the anatomical check); the turn reuses his 0.5° and the position fit his 1 % (of the smallest voxel, as for the origins: our reading, assumption 37); measuring along the patient axes of the scanner space is our reading (assumption 38). 2026-11-08, evening: no new number — the post-processing checks reuse the clinician's tolerances (0.5°, 1 %, exact integers); the qform–sform origin within 1 % of a voxel and sizes per axis within 1 % counting as one are our readings of the 1 % (assumptions 35, 37). 2026-11-08: the new numbers are the clinician's (tolerances 0.5°, 1 %, 5 %; the band 7°, provisional with the 5° band it widens); the median as the reference of the pixel size, the first frame as that of the orientation and the per-stack slice step are our readings (assumption 31). 2026-11-06: the new numbers are the clinician's (2 % point estimate, 5 % bound, 59 / 93 / 124); the one-sided 95 % exact bound is our reading and reproduces the clinician's minimum sizes (assumption 30); the scale checks of H5 use no number (identity of stored tags); the 140 mm estimate and the pending condyle size are withdrawn. 2026-11-05 (evening): 140 mm and 2 % (both replaced on 2026-11-06). 2026-11-05: the new numbers are the clinician's (200/240 mm, 0.7 mm, ±5 %, box 50 × 50 × 40 mm with our reading of the axes, provisional); the three QA thresholds of the joint localization are pending [PARAM]s (null), so the crop path refuses to run; OCR adds no threshold (the second pass is at twice the resolution of the first). Before: no clinical threshold was added; the decided values of 2026-11-01 carry their basis (`apex_tolerance_mm`: assumption, provisional). Engineering heuristics (face cut plane 35 mm, slab 60 mm, joint spread 20 mm, over-joint margin 5 mm, split ratios, minimum length of searched strings) are labelled "ours" in code and in ADR-0009; the 2D large-FOV limit reuses the stage-0 value (ADR-0004); the secondary-construction guards use no number |
| Indeterminate / not assessable states? | A series whose orientation anatomy does not confirm, or cannot check, is not processed — limitation and review reason in the findings (ADR-0017); unmapped values stop the import; reduction is not derived without a clean closed/open pair (reason recorded); external labels keep `opening_adequacy = not_assessable`; mm outputs not assessable when a 2D dataset has no pixel size; a face that cannot be placed excludes the volume |
| Side checked? | DICOM: stage-0 resolution, a conflict makes the series unclassified; a table side is used only when all rows of the patient agree; 2D / NIfTI: side declared by the dataset and compared with detection where possible; a side from X only in a confirmed scanner space — coordinates give a side for DICOM only, and whole-head crops without a confirmed space carry none (2026-11-08, 23:19) |
| No PHI in code, logs, tests, examples? | Synthetic data only; shareable outputs hold refs salted with a secret kept in a key store apart from the data, no paths, patient keys or received file names, and are scanned after writing (tested); terminal output holds no identifiers, also on unexpected errors (tested); the local-only folder is owner-only |
| Tests pass, versions pinned, reproducible? | 358 tests pass on Python 3.11 (locked versions) and 3.13 (2026-11-10; 350 on 2026-11-09, 338 at 23:19 on 2026-11-08, 333 at 22:05, 328 that evening, 320 earlier that day, 305 on 2026-11-06; 298 on 2026-11-05 evening, 242 on 2026-11-01); mutation runs remove the new safeguards one at a time (15 of ADR-0012, 28 of ADR-0013, 44 of ADR-0014, 24 of ADR-0015, 21 of ADR-0016, 33 of ADR-0017, 33 of ADR-0018, 25 of ADR-0019) and every removal is caught by the tests; SimpleITK added to the lock (extra `localize`), the other pins unchanged; pyflakes clean; lock regenerated with the new `data` extra (same pinned versions); seeds, manifest hash, received files and their coverage of the source, importer commit and package hash, tool versions and the dataset hash in every data card; re-import reproducibility tested |
| Limitations and decision-support label? | Data cards carry limitations and gate reasons; every report carries the disclaimer, the out-of-scope block and, since 2026-11-09, the side's source (findings 0.6.0); since 2026-11-10 each joint says whether it may enter an acceptance test (findings 0.7.0) |
| No accuracy claims without data? | None |
| Section 4 unchanged? | Changed only as the clinician decided on 2026-11-01 (four follow-up points; rules 0.3.0, clinical-definitions v2.1), on 2026-11-03 (clarification 3; rules 0.4.0, clinical-definitions v2.2) on 2026-11-05 (the safety metric in 4.14, its wording only; clinical-definitions v2.3) on 2026-11-06 (4.6: a missing PixelSpacing is unknown, never 1.0; 4.14: the final form of the safety metric; clinical-definitions v2.4) and on 2026-11-08 (4.2: the 7° band with square pixels assumed; 4.14: such images in no acceptance criterion; rules 0.5.0, clinical-definitions v2.5; that evening and at 22:05 the scope of that assumption, v2.6 and v2.7; at 23:19 4.1, the anatomical check of each series, and 4.2, no angle for sizes per axis without the matrix, v2.8) and on 2026-11-09 (4.1 and 4.4: the cross-series check and the mediolateral component; 4.14: the side's source on every report; v2.9) and on 2026-11-10 (4.1: every series cross-checked, the margin and the overlap; 4.14: a series without a partner out of acceptance tests; rules 0.6.0, v2.10); label targets are the rule domains |

## Open

- A labelled TMJ cohort (gate criterion 1).
- Repository: the module lives in the monorepo `dental_os` (`packages/dental-tmj-mri`,
  decision 2026-11-08, item 5). Closed on 2026-11-17: the twelve commits of 2026-11-06 …
  2026-11-13, delivered until then as a patch series, are on `main` (`948070a` … `a566fd5`);
  since then the code exists only on `main`, and a session that cannot push stops and says so
  (`docs/gates/audit-2026-11-18.md`, step 1).
- IXI crops: the QA thresholds of the joint localization, a whole-head template with its joint
  boxes, and (main path) SynthRAD2025 with a mandible model.
- The H4 gate (pseudo-ID mix-up) is built with the integration.
- The cross-series check needs stage (а): landmarks, the segmentation of the temporal bone for
  pairs in different mouth states, and the calibration of the provisional margin and overlap
  (ADR-0019); our readings in assumptions 31, 37 and 38.
- The planner's handling of `null` ("not cleared") is a gate of the integration, like H4.
