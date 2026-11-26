## message
# Recheck 5: dental-ct stage 5 fixes (`4c796e3..a10a7a7`, `wip/dental-ct-stage5`)

**Setup.** Read-only. `/home/claude/wt_s5` was at HEAD `a10a7a7` with a clean status at the start and the end. Every pytest ran under the shared lock with `timeout 900 nice -n 10` and the venv interpreter. `test_nnunet_smoke.py` was not run, and the system `python3` was used for nothing. Scratch: `/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/review5/recheck/` (`logs/`, `mutants2.tsv`, `make_mutants2.py`, `gate/`, `probe/`). As in round 1, the report exists only as this message.

## 1. Verdict

**The fix commit resolves nearly everything I raised; it is not yet ready to close P1-09.** F1, F2, F4, F5, F6 and F7 are fixed, and 7 of my 10 surviving mutants are now killed. The 3 still alive are equivalent.

**Four things remain:**
- a byte-order-mark-only test list still passes the product gate under a UTF-8 locale (it counts as one ID) while nothing is held out;
- a stale `run.pid` can make `stop` kill an unrelated process;
- the new source-volume hash costs about 12–16 bytes per voxel per import worker;
- how the pipeline calls the new checks is still untested (5 script mutants survive).

## 2. Status of my round-1 findings

| # | Status | Evidence |
|---|---|---|
| F1 self-test breaks product runs | **resolved** | Tests use synthetic records (`_record`, `_pkg`) and a clean environment (`_run`). Step 2 runs under `env -u PURPOSE -u TEST_LIST …`. Worst case, with the real record filled **and** `PURPOSE=product TEST_LIST TEST_LIST_SHA256 DATASET=toothfairy2 DATASET_ID=501` inherited: `test_pod_script.py` 44 passed, `test_runpod_script.py` 4 passed. |
| F2 fingerprint reuse | **resolved** | `--verify_dataset_integrity --clean` in step 5. `model.json` records the sha256 of `dataset_fingerprint.json` and `splits_final.json`. Not executed (no nnU-Net in the venv); in nnU-Net 2.8.1's source, `--clean` means `overwrite_existing=True`. Only a text check guards it (N3). |
| F3 sealed list | **partly** | Done: an empty or blank list is refused; `TEST_LIST_SHA256` is required and compared case-insensitively; `check_applied_test_list` and `check_training_split` work (N1, N2 killed); the applied list is copied into the dataset folder and archived from there. Residuals: R2 (BOM-only list); the pipeline's calls of both checks and the archive source are untested (N35, N36, N38, N37 survive). |
| F4 registry YAML | **resolved** | `pod_finish.py registry` uses `yaml.safe_dump`, and a test parses the printed block, including a note with colons (S8 killed). |
| F5 status/stop/re-attach | **resolved, with regression R1** | With a live product run, plain `status` → `Працює (ct-run-toothfairy3-product, процес …), крок: 6`; `start PURPOSE=personal` → "уже йде інший запуск"; plain `start` re-attaches. A finished run reports `Завершено … results_ct_tf3_20900101_0000.zip` (exact glob, not the personal zip). N6 killed; N5 (pointer not written by `start`) survives. |
| F6 placeholders | **resolved** | The date must parse. Placeholders, dashes, `<…>` and fewer than 3 letters do not fill a field (31-value test; N30–N32 killed). Residual R7. |
| F7 smoke test / install | **resolved** | Test: `importorskip("torch")`, `importorskip("nnunetv2")`, `PYTHON=sys.executable`, run settings filtered (read, not run). Script, with a fake Python that only records calls: `SMOKE=1` → rc 2 and only the import probe was called. `SMOKE_INSTALL=1` → `pip install`, then `[env] pip відмовив … --break-system-packages`, announced. The suite does not test the guard (N23 survives). |
| F8 duplicates | **partly** | ToothFairy2 product refused (N19 killed). The hash is of the LPS source before resampling, equal across 1.0 and 1.2 mm imports (N25 killed). Old rows are re-hashed (N27 killed). An orientation-fix mismatch is logged but untested (N11). Near duplicates and same-patient checks are not done (declared). New cost: R3. |
| F9 text-only tests | **partly** | New behavioural tests kill T4, S5, S6, S7, S8, S11, S12. The pipeline wiring is still untested (R4). |
| Minor 1 make_splits edges | **resolved** | Re-probed: the fresh conversion wins (`'P011 v2 (re-converted)'`); a stray goes to `imagesExcluded` (`numTraining` 9 = train + val); the set vote flips a case in `imagesTs` without crashing; failed cases are removed from all three folders. A re-split without a list and two copies inside the list are warnings only. Untested: N10, N12, N13. |
| Minor 2 P3-08 | **partly** | README:895 keeps "~16 хв" with the audit's 20,5 хв next to it. `docs/architecture.md:140` "≈2–4 min" is unchanged. |
| Minor 3 licences.md | **resolved** | Contradictions fixed. The `SOURCES` note now says "OQ32, answered 2026-11-01". |
| Minor 4 P2-08 lists | **resolved** | `model.json` carries each part's cases with voxel hashes, the hashes of both split files and the fingerprint, and the init checkpoint. |
| Minor 5 vacuous test | **resolved** | `test_runpod_script.py:25-27` now checks the personal folder and that no pointer was written. |
| Minor 6 SMOKE + product | **resolved** | Refused (N18 killed). A dry-run note is added and no registry entry is printed (N28, N34 killed). |
| Minor 7 `DATASET_ID` / globs | **resolved** | A mismatched `DATASET_ID` is refused (N17 killed); globs are `results_${TAG}_[0-9]*.zip`. |
| Minor 8 PATH | **resolved** | `PY_BIN` goes first in PATH (S6 killed); a relative `PYTHON` is made absolute. New nit R6. |
| Minor 9 CLI gate | **resolved** | `check_licences` reads the record (N16 killed). |
| Minor 10 schema enum | **not changed** (declared) | — |
| Minor 11 privacy | **resolved** | Refusals print counts, not IDs (N14 killed). `utf-8-sig` is used but untested (N15). |

