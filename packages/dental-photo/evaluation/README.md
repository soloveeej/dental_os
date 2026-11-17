# Evaluation harness

Metrics, acceptance gates and the validation report of the photo-analysis module
(specification sections 11.1 "protocol" and 11.2 "gates"). Code: `src/photoanalysis/evaluation/`;
gate definitions: [`gates.yaml`](gates.yaml); frozen test manifest:
[`frozen_test/`](frozen_test/README.md).

```
photoanalysis eval run --config run.yaml --out DIR [--allow-unverified-test] [--n-boot N] [--seed S]
photoanalysis eval tune --config run.yaml --out thresholds.yaml [--min-precision 0.95]
photoanalysis eval manifest build --data-root DIR --out evaluation/frozen_test/manifest.json [--index index.csv]
photoanalysis eval manifest verify --manifest evaluation/frozen_test/manifest.json --data-root DIR [--check-extra]
```

Exit codes: `0` every gate passed (or the manifest verified), `1` a gate failed or could not be
evaluated (or the manifest has problems), `2` invalid input / configuration, or a frozen test
set that does not verify (the run is aborted before anything is evaluated).

The model outputs are not computed here. The harness reads CSV tables of model answers next to
the reference (doctor) answers, written by the inference pipeline or by an annotation export.

## Protocol (11.1)

* **Splits are by patient.** A patient appears in one split only (`val` or `test`), across all
  tables; a violation is an input error.
* **Confidence intervals.** Percentile bootstrap that resamples **patients**: every row of a
  drawn patient (all images, landmarks, parameters) enters the replicate together.
  2000 replicates, 95 % interval, `seed` from the run config (deterministic); `n_boot` can be
  lowered for development (`--n-boot`). Exceptions, as the specification requires: ICC gates
  use the F-based CI of McGraw & Wong (1996) (the patient-bootstrap CI is in the details), and
  the costly-error rule uses the Clopper-Pearson interval. Latency rows have no patient and
  are resampled row by row.
* **Frozen test set.** At least 30 patients (MVP), 60 (v1). Its SHA-256 manifest lives in git.
  A `split: test` run verifies the manifest before evaluating; if a file is missing or changed
  the run stops (exit 2). `--allow-unverified-test` (development only) evaluates anyway; the
  report then carries a banner and `protocol.frozen_manifest` fails, so the verdict cannot be
  PASS. Every test row must refer to an image (or, for tables without `image_id`, a patient)
  of the manifest.
* **No tuning on the test set.** Every tuning function raises `TestSplitTuningError` for
  `split="test"`. Abstention ("undetermined") thresholds are tuned on the validation split
  (>= 20 patients): the threshold with maximum coverage whose precision on accepted answers is
  >= 95 %. `photoanalysis eval tune` writes them to a YAML file for the next run and for
  deployment.
* **Parity mirroring.** Every parity image gets a synthetic mirrored copy: `mirrored=1`, the same
  `image_id` as its original and the opposite label. The copies are a test of **equivariance**, not
  extra decisions (audit 17.11.2026, P1-01): the decision on every copy must be the mirror of the
  decision on its original (`mirror_equivariance`, 100 %), and copies never enter the count of the
  costly-error rule.
* **Costly-error rule per case.** The Clopper-Pearson rule counts **cases** (patients): a case with
  any wrong accepted decision is one error, however many of its images are wrong, because parity is
  decided for the whole case and its errors come together. Without a single error the bound
  `cp_factor x error threshold` needs 60 cases for view, 122 for parity (each subset: with and
  without STL) and 245 for rotation in the MVP; the report states this number
  (`cases_needed_without_error`). With 15 patients the bound is 21.8 %, with 30 it is 11.6 %: the
  frozen test of 30 patients cannot pass these gates, and the specification (11.1-11.2) has to say
  what it accepts instead - a decision for the doctor. The parity gates also check the protocol
  minimum of patients on their own subset (`min_cases`).
