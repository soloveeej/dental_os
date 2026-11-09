# ADR-0009: Stage-1 data import — manifests, data cards, splits, face handling

Status: accepted for implementation (2026-10-31); the two points that went to the clinician
(IXI face policy, content hashes instead of DVC) decided on 2026-11-01 (ADR-0010). Engineering
decisions of stage 1. No clinical definition is changed.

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
   a volume reaching no more than 35 mm anterior to the most anterior joint; with both joints
   known, a slab (≤ 60 mm along its slice axis) that does not cross the midline; with one
   joint known, a sagittal slab lying over that joint. Everything else that reaches forward is
   defaced by zeroing every voxel anterior to the cut plane, 35 mm in front of the most
   anterior joint (condyle, fossa and eminence kept); its mask is cut at the same plane (set
   to `ignore`), so no label outlines the face. **Invariant** (decision 2026-11-05, item 2;
   assumption 26): no cut crosses a joint box — `deface` refuses a plane that would enter the
   box of any joint (or any further box it is given) and the volume is excluded instead
   (`face_cut_would_cross_joint_box`); with boxes centred on the joints the margin is
   35 − 25 = 10 mm (ADR-0012, "Geometry of the cut"). Without a joint reference the face
   cannot be placed and the volume is excluded. A single 2D image is not defaced: with a
   declared pixel size on a raster of the declared image matrix (decision 2026-11-08, item 1;
   ADR-0014 — otherwise a downscaled export would halve the width), an image wider than
   200 mm (oblique-sagittal) or 240 mm (coronal, axial) is excluded; an unpublished image whose
   raster is not the declared matrix is excluded; a declared pixel > 0.7 mm excludes it; the checks are automatic and the QA
   sheet never blocks (decision 2026-11-03, item 4; ADR-0011; until then a 2D dataset waited
   for a checked QA sheet). Without a pixel size a 2D image is kept unmeasured only when the
   dataset is published (decision 2026-11-05, item 3); an unpublished 2D dataset without a
   pixel size and image matrix is not imported at all — no anatomical scale (decisions
   2026-11-06 and 2026-11-08, item 1; ADR-0013, ADR-0014). No dataset is exempt, public ones included (decision 2026-11-01).
   Whole-head data without TMJ series (IXI) take `face_policy: crop_to_joints`: imported only
   as crops of the joint boxes from a joint localization with automatic QA (`localize/`,
   ADR-0011, item 6; `--joint-template`); while the QA thresholds are pending the import is
   blocked. `undecided` blocks the import.
6. **Clean headers.** Every output NIfTI is rewritten with blank text fields and no
   extensions. Check of 2026-10-31: dcm2niix (v1.0.20261029) writes `Time=<AcquisitionTime>`
   into the NIfTI `descrip` field even with `-ba y`; the stage-0 `tmjmri convert` now scrubs
   it too.
7. **Outputs.** `<out>/<id>/` is shareable (NIfTI + technical JSON, masks, items, labels,
   splits, inventory, QA sheet, `provenance.json`, `files.sha256`, data card);
   `<out>/<id>.private/` (owner-only: folder 0700, files 0600) holds the map from refs to
   source paths and patient keys, the per-file checksums of the source, the names of the
   received files and the review sheet of OCR-excluded items, and stays where the import ran. The secret salt of the
   refs is in the key store, apart from both (decision 8). The import writes to a partial
   folder and renames it at the end; after an unmapped value only a local error note is left.
7a. **What counts as a PHI leak**: the shareable output is scanned after writing — NIfTI header
   text, sidecar keys outside the allowlist, and any source string (patient keys, file and
   folder names, metadata-table cells outside the manifest vocabulary) in any shareable file or
   file name. Only these output findings count as leaks for the gate. The DICOM audit of the
   source is reported separately (the data owner's de-identification; findings ask to inform
   the owner). Source text reaches the output only through manifest maps; numbers are parsed.
   The terminal never shows source values or paths (unexpected errors: type only, exit 7).
