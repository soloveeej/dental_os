# Assumptions

Source: the clinician's answers of 2026-10-29 (items 1–12, verbatim Ukrainian original in
`docs/inputs/answers-2026-10-29.md`; item 6 revised by the clinician on 2026-11-03), the
decisions of 2026-10-31 (items 13–16, `docs/inputs/decisions-2026-10-31.md`) and clarification
3 of 2026-11-03 (item 17 and the register rule; items 18–25 entered under that rule: 18–19 from
items 2 and 11 of the same clarification, 20–25 our readings of items 4, 6, 8 and 9;
`docs/inputs/answers-2026-11-03.md`) and the decisions of 2026-11-05 (item 26, the invariant the
clinician put into the register; items 27–30 our readings of items 1, 3 and 4 entered under the
register rule; `docs/inputs/decisions-2026-11-05b.md`) and the decisions of 2026-11-06 (items
27 and 30 narrowed to what the clinician left open, item 29 withdrawn, items 31–35 our readings
of items 1 and 3 entered under the register rule; `docs/inputs/decisions-2026-11-06.md`) and the
decisions of 2026-11-08 (items 27, 31, 32 and 35 settled or corrected by the clinician and
narrowed to what remains ours; items 36–37 our readings of item 1 entered under the register
rule; `docs/inputs/decisions-2026-11-08.md`) and the decisions of the same evening (items 32,
35 and 37 settled or extended by the clinician; `docs/inputs/decisions-2026-11-08b.md`) and of
22:05 (items 32, 35, 36 and 37 settled or extended; `docs/inputs/decisions-2026-11-08c.md`) and
of 23:19, 2026-11-09 and 2026-11-10 (item 38, the clinician's anatomical and cross-series checks
with our readings; `docs/inputs/decisions-2026-11-08d.md`, `-09.md`, `-10.md`) and the report
generator of stage R (item 39, our reading of prompt section 5 entered under the register rule,
confirmed by the clinician on 2026-11-12; item 40, our reading of his approval of the report
glossary; ADR-0020, ADR-0021) and the review page of stage R (items 41–42, our readings of
prompt section 5 and of the planner's null contract, entered under the register rule; ADR-0022). Engineering numbers of the import stay in ADR-0009, not here (decision 2026-11-05, item 2). By
decision of the clinician this file contains exactly these items. Where no fact is available,
the most cautious option is taken.

**Register rule** (decision 2026-11-03, item 3): every basis that is our assumption is written
both in the definition of the parameter (`src/tmjmri/rules/tmj_rules.yaml`) and in this file.

1. Mouth opening is not standardised and its value in mm is unknown; the degree of opening
   is judged from the images only (condylar translation, clinical definitions §4.6).
2. There are no clinical data; the DDwoR opening subtype is `unknown`; `clinical_input.json`
   exists as a schema only.
3. Data are only de-identified open data or data obtained under a data-use agreement (DUA);
   the project holds no personal data; sources and licences are listed in
   `docs/data-licenses.md`.
4. Integration is a JSON export only (`tmj_findings.json`, `tmj_flags.json`), keyed by the
   pseudo-ID table shared with aligner-seg and dental-ct.
5. There are no human experts: labels come from the datasets; adjudication is done by an
   ensemble; the `indeterminate` threshold is chosen so that specificity is ≥ 0.95.
6. The rule "indeterminate = one of the two criteria met" is confirmed verbatim by Table 2 of
   Ahmad & Schiffman 2016 (2026-11-03); raw measurements are stored all the same.
7. The mapping of effusion scales Larheim → RDC/TMD (none_or_minimal → absent,
   moderate → slight, marked/extensive → frank) is our decision.
8. The attribution of the concentricity formula to Pullinger et al. 1985 is confirmed by
   secondary sources; the 1985 full text was not opened.
9. The field of view of the clinic's CBCT is unknown; dental-ct checks condylar coverage
   itself.
10. Clinical or instrumental data more than 30 days away from the MRI are not used.
11. Regulatory: personal non-commercial use, not placing on the market; Cabinet of Ministers
    of Ukraine Resolution No. 759 of 10.06.2026 and the EU AI Act do not apply; the date the
    regulation enters into force is to be checked before any widening of the user group.
12. 0.55 T and 7 T are accepted without validation; 1.5 T and 3 T are the basis.
13. The parameter values of the decision of 2026-10-31 (item 5 table: `apex_tolerance_mm`,
    `translation_min_mm`, `disc_motion_min_mm`, `angle_uncertainty_deg`, `jma_tolerance_mm`)
    are preliminary; they are marked `provisional: true` in the configuration, whose hash is
    written into every report.
14. `normal` requires the disc to be identified and normal on at least one slice in each third
    of the joint (lateral, central, medial).
15. The JMA comparison uses chords (MRI: condylar-centre displacement after registration on
    the temporal bone; JMA: start-to-end distance of the condylar-point trajectory at maximal
    opening) with a tolerance of 3 mm.
16. The 12:00 vertical is the S–I axis of the oblique-sagittal image, as a proxy for the
    perpendicular to the Frankfort horizontal.
17. Bases of the five provisional values (one line each; the same text is in the parameter
    definitions):
    - `apex_tolerance_mm`: about 2 pixels of localisation error of the top of the condylar
      head and of the eminence apex.
    - `translation_min_mm`: above the registration error (about 1 pixel) and below any
      meaningful translation.
    - `disc_motion_min_mm`: about 4 pixels.
    - `angle_uncertainty_deg`: 1 pixel (0.5 mm) tangential at a condylar radius of 5 mm is
      about 5.7°; to be replaced by the empirical spread of the ensemble when data exist.
    - `jma_tolerance_mm`: assumption; the JMA kinematic condylar point and the anatomical MRI
      centre differ, so rotation adds an error of the order of the point offset × sin(angle),
      which 3 mm covers.
18. The line to the posterior band: Shaefer et al. 2012 "the tangent to the posterior band" is
    taken as the line from the condylar centre to the junction of the posterior band with the
    bilaminar zone (operational equivalence, our reading); the tangent angle is computed as a
    control (`pb_line_landmark`; decision 2026-11-03, item 2).
19. The grade-2 size of the subcortical pseudocyst, 2 mm, is taken by the structure of the DJD
    criteria, not verbatim (`djd_grade2_size_mm`; decision 2026-11-03, item 11).
20. The joint box "≈ 50 × 50 × 40 mm" is read as 40 mm left-right, 50 mm anterior-posterior and
    50 mm superior-inferior: the condyle is narrower medio-laterally than the fossa–eminence span
    is long (`localize/localizer.yaml` `box_mm`, `deid/crop.py`; decision 2026-11-03, item 6).
    The axes were confirmed by the clinician on 2026-11-05 (item 1).
21. "Deviation of the proportions up to ± 5 %" is read as ± 5 percentage points of each split's
    share among the patients assigned by hash; the external test is not counted
    (`splits.SPLIT_TOLERANCE_PCT_POINTS`; decision 2026-11-03, item 9).
22. A 2D export whose plane is unknown gets the stricter width limit, 200 mm
    (`face.fov_limit_2d`; decision 2026-11-03, item 4).
23. The second OCR pass runs at twice the resolution of the first, and a word counts only when
    both passes find it at the same place (`deid/ocr.py`; decision 2026-11-03, item 8).
24. "Bone in the box" is checked on MRI by proxy: the similarity of the volume's joint box to
    the template's joint box after registration (`localize/localizer.yaml` `box_similarity_min`;
    decision 2026-11-03, item 6). On CT it is checked directly.