* **Inter-/intra-expert subsets.** >= 30 % of test items, from at least 10 patients, are
  annotated independently by two doctors (checked by `protocol.inter_expert_subset`);
  10 % are annotated again by the same doctor >= 2 weeks later (rater id with a session
  suffix, `doctor_a@2`). Inter-expert agreement (landmark distance, kappa, ICC / limits of
  agreement between doctors) is the ceiling of the relative thresholds; intra-expert agreement
  is available from `photoanalysis.evaluation.stats` (`kind="intra"`).

## Run configuration

YAML; relative paths are resolved against the directory of the config file. Unknown keys
are errors.

| Key | Default | Meaning |
|---|---|---|
| `stage` | `mvp` | `mvp`, `v1` or `v2`: which gates and thresholds apply |
| `split` | `test` | split to evaluate: `test` (frozen, release decision) or `val` (development) |
| `tables` | - | mapping table name -> CSV path; only listed tables are loaded; gates whose table is missing are "not evaluated" |
| `gates` | `evaluation/gates.yaml` | gates file |
| `subgroup_columns` | `[]` | extra columns allowed in any table and used by the subgroup rule, e.g. `[camera, age_group, angle_class, appliances]` |
| `ordinal_levels` | `{}` | ordered levels of ordinal categorical keys, e.g. `smile.lip_line: [low, average, high]`; these keys use linear-weighted kappa and their values are validated; other keys are nominal (unweighted kappa) |
| `inter_expert` | `compute` | `compute` (from the rater columns of the evaluated split) or a mapping with any of `face_landmarks_mre_px`, `profile_landmarks_mre_px` (512-px crop px), `categorical_kappa`, `continuous_loa_abs` (a number, a mapping key -> number with optional `default`, or `compute`) |
| `model_rater` | `model` | rater id of the model in `continuous` / `categorical` |
| `reference_raters` | sorted doctor ids | priority of doctors used as the reference when an item has several (`[doctor_a, doctor_b]`) |
| `n_boot` | `2000` | bootstrap replicates |
| `seed` | `0` | bootstrap seed |
| `alpha` | `0.05` | 1 - confidence level of every interval |
| `frozen_test.manifest`, `frozen_test.data_root` | - | manifest JSON and the directory with the frozen test images; required for `split: test` |
| `abstention_thresholds` | tune on `val` | path of a `tune` output file, or a mapping key -> threshold; when absent the thresholds are tuned on the `val` rows of `decisions` |
| `output_dir` | - | report directory (`--out` overrides) |
| `run_id`, `description` | - | recorded in the report |

`allow_unverified_test` cannot be set in the file; it is the `--allow-unverified-test` flag.

```yaml
run_id: 2026-11-rc1
stage: mvp
split: test
gates: ../gates.yaml
tables:
  classification: tables/classification.csv
  landmarks: tables/landmarks.csv
  continuous: tables/continuous.csv
  categorical: tables/categorical.csv
  segmentation: tables/segmentation.csv
  detection: tables/detection.csv
  scale: tables/scale.csv
  decisions: tables/decisions.csv
  probabilities: tables/probabilities.csv
  latency: tables/latency.csv
subgroup_columns: [camera, age_group, angle_class, appliances]
ordinal_levels:
  smile.lip_line: [low, average, high]
inter_expert: compute
reference_raters: [doctor_a, doctor_b]
n_boot: 2000
seed: 20261030
frozen_test:
  manifest: ../frozen_test/manifest.json
  data_root: /data/photo-analysis/frozen_test
output_dir: ../reports/2026-11-rc1
```

## Input tables

General rules (all tables):

* CSV, UTF-8 (a byte-order mark is tolerated), comma separated, one header row. Surrounding
  whitespace of a cell is ignored. Blank lines are skipped.
