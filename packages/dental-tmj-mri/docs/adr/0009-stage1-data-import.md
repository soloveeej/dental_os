# ADR-0009: Stage-1 data import — manifests, data cards, splits, face handling

Status: accepted for implementation (2026-10-31). Engineering decisions of stage 1; the
points marked **decision requested** go to the clinician at the stage-1 gate
(`docs/gates/stage-1.md`). No clinical definition is changed.

## Context

No customer data and no manual work (answers of 2026-10-29): every label comes from an
external cohort, in a format known only when it arrives. Answers, question 3: a dataset whose
terms forbid cloud processing is not used. Question 4: before any volume goes to the cloud,
private tags are removed, the face must not be in the field of view (deface if needed), and
only NIfTI + JSON technical tags are kept. Plan, stage 1: one importer per dataset with a data
card, licence record, patient-level splits and mapped labels; defacing; reformatting of 3D
series; DVC tracking.

## Decisions

1. **One manifest per dataset** (YAML, `dataset_manifest.schema.json`, packaged under
   `src/tmjmri/datasets/manifests/`): licence, layout (globs, path regex, metadata table,
   masks), where each attribute comes from, label map, splits, face policy. Three templates
   cover the forms the requested cohorts are likely to take: DICOM + a joint-level label table;
   2D image exports + image labels; NIfTI volumes + masks. A new cohort = a copied template + one
   `tmjmri dataset import`. "One importer per dataset" of the plan is met by one manifest per
   dataset over three shared adapters.
2. **Declared vs detected.** Each item keeps what the dataset declares and what the ingest
   detects; every disagreement is listed in the data card. The stage-1 criterion "100 % of
   series classified" = every kept item has sequence, plane and side (and mouth state for a
   sagittal item) and no disagreement.
3. **Labels** (label-mapping.md rules): the native value is kept; targets and their values are
   limited to the rule domains; an unmapped native value or mask value stops the import (exit
   4, nothing left behind). Joint reduction is derived only from exactly one labelled closed and
   one labelled open image of a joint; `opening_adequacy` stays `not_assessable` for external
   labels. Mask values are recoded to fixed structure codes (`labels.MASK_VALUES`).
4. **Splits by patient, stable over time**: a patient's split depends only on
   SHA-256(seed | patient key) mapped to [0, 1) and cut at the cumulative ratios, so patients
   added later never move an existing patient (e.g. from test to train). Balance per stratum
   is expected, not forced, and is reported per stratum in the data card. Patients of listed
   centres (named by their mapped value) form `external_test`. A study without PatientID is
   its own patient and blocks the gate (`patient_grouping_uncertain`). Default ratios
   0.7 / 0.15 / 0.15 are ours; an external centre, where a cohort has one, is the better test.
5. **Face.** Per volume, with the joint centres of ITS OWN study (or subject and session for
   file sources; same-side centres more than 20 mm apart = no reference) as reference. Kept:
   a volume reaching no more than 35 mm anterior to the joints; with both joints known, a slab
   (≤ 60 mm along its slice axis) that does not cross the midline; with one joint known, a
   sagittal slab lying over that joint. Everything else that reaches forward is defaced by
   zeroing every voxel anterior to the cut plane (condyle, fossa and eminence kept). Without a
   joint reference the face cannot be placed and the volume is excluded. A single 2D image is
   not a face risk. Public whole-head data: per-manifest `face_policy`; `undecided` blocks the
   import.
6. **Clean headers.** Every output NIfTI is rewritten with blank text fields and no
   extensions. Check of 2026-10-31: dcm2niix (v1.0.20261029) writes `Time=<AcquisitionTime>`
   into the NIfTI `descrip` field even with `-ba y`; the stage-0 `tmjmri convert` now scrubs
   it too.
7. **Outputs.** `<out>/<id>/` is shareable (NIfTI + technical JSON, masks, items, labels,
   splits, data card, inventory, QA sheet); `<out>/<id>.private/` holds a random secret salt
   for the refs (reuse it with `--salt-file` to keep refs across imports), the map from refs to
   source paths and patient keys, the per-file checksums and the review sheet of OCR-excluded
   items, and stays where the import ran. The import writes to a partial folder and renames it
   at the end; after an unmapped value only a local error note is left.