7b. **What is imported**: only MR and Enhanced MR objects with patient geometry (photographs,
   screen captures and reports are excluded) and with PixelSpacing (a missing one is unknown,
   never 1.0: the series is excluded rather than given an invented size; decision 2026-11-06,
   item 1), NIfTI only with an sform or qform, masks only with integer values on the image
   grid (axis flips and permutations are reoriented exactly; anything else excludes the item,
   labels are never resampled). An image whose pixel size is unknown (a NIfTI source with no
   spatial unit) and every 2D export (its declared size serves only the width check) are
   written with the unit "unknown" and never measured in mm. **Millimetre outputs** (H5;
   ADR-0013, ADR-0014): only from a DICOM series that is an original MR image whose
   pixel-geometry tags agree (UIDs exactly; orientation 0.5°, pixel size 1 %, slice step 5 %;
   `mm_scale` of the inventory), or from a NIfTI whose dcm2niix JSON or DICOM tags
   (`source.dicom_tags`) show an original MR image and match the file within the same
   tolerances, with no undocumented sign of cropping or resampling after the conversion
   (ReconMatrixPE along the phase-encoding axis or PixelSpacing with Rows/Columns, pixdim
   against the affine, qform against sform; ADR-0015); 2D exports and NIfTI sources without
   tags give `mm_unavailable`. Angles on 2D exports assume square pixels
   (`aspect_assumed_square`, band 7°): an image of known size is written on the 0.4 mm model
   grid (the image linearly, its mask to the nearest pixel; still in pixel units), a published
   image of unknown size with sizes per axis is made square by their ratio, and one whose raster
   is not proportional to its declared matrix gets no angle (ADR-0016); their datasets are not
   eligible for any acceptance criterion (data card `acceptance`); sizes per axis without the
   matrix give no angle, and any declared size above 0.7 mm excludes the images on any raster
   (ADR-0017). A NIfTI source whose qform and sform have opposite handedness, or point an axis
   in different directions, is not processed unless a technical proof names one transform —
   the DICOM orientation and position tags of that series, or one DICOM slice of it with its
   pixels (`source.dicom_slice`), audited for PHI with the source and never written out — and
   then that transform is used, the qform included (H3, ADR-0016, ADR-0017, ADR-0018); a slice
   given for a series whose header raises no stop proves it too, or stops it when it fits
   neither transform (ADR-0019); a side is taken from
   coordinates only in a confirmed scanner space, so the crops of a whole head without one carry
   no side (ADR-0017). With `--ocr` the written
   pixels are screened and a suspected item is excluded; a 2D dataset passes the gate only after
   this screen.