* A **required** column must be in the header and its cells must not be empty (unless the
  table says "empty allowed"). An **optional** column may be left out of the header; an empty
  cell means "not available". Any other column is an error unless it is declared in
  `subgroup_columns` (free text, empty = not in any subgroup).
* Types: `id` = `[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}`; `key` = parameter key
  (`smile.midline.upper_to_facial_offset`); `rater` = `model`, `doctor_a`, ... with an optional
  session suffix `@2`; `name` = landmark name `[a-z][a-z0-9_]*`; `token` = class name
  `[a-z][a-z0-9_]*`; `float` = finite number; `int` = non-negative integer; `flag` = `0` or `1`;
  `fdi` = ISO 3950 tooth code; `enum` = one of the listed values.
* `split` is `val` or `test` in every table except `latency`.
* `undetermined` is the abstention token of model answers. It never appears in ground truth.
* Images are identified by `(patient_id, image_id)`, cases by `(patient_id, case_id)`.
* A row that breaks a rule is reported with file, line and column; all problems of all
  tables are listed at once.

### classification.csv

One row per image and task. Unique: `patient_id, image_id, task, mirrored`.

| Column | Type | Required | Description |
|---|---|---|---|
| `patient_id` | id | yes | patient |
| `image_id` | id | yes | image (mirror copies keep the id of their original) |
| `task` | enum / pattern | yes | `view`, `rotation`, `visible_side`, `parity`, `qc_unusable`, `qc_issue:<CODE>`, `tissue_flag:<CODE>`, `category:<parameter_key>` |
| `y_true` | label | yes | reference answer, vocabulary below |
| `y_pred` | label | yes | model answer, vocabulary below or `undetermined` |
| `p_pred` | float in [0, 1] | no | probability of `y_pred` (used for ECE only when `probabilities.csv` is absent) |
| `split` | enum | yes | `val`, `test` |
| `mirrored` | flag | no (yes for parity) | 1 = synthetic mirror copy |
| `has_stl` | flag | no (yes for parity) | 1 = an STL scan of the case was available |

Label vocabularies: `view` - the 14 classes `eo_frontal_rest`, `eo_frontal_lips_apart`,
`eo_frontal_smile`, `eo_smile_closeup`, `eo_oblique_smile`, `eo_profile_rest`,
`eo_profile_smile`, `io_frontal_occlusion`, `io_frontal_open`, `io_buccal`, `io_occlusal`,
`io_overjet`, `other_dental`, `non_dental` (a predicted `unknown`, the schema's abstention
view, is read as `undetermined`); `rotation` - `0`, `90`, `180`, `270`; `visible_side` -
`right`, `left`, `none`; `parity` - `direct`, `mirrored`; `qc_unusable`, `qc_issue:*`,
`tissue_flag:*` - `0`, `1` (1 = unusable / problem present / flag present);
`category:<key>` - free labels (the levels when the key is in `ordinal_levels`). A mirrored
parity row must carry the opposite label of its original.

### landmarks.csv

One row per landmark annotation. Unique: `patient_id, image_id, name, rater_true`.

| Column | Type | Required | Description |
|---|---|---|---|
| `patient_id` | id | yes | patient |
| `image_id` | id | yes | image |
| `name` | name | yes | landmark, e.g. `pu_r`, `sn`, `pog_s`, `ie_11`, `gz_21`, `cp_11_21` |
| `x_true` | float | yes | reference position, image px |
| `y_true` | float | yes | |
| `x_pred` | float | yes, empty allowed | model position, image px; empty = the model did not place the point |
| `y_pred` | float | yes, empty allowed | must be empty together with `x_pred` |
| `crop_scale` | float > 0 | yes | factor from image px to the 512-px crop |
| `norm_px` | float > 0 | yes | normalisation distance in image px: interpupillary distance (face), sn-pog_s (profile) |
| `mm_per_px` | float > 0 | no | only where an in-frame reference or a calibration exists |
| `rater_true` | rater | no | annotator of the reference position; several rows with different raters = independent annotations |
| `landmark_set` | enum | no | `face`, `profile`, `dental`, `contact`; when empty: `ie_*`, `um_*`, `lm_*`, `gz_*` -> dental, `cp_*` -> contact, otherwise face (profile points must be marked) |
| `split` | enum | yes | `val`, `test` |

