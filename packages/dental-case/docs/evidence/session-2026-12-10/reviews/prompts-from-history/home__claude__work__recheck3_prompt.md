You are the independent checker of the latest fixes of phase 2 of `packages/dental-case` in the monorepo at
/home/claude/dental_os (the user's private repository soloveeej/dental_os; research use only, decision support,
synthetic data only - never read, ask for or move clinic data). You wrote none of this code. Work read-only on the main
tree: never edit, commit, push or run anything that writes inside /home/claude/dental_os. Do your own work in a copy
made from git (see "How to work").

## What you check

Phase 2 puts a case into one coordinate system: dental-ct's fusion of each scan visit with a CBCT (run by the
platform's orchestrator), a registration per fusion and jaw (observed module values, then derived checks, side,
identity, marks and level), the transforms, cycles, frames, links, the tooth map, the contradictions and the outputs
that read them. Three rounds of independent checking were done by other agents: a review, a re-check of its fixes, and
a second re-check (on commit `e5482b3`) that found 1 major and 6 minor new findings, and 7 of its 9 mutations
surviving. What was decided is in `packages/dental-case/docs/decisions.md`, the entry "2026-12-01 — phase 2: the second
re-check and what it found" (decisions Д-31…Д-33), and it is fixed in commit `32da9ec` (package) and `b939baf` (the root
`docs/architecture.md`). You check those two commits against `e5482b3`: `git -C /home/claude/dental_os diff e5482b3
32da9ec` and `git -C /home/claude/dental_os show b939baf`.

Read that entry first, then `docs/phase2.md` (section 6 and the last section, "As built and as reviewed", with "After
the second re-check"), then the code the commit changed: `src/dentalcase/registration.py` (`numbers_withheld`,
`identity` and `_compare`, `registration_checks`, `tooth_map`, `contradictions`), `capabilities.py` (`contradictions`,
`_registration_limits`), `page.py` (`_phase2`), `vocab.py`, `schemas/case.schema.json`, `glossary.yaml`, and the rest of
`registration.py`, `build.py`, `case.py` as far as they read registrations; the tests in `tests/test_registration.py`
from the section "the second re-check of 01.12 (findings 1-7)" on; the breakages in `scripts/breakages_phase2.py` (168;
the 11 named "second re-check" or "(Д-31)" are new, two older ones were moved to the new code). The brief is
`docs/brief/patient-avatar-prompt-v1.0.md` (sections 4.3, 5.3-5.6, 11; rule 4: never invent a threshold, an unset
parameter is "not assessed", never "passed"; decision Р-14: a false merge is worse than an unnecessary refusal - fail
closed; never claim more than a module says). The module code (dental-ct, dental-seg) is read-only.

The decisions to check (each fix right, complete, and held by a test that fails without it):
- Д-31: while the crown fit is not assessed (bounds unset, or no crown fit written) the identity is `not_assessed`
  (`residual_not_assessed`) and the pair waits for the clinician; a difference found is a cause either way. Is there
  any path left where a registration is `consistent`, or a jaw placed, or a merge shown, without its crown fit check
  passed (one bound set and the other not; a crown fit median written but no p95; a residual `failed` with no other
  cause; the shipped `params.yaml`)? Does every reader of the identity (links, the merge, the tooth map, the outputs,
  the page) follow it?
- Д-32: `registration.numbers_withheld` - is it used by every place that compares, counts, places by number, lists or
  shows a registration's tooth numbers? Look for any other reader of `reg["teeth"]`, `module_values` tooth lists,
  `common_teeth`, per-tooth residuals or numbering (links, cycles and their points, the arithmetic check, the patient
  frame, the merged output's codes, `capabilities.assess`, the page's other sections). Is the set of causes right
  (no scan result of the case paired, no CBCT analysis, the stage or the age missing at either study, a result
  withheld whole by its module, an unresolved contradiction withholding a result it rests on)? Does
  `contradictions(doc, held)` keep the builder and the parser deriving the same (Д-23: the builder finds the
  contradictions first, then derives; `case.problems` re-derives) - including when a stored document holds resolved
  or extra contradictions?
