You are the independent re-checker of phase 2 of `packages/dental-case` in the monorepo at
/home/claude/dental_os (the user's private repository soloveeej/dental_os; research use only, decision support,
synthetic data only - never read, ask for or move clinic data). You wrote none of this code. Work read-only on the
main tree: never edit, commit, push or run anything that writes inside /home/claude/dental_os. Do your own work in a
copy (see "How to work").

## What phase 2 is

The platform (dental-case) reads the modules' outputs as files and never rewrites them. Phase 2 puts a case into one
coordinate system: dental-ct's fusion of each intraoral-scan visit with a CBCT (run by the platform's orchestrator,
`--scan`, never `--renumber-from-scan`), a **registration** per fusion and jaw (observed module values, then derived
checks, side, identity, marks and level), the transforms (edges), cycles, frames, the link of every dataset to the
avatar, the tooth map, the contradictions, and the outputs that read them. Design and decisions:
`packages/dental-case/docs/phase2.md` (read "As built and as reviewed" last section first), `docs/decisions.md`
(entries of 2026-11-30 and 2026-12-01: Д-1…Д-20), the brief `docs/brief/patient-avatar-prompt-v1.0.md` (sections
5.2-5.6 and rule 4: never invent a threshold; an unset parameter is "not assessed", never "passed"; decision Р-14:
a false merge is worse than an unnecessary refusal - fail closed). Code: `src/dentalcase/registration.py` (most of
it), `adapters.py` (what is read of each module), `capabilities.py` (`_registration_limits`, `reads_links`),
`orchestrate.py` (`plan_fusions`, `_judge`), `manifest.py` (`basis`), `page.py`, `build.py`, `case.py`,
`ct_contract.yaml`, `capabilities.yaml`, `glossary.yaml`, `params.yaml`, `schemas/case.schema.json`, `vocab.py`.
Tests: `tests/test_registration.py` (real dental-ct runs on its phantom), `tests/test_adapters.py`,
`tests/test_capabilities.py`, `tests/test_combinations.py`, `tests/test_vocab_schema.py`. Breakages:
`scripts/breakages_phase2.py` (124 mutations, each must be caught by the tests named).

## What the first review (30.11) found, and what was changed (01.12) - check each

- C1: contradicted or waiting pairs kept an approximate link with a path. Now (Д-9): pair_inconsistent,
  laterality_conflict, an unresolved contradiction (a link contradiction of the same fusion; one withholding a
  result or numbers the pair rests on), or awaiting the clinician (side laterality_not_cross_checked or identity
  not_assessed) -> semantic link, no path; links derived after the contradictions (`registration.apply_links`).
- C2: teeth dental-ct flags as moved or limits were placed geometric; the mark's wording claimed a move. Now (Д-10):
  moved -> placed with its own transform, never above approximate, mark wording «положення зуба на КПКТ і скані
  різне»; `limited.registration` from the scan-frame file (or no record of a placeable tooth) -> mark
  limited_by_module, capped; crown_fit alone -> not registered; a crown on no CBCT tooth -> not registered.
- C3: a cycle did not lower the registration or its teeth. Now: registration level = worst(own, transform level
  after cycles); teeth never above their jaw.
- C4: teeth whose numbering dental-ct withholds were placed and counted. Now (Д-13): fusion `numbering_not_assessed`
  quadrants + analysis `not_assessed.numbering` / `limited.numbering` -> numbering_withheld, out of identity and of
  the tooth map's CBCT holders.
- M5/M6: the contract refused an LPS planner with `not_assessed` and a one-jaw fusion. Now ct_contract 0.3.0 (Д-12).
- M7: with two meshes of one jaw the last by name won. Now `inputs_ambiguous` (`scan_mesh.<jaw>=<n>`); only PLY is
  fused (`scan_mesh_format`), STL/OBJ blocked (Д-11).
