# Build the evaluation harness

- Тип агента: `general-purpose`
- Хід чату: 18-18

## Промпт (дослівно)

````text
You are implementing the evaluation harness (metrics, acceptance gates, validation report) of a Python package for dental photo analysis — a clinician decision-support module of an aligner treatment-planning system. Other parts of the same repository are being written in parallel by others: touch ONLY the files listed under "Files you own".

Repository: /home/claude/photo-analysis (src layout, package `photoanalysis`, pyproject.toml exists; Python >= 3.12, the container runs 3.13). Runtime deps allowed: numpy, scipy, PyYAML only (no pandas at runtime). In tests you may additionally use pytest and scikit-learn (installed) for cross-checks. No network access, no downloads. All code, comments, docstrings, file contents in English.

Files you own (create):
- src/photoanalysis/evaluation/__init__.py (exists, empty — fill exports), metrics.py (pure metric functions), stats.py (patient bootstrap, Clopper–Pearson, CIs), io.py (CSV loading + strict column validation), gates.py (gate definitions + evaluation), report.py (Markdown + JSON report), manifest.py (frozen-test manifest), cli.py (argparse, `main(argv: list[str] | None = None) -> int`; the package CLI will call it as `photoanalysis eval ...`).
- evaluation/gates.yaml (repo root): all gates below with MVP and v1 thresholds (and v2 where given).
- evaluation/README.md: input table specs (exact columns, types, required/optional), run-config format, how gates are judged.
- evaluation/frozen_test/README.md: manifest format.
- tests/evaluation/test_*.py.