## 3. New findings (most severe first)

### R1 — should-fix (widened by the F5 change): a stale `run.pid` whose PID was reused makes status lie, blocks `start`, and makes `stop` kill an unrelated process
- **What is wrong.** `run.pid` is never removed when a pipeline ends, and `live_runs` and `running_pid` trust `kill -0` alone.
- **Evidence.** I took a finished product run (`.done_8`) and wrote into its `run.pid` the PID of an unrelated `setsid` sleep of mine:
  - `status` → `Працює (ct-run-toothfairy3-product, процес 31201), крок: 6`;
  - `start PURPOSE=personal` → "уже йде інший запуск";
  - `stop` → `Зупинено (…)`, and that unrelated sleep was killed: `kill -TERM -- -<its pgid>`.
- **Why it matters on a pod.** After Stop/Start, PIDs restart from low numbers, so Jupyter or `sshd` can hold an old pipeline PID. The mechanism existed before for one folder; the pointer and the scan over every folder widen it.
- **Fix.** Add `trap 'rm -f "$PIDF"' EXIT` in `cmd_pipeline`, and before trusting a PID verify `/proc/$pid/cmdline` contains `runpod_ct.sh _pipeline` (or store and compare its start time).

### R2 — should-fix (residual of F3): a byte-order-mark-only list passes the "≥ 1 ID" gate under a UTF-8 locale and holds out nothing
- **Evidence.**
  - `printf '\xef\xbb\xbf' | LC_ALL=C.utf8 wc -w` → `1`.
  - `LC_ALL=C.utf8 PURPOSE=product TEST_LIST=bom_only.txt TEST_LIST_SHA256=<its sha> … check` → rc 0, "тестовий список: 1 ID". In the C locale it gives 0 ID and rc 2.
  - The CLI reads the file with `utf-8-sig` → `[]`; `make_splits` treats `[]` like no list (`datasets.py:658`); `check_applied_test_list` passes because the sha256 values match. The product weights then train on everything.
  - A zero-width-space-only list also passes the gate but is refused at import.
