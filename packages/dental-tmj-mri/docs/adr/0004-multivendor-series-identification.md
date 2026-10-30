# ADR-0004: Multivendor series identification and laterality

Status: accepted for stage 0 (2026-10-30). Heuristic limits to be re-validated on each dataset.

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
| Sequence class | ScanningSequence, SequenceVariant, TR, TE, TI; Enhanced MR: EchoPulseSequence, InversionRecovery, EffectiveEchoTime, found in shared/per-frame functional groups | description tokens; tags and tokens must agree, conflict → excluded from gates and flagged |
| Fat suppression | ScanOptions FS; SpectrallySelectedSuppression FAT; STIR; Dixon water image | description tokens (fs, fatsat, spair, spir, dixon w) |
| Plane | normal of ImageOrientationPatient; oblique = 5–35° from the cardinal plane | — |
| Side | tag (Laterality / ImageLaterality / FrameLaterality); description tokens (EN, DE, FR, IT, ES, UA, RU); relative geometry | absolute x sign (weak) |
| Mouth state | description tokens | acquisition order within one side and sequence class (low confidence) → image check in stage (а) |

Laterality details:
- Image centres are computed from ImagePositionPatient (top-left pixel), ImageOrientationPatient,
  PixelSpacing, Rows and Columns — not from the corner position.
- Relative geometry: in DICOM LPS, of two joint series (or two slabs of one bilateral series
  separated by ≥ 40 mm), the one with the larger x is the patient's left. This does not depend
  on where the head sits relative to the isocentre. Absolute |x| > 25 mm is only a fallback.
- Disagreement between strong sources = side conflict → side unknown, the study report is
  blocked (`blocks_report`, CLI exit code 2). The side is never final before the clinician's
  confirmation (`laterality_confirmed = false`).
- A wrong PatientPosition entered at the scanner would mirror left and right consistently in
  all geometric sources; only a tag/description disagreement or the clinician can catch it
  (risk R1).

Quality gates (answers 2026-10-29): in-plane pixel > 0.7 mm, slice > 3.5 mm or < 3 slices →
the series is not used; no open-mouth series → reduction not assessable; no T2/T2 FS closed →
effusion not assessable; no T2 FS/STIR + T1/PD → marrow not assessable; no coronal → direction
not assessable.

Stacks inside one series: a series is split by echo time and Dixon component before
classification (dual-echo PD + T2 such as TR 2000 / TE 17 + 102 ms in the Validation Project
protocol, or Dixon water/fat/in/opposed phase); each stack gets its own ref and points to its
`parent_series_ref`. Repeated slice positions are flagged: few positions with many frames →
`cine` candidate (`repeated_positions`, low confidence); otherwise a repeated acquisition. Both
need confirmation.

## Consequences and known limits

- STIR with TI 120–220 ms as specified; at 3 T fat nulling may need a longer TI, so an IR series
  outside the range is `IR_other` unless the description says STIR/TIRM (then STIR, recorded).
  Widening the range is proposed for the gate.
- 3D TSE (SPACE/CUBE/VISTA) PD may have TR < 2000 ms; a separate 3D heuristic (TR ≥ 900, TE ≤
  45 ms) is marked as such in the evidence.
- No vendor private tags are used: they are removed by de-identification.
- Enhanced MR objects with per-frame echo times or per-frame orientations of different planes
  are not yet split into stacks.
- Classification was tested on synthetic studies for all six vendors (classic and Enhanced MR)
  and parse-checked on real Siemens and Philips headers; it must be re-checked on each received
  dataset.
