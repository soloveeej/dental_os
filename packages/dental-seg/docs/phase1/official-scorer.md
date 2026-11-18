# Official 3DTeethSeg'22 scorer vs `alignerseg.metrics.official_3dteethseg`

Checked on 1.11.2026 (Phase 1). Source read: `evaluation/evaluation.py` of the challenge repository, now
<https://github.com/abenhamadou/3DTeethSeg_MICCAI_Challenges> (the old name `3DTeethSeg22_challenge`
redirects; branch `main`). The file has no licence, so it is not copied into this repository; the gate
run executes nothing from it (the comparison below is by reading and by a numerical re-implementation
of the quoted formulas, kept outside the repository). On 1.11 the raw file and its commit history could
not be fetched (robots.txt); on 18.11 the repository was cloned and the version read is recorded below.

## The version read (18.11.2026, audit P2-10)

Cloned read-only with `git clone` into a scratch folder outside this repository; nothing of it is copied
here or executed.

| File at commit `6220bfa6c26a1f24ab5f19ee1bc918e10a5d425e` (`main`, 21.10.2026) | sha256 |
|---|---|
| `evaluation/evaluation.py` (238 lines, git blob `59f9f4cab403…`) | `bfb833942b9532f5d8dbf6d783cbe940f87ae0550657571d589c95f4cb10e33d` |
| `evaluation/jsonloader.py` | `d79a912399ca92f927bdf67903695f45029e1668ae29bdee0fdf09a40caf5c3d` |
| `dataset/Teeth3DS_split/testing_lower.txt` | `fd750c92b1391169afda8de460dccda59afe00f94591dc2f7c785073343c20fa` |
| `dataset/Teeth3DS_split/testing_upper.txt` | `be3fae81aad12e7e3b7195192b70ddb879f1cec5c6b933e85c0d914bea34a9c8` |
| `dataset/Teeth3DS_split/training_lower.txt` | `5c6329d1610b1a4cb8fd87c0affe3f0aa8a2603994017abd6eab9a1856a931a5` |
| `dataset/Teeth3DS_split/training_upper.txt` | `ab12266b080881754c78cd9f286974d0dd74447e3f98848ff0acd02132f332d4` |

- **The split files** are the ones every pod run downloaded: the same four sha256 stand in `data_sha256.txt` of
  the Phase 1 gate run and of run 2-4.
