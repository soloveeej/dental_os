# Frozen test set

The frozen test set is the only data a release decision is based on (specification 11.1):
at least 30 patients for MVP and 60 for v1, split by patient, never used for training or for
tuning any threshold. The images are not stored in git; this directory holds their manifest,
`manifest.json`, which records the SHA-256 of every test image.

## Workflow

```
# once, when the set is frozen (and again only for a deliberate new version of the set)
photoanalysis eval manifest build --data-root /data/photo-analysis/frozen_test \
    --out evaluation/frozen_test/manifest.json --description "frozen test v1, 2026-11"

# any time; `eval run` does the same check itself before evaluating split=test
photoanalysis eval manifest verify --manifest evaluation/frozen_test/manifest.json \
    --data-root /data/photo-analysis/frozen_test [--check-extra]
```

By default `build` scans the data root for images (`*.jpg`, `*.jpeg`, `*.png`, `*.heic`,
`*.heif`, `*.tif`, `*.tiff`, `*.webp`, `*.dng`, case-insensitive; `--pattern` changes this)
stored as `<patient_id>/.../<image_id>.<ext>`. With `--index index.csv` (columns `path`
(required), `patient_id`, `image_id`) the file list and the ids are taken from the index.

An evaluation of `split: test` refuses to run (exit code 2) when a listed file is missing or
changed, when the manifest's fingerprint or counts do not match its file list, or when the
run config does not name the manifest and data root. `--allow-unverified-test` overrides this
for development; the report then says so at the top and `protocol.frozen_manifest` fails, so
such a run can never pass. The harness also checks that every test row of the input tables
refers to an image of the manifest (tables without `image_id`: a patient of the manifest).

Changing the test set means a new manifest, a new fingerprint and a new review of the commit;
the fingerprint is printed in every validation report.

## Manifest format

JSON, written with one file entry per line so that git diffs stay readable:

```json
{
  "format": "photoanalysis/frozen-test-manifest",
  "format_version": 1,
  "hash": "sha256",
  "created_utc": "2026-11-02T10:15:00Z",
  "description": "frozen test v1, 2026-11",
  "n_files": 2,
  "n_patients": 1,
  "fingerprint": "<sha256 of the canonical file list>",
  "files": [
    {"bytes": 2483021, "image_id": "IMG_0412", "path": "P0001/IMG_0412.jpg", "patient_id": "P0001", "sha256": "<64 hex>"},
    {"bytes": 2391877, "image_id": "IMG_0413", "path": "P0001/IMG_0413.jpg", "patient_id": "P0001", "sha256": "<64 hex>"}
  ]
}
```

| Field | Meaning |
|---|---|
| `format`, `format_version` | fixed: `photoanalysis/frozen-test-manifest`, `1` |
| `hash` | `sha256` |
| `created_utc`, `description` | informational |
| `n_files`, `n_patients` | counts; verified against `files` |
| `fingerprint` | SHA-256 over the lines `"<sha256>  <bytes>  <patient_id>  <image_id>  <path>\n"` of all files sorted by `path`; identifies one version of the frozen set and exposes hand edits of the list |
| `files[].path` | POSIX path relative to the data root (no `..`, not absolute), unique |
| `files[].patient_id`, `files[].image_id` | ids used in the input tables; `(patient_id, image_id)` is unique |
| `files[].bytes`, `files[].sha256` | size and SHA-256 of the file |

Verification problems: a missing file, a changed file (size or SHA-256), a path listed twice,
a malformed entry, a fingerprint or count mismatch, identical image content listed for
different patients, and with `--check-extra` image files under the data root that the
manifest does not list.

Synthetic parity mirrors are not files of the set: their rows reuse the `image_id` of the
original image with `mirrored=1`. Photos of the posed head-pose subset belong to the frozen
set like any other test image.
