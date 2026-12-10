<!-- Working notes of the comparison of 2026-12-10 (the answers document of Claude Docs, revision 56, against the
module), as the session wrote them while reading: section by section, then the code checks. Kept as they were.
The record is docs/answers-vs-module-2026-12-10.uk.md; where these notes and the record differ, the record is right —
the corrections found on the second pass are at the end of this file. "scratch/…" names the session's cache. -->

# Working notes: answers doc rev 56 (Уточнення 4-11) vs module. Verdict codes: SAME / DOC-MORE-BUT-IN-MODULE / MISSING / DIFFERS / WITHDRAWN / CHECK

## U4 (05.11) <-> decisions-2026-11-05b.md (153 words) <-> ADR-0012 (partly superseded by ADR-0013)
Doc statements to check in the module (chat message lacks most of them):
- U4-1.1 axes 40 LR x 50 AP x 50 SI -> ADR-0012: assumption 20 confirmed. SAME
- U4-1.2 anchor: AP centre = midway fossa roof <-> eminence APEX (lowest point), NOT its base; SI = level of eminence apex; LR = midway between condylar poles.
  ADR-0012 used "lowest posterior point of the eminence BASE" (assumption 27); ADR-0013 says "box centre lies at the level of the eminence apex". CHECK current code/assumption 27
- U4-1.3 one and the same box for closed and open mouth after registration on the temporal bone. CHECK
- U4-1.4 eminence not detected -> centre by the condyle at closed mouth AND box at once 60 mm AP. ADR-0012: "No box is enlarged to 60 mm" -> MISSING/DIFFERS
- U4-1.5 margin: condyle (any series) or eminence apex < 3 mm from a box face -> `box_margin_low`, box grows to 60 mm AP; no cropping of anatomy. MISSING
- U4-1.6 2D series: box in IMAGE axes: oblique-sagittal 50x50 in-plane, 40 along the normal; oblique-coronal 40x50 in-plane, 50 across. CHECK crop code
- U4-1.7 "box fully inside the volume" only for 3D volumes and whole heads; 2D: in-plane inside FOV; across: zero padding WITH A COVERAGE MASK; criterion stays
  the gate ">= 3 slices through the condyle". ADR-0012: 2D checked in-plane only. CHECK padding + coverage mask
- U4-2.1 register: each item cites the decision it reads (уточнення N, п. M), status "прочитання"; box axes item -> "підтверджено"; item format:
  statement · source · status (припущення / прочитання / підтверджено) · how to refute. CHECK docs/assumptions.md format
- U4-2.3 invariant: no cut of ADR-0009 crosses the TMJ box in any series incl. open mouth and the extended box; automatic test on EVERY STUDY; violation ->
  THE STUDY does not go to the cloud. Module: per volume, `CutCrossesJointBox`, volume excluded (`face_cut_would_cross_joint_box`). CHECK study vs volume
- U4-2.4 if 35 mm is from the condyle centre -> face plane = anterior box face + at least 5 mm. Module: 35 mm from the joint reference (most anterior joint);
  refuses when the plane enters a box. CHECK whether "+5 mm" exists (Л-7 lists 35/60/20/5 mm for the face)
- U4-3 2D without pixel size: published - yes (SAME). Unpublished: anatomical scale, 140 mm - WITHDRAWN 06.11 (U5 п.1) -> see U5 for the rule that replaced it
- U4-4.2 severities: H1 S4, H2 S3, H3 S4, H4 S4, H5 S3, H6 outside the scale ("абсолютна вимога": only gate and test), H7 S1 (refusal share = usefulness
  metric, not risk), H8 S4. CHECK docs/risk-analysis.md for H2/H3/H4/H5/H7
