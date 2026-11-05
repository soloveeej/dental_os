# CONV-04 v1 — the jaw label against the geometry (Phase 2, stage 1)

Requirement: a run-time jaw label that contradicts the geometry raises a flag (`jaw_label_conflict`); never a
silent remap (CONV-04, EC-24). Acceptance: jaw contradictions 100 % flagged on relabelled copies (T-13, ≥ 100
transforms; here all 600 official test scans with the other jaw's name). v0 (G-24, `pipeline.jaw_check`) uses
the mesiodistal crown widths only: on the 600 correctly named scans it agrees in 501, is unsure in 99 and
contradicts in 0, so a swapped name would be flagged in about 5 of 6 scans (K-22).

## Why the check can ignore the name

The canonical frame (+z occlusal for both jaws, +y anterior) and the network's positional classes 1–16 do not
use the stated jaw; only the final FDI mapping does (G-24). The same prediction therefore serves the correct
name and the swapped one: a relabelled copy has the same features and the opposite stated jaw. No second
inference is needed to test swapped names.

## Features (numbers only; `dentalseg.jawcheck.crown_features`)

From the decimated canonical mesh and the positional class of every face — the network's prediction in
production and on the test scans, the ground truth transferred to the same decimated mesh for training:

- per tooth type k = 1…7 (central incisor … second molar; third molars vary too much), averaged over the two
  sides: log mesiodistal width (along the local arch tangent), log buccolingual width (across it), log crown
  height (along +z), and log(BL / MD), a scale-free shape cue; a missing type is NaN plus a missing indicator;
- arch: log(intermolar / intercanine width), log(arch depth / intermolar width);
- palate: the share of the mesh area that is gingiva inside the arch polygon (tooth centroids, closed between
  the two distal ends) — upper scans often carry the palate, lower ones rarely carry the floor of the mouth;
- v0's cue: log(cost of the lower widths / cost of the upper widths), free scale;
- the number of teeth found.

None of these carries a hand-set threshold: their weights are learned from the official training part.

## Classifier and calibration (`dentalseg jaw-fit`)

- L2-regularised logistic regression on the standardised features (NaN → the mean, i.e. 0 after
  standardisation, with the missing indicators), fitted on the ground truth of the accepted official training
  scans (train + val of the import split: 1165 scans). The strength is chosen by 5-fold cross-validation with
  folds by patient (both jaws of a patient in one fold).
- Decision for a stated jaw from s = P(stated jaw | features): `conflict` if s < t_c, `unsure` if
  t_c ≤ s < t_v, `agree` if s ≥ t_v. Thresholds from the out-of-fold probabilities of the training part, never
  from the test scans: t_v is set so that every swapped training copy is below it (100 % flagged, T-13) and t_c
  so that no correctly named training scan is below it (no false conflict); the band between them is the
  price — correctly named scans there get an "unverified jaw" flag. Both margins are widened by a fixed safety
  step (0.02) so that a test scan slightly outside the training range is still caught.
- `dentalseg jaw-eval` applies a fitted model to a features table: correctly named scans (agree / unsure /
  conflict = false alarm) and their swapped copies (flagged = unsure + conflict, which must be all of them).

## What run 2-1 produces (G-34)

- `jaw/features_train_gt.csv`: ground-truth features of the 1165 accepted official training scans (no network);
- `jaw/features_test_gt.csv`: the same for the 600 official test scans (the classifier's ceiling, not a gate);
- `bench_test_all/jaw_features.csv`: features of teeth3ds_v1's predictions on the 600 test scans (production
  condition), written by every `bench` from now on.

The model is fitted here, on CPU, from those tables; its JSON (weights, thresholds, the training list's sha256,
the cross-validation report) goes into the package, and `pipeline.jaw_check` uses it in place of v0. The
"unverified jaw" flag needs a new flag code (schema change, decision entry) — proposed with the numbers, after
run 2-1, together with the price in flagged correct scans, for the user's decision.
