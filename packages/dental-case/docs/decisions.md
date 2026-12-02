# Decision log

Decisions of the user (the clinician who owns the clinic and this repository). A later phase does not change
an earlier phase's interface without an entry here (brief, section 0, rule 6). Numbers follow the brief:
Р-n are the sixteen decisions of section 14; Г-n the conflicts with existing rules from the step 0a report;
Д-n the extra questions of that report. Quotes are verbatim (Ukrainian).

## 2026-11-25 — answers to the step 0a report

Source: the user's message of 25.11.2026, 00:11 (Kyiv). The report itself: `docs/phase0/step0a-report.md`.

| No. | Question | Decision |
| --- | --- | --- |
| Г-1 | Face data together with other data (dental-ct R-FUS-07, coverage rows S59, X09) | (а) keep the rule: the face only locally and only marked research |
| Г-2 | Data outside the clinic (R-ANON-02, A31, root `CLAUDE.md` rule 7) | (а) the platform runs only on the clinic computer; the photo API runs locally; the platform never calls cloud inference of the MRI module |
| Г-3 | Licences | (а) profile `personal_research` with every module; the architecture ready for `product` |
| Г-4 | Device boundary and class | (а) recorded as a research tool; boundary and class with a regulatory consultant before first use on patients |
| Г-5 | `research` mode and the clinic's own patients (dental-ct A50, R-SEC-10) | (а): until validation and conformity the platform runs `dental-ct` in `research` only; real cases need the R-SEC-10 protocol. The user adds: «У коді dental-ct реєстру протоколів R-SEC-10 немає (пошук по src/dentalct), режим за замовчуванням — clinical: врахуй у Г-5а.» Consequence below |
| Г-6 | Target state and the device boundary | (а) the aesthetic module is a separate research component outside the device boundary; no jaw positions in v1; "achievable interdisciplinary" only names the needed intervention, without parameters |
| Г-7 | The patient as a user | (а) the patient role in the data model and the API from phase 1, the interface in phase 7, only inside the clinic |
| Г-8 | CBCT review (R-REV-09, R-REV-12) | (а) a CBCT study never gets the status "reviewed" in the platform; only `confirm-orientation` and `confirm-age` go through the module's CLI (phases 1–3) |
| Р-1 | Where the platform runs | Locally on the clinic computer |
| Р-2 | Patient mode | (а) built in phase 7; (б) before the clinician's review the patient sees only the list of own uploaded files and their processing state |
| Р-3 | Profile | `personal_research`, architecture ready for `product` |
| Р-4 | Device boundary, class, consultant | Recorded as a research tool (Г-4а). Consultant: not named yet. First questions for the consultant: OQ27 (whether the exemption for health-care institutions in the new technical regulation applies to a sole-proprietor clinic) and how to fill the R-SEC-10 roles in a clinic with one doctor |
| Р-5 | Lenses, order | General orthodontics (with the inventory of teeth across modalities) → aligners → brackets → implantology and augmentation → prosthodontics → endodontics and restorative → the rest |
| Р-6 | Face rules | Kept: an avatar with the face only locally and marked research |
| Р-7 | Face capture | Face scanner: Shining 3D MetiSmile. Phone model, whether a scan with lip retractors is acceptable, and the MetiSmile export formats used: **open** |
| Р-8 | Who changes modules for the integration | Their own development chats, through contract change requests. This session may make `root:` changes to `docs/architecture.md` (permission given 25.11.2026) |
| Р-9 | Soft tissue in the target state | Off: teeth and gingiva only |
| Р-10 | Hardware | **Open:** Mac model and year, memory, acceptable time per case |
| Р-11 | Data without a module | Kept as attachments without analysis; MSCT is not given to analysis. The user adds: the clinic also has Zebris (mandibular movement records) — data without a module, under this decision |
| Р-12 | First real cases | Not before the phase 3 gate and the decisions Г-4, Г-5; 3–5 adults with a full data set and consents; may be postponed |
| Р-13 | Names | Interface languages: Ukrainian and English. Product name: working («Цифровий пацієнт»), until the user says otherwise. Package names: approved 25.11.2026 (below) |
| Р-14 | Which error is less acceptable | A false merge is worse than an unnecessary refusal |
| Р-15 | 3D geometry of the target state | From block 3 of `dental-plan`, built under its own brief; until then the target is shown as parameters, lines and a change list |
| Р-16 | Viewer | Chosen after the comparison of step 0b (below) |
| Д-3 | Predictability coefficients and per-aligner limits | Recorded as `pending` with the scope of each source: `docs/planner-parameters-pending.md` |
| Д-4 | Copies of the index and the brief in the root of the Project | Delete. The brief copy was deleted 25.11.2026; deleting the index copy was refused by the session's permission check — the user deletes it by hand |

### Consequence of Г-5 (а)

1. The platform calls `dentalct analyze` / `run` with an explicit `--mode research`, never relying on the
   module's default (`clinical`, `packages/dental-ct/src/dentalct/cli.py`). Requirement PLT-RUN-02.
2. R-SEC-10 belongs to `dental-ct`; the platform does not implement it on the module's behalf. Until the module
   has the protocol register, the platform does not process clinic studies through `dental-ct` (PLT-RUN-03).
   Phases 1–3 work on phantoms and synthetic data anyway.
3. Contract change request ЗК-17 to `dental-ct`: the R-SEC-10 protocol register; and whether the default mode
   should be `research` while A50 holds — the module's and the user's decision.

## 2026-11-25 — step 0b approved

Source: the user's message of 25.11.2026, 00:38 (Kyiv): «+», in answer to the request to approve step 0b
(`docs/phase0/step0b.md`, section 11, item 1).

Approved:

- **Packages, imports, commit prefixes** (Р-13): `packages/dental-case` (import `dentalcase`, prefix `case:`) —
  the case document, intake, module adapters, coordinate frames and transforms, identity / side / time checks,
  contradictions, validation state, orchestrator, review queue, storage, API; `packages/dental-face`
  (`dentalface`, `face:`) — the face scan, a leaf of the dependency graph; `apps/patient-viewer` (`viewer:`) —
  the viewer, the lenses and the display of the target state. Graph: modules → `dental-case` → `dental-plan` →
  `patient-viewer`, and `dental-case` → `patient-viewer`. The requirement and hazard ID prefix is `PLT-`.
- **Viewer** (Р-16): a local server on 127.0.0.1 only, with roles and an access log after the photo module's
  model, and a 3D scene with three.js (MIT) bundled in the package, no CDN, no web fonts, no telemetry. Slices
  of CBCT, cephalograms, photos and MRI key images in v1 are the images the modules write. Review and signing of
  the whole CBCT volume stays with the `dental-ct` viewer (Г-8). OHIF + Orthanc not chosen for v1.
- **Requirements map** (`docs/requirements.csv`), **hazard register** (`docs/hazards.csv`; severity values S are
  still to be proposed — step 0b named the scale but gave no values), **capability matrix**, **glossary 0.1.0**
  (`src/dentalcase/glossary.yaml`), **gate criteria** (`docs/gates/README.md`), **plan** (50–76 working
  sessions, ± 50 %).

Not answered by that message (still open): Р-4 consultant; Р-7 phone, retractors, MetiSmile formats; Р-10
hardware; whether «Цифровий пацієнт» is the final product name; reading primary sources with WebFetch.

## 2026-11-25 — phase 1a gate confirmed; proposals П-1…П-7 accepted

Source: the user's answers of 25.11.2026 (morning, Kyiv) to two questions in the session: «Підтверджую» to
confirming the phase 1a gate (`docs/gates/phase-1a.md`), and «Прийняти всі» to proposals П-1…П-7 of that gate.

| No. | Accepted |
| --- | --- |
| П-1 | The display statuses of review and the mapping of every module status in `src/dentalcase/status_map.yaml` |
| П-2 | Glossary 0.2.0 with its 95 proposed terms (`src/dentalcase/glossary.yaml`, now approved) |
| П-3 | «Параметри посмішки й обличчя анфас» need an extraoral frontal photo the doctor named (`needs_contents_any`) |
| П-4 | «Без прикусу» read as "no bite registration": the scans' mandible state is unknown |
| П-5 | Hazard severities PLT-H01…H18 as proposed in the gate record (`docs/hazards.csv`) |
| П-6 | Without the clinician's dentition stage and age, a numbered output is shown without tooth numbers; a contradiction withholds the whole result |
| П-7 | «Інвентар зубів між модальностями» and «Корені й кістка, зведені з коронками» wait for phase 2 |

Phase 1b starts. Still open: Р-4 consultant; Р-7 phone, retractors, MetiSmile formats; Р-10 hardware; Р-13 final
product name; reading primary sources with WebFetch; whether `CLAUDE.md` may name `dentalcase` and the
`case:`/`face:`/`viewer:` prefixes; deleting `index.md` in the root of the Project.

## 2026-11-25 — phase 1b: the independent review and its fixes; proposals П-8…П-15 for the gate; ЗК-18

Source: the engineer, after the independent review of phase 1b and its re-check (`docs/gates/phase-1b.md`: twelve
findings, one critical; the re-check found the twelve fixed, three of them partly, and ten new minor ones, also
fixed). Nothing here is the user's decision yet: proposals П-8…П-15 wait for the gate.

Changes the fixes made beyond the design of phase 1b:

- **The dentition stage is declared per study**, as the age is (finding 5): `clinical_input.dentition_stage` is keyed
  by study (case document **0.2.0**; a 0.1.0 document is not read). Rule П-6 of phase 1a holds study by study.
