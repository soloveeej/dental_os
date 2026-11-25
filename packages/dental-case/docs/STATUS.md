# dental-case — status

Read this first in a new session, after the repository's `CLAUDE.md` and `docs/architecture.md`. Then the brief
(`docs/brief/patient-avatar-prompt-v1.0.md`), `docs/decisions.md` and the latest gate record.

## Phase

- **Phase 0** (study and decisions, no code): closed 25.11.2026 — `docs/gates/phase-0.md`.
- **Phase 1a** (case schema and parser, five read-only adapters, synthetic patient generator, every combination of
  modalities): closed 25.11.2026, confirmed by the user with П-1…П-7 accepted — `docs/gates/phase-1a.md`.
- **Phase 1b** (intake, orchestrator, roles, a page without network): **in progress** — design and order of work in
  `docs/phase1b.md`. Done 25.11: intake and its report (`intake.py`), roles (`roles.py`), the page (`page.py`).
  Next: the orchestrator (see "Next step").

## What exists

- The case document: schema, parser, closed vocabularies, builder with a version store (`src/dentalcase/`).
- Adapters of dental-seg, dental-ct, dental-ceph, dental-tmj-mri, dental-photo; copies of their schemas held to the
  originals by `tests/test_case_contracts.py` in the repository.
- The capability matrix in machine form and its evaluation; the status map; validation records (empty); build
  profiles.
- The synthetic patient generator; module-output fixtures made by the modules (`scripts/make_module_fixtures.py`).
- `docs/hazards-inherited.csv`: the 111 hazards of the module registers with the platform's control for each.
- Tests: `uv run pytest packages/dental-case/tests` → 153 passed (about 5 minutes: 15 059 synthetic cases);
  `uv run pytest tests` → 61 passed; `scripts/breakages_phase1a.py` → 12 of 12 deliberate breakages caught.

## Open questions (all for the user)

- Р-4: who the regulatory consultant is and when. Р-7: phone model; whether a face scan with lip retractors is
  acceptable; the MetiSmile export formats the clinic uses. Р-10: Mac model and year, memory, acceptable time per
  case. Р-13: whether «Цифровий пацієнт» is the final product name.
- Approval to read primary sources with WebFetch (literature of step 0b was checked from abstracts only).
- Contract change requests to the modules: ЗК-01…ЗК-17 (`docs/phase0/step0a-report.md`, section 3;
  `docs/decisions.md` for ЗК-17). None is sent yet: they go to the modules' own chats (Р-8).

## Next step

Phase 1b: the orchestrator (`docs/phase1b.md`, section 3), then the gate. Found on 25.11 and to be settled first:
dental-ct knows a phantom by the study id in its file name (`dentalct/ids.py`) and trusts its orientation by a
record next to the volume (`qa/orientation.py`), so the intake's renaming would make a phantom `unvalidated` and
its orientation unconfirmed. Options: the orchestrator passes `--study-id` and keeps a module's sidecar with its
volume (the intake must then group a volume with its record and label map), or dental-ct is asked for a way to
take the study kind and record explicitly (a contract change request to its chat). dental-seg needs model weights
to run `predict` (none are in git): its step is `blocked: no_registered_model` until the user's weights are there.
Glossary 0.3.0 is a draft: the 15 terms of the page and the intake report wait for approval at the 1b gate.

## Session log

- 2026-11-25: package skeleton, brief, phase 0 records (commit `case:`); `docs/architecture.md` (commit `root:`).
- 2026-11-25: phase 1a code and tests (commit `case:`), repository contract test (commit `root:`).
- 2026-11-25: independent review of phase 1a (15 findings); fixes (commit `case:`).
- 2026-11-25: re-check of the fixes (N1–N3 and four partial fixes); fixes (commit `case:`).
- 2026-11-25: phase 1a gate confirmed, П-1…П-7 accepted (`docs/decisions.md`); glossary 0.2.0 approved; hazard
  severities set; phase 1b design (commit `case:`).
- 2026-11-25: phase 1b - intake, roles (commit `case:` 94ff25f); the page, glossary 0.3.0 draft (commit `case:`).
- 2026-11-25: dental-ct's audit stages 2-5 changed its outputs; `ct_contract.yaml` 0.2.0 follows them (`validation`,
  `qa`, the fusion's `scan_inputs`, `numbering_proposal`, `numbering_not_assessed` optional where older files lack
  them; the scan-frame file's own format `planner_scan_frame.v1`), the adapter knows the new name, the dental-ct
  fixtures remade by the module (commit `case:` from the dental-ct session, as `tests/test_case_contracts.py` asks).
  Not read yet: the new `validation` and `qa` blocks and the scan-frame file's `not_assessed` (its teeth without a
  scan crown or with another number) - the platform's to map.
