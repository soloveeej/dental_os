description: Independent review of the Л changes
run_in_background: True
subagent_type: general-purpose

---- prompt ----
You are reviewing a change to a Python package for cephalometric (lateral skull X-ray) analysis, written for a dentist. You did not write it. Find real defects and prove each one with code. Do not fix anything in the repository.

## Where things are
- Repository: /home/claude/dental-ceph (package `dentalceph`, src/ layout; `pip install -e ".[dev]"` is already done; run tests with `python -m pytest -q -p no:cacheprovider`; the full suite takes ~10 min on 2 cores, so run single test files).
- Copy the repo to a scratch directory before experimenting (for example `cp -r /home/claude/dental-ceph /tmp/review_l/repo`), and put your scripts there. NEVER edit /home/claude/dental-ceph. Note that the configs/ folder is hashed to seed the Monte-Carlo, so any edit to configs/ changes results; use a copy.
- The decisions being implemented are in /mnt/user-data/attachments/f9781be3-7903-530f-b662-2d4b2f3e22c5/5721ab50-attachment.txt (Ukrainian; items Л1–Л6). Read it first.
- The previous version is 0.6.0: an unmodified copy of the whole package is at /tmp/claude-0/-home-claude/f9781be3-7903-530f-b662-2d4b2f3e22c5/scratchpad/fresh060/dental-ceph. Diff against it to see exactly what changed (e.g. `diff -ru <0.6.0>/src /home/claude/dental-ceph/src`).

## Background
For a single visible contour of the point Ar (articulare, on the cranial base), the true midline Ar is either side of the visible contour, shifted along the cranial-base direction toward or away from Ba (basion), by an amount that depends on head rotation. Version 0.6.0 ("К1") rejected Monte-Carlo draws in which the other contour's Ar would lie beyond Ba. The new version ("Л2") replaces the rejection with a likelihood weight per draw: 0 if the midpoint lies beyond Ba, 1 if the other (posterior) Ar would lie beyond Ba but the midpoint does not, q/2 otherwise. The whole draw is weighted, weight-0 draws are dropped, and more rounds are drawn until the effective sample size (Σw)²/Σw² reaches n. Percentiles and SD are then weighted. The deterministic output takes the side with the larger weight at the point estimates (equal weights → the found contour). Л6 adds an optional input field `contour_continues_into` on Ar: which of RP's or Go's two contours (posterior or anterior) the Ar contour runs into, which fixes the side. Л1 changes the safeguard default from "rotation as a whole" to "ψ only" (`not_determined_psi`). Л5 changes the "g determined" flag of `dentalceph device-g` to use the width of the shortest 95 % interval.

One deliberate interpretation is documented in `single_ar_weight`'s docstring: the decision text says weight "q" for "both Ar exist, one not seen", with q defined as the share of missed second contours. The code uses q/2 per side because either of the two contours can be the one shown. Judge whether that is right; do not just accept it.

## Files to read
src/dentalceph/bilateral.py (`single_ar_weight`, `Mixture.displacements`, `Mixture._marked_side`, the single-contour Ar block inside `analyse`); src/dentalceph/uncertainty.py (`run`, `effective_n`, `weighted_quantiles`, `summarize`); src/dentalceph/measure.py (parsing of `contour_continues_into`, the Monte-Carlo section using `weighted_draws` and the effective-n check, the `summarize(..., weights=...)` call); src/dentalceph/geometry/doubling.py (`combine_g`); src/dentalceph/validation.py (phantom options `phi_min_deg`, `psi_max_deg`, `p_two_ar`, the groups in `run_one`); src/dentalceph/cli.py (`COVERAGE_VARIANTS` 20–26, `cmd_device_g`); src/dentalceph/config.py (checks of the new keys); configs/geometry.yaml (`ar_shift`, `projection.g`); src/dentalceph/schema/*.json; tests/test_decisions_l.py and tests/test_decisions_k.py.

## What to look for
- Correctness of the weights and their application. Wrong sign or side naming (posterior/anterior), the off-by-one between "second Ar beyond Ba" and "midpoint beyond Ba", per-draw e/L versus fixed ones, ill-conditioned draws.
- Statistical correctness of the weighted Monte-Carlo. Weighted quantiles and SD, the effective-n stopping rule, whether dropping or keeping draws biases anything, whether equal-weight cases are still bit-identical to an unweighted run, interaction with the other draws (rotation ω, device, aspect, scale), circular angles.
- Consistency between the deterministic side choice and the Monte-Carlo. Also the reported `sides`, `p_visible_posterior`, `midpoint_estimate`, RP sharing the side (К4 `same_contour_as_ar`), and the Л6 marked side in both paths: does `_marked_side` pick the same side as the deterministic `i_mark`?
- Input validation and schema. The new field on wrong points, on coincident or uncertain points, missing pairs; flags; the schema documenting what the JSON emits (validate real outputs against src/dentalceph/schema/ceph.schema.json).
- Anything the decisions ask for that is missing or done differently, and any change of behaviour for cases without a single Ar contour (they should be unchanged).
- Weak tests. Make small deliberate mutations of the new code in your copy and see whether tests/test_decisions_l.py or test_decisions_k.py catch them.

## Report
Rank the findings by severity (serious / medium / minor). For each give: file and line, what is wrong, a minimal reproducer you ran (script path and output), and why it matters clinically or statistically. Also list what you checked and found correct. Keep it factual. If something is a judgment call, say so, rather than calling it a bug.
