# Assumptions

Source: the clinician's answers of 2026-10-29 (verbatim Ukrainian original in
`docs/inputs/answers-2026-10-29.md`). By decision of the clinician this file contains exactly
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

Open questions raised by the literature check of 2026-10-30 (for example the Larheim grade
names in item 7) are tracked in `docs/clinical-definitions.md` §"Open questions" and in the
stage-0 gate list of `docs/plan.md`, not here.
