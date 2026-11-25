# dental-case — status

Read this first in a new session, after the repository's `CLAUDE.md` and `docs/architecture.md`. Then the brief
(`docs/brief/patient-avatar-prompt-v1.0.md`), `docs/decisions.md` and the latest gate record.

## Phase

- **Phase 0** (study and decisions, no code): closed 25.11.2026 — `docs/gates/phase-0.md`.
- **Phase 1a** (case schema and parser, five read-only adapters on the modules' own examples, synthetic patient
  generator, the test of every combination of modalities): code and tests done 25.11.2026; independent review
  (15 findings) and its re-check (one new major finding, two minor) done and fixed the same day; **gate open** —
  the user's confirmation (`docs/gates/phase-1a.md`).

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
- Proposals П-1…П-7 of the phase 1a gate (`docs/gates/phase-1a.md`): the display statuses, glossary 0.2.0 (95
  proposed terms), the frontal photo rule, the reading of «без прикусу», the hazard severities, numbers withheld
  instead of the whole output, two rows of the «Сьогодні» column the platform cannot follow yet.
- Approval to read primary sources with WebFetch (literature of step 0b was checked from abstracts only).
- Contract change requests to the modules: ЗК-01…ЗК-17 (`docs/phase0/step0a-report.md`, section 3;
  `docs/decisions.md` for ЗК-17). None is sent yet: they go to the modules' own chats (Р-8).

## Next step

The phase 1a gate: the user's confirmation of the gate and of П-1…П-7. Then phase 1b (intake report, orchestrator with `--mode research` for dental-ct, roles in the data
model, a page that shows the case without network).

## Session log

- 2026-11-25: package skeleton, brief, phase 0 records (commit `case:`); `docs/architecture.md` (commit `root:`).
- 2026-11-25: phase 1a code and tests (commit `case:`), repository contract test (commit `root:`).
- 2026-11-25: independent review of phase 1a (15 findings); fixes (commit `case:`).
- 2026-11-25: re-check of the fixes (N1–N3 and four partial fixes); fixes (commit `case:`).
