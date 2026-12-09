# Analysis scripts of the pod runs and audit checks, as they ran in the development chat

These one-off scripts produced numbers that the run reports and the decision log cite. They lived only in the
session's scratch folder, which a replaced container loses. On 9.12.2026 they were recovered word for word from the
chat's history (D-92) so that the numbers can be derived again.

**They are evidence, not maintained code.**
- No test covers them and nothing imports them.
- Paths inside are the session's own, for example `sys.path.insert(0, "/home/claude/dental_os/packages/dental-seg/src")`;
  change them to your clone.
- Each reads a results archive that is not in git. The archives' names and sha256 are in `models/registry.yaml`
  (`archives:`); the owner keeps the files.
- Run them as the chat did: `python3 -I <script> <arguments>`, from a folder that is not the extracted archive.

"Run again" below means: run on 9.12.2026 on the archive named, with the result shown. Everything else is "not run
again" - recovered and compiled only.

## Pod run 2-4 (`results_phase2_run4.zip`; report `../run4_results_uk.md`)

`<N>` is the archive's `results_phase2_run4/numbering` folder, `<R>` its `results_phase2_run4` folder; routes are
`teeth3ds_v1 teeth3ds_v1_tta cand_b cand_b_tta`.

| Script | What it computes | Arguments | Run again 9.12.2026 |
|---|---|---|---|
| `run2-4/verify_tab.py` | the four-variant table on the 600 from the `per_scan.csv` files: mIoU, TIA, all numbers correct, TIR, ASSD, HD95, detection F1, score, reviews, silent errors | `<R>` | yes - the report's table: teeth3ds_v1 mIoU 0.8748, all correct 0.8000, ASSD 0.1996, 88 reviews, 43 silent; with the augmentation 0.8790, 0.8217, 0.1854, 98, 32; B 0.8843, 0.8267, 0.1637, 86, 35; B with the augmentation 0.8892, 0.8450, 0.1691, 108, 22 |
| `run2-4/fragments.py` | the small-fragment rule simulated on the records for thresholds 0.05–0.2 (D-68) | `<N>` routes | yes - at 0.1 on the 600: teeth3ds_v1 +12 / −0 scans with every number correct, with the augmentation +11 / −1, B +0 / −0; on the validation scans +0 / −0 for teeth3ds_v1 with and without the augmentation |
| `run2-4/oracle.py` (uses `oracle_lib.py`) | wrong scans split into numbering-only and segmentation errors per route, and what numbering v1 and v2 fix or break (D-64) | `<N>` routes | yes - teeth3ds_v1: 480 right, 25 numbering-only, 95 segmentation; v2 fixes 0 and breaks 3. It also writes a list into the session's scratch folder `an24/`: that folder must exist or the last line must be changed |
| `run2-4/ec01.py` | EC-01 outcomes from the benchmark records | `<N>` `docs/phase2/slices` routes | yes - 235 scans per route; pass 142 (teeth3ds_v1), 150 (B), 148 and 159 with the augmentation |
| `run2-4/detail.py` | the numbering-only errors of one route in detail | `<N>` route | not run again |
| `run2-4/extras.py` | what makes the wrong scans wrong: missed teeth, extra teeth, where an extra region sits and how big it is | `<N>` routes | not run again |
| `run2-4/gtlook.py` | ground-truth and predicted region sizes of named scans with shifted numbers | `<N>` scan names | not run again |
| `run2-4/mixed.py` | whether numbering-only errors sit in arches with a molar-sized "premolar" (PED-07, K-34) | `<N>` folder-with-oracle-lists routes | not run again |
| `run2-4/sweep.py` | a diagnostic upper bound: numbering v2's weights chosen on the 600 test scans themselves - never a result, never used for a decision | `<N>` routes | not run again |

## Pod runs 2-3 and 2-2

| Script | What it computes | Arguments | Run again 9.12.2026 |
|---|---|---|---|
| `run2-3/an23.py` | where candidate B gains and loses tooth identification, by slice (`../run3_results_uk.md`) | results folder of run 2-3, `docs/phase2/slices` | not run again |
| `run2-3/edge_offline.py` | scores the edge-case rows judged before the suite stopped in run 2-3 (D-60) | the repository's `src`, the `edge_*.log` files | not run again |
| `run2-2/verify_d44.py` | checks the D-44 claims of `../run2_results_uk.md`: the second pass of run 2-2 against run 2-1 on the 600 (D-58) | `d44_second_pass/per_scan.csv` of run 2-2, `bench_test_all/per_scan.csv` of run 2-1, `docs/phase2/slices` | not run again |
| `run2-2/crop_timing.py` | times candidate A's crop step on synthetic jaws at the density of real scans (before run 2-2); its path is the pre-monorepo clone's | none | not run again |

## Audit of 8.11.2026 and Phase 1

| Script | What it does | Arguments | Run again 9.12.2026 |
|---|---|---|---|
| `audit/p1_01_make_scans.py` | writes a synthetic jaw under its own name and under the other jaw's for the `predict` check of P1-01 (it led to K-37: synthetic arches are no check of the jaw rule) | output folder | not run again |
| `audit/p2_10_ast_compare.py` | compares the functions of the official 3DTeethSeg'22 scorer with the earlier transcription by syntax tree (D-84, `docs/phase1/official-scorer.md`) | the official `evaluation.py` (a read-only clone outside git - never copied in), the transcription | not run again |
| `audit/p2_11_probe.py` | probes the dental-ct phantom's scan crowns before the fusion test of P2-11 (D-87) | none | not run again |
| `phase1/scale_probe.py` | the real model on synthetic arches at the true and wrong scales (Phase 1, units) | none; needs `models/teeth3ds_v1.pt` | not run again |
| `tools/notorch_pytest.py` | runs pytest with torch hidden - the monorepo's default environment from one that has torch | pytest's arguments | not run again |
| `tools/build_pod_zip_old.py` | the pod archive builder as it ran from 10.11.2026 (`build_pod_zip.py` in the session's scratch folder): `git archive` of the package at a commit, `COMMIT`, the models against sha256 values typed on the command line. Kept as evidence of how the archives of runs 2-4 and 2-5 were made; its zip entries carry the build's time, so a rebuild has another sha256. **Superseded by `scripts/build_pod_archive.py` (D-92) - use that one** | repository, commit, output zip, `models/<name>.pt=<sha256>` ... | not run again |

## Not recovered

- The duplicate-group and side-table analyses of 3–4.11.2026 (Phase 1 gate): the chat's history holds them only in
  pages that are not saved as files. `dentalseg duplicate-labels` and `dentalseg verify-handedness --from-csv`
  compute the same from the gate archives.
- The history-rewrite tools of 13.11.2026 (audit P0-01): they held the identifiers they removed and are never
  stored.
- Commit messages, the builders of the project note and the edit scripts whose whole effect is in git.
- Two one-off wrappers of the scratch folder: one started the run 2-1 trial with the old container's paths, the
  other appended the run 2-4 entry to `../test_run.txt`. Their whole effect is in git.
