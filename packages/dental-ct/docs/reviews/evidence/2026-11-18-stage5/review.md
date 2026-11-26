## message
# Review 5: dental-ct stage 5 (`f8c93d3..4c796e3`, branch `wip/dental-ct-stage5`)

I reviewed the worktree read-only. `/home/claude/wt_s5` stayed at HEAD `4c796e3`, and `git status --short` was empty at the start and at the end.

**report.md was not written.** The environment refused report files from a subagent ("Subagents should return findings as text"), so this message is the report. Supporting files are in `/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/review5/`: `logs/`, `mutants.tsv`, `make_mutants.py`, `run_mutants.sh`, `run_selftest_env.sh`, `probe_splits.py`, `reg/`, `gate/` and `installed_by_smoke_run.txt`.

## 1. Verdict

**Not ready to close P1-09, P2-07 or P2-08.** The mechanisms are real and the new tests are behavioural: the test list moves to `imagesTs`, exact-duplicate groups stay together, product and personal runs are separated, hashes and `SHA256SUMS` are written, and M25 and M31 are now killed. But the product path cannot pass its own step-2 self-test once the licence record is filled. The sealed list has holes: an empty list passes, a changed list is ignored on re-runs, and nnU-Net reuses an old fingerprint because there is no `--clean`. The printed registry entry is invalid YAML.

**Status by finding:** P2-01 and P3-03 resolved. P1-09, P2-07, P2-08, P3-06 and P3-08 partly resolved. P3-07 resolved in code but untested. P2-11 not verified, because the slow test was not run to completion.

## 2. Findings (most severe first)

### F1 — blocker (functional; fails closed): every product run stops at step 2 because `tests/test_pod_script.py` is not hermetic
- **What is wrong.** Step 2 runs `pytest -m "not slow" "$CODE/tests"` on the pod (`runpod_ct.sh:374`).
  - The test copies the real `docs/licences.md` as its "unfilled" fixture (`test_pod_script.py:31`) and asserts the real record is unfilled (`:81-83`). A filled record is the precondition of `PURPOSE=product`.
  - `_check` pops only `SMOKE` (`:41`). So `PURPOSE`, `TEST_LIST`, `TEST_LIST_SHA256` and `DATASET` from the pod's own command line are inherited; bash exports variables that came from the environment.
- **Evidence.** I emulated step 2 (`run_selftest_env.sh`, one pytest at a time under the lock):

  | emulation | setup | result |
  |---|---|---|
  | A | record filled | **2 failed, 4 passed** (`test_product_weights_need_the_test_list_and_the_permission_record`, `test_the_permission_record_reader`) |
  | B | `DATASET=toothfairy2` | **1 failed, 5 passed** |
  | C | personal run with `TEST_LIST` | **1 failed, 5 passed** |
  | D | product run exactly as the gate requires (filled record, `PURPOSE=product`, `TEST_LIST`, `TEST_LIST_SHA256`) | **2 failed, 4 passed** |

  Only the default personal ToothFairy3 run without a list passes step 2.
- **Effect.** The pipeline that P1-09 and P2-07 are meant to enable cannot run. The tempting workaround on a paid pod is to skip the self-test.
- **Fix.**
  - Use synthetic `licences.md` fixtures (unfilled, filled, half-filled) inside the tests instead of the real file.
  - Start `_check` from a clean environment, or delete `PURPOSE TEST_LIST TEST_LIST_SHA256 DATASET DATASET_ID RUN_DIR DATA_DIR`.
  - Optionally run step 2 under `env -u …` for those variables.

### F2 — should-fix (high): nnU-Net reuses an old dataset fingerprint, so S-INT can still shape planning and normalisation
- **What is wrong.** Step 5 runs `nnUNetv2_plan_and_preprocess -d … --verify_dataset_integrity` without `--clean` (`runpod_ct.sh:481-482`). In nnU-Net 2.8.1 an existing `dataset_fingerprint.json` is then reused:
  - `fingerprint_extractor.py:122` reads `if not isfile(properties_file) or overwrite_existing:`;
  - the `--clean` help text says "If this flag is not set and a fingerprint already exists, the fingerprint extractor will not run";
  - the plans copy `foreground_intensity_properties_per_channel` from the fingerprint (`default_experiment_planner.py:517`); these are the CT normalisation statistics.

  Preprocessed arrays are rebuilt (`default_preprocessor.py:371`, `rmtree`), but the fingerprint is not.
