# Gate record — phase 1b (intake, declarations, orchestrator, roles, a page without network)

Status: **waiting for the user's confirmation.** Written 2026-11-25, after the independent review and its fixes.

## Criteria (approved with step 0b, `docs/gates/README.md`)

| Criterion | Evidence | Status |
| --- | --- | --- |
| Intake report: no file disappears (a test for every file type) | `tests/test_intake.py`: 18 sample files of 13 types (DICOM, NIfTI, NIfTI gz, binary and ASCII STL, PLY, OBJ, module outputs, other JSON, JPEG, PNG, TIFF, PDF, ZIP, unknown, empty, a duplicate) each get one fate and every file's bytes stay in the case folder; a module's own input files (dental-ct's phantom record and the anonymiser's sidecar, dental-ceph's landmarks) are known by their content; a part of a study joins only the study the answer names; no original name in the report | done |
| The orchestrator is idempotent (run twice → the same case) | `tests/test_orchestrate.py::test_a_second_run_runs_nothing_and_gives_the_same_case`: with the real dental-ct (`confirm-age`, `analyze --mode research` on its own phantom) and dental-ceph (`measure` on its own phantom), the second run starts no command and `case.json`, `run_state.json`, `manifest.json` stay the same byte for byte, with no new case version | done |
| PLT-RUN-02…04 with deliberate breakages | `scripts/breakages_phase1b.py`: RUNS of RUNS caught (list below) | done |
| A page shows what is there with its statuses, without network | `tests/test_page.py`: both languages, no external URL, script, style sheet or font; the steps of the processing with their states and reasons; a run older than the latest intake or declaration is marked; an attachment says «якість не перевірялась» | done |
| Independent review by a separate agent | below | REVIEW |
| The user's confirmation | — | **waiting** |

Commands and results (2026-11-25):

```
COMMANDS
```

## What runs in phase 1b

| Module | Step | In the synthetic case of the tests |
| --- | --- | --- |
| dental-ct | `confirm-age <volume> --by <clinician> --age <age> --study-id phantom:<study>`, then `analyze --image --labels --study-id phantom:<study> --out --no-figures --mode research` | done: the module trusts the orientation by its own record beside the renamed volume (`consistent`), and its dentition check reads the age as the doctor's (`029Y`, source `doctor`) |
| dental-ceph | `measure <landmarks> --out` | done |
| dental-seg | `predict <scans> --out --dentition <stage> --checkpoint <model>` | not run: no registered weights here (`no_registered_model`); the command checked with a stand-in |
| dental-tmj-mri, dental-photo | — | not run from raw data in phase 1b (`not_implemented_in_this_version`); their outputs come in through the intake |

## Deliberate breakages (`python3 -I packages/dental-case/scripts/breakages_phase1b.py .`)

BREAKAGES

## Engineering choices for the user (proposals П-8…П-14)

PROPOSALS

## Limits of phase 1b

LIMITS

## Independent review

REVIEWDETAIL
