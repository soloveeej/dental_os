# Phase 3 — the avatar and the clinician's review

Design and order of work, written before any code of the phase (2026-12-01) and revised the same day after the facts
of section 0 were read from the modules' code and outputs; the choices are decisions Д-46…Д-55 (`decisions.md`), taken
under the user's standing instruction of 2026-11-30.

Requirements: PLT-VIEW-01…03, PLT-REV-01, PLT-REV-02, and the on-screen part of PLT-ING-04 (`requirements.csv`).
Hazards: PLT-H03 (a wrong registration shown as accurate), H05 (an unvalidated finding shown as a fact), H06 (a missing
finding read as normal), H10 (a data leak), H13 (an illusion of completeness), H14 (automation bias and confirmation
fatigue).

Gate (step 0b, section 8; `docs/gates/README.md`): every layer in 3D is a reference data set or geometric; the
modules' caveats on every screen; the confirmation queue holds every confirmation the modules wait for; a formative
check with the user at the workstation. The last one needs the user: the instruction of 30.11 replaces the user's
confirmation of a gate, not a check made with the user, so the phase is built and checked to that point, and the gate
closes only after that check. Synthetic data and open datasets only (brief, rule 9).

## 0. What the modules give for display (read 01.12 on `main` @ `aaacdcf`)

| Module | 3D | 2D, as the module writes it | Its caveats, in its words | What it waits for, per case, and its tool |
| --- | --- | --- | --- | --- |
| dental-seg | the scan's mesh (the case's own file) | none | the `reason` of each quality flag (en; read again, Д-63); statuses and flags (`meta.status`, `quality.flags`, mirror flags) | labels reviewed by a clinician: `meta.status` `auto`, `draft` or `labeled` waits (`docs/conventions.md` §7: `labeled` is a technician's labels, `reviewed` a clinician's); its labeler `tools/labeler.html` sets «перевірено лікарем», then `dentalseg import-v1` writes the document, which comes in through the intake (read again, Д-78: the first reading said it had no review tool) |
| dental-ct | `dentalct meshes --labels --image --out --study-id`: one binary STL per structure, header `dentalct <name> SPACE=LPS`, in the volume's LPS frame, mm (`mesh.py:150`, `io.py:256`); gated by rule 3.6 and the orientation (`cli.py:352`); no canal, incisive canal, lingual canal, mental foramen or nasopalatine canal surface (`NO_SURFACE`, R-SEG-13). On the phase 2 phantom (0.7 mm grid): 32 files, 12 MB, 6 s - maxilla, mandible, sinuses, pharynx, a crown, an implant, 25 teeth | `<stem>_report.html`: no script, no external resource, one inline SVG (the odontogram); no section figure - `analyze` calls the report without the volume (`cli.py:1029`), the figures need it (`report.py:591`) (ЗК-21) | `research_use_only` in every file in research mode and the scan-frame file's `note` (en; read again, Д-63); the report's banners, disclaimers and warnings (`class` `banner`, `disc`, `warn`; read again, Д-70) and its sections `not-assessed` «Не оцінено», `limited` «Обмежено», `disabled` «Вимкнені перевірки (пороги не затверджено)» (`report.py:751-766`); on the phantom 2.9 k, 0.2 k and 1.1 k characters of text; its word on its own validation (`validation`, as codes, Д-70) | the orientation of a volume whose device profile is not verified: `dentalct confirm-orientation`; the age: `dentalct confirm-age` (the platform runs it from the declared age); the review and signature of the report: no tool (R-REV-09, R-REV-12); thresholds: the user's, per installation; its proposal to renumber the CBCT's teeth by a scan (`--confirm-renumbering`): not asked, its codes carried (Д-68) |
| dental-ceph | none (`reference_3d` is a frame of the mid-sagittal plane) | the image is the module's input, not its output; no report (deferred by the module) | `disclaimer_uk`, `messages_uk`, the `note_uk` of each interpretation rule it switched off and of its planner limits (uk; read again, Д-63); statuses and flags (codes) | the landmarks and the uncertain ones confirmed, and the profile side (`image.profile`, which the annotator will not save without): `dentalceph annotator`, then `dentalceph measure` (`cli.py:1004`, `landmarks.schema.json`) |
| dental-tmj-mri | none (no joint geometry) | `report.uk.html`, `report.en.html` with the key images inline (data URIs) and a strict CSP; `images/<sha256 of the pixels>.png` (ADR-0023) | `intended_use` in both files (en; read again, Д-63); in the findings: `disclaimer`, `out_of_scope_notice`, `laterality_notice` (uk, en; constants of its schema), and its report's words when the red flags were not assessed (`red_flags_assessed` false; Д-79) | each joint's side and a decision on each item: `tmjmri review-page`, then `tmjmri review-apply` (`report/review.py`) |
| dental-photo | none | the photos (its input), SVG overlays | the `text` of each warning, contradiction and reason for review, in the language of its `summary` (read again, Д-63); codes (`warnings[].message_key`, `needs_review`) | the result's review, and the view type and parity of a photo once its analysis exists: `POST /v1/analyses/{analysis_id}/review` (`api/openapi.yaml`: `PATCH /v1/images/{image_id}` then answers 409 `USE_REVIEW`; read again, Д-78) |

