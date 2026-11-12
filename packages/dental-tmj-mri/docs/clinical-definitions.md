# Clinical definitions and labelling guide — v2.11

Status: **approved by the clinician on 2026-10-31** (decisions on open questions 1–8,
`docs/inputs/decisions-2026-10-31.md`, ADR-0008); the four follow-up points resolved on
2026-11-01 (`docs/inputs/decisions-2026-11-01.md`, ADR-0010); clarification 3, decided on
2026-11-03 and received on 2026-11-05 (`docs/inputs/answers-2026-11-03.md`, ADR-0011); the
safety metric of stage (а), decided on 2026-11-05 (`docs/inputs/decisions-2026-11-05b.md`,
item 4; ADR-0012) and set in its final form on 2026-11-06, with the rule for a missing pixel
size (`docs/inputs/decisions-2026-11-06.md`, items 1 and 3; ADR-0013); the angle band for
images whose pixel aspect is assumed square, decided on 2026-11-08
(`docs/inputs/decisions-2026-11-08.md`, item 2; ADR-0014), with its scope set the same evening
(`docs/inputs/decisions-2026-11-08b.md`, item 2; ADR-0015), at 22:05
(`docs/inputs/decisions-2026-11-08c.md`, item 2; ADR-0016) and at 23:19, with the anatomical
check of each series (`docs/inputs/decisions-2026-11-08d.md`, items 1–2; ADR-0017) and its second way,
the cross-series check, with the side's source on every report (`docs/inputs/decisions-2026-11-09.md`;
ADR-0018), the cross-series check of every series (`docs/inputs/decisions-2026-11-10.md`;
ADR-0019), and the report's glossary and its draft rule (`docs/inputs/decisions-2026-11-12.md`;
ADR-0021). Values and rules marked
*provisional* are preliminary; the configuration hash is written into every report. Date:
2026-11-12. Basis: section 4 of the project prompt (`docs/inputs/prompt-v1.md`),
the amendments approved on 2026-10-29 (`docs/adr/0006-clinical-definition-amendments.md`), the
decisions of 2026-10-31, 2026-11-01 and 2026-11-03 (ADR-0008, ADR-0010, ADR-0011) and the
literature checks of 2026-10-30, 2026-10-31 and 2026-11-05
(`docs/literature-check-2026-10-30.md`).
Executable form: `src/tmjmri/rules/tmj_rules.yaml` (decision tables; every rule carries its
source). If this document and the YAML disagree, that is a defect.

There are no human annotators in this project (answers, question 2). This guide therefore
serves three purposes: (1) the specification the rule engine implements, (2) the target to
which labels of external datasets are mapped (`docs/label-mapping.md`), and (3) the reference
the clinician uses to confirm or reject each output in 10 seconds.

**Markers.** `[verified]` verbatim from the primary source · `[secondary]` via a citing
paper · `[unverified]` not found in accessible text · `[decision 2026-10-31]`,
`[decision 2026-11-01]`, `[decision 2026-11-03]`, `[decision 2026-11-05]`, `[decision 2026-11-06]` the clinician's decision · `[our rule]` our
decision (approved or pending, as stated) · `[our reading]` our interpretation of a source,
recorded in `docs/assumptions.md` · `[provisional]` approved preliminary value or rule
(assumption 13). Every basis that is our assumption is written both in the parameter
definition (`tmj_rules.yaml`) and in `docs/assumptions.md` `[decision 2026-11-03, item 3]`.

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

**Orientation of each series** `[decision 2026-11-08, 23:19, item 1]`: in every series with
geometry the roof of the fossa lies at least 3 mm above the centre of the condyle and the apex
of the eminence at least 3 mm in front of the roof; a series that violates this is not
processed. This catches a turned orientation even when the two transforms of a NIfTI header
agree. A check not made is not passed, and both conditions are needed: any turn by 180° that
reverses left-right reverses superior-inferior or anterior-posterior with it, and in a coronal
series without the eminence apex a turn about the vertical would swap medial and lateral
displacement `[decision 2026-11-09, item 2]`. A second way through the check: the comparison
with a fully checked sagittal series of the same study (same FrameOfReferenceUID, closed mouth)
by image similarity under the series' own transform and under the false variants; without the
apex and without such a series there is no mediolateral component (4.4)
`[decision 2026-11-09, item 2]`. Every series is compared with every other series of the same
FrameOfReferenceUID — series in different mouth states only on the temporal bone above the
condyle, so the open-mouth series has a partner too; if any pair does not match, every series
of the group stops (no majority vote: series processed the same way err together, and the
majority may be the mirrored one), and only a DICOM slice with its pixels releases a series. A
pair matches when (NMI_own − max NMI_alt) / (NMI_own − 1) ≥ 0.10 over eight candidates, on at
least 5 000 voxels with data in both series holding the condylar centre (the fossa roof across
mouth states); with a smaller overlap the comparison is not made. All these numbers are
provisional, calibrated on series that passed every check with the false variants applied to
them `[decision 2026-11-10; provisional]`. How the check is applied — partial landmarks, the
variants, the region, reads that name no series — is recorded in `docs/assumptions.md`, item 38.