25. A patient with series from a held-out scanner and from other scanners keeps the split of
    his hash, and his held-out series are dropped, so a new series never moves a patient from a
    training split into the external test (decision 2026-11-03, item 9).
26. Invariant (the clinician's, decision 2026-11-05, item 2): no defacing cut of ADR-0009
    crosses a joint box. The cut is measured from the most anterior joint of the study, and a
    cut that would enter any joint box is refused, so the volume is excluded instead
    (`deid/face.py` `deface`, `CutCrossesJointBox`).
27. The centre of the joint box is placed by the clinician (decisions 2026-11-05, item 1,
    2026-11-06, item 2, and 2026-11-08, item 4): anterior-posterior midway between the roof of
    the fossa (12:00) and the apex of the eminence (its lowest point), superior-inferior at the
    level of the apex, left-right midway between the two points in 3D (on an oblique-sagittal
    slice they differ by a few millimetres left-right). Our reading is only the stand-in: until
    stage (а) finds these landmarks, a box around a TMJ series is centred on the joint
    reference of its study (the mean centre of that side's sagittal series, closed and open
    mouth together), and the whole-head template path uses centres defined once on the
    template the same way (`deid/crop.py` `temporal_anchor`, `localize define`).
28. "2D series" / "3D volume" (decision 2026-11-05, item 1) are told apart by MRAcquisitionType
    (DICOM) or the manifest attribute `acquisition`; an unknown type is checked as 3D, the
    stricter rule (`deid/crop.py` `box_inside_volume`, `datasets/sources.py`).
29. Withdrawn on 2026-11-06 (decision 2026-11-06, item 1): there is no anatomical scale, so the
    condylar head is not measured; an unpublished 2D dataset without a pixel size is not
    imported.
30. The safety metric is the clinician's (decision 2026-11-06, item 3): per patient, only on a
    consensus or surgical reference; a miss is any output that gives `ddwor = false`; met when
    the point estimate is ≤ 2 % and the upper bound ≤ 5 %; at least 59 / 93 / 124 patients
    with 0 / 1 / 2 misses. Our readings: the bound is the one-sided 95 % exact (Clopper–Pearson)
    upper bound, which yields exactly those minimum sizes; the test is the external test (a
    held-out centre or scanner); a patient counts when at least one of his joints has a DDwoR
    reference (summary label `ddwor`, or a displaced disc with reduction "no") and is missed
    when any such joint gets `ddwor = false`; the reference standard is declared per dataset,
    as published (manifest `labels.reference_standard`) (`validation.py`,
    `datasets/integrity.py`).
31. The anatomy-independent checks of H5 (decisions 2026-11-06, item 1, and 2026-11-08, item 3).
    The clinician's: UIDs are compared exactly, numeric tags within a tolerance — orientation
    0.5°, pixel size 1 %, slice step 5 % (an exact comparison would also break the check of a
    NIfTI against its DICOM: pixdim is stored as float32). Our readings: "only original MR
    images" — every file has the SOP class MR or Enhanced MR, the same UID in every file, and
    ImageType value 1 ORIGINAL; the UIDs compared are that SOP class and FrameOfReferenceUID
    (present and the same in every file); each value of PixelSpacing of every frame within 1 %
    of the series median; Rows × Columns the same in every frame (integers, exactly); the row
    and the column direction of every frame within 0.5° of the first frame; the slice step:
    in each stack (each joint of a bilateral series apart) the steps between slice positions
    within 5 % of their median, and that median within 5 % of SpacingBetweenSlices when the
    tag is present; a frame without ImagePositionPatient fails it (its step cannot be
    checked). A series that fails gives no millimetres (its translation is not
    assessable); its other outputs are unaffected (`ingest/classify.py` `mm_scale`,
    `ingest/gates.py`).
32. Millimetres come only from an original MR image (decisions 2026-11-06 and 2026-11-08,
    item 1, the clinician's): a DICOM series that passes item 31, or a NIfTI converted from
    DICOM whose JSON or DICOM tags vouch for it (item 37). A 2D export gives no mm outputs: it
    is written in pixel units, and its declared pixel size enters only the gates — the width
    check (H6, under item 36) and the 0.7 mm rule (decision 2026-11-03, item 4) — and the
    resampling to the model grid (item 35), never a mm output (decisions 2026-11-08 evening,
    item 1, and 22:05, items 1–2). The 0.7 mm rule applies to every declared size, whatever the
    raster, the matrix or the publication: a size without the matrix gives no millimetres but
    describes the acquisition itself, so above 0.7 mm every image of the dataset is excluded,
    and at most 0.7 mm it confirms nothing — the image takes its usual path, with or without a
    size (the clinician's, 23:19, item 2, replacing 22:05, item 2 on this point). Our reading:
    with sizes per axis the coarser one counts (`datasets/importer.py` `_mm_status` and `_run`).
33. A NIfTI file whose spatial unit is not set has an unknown voxel size, like a missing
    PixelSpacing: it is never measured against the joints (the face check excludes it) nor
    localized; a file we write for an unknown pixel size carries the unit "unknown"
    (`datasets/imageio.py`, `deid/face.py`).
34. "null = not cleared" (decision 2026-11-06, item 3) is applied to every flag of tmj_flags,
    not only `ddwor`; every file carries `null_means: not_cleared` (`schemas/tmj_flags.schema.json`).
35. Angles on a 2D export assume square pixels (decision 2026-11-08, item 2, the clinician's:
    the pixel size may be wrong by a factor, the aspect ratio by a few percent at most; a 10 %
    stretch moves an angle near 15° by about 1.4°). His conditions: the flag
    `aspect_assumed_square`, the angle band 7° instead of 5°, and no acceptance criterion for
    such images. Also his: every 2D export carries the flag, with or without a declared size —
    one declared number is the same square-pixel assumption (2026-11-08 evening, item 2); an
    image whose size is known is resampled at once to the 0.4 mm grid of the model input, as
    the DICOM 2D series are — a normalisation, not a millimetre output (22:05, item 1); an
    image whose aspect is known but not its size (a published raster proportional to the
    declared matrix, sizes per axis) is made square by the declared ratio, the coarser axis
    brought to the finer, since reducing the finer loses detail; intensities linearly (or by
    B-spline), masks by nearest neighbour; a published raster not proportional to the declared
    matrix gets no angle at all, since cropping cannot be told from non-uniform scaling (22:05,
    items 1–2). Our readings: the 7° band (`angle_uncertainty_deg_aspect_assumed`) replaces
    `angle_uncertainty_deg` wherever that is used on such a slice — the borderline bands around
    15° and 10° and the tangent control; "no acceptance criterion" is enforced per dataset: the
    data card of a 2D dataset declares `acceptance.eligible: false` and the safety gate refuses
    it; the other acceptance criteria (κ, sensitivity, specificity) are to read the same field
    when they are built. Sizes within 1 % (the pixel-size tolerance) count as one, and as
    already on the grid when within 1 % of 0.4 mm; a raster is proportional when its two scale
    factors from the matrix agree within 1 %; the written file stays in pixel units and records
    the grid in its sidecar (`ModelGridMm`); a slice without angles keeps its other criteria
    and its posterior-band criterion is `not_identified`. Also the clinician's (23:19, item 2):
    sizes per axis without the matrix give no angle — nothing shows that a raster still has the
    declared aspect; our reading: a published raster proportional to the declared matrix keeps
    the ratio and its angles (22:05, item 2), since there the aspect is known
    (`datasets/imageio.py` `affine_2d`, `datasets/sources.py` `grid_raster`, `square_raster`,
    `resample_raster`, `proportional`, `rules/criteria.py` `pb_assess`, `assemble.py`,
    `datasets/integrity.py`).
36. The declared pixel size of a 2D export counts for an image only when the source also names
    the image matrix and the raster of that image is exactly that matrix (decision 2026-11-08,
    item 1, the clinician's rule: an export downscaled by half would turn a 240 mm field into
    120 mm). Also his (22:05, item 2): an image of an unpublished dataset whose raster differs
    is excluded (`raster_not_matching_declared_matrix`) — without a size it cannot pass the
    privacy check; an image of a published dataset is not excluded but takes the path
    "published without a size" (unmeasured, `mm_unavailable`, no 0.7 mm rule; its angles under
    item 35); an unpublished dataset is imported only with both the size and the matrix. Our
    readings: the matrix is [columns, rows] of the image as displayed (EXIF orientation
    applied); the exporter recomputes the width from its sidecar and the written file — the
    declared sizes on the declared matrix, when the written raster is that matrix on the model
    grid (`datasets/sources.py` `declared_pixel_trusted`, `datasets/cloud.py`).
37. A NIfTI converted from DICOM gives millimetres (decision 2026-11-08, item 1) when its JSON —
    the dcm2niix sidecar or the DICOM tags of its series by keyword, one per image
    (`source.dicom_tags` of the manifest) — shows an original MR image and matches the file
    within the tolerances of item 31, and when the file shows no sign that it was cropped or
    resampled after the conversion (decision 2026-11-08 evening, item 3, the clinician's: the
    length of the file along the phase-encoding axis — `PhaseEncodingDirection` or
    `PhaseEncodingAxis` — equals `ReconMatrixPE` of the same JSON; pixdim matches the affine;
    the qform matches the sform; where a condition fails, millimetres only when the dataset's
    documentation describes the post-processing, otherwise `mm_unavailable`). Our readings:
    provenance is Modality MR and/or the SOP class MR or Enhanced MR (at least one given, none
    contradicting) and ImageType value 1 ORIGINAL; the orientation is always compared — the
    row and the column direction of ImageOrientationPatient (`ImageOrientationPatientDICOM` in
    a dcm2niix JSON) each within 0.5° of a different axis of the file, either sign (converters
    flip axes); provenance, orientation and a set spatial unit are never waived by the
    documentation; the in-plane size is verified directly when the JSON has PixelSpacing (1 %)
    and Rows and Columns (exactly) — both, since the size alone does not show a crop — or
    through `ReconMatrixPE`, and a JSON with neither leaves it not verifiable, a sign like the
    others; SpacingBetweenSlices (5 %, more than one slice) is compared when given; pixdim is
    compared with the affine in use (the sform when set, else the qform) within 1 %; the qform
    matches the sform when each axis agrees within 0.5° and 1 % and the origins within 1 % of
    the smallest voxel; a header with only one of the two transforms, or with a code other than
    1, counts as rewritten (the clinician's, 22:05, item 3: dcm2niix writes both with code 1);
    the documentation is recorded in the manifest (where it is and what was done), the waived
    signs in each item's record and a limitation in the data card. Never waived either, and for
    every NIfTI source with or without tags: a qform and an sform of opposite handedness — qfac
    not matching the sign of the determinant of the sform — mean one of them mirrors the volume
    (lateral and medial slices swap, in a bilateral series the sides: H3), so the series is not
    processed at all (the clinician's, 22:05, item 3; `classify.transforms_mirrored`). Also his
    (23:19, item 1): a qform and an sform that point an axis in different directions without
    being mirror images (a turn: by 180° it swaps the sides, or anterior-posterior and
    superior-inferior, and with them the disc categories; S4) stop the series in the same way
    (`classify.transforms_rotated`, `qform_sform_rotated`); only a technical proof lifts either
    stop — the DICOM orientation and position tags of that series from its authors — never the
    documentation; the sign of X is a side only in a confirmed scanner space, otherwise the
    side comes from the dataset's metadata or from DICOM. Also his (2026-11-09, item 1): the
    tags describe where the volume lies, not the order of its voxels, so one DICOM slice of the
    series with its pixels is a technical proof too, when it is not the central slice, exactly
    one pair (slice of the file, one of the 8 in-plane orientations) correlates with it at
    ≥ 0.999, that pair agrees with exactly one transform, and the slice passes the PHI audit; a
    resampled volume gives no exact match and its series stays stopped. Our readings: a
    direction differs when its angle exceeds 0.5° (the orientation tolerance of item 31); the
    tags prove a transform when exactly one of the two fits them — it fits when two of its axes
    run along the row and the column of ImageOrientationPatient (0.5°, either sign) and, for
    every ImagePositionPatient given (one slice or every slice), the first pixel of a slice —
    the corner from which both run forward — lies there within 1 % of the smallest voxel; when
    both fit (a turn by 180° about the centre of the volume, or a mirror through its middle,
    keeps the volume in place) only the slice can tell; the slices of the file are taken along
    each of its three axes, the correlation is Pearson's, "central" is the middle slice of an odd
    number of slices (with an even number no slice maps onto itself), and a pair agrees with a
    transform when that transform puts the voxels of the matched slice where the slice's own
    ImageOrientationPatient, ImagePositionPatient and PixelSpacing put its pixels, at its four
    corners within 1 % of the smallest voxel; the PHI audit is the rule of the source audit
    (leaks, and checks the manifest does not acknowledge), and the slices are audited with the
    source; the proven transform is the one used — the qform included — for the geometry, the
    millimetre check and the written file; proofs that name different transforms prove
    nothing; a header whose transforms agree in direction and handedness has one transform, so
    a slice also proves a file whose header raises no stop (which releases it from a stopped
    cross-series group, item 38), and a slice that fits neither transform stops the series
    (`proof_slice_contradicts_transforms`); a proven turn or mirror is still a disagreement of the two transforms, so the
    millimetres keep needing the dataset's documentation (evening, item 3); the scanner space
    of a NIfTI is confirmed when its tags fit the transform used, or its slice proved it; a
    side from coordinates (`from: detected`) is
    allowed for DICOM trees only, as before; the two crops of a whole head whose scanner space
    is not confirmed carry no side (`JointSide` null, files `_a` and `_b` — the template's
    right and left, which are positions along X, not sides), and the data card says so. Only
    the listed keys of the JSON are read and nothing of it is written out. Without
    `source.dicom_tags` a NIfTI source gives no millimetres, as before (`ingest/classify.py`
    `nifti_scale_from_tags`, `nifti_header_reasons`, `orientation_stops`, `fits_dicom_geometry`,
    `tags_prove`; `ingest/orientation.py` `slice_matches`, `agrees`, `pixel_proof`;
    `datasets/sources.py` `proven_transform`, `source_affine`; `datasets/importer.py`
    `_write_joint_crops`, `_source_audit`).
38. The anatomical check of every series with geometry (decision 2026-11-08, 23:19, item 1, the
    clinician's): the roof of the fossa at least 3 mm above the centre of the condyle and the
    apex of the eminence at least 3 mm in front of the roof; a violation means the series is
    not processed — it catches a turned orientation even when the qform and the sform agree.
    Also his (2026-11-09, item 2): a check not made is not passed, and both axes are needed —
    a series a read comes from without all three landmarks is not processed
    (`series_not_processed:orientation_not_checked`); a second way through the check is the
    comparison with a fully checked sagittal series of the same study (same
    FrameOfReferenceUID, closed mouth) by image similarity under the series' own transform and
    under six false variants; without the apex and without such a series there is no
    mediolateral component. Our readings: the distances are measured along the patient axes
    of the scanner space (superior +z and anterior −y of LPS), not along the head's own axes,
    so a strongly tilted head can stop a correct series (the safe side); a condition whose
    landmarks are given is checked even when another landmark is missing, and a violated
    condition stops the series whatever the comparison says; "fully checked" is both
    conditions holding on the reference's own landmarks (not a comparison in turn), and the
    closed mouth is required of both series; the false variants reverse the voxel order inside
    the box — along one index axis (three mirrors) or two (three turns by 180°) — and we add
    the inversion of all three, without which an inverted series could pass; the similarity is
    the normalised mutual information (32 bins, ours; it works across contrasts) over the
    reference's voxel centres inside the series' box, the same points for every variant; the
    seven false variants make eight candidates (the clinician's, 2026-11-10, item 2). Also his
    (2026-11-10): every series is compared with every other series of its FrameOfReferenceUID,
    series in different mouth states only on the temporal bone above the condyle; any pair that
    does not match stops every series of the group, without a majority vote, and only a DICOM
    slice with its pixels releases one; a series without a partner is processed with the
    residual risk but enters no test set of an acceptance criterion; a pair matches when
    (NMI_own − max NMI_alt) / (NMI_own − 1) ≥ 0.10 over at least 5 000 voxels with data in both
    series holding the condylar centre (the fossa roof across mouth states), and is not made
    with a smaller overlap — all provisional, calibrated on series that passed every check with
    the false variants applied artificially. Our readings: the voxels with data in both series
    are the partner's voxel centres inside the box of the series (and in the region); the
    region is the temporal-bone mask (from stage (а)'s segmentation) above the closed-mouth
    condylar centre, along +z of LPS; the landmark lies in the overlap when every estimate of
    it given (from either series) lies among the voxel centres of both; a pair whose eight
    candidates are not all computed is not made; an own transform with no gain over
    independence over a sufficient overlap is a mismatch; both directions of a pair are
    compared, each its own comparison; a series is partnered by any matched pair, either
    direction; the caller records every ordered pair of each group, both joints included
    (since 2026-11-18 the pairs recorded through any joint are one set for the study,
    `assemble.assemble_joints`: the review found a series stopped for one joint and read for
    the other, B-03);
    the second way through the anatomical check needs a matched pair; a joint is excluded from
    acceptance when a read comes from a series without a partner, as when it comes from a 2D
    export; the calibration keeps thresholds above 0 (at 0 an own transform that does not lead
    would pass) and proposes the middle of the separating interval; a read that
    names no series is not used; when a named series is not processed, its slices, the millimetres of its
    mouth state and what compares the two states go, and so do the reads that do not say
    their series (effusion, marrow, bone, joint spaces: the most cautious reading) - since
    2026-11-18 also when the failing series is named only by the joint's landmarks or pairs
    and by no slice: the joint lists the series its reads come from, and the reads that cannot
    say their series may come from it (independent review of 2026-11-18, B-02); the
    mediolateral component needs its coronal series named and passing; the check runs in the
    assembler on the landmarks and comparisons that stage (а) gives per series
    (`rules/geometry.py` `orientation_conditions`, `orientation_check`, `ORIENTATION_MARGIN_MM`;
    `ingest/orientation.py` `FALSE_VARIANTS`, `cross_series_similarity`, `above_condyle`,
    `point_in_box`, `pair_margin`, `pair_status`, `group_status`, `calibrate_margin`,
    `calibrate_overlap`; rules `cross_series_margin_min`, `cross_series_overlap_min_voxels`;
    `assemble.py` `SeriesLandmarks`, `SeriesPairCheck`, `orientation_failures`,
    `without_series`; `validation.eligible_for_acceptance`). Training imports carry no landmarks yet; the
    check applies to them once stage (а) gives landmarks for their series.
39. A report whose joints' sides the clinician has not confirmed is produced as a draft for his
    review, not withheld. The prompt (section 5): «Помилка сторони = критичний дефект, блокує
    звіт»; the findings: the report must not be finalised while `laterality_confirmed` is false.
    Our reading: the side is confirmed by reviewing the report, so the block applies to the
    final report — a report is final only when the review is accepted (or edited) by a named
    reviewer and the side of every joint is confirmed; until then every page says «ЧЕРНЕТКА»
    and why. A side conflict found by the inventory still blocks the findings themselves
    (`ReportBlocked`). Findings the clinician rejected get no report. (`report/document.py`
    `draft_reasons`, `ReportRefused`; ADR-0020.) **Confirmed by the clinician on 2026-11-12**
    (`docs/inputs/decisions-2026-11-12.md`, item 2: «так»): his rule now, clinical definitions
    4.14 (v2.11); ADR-0021.
40. The clinician's approval of the report glossary (decision 2026-11-12, item 1: «так «заднє
    потовщення»») covers the glossary 0.1.0 as it was presented, including the two other
    choices the question named, which the answer left as they were: the effusion grade words
    («значний» for extensive, «незначний» for slight, «явний» for frank, the English names in
    brackets) and the intended use «Лише для досліджень — не для прийняття клінічних рішень».
    Our reading. (`report/glossary.yaml`, `approvals`; ADR-0021.)
41. A side the clinician finds wrong on the review page rejects the whole analysis: no report,
    every planner flag null («not cleared»), until he withdraws that decision. The prompt
    (section 5): «Помилка сторони = критичний дефект, блокує звіт». Our reading: findings read
    on the other joint cannot be kept item by item, so his side decision is the first item of
    each joint and its rejection stands for the analysis; the side flag of a joint
    (`laterality_confirmed`) is true only with his decision that the side is right. Our
    reading, entered under the register rule. (`report/review.py` `derive_review`,
    `report/document.py` `review_errors`; ADR-0022.)
42. A planner flag whose item the clinician rejected is null («not cleared», assumption 34),
    whatever the system said, and every flag of an analysis he rejected is null: a rejected
    item could hold a «false» that would clear. The items of each flag: DDwoR — the disc with
    the mouth closed, the disc with the mouth open, the candidate diagnoses; DJD — the osseous
    changes, the candidate diagnoses; resorption — the osseous changes; both effusion flags —
    the effusion. The flags name the review status. Our reading of the null contract (decision
    2026-11-06, item 3), entered under the register rule. (`assemble.py` `FLAG_ITEMS`,
    `flags_from_findings`; flags 0.5.0; ADR-0022.)

Questions raised by the literature checks are tracked in `docs/clinical-definitions.md`
(last section) and in the gate record `docs/gates/stage-0.md`, not here.
