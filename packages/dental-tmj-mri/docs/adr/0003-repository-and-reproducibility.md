# ADR-0003: Repository layout, reproducibility, PHI hygiene

Status: accepted (answers of 2026-10-29, question 4).

## Decision

- Repository `dental-tmj-mri` (private GitHub, per the answers), conventions of aligner-seg and
  dental-ct: `src/` layout, package `tmjmri`, CLI `tmjmri`, `tests/` with pytest markers
  (`slow`, `ocr`, `dcm2niix`), `docs/` with assumptions, ADRs and licences.
- Python ≥ 3.11, as in the prompt's stack (tested on 3.11 and 3.13; changed from ≥ 3.10 on
  2026-10-30 because 3.10 was never tested). Direct dependencies pinned by range in
  `pyproject.toml`; exact versions with hashes in `requirements-lock.txt` (generated with
  `uv pip compile --generate-hashes`, Python 3.11).
- Stage 0 needs only numpy, pydicom ≥ 3, jsonschema, PyYAML (+ pillow and the tesseract binary
  for OCR, dcm2niix for conversion). Training dependencies (torch, MONAI, nnU-Net v2) are added
  at stage (а).
- Weights and datasets are never committed. Data are tracked by content hashes instead of DVC
  (decision 2026-11-01, ADR-0010): each imported dataset carries `files.sha256` and a dataset
  hash in its data card; model cards record those hashes, licences and the git SHA. DVC or
  git-lfs can be added when a shared remote exists.
- PHI hygiene: no identifiers in code, tests, logs, file names or commits. Outputs carry salted
  hash refs (`st_…`, `se_…`, `fi_…`); the mapping to UIDs and paths is an optional private CSV
  that stays on the machine. Test data are synthetic and labelled as such; real-header tests use
  only files shipped with pydicom and nibabel.

## Consequences

- The project-knowledge space keeps only a short state document and a pointer to the
  repository (knowledge was ~94 % full).
- Until the GitHub repository exists, the code travels as a zip archive that contains the
  `.git` directory (full history preserved).