Aggregation (amendment 2026-10-29) `[verified: Ahmad et al. 2009, "Scoring criteria"]`:

- **Worst case** for displacement and for reduction: displacement on any slice where the disc
  is identified = displaced; non-reduction on any slice = no reduction.
- **Exception 1, best case for deformity**: deformed in the closed-mouth position only = not
  deformed.
- **Exception 2, condylar concentricity**: different impressions on different slices are all
  reported (per-slice list, not one value).
- **Coverage** `[decision 2026-10-31, item 6; assumption 14]`: `normal` only when the disc is
  identified and normal on at least one slice in each third (lateral, central, medial);
  otherwise `indeterminate` with reason `incomplete_coverage`; disc identified on no slice →
  `not_visible`.
- **Lateral variant flag** `[decision 2026-10-31, item 1]`: if the only displaced slice is the
  most lateral one and its angle is ≤ 30°, the flag `lateral_slice_normal_variant_possible` is
  set; the category stays `displaced` (labels follow the worst-case rule). Basis: "disk
  positions of up to +15 degrees on medial tomograms and +30 degrees on lateral tomograms
  should be regarded as normal variations" `[verified: Rammelsberg et al. 1997, abstract]`.
- `[our rule, approved 2026-11-01]` Slices whose closed disc is normal do not vote on
  reduction.

## 4.2 Disc position, closed mouth (maximal intercuspation)

| Category | Posterior band (PB) junction with retrodiscal tissue | Intermediate zone (IZ) |
|---|---|---|
| **normal** | at 11:30–12:30 relative to the superior aspect of the condyle | between the anterior-superior surface of the condyle and the posterior-inferior surface of the eminence (condyle contacts the IZ) |
| **displaced** | anterior to 11:30 | anterior to the condyle |
| **indeterminate, variant 1** | anterior to 11:30 | the condyle contacts an IZ that lies between condyle and eminence |
| **indeterminate, variant 2** | at 11:30–12:30 | the IZ does not contact the condyle |
| **indeterminate, other** | any other combination → mandatory review `[our rule]` | |
| **not visible** | "Neither signal intensity nor outlines make it possible to define a structure as the disc" | |

Source: the image analysis criteria for disc position based on MRI that the RDC/TMD authors
updated, Ahmad & Schiffman 2016, Table 2 (PMC6762033) — closed mouth, T1 or PD, corrected
sagittal slice through the long axis of the condylar head `[decision 2026-11-03, item 0; the
clinician's translation of the table, checked against our earlier web extract for the
normal, displaced, variant-1 and not-visible rows]`. The PB landmark is the boundary of the low
signal of the disc with the high signal of the retrodiscal tissue, located relative to the top
of the condyle. "Indeterminate = one of the two criteria met" (assumption 6) is thereby
confirmed verbatim (variants 1 and 2) `[decision 2026-11-03, item 0]`; combinations outside
both variants (PB not identified, PB posterior, IZ posterior) stay `indeterminate` by our rule
(DCS-99; posterior candidates DCS-04). The IZ criterion stays the mandatory second criterion:
in Orsini et al. 1999 "the intermediate zone criterion was the criterion that most accurately
reflected the condition of the joint" `[verified, abstract]`. Raw measurements are kept, so the
categories can be re-mapped.

**Clock geometry** (ADR-0001): 12:00 = 0°, 30 min = 15°, so 11:30 = +15° (anterior) and
12:30 = −15°. Angles are computed in patient coordinates (anterior = −y in DICOM LPS), so the
sign does not depend on the joint side or on how a viewer flips the image. Boundaries: "anterior
to 11:30" is strict (θ > 15°); 11:30–12:30 is inclusive. `[decision 2026-10-31, item 1]`:

- **Primary method `condyle_centre_vertical`.** Centre of the clock = centre of the circle
  fitted to the superior contour of the condylar head on the central slice (the radius is
  kept); 12:00 = the vertical through it; the angle is measured to the line from the centre
  to the PB / bilaminar-zone junction. This is the method of Drace & Enzmann 1990; Rammelsberg
  et al. 1997 define the vertical as "perpendicular to the Frankfort plane" `[verified,
  abstract]`. Porion and orbitale are outside a TMJ field of view, so the vertical is the S–I
  axis of the oblique-sagittal image — a proxy whose head-tilt error is covered by
  `angle_uncertainty_deg` (assumption 16). Rammelsberg et al. measured to the line "tangential
  to the posterior-most aspect of the disk"; the DC/TMD criterion uses the PB junction.