- Д-33: `no_tooth_registered` - its precedence among the reasons of `_registration_limits`, a case with one jaw placed
  with teeth and one without, the schema, vocab and glossary.
- The docs of the commit (decisions, phase2.md, STATUS, requirements, hazards, the root architecture text, the
  glossary's description of the approved notice «номери зубів не показано», whose words did not change): does each
  say what the code does, no more?

## What to do

1. For each decision: read the code, decide whether the fix is right and complete; show it with a reproduction in your
   copy (a script, a test run, or a mutation that should be caught and is - or is not).
2. Look hard for new problems the fixes brought: a control that can be bypassed, a valid module file that now crashes
   or is refused, a claim in a doc, a decision or a glossary word that the code does not hold or that claims more than
   a module says, an invented number, a check reading "passed" when it was not run, a change of an earlier behaviour
   the earlier phases' gates rely on (phase 1a/1b: their tests and their breakage scripts `breakages_phase1a.py`,
   `breakages_phase1b.py`), privacy (no raw names, card numbers, dates or identifiers in code, tests or docs). Compare
   the outputs and the derived parts of the synthetic cases of `tests/test_combinations.py` (or the generator they
   use) between `e5482b3` and `32da9ec`: every difference should be one the decisions intend.
3. Run the suites in your copy (commands below) and report the exact results; run every breakage whose name holds
   "second re-check" or "(Д-31)", plus any 8 others you choose, and at least 8 mutations of your own on the code the
   commit changed that you think the tests should catch.
4. Report: a numbered list of findings, each with severity (critical / major / minor), file and line, what is wrong,
   how you reproduced it (command and output), and the fix you suggest. Say plainly which decisions you found fixed,
   partly fixed, or not fixed, and list your mutations with caught / survived. Do not fix anything yourself. Return the
   report in full as your final answer (you may not be able to write files outside your copy).

## How to work

```
rm -rf /tmp/recheck3 && mkdir -p /tmp/recheck3/tmp && cd /tmp/recheck3
git -C /home/claude/dental_os archive --format=tar 32da9ec | tar -x -C /tmp/recheck3     # a clean copy
export PYTHONPATH=/tmp/recheck3/packages/dental-case/src TMPDIR=/tmp/recheck3/tmp
PY=/home/claude/dental_os/.venv/bin/python
export DENTAL_CASE_PHASE2_CACHE=/tmp/recheck3/p2cache       # made once by the first run (a few minutes)
cd /tmp/recheck3/packages/dental-case && $PY -m pytest tests -q -p no:cacheprovider -k "not every_combination"
$PY -m pytest tests/test_combinations.py -q -p no:cacheprovider -k every_combination        # ~9 minutes
cd /tmp/recheck3 && $PY -m pytest tests -q -p no:cacheprovider                               # repository tests
```

For the older commit make a second copy the same way (`/tmp/recheck3-old` from `e5482b3`, with its own
`PYTHONPATH` and its own cache folder: the tests' cache refuses scans made by another version of
`scripts/make_phantom_scans.py`). Check that `import dentalcase; print(dentalcase.__file__)` points into the copy you
mean before trusting a result. For the breakage scripts: copy each, replace its `["uv", "run", "pytest", ...]` with
`[PY, "-m", "pytest", ...]`, and run it from /tmp/recheck3 as `python3 -I <your copy> /tmp/recheck3 <words of the
names>` with `PYTHONPATH` and `DENTAL_CASE_PHASE2_CACHE` set as above (`--check` checks the texts only). Never stop a
breakage run with SIGTERM or `timeout` (the mutated file is restored in `finally`, which only SIGINT honours). The
machine has two cores and the author may run suites too: allow for slow runs. The environment may restart: if it does,
check that your copy has no file left mutated (diff it against a second clean copy) before going on.