All annotations of one point share one model prediction. The model is compared with the
reference annotation (the first doctor of `reference_raters`, session 1); the other
annotations feed the inter-expert ceiling.

### continuous.csv

One row per measured value. Unique: `patient_id, case_id, image_id, key, rater, pose_person, yaw_deg, pitch_deg`.

| Column | Type | Required | Description |
|---|---|---|---|
| `patient_id` | id | yes | patient (posed subset: the person) |
| `case_id` | id | yes | case |
| `image_id` | id | no | image the value was measured on; model and doctor values pair on `(patient_id, case_id, image_id, key)` |
| `key` | key | yes | parameter key |
| `unit` | enum | yes | `px`, `mm`, `deg`, `ratio`; a key may come in mm (calibrated case) and as a ratio (uncalibrated case) |
| `rater` | rater | yes | `model`, `doctor_a`, `doctor_b`, `doctor_a@2`, ... |
| `value` | float | yes | |
| `ci_lo` | float | no | predicted 95 % interval of the model value (both or neither; `ci_lo <= ci_hi`) |
| `ci_hi` | float | no | |
| `pose_person` | id | no | posed-subset person (head-pose test); given together with `yaw_deg`, `pitch_deg` |
| `yaw_deg` | float | no | head yaw of the posed photo |
| `pitch_deg` | float | no | head pitch of the posed photo |
| `split` | enum | yes | `val`, `test` |

Rows with `pose_person` are used only by the head-pose gates; all other rows by the ICC and
Bland-Altman gates (difference = model - reference). A model value and a reference value
pair when they share `patient_id, case_id, image_id, key` and the unit; pairs in different
units are counted in the notes and never compared.

### categorical.csv

One row per categorical answer. Unique: `patient_id, case_id, key, rater`.

| Column | Type | Required | Description |
|---|---|---|---|
| `patient_id` | id | yes | patient |
| `case_id` | id | yes | case |
| `key` | key | yes | parameter key, e.g. `smile.arc`, `smile.lip_line`, `occlusion.crossbite.posterior` |
| `rater` | rater | yes | `model`, `doctor_a`, ... |
| `value` | label | yes | level (validated for keys in `ordinal_levels`); `undetermined` allowed |
| `split` | enum | yes | `val`, `test` |

When `categorical.csv` has no row for a key, `category:<key>` rows of `classification.csv`
(`y_pred` vs `y_true`) are used instead.

### segmentation.csv

Pixel counts per image and class. Unique: `patient_id, image_id, cls`.

| Column | Type | Required | Description |
|---|---|---|---|
| `patient_id` | id | yes | patient |
| `image_id` | id | yes | image |
| `view_type` | enum | yes | schema `ViewType` (selects frontal / occlusal / buccal views for tooth Dice) |
| `cls` | token | yes | `teeth_region`, `lip_upper`, `lip_lower`, `gingiva`, `tooth` (or `tooth_<fdi>`), ... |
| `tp` | int | yes | true-positive pixels |
| `fp` | int | yes | false-positive pixels |
| `fn` | int | yes | false-negative pixels |
| `split` | enum | yes | `val`, `test` |

Dice = 2TP / (2TP + FP + FN), IoU = TP / (TP + FP + FN). A row with TP + FP + FN = 0 (class
absent in both) is left out.

### detection.csv

Presence of an object class per image. Unique: `patient_id, image_id, cls`.

