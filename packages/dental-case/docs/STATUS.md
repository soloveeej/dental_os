# dental-case — status

Read this first in a new session, after the repository's `CLAUDE.md` and `docs/architecture.md`. Then the brief
(`docs/brief/patient-avatar-prompt-v1.0.md`), `docs/decisions.md` and the latest gate record.

## Phase

- **Phase 0** (study and decisions, no code): closed 25.11.2026 — `docs/gates/phase-0.md`.
- **Phase 1a** (case schema and parser, five read-only adapters on the modules' own examples, synthetic patient
  generator, the test of every combination of modalities): **in progress** since 25.11.2026.

## What exists

- The package skeleton (`pyproject.toml`, `src/dentalcase/`), the approved glossary 0.1.0, the phase 0 records.
- Nothing reads module outputs yet.

## Open questions (all for the user)

- Р-4: who the regulatory consultant is and when. Р-7: phone model; whether a face scan with lip retractors is
  acceptable; the MetiSmile export formats the clinic uses. Р-10: Mac model and year, memory, acceptable time per
  case. Р-13: whether «Цифровий пацієнт» is the final product name.
- Severity values (S) of the hazards `PLT-H01…H18` — to be proposed at the phase 1a gate.
- The display-status vocabulary (brief 5.5: proposed by the engineer, approved by the user) — proposed with the
  adapters in phase 1a.
- Approval to read primary sources with WebFetch (literature of step 0b was checked from abstracts only).
- Contract change requests to the modules: ЗК-01…ЗК-17 (`docs/phase0/step0a-report.md`, section 3;
  `docs/decisions.md` for ЗК-17). None is sent yet: they go to the modules' own chats (Р-8).

## Next step

Phase 1a, in this order: the case document schema and the reference parser with the closed vocabulary of null
reasons; the module schema copies with the repository test; the five adapters on the modules' own examples (for
`dental-ct`, outputs of its phantom); the machine-readable capability matrix; the synthetic patient generator;
the test of every combination; the phase 1a gate with an independent review.

## Session log

- 2026-11-25: package skeleton, brief, phase 0 records (commit `case:`); `docs/architecture.md` (commit `root:`).
