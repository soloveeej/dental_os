# ADR-0016: Decisions of 2026-11-08, 22:05 (the model grid for 2D exports, published images off the matrix, the whole NIfTI transform)

Status: accepted (decided by the clinician on 2026-11-08 at 22:05, applied the same night);
superseded in part by ADR-0017 (23:19): the 0.7 mm rule applies to every declared size on any
raster, sizes per axis without the matrix are allowed and give no angle, and a turn between
the qform and the sform stops the series like a mirror.
Verbatim text: `docs/inputs/decisions-2026-11-08c.md` (answers to the three readings left open
by ADR-0015). Supersedes in part ADR-0015: a published 2D image whose raster is not the declared
matrix is no longer excluded, and a 2D export of known size goes onto the model grid instead of
only being made square.

## Decisions and implementation

| # | Decision | Implementation |
|---|---|---|
| 1 | Yes: the coarser axis is brought to the finer one (reducing the finer loses detail); intensities linearly or by B-spline, masks by nearest neighbour. Addition: when the pixel size is known, resample the image at once to the standard 0.4 mm grid, as DICOM — a normalisation of the model input, not a millimetre output, so the declared size may be used | `sources.MODEL_GRID_2D_MM` = 0.4 (the in-plane grid of the model input for 2D series, plan: architecture choices). A 2D export whose size is known (the declared size on a raster of the declared matrix) is written on that grid: `grid_raster` (unchanged when both sizes are within 1 % of 0.4 mm), `resample_raster` — the image linearly, its mask to the nearest pixel. The file stays in pixel units (unit "unknown") and gives no mm; the sidecar says `ModelGridMm: 0.4`. The width check uses the declared sizes on the declared matrix (`fov_mm_2d`, both axes; `face_risk(..., fov_mm_2d)`), and the exporter recomputes it only when the written raster is exactly the declared matrix on the grid. The ratio rule (coarser to finer) remains for an image whose aspect is known but not its size (item 2) |
| 2 | No: do not exclude published images. The exclusion is for unpublished ones only, which without a size cannot pass the privacy check. A published image on another raster takes the path "published without a size": `mm_unavailable`, the 0.7 mm rule does not apply. A raster proportional to the declared matrix: angles as usual. Not proportional: no angles — cropping cannot be told from non-uniform scaling | An unpublished image off the matrix is excluded as before (`raster_not_matching_declared_matrix`); a published one is kept unmeasured (`single_2d_slice_fov_unknown`), mm unavailable. The 0.7 mm rule is applied per image, only where the size is known. `sources.proportional`: the raster scaled from the matrix by one factor (within 1 %) — angles as usual, sizes per axis made square by their ratio (sidecar `ResampledToSquarePixels`); otherwise `angles_assessable: false` (record, sidecar `AnglesAssessable`, data-card limitation `angles_not_assessable_raster_not_proportional_to_declared_matrix`). Assembler: `ClosedSlice.angles_assessable` — such a slice gets no angle (any given is dropped), its posterior-band criterion is `not_identified` with the reason `angles_not_assessable_aspect_unknown`; findings 0.5.0 carry the flag per slice. Clinical definitions v2.7 (§4.2) |
| 3 | Yes, but compare the whole transform, not only the origin: the origin does not notice a mirror. With the slice axis inverted in one of the transforms, lateral and medial slices swap, and in a bilateral series the sides (H3, S4). Compare the directions within 0.5°, the scales within 1 %, and the handedness: qfac must match the sign of the determinant of the sform — otherwise the series is not processed. A header with only one transform is post-processing (dcm2niix writes both with code 1); any code other than 1 too | `classify.transforms_mirrored` (qfac against the sign of det(sform)); `imageio.nifti_transforms` returns qfac. Every NIfTI source (with or without DICOM tags) whose two transforms have opposite handedness is excluded at discovery (`qform_sform_mirrored`); in the mm check the same reason is blocking and never waived by documentation. `nifti_header_reasons`: the directions (0.5°), scales (1 %) and origins (1 % of a voxel) of qform and sform compared as before; a code other than 1 on a transform that is set is a sign of post-processing (`xform_code_not_1`), as is a header with one transform |

## Checks

- 333 tests pass on Python 3.11 (locked versions) and 3.13 (328 before; 5 new, seven changed to
  the new rules); pyflakes clean; rules unchanged (0.5.0, same configuration hash); the
  synthetic findings example regenerated (findings 0.5.0).
- Mutation run: 21 new safeguards removed one at a time — the 0.4 mm grid, the resampling of a
  known size onto it and the 1 % already on it, the intensities linearly and the masks to the
  nearest pixel, the field from both axes, the exporter's grid raster, the 0.7 mm rule only on
  a known size, the published image kept, the angles dropped off a non-proportional raster and
  the 1 % of proportionality, the ratio for sizes per axis, the assembler dropping angles and
  computing none, the flag in findings, sidecar and card, the mirror detected, its series not
  processed and the mirror never waived, codes other than 1; every removal makes a test fail.

## Open after this ADR (both answered on 2026-11-08 at 23:19, ADR-0017)

- A direction disagreement between qform and sform that is not a mirror (a rotation by 180°
  about one axis turns two axes) can also put a joint on the other side; it stays a sign of
  post-processing that the documentation can waive. Whether it should stop the series like a
  mirror is a question to the clinician.
- The 0.7 mm rule no longer applies to a published dataset that declares a size without the
  image matrix: such a size is not known for any raster (assumption 36), so its images take
  the path without a size (our reading, assumption 32).

## Consequences

- Imported 2D exports of known size are on the 0.4 mm model grid already; stage (а) treats
  them like the DICOM 2D series, reading `ModelGridMm` from the sidecar, never a scale.
- Stage (а) sets `ClosedSlice.angles_assessable` from the sidecar (`AnglesAssessable`) as it
  sets `aspect_assumed_square`.
- A NIfTI cohort whose files mirror one transform against the other loses those series
  entirely; IXI is to be checked for it when it is imported.
