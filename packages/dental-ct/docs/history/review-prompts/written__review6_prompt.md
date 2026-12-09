You are an independent reviewer of one stage of fixes to the `dental-ct` package (CBCT analysis for an orthodontic
clinic). You did not write these changes. Your job is to find what is wrong, missing, untested or over-claimed —
not to praise. Report in English.

## What to review

- Worktree: `/home/claude/wt_s6` (branch `wip/dental-ct-stage6`, HEAD `<<HEAD>>`). The package is
  `/home/claude/wt_s6/packages/dental-ct`.
- The stage under review is ONLY `git -C /home/claude/wt_s6 diff <<BASE>>..HEAD` (<<NCOMMITS>> commits). Everything up
  to `<<BASE>>` belongs to earlier stages that other reviewers check; read it as context only.
- The audit the stage answers: `/mnt/user-data/attachments/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/faf95dfa-audit-dental-ct-2026-11-17.md`
  (Ukrainian). The findings this stage claims to address (line numbers in that file): P1-11 (l. 337, with section 8.2
  at l. 476 and step 7 of section 9 at l. 519: "section 8.2 empty on a repeat pass"), P3-05 (l. 387), P2-02 (l. 357),
  P2-03 (l. 359), P2-04 (l. 361), P2-05 (l. 363), P2-09 (l. 371), P3-04 (l. 386). P2-10 (l. 373), P2-13 (l. 379) and
  the rest of P3-07 (l. 389) are stated as decisions or later work, not code — check that the stage says so honestly.
- The stage's own record: `packages/dental-ct/docs/reviews/2026-11-25-audit-stage6.md` (what was changed, the
  author's mutants, the runs) and the README's state section (`packages/dental-ct/README.md`, "Стан", the "Етап 6"
  bullet). Every claim there is something to check.