| Column | Type | Required | Description |
|---|---|---|---|
| `patient_id` | id | yes | patient |
| `image_id` | id | yes | image |
| `cls` | token | yes | `tongue`, `finger`, `retractor`, `mirror_edge`, ... |
| `present_true` | flag | yes | reference |
| `present_pred` | flag | yes | model |
| `split` | enum | yes | `val`, `test` |

### fdi.csv

Tooth numbering per matched tooth segment (v1). Unique: `patient_id, image_id, segment_id`.

| Column | Type | Required | Description |
|---|---|---|---|
| `patient_id` | id | yes | patient |
| `image_id` | id | yes | image |
| `segment_id` | id | yes | tooth segment |
| `fdi_true` | fdi | yes | reference FDI code |
| `fdi_pred` | fdi or `undetermined` | yes | model FDI code (undetermined = error) |
| `has_stl` | flag | yes | 1 = numbering had the STL scan |
| `split` | enum | yes | `val`, `test` |

### scale.csv

Calibration scale per image. Unique: `patient_id, image_id, kind`.

| Column | Type | Required | Description |
|---|---|---|---|
| `patient_id` | id | yes | patient |
| `image_id` | id | yes | image |
| `kind` | enum | yes | `stl_tooth_scale` (L1) or `scale_transfer` (L1b) |
| `scale_pred` | float > 0 | yes | predicted scale (mm per px, or any unit consistent with `scale_ref`) |
| `scale_ref` | float > 0 | yes | reference scale |
| `rel_sigma` | float >= 0 | no | predicted relative 1-sigma of `scale_pred` |
| `split` | enum | yes | `val`, `test` |

### registration.csv

STL-to-photo registration (v2). Unique: `patient_id, image_id, kind, fdi`.

| Column | Type | Required | Description |
|---|---|---|---|
| `patient_id` | id | yes | patient |
| `image_id` | id | yes | image |
| `kind` | enum | yes | `synthetic` (known pose) or `clinical` |
| `rot_err_deg` | float >= 0 | no (yes for synthetic) | rotation error |
| `trans_err_mm` | float >= 0 | no (yes for synthetic) | translation error |
| `fdi` | fdi | no (yes for clinical) | tooth |
| `iou` | float in [0, 1] | no (yes for clinical) | IoU of the projected tooth with its photo segment |
| `split` | enum | yes | `val`, `test` |

Tooth points of the registration are continuous parameters (`continuous.csv`, keys
`registration.tooth_point.*`).

### decisions.csv

One row per parameter answer, for abstention tuning (`val`) and evaluation (`test`).