- **History:** `evaluation.py`, `jsonloader.py` and the split files came in one commit, `fd3bbdb` (8.6.2023,
  "UPDATE", merged with pull request #3), and none of them changed since. Before it the repository held no
  evaluation code (its 2022 history is the reference-algorithm template and the submission guide). So this is the
  only published version, published after the challenge: whether the container that scored the challenge ran
  the same bytes cannot be read from the repository; only the organisers could confirm it (K-20).
- **Licence history (facts only):** an Apache 2.0 `LICENSE` at the root from 1.3.2022 (`a121532`) went with the
  template into `refrence_algorithm_submission/` on 8.6.2023 (`1403806`, `fd3bbdb`); the same day an MIT
  `LICENSE` was created at the root (`c8c0567`); `6220bfa` removed it on 21.10.2026 ("update licensing keep only
  the dataset licensing"), and the README now states only the dataset's licence (CC BY-NC-ND 4.0; a commercial
  licence from Udini). The evaluation code has no licence file now, and the rule stays: read it, never copy it
  (`CLAUDE.md` rule 11). What the MIT file of 2023–2026 means for anyone is a question for the lawyer, not decided
  here.
- **Against the formulas checked on 1.11:** the file's syntax tree (parsed, not run) against the transcription
  used for the 1.11 numerical check: `compute_tooth_size`, `calculate_jaw_TSA`, `extract_centroids`,
  `centroids_pred_to_gt_attribution`, `calculate_jaw_TLA` and `calculate_jaw_TIR` identical; `calculate_metrics`
  identical except the text its three error branches print. Its `__main__` aggregates as described below.
  `jsonloader.py` only maps the Grand Challenge `predictions.json` to output files; it does not touch a number.
- **The numerical check re-run on 18.11.2026** against the current `alignerseg.metrics.official_3dteethseg`: 300
  synthetic jaws, largest difference 0 for TLA, TSA and TIR and 1.1e-16 for exp(-TLA); the edge cases behave as
  in the table below (the official function raises on a scan with no valid predicted tooth and on a ground-truth
  instance with mixed labels).

## Verdict

For well-formed inputs our function gives the same numbers as the official code: every formula of
`metrics.official_3dteethseg` corresponds to the official per-scan function and aggregation, and a
numerical comparison on 300 synthetic jaws (boundary noise, dropped teeth, swapped labels, extra blobs,
merged instances with mixed labels) differed by at most 0 for TLA, TSA and TIR and 1.1e-16 for exp(-TLA).

## What the official code computes (paraphrased)

- Predicted instances: an instance whose vertices carry more than one label is reset to gingiva before
  scoring. Ground-truth instances must carry one label each (the script asserts it).
- Tooth size: per axis, the square root of the *sum* (not the mean) of squared deviations from the
  centroid, so it grows with the vertex count; the 0.5 distance threshold of TIR therefore rarely decides.
- Matching: Hungarian assignment on raw centroid distances; min(#GT, #predicted) pairs.
- TLA: per matched GT tooth the norm of (centroid offset / size); an unmatched GT tooth adds 5 × ‖size‖;
  divided by the number of GT teeth. Extra predicted teeth are not penalised.
- TSA: micro-F1 of tooth vs gingiva over all vertices, i.e. vertex accuracy of the binary split (the
  README's "average F1 over instances" does not match the code; the code is authoritative).
- TIR: matched pairs within the threshold and with equal labels, divided by the number of matched pairs
  (not by the number of GT teeth, despite the docstring).
- Aggregation: per scan exp(-TLA), TSA, TIR; a missing prediction appends 0 to all three; the score is
  the mean of the three plain means over every scan of the ground-truth pickle (both jaws pooled).
  Check against the README leaderboard: (0.9658 + 0.9859 + 0.9100) / 3 = 0.9539.

## Differences that can change a number, and how the harness handles them

| # | Case | Official | `official_3dteethseg` / old `evaluate` | dental-seg harness (`dentalseg bench`) |
|---|---|---|---|---|
| 1 | No valid predicted tooth in a scan | the run aborts (`cdist` error) | exp(-TLA) ≈ 0, TIR 0, TSA computed | counted 0 / 0 / 0 in the official aggregation and listed (`no_valid_pred_tooth`) |
| 2 | GT instance with mixed labels | assertion error | smallest label taken | unchanged; for accepted scans invisible (instances re-derived from labels, row 5); the diagnostic of row 5 shows whether any original instance array differs |
| 3 | No GT teeth | crash | exp(-TLA) = 1, TIR 0 | unchanged (does not occur in Teeth3DS+) |
| 4 | Predicted instances | the submitted `instances` | rebuilt from labels (one per FDI code) | same as ours; equal to the official input when the exporter writes `instances_from_labels` (aligner-seg `write_labels_json` and the dental-seg v1 export do) |
| 5 | GT instances | always the GT `instances` | derived from labels if missing | as read: for the 591 scans our import accepted, the import rewrote them from the labels (`teeth3ds.py`, `instances_from_labels`), exactly what the published numbers used; for the 9 rejected scans (read from the zips) the original ones. `per_scan.csv` records for every accepted scan whether the original GT instances differ from the label-derived ones (`gt_instances_differ_from_original`), so the effect is measured in the gate run, not assumed |
| 6 | Label 99 | no special rule | zeroed on both sides | unchanged; the predictor never emits 99 |
| 7 | Which scans count | every GT scan; a missing one counts 0 | only scans in both the split and the processed index; a crash aborts | every listed scan; scans our import rejected are read from the zips; a failure is a row and counts 0 |
| 8 | NaN | `np.mean` returns NaN | non-finite values skipped | our means skip them; the official aggregation has none (zeros instead) |
| 9 | Vertex source | the pickle's `mesh_vertices` | OBJ vertices in file order | import PLY (float32) for accepted scans, OBJ from the zips otherwise; same vertex order |

Consequences for the gate: the old 591-scan number left out the 9 test scans our import rejected
(difference 7), so it was optimistic (T-07, CONV-05). The 600-scan figure is computed by
`summarize_bench(...)["official"]` with every listed scan counted.

## Not checked

- Whether the challenge's scoring container ran the published bytes (see "The version read"): only the organisers
  can say.
- The challenge paper (arXiv:2305.18277) was not read for this check.