- **The intake is additive** (finding 2): a later intake into a case adds a batch; the intake report is format 0.2
  (batches, marks, `answered_by`), the run state 0.2 (the module's version per step).
- **After every intake, declaration and run the manifest and the case are made again** (finding 3); `build.verify`
  also says when the stored manifest is not what the folder's sources say.
- **PLT-RUN-03** (finding 1, critical): every CBCT of a case holding a file named like an anonymiser ID or the
  anonymiser's sidecar, answered or not, is blocked before any command; the results of a study whose phantom record
  dental-ct does not find holding for its voxels never enter the case, and its work folder is removed.
- dental-seg's scans are named `<case pseudonym>_<jaw>` (finding 4): the jaw is part of the intake role
  (`intraoral_scan_upper` / `intraoral_scan_lower`).
- An assistant's answers to intake questions count only with the clinician's confirmation (finding 11); the page
  checks that its viewer may view the case.
- Locks of a run and of a write are operating-system locks that end with their process (finding 10); a write waits
  up to 30 seconds for another one.
- From the re-check: a file the platform must not hold — a table of the clinic's identifiers, a text with a date or
  a long number — is listed but never taken into the case folder (fate `refused`), and a module's result of a clinic
  study marks the case; a question settled by a later batch leaves `pending/` only once the new report is stored;
  an answer that settles nothing is listed; the scans of a case's later visits carry the visit's number; a kept step
  is read again by the platform as it is now; the page made from a case folder refuses a case its folder does not
  stand behind; the reason of a phantom whose record did not hold is its own («модуль не підтвердив, що це
  фантом»).

ЗК-18 (to the dental-ct chat; not sent — brief rule 7, decision Р-8): a dental-ct command that checks a phantom
record against a volume and its label map without analysing the volume (an exit code of its own when the record
does not hold), so that the platform could refuse a "phantom" whose record does not hold before any processing.
Until then a clinic volume stripped of every sign and given another phantom's record is analysed by dental-ct on
the clinic computer before its record is found not holding; nothing of it enters the case (hazard PLT-H18).

Proposals for the gate:

| No. | Proposal |
| --- | --- |
| П-8 | Step states: the brief's six and «зупинено правилом платформи» (`blocked`) for a step the platform does not run, or whose results it does not take, by a rule of its own |
| П-9 | dental-ct on a phantom: `--study-id phantom:<study>`, the module's own record laid out beside the renamed volume, `confirm-age` with the declared age and the declaring clinician's id; no change of dental-ct; the residual of ЗК-18 accepted for the synthetic-only phase 1b |
| П-10 | Any sign of clinic data in a case (a file named like an anonymiser ID, the anonymiser's sidecar, a table of the clinic's identifiers, a module's result of a clinic study) stops every CBCT of that case, a genuine phantom included |
| П-11 | dental-seg and dental-ct run only with both the stage and the age declared at their study (dental-seg itself takes only the stage) |
| П-12 | The dentition stage per study (case document 0.2.0), a change of the structure confirmed at gate 1a |
| П-13 | In phase 1b dental-tmj-mri and dental-photo come in only through their outputs; a cephalogram image without its landmarks waits for the annotation flow; a DICOM CBCT is never run |
| П-14 | Glossary 0.3.0: its 50 proposed terms (`src/dentalcase/glossary.yaml`, `src: proposed`) |
| П-15 | An assistant's answer to an intake question counts only with the clinician's confirmation, as a declaration does |

## 2026-11-25 — phase 1b gate confirmed; proposals П-8…П-15 accepted

Source: the user's answers of 25.11.2026 (afternoon, Kyiv) to two questions in the session: «Підтверджую» to
confirming the phase 1b gate (`docs/gates/phase-1b.md`), and «Прийняти всі» to proposals П-8…П-15 of that gate.

| No. | Accepted |
| --- | --- |
| П-8 | Step states: the brief's six and «зупинено правилом платформи» (`blocked`) for a step the platform does not run, or whose results it does not take, by a rule of its own |
| П-9 | dental-ct on a phantom: `--study-id phantom:<study>`, the module's own record laid out beside the renamed volume, `confirm-age` with the declared age and the declaring clinician's id; no change of dental-ct; the residual of ЗК-18 accepted for the synthetic-only phase 1b |
| П-10 | Any sign of clinic data in a case (a file named like an anonymiser ID, the anonymiser's sidecar, a table of the clinic's identifiers, a module's result of a clinic study) stops every CBCT of that case, a genuine phantom included |
| П-11 | dental-seg and dental-ct run only with both the stage and the age declared at their study (dental-seg itself takes only the stage) |
| П-12 | The dentition stage per study (case document 0.2.0) |
| П-13 | In phase 1b dental-tmj-mri and dental-photo come in only through their outputs; a cephalogram image without its landmarks waits for the annotation flow; a DICOM CBCT is never run |
| П-14 | Glossary 0.3.0 with its 50 proposed terms (`src/dentalcase/glossary.yaml`, now approved) |
| П-15 | An assistant's answer to an intake question counts only with the clinician's confirmation, as a declaration does |

Phase 2 starts (one coordinate system; the brief, section 12). Still open: Р-4 consultant; Р-7 phone, retractors,
MetiSmile formats; Р-10 hardware; Р-13 final product name; reading primary sources with WebFetch; whether
`CLAUDE.md` may name `dentalcase` and the `case:`/`face:`/`viewer:` prefixes; deleting `index.md` in the root of the
Project; the contract change requests ЗК-01…ЗК-18 to the module chats, none sent (Р-8).

## 2026-11-25 — phase 2 design; proposals П-16…П-18

The design of phase 2 (`docs/phase2.md`) is written before its code, for the user to read. Proposals:

| No. | Proposal |
| --- | --- |
| П-16 | The patient frame: LPS axes; for a case with a CBCT whose side is confirmed, that CBCT's frame; a case without one has no patient frame and its studies stay in their own frames, linked semantically |
| П-17 | Study dates from the clinician's declaration per study (days from the anchor) until clinic data; a module's own date (dental-photo 1.2.0) is compared with it, a disagreement is a contradiction of topic `date`; the anonymisers' manifests are read only with clinic data |
| П-18 | The mandible state of each study declared by the clinician (an assistant's only with the clinician's confirmation); without it the study is `unknown` |

Every number of the phase is a [PARAM] for the user; until set, its check reports "not assessed: parameter not
set", and no link is `geometric`.

## 2026-11-30 — the user's standing instruction; П-16…П-18 and the open questions answered

Source: the user's message of 30.11.2026 (22:04, Kyiv), verbatim: «далі ( не перепитуй щоразу - доробляй до самого
кінця. якщо є питання до мене- відповідай як буде найкраще. це для иого власногоо інтересму проект і я його не буду
коменрційно продавати, тому можеш використовувати будь що. але добре все перевіряй, немає права на помилку , це дуже
важливо». In short: go on to the end without asking each time; answer the questions to the user as is best; the
project is for the user's own interest and will not be sold, so any source may be used; check everything, no error
is allowed.

What it changes:

- **Gates.** The user no longer confirms each gate. A gate closes when its criteria are met, the independent review
  of a separate agent and its re-check are done and their findings fixed; the gate record names this instruction in
  place of the user's confirmation. The brief is not edited (its new versions come from the user only).
- **Questions to the user** are answered here, each with its reason. Two things stay out of reach of "as is best":
  the brief's rule 9 (no clinic patient's data until the user's separate decision; the instruction speaks of
  licences, not of patients) and rule 4 (a clinical threshold, norm or dataset fact without a source is an error
  whoever answers, so the best answer to a number nobody has measured is to leave it unset).
- **Licences.** Non-commercial sources may be used. Rule 5 of the repository still holds as a record: every model
  file keeps its dataset manifest and licence, and the `product` profile keeps meaning "what could be sold" - without
  non-commercial modules or weights. Phase 2 needs no new dataset.

| Question | Answer | Why |
| --- | --- | --- |
| П-16 patient frame | accepted as proposed | both volumetric modules work in LPS; a CBCT whose side is confirmed is the only frame of a case that knows the patient's left |
| П-17 study dates | accepted as proposed | the dates of scans, CBCT and cephalograms live in the anonymisers' files on the clinic computer, and dental-ct's sidecar stops every CBCT of a case (П-10) |
| П-18 mandible state | accepted as proposed | no module states it, and a file name says nothing reliable about it |
| [PARAM]s of phase 2 (cycle closure, residual bounds of `geometric`, identity bounds, allowed time gap) | left unset (`pending`, no value) | no validated value exists, and none can be measured without clinic data (rule 9); unset, a check reports "not assessed: parameter not set" and no link is `geometric` on a real case. Tests set their own values inside the tests (status `test`), which the shipped parameter file may not hold |
| k of n of the phase 2 gate | k = 0: every planted fault of the synthetic set is caught | step 0b, section 8, says every planted substitution, mirroring, stale and undated study is caught |
| registration error at known points (gate) | the platform's own arithmetic on dental-ct's transform (composition, inverse, the points it carries) must reproduce the module's numbers within their own rounding (0.01 mm: dental-ct writes points to two decimals of a millimetre and matrices to six decimals - corrected the same day before any code used it, from "1e-6 mm", which the modules' rounding alone exceeds); dental-ct's own error against its phantom's true transform is reported as the module's measure, not judged by a platform number | the registration is dental-ct's; the platform must not change it, and a bound on the module's accuracy would be a number without a source |
| WebFetch for primary sources | used when a source must be read | none is needed in phase 2 so far |
| `CLAUDE.md` naming `dentalcase` and `case:` | yes; `face:`/`viewer:` when those packages exist | the rules list every import name and scope prefix |
| Р-8: the platform's session changing module code | no: module code stays with the module chats | they are active (dental-ct landed its stages 2-6 on 26.11); the platform works with what the modules write and records requests (ЗК) |
| Р-4, Р-7, Р-10, Р-13 (consultant; phone, retractors, MetiSmile formats; hardware; product name) | open | facts only the user knows; nothing in phase 2 depends on them |

## 2026-11-30 — phase 2, steps 3 and 4: how the platform takes dental-ct's fusion; ЗК-19

Decided under the user's instruction of 30.11 (above); each is the engineer's, recorded with its reason and
measured where a fact was needed (`docs/phase2.md`, "Steps 3 and 4 as built").

| No. | Decision | Why |
| --- | --- | --- |
| Д-1 | dental-ct reads a scan as a labelled mesh: per jaw the intake's mesh `<scan id>.<ext>` beside its dental-seg document `<scan id>.json` (dental-ct's `load_scan_crowns` on a labelled mesh), not dental-seg's `crowns/` folder | measured 30.11 on the phantom: the same transforms, fits and mirror outcomes as the `crowns/` layout; dental-ct then records the mesh's own sha256 - the hash the intake keeps ("хеш скану записала платформа", brief 5.3) - and a document a person labelled (`dentalseg import-v1 --status labeled`) has no crowns to export |
| Д-2 | an STL scan is not fused: its step is blocked, `not_implemented_in_this_version`, code `scan_mesh_welded` | dental-seg welds an STL's vertices and numbers the welded ones (`mesh.welded`); dental-ct reads the STL's vertices as written, so the labels would not match. Request ЗК-19 below |
| Д-3 | the document of a mesh is the one whose `provenance.input_sha256` is the mesh's; one a person labelled (`labeled`, `reviewed`) is taken before the module's own (`auto`, `draft`); two of one kind are ambiguous; the visit is fused with every jaw or not at all | the cryptographic link dental-seg writes, never a name; dental-ct itself counts `labeled` and `reviewed` as reviewed (its `REVIEWED_STATUSES`); a partial fusion would leave a jaw's absence unexplained |
| Д-4 | the clinician's answer of the intake may name the study of a module's result (a scan's dental-seg document joins the visit of its mesh), for a study of the result's modality only | two files are one study only because the clinician says so (brief 10, hazard 1); before, a result could only be grouped by its own study reference |
| Д-5 | a fusion run keeps only its fusion and its planner in the scan's frame; its analysis and planner must be the study's own, byte for byte, else the step fails (`run_differs_from_study`) | measured 30.11: dental-ct writes the analysis and the planner byte for byte alike with and without `--scan`; so the registration belongs to the analysis the case shows, and nothing is shown twice |
| Д-6 | a contradiction across a registration (a tooth one study holds and the other does not, a crown on another CBCT tooth, a side the modules contradict) withholds the link of the two studies (`link`), not their own results | an extraction between two studies says nothing against either study's own result; it does say the two cannot be merged until the clinician names the cause |
| Д-7 | the capability matrix approved on 25.11 changes in two lines: `platform_phase_now: 2`, and the tooth inventory across modalities is carried by the scans' dental-seg results (with a CBCT's teeth through its registrations) | the matrix said both rows wait for phase 2; their sources had to be named. The rows' words and «Сьогодні» columns are unchanged |
| Д-8 | the closure error of a cycle is measured at the data's own points (dental-seg's crown centroids of a scan, dental-ct's crown centres of a CBCT) | where the error matters; no number of the platform's own |

ЗК-19 (to the dental-seg and dental-ct chats; not sent — brief rule 7, decision Р-8): an STL scan cannot be fused
from a document today. Either dental-seg writes `crowns/<scan id>_<FDI>.stl` from any document and its mesh (now
only `predict --crowns` does, with its own unreviewed labels), or dental-ct reads a welded document through its
`mesh.vertex_map`.

## 2026-12-01 — phase 2: the independent review of steps 3-5 and its fixes

