# Phase 1b — intake, declarations, orchestrator, roles, a page without network

Design and order of work (2026-11-25), updated with what was built and with the fixes of the independent review
(`gates/phase-1b.md`). Requirements: PLT-ING-01…04, PLT-RUN-01…04, PLT-SEC-01 (`requirements.csv`). Gate
(`gates/README.md`): the intake report loses no file (a test for every file type); the orchestrator is idempotent
(run twice → the same case); PLT-RUN-02…04 with deliberate breakages; a page shows what is there with its statuses,
without network. Phase 1b takes synthetic data and open datasets only (brief, rule 9); the intake takes synthetic
cases only.

## 1. Intake (`intake.py`) — PLT-ING-01, 03, 04 (and 02 as a rule)

- Input: an inbox folder of files as they came, and the intake request: the case pseudonym (8 capitals or digits
  with at least one capital, the rule of `dentalct.ids`; anything else is refused before a file is read),
  `synthetic: true` (phase 1b refuses any other case: brief rule 9) and the answers to earlier questions. The
  inbox and the case folder lie apart, neither inside the other. The clinician's declarations do not come with the
  intake: `declare.py` (section 2).
- Every file gets its sha256, its size and a type **from its content** (bytes, headers), never from its name:
  DICOM (`DICM` at byte 128), NIfTI (header size 348, also gzip-compressed), STL (binary by its length, ASCII by
  `solid … facet`), PLY, OBJ, a module's own input file (dental-ct's phantom record `ct_phantom.v1` and the
  anonymiser's sidecar `ct_volume.*`, dental-ceph's landmarks file `dentalceph-landmarks`; known before the
  module outputs, because dental-ct's records carry the same `ct_` prefix), a module output JSON (the adapters'
  own recognisers), other JSON, JPEG, PNG, TIFF, PDF, ZIP; anything else is `unknown`. The bytes stored are the
  bytes that were hashed.
- Every file gets one fate, and the report lists every file with it, so no file disappears silently:
  - a module output → a module result of its modality;
  - study data with exactly one possible role → that role; with several (a mesh may be an upper or a lower
    intraoral scan, a face scan or an attachment; an image a photo, a cephalogram or a panoramic; a NIfTI a CBCT
    volume, its label map, an MRI) → **a question** with the candidate roles, until an answer names one. An
    intraoral scan's role names its jaw: dental-seg needs it in the scan's name;
  - a part of a study (a CBCT label map, dental-ct's phantom record, the anonymiser's sidecar) joins only the
    study the answer names; without one it stays a question (`study_not_named`): two files are one study only
    because the clinician says so, never by their names (hazard PLT-H01);
  - a study holds one modality: files answered into one study with two modalities all stay questions
    (`study_of_another_modality`), whichever comes first by name; a study key the intake makes up never takes a
    key an answer names or an earlier batch made;
  - a second file with the same sha256 → `duplicate` of the first, not processed twice (PLT-ING-03);
  - an `unknown` type or an archive → **quarantine**: kept under `quarantine/`, never processed;
  - a table of the clinic's identifiers (the names the repository guard refuses: `ids.csv`, `*_private.csv`,
    `*mapping*.csv`, …, or a header that names a person) and a text the platform would keep that holds a date or a
    long number → **not taken** (`refused`): listed in the report, its bytes stay in the inbox only (CLAUDE.md
    rule 4).
- An answer of the assistant counts only with the clinician's confirmation; every entry an answer settled says who
  stands behind it (`answered_by`: `clinician` or `assistant_confirmed_by_clinician`).
- **Batches.** A later intake into the same case adds a batch: every earlier file keeps its number, name, bytes and
  fate; a file the case holds already is a duplicate of it; an answer may settle a question of an earlier batch
  (the file is copied to its place and leaves `pending/` only once the new report is stored, so that an intake
  stopped half-way leaves the earlier report true; `settled_in_batch`). The private mapping grows by the new rows
  and follows a settled file to its place. An answer that settles nothing is listed (`answers_not_applied`): a
  file already placed is not moved — a study given by mistake is corrected in a new case folder in phase 1b.
- Names: files enter the case under the intake's names; the original names stay only in the private mapping file
  (`intake_private_mapping.csv`, a name the repository guard keeps out of git; privacy rule 4). The report holds
  intake names, hashes, types and fates — no original name. Signs of clinic data are marks of the case: a file named
  like an anonymiser ID of dental-ct (`<8 capitals or digits>_cbct<n>`: `anonymiser_name`, the name itself not
  kept), a table of the clinic's identifiers (`identifier_table`), a module's result of a clinic study
  (`clinic_result`), and the anonymiser's sidecar.
