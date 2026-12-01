# Phase 3 — the avatar and the clinician's review

Design and order of work, written before any code of the phase (2026-12-01), under the user's standing instruction of
2026-11-30 (`decisions.md`: answer the open questions as is best, record the answer, check everything). Each choice
below marked **[decide]** is taken at the step that needs it and recorded as a decision (Д-46…) with its reason; a fact
marked **[check]** is read from the module's code or output before anything rests on it.

Requirements: PLT-VIEW-01…03, PLT-REV-01, PLT-REV-02, and the on-screen part of PLT-ING-04 (`requirements.csv`).
Hazards: PLT-H03 (a wrong registration shown as accurate), H05 (an unvalidated finding shown as a fact), H06 (a missing
finding read as normal), H10 (a data leak), H13 (an illusion of completeness), H14 (automation bias and confirmation
fatigue).

Gate (step 0b, section 8; `docs/gates/README.md`): every layer in 3D is a reference data set or geometric; the
modules' caveats on every screen; the confirmation queue holds every confirmation the modules wait for; a formative
check with the user at the workstation. The last one needs the user: the instruction of 30.11 replaces the user's
confirmation of a gate, not a check made with the user, so the phase can be built and checked to that point, and the
gate closes only after that check. Synthetic data and open datasets only (brief, rule 9).

## 0. What the modules give for display

From step 0a (`docs/phase0/step0a-report.md`, section 1) and the code on `main` @ `b076246`; what the platform will
rest on is read again from the code and from the modules' own outputs on their phantoms and examples at step 1.

| Module | 3D | 2D, as the module writes it | Its caveats | What it waits for from the clinician | Its own tool |
| --- | --- | --- | --- | --- | --- |
| dental-seg | the scan's mesh per jaw (PLY with per-vertex labels, the case's own file) | none | quality flags, `null` with reasons, mirror flags | the jaw, the dentition stage, the units when not found, the review of its labels (`reviewed`), the side check on clinic scans (G-59) | `dentalseg predict --dentition`; how a person marks a document reviewed: **[check]** |
| dental-ct | surfaces with `--meshes` / `meshes` (STL; the canal never as a surface, R-SEG-13, Л-6) **[check]** what it writes on its phantom | `_report.html` with a section image per tooth (PNG) and the odontogram (SVG), only without `--no-figures` - the orchestrator passes `--no-figures` today | `not_assessed`, `limited`, `verdicts.disabled`, its report's «Не оцінено» and «Вимкнені перевірки» | the orientation of a scan whose device profile is not verified, the age, the approval of thresholds, the review and signature of the report (no tool: R-REV-09, R-REV-12) | `dentalct confirm-orientation`, `dentalct confirm-age` |
| dental-ceph | none (`reference_3d` is a frame of the mid-sagittal plane) | the de-identified image and its landmarks file; no report (deferred by the module) | each measurement's status, `hidden_*`, the scale's status, the profile side check | the redaction of burnt-in text, the profile side, the landmarks and the uncertain ones confirmed | `dentalceph redact`, `dentalceph annotator` |
| dental-tmj-mri | none (no joint geometry) | `report.uk.html`, `report.en.html`, `review.<lang>.html`, key images `images/<sha256>.png` | `not_implemented` / `not_assessable`, the study's quality status, «Бік визначено за заголовками зображень», what lies outside the analysis | each joint's side, a decision on each item | `tmjmri review-page`, `tmjmri review-apply`, `tmjmri review-verify` |
| dental-photo | none | the photos, SVG overlays, the uk/en summary | warnings, contradictions, `needs_review` | the view type, the parity, landmarks and masks, the approval of the result | its API (`photoanalysis serve`, `api/openapi.yaml`) |

## 1. Architecture (decision Р-16, approved 2026-11-25)

- **The viewer** is `apps/patient-viewer` (prefix `viewer:`): the page, its scripts and styles, and three.js (MIT)
  bundled with a pinned version and sha256 - no CDN, no web fonts, no telemetry (PLT-VIEW-03). It reads only what the
  server serves; it computes nothing a clinician reads as a measurement. The root `CLAUDE.md` names `viewer:` once the
  app exists (decision of 30.11).