The review (a separate agent with no part in the code; it ran on 01.12 from 00:35 to about 01:30 Kyiv time, which is 30.11 in UTC - the date the fixes' commit gives) found four critical, eight major and twelve minor
points, and 21 of its 25 code mutations survived the tests. Each is fixed below, decided under the user's
instruction of 30.11; every mutation is a breakage of `scripts/breakages_phase2.py` now. Facts were measured where a
decision needed one (01.12.2026, dental-ct 0.2.0.dev11 on its own phantom at 0.7 mm).

| No. | Decision | Why |
| --- | --- | --- |
| Д-9 | A pair the modules contradict (`pair_inconsistent`, `laterality_conflict`), one an unresolved contradiction stops, and one that waits for the clinician (its side not cross-checked, its identity not assessed) is not merged: its link is semantic, with its reasons and no path. A contradiction across a registration stops both jaws of its fusion's visit; one that withholds a result or its numbers stops every pair resting on that result (review C1) | such pairs kept an approximate link with a path, drawn although the modules contradicted them (brief 5.4: a side contradiction blocks; a side not cross-checked waits for the clinician). The links are derived after the contradictions now (`registration.apply_links`) |
| Д-10 | A tooth dental-ct finds moved (its flag «tooth position differs between CBCT and scan») is drawn with its own transform, as dental-ct carries its root, never above `approximate`; so is a tooth whose registration dental-ct limits in the scan's frame (`limited.registration`) or of which its scan-frame file says nothing. A crown fit dental-ct flags without the move, or a crown on no CBCT tooth (dental-ct's vote), keeps the tooth «не суміщено» (review C2) | dental-ct marks these teeth low confidence itself (fusion.export_scan_frame). Measured: on a scan with no true movement dental-ct flags teeth whose own turn is 2-10° (its flag is above 2°), so the mark now says what dental-ct says, «положення зуба на КПКТ і скані різне», not that the tooth moved |
| Д-11 | One mesh of a jaw per visit (two are `inputs_ambiguous`, code `scan_mesh.<jaw>=<n>`), and only a PLY is fused (another format: `not_implemented_in_this_version`, code `scan_mesh_format.<jaw>=<format>`) (review M7, minor) | the dictionary of meshes kept the last file by name. Measured on an OBJ of four vertices and two faces with texture coordinates: dental-seg's reader (`alignerseg.io`) reads 4 vertices, dental-ct's (`trimesh`, `process=False`) 5, so dental-seg's per-vertex labels would not be dental-ct's; an STL is blocked already (Д-2), and dental-ct's labelled-mesh reader takes no other format |
| Д-12 | The dental-ct contract 0.3.0 reads a fusion of one jaw and an LPS planner file with `not_assessed` (review M5, M6) | both are dental-ct's own outputs: `fusion.fuse` writes only the jaws its scan holds; `planner_export` names the teeth it withholds. Refusing them refused correct files |
| Д-13 | The numbers dental-ct withholds or limits - the quadrants of its fusion's `numbering_not_assessed` and its analysis's teeth with `not_assessed.numbering` or `limited.numbering` - are «не суміщено» (`numbering_withheld`), out of the identity's comparison and of the tooth map's CBCT holders; the fusion's quadrant is a module block (review C4) | dental-ct withholds these numbers itself (its rule 3.6 for an adult with a sign; a number that contradicts its place) and its scan-frame file leaves them out; measured on the germ phantom (`germs=(44,)`): it withholds 41-47 |
| Д-14 | A CBCT tooth the scan does not hold while dental-ct records it below the occlusal plane is no cause and no consistency: the identity is `not_assessed` with its code, and the pair waits for the clinician; so it is when the analysis lacks the records the comparison needs | dental-ct's depth for "below the plane" is its pending `below_plane_skip_mm` (4.0 mm by default); its record lists the phantom's restored 16 at exactly 4.0 mm, so an erupted tooth below the depth reads the same as an impacted one |
| Д-15 | Each pair has a time check (`time`): both studies dated, neither date withheld by a contradiction, their gap within `scan_cbct_max_gap_days` (a new [PARAM], unset); unset, not assessed (review M8) | brief 4.4 and section 8 ask the gap per purpose; the check was missing, so two studies years apart could be `geometric` |
| Д-16 | The words of the side say what dental-ct's check says: `mirror_excluded` is «дзеркальна копія сідає гірше за скан», `agrees` «ознак дзеркалення не знайдено», the identity check «розбіжностей між зубами двох досліджень не знайдено»; a mirror check that cannot tell is `laterality_not_cross_checked`, and `mirror_not_excluded` is a mark of the pair beside it (review M10) | `given_fits_better` is no verified side (it reads an asymmetry both studies show); the residual risk of hazards PLT-H02 and ct:H35 stays with the clinician, and the words must not claim more |
| Д-17 | The merge is shown only for the jaws the avatar places, each named with what keeps it from `geometric` (`level=`, `teeth_approximate=`, `teeth_not_registered=`) and every other jaw with why it is not placed (`link=`); with no jaw placed it is not assessed. The tooth inventory reads the links too: a contradiction across a registration withholds it (`reads_links`; capability matrix 0.2.0: the key only, the approved rows and words unchanged) (review M11, minor) | the merge was "available" for a fusion whose scan the case did not hold, and the inventory with unresolved tooth contradictions between its studies |
| Д-18 | The page refuses a stale case document (one derived with other data files, glossary or parameters) (review M9) | `case.stale` says its derived parts are not trusted; the page showed them |
| Д-19 | What a run starts from (`manifest.basis`) is the inputs, the clinic marks and the stage and age at each study; a study's day, its mandible state or the sex declared after a run make the case again and keep its runs (minor) | the steps read only the stage and the age (their waiting and `confirm-age`); any declaration dropped every run's results from the case until the orchestrator ran again |
| Д-20 | What the platform cannot read fails closed (decision Р-14): dental-seg's mirror flags or orientation not read fail the mirror check; a warning or a tooth limit of dental-ct's the platform does not know is kept as `unknown_warning` / `unknown` (never as written) and fails the document check or caps the tooth; a fusion step whose fusion file is refused fails (`results_not_accepted`); a CBCT frame is defined only by an accepted result; dental-seg's unsettled orientation leaves its canonical frame `not_settled`; the parser refuses a pairing of another volume, labels or module version and a fusion whose jaws are not its registrations; a cycle closes at its own body's teeth; two studies of a layer on one day are not chosen (minor points) | each was a place where a missing or unknown signal read as a clean one |

Test data (`scripts/make_phantom_scans.py`): the main CBCT phantom is fully erupted now (`impacted=None`), so its
right scan holds every CBCT tooth; dental-ct's impacted 38 and a germ beyond 44 are the germ case's, with one scan
visit; the main case has a visit of one jaw (`lower_only`). The case document 0.4.0 grew before the gate (the
registration's marks, the fusion's withheld quadrants, a tooth's limits, a link's identity, the new observations): no
0.4.0 document exists outside the test caches, so the version stays.

## 2026-12-01 — phase 2: the re-check of the fixes, its findings and what dental-ct does not assess

The re-check (the same separate agent, on a copy of commit `f3df94e`; it ran every suite: 401 + 1 + 80 passed, 2
skipped as not applicable to a copy; 17 of the 124 breakages, all caught, and 10 mutations of its own, 3 caught)
found C2, C3, M5-M8, M10, M11 and most minor points fixed; C1, C4, M9, M12 and two minor points partly; and 4 major
and 8 minor new findings. Planting the brief's variants of section 11 that phase 2 had not planted (a small field of
view, a tooth moved between the studies) found one more (Д-21). Each is decided below under the user's instruction of
30.11 and held by a test and a breakage of `scripts/breakages_phase2.py`.

| No. | Decision | Why |
| --- | --- | --- |
| Д-21 | What dental-ct does not assess is no difference: in a jaw whose missing teeth its inventory does not assess (`inventory.not_assessed.missing_<jaw>`: out of its field of view, or too few teeth to tell missing from out of view), a scan tooth the CBCT lacks is no cause and no consistency (`scan_tooth_not_assessed_in_cbct:<FDI>`), and a jaw dental-ct could not register there is not compared: the identity is `not_assessed`, for the clinician | a CBCT of a small field of view made every pair `pair_inconsistent` with a «tooth presence» contradiction per tooth out of view - a claim dental-ct does not make. Measured on dental-ct's phantom cut to the lower jaw (01.12.2026): its inventory writes `missing_upper: out_of_fov`, its fusion writes the upper jaw «no teeth of this jaw in the scan or in the CBCT». Where dental-ct does assess a jaw, it lists a tooth out of a partial field of view as missing (findings.inventory, at 4 teeth or more by its pending `inventory_min_teeth_jaw`); the platform shows that as dental-ct says it |
| Д-22 | Test data: a third case - the main phantom in a volume that holds the lower jaw alone, with the right visit and a visit of the lower jaw whose 43 and 33 are moved 0.8 and 2.0 mm along each tooth's own buccal direction (test data, `MOVED`); the tests' cache refuses scans made by another `make_phantom_scans.py` (its sha256 in `made.json`) | the brief's section 11 asks for these variants and phase 2 had not planted them. Measured: dental-ct gives 0.80 and 2.03 mm (0.04 and 0.06 mm for the same teeth unmoved), flags both, and its vote finds no CBCT tooth under the 2-mm crown; its p95 crown fit of the jaw (the 95th percentile of the teeth's p95s, so set by the one moved crown) is 1.579 mm against 0.449 unmoved - with a bound below it the pair is `pair_inconsistent` (`crown_fit_above_bound`), which the parameter's description now says |
| Д-23 | The builder finds the contradictions first - from what was observed - and then derives everything with them in the document (`apply_links` is gone) | the frames, the tooth map and the time check read the contradictions too; derived before them, the stored parts would differ from what the parser derives |
| Д-24 | Nothing left to compare is no agreement: when dental-ct withholds every number of a jaw the identity is `not_assessed` (`teeth_compared=0`); the common-teeth check counts only the numbers it does not withhold; a jaw placed with none of its teeth makes no merge (`teeth_placed=0`) (re-check 1, C4) | the check said «розбіжностей… не знайдено» of nothing, and the jaw rested only on numbers nobody assesses |
| Д-25 | The scan's numbers rest on its visit's stage and age as the CBCT's on its own (П-6, П-11): the fusion step waits for them (`awaiting_clinician`); without them a registration compares nothing (`clinical_input.<name>.<study>=null`) and waits; the tooth map lists no number of such a study, and the merge names the missing declaration (re-check 2) | the fusion ran, the tooth map showed 25 numbers and the merge was available while phase 1 withheld the same numbers on the same page |
| Д-26 | A failed run's files stay in the case, refused: a file the platform would accept is refused `run_failed` (a new rejection code) and makes no registration (re-check 3) | a fusion run whose scan-frame file was refused failed, yet its fusion entered the case and placed the jaw |
| Д-27 | Two fusions of one scan visit and CBCT are one pair (the intake can bring a second): a link contradiction found through either stops both, and a jaw's link weighs every registration of the pair - stopped when any is, naming the worst identity and side - and is placed through the best edge (re-check 4, C1) | a contradiction through the brought fusion left the jaw placed through the other one |
| Д-28 | dental-seg's own mirror sign is the jaw's whose document carries it, as dental-ct attributes it (its `_seg_flags_jaw`); a warning of the scan path no document carries goes to every jaw (re-check 5) | the platform gives dental-ct both jaws in one scan path: one jaw's flag gave the other `laterality_conflict` and a contradiction no module states |
| Д-29 | An analysis an unresolved contradiction withholds (its result or its numbers) defines no patient frame - its CBCT is `contradiction_unresolved` - and holds no number of the tooth map; nor does a result its module withholds whole (re-check 6, gaps 3-4) | an age contradiction left the CBCT the patient frame, «геометричний · сторону підтверджено», with its 27 numbers in the tooth map |
| Д-30 | A planner file of dental-ct with no points (`status: not_assessable`) pairs with no registration (`planner_without_points`) (re-check 7); what a run starts from holds every module file the intake took (re-check 8); the page refuses a document its parser refuses and shows each registration's crown fit and each tooth's residual (re-check 9, 10; brief 5.3); the identity outcome `consistent` reads «розбіжностей у зубах не знайдено» (re-check 11) | the builder crashed on a valid file; a later document left the runs standing while the plan blocked them; an edited link was shown; the residuals per tooth the brief asks for were not; «пара узгоджена» claimed more than a comparison of tooth sets |

Request ЗК-20 to dental-ct's chat (not sent, Р-8): tell a tooth out of a partial field of view from a missing one by
the volume's extent - its inventory lists such a tooth as missing in a jaw it assesses (four teeth or more in view).

The re-check's seven surviving mutations are tests now (re-check 12). Requirement PLT-VAL-01 (the validation state),
implemented in phase 1a and tied to geometry in phase 2 (`limits_not_validated`), had no test named and read
«planned»: its tests are named and a missing one added (a validated state without its decision-log record refused).

## 2026-12-01 — phase 2: the second re-check and what it found

A second separate agent re-checked the fixes on a copy of commit `e5482b3`: the package's fast suite 418 passed,
every combination passed, the repository tests 80 passed and 2 skipped (not applicable to a copy); 39 of the 157
breakages of phase 2 (all those of the re-check and of Д-21, and six others), 12 of 12 of phase 1a, the 8 of phase 1b
that touch the changed code - all caught; 9 mutations of its own, 2 caught. It found no false merge, items 1, 3-9 and
11-12 of the re-check and Д-21…Д-23 fixed, items 2 and 10 partly, and 1 major and 6 minor new findings, each decided
below under the user's instruction of 30.11:

| No. | Decision | Why |
| --- | --- | --- |
| Д-31 | The crown fit is one of the identity's cross-checks (brief 4.3): while it is not assessed - its bounds unset, or no crown fit written - the identity is `not_assessed` (`residual_not_assessed`) and the pair waits for the clinician; a difference found is a cause either way | with the bounds unset the identity read «розбіжностей у зубах не знайдено» on the tooth sets alone, so a pair of another patient with the same teeth would have been placed `approximate`, and the scan with a crown moved 2 mm was. With the shipped parameters no scan is merged now until the clinician confirms the pair (phase 3) or the user sets the bounds (rule 4, decision Р-14) |
| Д-32 | A registration's numbers are used nowhere - not compared, not counted as common teeth (`not_assessed`), not listed in the tooth map, not shown on the page (how many teeth, and why) - when no scan result of the case pairs with it, nor a CBCT analysis, when the stage or the age is missing at either study, or when a result it rests on is withheld whole by its module or by an unresolved contradiction (`registration.numbers_withheld`); its tooth contradictions are found only from numbers that may be used - from what was observed, so the builder and the parser find the same (Д-23). The page's residuals per tooth leave out the numbers dental-ct withholds, each listed «не суміщено» with its reason (findings 1-4). The notice «номери зубів не показано» (approved with 0.3.0) keeps its approved words; its description in the glossary now names these causes too | the page listed by number the teeth of a registration whose numbers the tooth map withheld; a fusion a contradiction withholds compared its numbers and read «розбіжностей… не знайдено»; one with no scan result of the case read consistent |
| Д-33 | When the jaws placed hold no tooth anybody may join to its root, the merge is not shown with its own reason, «жоден зуб не суміщено» (`no_tooth_registered`, a new reason for not assessed); each such jaw's scan stays placed whole - its transform passed its checks - and each tooth says why it is not (finding 5) | «бракує даних» said that data were missing, and none were |

