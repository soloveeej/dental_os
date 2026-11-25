# What to ask data owners (technical content of the requests)

The letters themselves are written in the «наукова робота» project. This file lists what
each request must ask for, so that the received data pass stage-0 ingest without manual work.

## Framing (from the answers of 2026-10-29)

- Personal, non-commercial scientific research by a medical-college instructor (affiliation as
  in the letters).
- Processing on a rented cloud GPU; data deleted after training (ask for this permission
  explicitly; if the DUA forbids cloud processing, the dataset is not used).
- No redistribution, no re-identification attempts, citation as required.

## Ask for these items in every request

1. **Images:** de-identified DICOM *without private attributes*, or NIfTI. If DICOM, ask the
   owner to apply the DICOM PS3.15 basic profile **with these options**, because the basic
   profile alone removes what the module needs:
   - *Clean Descriptors Option* — keeps `SeriesDescription` and `ProtocolName` (cleaned).
     Under the basic profile both are removed, and mouth state (open/closed) is often written
     only there.
   - *Retain Patient Characteristics Option* — keeps `PatientAge` and `PatientSex` (needed for
     the paediatric mode and subgroup metrics).
   - *Retain Longitudinal Temporal Information* (or at least the order of acquisition) —
     `AcquisitionTime` is removed under the basic profile and is the fallback for open/closed.
2. **Technical tags per series** (also for NIfTI, as a table or JSON sidecar): vendor, model,
   field strength, sequence name, TR, TE, TI, echo-train length, fat suppression, 2D/3D,
   slice thickness, spacing between slices, pixel spacing, plane, mouth state, side.
   **Original DICOM is preferred**: millimetre outputs are taken only from original MR images
   whose pixel tags agree (decisions 2026-11-06, item 1, and 2026-11-08, item 3). **NIfTI**
   converted from DICOM gives millimetres too when each file comes with its **dcm2niix JSON**
   (the converter's sidecar, as written) or with the **DICOM tags of its series** (Modality or
   SOP class, ImageType, ImageOrientationPatient, SpacingBetweenSlices) — decision 2026-11-08,
   item 1 — and **always ask for PixelSpacing and Rows/Columns of every series**: they show
   directly that a volume was not cropped or resampled after the conversion (decision
   2026-11-08 evening, item 3; otherwise only `ReconMatrixPE` along the phase-encoding axis of
   a dcm2niix JSON can show it). Ask also whether the volumes were **cropped, resampled or
   reoriented** after the conversion and where that is documented: an undocumented sign of it
   removes the millimetres. **Always ask for ImageOrientationPatient and ImagePositionPatient
   of every series** (of every slice, or at least of the first): a NIfTI whose qform and sform
   disagree in direction or handedness is not processed at all, and only these tags of its own
   series can lift that stop — documentation cannot (decision 2026-11-08, 23:19, item 1); they
   also confirm the scanner space, without which no side is taken from the coordinates. Where
   the two transforms of a file disagree, ask also for **one DICOM slice of that series with
   its pixel data, not the middle slice, de-identified**: the tags cannot tell a turn by 180°
   about the centre of the volume or a mirror through its middle, the pixels can (decision
   2026-11-09, item 1); a volume resampled after the conversion cannot be proven this way.
   **One such slice for every series** is worth asking for even where the transforms agree: it
   proves the order of the voxels against the original, and it is the only way to release a
   series whose cross-series group does not match (decision 2026-11-10, item 1). The
   side of each joint must come from the metadata (a table or the file names). Without these
   a NIfTI cohort serves classification, angles and segmentation only. For 2D exports (PNG, JPEG) the **pixel size
   and the image matrix** (columns × rows of the exported images; the size per axis when the
   pixels are not square — without the matrix, sizes per axis give no angles, and any declared
   size above 0.7 mm excludes the images: decision 2026-11-08, 23:19, item 2) are required: an
   unpublished 2D dataset without both is not imported, and the size counts only for images
   whose raster is that matrix (decisions 2026-11-06 and 2026-11-08, item 1; there is no
   anatomical substitute). 2D exports never count toward an acceptance criterion (decision
   2026-11-08, item 2), so the external test of the safety gate needs DICOM or NIfTI.
3. **Labels in their native format**, with the label dictionary (class names and values) and
   which reader produced them. Where the cohort records it, **the side of each joint from a
   source independent of the images** (the side of surgery, of symptoms or of the clinical
   diagnosis): a mirror the same for a whole study is seen by no image check, only as
   systematically worse agreement with such data across the cohort (decision 2026-11-09).
4. **Reference standard details**: number of readers, experience, calibration, consensus or
   adjudication procedure, and the readers' own agreement (κ). The model's κ against a
   reference cannot exceed that reference's reliability, so this number is needed to
   interpret the acceptance criteria (docs/plan.md, "Validation"). The safety metric of the
   disc model counts only a **consensus or surgical** reference (decision 2026-11-06, item 3):
   whether the reference is a single reader, a consensus or surgery decides whether a cohort
   can serve as its external test.
5. **Patient grouping**: a pseudonymous patient ID so that both joints and repeat visits of a
   patient stay in one split.
6. Optional: maximum assisted opening including vertical incisal overlap (mm) and the interval
   between clinical examination and MRI, if recorded (DC/TMD subtype of DDwoR).

## Per source

| Source | Stage | Ask specifically | Realism |
|---|---|---|---|
| TISC (Ju et al. 2026, arXiv 2606.21177) | (а) disc segmentation | PD volumes + disc masks; MOL flag; train/test split | No availability statement; first contact the corresponding author |
| Yu et al. 2024 (Front Physiol) | (а) ADD classification | 840 PD images with 4-class labels; hospital of origin | "without undue reservation" — best chance |
| Lee et al. 2022 (Sci Rep) | (а) | PD images, ADD labels | Goes through the KHU-IRB |
| Dong et al. 2021 (QIMS, Shanghai) | (а) validation with surgical reference | Pre-operative MRI + arthroscopy/surgery result per joint | No statement |
| RDC/TMD Validation Project (Minnesota) | (а)(б)(в) | MRI (PD/T2, closed/open), CT, radiologist categories per Ahmad et al. 2009 | Unknown; the only cohort with CT reference for bone and calibrated readers |
| Ito et al. 2022 (Sci Rep) | (а) few-shot | 217 PD images + disc masks | No statement |
| Liu et al. 2025 (Stomatology) | (а) 3-structure segmentation | Masks of disc, condyle, fossa | Unknown |
| Xu L et al. 2026 (J Clin Med) | (в) | — | Authors state they cannot release images; ask only for the code if useful |

## Expected numbers (from docs/plan.md)

To check the acceptance criteria on an external set with 80 % power (exact 95 % CI, joint
level, before adjusting for two joints per patient): at least **155 positive joints** (167 for
the power to stay at 80 % for every larger number) for sensitivity ≥ 0.70 if the true value is
0.80, and at least **312 negative joints** (338) for specificity ≥ 0.95 if the true value is 0.98.
Ask each cohort how many joints per category it can share.