- **The server** is `dentalcase serve` in `dental-case`: HTTP on 127.0.0.1 only; an API that reads the case document
  and serves the module files it names, by sha256 and only those; the roles of `roles.py`; an access log with a hash
  chain after the photo module's model; the review layer writes only through it. **[decide]** the standard library's
  `http.server` (no new dependency) against FastAPI (the photo module's, outside the workspace).
- **three.js in the repository.** Measured 01.12: `three` 0.187.0 on the npm registry (MIT, the package's sha256
  `ff540832…0728`): `build/three.module.js` (659 KB) imports `build/three.core.js` (1.47 MB), and the package ships no
  minified build; the repository's large-file hook stops a file above 1024 KB. **[decide]** a single minified bundle of
  the parts the viewer uses, made by a pinned bundler from the pinned package with both hashes recorded, or an earlier
  release that ships a minified module (to measure), or an exception in the hook for that one file.

## 2. Layers in 3D — PLT-VIEW-01, PLT-H03

- Only a reference data set (the patient frame's CBCT and what its own module derives from it) or a link at the
  geometric level is drawn in place. A link at the approximate level is not drawn in 3D: it is listed with
  «наближено — не для вимірів» and its data are shown in 2D; a semantic link is listed with its reasons.
- With the shipped parameters no scan is merged (decision Д-31): the scene holds the CBCT's own surfaces (when its
  side is confirmed by its module) and lists each scan with the reason it is not drawn. Without any 3D data of the
  patient: the schema, «схема, не модель пацієнта» (brief 5.7).
- Transparency, sections, the choice of a date (`registration.layers_on`), the lens switch (empty until phase 5).
- A simplified mesh for display takes part in no calculation. A clinician's ruler (a measurement of its own kind) is
  not in this phase **[decide]**.

## 3. 2D views and evidence — PLT-VIEW-02, PLT-H06, PLT-H13

- The modules' own images and reports, as they are: dental-ct's report (its figures need the orchestrator to run
  without `--no-figures`: a change of the step's command and key, with its tests **[decide]**), the MRI reports and key
  images, the photos and their overlays, the cephalogram's image with its landmarks listed (the module draws no
  overlay; the platform draws none of its own **[decide]**).
- A finding opens its evidence (the module's file, the figure or the page in it) before the system's conclusion.
- Every screen with a module's data carries that module's caveats: its «not assessed» list, its disabled checks, the
  bounds of its analysis, the validation mark, the modules that have no quality rules of their own (PLT-ING-04).

## 4. The confirmation queue — PLT-REV-01, PLT-H14

- One list, built from the case document, of everything the modules wait for from the clinician: per item the
  module, the study, what, why (the module's own status), the evidence, and the module's own command that does it. The
  platform writes no module file: the module's command does, and the orchestrator reads its result as it reads any
  run (a kept step is read again as it is now). Whether the platform starts a module's confirmation command for the
  clinician, or shows it to be run: **[decide]** per module, with the module's own rules (dental-ct: `confirm-age` is
  already run from the declared age).
- The platform's own items: pairs that wait for the clinician (identity not assessed, side not cross-checked),
  contradictions (the clinician names the cause).
- The number of requests per case is counted and shown (PLT-H14).

## 5. The platform's review layer — PLT-REV-02, PLT-H14

- Decisions of the platform's level: whether a pair is one patient, the side of a pair, the cause of a contradiction.
  With the bounds unset, a confirmed identity does not make a link geometric: it stays approximate, so it is still not
  drawn in 3D (section 2).
- Each decision records the actor (a pseudonym and a role), what it was made on (the hash of the derived state it
  answers), the evidence shown, the answer, and a reason for every rejection; one item at a time, no accept-all;
  written atomically, with its history and a hash-chained log (as dental-photo and dental-tmj-mri: their formats read
  at step 1).
- The builder reads the decisions as declarations: one made on a state that no longer holds is stale - shown, never
  applied.

## 6. Glossary

Every word of the viewer and the server from the glossary, uk/en; the new terms proposed (glossary 0.5.0, draft).

## 7. Tests and deliberate breakages

- The server: binds 127.0.0.1 only; a role without the right is refused; only files the case names are served, by
  sha256, never a path out of the case; the access log's chain verifies and a broken one is found.
- The page: no external URL, script, style or font (a test over the bundle and the page); what is drawn in 3D comes
  from the server's list, and the server's list is tested (what the page receives), since a browser does not run in
  the tests **[check]** whether a headless browser can be installed here.
- The queue: every item each module waits for, from its own outputs; the review layer: no accept-all, stale decisions,
  the chain.
- A breakage for each control (`scripts/breakages_phase3.py`), as in phase 2.

## 8. Order of work

1. Facts: what each module writes on its phantoms and examples - surfaces, figures, images, reports, review files -
   with sources; the formats of the photo and MRI hash chains.
2. The confirmation queue from the case document, and its tests.
3. The review layer: storage, the hash chain, decisions as declarations; the identity and side decisions feed the
   registration's `awaiting_clinician`.
4. The server and its API: roles, the access log, the files by sha256.
5. The viewer page: layers, 2D views, evidence, the queue, the review; three.js bundled.
6. Glossary 0.5.0; docs; the independent review by a separate agent and its re-checks; the final runs; the formative
   check with the user (the gate).
