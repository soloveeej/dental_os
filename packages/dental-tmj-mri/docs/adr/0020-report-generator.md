# ADR-0020: Stage R, part 1 — the report generator and its glossary

Status: accepted (our design within ADR-0007, 2026-11-11). The glossary was a draft until the
clinician approved it on 2026-11-12, with assumption 39 confirmed as his rule (ADR-0021); the
categories without a rule trace named below are traced since (ADR-0021); the review page and
the audit log are built since (ADR-0022).
Context: ADR-0007 (a report from `tmj_findings.json`, the single source of truth, in Ukrainian
and English, DC/TMD term + Ukrainian equivalent); prompt section 3 («Терміни у звітах — за
DC/TMD (англійською) + український відповідник», «Кожен звіт містить: «Результат
автоматичного аналізу. Висновок формує лікар.»»), section 5 («Помилка сторони = критичний
дефект, блокує звіт»), section 14 (synthetic data only for tests, explicitly labelled); risk
R8 (automation bias: evidence first). Stage 1 waits for a labelled cohort and stage (а) for
data and GPU, so the part of stage R that needs neither comes first.

## Decisions

| # | Decision | Implementation |
|---|---|---|
| 1 | One document model, two renderings: the plain text (`report_text` of the findings) and a printable HTML page per language come from one model built from the findings and the glossary, so they cannot say different things. The model shows only what the findings hold: no threshold, norm or reference is added | `report/document.py` (`build_document`: sections, labelled fields, tables), `report/render.py` (`render_text`, `render_html`), `report/__init__.py` (`report_text`, `report_html`, `fill_report_text`, `write_report`) |
| 2 | A glossary names every word of the report, in English and Ukrainian, with where its Ukrainian comes from: verbatim from the terminology table (approved 2026-10-31), the prompt, the clinician's answers or decisions — with the place — or `proposed` (ours). A term claimed from a text must be found there verbatim; otherwise it is ours. DC/TMD terms (the candidate diagnoses and the DDwoR subtype, the soft-tissue summary, the osseous findings, the effusion scales, marrow edema and sclerosis, effusion, intermediate zone, retrodiscal tissue) show the English term in brackets in the Ukrainian report. The glossary stays `draft` until the clinician approves it; every report names the glossary version, says it is not approved and how many terms are ours | `report/glossary.yaml` (0.1.0, `status: draft`), `report/glossary.py` (`Glossary` refuses: an unknown source, a taken term without its place, different placeholders in the two languages, an approved glossary without its approval record or with proposed terms); test `test_terms_claimed_from_the_clinicians_texts_are_in_them_verbatim` |
| 3 | A code the glossary does not name stops the report (a gate, not a warning: a report never shows a word nobody approved, nor hides a code): every missing code is listed, nothing is written. Completeness is tested in advance: every enumerated value of the findings schema; every reason code the code can produce — the rule flags, the reasons of the anatomical check, the codes the producing modules collect into their reason lists, the composite codes (`series_not_processed:`, `not_assessed:`, `param_pending:`, the quality reasons of the inventory `<side>_<gate>:<reason>` with `series_gate.<code>`); every fixed English text of the findings (candidate notes and bases); every series group | `GlossaryGap`; `Terms` collects every miss before raising; CLI exit 6. Tests `test_the_glossary_names_every_*` harvest the vocabulary from the schema, the rules and the source (AST) |
| 4 | Draft until reviewed — our reading of section 5 and of the findings' own rule (`laterality_confirmed`: the report must not be finalised while it is false), assumption 39: a report is final only when the review is `accepted` or `edited` by a named reviewer and the side of every joint is confirmed; until then it is a draft, with a banner naming why at the top and a watermark on every printed page. The draft exists because the side is confirmed by reviewing it; a side conflict found by the inventory still blocks the findings themselves (`ReportBlocked`, unchanged). Findings the clinician rejected get no report | `document.draft_reasons` (`review_status`, `no_reviewer`, `side_unconfirmed`, `no_joints`), `ReportRefused`; banner `ui.banner_draft`, watermark `ui.watermark_draft`; CLI exit 5 |
| 5 | Synthetic findings say so: the findings carry `synthetic` (required); only the example generator sets it; every report rendered from such findings opens with «СИНТЕТИЧНІ ДАНІ — вигаданий приклад, не пацієнт.» | Findings 0.8.0 (`synthetic`); `build_findings(..., synthetic=False)`; `examples.build_examples` sets it and fills `report_text` |
| 6 | Evidence first (R8) and every category with its rules: per joint the summary (candidate diagnoses, radiologist routing, review, limitations), then one row per item of section 4 with the columns item → measurements and evidence → the system's result → status and reasons → rules; tables by slice; in the technical part the whole rule trace (table, rule, status, inputs → outputs, the rule's source verbatim in English), one row per distinct decision; the clinician's review and edits; in the footer the SHA-256 of the findings (report text excluded) and the glossary version | `_Builder.joint`, `technical`, `review`; `findings_digest` |
| 7 | The page is self-contained: no script, nothing fetched (fonts, images, styles inline or system), every string escaped; printable on A4 from the browser (banner and watermark on every page; PDF the same way, no new dependency); readable on a phone (tables scroll inside their frame) | `render_html` |
| 8 | Command `tmjmri report <findings.json> --out <dir>` writes `report.uk.html`, `report.en.html` and the findings with `report_text` filled; exit 1 = the findings do not match the schema, 5 = refused (rejected findings; the cloud folder as target), 6 = a code without a glossary entry; in each case nothing is written. The examples carry both pages | `cli.cmd_report`; `examples/tmj_report.synthetic.{uk,en}.html` |