- U4-4.3 doubtful cases -> `indeterminate`, not `normal`/`ddwr`. CHECK
- U4-4.4 safety metric: share of reference DDwoR given `normal` or `ddwr` <= 2 % AND one-sided upper 95 % Clopper-Pearson <= 5 %, external test, preliminary;
  safe outputs for DDwoR: ddwor, displaced_other, indeterminate, not_visible, not_assessable; sample sizes 59/93/124/153/200 patients for 0/1/2/3/4 misses;
  per patient (U5 п.3); until proven the output stays "дослідницький". CHECK validation.py + §4.14
- U4-4.5 hazards of stages (б),(в) - add to the matrix when they start. (later)
- U4-4.6 register: invariant; scale error ~30 % and 140 mm (withdrawn); metric target 2 %/5 %.

## U5 (06.11) <-> decisions-2026-11-06.md (125 words) <-> ADR-0013 (partly superseded by ADR-0014)
- U5-1.1 unpublished 2D without pixel size: not imported at all; pixel size only from the source and only with a matrix equal to the raster (U6 п.1).
  ADR-0013: import refuses (exit 5); ADR-0014: declared matrix needed. SAME (verify matrix in U6)
- U5-1.2 published without pixel size: classification and angles only, `mm_unavailable`. SAME
- U5-1.3 H5 checks: (a) ORIGINAL MR only (ImageType ORIGINAL; SOP class MR / Enhanced MR, not Secondary Capture) SAME (`mm_scale`);
  (b) missing PixelSpacing = unknown, never 1.0 SAME; (c) PLAUSIBILITY: in-plane pixel 0.15-1.5 mm AND field (matrix x pixel) 50-350 mm (preliminary) -
  NOT in the chat message, CHECK code (open-questions: "діапазон правдоподібних заявлених 2D-розмірів - число, якого ніхто не вирішував"; review q.10);
  (d) NIfTI from authors: pixdim must equal the DICOM tags or JSON sidecar (tolerance U6 п.3; no DICOM tags -> grid check U7 п.3) verify in U6/U7;
  (e) violation -> `pixel_spacing_suspect` -> `mm_unavailable`: module has no flag of that name; uses `mm_scale_not_trusted`, `mm_scale:<reason>`,
  `scale_not_from_original_mr_dicom`. NAME DIFFERS, behaviour same (CHECK)
- U5-1.4 item 29 dropped SAME. Future: if the anatomical scale returns - measure as in the source; many such images -> check for facial structures. (no action)
- U5-2 points: fossa roof = highest point of the fossa contour on the CENTRAL oblique-sagittal slice along the image S-I axis; eminence apex = lowest point
  of the eminence contour on the same slice (= point of §4.6 categories); central slice = midway between the most lateral and most medial slices showing the
  condylar head; centre: AP midpoint, SI at apex level, LR = central slice; FLAT eminence without a unique lowest point = "not detected" -> fallback of U4 п.1.
  ADR-0013: temporal_anchor(fossa_roof, eminence_apex) = (x midway, y midway, z of apex); ADR-0014: "27 confirmed (3D midpoint)". CHECK definitions text for
  the central slice; flat-eminence fallback MISSING (with U4-1.4)
- U5-3 metric: both conditions SAME; per patient SAME; consensus/surgical reference SAME; min 59/93/124 (153/200 same formula) SAME;
  miss = output giving ddwor=false SAME; null contract SAME (`null_means: not_cleared`).
  Doc adds: (a) per-JOINT count reported alongside; (b) single-reader subsets: report, no decisions; (c) second independent reading -> "людський рівень";
  (d) MANDATORY: share of refusals among DDwoR (else a model answering always `indeterminate` passes); (e) planner treats null as "не очищено" WITH A WARNING.
  CHECK validation.py for (a)-(d)

