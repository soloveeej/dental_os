# Data sources and licences

Checked on 2026-10-30 from the official pages (quotes kept short; URLs given). The project
is personal, non-commercial research; training runs on rented cloud GPUs (RunPod). A dataset
whose terms forbid cloud processing is used only after explicit permission, or not at all
(answers 2026-10-29, question 3). Nothing here is legal advice.

Legend: **NC** = non-commercial only; **DUA** = data-use agreement / request to authors.

## Open datasets

| Dataset | What it gives us | Licence and terms (verified) | Use in this project |
|---|---|---|---|
| **IXI** — brain-development.org/ixi-dataset | ~600 healthy subjects; T1, T2, PD, MRA, DWI; NIfTI. Hammersmith Philips 3 T, Guy's Philips 1.5 T, IOP GE 1.5 T | "This data is made available under the Creative Commons CC BY-SA 3.0 license." Acknowledge the source. | Self-supervised pre-training, PD contrast, condyle/fossa localisation where the FOV reaches the TMJ. Share-alike applies to redistributed derivatives. Whole-head volumes with faces: no exemption for public data; imported only as TMJ crops from a joint localization confirmed on the QA sheet (decision 2026-11-01, ADR-0010); manifest `ixi` (`face_policy: crop_to_joints`) refuses the import until such a localization exists. |
| **SynthRAD2025** — Zenodo 14918089 / 14918213, synthrad2025.grand-challenge.org/data, arXiv 2502.17609 | 890 MRI–CT pairs (340 head-and-neck), .mha, faces defaced | "Data from centers A, B, C, and E is provided under a CC-BY-NC 4.0 International license"; centre D only under a "Limited Use License Center D" valid for the challenge, data "must be deleted" when it ends | **NC.** Use centres A (Philips Ingenia, T1w TFE Dixon) and C (Siemens Avanto, T1w TSE) for head-and-neck MR→CT (stage в). **Exclude centre D** (Siemens Skyra/Prisma Vibe Dixon): our use is not the challenge. |
| **HaN-Seg** — Zenodo 7442914 | 42 patients, CT + T1 MR (GE Optima MR450w), NRRD; OAR masks on CT incl. mandible; no TMJ structure | CC BY-NC-ND 4.0; citing Podobnik et al., Med Phys 2023 is mandatory | **NC, no derivatives may be shared.** Optional CT/MR mandible pre-training; never redistribute adapted data or masks. |
| **SegRap2023** — segrap2023.grand-challenge.org | 200 nasopharyngeal-carcinoma patients, 400 CT (Siemens); OARs include "Temporomandibular joint left/right" and mandible | **Licence NOT FOUND.** "Participants should use the data only by themselves"; "Redistribution or transfer of data or data links are not allowed." After the challenge the training set "can be accessed without any requirement" | Candidate for the CBCT/CT TMJ module (в′). Read the end-user agreement before download. |
| **TotalSegmentator** — github.com/wasserth/TotalSegmentator, Zenodo 6802613 (CT v3.0.0), 11367004 (MRI v3.0.0) | Datasets: 1939 CT / 1296 MRI with masks; open model tasks include `craniofacial_structures` (mandible, …) and `head_muscles` (lateral pterygoid L/R, …) | Datasets CC BY 4.0; code and open tasks Apache-2.0; 15 tasks (e.g. `face`, `face_mr`) need a licence | Mandible localisation on CT/CBCT (в′); `head_muscles` is a candidate for §4.12 (lateral pterygoid) — CT model, MRI use unverified. No TMJ/condyle label exists. |
| **TMJ OA CBCT, Cevidanes group** — Deep Blue Data, DOI 10.7302/xc32-4d53 | 148 CBCT condyle scans (74 subjects, baseline + follow-up), 3D Accuitomo 170, 0.08 mm voxels, NRRD / NIfTI | Public download. The English page shows a CC BY 4.0 licence URL, but the DataCite rights field is empty — **verify by hand before use** | Bone module on CBCT (в′): condylar osteoarthritis morphology. |
| **Radiopaedia** — radiopaedia.org/terms, images.radiopaedia.org/licence | Single TMJ cases with descriptions; served as web-optimised images, not DICOM | Modified CC BY-NC-SA 3.0. Terms of Use: "not designed or intended to be used as an imaging data-set for Machine Learning/Artificial Intelligence research, nor is it available for bulk download using an automated script"; reuse of others' images needs "prior written permission from the contributing user" | **Not a dataset for this project.** Allowed: the clinician views cases as visual references. Using cases as a test or few-shot set needs written permission from Radiopaedia/contributors. This changes the plan of 2026-10-29 (see `docs/plan.md`). |

