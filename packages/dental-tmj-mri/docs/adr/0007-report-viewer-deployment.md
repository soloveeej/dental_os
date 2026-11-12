# ADR-0007: Report, viewer, interoperability and deployment

Status: **accepted** by the clinician on 2026-11-01 (`docs/inputs/decisions-2026-11-01.md`,
item 4; proposed 2026-10-30). Built: the JSON schemas, the planner-flag generator and, since
2026-11-11, the human-readable report in Ukrainian and English with its glossary (ADR-0020;
the glossary approved on 2026-11-12, ADR-0021), since 2026-11-12 the viewer as a review
page with the local audit log (ADR-0022) and, since 2026-11-13, the key images with their
overlay (ADR-0023); the landmarks and masks that fill the overlay come with stage (а).

## Context

Prompt §7.8–7.10 and §11 ask for: a JSON report and a human-readable UA/EN report with key
slices and overlays; DICOM SEG (masks) and DICOM SR (measurements, TID 1500); optionally HL7
FHIR DiagnosticReport and the IHE AI Results profile; an OHIF (Cornerstone3D) viewer with mask
and point editing, accept/reject per item, comments and an audit log; Docker on-premises in a
clinic, no data to third-party services, drift monitoring and periodic re-validation; FastAPI
and PostgreSQL in the default stack.

The answers of 2026-10-29 (questions 3–4) change the setting: one clinician, personal
non-commercial use; no on-premises infrastructure; inference in the cloud on de-identified
studies (key stays in the clinic, defacing for head MRI) or in the browser; no PACS or other
receiving system is named; corrections are not a source of training data without a controlled
process (prompt §7.9).

## Decision

| Topic | v1 | Alternative from the prompt | Reason |
|---|---|---|---|
| Machine-readable report | `tmj_findings.json` (schema done) with measurements, rule trace, confidence, limitations | DICOM SR TID 1500 in v1 | No system consumes SR; all values are already in the JSON, so SR can be generated later without a schema change |
| Human-readable report | HTML/PDF in Ukrainian and English, DC/TMD term + Ukrainian equivalent (`clinical-definitions.md`, Terminology), key slices as PNG with overlays | — | As asked |
| Masks | NIfTI masks kept next to the study | DICOM SEG in v1 | Same as SR; SEG can be produced from the NIfTI masks when a viewer or PACS needs it |
| FHIR, IHE AI Results | Not in v1 | FHIR DiagnosticReport | No receiving system |
| Viewer | Light browser page (like the CBCT de-identifier): slice with overlay, angle per method, IZ position, accept/reject and comment per item, local audit log | OHIF + Cornerstone3D | OHIF needs a DICOMweb server and its own deployment; for one clinician confirming evidence in about 10 seconds a single page is enough. Mask editing is not needed in v1 because corrections do not feed training |
| Deployment | Pinned Docker image for training and inference on RunPod; inference input = de-identified NIfTI + JSON tech tags only; in-browser inference later if model size allows (потребує перевірки) | Docker on-premises | Answers: no on-premises |
| Storage | Files (JSON, NIfTI, logs) with hashes; no database | FastAPI + PostgreSQL | One user, no concurrent access |
| Monitoring | Per-study statistics written to a local log (plan, stage P) | Central monitoring service | One user |

## Consequences

- The JSON findings remain the single source of truth; every other export is derived from it.
- If the circle of users widens or a PACS integration appears, revisit SEG/SR/FHIR, OHIF and a
  server with a database (then also the regulatory check of assumption 11).
