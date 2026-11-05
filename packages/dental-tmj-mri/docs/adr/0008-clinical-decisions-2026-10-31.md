# ADR-0008: Clinical decisions of 2026-10-31 (open questions 1–8)

Status: accepted by the clinician on 2026-10-31 (`docs/inputs/decisions-2026-10-31.md`);
implemented in rules 0.2.0 and clinical-definitions v2. Numeric values of item 5 are
provisional (assumption 13); the configuration hash is written into every report.

| Item | Decision | Basis given | Check of 2026-10-31 | Implementation |
|---|---|---|---|---|
| 1. 12:00 reference | Primary `condyle_centre_vertical` (circle fitted to the superior contour; image S–I axis as proxy of ⊥FH); secondary `eminence_slope_perpendicular` for borderline cases and `reference_methods_disagree`; `beyond_drace_10deg` flag; IZ stays the second criterion; Rammelsberg lateral variant flag | Drace & Enzmann 1990; Rammelsberg 1997; Orsini 1999; Shaefer 2012 | Rammelsberg: ⊥ Frankfort plane and +15° medial / +30° lateral normal variation verified (abstract). Orsini 1999: IZ "most accurately reflected the condition of the joint" verified. Shaefer: sensitivity/specificity verified; **the perpendicular is drawn from the midpoint of the line, not through the condylar centre** (full text §2.1) — confirmation asked | `criteria.pb_assess`, `geometry.frame_*`, `aggregate.lateral_variant_possible`; both constructions, decided one active |
| 2. Effusion grade names | Larheim 2001a names none_or_minimal / moderate / marked / extensive; 2001b scale only as the effusion threshold; binary = frank (RDC/TMD, Ahmad 2009), operational criterion Westesson & Brooks 1992 | Larheim 2001a/b; Ahmad 2009 | 2001a abstract confirms reference films and the threshold definition; the grade names are not in the abstract (unverified, not contradicted) | EG-05 approved; `effusion_binary` from RDC with a consistency flag |
| 3. Effusion and marrow sequences | Effusion on T2, T2 FS, STIR or PD FS; Larheim only on T2/T2 FS; `grading_basis = non_reference_sequence` otherwise; PD without FS and T1 → not assessable. Marrow: edema on T2 FS/STIR/PD FS (T2 without FS with reduced confidence); sclerosis on PD/T1 without FS + T2 | Larheim; Validation Project; Tanaka 2002 | Tanaka 2002 verified (abstract); **its DOI in the decisions document does not resolve** — PubMed: 10.1038/sj.dmfr.4600713 | `gates.py` (inventory), `effusion_grade`, marrow inputs |
| 4. §4.3 and assumption 1 | Confirmed: adequacy from the image = §4.6 category; translation < `translation_min_mm` → not open; DDwR at submaximal opening valid; DDwoR at `less_than_apex` flagged; subtype never from the image | DC/TMD; RDC/TMD categories | — | `opening_adequacy`, `reduction_slice` (RS-06) |
| 5. [PARAM] values | apex 1.0 mm or 2 × pixel; translation_min 3.0 mm; mobility without mm; disc_motion_min 2.0 mm; angle_uncertainty 5°; jma_tolerance 3.0 mm | Assumptions stated in the table | The `apex_tolerance_mm` row was cut off after "Δ < −tol → less_than_apex;"; symmetric band implemented, confirmation asked | params with `provisional: true`; `mobility_thresholds` removed |
| 6. Rules for approval | Coverage rule for normal; stuck disc only with no motion AND IZ behind the condyle | — | Two of the four rules of the question not addressed (normal slices do not vote on reduction; `not_assessable` summary) — confirmation asked | `aggregate.disc_closed_joint`, RS-04, SUM-02 |
| 7. Scope of v1 | Red flags not screened, fixed out-of-scope block on every report; routing of in-scope findings to a radiologist; no Wilkes in v1; retrodiscal not before (б); lateral pterygoid not planned | — | — | `out_of_scope_notice`, `radiologist_routing` table, joint fields |
| 8. JMA vs §4.6 | Chords compared with a 3 mm tolerance; discrepancy or "submaximal"; disabled until a parser and a real export exist | — | — | `criteria.jma_comparison`, `features.jma_comparison.enabled: false`, `instrument_check` |

## Consequences

- No pending [PARAM] remains; every number in use is either from a source or a provisional
  value approved by the clinician, and `tmjmri rules-check` lists them.
- Four points went back to the clinician (clinical-definitions, last section): the
  secondary construction, the cut-off table row, the Tanaka DOI, and two of our rules of old
  question 6 that the decisions did not address (slices with a normal closed disc do not vote
  on reduction; summary `not_assessable` without a usable closed-mouth series). All four were
  decided on 2026-11-01 (ADR-0010, item 3; rules 0.3.0): the construction of Shaefer et al.
  2012 replaces the one of item 1.