| Column | Type | Required | Description |
|---|---|---|---|
| `patient_id` | id | yes | patient |
| `key` | key | yes | parameter key |
| `confidence` | float | yes | model confidence; an answer is accepted when `confidence >= threshold` |
| `correct` | flag | yes | 1 = the answer agrees with the doctor (per the parameter's tolerance) |
| `split` | enum | yes | `val`, `test` |

### probabilities.csv

Predicted probability of the given answer, for the expected calibration error.

| Column | Type | Required | Description |
|---|---|---|---|
| `patient_id` | id | yes | patient |
| `task` | id | yes | task or parameter key, e.g. `view`, `parity`, `smile.arc` |
| `p_pred` | float in [0, 1] | yes | probability of the predicted answer |
| `correct` | flag | yes | 1 = the predicted answer was right |
| `split` | enum | yes | `val`, `test` |

### latency.csv

Wall-clock seconds per run.

| Column | Type | Required | Description |
|---|---|---|---|
| `scenario` | enum | yes | `qc_image` (QC of one image), `case_full` (full case), `load_qc`, `load_case` (the same at peak load: 2 full analyses in parallel + 10 uploads/min) |
| `seconds` | float >= 0 | yes | |

## How gates are judged

`gates.yaml` lists every gate with its MVP / v1 / v2 thresholds. A stage applies every gate
introduced at or before it; a later stage inherits the value of the latest earlier stage
(for example the Clopper-Pearson factor is 3 at MVP and 1.5 from v1).

A gate over several classes or keys produces one result per class / key, named `id[item]`.
Each result has a list of checks; it **passes** when every required check passes:

| Check | Rule |
|---|---|
| `point` | the point estimate on the evaluated split meets the threshold (`>=`, `<=`, `<`); the threshold is absolute or `factor x` an inter-expert ceiling |
| `cp_upper` | costly error rates (view, rotation, parity): the upper bound of the 95 % Clopper-Pearson interval of the error rate per **case** (cases with an error / cases with an accepted decision; mirrored copies excluded) is <= `cp_factor` x the error threshold (3x MVP, 1.5x v1); for accuracy gates the error threshold is 1 - accuracy threshold |
| `icc_ci_lower` | every ICC gate: the lower bound of the F-based 95 % CI (McGraw & Wong 1996) is >= 0.75 |
| `subgroup` | for each `subgroup_columns` value with n >= 20 units, the metric is not worse than the overall value by more than 20 % relative (higher-is-better: `value >= overall - 0.2 * |overall|`; lower-is-better: `value <= overall + 0.2 * |overall|`); smaller subgroups are listed, not judged |
| `coverage` | parity with STL: share of answers that are not `undetermined` >= 90 % (without STL: reported only); abstention: share accepted >= 80 % |
| `relative_to_inter_expert` | categorical kappa >= 0.9 x the doctors' kappa (in addition to kappa >= 0.60) |
| others | `class_support` (every view class has test samples), `mirror_pairs` (every parity image has its mirror with the opposite label), `mirror_equivariance` (the decision on every copy is the mirror of the original's), `min_cases` (patients of the gate's own subset >= the protocol minimum), `min_persons` (posed subset >= 10 persons), `val_patients` (abstention tuned on >= 20 validation patients), `patients` (inter-expert subset >= 10 patients), `manifest` |

Result status: `pass`; `fail` (a required check failed); `not_evaluated` (a required check
cannot be computed: table, key or class missing, no inter-expert value); `info` (reported
only, never judged); `error` (internal error of one gate, the others still run). **Verdict**:
PASS when every result passes (or is info); FAIL when any fails or errors; otherwise
INCOMPLETE. A validation-split run is never PASS (the protocol gates apply to the test split).

Units counted for n (subgroup minimum and `n_items`): decisions (rows) for classification
tasks, images for landmark gates, model-doctor pairs (targets) for continuous and categorical
gates, rows for segmentation, detection, scale, registration and probabilities, FDI segments
for numbering (images for its subgroups), accepted answers for abstention.

Details of the individual gates:

* **Undetermined answers** count as errors (accuracy, recall, sensitivity, specificity, F1:
  an abstention is never a correct answer) unless the gate says `undetermined: exclude`
  (parity: the error rate is computed among accepted decisions and coverage is a separate
  check).
* **View**: accuracy, the minimum per-class recall over the 14 classes, and the recalls of
  `eo_frontal_rest` and `eo_frontal_lips_apart` with their mutual confusion; the report shows
  the confusion matrix with an `undetermined` column.
* **QC**: `qc_unusable` sensitivity and specificity with 1 = unusable; `qc_issue:<CODE>` F1
  of the positive class.
* **Masks**: Dice per class as the mean over images (`aggregate: pooled` sums the pixel
  counts instead); detection F1 per class from presence flags.
* **Contact points**: the visible width of 11 = distance between `cp_12_11` and `cp_11_21`,
  of 21 = between `cp_11_21` and `cp_21_22` (Euclidean in image px; `distance: horizontal`
  uses the x difference); relative error = |width_pred - width_ref| / width_ref, pooled over
  both teeth; a width without both predicted points is an unbounded error.
* **Landmarks**: radial error in image px; MRE on the 512-px crop = error x `crop_scale`;
  NME = error / `norm_px`; mm = error x `mm_per_px` (rows with a scale only). MRE gates pool
  the listed points (`aggregate: per_point` judges the worst point instead); points without a
  prediction are left out of the MRE and counted in the notes. SDR at z mm = share of points
  with error < z mm (strict, Wang et al. 2016); a missing prediction is a failed detection.
  The inter-expert MRE is the mean distance between the reference annotation and a second
  doctor's annotation of the same point, on the 512-px crop.
* **Continuous parameters**: per key, ICC(2,1) (two-way random effects, absolute agreement,
  single rater) of the model-reference pairs, and the Bland-Altman limits of agreement
  (difference model - reference, bias +- 1.96 SD). The LoA gate value is
  max(|lower limit|, |upper limit|), so "within +-0.75 mm" is `<= 0.75`. Key groups are lists
  in `gates.yaml` (exact keys or glob patterns), optionally `key:unit`; without a unit the
  gate's `value_unit` applies. The judged result `id[key]` uses the pairs in that unit (a mm
  key with no calibrated pair is "not evaluated"); pairs of the same key in another unit (a
  ratio from an uncalibrated case) are reported as `id[key:unit]`, not judged. An LoA limit
  in mm is never applied to a ratio key (the exposure group's `smile.incisor_display_ratio`
  is reported only). Without any unit declared, every unit of the key is judged separately.
  v1: LoA <= 1.2 x the doctors' max(|limit|) for the same key and unit. A listed key without
  data is "not evaluated".
