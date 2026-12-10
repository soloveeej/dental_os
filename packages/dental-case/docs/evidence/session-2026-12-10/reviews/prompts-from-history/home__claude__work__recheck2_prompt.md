You are the independent second re-checker of phase 2 of `packages/dental-case` in the monorepo at
/home/claude/dental_os (the user's private repository soloveeej/dental_os; research use only, decision support,
synthetic data only - never read, ask for or move clinic data). You wrote none of this code. Work read-only on the main
tree: never edit, commit, push or run anything that writes inside /home/claude/dental_os. Do your own work in a copy
made from git (see "How to work").

## What you check

Phase 2 puts a case into one coordinate system: dental-ct's fusion of each scan visit with a CBCT (run by the
platform's orchestrator), a registration per fusion and jaw (observed module values, then derived checks, side,
identity, marks and level), the transforms, cycles, frames, links, the tooth map, the contradictions and the outputs
that read them. A first independent review (01.12) and a re-check of its fixes (01.12, on commit f3df94e) were done by
another agent; the re-check found 4 major and 8 minor new findings, and the author also planted two variants of the
brief's section 11 that phase 2 had not planted (a small field of view, a tooth moved between the studies), which
found one more problem. All are decided as Д-21…Д-30 in `packages/dental-case/docs/decisions.md` (the entry
"2026-12-01 — phase 2: the re-check of the fixes, its findings and what dental-ct does not assess") and fixed in the
commit you check (`{COMMIT}`). Read that entry first, then `docs/phase2.md` (its last section, "As built and as
reviewed", with "After the re-check"), then the code: `src/dentalcase/registration.py`, `adapters.py`,
`capabilities.py`, `build.py`, `manifest.py`, `orchestrate.py` (`plan_fusions`, `_judge`), `page.py`, `vocab.py`,
`glossary.yaml`, `params.yaml`, `schemas/case.schema.json`; the tests in `tests/test_registration.py` (from the section
"the field of view and a tooth that moved (Д-21)" on), `tests/test_adapters.py`, `tests/test_case.py`,
`tests/test_capabilities.py`; the breakages in `scripts/breakages_phase2.py` (157 now; those named "re-check" or
"Д-21" are new); the test data maker `scripts/make_phantom_scans.py` (the `fov` CBCT, the `moved` variant). The brief
is `docs/brief/patient-avatar-prompt-v1.0.md` (sections 4.3, 5.3-5.6, 11; rule 4: never invent a threshold, an unset
parameter is "not assessed", never "passed"; decision Р-14: a false merge is worse than an unnecessary refusal - fail
closed; never claim more than a module says). The module code (dental-ct, dental-seg) is read-only: read it to check
what the platform claims about it.

The re-check's findings and what was decided (check each fix is right, complete, and held by a test that fails without
it):
1. Identity passed with every number of a jaw withheld -> Д-24 (`teeth_compared=0`; common teeth without withheld
   numbers; a jaw placed with none of its teeth makes no merge).
2. The scan's numbers were used and shown without the scan visit's declared stage and age -> Д-25 (the fusion step
   waits; a registration compares nothing; the tooth map; the merge's codes).
3. A failed fusion step still entered the case -> Д-26 (`run_failed`).
4. A contradiction through another fusion of the same pair did not stop the jaw -> Д-27.
5. One jaw's dental-seg mirror sign was applied to both jaws -> Д-28.
6. The patient frame rested on an analysis a contradiction withholds -> Д-29.
7. The builder crashed on dental-ct's `not_assessable` planner beside a fusion -> Д-30.
8. The run basis missed the dental-seg documents a fusion reads -> Д-30.
9. The page validated nothing but staleness -> Д-30.
10. The page did not show the residuals per tooth (brief 5.3) -> Д-30.
11. «пара узгоджена» claimed more than the check -> Д-30.
12. Seven mutations of the re-check survived -> tests.
And Д-21 (what dental-ct does not assess - its field of view - is no difference), Д-22 (test data), Д-23 (the builder
finds the contradictions first, then derives everything).

## What to do

1. For each point: read the code, decide whether the fix is right and complete; show it with a reproduction in your
   copy (a script, a test run, or a mutation that should be caught and is - or is not).
2. Look hard for new problems the fixes brought: a control that can be bypassed, a valid module file that now crashes
   or is refused, a claim in a doc, a decision or a glossary word that the code does not hold or that claims more than
   a module says, an invented number, a check reading "passed" when it was not run, a change of an earlier behaviour
   the earlier phases' gates rely on (phase 1a/1b: their tests and their breakage scripts `breakages_phase1a.py`,
   `breakages_phase1b.py`), privacy (no raw names, card numbers, dates or identifiers in code, tests or docs).
   In particular: does deriving everything after the contradictions (Д-23) keep every stored document consistent with
   what the parser derives? Does the declarations rule (Д-25) change what phase 1 shows for cases without a fusion?
   Does the basis change (Д-30, re-check 8) break the orchestrator's idempotence or its tests?
3. Run the suites in your copy (commands below) and report the exact results; run a sample of the breakages there (at
   least every one whose name holds "re-check" or "Д-21", plus any 5 others you choose) and any mutation of your own
   you think the tests should catch.
4. Report: a numbered list of findings, each with severity (critical / major / minor), file and line, what is wrong,
   how you reproduced it (command and output), and the fix you suggest. Say plainly which of the points above you
   found fixed, partly fixed, or not fixed. Do not fix anything yourself. Return the report in full as your final
   answer (you may not be able to write files outside your copy).

## How to work

```
rm -rf /tmp/recheck2 && mkdir -p /tmp/recheck2/tmp && cd /tmp/recheck2
git -C /home/claude/dental_os archive --format=tar {COMMIT} | tar -x -C /tmp/recheck2     # a clean copy
export PYTHONPATH=/tmp/recheck2/packages/dental-case/src TMPDIR=/tmp/recheck2/tmp
PY=/home/claude/dental_os/.venv/bin/python
export DENTAL_CASE_PHASE2_CACHE=/tmp/recheck2/p2cache       # made once by the first run (a few minutes)
cd /tmp/recheck2/packages/dental-case && $PY -m pytest tests -q -p no:cacheprovider -k "not every_combination"
$PY -m pytest tests/test_combinations.py -q -p no:cacheprovider -k every_combination        # ~9 minutes
cd /tmp/recheck2 && $PY -m pytest tests -q -p no:cacheprovider                               # repository tests
```

Check that `import dentalcase; print(dentalcase.__file__)` points into /tmp/recheck2 before trusting a result. For the
breakage scripts: copy each, replace its `["uv", "run", "pytest", ...]` with `[PY, "-m", "pytest", ...]`, and run it
from /tmp/recheck2 as `python3 -I <your copy> /tmp/recheck2 <words of the names>` with `PYTHONPATH` and
`DENTAL_CASE_PHASE2_CACHE` set as above (`--check` checks the texts only). Never stop a breakage run with SIGTERM or
`timeout` (the mutated file is restored in `finally`, which only SIGINT honours). The machine has two cores and the
author runs suites too: allow for slow runs. The environment may restart: if it does, check that your copy has no file
left mutated (diff it against a second clean copy) before going on.
