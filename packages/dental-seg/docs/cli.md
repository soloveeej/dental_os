# dentalseg command line (Phase 1)

`dentalseg` wraps the aligner-seg core; every aligner-seg command stays available as `alignerseg`
(`python3 -m alignerseg.cli`). Install: `pip install -e .` (adds the `dentalseg` script).

| Command | What it does | Exit code |
|---|---|---|
| `dentalseg predict INPUT --out DIR --checkpoint models/teeth3ds_v1.pt [--checkpoint-base models/main_v1.pt] [--jaw upper\|lower] [--units auto\|mm\|cm\|inch\|um\|m] [--scan-id ID_jaw] [--device auto]` | segments one mesh or every mesh under a folder; writes `<scan_id>.json` (dental-seg 2.0) and `<scan_id>.v1.json` (aligner-seg v1). Refused scans (face count, undetermined units) still get both files, with a flag of severity `refuse`, and a row in `refusals.csv` next to the outputs (G-20). A stated unit (`--units`) is a separate scale factor with flag `units_declared`. Flag `jaw_label_conflict` when the crown widths fit the other jaw (G-24, no renumbering) | 1 if any scan raised an error |
| `dentalseg validate FILE...` | validates 2.0 documents (JSON Schema + rules R01–R24, W06) | 1 on any error |
| `dentalseg export-v1 DOC.json... --out DIR` | 2.0 → v1 labels JSON (codes down-mapped, no dates) | 1 on an invalid document |
| `dentalseg import-v1 LABELS.json --mesh MESH --out DIR [--scan-id] [--status S]` | v1 labels (labeler, pre-label, Teeth3DS+) + its mesh → 2.0; a file without `meta.status` needs `--status` (never guessed); an unedited `labeled` file becomes `auto` (CONV-11) | 1 on an error (messages never repeat a non-anonymised file name) |
| `dentalseg check-leakage --split split.json [--subsets train,val,test] [--data-root DIR] [--index index.csv] [--allow-patient-overlap REASON]` | NFR-02: names, patients and content (sha256, pose-free geometry) disjoint across subsets | 2 on leakage, 1 on an error |
| `dentalseg bench --checkpoint CKPT --list LIST --out DIR [--data-root DIR] [--zips PART.zip...] [--mode baseline\|dentalseg] [--train-split split.json [--leakage-index index.csv] [--allow-patient-overlap REASON]] [--published KEY]` | per-scan scores on a fixed list (`per_scan.csv`), summary with the official 3DTeethSeg'22 aggregation; with `--train-split` it refuses to start on name or patient overlap, and with `--leakage-index` also on content (listed scans missing from the index are fingerprinted); the summary states which checks ran | 2 if `--published` numbers are not reproduced (any failed scan fails the reproduction) |
| `dentalseg summarize --per-scan CSV --list LIST --out DIR [--published KEY]` | summary of a sub-list of an existing bench run (same predictions) | 2 if not reproduced |
| `dentalseg compare BASELINE.csv CANDIDATE.csv --out compare.md [--margins margins.json] [--clean-list patient_clean.txt]` | paired per-scan comparison (identical lists, patient bootstrap, T-21 verdicts); a scan the candidate fails on, or a value it lacks, makes it worse on every metric; with `--clean-list` the same comparison on the patient-clean subset, whose failures are open questions (G-22) | 1 if the lists differ, 2 if a metric of the official list is not "not worse" |
| `dentalseg calibrate-margins RUN1.csv RUN2.csv --out margins.json [--replicate-check replicate_check.json]` | seed-to-seed difference of a replicate; proposed margin = max(starting value, largest |CI bound|) rounded up to 0.001; `another_seed_needed` when |difference| > half the margin (G-19); no proposal from a run with failures or an invalid replicate | |
| `dentalseg replicate-config --checkpoint CKPT --seed S --epochs N --processed DIR --split split.json --out-dir DIR --out replicate.yaml` | training config of a seed replicate: the checkpoint's own config with only the seed, a fixed epoch count (no time budget) and the paths changed; `replicate.diff.json` lists every change (G-19) | |
| `dentalseg replicate-check --split split.json [--expect-train N --expect-val N] [--orig-split FILE] [--run-dir DIR --expect-epochs N] [--orig-metrics metrics.csv] --out check.json` | before training: the split; after: epochs (± `--epoch-tolerance`, default 1) and the per-epoch learning rate against the original run | 2 if it is not a pure seed replicate |
| `dentalseg verify-handedness --list LIST --out DIR [--data-root] [--zips] [--workers N]` | measures the side-to-quadrant table on labelled scans (CONV-02) | 2 if CONV-02 does not pass |
| `dentalseg label-stats ROOT... [--out codes.csv]` | counts per code / status / tag / jaw in folders or zip parts (PED-07); no scan names | |
| `dentalseg official-lists --split-dir DIR --out DIR [--import-split split.json]` | scan lists from the official Teeth3DS+ split files | |

Changed aligner-seg commands: `alignerseg collect --min-active-seconds-unedited S --review-per-batch 3` (CONV-11, D-32, G-23: `doctor_review_sample.csv`), `alignerseg export-model --licence-note TEXT` (NFR-05) and
`alignerseg import-teeth3ds --val-by patient|scan` (validation by patient from now on; `scan` reproduces
the split of teeth3ds_v1 / main_v1, D-34).

Published keys for `--published`: `teeth3ds_v1@t3d-test-591` (mIoU 0.885, TIA 0.965, ASSD 0.163 mm,
HD95 1.09 mm, 3DTeethSeg'22 0.971; `docs/thresholds.md`). mIoU and TIA are gated by T-REPRO (±0.002 and
±0.003, plus 0.0005 for the three-decimal rounding of the published values); the others are reported.
