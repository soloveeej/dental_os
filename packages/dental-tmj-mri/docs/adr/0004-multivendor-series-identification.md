# ADR-0004: Multivendor series identification and laterality

Status: accepted for stage 0 (2026-10-30); revised after the compliance audit of the same day.
Heuristic limits to be re-validated on each dataset.

## Context

The module must accept studies from any modern scanner (Siemens, GE, Philips, Canon, United
Imaging, Fujifilm; 1.5 T and 3 T, 0.55 T and 7 T flagged) without manual set-up. Series
descriptions differ between sites and are removed by the DICOM basic de-identification profile
unless the Clean Descriptors option is used.

## Decision

Evidence order, per attribute, with every source recorded:

| Attribute | Primary | Fallback |
|---|---|---|
| Vendor, model, field | (0008,0070), (0008,1090), (0018,0087); field > 100 read as gauss | — |
| Sequence class | ScanningSequence, TR, TE, TI; Enhanced MR: EchoPulseSequence, InversionRecovery, EffectiveEchoTime, found in shared/per-frame functional groups. SequenceVariant is recorded but not used by the v1 rules; PulseSequenceName is read as a description token | description tokens; tags and tokens must agree, conflict → series excluded from the joint gates and flagged |
| Fat suppression | ScanOptions FS; SpectrallySelectedSuppression FAT; STIR; Dixon water image | description tokens (fs, fatsat, spair, spir, stir, dixon w, water) |
| Plane | normal of ImageOrientationPatient; oblique = 5–35° from the cardinal plane | not implemented: a series without orientation is not used for plane-dependent outputs (token fallback planned if a dataset needs it) |
| Side | tag (Laterality / ImageLaterality / FrameLaterality); description tokens (EN, DE, FR, IT, ES, UA, RU); relative geometry | absolute x sign (weak) |
| Mouth state | description tokens | acquisition order within one side and sequence class (low confidence) → image check in stage (а) |

Laterality details:
- Image centres are computed from ImagePositionPatient (top-left pixel), ImageOrientationPatient,
  PixelSpacing, Rows and Columns — not from the corner position.
- Relative geometry: in DICOM LPS, of two sagittal joint series (or two slabs of one bilateral
  series separated by ≥ 40 mm), the one with the larger x is the patient's left. This does not
  depend on where the head sits relative to the isocentre. Absolute |x| > 25 mm is only a
  fallback.
- Coronal series are not part of that comparison: one coronal image can contain both joints.
  They are placed against the sagittal reference centres: an image that covers both centres is
  usable for both joints (flag `both_joints_in_plane`; side `bilateral` unless a tag or
  description names a side); otherwise the series goes to the clearly nearer joint. Without
  sagittal references, coronal series are compared only with each other.
- Disagreement between strong sources = side conflict → side unknown; the inventory exits with
  code 2 and the findings assembler raises `ReportBlocked`. The side is never final before the
  clinician's confirmation (`laterality_confirmed = false`).
- A wrong PatientPosition entered at the scanner would mirror left and right consistently in
  all geometric sources; only a tag/description disagreement or the clinician can catch it
  (risk R1).

Quality gates (answers 2026-10-29): in-plane pixel > 0.7 mm or slice > 3.5 mm → the series is
not used; fewer than 3 slices → not used, counted per joint for a bilateral series (the answers
say "through the condyle": the condyle itself is found in stage (а)); no open-mouth series →
reduction not assessable; no T2/T2 FS closed → effusion not assessable; no T2 FS/STIR + T1/PD →
marrow not assessable; no coronal → direction not assessable. Image-based checks (motion,
metal, SNR, cropped FOV, eminence apex in the FOV) are listed in `docs/plan.md`, "Quality
control".

Stacks inside one series: a series is split by echo time and Dixon component before
classification (dual-echo PD + T2 such as TR 2000 / TE 17 + 102 ms in the Validation Project
protocol, or Dixon water/fat/in/opposed phase); each stack gets its own ref and points to its
`parent_series_ref`. Repeated slice positions are flagged: few positions with many frames →
`cine` candidate (`repeated_positions`, low confidence); otherwise a repeated acquisition. Both
need confirmation.

Free text never leaves the machine: the inventory keeps only description tokens that belong to
the module's vocabularies (`description_tokens`), the PHI audit screens retained descriptors,
and `tmjmri convert` keeps only technical sidecar keys (dcm2niix "-ba y" keeps descriptions,
institution and acquisition time) and skips localizers and large-FOV series unless
`--include-all` is given.

## Engineering heuristics (not clinical norms; re-checked on each dataset)

| Value | Where | Basis |
|---|---|---|
| PD: TR ≥ 2000 ms, TE ≤ 40 ms; T2: TE ≥ 60 ms; T1: TR < 800 ms, TE < 30 ms; STIR: TI 120–220 ms | `classify.HEURISTICS` | answers 2026-10-29 |
| Oblique plane 5–35° from the cardinal plane | `classify.HEURISTICS` | answers 2026-10-29 |
| FLAIR: TI ≥ 1500 ms | `classify.HEURISTICS` | ours: fluid nulling needs a TI far above any STIR TI |
| 3D PD: TR ≥ 900 ms, TE ≤ 45 ms | `classify.HEURISTICS` | ours: 3D TSE uses shorter TR; marked "3d" in the evidence; no test on a real 3D series yet |
| Field tolerance 0.11 T around 1.5 T and 3 T | `classify.HEURISTICS` | ours: nominal fields are reported as e.g. 1.494 or 2.89 T |
| Localizer: mixed planes with ≤ 15 frames | `classify.LOCALIZER_MAX_MIXED_FRAMES` | ours |
| Bilateral slabs: gap ≥ 40 mm; absolute side only beyond 25 mm from x = 0; coronal "clearly nearer" = distance difference ≥ 20 mm | `laterality.py`, `inventory.py` | ours: condyles are about 100 mm apart |
| Large FOV (face risk): > 200 mm | `gates.LARGE_FOV_MM` | ours: larger than a TMJ field of view |
| Cine candidate: ≤ 3 positions repeated ≥ 2 times | `inventory.py` | ours |

## Consequences and known limits

- STIR with TI 120–220 ms as specified; at 3 T fat nulling may need a longer TI, so an IR series
  outside the range is `IR_other` unless the description says STIR/TIRM (then STIR, recorded).
  Widening the range is proposed for the gate.
- 3D isotropic series are classified, but only if acquired (oblique-)sagittal or coronal; a 3D
  series acquired in another plane is not reformatted yet (planned with the stage-1 importers).
- No vendor private tags are used: they are removed by de-identification.
- highdicom is not used: pydicom reads the Enhanced MR functional groups needed here; highdicom
  becomes relevant only for DICOM SEG/SR export (ADR-0007).
- Enhanced MR objects with per-frame echo times or per-frame orientations of different planes
  are not yet split into stacks.
- Classification was tested on synthetic studies for all six vendors (classic and Enhanced MR),
  written together with the vocabularies (so not an independent test), and parse-checked on
  real Siemens and Philips headers; it must be re-checked on each received dataset.
