# Archive check (Phase 0 inventory §14, done at the start of Phase 1)

Archive: `aligner-seg-runpod.zip` (received 1.11.2026), copied into this repository as the core
(`src/alignerseg`, `tests`, `configs`, `scripts`, `tools/labeler.html`, `models/`).

| # | Item | Finding | Consequence |
|---|---|---|---|
| 1 | Orientation code: how x̂ is built; determinant of stored transforms | `canonical.estimate_frame`: z from normals/curvature, in-plane basis e1 = z × h, e2 = z × e1 (right-handed), anterior from the symmetry axis and two cues (incisor strip, arch shape); x is the in-plane −90° turn of y, i.e. x = y × z, so R = [x; y; z] has det +1 by construction; a guard flips x if det < 0 and now says so in the warnings | conventions §2 hold; R10 applies to every stored transform |
| 2 | `fdi.py`: side table; 51–85; `PROSTHESIS` | `_POS_SIDE_QUADRANT` = {upper: 2, lower: 4}, `_NEG_SIDE_QUADRANT` = {upper: 1, lower: 3} — the labeler's table; `fdi_to_class(..., deciduous="ignore"\|"position")`; `PROSTHESIS = 99` → IGNORE | table still UNVERIFIED on data (CONV-02); D-11 implemented through `deciduous="position"` |
| 3 | `io.label_status`: is `labeled` accepted? | yes: `UNREVIEWED_STATUSES = ("auto", "draft")`; `review_skip_reason` also skips tag `deferred` | D-02 holds |
| 4 | `collect`: JSON without `face_labels`; `saved_at` | accepted without `face_labels`; the JSON was written verbatim, so `saved_at` reached the pod zip | fixed (D-32): `saved_at` and `source_file` stripped; unedited `labeled` files downgraded (CONV-11) |
| 5 | `poseidon3d.py`: base in the non-tooth class? | the base is gingiva (class 0) in the Poseidon3D import; main_v1 trained it so | OUT-06 down-mapping 100 → 0 is consistent |
| 6 | Tooth frames | none in aligner-seg (no long axis or tooth-local frame code) | OUT-15: the §4 definition becomes normative in Phase 3 |
| 7 | Full test run | 115 passed in 331.5 s before any Phase 1 change (`tests_baseline.log`); see the Phase 1 report for the run after the changes | |
| 8 | `alignerseg --help` | 31 commands (synth, download, ditto-login, salvage-zip, osf-download, merge-splits, teeth3ds-download, import-teeth3ds, import-poseidon3d, import-tsinghua, zenodo-download, import-prostho, import-unlabeled, pseudo-label, eval-holdout, anonymize, preprocess, split, train, export-model, predict, prelabel, select, pack, collect, evaluate, compare-labels, labels-to-ply, ply-to-labels, import-face-labels, render); no `draft`, no `label-stats` (branch A) | D-35 |
| 9 | `ModelChooser`; `evaluate` vs official code | base model only when the frame's occlusal cue is `base`; `metrics.official_3dteethseg` equals the official formulas, the harness around it differed (`docs/phase1/official-scorer.md`) | D-34: new harness |
| 10 | `numbering.py` widths vs the labeler | Wheeler-type, rounded differently: numbering upper 8.5 6.5 7.5 7.0 6.5 10.0 9.0 8.5, lower 5.0 5.5 7.0 7.0 7.0 11.0 10.5 10.0; labeler upper 8.6 6.6 7.6 7.1 6.7 10.2 9.3 8.6, lower 5.4 5.9 6.9 7.1 7.2 11.2 10.5 10.2 (differences ≤ 0.4 mm) | both are priors only (numbering flag, labeler hint); one table to be chosen when numbering v2 is built (Phase 2) |
| 11 | `pseudo.py` thresholds vs §8 | vertex probability < 0.9 or network/graph-cut disagreement → IGNORE; tooth mean < 0.8 → tooth IGNORE; scan rejected above 15 % ignored; every 10th patient held out (by patient, not scan) | matches the brief |
| 12 | Branch A archive | not in the archive and not received | D-35 |

Found while building the Phase 1 harness: the Teeth3DS+ import carved validation scans by scan
(`teeth3ds.make_split`), so teeth3ds_v1 and main_v1 had patients in both train and val — fixed for new
runs (D-34, K-17).
