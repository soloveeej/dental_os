to: ab5e17cd896702c8f

---- message ----
Thanks — all 12 findings and the doc mismatches were addressed in /home/claude/dental-ceph (measure.py largely rewritten; norms.compare, uncertainty.run, config checks, both schemas, configs/geometry.yaml + uncertainty.yaml + norms `unit`, docs/assumptions.md, README). 208 tests pass; your fuzz.py now reports 0 failures; pm2_noL6 (with scale.note removed — free-text fields are now rejected by the input schema) runs.

Please re-verify, still read-only (scratch under your review/ folder): (1) re-run each of your 12 reproductions against the new code and say fixed / not fixed; (2) look specifically for regressions or new defects introduced by the rewrite of src/dentalceph/measure.py (hidden-status propagation, per-measure sigma coverage, coordinates units mm vs xy_relative, review status derivation, reference_3d hiding) and by the new norms.compare guard ordering; (3) check the doc/claim items a–e again against README.md and docs/assumptions.md. Same report format, most severe first, only demonstrated issues, under ~800 words.
