# Plan of work

Order approved on 2026-10-29: stage 0 → (а) disc position and reduction → (б) effusion and
marrow → (в) bone; (в′) the TMJ module for CBCT. No customer data, no manual work; external
datasets only (`docs/data-licenses.md`). GPU from stage (а) on (RunPod); stage 0 is CPU-only.
Every stage ends at a gate: the clinician's confirmation.

Effort is given in working sessions of this assistant (one session ≈ one long chat) plus GPU
time; it depends mostly on when data owners answer.

## Stages

### Stage 0 — discovery, ingest and quality control (this delivery)

- **Goal:** executable specification + multivendor DICOM ingest that needs no manual settings.
- **Deliverables:** clinical definitions v1; assumptions; data licences and request content;
  ADR-0001…0006; risk analysis draft; JSON Schemas (findings, flags, clinical input, series
  inventory); rule engine (YAML decision tables) with truth-table tests; ingest (`tmjmri
  inventory`): sequence / fat suppression / plane / side / mouth state / geometry gates; PHI
  audit with optional OCR; dcm2niix wrapper.
- **Gate:** (1) clinician approves clinical-definitions v1 and the open questions;
  (2) "100 % of series of the datasets of question 1 classified correctly" — met on the
  synthetic six-vendor set and parse-checked on real Siemens/Philips headers; **to be re-run on
  each external dataset when it arrives** (the importer compares our classes with the
  dataset's own metadata); (3) PHI audit: zero leaks on every dataset before upload.
- **Risks:** real descriptions use spellings our vocabularies lack (mitigation: description is
  only one source; conflicts are flagged, not guessed); de-identified data without
  descriptions or times (mitigation: request options in `docs/data-requests.md`).

### Stage 1 — data import and harmonisation

- **Goal:** each dataset imported with a data card, licence record, patient-level splits and
  mapped labels.
- **Deliverables:** one importer per dataset (format → NIfTI + JSON tech tags + mapped labels,
  `docs/label-mapping.md`), data cards, `tmjmri inventory` reports, PHI audit reports, DVC
  tracking.
- **Gate:** ≥ 1 labelled TMJ cohort imported; 100 % of its series classified; zero PHI leaks.
- **Effort:** 1 session per dataset after its arrival.

### Stage (а) — disc position and reduction

- **Goal:** for each joint: `disc_closed` (category, summary, Tasaki position, PB angle per
  method, IZ position), `disc_open` (reduction, adequacy), translation in mm, evidence slices.
- **Approach:** ROI detection of the condyle → segmentation of condyle, eminence/fossa and disc
  (nnU-Net v2 2D/2.5D as baseline; foundation features à la TISC as the first alternative) →
  landmarks derived from masks (condylar centre and apex, PB–bilaminar junction, IZ, eminence
  apex) → measurements → rules. Ensemble of ≥ 3 models; disagreement → indeterminate.
- **Data:** TISC, Yu 2024, Lee 2022, Validation Project, Ito 2022, Liu 2025 (train); Dong 2021
  surgical reference and another centre's data (external test).
- **Gate (answers, question 2):** on an external set κ ≥ 0.78 (DDwR) and ≥ 0.94 (DDwoR) against
  that set's expert labels, sensitivity ≥ 0.70 and specificity ≥ 0.95 per diagnosis; until then
  outputs stay "research".
- **Risks:** few labelled open-mouth pairs; label definitions differ between cohorts; the κ
  ceiling (below).
- **Effort:** 3–5 sessions after data arrival; GPU ≈ 3 models × 4–8 h (A100) per training
  round, ≈ $20–45 at the pod price used for dental-ct ($1.79/h).

### Stage (б) — effusion and marrow

- **Goal:** effusion (RDC/TMD and Larheim scales, binary, area/volume), marrow categories.
- **Needs:** T2/T2 FS closed mouth (effusion); T2 FS or STIR + T1/PD (marrow); otherwise
  not_assessable.
- **Gate:** κ ≥ 0.64 for effusion on an external set; marrow description only.
- **Effort:** 2–3 sessions; GPU ≈ 10–20 h.

### Stage (в) — bone on MRI (screening) and (в′) TMJ on CBCT

- **(в):** flattening, local and generalized sclerosis, erosion, osteophyte, pseudocyst →
  normal / indeterminate / DJD and grade; always "MRI screening, CBCT needed"; target
  specificity ≥ 0.95 against CT (Validation Project), MR→CT pre-training on SynthRAD2025
  centres A and C.
- **(в′):** dental-ct extension: check that both condyles are in the CBCT field of view
  (`tmj_cbct = not_in_fov` otherwise), condyle segmentation and the same DC/TMD bone criteria;
  data: Cevidanes TMJ OA CBCT (public), SegRap2023 CT TMJ masks, TotalSegmentator mandible.
- **Effort:** 3–4 sessions each.

### Report, viewer and flags

- JSON findings (schema done) + text UA/EN + key slices with overlays; `tmj_flags.json` for the
  planner (schema and generator done; QA-layer hookup is v2).
- Viewer: a light browser page (like the CBCT anonymiser) rather than a full OHIF deployment,
  for one clinician; accept/reject per item; log kept locally, not used for training.
- DICOM SEG / SR export: later, if another system needs it.

## Architecture choices (proposal, decided at the stage-(а) gate)

| Question | Proposal | Alternatives and why not first |
|---|---|---|
| 2D / 2.5D / 3D | 2D or 2.5D (3 adjacent slices) for 2–3 mm 2D series; 3D for isotropic SPACE/CUBE/VISTA | Pure 3D on anisotropic 3 mm data wastes capacity |
| Segmentation | nnU-Net v2 (as in dental-ct) | MONAI SegResNet/SwinUNETR as ensemble members; MedSAM-type only for label editing |
| Disc localisation | foundation-model features + prototypes (TISC idea) | from-scratch U-Net is more vendor-sensitive |
| Landmarks | from masks (geometric) | heatmap regression needs landmark labels that no dataset has |
| Uncertainty | ensemble disagreement + calibration (ECE) | MC dropout as a cheap addition |
| Intensity | N4 + one standardisation for all sets (z-score in a joint mask or Nyúl) | — |
| Grid | 0.4 × 0.4 × 2.0 mm for 2D series; 0.5 mm isotropic for 3D; left joints mirrored to the right canon; slices ordered lateral → medial | — |

## Validation: sample sizes

Exact (Clopper–Pearson) 95 % intervals, 80 % power, joint level, computed for this plan:

| Goal | True value assumed | Joints needed |
|---|---|---|
| specificity lower bound ≥ 0.95 | 0.98 | ≈ 312 negative joints |
| specificity lower bound ≥ 0.95 | 0.99 | ≈ 142 negative joints |
| sensitivity lower bound ≥ 0.70 | 0.80 | ≈ 155 positive joints |
| sensitivity lower bound ≥ 0.70 | 0.85 | ≈ 61 positive joints |
| sensitivity estimate ±0.07 | 0.70 | 165 positive joints |
| specificity estimate ±0.03 | 0.95 | 203 negative joints |

κ precision (simulation, binary, prevalence 0.3–0.5): at κ = 0.78 the 95 % half-width is
≈ ±0.13 with 100 joints and ≈ ±0.09 with 200; at κ = 0.94, ≈ ±0.07 with 100 and ≈ ±0.05 with
200. **Consequence:** "κ ≥ 0.94" can be checked as a point estimate with its interval; showing a
*lower bound* ≥ 0.94 is not feasible with realistic numbers. Also, a model's κ against a
dataset's labels cannot exceed the reliability of those labels, so each cohort's own
inter-reader κ is requested (`docs/data-requests.md`).

Two joints per patient are correlated: multiply by the design effect 1 + ρ (ρ = intra-patient
correlation, unknown — [PARAM] for planning; e.g. ρ = 0.5 → × 1.5). Splits and bootstrap
intervals are always by patient.

## Change from the plan of 2026-10-29

Radiopaedia's Terms of Use exclude its use as a machine-learning dataset and bulk download
(`docs/data-licenses.md`). It is therefore not a test or few-shot set; only a visual reference
for the clinician, unless written permission is obtained.
