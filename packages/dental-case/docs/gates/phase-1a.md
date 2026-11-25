# Gate record — phase 1a (case document, adapters, synthetic patient, every combination)

Status: **closed — confirmed by the user on 2026-11-25, with proposals П-1…П-7 accepted (`docs/decisions.md`).**
Written 2026-11-25; updated after the review and after its re-check the same day.

## Criteria (approved with step 0b, `docs/gates/README.md`)

| Criterion | Evidence | Status |
| --- | --- | --- |
| Case schema and reference parser | `src/dentalcase/schemas/case.schema.json` (JSON Schema 2020-12, every object closed), `case.py`: the schema; nulls and their reasons; references; the validation list against the accepted module versions; the version chain; and, by default, the derived parts (validation states, contradictions, outputs) derived again and compared; `tests/test_case.py`, `tests/test_vocab_schema.py` | done |
| Every null has a reason from a closed list | `vocab.NULL_REASONS` (13 reasons) = the schema enum; a study without a declared age is a null with its reason | done |
| Inputs immutable, a new input is a new version | `build.write`: earlier versions kept as `versions/<sha256>.json` (the name is the sha256 of the bytes), never overwritten; atomic writes; one writer at a time (lock file); `build.changed_inputs`; `build.verify` rebuilds the case from its manifest and files; `tests/test_build.py` | done (nothing depends on a case yet: views and reports come with 1b) |
| Five adapters on the modules' own examples | `adapters.py`: dental-seg 2.0.0-draft.5 (the module's current draft; draft.4 refused), dental-ct (`ct_analysis.v0.2`, `ct_fusion.v0.2`, three `planner_export.v1` variants; key sets and nested keys in `ct_contract.yaml`), dental-ceph 1.21, dental-tmj-mri findings 0.12.0 and flags 0.5.0, dental-photo 1.1.0; every fixture accepted; 30 changed-file cases refused with their codes, a non-JSON file and another module's file refused for each module, dental-ct's own block rule, the photo rules (`tests/test_adapters.py`); the modules' own examples and newly regenerated outputs accepted (`tests/test_case_contracts.py`) | done |
| The status table complete | `status_map.yaml`: every review status of every module schema equals the table; dental-ct statuses read from its code (root test) | done; **the display vocabulary is proposed (П-1)** |
| All 63 combinations × sub-variant rows give a valid case | `tests/test_combinations.py`: 14 996 cases (63 combinations × every value of the rows that apply × four states of the declarations) and the 63 combinations with a damaged file, each valid and derived again, with the invariants of the test (mode, notices, withheld numbers, blocks on outputs, only the platform's or the modules' codes); every reason but the clinician's rejection reached (that one: `tests/test_capabilities.py`) | done |
| Synthetic generator with every variant | `synthetic.py`: jaws, bite registration, declarations (none, adult, child, stage without age), dental-ct (research, clinical mode, blocked orientation, small field), cephalogram (age, no age), photos (all, intraoral only, extraoral only, none: the module's failed result), face-scan states, attachments, a damaged file | **partial**: the matrix rows are covered; the synthetic adult is one person only where the modules state it (29, female); module pseudonyms and tooth sets differ between the modules' examples; the geometric variants of brief section 11 come with phase 2 |
| Privacy guard | `tests/test_privacy.py`: the repository guard over every file of the package; intake names only; the anonymisers' pseudonyms pass as they are, and any other module identifier holding a date, five digits in a row or a space is refused and repeated nowhere; codes screened the same way; the package prints and logs nothing | done; **a name without digits is not caught** (as the repository guard: «Not caught: a surname or a card number alone») |
| Profile test | `profiles.yaml`, `tests/test_profiles.py`: `personal_research` has every module and the face scan; `product` is not assembled until the user decides; dental-ceph, dental-tmj-mri and the face scan never in it; in `product` a result is refused unless its module is listed and every model it names (or does not name) is one of the profile's models; no attachment of unknown kind | done |
| Independent review by a separate agent | below | done, with a re-check of the fixes |
| The user's confirmation | `docs/decisions.md`, 2026-11-25 | done |

Commands and results (2026-11-25, after the fixes of the re-check):

```
uv run pytest packages/dental-case/tests -q                     ->  153 passed in 304.13s
uv run pytest tests -q                                          ->  61 passed, 128 warnings in 120.91s
python3 -I packages/dental-case/scripts/breakages_phase1a.py .  ->  12 of 12 caught
```

The 128 warnings come from the existing repository tests (47 passed, 128 warnings when run alone); the 14
contract tests pass with `-W error::DeprecationWarning`. Other packages' tests were not run: no other package
changed.

## What the platform shows in phase 1a

For every row of the capability matrix the case says either `available` (sources, the strictest review, the
validation state, the mode, the modules' blocks verbatim, the numbers the platform withholds, notices) or
`not_assessed` with one reason and the codes behind it. The checks, in order: data missing → no module → the
module cannot yet → a later platform phase → a module file the platform did not accept → no result of the needed
kind → the module refused → the clinician rejected → the module withheld its whole result → a needed photo view is
missing → the module has no model for such data yet (only synthetic results shown) → an unresolved contradiction
on the result. Tooth numbers are withheld (`numbers_withheld`) without the clinician's dentition stage and age;
everything else of the output is shown. The clinical view is empty: no module version is validated.

## Engineering choices, for the user to see

1. **Conservative outputs.** An output is shown only when every result it rests on is usable. A file of a
   modality the platform did not accept hides every output of that modality (it may be the newer result). One
   blocked jaw hides the crowns of both jaws; per-jaw and per-layer display comes with phase 3.
2. **The module's own rule for withholding a whole result:** dental-ct's `is_blocked()` (the result says so, its
   dentition check did not clear the numbering, or its orientation is neither consistent nor confirmed);
   dental-seg's deferred labelling; dental-ceph's contradicted profile side; dental-tmj-mri's non-diagnostic study.
3. **Contradictions** (never resolved by the platform, brief 5.6): the dentition stage against a numbered scan,
   against dental-ct's dentition type, the cephalogram's or the photo module's own; the age against dental-ct's own
   adult age (its parameter `dentition_adult_age_years`, read from its output, not set by the platform), the age
   dental-ct read (a DICOM AS age such as `035Y` is read as dental-ct reads it), and the age the cephalogram, the
   photo module or the MRI module used (whole years). Each withholds the whole result: with the declaration the
   module itself would have refused (dental-seg G-55) or blocked every tooth, plane and side (dental-ct rule 3.6),
   or chose its norms by another age. The photo module's own contradictions withhold its result. Identity is not
   cross-checked before phase 2.
4. **Mode:** an output is clinical only if every source says clinical; dental-seg, dental-ceph and dental-photo
   write no mode, so their outputs count as research. A dental-ct output in its default clinical mode shows as
   clinical with the not-validated notice (hazard PLT-H16; the orchestrator of 1b passes `--mode research`).
5. **Names and identifiers:** module files under the intake's names; module identifiers in the anonymisers' form
   pass, others only without a date, a run of five digits or a space; a name without digits is not caught.
   dental-ct labels renumbered from the scan are refused (`renumbered_from_scan`: brief 5.3).
6. **Fixtures** (1.6 MB, `tests/data/modules/fixtures.json` says how each was made): the modules' own examples;
   dental-ct phantom runs (research, its default clinical mode, without its orientation record, a phantom cut to
   its lower 101 slices with its record written as `dentalct phantom` writes it); dental-ceph phantom runs at 29
   years and without an age; dental-photo's own pipeline on its synthetic case with only intraoral, only extraoral
   or no photos (needs that package's environment). A final newline is added where a module writes none (the
   repository's end-of-file hook). The dental-seg documents of the phantom and the dental-seg refusal of a declared
   mixed dentition are made anew by the repository test, not committed.
7. The contract test worked once already: while phase 1a was written, dental-seg moved to schema 2.0.0-draft.5
   (`2c06afc`) and dental-ceph changed its output (`cae75ac`); the copy and the fixtures followed.
8. dental-ct has `ct_result.v3` and `planner_export.v2` schemas but writes v0.2 outputs (its README): a v3 file is
   refused (`unknown_version`). dental-seg's occlusion and longitudinal documents are refused (`unknown_format`).

## Proposals awaiting the user's decision

| # | Proposal | If declined |
| --- | --- | --- |
| П-1 | Display statuses of review: «не переглянуто лікарем», «частково підтверджено лікарем», «підтверджено лікарем», «підтверджено лікарем зі змінами», «відхилено лікарем» (`status_map.yaml`) | new words or another mapping |
| П-2 | Glossary 0.2.0: 95 proposed terms (null reasons, notices, modalities, display statuses, validation states, the 12 outputs — their Ukrainian names are the approved matrix rows, the English ones new — declarations, attachment kinds, face-scan states, contradiction topics and what they withhold, profiles, reasons a module file is refused, the platform's own codes) | the terms to change |
| П-3 | «Параметри посмішки й обличчя анфас» needs an extraoral frontal photo the doctor named among dental-photo's view types; with intraoral photos only it is «не оцінено» | the output shows as available with the module's own warnings |
| П-4 | The sub-variant «без прикусу» read as "no bite registration": the scans' mandible state is «невідомо» instead of «звичне змикання» | another reading |
| П-5 | Hazard severities on the dental-ct scale, from the nearest module hazard: H01 S4 (ct:H06), H02 S4 (ct:H04), H03 S4 (ct:H35), H04 S4 (ct:H07), H05 S4 (ct:H31), H06 S5 (ct:H11), H07 S3 (ct:H30), H08 S3 (no analogue), H09 S3 (no analogue), H10 outside the scale as tmj:H6 (the face), H11 S4 (no analogue: a skipped file is a missing finding), H12 S4 (ct:H03, ct:H13), H13 S5 (ct:H11), H14 S4 (ct:H15), H15 S3 (seg:H19 "serious"), H16 S4 (ct:H31), H17 S4 (ct:H28), H18 S3 (no analogue) | the values to set |
| П-6 | «Коронки, ясна, номери» and «Корені, кістка…»: **without the declarations** the output is shown without tooth numbers, as the approved «Сьогодні» says («номери — лише із заявою прикусу»). A contradiction always withholds the whole result | the whole output not assessed without the declarations |
| П-7 | Two rows of the approved «Сьогодні» column the platform cannot follow yet: «Інвентар зубів між модальностями» is approved as «частково (скан)», but needs the tooth correspondence of phase 2, so it shows nothing in 1a (the scan's own teeth are in «Коронки, ясна, номери»); «Корені й кістка, зведені з коронками» is approved as Н for want of a CBCT model, and in 1a it is also a later platform phase | the platform shows the scan-only inventory now |

## Not done in phase 1a (and where it goes)

- Identity cross-checks, sides across modules, registration, time, tooth presence across modalities (phase 2);
  the intake report, orchestrator and a page (phase 1b); the review queue and screens (phase 3); the face package
  (phase 4).
- Contract change requests ЗК-01…ЗК-17 are not sent: they go to the modules' own chats (decision Р-8).
- Literature of step 0b still from abstracts only (WebFetch not approved).

## Independent review (2026-11-25)

A separate agent that did not write the code reviewed `main` @ `71db6de` against the brief, step 0b, the gate
criteria and the repository rules; it changed nothing and ran its counterexamples and breakages on copies. Its
verdict: the letter of most criteria met, but not PLT-ADP-04 nor the clinical-view guarantee; findings 1–3 to fix
first, then 4–7 and the claims of this record. What was done:

| # | Finding (severity) | Resolution |
| --- | --- | --- |
| 1 | The platform's dental-ct block weaker than dental-ct's own `is_blocked()`; files without `blocked`, with `qa: {}`, `qa: null` or an orientation without status came out available (major) | the adapter applies dental-ct's rule (`whole_result_blocked`); `qa`, `qa.dentition.blocked`, `qa.orientation.status`, `qa.checks_not_run` are required; tests for each case |
| 2 | dental-photo's own contradictions dropped; П-3 met by excluded, rejected or model-named photos (major) | `module_contradictions` withhold the result; only analysed photos whose view the doctor named count; the others are blocks |
| 3 | The parser never re-derived outputs: an edited output, an available face output, a contradiction citing a missing result, an empty validation list, version 5 without a previous one all passed (major) | `problems()` derives the validation states, contradictions and outputs again and compares; references, validation coverage and the version chain checked; `build.verify` rebuilds from the files |
| 4 | Module warning signals dropped (dental-ct flags, dentition basis, `not_assessed` reasons, renumbering from the scan; dental-tmj-mri OOD flags, routing, limitations, paediatric mode; dental-seg's side table hard-coded, orientation uncertainty; dental-ceph dentition) (major) | all carried as module codes; the side table read from the document; numbers taken from the scan withheld; hazards of `docs/hazards-inherited.csv` that rely on carrying marked `partly_in_test` until the screens show them |
| 5 | Module identifiers stored unchecked (eight digits, a name with a date); dental-ct `unvalidated` studies slipped past Г-5; refusal codes echoed file content (major) | identifiers kept only in pseudonym form, else `identifier_suspect`; codes screened; dental-ct accepts `phantom` and `public` study kinds only |
| 6 | The «Сьогодні» column not encoded; crowns hidden without declarations although only the numbers need them (major) | `available_only_synthetic` for the rows approved as Н for want of a model; numbers withheld instead of the whole output (П-6); the two rows that cannot follow yet listed (П-7) |
| 7 | Test gaps: removing the age check or the П-3 rule broke no test; the combination test never checked mode, a stage without age, a refusal or a refused file (major) | tests for both; the combination test checks mode and research notice, withheld numbers, codes; adds the stage-only declaration, the photo module's failed result and a damaged file |
| 8 | CBCT cross-checks partial; the limit 18 hard-coded (minor) | dentition type and the age dental-ct read compared; the limit is dental-ct's own parameter from its output |
| 9 | Version store not atomic, no lock (minor) | atomic writes, a lock file |
| 10 | `provenance: null` crashed the adapter; `qa.orientation: []` and fusion `upper: []` accepted (minor) | structural errors refused as `schema_invalid`; types checked |
| 11 | The product test hollow; model weights not checked; an `other` attachment accepted in product (minor) | models named by a result checked against the profile's models; unnamed models refused; no `other` attachment in product |
| 12 | ct:H34 (incentive to irradiate) and ct:H26 mapped as not touching the platform (minor) | mapped: a missing modality is stated as data missing, never a request to take a study; a failed module is not assessed, nothing substituted |
| 13 | The synthetic patient not one person; this record said "done" while the requirements said "partial" (minor) | the adult is 29 and female as the modules state; the remaining differences named; the criterion marked partial |
| 14 | A study without a declared age had no null reason (minor) | every study's age is a value or a null with its reason |
| 15 | Nits: 15 changed-file cases, not 14; a validation record for version "unknown" would validate every unversioned result; platform codes without glossary terms | count corrected (26 now); no record applies to an unknown version; every platform code has a term |

Deliberate breakages: the reviewer's seven (whole-result block skipped, refusal check skipped, missing mode as
clinical, a null reason dropped, a misleading reason, the age not required, П-3 off) — the last two were not
caught before the fixes and are caught now; ten more for the fixes in `scripts/breakages_phase1a.py`, 10 of 10
caught.

### Re-check of the fixes (2026-11-25, `main` @ `64f154b`)

The same agent re-checked the fixes; it changed nothing. Of the 15 findings, 11 fixed and 4 partly fixed (5, 8,
10, 11); one new major finding (N1) and two minor ones (N2, N3); verdict: the gate criteria met except N1. What
was done:

| # | Re-check finding | Resolution |
| --- | --- | --- |
| N1 | Withholding only the numbers on a contradiction softened the modules' own rules: for a declared child, the platform showed what dental-seg would refuse (G-55) and dental-ct would block (rule 3.6); labels renumbered from the scan can merge two teeth (major) | every contradiction found withholds the whole result; П-6 covers missing declarations only; a dental-ct file with labels renumbered from the scan is refused |
| 5 | Names without digits pass the identifier screen | stated as a limit, as the repository guard states it; the photo and MRI modules do not use the shared pseudonyms (step 0a requests) |
| 8 | dental-ct writes the age it read as DICOM AS (`035Y`): not compared | read as dental-ct reads it (`volmeta.age_years`) |
| 10 | A dental-ct analysis or planner with `review: null` or `{}` crashed the adapter | the review and its status required: refused as `schema_invalid` / `missing_keys`; the file's two modes must agree |
| 11 | dental-seg's second-route model (G-49) not recorded | recorded and checked against the product profile like the first |
| N2 | The screen refused 0.5 % of the anonymisers' own pseudonyms (five digits in a row) | the anonymisers' form (8 symbols of A–Z and 0–9 with a letter, alone or with a study suffix) passes as it is |
| N3 | Any change to a data file made every stored version unreadable | such a document is `stale`: valid, its derived parts not compared; `build.verify` names it stale |
| 4 (nit) | dental-ct's top-level `mode` not compared with `provenance.mode` | a disagreement is refused |
| 9 (residual) | A stale lock after a crash blocks writes until removed by hand | left as is (as `ids.csv.lock`) |

Deliberate breakages after the re-check: `scripts/breakages_phase1a.py`, 12 of 12 caught (the renumbering
refusal, a contradiction withholding only the numbers, and the DICOM age reading added).
