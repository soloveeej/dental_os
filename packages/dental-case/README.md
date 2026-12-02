# dental-case

The case document of the digital patient platform (working name «Цифровий пацієнт» / "Digital Patient").

**Research use only.** Personal, non-commercial (repository rules). It neither diagnoses nor prescribes:
every automatic result is a draft until the clinician confirms it.

## What it is

The platform brings the outputs of the analysis modules of this repository — `dental-seg`, `dental-ct`,
`dental-ceph`, `dental-tmj-mri`, `dental-photo` and the face scan package `dental-face` — into one
versioned JSON document per case. The document refers to each module output by its file and sha256, never
rewrites it, and says for every output the platform can show either where it comes from or why it is not
assessed. Phase 2 placed the case in one coordinate system (`docs/phase2.md`: dental-ct's fusions of the scans with
the CBCT, their checks, the links and their levels, the tooth map). Phase 3 (`docs/phase3.md`) adds what the viewer
shows - the 3D scene of the reference CBCT, the modules' own words and how each checked its input, the confirmation
queue - and the clinician's decisions of the platform's level, served by `dentalcase serve` to the viewer
`apps/patient-viewer`. Phase 4 (`docs/phase4.md`) adds the face scan: dental-face's imported scans and its
registrations with the upper jaw's scan and between states, their checks, each scan's scale (never assumed), its link
to the avatar and the approximate layer the clinician turns on. A face scan is approximate at best in this version:
the platform never concludes from a fit whose teeth or whose face it sees - every face pair is the clinician's to
confirm (decision Д-112). Later phases add specialty lenses and the target state
(`docs/brief/patient-avatar-prompt-v1.0.md`, sections 5–7 and 12).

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
| The module hazards and the platform's control for each | `docs/hazards-inherited.csv` |

## The code

| Part | File |
| --- | --- |
| Case document schema; reference parser (`validate`, `load`, `case_sha256`) | `src/dentalcase/schemas/case.schema.json`, `case.py` |
| Closed vocabularies (null reasons, statuses, modalities, …) | `src/dentalcase/vocab.py` |
| Read-only adapters of the six modules; copies of their schemas | `adapters.py`, `module_schemas/` |
| dental-ct contract (format names, key sets; its v0.2 outputs have no schema) | `ct_contract.yaml` |
| Module review status → display status | `status_map.yaml` |
| Capability matrix (approved 25.11.2026) and its evaluation | `capabilities.yaml`, `capabilities.py` |
| Validation state of module versions (empty: nothing validated) | `validation_records.yaml` |
| Build profiles `personal_research`, `product` | `profiles.yaml` |
| Case builder, version store, `verify` (rebuild from the files and compare) | `build.py` |
| Synthetic patient generator | `synthetic.py` |
| Intake: a type from the content, one fate per file, the intake report (phase 1b) | `intake.py` |
| The clinician's declarations: the stage and the age at each study, the sex; one source of truth (phase 1b) | `declare.py` |
| The manifest, derived from the intake report, the run state and the declarations; `refresh` (phase 1b) | `manifest.py` |
| One run and one write of a case at a time: operating-system locks (phase 1b) | `locks.py` |
| The orchestrator: the modules' own commands per study, explicit states, idempotent (phase 1b) | `orchestrate.py` |
| Roles and permissions in the data model and the API (phase 1b) | `roles.py` |
| A page of the case without network (phase 1b) | `page.py` |
| Module-output fixtures, made by the modules (how: `tests/data/modules/fixtures.json`) | `scripts/make_module_fixtures.py` |
| Files for display: what the builder takes of dental-ct's reports and surfaces, the report's caveat sections (phase 3) | `views.py` |
| The confirmation queue: what the case waits for from the clinician, and with which tool (phase 3) | `confirmations.py` |
| The platform's review layer: the clinician's decisions, the hash-chained journal (phase 3) | `review.py` |
| What the 3D view draws and lists (phase 3) | `scene.py` |
| The viewer's local server on 127.0.0.1 and its access log; the command line (phase 3) | `serve.py`, `access_log.py`, `cli.py` |
| The face scan: dental-face's registrations observed and derived - checks, identity, side, level, each scan's scale, its link (phase 4) | `faces.py` |

A case folder holds the module files under names the intake gives them (`modules/<study>/<module>-<n>.json`,
`inputs/<study>/…`, `attachments/<study>-<n>.<ext>`) and the orchestrator gives what its runs wrote
(`modules/<study>/<module>-run-<n>.json`, the work under `runs/`), the intake report, `declarations.json`,
`run_state.json`, the derived `manifest.json` and `case.json`; earlier versions stay in `versions/<sha256>.json`;
`run.lock` and `case.lock` are the empty files of the locks. Phase 3 adds `views/<study>/…` (dental-ct's reports and
surfaces, named after their result), `review/journal.jsonl` with its head (the clinician's decisions) and
`access/log.jsonl` with its head (the server's requests). A face scan (phase 4) is dental-face's result under
`modules/<study>/dental-face-<n>.json` and the surface it names under `attachments/<study>-<n>.ply`.
`intake_private_mapping.csv` (original names) never leaves the clinic computer. After every intake, declaration and run the manifest and the case are made again.

```python
from dentalcase import declare, intake, orchestrate, roles
clinician = roles.Actor("clinician", "clin-01")
intake.intake("/tmp/inbox", "/tmp/case", {"case_id": "SYNTHPT1", "synthetic": True, "answers": {}}, clinician)
declare.declare("/tmp/case", clinician, dentition_stage={"cbct-1": "permanent"}, age_at_study={"cbct-1": (29, "years")})
doc = orchestrate.run("/tmp/case", clinician)       # the modules' CLIs beside this Python; run_state.json
```

```python
from dentalcase import synthetic, vocab
doc = synthetic.make_case("/tmp/case", vocab.MODALITIES, clinical="child")   # writes /tmp/case/case.json
[(o["output_id"], o.get("reason", o["assessment"])) for o in doc["outputs"]]
```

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
uv run python packages/dental-case/scripts/make_module_fixtures.py      # remake the committed fixtures
python3 packages/dental-case/scripts/make_inherited_hazards.py .         # remake docs/hazards-inherited.csv
python3 -I packages/dental-case/scripts/breakages_phase1a.py .           # deliberate breakages, all must be caught
python3 -I packages/dental-case/scripts/breakages_phase1b.py .           # the same for phase 1b (~40 minutes)
python3 -I packages/dental-case/scripts/breakages_phase2.py .            # the same for phase 2 (~1.5 hours; in a copy)
python3 -I packages/dental-case/scripts/breakages_phase3.py .            # the same for phase 3 (~1.5 hours; in a copy)
python3 -I packages/dental-case/scripts/breakages_phase4.py .            # the same for phase 4 (~1.5 hours; in a copy)
uv run python packages/dental-case/scripts/make_demo_case.py /tmp/demo   # a synthetic case to open in the viewer
uv run dentalcase serve /tmp/demo/case --viewer apps/patient-viewer/web --actor clinician:dr-demo
uv run dentalcase verify-logs /tmp/demo/case                             # the review journal and the access log
```

Every breakage script runs in a copy of the tree (docs/STATUS.md says how), never in the working tree; with
`--check` a script only looks for its texts and compiles each breakage - nothing is changed, nothing runs.

The fixture script runs the modules' own commands; its `dental-photo` part needs that package's environment
(`cd packages/dental-photo && uv venv && uv pip install -e ".[dev]"`).
