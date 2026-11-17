# Stage 0 — gate record

Date: 2026-10-31. Package 0.1.0, `rules_version` 0.2.0 (approved with provisional items),
findings and inventory schemas 0.2.0. History: compliance audit of 2026-10-30 (own check and an
independent review against `docs/inputs/prompt-v1.md` and the answers of 2026-10-29); clinical
decisions of 2026-10-31 applied (ADR-0008). This file records the status at the gate; the plan
is in `docs/plan.md`.

## Gate decision (2026-10-31, 23:16)

The clinician marked the plan document of 2026-10-29 as superseded and wrote «переходь до
етапу 1 згідно нашого плану». Recorded as: **gate 0 passed conditionally** — criterion 2
(100 % of the series of the datasets classified correctly) could not be tested, because no
dataset had arrived, and is **carried over to gate 1** (`docs/gates/stage-1.md`, gate
criteria), where each import checks it. The plan revision in `docs/plan.md` (stage mapping,
stages R / V / P) approved as "our plan". Carried over, not decided: the four clinical
follow-up points below, ADR-0007, the risk scales and the GitHub repository.

Until 2026-11-18 this record said «gate 0 passed» without the condition; the independent audit
of that day (finding P2-04) pointed out that a gate with an untested criterion is not passed
without a condition. The clinician's words are unchanged; only our reading of them is corrected.

**Carried-over items decided on 2026-11-01** (ADR-0010): the four follow-up points (rules
0.3.0, clinical-definitions v2.1); ADR-0007 accepted; risk scales approved as preliminary; the
clinician creates the GitHub repository.

## Deliverables (prompt §13 stage 0, answers of 2026-10-29)

| Deliverable | Where | Status |
|---|---|---|
| Clarifying questions (§15) | first reply of 2026-10-29 | Done; answered (`docs/inputs/answers-2026-10-29.md`) |
| Data and protocol audit | `tmjmri inventory`, `tmjmri phi-audit` | Code done; no dataset received yet |
| Contracts, ethics | Not needed in v1 (answers, question 3); request content `docs/data-requests.md`; letters are written in the «наукова робота» chat | Content done |
| Labelling guide | `docs/clinical-definitions.md` (v2) + `docs/label-mapping.md` | **Approved 2026-10-31**; four follow-up points (below) |
| Risk analysis draft (ISO 14971) | `docs/risk-analysis.md` | Draft; scales are [PARAM] |
| Assumptions | `docs/assumptions.md` | Items 1–12 of the answers + 13–16 of the decisions |
| Decisions | `docs/adr/0001`–`0008` | 0007 proposed; the others accepted |
| JSON Schemas | `src/tmjmri/schemas/` | Done (0.2.0) |
| Rule engine | `src/tmjmri/rules/` | Done; no pending [PARAM]; provisional values and the config hash in every report |
| Multivendor ingest and gates | `src/tmjmri/ingest/` | Done for header data, effusion/marrow gates as decided; image checks planned in stage (а) |
| PHI audit, conversion | `src/tmjmri/deid/`, `tmjmri convert` | Done; defacing missing (stage 1) |
| Inventory → report | `assemble.study_from_inventory`, `build_findings(inventory_study=…)` | Done: side conflict blocks the report |
| `clinical_input.json` | schema + loader; usage rules of the answers (question 6) | Rules 2–4 in force; rule 1 implemented as decided, **disabled** until a JMA parser and a real export exist |
| `tmj_flags.json` | schema + generator | Done; QA-layer hookup is v2; mapping to the shared pseudo-ID table waits for its format |
| Plan with goals, deliverables, risks, criteria, effort per stage | `docs/plan.md` | Done |
| Private GitHub repository `dental-tmj-mri` | — | **Not created**: not possible from the work environment; code travels as an archive with full git history (ADR-0003) |
| State document in project knowledge | `claude/tmj-mri.md` | Done; repository link pending |

## Gate criteria

