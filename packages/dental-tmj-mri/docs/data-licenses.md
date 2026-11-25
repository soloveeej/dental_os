# Data sources and licences

Checked on 2026-10-30 from the official pages (quotes kept short; URLs given). The project
is personal, non-commercial research; training runs on rented cloud GPUs (RunPod). A dataset
whose terms forbid cloud processing is used only after explicit permission, or not at all
(answers 2026-10-29, question 3). Nothing here is legal advice.

Legend: **NC** = non-commercial only; **DUA** = data-use agreement / request to authors.

## Open datasets

| Dataset | What it gives us | Licence and terms (verified) | Use in this project |
|---|---|---|---|
| **IXI** — brain-development.org/ixi-dataset | ~600 healthy subjects; T1, T2, PD, MRA, DWI; NIfTI. Hammersmith Philips 3 T, Guy's Philips 1.5 T, IOP GE 1.5 T | "This data is made available under the Creative Commons CC BY-SA 3.0 license." Acknowledge the source. | Self-supervised pre-training, PD contrast, condyle/fossa localisation where the FOV reaches the TMJ. Share-alike applies to redistributed derivatives. Whole-head volumes with faces: no exemption for public data; imported only as crops of the joint boxes from a joint localization with automatic QA (decisions 2026-11-01 and 2026-11-03, item 6; ADR-0010, ADR-0011); manifest `ixi` (`face_policy: crop_to_joints`) needs `--joint-template` and refuses the import while the QA thresholds are pending. |
| **SynthRAD2025** — Zenodo 14918089 / 14918213, synthrad2025.grand-challenge.org/data, arXiv 2502.17609 | 890 MRI–CT pairs (340 head-and-neck), .mha, faces defaced | "Data from centers A, B, C, and E is provided under a CC-BY-NC 4.0 International license"; centre D only under a "Limited Use License Center D" valid for the challenge, data "must be deleted" when it ends | **NC.** Use centres A (Philips Ingenia, T1w TFE Dixon) and C (Siemens Avanto, T1w TSE) for head-and-neck MR→CT (stage в). **Exclude centre D** (Siemens Skyra/Prisma Vibe Dixon): our use is not the challenge. |
| **HaN-Seg** — Zenodo 7442914 | 42 patients, CT + T1 MR (GE Optima MR450w), NRRD; OAR masks on CT incl. mandible; no TMJ structure | CC BY-NC-ND 4.0; citing Podobnik et al., Med Phys 2023 is mandatory | **NC, no derivatives may be shared.** Optional CT/MR mandible pre-training; never redistribute adapted data or masks. |
| **SegRap2023** — segrap2023.grand-challenge.org | 200 nasopharyngeal-carcinoma patients, 400 CT (Siemens); OARs include "Temporomandibular joint left/right" and mandible | **Licence NOT FOUND.** "Participants should use the data only by themselves"; "Redistribution or transfer of data or data links are not allowed." After the challenge the training set "can be accessed without any requirement" | Candidate for the CBCT/CT TMJ module (в′). Read the end-user agreement before download. |
| **TotalSegmentator** — github.com/wasserth/TotalSegmentator, Zenodo 6802613 (CT v3.0.0), 11367004 (MRI v3.0.0) | Datasets: 1939 CT / 1296 MRI with masks; open model tasks include `craniofacial_structures` (mandible, …) and `head_muscles` (lateral pterygoid L/R, …) | Datasets CC BY 4.0; code and open tasks Apache-2.0; 15 tasks (e.g. `face`, `face_mr`) need a licence | Mandible localisation on CT/CBCT (в′); `head_muscles` is a candidate for §4.12 (lateral pterygoid) — CT model, MRI use unverified. No TMJ/condyle label exists. |
| **TMJ OA CBCT, Cevidanes group** — Deep Blue Data, DOI 10.7302/xc32-4d53 | 148 CBCT condyle scans (74 subjects, baseline + follow-up), 3D Accuitomo 170, 0.08 mm voxels, NRRD / NIfTI | Public download. The English page shows a CC BY 4.0 licence URL, but the DataCite rights field is empty — **verify by hand before use** | Bone module on CBCT (в′): condylar osteoarthritis morphology. |
| **Radiopaedia** — radiopaedia.org/terms, images.radiopaedia.org/licence | Single TMJ cases with descriptions; served as web-optimised images, not DICOM | Modified CC BY-NC-SA 3.0. Terms of Use: "not designed or intended to be used as an imaging data-set for Machine Learning/Artificial Intelligence research, nor is it available for bulk download using an automated script"; reuse of others' images needs "prior written permission from the contributing user" | **Not a dataset for this project.** Allowed: the clinician views cases as visual references. Using cases as a test or few-shot set needs written permission from Radiopaedia/contributors. This changes the plan of 2026-10-29 (see `docs/plan.md`). |

## Cohorts available on request (DUA)

Requests are written in the «наукова робота» project (answers, question 1); the technical
content of each request is in `docs/data-requests.md`.

**Consent (reported by the clinician on 2026-11-05, `docs/inputs/decisions-2026-11-05.md`,
item 14):** «всі дали повну згоду на будь-яке використання» — all cohort authors gave full
consent to any use. When a cohort's data arrive, its manifest records that consent in the
`licence` block (name, date and where the consent record is kept, in `licence.quote`) and sets
`cloud_processing` from it. **De-identification on our side** (decision 2026-11-05, item 5;
ADR-0012): asked whether the consent "for any use" allows us to de-identify when identifiers
are found in the received DICOM, the clinician answered «так». The cohort manifest templates
therefore set `licence.recipient_deidentification: allowed`: when the headers of a delivery
hold identifiers, the import goes on and carries none of them into its output (only NIfTI +
technical tags; the data card notes `source_phi_removed_by_recipient_as_the_dua_allows`)
instead of quarantining the version. This does not cover the pixels — burned-in annotation or secondary
captures still make the OCR screen a gate condition, and an image with text in the joint box is
excluded — nor a dataset under another agreement, whose manifest keeps `unknown` (quarantine).
The PS3.15 options the owner retained (`source.retained_options`) are still recorded per
delivery. No data have been received yet.