- Quality (PLT-ING-04): by the module's own rules when a module runs (its flags reach the case, phase 1a); an
  attachment shows «якість не перевірялась». Which modules have no quality rules of their own is shown in phase 3.
- De-identification (PLT-ING-02): only by the modules' own commands, never by the platform; in phase 1b only
  synthetic cases are taken, so there is nothing to de-identify and the report says so.
- After the intake the manifest and the case are made again (`manifest.refresh`). If that write cannot be made (another
  write holds the case past its wait), the intake is kept, `build.verify` names the case as stale, and the page
  refuses to show it until the next intake, declaration or run makes it again.

## 2. Roles (`roles.py`) and declarations (`declare.py`) — PLT-SEC-01, PLT-RUN-04

Roles in the data model and the API now, the patient's interface in phase 7: `clinician`, `assistant`, `patient`,
`admin`, `auditor`. A permission table names who may: bring files in, answer an intake question, declare the
clinical input, run the orchestrator, view the case, view only the own files and the processing state (the
patient, decision Р-2), read the logs (the auditor); the admin manages the installation and makes no clinical
decision. Every call that changes a case, runs something on it or shows it to a person takes an actor and is
checked against the table: the intake and its answers, the declarations, a run, the page (`view_case`). The
library functions under them (building, composing, reading the state) take none; the service with its read scopes
comes later. An actor's id is a pseudonym: lowercase letters, digits, `-` and `_`, no five digits in a row.

The dentition stage and the age **at each study**, and the sex, have one source of truth, `declarations.json`,
written only by `declare()`: the clinician declares, or the assistant with the clinician's confirmation. The stage
is per study like the age (case document 0.2.0), because both change with the years: a scan at 8 and a scan at 14
of one patient may be a mixed and a permanent dentition. Each declaration keeps `declared_by` (what the case shows)
and `by`, the pseudonymous id of the clinician who declared or confirmed it, which only the module tool that
records a clinician's confirmation receives (dental-ct `confirm-age --by`). A file that does not hold to the format
is refused when read. After a declaration the manifest and the case are made again.

## 3. Orchestrator (`orchestrate.py`) — PLT-RUN-01…04

- One step per study with inputs: the module's own commands, run by its own CLI (the platform imports no module).
  States: the brief's six — `queued`, `running`, `done`, `awaiting_clinician`, `module_refused` (the module
  withheld its whole result), `failed` — and `blocked`: a step the platform does not run, or whose results it does
  not take, by a rule of its own. Every state but `done` has its reasons (`vocab.STEP_REASONS`) and codes.
- `run_state.json` holds, per step, the commands (paths relative to the case folder, the tools by name, a model by
  its sha256: no path of the machine), the module's installed version, the inputs and outputs with their sha256,
  the exit codes and the state. It is written before each step starts and after it ends — the run's progress; a
  step left `running` by an interrupted run runs again. A damaged state file is refused, and nothing is run or
  deleted by it. A run is synchronous in phase 1b; running in the background comes with the service.
- Idempotent: a step whose commands, inputs and module version are unchanged and whose inputs and outputs still
  have their sha256 does not run again; the case is built from the same files, and `build.write` stores no new
  version for the same content. A step whose outcome is decided by its key (done, the module's refusal, results the
  platform does not accept, a phantom record that did not hold) does not run again either; a kept step's results
  are read again by the platform as it is now, so that its state never contradicts the case.
- The results a step wrote are stored as `modules/<study>/<module>-run-<n>.json`. The results and the work folder
  of a step that no longer holds (blocked now, other inputs, declarations or module version) leave the case and the
  folder. A run counts only while what it started from is unchanged (`manifest.basis`: the inputs of the studies,
  the clinic marks of the case, the declarations; from phase 2 the stage and the age at each study only, and every
  module file the intake took): after a change the case holds none of its results until the orchestrator runs again,
  which keeps every step whose key is unchanged without running it.
- A failure of one step (an error code, a missing command, no result, results the platform does not accept, an
  exception of the platform) does not stop the others.
