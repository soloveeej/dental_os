# dental-tmj-mri

TMJ MRI analysis for clinical decision support — a module of the *Dental diagnostic and
treatment planning OS* (next to aligner-seg and dental-ct).

> **Research use only — not for clinical decision-making.** Every report carries:
> «Результат автоматичного аналізу. Висновок формує лікар.» The module does not make a
> diagnosis and does not recommend treatment; the clinician reads the MRI and decides.
> Personal, non-commercial use (`docs/assumptions.md`, item 11). Private repository: no licence
> is granted.

**Where the code lives:** since 2026-11-05 this module is the package `packages/dental-tmj-mri`
of the monorepo `dental_os` (decision 2026-11-08, item 5); there is no separate repository.
Commits for it carry the prefix `tmj:`.

## Status: stage 1, part A; stage R, parts 1 to 3; the audit of 2026-11-18 (2026-11-25)

Stage 0 passed its gate on 2026-10-31 (`docs/gates/stage-0.md`). Stage 1 (data import) has
everything that does not need data; its gate waits for the first labelled cohort
(`docs/gates/stage-1.md`). Decisions of 2026-11-01 (ADR-0010), clarification 3 of 2026-11-03
(ADR-0011) and the decisions of 2026-11-05 to 2026-11-10 (ADR-0012 to ADR-0019)
applied; the report generator of stage R built (ADR-0020), its glossary approved by the
clinician on 2026-11-12 (ADR-0021); the review page and the audit log built (ADR-0022); the
key images with their overlay built (ADR-0023), also from enhanced MR images (ADR-0024). The
independent audit of 2026-11-18: steps 1 and 6-9 and the findings that need no decision of the
clinician applied, with the independent review of ADR-0012 ... ADR-0024 and its fixes
(`docs/gates/audit-2026-11-18.md`, `docs/gates/review-2026-11-18.md`); steps 2-5 wait for his
decisions. Done, with tests (their number and the checks run: `docs/gates/stage-R.md`):

- **Dataset import** (`tmjmri dataset import`, ADR-0009): one manifest per dataset (templates
  for DICOM + joint-level label table, 2D image exports + image labels, NIfTI + masks; IXI);
  only MR objects with patient geometry; NIfTI + technical JSON with scrubbed headers, native
  and mapped labels (unknown values stop the import), masks only exact, stable patient-level
  splits with external centres held out, face check per volume against the joints of the same
  study with defacing or exclusion (no exemption for public data; whole-head data such as IXI
  only as crops of the joint boxes, `tmjmri localize`), identifying data in a DUA source
  quarantine the delivered version, OCR text inside the joint box excludes an image and text on
  its margins keeps the crop, refs salted with a secret kept in a key store apart from the data, a scan of every
  shareable file, a data card with the received archive, its date and checksum, the importer
  commit and the stage-1 gate criteria, `provenance.json` and `files.sha256` with a dataset
  hash that model cards record (reproducible re-import, tested), and a QA sheet for optional
  viewing; shareable and private outputs kept apart; a cloud folder whose only writer is
  `tmjmri dataset export`, which re-runs a PHI audit and a face check itself; no defacing cut
  crosses a joint box (a cut that would is refused and the volume excluded). Checked by
  independent reviews (`docs/gates/stage-1.md`).
- **Safety gate of the disc model** (decisions 2026-11-05, item 4, and 2026-11-06, item 3;
  `validation.py`): a model card with a disc output is refused unless, per patient on an
  external test with a consensus or surgical reference, the patients with a DDwoR reference
  given `ddwor = false` have a point estimate ≤ 2 % and a one-sided 95 % exact upper bound
  ≤ 5 % (at least 59 / 93 / 124 patients with 0 / 1 / 2 misses). tmj_flags carry
  `null_means: not_cleared`: null never clears a joint.