- **Where an old fingerprint comes from.**
  - `RUN` is per purpose (`:66`), but `nnUNet_preprocessed` is shared per dataset ID (`:70-71`).
  - The pre-stage default was product, dataset 502, with no list. Reusing such a volume reuses a fingerprint taken over all cases.
  - The same happens after the script's own advice `rm -rf $RUN` (`:159`) followed by a run with another list.
- **Over-claim.** README:487-488 says nnU-Net sees the test cases "ні в навчанні, ні в плануванні".
- **Source caveat.** The nnU-Net source I read (PyPI release 2.8.1, read only) is the copy that my own smoke run installed; see F7.
- **Fix.** Pass `--clean` (or delete `nnUNet_preprocessed/$DS_NAME` before step 5), and record the fingerprint's sha256 in `model.json`.

### F3 — should-fix (high): the "sealed list" can be empty, need not be sealed, and is not re-applied on re-runs
- **Empty list.** An empty or whitespace-only `TEST_LIST` passes the product gate. `check` with a filled record and `TEST_LIST=empty.txt` returns `rc=0 | [purpose] тестовий список: 0 ID, sha256 e3b0c442…`; a blank file gives the same. `make_splits` then treats `[]` as "no test", so everything trains while `model.json` still carries a `test_list_sha256`.
- **Seal is optional.** `TEST_LIST_SHA256` is optional even for product (`:133`). Phase 4 needs a sealed list (A52; S-INT is 80 volumes).
- **Changed list ignored on re-runs.** Once `.done_4` exists, step 4 is skipped (`:462`) and the current `TEST_LIST` is never applied. Meanwhile:
  - `check_purpose` verifies and prints the new list (`:129-137`);
  - step 8 archives it as `test_list.txt` (`:562`);
  - `model.json` takes `test_list_sha256` from the old `splits.json` (`:550`);
  - step 5 is also skipped, so the old `splits_final.json` is used.

  Cases of the new list can therefore be trained on while the archive shows the new list.
- **Fix.**
  - For product, require at least one ID (ideally the agreed count) and `TEST_LIST_SHA256`.
  - When step 4 is already done, compare `splits.json["test_list_sha256"]` with the current list and refuse on mismatch.
  - Store the applied list in the dataset folder and archive that copy.

