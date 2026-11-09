# ADR-0017: Decisions of 2026-11-08, 23:19 (a turned transform stops like a mirror, the side from X only in a confirmed scanner space, the anatomical check; the 0.7 mm rule on the path without a size)

Status: accepted (decided by the clinician on 2026-11-08 at 23:19, applied the same night);
superseded in part by ADR-0018 (2026-11-09): one DICOM slice with its pixels is a technical
proof too, a proof names one transform — the qform included — and a series without the three
landmarks may pass the anatomical check by the cross-series check.
Verbatim text: `docs/inputs/decisions-2026-11-08d.md` (answers to the two questions left open
by ADR-0016). Supersedes in part ADR-0016: the 0.7 mm rule applies to every declared size,
whatever the raster; a published dataset may declare sizes per axis without the matrix (no
angles); a turn between the two transforms is no longer a sign the documentation can waive.

## Decisions and implementation

| # | Decision | Implementation |
|---|---|---|
| 1 | Yes, stop as with a mirror: a turn by 180° can swap the sides or reverse anterior-posterior and superior-inferior, and with them the categories of disc displacement go wrong. This is S4, so only a technical proof lifts the stop, not documentation: the DICOM orientation and position tags of this series from its authors | `classify.transforms_rotated`: both transforms set, not mirror images, and an axis pointing in another direction (> 0.5°). `classify.orientation_stops` gives `qform_sform_mirrored` or `qform_sform_rotated`; discovery excludes such a series and the mm check lists the reason as blocking, never waived. The proof, `classify.orientation_proven`: the transform in use (the sform) fits the series' tags and the other transform does not (`classify.fits_dicom_geometry`: two axes along the row and the column of ImageOrientationPatient within 0.5°, either sign, and the first pixel of a slice at each ImagePositionPatient given — one slice or every slice — within 1 % of the smallest voxel). `ImagePositionPatient` is read from the JSON of `source.dicom_tags`. A proven series is kept (`orientation_proven_by_dicom_tags`), its mm check records `orientation_proof`, and the other signs of post-processing still count (assumption 37) |
| 1a | The sign of X is a side only in a confirmed scanner space: after post-processing the origin is often moved to the centre of the volume and X no longer means the side; then the side comes only from the dataset's metadata or from DICOM | The manifest allows a side from coordinates (`from: detected`) for DICOM trees only, as before; now tested. The one path that took sides from X — the crops of a whole head, placed by registration to the joint template — now gives a side only when the scanner space is confirmed (`scanner_space_confirmed`: the series' DICOM tags fit the transform in use). Otherwise the two crops carry no side (`JointSide` null, files `_a` and `_b`), the record says `sides_confirmed: false` and the data card names the limitation |
| 1b | An anatomical check for every series with geometry: the roof of the fossa above the centre of the condyle, and the apex of the eminence in front of the roof, each by ≥ 3 mm. A violation means the series is not processed. It catches a turned orientation even when qform and sform agree | `rules/geometry.orientation_check` (`ORIENTATION_MARGIN_MM` = 3.0, along superior +z and anterior −y of LPS). Assembler: `SeriesLandmarks` per series in `JointInput.series_landmarks`, `JointInput.ml_series_ref` for the coronal series of the mediolateral component; `orientation_failures` and `without_series` drop the reads of a series that is not processed; limitation `series_not_processed:<kind>` and the review reason `series_not_processed_<kind>`. Our reading, assumption 38: the check is a gate, so a series without all three landmarks is not processed either (`orientation_not_checked`), and when a named series is not processed, the reads that do not say their series go too. The synthetic examples carry landmarks that agree with anatomy, so their findings are unchanged |
| 2 | The path "without a size", yes, but with the 0.7 mm rule: a size without the matrix gives no millimetres, but it describes the acquisition. Above 0.7 mm the acquisition is coarse on any raster, so the image is excluded; ≤ 0.7 mm confirms nothing and the image takes the usual path without a size. If the declared sizes per axis differ, no angles | The importer applies the rule per dataset to the declared size — the coarser one with sizes per axis — on any raster, published or not (`inplane_pixel_gt_0_7mm`). The manifest no longer requires the matrix for sizes per axis; without it such images get `angles_assessable: false` (note `declared_sizes_differ_without_matrix`, data-card limitation `angles_not_assessable_sizes_per_axis_without_matrix`). A published raster proportional to the declared matrix keeps the declared ratio and its angles (ADR-0016, item 2; our reading, assumption 35) |

## Checks

- 338 tests pass on Python 3.11 (locked versions) and 3.13 (333 before; five new, one replaced —
  sizes per axis no longer need the matrix — and five changed to the new rules); pyflakes
  clean; rules unchanged (0.5.0, same configuration hash); the synthetic examples unchanged.
- Mutation run: 33 new safeguards removed one at a time — the turn detected, its 0.5°, the turn a
  stop, the stopped series not processed, documentation never lifting it, only the proof lifting
  it (mm check and discovery), the proof needing the transform in use to fit and the other not
  to, the position within 1 % of a voxel, the first-pixel corner by direction, every slice
  position, the directions within 0.5°, the side from coordinates for DICOM only, the crop
  side only in a confirmed space and the tags fitting for it, the two anatomical conditions,
  their 3 mm and its boundary, the assembler not processing a failing series, landmarks
  missing counting as not checked, a read naming no series, the mediolateral component and its
  series, the unattributed reads dropped and only when a named series fails, landmarks of
  other series ignored, the limitation, the 0.7 mm rule on any raster and on the coarser axis,
  no angles for sizes per axis without the matrix and the card limitation; every removal makes
  a test fail. The first run missed one: the test dropped a slice's series and the series of
  the mediolateral component in the same case, and the second alone kept the result; the case
  was split, and the removal is now caught.

## Open after this ADR (answered on 2026-11-09, ADR-0018)

- The tags cannot prove a transform when both transforms fit them: a turn by 180° about the
  centre of the volume, or a mirror through its middle plane, leaves the volume in place, and
  only the pixel data tell which voxel holds which pixel. Such a series stays stopped. Whether
  one DICOM slice of the series with its pixel data would count as the technical proof is a
  question to the clinician.
- No check sees a left-right mirror present in both transforms (the anatomical check measures
  superior and anterior only). For whole heads the crops now carry no side unless the scanner
  space is confirmed; single-joint NIfTI and 2D exports take their side from metadata.
- Stage (а) must give, for every series a read comes from, the three landmarks in scanner
  coordinates, and name the series of every read (slices, the mediolateral component). In a
  coronal series the apex of the eminence must be found in the stack, or its mediolateral
  component is not processed.
- Training imports carry no landmarks; the anatomical check applies to them once stage (а)
  gives landmarks for their series (assumption 38).

## Consequences

- A NIfTI cohort whose transforms disagree in direction loses those series unless its authors
  give, for each series, ImageOrientationPatient and ImagePositionPatient (data requests).
- IXI crops have no side: they are for self-supervised pre-training, which uses none.
- Stage (а) fills `SeriesLandmarks` for every series it reads and `ml_series_ref`; the
  assembler processes nothing without them.
