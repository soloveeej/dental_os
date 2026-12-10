# Independent review brief — shared anchor date (R-ANON-07) and the unreadable-age block

You are an independent reviewer. You did not write this code. Be sceptical, concrete and brief.

## Rules for you
- Read-only on the repository `/home/claude/dental_os`: never edit, stage, commit or push there.
- Write only inside `/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/review-anchor/`
  (your report `review.md`, and any scratch copies, mutants or scripts under `work/` there).
- To run code, copy what you need into `work/` or run the repository's tests with `uv run pytest ...` from
  `/home/claude/dental_os` (they write only to pytest temp dirs). For mutants, copy the package source into
  `work/` and point `PYTHONPATH` at the copy; never modify the repository files.
- No real patient data exists here; all fixtures are synthetic. Do not use the network.
- A check you did not run is "not run", never "passed". Show the commands you ran and their outputs (short).

## What changed (uncommitted working tree vs commit eaad433; see `git -C /home/claude/dental_os diff` and the
## untracked files `git -C /home/claude/dental_os status --short`)
The user decided on 08.11.2026:
1. (1 a) An adult whose scan has no occlusal plane at all is NOT blocked; germs are marked not checked.
2. (2 a) A header PatientAge that is present but unreadable blocks the tooth numbering as a minor's age does.
3. (3 a with a fixed anchor) One anchor date per patient in the shared ID table `ids.csv` for ALL modules
   (aligner-seg in `packages/dental-seg/src/alignerseg/anonymize.py`, dental-ct, dental-ceph in
   `packages/dental-ceph/src/dentalceph/deid.py`). Set ONCE at the patient's first registration and NEVER changed;
   earlier studies found later get NEGATIVE days and the contract must allow it. The schema with days gets a new
   version (`ct_volume.v1` -> `v2`, and the counterpart in aligner-seg) so old "days from first CBCT / first scan"
   never mix unnoticed with the new days. Old files are recounted in the clinic through `migrate`.
   The user's own words on why: archives arrive out of order (Primescan scans from Drive and NAS, Morita discs,
   Sidexis); any earlier find of any kind would otherwise shift days already written in both packages.

Implementation to review (the contract is written in `docs/architecture.md`, section "Anchor date"):
- `packages/dental-ct/src/dentalct/anchor.py` (new), `anonymize.py`, `volmeta.py` (v2 sidecar, `age_status`,
  strict `read_sidecar`), `migrate.py` (new) + `cli.py` (`migrate` command, age status everywhere), `predict.py`,
  `analysis/pipeline.py`, `qa/dentition.py` (`age_unreadable`, `same_age`), `report.py`, `deface.py` (guard).
- `packages/dental-seg/src/alignerseg/anonymize.py`, `cli.py`; docs `docs/decisions.md` (G-36), `docs/STATUS.md`,
  `CHANGELOG.md`, `docs/data-protocol.md`, `docs/phase0/tools/reqdata.py`.
- `packages/dental-ceph/src/dentalceph/deid.py`; README, docs.
- `tests/test_anchor_contract.py` (repository), `packages/dental-ct/tests/test_anchor.py` (new), changed tests in
  all three packages; schema `ct_result.v3` field `days_from_anchor`.

## What to look for (at least)
1. Does the implementation match the decision exactly? Anchor set once, never moved, by any of the three tools;
   one per patient; negative days; old and new days never mixed unnoticed (every reader / writer / guard path:
   sidecars, copies of sidecars in predict and deface folders, manifests of all three modules, the folder guard
   `phi-audit`, `redact` in ceph, re-runs, dry runs, stopped runs).
2. Can any path write days that count from a date the ID table does not hold (crash between writing an output and
   appending the anchor row; dry runs; a run that fails half-way; two modules)? Can an anchor be appended twice,
   or with a different date, by any sequence of runs of the three tools? Can an anchor row break the other
   readers of `ids.csv` (ID matching by case name, PatientID, legacy rows, tag numbering, dedupe keys)?
3. Privacy: can the anchor date or a study date reach any shareable output, console line or error message?
4. `dentalct migrate`: correctness (days recomputed, age status from the manifest, nothing guessed, idempotent,
   dry run writes nothing), and failure modes.
5. The unreadable-age block: every path that runs the dentition check (predict, analyze, run, meshes, the library
   `analyze_case`, renumbering from the scan, records reused from predict). Can an unreadable age still pass?
6. Side effects of making `read_sidecar` strict (a foreign or v1 file next to a volume now stops commands).
7. Tests: do they actually catch regressions? Make a handful of mutants per area (anchor rules, setting the anchor,
   days arithmetic sign, migrate, age status, guard) and report which survive (run only the relevant test files).
8. Anything in the docs that says something the code does not do.

## Report format (`review.md`)
- Findings ranked: Critical / Serious / Minor, each with file:line, a concrete failing scenario, and a suggested fix.
- Mutants table: id, file, change, killed by (test) or SURVIVED.
- What you ran (commands + one-line outcomes), and what you did not check.
Keep it under ~250 lines.