| Cohort | Content (verified from the paper) | Availability statement (verified) |
|---|---|---|
| **TISC** — Ju D, Kim C, Jung S et al., arXiv 2606.21177 (2026) | 2,488 PD volumes, 1,300 patients, disc masks on 4,601 slices, MedDINOv3 features + mouth-opening-limitation flag | No code/data statement found ("evaluated on a private dataset"). |
| **Yu et al. 2024**, Front Physiol 15:1445258 (PMID 39735724, doi:10.3389/fphys.2024.1445258) | 618 patients, 840 PD images, 2 hospitals; 4 classes (normal/ADD × closed/open) | "The raw data supporting the conclusions of this article will be made available by the authors, without undue reservation." |
| **Lee et al. 2022**, Sci Rep 12:11352 (PMID 35790841, doi:10.1038/s41598-022-15231-5) | 1,260 TMD patients (2,520 joints), PD | "available from the corresponding author on reasonable request"; requests "discussed by the KHU-IRB before disclosure". |
| **Dong et al. 2021** (Shanghai Ninth People's Hospital), QIMS 11:1343 (PMID 33816173, doi:10.21037/qims-20-67) | 9 sequences compared in 20 volunteers; 1,479 ADDwR/ADDwoR patients compared with arthroscopy or open surgery | No data-availability statement found. |
| **RDC/TMD Validation Project** (Univ. of Minnesota; Schiffman, Ohrbach, Ahmad) | 724 participants; MRI 1.5 T (Siemens, GE), CT, panoramic; calibrated radiologists (Ahmad et al. 2009) | Terms unknown — ask the PI. |
| **Ito et al. 2022**, Sci Rep 12:221 (PMID 34997167, doi:10.1038/s41598-021-04354-w) | 217 PD sagittal images, 10 patients + 10 controls, disc masks | No data-availability statement found. |
| **Liu et al. 2025**, Kouqiang Yixue (Stomatology) 45:445–452 (doi:10.13591/j.cnki.kqyx.2025.06.009; no PubMed record) | 104 subjects, masks of disc, condyle, fossa; nnU-Net Dice 0.77 / 0.85 / 0.66 | Not checked (PDF unreadable). |
| **Xu L et al. 2026**, J Clin Med 15:6225 (MRI DJD; PMID 42652629, doi:10.3390/jcm15166225) | 104 patients / 208 joints, MRI + CBCT within one month, CBCT reference | "the authors cannot publicly release patients' MRI images or related medical data"; code on request → **data request unlikely to succeed**. |

**Checked again on 2026-11-25** (independent audit of 2026-11-18, section 10, item 2) in PubMed and
PubMed Central: the content column agrees with the full texts of Yu et al. 2024 (PMC11671476: 618
patients, 840 PD images, 700 from one hospital and 140 from the other, four classes), Lee et al.
2022 (PMC9256683: 1,260 patients, 2,520 joints; the network used the proton-density images), Ito
et al. 2022 (PMC8741780: 217 proton-density sagittal images, 106 from 10 patients and 111 from 10
controls; the disc masks were drawn on JPEG copies of the DICOM images) and Xu et al. 2026
(PMC13513506: 208 joints of 104 patients, CBCT the reference standard, patients without CBCT or MRI
"within the previous month" excluded), and with the abstract of Dong et al. 2021. The availability
statements were **not** checked again: the PMC text the tool returns has no back matter, and the
publishers' pages need web access this session was not given. TISC (arXiv) and Liu et al. 2025
were not checked. The terms of the open datasets above wait for the same web access (section 10,
item 1).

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
- The cloud folder is written only by `tmjmri dataset export` (decision 2026-11-03, item 10):
  `tmjmri dataset cloud-init <folder>` marks it; `tmjmri convert`, `tmjmri dataset import` and
  `tmjmri examples` refuse to write into it; the exporter verifies the dataset, then runs its own
  PHI audit of every file and its own face check of every image (from the recorded joint
  reference) and copies nothing if any check fails. It also refuses a dataset whose stage-1
  gate is unmet (only "no TMJ labels" is accepted) or whose pixels were not screened by OCR.
  QA sheets are not exported.
- Identifying data in the source (decision 2026-11-03, item 7; ADR-0011): in a DUA dataset any
  identifying finding of the DICOM audit of the source — leak level, and check level (IDs,
  dates, identifiers in descriptors) unless the manifest acknowledges that code by agreement
  (`source.acknowledged_findings`, e.g. a pseudonymous PatientID) or declares the retained
  option (`source.retained_options`) — quarantines the delivered version — no
  output, no training, a local record and a draft notice to the owner in
  `<out>/<id>.quarantine.private/`; it is lifted only by a clean version from the owner, or by
  our de-identification where the DUA allows it on the recipient's side. In a public dataset
  the affected elements are excluded and a draft notice to the platform is written to the
  local folder. Basis: keeping identifying data we should not have received is itself a
  breach of the agreement. (Until 2026-11-03 the source findings were recorded and the import
  went on; before 2026-11-01 the source audit had to be zero.) For the requested cohorts the
  consent allows our de-identification (decision 2026-11-05, item 5, above).
