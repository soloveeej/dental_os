# CONV-05 — the 99 frame failures of the Phase 1 gate (Phase 2, stage 2)

Input: the 99 scans of `conv05_scans.csv` (import exclusions, frames whose midline misses the central incisors,
scans whose orientation cues disagree). Pod run 2-1 (5.11.2026) rendered each one in its estimated frame with the
frame midline x = 0 and wrote the frame numbers (`dentalseg frame-diagnostics`). All 99 renders were reviewed on
6.11.2026; the group of each scan is in `conv05_groups.csv`.

`conv05_groups.csv` columns: `group` (below); `frame_check` — the automatic reading of the frame numbers: `cues`
(the two front checks disagree), `front` (quadrant 1/2 or 3/4 teeth on the wrong side of x = 0), `offset` (the
quadrants are right but x = 0 does not pass between the central incisors), `order` (all of these pass; the
import flagged teeth out of arch order), `central` (a central incisor is missing, the midline check cannot run);
`midline_offset_mm` — |mean x of the two central incisors| in the estimated frame; `in_official_test`.

All 99 are open surfaces (normal ratio 0.28–0.50), so the frame took its normal-sum branch for each, never the
closed-model branch; 28 are scanned models with a base, the others intraoral scans.

## Groups

| group | scans (upper) | official test | TIA | mIoU | every number correct | pipeline review flag |
|---|---|---|---|---|---|---|
| `hook_shaped_arch` | 32 (1) | 6 | 0.000 | 0.035 | 0.000 | 6 of 6 |
| `midline_through_central` | 54 (10) | 13 | 0.828 | 0.750 | 0.308 | 7 of 13 |
| `teeth_out_of_arch_line` | 8 (2) | 3 | 0.567 | 0.510 | 0.000 | 3 of 3 |
| `central_incisor_missing` | 5 (1) | 1 | 1.000 | 0.952 | 1.000 | 0 of 1 |
| the other 577 official test scans | — | 577 | 0.968 | 0.888 | 0.823 | 72 |

Metrics: `teeth3ds_v1` in pod run 2-1 (`bench_test_all/per_scan.csv`).

- **`hook_shaped_arch`.** One lateral segment runs at nearly a right angle to the other (a J, C or "?" shape):
  all 14 `cues` and all 10 `front` scans, the 7 `offset` scans with 21–25 mm, and one scan without a central
  incisor; 31 of the 32 are lower jaws. No anatomical arch has this shape; it looks like a scanning distortion,
  which a clinician should confirm. Mirror symmetry is meaningless here, and the network segments almost nothing in
  the resulting frame.
- **`midline_through_central`.** Normal U-shaped arches (a third of them models with a base) whose whole-arch mirror
  axis lies 2–9 mm (median ≈ 4 mm) from the contact of the central incisors. A lower central incisor is about 5 mm
  wide, so 2.5–3 mm already puts x = 0 through one of them; the network then confuses the sides near the midline.
  The axis search (`alignerseg.canonical._symmetry_axis`) mirrors all crown-region points and allows an offset of
  ±7 mm: an asymmetric arch (teeth missing on one side, crowding, the model base) moves the best mirror axis away
  from the dental midline. The mirror distance stays small (all < 2.5 mm), so the frame's own warning does not fire.
- **`teeth_out_of_arch_line`.** One or two incisors or canines displaced out of the arch line, so the import sees
  "teeth out of arch order". The frame is right and the ground truth plausible: a crowding slice for segmentation
  quality, not a frame problem.
- **`central_incisor_missing`.** The midline check cannot run; the frames look right.

## What the frame costs

If the 23 official test scans of the first three groups scored like the other 577, teeth3ds_v1 would reach TIA
0.968 instead of 0.954 and every-number-correct 0.823 instead of 0.800. By group, the TIA gain would be
`hook_shaped_arch` +1.0 point (6 scans at TIA 0), `midline_through_central` +0.3 and `teeth_out_of_arch_line` +0.2.
The frame alone does not reach the targets (TIA ≥ 0.97, T-03 ≥ 90 %): on the 577 scans with a good frame, 78 of
the 102 scans with a wrong number carry an extra predicted tooth (`docs/phase2/run1_results_uk.md`).

## Fix direction (D-44, proposed)

The baseline keeps its frame; it stays the reference for the comparisons.

1. The midline comes from the teeth. After the first pass, x = 0 goes through the contact of the two detected
   central incisors. When one of them is missing, the midline comes from the mirror of the opposite side's
   incisors.
2. Numbers follow the order along the arch from that contact (candidate A: instances, then each tooth's type and
   its place in the row), not the sign of x.
3. Hook-shaped arches. The anterior is the middle of the arch curve through the crown centroids, not an end of
   the mirror axis. A bend beyond a limit (calibrated on the 32 scans against normal arches) raises
   `orientation_uncertain`.
4. Candidates are trained with rotations about z.
5. The four groups become slices of the edge-case suite, and every candidate reports on them separately. The
   re-import of these scans moves to the run after the fixes (D-42).
