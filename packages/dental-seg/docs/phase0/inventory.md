# Inventory of `aligner-seg` (Phase 0)

## 1. Sources and limits
- **The code archive was not read.** The user's computer (where `aligner-seg-runpod.zip` lives) was offline during Phase 0. Everything marked *recorded* comes from the project record «Сегментація інтраоральних сканів: рішення та стан» (state of 29–31.10.2026) and must be re-checked against the archive at the start of Phase 1 (§14 checklist).
- *Verified* items were read in source: the web labeler «Розмітник FDI» 1.1 (claude.ai artifact, single HTML file, 190 KB, fetched 1.11.2026), and the `dental-ct` record for the fusion interface.

## 2. Package and CLI (recorded)
Python package `aligner-seg`, CLI `alignerseg` (`PYTHONPATH=src python3 -m alignerseg.cli …`).

| Command | Purpose | Branch |
|---|---|---|
| `anonymize` | pseudonymise clinic exports (`--src` several folders, `--dry-run`, `--keep-colors`, `--patient-regex`); visits by scan date; reads ZIPs without unpacking; writes `manifest.csv` (shareable) and `ids.csv` / `scans_private.csv` (clinic only) | B |
| `prelabel` | model pre-labels with status `auto` (`--workers`, `--checkpoint-base`); `summary.csv` with teeth, missing 1–7, third molars, confidence, flags, numbering margin, `crowding_mm`, `irregularity_mm`, `spacing_mm`, arch width/depth, orientation method | B |
| `select` | stratified selection of train/test/calibration scans by patient (`--previous` keeps earlier rounds; test ≤ 25 % of patients) | B |
| `pack` | technician batches (`batch_00_calib.zip`, `batch_NN.zip`, `--labels-only`) | B |
| `collect` | intake of labeler output with checks; `collect_summary.md` with model-error statistics; calibration agreement; `--zip` for the pod | B |
| `preprocess`, `split`, `merge-splits`, `train` | data preparation (skips `auto`, `draft`, tag `deferred` unless `--include-unreviewed`), patient-level split (`--test-list`), source weighting, training with a time budget | B |
| `predict`, `evaluate`, `export-model` | inference (`--checkpoint-base`, `--no-tidy`, `--renumber-apply`, `--no-renumber`, experimental `--refine`), scoring (`score_scan`), fp16 export | B |
| `import-teeth3ds`, `teeth3ds-download`, Poseidon3D importer, `import-tsinghua`, `import-prostho`, `import-unlabeled`, `zenodo-download`, `ditto-login`, `download --cookies`, `salvage-zip`, `eval-holdout`, `synth` (incl. `--format tsinghua`) | data acquisition, import, pseudo-label evaluation, synthetic data | B |
| `draft`, `label-stats` | classical draft labelling and label statistics | A |

## 3. Modules (recorded)
`fdi.py` (`PROSTHESIS = 99`, `fdi_to_class` → IGNORE for 99), `io.py` (`label_status`), `preprocess.py` (`review_skip_reason`), `evaluate.py` (`score_scan`), `quality.py` (`front_checks_agree`), `report.py` (`auto_fixes`), `numbering.py` (Viterbi over 16 positions, width priors), `splits.py` (`merge_splits`, `split_from_teeth3ds`), `train.py`, `prelabel.py`, `selection.py`, `collect.py`, `ModelChooser`, `poseidon3d.py`, `teeth3ds.py`, `tsinghua.py`, `pseudo.py`, `ditto.py`, `salvage.py`, `paired.py`, `download.py`, `safe_pickle.py`; `InferConfig` (`renumber = "flag"`, `tta_mirror`); augmentation with `mirror_prob = 0.5`; `classic.py` (branch A only).

