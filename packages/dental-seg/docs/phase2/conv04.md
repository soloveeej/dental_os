# CONV-04 v1 — the jaw label against the geometry (Phase 2, stage 1)

**Status: adopted (G-38, 6.11.2026)** — `pipeline.jaw_check` runs the packaged model (`src/dentalseg/data/jawcheck_v1.json`) with the rule below; flags `jaw_label_conflict` and `jaw_label_unverified` (schema `2.0.0-draft.3`).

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

## Results of run 2-1 (5.11.2026; analysed 6.11.2026)

Fit (`jaw/fit_all.txt`): 1165 scans (597 upper, 568 lower), λ = 0.001. The out-of-fold accuracy is 1.0, and the
closest correctly named scan has s = 0.62. The calibrated thresholds therefore meet at a single cut of 0.5, with no
"unsure" band.

The largest standardised weights (positive = upper) are all anatomically expected:

| feature | weight |
|---|---|
| central incisor mesiodistal width | +1.70 |
| its BL/MD | −1.49 |
| v0's cost ratio | +1.26 |
| central incisor buccolingual width | +0.93 |
| central incisor crown height | +0.80 |
| first premolar BL/MD | +0.71 |
| intermolar / intercanine width | −0.70 |

Fitting without the 41 frame failures among the 1165 (`noframefail`, 1124 scans) gives the same picture.

Evaluation on the 600 official test scans, correctly named and swapped:

| features | correct names: agree / conflict | swapped copies flagged |
|---|---|---|
| ground truth (the classifier's ceiling) | 598 / 2 | 598 of 600 |
| teeth3ds_v1's predictions, cut 0.5 | 594 / 6 | 594 of 600 |
| predictions, rule below | 573 / 0, plus 27 unverified | 600 of 600 (573 conflicts + 27 unverified) |

The six scans the cut misses are three hook-shaped lower arches whose segmentation failed (mIoU ≈ 0.03, 5–6 teeth
found; `conv05.md`) and three upper scans (0140XF2Z s = 0.115, APLDXK7R 0.009, DG27PDD4 0.205). All six already
carry the pipeline's review flag. DG27PDD4_upper contradicts its name even on ground-truth features (s = 0.10), and
its render is due in the next run: an unusual dentition, or a jaw mislabelled in the dataset.

## Proposed decision rule (D-43)

Formulated after the six misses above had been seen; the out-of-fold check below supports it, but an independent
test is still due.

1. **Unverified** if the frame's two front checks disagree. The positional classes are unreliable then.
2. **Unverified** if the classifier's likely jaw (all features) differs from the jaw that the crown widths alone
   fit better (v0: the sign of its cost ratio). When v0 has no answer, the classifier decides alone.
3. Otherwise **conflict** if s < 0.5 and **agree** if s ≥ 0.5.

Added when it was implemented (G-38): **unverified** also when fewer teeth were found than in any training scan
(8), because the classifier would extrapolate. On the 600 test predictions this adds one scan: a hook-shaped arch
with 4 teeth found, already under review. The implemented rule gives 572 agree, 28 unverified (19 already under
review) and 0 conflicts; every one of the 600 swaps is flagged. A check that cannot run leaves the name unverified.

A scan is unverified under both names or under neither, so the rule misses exactly as many swaps as it raises
false conflicts.

| features | unverified | missed swaps = false conflicts |
|---|---|---|
| test, predictions | 27 of 600 (24 by rule 2, 3 by rule 1) | 0 |
| training, ground truth (out-of-fold; rule 2 only — the front checks are not in these tables) | 18 of 1165 | 0 |
| test, ground truth (rule 2 only) | 12 of 600 | 0 |

The price is 27 correctly named test scans (4.5 %) flagged as unverified. 18 of them carry the review flag already,
so the new flag adds a review to 9 scans (1.5 %). They are hard scans: TIA 0.71, mIoU 0.63, every number correct
37 %. Unverified needs a new flag code, `jaw_label_unverified` (severity `review`), in schema draft 3: the user's
decision.

When it is adopted, `pipeline.jaw_check` loads the packaged model fitted on all 1165 scans (`jaw_model_all`). The
JSON keeps the training list's sha256 and drops the training scans' names.

**What is in-sample (audit P1-03, D-73).** The classifier and its thresholds come from the training part only
(out-of-fold probabilities above, never the test scans). The two-cue rule itself — "unverified" when the frame's
front checks disagree or when the classifier and v0's width fit name different jaws — was formulated after the six
misses on the 600 official test scans were seen. Every result on the 600 is therefore in-sample for the rule
(here and in run 2-1…2-5); T-13 is judged on lists the rule has not seen.

Independent tests:

- Poseidon3D's 34 test models — done in run 2-3 with `main_v1`'s predictions: 31 agree, 3 unverified, 0 false
  conflicts, 34 of 34 swapped names flagged (a small list: the 95 % lower bound for 34 of 34 is about 91 %);
- the clinic's 30 test scans on the Mac CPU (stage 6) — not run yet;
- synthetic arches are no test of the rule (K-37).
