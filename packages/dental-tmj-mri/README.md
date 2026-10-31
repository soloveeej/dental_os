# dental-tmj-mri

TMJ MRI analysis for clinical decision support — a module of the *Dental diagnostic and
treatment planning OS* (next to aligner-seg and dental-ct).

> **Research use only — not for clinical decision-making.** Every report carries:
> «Результат автоматичного аналізу. Висновок формує лікар.» The module does not make a
> diagnosis and does not recommend treatment; the clinician reads the MRI and decides.
> Personal, non-commercial use (`docs/assumptions.md`, item 11). Private repository: no licence
> is granted.

## Status: stage 0 (2026-10-31)

Done, with tests (170 passing on Python 3.11 with the locked versions and on 3.13):

- **Clinical definitions v2** (`docs/clinical-definitions.md`), approved by the clinician on
  2026-10-31 (ADR-0008), with the amendments of 2026-10-29 and literature checks of 2026-10-30
  and 2026-10-31.
- **Rule engine**: `src/tmjmri/rules/tmj_rules.yaml` (rules 0.2.0) — 11 decision tables, 84
  rules, every rule sourced; load-time proof that every input combination is covered and no
  rule is shadowed; no pending [PARAM]; preliminary values marked `provisional`; the
  configuration's SHA-256 and the provisional parameters are written into every report.
- **12:00 reference** (ADR-0001): primary `condyle_centre_vertical` (circle fitted to the
  condylar contour, image S–I axis), secondary `eminence_slope_perpendicular` for borderline
  angles; Drace & Enzmann and lateral-variant flags.
- **JSON Schemas** (draft 2020-12): findings, planner flags, clinical input, series inventory;
  a synthetic end-to-end example (`examples/`).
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
cropped FOV); defacing; the instrument-data comparison (implemented, disabled until a JMA
parser and a real export exist); the protocol-audit tool for partner centres. Plan: `docs/plan.md`; gate status and the §14 self-check:
`docs/gates/stage-0.md`.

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
tmjmri convert    <one_study_dir> --out nifti/ [--include-all]   # skips localizers and large FOV
tmjmri rules-check
tmjmri validate   findings|flags|clinical_input|series_inventory <file.json>
tmjmri examples   --out examples/
```

Exit codes: `inventory` 2 = side conflict (report blocked); `phi-audit` 1 = leaks found.
`private_map.csv` contains UIDs and paths: keep it on the machine, never upload or commit it.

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
  ingest/       dicomio.py, tokens.py, classify.py, laterality.py, gates.py, inventory.py
  deid/         audit.py (PHI audit, OCR)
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
- Outputs use salted hash references (`st_…`, `se_…`); nothing identifying is printed.
- Before any cloud upload: `tmjmri phi-audit` with zero leaks; private tags removed; localizers
  and large-FOV series excluded or defaced (`docs/data-licenses.md`).

## Known limitations

- No image models yet: findings are produced from measurements, which are synthetic in tests.
- The stage-0 acceptance criterion ("100 % of series classified correctly on the datasets of
  question 1") cannot be tested until a dataset arrives.
- Quality gates use header data only; motion, metal artefacts, low SNR and a cropped field of
  view are not detected yet.
- Ingest heuristics were checked on synthetic studies for six vendors (written together with
  the vocabularies, so not an independent test) and on real Siemens and Philips headers only;
  they must be re-checked on each received dataset (list: ADR-0004, "Engineering heuristics").
- 3D isotropic series acquired in a plane other than (oblique) sagittal or coronal are not
  reformatted yet.
- Without descriptions, mouth state comes from acquisition order (low confidence, flagged).
- Red flags are not screened in v1 (decision 2026-10-31): every report says so and asks for a
  radiologist's reading of the whole study.
- Large-FOV series are flagged for face risk and not converted by default; there is no
  defacing yet.
- OCR is a screen with false positives and negatives; reports never contain the recognised text.
- Parameter values approved on 2026-10-31 are preliminary (`provisional`); four follow-up
  points (secondary 12:00 construction, a cut-off table row, one DOI, two of our rules the
  decisions did not address) are listed at the end of `docs/clinical-definitions.md`.
- Radiologist routing answers `unknown` until every routed item is assessed (loose bodies
  arrive with stage в); the reasons name what is missing.
