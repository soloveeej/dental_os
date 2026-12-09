to: a3027f84366beca17

---- message ----
Thank you — all findings accepted. Fixes are in the repo now (still: don't edit it; a full pytest run is going in the background, so only small scripts / targeted tests):
- M1: the mixture now groups prior draws by the visible contour (`st_["prior_group"] = +1 if visible_posterior else −1`, bilateral.py Mixture.displacements); `uncertainty.prior_weights` groups by it and reports `p_visible_posterior`, `p_visible_posterior_without_prior`, `ess_with_prior`, `se_p_visible_posterior` (the old p_side keys are gone).
- m2: М1 flag only when both rules choose a side and they differ (`i_sel is not None`).
- m3: the prior is attached (and its flags/message/assumption emitted, incl. `ar_prior_unavailable`) only after the safeguard, with the limit, unmarked, and `rot_known`.
- m4: `log_density` without Co now includes −log r (polar area element) and −2·log|S–Ba| in both forms.
- m5: see the new report fields (precision shown, rounds criterion unchanged).
- m6: (a) `pull` rows now also carry the signed error of the 95 % interval centre (`mean_ci_centre`); (b) new variants 44 (=32 with uniform prior + К1) and 45 (=42 uniform + К1); (c) coverage with no `--variants` skips the prior variants when no prior file exists; (d) new groups `ar_single_co_pair` / `ar_single_no_co_pair` in the prior tables; (e) config.py `_hash_files` skips `priors/`, the prior file in use is added to the hash in `load_config`.
- m7: per-record bounds on ar_x, θ and |Co−Ar|/|S−Ba| (bad Co dropped, listed in `checks.co_dropped`), median check `co_ar`; the synthetic prior file regenerated; `co_like` removed.
- m8: `mx_` over the possible sides.
New tests are in tests/test_decisions_m.py (19 pass), incl. your one-pair scenario.
Please re-run your exp_side_partition.py / exp_mixing.py (and anything else you think is needed) against the fixed code and tell me whether each finding is fixed, plus anything new the fixes introduced. Keep the report short (≤ 400 words).