| Criterion | Status |
|---|---|
| Clinician approves the clinical definitions | **Done 2026-10-31** (v2) |
| 100 % of series of the datasets of question 1 classified correctly | **Carried over to gate 1** — not testable at gate 0 (no dataset). Synthetic studies for six vendors (classic and Enhanced MR) pass, but they were written together with the vocabularies, so this is not an independent test; real Siemens and Philips headers parse |
| PHI audit: zero leaks | Met on test data; to run on each dataset before upload |
| Data access (prompt §13) | Requested via the «наукова робота» chat; nothing received |

## Decisions of 2026-10-31 and their check

All eight decisions are in rules 0.2.0 and clinical-definitions v2 (ADR-0008). The PubMed
check confirmed Rammelsberg 1997, Orsini 1999, Shaefer 2012 (numbers) and Tanaka 2002. Four
points go back to the clinician:

1. Shaefer et al. 2012 draw the eminence-slope perpendicular from the midpoint of the
   fossa–eminence line and take its crossing with the condylar surface; the decision draws it
   through the condylar centre. Both are implemented; the decided one is active (provisional).
2. The `apex_tolerance_mm` row arrived cut off; the symmetric band is implemented.
3. The DOI given for Tanaka et al. 2002 does not resolve; PubMed: 10.1038/sj.dmfr.4600713.
4. Two of our rules of old question 6 were not addressed: slices whose closed disc is normal
   do not vote on reduction; summary `not_assessable` without a usable closed-mouth series
   (required by prompt §14). Both stay in force until confirmed.

Defects found by the audit of 2026-10-30 were fixed then (descriptor PHI path, coronal side,
per-joint slice count, inventory schema error, report block on side conflict, paediatric mode,
smaller items); see the git history.

## Self-check (prompt §14)

| Question | Answer | Evidence |
|---|---|---|
| Every threshold or norm has a source or a [PARAM] mark? | Yes. Each rule has a `source`; every parameter is either from a source or approved by the clinician on 2026-10-31 and marked `provisional`; engineering heuristics are labelled and listed with their basis | `tmj_rules.yaml`; ADR-0004 "Engineering heuristics"; `tmjmri rules-check` |
| Every category has an "indeterminate / not assessable" state? | Yes, and a rule reaches it in every table | `test_every_output_category_has_a_reachable_unknown_state` |
| Side checked and confirmed? | Resolved from tag, description and geometry; any conflict blocks inventory and report; coronal images placed against sagittal slabs; `laterality_confirmed = false` until the clinician confirms in the viewer (stage R) | ADR-0004; `test_side_conflict_blocks_report`, `test_report_from_inventory_and_side_conflict_blocks_it` |
| No PHI in code, logs, tests, examples; synthetic data only in unit tests and labelled? | Yes: generated DICOM with placeholder names, `*.synthetic.json` examples, salted references, no free text in outputs, private map kept out of git | `test_inventory_contains_no_identifiers`, `test_audit_screens_retained_descriptors`, `test_convert_strips_identifiers` |
| Tests pass; versions pinned; reproducible? | All tests pass on Python 3.11 (locked versions) and 3.13; hashed lock file; config hash in every report; seeds and data hashes start with models (stage а) | `requirements-lock.txt`, ADR-0003 |
| Report has a limitations block and the decision-support label? | Yes: study-level and joint-level limitations, the disclaimer and the fixed out-of-scope block are schema constants or required fields | `tmj_findings.schema.json` |
| No accuracy claims without data? | None made; every output is `research` | README |
| Nothing in §4 changed without approval? | Only the amendments of 2026-10-29 and the decisions of 2026-10-31 applied; where the implementation had to read the decision (secondary construction, the cut-off row, posterior band near −15°, borderline → review, `frank` standing for marked/extensive in routing when no Larheim grade exists), it says so in clinical-definitions v2 | ADR-0006, ADR-0008 |

## Decisions requested

Clinical: the four follow-up points above.

Non-clinical:
1. Plan revision: mapping to the prompt's stages, stages R / V / P, the silent-phase proposal.
2. ADR-0007: light viewer instead of OHIF; DICOM SEG / SR / FHIR later; files instead of a
   database.
3. Risk scales and acceptability matrix (`docs/risk-analysis.md`, [PARAM]).
4. Create the private GitHub repository and push the archive (instructions in the state
   document).
