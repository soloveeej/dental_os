# Gate record — phase 1b (intake, declarations, orchestrator, roles, a page without network)

Status: **closed — confirmed by the user on 2026-11-25, with proposals П-8…П-15 accepted (`docs/decisions.md`).**
Written 2026-11-25, after the independent review, its fixes and the re-check of the fixes.

## Criteria (approved with step 0b, `docs/gates/README.md`)

| Criterion | Evidence | Status |
| --- | --- | --- |
| Intake report: no file disappears (a test for every file type) | `tests/test_intake.py`: 18 sample files of 13 types (DICOM, NIfTI, NIfTI gz, binary and ASCII STL, PLY, OBJ, module outputs, other JSON, JPEG, PNG, TIFF, PDF, ZIP, unknown, empty, a duplicate) each get one fate and every file's bytes stay in the case folder; a module's own input files are known by their content; a later intake into the case keeps every earlier file, name and number; no original name in the report | done |
| The orchestrator is idempotent (run twice → the same case) | `tests/test_orchestrate.py::test_a_second_run_runs_nothing_and_gives_the_same_case`: with the real dental-ct (`confirm-age`, `analyze --mode research` on its own phantom) and dental-ceph (`measure` on its own phantom), the second run starts no command; `case.json`, `run_state.json`, `manifest.json` stay byte for byte and no case version is added | done |
| PLT-RUN-02…04 with deliberate breakages | `scripts/breakages_phase1b.py`: 51 of 51 caught (list below), 16 of them for PLT-RUN-02…04; phase 1a's breakages on the same code: 12 of 12 caught | done |
| A page shows what is there with its statuses, without network | `tests/test_page.py`, `tests/test_orchestrate.py`: both languages, no external URL, script, style sheet or font; the steps with states and reasons in glossary words; a run older than the latest intake or declaration is marked, and a case that still holds its results is refused; an attachment says «якість не перевірялась»; only an actor who may view the case | done |
| Independent review by a separate agent | below: 12 findings (1 critical, 4 major), fixed; the re-check of the fixes found them fixed (three partly) and 10 new minor ones, fixed too | done |
| The user's confirmation | `docs/decisions.md`, 2026-11-25 | done |

Commands and results (2026-11-25, on the final code, after rebasing it onto `main` @ `799975a`, which brought the
other chats' commits of that day: dental-photo 0.3.0, dental-ceph 0.11.0.dev30, dental-seg D-90 and D-91,
dental-tmj-mri audit section 10):

```
uv run pytest packages/dental-case/tests -q                     ->  251 passed in 385.89s (0:06:25)
uv run pytest tests -q                                          ->  81 passed, 128 warnings in 192.58s (0:03:12)
python3 -I packages/dental-case/scripts/breakages_phase1a.py .  ->  12 of 12 caught
python3 -I packages/dental-case/scripts/breakages_phase1b.py .  ->  51 of 51 caught
```