THE SPEC (implement exactly; it is a translation of the project's specification sections 11.1–11.2):

Protocol:
- Splits are by patient. All confidence intervals: bootstrap that resamples PATIENTS (all rows of a patient move together), 2000 replicates, 95% percentile interval, configurable seed (deterministic), n_boot overridable (tests use small n).
- Frozen test set: >= 30 patients (MVP), >= 60 (v1). A manifest with SHA-256 of every test image lives in git; the harness verifies it before evaluating the test split (dev override flag allowed but must be recorded in the report). The frozen test is never used for threshold tuning: every tuning function must raise if given split == "test".
- The parity test set is doubled by synthetic mirroring of every image (label known exactly) — rows carry a `mirrored` flag; both count as decisions.
- Inter-expert subset: >= 30% of test images but at least 10 patients, two doctors annotate independently; intra-expert: 10% repeated after >= 2 weeks. Provide functions for inter-/intra-rater agreement (landmark MRE between annotators, kappa between doctors, ICC between doctors) — these set the "ceiling" used by relative thresholds (e.g. "MRE <= 1.2 x inter-expert").
- Gate statistics: the point estimate on the frozen test must meet the threshold. For costly error rates (view, rotation, parity) ADDITIONALLY the upper bound of the 95% Clopper–Pearson CI of the error rate must be <= 3 x the threshold (MVP) and <= 1.5 x (v1). For ICC gates the lower 95% CI bound must be >= 0.75.
- Subgroups: in no subgroup with n >= 20 may the metric be worse than the overall value by more than 20% relative; report a subgroup table with pass/fail (subgroup columns are optional extra columns in the inputs, e.g. camera, age_group, angle_class, appliances).
- "Undetermined" (abstention) thresholds are tuned on the validation split (>= 20 patients): choose the confidence threshold that gives precision on accepted answers >= 95% with maximum coverage; report coverage.

Gates (component — metric — MVP threshold; v1 differences in brackets):
1. View classifier (14 classes): accuracy >= 98%; recall of every class >= 95%; recall of eo_frontal_rest and of eo_frontal_lips_apart each >= 95% (report their mutual confusion); confusion matrix in report. Costly error rate -> CP rule.
2. Rotation (0/90/180/270): accuracy >= 99.5%. CP rule.
3. Visible side: accuracy >= 99%.
4. Parity (direct/mirrored, prediction may be "undetermined"): error rate among accepted decisions: point <= 1%; CP upper bound <= 3% (MVP) [<= 1.5% v1]; coverage (share not undetermined) >= 90% for rows with has_stl=1; for has_stl=0 the same error limits, coverage only reported.
5. QC "unusable" vs doctor: sensitivity >= 0.90 and specificity >= 0.80.
6. QC individual problems: F1 >= 0.70 for BLUR, SPECULAR_GLARE, FRAMING_POSTERIOR, FRAMING_FACE.
7. Semantic masks (MVP): Dice per class: teeth_region, lip_upper, lip_lower >= 0.90; gingiva >= 0.80; detection F1 >= 0.80 for tongue, finger, retractor, mirror_edge.
8. Contact points (MVP): relative error of the visible width of teeth 11 and 21 vs doctor: median <= 2%, 95th percentile <= 4%.
9. Facial landmarks: MRE in px on a 512-px crop and NME normalised by interpupillary distance; on the subset with an in-frame scale reference: MRE in mm and SDR at 2/3/4 mm (SDR = share of points with error < z mm, as in Wang et al. 2016). Thresholds: MRE <= 1.2 x inter-expert MRE; on the reference subset MRE <= 1.0 mm for crisp points (pu_r, pu_l, ch_r, ch_l, sn, sto) and <= 2.0 mm for g, pog_s, me_s; SDR >= 85% / 93% / 97% at 2 / 3 / 4 mm.
10. Dental points (ie_*, um_*, lm_*, gz_*): MRE in px and mm (mm via the per-image scale given in the table); SDR at 0.5/1 mm; MRE <= 0.4 mm for ie_* and um_*, <= 0.6 mm for gz_*; SDR@1 mm >= 95%.
11. Continuous MVP parameters vs doctor on the same images: ICC(2,1) (two-way random effects, absolute agreement, single rater — McGraw & Wong 1996 / Shrout & Fleiss 1979) with 95% CI (F-based CI per McGraw & Wong), plus Bland–Altman. Groups: exposures (keys rest.incisor_display, smile.incisor_display_ratio, smile.gingival_display): ICC >= 0.90, limits of agreement within +-0.75 mm; midline (smile.midline.upper_to_facial_offset, smile.midline.lower_to_facial_offset, occlusion.midline.lower_to_upper_offset): ICC >= 0.85, LoA within +-1.0 mm; cant (smile.occlusal_cant.interpupillary, smile.commissure_cant): ICC >= 0.80, LoA within +-1.5 deg. All: ICC lower CI bound >= 0.75. Key groups must be configurable in gates.yaml.
12. Head-pose robustness (MVP): posed subset (>= 10 persons x yaw and pitch in {0, +-3, +-6} deg). For posed images with |yaw| <= 3 and |pitch| <= 5: midline and exposure values within +-0.5 mm of the same person's frontal (0, 0) value; CI95 coverage >= 90% (share of posed measurements whose predicted CI95 contains the frontal value).
13. Categorical parameters: Cohen's kappa (linear-weighted for ordinal keys) and sens/spec/F1 per class: kappa >= 0.60 and >= 0.9 x inter-expert kappa. [v1: crossbite and open bite keys: sens >= 0.90 and spec >= 0.90.]
14. [v1] Profile landmarks: MRE px and NME normalised by sn–pog_s distance; MRE <= 1.2 x inter-expert.
15. [v1] Continuous v1 parameters (profile angles, overjet/overbite ratios): ICC >= 0.80; LoA <= 1.2 x inter-expert LoA.
16. [v1] Tissue flags: specificity >= 0.90 per class; sensitivity reported; failing classes listed as "hide in UI".
17. [v1] Tooth segmentation: Dice >= 0.90 on frontal and occlusal views, >= 0.85 on buccal; FDI accuracy >= 97% with STL, >= 93% without.
18. Calibration L1 (stl_tooth_scale): relative scale error vs reference: median <= 3%, P95 <= 6%; also the predicted 1-sigma must cover the empirical error: share of cases with |error| <= 1.96 sigma >= 90%.
19. Scale transfer L1b (scale_transfer): median <= 4%, P95 <= 8%.
20. [v2] Registration: synthetic rotation error < 1 deg, translation < 1 mm; clinical IoU per tooth >= 0.85; tooth points ICC >= 0.90, LoA +-0.5 mm.
21. Undetermined: precision on accepted answers >= 95% at coverage >= 80% for MVP parameters.
22. Probability calibration: ECE <= 0.05 (15 equal-width bins by default).
23. Latency: p95 QC <= 3 s per image; full case <= 60 s (target 30 s, report).
24. Load: p95 at peak (2 full analyses in parallel + 10 uploads/min): QC <= 3 s and case <= 60 s.

Input tables (CSV, UTF-8, header row). Define these exactly in evaluation/README.md and validate strictly in io.py (clear error on missing required or unknown columns; optional subgroup columns allowed via a declared list in the run config):
- classification.csv: patient_id, image_id, task (view | rotation | visible_side | parity | qc_unusable | qc_issue:<CODE> | category:<parameter_key>), y_true, y_pred (may be "undetermined"), p_pred (optional), split (val|test), optional: mirrored (0/1), has_stl (0/1), subgroup columns.
- landmarks.csv: patient_id, image_id, name, x_true, y_true, x_pred, y_pred, crop_scale (factor from image px to the 512-px crop), norm_px (interpupillary distance in image px, or sn–pog_s for profile), mm_per_px (optional; only where an in-frame reference or calibration exists), rater_true (annotator id, optional), split.
- continuous.csv: patient_id, case_id, image_id (optional), key, unit, rater (model | doctor_a | doctor_b | ...), value, ci_lo, ci_hi (optional), pose_person (optional), yaw_deg, pitch_deg (optional), split.
- categorical.csv: patient_id, case_id, key, rater, value, split; ordinal key levels come from the run config.
- segmentation.csv: patient_id, image_id, view_type, cls, tp, fp, fn (pixel counts; Dice = 2TP/(2TP+FP+FN), IoU = TP/(TP+FP+FN)), split; detection.csv: patient_id, image_id, cls, present_true, present_pred, split.
- fdi.csv: patient_id, image_id, segment_id, fdi_true, fdi_pred, has_stl, split.
- scale.csv: patient_id, image_id, kind (stl_tooth_scale | scale_transfer), scale_pred, scale_ref, rel_sigma (optional), split.
- decisions.csv (abstention tuning/eval): patient_id, key, confidence, correct (0/1), split.
- probabilities.csv (ECE): patient_id, task, p_pred, correct, split.
- latency.csv: scenario (qc_image | case_full | load_qc | load_case), seconds.
A run-config YAML lists which tables are present, the stage (mvp | v1 | v2), split to evaluate, inter-expert values (or "compute from rater columns"), ordinal levels, subgroup columns, n_boot, seed, output dir.

API (keep these names; add more as needed): metrics.accuracy, confusion_matrix, per_class_recall, precision_recall_f1, cohen_kappa(y1, y2, weights=None|"linear"|"quadratic", labels=None), icc_2_1(matrix n_targets x k_raters, alpha=0.05) -> (icc, lo, hi), also icc_1_1 and icc_3_1, bland_altman(a, b) -> dict(mean_diff, sd, loa_low, loa_high), mre, nme, sdr(errors_mm, thresholds), dice, iou, ece(p, correct, n_bins=15), rel_error_stats(pred, ref) -> median, p95, abs list; risk_coverage(confidence, correct, min_precision=0.95) -> threshold, coverage, precision. stats.patient_bootstrap(rows, statistic_fn, patient_key="patient_id", n_boot=2000, seed=0, alpha=0.05) -> (lo, hi); stats.clopper_pearson(k, n, alpha=0.05) -> (lo, hi). gates.load_gates(path, stage) and gates.evaluate_all(tables, run_config) -> list[GateResult(name, component, metric, value, ci, threshold, passed, n_patients, n_items, notes)]. report.write_report(results, out_dir, meta) -> paths of report.md and report.json. manifest.build_manifest(entries, data_root) and verify_manifest(manifest_path, data_root) -> list of problems. cli: `run --config run.yaml --out DIR`, `manifest build ...`, `manifest verify ...`.

Tests (fast: whole suite < 20 s; use small n_boot):
- Known values: ICC on the Shrout & Fleiss (1979) example (6 targets x 4 judges): rows [9,2,5,8],[6,1,3,2],[8,4,6,8],[7,1,2,6],[10,5,6,9],[6,2,4,7] -> ICC(1,1)=0.17, ICC(2,1)=0.29, ICC(3,1)=0.71 (two decimals). Cohen's kappa vs sklearn.metrics.cohen_kappa_score (unweighted, linear, quadratic). Clopper–Pearson vs scipy.stats.binomtest(k, n).proportion_ci(method="exact"). Bland–Altman, MRE/SDR on hand-computed examples. ECE ~ 0 on perfectly calibrated synthetic data. Bootstrap reproducible with a seed and resampling by patient (rows of one patient never split).
- Gate logic: synthetic runs that pass, and that fail each rule type (point estimate, CP upper bound, ICC lower bound, subgroup rule, coverage); tuning refuses split="test"; manifest verify detects a changed file.

Report back (concisely): files created; public API signatures; the final CSV column specs; test count and result; every ambiguity you resolved and how (explicit list). Do not edit any file outside your list; do not run git; do not install packages.
````