7a. **What counts as a PHI leak**: the shareable output is scanned after writing — NIfTI header
   text, sidecar keys outside the allowlist, and any source string (patient keys, file and
   folder names, metadata-table cells outside the manifest vocabulary) in any shareable file or
   file name. Only these output findings count as leaks for the gate. The DICOM audit of the
   source is reported separately (the data owner's de-identification; findings ask to inform
   the owner). Source text reaches the output only through manifest maps; numbers are parsed.
   The terminal never shows source values or paths (unexpected errors: type only, exit 7).
7b. **What is imported**: only MR and Enhanced MR objects with patient geometry (photographs,
   screen captures and reports are excluded), NIfTI only with an sform or qform, masks only with
   integer values on the image grid (axis flips and permutations are reoriented exactly;
   anything else excludes the item, labels are never resampled). With `--ocr` the written
   pixels are screened and a suspected item is excluded; a 2D dataset passes the gate only after
   this screen.
8. **Content hashes instead of DVC** — **decision requested** (deviation from the plan). The
   data card records the dataset content hash (SHA-256 over per-file hashes) and the manifest
   hash; model cards will cite them. Reason: one user and no shared remote, and data-use
   agreements may require deleting the data after training, which conflicts with keeping
   copies in a DVC remote. DVC can be added when a remote exists.
9. **Reformatting** of 3D isotropic series (`ingest/reformat.py`): trilinear resampling onto
   planes in patient coordinates; oblique-sagittal / oblique-coronal need the condyle's long
   axis, which stage (а) measures — no population angle is assumed; true sagittal / coronal now.
10. **QA sheet** per import: sample images with orientation letters computed from the affine
    and the mapped labels. The assistant checks it, so a 2D orientation or a label mapping can
    be confirmed without the clinician's manual work.
11. **Where the import runs**: wherever the raw data are first received (the cloud GPU pod for
    downloads, otherwise a local machine); if a data-use agreement requires it, the raw files
    are deleted after import; training reads only the shareable folder.

## Engineering heuristics (not clinical norms; re-checked on the first dataset)

| Value | Where | Basis |
|---|---|---|
| Cut plane 35 mm anterior to the joint centres | `deid/face.py` `FACE_CUT_MM` | ours: keeps the condyle, fossa and eminence with margin; checked on the QA sheet of the first dataset |
| Slab ≤ 60 mm along the slice axis | `deid/face.py` `SLAB_MAX_MM` | ours: a TMJ slab of 12–16 slices × 3–3.5 mm is 36–56 mm |
| Large FOV > 200 mm | `ingest/gates.py` `LARGE_FOV_MM` | stage 0 (ADR-0004) |
| Same-side joint centres of one study within 20 mm | `deid/face.py` `JOINT_SPREAD_MAX_MM` | ours: one joint, one visit |
| A slab lies over a joint within half its thickness + 5 mm | `deid/face.py` `OVER_JOINT_MARGIN_MM` | ours |
| Source strings searched in the output: ≥ 4 characters, numbers ≥ 6 digits | `datasets/importer.py` | ours: shorter strings occur by chance in hashes and measurements |
| Split ratios 0.7 / 0.15 / 0.15 | templates | ours |
| 12 images per QA sheet | `datasets/qa.py` | ours |

## Decisions requested

1. **IXI face policy.** IXI volumes are public whole-head scans with faces and no TMJ series to
   place a cut plane; they would be downloaded straight to the pod. Options: (a) exempt public
   data from the face rule; (b) use IXI only after stage (а) can crop to the TMJ region; (c) not
   use IXI. Until decided the import refuses it.
2. **DVC** replaced by content hashes (decision 8).

## Independent review (2026-11-01)

A reviewer who had not written the code checked it against the privacy and correctness
requirements and found 11 problems plus minor ones; the three blocking ones were face volumes
kept when only one or no joint was known, patient refs recomputable from the public manifest
seed, and non-MR DICOM objects (photographs, screen captures) being exported. All were fixed
before the first commit of stage 1 (decisions 4, 5, 7, 7a, 7b above; `tmjmri convert` now
scrubs files also when a later series fails) and each has a regression test in
`tests/test_datasets_review.py`.

## Consequences

- Stage 1 can finish only when a labelled cohort arrives; then one session (or less) per cohort.
- Enhanced MR objects with per-frame echo times or orientations are split only if a cohort
  needs it (not built yet).
- Ratios, seeds and the face rule are in the manifest and the data card, so every split and every
  defacing can be reproduced and audited.