8. **Content hashes instead of DVC** — accepted on 2026-11-01 with four conditions
   (ADR-0010, item 2). Reason: one user and no shared remote, and data-use agreements may
   require deleting the data after training, which conflicts with keeping copies in a DVC
   remote. DVC can be added when a remote exists.
   - The data card records the source: what it was received as (`--archive`: zip/tar archives
     or plain files; label, kind, size, SHA-256 — file names are free text and stay in
     `.private/received_files.csv`; a manifest-declared name is shown when the checksum
     matches one the manifest declares), the date received (`--received`), the content hash
     of the unpacked files and how many of them were found among the received archive members
     or files; and the importer commit with its state and a hash of the package source
     (`git_sha`, `git_dirty`, `package_sha256`). Gate reasons: `source_archive_not_recorded`,
     `source_not_from_received_files`, `received_file_not_declared_by_manifest`,
     `importer_commit_unknown` (no commit, or the package is not a tracked part of the
     checkout, e.g. an installed copy), `importer_uncommitted_changes` (any change or untracked
     file under the package, whatever the local git settings).
   - Data files carry no time; `provenance.json` holds what defines the import (dataset and
     manifest hash, licence, received files, date, coverage, importer, options, gate);
     `files.sha256` lists content hashes (`.gz` decompressed, `.png` as decoded pixels, so
     another zlib build gives the same list) of every shareable file except the data card and
     the QA sheets, provenance included; its SHA-256 is the dataset hash. Tool versions are in
     the data card (they explain a difference, they do not define the data). A re-import of
     the same source with the same key store, manifest and commit gives the same
     `files.sha256` and split (tested for 2D, NIfTI and DICOM sources on different days).
   - The salt of the refs lives in a key store (`datasets/keys.py`: `--key-dir`,
     `$TMJMRI_KEY_DIR`, default `~/.local/share/tmjmri/keys`; one file per dataset). Refused:
     a key folder inside the source, the output or the code repository, or one holding the
     data (compared by path and by device and inode); a key folder or salt file others can
     read or write; a salt file that is a link. `*.salt` is git-ignored.
   - Every model card lists the datasets it used by dataset hash, manifest hash and splits
     (`model_card.schema.json`). `integrity.dataset_reference` verifies the folder first —
     every file against `files.sha256`, no links, the data card against `provenance.json` —
     and refuses a dataset whose gate is not met unless the model explicitly accepts the open
     reason (only `no_tmj_labels`, e.g. for pre-training; recorded in the card).
     `integrity.verify_model_card` checks a model card against the dataset folders;
     `tmjmri dataset verify` checks a folder.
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
| Cut plane 35 mm anterior to the most anterior joint centre (the reference: mean centre of that side's sagittal series of the study) | `deid/face.py` `FACE_CUT_MM` | ours: keeps the condyle, fossa and eminence with margin; 10 mm in front of the anterior face of a 50 mm box centred on the reference; never crosses a box (invariant, assumption 26); checked on the QA sheet of the first dataset |
| Slab ≤ 60 mm along the slice axis (kept as acquired; not a box size) | `deid/face.py` `SLAB_MAX_MM` | ours: a TMJ slab of 12–16 slices × 3–3.5 mm is 36–56 mm |
| Large FOV > 200 mm | `ingest/gates.py` `LARGE_FOV_MM` | stage 0 (ADR-0004) |
| Same-side joint centres of one study within 20 mm | `deid/face.py` `JOINT_SPREAD_MAX_MM` | ours: one joint, one visit |
| A slab lies over a joint within half its thickness + 5 mm | `deid/face.py` `OVER_JOINT_MARGIN_MM` | ours |
| Source strings searched in the output: ≥ 4 characters, numbers ≥ 6 digits | `datasets/importer.py` | ours: shorter strings occur by chance in hashes and measurements |
| Split ratios 0.7 / 0.15 / 0.15 | templates | ours |
| 12 images per QA sheet | `datasets/qa.py` | ours |

## Decided on 2026-11-01 (ADR-0010)

1. **IXI face policy**: option (b) — IXI only as TMJ crops from a joint localization confirmed
   on the QA sheet (any method, not necessarily the stage-(а) model); no exemption for public
   data; blocked until then (decision 5).
2. **DVC replaced by content hashes**, with four conditions (decision 8).

## Independent review (2026-11-01)

A reviewer who had not written the code checked it against the privacy and correctness
requirements and found 11 problems plus minor ones; the three blocking ones were face volumes
kept when only one or no joint was known, patient refs recomputable from the public manifest
seed, and non-MR DICOM objects (photographs, screen captures) being exported. All were fixed
before the first commit of stage 1 (decisions 4, 5, 7, 7a, 7b above; `tmjmri convert` now
scrubs files also when a later series fails) and each has a regression test in
`tests/test_datasets_review.py`.

A second independent review (2026-11-01) checked the changes for the decisions of that day
(ADR-0010). It confirmed the Shaefer construction against an independent 2D implementation
(3,881 random oblique cases) and found 13 problems, the most serious: the received archive's
file name (free text) reached the shareable data card; the data card was not covered by the
dataset hash, so a forged card passed verification; an installed copy of the package or a git
setting hiding untracked files could be reported as a clean commit; any file was accepted as
"the archive"; masks were not cut where their image was defaced. All are fixed (decisions 5, 7
and 8 above) with tests in `tests/test_datasets_provenance.py` and `tests/test_clock_geometry.py`.

## Consequences

- Stage 1 can finish only when a labelled cohort arrives; then one session (or less) per cohort.
- Enhanced MR objects with per-frame echo times or orientations are split only if a cohort
  needs it (not built yet).
- Ratios, seeds and the face rule are in the manifest and the data card, so every split and every
  defacing can be reproduced and audited.
