# Assumptions

Source: the clinician's answers of 2026-10-29 (items 1–12, verbatim Ukrainian original in
`docs/inputs/answers-2026-10-29.md`) and decisions of 2026-10-31 (items 13–16,
`docs/inputs/decisions-2026-10-31.md`). By decision of the clinician this file contains exactly
these items. Where no fact is available, the most cautious option is taken.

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
6. The rule "indeterminate = one of the two criteria met" is derived from the AND condition
   of DC/TMD 2014, not from the publisher's table in Ahmad et al. 2009; raw measurements are
   stored so that categories can be re-mapped.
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

Questions raised by the literature checks are tracked in `docs/clinical-definitions.md`
(last section) and in the gate record `docs/gates/stage-0.md`, not here.