* **Head pose**: model values of the posed subset with |yaw| <= 3 and |pitch| <= 5 deg
  (frontal 0/0 excluded) against the same person's frontal value, for the configured mm keys.
  `head_pose.max_abs_dev` judges the largest |deviation| (`quantile: 1.0`) against 0.5 mm;
  `head_pose.ci95_coverage` the share of posed values whose predicted CI95 contains the
  frontal value. Both require >= 10 persons; an incomplete yaw x pitch grid is reported.
* **Categorical parameters**: Cohen's kappa model vs reference per key (linear weights for
  keys in `ordinal_levels`), per-class sensitivity / specificity / F1 in the details;
  undetermined model answers are left out of kappa and shown as coverage. v1 crossbite /
  open-bite keys: sensitivity and specificity with every value outside `negative_values`
  (`absent`, `none`, `no`, `0`, `false`) counted as positive.
* **Tissue flags (v1)**: specificity per `tissue_flag:<CODE>` task; sensitivity reported;
  failing classes are listed under "Hide in UI".
* **Calibration**: |scale_pred - scale_ref| / scale_ref; median and 95th percentile; L1 also
  the share with error <= 1.96 x `rel_sigma`.
* **Abstention**: per key, threshold from `abstention_thresholds` or tuned on the `val` rows;
  on the evaluated split, precision on accepted answers >= 95 % and coverage >= 80 %.
* **ECE**: 15 equal-width bins `[i/15, (i+1)/15)` (last bin closed);
  ECE = sum over bins of (n_bin / N) x |accuracy_bin - mean confidence_bin|.
* **Latency**: 95th percentile (numpy "linear" method, as for every percentile here) per
  scenario; the 30 s target of the full case is reported.
* **Registration (v2)**: mean rotation / translation error of the synthetic rows (< 1 deg,
  < 1 mm), mean clinical IoU over teeth (>= 0.85), tooth points as continuous parameters.

## Report

`report.md` and `report.json` in the output directory: verdict and counts, run provenance
(config, gates file and input SHA-256, manifest fingerprint and verification state, seed,
replicates, software versions), the summary table, failed and unevaluated results with the
failing check, "Hide in UI" classes, the subgroup table, inter-expert ceilings, abstention
thresholds, and per result its checks and details (confusion matrices, per-class / per-point
/ per-tooth tables, Bland-Altman statistics, reliability bins). In the JSON, NaN and
infinite values are `null`.
