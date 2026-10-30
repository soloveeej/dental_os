# Risk analysis — draft (ISO 14971 structure)

Status: draft, stage 0. Intended use (answers 2026-10-29): a personal, non-commercial assistant
for a clinician who reads the MRI himself; research use only until validation; not placed on
the market. The analysis is kept anyway, because it drives the design controls below.

Severity S1 (negligible) … S5 (catastrophic) and probability P1 (improbable) … P5 (frequent)
are **[PARAM]**: the clinician approves the scales and the acceptability matrix. The values
below are proposals for discussion, not accepted ratings.

| ID | Hazard / sequence of events | Harm | S | P (before) | Risk controls (design → protective → information) | Verification | P (after) |
|---|---|---|---|---|---|---|---|
| R1 | Wrong joint side (tag, description or geometry wrong; patient position entered wrongly at the scanner; one coronal image showing both joints) → findings attached to the other joint | Treatment of the wrong joint, missed pathology | S4 | P3 | Side from 3 independent sources; any disagreement = conflict → the inventory exits with code 2 and the findings assembler raises `ReportBlocked`; relative geometry preferred to absolute; coronal series placed against the sagittal slabs, both-joint images flagged `both_joints_in_plane`; `laterality_confirmed=false` until the clinician confirms (viewer, stage R); side printed on every key image | `test_side_conflict_blocks_report`, `test_report_from_inventory_and_side_conflict_blocks_it`, `test_midline_coronal_showing_both_joints_serves_both` | P1 |
| R2 | Open/closed mouth mislabelled → reduction read from the wrong series | False DDwR/DDwoR | S3 | P3 | Tokens first; order fallback only within one side and sequence, low confidence, `needs_confirmation`; reduction gate `limited`; later an image check of condylar translation | `test_without_descriptions…`, gate tests | P2 |
| R3 | False "normal" disc (missed displacement) | Under-treatment, delayed care | S3 | P3 | "normal" needs both criteria; worst case across slices; partial visibility → indeterminate; method disagreement → indeterminate; ensemble disagreement → indeterminate (stage а); evidence slice shown | Truth-table tests; external validation (sensitivity) | P2 |
| R4 | False DDwoR | Over-treatment (e.g. arthrocentesis) | S3 | P3 | DDwoR only when reduction is assessed as "no"; never from "not assessable"; indeterminate threshold tuned to specificity ≥ 0.95 (assumption 5); "research" label | `test_summary_never_ddwor_without_assessed_reduction` | P2 |
| R5 | Red-flag pathology (tumour, inflammatory arthritis, fracture, infection) present but not reported | Delayed diagnosis | S5 | P2 | v1 states on every report that red flags were **not** assessed (`red_flags_assessed: false`); the clinician reads the whole study; no "all clear" wording anywhere | Schema `const`/required fields; report text review | P1 |
| R6 | Out-of-distribution input (vendor, field, protocol, artefacts, braces) | Silent degradation of accuracy | S3 | P4 | Field/vendor flags; quality gates (pixel > 0.7 mm, slice > 3.5 mm, < 3 slices per joint → not_assessable); OOD flags in the study block; per vendor + field metrics. **Not yet:** motion, metal, SNR and cropped-FOV checks (stage а, `docs/plan.md`) | Gate tests; per-vendor test sets | P2 |
| R7 | Child or adolescent treated with adult osseous norms | Wrong osseous category | S3 | P2 | Paediatric mode from PatientAge in the inventory (< 18 → yes); no age → `pediatric_mode = unknown`; no automatic adult norms | `test_pediatric_mode_from_age`; stage (в) tests | P1 |
| R8 | Automation bias: the clinician accepts outputs without looking | Any of R3–R5 | S3 | P3 | Evidence-first display (slice, angle, IZ position); confidence and rule shown; "research use only" and the disclaimer on every report; no treatment recommendations | Formative self-check of the viewer (stage report/UI) | P2 |
| R9 | PHI leaves the clinic (cloud training/inference, logs, file names, free-text descriptors) | Privacy breach | S4 | P3 | PHI audit gate (zero leaks) before upload, including retained descriptors; descriptions never copied to outputs (vocabulary tokens only); `convert` skips localizers and large-FOV series and keeps only technical sidecar keys; hashed refs; private map local only; neutral file names. **Not yet:** defacing (stage 1) | `test_inventory_contains_no_identifiers`, `test_audit_screens_retained_descriptors`, `test_convert_strips_identifiers` | P1 |
| R10 | Category flips with the 12:00 reference method | Inconsistent disc category | S2 | P3 | All methods computed; disagreement → indeterminate until a primary method is approved; per-method angles in the report | `test_method_conflict_gives_indeterminate` | P1 |
| R11 | Rule-engine defect (wrong order, missing case) | Systematic wrong categories | S3 | P2 | Decision tables with mandatory default; load-time check that every rule is reachable and every input combination covered; versioned rules; rule trace in the report | Engine tests incl. shadowed-rule rejection | P1 |
| R12 | Wrong sequence class (e.g. PD FS taken as T2) | Effusion graded on the wrong contrast | S2 | P3 | Tag physics + description must agree; conflict → excluded from gates; effusion only on T2/T2 FS | Classification tests | P2 |
| R13 | Incomplete study read as complete | Missing findings | S3 | P3 | Field-level `not_assessable` with reasons; study quality status; joint gates | Gate tests | P1 |
| R14 | Stale clinical data merged | Wrong DDwoR subtype | S2 | P2 | 30-day limit (assumption 10); clinical data never change MRI findings | `test_clinical_data_freshness_and_opening` | P1 |
| R15 | Model / rules version mismatch | Irreproducible output | S2 | P2 | Package and rules versions in every report; git SHA recorded when the code runs from a git checkout; lock file; model card with data hashes | Schema requires versions; `test_git_sha_is_recorded_when_available` | P1 |
| R16 | An unapproved [PARAM] used as if approved | Category from an invented threshold | S3 | P2 | Pending params must be null; asking for one raises `ParamPending` → not_assessable | `test_pending_param_with_value_is_rejected` | P1 |

Compliance risks (not patient harm): licence or DUA breach (NC/ND terms, Radiopaedia terms,
SynthRAD centre D) — controlled by `docs/data-licenses.md`, data cards and model cards.

Next update: after stage (а) adds models (ensemble disagreement, calibration, OOD detector).
