# Re-check of phase 5's review fixes (dental_os, «Цифровий пацієнт», packages/dental-case + apps/patient-viewer)

You are an independent re-checker. A first reviewer (another agent) reviewed phase 5 (the finding record and the
lenses: the framework and lens 1, general orthodontics with the inventory of teeth) and found 20 findings, R5-01…R5-20
(its summary: /tmp/recheck5_scratch/review5_report.md). The developer fixed them. Your job: verify each finding is
really fixed and held by a test, and look for NEW defects the fixes introduced or the review missed - especially
anything that could show a number that should be hidden, hide a reason, invent a threshold, read a module's value
the module did not give, join teeth of two modules by a bare number, or break the page.

## Where
- Your copy: /tmp/recheck5 - a git clone of the repository at commit 5fbd444 with the phase 5 changes UNCOMMITTED in
  it (`git -C /tmp/recheck5 status`, `git -C /tmp/recheck5 diff 5fbd444` and the untracked files show everything of
  phase 5). Work ONLY in /tmp/recheck5 and /tmp/recheck5_scratch. NEVER touch /home/claude/dental_os (the developer's
  working tree) or any other /tmp folder. Restore any file you break in your copy (compare with
  /tmp/recheck5_scratch/pristine.sha256 at the end: `cd /tmp/recheck5 && sha256sum -c /tmp/recheck5_scratch/pristine.sha256 --quiet`).
- Python: /home/claude/dental_os/.venv/bin/python (the workspace venv). Run code of YOUR copy with
  `PYTHONPATH=/tmp/recheck5/packages/dental-case/src:/tmp/recheck5/packages/dental-face/src` and
  `DENTAL_CASE_PHASE2_CACHE=/tmp/recheck5_cache` (a copy of the synthetic scans/cases cache; tests rebuild what they
  need from it). Example:
  `cd /tmp/recheck5 && PYTHONPATH=... DENTAL_CASE_PHASE2_CACHE=/tmp/recheck5_cache /home/claude/dental_os/.venv/bin/python -m pytest packages/dental-case/tests/test_lenses.py -q -p no:cacheprovider --basetemp=/tmp/recheck5_scratch/pt`
  Check once that `dentalcase` imports from /tmp/recheck5 (print `dentalcase.__file__`).
- The browser tests (apps/patient-viewer/tests/test_in_browser.py) need the system python with Playwright:
  `/usr/local/bin/python3` is what browser_check.py runs under; run the three lens tests by node id only
  (`-k lens`): about 15 minutes in all. Never the whole browser file.
- The machine has 2 cores, ~8 GB RAM and little disk; two other long test runs are going on. Do NOT run the full
  dental-case suite (it takes 20+ minutes and ~9 GB of temp); run the test files you need. Keep your --basetemp under
  /tmp/recheck5_scratch and delete it when done. A Bash call times out at 120 s: run long things in the background
  with their output to a file and poll with `sleep` of at most 90 s per call.

## Read first
- /tmp/recheck5/CLAUDE.md (the repository's rules: privacy rule 4, never invent thresholds - rule 6), then
  /tmp/recheck5/packages/dental-case/docs/brief/patient-avatar-prompt-v1.0.md sections 5 (5.1-5.8) and 6 (the lenses),
  /tmp/recheck5/packages/dental-case/docs/phase5.md (design; section 8 = as built), docs/lenses/orthodontics.md,
  and the phase 5 decisions Д-140…Д-162 (they are not yet in docs/decisions.md: read /tmp/recheck5_scratch/decisions_phase5.md).
- The code: src/dentalcase/findings.py, findings.yaml, lenses/__init__.py, lenses/orthodontics.yaml, adapters.py
  (the findings part near `FD.extract`), build.py (findings), case.py (_finding_problems), review.py (lens_entry),
  serve.py (/api/lenses), schemas/case.schema.json ($defs.finding), glossary.yaml (lens_* terms);
  apps/patient-viewer/web/viewer.js (chooseLens, findingText, lensDay, byResult, inventoryRows, renderLens, the
  decisions pane), apps/patient-viewer/tests/browser_check.py and test_in_browser.py (the lens tests);
  tests: test_findings.py, test_lenses.py, test_serve.py (lens tests); scripts/breakages_phase5.py (156 deliberate
  breakages, not yet run on this tree - you may run a few of yours, in YOUR copy only).
- The module fixtures: packages/dental-case/tests/data/modules/<module>/... (dental-ct research/clinical/small_field/
  blocked; dental-ceph adult; dental-seg scans; dental-photo mvp-case-example.json; dental-tmj-mri).

## What to check (at least)
1. Each of R5-01…R5-20: fixed as the decisions say? Held by a test that fails when the fix is removed? Try removing
   the fix in your copy (a breakage) and run the test that should catch it; restore. Report each as FIXED / PARTLY /
   NOT FIXED with evidence (commands and outputs).
2. New defects: the inventory per result (rows, placements by registrations, unnumbered teeth, missing_not_assessed,
   no_result); the declarations gate (needs_declarations sources and the per-tooth gate of other sources); the
   occlusal gate; dental-ct marks (not_assessed / limited, verdict results only while enabled, list/table results,
   unknown states refused); the draft list (source 1 only when the module enables the verdict AND its result holds;
   rules approved/none_approved; entries with withheld/blocked); the findings check before the case is built
   (`findings.problems`); privacy of categories and codes (dates in words, names, card-like numbers, in values,
   codes, verdict words, evidence); the page (lazy lens loading, evidence of an entry only after the lens is shown,
   every new word in the glossary, no "[object" text, the withheld date, the not-validated marks, revoke via the
   lens tab, no markup injection through module words).
3. Anything the brief requires of a lens that is still missing (sections 5.5-5.7, 6), and any claim in phase5.md
   section 8, orthodontics.md, the decisions draft, requirements.csv (PLT-LENS-01..03, PLT-INV-01, PLT-FIND-01) or
   hazards.csv (PLT-H02, H04, H05, H06, H13, H14, H15, H17) that does not hold.

## Report
Write /tmp/recheck5_scratch/REPORT.md: first a table of R5-01…R5-20 (FIXED / PARTLY / NOT FIXED, one line of
evidence each); then NEW findings as RC5-01, RC5-02, … each with severity (critical / major / minor), the exact file
and line, a reproduction (command + output, in your copy), and the fix you suggest; then the breakages you tried and
whether they were caught. Be concrete; do not pad; say plainly what you did not check. Your hand-back message: the
counts and the critical/major findings in a few lines - the full text is in REPORT.md.
