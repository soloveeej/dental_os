description: Independent review of З1–З8 code
run_in_background: True
subagent_type: general-purpose

---- prompt ----
You are doing an independent defect review of a Python package (clinical decision-support for lateral cephalograms). You have not seen how it was written; that is the point. Report real defects only — not style.

## Where things are
- Package: /home/claude/dental-ceph (pyproject, src/dentalceph/, configs/, tests/, docs/). DO NOT modify anything under /home/claude/dental-ceph. First copy it: `cp -r /home/claude/dental-ceph /tmp/claude-0/-home-claude/f9781be3-7903-530f-b662-2d4b2f3e22c5/scratchpad/review_zz` and work only in that copy (install there with `pip install -e . --break-system-packages -q` if you need to import your copy; note the original may already be installed in editable mode — check `python -c "import dentalceph; print(dentalceph.__file__)"` and use PYTHONPATH=<copy>/src to be sure you import the copy).
- The clinician's decisions being implemented (Ukrainian): /mnt/user-data/attachments/f9781be3-7903-530f-b662-2d4b2f3e22c5/f47426f0-attachment.txt (decisions З1–З8). Earlier decisions Ж1–Ж5: /mnt/user-data/attachments/f9781be3-7903-530f-b662-2d4b2f3e22c5/c42eee92-attachment.txt. Original spec: /mnt/user-data/attachments/f9781be3-7903-530f-b662-2d4b2f3e22c5/8d7109e0-attachment.txt (long; consult as needed).
- How the code reads the decisions: docs/assumptions.md (items 25–40а), configs/geometry.yaml, configs/uncertainty.yaml.
- Main code for these decisions: src/dentalceph/geometry/doubling.py (doubling model d = s·2h·(g⊙r/D + ω), joint rotation fit with g estimated in [0,1], sign combinations, plausible solutions Δχ²<4, χ² test per pair, Gauss–Newton covariance; new: `oblique_map`/`oblique_frame` for Ar pairs), src/dentalceph/bilateral.py (projection, half-widths h incl. RP/MT rules, pair σ, single-contour two-point mixture with asymmetry, Ar shift along the cranial base `ar_crossing_shift`, Ar pairs in the fit via `_ar_pair_directions`, ω distribution for Monte-Carlo, projection error bands), src/dentalceph/uncertainty.py (Monte-Carlo), src/dentalceph/measure.py (scale classes A/B/C, rough scale from U1 and S–N, film photo rules, assumptions/flags reporting), src/dentalceph/validation.py + `dentalceph coverage` in cli.py (coverage of 95 % intervals on 3D phantoms), src/dentalceph/config.py (config checks), schemas in src/dentalceph/schema/.
- Tests: `pytest -q` in the copy (~2 min). They currently all pass.

## What to check
For each decision З1–З8 (and the Ar two-contour model described in docs/assumptions.md item 30а and 34а), check that the code does what the decision says, and look for:
- math errors: signs, frames (image frame vs head/FH frame via alpha), working units vs mm (unit_per_mm), first-order formulas, the oblique projection for Ar, Gauss–Newton covariance, box constraints on g, tie-breaking, order-independence of the two contours of a pair;
- Monte-Carlo inconsistencies: what is sampled per draw (ω solutions with equal weight, g ~ U(0,1) when device unknown, h, D, central ray, asymmetry, sides), projection-error term per sample from total rotation, scale σ by class;
- reporting: flags/assumptions listed only when the parameter actually took part (deterministic vs Monte-Carlo-only), messages, schema validity of outputs (validate outputs against src/dentalceph/schema/ceph.schema.json on varied inputs);
- edge cases: no scale / class C, no pairs, one pair, ambiguous sides, Ar without Ba or RP or with ramus ∥ base, film photo with/without perspective correction, missing Po/Or (horizontal from SN), uncertain landmarks, tiny/huge rotation (>10°), determinism (same input → same JSON).
Prefer to confirm each suspected defect with a small script or a failing test in your copy. Generating inputs: `dentalceph.phantoms` (typical_tracing, bilateral_pairs, tracing_to_input) and `dentalceph.validation.phantom`.

Already known — do not report: (1) the projection-error term (Ahlqvist bands) over-covers angles built only from midline points in the coverage phantoms (≈98 %); (2) premolars, RP and MT have no asymmetry SD (an optional `asymmetry_sd_like` exists, default null); (3) the coverage run itself is being produced separately.

## Output
A list of findings, most severe first. For each: severity (serious / medium / minor), file:line, what is wrong, a concrete input or scenario that shows it (and what you observed), and a suggested fix. Then a short list of things you checked and found correct. Keep it under ~1500 words. Do not edit the original tree.