## U6 (06.11 ранок) <-> decisions-2026-11-08.md (102 words) <-> ADR-0014 (two readings settled in ADR-0015)
- U6-1.1 NIfTI with DICOM provenance gives mm. SAME (`nifti_scale_from_tags`; ADR-0015: a dcm2niix JSON alone no longer gives mm -> see U7 п.3)
- U6-1.2 declared pixel of an unpublished 2D export: only in gates - FOV (privacy) AND 0.7 mm (quality), never in mm outputs; only with a declared matrix
  equal to the raster. Chat said only "перевірку поля зору"; module kept the 0.7 mm rule as its reading (assumption 32), ADR-0015: stays. SAME
- U6-1.3 no matrix or mismatch -> unknown -> unpublished not imported. SAME (`raster_not_matching_declared_matrix`, exit 5)
- U6-2.1 all 2D exports without DICOM geometry: flag `aspect_assumed_square`; angle band 7 instead of 5; in NO acceptance gate (neither the safety metric
  NOR the kappa criteria). Module: flag, param 7, data card `acceptance.eligible` false, verify_model_card refuses the safety metric. CHECK kappa criteria
- U6-2.2 DICOM and NIfTI: angles computed AFTER RESAMPLING TO A SQUARE PIXEL by both PixelSpacing components. CHECK code
- U6-3.1 tolerances: UIDs and text tags exactly; numeric after float64: orientation <= 0.5 deg SAME; pixel size <= 1 % SAME; slice step: each step within
  5 % of the median step BUT NOT LESS THAN 0.1 mm (floor absent from the chat message) CHECK code; exceed -> `geometry_inconsistent` -> translation and mm
  not_assessable: module has no flag of that name (reasons `slice_step_inconsistent` etc., `mm_scale_not_trusted`). NAME DIFFERS
- U6-4 LR = 3D midpoint SAME. U6-5 monorepo SAME.

