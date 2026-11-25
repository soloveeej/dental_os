# Gate record — phase 1a (case document, adapters, synthetic patient, every combination)

Status: **awaiting the independent review and the user's confirmation.** Written 2026-11-25.

## Criteria (approved with step 0b, `docs/gates/README.md`)

| Criterion | Evidence | Status |
| --- | --- | --- |
| Case schema and reference parser | `src/dentalcase/schemas/case.schema.json` (JSON Schema 2020-12, every object closed), `case.py` (`problems`, `validate`, `load`, `case_sha256`); `tests/test_case.py`, `tests/test_vocab_schema.py` | done |
| Every null has a reason from a closed list | `vocab.NULL_REASONS` (13 reasons) = the schema enum; the parser refuses a null without a reason and a reason without a null | done |
| Inputs immutable, a new input is a new version | `build.write` keeps `versions/<sha256>.json` (the name is the sha256 of the bytes), never overwrites one, names the previous version; `build.changed_inputs`; `tests/test_build.py` | done (nothing depends on a case yet: views and reports come with 1b) |
| Five adapters on the modules' own examples | `adapters.py`: dental-seg 2.0 (draft.5, the module's current; a draft.4 document is refused), dental-ct (`ct_analysis.v0.2`, `ct_fusion.v0.2`, three `planner_export.v1` variants; key sets in `ct_contract.yaml`), dental-ceph 1.21, dental-tmj-mri findings 0.12.0 and flags 0.5.0, dental-photo 1.1.0; every fixture accepted; 14 changed-file cases refused with their codes, a non-JSON file and another module's file refused for each module (`tests/test_adapters.py`); the modules' own examples and newly regenerated outputs accepted (`tests/test_case_contracts.py`) | done |
| The status table complete | `status_map.yaml`: every review status of every module schema equals the table (test resolves the enum in the schema copy); dental-ct statuses read from its code (root test) | done; **the display vocabulary is proposed, for approval (below)** |
| All 63 combinations × sub-variant rows give a valid case | `tests/test_combinations.py`: 8997 cases (63 combinations × every value of the rows that apply × three states of the declarations), each valid, with the invariants of the test; plus the 63 combinations stored and re-read | done |
| Synthetic generator with every variant | `synthetic.py`: jaws (both, upper, lower), bite registration (yes, no), declarations (none, adult, child), dental-ct (research, clinical mode, blocked orientation, small field), cephalogram (age, no age), photos (all, intraoral only, extraoral only), face-scan states, attachments | done for the matrix rows; **the geometric variants of brief section 11 come with phase 2** |
| Privacy guard | `tests/test_privacy.py`: the repository guard over every file of the package; a case document holds only intake names (no export file name, no path outside the case, no date); the package prints and logs nothing | done |
| Profile test | `profiles.yaml`, `tests/test_profiles.py`: `personal_research` has every module and the face scan; `product` is not assembled (no module, no model) until the user decides; dental-ceph, dental-tmj-mri and the face scan never in `product`; the builder refuses a module outside the active profile and a face scan in `product` | done |
| Independent review by a separate agent | — | **not done yet** (next step) |
| The user's confirmation | — | pending |

Commands and results (2026-11-25, this snapshot):

```
uv run pytest packages/dental-case/tests -q      ->  107 passed in 123.70s
uv run pytest tests -q                           ->  61 passed, 128 warnings in 99.07s
```

The 128 warnings come from the existing repository tests (`test_seg_ct_fusion.py`, `test_anchor_contract.py`,
`test_guard_private_files.py`: 47 passed, 128 warnings when run alone); the 14 new contract tests pass with
`-W error::DeprecationWarning`. Other packages' tests were not run: no other package changed.

## What the platform shows in phase 1a

