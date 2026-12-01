# dental-case — status

Read this first in a new session, after the repository's `CLAUDE.md` and `docs/architecture.md`. Then the brief
(`docs/brief/patient-avatar-prompt-v1.0.md`), `docs/decisions.md` and the latest gate record.

## Phase

- **Phase 0** (study and decisions, no code): closed 25.11.2026 — `docs/gates/phase-0.md`.
- **Phase 1a** (case schema and parser, five read-only adapters, synthetic patient generator, every combination of
  modalities): closed 25.11.2026, confirmed by the user with П-1…П-7 accepted — `docs/gates/phase-1a.md`.
- **Phase 1b** (intake, orchestrator, roles, a page without network): closed 25.11.2026, confirmed by the user with
  П-8…П-15 accepted — `docs/gates/phase-1b.md`, design in `docs/phase1b.md`. Done 25.11: intake and its report
  (`intake.py`), roles (`roles.py`), the page (`page.py`), the clinician's declarations (`declare.py`), the derived
  manifest (`manifest.py`), the orchestrator (`orchestrate.py`), the locks (`locks.py`); the independent review
  (12 findings, 1 critical), its fixes, the re-check (10 new minor findings) and their fixes, among them case
  document 0.2.0 (the dentition stage per study).
- **Phase 2** (one coordinate system; the brief, section 12): design written 25.11 and revised 30.11
  (`docs/phase2.md`); П-16…П-18 accepted and every [PARAM] left unset under the user's standing instruction of 30.11
  (`docs/decisions.md`: gates close on their criteria, the independent review and its re-check). Done: step 1 (rigid
  transforms, the graph, the axis conventions, the parameter file), step 2 (the mandible state and the day of each
  study declared; case document 0.3.0; the photo's own days compared with the declaration), steps 3 and 4
  (`registration.py`, case document 0.4.0, the orchestrator's fusion step per scan visit,
  `scripts/make_phantom_scans.py` and the tests with the real dental-ct; decisions Д-1…Д-8, request ЗК-19), step 5
  (the page), the independent review (01.12, 30.11 in UTC: 4 critical, 8 major, 12 minor findings, 21 of 25
  mutations surviving) and its fixes (decisions Д-9…Д-20; every mutation a breakage now), the re-check of the fixes
  (01.12: 4 major and 8 minor new findings) and the variants of the brief's section 11 not yet planted (a small field
  of view, a tooth moved between the studies), all fixed (decisions Д-21…Д-30; 157 breakages), the second re-check
  (01.12: 1 major and 6 minor findings, 2 of its 9 mutations caught) and its fixes (decisions Д-31…Д-33: without its
  crown fit assessed the identity is not either; a registration's numbers withheld everywhere; «жоден зуб не
  суміщено»), the check of those fixes (01.12: no critical or major, 7 minor findings and 4 nits, 5 of its 12
  mutations caught) and its fixes (decisions Д-34…Д-40), and its re-check (01.12: no critical or major, 2 minor
  problems, 1 minor gap of the tests, 4 nits) and their fixes (decisions Д-41…Д-44), and a targeted re-check of
  those (01.12: no critical or major, a nit and a gap of the tests) and its fixes (decision Д-45; 190 breakages).
  Next: glossary 0.4.0 approved, the final runs on a copy of the final commit, and the gate record.

## What exists

- The case document: schema, parser, closed vocabularies, builder with a version store (`src/dentalcase/`).
- Adapters of dental-seg, dental-ct, dental-ceph, dental-tmj-mri, dental-photo; copies of their schemas held to the
  originals by `tests/test_case_contracts.py` in the repository.
- The capability matrix in machine form and its evaluation; the status map; validation records (empty); build
  profiles.
- The synthetic patient generator; module-output fixtures made by the modules (`scripts/make_module_fixtures.py`).
- Phase 1b: intake (a type from the content, one fate per file, batches, no original name in the report, the
  assistant's answers only with the clinician's confirmation), declarations (one source of truth, the stage and the
  age per study), the orchestrator (dental-ct `confirm-age` and `analyze --mode research` on phantom studies only,
  dental-ceph `measure`, dental-seg `predict --dentition` with a registered model; explicit states; idempotent;
  every CBCT of a case with a sign of a clinic study stopped), the page with the steps and their states.
- `docs/hazards-inherited.csv`: the 111 hazards of the module registers with the platform's control for each.
- Tests: see the latest gate record (`docs/gates/phase-1b.md`, "Commands and results").

## Open questions (all for the user)

- Р-4: who the regulatory consultant is and when. Р-7: phone model; whether a face scan with lip retractors is
  acceptable; the MetiSmile export formats the clinic uses. Р-10: Mac model and year, memory, acceptable time per
  case. Р-13: whether «Цифровий пацієнт» is the final product name.
- Approval to read primary sources with WebFetch (literature of step 0b was checked from abstracts only).
- Contract change requests to the modules: ЗК-01…ЗК-17 (`docs/phase0/step0a-report.md`, section 3;
  `docs/decisions.md` for ЗК-17). None is sent yet: they go to the modules' own chats (Р-8).

## Next step

