# Plan of work

Order approved on 2026-10-29: stage 0 → (а) disc position and reduction → (б) effusion and
marrow → (в) bone; (в′) the TMJ module for CBCT. No customer data, no manual work; external
datasets only (`docs/data-licenses.md`). GPU from stage (а) on (RunPod); stage 0 is CPU-only.
Every stage ends at a gate: the clinician's confirmation.

Effort is given in working sessions of this assistant (one session ≈ one long chat) plus GPU
time. These are estimates, not commitments; they depend mostly on when data owners answer.

## Mapping to the stages of the prompt (§13)

| Prompt §13 | Here | Change and reason |
|---|---|---|
| 0 Discovery: questions, data and protocol audit, contracts and ethics, labelling guide v1, risk draft | Stage 0 | No contracts or ethics approval in v1 (answers, question 3). Labelling guide v1 = `clinical-definitions.md` + `label-mapping.md`, because there is no own labelling (question 2). The data audit is `tmjmri inventory` + `tmjmri phi-audit`, run on each dataset when it arrives. |
| 1 Data pipeline: import, de-identification, series recognition, laterality, QC | Stage 0 (code) + stage 1 (per dataset) | The code was built in stage 0 because stages 0–1 are CPU work (question 4); each dataset is imported in stage 1. |
| 2 Labelling + inter-reader study | Replaced | No readers (question 2): labels come from cohorts with their own expert labels; adjudication → ensemble of ≥ 3 models (ADR-0002); each cohort's inter-reader κ is requested instead. |
| 3 Segmentation, landmarks, measurements | Stages (а), (б), (в), (в′) | Split by clinical output, in the approved order. |
| 4 Classification, rule engine, report generator | Rule engine: stage 0. Classification: (а)–(в). Report generator: stage R | — |
| 5 Clinician UI, human-in-the-loop, audit, formative usability (IEC 62366-1) | Stage R | One user. Usability feedback comes from the clinician's own reading, without extra hours (question 2). |
| 6 External and prospective silent validation; CLAIM/TRIPOD+AI documentation; technical-documentation skeleton | Stage V | External = another centre or scanner within the cohorts. No certification file (assumption 11). |
| 7 Supervised pilot, monitoring, change plan | Stage P | Personal use; monitoring and change control below. |

## Stages

### Stage 0 — discovery, ingest and quality control (done 2026-10-29…31)

- **Goal:** executable specification + multivendor DICOM ingest that needs no manual settings.
- **Deliverables:** clinical definitions v1; assumptions; data licences and request content;
  ADR-0001…0007; risk analysis draft; JSON Schemas (findings, flags, clinical input, series
  inventory); rule engine (YAML decision tables) with truth-table tests; ingest (`tmjmri
  inventory`): sequence / fat suppression / plane / side / mouth state / geometry gates; PHI
  audit with optional OCR; dcm2niix wrapper; gate record `docs/gates/stage-0.md`.
- **Gate passed conditionally 2026-10-31** — criterion 2 carried over to gate 1 (so worded
  since 2026-11-18, audit finding P2-04) — on the clinician's instruction to start stage 1
  "according to our plan" (`docs/gates/stage-0.md`, "Gate decision"). Criteria:
  (1) clinician approves the clinical definitions — **done 2026-10-31** (v2,
  ADR-0008; four follow-up points in clinical-definitions, last section);
  (2) "100 % of series of the datasets of question 1 classified correctly" (answers,
  question 5) — **not yet testable: no dataset has arrived**. So far checked only on
  synthetic six-vendor studies, which were written together with the vocabularies (not an
  independent test), and parse-checked on real Siemens/Philips headers; re-run on each
  external dataset when it arrives (the importer compares our classes with the dataset's own
  metadata);
  (3) PHI audit: zero leaks on every dataset before upload. Status: `docs/gates/stage-0.md`.
- **Risks:** real descriptions use spellings our vocabularies lack (mitigation: description is
  only one source; conflicts are flagged, not guessed); de-identified data without
  descriptions or times (mitigation: request options in `docs/data-requests.md`); geometry-
  only checks miss image problems (motion, metal, cropped FOV) until stage (а) — see
  "Quality control" below.
- **Effort:** 1 session (2026-10-29/30), CPU only.

### Stage 1 — data import and harmonisation

- **Goal:** each dataset imported with a data card, licence record, patient-level splits and
  mapped labels.