For every row of the capability matrix the case says either `available` (sources, the strictest review, the
validation state, the mode, the modules' blocks verbatim, notices) or `not_assessed` with one reason and the
codes behind it. The checks, in this order: data missing → no module → the module cannot yet → a later platform
phase → a module file the platform did not accept → no result of the needed kind → the module refused → the
clinician rejected → the module blocked the whole result → a needed photo view is missing → a declaration is
missing → an unresolved contradiction. The clinical view is empty: no module version is validated.

## Engineering choices, for the user to see

1. **Conservative outputs.** An output is shown only when every result it rests on is usable. A file of a
   modality the platform did not accept hides every output of that modality (it may be the newer result). One
   blocked jaw hides the numbering of both jaws; per-jaw and per-layer display comes with phase 3.
2. **A whole-result block shows nothing:** dental-ct `blocked.rule` (orientation not confirmed) and dental-seg
   `meta.deferred_reason` / `tags=deferred`. Every other block is shown with the result.
3. **Contradictions the platform finds now** (topic, both sources, never resolved by the platform): a numbered
   scan of a patient declared mixed or primary dentition; a CBCT analysis of a patient declared under 18 whose
   numbering dental-ct did not block; a cephalogram measured with another age than the clinician declared,
   compared in whole years. Identity is not cross-checked before phase 2 (PLT-ID-01): each result keeps the
   module's own pseudonym, and the synthetic fixtures carry the modules' example pseudonyms.
4. **Mode:** an output is clinical only if every source says clinical; dental-seg, dental-ceph and dental-photo
   write no mode, so their outputs count as research.
5. **Names:** the case holds module files under the intake's names (`modules/cbct/dental-ct-1.json`), never an
   export's own file name (privacy rule 4).
6. **Fixtures** (1.6 MB, `tests/data/modules/fixtures.json` says how each was made): the modules' own examples;
   dental-ct phantom runs (research, the module's default clinical mode, without its orientation record,
   a phantom cut to its lower 101 slices with its record written as `dentalct phantom` writes it — the phantom
   command has no small-field option); dental-ceph phantom runs; dental-photo's own pipeline on its synthetic
   case with only intraoral or only extraoral photos (needs that package's environment). The dental-seg
   documents of the phantom (600–800 KB each) and the dental-seg refusal of a declared mixed dentition are made
   anew by the repository test, not committed.
7. The contract test worked once already: while phase 1a was being written, dental-seg moved to schema
   2.0.0-draft.5 (its G-49 second route, commit `2c06afc`) and dental-ceph changed its output (audit P2-08,
   `cae75ac`); the schema copy and the fixtures were remade and the adapter reads draft.5 only.
8. dental-ct already has `ct_result.v3` and `planner_export.v2` schemas, but writes v0.2 outputs (its README):
   a v3 file is refused (`unknown_version`) until the platform reads that version. dental-seg's occlusion and
   longitudinal documents are refused (`unknown_format`): phase 1a reads scan segmentations only.

## Proposals awaiting the user's decision

| # | Proposal | If declined |
| --- | --- | --- |
| П-1 | Display statuses of review: «не переглянуто лікарем», «частково підтверджено лікарем», «підтверджено лікарем», «підтверджено лікарем зі змінами», «відхилено лікарем» (`status_map.yaml`; mapping of every module status in that file) | new words or another mapping |
| П-2 | Glossary 0.2.0: 77 proposed terms (null reasons, notices, modalities, display statuses, validation states, the 12 outputs — their Ukrainian names are the approved matrix rows, the English ones new — declarations, attachment kinds, face-scan states, contradiction topics, profiles, reasons a module file is refused) | the terms to change |
| П-3 | «Параметри посмішки й обличчя анфас» needs an extraoral frontal photo among dental-photo's view types (`eo_frontal_smile`, `eo_frontal_lips_apart`, `eo_frontal_rest`); with intraoral photos only it is «не оцінено» (`needs_contents_any`, not in the approved matrix) | the output shows as available with the module's own warnings (`PROTOCOL_INCOMPLETE`) |
| П-4 | The sub-variant «без прикусу» read as "no bite registration": the scans' mandible state is «невідомо» instead of «звичне змикання» | another reading |
| П-5 | Hazard severities on the dental-ct scale, from the nearest module hazard: H01 S4 (ct:H06), H02 S4 (ct:H04), H03 S4 (ct:H35), H04 S4 (ct:H07), H05 S4 (ct:H31), H06 S5 (ct:H11), H07 S3 (ct:H30), H08 S3 (no analogue), H09 S3 (no analogue), H10 outside the scale as tmj:H6 (the face), H11 S4 (no analogue: a skipped file is a missing finding), H12 S4 (ct:H03, ct:H13), H13 S5 (ct:H11), H14 S4 (ct:H15), H15 S3 (seg:H19 "serious"), H16 S4 (ct:H31), H17 S4 (ct:H28), H18 S3 (no analogue) | the values to set |

## Not done in phase 1a (and where it goes)

- Identity cross-checks, sides across modules, registration, time (phase 2); the views, intake report and
  orchestrator (phase 1b); the review queue and screens (phase 3); the face package (phase 4).
- Contract change requests ЗК-01…ЗК-17 are not sent: they go to the modules' own chats (decision Р-8).
- Literature of step 0b still from abstracts only (WebFetch not approved).

## Independent review

Not done yet.