- What runs in phase 1b:
  - **dental-ct** on a phantom study (its volume, its label map and the module's own phantom record):
    `confirm-age` with the declared age and the declaring clinician's id, then `analyze --mode research`, both with
    `--study-id phantom:<study key>`. The files are laid out as `study.nii[.gz]`, `study_labels…`,
    `study_phantom.json`, so that dental-ct finds the record beside the renamed volume. A volume without its label
    map needs dental-ct's model: `no_registered_model`.
  - **dental-ceph** `measure` on a landmarks file; a cephalogram image without one waits for the annotation flow
    of a later phase (`not_implemented_in_this_version`).
  - **dental-seg** `predict --dentition <stage at the study> --checkpoint <model>` with a model whose sha256 the
    repository's `models/registry.yaml` records, on the study's scans named `<case pseudonym>_<jaw>` and, from a
    case's second scan study on, with the visit's number (`_upper2`): scan ids dental-seg takes, never shared by two
    visits (a repository contract test holds the names to its rule); without a model: `no_registered_model` (no
    weights are in git, brief rule 9).
  - **dental-tmj-mri** and **dental-photo**: their outputs come in through the intake; running them on raw data
    waits for a later phase (`not_implemented_in_this_version`).
  - A module outside the build profile does not run (`module_not_in_profile`).
- PLT-RUN-02: every dental-ct command that takes a mode is made by `ct_command`, which adds `--mode research`; the
  guard before every command lets through only the subcommands and options the platform's commands use (no other
  mode, no abbreviation of an option); a repository contract test reads dental-ct's parser for the commands that
  take a mode.
- PLT-RUN-03: a CBCT that is, or may be, the clinic's is blocked before any command (decision Г-5): one with the
  anonymiser's sidecar or a DICOM volume, one without dental-ct's phantom record, and every CBCT of a case that has
  any mark of clinic data (section 1), answered into a study or not. The platform cannot check a phantom record
  against the voxels before the run: dental-ct does that inside `analyze`. A study whose record dental-ct did not
  find holding gets no result in the case, and its work folder (with the copied volume) is removed
  (`phantom_not_confirmed`, code `phantom_record_not_held`). What stays: a clinic volume stripped of every sign and
  given another phantom's record is analysed by dental-ct on the clinic computer before its record is found not
  holding; and a `ct_phantom.v1` record made by hand for a clinic volume's own voxels would pass dental-ct's check
  (dental-ct itself writes such records only for its own synthetic volumes). A dental-ct command that checks a
  record without analysing the volume is a contract change request to its chat (ЗК-18, `decisions.md`).
- PLT-RUN-04: dental-seg and dental-ct run only with the clinician's declared dentition stage and age at the study;
  without them the step is `awaiting_clinician` and the case shows the output without numbers (П-6). The stage
  reaches dental-seg as `--dentition`; the age reaches dental-ct by its own tool for a clinician's age
  (`confirm-age`), which takes it only where the study's header gives none (brief 4.6); the platform compares the
  rest (phase 1a), study by study.
- A module's messages (its output and error streams) are kept beside its outputs with every absolute path, and the
  rest of its line up to a quote, replaced by `<path>`, and only when the privacy screen then finds no date and no
  long number.
- One run of a case at a time, and one write of its case document: an operating-system lock (`locks.py`,
  `fcntl.flock`) that ends with the process holding it, so a killed run leaves nothing that stops the next one; a
  write waits for another one up to 30 seconds (a write takes far less), a run does not wait.
- Each rule has a deliberate breakage that a test catches (`scripts/breakages_phase1b.py`).

## 4. The page (`page.py`)

One self-contained HTML file from `case.json`, for an actor who may view the case: the studies (an attachment
with «якість не перевірялась»), the module results with their review and validation, every output with its reason
or notices, the contradictions, the steps of the processing with their states and reasons (and a notice when the
run is older than the latest intake or declaration; a case document that still holds such a run's results is
refused, and so is one its folder does not stand behind when the page is made from the folder), the questions,
the quarantine and the files not taken of the intake report with their reasons in words. Column headings,
states and reasons from the glossary (Ukrainian or English); module and platform codes are shown as codes. No
network: no external URL, script, style or font (a test reads the file and finds none). The 3D viewer is phase 3.

## Order of work

1. Intake and its report, with a test for every file type. 2. Roles. 3. Orchestrator and its rules, with
breakages; declarations. 4. The page. 5. The gate: the requirements map, an independent review by a separate
agent, its fixes, the record.
