# ADR-0015: Decisions of 2026-11-08, evening (the 0.7 mm gate, sizes per axis of a 2D export, post-processing of NIfTI)

Status: accepted (decided by the clinician on 2026-11-08 at 19:16, applied the same day);
superseded in part by ADR-0016 (22:05): a published image off the matrix is kept without a size,
a 2D export of known size goes onto the 0.4 mm model grid, and a mirrored qform/sform stops a
NIfTI series.
Verbatim text: `docs/inputs/decisions-2026-11-08b.md` (answers to the question and two of the
readings of ADR-0014). Supersedes in part ADR-0014: a dcm2niix JSON alone no longer gives
millimetres — the file must also show that it was not cropped or resampled after the
conversion.

## Decisions and implementation

| # | Decision | Implementation |
|---|---|---|
| 1 | Keep the 0.7 mm rule. "Only the field-of-view check" meant "only gates, never mm outputs": the declared pixel size enters both gates, the field of view and 0.7 mm. The 0.7 mm rule only removes images, so an error in the declared size costs at most one training image — 2D exports enter no acceptance criterion | No code change for a single declared size; assumption 32 is now the clinician's. A size per axis (item 2) enters both gates too: the width from both sizes, the 0.7 mm rule on the coarser one |
| 2 | Yes: one declared number means the same square-pixel assumption. If a source ever names different sizes per axis, resample by the declared ratio; keep the flag and the 7° band | Manifest `orientation_2d.pixel_spacing_mm` takes `{horizontal, vertical}` (mm between columns and between rows of the image as displayed; needs `image_matrix`). `sources.square_raster` / `resample_to_square`: an image whose raster is the declared matrix is resampled to square pixels along its coarser axis to the finer pixel — the image linearly, its mask to the nearest pixel (no label value mixed); sizes within 1 % count as one. Width check on the square pixel of the written raster (= both declared sizes), 0.7 mm rule on the coarser size. With sizes per axis an image whose raster is not the declared matrix is excluded even when the dataset is published (its aspect cannot be told). Sidecar `ResampledToSquarePixels`; the exporter recomputes the expected raster from the declared matrix and sizes. `aspect_assumed_square` and the 7° band stay (assumption 35) |
| 3 | Almost: provenance and orientation show that the size came from the DICOM, not that the volume was not cropped or resampled afterwards. Add: the NIfTI length along the phase-encoding axis (`PhaseEncodingDirection` or `PhaseEncodingAxis`) must equal `ReconMatrixPE` of the same JSON; pixdim must match the affine and the qform the sform; if these conditions fail, millimetres only when the dataset's documentation describes the post-processing, otherwise `mm_unavailable`; ask the authors for PixelSpacing and Rows/Columns of each series, for a direct comparison | `classify.nifti_scale_from_tags` (assumption 37): provenance, unit and orientation stay required. Signs of post-processing (`POSTPROCESSING_REASONS`): the in-plane size verified directly (PixelSpacing within 1 % AND Rows/Columns exactly) or through `ReconMatrixPE` along the phase-encoding axis (exactly) — neither available: `inplane_size_not_verifiable`; SpacingBetweenSlices 5 %; `nifti_header_reasons`: pixdim within 1 % of the axes of the affine in use, qform = sform (each axis 0.5° and 1 %, origin within 1 % of the smallest voxel), both transforms set. Any sign → `mm_unavailable`, unless the manifest records the documented post-processing (`source.dicom_tags.postprocessing`: where it is documented and what was done) — then the mm are kept, the signs listed per item (`scale_waived_by_documentation`) and the data card says `mm_scale_relies_on_documented_postprocessing`. `imageio.nifti_transforms` reads pixdim, qform and sform without the voxels. Data requests ask for PixelSpacing and Rows/Columns of every series and a description of any post-processing |

## Checks

- 328 tests pass on Python 3.11 (locked versions) and 3.13 (320 before; 8 new, two changed to
  the new rules); pyflakes clean; rules unchanged (0.5.0, same configuration hash); examples
  unchanged.
- Mutation run: 24 new safeguards removed one at a time — each post-processing sign
  (ReconMatrixPE, the size not verifiable, size and matrix both needed for the direct check,
  the phase-encoding direction and its sign, pixdim against the affine, qform against sform
  with its orientation, scale and origin, both transforms set), the documentation (read from
  the manifest, waiving only the signs, recorded per item and in the card), and for sizes per
  axis the resampling, its axis, the mask to the nearest pixel and its following the image,
  the exporter's expected raster, the 0.7 mm rule on the coarser size, the exclusion of
  another raster when published, the width from the square pixel and the matrix the manifest
  needs; every removal makes a test fail.

## Open after this ADR

- Our readings to confirm: in assumption 35, resampling to the finer pixel and exclusion of a
  published image whose raster is not the declared matrix when sizes are given per axis; in
  assumption 37, the origin tolerance of the qform–sform comparison (1 % of a voxel) and a
  header with only one of the two transforms counting as a sign of post-processing.

## Consequences

- A cohort delivered as dcm2niix NIfTI gives millimetres only when its JSON files carry
  `ReconMatrixPE` with the phase-encoding axis (dcm2niix writes them when the DICOM has
  InPlanePhaseEncodingDirection), or the authors add PixelSpacing and Rows/Columns per series,
  or its documentation describes any cropping or resampling.
- A 2D cohort with sizes per axis is usable only with its image matrix; its images are
  resampled to square pixels at import and stay out of every acceptance criterion.