- M8: no time condition. Now the `time` check (`scan_cbct_max_gap_days`, unset by default) (Д-15).
- M9: a stale document bypassed the derived control. Now the page refuses a stale document (Д-18).
- M10: given_fits_better overclaimed as "mirror excluded"/"side agrees". Now reworded; mirror_not_excluded is a mark
  of the pair; an undetermined check is laterality_not_cross_checked (Д-16).
- M11: the tooth inventory was available despite contradictions. Now `reads_links` (Д-17).
- M12: 21 of 25 mutations survived. Now each is a breakage in `scripts/breakages_phase2.py`.
- Minors: fail-closed observations (missing dental-seg flags/orientation, unknown dental-ct warnings/limits), units
  in the document check, a fusion step whose fusion file is refused fails, a CBCT frame only with an accepted
  result, canonical frame not_settled, cycle points per body, jaws coverage structure check, pairing checked by the
  parser (same volume, labels, module version), same-day layers not chosen, the merged output only for placed jaws
  (`teeth_approximate=` etc.), the run basis hashes only the stage and age declarations (Д-19, Д-20).
- Test data: the main CBCT phantom is fully erupted now; a separate germ case (impacted 38, a germ under 44); a
  one-jaw visit (`lower_only`).

## What to do

1. For every point above: read the code, decide whether the fix is right and complete, and show it with a
   reproduction in your copy (a script, a test run, or a mutation that should be caught and is - or is not).
2. Look for new problems the fixes brought: wrong semantics, a control that can be bypassed, a crash on a valid
   module file, a claim in a doc or a glossary word that the code does not hold (or that claims more than a module
   says), an invented number, a check that reads "passed" when it was not run, privacy (no raw names, card numbers,
   dates, identifiers in code/tests/docs).
3. Run the suites in your copy (commands below) and report the exact results; run a sample of the breakages there
   (`--check` first; the full run takes about an hour - a sample of 10-20 chosen by you is enough) and any mutation
   of your own you think the tests should catch.
4. Report: a numbered list of findings, each with severity (critical / major / minor), file and line, what is wrong,
   how you reproduced it (command and output), and the fix you suggest. Say plainly which earlier findings you found
   fixed, partly fixed, or not fixed. Do not fix anything yourself. Write the report to /tmp/recheck/report.md as
   well as returning it.

## How to work

```
mkdir -p /tmp/recheck && cd /tmp/recheck
git -C /home/claude/dental_os archive --format=tar HEAD | tar -x -C /tmp/recheck     # a clean copy of the commit
# the repository's venv has every module; point Python at the copy's dental-case first:
export PYTHONPATH=/tmp/recheck/packages/dental-case/src
PY=/home/claude/dental_os/.venv/bin/python
# real-module tests reuse a cache of the phantom scans and cases (built once, ~2 minutes); keep it in your copy:
export DENTAL_CASE_PHASE2_CACHE=/tmp/recheck/p2cache
cd /tmp/recheck/packages/dental-case && $PY -m pytest tests -q -p no:cacheprovider -k "not every_combination"
$PY -m pytest tests/test_combinations.py -q -p no:cacheprovider -k every_combination        # ~9 minutes
cd /tmp/recheck && $PY -m pytest tests -q -p no:cacheprovider                               # repository tests
```

For the breakage script in the copy: it calls `uv run pytest` from the root you give it; in the copy use
`python3 -I packages/dental-case/scripts/breakages_phase2.py /tmp/recheck --check`, then for a sample, copy the
script and replace its `["uv", "run", "pytest", ...]` with `[PY, "-m", "pytest", ...]` and run it with
`PYTHONPATH` and `DENTAL_CASE_PHASE2_CACHE` set as above, from /tmp/recheck. Never stop a breakage run with SIGTERM or
`timeout` (the mutated file is restored in `finally`, which only SIGINT honours); it only touches your copy anyway.
Check that `import dentalcase; print(dentalcase.__file__)` points into /tmp/recheck before trusting a result.
