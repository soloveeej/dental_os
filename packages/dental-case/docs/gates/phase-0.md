# Gate record — phase 0 (study and decisions, no code)

Repository snapshot: `main` @ `460fc74` (checked 24.11.2026 and 25.11.2026).

| Criterion (brief, section 12, step 0) | Evidence | Status |
| --- | --- | --- |
| 0a: inventory of the actual contracts of the five modules, from code | `docs/phase0/step0a-report.md`, section 1 (file and line references) | done 24.11.2026 |
| 0a: discrepancies with section 2 of the brief | step 0a report, section 2 | done |
| 0a: gaps that block the integration; contract change requests | step 0a report, section 3 (ЗК-01…ЗК-16); ЗК-17 added 25.11 (`docs/decisions.md`) | done |
| 0a: conflicts with existing rules, with options | step 0a report, section 4 (Г-1…Г-8) | done; the user chose (а) for all, 25.11.2026 |
| 0a: the questions of section 14 | step 0a report, section 5; answers in `docs/decisions.md` | answered except Р-4, Р-7 (part), Р-10, Р-13 (product name) |
| 0b: literature check with sources | step 0b, section 2 | **partial**: from abstracts and search snippets only; primary sources not read (WebFetch needs the user's approval) |
| 0b: requirements map, hazard register, decision log, glossary draft | `docs/requirements.csv`, `docs/hazards.csv`, `docs/decisions.md`, `src/dentalcase/glossary.yaml` | done; hazard severities not yet proposed |
| 0b: architecture with alternatives, names, place in the dependency graph | step 0b, section 3; `docs/architecture.md` (`root:` change) | done |
| 0b: capability matrix | step 0b, section 6 | done (machine-readable form in phase 1a) |
| 0b: gate criteria; plan with estimates | `docs/gates/README.md`; step 0b, section 10 | done |
| Independent review by a separate agent (brief, section 11) | — | **not done** for phase 0 |
| The user's confirmation | message of 25.11.2026, 00:38: «+» | confirmed |

Commands run in phase 0 (24.11.2026): `uv sync --all-packages --locked` → exit 0; `uv run pytest tests -q` →
`47 passed`. Package tests, `check-config` of the modules and mutation sets: not run.