Phase 2, the gate (6 of `docs/phase2.md`, "Order of work"): the final runs on a copy of the final commit, then
`docs/gates/phase-2.md` (the criteria, the planted faults, the measured numbers, the
breakages "N of N", the review and the re-check), glossary 0.4.0 approved under the instruction of 30.11. Still open
with the module chats: ЗК-01…ЗК-19, none sent (ЗК-18: a dental-ct command that checks a phantom record without
analysing the volume; ЗК-19: an STL scan's document as dental-ct can read it). dental-seg needs model weights to run
`predict` (none are in git): its step is `blocked: no_registered_model` until the user's registered weights are
there. The phase 2 tests run the real dental-ct: `DENTAL_CASE_PHASE2_CACHE=<folder>` keeps the made scans and cases
between runs (the deliberate breakages need it).

## Session log

- 2026-11-25: package skeleton, brief, phase 0 records (commit `case:`); `docs/architecture.md` (commit `root:`).
- 2026-11-25: phase 1a code and tests (commit `case:`), repository contract test (commit `root:`).
- 2026-11-25: independent review of phase 1a (15 findings); fixes (commit `case:`).
- 2026-11-25: re-check of the fixes (N1–N3 and four partial fixes); fixes (commit `case:`).
- 2026-11-25: phase 1a gate confirmed, П-1…П-7 accepted (`docs/decisions.md`); glossary 0.2.0 approved; hazard
  severities set; phase 1b design (commit `case:`).
- 2026-11-25: phase 1b - intake, roles (commit `case:` 94ff25f); the page, glossary 0.3.0 draft (commit `case:`).
- 2026-11-25: phase 1b - declarations, the derived manifest, the orchestrator; the independent review (12
  findings), its fixes, the re-check (10 findings) and their fixes; case document 0.2.0; 51 deliberate breakages;
  the gate record (commit `case:`); the orchestrator's commands in `docs/architecture.md` (commit `root:`).
- 2026-11-25: phase 1b gate confirmed, П-8…П-15 accepted (`docs/decisions.md`); glossary 0.3.0 approved
  (commit `case:`).
- 2026-11-25: phase 2 design (`docs/phase2.md`), proposals П-16…П-18 (commit `case:`).
- 2026-11-26: dental-ct's audit stages 2-6 changed its outputs; `ct_contract.yaml` 0.2.0 follows them (`validation`,
  `qa`, the fusion's `scan_inputs`, `numbering_proposal`, `numbering_not_assessed` optional where older files lack
  them; the scan-frame file's own format `planner_scan_frame.v1`), the adapter knows the new name, the dental-ct
  fixtures remade by the module (commit `case:` from the dental-ct session, as `tests/test_case_contracts.py` asks).
  The orchestrator reads dental-ct's phantom verdict from its analysis only (the planner files' and fusion.json's
  `qa` carry the orientation's status alone; with them every dental-ct step failed with a platform error). Not read
  yet: the new `validation` and `qa` blocks and the scan-frame file's `not_assessed` (its teeth without a scan crown
  or with another number) - the platform's to map.
- 2026-11-30: the user's standing instruction (finish to the end without asking; answer the open questions as is
  best; check everything): recorded with the answers to П-16…П-18 (`docs/decisions.md`, commit `case:` c5758fe);
  the root `CLAUDE.md` names dental-case (commit `root:` 03b2d6d); the phase 2 design revised after dental-ct's
  landing of 26.11.
- 2026-11-30: phase 2, step 1 - `frames.py`, `conventions.py`, `params.py` with `params.yaml` (commit `case:` 1bbccde).
- 2026-11-30: phase 2, step 2 - declarations 0.3 (the mandible state and the day of each study), case document
  0.3.0, the photo's own days (`module_dates`) and the `date` contradiction; glossary 0.4.0 draft (commit `case:`
  d5150ff).
- 2026-11-30: phase 2, steps 3 and 4 - the registration (observed, then derived), case document 0.4.0, the
  orchestrator's fusion step and run state 0.3, the intake's answer for a module result, the capability matrix in
  phase 2; the tests with the modules' own phantom scans (commit `case:` 3497c0b); step 5, the page, and 62
  breakages (commit `case:` 0a1aa39).
- 2026-12-01: phase 2, the independent review's fixes (Д-9…Д-20): pairs contradicted or waiting are not merged; the
  teeth dental-ct flags or limits capped, its withheld numbers neither placed nor compared; the time check; a
  below-plane tooth not assessed; one PLY per jaw; contract 0.3.0; the merge and the tooth inventory read the links;
  a stale case not shown; what a run starts from; the germ case and the visit of one jaw; the breakages remade for
  the new code (commit `case:`).
- 2026-12-01: phase 2, the re-check of the fixes (4 major, 8 minor findings) and the variants of section 11 not yet
  planted (a small field of view, a tooth moved between the studies), fixed (Д-21…Д-30; commit `case:` e5482b3).
- 2026-12-01: phase 2, the second re-check (1 major, 6 minor findings) and its fixes (Д-31…Д-33): the identity waits
  for its crown fit; a registration's numbers withheld in the comparison, the common teeth, the tooth map, the page
  and the registrations' contradictions alike; «жоден зуб не суміщено»; 11 new breakages (commit `case:`).
- 2026-12-01: phase 2, the check of the second re-check's fixes (7 minor findings, 4 nits) and its fixes (Д-34…Д-40):
  a withheld registration's checks name no tooth; a side contradiction found whatever withholds the numbers; a jaw
  dental-ct could not register stays a cause; «суміщено» and «не розміщено в 3D» in the tooth map, the inventory names
  what the map leaves out; a toothless jaw's level; the intake test's archives deterministic; 15 new breakages (commit
  `case:`).
- 2026-12-01: phase 2, the re-check of Д-34…Д-40 (2 minor problems, 1 minor gap, 4 nits) and its fixes (Д-41…Д-44):
  a toothless jaw's level in the merge's notices; the inventory alone reads the tooth map (matrix 0.3.0); the side
  contradiction needs no analysis of the CBCT; a registration with no tooth is nothing of the tooth map; 4 new
  breakages (commit `case:`).
- 2026-12-01: phase 2, the targeted re-check of Д-41…Д-44 (a nit, a gap of the tests) and its fixes (Д-45: the side
  contradiction of a registered jaw; tests and 3 breakages for the paths no test held) (commit `case:`).
