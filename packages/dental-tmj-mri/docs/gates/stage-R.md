# Stage R — gate record

Stage R of `docs/plan.md` (prompt stages 4–5): the human-readable report, the light viewer in
which the clinician accepts or rejects each item, and the planner flags. Written on 2026-11-18
(independent audit of that day, finding P2-04: stage R had no gate record; its state was spread
over ADR-0020 … ADR-0024 and the README). Status: **gate open.**

Parts and their records: part 1 — the report generator and its glossary (ADR-0020, 2026-11-11;
decisions of 2026-11-12, ADR-0021); part 2 — the review page, applying the review, the audit
log (ADR-0022, 2026-11-12); part 3 — key images (ADR-0023, 2026-11-13) and the frames of
enhanced MR images (ADR-0024, 2026-11-13); the independent review of all of them
(`docs/gates/review-2026-11-18.md`).

## Deliverables (docs/plan.md, stage R)

| Deliverable | Where | Status |
|---|---|---|
| Report generator (UA/EN), DC/TMD term in English + the Ukrainian equivalent | `tmjmri report`; `report/document.py`, `render.py` | Done (ADR-0020); since 2026-11-18 it shows a review only when its audit log ends with it (review C-02) |
| Glossary approved by the clinician | `report/glossary.yaml` | 0.1.0 approved on 2026-11-12; **0.2.0 (30 words of the review page) and 0.3.0 (13 words of the key images) proposed, not approved** |
| Overlays drawn on the original voxel grid | `tmjmri key-images`; `report/keyimage.py` | Done (ADR-0023, ADR-0024); the overlay is filled by the landmarks and masks of stage (а) |
| Viewer page (ADR-0007) | `tmjmri review-page`; `report/review_page.py` | Done (ADR-0022) |
| Local audit log | `tmjmri review-apply`, `review-verify`; `report/review.py` | Done (ADR-0022) |
| `tmj_flags.json` | `assemble.flags_from_findings` | Done; the QA-layer hookup is v2; the planner's handling of null is a gate of the integration |

## Gate criteria

The criterion is the plan's (`docs/plan.md`, stage R), from the answers of 2026-10-29,
question 2.

| Criterion | Evidence | Status |
|---|---|---|
| Every reported category is traceable to its measurements and its rule | Every category of the assembler names its rule: the rule tables and, since 2026-11-12, the criterion functions and the routing (ADR-0021); `test_every_assessed_item_and_the_routing_name_their_rules`. Since 2026-11-18 findings in which an assessed item or a routing names no rule are refused by every command (review C-07; `test_an_assessed_item_and_the_routing_name_their_rule`). On synthetic findings only | **met on synthetic findings**; on real findings not tested (none exist) |
| Each finding can be confirmed or rejected from its evidence in about 10 seconds | Needs the key images with their overlays from real studies and the clinician at the page. The overlays are filled by stage (а); no real study has been processed | **not tested** — carried over to stage (а), when the first real findings exist |

## Checks

| Check | Command | Result |
|---|---|---|
| Independent review of ADR-0020 … ADR-0024 (reviewers C and D; A and B for stage 1) | `docs/gates/review-2026-11-18.md` | 13 blockers in all four scopes; stage R's own: C-01 … C-03, D-01 … D-03 — fixed, except D-03 for text no tag declares (question 3 of the review). Second pass on 2026-11-25 (the record's last section): stage R's majors D-05 and D-07 and its minors C-09, C-12, C-19, D-09, D-10, D-12 … D-15 fixed; D-08 and D-11 open with stage (а) |
| Mutation set: every safeguard removed alone, a test must fail | `uv run python packages/dental-tmj-mri/tests/mutation/run.py`; journal `tests/mutation/journal.jsonl` | caught 610 of 611 on 2026-11-25, after the third pass (section 10 of the audit: the breaks `a15-…` and `r2-…`; 536 of 537 and 503 of 504 earlier that day, 470 of 471 on 2026-11-18); open: `P12` (the OCR of an import, step 4 of the audit — not stage R) |
| Tests | `uv run pytest packages/dental-tmj-mri/tests` | 656 passed on 2026-11-25, after the third pass (643 and 569 earlier that day, 524 on 2026-11-18; Python 3.11.18, `uv.lock`, the pinned dcm2niix, tesseract, Playwright, node) |

## Open

- The clinician's word: the 43 proposed words (glossary 0.2.0 and 0.3.0), the two defaults of
  the review (a rejected item stays in the report marked rejected; flags before a complete
  review are the system's values with `review_status: pending` — the audit's P1-04 and its
  decision Л-2 bear on this), the display defaults of key images, assumptions 41 and 42, and
  whether the review rules go into section 4.14.
- The questions of the independent review (`docs/gates/review-2026-11-18.md`): 3, 6, 7, 8 and
  13 concern stage R.
- The 10-second confirmation: with stage (а).
