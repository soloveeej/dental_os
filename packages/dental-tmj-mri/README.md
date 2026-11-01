# dental-tmj-mri

TMJ MRI analysis for clinical decision support — a module of the *Dental diagnostic and
treatment planning OS* (next to aligner-seg and dental-ct).

> **Research use only — not for clinical decision-making.** Every report carries:
> «Результат автоматичного аналізу. Висновок формує лікар.» The module does not make a
> diagnosis and does not recommend treatment; the clinician reads the MRI and decides.
> Personal, non-commercial use (`docs/assumptions.md`, item 11). Private repository: no licence
> is granted.

## Status: stage 1, part A (2026-11-01)

Stage 0 passed its gate on 2026-10-31 (`docs/gates/stage-0.md`). Stage 1 (data import) has
everything that does not need data; its gate waits for the first labelled cohort
(`docs/gates/stage-1.md`). Decisions of 2026-11-01 applied (ADR-0010). Done, with tests (242
passing on Python 3.11 with the locked versions and on 3.13):

- **Dataset import** (`tmjmri dataset import`, ADR-0009): one manifest per dataset (templates
  for DICOM + joint-level label table, 2D image exports + image labels, NIfTI + masks; IXI);
  only MR objects with patient geometry; NIfTI + technical JSON with scrubbed headers, native
  and mapped labels (unknown values stop the import), masks only exact, stable patient-level
  splits with external centres held out, face check per volume against the joints of the same
  study with defacing or exclusion (no exemption for public data; IXI only as TMJ crops, still
  blocked), refs salted with a secret kept in a key store apart from the data, a scan of every
  shareable file, a data card with the received archive, its date and checksum, the importer
  commit and the stage-1 gate criteria, `provenance.json` and `files.sha256` with a dataset
  hash that model cards record (reproducible re-import, tested), and a QA sheet; shareable and
  private outputs kept apart. Checked by two independent reviews (11 and 13 problems found and
  fixed, `docs/gates/stage-1.md`).
- **Reformatting** of 3D series onto (oblique) sagittal / coronal planes given the condyle axis
  (`ingest/reformat.py`).

- **Clinical definitions v2.1** (`docs/clinical-definitions.md`), approved by the clinician on
  2026-10-31 (ADR-0008) with the follow-ups decided on 2026-11-01 (ADR-0010), the amendments of
  2026-10-29 and literature checks of 2026-10-30 and 2026-10-31.
- **Rule engine**: `src/tmjmri/rules/tmj_rules.yaml` (rules 0.3.0) — 11 decision tables, 84
  rules, every rule sourced; load-time proof that every input combination is covered and no
  rule is shadowed; no pending [PARAM]; preliminary values marked `provisional`; the
  configuration's SHA-256 and the provisional parameters are written into every report.
- **12:00 reference** (ADR-0001): primary `condyle_centre_vertical` (circle fitted to the
  condylar contour, image S–I axis), secondary `eminence_slope_perpendicular` with the
  construction of Shaefer et al. 2012 for borderline angles; Drace & Enzmann and
  lateral-variant flags.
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

Not yet: image models (stage а), effusion/marrow (б), bone (в), CBCT TMJ (в′); report text,
overlays and viewer (stage R, ADR-0007); image-based quality checks (motion, metal, SNR,
cropped FOV); the instrument-data comparison (implemented, disabled until a JMA parser and a
real export exist); the protocol-audit tool for partner centres; an import of a real cohort
(none received). Plan: `docs/plan.md`; gate records and §14 self-checks: `docs/gates/`.

## Install

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements-lock.txt      # exact, hashed versions (generated for Python 3.11)
pip install -e . --no-deps
# or simply: pip install -e ".[dev]"
```

Optional binaries: `tesseract` (OCR audit), `dcm2niix` (`pip install dcm2niix`).

## Use

```bash
tmjmri inventory  <dicom_dir> --out inventory.json --private-map private_map.csv
tmjmri phi-audit  <dicom_dir> --out phi_report.json [--allow dates,institution,device] [--ocr]
tmjmri convert    <one_study_dir> --out nifti/ [--include-all]   # LOCAL use: no face check
tmjmri rules-check
tmjmri validate   findings|flags|clinical_input|series_inventory|data_card|model_card <file.json>
tmjmri examples   --out examples/
tmjmri dataset list                                   # packaged manifests
tmjmri dataset lint   <manifest.yaml>
tmjmri dataset import <manifest.yaml|id> <source_dir> --out <out_dir> [--ocr] [--no-convert]
                      --archive <received.zip> --received YYYY-MM-DD [--key-dir <keys>]
tmjmri dataset verify <out_dir>/<id>                  # files vs files.sha256; prints the dataset hash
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
output), 6 = invalid manifest, 7 = unexpected error (only its type is printed; `--debug` shows
the traceback on this machine).
`private_map.csv`, `<out_dir>/<id>.private/` (UIDs, paths, patient keys) and the key store
(secret salt of the refs) stay on the machine: never upload or commit them. Only
`<out_dir>/<id>/` may go to the cloud GPU; the output of `tmjmri convert` may not (it is not
face-checked).

## Tests

```bash
python -m pytest -q            # all; OCR and dcm2niix tests skip if the binaries are missing
python -m pytest -q -m "not ocr and not dcm2niix"
```

Test DICOM files are generated on the fly (`tests/synthetic_dicom.py`, synthetic only); real
vendor headers come from files shipped with pydicom and nibabel.

## Layout

```
src/tmjmri/
  rules/        tmj_rules.yaml, engine.py, criteria.py, aggregate.py, geometry.py
  schemas/      *.schema.json + validation helper
  ingest/       dicomio.py, tokens.py, classify.py, laterality.py, gates.py, inventory.py,
                convert.py (dcm2niix, sidecar and header scrubbing), reformat.py
  deid/         audit.py (PHI audit, OCR), face.py (face check, defacing)
  datasets/     manifest.py, sources.py, labels.py, splits.py, importer.py, card.py, qa.py,
                imageio.py, keys.py (key store), integrity.py (dataset hash), manifests/*.yaml
  assemble.py   measurements -> rules -> schema-valid findings and planner flags
  examples.py   synthetic example documents
  cli.py
docs/           assumptions, clinical definitions, data licences and requests, label mapping,
                literature check, risk analysis, plan, adr/, gates/ (gate records),
                inputs/ (verbatim prompt and answers)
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
  rule are tested on synthetic data only; IXI's file naming is unverified, and IXI stays
  blocked until a joint localization for the TMJ crops exists (the crop path is built then).
- A 2D dataset passes the stage-1 gate only after its QA sheet was checked (orientation and
  TMJ-region content, `orientation_2d.verified`); with a declared pixel size, 2D images wider
  than 200 mm are excluded as possible whole-head slices.
- OCR is a screen with false positives and negatives; reports never contain the recognised text.
  In `dataset import` a suspected item is excluded (texture can trigger it): the excluded items
  stay on the local machine with a review sheet (`.private/qa_ocr_excluded.png`).
- Splits are stable (patients added later never move) rather than exactly balanced; the balance
  per stratum is in the data card. One person under two record numbers is not detectable.
- Parameter values approved on 2026-10-31 are preliminary (`provisional`); four follow-up
  points (secondary 12:00 construction, a cut-off table row, one DOI, two of our rules the
  decisions did not address) are listed at the end of `docs/clinical-definitions.md`.
- Radiologist routing answers `unknown` until every routed item is assessed (loose bodies
  arrive with stage в); the reasons name what is missing.