## Checks

- 376 tests pass on Python 3.11 (locked versions) and 3.13 (358 before; 18 new; two changed to
  findings 0.8.0); pyflakes clean; rules unchanged (0.6.0, configuration hash 28673817…); the
  synthetic examples regenerated (findings 0.8.0: `synthetic`, `report_text`; six series in the
  study block, groups in the inventory's format; the two report pages) and pinned by a test.
- While the tests were written, the completeness test found a code without a word
  (`angles_not_assessable_aspect_unknown`, a 2D export whose raster fits no declared matrix) and
  the provenance test 29 terms marked as taken from a text that were not there verbatim; the
  code was named, 12 terms changed to the verbatim wording and 17 re-marked `proposed`.
- Mutation run: 35 safeguards removed one at a time — every draft condition, the
  refusal of rejected findings, the banners and the watermark, the synthetic label (schema,
  examples, banner), the gap stopping the report and nothing written, a field's own word before
  the shared one, fixed texts translated, parameter names and quality reasons in composite
  codes, every check of the glossary file, a verbatim claim, the fixed blocks, the rules per
  item, evidence before the result, the DC/TMD term, the decimal comma, escaping, the digest
  without the report text, invalid findings and the cloud folder refused; every removal makes a
  test fail.

## Open (the gate of stage R)

- The clinician approves the glossary or corrects it: 353 of its 506 terms are ours
  (`src: proposed`). Three choices need his word in particular: the posterior band —
  «заднє потовщення» (terminology table) where his answers also say «задній край» («кут
  заднього краю»); the effusion grades — Larheim «moderate» «помірний» and «marked»
  «виражений» are from the prompt, «extensive» «значний» and RDC/TMD «slight» «незначний»,
  «frank» «явний» are ours (both scales keep their English names in brackets); the intended use
  «Лише для досліджень — не для прийняття клінічних рішень».
- Two categories come from criterion functions, not decision tables, and carry no rule trace:
  the condylar translation (`criteria.translation_category`, `apex_tolerance_mm`) and the
  condylar position in the fossa (`criteria.pullinger`, `pullinger_concentric_limit_pct`). The
  gate needs every category traceable to its rule: next, trace items for the criterion
  functions (findings change).
- Key-slice images and overlays need the landmarks and masks of stage (а); the report names the
  key slices and says no image is attached yet. The viewer page (accept or reject each item, a
  comment, a local audit log) is part 2 of stage R; confirming a finding in about 10 seconds is
  a property of that viewer with its images.

## Consequences

- `report_text` is derived: whoever changes the findings (the review) renders it again; the
  footer's digest names the findings a report shows.
- A new reason code or value needs its glossary entry in the same change (the tests and the gate
  enforce it); a new term is `proposed` until the clinician approves it.