## U7 (08.11) <-> decisions-2026-11-08b.md (80 words) <-> ADR-0015
- U7-1 0.7 mm rule stays; declared pixel enters both gates (FOV, 0.7 mm) "і в нормалізацію входу до сітки 0,4 мм - уточнення 8, п. 1". SAME for gates; 0.4 mm grid -> see U8-1
- U7-2 flag on every 2D; sizes per axis -> resample by the declared ratio (coarser to finer); flag and 7 deg stay. SAME (`resample_to_square`)
- U7-3 ReconMatrixPE along the PE axis (PhaseEncodingDirection / PhaseEncodingAxis / InPlanePhaseEncodingDirectionDICOM) SAME; pixdim vs affine column norms
  <= 1 %, qform = sform SAME (`nifti_header_reasons`); else mm only if post-processing documented or authors gave PixelSpacing, otherwise `mm_unavailable` SAME;
  request template asks PixelSpacing and Rows/Columns SAME. (Review q.1 A-06: the doc's rule = variant (б), the current behaviour.)

## U8 (08.11 вечір) <-> decisions-2026-11-08c.md (87 words) <-> ADR-0016
- U8-1 coarser to finer SAME; intensities linear or B-spline (3rd order), masks nearest SAME; known size -> 0.4 mm grid with the same resampler as DICOM SAME
  (`MODEL_GRID_2D_MM`); doc adds: published without a size - only squaring; "масштаб невідомий, тож у навчанні - аугментація масштабу" (training, stage (а)) CHECK plan.md
- U8-2 published off-matrix not excluded; "published without size" path; proportional (1 %) -> angles; not proportional -> no angles. SAME
- U8-3 qform vs sform whole transform: origin 1 % of the smallest voxel, directions 0.5 deg, scales 1 %, handedness (qfac vs det sform) -> series not processed;
  one transform or code != 1 = post-processing. SAME. Doc adds "(так само для будь-якої розбіжності напрямів понад 0,5° - уточнення 9, п. 1)" -> see U9-1

## U9 (08.11 пізно) <-> decisions-2026-11-08d.md (116 words) <-> ADR-0017
- U9-1 direction mismatch > 0.5 deg -> `geometry_inconsistent`, series not processed. Module: `qform_sform_rotated`, excluded. SAME behaviour, NAME DIFFERS
  documentation does not lift it; only DICOM data of the series: tags when the mismatch shifts the volume; a turn or mirror about the volume centre - only a
  DICOM slice with pixels (U10 п.1). Module ADR-0017: proof by tags; pixels -> see U10
  side from the sign of X only in a confirmed scanner space (both codes 1, transforms agree, grid unchanged); else from dataset metadata or DICOM tags. SAME (1a)
  anatomical safeguard for every series with geometry incl. DICOM: fossa roof above the condyle centre, eminence apex in front of the roof, each >= 3 mm
  (preliminary); a check not made is not passed. SAME (`orientation_check`, 3.0; assumption 38 `orientation_not_checked`)
- U9-2 size without matrix: > 0.7 mm excluded; <= 0.7 mm usual path without size; sizes per axis differ -> no angles. SAME

## U10 (09.11) <-> decisions-2026-11-09.md (113 words) <-> ADR-0018
- U10-1 one DICOM slice with pixels, four conditions (not central: at least one step from the middle; exactly one pair of all slices x 8 orientations with
  normalised correlation >= 0.999; the pair agrees with exactly one transform; PHI audit); resampled volume stays stopped. SAME (`pixel_proof`)
- U10-2 a check not made is not passed; second way: cross-series check with a fully checked series, same FrameOfReferenceUID, closed mouth in both; NMI under
  the own transform higher than under each of six variants WITH A MARGIN >= 10 % (preliminary; defined in U11 п.2); no apex and no partner -> no ML component.
  ADR-0018: "strictly more similar" + a 7th variant (inversion of all axes, our addition); margin -> see U11/ADR-0019
- U10-3 residual risk H3 (study-wide mirror): matrix row, probability very low, S4; report line «Бік визначено за заголовками зображень» SAME; cohort-level
  check with independent side data SAME (plan, data requests). Doc adds: later, in clinical use, compare with the same patient's CBCT by the individual shape
  of the condyles (future option, not in the chat message). CHECK only whether noted anywhere

## U11 (09.11 вечір) <-> decisions-2026-11-10.md (130 words) <-> ADR-0019
- U11-1 every series against every other of the same FrameOfReferenceUID; same mouth state: whole common region; different: only above the condyle
  (temporal bone); any mismatch stops the whole group; only a DICOM slice with pixels lifts; without partner: processed, not in acceptance test sets. SAME
- U11-2 NMI = (H(A)+H(B))/H(A,B) on the common region, 32 BINS AFTER INTENSITY NORMALISATION IN IT (not in the chat message) CHECK code;
  eight candidates SAME; lead (NMI_own - max NMI_alt)/(NMI_own - 1) >= 0.10 SAME; overlap >= 5000 voxels with data of both series AND holds the condylar
  centre, for pairs in different mouth states the fossa roof (± 5 mm - not in the chat message) CHECK; smaller overlap = not made ("не пройдено" for the second
  way, "без партнера" for the general check) SAME; all three numbers preliminary; calibration on pairs that passed all checks with the seven false variants;
  "якщо для якогось типу пар (наприклад, сагітальна із сагітальною) розділення немає, такі пари звіркою не вважаються" CHECK calibrate_margin per pair type

## TO CHECK IN CODE (collected): (a) slice-step floor 0.1 mm; (b) angles after resampling to square pixels (DICOM/NIfTI); (c) kappa criteria exclude 2D;
(d) NMI 32 bins + normalisation; (e) landmark ± 5 mm in the overlap; (f) calibration per pair type; (g) scale augmentation for published-without-size;
(h) plausibility 0.15-1.5 mm and 50-350 mm; (i) flag names pixel_spacing_suspect / geometry_inconsistent / box_margin_low; (j) metric reporting: per joint,
refusal share among DDwoR, second reader, single-reader subsets; (k) central slice definition, flat eminence fallback; (l) U4 box rules 1.3-1.7, register
format, invariant study vs volume, face plane = anterior box face + >= 5 mm, severities H2-H5/H7, safe outputs list, "research" status, stage (б)/(в) hazards.

## 10.12 ~11:00 — code checks finished; corrections to the verdicts above
- U7-3: `InPlanePhaseEncodingDirectionDICOM` is NOT read for the PE axis (classify.py:465 reads PhaseEncodingDirection / PhaseEncodingAxis only; convert.py only keeps
  the key in the sidecar) -> module stricter (grid check "not verifiable").
- U7-3: doc "або автори надали PixelSpacing"; module needs PixelSpacing AND Rows/Columns (assumption 37) -> module stricter.
- U9-1: side from X: doc allows in a confirmed scanner space (codes 1, transforms agree, grid unchanged); module: NIfTI/2D sides from metadata only,
  coordinates for DICOM only; head crops only with tags/slice-confirmed space -> module stricter.
- U10-1: proof slice: doc "at least one step from the middle"; code `2*index == n-1` (only the exact middle of an odd stack) -> module LOOSER for even stacks.
- U10-2: partner of the second way: module requires sagittal (chat wording), doc has no "sagittal" -> module stricter by wording.
- U11-2: "(± 5 мм)" absent (landmark must lie among voxel centres of both); calibration has no pair types; NMI: 32 bins "ours" in the register, formula same,
  normalisation implicit (histogram range = min-max of each sample).
- U6-3: slice step: 5 % of the median, no 0.1 mm floor -> stricter for steps < 2 mm. U6-2: angles in physical LPS mm -> same in effect.
- U5-1: no plausibility range anywhere. U5-3: ddwor_safety has n_patients, n_missed, missed_as, null_joints; no joint denominator, no refusal share, not required
  by check_model_card. minimum_patients(0..4) = 59, 93, 124, 153, 200 (run 10.12).
- U4-4: risk-analysis line 68: S of H2, H3, H4, H5, H7 are "proposals for the clinician"; doc says "згоден" for each. "за непевності — вищий рівень" not in conventions.
  Hazards of stages (б)/(в): no reminder. dental-ct docs: no "absolute requirement / outside the scale" row (outside the package).
- U4-1/2: box always LPS-aligned 40x50x50; no fallback, no margin, no flag; cut plane 35 mm from the most anterior joint reference, margin to a standard box 10 mm,
  refusal only when the plane enters a box; exclusion per volume (importer.py:471, cloud.py:213).
- Early part of the doc (before U4) vs answers-2026-11-03.md: only cross-references to later sections; sources list has two more entries (Shen 2019; Turk J Med Sci 2022).
- Headings' dates in the doc = dates of MY questions; the chat messages came later (U6 heading 06.11 <-> message 08.11 18:14).
- Words: doc sections 4 493; chat messages 1 740 (python split).

## QUESTIONS (final numbering, ordered by weight): А-4 proof slice | А-5 cut invariant: volume vs study | А-6 ± 5 мм | А-7 plausibility 0.15-1.5 / 50-350 |
А-8 slice-step floor 0.1 mm | А-9 box fallback + 3 mm margin + 60 mm | А-10 face plane from the box | А-11 2D box in image axes + padding + coverage mask |
А-12 calibration per pair type | А-13 stage (а) list (9 items) | А-14 module stricter (4 items) | А-15 status/wording (9 items) | А-16 flag names | А-17 register format.
DECISION: do NOT touch the two shared skills (7 mentions stay for the consolidated step); update the handoff report (dated update + ready line 5.1/6) and regenerate MANIFEST;
fix line 26 of the skill's file-map (root: commit).
Files to write: packages/dental-tmj-mri/docs/answers-vs-module-2026-12-10.uk.md; open-questions.uk.md (sec. 2 heading + questions, sec. 4 line, sec. 6 item 7, sec. 8);
docs/gates/audit-2026-11-18.md (dated paragraph).