- **Millimetres only from a scale the DICOM vouches for** (H5, decisions 2026-11-06 and
  2026-11-08): an original MR image whose pixel tags agree (UIDs exactly; orientation 0.5°,
  pixel size 1 %, slice step 5 %), or a NIfTI whose dcm2niix JSON or DICOM tags match it
  within the same tolerances and which shows no undocumented sign of cropping or resampling;
  a missing PixelSpacing is unknown, never 1.0, and an image of unknown size is written with
  the unit "unknown". 2D exports are written in pixel units: their declared size enters only
  the gates and the resampling — the 0.7 mm rule on any raster (above it every image of the
  dataset is excluded), the width check and the resampling to the 0.4 mm model grid only on a
  raster of the declared image matrix; a published image on another raster is kept without a
  size, with no angle unless its raster is proportional to the matrix; their angles assume
  square pixels (band 7°) and they enter no acceptance criterion. A NIfTI whose qform and sform
  have opposite handedness is not processed.
- **Human-readable report** (stage R, part 1, ADR-0020; `tmjmri report`): text and HTML in
  Ukrainian and English from `tmj_findings.json`, the single source of truth; per item the
  measurements and evidence first, then the system's result, status, reasons and rules; the
  whole rule trace with its sources; the fixed blocks on every report. Every word comes from a
  glossary (`report/glossary.yaml`) that names where each Ukrainian term was taken from —
  verbatim from the clinician's texts or our wording he approved (glossary 0.1.0, approved
  2026-11-12); a term added later waits for his approval and the report says so; a code
  without a word stops the report. Every category names its rule, the criterion functions
  and the routing decision included (ADR-0021). A report is a draft (banner,
  watermark on every page) until the review is accepted by a named reviewer and every side is
  confirmed; rejected findings get no report; synthetic findings say so.
- **Review page and audit log** (stage R, part 2, ADR-0022): `tmjmri review-page` writes a
  self-contained page (no network, its own script only) where the clinician accepts or rejects
  each item from its evidence — the side of each joint first, a comment for every rejection,
  nothing accepted in bulk — and saves his decisions to a file; `tmjmri review-apply` applies
  that file only to the findings it was made from, writes the reviewed findings, the planner
  flags and the report pages, and every event to a hash-chained local audit log
  (`tmjmri review-verify`). A side found wrong rejects the analysis (no report); a rejected
  item makes the planner flags it feeds null («not cleared»); comments are screened for dates,
  long numbers and e-mail addresses. The new words (glossary 0.2.0) wait for the clinician's
  approval.
- **Key images** (stage R, part 3, ADR-0023): `tmjmri key-images` renders every key slice of the
  findings from the study's DICOM files — on its own voxel grid, enlarged without resampling,
  sagittal slices with the face to the left and the top up (the clock of the report reads on
  the image), the overlay of its evidence (points, lines, contours in patient millimetres)
  mapped through the slice's geometry; an element off its slice is never drawn, and an image
  that would leave one out is not made. Every image carries the joint's side, which must be
  the side the inventory gives the slice's series (a mismatch: exit 2, nothing written), the
  patient's directions, a 10 mm bar and, for synthetic findings, «SYNTHETIC». Images are named
  by the SHA-256 of their pixels; the report and the review page show each in its item's row
  with its legend and name one that is missing or changed. A frame of an enhanced (multi-frame)
  MR image is a slice like a classic one, with the geometry, rescaling and laterality of its own
  functional groups; the slice's own laterality tag, when it names a side, must be the joint's
  side too (ADR-0024). The new words (glossary 0.3.0) wait for the clinician's approval.
