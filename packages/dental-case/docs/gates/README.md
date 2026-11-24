# Gates

Every phase of the brief (section 12) ends with a gate: the user's confirmation, after an independent review by a
separate agent that did not write the code (brief, section 11). A gate record is `phase-<n>.md` in this folder:
criterion → evidence (command, output, file) → status. Numbers in the criteria are parameters the user approves
(`[PARAM]`); a check that was not run is "not run".

Criteria approved with step 0b on 25.11.2026 (`docs/phase0/step0b.md`, section 8):

| Phase | Gate criteria |
| --- | --- |
| 1a | Case schema and parser; five adapters on the modules' own examples; the status table complete; all 63 combinations × sub-variant rows give a valid case; synthetic generator with every variant; privacy guard; profile test; independent review |
| 1b | Intake report: no file disappears (a test for every file type); the orchestrator is idempotent (run twice → the same case); PLT-RUN-02…04 with deliberate breakages; a page shows what is there with its statuses, without network |
| 2 | Synthetic: every planted substitution, mirroring, stale and undated study is caught — "at most k misses out of n" [PARAM], with decision Р-14; registration error at known points ≤ [PARAM] mm; the list of deliberate breakages "N of N" |
| 3 | Every layer in 3D is a reference data set or geometric; the modules' caveats on every screen; the confirmation queue holds every confirmation the modules wait for; a formative check with the user at the workstation |
| 4 | Scale: a wrong scale of the synthetic head is caught; registration on synthetic data with a known transform ≤ [PARAM] mm; the user's own test scans — on the user's decision |
| 5 | For every lens: an approved specification; every question of the lens is a finding or "not assessed" with a reason; no thresholds of its own |
| 6 | Verified norms; the target as parameters; the input contract of block 3; display rules with tests |
| 7 | Roles with a role × operation test; patient mode; uk/en reports from the case document; the hazard register closed; the first run on real cases (Р-12) |