Files the stage changes (see the diff for the full list): `configs/thresholds.yaml` (many new records and keys,
start values re-pinned in `src/dentalct/params.py` START_VALUES_SHA256), most modules of `src/dentalct` (numbers
read from the registry instead of literals), `params.py` (RESOLVED_VERDICTS with each verdict's comparison,
`unreachable_verdicts`, `check_config`, INSTALLED, config_dir), `analysis/bone.py` (the crowns' contact),
`analysis/teeth.py` (`closest_pairs`, root proximity), `analysis/structures.py` (closest point), `pyproject.toml`
(data-files), `src/dentalct/__init__.py` (new), `scripts/traceability.py` and `docs/ct-analysis/traceability-state.csv`
(new), tests `test_numbers_registered.py`, `test_v0_fixes.py`, `test_predict_slabs.py`, `test_metamorphic.py`,
`test_audit_17_11_verdicts.py`, `test_traceability.py`, `test_packaging.py`, and tests adjusted to the registry.

## Questions to answer

1. For each finding listed above: resolved / partly / not — with evidence (file:line, a command and its output).
   Does the fix do what the audit asked, or something narrower? Does any text (README, record, docstrings, notes in
   thresholds.yaml) claim more than the code does?
2. P1-11: make your own pass over `src/dentalct` (an AST walk of your own, not the stage's test) for numbers that
   change a result — floats, compared numbers, integer defaults and keyword arguments, and also positional integers
   and integer arithmetic, which the stage says its test does not see. Which decision numbers are still literals or
   hidden behind a `# numeric: <why>` marker whose reason is not true (a marker is allowed for units, formats,
   definitions, signs, geometric minima)? Is every new record `pending` with `source: verify` and its start value
   equal to v0's number? Do `dentalct check-config` and the tests' white lists (CONSTANTS, EXEMPT, DRAWING, NUMERICS,
   FORMATS, TRIVIAL) hide anything that decides a result?
3. The refactor claims the phantom's outputs are unchanged by moving numbers into the registry (11 files: research and
   clinical mode with a scan, without the phantom's record, a small field of view). Check it yourself where you can:
   e.g. `git archive` the tree before 6a (`<<BASE>>`) and the tip, run `dentalct phantom --scan` and
   `dentalct analyze` (see `packages/dental-case/scripts/make_module_fixtures.py` in `/home/claude/wt_land` for the
   exact commands) with each copy's `src` on PYTHONPATH, and compare the JSON (provenance's parameters and the
   configuration's sha256 excepted). The stage changes some outputs on purpose (P2-03: contact points, places of
   smallest distances, contact-to-crest, TAD distances, root-proximity heights): are those the only differences?
4. P2-03: the stage says the mirror tests found two side errors of v0 and fixed them (the crowns' contact took the
   first tooth of the pair in arch order against the whole second tooth; every place of a smallest distance was the
   first closest voxel in the array's order, on the first tooth of a pair). Is the new definition right
   (`teeth.closest_pairs`: exact distances from voxel steps, every pair at the smallest distance, the mean of their
   midpoints; `bone.interdental`: both crowns above their own crests; `structures.relation_to`: the mean of every
   closest root voxel; root proximity's height above the pair's own apical level)? Can the mean of the midpoints fall
   off both teeth in a way that changes a derived value badly (e.g. the walk to the crest)? Is anything else still
   side- or order-dependent (ties broken by `argmax`/`argmin` elsewhere — the stage names the restoration's tooth —,
   pairs ordered by arch, per-side code, the fusion)? Do the metamorphic tests compare everything they say, and could
   they pass while a side error remains (tolerances, keys skipped)?
5. P2-02: does `tests/test_predict_slabs.py` prove that predicting in slabs equals predicting the whole volume for a
   network whose receptive field reaches across slab borders, and fail when the overlap is wrong? torch is not in the
   venv: run it with `/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/runs/torch_pytest.sh <copy of packages/dental-ct> tests/test_predict_slabs.py -q -p no:cacheprovider -o addopts=`
   (it borrows torch from the system site-packages; the copy's `src` is the one imported).
6. P2-09: is the rule right for every verdict in RESOLVED_VERDICTS (its comparison `<` / `<=`, the floor, rounding of
   the measured value)? Does `check-config` refuse an approved threshold below the floor and only warn while pending?
   P2-04: do the notes in thresholds.yaml state the audit's reading of Sun 2015 and Kim 2008 without inventing
   anything (no new numbers, no licence or source facts)?
7. P2-05: is `scripts/traceability.py` correct (which IDs it finds, which files it reads, the `test` / `code` / `none`
   states, the counts it prints)? Does the CSV say more than "a test names this ID"?
8. P3-04: does a non-editable install carry `configs/` and find it (`<prefix>/share/dental-ct/configs`)? Try it if you
   can without network: e.g. `python -m venv --system-site-packages <scratch>/venv && <scratch>/venv/bin/pip install
   --no-deps --no-build-isolation <copy of packages/dental-ct>` and `dentalct check-config` from an unrelated folder;
   if it cannot be done offline, say "not checked" and why.
9. Tests: are they meaningful? Make your own mutants (copy `src`, `tests`, `configs`, `scripts`, `docs`, `tools` and
   `pyproject.toml` into your scratch folder, one change per mutant, the copy's `src` on PYTHONPATH) for each finding
   and report killed / survived.
10. Privacy (repo rule 4): no raw filenames, dates or patient identifiers in code, logs, docs or test data.

## Rules for you

- READ-ONLY on every worktree: do not edit, commit, push, checkout, stash or switch branches in any of
  `/home/claude/wt_*` or `/home/claude/dental_os`. Write only under
  `/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/review6/` (create it).
- MEMORY: the machine has an 8 GB limit shared with other test runs; two parallel pytest processes of the suite get
  OOM-killed. Run at most ONE pytest (or phantom analysis) at a time, each under the shared lock:
  `flock /tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/pytest.lock timeout 1500 nice -n 10 ...`,
  `MALLOC_ARENA_MAX=2`, one test file (or a `-k` selection) per process, never the whole suite. If a run dies with no
  summary line, say so — a truncated log is not a pass.
- Test command (from a copy of the package, or from `/home/claude/wt_s6/packages/dental-ct`):
  `PYTHONPATH=<src dir> DENTALCT_CONFIG=<its configs> /home/claude/dental_os/.venv/bin/python -m pytest tests/<file> -q -p no:cacheprovider -o addopts= -W ignore -m "not slow" -p no:logging --tb=short`
  (the venv has an editable install pointing at another worktree, so PYTHONPATH must point at the src you test).
- Synthetic data only. Do not reach any network resource. Do not invent clinical thresholds, dataset facts or licence
  terms. If something cannot be checked, say "not checked" and why.

## Report

Write the full report to `.../scratchpad/audit/review6/report.md` and return it as your final message:
1. Verdict in two lines.
2. Findings, most severe first: severity (blocker / should-fix / minor), what is wrong, evidence (file:line,
   command + output), a concrete fix.
3. Per-finding table for P1-11, P3-05, P2-02, P2-03, P2-04, P2-05, P2-09, P3-04 (and whether P2-10, P2-13, P3-07 are
   stated honestly).
4. Mutants: id, change, tests run, killed/survived.
5. Commands run with their summary lines; what you did not run and why.
