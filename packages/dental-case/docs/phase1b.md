# Phase 1b — intake, orchestrator, roles, a page without network

Design and order of work (2026-11-25). Requirements: PLT-ING-01…04, PLT-RUN-01…04, PLT-SEC-01 (`requirements.csv`).
Gate (`gates/README.md`): the intake report loses no file (a test for every file type); the orchestrator is
idempotent (run twice → the same case); PLT-RUN-02…04 with deliberate breakages; a page shows what is there with
its statuses, without network. Phase 1b takes synthetic data and open datasets only (brief, rule 9).

## 1. Intake (`intake.py`) — PLT-ING-01, 03, 04 (and 02 as a rule)

- Input: an inbox folder of files as they came, and the intake request: the case pseudonym, `synthetic: true`
  (phase 1b refuses any other case: brief rule 9), the clinician's answers to earlier questions, the declarations.
- Every file gets its sha256, its size and a type **from its content** (bytes, headers), never from its name:
  DICOM (`DICM` at byte 128), NIfTI (header size 348, also gzip-compressed), STL (binary by its length, ASCII by
  `solid … facet`), PLY, OBJ, a module output JSON (the adapters' own recognisers), other JSON, JPEG, PNG, TIFF,
  PDF, ZIP; anything else is `unknown`.
- Every file gets one fate, and the report lists every file with it, so no file disappears silently:
  - a module output → a module result of its modality;
  - raw study data with exactly one possible role → that role; with several (a mesh may be an intraoral or a face
    scan; an image a photo, a cephalogram or a panoramic) → **a question** with the candidate roles, until the
    clinician's answer names one;
  - a second file with the same sha256 → `duplicate` of the first, not processed twice (PLT-ING-03);
  - an `unknown` type → **quarantine**: kept under `quarantine/`, never processed.
- Names: files enter the case under the intake's names; the original names stay only in a private mapping file
  (`intake_private_mapping.csv`, a name the repository guard keeps out of git; privacy rule 4). The report holds
  intake names, hashes, types and fates — no original name.
- Quality (PLT-ING-04): by the module's own rules when a module runs; for an attachment, «якість не перевірялась».
- De-identification (PLT-ING-02): only by the modules' own commands, never by the platform; in phase 1b only
  synthetic cases are taken, so there is nothing to de-identify and the report says so.

## 2. Roles (`roles.py`) — PLT-SEC-01

Roles in the data model and the API now, the patient's interface in phase 7: `clinician`, `assistant`, `patient`,
`admin`, `auditor`. A permission table names who may: answer an intake question, declare the clinical input
(the clinician, or the assistant with the clinician's confirmation, as `declared_by` already says), run the
orchestrator, view the case, view only the own files and the processing state (the patient, decision Р-2), read
the logs (the auditor); the admin manages the installation and makes no clinical decision. Every API call takes
an actor and is checked against the table; a refusal names the missing permission.

## 3. Orchestrator (`orchestrate.py`) — PLT-RUN-01…04

- Steps per study (de-identify where the module has a command, run the module, read its output), each with an
  explicit state: `pending`, `done`, `failed`, `skipped` (with its reason), `blocked` (with its reason). The state
  file holds, per step, the command, the input and output hashes and the state.
- Idempotent: a step whose command and input hashes are unchanged and whose outputs still have their hashes is not
  run again; the case is then built by `build.write`, which stores no new version for the same content.
- A failure of one modality does not stop the others; it is in the state file and the intake report.
- PLT-RUN-02: every dental-ct command is built by one function that always adds `--mode research`.
- PLT-RUN-03: a dental-ct study that is, or may be, the clinic's is blocked before any command
  (`clinic_study_without_protocol`, decision Г-5).
- PLT-RUN-04: dental-seg runs only with the clinician's declared dentition stage (`--dentition`); dental-ct's
  numbering step only with the declared age; without them the step is `blocked: awaiting_clinician`, and the case
  shows the output without numbers (П-6).
- Each rule gets a deliberate breakage that a test catches.

## 4. The page (`page.py`)

One self-contained HTML file from `case.json`: the studies, the module results with their review and validation,
every output with its reason or notices, the contradictions, the questions and the quarantine of the intake
report. Ukrainian and English words from the approved glossary only; no network: no external URL, script, style
or font (a test reads the file and finds none). The 3D viewer is phase 3.

## Order of work

1. Intake and its report, with a test for every file type. 2. Roles. 3. Orchestrator and its rules, with
breakages. 4. The page. 5. The gate: the requirements map, an independent review by a separate agent, the record.
