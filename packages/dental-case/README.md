# dental-case

The case document of the digital patient platform (working name «Цифровий пацієнт» / "Digital Patient").

**Research use only.** Personal, non-commercial (repository rules). It neither diagnoses nor prescribes:
every automatic result is a draft until the clinician confirms it.

## What it is

The platform brings the outputs of the analysis modules of this repository — `dental-seg`, `dental-ct`,
`dental-ceph`, `dental-tmj-mri`, `dental-photo` and, later, the face scan package `dental-face` — into one
versioned JSON document per case. The document refers to each module output by its file and sha256, never
rewrites it, and says for every output the platform can show either where it comes from or why it is not
assessed. Later phases add one coordinate system, the 3D avatar, the review queue, specialty lenses and the
target state (`docs/brief/patient-avatar-prompt-v1.0.md`, sections 5–7 and 12).

## Where things are

| What | Where |
| --- | --- |
| The brief (verbatim, v1.0) | `docs/brief/patient-avatar-prompt-v1.0.md` |
| State: phase, open questions, next step | `docs/STATUS.md` |
| Decision log | `docs/decisions.md` |
| Requirements (`PLT-*`) with tests and status | `docs/requirements.csv` |
| Hazards (`PLT-H*`) | `docs/hazards.csv` |
| Gate records | `docs/gates/` |
| Phase 0 reports (step 0a, step 0b; Ukrainian) | `docs/phase0/` |
| Planner parameters recorded as `pending` | `docs/planner-parameters-pending.md` |
| Glossary uk/en | `src/dentalcase/glossary.yaml` |

## Rules of this package

- Module outputs are read as files; no module code is imported. A module schema is used through a copy under
  `src/dentalcase/module_schemas/`, and a repository test compares every copy with the module's original.
- An unknown module, format, version or status value is refused, never guessed.
- `dental-ct` is always run with an explicit `--mode research`; clinic studies are not processed through
  `dental-ct` until its R-SEC-10 protocol register exists (decision Г-5).
- Every `null` carries a reason from a closed vocabulary; a missing finding never reads as normal.
- Synthetic data and open datasets only, until the user decides otherwise.

## Commands

```
uv sync --all-packages
uv run pytest packages/dental-case/tests
uv run pytest tests            # repository contracts, including the module schema copies
```