- **Secondary method `eminence_slope_perpendicular`** (Shaefer et al. 2012), construction of
  the source, not provisional `[decisions 2026-11-01, item 3(а) and 2026-11-03, item 1;
  verified: Shaefer et al. 2012, full text §2.1 and §2.4.1]`: (a) the tangent to the posterior
  slope of the eminence = the line from the 12:00 point of the fossa roof to the lowest
  posterior point of the eminence base; (b) the perpendicular to (a), erected "from the
  midpoint of the distance between" these two points, not drawn through the condylar centre.
  Only the direction of (b) matters for the angle, so the module translates (b) in parallel to
  the condylar centre and measures there, between (b) and the line from the centre to the PB
  junction (the same line as the primary method); > 0° anterior = anterior displacement ("An
  angle greater than zero degrees was recorded as anterior disc displacement"). Shaefer's
  reference point on the condyle — where (b) from the midpoint meets the superior surface of
  the head (the fitted circle) — is computed and recorded; when it cannot be placed (radius
  unknown, (b) missing the condyle or meeting it below its centre) the reason is recorded and
  the angle is still computed. Always computed and stored. Against arthralgia (58 joints):
  sensitivity 0.64 vs 0.94, specificity 0.95 vs 0.36 for the 12:00 protocol `[verified:
  Shaefer et al. 2012, abstract and full text]`. Our rules of its use are provisional
  `[decision 2026-11-03, item 1]`: it is consulted only in the borderline band and for the flag
  `reference_methods_disagree`, and a disagreement across the 11:30 limit makes the slice
  `indeterminate` (rule DCS-05, provisional).
- **Line to the posterior band** `[decision 2026-11-03, item 2; our reading, provisional;
  assumption 18]`: both methods measure to the line from the condylar centre to the PB
  junction (labels follow RDC/TMD). Shaefer et al. draw "the tangent to the posterior band" and
  do not define it further; taking it as the line to the junction is an operational
  equivalence: for a disc of normal shape the tangent from the condylar centre to the
  posterior-most contour of the PB touches the PB at the junction; the two depart for a
  thickened or rounded PB and for a folded disc. **Control**: the angle of that tangent is
  computed too (`pb_tangent_offset_deg` per slice); a difference above `angle_uncertainty_deg`
  → `borderline` + review (`pb_tangent_line_disagrees`); the category is not changed.
- **Borderline band** `angle_uncertainty_deg` = 5° `[decision 2026-10-31, item 5;
  provisional]`: a primary angle within 5° of ±15° is `borderline` (lower confidence, review).
  Near +15° the secondary method is consulted: if the two fall on different sides of their
  limits, the slice is `indeterminate` (`borderline_methods_disagree`; rule DCS-05). Outside
  the band a disagreement only raises `reference_methods_disagree`. Near −15° no secondary
  comparison is defined (Shaefer et al. define anterior displacement only) `[our reading]`.
- **Drace & Enzmann 1990**: within ±10° of 12:00 = 95th percentile of normal `[verified]`;
  reported as the separate flag `beyond_drace_10deg`, with `drace_borderline` inside the 5°
  band; never the criterion.
- **Square pixels assumed** `[decision 2026-11-08, item 2; provisional with the band]`: on a 2D
  export the angles assume square pixels (the pixel size may be wrong by a factor, the aspect
  ratio by a few percent at most: a 10 % stretch moves an angle near 15° by about 1.4°). Such
  a slice carries the flag `aspect_assumed_square`; every band above — the borderline band
  around ±15°, the tangent control and the band around ±10° — is
  `angle_uncertainty_deg_aspect_assumed` = 7° instead of 5°; and such images enter no
  acceptance criterion (4.14). This holds for every 2D export, with or without a declared
  pixel size: one declared number is the same assumption; a source that names a size per axis
  has its images resampled to square pixels by the declared ratio, and the flag and the 7°
  band stay `[decision 2026-11-08 evening, item 2]`. A published export whose raster is not
  the declared matrix: on a raster proportional to it the angles are measured as usual; on one
  not proportional to it no angle is measured, since cropping cannot be told from non-uniform
  scaling — the posterior-band criterion of that slice is not identified
  `[decision 2026-11-08, 22:05, item 2]`. A source that names different sizes per axis without
  the image matrix: no angle is measured `[decision 2026-11-08, 23:19, item 2]`.

**Summary per joint** (amendment 2026-10-29): `normal`, `ddwr`, `ddwor`, `not_visible`,
`indeterminate` — the five diagnostic types of Ahmad et al. 2009 `[verified]` — plus
`displaced_other` `[our rule]` for posterior, lateral and medial displacement (never counted
as anterior disc displacement, always reviewed), and `not_assessable` when no usable
closed-mouth series exists (the "cannot be assessed" state prompt §14 requires; `[our rule,
approved 2026-11-01]`). A displaced
disc whose reduction cannot be assessed is `indeterminate`, never `ddwor`. A stuck disc gives
`indeterminate` + `stuck_disc_suspected` in the summary and `stuck` in `disc_open.reduction`
`[decision 2026-10-31, item 6]`. In κ for displacement, `not_visible`, `indeterminate` and
"other" («інше») are excluded (amendment 2026-10-29, following the Data Analysis of Ahmad et
al. 2009; see also `label-mapping.md`).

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
| **reduction (DDwR)** | IZ between condyle and eminence; PB position not critical `[verified: Ahmad & Schiffman 2016, Table 2, web extract]`. Valid also at submaximal opening (`less_than_apex`) `[decision 2026-10-31, item 4]` |
| **no reduction (DDwoR)** | IZ stays anterior to the condylar head `[verified, same]`. At `less_than_apex`: reported with `non_reduction_may_reflect_submaximal_opening` and review — the image cannot tell "did not open" from "cannot open because of a lock" `[decision 2026-10-31, item 4]` |
| **stuck** | both: (a) the disc moves < `disc_motion_min_mm` (2.0 mm, provisional) relative to the temporal bone while the condyle translates ≥ `translation_min_mm`; (b) at opening the IZ lies behind the condyle, not between condyle and eminence. A disc displaced anteriorly at closed mouth that stays anterior is ordinary DDwoR `[decision 2026-10-31, item 6]` |
| **not assessable** | the series is not open (condylar translation < `translation_min_mm` = 3.0 mm, provisional) or the opening category is not established; never replaced by "no reduction" |
| **not applicable** | closed-mouth disc normal (unless stuck) |

**Adequacy of opening** `[decision 2026-10-31, item 4; assumption 1]`: opening is not
standardised and its size in mm is unknown, so adequacy is judged from the image only, as the
category of 4.6: `opening_adequacy` ∈ {`not_open`, `less_than_apex`, `to_apex`, `beyond_apex`,
`not_assessable`}. Translation is the displacement of the condylar centre from closed to open
mouth after rigid registration of the series on the temporal bone (fossa + eminence);
`opening_standardized` is reported as `null` (unknown) and listed under limitations.

**DDwoR subtype**: "for DD without reduction, an assisted opening measurement (including the
amount of vertical incisal overlap) of < 40 mm yields the subtype of 'with limited opening,'
while the measurement ≥ 40 mm yields the subtype of 'without limited opening'" `[verified:
Schiffman et al. 2014]`. The image never sets the subtype (`unknown` from MRI alone,
decision 2026-10-31 item 4); clinical data, when they exist, give it (answers rule 2). Data
more than 30 days from the MRI are ignored (assumption 10). Intermittent locking is a
clinical criterion and is not assessed.

## 4.4 Direction of displacement

Sagittal component (none / anterior / posterior) from the oblique-sagittal slices and
mediolateral component (none / lateral / medial) from the coronal slices; complete vs partial
for anterior-type displacement (partial = lateral or medial part only). Implemented as the
Tasaki position (4.2). Without a coronal series: `not_assessable` (prompt §6); likewise when the
coronal series passes neither the anatomical check nor the cross-series check (4.1)
`[decision 2026-11-09, item 2]`.

## 4.5 Disc morphology

Biconcave (normal), biplanar, hemiconvex, biconvex, folded `[secondary: Hirata et al. 2007
attributing the categories to Murakami et al. 1993]`, plus not identifiable / amorphous.
Best-case aggregation (4.1). Perforation and fragmentation only as `suspected` from indirect
signs (bone-to-bone contact, disc not visualised). Not implemented before stage (а) models.

## 4.6 Condylar translation (open mouth)

Categories `[verified: Ahmad et al. 2009]`: the condyle translated "(1) less than the apex,
(2) to the apex, or (3) beyond the apex" of the articular eminence.
- Δ = horizontal distance between the highest point of the condylar head on the central
  open-mouth slice and the eminence apex (its lowest point), + anterior. Δ < −tol →
  `less_than_apex`; |Δ| ≤ tol → `to_apex`; Δ > tol → `beyond_apex`; tol =
  `apex_tolerance_mm` = 1.0 mm, or 2 × PixelSpacing if larger `[decision 2026-10-31, item 5;
  branches confirmed: decision 2026-11-01, item 3(б); provisional]`. Basis: about 2 pixels of
  localisation error of the top of the condylar head and of the eminence apex — an
  assumption `[decision 2026-11-01]`. (The table received on 2026-10-31 had lost this row
  because the bars of |Δ| were read as cell borders.)
- A missing PixelSpacing means "unknown", never 1.0: without it there is no Δ in mm, the
  category is `not_assessable`, and no other millimetre of that series is used
  `[decision 2026-11-06, item 1]`.
- Mobility = this category; there are no mm thresholds (RDC/TMD gives categories without mm,
  no validated mm thresholds exist) `[decision 2026-10-31, item 5]`. `condyle_translation_mm`
  is reported as a number without classification. Section 4.6 names "condyle anterior of the
  apex" (`beyond_apex`) as hypermobility. Subluxation itself is a clinical diagnosis; MRI only
  shows hypermobility.

## 4.7 Joint effusion

Assessed on any **fluid-sensitive closed-mouth series** — T2, T2 FS, STIR or PD FS; PD without
fat suppression and T1 → `not_assessable` `[decision 2026-10-31, item 3]`. Upper and lower
joint spaces together. Basis: Larheim and the Validation Project graded on T2 at 1.5 T
`[verified: Ahmad et al. 2009 — effusion "rated as absent, slight, or frank"; open-mouth images
were PD only]`; frequency-selective fat-saturated T2 detected effusion more often than
conventional T2 and agreed better with pain (κ 0.66 vs 0.56) `[verified: Tanaka et al. 2002,
abstract]`; STIR and PD FS are fluid-sensitive by contrast physics, with no Larheim reference
images.

- **RDC/TMD**: absent / slight / frank `[verified, Ahmad et al. 2009]`.
- **Larheim scale** `[decision 2026-10-31, item 2]`: none_or_minimal / moderate / marked /
  extensive — the four-grade scale of Larheim et al. 2001a with reference images, **on T2 or
  T2 FS only**. The 2001a abstract confirms grading "according to a set of reference films" and
  defines effusion as fluid "that exceeded the maximum amount seen in a control group of
  asymptomatic volunteers" `[verified, abstract]`. The grade names are confirmed by four
  secondary sources citing that paper `[secondary; decision 2026-11-03, item 12]`: Xu et al.
  2023 (J Oral Rehabil), T2 mapping (Sci Rep 2022), a Korean cohort of 2024 (PMC11231121:
  "absent or minimal fluid = 1; moderate fluid = 2; marked fluid = 3; and extensive fluid = 4"
  `[verified in that paper, 2026-11-05]`) and a Japanese paper of 2003 (OSTI); the full text of
  2001a was not opened; reference images only from its PDF. The none / minimal / moderate /
  marked scale of Larheim et al. 2001b is a
  different scale; it is kept only as the definition of the effusion threshold. Mapping to
  RDC/TMD: none_or_minimal → absent, moderate → slight, marked and extensive → frank
  (assumption 7).
- On STIR / PD FS only the RDC level and the binary value are given, with
  `grading_basis = non_reference_sequence`.
- **Binary** `[decision 2026-11-03, item 0]`: the operational criterion of `effusion_present`
  is the binary definition of the updated RDC/TMD criteria (Ahmad & Schiffman 2016, Table 2;
  closed mouth, T2): **present** = bright signal in any joint space that extends beyond the
  bony contours of the fossa / eminence and/or the condyle and has a convex shape in the
  anterior or posterior recess; **absent** = no bright signal, or a signal that follows the
  contours of the disc, the fossa / eminence and/or the condyle `[the clinician's translation;
  our earlier web extract: "convex bright signal beyond osseous contours"]`. Westesson & Brooks
  1992, "more than one line of high signal in the upper or lower joint space on T2"
  `[secondary: Igarashi & Kobayashi 2022]`, is only the fallback when the Table-2 criterion
  was not assessed (`effusion_fallback_criterion`). Without either image criterion the RDC/TMD
  definition applies: `effusion_present = (rdc == frank)` (Ahmad et al. 2009; not DC/TMD 2014,
  where effusion is in no diagnostic algorithm) `[decision 2026-10-31, item 2]`. A
  disagreement between the deciding image criterion and the RDC/TMD grade raises
  `effusion_criteria_disagree` and review. On STIR / PD FS the binary value is given as well
  (decision 2026-10-31, item 3).
- Semi-quantitative area / volume when segmentation exists (stage б).

## 4.8 Condylar bone marrow

Edema on T2 FS, STIR or PD FS (T2 without fat suppression: reduced confidence, flagged);
sclerosis on PD or T1 without fat suppression (low signal) plus low signal on T2 `[decision
2026-10-31, item 3]`. Categories normal / edema (increased T2 signal) / sclerosis (decreased PD
and T2 signal) `[verified: Larheim et al. 2001b]` / edema + sclerosis. The combination is "the
most reliable MRI sign of osteonecrosis", with positive predictive value 54 % `[verified:
Larheim et al. 1999]`, so the output is only `osteonecrosis_suspected`. Description, never a
diagnosis. With only one of the two bases, the other part is `unknown`.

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
missing** in both the PMC text and the PMC HTML (the number dropped out after "≥"); 2 mm is kept
**by the structure of the criteria, not verbatim** `[decision 2026-11-03, item 11; assumption
19]`: grade 1 has a pseudocyst < 2 mm, grade 2 an osteophyte or erosion ≥ 2 mm, and the legend
of figure 3 for grade 2 describes multiple pseudocysts and an erosion wider than 2 mm.

Separate findings: condylar resorption, condylar hyperplasia, changes of eminence or fossa
shape. When CBCT of the same patient exists it is the reference (`modality_basis = CBCT`).

## 4.10 Retrodiscal tissue

Signal (increased on T2 — inflammation / hypervascularity; decreased — fibrosis,
"pseudodisc"), signs of a tear of the posterior attachment. Not before stage (б) `[decision
2026-10-31, item 7]`.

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

Atrophy / fatty infiltration / hypertrophy, qualitative. Not planned `[decision 2026-10-31,
item 7]`.

## 4.13 Red flags

Mass, bone destruction, signs of inflammatory arthritis (contrast needed, especially in
children — JIA), synovial chondromatosis (loose bodies), idiopathic condylar resorption,
fracture, infection, parotid pathology in the field of view. **v1 does not screen for red
flags** `[decision 2026-10-31, item 7]`. Every report carries the fixed block «Поза межами
оцінки модуля: пухлини, інфекція, переломи, синовіальний хондроматоз, запальні артропатії,
позасуглобові знахідки — потрібне читання всього дослідження рентгенологом» — static text,
not a computed trigger (`out_of_scope_notice`), and `red_flags_assessed: false`.

Separately, findings within the module's scope that need a consultation get «рекомендовано
читання рентгенологом» (`radiologist_reading_recommended`): free calcified bodies (an RDC/TMD
image item); marked or extensive effusion together with a marrow signal change; edema +
sclerosis. This is routing of findings from stages (б) and (в), not screening. `[our reading]`
On STIR / PD FS, where no Larheim grade is given, RDC `frank` stands for "marked or
extensive" (the only Larheim grades that map to frank, assumption 7). The answer is `no` only
when all three items are assessed and absent; otherwise `unknown`, with
`not_assessed:<item>` reasons naming what is missing (loose bodies arrive with stage (в)).

## 4.14 Integrated output

- DC/TMD candidates supported by imaging: DDwR; DDwoR (subtype only with clinical data); DJD
  (CT/CBCT; on MRI a suspicion); subluxation (clinical diagnosis; MRI shows hypermobility only).
- Wilkes stage: not in v1; if ever, in v2 as "imaging component only", because the scale needs
  clinical findings `[decision 2026-10-31, item 7]`.
- Confidence per item; limitations blocks per study and per joint; the disclaimer
  "Результат автоматичного аналізу. Висновок формує лікар." and the out-of-scope block on every
  report; every report also states «Бік визначено за заголовками зображень.» — a mirror the same
  for the whole study is a residual risk no check sees `[decision 2026-11-09]`.
- The words of every report come from the report glossary (`src/tmjmri/report/glossary.yaml`,
  0.1.0), approved with «заднє потовщення» for the posterior band `[decision 2026-11-12,
  item 1]`. A report is final only when the clinician's review is accepted (or edited) by a
  named reviewer and the side of every joint is confirmed; until then it is a draft, marked on
  every page with why; a side conflict of the inventory still blocks the findings themselves;
  findings he rejected get no report `[decision 2026-11-12, item 2]`, confirming assumption 39.
- A series without a cross-series partner (4.1) is processed with the residual risk, but its
  joint enters no test set of an acceptance criterion: swapped sides can create a miss or hide
  one `[decision 2026-11-10, item 1]`; the findings mark the joint (`acceptance_eligible`).
- Under 18 years: paediatric mode; adult osseous norms are not applied automatically. If age
  is unknown, `pediatric_mode = unknown`.
- Acceptance targets for any diagnostic output: "sensitivity ≥ 0.70 and specificity ≥ 0.95"
  `[verified: Schiffman et al. 2014]`.
- Safety metric for stage (а) (from H1 and H8 of the risk analysis, both S4
  `[decision 2026-11-05, item 4]`), in the form of `[decision 2026-11-06, item 3]`: «Лишаються
  обидві умови: точкова оцінка ≤ 2 % і верхня межа ≤ 5 %» — both the point estimate ≤ 2 % and
  the upper bound ≤ 5 %; «Рахувати на пацієнта, лише за консенсусним або хірургічним
  еталоном» — per patient, only on a consensus or surgical reference; «Мінімум пацієнтів у
  тесті: 59 без промахів, 93 з одним, 124 з двома»; «Промах — будь-який вихід, що дає
  `ddwor = false`»; «Невизначені виходи безпечні лише за умови, що планувальник трактує `null`
  як «не очищено»». Basis given: a bound ≤ 2 % would measure the noise of the reference, one
  reader alone errs by about 2–2.5 %. The one-sided 95 % exact bound, the external test and how
  a patient counts are `[our reading]`, assumption 30.
- Images whose pixel aspect is assumed square (2D exports, 4.2) enter no acceptance criterion
  `[decision 2026-11-08, item 2]`; enforced per dataset (the data card declares it, the
  safety gate refuses such a dataset) `[our reading]`, assumption 35.

### Clinical and instrument data (answers, question 6)

Rule 1 `[decision 2026-10-31, item 8]`: the MRI chord of condylar translation (condylar-centre
displacement closed → open after registration on the temporal bone) is compared with the JMA
chord — the distance between the start and the end of the condylar-point trajectory at maximal
opening of the same side, not the curved path length. |T_mri| > |T_jma| + `jma_tolerance_mm`
(3.0 mm, provisional) → `instrument_discrepancy`; |T_mri| < |T_jma| − tolerance →
`opening_adequacy_vs_jma = submaximal` (no discrepancy; strengthens the caveat of 4.3);
otherwise no flag. JMA no more than 30 days from the MRI; the kinematic condylar point differs
from the anatomical centre, which the 3 mm tolerance covers. **Disabled** (no flag is produced)
until a JMA export parser and at least one real export exist; the rule is provisional. Rules 2–4
as in the answers: clinical opening gives the DDwoR subtype; instrument data never change an
MRI finding; data older than 30 days are ignored.

## Decisions of 2026-10-31 and questions raised by their check

The eight open questions of v1 were decided on 2026-10-31 (ADR-0008). The check of the new
sources (`literature-check-2026-10-30.md`, addendum of 2026-10-31) raised four points, all
resolved by the clinician on 2026-11-01 (`docs/inputs/decisions-2026-11-01.md`, item 3;
ADR-0010):

1. **Secondary method construction**: the construction of Shaefer et al. 2012 (perpendicular
   from the midpoint of the fossa–eminence line; reference point = its intersection with the
   condylar surface) is active (4.2). Since clarification 3 (item 1) the angle is measured at
   the condylar centre, the perpendicular translated there in parallel.
2. **`apex_tolerance_mm`**: symmetric band as implemented — |Δ| ≤ tol → `to_apex`, Δ > tol →
   `beyond_apex`; basis about 2 pixels of localisation error, an assumption, provisional (4.6).
3. **Tanaka et al. 2002 DOI**: corrected to 10.1038/sj.dmfr.4600713 (DMFR 31:305–312); the
   link in the decisions document (10.1259/dmfr/88397595) did not resolve.
4. **Two of our rules of old question 6**: slices whose closed disc is normal do not vote on
   reduction (4.1); summary `not_assessable` when no usable closed-mouth series exists (4.2) —
   both approved.

## Clarification 3 (decided 2026-11-03, received 2026-11-05)

The clinician's answers to the twelve points of 2026-11-03 (`docs/inputs/answers-2026-11-03.md`;
ADR-0011). Items concerning this document:

0. **Table 2 of Ahmad & Schiffman 2016** (PMC6762033) is the source of the closed- and
   open-mouth disc definitions and of the binary effusion definition: assumption 6 confirmed
   verbatim; the binary definition becomes the operational criterion of `effusion_present`,
   Westesson & Brooks only the fallback; the not-visible definition is verbatim; the PB landmark
   is the boundary of the low signal of the disc with the high signal of the retrodiscal
   tissue (4.2, 4.7).
1. **Secondary method**: provisional label off for the construction itself, on for our rules of
   its use and for our reading of the PB line; (b) is erected from the midpoint and translated
   in parallel to the condylar centre; Shaefer's reference point is recorded (4.2).
2. **PB line**: the line to the junction, "our reading"; tangent angle as a control (4.2).
3. **Register of our assumptions**: assumption 17 (bases of the five provisional values) and
   the rule that every such basis is in both places (markers above).
11. **Pseudocyst size**: 2 mm by the structure of the criteria (4.9).
12. **Larheim 2001a names**: confirmed by secondary sources (4.7).

Items 4–10 (2-D datasets, risk matrix, joint localization for IXI, PHI in sources, burned-in
text, splits, the cloud folder) concern the import and the risk analysis, not section 4.

## Changelog

- v1 (2026-10-30): first version; amendments of 2026-10-29 applied; literature check added
  (markers above).
- v1, revision of 2026-10-30 (after the compliance audit): open questions 7–8 added; no
  definition changed.
- v2 (2026-10-31): decisions on open questions 1–8 applied (4.1, 4.2, 4.3, 4.6, 4.7, 4.8,
  4.10, 4.12, 4.13, 4.14, instrument data); new sources checked; rules 0.2.0.
- v2.1 (2026-11-01): the four follow-up points resolved (4.1, 4.2, 4.6, Tanaka DOI): the
  secondary 12:00 method uses the construction of Shaefer et al. 2012; apex tolerance
  branches confirmed and its basis recorded; two of our rules approved; rules 0.3.0.
- v2.2 (2026-11-05): clarification 3 applied (4.2, 4.7, 4.9, markers): Table 2 of Ahmad &
  Schiffman 2016 as the source of the disc-position and binary-effusion definitions; the
  secondary perpendicular translated to the condylar centre, its rules of use provisional;
  the PB line as our reading with the tangent control; Table-2 binary effusion operational,
  Westesson & Brooks fallback; pseudocyst size by the structure of the criteria; Larheim
  names confirmed secondarily; rules 0.4.0.
- v2.3 (2026-11-05): the safety metric of stage (а) added to 4.14 by the clinician's decision
  (`docs/inputs/decisions-2026-11-05b.md`, item 4); no definition changed; rules unchanged.
- v2.4 (2026-11-06): by the clinician's decisions (`docs/inputs/decisions-2026-11-06.md`):
  4.6 — a missing PixelSpacing is unknown, never 1.0 (the category is then not assessable;
  before, the minimum tolerance was used); 4.14 — the safety metric per patient, consensus or
  surgical reference, point estimate ≤ 2 % and upper bound ≤ 5 %, a miss = `ddwor = false`.
  Rules unchanged (0.4.0).
- v2.5 (2026-11-08): by the clinician's decision (`docs/inputs/decisions-2026-11-08.md`,
  item 2): 4.2 — on a 2D export whose pixel aspect is assumed square every angle band is 7°
  instead of 5° and the slice carries `aspect_assumed_square`; 4.14 — such images enter no
  acceptance criterion. Rules 0.5.0 (one new param, tables unchanged).
- v2.6 (2026-11-08, evening): by the clinician's decision (`docs/inputs/decisions-2026-11-08b.md`,
  item 2): 4.2 — the square-pixel assumption, its flag and the 7° band hold for every 2D
  export, with or without a declared size; sizes per axis are resampled to square pixels
  first. Rules unchanged (0.5.0).
- v2.7 (2026-11-08, 22:05): by the clinician's decision (`docs/inputs/decisions-2026-11-08c.md`,
  item 2): 4.2 — no angle on a published 2D export whose raster is not proportional to the
  declared matrix; angles as usual on a proportional one. Rules unchanged (0.5.0).
- v2.8 (2026-11-08, 23:19): by the clinician's decision (`docs/inputs/decisions-2026-11-08d.md`):
  4.1 — the anatomical check of the orientation of each series (item 1); 4.2 — no angle on a 2D
  export whose source names different sizes per axis without the image matrix (item 2). Rules
  unchanged (0.5.0).
- v2.9 (2026-11-09): by the clinician's decision (`docs/inputs/decisions-2026-11-09.md`): 4.1 —
  a check not made is not passed, and the cross-series check as the second way through it
  (item 2); 4.4 — no mediolateral component when its coronal series passes neither way; 4.14 —
  every report states that the side is determined from the image headers. Rules unchanged
  (0.5.0).
- v2.10 (2026-11-10): by the clinician's decision (`docs/inputs/decisions-2026-11-10.md`): 4.1 —
  every series compared with the others of its frame of reference, a mismatch stopping the
  group, the margin and the overlap (provisional); 4.14 — a series without a partner keeps its
  joint out of acceptance tests. Rules 0.6.0 (two new provisional params, tables unchanged).
