description: Review Ж1–Ж5 implementation
run_in_background: True
subagent_type: general-purpose

---- prompt ----
You are reviewing new code in a Python package for clinical decision support in orthodontics (lateral cephalogram analysis). The package is at /home/claude/dental-ceph (installed in editable mode; run tests with `cd /home/claude/dental-ceph && python3 -m pytest -q -p no:cacheprovider`). Do NOT edit anything under /home/claude/dental-ceph — if you want to experiment, copy it to /tmp/claude-0/-home-claude/f9781be3-7903-530f-b662-2d4b2f3e22c5/scratchpad/review_copy and work there (set PYTHONPATH to that copy's src).

What changed: the clinician gave five decisions (Ж1–Ж5) about double contours of bilateral skull structures, head rotation, central-ray position, scale checks and pixel aspect. The decisions text (Ukrainian) is the authoritative spec: /mnt/user-data/attachments/f9781be3-7903-530f-b662-2d4b2f3e22c5/c42eee92-attachment.txt. Read it fully first. Earlier rule "B6" (still in force): for a structure with two contours, the working point is the midpoint, and in the Monte-Carlo σ = ½·|residual| along the doubling direction.

Code to review (read all of it):
- src/dentalceph/geometry/doubling.py — geometric doubling 2h·(g⊙r)/D, ear-rod similarity centre, analyse_pair, fit_rotation (vectorised alternating least squares over all sign combinations, with "hypotheses" weighted by exp(−Δχ²/2)).
- src/dentalceph/bilateral.py — projection (g, D, central ray = Po + offset in FH frame), half-width priors h (incl. premolar interpolation), per-case analysis (doubling block, rotation block, B6 covariances, the two-point mixture for single contours incl. the Ar tangent rule), Mixture.displacements for Monte-Carlo.
- src/dentalceph/measure.py — especially frame_from_input, _scale_kind, _u1_usable, _rough_scale, the scale-check block (Ж4), the no-z rules for film photo / metadata conflict (Ж5), working units & covariance conversion for the Monte-Carlo without a trusted scale, the call into bilateral.analyse, assumptions (in_use flags + _extra_assumptions).
- src/dentalceph/uncertainty.py — run() with mixture and aspect jitter.
- configs/geometry.yaml, configs/uncertainty.yaml, src/dentalceph/config.py (_check_geometry), schemas in src/dentalceph/schema/, phantoms.bilateral_pairs.
- Tests: tests/test_doubling.py, tests/test_scale_zh.py, plus updated tests in tests/test_uncertainty.py, test_review_findings.py, test_audit_30_10.py. docs/assumptions.md describes intended behaviour (sections on scale, aspect, doubling, uncertainty).

What I want from you: find real defects — places where the code does not do what the decisions text (or docs/assumptions.md) says, math/sign/frame errors (image frame vs FH head frame, mm vs relative working units, mirrored images, pixel y pointing down), wrong units in the Monte-Carlo without a trusted scale, cases that crash or produce NaN/inconsistent JSON, assumptions listed when not used (or used but not listed), flags/messages that contradict the numbers, and tests that would pass even if the behaviour were wrong. Also check the numeric claims in the decisions text that the code should reproduce (e.g. the Ж3 table of half-doubling at ψ = 5°, the ear-rod formula, "an error of c of 3 mm changes Go's expected doubling by ~6 %").

For each finding give: file:line, what is wrong, a concrete input/scenario that shows it (ideally a few lines of Python you actually ran and its output), and severity (high = wrong clinical number or crash; medium = wrong flag/assumption/report; low = cosmetic). Verify each finding by running code before reporting it; drop anything you cannot confirm or label it clearly as "unverified". Do not report style preferences. Keep the final report under ~800 words, findings ranked most severe first.