### F4 — should-fix: the printed `models/registry.yaml` entry is not valid YAML
- **What is wrong.** Unquoted `": "` appears in `trained_on: … (…; data hashes in model.json: manifest, …)` (`:587`) and in the ToothFairy3 notes (`licence_note: ToothFairy3 CC BY-NC-SA 4.0: …`, `:589`).
- **Evidence.** I ran step 8's own snippet and echo lines for TF3 personal, TF3 product and TF2 product (`reg/`). All three fail `yaml.safe_load` with `mapping values are not allowed here … line 7, column 64`. The registry is parsed by `packages/dental-seg/tests/dentalseg/test_ds_podseal.py:52`, and it quotes such values (`run: 'Phase 2, pod run 2-2: …'`).
- **Fix.** Emit the entry with `yaml.safe_dump` (as dental-seg's `podseal.registry_yaml` does), and add a `safe_load` test.

### F5 — should-fix (regression): `status`, `stop` and re-attach miss a running product run unless `PURPOSE` is repeated
- **What is wrong.** `RUN` now depends on `PURPOSE` (`:66`), but the header still documents env-free `status` and `stop` (`:5-7`).
- **Evidence.** With a fake running product run (`ct-run-toothfairy3-product/run.pid`):
  - `bash runpod_ct.sh status` → `Не запущено. Останні рядки журналу:`;
  - `bash runpod_ct.sh stop` → `Нічого не запущено.`;
  - `PURPOSE=product … status` → `Працює (процес 1), крок: 6`.

  A plain `bash runpod_ct.sh` would start a second, personal pipeline on the same GPU, and "nothing running" while the pod bills is the 30.10 lesson again.
- **Fix.** Keep an active-run pointer (for example `$WS/ct-run-active`) used by start, status and stop, or refuse to start while any `ct-run-*/run.pid` is alive.

### F6 — should-fix: `licence_record.py` accepts obvious placeholders as "filled"
- **What is wrong.** `EMPTY` (`licence_record.py:17`) rejects only `""`, `не записано`, `—`, `-`, `?` and `todo`.
- **Evidence (matrix through `LR.record`).**
  - **Accepted as filled:** `TBD`, `tbd`, `N/A`, `–` (en dash), `−`, `--`, `...`, `…`, `??`, `TODO:`, `to do`, `не записано.`, `не записано (див. лист)`, `невідомо`, `unknown`, `pending`, `0`, `<дата>`, `x`.
  - **Rejected:** `Не записано`, whitespace, `—`, `-`, `?`, `todo`, a missing row, a one-cell row, a renamed field.

  There is no date check on `Дата листа`.
- **Fix.** Require a date format for `Дата листа`. For the other fields, normalise dashes and punctuation, add a placeholder deny-list and a minimum length, and test them.

### F7 — should-fix (requested by the coordinator): the slow smoke test has no skip guard, and its pipeline pip-installs into whatever `python3` is on PATH
- **What is wrong.**
  - `tests/test_nnunet_smoke.py:19-21` is only `@pytest.mark.slow`, with no `importorskip` for torch or nnunetv2. Its `env = dict(os.environ, SMOKE="1", WORKSPACE=…)` sets no `PYTHON=sys.executable`.
  - So the pipeline uses `PY="${PYTHON:-python3}"` (`runpod_ct.sh:81`). When the imports fail, step 1 runs `"$PY" -m pip install -q -e "$CODE[train,mesh,dev]"` and falls back to `--break-system-packages` (`:360-361`).
  - The root `CLAUDE.md` (item 9) says torch-only tests skip without torch.
- **Evidence (my run).** Command, from the worktree: `flock … timeout 900 nice -n 10 /home/claude/dental_os/.venv/bin/python -m pytest tests/test_nnunet_smoke.py -m slow …`.
  - **Outcome:** not run to completion (killed by timeout at step 2). Exit 124 after 900 s. The outer log is empty because the test captures the pipeline's stdout.
  - **Run folder `review5/tmp/base_smoke/test_runpod_pipeline_smoke0/ct-run-toothfairy3-personal`:**
    - `run.pid` written 01:14:21;
    - `.current_step` = `2`, written 01:18:14;
    - `selftest.txt` last written 01:29:08. Its last lines (the inner self-test, under the system Python):
      ```
      ........................................................................ [ 47%]
      .s..................................................................FF.F [ 59%]
      ..FF
      ```
  - **Side effects:**
    - `/usr/local/bin/python3` gained 106 entries (5.2 GB) in `/usr/local/lib/python3.13/dist-packages` between 01:17:46 and 01:18:04, downloaded from PyPI via the proxy. They include `torch 2.15.0+cu132`, `torchvision 0.29.2`, `nnunetv2 2.8.1`, triton, the nvidia CUDA 13 libraries, `simpleitk 2.5.7`, and an editable `dental-ct 0.2.0.dev11` pointing at `wt_s5/packages/dental-ct/src`.
    - The install wrote the git-ignored `wt_s5/packages/dental-ct/src/dental_ct.egg-info` at 01:14:28.
    - The shared venv is unaffected (`include-system-site-packages = false`; `import torch` still fails there).
    - I alerted the coordinator immediately; they will handle the clean-up. I did not run the test again.
- **Fix.**
  - In the test: `pytest.importorskip("torch")`, `pytest.importorskip("nnunetv2")`, `env["PYTHON"] = sys.executable`, and drop `PURPOSE`, `TEST_LIST` and similar from `env`.
  - In the script: no `pip install` when `SMOKE=1`, or only on an explicit opt-in. Never fall back to `--break-system-packages` silently.

### F8 — should-fix: the duplicate check is narrower than the audit asked, and the ToothFairy2 product path bypasses it
- **What is missing.** Audit §9, step 8 asks for duplicates checked "усередині ToothFairy3 і проти ToothFairy2". The stage checks exact duplicates only, inside the imported dataset only.
- **The hash cannot be compared across imports.** It is taken after resampling to `--spacing` and after the per-case anatomy flip (`datasets.py:353-356`). Phase 4 §3.2 step 2 hashes the LPS array, not the resampled one.
- **ToothFairy2 product path.** `DATASET=toothfairy2 PURPOSE=product` passes with any list of ToothFairy2 IDs (`test_pod_script.py:64-66` asserts `rc == 0`). But ToothFairy2's volumes are ToothFairy3's sets P and F (phase 4 §2.2), so S-INT volumes can train a ToothFairy2 product model under other IDs. Phase 4 §3.2 says ToothFairy2 is not used separately.
- **Said honestly.** Near duplicates and the same-patient step are declared missing in README:492.
- **Soundness of the key.** Within one import, `voxel_sha256` is a sound exact key: int16 after rounding, shape included, LPS. Two caveats:
  - It is computed before the set-vote flip (`:488`). Rows reused from a pre-stage manifest are hashed from the stored, post-flip file (`:433-435`), so a mixed manifest can miss a pair whose copies sit in sets with different votes.
  - Copies stored with different orientation flags are not flagged.
- **Fix.**
  - Refuse product for ToothFairy2, or exclude by voxel hash every volume of the sealed ToothFairy3 S-INT.
  - Hash the LPS array before resampling, keep the hash list as the dedup report, and flag pairs whose flips differ.

### F9 — should-fix: several new tests only grep source text, and behavioural mutants survive them
- **What is wrong.** `test_pod_script.py:129-135` and `test_nnunet_axes.py:40-43` assert on substrings.
- **Evidence.** These mutants survive (§4): S5 (`--test-list` only in a comment), S6 (PATH never prepended), S7 (`SHA256SUMS` written elsewhere), S8 (registry sha of the wrong zip), S11 (personal weights named like product), S12 (personal uses ID 502), T4 (inference mirroring left-right restored).
- **Fix.**
  - Run the step-8 block on sample files.
  - Put a fake nnU-Net command on a temporary PATH for P3-06.
  - Use a stub-parent test for `configure_rotation_dummyDA_mirroring_and_inital_patch_size`.

### Minor
1. **`make_splits` edge cases** (`probe_splits.py`, synthetic folders):
   - A re-split without a list silently un-seals the test (`imagesTr` 8 → 10, `test_list_sha256` → None).
   - Two copies of one scan inside the test list are accepted silently.
   - When a case is in `imagesTr` (fresh conversion) and `imagesExcluded` (old) and becomes a test case, the old copy overwrites the fresh one in `imagesTs` (result `'P011 v1'`; order of `:637-638`).
   - A stray `imagesTr` file the manifest does not list is counted in `numTraining` (10 vs 9 train+val).
   - A re-import whose set vote now flips a case already moved to `imagesTs` crashes (`_orientation_by_set` looks only in `imagesTr`, `:265` → `RuntimeError … ImageFileReader_Execute`). This fails closed.
   - Suggested invariant: `ids(imagesTr) == train ∪ val`.
2. **P3-08 is half done.** README:895 "~16 хв" and `docs/architecture.md:140` "≈2–4 min" remain, and README:27 now says ~20 min. The Project note cannot be reached from here: not checked.
3. **`licences.md` contradicts itself.**
   - `:71` "RunPod-скрипт тренує лише продуктові" is now false.
   - `:73` "дозвіл на ToothFairy3 записані в `datasets.SOURCES`" sits next to `:17` "Сам лист … не записаний".
   - The `SOURCES` note dates OQ32 to 2026-10-28; OQ32 was answered on 01.11.2026 (phase 4 :74).
   - No licence term is invented: CC BY-NC-SA 4.0, the 28.10 statement and OQ32 = yes are all in the sources.
4. **P2-08 records hashes, not lists.** Rule 5 says "manifest"; if the results archive is lost, the training list is lost. `model.json` hashes the raw `splits.json`, not `splits_final.json`. `DENTALCT_INIT_CHECKPOINT` (`trainers.py:191-194`) is neither gated for product nor recorded.
5. **`test_runpod_script.py:24` is vacuous.** It asserts on the renamed folder `ct-run-toothfairy3/run.pid`.
6. **`SMOKE=1 PURPOSE=product` skips both gates** (`:139`). The dry-run model then gets the product note "written permission recorded in docs/licences.md" and a "product model candidate" registry entry.
7. **`DATASET_ID` is not checked against `PURPOSE`.** `PURPOSE=personal DATASET_ID=502` and `PURPOSE=product DATASET_ID=602` both pass with rc 0. The product glob `results_ct_tf3_*.zip` (`:158`, `:176`, README:463) also matches `results_ct_tf3_personal_*`.
8. **P3-06 is partial.**
   - A `PY_BIN` already on PATH but behind another environment is only warned about in step 5.
   - A relative `PYTHON` adds a relative PATH entry.
   - An unreadable `TEST_LIST` gives `sha256sum: … Permission denied`, rc 1 (fails closed).
9. **P2-07 is enforced only by the pod script.** `SOURCES['toothfairy3'].commercial` is still `True`, so the CLI `import-dataset --purpose product` builds a ToothFairy3 product dataset without the record.
10. **P3-07 residue.** The future schemas still enumerate `crest_plus_1_5mm` (`ct_result.v3.schema.json:3659`, `planner_export.v2.schema.json:1264`, `tools/schemas/make_schemas.py:348, 849`).
11. **Privacy.**
    - `scripts/guard_private_files.py` on the 12 changed files → exit 0.
    - The added dates are decision or audit dates and the synthetic 2090-01-01; test IDs are synthetic.
    - The pod still receives only ditto sets, the code, an open-set ID list and `licences.md`.
    - One user-error path: a refused list echoes up to 20 unknown IDs into `run.log` (`datasets.py:611-612`), which ends up in the FAILED zip "for the chat". Print the count and sha256 instead.
    - A UTF-8 BOM in the list makes its first ID unknown (fails closed).

## 3. Per-finding status

| Finding | Status | Evidence / gaps |
|---|---|---|
| P1-09 | **partly** | Done: `--test-list` in step 4 (`:467`); test cases moved to `imagesTs`; `numTraining` rewritten (`datasets.py:636-646`, which nnU-Net requires, `verify_dataset_integrity.py:161`); exact groups kept whole and copies of test cases excluded; `SHA256SUMS` verifies with `sha256sum -c` and `shasum -a 256 -c` (a truncated file → `FAILED`, rc 1); M25 (D5) killed. Gaps: F1, F2, F3, F8, minor 1. "Сухий прогін друкує хеші" not verified. |
| P2-01 | **resolved** | `lr_axis` matches nnU-Net (`default_preprocessor.py:56` transpose; 2D patch `(1, *ps)`, `data_loader.py:38-41`). The test extracts the real function via AST, so it cannot drift. T1 (= M31), T2 and T3 killed. Trainer wiring is checked by text only (T4 survives). |
| P2-07 | **partly** | Default is personal; product needs a filled record. The record is unfilled (owner's step), so the audit's criterion is not met. F1, F6, minor 3, 6, 9. |
| P2-08 | **partly** | Purpose, three sha256 values and counts in `model.json`, behaviourally tested (S9, S10 killed). Registry entry invalid YAML (F4). Hashes only (minor 4). |
| P2-11 | **not verified** | The new phantom-record calls match the real signatures (`qa/orientation.py:208, 216`, `provenance.py:59`, `ids.py:91`). Run not completed; no skip guard (F7). |
| P3-03 | **resolved** | README:495-499 names exactly the two `weights_only=False` sites (`nnunet/model.py:269`, `nnunet/trainers.py:194`); the rest goes through `safe_torch_load` (`model.py:104-127`). |
| P3-06 | **partly** | Prepend when absent (`:84-85`); self-test count logged (`:374-377`). Minor 8; S6 survives. |
| P3-07 | **resolved in code, untested** | `teeth.py:279`. The name is only ever compared with `"enamel"`. E1 is equivalent under the shipped 1.5. `max(0.0)` deferred as declared. Minor 10. |
| P3-08 | **partly** | Minor 2. |

**Audit top action 3** ("до запуску пода: список S-INT, перевірка дублікатів, sha256 архівів, маніфест у моделі, запис про лист-дозвіл"):
- **Mechanisms exist:** test-list handling, in-dataset exact duplicates, archive sha256, model hashes.
- **Still missing:** an S-INT list, the check against ToothFairy2 and near duplicates, the filled record, and phase 4 approval.

The pod must not start for product weights.

## 4. Mutants (31: 21 killed, 10 survived; each in its own scratch copy, one change, one pytest at a time)

| id | change | tests run | result |
|---|---|---|---|
| T1 | `ax = lr_array_axis` (= audit M31) | `test_nnunet_axes.py` | killed (5 failed) |
| T2 | `ax = transpose_forward[lr_array_axis]` | same | killed (3 failed) |
| T3 | no 2D shift | same | killed (7 failed) |
| T4 | trainer drops `inference_allowed_mirroring_axes = axes` | same | **survived** |
| T5 | trainer uses `lr_axis([0,1,2], dim)` | same | killed (text check) |
| L1 | em dash counts as filled | `test_pod_script.py` | killed |
| L2 | field matched anywhere in the line | same | survived (equivalent on the shipped table) |
| S1 | licence gate skipped | `test_pod_script.py`, `test_runpod_script.py` | killed |
| S2 | default `PURPOSE=product` | same | killed (4 failed) |
| S3 | `TEST_LIST_SHA256` never compared | same | killed |
| S4 | product without `TEST_LIST` | same | killed |
| S5 | step 4 `--test-list` only in a comment | same | **survived** |
| S6 | PATH never prepended | same | **survived** |
| S7 | `SHA256SUMS` written to another file | same | **survived** |
| S8 | registry sha256 of the results zip | same | **survived** |
| S9 | `manifest_sha256` = sha of splits | same | killed (3 failed) |
| S10 | personal note says "for the product" | same | killed |
| S11 | personal `TAG` = product `TAG` | same | **survived** |
| S12 | personal uses dataset ID 502 | same | **survived** |
| D1 | no Ts→Excluded move | `test_datasets.py` | killed |
| D2 | no Tr→Ts move | same | killed |
| D3 | no `numTraining` rewrite | same | killed |
| D4 | unknown test ID passes | same | killed |
| D5 | test cases stay in the pool (= audit M25) | same | killed |
| D6 | copies of the test case stay | same | killed |
| D7 | no duplicate units | same | killed |
| D8 | constant hash | same | killed (2 failed) |
| D9 | no move back to training | same | killed |
| D10 | re-import looks in `labelsTr` only | same | killed |
| D11 | hash ignores shape | same | survived (practically equivalent) |
| E1 | method name hard-coded `"crest+1.5mm"` | `test_v0_fixes.py`, `test_analysis.py`, `-k "estimated_cej or cej_from_enamel or root_filling_from_an_estimated_cej"` | survived (equivalent at 1.5) |

## 5. Commands run and what was not run

**Setup for every pytest.** Venv `/home/claude/dental_os/.venv/bin/python`, `PYTHONDONTWRITEBYTECODE=1`, under `flock …/audit/pytest.lock timeout 900 nice -n 10`, with `-q -p no:cacheprovider -o addopts= -W ignore -m "not slow" -p no:logging`.

- `bash -n scripts/runpod_ct.sh` → OK.
- **Baseline on the worktree:**
  - `test_nnunet_axes.py` → `8 passed in 0.02s`
  - `test_pod_script.py` → `6 passed in 0.33s`
  - `test_datasets.py` → `8 passed in 11.42s`
  - `test_runpod_script.py` → `4 passed in 0.13s`
- `test_nnunet_smoke.py -m slow` → exit 124, no summary line: **not run to completion (killed by timeout at step 2)** (F7).
- **Gate matrix:** `env -i PATH=/usr/bin:/bin WORKSPACE=<scratch> PYTHON=/usr/bin/python3 <vars> bash <copy>/scripts/runpod_ct.sh check`, 25 settings:
  - **PURPOSE:** unset, `personal` or empty → rc 0 (personal 602); `Product` or `prod` → 2; product without a list → 2.
  - **Licence record:** with a list and the record unfilled or half-filled → 2; filled → 0.
  - **List file:** missing or a directory → 2; unreadable → 1; empty or blank → **0**.
  - **Seal (`TEST_LIST_SHA256`):** matching → 0; the right hash in upper case → 2; wrong → 2.
  - **SMOKE:** `SMOKE=1` product → 0.
  - **Dataset:** ToothFairy2 product with a list → 0, without → 2; `toothfairy4` → 2.
  - **`DATASET_ID` overrides:** both → 0.
- **Other checks, no pytest:**
  - licence-record matrix (F6);
  - step-8 emulation and `yaml.safe_load` (F4);
  - `SHA256SUMS` round trip;
  - status/stop emulation (F5);
  - `probe_splits.py` and the set-vote probe (minor 1);
  - self-test emulations A–D (F1);
  - `guard_private_files.py` → exit 0;
  - 31 mutants (§4);
  - read-only reading of nnU-Net 2.8.1 source (the copy my smoke run installed).
- **Not run:**
  - the rest of the dental-ct suite (one file per process; only the stage's tests, `test_runpod_script.py` and targeted E1 tests);
  - any torch test (no torch in the venv);
  - the slow test beyond step 2, and not again, per the coordinator;
  - nnU-Net planning itself (fingerprint reuse established from source, not executed);
  - real ToothFairy data; near-duplicate behaviour (not implemented);
  - the Project note (outside the repo).

**Memory.** Nothing new about the user, and memory was not used for this review.
