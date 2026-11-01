# Official 3DTeethSeg'22 scorer vs `alignerseg.metrics.official_3dteethseg`

Checked on 1.11.2026 (Phase 1). Source read: `evaluation/evaluation.py` of the challenge repository, now
<https://github.com/abenhamadou/3DTeethSeg_MICCAI_Challenges> (the old name `3DTeethSeg22_challenge`
redirects; branch `main`). The file has no licence, so it is not copied into this repository; the gate
run executes nothing from it (the comparison below is by reading and by a numerical re-implementation
of the quoted formulas, kept outside the repository). The raw file and its commit history could not be
fetched (robots.txt), so byte identity with the version used during the challenge is not confirmed.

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

- The challenge split files (`dataset/` folder and `assets/train_test_split.png` were not readable);
  the gate run records the sha256 of the split files it used.
- `jsonloader.py` (the `predictions.json` schema of the Grand Challenge container); irrelevant here
  because the harness calls the formulas directly.
- The challenge paper (arXiv:2305.18277) was not read for this check.
