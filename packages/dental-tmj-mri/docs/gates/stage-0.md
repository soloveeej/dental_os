# Stage 0 — gate record

Date: 2026-10-30, after the compliance audit of the same day (own check + an independent
review against `docs/inputs/prompt-v1.md` and `docs/inputs/answers-2026-10-29.md`). Package
0.1.0, `rules_version` 0.1.1 (draft), series-inventory schema 0.2.0. This file records the
status at the gate; the plan is in `docs/plan.md`, the clinical questions in
`docs/clinical-definitions.md` ("Open questions").

## Deliverables (prompt §13 stage 0, answers of 2026-10-29)

| Deliverable | Where | Status |
|---|---|---|
| Clarifying questions (§15) | first reply of 2026-10-29 | Done; answered (`docs/inputs/answers-2026-10-29.md`) |
| Data and protocol audit | `tmjmri inventory`, `tmjmri phi-audit` | Code done; no dataset received yet |
| Contracts, ethics | Not needed in v1 (answers, question 3); request content `docs/data-requests.md`; letters are written in the «наукова робота» chat | Content done |
| Labelling guide v1 | `docs/clinical-definitions.md` + `docs/label-mapping.md` | v1, awaiting approval |
| Risk analysis draft (ISO 14971) | `docs/risk-analysis.md` | Draft; scales are [PARAM] |
| Assumptions | `docs/assumptions.md` | Exactly the 12 items of the answers |
| Decisions | `docs/adr/0001`–`0007` | 0001–0006 accepted; 0007 proposed |
| JSON Schemas | `src/tmjmri/schemas/` | Done |
| Rule engine | `src/tmjmri/rules/` | Done; pending [PARAM]s listed by `tmjmri rules-check` |
| Multivendor ingest and gates | `src/tmjmri/ingest/` | Done for header data; image checks planned in stage (а) (`docs/plan.md`, "Quality control") |
| PHI audit, conversion | `src/tmjmri/deid/`, `tmjmri convert` | Done; defacing missing (stage 1) |
| Inventory → report | `assemble.study_from_inventory`, `build_findings(inventory_study=…)` | Done: side conflict blocks the report; study block filled from the inventory |
| `clinical_input.json` | schema + loader; usage rules of the answers (question 6) | Rules 2 and 4 implemented, rule 3 holds by design, rule 1 needs a decision (open question 8) |
| `tmj_flags.json` | schema + generator | Done; QA-layer hookup is v2; mapping to the shared pseudo-ID table waits for its format (see below) |
| Plan: goals, deliverables, risks, criteria, effort per stage | `docs/plan.md` | Done (revision of 2026-10-30) |
| Private GitHub repository `dental-tmj-mri` | — | **Not created**: not possible from the work environment; code travels as an archive with full git history (ADR-0003) |
| State document in project knowledge | `claude/tmj-mri.md` | Done; repository link pending |

## Gate criteria

| Criterion | Status |
|---|---|
| Clinician approves clinical definitions v1 and the open questions | Open |
| 100 % of series of the datasets of question 1 classified correctly | Not testable yet (no dataset). Synthetic studies for six vendors (classic and Enhanced MR) pass, but they were written together with the vocabularies, so this is not an independent test; real Siemens and Philips headers parse |
| PHI audit: zero leaks | Met on test data; to run on each dataset before upload |
| Data access (prompt §13) | Requested via the «наукова робота» chat; nothing received |

## Defects found by the audit and fixed in this revision

- Series descriptions and protocol names were copied verbatim into `inventory.json`, and the
  PHI audit did not read descriptors; dcm2niix "-ba y" also kept descriptions, institution and
  acquisition time in the sidecars. Now: only vocabulary tokens are written, retained
  descriptors are screened, sidecars keep technical keys only, and `convert` skips localizers
  and large-FOV series.
- A coronal image showing both joints got one side from the sagittal comparison; now it is
  usable for both joints (`both_joints_in_plane`), and a one-sided coronal goes to the nearer
  joint.
