description: Independent review of К1–К5 code
run_in_background: True
subagent_type: general-purpose

---- prompt ----
You are an independent code reviewer. You did not write this code. Review the implementation of a clinician's decisions К1–К5 in a Python package and report verified defects.

## Context
- Repo: /home/claude/dental-ceph — package `dentalceph` 0.6.0 (lateral cephalogram analysis; decision support for a dentist). Install is already done (`python -m pytest` works; the full suite takes ~10 min on the 2 cores — run single files instead where you can).
- The previous version for diffing: /home/claude/outputs/dental-ceph-stage1-v0.5.0.zip (unzip into your own scratch dir, never into the repo).
- The clinician's decisions К1–К5 (Ukrainian), which this code implements: /mnt/user-data/attachments/f9781be3-7903-530f-b662-2d4b2f3e22c5/80c426cf-attachment.txt. Read it first and judge the code against it. Earlier decisions (Ж, З, И, І) are summarised in README.md and docs/assumptions.md.
- Do NOT modify anything under /home/claude/dental-ceph. Put every reproducer script and any output in /tmp/claude-0/-home-claude/f9781be3-7903-530f-b662-2d4b2f3e22c5/scratchpad/review_k/ (create it). Run Python that imports the repo with `sys.path.insert(0, "/home/claude/dental-ceph/src")` or from the repo dir.
- Avoid runs longer than ~10 minutes (no full coverage runs; `dentalceph coverage --n 50 --variants X` is fine).

## What was implemented (the intended behaviour — verify it, do not take it on trust)
К1 (Ar with one contour; a draw where the second Ar would lie beyond Ba is impossible):
- `src/dentalceph/uncertainty.py::run` — impossible draws are rejected WHOLE (all points, rotation, device of that draw) and new rounds are drawn until n accepted (cap `MAX_DRAW_ROUNDS`); `info["limited"]` records draws/accepted/rejected share/p_visible_posterior. One round without rejection must draw exactly as the former single pass.
- `src/dentalceph/bilateral.py::Mixture.displacements` — returns finite shifts; `stats[Ar]` = `beyond` and `visible_posterior` masks; the directions u (Ar→RP), v (Ar→Ba) and the limit are taken per draw from the noisy point samples (this per-draw part is an addition made after a coverage check showed intervals too narrow when the visible Ar lies 1–6 mm from Ba).
- `bilateral.analyse` — deterministic output: at the point estimates (reported rotation, h mean, no asymmetry) a side whose second Ar is beyond Ba is excluded; if one side remains, the deterministic Ar (and RP of the same contour) move to that side's midpoint (`det_shift`, applied in `measure.py` by re-evaluating values; landmarks stay as given); both impossible → Ar «not determined». Only with an estimated rotation.
- The former 5 % share rule and `ar_shift_unstable` are removed (config key `max_beyond_limit_share` now rejected by check_config); the 20° rule stays.
- JSON: `doubling.Ar.beyond_limit_share`, `p_visible_posterior`, `sides_possible`, `visible_contour`, `midpoint_shift_mm`, `midpoint_estimate`; `uncertainty.rejected_draws`.
- The clinician said: if coverage for one contour of Ar at |ψ| ≥ 5° fails, use a side-independent safeguard. It failed (≈88–92 %), so `configs/geometry.yaml: ar_shift.single_contour_at_significant_rotation: not_determined` is ON: one contour of Ar + rotation level «significant» → Ar not determined.
- Phantom generator `src/dentalceph/validation.py::phantom`: a side whose ramus crosses the base only beyond Ba has no Ar; new options `psi_min_deg`, `ar_single`, `curve_scale`, `rp_other_side`, `mark_rp_other`; coverage groups (`by_group`) in `coverage()` and `group_markdown`. CLI variants in `src/dentalceph/cli.py::COVERAGE_VARIANTS` 13–18.
К2: rotation level and the «> 10° — no z» rule by the point estimate (larger of the plausible solutions, NOT widened by the rough-scale band); the band only in `rotation.scale_range_deg`, the messages («з урахуванням масштабу») and the probabilities (scale f drawn per Monte-Carlo draw).
К3: coverage variant 13 with curvature ×2 (`curve_scale=2.0`).
К4: optional landmark field `same_contour_as_ar` (on RP only; false = RP's single contour is the other side's): in each draw RP takes the opposite side of Ar and u runs from found Ar to RP moved onto Ar's side (RP + 2s·w_RP); same in the deterministic output (`ar_sides`). Not applicable → flag. Default (absent) listed as an assumption when it shaped the result.
К5: `src/dentalceph/geometry/doubling.py::fit_rotation` stores for every combination of sides H (2×2 Schur complement of g after eliminating ω), b, chi2_min, log_weight (weight at FIXED g: −½ log|F| + log multiplicity, not the posterior weight), rank; computed with `sigma_g` (pair σ WITHOUT the uncertainty of D, built in `bilateral.analyse`). `combine_g` multiplies the images' likelihoods on one grid [0,1]² (101×101, Simpson), uniform prior once, rescales each image from its D (`d_ref_mm`) to the device D, applies an unknown D's band once (`d_factor_range`, `se_total`), determinacy per axis from the curvature at the mode (SE ≤ 0.5). CLI `dentalceph device-g` with `--source-distance-mm`.
Schema: `src/dentalceph/schema/ceph.schema.json` (version 1.5), `landmarks.schema.json`.
Tests for these: tests/test_decisions_k.py (+ edits in test_decisions_i.py, test_review_i.py and others).

## Your job
1. Read the decisions text and the code paths above (diff against 0.5.0 where useful). Look for: deviations from what the clinician decided; wrong maths or signs (e.g. side conventions s, the direction to Ba, the RP move for К4, the Schur complement / χ² / weights, the D rescaling); edge cases (no Ba, Ba uncertain, RP missing or a pair, coincident contours, rough scale, mirrored images, rotation not estimated, all draws rejected); inconsistencies between the deterministic output and the Monte-Carlo; JSON/schema mismatches and misleading Ukrainian messages; the generator and the coverage groups computing what they claim; weak or wrong tests (a test that would pass even if the feature were broken).
2. Verify every finding with a small reproducer script in the scratch dir above; state the expected vs the actual result. Drop anything you cannot reproduce or argue concretely.
3. Report back: findings ranked serious / medium / minor, each with file:function, a one-paragraph explanation, the reproducer path and its output, and a suggested fix. Then a short list of what you checked and found correct. Keep the report factual and concise.
