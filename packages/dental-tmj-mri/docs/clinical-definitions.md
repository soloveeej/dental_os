# Clinical definitions and labelling guide — v1

Status: **draft for clinician approval** (stage-0 gate). Date: 2026-10-30.
Basis: section 4 of the project prompt (`docs/inputs/prompt-v1.md`), the amendments approved on
2026-10-29 (`docs/adr/0006-clinical-definition-amendments.md`) and the literature check of
2026-10-30 (`docs/literature-check-2026-10-30.md`).
Executable form: `src/tmjmri/rules/tmj_rules.yaml` (decision tables; every rule carries its
source). If this document and the YAML disagree, that is a defect.

There are no human annotators in this project (answers, question 2). This guide therefore
serves three purposes: (1) the specification the rule engine implements, (2) the target to
which labels of external datasets are mapped (`docs/label-mapping.md`), and (3) the reference
the clinician uses to confirm or reject each output in 10 seconds.

**Markers.** `[verified]` verbatim from the primary source · `[secondary]` via a citing
paper · `[unverified]` not found in accessible text · `[our rule]` our decision (approved or
pending, as stated) · `[PARAM]` value awaiting clinician approval (null in the rules file; the
dependent output is `not_assessable` with reason `param_pending:<name>`).

Every categorical output has an `indeterminate` and/or `not_assessable` state; every output
carries continuous measurements where they exist, the rule id that produced it, and
`validation_status = research` until it passes an external test.

## Terminology (DC/TMD term — український відповідник)

| DC/TMD (English) | Українською |
|---|---|
| disc displacement with reduction (DDwR) | зміщення диска з вправленням |
| disc displacement without reduction (DDwoR), with / without limited opening | зміщення диска без вправлення, з обмеженням / без обмеження відкривання |
| degenerative joint disease (DJD) | дегенеративне захворювання суглоба |
| subluxation | підвивих |
| posterior band, intermediate zone, anterior band | заднє потовщення, проміжна зона, переднє потовщення диска |
| bilaminar zone / retrodiscal tissue | біламінарна зона / ретродискальна тканина |
| articular eminence, glenoid fossa, condyle | суглобовий горбок, суглобова ямка, виросток |
| effusion | випіт |
| bone marrow edema / sclerosis | набряк / склероз кісткового мозку |
| flattening, subcortical sclerosis, generalized sclerosis | сплощення, субкортикальний склероз, генералізований склероз |
| surface erosion, osteophyte, subcortical pseudocyst | ерозія поверхні, остеофіт, субкортикальна псевдокіста |
| indeterminate / not assessable / not visible | невизначено / не можна оцінити / не візуалізується |

## 4.1 Slices and aggregation across slices