- **Fix.** Count IDs with the CLI's own parser (Python `utf-8-sig` + `split()`), and refuse in `cmd_import` / `make_splits` when `--test-list` is given but yields no IDs.

### R3 — should-fix: the new hash multiplies step 4's memory per worker
- **What is wrong.** `voxel_sha256` now makes a float64 copy, a rounded float64 copy and an int16 copy of the full-resolution source (`np.round(np.asarray(arr, dtype=np.float64)).astype(np.int16)`), and `lps_voxel_sha256` adds the `DICOMOrient` and array copies.
- **Evidence** (`hash_memory.py`, under the lock, 16.8 M voxels, peak `ru_maxrss` growth):

  | hash | extra peak |
  |---|---|
  | old (int16 output array) | 0.0 bytes/voxel |
  | new, int16 source | **12.2 bytes/voxel** |
  | new, float32 source | **16.2 bytes/voxel** |

  This is a lower bound, since `ru_maxrss` already included freed arrays. That is about 1.2–1.6 GB extra per 100 M voxels for each of up to 16 import workers. I did not check the actual ToothFairy3 volume sizes.
- **Fix.** Hash slab by slab (round and cast each z-slab, then `h.update`), or cast integer arrays straight to int16 without float64.

### R4 — should-fix (tests): how the pipeline calls the new checks is untested
These mutants survive the new suite:
- N35: the pipeline no longer calls `check_applied_test_list`;
- N36: it no longer calls `check_training_split`;
- N38: step 8 archives the `TEST_LIST` from the environment again instead of the applied copy;
- N5: `start` no longer writes the pointer;
- N23: the SMOKE install guard is gone;
- datasets/CLI: N10 (no warning for two copies in the list), N11 (no orientation-mismatch log), N12 (failed cases removed only from `Tr`), N13 (set vote looks only in `Tr`; the round-1 crash would come back), N15 (no BOM strip), N37 (the CLI does not copy the applied list).

**Fix.** Run `_pipeline` through steps 4–6 with stub `python` and nnU-Net commands on a temporary PATH, or at least assert the call sites. Add unit tests for the dataset items.

### R5 — minor (ordering regression)
`mark_done 8` (`runpod_ct.sh:706`) now comes before `finish_outputs` (707), which writes `SHA256SUMS` and prints the registry entry. If those fail, the run is "done" and a re-run returns "Попередній запуск завершено" without them; before the fix the checksums came first. Fix: swap the two lines.

### R6 — minor: a wrong relative `PYTHON` silently becomes `/python`
`PYTHON=no/such/dir/python … check` prints `cd: no/such/dir: No such file or directory` and continues with rc 0, because the `cd` fails inside `$(…)` at `:99`. Fix: refuse when the folder does not exist.

### R7 — minor (residual)
- The record check tests that each field is filled, not what it says: "Що дозволено: не дозволено" counts as filled. Fix: an explicit yes/no field that must say "так".
- `DENTALCT_LICENCES_MD` redirects the CLI's record path (for tests); the pod gate itself always reads `$CODE/docs/licences.md`.

## 4. Per-audit-finding status after the fixes