The 128 warnings come from the repository's other tests (`uv run pytest tests -q --deselect
tests/test_case_contracts.py` -> 65 passed, 16 deselected, 128 warnings); the 16 contract tests pass with `-W
error::DeprecationWarning`. Other packages' tests were not run: these commits change no other package.

One breakage of the list, «a file of identifiers is taken into the case», was caught in that run only by the syntax
error its own text made (`1 error`): its text cut a comment in two. The text was corrected, the breakage run again
alone (`breakages_phase1b.py . "a file of identifiers"`) and caught by
`test_intake.py::test_a_table_of_identifiers_or_a_text_with_one_never_enters_the_case` (`1 failed, 178 passed, 1
deselected`, the row below); both breakage scripts now refuse a breakage that does not compile, and all 63 do.

## What runs in phase 1b

| Module | Step | In the synthetic case of the tests |
| --- | --- | --- |
| dental-ct | `confirm-age <volume> --by <clinician> --age <age> --study-id phantom:<study>`, then `analyze --image --labels --study-id phantom:<study> --out --no-figures --mode research` | done with the module's own phantom: dental-ct trusts the orientation by its own record beside the renamed volume (`consistent`) and its dentition check reads the age as the doctor's (`029Y`, source `doctor`). With another phantom's record: dental-ct runs, finds the record not holding, and nothing enters the case |
| dental-ceph | `measure <landmarks> --out` | done |
| dental-seg | `predict <scans named <pseudonym>_<jaw>> --out --dentition <stage> --checkpoint <model>` | not run: no registered weights here (`no_registered_model`); the command and the scan names checked with a stand-in and against dental-seg's own scan id rule |
| dental-tmj-mri, dental-photo | — | not run from raw data in phase 1b (`not_implemented_in_this_version`); their outputs come in through the intake |

## Deliberate breakages (`python3 -I packages/dental-case/scripts/breakages_phase1b.py .`)

Each breakage is applied to the source, the fast suite runs (stopping at the first failure), and the file is
restored; on the final code of 2026-11-25:

| Breakage | Caught by the fast suite |
| --- | --- |
| PLT-RUN-02: dental-ct commands made without --mode research | caught: `1 failed, 183 passed, 1 deselected` |
| PLT-RUN-02: the guard lets another mode start | caught: `1 failed, 200 passed, 1 deselected` |
| PLT-RUN-02: the guard lets an option the platform does not use through | caught: `1 failed, 200 passed, 1 deselected` |
| PLT-RUN-03: a study that may be the clinic's is planned to run | caught: `1 failed, 194 passed, 1 deselected` |
| PLT-RUN-03: the anonymiser's sidecar in the study is not looked at | caught: `1 failed, 195 passed, 1 deselected` |
| PLT-RUN-03: the clinic marks of the case are not looked at | caught: `1 failed, 195 passed, 1 deselected` |
| PLT-RUN-03: a name of the anonymiser is not marked | caught: `1 failed, 170 passed, 1 deselected` |
| PLT-RUN-03: the guard lets dental-ct run off a phantom | caught: `1 failed, 200 passed, 1 deselected` |
| PLT-RUN-03: results of a phantom whose record did not hold are taken | caught: `1 failed, 183 passed, 1 deselected` |
| PLT-RUN-04: dental-ct runs without the declarations | caught: `1 failed, 190 passed, 1 deselected` |
| PLT-RUN-04: dental-seg runs without the declarations | caught: `1 failed, 192 passed, 1 deselected` |
| PLT-RUN-04: the stage does not reach dental-seg | caught: `1 failed, 191 passed, 1 deselected` |
| PLT-RUN-04: the age does not reach dental-ct | caught: `1 failed, 187 passed, 1 deselected` |
| PLT-RUN-04: one dentition stage read for every study | caught: `1 failed, 111 passed, 1 deselected` |
| PLT-RUN-04: dental-seg gets a scan name it does not take | caught: `1 failed, 191 passed, 1 deselected` |
| PLT-RUN-04: every visit of a case gets the same scan id | caught: `1 failed, 204 passed, 1 deselected` |
| PLT-RUN-01: every step runs again | caught: `1 failed, 185 passed, 1 deselected` |
| PLT-RUN-01: a step whose input changed after its run is kept | caught: `1 failed, 218 passed, 1 deselected` |
| PLT-RUN-01: a new version of a module does not run its step again | caught: `1 failed, 205 passed, 1 deselected` |
| PLT-RUN-01: one step's failure stops the run | caught: `1 failed, 201 passed, 1 deselected` |
| PLT-RUN-01: results of a step that no longer holds stay | caught: `1 failed, 207 passed, 1 deselected` |
| PLT-RUN-01: results the platform did not accept make a step done | caught: `1 failed, 203 passed, 1 deselected` |
| PLT-RUN-01: a kept step is not read again by the platform as it is now | caught: `1 failed, 203 passed, 1 deselected` |
| a run made from other inputs counts | caught: `1 failed, 152 passed, 1 deselected` |
| an input changed since the intake is run | caught: `1 failed, 211 passed, 1 deselected` |
| a record beside the result is taken as a result | caught: `1 failed, 193 passed, 1 deselected` |
| module messages kept without the privacy screen | caught: `1 failed, 212 passed, 1 deselected` |
| paths of the machine kept in module messages | caught: `1 failed, 212 passed, 1 deselected` |
| a module outside the profile runs | caught: `1 failed, 213 passed, 1 deselected` |
| two runs or writes of one case at once | caught: `1 failed, 86 passed, 1 deselected` |
| a write gives up at once instead of waiting for a short one | caught: `1 failed, 86 passed, 1 deselected` |
| any role may run | caught: `1 failed, 214 passed, 1 deselected` |
| a damaged intake report is run | caught: `1 failed, 217 passed, 1 deselected` |
| a damaged run state is read | caught: `1 failed, 216 passed, 1 deselected` |
| PLT-ING-01: module inputs not known by their content | caught: `1 failed, 145 passed, 1 deselected` |
| PLT-ING-01: a second intake starts the case anew | caught: `1 failed, 161 passed, 1 deselected` |
| a part of a study joins a study nobody named | caught: `1 failed, 174 passed, 1 deselected` |
| the first file by name takes a contested study | caught: `1 failed, 175 passed, 1 deselected` |
| PLT-ING-01: a settled question leaves pending/ before the report is stored | caught: `1 failed, 176 passed, 1 deselected` |
| an answer that settles nothing is dropped | caught: `1 failed, 177 passed, 1 deselected` |
| a file of identifiers is taken into the case | caught: `1 failed, 178 passed, 1 deselected` |
| a result of a clinic study does not mark the case | caught: `1 failed, 182 passed, 1 deselected` |
| an assistant's answer counts without the clinician | caught: `1 failed, 163 passed, 1 deselected` |
| an assistant's declaration counts without the clinician | caught: `1 failed, 134 passed, 1 deselected` |
| an edited declarations file is read | caught: `1 failed, 146 passed, 1 deselected` |
| a declaration leaves the stored case as it was | caught: `1 failed, 145 passed, 1 deselected` |
| verify trusts a manifest its sources no longer say | caught: `1 failed, 153 passed, 1 deselected` |
| an actor id may be a name | caught: `1 failed, 151 passed, 1 deselected` |
| the page shows a case older than its folder | caught: `1 failed, 189 passed, 1 deselected` |
| the page shows the case to anyone | caught: `1 failed, 189 passed, 1 deselected` |
| the page shows a case its folder does not stand behind | caught: `1 failed, 153 passed, 1 deselected` |

## Independent review (2026-11-25) and what was done

A separate agent that wrote none of the code reviewed phase 1b read-only, on copies of the repository: it ran the
fast suite (216 passed), the combination test (passed), the repository tests (68 passed) and the 28 breakages of
that day (28 of 28 caught), and reproduced its findings with scripts. Every finding below was fixed; the tests and
breakages named are new or changed.

| No. | Finding | Severity | Fix |
| --- | --- | --- | --- |
| 1 | PLT-RUN-03 could be bypassed: a clinic-named volume, the record of another phantom and the anonymiser's sidecar left unanswered ran through dental-ct as a phantom (the renaming removed the name dental-ct refuses), and its analysis entered the case; the documents said "nothing becomes more trusted" | critical | the intake marks a file named like an anonymiser ID (`anonymiser_name`, the name not kept); any such mark or the anonymiser's sidecar anywhere in the case stops every CBCT before any command; the results of a study whose record dental-ct did not find holding never enter the case and its work folder goes (`phantom_record_not_held`; real-module test with another phantom's record); the limit that stays (dental-ct cannot be asked to check a record before analysing) is stated and requested from its chat (ЗК-18) |
| 2 | A second intake into a case silently dropped the first one's files and overwrote their bytes | major | the intake is additive: a later batch keeps every earlier file, name, number and byte; a file the case holds already is a duplicate; an answer may settle an earlier question; the mapping grows |
| 3 | After a declaration the stored case still looked current, `verify` agreed, and the page's notice was false | major | every intake, declaration and run makes the manifest and the case again (`manifest.refresh`); `verify` names a stored manifest the sources no longer say; the page refuses a case that still holds the results of an outdated run |
| 4 | The dental-seg step could never succeed with the real module: scans staged as `scan-1.stl`, not a scan id `<ID>_upper|lower` | major | the jaw is part of the intake role; scans are staged as `<case pseudonym>_<jaw>`; a repository test holds the names to dental-seg's own `check_scan_id` |
| 5 | One dentition stage per case: a child's scan of an earlier year would be told `--dentition permanent` | major | the stage is declared per study (case document 0.2.0); contradictions and withheld numbers are found study by study; dental-seg gets the stage of its study |
| 6 | Module messages: only stderr kept (dental-ct and dental-ceph write to stdout), and a traceback kept paths of the machine | minor | both streams kept, every absolute path replaced by `<path>` before the privacy screen |
| 7 | Input checks: the case id was not checked; a case folder inside the inbox took the private mapping in; `by` in a declarations file escaped the five-digit rule; `$` let a trailing newline through | minor | a case id must be a pseudonym; the inbox and the case folder must lie apart; one id rule (`roles.valid_id`) everywhere; whole-string matches |
| 8 | The guard against another mode could be fooled by argparse abbreviations (`--mod clinical`) | minor | the guard lets through only the options the platform's commands use; a repository test reads which dental-ct commands take a mode and that every option exists |
| 9 | The work folder of a step that no longer holds stayed (copied volumes, outputs, the clinician's id in dental-ct's age record) | minor | the work folder leaves with the results |
| 10 | Robustness: a leftover `case.lock` stopped every run after its steps; a step whose results the platform rejected was `done`; a stale `run.lock` could be taken by two runs; a file could change between its hash and its copy; a new module version never re-ran a step | minor | operating-system locks that end with their process; `failed` with `results_not_accepted` (the rejection codes stay in the case); the hashed bytes are the bytes stored; the module's version is part of a step's key |
| 11 | Roles: reading the case checked no actor; an assistant answered intake questions alone, and the report did not say who answered | minor | the page requires `view_case`; an assistant's answers count only with the clinician's confirmation and every settled entry says who stands behind it; the documents now say which calls take an actor |
| 12 | Glossary: «прочитано» reads as a clinician's reading; «не запускається» reads as a malfunction; empty column headings; intake reasons shown as codes | minor | «прийнято платформою»; «зупинено правилом платформи»; three column headings; the five intake reasons in words (all proposed) |

Re-check of the fixes (the same agent, read-only, on a snapshot of the fixed tree; it ran the fast suite, 238
passed, the repository tests, 70 passed, and 9 of the then 43 breakages, all caught): findings 1, 4–9, 11 and 12
fixed; 2, 3 and 10 fixed with new edge cases; ten new minor findings, all fixed since:

| No. | Re-check finding | Fix |
| --- | --- | --- |
| N1 | An intake stopped half-way after settling an earlier question left the stored report pointing at a pending file that had been moved | the file is copied to its place and leaves `pending/` only after the new report is stored; the mapping drops the rows of a batch never stored (test: a failing report write) |
| N2 | A refresh that could not write (another write holding the case) left the case stale while the page showed it | a write waits up to 30 s for another one; when it still cannot write, the source is kept, `verify` names the case stale and the page made from the folder refuses it (test) |
| N3 | An answer for a file already placed was dropped silently | listed in the report (`answers_not_applied`: `already_settled`, `no_such_file`); a placed file is not moved (stated as a limit) |
| N4 | The private mapping kept the pending path of a file settled later | the mapping follows the file to its place |
| N5 | A module's result of a clinic study left no mark; an `ids.csv` in the inbox was kept in the case folder's quarantine | the result marks the case (`clinic_result`); a table of the clinic's identifiers (the guard's names, a header naming a person) or a text with a date or long number is listed but never taken into the case (`refused`); both are signs that stop every CBCT |
| N6 | The path screen kept what followed a space in a path | an absolute path and the rest of its line up to a quote are replaced |
| N7 | Every visit of a case got the same dental-seg scan id | the visit's number from the second scan study on (`_upper2`); the contract test checks such ids too |
| N8 | The post-run block reused «без протоколу не обробляється», false there (dental-ct did analyse) | its own reason, «модуль не підтвердив, що це фантом: його результату в кейсі немає» |
| N9 | A kept step stayed `failed` if a newer platform accepted its results | a kept step's results are read again by the platform as it is now (test with the adapters changed and back) |
| N10 | The limit text left out a record made by hand for a clinic volume's own voxels | stated in phase1b.md §3, PLT-H18 and here |

## Proposals for the user (П-8…П-15, `docs/decisions.md`): all accepted on 2026-11-25

| No. | Proposal |
| --- | --- |
| П-8 | Step states: the brief's six and «зупинено правилом платформи» (`blocked`) |
| П-9 | dental-ct on a phantom through `--study-id`, its own record and `confirm-age`, without changing dental-ct; the residual of ЗК-18 accepted for the synthetic-only phase 1b |
| П-10 | Any sign of clinic data in a case (an anonymiser's name, its sidecar, an identifier table, a module's result of a clinic study) stops every CBCT of that case, a genuine phantom included |
| П-11 | dental-seg and dental-ct run only with both the stage and the age declared at their study |
| П-12 | The dentition stage per study (case document 0.2.0) |
| П-13 | In phase 1b dental-tmj-mri and dental-photo come in only through their outputs; a cephalogram image without landmarks waits; a DICOM CBCT is never run |
| П-14 | Glossary 0.3.0: 50 proposed terms |
| П-15 | An assistant's answer to an intake question counts only with the clinician's confirmation |

## Read with the eyes of five specialists (brief, section 13)

| Who | Would object to | What changed | What stays |
| --- | --- | --- | --- |
| Orthodontist | one dentition stage per case, which would tell dental-seg that a child's earlier scan is permanent; segmentation that cannot be judged | the stage and the age are declared per study, and a numbering step waits for both at its own study | dental-seg's real run is not shown (no registered weights); its quality is judged when the weights are there |
| Implant surgeon | a CBCT analysed outside the clinic's protocol; an orientation trusted from a renamed file | dental-ct runs on phantom studies only, in research mode, with its own record beside the volume; its result enters the case only when dental-ct found the record holding | no clinic CBCT runs until dental-ct's R-SEC-10 register exists (Г-5); ЗК-18 |
| Prosthodontist | scans of two visits or two jaws mixed up | the jaw is part of the intake role, the visit part of the scan id | occlusal values stay not assessed, with their reason: dental-seg's occlusion phases are not built |
| 3D registration engineer | frames and transforms made or changed on the way | none are made: the orchestrator stores the modules' outputs unchanged | frames and transforms are phase 2 |
| Regulatory specialist | who stands behind a declaration or an answer; what ran, with which version; identifiers in module messages | every declaration and answer names the clinician (an assistant's only with the clinician's confirmation); each step keeps its module, version, commands and inputs; module messages lose machine paths and pass the privacy screen | no audit log of a service, no accounts, no background runs yet; the content of attachments and the metadata of photos are not screened |

## Limits of phase 1b

- dental-seg's real run is not shown: no registered weights are here (brief rule 9). Its command, its stage and its
  scan names are checked; whether its predict accepts a whole study folder as the platform lays it out is checked
  when the user's registered model is there.
- dental-ct cannot be asked to check a phantom record without analysing the volume (ЗК-18): a clinic volume stripped
  of every sign and given another phantom's record is analysed on the clinic computer before the record is found
  not holding; nothing of it enters the case. A record made by hand for a clinic volume's own voxels would pass
  dental-ct's check (dental-ct writes such records only for its own synthetic volumes).
- A file placed in a study is not moved by a later answer: a study given by mistake is corrected in a new case
  folder in phase 1b.
- The content of attachments (PDF, images) and the metadata of photos are not screened: phase 1b takes synthetic
  cases only; removing file metadata at intake comes with the face scan and the clinic's data (brief, section 8).
- A run is synchronous; running in the background with progress comes with the service.
- A DICOM series needs one answer per file; grouping a series is a later phase (a DICOM CBCT is never run in 1b).
- The intake takes synthetic cases only; de-identification by the modules' commands comes with clinic data, after
  the user's decision.
- Locks are `fcntl` locks: the clinic's Mac and Linux.