## 4. v1 label JSON (verified from labeler 1.1 `buildJson` / `applyJson`)
```
{"id_patient": "<file base name without _upper/_lower>", "jaw": "upper|lower",
 "labels": [code per vertex], "instances": [instance index per vertex],
 "tags": [subset of TAGS],
 "meta": {"tool": "aligner-seg labeler", "version": "1.1", "source_file", "n_vertices", "n_faces",
          "status": "draft|labeled|reviewed", "labeler", "active_seconds", "edited_vertices", "edits",
          "prosthesis_code": 99, "saved_at": "<ISO date>"}}
```
- `instances[i]` = rank of the vertex's code among the codes present (excluding 0 and 99), 1-based; 0 for gingiva and 99. Instance ids are therefore not stable across edits.
- No `face_labels` (they appear in model outputs per the record).
- On import: the label array length must equal the mesh vertex count, codes outside 1–255 become 0, status is kept only if known, tags are filtered to `TAGS`.
- `TAGS`: `bridge`, `implant`, `denture`, `partial` (partially erupted tooth), `attachments`, `retainer`, `deferred` ("primary or supernumerary teeth: deferred in the MVP").
- Valid codes in the labeler: 0, 99 and the 16 permanent codes of the selected jaw. **Primary codes 51–85 are invalid in 1.1** (`fdiToClass` returns −1); no region, supernumerary or typed-object codes.
- File naming check: `^[A-Z0-9]{8}_(upper|lower)` (anonymised names).
- Status on load: `installMesh` sets the status to `labeled`; `applyJson` keeps a status only if it is `draft`, `labeled` or `reviewed`. A pre-label (`auto`) opened and saved without edits is therefore written as `labeled` (only `edited_vertices = 0` shows it) — see CONV-11 and D-02.
- Mesh loading: indexed PLY keeps the file's vertex order; STL and non-indexed PLY are welded with three.js `mergeVertices` (tolerance 1e-6, first-occurrence order); OBJ uses the labeler's own parser. Labels made on an STL therefore refer to the labeler's welded vertex array (D-07).

## 5. Model outputs (recorded)
`prelabel`/`predict` write JSON with status `auto`, `face_labels`, `_segmented.ply`, previews and a report; `report.auto_fixes` lists post-processing changes; flags include low tooth confidence, split label, numbering uncertain, arch order.

## 6. Code tables (verified in the labeler; said to mirror `fdi.py`)
- `QUAD`: lower +x → 4, −x → 3; upper +x → 2, −x → 1 (see `docs/conventions.md` §3; UNVERIFIED on data).
- Class = t on the +x-side quadrant, 8 + t on the −x side.
- Wheeler-type mesiodistal widths (mm), teeth 1–8: lower 5.4, 5.9, 6.9, 7.1, 7.2, 11.2, 10.5, 10.2; upper 8.6, 6.6, 7.6, 7.1, 6.7, 10.2, 9.3, 8.6 (to compare with `numbering.py`).

## 7. Models and recorded results
| Model | Data | Test | mIoU | TIA | ASSD mm | HD95 mm | score |
|---|---|---|---|---|---|---|---|
| `teeth3ds_v1.pt` | Teeth3DS+ (1107/58) | T3D 591 | 0.885 | 0.965 | 0.163 | 1.09 | 0.971 |
| `main_v1.pt` | Teeth3DS+ + Poseidon3D ×3 | T3D 591 | 0.884 | 0.965 | 0.164 | 1.10 | 0.9726 |
| `main_v1.pt` | same | Poseidon3D 34 | 0.788 | 0.917 | 0.24 | 2.1 | 0.965 |
| self-trained v2 (not adopted) | + Bite2Text/Bits2Bites pseudo-labels | T3D 591 | 0.8865 | 0.9646 | 0.1637 | 1.088 | — |

Numbering on T3D 591: 97.1 % of teeth correct; 87 % of scans fully correct; errors almost always a shift by one (primary molars labelled 35/45, fragments, impacted canines). Flags: numbering flag 28 scans (20 truly bad); all flags 80 scans, 35 of 56 bad caught. On the four clinic scans checked in October, `teeth3ds_v1` numbered all 14 teeth correctly; `main_v1` was slightly worse on open scans, hence `ModelChooser`.

## 8. Configs (recorded)
`configs/meshsegnet_main.yaml`, `meshsegnet_finetune_clinic.yaml`, `meshsegnet_finetune_tsinghua.yaml`, `meshsegnet_selftrain.yaml` (base config name to check).

## 9. Pod scripts (recorded)
`scripts/runpod_first_run.sh`, `runpod_teeth3ds.sh`, `runpod_main.sh`, `runpod_clinic.sh`, `runpod_tsinghua.sh`, `runpod_selftrain.sh`; each with `SMOKE=1`; results as `results_<kind>_<date>.zip`. Lessons: `find … | grep -q` under `pipefail` misfired (fixed with `-print -quit`); the CT pod lost its results on a container disk (volume check added in `dental-ct`, not yet in `aligner-seg` per the record).

## 10. Tests (recorded)
65 fast + 1 slow (28.10, branch B) → 75 incl. slow (29.10) → 94 (29.10 evening, incl. `test_unlabeled.py`, `test_tsinghua.py`); additions of 30–31.10 (`salvage`, `paired`) not counted in the record. Run: `pip install --break-system-packages torch trimesh fast-simplification`, `pip install --break-system-packages -e . --no-deps`, `python3 -m pytest -q tests` (about 3–5 min).

