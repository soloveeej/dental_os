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