Oblique-sagittal slices perpendicular to the long axis of the condyle (planned on the axial
localizer); the central slice (middle of the condyle's greatest mediolateral dimension) plus
the lateral and medial thirds, for partial displacement. Oblique-coronal slices give the
mediolateral component. The AAOMR/AAOP position statement recommends "corrected sagittal and
corrected coronal planes through the long axis of the condyle" `[verified: Mallya et al. 2022]`.

Aggregation (amendment 2026-10-29) `[verified: Ahmad et al. 2009, "Scoring criteria"]`:

- **Worst case** for displacement and for reduction: displacement on any slice = displaced;
  non-reduction on any slice = no reduction.
- **Exception 1, best case for deformity**: deformed in the closed-mouth position only = not
  deformed.
- **Exception 2, condylar concentricity**: different impressions on different slices are all
  reported (per-slice list, not one value).
- `[our rule, pending approval]` If some slices show no disc and the rest are normal, the
  joint is `indeterminate` (a partial displacement cannot be excluded). Slices whose closed
  disc is normal do not vote on reduction.

## 4.2 Disc position, closed mouth (maximal intercuspation)

| Category | Posterior band (PB) junction with retrodiscal tissue | Intermediate zone (IZ) |
|---|---|---|
| **normal** | at 11:30–12:30 relative to the superior aspect of the condyle | between the anterior-superior condyle and the posterior-inferior eminence (condyle contacts the IZ) |
| **displaced** | anterior to 11:30 | anterior to the condyle |
| **indeterminate** | any other combination (one criterion of two) → mandatory review | |
| **not visible** | "Neither signal intensity nor outlines make it possible to define a structure as the disc" | |

Verification: normal, displaced and not-visible rows `[verified: Ahmad & Schiffman 2016,
Table 2, via web extract — re-check against the PDF]`. The indeterminate row of that table
names one mixed case verbatim: PB anterior to 11:30 with the IZ between condyle and eminence.
Extending it to "any mixed combination" is assumption 6 `[our rule, approved 2026-10-29]`.
Raw measurements are kept, so the categories can be re-mapped if the publisher's table says
otherwise.

**Clock geometry** (docs/adr/0001): 12:00 = 0°, 30 min = 15°, so 11:30 = +15° (anterior) and
12:30 = −15°. Angles are computed in patient coordinates (anterior = −y in DICOM LPS), so the
sign does not depend on the joint side or on how a viewer flips the image. Boundaries: "anterior
to 11:30" is strict (θ > 15°); 11:30–12:30 is inclusive.
- Centre of the clock: centre of the condylar head; how it is found — `[PARAM]`.
- 12:00 axis — `[PARAM]` `primary_reference_method`, one of: perpendicular to the Frankfort
  horizontal (porion/orbitale are usually outside a TMJ field of view, then not computable);
  vertical of the oblique-sagittal slice (patient superior projected into the slice); the line
  condylar centre → eminence apex (**open question: is 12:00 the line itself or its
  perpendicular?**). While the parameter is pending, the PB criterion is the consensus of all
  computable methods and any disagreement gives `indeterminate` with reason
  `reference_method_sensitive`. The report always shows the angle and clock time per method
  (sensitivity to the method, prompt §4.2).
- Comparison only: within ±10° of 12:00 = 95th percentile of normal `[verified: Drace &
  Enzmann 1990]`; reported as `drace_enzmann_within_10deg`, never the primary criterion. It is
  computed with the slice-vertical reference; which vertical the 1990 paper used **потребує
  перевірки**.

**Summary per joint** (amendment 2026-10-29): `normal`, `ddwr`, `ddwor`, `not_visible`,
`indeterminate` — the five diagnostic types of Ahmad et al. 2009 `[verified]` — plus
`displaced_other` `[our rule]` for posterior, lateral and medial displacement (never counted
as anterior disc displacement, always reviewed), and `not_assessable` `[our rule, pending
approval]` when no usable closed-mouth series exists (the "cannot be assessed" state that
prompt §14 requires for every category). A displaced disc whose reduction cannot be
assessed is `indeterminate`, never `ddwor`. A stuck disc gives `indeterminate` in the summary
and `stuck` in `disc_open.reduction` `[our rule, pending approval]`. In κ for displacement,
`not_visible`, `indeterminate` and "other" («інше») are excluded (amendment 2026-10-29,
following the Data Analysis of Ahmad et al. 2009; see also `label-mapping.md`).

**Detailed position** (Tasaki et al. 1996: "Eight different types of disk displacements …
in addition to the superior disk position and a tenth indeterminate category" `[verified,
abstract]`): superior, anterior, partial anterior in the lateral part, partial anterior in the
medial part, rotational anterolateral, rotational anteromedial, lateral, medial, posterior,
plus indeterminate `[secondary: Savychuk et al. 2025]`. Operational criteria for posterior and
sideways displacement were not found `[unverified]`; the corresponding rules are marked
`provisional` and always reviewed. Without a coronal series the detailed position is
`not_assessable` (prompt §6), also for a posterior disc (rules 0.1.1; the sagittal component
and the summary still report it).

## 4.3 Open mouth (maximal opening)

| Category | Criterion |
|---|---|
| **reduction (DDwR)** | IZ between condyle and eminence; PB position not critical `[verified: Ahmad & Schiffman 2016, Table 2, web extract]` |
| **no reduction (DDwoR)** | IZ stays anterior to the condylar head `[verified, same]` |
| **stuck** | disc does not move while the condyle translates adequately — separate category; threshold `disc_motion_min_mm` `[PARAM]` on the measured disc shift. While the threshold is pending, a stuck disc is never output and the reason `disc_motion_unknown` says that it was not excluded |
| **not assessable** | opening inadequate or adequacy unknown; never replaced by "no reduction" |
| **not applicable** | closed-mouth disc normal |

**Adequacy of opening.** §4.3 says reduction is not assessable when "the opening is not
standardised". Assumption 1 says opening is never standardised and is judged from the image.
Read together literally, reduction would always be not assessable. Implemented reading
`[our rule — please confirm]`: opening is adequate when the condyle reaches at least the
posterior slope of the eminence on the image, and (once approved) translation ≥
`translation_min_mm` `[PARAM]`; `opening_standardized` is reported as `null` (unknown) and
listed under limitations.

**DDwoR subtype**: "for DD without reduction, an assisted opening measurement (including the
amount of vertical incisal overlap) of < 40 mm yields the subtype of 'with limited opening,'
while the measurement ≥ 40 mm yields the subtype of 'without limited opening'" `[verified:
Schiffman et al. 2014]`. Clinical data only; without them (assumption 2) the subtype is
`unknown`. Data more than 30 days from the MRI are ignored (assumption 10). Intermittent
locking is a clinical criterion and is not assessed.

## 4.4 Direction of displacement

Sagittal component (none / anterior / posterior) from the oblique-sagittal slices and
mediolateral component (none / lateral / medial) from the coronal slices; complete vs partial
for anterior-type displacement (partial = lateral or medial part only). Implemented as the
Tasaki position (4.2). Without a coronal series: `not_assessable` (prompt §6).

## 4.5 Disc morphology

Biconcave (normal), biplanar, hemiconvex, biconvex, folded `[secondary: Hirata et al. 2007
attributing the categories to Murakami et al. 1993]`, plus not identifiable / amorphous.
Best-case aggregation (4.1). Perforation and fragmentation only as `suspected` from indirect
signs (bone-to-bone contact, disc not visualised). Not implemented before stage (а) models.

## 4.6 Condylar translation (open mouth)

Categories `[verified: Ahmad et al. 2009]`: the condyle translated "(1) less than the apex,
(2) to the apex, or (3) beyond the apex" of the articular eminence. Continuous outputs:
`condyle_translation_mm` and `apex_offset_mm` (signed, + anterior of the apex).
- Width of the "to the apex" band: `apex_tolerance_mm` `[PARAM]`; proposal 1.0 mm, based on the
  landmark-error target of prompt §9 (measurement precision, not a clinical norm).
- Hypo- / normal / hypermobility thresholds: `mobility_thresholds` `[PARAM]`. Section 4.6 names
  "condyle anterior of the apex" as hypermobility. Subluxation itself is a clinical diagnosis;
  MRI only shows hypermobility.
- Consequence while `apex_tolerance_mm` is pending: the translation category is
  `not_assessable`, so hypermobility and the subluxation candidate are never output. The
  verified categories have no mm values; the band is needed only because the module measures
  instead of looking (open question 5).

## 4.7 Joint effusion

Assessed on T2 or T2 FS with closed mouth only, upper and lower joint spaces together
`[verified: Ahmad et al. 2009 — effusion "rated as absent, slight, or frank"; open-mouth
images were PD only]`. Without such a series: `not_assessable`. Two scales are kept
(amendment 2026-10-29):

- **RDC/TMD**: absent / slight / frank; "effusion present" = frank only `[verified, Ahmad et al. 2009]`.
- **Larheim**: as approved on 2026-10-29: none_or_minimal / moderate / marked / extensive,
  mapped none_or_minimal → absent, moderate → slight, marked and extensive → frank (assumption 7).
- Binary fallback: "more than one line of high signal in the upper or lower joint space on
  T2" `[secondary: Igarashi & Kobayashi 2022 quoting Westesson & Brooks 1992]`.
- Semi-quantitative area / volume when segmentation exists (stage б).

**Discrepancies found on 2026-10-30 — decision needed** (the approved version stays in force
until then; rule EG-05 is marked provisional):
1. Larheim et al. 2001b grade the fluid as "none, minimal, moderate or marked"; marked =
   "more than" the maximum seen in volunteers; volunteers had "none or minimal" (81 %) or
   "moderate" (19 %) fluid `[verified, abstract]`. No grade "extensive" was found. The original
   prompt §4.7 had exactly these four grades. Proposal: Larheim scale = none / minimal /
   moderate / marked, mapping none, minimal → absent; moderate → slight; marked → frank.
2. The DC/TMD-era image criteria define effusion as binary: present = "A bright signal in either
   joint space that extends beyond the osseous contours of the fossa/articular eminence and/or
   condyle and has a convex configuration in the anterior or posterior recesses"; absent = no
   bright signal, or a signal that conforms to the contours `[verified: Ahmad & Schiffman 2016,
   Table 2, web extract]`. Proposal: add it as the primary binary criterion and keep
   Westesson & Brooks as a comparison.

## 4.8 Condylar bone marrow

Needs a fluid-sensitive fat-suppressed series (T2 FS or STIR) plus T1 or PD. Categories
normal / edema (increased T2 signal) / sclerosis (decreased PD and T2 signal) `[verified:
Larheim et al. 2001b]` / edema + sclerosis. The combination is "the most reliable MRI sign of
osteonecrosis", with positive predictive value 54 % `[verified: Larheim et al. 1999]`, so the
output is only `osteonecrosis_suspected`. Description, never a diagnosis.

## 4.9 Osseous changes (DC/TMD image criteria; CT/CBCT is the reference)

"Imaging using MRI is required for a definitive diagnosis of TMJ DD, and CT imaging is required
for a definitive diagnosis of DJD" `[verified: Schiffman et al. 2014]`. On MRI the output is
always "MRI screening — CBCT needed": MRI showed 59 % of CT-detected osteoarthritis
`[verified: Ahmad et al. 2009]`.

Definitions `[verified: Ahmad & Schiffman 2016, "Radiographic Diagnostic Criteria"]`:
- **osteophyte**: "marginal hypertrophy with sclerotic borders and exophytic angular formation
  of osseous tissue arising from the surface";
- **surface erosion**: "loss of continuity of articular cortex of the condyle or the fossa";
- **subcortical pseudocyst**: "a cavity below the articular surface that deviates from normal
  marrow pattern";
- **flattening**: "loss of rounded contour of the surface of the condyle or the articular
  eminence";
- **subcortical sclerosis**: "any increased thickness of the cortical plate in the load-bearing
  areas related to the adjacent non-load-bearing areas" (amendment 2026-10-29 replaces
  "cortical sclerosis" by this term);
- **generalized sclerosis**: "generalized sclerosis of the subcortical bone was considered a
  sign of OA"; "such lesions were adjacent to the articular surfaces" `[verified: Ahmad et al.
  2009, "Sclerosis"]` (the term does not appear in the 2016 paper).

Categories: **DJD** = at least one of osteophyte, erosion, subcortical pseudocyst, generalized
sclerosis; **indeterminate** = flattening and/or local subcortical sclerosis only;
**normal** otherwise `[verified: Ahmad et al. 2009 summary; Kaimal et al. 2018]`.

Grades (optional `djd_grade`) `[verified: Ahmad & Schiffman 2016]`: grade 1 = one feature —
osteophyte < 2 mm (tip to expected condylar contour on the corrected sagittal section), a single
erosion < 2 mm, or a single pseudocyst < 2 mm; grade 2 = osteophyte ≥ 2 mm, erosion ≥ 2 mm or
more than one erosion, pseudocyst above the threshold or more than one pseudocyst, or two or
more grade-1 signs. "The most advanced finding should be visible in 2 image orientations."
"If erosion and cyst are continuous, it is called erosion." **The grade-2 pseudocyst size is
missing in the PMC text** `[unverified]`; 2 mm is used by analogy until checked in the PDF.

Separate findings: condylar resorption, condylar hyperplasia, changes of eminence or fossa
shape. When CBCT of the same patient exists it is the reference (`modality_basis = CBCT`).

## 4.10 Retrodiscal tissue

Signal (increased on T2 — inflammation / hypervascularity; decreased — fibrosis,
"pseudodisc"), signs of a tear of the posterior attachment. Not scheduled before stage (б).

## 4.11 Condylar position in the fossa (research parameter)

(P − A) / (P + A) × 100, where P and A are the narrowest posterior and anterior joint spaces on
the central sagittal slice perpendicular to the long axis of the condyle. Concentric within
±12 %; > +12 % condyle anterior; < −12 % posterior `[secondary: Paknahad et al. 2015 citing
Pullinger et al. 1985; approved 2026-10-29]`. Citations as approved: Pullinger, Hollender,
Solberg, Petersson, J Prosthet Dent 1985;53:706–713 (formula and limits, asymptomatic
sample); Pullinger & Hollender, Oral Surg Oral Med Oral Pathol 1986;62:719–727 (comparison of measuring methods; doi:10.1016/0030-4220(86)90270-7);
Pullinger, Solberg, Hollender, Guichet, J Prosthet Dent 1986;55:723–729 (TMD subgroups; doi:10.1016/0022-3913(86)90450-6). The
ln(P/A) variant with ±0.25 is not mixed with this scale. Reported per slice; always marked
`research_parameter`. Cautions: the method was developed on tomograms, not MRI; some later
papers use the opposite sign (Xu et al. 2019: "anterior group (CD ≤ -12%)") — check the sign
before comparing with literature.

## 4.12 Lateral pterygoid muscle (optional)

Atrophy / fatty infiltration / hypertrophy, qualitative. Not scheduled. A possible starting
point is the TotalSegmentator `head_muscles` task (CT; MRI use unverified).

## 4.13 Red flags

Mass, bone destruction, signs of inflammatory arthritis (contrast needed, especially in
children — JIA), synovial chondromatosis (loose bodies), idiopathic condylar resorption,
fracture, infection, parotid pathology in the field of view. **v1 does not screen for red flags**:
every report says so (`red_flags_assessed: false`, limitation `red_flags_not_assessed`), so the
absence of a flag can never be read as the absence of a finding. The clinician reads the whole
study. When an anomaly detector exists, its output goes to a separate block routed to a
radiologist.

## 4.14 Integrated output

- DC/TMD candidates supported by imaging: DDwR; DDwoR (subtype only with clinical data); DJD
  (CT/CBCT; on MRI a suspicion); subluxation (clinical diagnosis; MRI shows hypermobility only).
- Wilkes stage I–V only as "imaging-based estimate" (Wilkes 1989 includes clinical and surgical
  criteria); not implemented in v1.
- Confidence per item; a "limitations" block; the disclaimer "Результат автоматичного аналізу.
  Висновок формує лікар." on every report.
- Under 18 years: paediatric mode; adult osseous norms are not applied automatically. If age
  is unknown, `pediatric_mode = unknown`.
- Acceptance targets for any diagnostic output: "sensitivity ≥ 0.70 and specificity ≥ 0.95"
  `[verified: Schiffman et al. 2014]`.

## Open questions for the clinician (stage-0 gate)

1. 12:00 reference (`primary_reference_method`) and the condylar-centre method; for the
   condyle–eminence option: the line itself or its perpendicular?
2. Effusion: Larheim grade names (none / minimal / moderate / marked instead of
   none_or_minimal / … / extensive) and adding the DC/TMD binary definition (4.7).
3. Effusion sequences: only T2 / T2 FS (answers 2026-10-29) or also PD FS and STIR (original
   §4.7 and the quality-gate list)? Current rule: T2 / T2 FS only.
4. Reading of §4.3 "opening not standardised" together with assumption 1 (adequacy from the
   image) — confirm.
5. `[PARAM]` values: `apex_tolerance_mm` (proposal 1.0 mm), `translation_min_mm`,
   `mobility_thresholds`, `disc_motion_min_mm`, `angle_uncertainty_deg`.
6. Our rules pending approval: mixed visibility across slices → indeterminate; slices whose
   closed disc is normal do not vote on reduction; stuck disc → summary indeterminate;
   summary `not_assessable` when no usable closed-mouth series exists.
7. Scope of v1 against §2 and §4 (our proposal, not yet approved): red flags are not screened
   and every report says "not assessed" (§4.13 asks for a separate block routed to a
   radiologist); no Wilkes estimate (§4.14); retrodiscal tissue (§4.10) not before stage (б);
   lateral pterygoid (§4.12, optional) not scheduled. Confirm, or name what to schedule.
8. Instrument data, usage rule 1 of the answers (question 6): the JMA condylar translation is
   to be compared with the MRI category of §4.6. JMA reports a path length in mm, MRI a
   category relative to the eminence apex, so a mapping is needed. Options: (a) compare JMA
   path length with the MRI translation in mm, discrepancy above a tolerance `[PARAM]`;
   (b) turn the JMA length into a category using the MRI distance from the closed-mouth
   condyle to the eminence apex. Both are our proposals — **потребує перевірки**. Until
   decided, no discrepancy flag is produced.

## Changelog

- v1 (2026-10-30): first version; amendments of 2026-10-29 applied; literature check added
  (markers above).
- v1, revision of 2026-10-30 (after the compliance audit): open questions 7–8 added; no
  definition changed.
