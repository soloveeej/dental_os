to: ad9705e61c4a43348

---- message ----
Thank you for the review. Every one of your 12 findings has been worked on; please re-check the fixes, the same way as before: read-only, independent, looking for what is still wrong or newly broken.

IMPORTANT: work on the snapshot /tmp/recheck (a copy of the working tree, without .venv; make your own venv there with `uv sync --all-packages` if you need to run anything). Do NOT read the live tree /home/claude/dental_os for code during the next ~20 minutes: the phase-1a breakage script is mutating its sources in place there. Do not edit anything under /home/claude/dental_os.

Where to look (all under packages/dental-case unless noted):
- docs/gates/phase-1b.md — the gate record; its table "Independent review … and what was done" says, finding by finding, what was changed (placeholders like BREAKAGES_TABLE / RECHECK_DETAIL are still to be filled).
- docs/decisions.md — last entry: the changes, ЗК-18 (a request to the dental-ct chat for a record check before analysis), proposals П-8…П-15.
- docs/phase1b.md (rewritten), docs/requirements.csv, docs/hazards.csv, docs/hazards-inherited.csv (scripts/make_inherited_hazards.py).
- Code: src/dentalcase/intake.py (additive batches, anonymiser-name mark, jaw roles, confirmed answers, case-id and folder checks), declare.py (stage per study, refresh), manifest.py (basis over inputs + clinic marks + declarations, read_state check, refresh), orchestrate.py (clinic marks stop every CBCT, post-run phantom_held check, option whitelist guard, retire work folders, messages with paths replaced, results_not_accepted, module version in the key, flock locks), locks.py, build.py (flock, verify checks the manifest), capabilities.py and schemas/case.schema.json (dentition_stage per study, case document 0.2.0), page.py (view_case, outdated-case refusal, headings, intake reasons in words), roles.py, glossary.yaml (46 proposed terms).
- Tests: tests/test_orchestrate.py (incl. a real-module test with another phantom's record), test_intake.py, test_declare.py, test_capabilities.py, test_page.py, test_build.py; repository root tests/test_case_contracts.py (two new contract tests: dental-ct parser modes/options, dental-seg scan ids).
- Breakages: scripts/breakages_phase1b.py now has 43 mutations; on the final code all 43 were caught (I ran it on the live tree; you need not rerun it — if you do, only on your snapshot, with a word filter).

What I would most like you to check:
1. Finding 1: can a clinic volume still reach a result in the case, or reach dental-ct before any block, in a way the documents do not state as the remaining limit? Is the post-run check (orchestrate.phantom_held) sound against dental-ct's real output, and is the limit stated honestly (phase1b.md §3, hazards PLT-H18, decisions ЗК-18)?
2. Finding 2: the additive intake — counters, groups of module outputs across batches, re-answering earlier questions (moving pending files), duplicates across batches, the mapping. Any way to lose, overwrite or misplace a file now?
3. Findings 3 and 5: the refresh after intake/declare/run and the per-study stage through build, capabilities (contradictions, withheld numbers), the orchestrator and the schema. Anything still reading one stage for the case, or a stale case shown as current?
4. Any regression the fixes introduced (e.g. the lock change, the new basis, results_not_accepted kept as settled, the guard whitelist versus the commands actually built).
5. Whether the gate record, requirements and hazards now claim anything that is not true or not tested.

Report as before: numbered findings, severity, file:line, a concrete failure scenario, CONFIRMED/PLAUSIBLE, and for each of the original 12 a one-line verdict (fixed / partly / not fixed). Under about 1200 words.