| Finding | Status |
|---|---|
| P1-09 | **partly**: R2 and R4 remain; R1 is operational; the near-duplicate and same-patient checks, the S-INT list and phase 4 approval are still outstanding. |
| P2-01 | **resolved**: the stub-parent test kills T4. |
| P2-07 | **partly**: the mechanism is complete in the script and the CLI; the record itself is unfilled (the owner's step); R7. |
| P2-08 | **resolved** |
| P2-11 | **not verified**: the slow test was not run, per instruction; its skip guard is now present. |
| P3-03 | **resolved** (unchanged) |
| P3-06 | **resolved**; R6 is a nit. |
| P3-07 | **resolved in code, untested**: E1 is equivalent; the schema enum is still `crest_plus_1_5mm` (declared). |
| P3-08 | **partly** |

## 5. Mutants (46: 31 killed, 15 survived; each in its own copy, one pytest at a time)

**Round-1 survivors, re-made on the new code:**

| id | change | result |
|---|---|---|
| T4 | trainer drops the inference mirroring axes | **killed** (6) |
| S5 | step-4 test list only in a comment | **killed** |
| S6 | `PY_BIN` not moved first | **killed** |
| S7 | `SHA256SUMS` written to another file | **killed** (3) |
| S8 | registry sha256 of the results zip | **killed** (2) |
| S11 | personal `TAG` like product | **killed** (3) |
| S12 | personal uses dataset ID 502 | **killed** (2) |
| L2 | field matched anywhere in the line | survived (equivalent on the real table) |
| D11 | hash ignores shape | survived (practically equivalent) |
| E1 | method name hard-coded `"crest+1.5mm"` | survived (equivalent at 1.5) |

**New, pod script** (`test_pod_script.py` + `test_runpod_script.py`):
- **Killed:** N1 (applied-list check off), N2 (training-split check off), N3 (no `--clean`; text check), N6 (`live_runs` empty), N17 (any `DATASET_ID`), N18 (SMOKE + product allowed), N19 (ToothFairy2 product allowed), N20 (init checkpoint allowed), N21 (seal compared case-sensitively), N22 (empty list allowed), N28 (dry run prints a registry entry), N39 (step 2 keeps `PURPOSE`; text check).
- **Survived:** N5 (`start` writes no pointer), N23 (SMOKE installs again), N35 (pipeline skips the applied-list check), N36 (pipeline skips the split check), N38 (step 8 archives the environment's list).

**New, `pod_finish.py`:** N29 (no case lists in the metadata) and N34 (no dry-run note): **killed**.

**New, licence record** (`+ test_datasets.py`): N30 (no date check, 7 failed), N31 (no prefix placeholders), N32 (`<…>` fills a field): **killed**.

**New, datasets / CLI** (`test_datasets.py`):
- **Killed:** N7 (`_place_case` leaves copies), N8 (strays stay), N9 (no unseal warning), N14 (refusal prints IDs), N16 (CLI skips the record), N25 (hash after resampling), N27 (old rows not re-hashed).
- **Survived:** N10, N11, N12, N13, N15, N37; N26 (no `DICOMOrient`; equivalent on fixtures that are already LPS).

## 6. Commands run and what was not run

- **Diff:** 13 files, +1097 / −292.
- **Baseline at `a10a7a7`:**
  - `test_pod_script.py` → 44 passed
  - `test_nnunet_axes.py` → 13 passed
  - `test_runpod_script.py` → 4 passed
  - `test_datasets.py` → 10 passed (12.25 s)
- **F1 emulation:** record filled, pod variables inherited → 44 passed and 4 passed.
- **Gate:** `check` in scratch copies with the venv as `PYTHON`, 26 settings in the C locale and 2 under `LC_ALL=C.utf8`:
  - **personal:** no `PURPOSE` or an empty one → rc 0 (personal 602); `prod` → 2.
  - **product, list and seal:** without a list → 2; list without the seal → 2; record unfilled → 2; record filled → 0; upper-case seal → 0; wrong seal → 2; empty, blank, BOM-only or zero-width-space list (C locale) → 2; CRLF list → 0; unreadable `/proc/1/mem` → 1.
  - **other refusals:** ToothFairy2 product → 2; SMOKE + product → 2; init checkpoint → 2.
  - **`DATASET_ID`:** mismatch → 2; matching → 0.
  - **UTF-8 locale:** BOM-only list → **0**; zero-width-space list → 0.
- **Other probes:** the pointer scenarios (with my own `setsid` sleeps only), the SMOKE guard with a fake Python, `probe_splits2.py`, the set-vote probe, and `hash_memory.py` (under the lock).
- **One command was refused.** The tool's safety check blocked a command containing `rm -rf` of my own scratch subfolder `gate/ws6`, so it was not run. I used a fresh folder instead; nothing needs deleting.
- **Not run:**
  - `test_nnunet_smoke.py`, per instruction;
  - the rest of the suite (only the changed files plus targeted E1 tests);
  - nnU-Net planning itself (no nnU-Net in the venv);
  - real ToothFairy data;
  - the near-duplicate checks (not implemented).

**Memory:** nothing new about the user.