## Cohorts available on request (DUA)

Requests are written in the «наукова робота» project (answers, question 1); the technical
content of each request is in `docs/data-requests.md`.

| Cohort | Content (verified from the paper) | Availability statement (verified) |
|---|---|---|
| **TISC** — Ju D, Kim C, Jung S et al., arXiv 2606.21177 (2026) | 2,488 PD volumes, 1,300 patients, disc masks on 4,601 slices, MedDINOv3 features + mouth-opening-limitation flag | No code/data statement found ("evaluated on a private dataset"). |
| **Yu et al. 2024**, Front Physiol 15:1445258 | 618 patients, 840 PD images, 2 hospitals; 4 classes (normal/ADD × closed/open) | "The raw data supporting the conclusions of this article will be made available by the authors, without undue reservation." |
| **Lee et al. 2022**, Sci Rep 12:11352 | 1,260 TMD patients (2,520 joints), PD | "available from the corresponding author on reasonable request"; requests "discussed by the KHU-IRB before disclosure". |
| **Dong et al. 2021** (Shanghai Ninth People's Hospital), QIMS 11:1343 | 9 sequences compared in 20 volunteers; 1,479 ADDwR/ADDwoR patients compared with arthroscopy or open surgery | No data-availability statement found. |
| **RDC/TMD Validation Project** (Univ. of Minnesota; Schiffman, Ohrbach, Ahmad) | 724 participants; MRI 1.5 T (Siemens, GE), CT, panoramic; calibrated radiologists (Ahmad et al. 2009) | Terms unknown — ask the PI. |
| **Ito et al. 2022**, Sci Rep 12:221 | 217 PD sagittal images, 10 patients + 10 controls, disc masks | No data-availability statement found. |
| **Liu et al. 2025**, Kouqiang Yixue (Stomatology) 45:445–452 | 104 subjects, masks of disc, condyle, fossa; nnU-Net Dice 0.77 / 0.85 / 0.66 | Not checked (PDF unreadable). |
| **Xu L et al. 2026**, J Clin Med 15:6225 (MRI DJD) | 104 patients / 208 joints, MRI + CBCT within one month, CBCT reference | "the authors cannot publicly release patients' MRI images or related medical data"; code on request → **data request unlikely to succeed**. |

## Rules for every dataset

- Record the exact version, download date, checksum and licence text in the data card of the
  imported set (stage 1: `tmjmri dataset import --archive <file> --received <date>` writes the
  archive's size and SHA-256 — its file name stays local — the date, how many source files were
  found in it and the importer commit; ADR-0009, ADR-0010). Where the publisher gives checksums,
  put them in the manifest (`source.archives`): a received file that matches none keeps the gate
  unmet.
- No redistribution; no attempt at re-identification; attribution as each licence requires.
- NC datasets (SynthRAD2025, HaN-Seg, Radiopaedia, DUA cohorts) bind every derivative model to
  non-commercial use. Keep a per-model list of the data it was trained on (model card).
- Before any cloud upload (answers, question 4): only the shareable folder of
  `tmjmri dataset import` leaves the machine — NIfTI + JSON tech tags, private tags never
  copied, localizers and non-MR objects excluded, volumes showing the face defaced or excluded,
  NIfTI header text blank — and its output scan must report zero PHI (data card `phi.leaks`).
  The DICOM audit of the source (`tmjmri phi-audit`) is reported in the data card as well; its
  findings concern the data owner's de-identification and are passed on to the owner
  (ADR-0009, decision 7a; until 2026-11-01 the source audit itself had to be zero).