- **Joint localization** of whole-head volumes (`localize/`, decision 2026-11-03, item 6):
  affine registration to a whole-head template with the two joint boxes defined once on the
  temporal bone (`tmjmri localize define`), automatic QA (box inside the volume — in-plane for
  a 2D acquisition — sides kept, registration
  cost, similarity to the template's box, left-right symmetry), crops of the boxes only. The QA
  thresholds are pending [PARAM]s, so the crop path refuses to run until they are set; no
  whole-head template is bundled (the one nilearn ships is brain-only).
- **Reformatting** of 3D series onto (oblique) sagittal / coronal planes given the condyle axis
  (`ingest/reformat.py`).

- **Clinical definitions v2.11** (`docs/clinical-definitions.md`), approved by the clinician on
  2026-10-31 (ADR-0008) with the follow-ups decided on 2026-11-01 (ADR-0010), clarification 3
  of 2026-11-03 (ADR-0011: Table 2 of Ahmad & Schiffman 2016 as the source of the disc and
  binary-effusion definitions), the safety metric of 2026-11-05 and 2026-11-06 and the rule
  for a missing pixel size (ADR-0012, ADR-0013), the 7° band for square pixels assumed
  (ADR-0014), the amendments
  of 2026-10-29 and literature checks of 2026-10-30, 2026-10-31 and 2026-11-05.
- **Rule engine**: `src/tmjmri/rules/tmj_rules.yaml` (rules 0.6.0) — 11 decision tables, 92
  rules, every rule sourced; load-time proof that every input combination is covered and no
  rule is shadowed; no pending [PARAM]; preliminary values marked `provisional`; the
  configuration's SHA-256 and the provisional parameters are written into every report.
- **12:00 reference** (ADR-0001): primary `condyle_centre_vertical` (circle fitted to the
  condylar contour, image S–I axis), secondary `eminence_slope_perpendicular` with the
  construction of Shaefer et al. 2012 (perpendicular from the midpoint, translated to the
  condylar centre; Shaefer's point recorded) for borderline angles; the line to the posterior
  band checked against the tangent angle; Drace & Enzmann and lateral-variant flags.
- **JSON Schemas** (draft 2020-12): findings, planner flags, clinical input, series inventory,
  dataset manifest, data card, model card (minimum fields); a synthetic end-to-end example
  (`examples/`).
- **Ingest** (`tmjmri inventory`): multivendor DICOM (classic and Enhanced MR) → sequence class,
  fat suppression, plane/obliquity, side (tag + description + relative geometry; coronal images
  placed against the sagittal slabs; conflicts block the report), mouth state, geometry gates
  (slices counted per joint), per-joint availability of each output, paediatric mode from age;
  dual-echo and Dixon series split into stacks; repeated positions flagged as dynamic. Free
  text is never copied: only vocabulary tokens of the descriptions are kept.
- **Report assembly**: inventory → study block of the findings (`study_from_inventory`); a side
  conflict raises `ReportBlocked`; fixed out-of-scope block and radiologist routing of in-scope
  findings on every report.
- **PHI audit** (`tmjmri phi-audit`) modelled on DICOM PS3.15 Annex E, including retained
  descriptors, optional OCR of burned-in text; **conversion** to NIfTI with technical-only
  sidecars, localizers and large-FOV series skipped (`tmjmri convert`).

Not yet: image models (stage а), effusion/marrow (б), bone (в), CBCT TMJ (в′) - so the key
images of a real study wait for the landmarks of stage (а); image-based quality checks (motion,
metal, SNR, cropped FOV); the instrument-data comparison (implemented, disabled until a JMA parser and a
real export exist); the protocol-audit tool for partner centres; an import of a real cohort
(none received). Plan: `docs/plan.md`; gate records and §14 self-checks: `docs/gates/`.

## Install

One source of versions: the workspace lock `uv.lock`. In the monorepo, `uv sync --all-packages
--extra data` (the extra brings the pinned dcm2niix). `requirements-lock.txt` is that lock exported
for this module with its extras `dev`, `data` and `localize` (the command is in its second line;
run it again after `uv lock`), for an environment without the workspace; a test holds the two to
the same packages, versions and hashes (audit of 2026-11-18, P3-02):

```bash
python3.11 -m venv .venv && . .venv/bin/activate
pip install --require-hashes -r requirements-lock.txt   # exact, hashed versions
pip install -e . --no-deps
# with uv inside the monorepo: uv pip install --no-config --require-hashes -r requirements-lock.txt
# (--no-config: the workspace's constraint torch>=2.2 has no hash and stops a hashed install)
```

`dcm2niix` is pinned (1.0.20261029, extras `data` and `dev`): what it writes is part of the
de-identification, so the module runs the one installed next to its Python, else the one on PATH,
and each data card records the version used. `tesseract` (OCR audit) is a system binary, not
pinned: each data card records its version.

## Use

```bash
tmjmri inventory  <dicom_dir> --out inventory.json --private-map private_map.csv
tmjmri phi-audit  <dicom_dir> --out phi_report.json [--allow dates,institution,device] [--ocr]
tmjmri convert    <one_study_dir> --out nifti/ [--include-all]   # LOCAL use: no face check
tmjmri rules-check
tmjmri validate   findings|flags|review|clinical_input|series_inventory|data_card|model_card <file.json>
tmjmri examples   --out examples/
tmjmri key-images <tmj_findings.json> <dicom_dir> --salt <salt> --out <dir>   # images/<sha256>.png + findings
tmjmri report     <tmj_findings.json> --out <dir> [--images <dir>] [--log <audit-log.jsonl>]   # report.uk.html, report.en.html, findings + report_text
tmjmri review-page   <tmj_findings.json> --out <dir> [--lang uk|en] [--images <dir>] [--log <audit-log.jsonl>]   # review.<lang>.html
tmjmri review-apply  <tmj_findings.json> <tmj-review-….json> --out <dir> [--log <audit-log.jsonl>] [--images <dir>]
tmjmri review-verify <tmj_findings.json> [--log <audit-log.jsonl>]     # the audit log ends with these findings
tmjmri dataset list                                   # packaged manifests
tmjmri dataset lint   <manifest.yaml>
tmjmri dataset import <manifest.yaml|id> <source_dir> --out <out_dir> [--ocr [--ocr-review]] [--no-convert]
                      --archive <received.zip> --received YYYY-MM-DD [--key-dir <keys>]
                      [--joint-template <joint_template.json>]   # whole-head data: joint crops only
tmjmri dataset verify <out_dir>/<id>                  # files vs files.sha256; prints the dataset hash
tmjmri dataset cloud-init <cloud_dir>                 # mark the folder that goes to the cloud
tmjmri dataset export <out_dir>/<id> --to <cloud_dir> # the only writer of the cloud folder
tmjmri localize define --template <head.nii.gz> --right=X,Y,Z --left=X,Y,Z --name N --method M --out <json>
```

Run `dataset import` from a clean git checkout (`pip install -e .`): the data card records the
commit, and an unknown commit or uncommitted changes leave the stage-1 gate unmet. `--archive`
takes the zip/tar archive(s) or file(s) exactly as received: every source file must be found in
them; their names stay in `<id>.private/`. The salt of the refs is created on the first import
in the key store (`--key-dir`, `$TMJMRI_KEY_DIR`, default `~/.local/share/tmjmri/keys`; owner-only;
never inside the source, the output or this repository) and reused by every re-import: keep and
back up that folder, also when a DUA makes you delete the data. (Imports before 2026-11-01 kept
it in `<id>.private/salt.txt`; copy that file to `<key_dir>/<id>.salt`, mode 600, to keep their
refs.)

Exit codes: `inventory` 2 = side conflict (report blocked); `phi-audit` 1 = leaks found;
`dataset import` 1 = PHI found in the output, 4 = a value the manifest does not map (the value
is written only to a local error note), 5 = not imported (licence, face policy, existing
output, the cloud folder as target), 6 = invalid manifest, 7 = unexpected error (only its type
is printed; `--debug` shows the traceback on this machine), 8 = the delivered version is
quarantined (identifying data in the source DICOM files of a DUA dataset; record and a draft
notice to the owner in `<out_dir>/<id>.quarantine.private/`); `dataset export` 1 = the
exporter's own PHI or face check found a problem, 5 = refused (not a cloud folder, licence, an
unmet gate — only "no TMJ labels" is accepted —, pixels not screened by `--ocr`); `report` 1 = the findings do not match the schema or contradict themselves (two joints of one side, a joint reading
a series of the other side, a block not implemented that states a result, an assessed item or a routing without its
rule, a correction in `review.edits`, a comment that looks like patient data), 5 = refused (findings the clinician
rejected; a review no audit log ends with — `--log`, else the log the findings name next to them —, or decisions in
findings that name no log), 6 = a code the glossary does not name — nothing is written in either case; `review-page`
1 = invalid findings (the schema, or a review that contradicts itself), 5 = a review no audit log
ends with, 6 = a word without a glossary entry; `review-apply` 1 = a file does not match its schema or the events are invalid
(order, time, an item the clinician does not decide on, a rejection without its comment, a
comment that looks like patient data), 5 = refused (the review was saved from other findings or
for another study, the audit log is broken or does not end with these findings), 6 = a word
without a glossary entry — nothing is written (run again after an interruption between the audit log and its
files, the same command writes the files the log already holds and appends nothing); `review-verify` 5 = the audit
log is broken or does not end with these findings, or their stored report text is not the text they give (edited by
hand, or written with another glossary: `tmjmri report` writes it again), 6 = a word without a glossary entry;
`key-images` 1 = invalid findings, a series not found (the
salt is not the inventory's), a slice that does not exist or cannot be named (repeated
positions, a frame without its geometry) or read (pixels that cannot be decoded, a palette or colour image, values
that are not numbers), an overlay element that does not lie on its slice inside the image or that a label would
cover (the side, a letter, the scale), a series the inventory found repeating its slice positions, a series that is
not of MR images, a localizer, a series
that declares text burned into its pixels, 2 = side conflict (the joint's side is not the side of the slice's
series, or of the slice's own laterality tag; a series that holds both joints in one image; an axial series, which
the inventory never places against the joints), 5 = refused
(findings that already have a review) — nothing is written; `convert`, `inventory`,
`phi-audit`, `examples`, `report`, `review-page`, `review-apply`, `key-images` and
`localize define` 5 = the target is in the cloud folder. Every command: 3 = a tool or library it needs is not
installed (named on the screen; `convert` without dcm2niix). `report`, `review-page` and
`review-apply` take the key images from `--images` or from the folder `images` next to the
findings.
`private_map.csv`, `<out_dir>/<id>.private/`, `<id>.quarantine.private/` (UIDs, paths, patient
keys) and the key store (secret salt of the refs) stay on the machine: never upload or commit
them. Only `tmjmri dataset export` writes into the cloud folder; the output of
`tmjmri convert` never goes there (it is not face-checked).

## Tests

```bash
python -m pytest -q            # all; OCR and dcm2niix tests skip if the binaries are missing
python -m pytest -q -m "not ocr and not dcm2niix"
```

Test DICOM files are generated on the fly (`tests/synthetic_dicom.py`, synthetic only); real
vendor headers come from files shipped with pydicom and nibabel.

## Versions

`0.<newest ADR>.<release>` (`software.version` of the findings and the flags): the minor number
is the number of the newest ADR in `docs/adr/`, raised in the commit that adds it; the last
number counts the releases since that ADR that change what the module writes or reads (0.24.1:
the audit of 2026-11-18 and its review, after ADR-0024; until then every state was 0.1.0). The
exact commit is `software.git_sha`. A test holds the minor number to the newest ADR (audit of
2026-11-18, P3-09).

## Layout

```
src/tmjmri/
  rules/        tmj_rules.yaml, engine.py, criteria.py, aggregate.py, geometry.py
  schemas/      *.schema.json + validation helper
  ingest/       dicomio.py, tokens.py, classify.py, laterality.py, gates.py, inventory.py,
                convert.py (dcm2niix, sidecar and header scrubbing), reformat.py
  deid/         audit.py (PHI audit, OCR), face.py (face check, defacing), crop.py (joint box),
                ocr.py
  localize/     joints.py, localizer.yaml (joint localization of whole-head volumes)
  validation.py safety gate of the disc model (stage а)
  datasets/     manifest.py, sources.py, labels.py, splits.py, importer.py, card.py, qa.py,
                imageio.py, keys.py (key store), integrity.py (dataset hash), cloud.py
                (cloud folder, exporter), manifests/*.yaml
  assemble.py   measurements -> rules -> schema-valid findings and planner flags
  report/       glossary.yaml (every word of the report, UA/EN, with its source), glossary.py,
                document.py (the report as a document model), render.py (text, HTML),
                review_page.py (the clinician's review page), review.py (applying a review,
                the audit log), keyimage.py (key images with their overlay)
  examples.py   synthetic example documents, report and review pages
  cli.py
docs/           assumptions, clinical definitions, data licences and requests, label mapping,
                literature check, risk analysis, plan, adr/, gates/ (gate records),
                inputs/ (verbatim prompt and answers), open-questions.uk.md (what waits
                for the clinician, in Ukrainian), evidence/ (what the records cite and
                was kept only in chats: its README.md)
tests/
```

## Data rules

- No patient data, images, weights or private maps in the repository (`.gitignore`).
- Outputs use salted hash references (`st_…`, `se_…`, `pt_…`); the salt is random, secret and
  kept in the key store apart from the data; nothing identifying is printed.
- Before any cloud upload: only the shareable folder of `tmjmri dataset import` with zero PHI
  in its output scan — private tags never copied, localizers and non-MR objects excluded,
  volumes showing the face defaced or excluded, NIfTI headers scrubbed (ADR-0009,
  `docs/data-licenses.md`). `tmjmri phi-audit` findings on the source go to the data owner.

## Known limitations

- No image models yet: findings are produced from measurements, which are synthetic in tests.
- The acceptance criterion "100 % of series classified correctly" (stage 0, re-checked in stage
  1 per dataset) cannot be tested until a dataset arrives.
- Quality gates use header data only; motion, metal artefacts, low SNR and a cropped field of
  view are not detected yet.
- Ingest heuristics were checked on synthetic studies for six vendors (written together with
  the vocabularies, so not an independent test) and on real Siemens and Philips headers only;
  they must be re-checked on each received dataset (list: ADR-0004, "Engineering heuristics").
- 3D isotropic series can be reformatted onto true sagittal / coronal planes; oblique TMJ planes
  need the condyle's long axis, measured in stage (а).
- Without descriptions, mouth state comes from acquisition order (low confidence, flagged).
- Red flags are not screened in v1 (decision 2026-10-31): every report says so and asks for a
  radiologist's reading of the whole study.
- `tmjmri convert` (stage 0) skips large-FOV series but is not face-checked: local use only.
  `tmjmri dataset import` defaces a volume when the joints of the same study give a cut plane
  and excludes it otherwise. The face rule's numbers are engineering heuristics (ADR-0009), to
  be checked on the first real dataset.
- No real cohort has been imported: the importer, the manifests' layouts and the 2D orientation
  rule are tested on synthetic data only; IXI's file naming is unverified. The whole-head crop
  path runs on synthetic heads; for IXI it needs a whole-head template with its joint boxes
  (`tmjmri localize define`) and the three QA thresholds, which are still pending.
- 2D datasets (decision 2026-11-03, item 4): checks are automatic and the QA sheet never blocks;
  a declared pixel > 0.7 mm excludes the export; wider than 200 mm (oblique-sagittal) or 240 mm
  (coronal, axial) is excluded. A 2D export gives no mm outputs even with a declared pixel
  size: its scale cannot be traced to an original MR image (H5, decision 2026-11-06, item 1;
  assumption 32). Without a pixel size only published images are kept (unmeasured, written
  with the unit "unknown"); an unpublished 2D dataset without one is not imported — there is
  no anatomical scale (decisions 2026-11-05, item 3, and 2026-11-06, item 1). Pixels of a 2D
  export are taken as square (assumption 35). The declared orientation is not checked by anyone.
- OCR is a screen with false positives and negatives (on noise-only synthetic series it found
  text in 3 of 4; its share of exclusions on real slices is measured on the first cohort, audit
  of 2026-11-18, P3-10); reports never contain the recognised text, local records only keyed
  hashes of it. A word counts only when a second pass at twice
  the resolution finds it in the same place; text inside a joint box (or anywhere in a 2D
  export, which has no box) excludes the item, text only on the margins keeps the crop to the
  box. Local review copies only with `--ocr-review`.
- Splits are stable (patients added later never move); the proportions must stay within ±5
  percentage points of the ratios or the gate stays unmet (balance by adding patients, never by
  moving them); the external test is a whole held-out centre or scanner. One person under two
  record numbers is not detectable.
- Parameter values approved on 2026-10-31 are preliminary (`provisional`), and so are our rules
  of use of the secondary 12:00 method and our reading of the posterior-band line (ADR-0011);
  bases of our assumptions are in `docs/assumptions.md` (items 17–35; engineering values of the
  import in ADR-0009).
- Radiologist routing answers `unknown` until every routed item is assessed (loose bodies
  arrive with stage в); the reasons name what is missing.
- The audit log of the review (ADR-0022) shows the order of the events and that none was
  changed, not who made them: the head of its hash chain is kept in the same findings, with no
  anchor outside them, and the reviewer's name is free text without authentication - a
  limitation of research use (audit of 2026-11-18, P3-10). An application stopped between the
  log and the files is completed by running the same command again (review C-19).
- The comment screen of the review page cannot tell a name from other words: a comment with a
  name passes it (the page asks for no patient data); a bare number of five digits or fewer
  passes too until the length of the clinic's card numbers is known (P3-07).