Read again when the viewer was done (01.12, decisions Д-63…Д-65): the first reading took only the words the brief
names as examples and missed those above marked "read again". The quality of the input (PLT-ING-04, brief 4.2):
dental-seg checks the scan by its own rules (`quality`: the scan's confidence, repairs, flags), dental-photo each photo
(`images[].quality`: grade, issues); dental-tmj-mri's study status comes from the series headers only
(`ingest/inventory.py`); dental-ct's analysis says it ran no image quality check (`qa.status` `not_run`,
`qa.checks_not_run` with `image_quality`); dental-ceph has no quality rule (its checks are the landmarks' geometry).

The hash chains: dental-photo's audit log (`audit/log.py`) - per entry `prev` and its own `hash` (SHA-256 of the entry
without it), a head file with the count and the last hash (an HMAC under the store's key), a time `ts`; dental-tmj-mri's
review log (`report/review.py`) - per entry `seq` and `prev_sha256` (the SHA-256 of the previous line), events with a
time `at`.

## 1. Architecture (decision Р-16, approved 2026-11-25; Д-52, Д-53)

- **The server** is `dentalcase serve <case> --viewer <folder> --actor <role>:<id> …` in `dental-case`, on the Python
  standard library: 127.0.0.1 only; a random token per actor, made at start, printed once, held in memory; the token in
  the `Authorization` header; the Host header checked; no CORS; a strict content security policy; module files served
  only by their view id and the sha256 the case document names - another, or an id it does not name, is a changed
  case (Д-72, Д-83); every request answered and in the access log, by its route (Д-73, Д-83); HEAD on the page's
  files only; the review layer written only through it.
- **The viewer** is `apps/patient-viewer` (prefix `viewer:`): a static page - HTML, CSS, JavaScript modules - and
  three.js 0.187.0 (MIT) bundled with a pinned esbuild into one minified file of the parts the page uses, with its
  licence and both sha256. It reads only what the server serves and computes nothing a clinician reads as a
  measurement. The root `CLAUDE.md` names `viewer:` once the app exists.

## 2. The case document 0.5.0 (0.6.0: `quality_check`, Д-64, Д-65)

- `views` (Д-47): `{view_id, study_key, result_id, role, path, sha256, structure, frame_id}` - role `report` (a module's
  HTML report) or `surface` (a binary STL, `structure` a dental-ct structure name, `frame_id` the CBCT study's frame).
  From the orchestrator's dental-ct runs: the study step keeps its report and the surfaces of a new command of the step,
  `dentalct meshes`; a fusion step keeps its report. Stored under names the orchestrator makes
  (`views/<study>/[with-<partner>/]dental-ct-run-<n>-report.html`, `…-surface-<structure>.stl`). The builder checks each
  file: its sha256, a binary STL whose header dental-ct wrote and whose triangle count matches its size, a report with
  no `<script`.
- `module_notices` per result (Д-48): the module's own sentences - dental-tmj-mri's three notices (uk, en); dental-ct's
  report banners, disclaimers and warnings (Д-70) and its three report sections cut by their ids, as lines (a table
  row's cells joined); every result's own words (Д-63).
- `review` (Д-50): the decisions of the journal that the case reads - per subject the last one - each with its state:
  `applied`, `stale` (the results it was made on changed), `not_applicable` (what it answers is not asked: the pair is
  not waiting for it).
- Identity and side of a pair gain `confirmed_by_clinician`; a result's rejection gains `rejected_by_clinician`
  (Д-56); a view the builder does not take is listed with its problem (Д-58).
- 0.6.0: `quality_check` per result - how the module checked its input's quality (`own_rules`, `headers_only`,
  `not_checked`, `not_applicable`; Д-64). A stored 0.5 version is an earlier schema (Д-59, Д-65).

## 3. Layers in 3D — PLT-VIEW-01, PLT-H03 (Д-46, Д-54)

- Drawn: the surfaces of the CBCT whose link is the patient frame's, from its accepted analysis that neither its module
  nor a contradiction withholds whole, on the chosen date (`registration.layers_on`). Tooth numbers are shown only where
  they are not withheld (Д-32): otherwise the teeth are one layer without numbers.
- Grouped as the brief names them: teeth, bone (maxilla, mandible), sinuses, airway (pharynx), restorations (crown,
  bridge, implant). The canal has no surface: it is listed «лише на зрізах; зрізів модуль не дає» (ЗК-21). The TMJ is a
  mark on the mandible's entry, not a layer.
- Not drawn: everything else, each listed with its reason - a scan (approximate or semantic), another CBCT, a photo, a
  cephalogram, an MRI.
- Transparency per layer, one section plane, the date, the lens switch (empty until phase 5). Without a patient frame:
  the schema «схема, не модель пацієнта».

## 4. 2D views and caveats — PLT-VIEW-02, PLT-H05, H06, H13

- The module's report as it is (a sandboxed frame, no script): dental-ct's, of the study and of each fusion.
- On every screen with a module's data: its validation state («не валідовано — не для клінічних рішень»), its mode as
  its file says it (Д-80), its review status, its codes verbatim (`module_blocks`, with the glossary's words where it has them), its notices
  (every result's words about itself, Д-63); how the module checked its input's quality - «якість не перевірялась»
  where it has no rules, «якість перевірено лише за заголовками» for the MRI (PLT-ING-04, Д-64); a file for display
  not taken, with its problem (Д-58, Д-65).
- A finding opens its evidence («Докази»: what the modules gave) before the platform's outcome («Висновок платформи»:
  each check with its state and what it found), then the answers (Д-80, Д-84).

## 5. The confirmation queue — PLT-REV-01, PLT-H14 (Д-49)

`confirmations.items(doc)`: from each accepted result, by its own fields - dental-seg labels not reviewed; dental-ct an
unconfirmed orientation, a report not signed; dental-ceph landmarks not confirmed, a profile side not consistent;
dental-tmj-mri a review pending, a joint's side not confirmed; dental-photo a review pending, a view the model or the
assistant named, a parity not determined - each with the module's tool. The platform's own: a declaration missing
(stage, age, date, mandible state), a pair waiting for the clinician (identity not assessed, side not cross-checked), an
unresolved contradiction (not use a source, or correct the declaration), the cause of every pair the platform found
inconsistent, a jaw dental-ct could not register too (`pair_cause`, Д-57, Д-78), a stop of the clinician's whose
results changed (`decision_stale`, Д-69: one item per kind, with the answers the layer takes, Д-85). Not asked:
dental-ct's renumbering by a scan (Д-68); a confirmation of one kind on a pair the clinician stopped by the other
(Д-85). Per-installation decisions apart. The count is shown.

## 6. The review layer — PLT-REV-02, PLT-H14 (Д-50, Д-51)

- Subjects: a pair (`scan_study`, `jaw`, `cbct_study`), a result (its sha256). Answers (Д-57: only those the case
  waits for): identity - `same_patient`,
  `another_patient`, `mirrored_file`, `anatomy_changed`; side - `side_agrees`, `side_disagrees`; result - `not_used`;
  every subject - `revoked`. A note for every answer but the two confirmations, at most 200 characters on one line,
  screened as free text (Д-76, Д-81: no month named, no date in digits, words, ordinals or Roman numerals, with or
  without its year, no phone or card number, no UUID or hash-like run; tooth lists and measurements with their unit
  pass). A stop whose results changed still stops until it is revoked or decided anew (Д-69).
- Each decision records the actor (role, pseudonymous id), the basis (the sha256 of the results it is about), the case
  version it was made on, the answer and the note; the last decision on a subject wins; one per request.
- The journal is hash-chained, with a head; `verify` finds an edited, removed or cut-off entry, and a stored case
  version's head the journal no longer holds (Д-77). It holds no secret key
  (dental-photo signs its head with an HMAC under its store's key; a key here needs the clinic's key store, an open
  question): it does not stop one who rewrites the whole journal, its head and every case version consistently. A
  failure between an entry and its head leaves the journal refused (fail closed) until a person checks that entry.

## 7. Glossary

Every word of the server and the viewer from the glossary, uk/en; the new terms proposed (glossary 0.5.0).

## 8. Tests and deliberate breakages

- Case 0.5.0: views, notices, review in the parser and the builder; every earlier test passing.
- Queue: an item for every waiting status of each module's own examples and of the synthetic variants.
- Review: the journal's chain, head, stale and not-applicable decisions, each effect, no bulk.
- Server: 127.0.0.1 only; a request without a token, with another's token, from another Host refused; a role without
  the right refused; only named files, never a path; the access log's chain.
- Page: no external URL in the page or the bundle; in a headless browser (where installed) every request goes to the
  server, the CBCT's surfaces are drawn, the caveats and the queue are on screen.
- A breakage for each control (`scripts/breakages_phase3.py`).

## 9. Order of work

1. Facts (section 0). Done 01.12.
2. Case 0.5.0: views (the orchestrator's `meshes` command and the collection of reports and surfaces), module
   notices, the review slot; the builder's checks.
3. The confirmation queue.
4. The review layer and its effects.
5. The server and its API.
6. The viewer page; three.js bundled.
7. Glossary 0.5.0; docs; the independent review by a separate agent (01.12: 19 findings, fixed - Д-68…Д-80) and its
   re-check (01.12: 1 major, 12 minor findings and 5 nits, fixed - Д-81…Д-86); the final runs; the formative check
   with the user (the gate).
