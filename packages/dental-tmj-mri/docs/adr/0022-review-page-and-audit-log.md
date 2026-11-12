# ADR-0022: Stage R, part 2 — the review page, applying the review, the audit log

Status: accepted as our design within ADR-0007 (2026-11-12). The new words of the glossary
(0.2.0) and two defaults below wait for the clinician's word; assumptions 41 and 42 are our
readings, entered under the register rule.
Context: ADR-0007 (a light browser page — accept or reject and a comment per item, a local
audit log — instead of OHIF); prompt §7.9 («прийняти/відхилити кожен пункт, коментар; журнал
аудиту»), section 5 («Помилка сторони = критичний дефект, блокує звіт»), section 14 (synthetic
data only for tests, labelled); answers 2026-10-29 (each finding with its evidence, «щоб лікар
за 10 секунд підтвердив або відхилив»); ADR-0020 and ADR-0021 (a draft until reviewed,
assumption 39 confirmed); risk R8 (automation bias); the project's constraint «PHI не потрапляє
в логи, тести, назви файлів, commit'и». Needs neither data nor GPU, so it comes before the
key-slice images of stage (а).

## Decisions

| # | Decision | Implementation |
|---|---|---|
| 1 | What the clinician decides on, per joint: its side first, then every item of section 4 the module assessed or found not assessable (an item it does not implement says nothing to judge), the candidate diagnoses and the radiologist routing. Each is accepted or rejected; a rejection needs his comment, an acceptance may have one. No control accepts several items at once: each is decided on its own, from its evidence (R8) | `document.reviewable_items`, `REVIEW_ITEMS`; findings 0.10.0: `review.items` (joint, item, decision, comment), `reviewed_at`, `comment`, `audit` |
| 2 | The side is a review item. Accepted: `laterality_confirmed` becomes true, and the joint's review reason «side not confirmed» goes (`needs_review` follows its reasons); rejected: the whole analysis is rejected — no report, every flag null — until he withdraws the decision (assumption 41, our reading of section 5). `laterality_confirmed` changes only with his decision | `review.derive_review`, `_set_side`; `document.review_errors` |
| 3 | The status follows the decisions: rejected — the analysis rejected (with his reason) or a side found wrong; accepted — every item decided, all accepted, the reviewer named; edited — the same with at least one item rejected; otherwise pending. The final report keeps the rule of assumption 39 and adds: every item has his decision (findings edited by hand that say «accepted» with an item undecided stay a draft and name the items) | `derive_review`; `draft_reasons` (`items_without_decision`) |
| 4 | Findings whose review contradicts itself are invalid (exit 1) for every command: two decisions on one item, a decision on a joint or item they do not hold or on an item not implemented, a rejection without its comment, a side flag that disagrees with the side decision, a wrong side not rejecting the analysis, a rejected analysis without its reason, a reason without a rejection, «accepted» with a rejected item, «edited» without one | `review_errors`; `write_report`, `tmjmri report`, `review-page`, `review-apply` |
| 5 | The review page: `tmjmri review-page <findings> --out <dir> [--lang uk\|en]` writes `review.<lang>.html` — the report document, evidence first, with a control on every item (the side: «Бік правильний» / «Бік хибний» with the warning that a wrong side is a critical defect), a bar with the progress and the status the review would have once applied, the reviewer's name, «Зберегти рішення у файл» and «Відхилити весь аналіз» (with its reason). One self-contained file: its content security policy allows no network, no plug-in, no form and only its own style and script, named by hash; it keeps nothing in the browser's storage. What the clinician does is kept as events and saved as a `tmj_review` file (`tmj-review-<8 hex of the findings' digest>-<UTC time>.json`; schema `tmj_review.schema.json`). The script records an event only for a valid state — a rejection once its comment is there, no comment that looks like patient data — and saves nothing while a problem remains | `report/review_page.py`, `tmj_review.schema.json`; `render.render_html` (controls, `content_policy`) |
| 6 | The report page gets a content security policy too: no script at all, nothing fetched, only its own style | `render.content_policy` |
| 7 | Applying: `tmjmri review-apply <findings> <review file> --out <dir> [--log <file>]`. Checks, with nothing written on a failure: both files match their schemas and the findings' review is consistent (exit 1); the review was saved from these very findings — the SHA-256 of the findings (report text excluded) and the study's pseudonymous ID (exit 5); the events are numbered in order, have a time with a time zone, name joints the findings hold and items the clinician decides on, carry the comment of every rejection and no comment that looks like patient data (exit 1); the audit log is intact and belongs to these findings (exit 5). Then everything is prepared — the reviewed findings with their report text, the planner flags bound to them (`findings_ref`), the report pages (none for a rejected analysis), the review pages already in the folder rebuilt from the new findings — the log is appended (and synced), and the files are written (each through a temporary file). A rejected analysis keeps no report: the report pages in the folder are removed | `review.apply_review`; CLI exit 1 / 5 / 6 |
| 8 | The audit log `audit-log.jsonl`, next to the findings: one line per entry in canonical JSON — `seq`, `prev_sha256` (the SHA-256 of the line before; zeros for the first), `logged_at`, `findings_sha256` (the findings the review was saved from) and the event as the page saved it; each application ends with an entry `applied` (the status, the reviewer, the SHA-256 of the review file as saved, and of the reviewed findings without their audit reference). The findings carry `review.audit` (the log's file name — no path — and the SHA-256 of its last line). Findings never reviewed need a log that is absent or empty; reviewed findings need the log that ends with them: its last line is the head they name, and it applied a review whose result they are, unchanged since. A changed, removed or re-serialised entry breaks the chain. `tmjmri review-verify <findings> [--log]` checks this alone | `read_audit_log`, `check_audit`, `verify_review`, `result_digest` |
| 9 | Planner flags 0.5.0: `review_status`; a flag whose item the clinician rejected, and every flag of an analysis he rejected, is null with basis `rejected_by_clinician` (null = not cleared, assumption 34; assumption 42) | `assemble.FLAG_ITEMS`, `flags_from_findings`; `tmj_flags.schema.json` |
| 10 | Comments are screened for patient data before they reach the findings and the audit log: an e-mail address, a date (day.month.year or year-month-day), a number of six or more digits, a phone number (nine or more digits with separators). A technical screen of ours, not a clinical value; the page applies the same patterns (ASCII classes only) and asks for no names or dates. A name cannot be told from other words — residual risk (R24) | `review_page.PHI_PATTERNS`, `looks_like_patient_data`; page and `derive_review` |
| 11 | The words: glossary 0.2.0, a draft again — 34 new entries, of which «Прийняти», «Відхилити», «Коментар» and «Журнал аудиту» are taken verbatim from prompt §7.9 and 30 are ours (`proposed`). An item's decision is shown in the approved words of the review statuses («прийнято», «відхилено», «очікує перегляду»). The glossary banner now counts the proposed terms the page itself shows: a pending report shows one («Рішення лікаря»), the review page about two dozen; a page that shows none has no banner, its footer still names the glossary a draft | `glossary.yaml` (0.2.0, `status: draft`, the 0.1.0 approval kept), `Terms.used`, `Document.proposed_terms` |
| 12 | The report shows each decision: a column «Рішення лікаря» in the items table (a dash for an item not implemented), a line under the candidate diagnoses and under the routing, and in the review section the time of the last decision, the reason of a rejected analysis and the audit log with its head | `_Builder.decision`, `decision_line`, `review` |

## Our defaults that need the clinician's word

- A rejected item stays in the final report, marked «відхилено» with his comment; the system's
  result is not removed and not corrected — version 1 has no value corrections
  (`review.edits` stays empty), so a correct value is written in the comment.
- The flags of a review still pending keep the system's values and say `review_status:
  pending`; whether the planner takes them before the review is decided with the QA-layer
  hookup (v2; no consumer of the flags exists yet).

## Checks

- 416 tests pass on Python 3.13; on Python 3.11 with the locked versions 415 pass and the
  browser test is skipped (Playwright is not among the locked dependencies) — 383 before; 33
  new in `tests/test_review.py`; changed: the version pins (findings 0.10.0), the fixture of a
  complete review (decisions on every item), the glossary tests (0.2.0 a draft, the 0.1.0
  approval kept, the banner counting the page's own proposed terms, a test fixture standing in
  for an approval of every term), a rejected analysis in the report command (with its reason).
  pyflakes clean; rules unchanged (0.6.0); the synthetic examples regenerated (findings 0.10.0,
  flags 0.5.0, the decision column) and two added: the review pages
  `examples/tmj_review.synthetic.{uk,en}.html`.
- The browser test opens the review page in Chromium: no request leaves the page, no script
  error; a rejection without a comment and a comment with a date are not saved; the saved file
  matches its schema, holds no such comment and applies.
- Mutation run: 58 safeguards removed one at a time — deriving the review (events in order,
  their time, the patient-data screen, joints and items, the comment of every rejection, a
  cleared decision, the side flag and its review reason, a wrong side rejecting the analysis,
  a complete review needing the reviewer and every item, «edited»); applying (the digest, the
  study, the input review consistent, the audit log checked, its file name, no report for a
  rejected analysis, the flags bound to the findings, the review pages rebuilt); the audit log
  (the chain, the form an entry was written in, a complete last entry, a new review on an empty
  log, a named log present, the head, the findings unchanged since); every check of
  `review_errors` and its use by the report and the commands; the draft reason; the decisions
  in the report; the banner counting the page's own terms; both content security policies;
  the page's data escaping, its patient-data screen and comment rule in the browser, no
  control for several items; the flags (a rejected item, a rejected analysis, the candidates'
  items). Every removal makes a test fail. The first run missed one: the log's file name is
  checked twice — by the code and by the pattern of the findings schema, which refuses the same
  names before anything is written — so no test told the two apart; a test now checks the
  code's own refusal.

## Open (the gate of stage R)

- Key-slice images and overlays (stage (а): landmarks and masks); the page shows the evidence
  as text until then, and the confirmation in about 10 seconds is measured with the images, in
  the formative self-check of the page (R8).
- The clinician's word on the 30 proposed terms and on the two defaults above.
- Section 4.14 of the clinical definitions (v2.11) still names glossary 0.1.0 and the draft
  rule of assumption 39; section 4 changes only with his confirmation, so the review's rules
  (the side first, a wrong side rejecting the analysis — assumption 41 —, every item decided
  for a final report) go there only with his word.