- **Deliverables:** one importer per dataset (format → NIfTI + JSON tech tags + mapped labels,
  `docs/label-mapping.md`), data cards, `tmjmri inventory` reports, PHI audit reports, DVC
  tracking (replaced by content hashes, decision 2026-11-01); defacing (or exclusion) of series whose field of view shows the face, before any
  upload (answers, question 4); splitting of Enhanced MR objects with per-frame echo times or
  orientations if a dataset needs it; reformatting of 3D isotropic series acquired in another
  plane to oblique-sagittal and oblique-coronal.
- **Status 2026-11-01:** part A done — `tmjmri dataset import` with one manifest per dataset
  (templates for DICOM + joint table, 2D exports + image labels, NIfTI + masks; IXI manifest),
  data cards, stable patient-level splits, face check with defacing or exclusion, NIfTI header
  scrubbing, a scan of every shareable file, reformatting given an axis, QA sheet (ADR-0009).
  An independent review found 11 problems (3 blocking: face volumes kept with one or no known
  joint, recomputable patient refs, DICOM photographs exported); all fixed and tested before
  the first commit. Decisions of 2026-11-01 (ADR-0010) applied: DVC replaced by content
  hashes with four conditions (source archive, date and importer commit in the data card;
  reproducible re-import; salt in a key store apart from the data; dataset hash in every model
  card); IXI only as TMJ crops from a confirmed joint localization, blocked until one exists.
  A second independent review of these changes found 13 problems; all fixed and tested.
  Clarification 3 (decided 2026-11-03, applied 2026-11-05, ADR-0011): automatic 2D checks with
  plane-dependent width limits and the pixel rule; quarantine of a source version with
  identifying data; OCR with two passes, the joint box and keyed hashes; held-out centre or
  scanner and ±5 % proportions; a cloud folder whose only writer is the exporter with its own
  PHI and face checks; the joint localizer baseline (template registration, automatic QA, crop
  path; thresholds pending, no whole-head template available here; the SynthRAD2025 CT path
  not built). Decisions of 2026-11-05 (ADR-0012): the joint box centred on the temporal bone
  and "inside the volume" for 3D only; no defacing cut crosses a joint box; de-identification
  on our side allowed by the cohorts' consent. Decisions of 2026-11-06 (ADR-0013): no
  anatomical scale — an unpublished 2D dataset without a pixel size is not imported; a missing
  PixelSpacing is unknown, never 1.0; millimetres only from original MR images with consistent
  pixel tags (H5); the box centre at the level of the eminence apex. Decisions of 2026-11-08
  (ADR-0014): the pixel tags compared with tolerances (UIDs exactly; orientation 0.5°, pixel
  size 1 %, slice step 5 %); NIfTI converted from DICOM gives millimetres with its dcm2niix
  JSON or DICOM tags; the declared size of a 2D export counts only on a raster of the declared
  image matrix and only for the width check; angles on 2D exports assume square pixels (band
  7°) and 2D datasets enter no acceptance criterion; the module lives in the monorepo
  `dental_os` as `packages/dental-tmj-mri`. Decisions of the same evening (ADR-0015): the
  declared 2D size enters both gates (width, 0.7 mm) and never a mm output; sizes per axis are
  resampled to square pixels; a NIfTI keeps its millimetres only without undocumented signs of
  cropping or resampling (ReconMatrixPE or PixelSpacing with Rows/Columns, pixdim against the
  affine, qform against sform). Decisions of 22:05 (ADR-0016): a 2D export of known size is
  written on the 0.4 mm model grid; a published image off the declared matrix is kept without
  a size, and gets no angle unless its raster is proportional to the matrix; a NIfTI whose
  qform and sform have opposite handedness is not processed (H3). Decisions of 23:19
  (ADR-0017): a turn between qform and sform stops the series like a mirror, and only the
  DICOM orientation and position tags of the series lift either stop; a side from X only in a
  confirmed scanner space (whole-head crops otherwise carry no side); every series a read
  comes from must pass the anatomical check (fossa roof ≥ 3 mm above the condylar centre,
  eminence apex ≥ 3 mm in front of the roof) or it is not processed — stage (а) must give these
  three landmarks per series; the 0.7 mm rule applies to any declared size on any raster, and
  sizes per axis without the matrix give no angles. Decisions of 2026-11-09 (ADR-0018): one
  DICOM slice of a stopped series with its pixels is a technical proof too (not the central
  one, exactly one pair at r ≥ 0.999 among all slices and 8 in-plane orientations, agreeing with
  exactly one transform, passing the PHI audit; the proven transform is used, the qform
  included); a series without the apex may pass the anatomical check by the cross-series check;
  every report states that the side is determined from the image headers. Decisions of
  2026-11-10 (ADR-0019): every series is compared with every other series of its frame of
  reference; a pair that does not match (margin 0.10 of the gain over independence, overlap
  5 000 voxels: provisional, rules 0.6.0) stops the whole group, and only a slice with its pixels
  releases a series; a series without a partner keeps its joint out of acceptance tests; a
  slice also proves a file whose header raises no stop, and one that contradicts it stops it. Enhanced MR per-frame splitting: when a cohort needs it. Gate open until a
  labelled cohort arrives (`docs/gates/stage-1.md`). **2026-11-18:** the steps of that day's
  independent audit (`docs/gates/audit-2026-11-18.md`): the PHI audit walks nested sequences
  and screens every attribute of PS3.15 Table E.1-1; tests for the safeguards no test held; the
  mutation set in the repository (`tests/mutation/`); the review of ADR-0012 … ADR-0019 and its
  fixes (`docs/gates/review-2026-11-18.md`). Steps 2–5 of the audit wait for the clinician's
  decisions Л-1 … Л-4. **2026-11-25** (the review's second pass, what needed no decision): a series
  with a pixel size of zero, below zero or not a number is excluded by name, not the end of the
  import; a count of pixels in the tags is a whole number or a mismatch; a declared 2D size that
  leaves no pixel on the model grid excludes the image; a size within 1 % of 0.4 mm is on the grid,
  as assumption 35 says. Later that day: a file of an imported dataset that cannot be read is a
  changed file, named, and `dataset verify` / `export` refuse it without a traceback (P3-04); one
  lock (`requirements-lock.txt` exported from `uv.lock`) and dcm2niix pinned (P3-02). Third pass
  (section 10 of the audit, items 5, 9 and 15, and the review's A-11): a SpacingBetweenSlices of
  zero or below, or one file's tag that differs, is a mismatch of the scale (PS3.3: "shall not be
  negative"); the second review of 2026-11-01 as a table «problem → fix → test» in
  `docs/gates/stage-1.md`; breaks and tests for the safeguards no break had touched.
- **Gate:** ≥ 1 labelled TMJ cohort imported; 100 % of its series classified; zero PHI leaks.
- **Measured on the first cohort** (audit of 2026-11-18, P1-07 and P3-10): the classification of
  its series against the cohort's own metadata (`classification_check`; where it is not 100 %, the
  list of differences), since the classifier has met only synthetic series written with its own
  vocabularies and the real Siemens and Philips headers of pydicom and nibabel; and the share of
  items OCR excludes, checked against the slices themselves (on noise-only synthetic series it
  found text in 3 of 4).
- **Risks:** a DUA forbids cloud processing (then ask explicitly or do not use the set,
  question 3); data come without descriptions or acquisition times (basic de-identification
  profile) → mouth state only from acquisition order, low confidence; label definitions differ
  between cohorts → map to the narrowest certain field (ADR-0002); burned-in text in images
  (OCR screen only).
- **Effort:** 1 session per dataset after its arrival; CPU.

### Stage (а) — disc position and reduction

- **Goal:** for each joint: `disc_closed` (category, summary, Tasaki position, PB angle per
  method, IZ position), `disc_open` (reduction, adequacy), translation in mm, disc morphology,
  evidence slices.
- **Approach:** ROI detection of the condyle → disc localisation with foundation-model
  features and prototypes as in TISC (first candidate, answers "Стійкість до апаратів") and
  segmentation of condyle, eminence/fossa and disc masks (nnU-Net v2 2D/2.5D as baseline) →
  landmarks derived from masks (condylar centre and apex, PB–bilaminar junction, IZ, eminence
  apex) → measurements → rules. Ensemble of ≥ 3 models; disagreement → indeterminate.
- **Deliverables:** trained ensemble with model cards (dataset hashes via
  `integrity.dataset_reference` and `model_card.schema.json`, licences, git SHA, seeds);
  slice choice (central slice at the largest mediolateral condylar diameter + lateral and
  medial thirds, §4.1); landmarks for the decided 12:00 methods (superior condylar contour for
  the circle fit; fossa-roof 12:00 point and lowest posterior point of the eminence base for
  the secondary method; PB / bilaminar junction); rigid registration of closed and open series
  on the temporal bone for the translation chord and the disc shift (`translation_min_mm`,
  `disc_motion_min_mm`); a continuous IZ measure in mm next to the IZ category (§4.2 asks for
  continuous values; its definition is proposed to the clinician at this stage); evidence
  slices with overlays; the image-based quality checks listed under "Quality control"; for
  every series a read comes from, the fossa roof, the condylar centre and the eminence apex in
  scanner coordinates (`assemble.SeriesLandmarks`) and the series of every read, including the
  coronal series of the mediolateral component — the assembler processes no series without
  them (anatomical check, ADR-0017, assumption 38); the cross-series check of every ordered
  pair of series of each frame of reference of a study, both joints included
  (`ingest.orientation.cross_series_similarity` → `assemble.SeriesPairCheck`, ADR-0019), on the
  temporal bone above the condyle for pairs in different mouth states — so a segmentation of
  the temporal bone (fossa, eminence) — with the overlap and the landmark it must hold; the
  calibration of its provisional margin and overlap on series that passed every check
  (`calibrate_margin`, `calibrate_overlap`), proposed to the clinician; external-set report
  (see "Validation").
- **Data:** TISC, Yu 2024, Lee 2022, Validation Project, Ito 2022, Liu 2025 (train); Dong 2021
  surgical reference and another centre's data (external test).
- **Gate (answers, question 2):** on an external set κ ≥ 0.78 (DDwR) and ≥ 0.94 (DDwoR) against
  that set's expert labels, sensitivity ≥ 0.70 and specificity ≥ 0.95 per diagnosis; until then
  outputs stay "research". **Safety gate** (decisions 2026-11-05, item 4, and 2026-11-06,
  item 3; H1 and H8 of the risk analysis, both S4): per patient, on an external test with a
  consensus or surgical reference, the patients with a DDwoR reference given `ddwor = false`
  must have a point estimate ≤ 2 % and an upper bound ≤ 5 % — at least 59 such patients without
  a miss, 93 with one, 124 with two (one-sided 95 % exact bound, assumption 30). An undetermined
  output (`null`) is not a miss, on the condition that the planner treats null as "not
  cleared" (gate of the integration). The check is built: a model card with a disc output is
  refused without a passing metric whose denominator is every such patient of the external
  test it names (`integrity.verify_model_card`, `validation.py`). No acceptance criterion of
  this stage (κ, sensitivity, specificity, the safety gate) counts 2D exports: their angles
  assume square pixels (decision 2026-11-08, item 2; data card `acceptance`, enforced in the
  safety gate). Data: Dong 2021 (surgical
  reference) and the Validation Project (calibrated readers) are the candidates for that test.
- **Risks:** few labelled open-mouth pairs; label definitions differ between cohorts; the κ
  ceiling (below); vendor shift (see "Robustness").
- **Effort:** 3–5 sessions after data arrival; GPU ≈ 3 models × 4–8 h (A100) per training
  round, ≈ $20–45 at the pod price used for dental-ct ($1.79/h).

### Stage (б) — effusion and marrow

- **Goal:** effusion (RDC/TMD and Larheim scales, binary, area/volume), marrow categories.
- **Deliverables:** effusion segmentation and grade per scale with evidence slices; marrow
  category as a description only (no diagnosis, answers question 5).
- **Needs** (decision 2026-10-31, item 3): any fluid-sensitive closed-mouth series for
  effusion (T2, T2 FS, STIR, PD FS; Larheim grades on T2 / T2 FS only); marrow edema on T2 FS,
  STIR or PD FS, sclerosis on PD/T1 without FS + T2; otherwise not_assessable. Routing to a
  radiologist for marked/extensive effusion with marrow change and for edema + sclerosis.
- **Gate:** κ ≥ 0.64 for effusion on an external set; marrow description only.
- **Candidate:** retrodiscal tissue signal (§4.10), not before this stage (decision
  2026-10-31, item 7).
- **Risks:** Larheim grades are defined by reference images in the full text (names as
  decided, not in the abstract); few closed-mouth T2 FS series in the cohorts; no Larheim
  reference for STIR / PD FS; no κ target for marrow.
- **Effort:** 2–3 sessions; GPU ≈ 10–20 h.

### Stage (в) — bone on MRI (screening)

- **Goal:** flattening, local and generalized sclerosis, erosion, osteophyte, pseudocyst →
  normal / indeterminate / DJD and grade; always "MRI screening, CBCT needed".
- **Deliverables:** osseous findings per joint with evidence slices; `djd_category`,
  `djd_grade`; MR→CT pre-training on SynthRAD2025 centres A and C.
- **Gate:** specificity ≥ 0.95 against CT (Validation Project), answers question 5.
- **Risks:** only 59 % of CT-detected OA is seen on MRI (Ahmad 2009, as quoted in the answers)
  → low sensitivity is expected and stated; synthetic CT may invent bone detail (used for
  pre-training only, never as evidence).
- **Effort:** 3–4 sessions; GPU ≈ 10–20 h.

### Stage (в′) — TMJ on CBCT (dental-ct extension)

- **Goal:** check that both condyles are in the CBCT field of view (`tmj_cbct = not_in_fov`
  otherwise), condyle segmentation and the same DC/TMD bone criteria.
- **Data:** Cevidanes TMJ OA CBCT (public), SegRap2023 CT TMJ masks (licence not found),
  TotalSegmentator mandible.
- **Gate:** no target was given in the answers — to be proposed when the data are known.
- **Risks:** FOV of the clinician's CBCT unknown (assumption 9); licence gaps (SegRap2023).
- **Effort:** 3–4 sessions.

### Stage R — report, viewer, flags (prompt stages 4–5)

- **Goal:** human-readable report (UA/EN) with key slices and overlays; a light viewer where
  the clinician accepts or rejects each item; planner flags.
- **Deliverables:** report generator (DC/TMD term in English + Ukrainian equivalent, glossary
  approved by the clinician); overlays drawn on the original voxel grid; viewer page (ADR-0007);
  local audit log; `tmj_flags.json` (schema and generator done; QA-layer hookup is v2).
- **Gate:** every reported category traceable to its measurements and rule; each finding can be
  confirmed or rejected from its evidence in about 10 seconds (answers, question 2).
- **Risks:** automation bias (risk R8); terminology errors in translation; overlay misaligned
  with the slice.
- **Effort:** 2–3 sessions; CPU.
- **Status 2026-11-11:** part 1 done (ADR-0020) — `tmjmri report`: the text and HTML report in
  Ukrainian and English from the findings, evidence first, every item with its rules, the full
  rule trace; the glossary with the source of each Ukrainian term (draft); a code without a
  word stops the report; a draft until the review is done and every side confirmed (assumption
  39); synthetic findings labelled (findings 0.8.0). **2026-11-12** (ADR-0021): the glossary
  approved by the clinician («заднє потовщення» for the posterior band) and the draft rule
  confirmed; every category names its rule — criterion traces for the condylar translation,
  the position in the fossa and the DJD grade, the routing decision traced (findings 0.9.0).
  **2026-11-12, part 2** (ADR-0022): the review page (`tmjmri review-page`) — accept or reject
  each item from its evidence, the side of each joint first, a comment for every rejection, no
  control for several items at once, one self-contained file with no network; the saved
  decisions applied by `tmjmri review-apply` (findings 0.10.0, flags 0.5.0) and written to a
  hash-chained local audit log (`tmjmri review-verify`); a side found wrong rejects the analysis
  (assumption 41); a rejected item nulls the flags it feeds (assumption 42); the new words
  proposed (glossary 0.2.0). **2026-11-13, part 3** (ADR-0023): key images (`tmjmri
  key-images`) — each key slice on its own voxel grid, enlarged without resampling, sagittal
  slices with the face to the left; the overlay contract in patient millimetres (findings
  0.11.0), mapped through the slice's geometry, an element off its slice never drawn and an
  image that would leave one out not made; the joint's side on every image, checked against the
  side of the slice's series (exit 2); images named by the SHA-256 of their pixels and checked
  by the report and the review page, which show each in its item's row with its legend; the new
  words proposed (glossary 0.3.0). The same day (ADR-0024): the frames of enhanced (multi-frame)
  MR images as slices, each with the geometry of its own functional groups, and the slice's own
  laterality tag in the side check. Left for the gate: the landmarks and masks of stage (а) in
  the overlay and, with them, the 10-second confirmation; the clinician's word on the new terms
  and the display defaults. **2026-11-18:** the gate record `docs/gates/stage-R.md`; the
  independent review of ADR-0020 … ADR-0024 and its fixes (`docs/gates/review-2026-11-18.md`):
  findings 0.12.0 (`red_flags_assessed` false only, `acquired_at` null only); the report and the
  review page show a review only when its audit log ends with it; key images only from MR images
  that declare no burned-in text, and the pages embed the checked pixels encoded again. Questions
  3, 6, 7, 8 and 13 of the review wait for the clinician. **2026-11-25** (the review's second pass): tests read the
  letters at the edges back from the pixels, measure the 10 mm bar, check the window and the caption
  and the order of the two pixel sizes; a key image is refused when a label would cover an
  element, when the inventory finds the series repeating its positions, for a palette or colour
  slice or one whose values are not numbers; the plane tolerance is half the gap to the slice's
  nearer neighbour; the notice on the display convention stands above the images; review-verify
  refuses a stored report text that is not the findings'; an application interrupted between the
  audit log and its files completes when the same command runs again; a missing library is exit 3.
  Later that day (the audit's findings outside its steps that need no decision,
  `docs/gates/audit-2026-11-18.md`): a measurement that is not a finite number (a float32 NaN, an
  infinity, a boolean) is a measurement not made, before every criterion and in the findings
  (P3-05); the comment screen reads full-width digits as digits, dates with spaces or with the
  month in words, a number after a word for a card, a year with a word for birth (P3-07, C-23); the
  version is 0.24.1, its minor number the newest ADR (P3-09).

### Stage V — external and silent validation (prompt stage 6)

- **Goal:** performance per diagnosis on external sets, per vendor + field, with 95 % bootstrap
  intervals by patient; then a silent phase on the clinician's own studies.
- **Deliverables:** validation report (see "Validation: metrics and reporting"); error
  analysis (folded or deformed disc, marked OA, artefacts, atypical protocols); calibration
  (ECE, reliability diagrams); rejection share; subgroup results.
- **Silent phase (proposal, needs the clinician's agreement):** the clinician records his own
  reading first, then opens the module output; agreement is logged per item. This uses the
  reading he does anyway, but the recording step is new.
- **Gate:** the predefined criteria above; outputs that fail stay "research".
- **Risks:** small external sets → wide intervals (sample sizes below); label-reliability
  ceiling; spectrum bias of surgical cohorts.
- **Effort:** 1–2 sessions per output; inference only.

### Stage P — supervised personal use, monitoring, change control (prompt stage 7)

- **Goal:** use as decision support by the clinician who reads the MRI himself.
- **Deliverables:** monitoring per study (vendor / field / protocol from the inventory as drift
  signals; share of not_assessable, indeterminate and needs_review; items rejected by the
  clinician); change control: no automatic retraining — corrections become new label versions
  only through a controlled update (prompt §7.9); re-validation after every model or rules
  version; release notes.
- **Gate:** the clinician's decision; the check of assumption 11 before any wider use.
- **Risks:** drift to unseen scanners; silent performance drop (alert thresholds are [PARAM]).
- **Effort:** ongoing.

## Quality control: done in stage 0 and still missing

Done: completeness per joint (closed/open pair, T2/T2 FS, coronal), geometry gates (pixel
> 0.7 mm, slice > 3.5 mm, < 3 slices), plane and obliquity, side resolution with conflicts
blocking the report, field strength flag (`field_strength_unvalidated` for 0.55 T and 7 T),
study status diagnostic / limited / nondiagnostic.

Still missing (need image analysis or thresholds measured on the datasets of question 1):

| Check (prompt §6, answers) | Planned | Until then |
|---|---|---|
| Motion artefacts, low SNR → `needs_review` | Stage (а); thresholds from the datasets (answers) | Not checked; stated as a limitation |
| Metal artefacts (braces) | Stage (а) image check | Not checked |
| Eminence apex outside the FOV → translation not assessed | Stage (а) (needs the landmark) | Not checked |
| ≥ 3 slices through the condyle | Stage (а) (condyle detection) | ≥ 3 slices per series, counted per joint in a bilateral series |
| Slices perpendicular to the condylar long axis | Stage (а) | Obliquity 5–35° from the cardinal plane |
| Fat suppression from subcutaneous fat signal | Stage (а) | Tags and descriptions |
| Content-based sequence classifier | Stage (а) | Tags and descriptions; conflict → excluded |
| Mouth state from condylar translation | Stage (а) | Descriptions; acquisition-order fallback (low confidence) |
| Plane from description tokens when orientation is missing | Stage 1 if a dataset lacks orientation | Series without orientation are not used for plane-dependent outputs |
| Defacing | Stage 1 — built (ADR-0009): cut plane from the joints of the same study, exclusion when the face cannot be placed | `tmjmri convert` (stage 0) is for local use only; anything that leaves the machine goes through `tmjmri dataset import` |

## Section 4 scope of v1 (decision 2026-10-31, item 7)

No red-flag screening: every report carries the fixed out-of-scope block, and in-scope findings
that need a consultation are routed to a radiologist (stages б and в). No Wilkes estimate in
v1 (possibly v2, "imaging component only"). Retrodiscal tissue not before stage (б). Lateral
pterygoid not planned.

## Tools for partner centres (not a data source in v1)

Protocol-audit mode in the browser de-identifier (answers, question 1): reuse the ingest rules
to tell a centre whether its TMJ protocol has closed/open pairs, T2 FS, coronal series and
adequate thickness and pixel size. Not started; after stage 1.

## Architecture choices (proposal, decided at the stage-(а) gate)

| Question | Proposal | Alternatives and why not first |
|---|---|---|
| 2D / 2.5D / 3D | 2D or 2.5D (3 adjacent slices) for 2–3 mm 2D series; 3D for isotropic SPACE/CUBE/VISTA | Pure 3D on anisotropic 3 mm data wastes capacity |
| Segmentation | nnU-Net v2 (as in dental-ct) | MONAI SegResNet/SwinUNETR as ensemble members; MedSAM-type only for label editing |
| Disc localisation | foundation-model features + prototypes (TISC idea) | from-scratch U-Net is more vendor-sensitive |
| Landmarks | from masks (geometric) | heatmap regression needs landmark labels that no dataset has |
| Uncertainty | ensemble disagreement + calibration (ECE) | MC dropout as a cheap addition |
| Intensity | N4 + one standardisation for all sets (z-score in a joint mask or Nyúl) | — |
| Grid | 0.4 × 0.4 × 2.0 mm for 2D series (2D exports of known size are put on the 0.4 mm grid at import: decision 2026-11-08, 22:05, item 1); 0.5 mm isotropic for 3D; left joints mirrored to the right canon; slices ordered lateral → medial; crop to a standard window around the condyle after detection | — |

Report, viewer, interoperability and deployment: ADR-0007.

## Robustness across scanners (answers, "Стійкість до апаратів")

- Training augmentations: gamma, multiplicative bias field, Rician noise, blur, resolution
  degradation, PD ↔ T2 contrast shift, ghosting.
- Self-supervised pre-training on IXI (three scanners, two field strengths) and on the
  SynthRAD2025 centres the licence allows (A, C; not D).
- Metrics reported per vendor + field strength.
- Test-time augmentation used to set the indeterminate thresholds.

## Validation: metrics and reporting

- Segmentation: Dice, HD95, ASSD per class. Reference points: disc ≈ 0.70–0.77, condyle
  ≈ 0.90 (prompt §9); Liu 2025 reports 0.77 / 0.85 / 0.66 for disc / condyle / fossa
  (answers); goal: not worse than inter-reader agreement where a cohort reports it.
- Landmarks: error in mm, target ≤ [PARAM] (prompt proposal 1–1.5 mm); angles in °, target
  ≤ [PARAM].
- Classification: sensitivity, specificity, PPV, NPV, AUC with 95 % intervals (bootstrap by
  patient); κ model vs dataset labels next to the dataset's own inter-reader κ; confusion
  matrix with a separate indeterminate / refusal column; ECE; refusal share; subgroups
  (vendor, field, sex and age where given, displacement type, OA grade, artefacts).
- Reporting guidelines (checked in PubMed on 2026-10-30):
  - STARD-AI — Sounderajah et al., Nat Med 2025;31:3283–3289, doi:10.1038/s41591-025-03953-8 —
    for diagnostic accuracy on external sets;
  - CLAIM 2024 Update — Tejani et al., Radiol Artif Intell 2024;6:e240300,
    doi:10.1148/ryai.240300 — for the imaging-AI method;
  - TRIPOD+AI — Collins et al., BMJ 2024;385:e078378, doi:10.1136/bmj-2023-078378 — where a
    model outputs a probability used as a prediction;
  - DECIDE-AI — Vasey et al., Nat Med 2022;28:924–933, doi:10.1038/s41591-022-01772-9 — for the
    silent and supervised-use phases;
  - QUADAS-AI — for appraising the source cohorts; announced in Nat Med 2021;27:1663–1665
    (doi:10.1038/s41591-021-01517-0), protocol in JMIR Res Protoc 2024;13:e58202
    (doi:10.2196/58202); the final tool **потребує перевірки** (not found on 2026-10-30).
- No accuracy claim without external-test data.
- Acceptance tests count only joints with `acceptance_eligible` (`validation.eligible_for_acceptance`):
  not a joint whose reads come from a series without a cross-series partner (decision
  2026-11-10, item 1), nor a 2D export (decision 2026-11-08, item 2).
- Side (H3, residual risk of a mirror the same for the whole study, decision 2026-11-09): where
  a cohort has independent side data (side of surgery or of symptoms), the agreement of the
  side-specific outputs with them is compared with the agreement after swapping the sides; a
  study-wide mirror shows as systematically worse agreement. Reported per cohort; no threshold
  is set yet.

## Validation: sample sizes

Exact (Clopper–Pearson) 95 % intervals, 80 % power, joint level, computed for this plan. With an
exact interval the power does not rise steadily with the number of joints: after the first number
that reaches 80 % it falls below 80 % again for some larger numbers, and stays at 80 % or more only
from the second number (audit of 2026-11-18, P3-11; both recomputed by
`tests/test_plan_numbers.py`). A test set of exactly the first number has 80 % power; one a few
joints larger may not.

| Goal | True value assumed | Joints needed: first number with 80 % power | 80 % power for every larger number |
|---|---|---|---|
| specificity lower bound ≥ 0.95 | 0.98 | 312 negative joints | 338 |
| specificity lower bound ≥ 0.95 | 0.99 | 142 negative joints | 173 |
| sensitivity lower bound ≥ 0.70 | 0.80 | 155 positive joints | 167 |
| sensitivity lower bound ≥ 0.70 | 0.85 | 61 positive joints | 70 |
| sensitivity estimate ±0.07 | 0.70 | 165 positive joints | |
| specificity estimate ±0.03 | 0.95 | 203 negative joints | |

κ precision (simulation, binary, prevalence 0.3–0.5): at κ = 0.78 the 95 % half-width is
≈ ±0.13 with 100 joints and ≈ ±0.09 with 200; at κ = 0.94, ≈ ±0.07 with 100 and ≈ ±0.05 with
200. **Consequence:** "κ ≥ 0.94" can be checked as a point estimate with its interval; showing a
*lower bound* ≥ 0.94 is not feasible with realistic numbers. Also, a model's κ against a
dataset's labels cannot exceed the reliability of those labels, so each cohort's own
inter-reader κ is requested (`docs/data-requests.md`).

Two joints per patient are correlated: multiply by the design effect 1 + ρ (ρ = intra-patient
correlation, unknown — [PARAM] for planning; e.g. ρ = 0.5 → × 1.5). Splits and bootstrap
intervals are always by patient.

## Research use now; what certification would add

Assumption 11: personal, non-commercial use; not placed on the market; no certification is
planned. The table answers prompt §10 ("what is done at MVP, what for certification").

| Area | Done now (research use only) | Needed only before wider use or market placement |
|---|---|---|
| Intended use, labelling | README and every report: research use only + disclaimer | Qualification and classification (MDCG 2019-11; MDR rule 11), with a regulatory consultant |
| Design documentation | ADRs, clinical definitions, schemas, plan, gate records | Design history file in an ISO 13485 quality system |
| Risk management | Draft analysis in ISO 14971 structure (`risk-analysis.md`) | Full risk-management file (ISO 14971, ISO/TR 24971; AAMI/BSI 34971 for ML) |
| Software life cycle | Tests, lock file, versioned rules, traceability rule → source | IEC 62304 software safety class determined and justified; IEC 82304-1 |
| Usability | Evidence-first display (planned, stage R) | IEC 62366-1 formative and summative evaluation |
| Security and privacy | PHI audit, salted references, no identifiers in logs or tests | IEC 81001-5-1; DPIA if personal data are processed |
| Clinical evidence | Literature benchmarks; external-set validation | Clinical evaluation (MDCG 2020-1); prospective study |
| AI management | Model cards, data hashes, seeds | GMLP principles, ISO/IEC 42001, change-control plan (PCCP analogue); EU AI Act if provided in the EU |
| Ukraine | Not applicable (assumption 11) | Check the entry into force of CMU Resolution No. 759 of 10.06.2026 before widening use |

## Change from the plan of 2026-10-29

Radiopaedia's Terms of Use exclude its use as a machine-learning dataset and bulk download
(`docs/data-licenses.md`). It is therefore not a test or few-shot set; only a visual reference
for the clinician, unless written permission is obtained.
