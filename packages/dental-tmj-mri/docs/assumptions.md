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
of items 1 and 3 entered under the register rule; `docs/inputs/decisions-2026-11-06.md`).
Engineering numbers of the import stay in ADR-0009, not here (decision 2026-11-05, item 2). By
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
27. The centre of the joint box is placed by the clinician (decisions 2026-11-05, item 1, and
    2026-11-06, item 2): anterior-posterior midway between the roof of the fossa (12:00) and
    the apex of the eminence (its lowest point), superior-inferior at the level of the apex.
    Our reading is only the left-right coordinate: midway between the two points, which lie on
    the same central sagittal slice. Until stage (а) finds these landmarks, a box around a TMJ
    series is centred on the joint reference of its study (the mean centre of that side's
    sagittal series, closed and open mouth together), and the whole-head template path uses
    centres defined once on the template the same way (`deid/crop.py` `temporal_anchor`,
    `localize define`).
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
31. The anatomy-independent checks of H5 (decision 2026-11-06, item 1) are read as: "only
    original MR images" — every file of the series has the SOP class MR or Enhanced MR and
    ImageType value 1 ORIGINAL; "tag consistency" — PixelSpacing present, positive and
    identical in every frame, and the same Rows × Columns and ImageOrientationPatient in every
    frame, compared as stored, without a tolerance. A series that fails gives no millimetres
    (its translation is not assessable); its other outputs are unaffected
    (`ingest/classify.py` `mm_scale`, `ingest/gates.py`).
32. A 2D export or a NIfTI source cannot be traced to an original MR image, so it gives no mm
    outputs; the declared pixel size of a 2D export still serves the width check (H6) and the
    0.7 mm rule (`datasets/importer.py` `_mm_status`).
33. A NIfTI file whose spatial unit is not set has an unknown voxel size, like a missing
    PixelSpacing: it is never measured against the joints (the face check excludes it) nor
    localized; a file we write for an unknown pixel size carries the unit "unknown"
    (`datasets/imageio.py`, `deid/face.py`).
34. "null = not cleared" (decision 2026-11-06, item 3) is applied to every flag of tmj_flags,
    not only `ddwor`; every file carries `null_means: not_cleared` (`schemas/tmj_flags.schema.json`).
35. A 2D export has square pixels: one declared size, or, when it is unknown, one pixel unit
    for both axes. Angles measured on a 2D export rest on this (`datasets/imageio.py`
    `affine_2d`).

Questions raised by the literature checks are tracked in `docs/clinical-definitions.md`
(last section) and in the gate record `docs/gates/stage-0.md`, not here.
