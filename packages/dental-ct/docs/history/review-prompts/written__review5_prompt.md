You are an independent reviewer of one stage of fixes to the `dental-ct` package (CBCT analysis for an orthodontic
clinic). You did not write these changes. Your job is to find what is wrong, missing, untested or over-claimed —
not to praise. Report in English.

## What to review

- Worktree: `/home/claude/wt_s5` (branch `wip/dental-ct-stage5`, HEAD `4c796e3`). The package is
  `/home/claude/wt_s5/packages/dental-ct`.
- The stage under review is ONLY `git -C /home/claude/wt_s5 diff f8c93d3..HEAD` (three commits: 94662d6, eaa22df,
  4c796e3). Everything up to `f8c93d3` belongs to earlier stages that other reviewers check; read it as context only.
- The audit the stage answers: `/mnt/user-data/attachments/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/faf95dfa-audit-dental-ct-2026-11-17.md`
  (Ukrainian). The findings this stage claims to address (line numbers in that file):
  P1-09 (l. 321), P2-01 (l. 355), P2-07 (l. 367), P2-08 (l. 369), P2-11 (l. 375), P3-03 (l. 385), P3-06 (l. 388),
  P3-07 (l. 389, only the method name; the `max(0.0)` part is deferred), P3-08 (l. 390). Also section 9 "Наступні
  10 кроків" and top action 3 ("До запуску пода: список S-INT, перевірка дублікатів, sha256 архівів, маніфест у
  моделі, запис про лист-дозвіл").
- The package's own plan the code cites: `packages/dental-ct/docs/ct-analysis/phase4-data-validation.md`
  (sections 3–4: deduplication → split → sealed test → training), `phase4-sets.csv`, `phase4-acceptance.csv`
  (A55, M25), `docs/licences.md`, `docs/letter_toothfairy.md`, the repo's `CLAUDE.md` and `docs/architecture.md`,
  `models/registry.yaml`.

Files changed by the stage: `src/dentalct/datasets.py` (voxel hash, duplicate groups, sealed test list moved to
imagesTs, copies to imagesExcluded, numTraining), `src/dentalct/cli.py` (import passes the test list's sha256),
`src/dentalct/nnunet/trainers.py` (torch-free `lr_axis`), `src/dentalct/analysis/teeth.py` (fallback CEJ method
name), `scripts/runpod_ct.sh` (PURPOSE personal/product, TEST_LIST gates, licence-record gate, PATH, self-test
count, model_meta, SHA256SUMS, registry line), `scripts/licence_record.py` (new), `docs/licences.md`, `README.md`,
tests `test_datasets.py`, `test_nnunet_axes.py` (new), `test_pod_script.py` (new), `test_nnunet_smoke.py`.

## Questions to answer

1. For each finding listed above: resolved / partly / not — with evidence (file:line, a command and its output).
   Does the fix do what the audit asked, or something narrower? Does any text (README, docs, script messages,
   model_meta, docstrings) claim more than the code does?
2. `make_splits`: can a test-list case (or an exact copy of one) still reach imagesTr, train, val, nnU-Net's
   planning, or `splits_final.json`? Re-runs with a changed test list, a re-import, a case that failed import, a
   duplicate group that spans test and pool, a group of three, `numTraining`. Is `voxel_sha256` a sound
   exact-duplicate key (dtype, shape, orientation)? What does it miss that the plan expects (near duplicates are
   declared out of scope — is that said honestly)?
3. `scripts/runpod_ct.sh`: run its gates (`check` subcommand or the functions in a copy) for PURPOSE unset /
   personal / product / a typo, TEST_LIST missing / present / unreadable, TEST_LIST_SHA256 matching / not, the
   licence record empty / filled / half-filled, SMOKE=1. Does personal ever produce weights named or registered as
   product? Do the SHA256SUMS written in step 8 verify with the printed command? Is the registry line printed
   correct for `models/registry.yaml`'s format? `bash -n` the script.
4. `scripts/licence_record.py`: which inputs count as "filled"? Can a placeholder ("не записано", "—", "TBD",
   whitespace, a table with a missing row) pass as filled? Does anything in the stage state a licence fact that the
   sources do not support (the clinic's statement of 2026-10-28, OQ32, CC BY-NC-SA 4.0)? Nothing may be invented.
5. `lr_axis` (P2-01): is it correct for every `transpose_forward` permutation and for 2D, and is it what the
   trainer actually uses for left-right mirroring? Does the test exercise the real function (AST extraction) or a
   copy that could drift?
6. Tests: are they meaningful? Make mutants — copy `src` (and `scripts` when needed) into your scratch folder,
   change one thing per mutant (e.g. drop the Ts→Excluded move, drop the numTraining rewrite, let an unknown test
   ID pass, skip the licence gate, make personal the default product, wrong axis mapping), point `PYTHONPATH` at the
   copy and run the stage's tests. Report killed / survived per mutant.
7. Privacy (repo rule 4): no raw filenames, dates or patient identifiers in code, logs, model metadata or docs.
   Open-dataset case IDs are not patient identifiers, but check that nothing of clinic data can reach a pod
   (rule 7: pods receive open datasets only).

## Rules for you

- READ-ONLY on every worktree: do not edit, commit, push, checkout, stash or switch branches in
  `/home/claude/wt_s5`, `/home/claude/wt_s3`, `/home/claude/wt_main` or `/home/claude/dental_os`. Write only under
  `/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/review5/` (create it).
- MEMORY: the machine has an 8 GB limit shared with other test runs; two parallel pytest processes of the full
  suite get OOM-killed. Run at most ONE pytest process at a time, each under `timeout 900 nice -n 10`, one test file
  (or a `-k` selection) per process, never the whole suite in one process. If a run dies with no summary line, say
  so — a truncated log is not a pass.
- Test command (from `/home/claude/wt_s5/packages/dental-ct`):
  `PYTHONPATH=<src dir> DENTALCT_CONFIG=/home/claude/wt_s5/packages/dental-ct/configs timeout 900 nice -n 10 /home/claude/dental_os/.venv/bin/python -m pytest tests/<file> -q -p no:cacheprovider -o addopts= -W ignore -m "not slow" -p no:logging --tb=short`
  (the venv has an editable install pointing at another worktree, so PYTHONPATH must point at the src you test).
- torch and nnU-Net are not installed and cannot be (download.pytorch.org is blocked; do not install torch from
  PyPI). `tests/test_nnunet_smoke.py` (marked slow) therefore cannot run: report it as "not run", never "passed".
  Do not try to reach dataset sites or any network resource.
- Do not invent clinical thresholds, dataset facts or licence terms. If something cannot be checked, say "not
  checked" and why.
- Do not use `sleep` loops longer than needed; prefer running commands to completion.

## Report

Write the full report to `.../scratchpad/audit/review5/report.md` and return it as your final message:
1. Verdict in two lines.
2. Findings, most severe first: severity (blocker / should-fix / minor), what is wrong, evidence (file:line,
   command + output), a concrete fix.
3. Per-finding table for P1-09, P2-01, P2-07, P2-08, P2-11, P3-03, P3-06, P3-07, P3-08.
4. Mutants: id, change, tests run, killed/survived.
5. Commands run with their summary lines; what you did not run and why.