The descriptions of what a run starts from now say that a later module file of the intake leaves the case without the
runs' results until the orchestrator runs again, which keeps every step whose key is unchanged without running it
(finding 6); the requirement of the synthetic variants says exactly what is planted (finding 7). Every gap its
mutations showed is a test and a breakage now.

## 2026-12-01 — phase 2: the check of the second re-check's fixes

A third separate agent checked the fixes Д-31…Д-33 (commits `32da9ec`, `b939baf`) against `e5482b3`, on copies of
both: the package's fast suite 425 passed, every combination passed, the repository tests 80 passed and 2 skipped (not
applicable to a copy), the older commit's fast suite 418 passed; the 11 new breakages and 10 others of phase 2, 12 of
12 of phase 1a and the 4 of phase 1b that touch the changed files - all caught; 12 mutations of its own, 5 caught (one
survivor equivalent: nothing derives a contradiction that withholds the numbers alone, and the parser refuses one it
did not derive). Over the 15 059 synthetic cases of the combination test and the three cases with the real dental-ct,
every difference from `e5482b3` is one Д-31 or Д-32 intends. It found Д-31 fixed, Д-32 partly, Д-33 fixed in its code,
no critical or major problem, and 7 minor findings and 4 nits, each decided below under the user's instruction of
30.11:

| No. | Decision | Why |
| --- | --- | --- |
| Д-34 | The checks of a registration whose numbers are withheld name no tooth: the teeth the arithmetic names are counted per kind (`teeth_not_checked=`, `teeth_not_in_fusion=`, `teeth_not_in_planner=`), and a jaw that did not register gives no count of common teeth then (finding 1 and its nit) | the page said «номери зубів не показано» and showed a tooth number in the same row, through the arithmetic's codes |
| Д-35 | A side contradiction rests on the modules' verdicts on the side - dental-ct's mirror check and the modules' mirror flags - never on a number: it is found whatever withholds the numbers (hazard PLT-H02); the tooth contradictions still come only from numbers that may be used. The registrations' contradictions take what the declarations' contradictions withhold as a required argument (finding 2, a nit) | it was found when only a declaration was missing and dropped when a contradiction or the module withheld a result: a laterality contradiction found at `e5482b3` - and the tooth inventory it withheld - disappeared. A side signal never waits for a number |
| Д-36 | That dental-ct could not register a jaw is its own verdict and uses no number: a fusion the module withholds whole for that failure alone (every jaw of it failed) does not hide it - the identity stays `pair_inconsistent` (`jaw_not_registered`), as for one jaw that failed beside one that registered; any other reason to withhold the numbers still makes it `not_assessed` (finding 3) | the identity fell to `not_assessed` only when every jaw of the fusion failed |
| Д-37 | A tooth a registration carries onto the CBCT is «суміщено» (it was «на своєму місці», the brief's words for what is drawn in place): it is drawn in place only where its jaw's link is placed through that registration. The page's tooth map says «не розміщено в 3D» with the link's reasons for the others; the inventory that reads the tooth map lists each registration it shows whose jaw is not placed through it (`registration=<id>:link=<reason>`) and each it leaves out (`registration=<id>:<why>`, with «номери зубів не показано») (finding 4) | with the shipped parameters every pair waits for the clinician (Д-31), and the tooth map still read «на своєму місці» for each of their teeth, the inventory saying nothing |
| Д-38 | The inventory's declarations are those of every study whose result the tooth map reads, the CBCT analyses' too, and it names an analysis the tooth map leaves out because a contradiction or its module withholds it (`contradiction=`, `withheld_by_module=`) (finding 7, already so at `e5482b3`) | without the CBCT's age the tooth map left the CBCT out and the inventory said nothing |
| Д-39 | Д-33 said more than the code holds: the scan of a jaw placed with no tooth is placed whole at its link's level - `level=` below geometric beside `teeth_placed=0` - not "its transform having passed its checks". A merge with nothing placed takes the first reason that holds: a contradiction that stops a link (`contradiction_unresolved`); a link that waits for the clinician or a pair the modules contradict (`awaiting_clinician`); jaws placed with no tooth (`no_tooth_registered`); else `data_missing` (finding 5) | a toothless jaw beside a waiting pair gave `awaiting_clinician`, which only a docstring said |
| Д-40 | A module's blocks are shown as the module wrote them (brief 13, PLT-ADP-04), tooth numbers included - dental-ct's `numbering_disagreements` - even for a registration whose numbers are withheld: a block says what the module refuses, never where a tooth is (a nit) | the two rules meet there; the module's own words win |

Each path the findings and the checker's surviving mutations name is a test and a breakage now (finding 6; 183
breakages); the design names "no crown fit written" beside "a bound unset" (a nit). Found while running the suites: the
intake test made its sample archives twice with the clock's time in their headers, so its hashes could differ across
a second (`test_no_file_disappears` failed in two of four runs that day); the samples now carry a fixed time.

## 2026-12-01 — phase 2: the re-check of Д-34…Д-40

The same agent re-checked the fixes (commit `bd21b0d`) against `32da9ec` on fresh copies: the fast suite 433 passed,
every combination passed, the repository tests 80 passed and 2 skipped (not applicable to a copy); the 15 breakages of
that check, the 6 whose texts moved and 6 others of phase 2, 12 of 12 of phase 1a and the 4 of phase 1b that touch the
changed files - all caught; its earlier 12 mutations, the 6 that had survived among them, caught but the equivalent
one; 8 new mutations, 3 caught. Over the 15 059 synthetic cases and the three cases with the real dental-ct every
difference is one Д-37 or Д-38 intends; no valid case crashes or is refused. It found the 7 findings and the 4 nits
fixed or decided, no critical or major problem, and 2 minor new problems, 1 minor gap of the tests and 4 nits, each
decided below:

| No. | Decision | Why |
| --- | --- | --- |
| Д-41 | A jaw placed with no tooth keeps its level in the notices of a merge shown through another jaw: its `level=` code comes with «наближено»'s notice, as any other jaw's (problem 1) | the code came without the notice; the combination test's rule would have refused such an output, and no synthetic case places a jaw |
| Д-42 | Д-38 is the inventory's only: the capability matrix names the output that reads the tooth map (`reads_tooth_map`, matrix 0.3.0); the merge names the declarations of its own fusions' studies, as before (problem 2) | both rows read the links, and the merge had begun to name a second CBCT none of its fusions rests on |
| Д-43 | Д-35's side contradiction is found whenever dental-seg's result of the scan and dental-ct's fusion are in the case: the CBCT's analysis is among its sources when it is in the case, never a condition of it (problem 3) | with the analysis refused, a pair dental-ct finds mirrored gave no side contradiction, and the inventory stayed available |
| Д-44 | A registration that holds no tooth - a jaw dental-ct could not register - is nothing of the tooth map: the inventory names it not, and gives no notice for it; the inventory names the registrations of its own scans only (nits 4 and 6) | it named a withholding where dental-ct had failed |

The meaning of «суміщено» says what the code holds (dental-ct carries the tooth by its own transform: a tooth without
one is «не суміщено»), and the code `withheld_by_module` says that none of the result's numbers is used - its side
signal still raises a side contradiction, which only withholds more (nit 5). The paths no test held (a reason other
than the module's withholding of the fusion for a jaw that did not register; two codes of one tooth; a jaw placed
through another registration, in the inventory and on the page) are tests and breakages now (187 breakages).

## 2026-12-01 — phase 2: the targeted re-check of Д-41…Д-44

The same agent re-checked those fixes (commit `4172a3e`) against `bd21b0d` on a fresh copy: the fast suite 438 passed,
every combination passed, the repository tests 80 passed and 2 skipped (not applicable to a copy); the 4 breakages of
that round, the 2 whose texts moved and 3 others - all caught; its 8 earlier mutations all caught now, 1 of 4 new ones
caught. Over the 15 059 synthetic cases and the three cases with the real dental-ct the only difference is the one
Д-44 intends; the side contradiction without the CBCT's analysis adds no contradiction, withheld output or refusal
anywhere. It found every item fixed, no critical or major problem, a nit and a gap of the tests:

| No. | Decision | Why |
| --- | --- | --- |
| Д-45 | The side contradiction of Д-43 is found for every jaw dental-ct registered: a jaw dental-ct could not register has no verdict of it on the side, and dental-seg's own sign on such a scan is no contradiction of two modules - as the code has always held; the words of Д-43, of the design and of the code now say so (finding 1) | the words left the condition out, and no test held it |

The two paths no test held - a toothless jaw placed at the geometric level counts for the merge's notices
(«межі не валідовано», Д-41); a registration whose teeth are all «не суміщено» still holds teeth, so the inventory names
it while its jaw is not placed (Д-44) - and the condition of Д-45 are tests and breakages now (190 breakages). The
review closes here: its last rounds found no critical or major problem, and what they found is fixed and held.

## 2026-12-01 — phase 2: the final run of the breakages found one not caught

The final run of every breakage on the final code (`463217d`, in a fresh copy) caught 189 of the 190 of phase 2, 12 of
12 of phase 1a and 51 of 51 of phase 1b. The one not caught - «section 5: an analysis its module withholds arbitrates
the side» - removes the side check's refusal of a CBCT analysis its module withholds whole: no test held it any more,
since the same withholding now keeps the registration's numbers out (Д-32) and so no link showed the difference. A test
holds it now (`test_an_analysis_its_module_withholds_arbitrates_no_side`: the side check fails with
`analysis_withheld_by_module` and the side is `laterality_not_cross_checked`), and every run of the gate is made again
on the commit that adds it.

## 2026-12-01 — phase 2: glossary 0.4.0 approved

The 96 terms proposed with phase 2 are approved with the phase 2 gate under the user's standing instruction of
2026-11-30 (the gate closes on its criteria, the independent review and its re-checks): glossary 0.4.0, 276 terms,
status `approved` (`src/dentalcase/glossary.yaml`). The words were chosen to say what the modules say and no more (the
reviews changed several of them: «розбіжностей у зубах не знайдено», «ознак дзеркалення не знайдено», «суміщено»);
the user may change any word, and a changed word makes a new glossary version.

## 2026-12-01 — phase 3 design: what the viewer shows and how the clinician's decisions work

The facts read for phase 3 (`docs/phase3.md`, section 0, with their sources) and the user's standing instruction of
2026-11-30 (answer as is best, record why) decide these:

| No. | Decision | Why |
| --- | --- | --- |
| Д-46 | The 3D scene draws the data of the CBCT that defines the patient frame and data with a geometric link, nothing else; a dataset with an approximate link is listed with «наближено — не для вимірів» and is not drawn in this phase | Gate 3 asks every 3D layer to be a reference data set or geometric; brief 5.3 lets the clinician turn an approximate layer on (semi-transparent, labelled, no ruler or section across), a later step. With the shipped parameters no scan is geometric (Д-31): the scene holds the CBCT alone |
| Д-47 | Files for display enter the case document as `views` (case 0.5.0): each tied to the result it belongs to, by sha256, checked by the builder, used in no calculation (brief 5.7). From the orchestrator's dental-ct steps: the report of the study step and of each fusion step, and the surfaces of dental-ct's own `meshes` command, a new command of the study step | The platform shows module files as they are and computes no geometry; dental-ct writes surfaces only through its own gate (rule 3.6, an unconfirmed orientation), and no canal surface (R-SEG-13) |
| Д-48 | A module's own words travel with its result as `module_notices` (case 0.5.0): dental-tmj-mri's `disclaimer`, `out_of_scope_notice` and `laterality_notice` (uk, en), and the sections «Не оцінено», «Обмежено» and «Вимкнені перевірки» of dental-ct's report, cut by their ids (`not-assessed`, `limited`, `disabled`) as lines of text | Brief 5.7: those caveats stand on every screen with the module's data, in the module's words; the platform writes none of its own in their place |
| Д-49 | The confirmation queue is derived from the case document (`queue.py`): per item the module, the study, what, the module's own code, and the module's own tool - or that the module has none, with its source; the platform's own items (a declaration missing, a pair waiting for the clinician, an unresolved contradiction) beside them; what waits for the user's decision per installation (thresholds, norms) is listed apart and not counted as a request of the case | Brief 5.8: one queue, each confirmation by the module's own tool; the requests per case are a measured number, so it counts only this case's |
| Д-50 | The platform's review layer takes three kinds of decision, one at a time: the identity of a pair, the side of a pair, whether a module result is used. Each is bound to the sha256 of the results it is about: when they change it is stale - shown, never applied. Same patient (only where the identity is not assessed) makes it «підтверджено лікарем»; a cause named (another patient, a mirrored file, a change of anatomy) stops the pair; a pair the platform found inconsistent stays stopped whatever is decided (its cause is shown). The side agrees (only where it is not cross-checked) makes it «підтверджено лікарем»; it disagrees stops the pair. A result not used is refused by the builder with `withdrawn_by_clinician`: a contradiction it was part of is then no longer found. A confirmation never makes a link geometric (with the shipped parameters it stays approximate), and the platform never marks a module's result reviewed | Brief 4.3, 5.4, 5.6, 5.8 and Р-14 (a false merge is worse than a needless refusal). Withdrawing a source is the one way the clinician resolves a contradiction here: it removes data, never adds them, and every derived part already handles a refused result |
| Д-51 | The review journal (`review/journal.jsonl`) and the access log (`access/log.jsonl`) are hash-chained after dental-photo's log (each entry its own hash and the previous one's, a head file with the count and the last hash), written under the case lock, and hold no calendar date or time: their order is the sequence number | Privacy rule 4 (no dates in logs); a time a decision was made can tell the day of a visit. dental-photo and dental-tmj-mri keep a time in their local logs; one can be added here on the user's decision with the answer on retention (dental-photo's audit 9.4, question 4) |
| Д-52 | `dentalcase serve` uses the Python standard library (`http.server`): no new dependency. It binds 127.0.0.1 and nothing else, makes a random token for each actor named at start (kept in memory only), takes the token in the `Authorization` header, refuses a Host header other than its own address (DNS rebinding), sends no CORS header and a strict content security policy, serves a file only by a sha256 the case document names, logs every request, takes one decision per request and refuses a decision on a subject whose evidence it has not served to that actor for this case version | Brief 5.8 (evidence before the system's conclusion, nothing in bulk), Р-1 (local), PLT-H10 |
| Д-53 | The viewer (`apps/patient-viewer`, prefix `viewer:`) is a static page served by `dentalcase serve`; three.js 0.187.0 (MIT) is bundled with a pinned esbuild into one minified file of the parts the page uses, kept with the licence, the package's sha256 and the bundle's; a test loads the page in a headless browser where one is installed and records every request it makes | The package's own core file (1.47 MB) is above the repository's 1024 KB hook and the package ships no minified build (measured 01.12); no CDN, web fonts or telemetry (PLT-VIEW-03) |
| Д-54 | Without a patient frame the scene shows a drawing of two arches labelled «схема, не модель пацієнта» | Brief 5.7 |
| Д-55 | Not in phase 3: the clinician's ruler (brief 5.7: a measurement of its own kind); an approximate layer turned on by the clinician (brief 5.3); CBCT slices - dental-ct 0.2.0.dev11 writes no section figure from `analyze` (it calls its report without the volume, `cli.py:1029`; the figures need it, `report.py:591`): request ЗК-21 below; the reports and images of the modules the platform does not run (the MRI report with its key images, photos, cephalograms): they need an intake that takes a module's report and ties it to its result - until then their screens show their results' statuses, codes and notices; the lenses (phase 5) | Each is a step of its own or waits for a module |

Request ЗК-21 to dental-ct's chat (not sent - brief rule 7, decision Р-8): `analyze` and `run` write the report's section
figures (`report.tooth_section_png`) only when the report gets the volume, and `_analyze` never passes it, so no section
image of any tooth reaches the report; the platform's 2D view of a CBCT (brief 5.7, «зрізи КПКТ») waits for the module to
write them, or a slice export of its own.

## 2026-12-01 — phase 3, steps 2-5: what the building settled

| No. | Decision | Why |
| --- | --- | --- |
| Д-56 | A result the clinician decides is not used is refused with `rejected_by_clinician` (the glossary's «відхилено лікарем», not a new word as Д-50 first wrote), and the capability rows leave it out: it neither counts nor stops a row | Otherwise the clinician's decision would leave a row «не оцінено: результат не прийнято» for good (found on the fused case: the merge stayed blocked after the visits of another anatomy were not used) |
| Д-57 | The layer refuses an answer the case does not wait for (`not_asked`: a confirmation where the platform's own value does not wait for one; not used for a result the platform does not take); one found in the journal is `not_applicable`. A pair the platform found inconsistent asks the clinician for its cause (`pair_cause`), never for a confirmation; a pair stopped by its inconsistency or by a side conflict asks for neither its identity nor its side | Brief 4.3 (the clinician names the cause) and 5.8 (needless requests teach to accept without looking): a request is made only where its answer can change the case |
| Д-58 | A file for display the builder does not take - a surface whose header is not dental-ct's or names a structure without a surface, a report with active content - is listed with its problem, never drawn or served. The orchestrator names a surface by the structure its header names (a study key may hold an underscore, so a file name cannot be split); two files naming one structure are taken neither. dental-ct's `meshes` ending with an error (its own gate) fails no step: the analysis stands without surfaces | No file disappears silently (PLT-H11); the module's gate stays the module's |
| Д-59 | A stored case version of the earlier schema (0.4) is kept as it is under `versions/` when the case is made again with this code; only its case id and version number are read | A case made with phase 2's code is made again, not refused |
| Д-60 | The server: no host option; the token travels in the address's fragment (`#token=`), which a browser never sends; a report opens through a one-time ticket (120 s) in a sandboxed frame under its own content security policy; one request per connection; the case is served only valid and current (not stale); a decision needs the evidence of that subject served to that person for that case version; after each decision the case is made again; an evidence fetch and every request are in the access log | Д-52, brief 5.8 |
| Д-61 | The scene without a chosen day draws the patient frame's CBCT whatever its date (its day shown); with a day, only if it is that day's CBCT layer; the tooth numbers only where the stage and age at the CBCT are declared; without a drawn surface it is the schema | Д-46, Д-54; П-6 |
| Д-62 | The confirmation queue counts every declaration the case marks as awaited (`awaiting_clinician` in the clinical input), not only the two the module runs wait for | The case document already says what it awaits; the queue says the same |

The phase 2 phantom cases of the tests (`fused`, `germ`, `fov`) moved to `tests/phantom_cases.py` and are registered once
in `conftest.py`, so that the tests of phase 3 share them; a case kept in `DENTAL_CASE_PHASE2_CACHE` is made anew when
the orchestrator's code changed (`made_by.json`), since its runs then differ (the study step's `meshes`).

## 2026-12-01 — phase 3: the modules' own words and quality checks, read again

When the viewer was done, the modules' outputs were read again field by field (every string of a sentence's length in
the outputs the tests take: `tests/data/modules/`, and the real dental-ct runs of the phase 2 phantoms). Section 0 of
`docs/phase3.md` had read the modules' caveats too narrowly: dental-ct's analysis and planner files carry
`research_use_only` and the scan-frame file a `note`; dental-ceph's result its `disclaimer_uk`, `messages_uk`, a
`note_uk` on each interpretation rule it switched off and on its planner limits; both dental-tmj-mri files their
`intended_use`; dental-photo's result the `text` of each warning, contradiction and reason for review; dental-seg's
flags a `reason`. And the on-screen part of PLT-ING-04 (which modules check no quality of their input), planned for
this phase, was not done. Fixed so:

| No. | Decision | Why |
| --- | --- | --- |
| Д-63 | A module's words about its result as a whole travel with it as `module_notices`, verbatim, in the language it wrote them: dental-ct's `research_use_only` (every file, research mode only) and the scan-frame file's `note` (en); dental-ceph's `disclaimer_uk`, `messages_uk`, the `note_uk` of each interpretation rule it switched off (`<rule>: <note>`) and of its planner limits (uk); dental-tmj-mri's `intended_use` (en, both files) beside its three notices (Д-48); dental-photo's warnings, contradictions and reasons for review, in the language of its `summary` (none without one: their codes stay); dental-seg's quality flags (`<code>: <reason>`, en). Not its findings, measurements, norms, method descriptions or reports. Every line is screened as a code's value is (a date or a run of five digits: `redacted`; the report sections too) and cut at 2000 characters. The viewer shows every result's words on the caveats panel, a line once per study (a fusion's report repeats its analysis's sections) | Brief 5.7: the modules' caveats stand on every screen with their data, in their words; a module's disclaimer and its «результат попередній», «мм приховано», «правило вимкнене» are such caveats as much as dental-ct's «Не оцінено». Gate 3 asks for them |
| Д-64 | Each module result says how the module checked its input's quality - `quality_check` (case document 0.6.0): `own_rules` (dental-seg: the scan's confidence, its repairs and flags; dental-photo: each photo's grade and issues, now also in `module_blocks` as `images.<view>.quality.*`), `headers_only` (dental-tmj-mri's findings: the study's status from the series headers, `ingest/inventory.py`), `not_checked` (dental-ct's analysis when it says it ran no image quality check - `qa.status` `not_run` or `image_quality` among `qa.checks_not_run`, at 0.2.0.dev11 always; dental-ceph, whose checks at 0.11.0.dev30 are the landmarks' geometry, its `image` block the image's size and metadata), `not_applicable` (a file derived from another result: dental-ct's fusion and planner files, dental-tmj-mri's flags). The viewer shows it beside each result's statuses: «якість не перевірялась», «якість перевірено лише за заголовками», «якість перевірено правилами модуля». dental-tmj-mri's `study.limitations` (its section 4.14), which the adapter left out, reach `module_blocks` | Brief 4.2 and PLT-ING-04: where a module has no quality rules the screen says «якість не перевірялась», never «в нормі»; MRI is checked by its headers only. The facts come from the modules' own outputs where they say it (dental-ct's `qa`) and from their code where they do not (dental-ceph, dental-tmj-mri) |
| Д-65 | The case document 0.6.0 adds `quality_check` as a required field; a stored version of 0.5 (the first code of phase 3, commit 7182127) is an earlier schema: kept as it is under `versions/` when the case is made again (Д-59). The viewer names each file for display the platform did not take, with its problem (Д-58: «заголовок файла не той, що пише dental-ct», …) beside its result | A required field makes a new schema; Д-58 lists such a file in the case, and the screen must not drop it (PLT-H11) |

## 2026-12-01 — phase 3: the scene's own tests and the reason a CBCT is not placed

Writing the tests the scene lacked (`tests/test_scene.py`; it was held only through the server and the browser) found
that a CBCT whose analysis its module withheld whole was listed with «сторону не підтверджено»: the link of a CBCT
gave `side_not_confirmed` whenever no analysis of it could define the patient frame, whatever the cause.

| No. | Decision | Why |
| --- | --- | --- |
| Д-66 | A CBCT whose accepted analyses its module withholds whole is linked with `whole_result_withheld` («модуль не віддав увесь результат»), one with no accepted analysis but another file of its run with `no_analysis` («немає прийнятого аналізу КПКТ»); `side_not_confirmed` stays for an analysis dental-ct does not confirm the side of | The reason on the screen is the module's own cause, never a guessed one (brief 4.2: «жоден файл не зникає мовчки» and its reason is stated) |

## 2026-12-01 — phase 3: the deliberate breakages and what they found

`scripts/breakages_phase3.py` (133 breakages, one per control of the phase: the views and the orchestrator's
surfaces, the modules' words and quality checks, the parser, the journal and the decisions, the queue, the scene, the
server, the access log, the page), first run in a copy: 113 of 133 caught. The 20 not caught were controls no test
held: the report's lines screened; the parser's checks of a view's result, of a refusal by the clinician without its
decision, of an accepted result the clinician does not use and of two decisions on one subject; the journal's chain,
its missing head, a stored version's head and an entry's actor; a stale pair decision never applied; a side agreed on
a pair whose side conflicts; the scene against another result's surfaces and an ambiguous frame; the server's whole
token, a refused view, a stale case, withheld numbers in the evidence; the access log's chain and its cut-off end; an
inline style in the page. Each has its test now (`test_views`, `test_review`, `test_scene`, `test_serve`,
`test_page`); one more was found on the way:

| No. | Decision | Why |
| --- | --- | --- |
| Д-67 | The server makes the case again with its own parameters (at its start and after each decision; `manifest.refresh(..., params)`); `dentalcase serve` takes the shipped ones | A server given other parameters made the case with the shipped ones and then refused it as stale |

## 2026-12-01 — phase 3: the independent review and its fixes

