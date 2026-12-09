to: a1cd43b34c10d37a0

---- message ----
Third, short check: the fixes for your N1–N6 — please verify them cold, keeping CPU use minimal (a coverage run uses both cores for ~2 more hours: single test files only, ≤ 50 phantoms, samples ≤ 500, one process).

Copy: /tmp/claude-0/-home-claude/f9781be3-7903-530f-b662-2d4b2f3e22c5/scratchpad/review_o3/dental-ceph (work only there and in review_o3/work/; common.py there points at it). Diff against review_o2/dental-ceph. Tests: tests/test_decisions_o.py, section «огляд О2» at the end (+ the updated «огляд О» tests).

What changed (bilateral.py «огляд О2», measure.py, prior_journal.py, validation.py text, schema):
- N1: p_label = Φ(−|Δ_FH|/σ), σ = sqrt(cov_c_head[0,0]) (the contour errors of the separation, head frame, x along FH), stored per pair as info["cov_c_head"]; P(other) = p_label·(1 − p_mapping) + (1 − p_label)·p_mapping; the message says which reason dominates; the Monte-Carlo flips the drawn side with p_label.
- N2: p_mapping = the mean over MARK_SIDE_DRAWS = 4000 draws (fixed seed 20261103, like the rotation summary) of P(other | draw) — proj.sample, omega_model.sample (solutions with covariances / tie), h from its prior, llr with cov_e per draw (contours + asymmetry); p_mapping_point_estimates kept for comparison. The gate (≥ other_side_min_probability → mark not used) is on that P(other). And the rule of Н5 for a used mark: bilateral now makes a side_ambiguous_candidate with rule "marked" (det_shift_alt = the other candidate), and measure takes the Monte-Carlo's weighted share (1 − p_visible_posterior for the posterior visible contour) when the MC ran, else the mark's P(other); ≥ threshold → the other candidate's values, ar_side_ambiguous, one message «значення — за позначкою Л6 …». Note: what the MC shares measure is the NAME (the midpoint's side of the found contour along the base), which at small ψ is uncertain even with the physical side known — so the gate (physical side) and the display (name share) are deliberately different quantities; check whether that reasoning is sound.
- N3: _prior_check writes first_recorded_at (= recorded_at); write_case carries the earlier first_recorded_at over from the output it replaces; read_records orders by first_recorded_at, content from the latest recorded_at.
- N4: the doc text softened; the «wrong» criterion itself unchanged (decided in review Н).
- N5: _marked_side uses cov_draw (= cov_e) per draw, not cov_sep.
- N6: documented (sign → no journal; recorded_at differs between runs).

Please check especially: correctness of the mini Monte-Carlo vs the real one (units: half in mm = h·(g·r/d + ω_img), r = (mid − c)/kd; ω head → image), the combination formula, that unmarked outputs are byte-identical to review_o2's copy except version fields (the configs are unchanged, so the hash and seeds are the same — a few phantoms suffice), and the N2 display path (flags, message, values_if_other_side, side_probability, the journal unaffected). Report as before, short: findings ranked with evidence, then what you found correct.