- A bilateral series with 2 slices per joint passed the "≥ 3 slices" gate; now counted per joint.
- One joint failing a series gate while the other passed made `inventory.json` schema-invalid
  (nested reason code); fixed.
- A side conflict blocked only the inventory; the report assembler now refuses too.
- Posterior disc got a detailed (Tasaki) position without a coronal series, unlike the guide;
  rule order fixed (rules 0.1.1).
- Pending `angle_uncertainty_deg` and `disc_motion_min_mm` were skipped silently; they now show
  as `param_pending:<name>` / `disc_motion_unknown`.
- Paediatric mode was never derived from age; now from PatientAge (unknown without it).
- Smaller: condyle–eminence variant now recorded; DDwoR flag points to the open-mouth slice;
  git SHA recorded when running from a checkout; JMA condylar trajectories in the input
  schema; bare "water" accepted as a fat-suppression token (as in the answers); Pullinger 1986
  citations added and checked in PubMed; engineering heuristics listed in ADR-0004.

Not fixed here, listed in `docs/plan.md`: image-based quality checks (motion, metal, SNR,
cropped FOV, condyle-level slice count), image-based fallback classifiers, defacing,
reformatting of 3D series acquired in other planes, the protocol-audit tool. Shared pseudo-ID
table: the findings and flags carry `pseudo_id`, but its format and the mapping from the
de-identifier's table are not specified yet — **потребує перевірки** with aligner-seg and
dental-ct.

## Self-check (prompt §14)

| Question | Answer | Evidence |
|---|---|---|
| Every threshold or norm has a source or a [PARAM] mark? | Yes. Each rule has a `source`; pending [PARAM]s are null and show as reasons; engineering heuristics are labelled and listed with their basis | `tmj_rules.yaml`; ADR-0004 "Engineering heuristics"; `tmjmri rules-check` |
| Every category has an "indeterminate / not assessable" state? | Yes, and a rule reaches it in every table | `test_every_output_category_has_a_reachable_unknown_state` |
| Side checked and confirmed? | Resolved from tag, description and geometry; any conflict blocks inventory and report; coronal images placed against sagittal slabs; `laterality_confirmed = false` until the clinician confirms in the viewer (stage R) | ADR-0004; `test_side_conflict_blocks_report`, `test_report_from_inventory_and_side_conflict_blocks_it`, `test_midline_coronal_showing_both_joints_serves_both` |
| No PHI in code, logs, tests, examples; synthetic data only in unit tests and labelled? | Yes: generated DICOM with placeholder names, `*.synthetic.json` examples, salted references, no free text in outputs, private map kept out of git | `test_inventory_contains_no_identifiers`, `test_audit_screens_retained_descriptors`, `test_convert_strips_identifiers` |
| Tests pass; versions pinned; reproducible? | 153 tests pass on Python 3.11 (locked versions) and 3.13; hashed lock file; seeds and data hashes start with models (stage а) | `requirements-lock.txt`, ADR-0003 |
| Report has a limitations block and the decision-support label? | Yes: study-level and joint-level limitations; the disclaimer is a schema constant; red flags stated as not assessed | `tmj_findings.schema.json` |
| No accuracy claims without data? | None made; every output is `research` | README |
| Nothing in §4 changed without approval? | Only the amendments approved on 2026-10-29 applied. Our own rules and scope choices are marked and listed as open questions 6–8 | ADR-0006; `clinical-definitions.md` |

## Decisions requested from the clinician

Clinical: `docs/clinical-definitions.md`, "Open questions" 1–8.

Non-clinical:
1. Plan revision: mapping to the prompt's stages, stages R / V / P, the silent-phase proposal.
2. ADR-0007: light viewer instead of OHIF; DICOM SEG / SR / FHIR later; files instead of a
   database.
3. Risk scales and acceptability matrix (`docs/risk-analysis.md`, [PARAM]).
4. Create the private GitHub repository and push the archive (instructions in the state
   document).