A separate agent reviewed phase 3 on the working tree (19 findings: the queue, the server, the review layer, the modules'
words, the scene, the viewer, the tests). Each finding is fixed and held by a test and a breakage
(`scripts/breakages_phase3.py`, 173 breakages now); where a fix chose between ways, the choice is below. Facts read
again for the fixes: dental-seg's `docs/conventions.md` §7 (`labeled` is a technician's labels, `reviewed` a
clinician's; its labeler `tools/labeler.html` sets «перевірено лікарем»); dental-photo's `api/openapi.yaml` (once an
analysis exists, `PATCH /v1/images/{image_id}` answers 409 `USE_REVIEW`: every correction goes through
`POST /v1/analyses/{analysis_id}/review`); dental-ct's report (`class` `banner`, `disc`, `warn` blocks before its
sections), its `validation` block and its fusion's `numbering_proposal` (`fusion.py:792`: `changes` as pairs of FDI
numbers, `problems` with a `kind`); dental-tmj-mri's findings (`red_flags_assessed`, a constant false in 0.12.0) and its
report glossary (`ui.red_flags_not_assessed`).

| No. | Decision | Why |
| --- | --- | --- |
| Д-68 | Not asked: dental-ct's proposal to renumber the CBCT's teeth by a scan (its `--confirm-renumbering`, R-FUS-01). Its changes and problems travel as the fusion's codes (`numbering_proposal.changes=<from>:<to>`, `numbering_proposal.problems=<kind>`); a change that is not a pair of FDI numbers refuses the file (`schema_invalid`) | Brief 5.3 keeps renumbering by a scan off, and 5.2 and 5.6 make a difference of numbers a contradiction - the queue already asks for it (`tooth_numbering`), and an analysis renumbered from a scan is refused. A second request on the same difference would teach to answer without looking (5.8) |
| Д-69 | A stop the clinician made - a cause named, a side that disagrees - still stops the pair when its results change (it is `stale`, shown so); the queue asks to look again (`decision_stale`, «рішення застаріло: дані змінилися — перегляньте»): revoke it or decide anew, with its evidence. A stale confirmation is still never applied: the pair waits again | Р-14: a false merge is worse than a needless refusal. A module run again must not silently undo «це інший пацієнт» |
| Д-70 | dental-ct's report gives the case its banners, disclaimers and warnings (`report#banners`, `report#disclaimers`, `report#warnings`, each element a line, a `<br>` a new one), before its three sections, screened as every module's words; what dental-ct says of its own validation (`validation`: each statement that is not a plain yes) travels as its codes (`validation.<name>=<value>`) | Brief 5.7: the module's caveats on every screen with its data. «Research use only», «перша версія без інтервалів невизначеності», «не замінює перегляду кожного зрізу», «на Sirona не валідовано», a warning of a mirrored scan are such caveats as much as «Не оцінено» |
| Д-71 | A result the clinician decided not to use keeps its files for display (its report opens from the results tab and the evidence), so that the decision can be looked at again; nothing of it is drawn, and its words are not those of a taken result | The evidence of a decision stays before the clinician (brief 5.8); a withdrawn source is still the clinician's to reconsider |
| Д-72 | A file for display is asked for by its view id and the sha256 the case names (`/api/views/<id>/<sha256>`; a report's ticket is bound to both). Another sha256 is answered `case_changed` (409): a view id names another file once the case is made again. The page then shows the case again - once per refusal, saying why - as after `case_not_rebuilt`; a button shows it again at any time. A scene a surface of which is not received is not drawn at all: the schema stands, with the reason. A file changed on disk (`view_changed`) is not a changed case: the page does not ask again | A page shown before another clinician's decision could draw another file under an old id; a refusal the page could not leave is a dead end; a partial scene would read as a structure absent (PLT-H06) |
| Д-73 | The server answers HEAD on the page's files only (on the API it would count as the evidence shown, on a ticket use it); takes a body's length only as plain digits, up to 4096 bytes; refuses a decision whose kind is not a string (never a server error); closes a connection that sends nothing for 30 seconds. The access log names each request by its route (`GET /api/views/<view>/<sha256>`, `GET /api/<other>`, `GET <other>`), never by the address it asked for, and holds every request: the page's files, a path not found, a method not allowed, a request the standard library refuses. A study key an answer names is screened as a module's code is (nothing like a date or a card number) | A path and a study key hold what a person types (privacy rule 4); a log that misses requests is no record of access (PLT-H10) |
| Д-74 | The evidence of a subject with a decision in force is served even when none of its results is in the case any more: the decision can be revoked from the page | Otherwise a decision on results that left the case could not be taken back |
| Д-75 | The scene names no tooth whose number dental-ct itself withholds (its analysis's `numbering_withheld`): «зуб (номер не показано)» | The platform never shows a number the module withholds |
| Д-76 | A clinician's note is screened as free text: a date in digits or in words (uk, en, ru; a month only as a whole word or its abbreviation with a period, so «травма 21 зуба» and «margin 2 mm» pass), seven digits or more however written (a phone, a card), a UUID, a hash-like run of hexadecimal digits: refused with `note_identifier_suspect` | A note is a person's free text; a module code's screen is not enough for it (privacy rule 4) |
| Д-77 | The journal must still hold the head every stored case version names (`review.stored_heads`: `case.json` and each file under `versions/`); `dentalcase verify-logs` and the builder say which is missing | A journal cut back to before a stored version must be found |
| Д-78 | The queue: every pair the platform found inconsistent asks for its cause, a jaw dental-ct could not register too (its link names the pair's identity and `pair_inconsistent` beside `no_registration`); dental-seg's labels are asked while `auto`, `draft` or `labeled`, done with its labeler and `dentalseg import-v1` (the new document comes in through the intake); dental-photo's view and parity are done through its review (`POST /v1/analyses/{analysis_id}/review`) | The module's own tool, as its own documents say (brief 5.8); a technician's labels are not a clinician's review |
| Д-79 | dental-tmj-mri's findings carry the module's own words when it did not assess the red flags (`red_flags_assessed` not true): «Червоні прапорці не оцінювалися: версія 1 модуля їх не скринінгує.» (en beside it), as its report glossary has them; a repository test holds them to the module's file | Brief 5.7: a red flag not screened for is a caveat of the module's data, in its words |
| Д-80 | The page shows every result's mode as its file says it: «режим дослідження», «режим у файлі модуля — clinical; сам нічого не дозволяє», «модуль не пише режиму». The evidence shows what the modules gave under «Докази» (the results with their statuses and reports, each check's codes, dental-ct's numbers of each tooth) and the platform's outcome under «Висновок платформи» (each check's state, each registration's level, identity, side and marks, the teeth's states, the links, the contradictions, a decision in force); every column and label a glossary term | Brief 5.5: the mode in a file allows nothing by itself, and the stricter of mode and validation state decides what is shown; 5.8: the evidence before the platform's conclusion |

Two records said what the code does not: Д-49 named the queue's module `queue.py` (it is `confirmations.py`: the
standard library's `queue` must not be shadowed); Д-51 said both logs are written under the case lock (the journal is;
the access log under its own, `access/log.lock`).

## 2026-12-01 — phase 3: the re-check of the review's fixes

A separate agent re-checked the fixes of Д-68…Д-80 in its own copy (the package suite 600 passed, the viewer's tests 13
passed; its probes against a running server and in-process calls; three mutations of the code): 1 major, 12 minor
findings and 5 nits; 9 of the 19 fixes verified, 10 incomplete. The first full run of the 173 breakages, in a copy of
the same code, caught 170 of them. The three it did not catch: an element of a report block's own tag inside it and a
confirmation asked where the platform assessed the identity itself, which no test held, and a scene drawn mirrored by
a group's transform, which the page measured before the transform applied (its box and the sides of its structures are
now measured on the scene's world transforms) - each is held now, checked by applying the breakage. Every finding is
fixed and held by a test and a breakage (205 now):

| No. | Decision | Why |
| --- | --- | --- |
| Д-81 | A note names no month at all (Ukrainian, Russian and English, as whole words, and their abbreviations with a period; "may", «май» and "march", which also mean other things, only beside a day, an ordinal or "the first of"); a day and a month without a year are refused (but a tooth written with a dot, «1.6», and a number with its unit, «1.12 мм»), so are a Roman month («1.XII.2026»), a day, a month and a year written with spaces (unless the three are teeth in order) and seven digits or more grouped by spaces, brackets, plus signs, slashes, hyphens or dots (unless every number is a tooth's FDI number, a tooth list: «11 12 13 14», «11-13 21-23»); a note with half an emoji is refused (`note_not_text`). This corrects Д-76, whose screen missed «1-го грудня», "3rd of May", «01.12» and refused «16 26 36 46 інші» | The journal is append-only and hash-chained: a date written into it cannot be taken out without breaking the chain. A tooth list or a measurement is told from a date only by its form, so what cannot be told is refused and the clinician writes it another way (the page asks for no dates and numbers) |
| Д-82 | A study key an answer names is screened as a note is, its `-` and `_` read as spaces, with at most one run of digits of at most three (the platform's own keys are a name and a number: `scan-2`, `cbct-a`) | A study key reaches the journal, the access log and the page; «scan-01-12-26» passed the code screen |
| Д-83 | The server answers every request and logs it: JSON nested past what the parser takes is refused (400), a body shorter than its length after the handler's timeout is 408 `request_timeout`, a decision on a journal changed outside the layer is 409 `journal_not_intact` (nothing appended: the layer reads every stored version's head before it writes, and `/api/logs` reports them), an error of the server's own is a JSON 500 in the access log by the route and the error's type; what escapes a handler is logged by its type and printed nowhere (a trace would name the case's paths). A view id the case does not name, or another view's file under an id, is 409 `case_changed` like another sha256 (correction of Д-72: such a page shows the case again) | Д-73 promised every request answered and logged; the re-check found three 500s, a request left unanswered and printed, and a renumbered view the page could not leave |
| Д-84 | The page: a scene answer that comes after a newer choice was asked for is dropped (the day shown is the day chosen); a surface the platform did not take is named by the glossary's word for its structure, a tooth or a pulp without its number; the evidence shows under «Докази» what the modules gave - each result with its statuses and reports, dental-ct's own values of each fusion (its crown fit, its handedness, the teeth it paired, a list of tooth numbers only where the numbers are not withheld) and its numbers of each tooth - and under «Висновок платформи» each check with its state and what it found; a stop gone stale is shown as still stopping («досі зупиняє пару — перегляньте»), and its form offers the answers the queue gives. The server's evidence of a registration whose numbers are withheld holds no list of tooth numbers | Brief 5.8: the evidence before the platform's conclusion, and the two apart; Д-32, Д-61, Д-75: a number withheld is shown nowhere |
| Д-85 | The queue: each kind's stale stop of one pair is an item of its own (its id names the kind) and carries the answers the layer takes on it now (revoke it, or decide anew what is asked). A pair the clinician stopped by one kind (a cause named, a side that disagrees) is asked no confirmation of the other kind (`review.asked`, Д-57). A scan link keeps `awaiting_clinician` beside a stop when the pair's identity or side is still not assessed (the platform's state of the pair; what is asked is the queue's) | Two items under one id would be one on the page; a confirmation the case cannot use is a needless request (brief 5.8) |
| Д-86 | Glossary 0.5.0 draft: «розмітку зубів не перевірив лікар» for dental-seg's labels not checked by a clinician (`labeled` is a technician's); the meaning of «застаріло: дані змінилися» says a stop still stops; new terms `viewer_stale_still_stops`, `structure_pulp`, `structure_pulp_no_number`, `error_note_not_text`, `error_request_timeout`, `error_journal_not_intact` | Every word on the screen says what the code does |

A report is refused also when it loads from `url(//host)` (the content security policy blocked it already; Д-58); the
report screen's every pattern is now held by a test and a breakage.

## 2026-12-01 — phase 3: the final runs and the checks before the gate

The final runs on the code of the phase (`5cf941b`, in fresh copies) caught every breakage: 205 of 205 of phase 3, 190
of 190 of phase 2, 12 of 12 of phase 1a, 51 of 51 of phase 1b (the package suite 625 passed, every combination with it;
the viewer's tests 15 passed; the repository's 81 passed and 2 skipped in the copy). The checks before the gate (brief,
section 13) found one gap: the viewer had no test with an output of dental-ct in clinical mode, which the brief asks for
(«є тест із виходом `dental-ct` у режимі `clinical`»; the platform's tests held it for the capability rows,
`test_capabilities.py`). A browser test now shows such an output as its file says it, «режим у файлі модуля — clinical;
сам нічого не дозволяє», beside «не валідовано — не для клінічних рішень», and holds a breakage the earlier browser
tests let through (206; commits `edc0c36`, `796401d`). No new decision. The gate (`docs/gates/phase-3.md`) waits for the
formative check with the user at the workstation; glossary 0.5.0 stays a draft until then.

## 2026-12-01 — the user's instruction repeated after the phase 3 report; the formative check deferred; phase 4 starts

Source: the user's message of 01.12.2026 (20:34, Kyiv), sent after the report of phase 3, which named the formative
check at the workstation as the one open criterion of its gate - verbatim: «знову продовжуй далі ( не перепитуй щоразу -
доробляй до самого кінця. якщо є питання до мене- відповідай як буде найкраще. це для иого власногоо інтересму проект і я
його не буду коменрційно продавати,  тому можеш використовувати будь що. але добре все перевіряй, немає права на помилку ,
це дуже важливо)». It is the instruction of 30.11 again, with «знову продовжуй далі».

| No. | Decision | Why |
| --- | --- | --- |
| Д-87 | The formative check of phase 3 is deferred, not replaced and not marked done: only the user can make it, at the workstation, at any time (`docs/gates/phase-3.md` says how). The work goes on to phase 4 and further without it; the gate record of phase 3 keeps that criterion open, and glossary 0.5.0 stays a draft - the later phases add their terms to the same draft as `proposed`. When the user makes the check, each finding becomes a decision and a fix, in whatever phase the work then is | The user, told that the check is the one thing open, says to go on to the very end without asking. A check not run is "not run" (brief, rule 4): the instruction moves the work on, it does not turn a usability check with the user into one that was made |
| Д-88 | The open facts of Р-7, answered as is best for phase 4, none guessed: (a) the formats - the vendor's brochure of the MetiSmile names STL, OBJ and PLY as its exports («Open system to export STL, OBJ and PLY», SHINING 3D, MetiSmile-EN 20240716-V1.0); dental-face reads all three, so which of them the clinic uses needs no answer; (b) the phone model - not needed: a scan's source is a class the person declares at import (a face scanner, a phone), nothing is tied to a model; (c) scans with lip retractors - the technique chosen in step 0b stays for v1 (a retracted face scan with the teeth in occlusion: no new equipment); the systematic review of 2025 (Lawand et al., J Prosthet Dent 2026;135(3):484-504, DOI 10.1016/j.prosdent.2025.04.017; read as its PubMed abstract: 48 of 2832 articles, three techniques, «integration techniques guided by extraoral scan bodies … showed the best accuracy») is why a face scan's link stays below geometric until the user validates its bounds on test scans, and why the registration's contract names its method, so that a scan-body technique can be added. If the clinic takes no retracted scans, a face scan has no registration to the teeth and stays a dataset of its own (semantic) | Brief, section 8: «не вгадуй»; the instruction: answer as is best. Each answer makes the fact unnecessary or keeps the stricter outcome |

## 2026-12-01 — phase 4 design: the face scan package and how the platform takes it

Design in `docs/phase4.md`, written before the code. Sources read: the vendor's brochure (formats), the PubMed abstracts
of Lawand et al. 2025 and Raffone et al. 2022 (below), the photo module's `config/` (its facial midline), dental-ct's
requirements R-FUS-07 and S59.

| No. | Decision | Why |
| --- | --- | --- |
| Д-89 | `packages/dental-face` 0.1.0 (names approved with step 0b) reads and writes geometry only - vertices and triangles; a texture, a material, a colour, a normal, a comment, an object name, an STL header reach nothing it writes. Its surface file is a PLY of one exact header (binary little-endian, doubles, no comment line) | Brief 8: the metadata of a face file, also in its textures, come off at intake. What is never read cannot leak, and needs no list of fields to remember |
| Д-90 | The scale of a face file is `unverified` unless an independent reference confirms millimetres (PLT-FACE-01): the scanner's passport calibration declared at import by a named person (`declared_calibration`), or the teeth - the factor a similarity fit of the retractor scan to the intraoral scan gives, within the platform's `face_scale_tolerance` of 1. A factor outside it is `scale_mismatch` (the file is not in millimetres, or the fit is poor): the platform never rescales a file by an estimate. A marker of known size is not built - the clinic named none (Р-7) | Brief 8 lists the three references; «міліметри не припускаються». An estimate from teeth some 40 mm apart cannot correct a face 200 mm tall, it can only confirm |
| Д-91 | The fit is a similarity (scale, rotation, shift) by closest points on the fixed surface's triangles, started from three or more picked pairs or from the files as the scanner's software aligned them; written as a rigid 4×4 with the scale apart, with the residuals of the points used and the same fit of the mirrored copy (`given_fits_better`, `mirrored_copy_fits_better`, `undetermined` - dental-ct's words). The algorithm's numbers (bands, iterations, the mirror ratio) are in the package's `params.yaml`, each an engineering choice tried on the synthetic head and not validated on people; no clinical threshold lives in the package | Brief 5.3 (a rigid transform, the scale a number of its own, the method and the residual recorded); rule 4: the bounds are the user's, the platform's parameters |
| Д-92 | Scans of different states are joined only within a region the person marks on the fixed scan and names; the package knows the name with its source: in v1 `forehead_glabella` (Raffone et al., J Dent 2022;122:104123, DOI 10.1016/j.jdent.2022.104123: frontal references on the forehead and glabella reliable across maximum intercuspation, a full smile and a scan reference device, nine patients; that study used adhesive markers, the package uses the region's surface - said with the result). A registration without a known region name is refused | PLT-FACE-02; brief 8: «лише за стабільними ділянками, названими з джерела» |
| Д-93 | Quality of a face scan: computed facts without thresholds - holes (boundary loops beside each part's rim), separate parts, edges of more than two triangles, triangles without area - each with advice; hair and beard, glasses, closed eyes and motion are not assessed (no method), texture seams neither (no texture is read): the output lists them and the screen shows the list | Brief 8 and 4.2: where a module has no rule, the screen says so, never «в нормі» |
| Д-94 | The platform runs no dental-face command: import and registration need the person and are the module's clinic-side tools; their outputs come through the intake as module results. The intake takes a mesh as a face scan only when it is dental-face's own PLY (its exact header, its size): a raw STL, OBJ or PLY is no candidate for a face scan any more | As dental-photo's import: de-identification is the module's, at the clinic, before the platform. A raw export may carry a name in a comment or an object name; such bytes must not enter a case folder |
| Д-95 | Case document 0.7.0: result kinds `face_scan` and `face_registration`; `face_scan_state` from the module's result; frames `face:<study>`; `face_registrations` (observed, then derived); face edges among `transforms` with their own `scale`; a link per face study; the face surface among `views` | One document, the same split of observed and derived as phase 2 |
| Д-96 | A face pair follows the rule of a scan's pair: not merged while its identity is not assessed or its side not cross-checked - it waits for the clinician (`pair_identity`, `pair_side` of the review layer, the subject naming the two studies); a mirrored copy that fits better, or a named cause, stops it. Its identity rests on the fit of the teeth; between two face scans the platform assesses no identity at all - it draws no conclusion on who a person is from the shape of a face. The face is tied to the cranium through the upper jaw's scan only. Every bound is a pending parameter | Р-14 (a false merge is worse than a needless refusal); brief 10: faces are not used for identification; brief 5.3: two bodies |
| Д-97 | PLT-SEC-03, what holds it: the `product` profile takes no face scan (Р-6, since phase 1a); dental-face has no network code and no pod script (a test reads its imports and files); the only face surfaces in git are the package's own synthetic head, byte for byte what its phantom makes now (a repository test regenerates and compares every one); the server serves on 127.0.0.1 only (phase 3); no log, journal or report holds geometry | Brief 10: the face stays on the clinic's computer |
| Д-98 | Phase 4 defines no landmark, midline or plane on a face scan and measures nothing on it | Brief 8: their definitions come from sources with the user's approval; the photo module's adopted ones (the midline g–n′s–sn, without the chin) are the reference when phase 6 needs them |
| Д-99 | The approximate layer of brief 5.3 is built in this phase: a dataset whose link is approximate is drawn in the scene only when the clinician turns it on - semi-transparent, «наближено — не для вимірів» on the screen while it is on, the section off while any is on, nothing kept between sessions; a semantic dataset is never drawn in the scene. A face scan can be looked at alone, in its own frame. This takes back the part of Д-55 that left the approximate layer to «a later step» | With every bound unset no scan and no face is geometric: without the brief's own way of showing an approximate layer the avatar would hold the CBCT alone |

## 2026-12-01 — phase 4 as built: what the code settled beyond its design

Taken while building (`docs/phase4.md`, section 9), under the same standing instruction; each is held by a test.
The deliberate breakages (`scripts/breakages_phase4.py`) were first run after these lines were written, on
2026-12-02: 116 of 121 caught; the five that were not, and what the independent review found, are the next section.
Д-100, Д-107, Д-108, Д-109 and Д-110 are corrected there (Д-112, Д-113, Д-118, Д-114, Д-123).

| No. | Decision | Why |
| --- | --- | --- |
| Д-100 | An edge between two face scans is never geometric in v1: its level is geometric only when every check passed, and the identity of two face scans is a check the platform never assesses (`faces_are_not_compared_for_identity`) - the clinician confirms it, and a confirmation never makes a link geometric. A face scan of another state therefore reaches the avatar at the approximate level at most | Brief 10: «Облич … для ідентифікації не використовуємо»; brief 5.3: a level is never raised silently |
| Д-101 | The case waits for one declaration of a face study: its day. The dentition stage, the age and the mandible's state are «не застосовно» for it (no output of a face scan reads them); they may be declared and are then kept | Brief 5.8: no needless request to the clinician |
| Д-102 | A face is shown to the treating roles only: a permission of its own, `view_face` - the clinician and the assistant, as dental-photo's `image.read` (its API: doctor, assistant). The server gives a face scan's surface to no other role; for an auditor the scene offers no face scan (each face study is listed with «скан обличчя цій ролі не показується») and a face pair's evidence names no surface. The auditor still reads the case's records and the logs. The patient role comes with phase 7 | Brief, principle 8: «обличчя пацієнта потребує суворішого захисту, ніж решта даних»; section 10: roles «за зразком модуля фото». The user can widen or narrow it in `roles.py` |
| Д-103 | The approximate layer built in this phase is the face scan's. A scan's jaw whose link is approximate stays listed with its level and is not drawn: the intraoral scan in a case is a raw export, no file for display, and dental-seg writes no surface of it. This narrows the wording of Д-99 («a face scan, a scan's jaw the clinician confirmed») | A file is shown only as a module wrote it for display (Д-47); a change of dental-seg is its own chat's (brief, rule 7) |
| Д-104 | A raw STL, OBJ or PLY answered as a face scan stays a question under `pending/` with the reason «сирий файл не береться як скан обличчя: спершу dentalface import» - it is never a face scan of the case, never shown, never read by a module. This corrects the wording of Д-94 («never enters the case folder»): the intake keeps every file of an inbox, a question's among them | The intake's rule since phase 1b: nothing brought is dropped silently |
| Д-105 | dental-face writes a registration with the teeth as `face_registration_teeth.json` and one between two states as `face_registration_states.json` (the design named one `face_registration.json`): two registrations of one scan's folder do not overwrite each other. Its pairs and region files (`face_pairs.v1`, `face_region.v1`) are inputs of its commands, not results the case reads | Found while building |
| Д-106 | A confirmation on a face pair is asked only where it places a scan: with the teeth - once the scan's own upper jaw is placed and the face scan is not; between two face scans - once exactly one of the two is placed. A cause of an inconsistency is asked whenever the platform finds one | Д-57 for a face pair; brief 5.8 |
| Д-107 | The checks as built. The identity check of a face pair has its own name and words (`face_identity`): the approved words of a scan's pair are not reused for another meaning. `face_fit` holds, beside the residual's bounds, two floors - the share of the near points the fit used and its stability - each a pending parameter (`face_fit_min_used_fraction`, `face_fit_min_stability`). An inconsistency (`pair_inconsistent`) is only a residual or a used share beyond its bound: a region that lets the surfaces slide (a low stability) keeps the fit from the geometric level and says nothing about whose face it is. With the teeth the identity is consistent only when the inputs, the state, the scale and the fit all hold. The side of a face pair rests on dental-face's mirror verdict alone; the scan's own side is weighed on the link, at the worst of the path | Brief, rule 4 (no number without a source); 5.3, 5.4 |
| Д-108 | A face study's scale: `mismatch` when any of its registrations with the teeth contradicts millimetres, whatever was declared; `verified` by a calibration declared at import or by the teeth (the inputs, the state, the scale and the fit of one registration all passed); else `unverified`. Between two face scans the fit is rigid: its numbers are read as millimetres only where the fixed scan's scale is verified, and the pair's scale check passes only when both scans' own scales are - one scan's scale is never taken for the other's | Brief 8: «Міліметри не припускаються» |
| Д-109 | A cycle of the graph through a face scan's frame is composed with each edge's scale and measured at the points of the first frame of the loop that holds any (a scan's or the CBCT's, in millimetres), said with the cycle (`measured_at=`); a loop of face scans alone has no point of the data's own and is not assessed, so its edges are not geometric. This takes back the design's «a cycle through a face frame is not assessed» | A face scan registered with two scan visits is a real inconsistency check; found while testing |
| Д-110 | No file in dental-face's surface format enters git, whatever its name and wherever it lies, but the synthetic head's surfaces by their sha256 as dental-case's fixtures index lists them: the repository's guard refuses any other, and a repository test makes the head again and compares every one. dental-face refuses a study id, and an id of who declares a calibration, that holds a calendar date (the platform would refuse the file). Not caught, and said in the guard: a face scan in a scanner's raw format is a mesh like any other | PLT-SEC-03, PLT-H10; refines Д-97 |
| Д-111 | The gate's «зуби іншої анатомії» is a scan of another arch form (the phantom's upper arch 1.10 times wider), not a scan with teeth missing: dental-face counts the points it used among those near the surface, so teeth that are simply absent lower nothing. The wider arch fits only at another scale and beyond the test's residual bounds | A planted case must be one the control can see; measured on the phantom (`docs/phase4.md`, section 6) |

## 2026-12-02 — phase 4: the first run of the breakages, the independent review and its fixes

The phase as committed on 2026-12-01 (`4a276ef`) was read by a separate agent that had not seen it built, and its
deliberate breakages were run for the first time (116 of 121 caught). The review returned seventeen findings - one
critical once any bound is set (R4-01), five major (R4-02…R4-06), ten minor, one nit - each with a script that
reproduces it; all were confirmed here before anything was changed. What they are and what was decided, under the
user's standing instruction (answer as is best, record it, check everything; brief rule 4: no number without a
source). Each decision is held by a test that names its finding; the breakages are listed with the run in
`docs/gates/phase-4.md`.

| No. | Decision | Why |
| --- | --- | --- |
| Д-112 | **No check of the platform ever calls a face pair consistent, and no face scan is at the geometric level in v1** (R4-01). With the teeth, the identity check (`face_identity`) is failed when the fit is beyond its bounds and otherwise not assessed (`teeth_not_compared`): the clinician confirms the pair, or names the cause. Between two face scans it stays as Д-100. The level is still «geometric only when every check passed», so no face edge reaches it; a link of a face scan is approximate at best - shown on request, «наближено — не для вимірів». This extends Д-100 to the registration with the teeth and takes back the sentence of Д-107 «with the teeth the identity is consistent only when the inputs, the state, the scale and the fit all hold». Brief 5.3 («геометричний лише після перевірки масштабу й залишку») is kept as a necessary condition; whether a face link may ever be geometric is the user's to decide, and needs what no module gives today: a comparison of the teeth a face scan shows with the scan's, tooth by tooth | The review registered the right head with the scan of another visit that lacks two teeth (phase 2's «інша анатомія»): the fit was within every test bound - here, after the phantom's correction (Д-122), scale 1.0005, residual 0.040 / 0.114, 97 % of the near points used, the mirrored copy worse - so the pair read «consistent», geometric, its scale verified. A surface fit does not see teeth that are missing, nor tell a similar arch from the right one (dental-face's own test: another arch of the same form fits only two to four times worse). Brief 4.3: belonging is the manifest's and the cross-checks', never geometry alone; a suspicion stops the pair, a silence proves nothing |
| Д-113 | **A face scan's scale has four states** (R4-02, R4-08): `verified`, `declared`, `unverified`, `mismatch`; only `verified` is millimetres (the frame's units). What the teeth say of a scan's scale is read only from a registration with a scan that held, whose inputs and state passed and whose pair is not stopped (inconsistent, a conflict of sides, an unresolved contradiction). Of those: a scale check failed - `mismatch`, whatever was declared; else a scale check and a fit check passed, of a pair **the clinician confirmed** as this patient's - `verified` by the teeth; else a calibration a clinician declared at import - `verified` when none of those registrations leaves it unconfirmed, `declared` («масштаб заявлено — зубами не підтверджено») when one's scale check did not pass; else `unverified`. Corrects Д-108 («verified by a calibration declared at import or by the teeth») | Brief 8: «Міліметри не припускаються». The review imported a head exported in centimetres with a declared calibration: with the tolerance unset (the shipped file) the factor of ten could not be called a mismatch and the scale read «verified», in millimetres. And one scan read «mismatch» from its registration with another arch form while its own link was placed. A factor against an anatomy that is not the patient's, a mirrored file or a scan that is not in millimetres says nothing of the face file's unit; and the teeth of a scan nobody confirmed as the patient's confirm nothing (Д-112) |
| Д-114 | dental-face 0.1.0.dev1: **a calibration is declared by a clinician alone and names the unit of the exported file** (`--calibration-declared-by clinician:ID --declared-unit mm`; millimetres alone in v1) - a closed list in the module and in its schema, so the platform's copy of the schema refuses any other. An id (a study's, a declarer's) holds at most one number of at most three digits. An index too long for any mesh is a refusal like any other, and nothing the package did not foresee prints a traceback (`failed: internal_error`). Corrects Д-90 («declared at import by a named person») and Д-110 (the rule of ids) | R4-02: any role could declare, a patient among them, and the declaration alone made millimetres. R4-13: the «role» was a free word - `solovei_ivan:clinician` put a name into the case document. R4-17: `face-2090-12` and `visit-90-12-01` passed as study ids. R4-14: an OBJ with an index of twenty-three digits ended in a traceback with the machine's paths |
| Д-115 | **The size of the marked region is checked** (R4-03). dental-face says how much of the fixed surface the marks cover (`region.surface_triangles`, `region.area_share`) and says in its notices that it does not check that the marks are the region they are named. The platform's `face_region` check passes only when the share is at most `face_region_max_share` - a tenth pending parameter, unset: no source says what share of a face is still «лоб і глабела» (measured on the synthetic head: 0.08 as marked there). Unset, the check is «не оцінено» | Brief 8: «Різні стани суміщаються лише за стабільними ділянками, названими з джерела; решта поверхні в реєстрацію не входить». The review multiplied the spheres' radii by ten (a slip of the unit): the «region» was the whole face, the fit registered - and was more stable than a forehead, so a floor on stability favoured it |
| Д-116 | **The contradictions of a face scan** (R4-04, R4-05). The side contradiction (a mirrored copy that fits better) has dental-face's own results as its sources - the registration and the face scans it rests on; the scan visit and its document are named in its codes and are no source. A new topic, `face_state`: two accepted results of one surface that say different states - both withheld (`withholds: result`), the state check failed with both states named, the pair stopped, until the clinician decides which result is not used | A face scan added to a case takes nothing of the teeth away: the review found every output that reads the scans' own links (the inventory across modalities among them) withheld by one mirrored face scan. And of two results that disagree, the first in the list decided the state |
| Д-117 | **dental-face registers a patient's scan in the clinic's shared ID table** (brief 4.4; R4-06): `dentalface import --ids IDS --case NAME [--date DAY]` takes the patient's ID by the case's name (or issues one, and says so), writes one row per scan (`face`, `face2` …), counts the day the person gives from the patient's anchor and writes only the days; its copy of the anchor rules is the fifth, held to the others by `tests/test_anchor_contract.py`. An id typed by hand is the synthetic path's alone (`--synthetic`). A face is not de-identified by this: what the import writes stays on the clinic computer like the tables. The platform refuses a dental-face result whose pseudonym is not the case's (`subject_of_another_case`) and reads the scan's day as the module's own date, compared with the declared one (П-17). **Deferred to phase 7** (hardening), and said so: the same comparison for the other modules' results. Their own synthetic examples carry their own pseudonyms (the phase 1a case is made of them), dental-ct's results carry none, and dental-tmj-mri's is no row of the table (its audit P2-06) - the rule needs a design of its own. `docs/phase2.md` said that a result under another pseudonym is refused; it never was, for any module - corrected | Brief 4.4: «Новий пакет скану обличчя реєструє дослідження в `ids.csv` за спільним контрактом і входить у `tests/test_anchor_contract.py`» - not built at `4a276ef`, with no decision that said so. Brief 4.3. The review brought a head made under `OTHERPT9` into the case `SYNTHPT1`: taken |
| Д-118 | **The cycles** (R4-07). Each simple loop is a cycle once (a walk through two loops is none of its own); its closure is measured at a frame of the loop itself that holds points, never at one beside it; and a cycle is **weighed** - lowers its edges when it does not close - only when every one of its edges is geometric by its own checks (`not_weighed:edge_not_geometric` otherwise: measured, shown, and of no consequence). Corrects Д-109 («measured at the points of the first frame of the loop that holds any») | The closure was read at the first frame by name on the two paths, which could lie off the loop - the review measured one at a mirrored visit's points. And a second registration of a face scan, approximate by nature, opened a cycle that took the geometric level from a scan's own registration with the CBCT: a loop cannot close better than its weakest edge, so it says nothing of the others |
| Д-119 | **A registration whose inputs do not hold places nothing** (R4-09). `face_inputs` needs the surfaces themselves in the case, as dental-face wrote them (an accepted view), beside the results that name them. A pair that fails the check is stopped (`face_inputs_failed`) and no confirmation is asked or taken on it; the scale it estimates is not read; the scene says why a face study is offered neither in place nor alone (`face_surface_not_held`) | The review brought a `face_scan.json` and a registration without `face.ply`: the inputs «passed», the link was placed, «Обличчя, зведене із зубами» was available while «Обличчя в 3D» said the surface was missing, and the scene listed the study without a word |
| Д-120 | **A registration that did not hold** (R4-10, R4-17) places nothing - its level is `semantic`, the page and the viewer say «суміщення не відбулося» with the module's reason, never a layer's level - and weighs nothing on its pair: it does not make the pair wait, asks no confirmation, and is no part of what a confirmation rests on (the decision's basis is the registrations that held; of a pair that holds none, its records). dental-face is asked for a registration again only while none holds. Takes back the rule of the first fix of 2026-12-02 («two registrations of one pair weigh at the worst») | A failed earlier attempt beside a good registration made the pair wait and asked the clinician about a side nothing put in doubt: a fit that did not settle is no evidence either way |
| Д-121 | **What the platform reads of a registration file** (R4-16). It keeps what the fit was made with (`params_sha256`, `mirror.ratio`, `fit.band_final`). It refuses a file that contradicts itself - by dental-face's own arithmetic, with the slack of the six decimals it writes: a verdict its two costs do not give, a cost of a copy that did not register, a residual of the points used beyond the band they were used within, a median above the p95, a share that is not its two counts', a stability that is no ratio; and, as bounds of the type, a factor no two units of length differ by (beyond 10⁴) and a shift that is no place of a head (beyond 10⁹). A residual's bound that is not below the band cannot fail: the fit check is then «не оцінено» (`bound_not_below_band`). **Known limit**: the parser holds a document's derived part to its observed part; that the observed part is the files' own is held by making the case again from its folder - the server does at its start and after every decision (Д-67). A document met without its folder is as trustworthy as whoever kept it | The review edited a registration file - the verdict against its own costs, negative residuals, a used share of 5, no point used - and each was accepted; and showed that a p95 bound above dental-face's band could never fail, so the check would read «passed» of nothing |
| Д-122 | **dental-face's phantom samples the teeth as another scanner would** (R4-12): of the package's own arch the face scan holds a second, coarser tessellation of the same crowns, its grid turned; of a given mesh, its vertices moved within its own triangles. The numbers of `docs/phase4.md` section 9 and of dental-face's README are measured again. Д-111 stands: the gate's «зуби іншої анатомії» that the control can *see* is another arch form; a scan with teeth missing is the case the control cannot see, now planted too (`other`) - and Д-112 is what follows from it | The retractor scan held the intraoral scan's own vertices, so the right arch fitted to zero: any other arch looked far worse than it would, the residuals said nothing, and a symmetric arch read «given fits better» at low noise |
| Д-123 | **The guard holds the three synthetic face surfaces itself** (R4-15): each by its path and its sha256, written in `scripts/guard_private_files.py`. Refines Д-110 («by their sha256 as dental-case's fixtures index lists them»): the index still lists them, and a repository test holds the guard, the index and the files to one another | A surface let through because a list names it would pass together with its own new line in that list, in one commit |
| Д-124 | **The mandible's state of a face study is the study's own, as of any other** (brief 5.3: «воно своє … у скані обличчя»): `unknown` until declared. It is not asked for in this version, because no output reads it (brief 5.8) - said as «не реалізовано в цій версії» (`read_by_no_output`), no longer as «не застосовно». Corrects Д-101 for the mandible's state; the dentition stage and the age stay not asked and «не застосовно» (no result of a face scan reads them) | The review: brief 5.3 lists the face scan among the studies that carry the mandible's position |
| Д-125 | The citation of Д-88 was checked against the PubMed record on 2026-12-02 (PMID 40360360: J Prosthet Dent 2026;135(3):484-504, published online 2025-05-12, DOI 10.1016/j.prosdent.2025.04.017; the abstract's numbers and words as quoted) | R4-17: the reviewer could not confirm the volume and pages from the record it read. Brief rule 4 |