## 11. Docs (recorded)
`README`, `docs/data-protocol.md`, `docs/labeling-guidelines.md`, `docs/licenses.md`, `docs/runpod_main.md`, `docs/runpod_clinic.md`, `docs/runpod_tsinghua.md`, `docs/runpod_selftrain.md`. Outside the repository: technician instruction (artifact, rev 15), labeler 1.1 (artifact).

## 12. Branches A and B
- **A** (26.10 evening): `classic.py` / `alignerseg draft`, `label-stats`, `tools/labeler.html` (1.0), its own label-status handling, 34 tests.
- **B** (27.10 onwards, archive `aligner-seg-runpod.zip`, latest 31.10 night): everything in §2–§10 except the A-only items.
- **Merge needs:** the branch A archive (not in the project); port `classic.py`, `draft`, `label-stats` into B; keep one label-status implementation (B's `io.label_status` / `review_skip_reason`) and check that A's `draft` writes `meta.status = auto`; replace `tools/labeler.html` 1.0 with the 1.1 artifact source (available, fetched in Phase 0); full test run.

## 13. Data state (recorded; counts only)
- **Clinic (Primescan):** 192 anonymised jaw scans (98 upper, 94 lower) from 66 patients; patient key: card number 28, initials only 36, other 2; 23 patients with 2+ visits (12 with ≥ 90 days between first and last scan); median 697 k faces (392 k–1.23 M); 6 scans in 2–3 pieces; 2 same-day rescans; no closed models. Pre-labels: 14 teeth in 135 scans, 15–16 in 22, ≤ 13 in 35; 57 scans flagged. Selection: 115 train (10 calibration), 30 test (16 patients, 26 hard), 12 held-out visits of test patients, 33 reserve, 2 excluded. Batches `batch_00_calib`–`batch_07` packed; labelling status unknown. Seen in October: removable partial dentures, implants and abutments, partially edentulous areas.
- **External:** Teeth3DS+ imported 1 756/1 800 on pods (ephemeral); Poseidon3D 186/200; ProsthoObjects3D downloaded, 0/547 pseudo-labels accepted; Bite2Text 1 985 meshes from a partly downloaded archive (940 pseudo-labels), Bits2Bites 399 (79 pseudo-labels); Tsinghua importer ready, data not yet seen; 3DTeethLand, Basel, TeethAlign3D and STSR not downloaded.
- **Result archives:** `results_teeth3ds_personal_20261028_0628.zip`, `results_main_20261028_1108.zip` (with `numbering_features.jsonl`), `results_selftrain_20261030_0910.zip`.

## 14. Checklist when the archive is attached (start of Phase 1)
1. Orientation code: how x̂ is built (cross-product order), determinant of every stored transform.
2. `fdi.py`: side table vs `docs/conventions.md` §3; handling of 51–85; `PROSTHESIS`.
3. `io.label_status`: is `labeled` accepted (D-02)?
4. `collect`: labeler JSON without `face_labels`; does `--zip` keep `meta.saved_at` (D-06)?
5. `poseidon3d.py`: is the base part of the non-tooth class (OUT-06)?
6. Tooth frames: defined anywhere (OUT-15)?
7. Full test run: count, duration, failures.
8. `alignerseg --help`: command list vs §2 of this file.
9. `ModelChooser` rules; `evaluate` vs the official challenge code (T-07).
10. `numbering.py` width table vs the labeler table (§6).
11. `pseudo.py` thresholds vs §8 of the prompt.
12. Branch A archive: present?

## 15. Phase 0 checks not run
**Count of primary codes 51–85 per dataset (PED-07).** Data live on pods only. Read-only command (run on the pod, prints counts only):
```bash
python3 -I - /workspace/<dataset-folder> <<'EOF'
import json, sys, pathlib, collections
root = pathlib.Path(sys.argv[1]); per_code = collections.Counter(); files = 0
for f in root.rglob('*.json'):
    try: d = json.loads(f.read_text())
    except Exception: continue
    codes = set()
    if isinstance(d.get('labels'), list): codes |= {c for c in d['labels'] if isinstance(c, int)}
    if isinstance(d.get('segmentation'), dict): codes |= {int(k) for k in d['segmentation'] if str(k).isdigit()}
    if not codes: continue
    files += 1
    per_code.update(c for c in codes if 51 <= c <= 85)
print('label files:', files)
print('scans containing each primary code:', dict(sorted(per_code.items())) or 'none')
EOF
```
Expected for Teeth3DS+ from the numbering analysis: few or none (primary molars appear under 35/45-type codes) — to be confirmed by the count.
