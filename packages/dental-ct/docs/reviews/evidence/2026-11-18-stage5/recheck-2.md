# Recheck 2: dental-ct stage 5 (`af8e686..16dada3`; R1–R7 fixes in 725fff8)

**Setup.**
- **Worktree:** read-only. `/home/claude/wt_s5` was at 16dada3 with a clean status before and after.
- **Copies:** all work on `git archive` snapshots in `/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/review5/recheck2/`.
- **Tests:** every pytest ran under the shared lock, one at a time, with `MALLOC_ARENA_MAX=2`, using the venv. The one exception is the slow dry run, which used the system `python3` as you allowed.
- **Disk:** the dry run's 5.7 GB folder and my earlier mutant copies (1.2 GB) are deleted.

## 1. Verdict

**Ready for main as code.**
- R1–R7 are fixed correctly, and each fix fails a test when it is undone: 37 mutants, 34 killed. The 3 survivors are an untested cosmetic message, an equivalent change and values outside int16.
- The slow dry run passed in my own run on 16dada3 (35 min 18 s), so P2-11 now has two independent passes.
- Nothing new blocks landing; the new findings are minor or nits.
- The product pod stays off-limits for the reasons the record gives: no S-INT list, phase 4 not approved, permission record unfilled. P1-09 therefore stays partly done, by design.

## 2. R1–R7

| # | Status | Pinned by (my mutant killed) | My checks |
|---|---|---|---|
| R1 stale `run.pid` | **fixed** | `test_a_stale_run_pid_is_no_run` (R1b, R1c, R1d), `test_status_and_stop_find_…` (R1e), fake-pod `start` test (R1a) | See R1 notes below. Gap: the new "Запуск уже завершився" branch of `start` is untested (R1f survives). |
| R2 list with no ID | **fixed** | `test_a_list_with_no_id_never_passes_the_gate[C, C.UTF-8]` (R2a, R2e, N15), CLI test (R2d), `test_exact_duplicates_…` (R2c) | See R2 notes below. |
| R3 hash memory | **fixed** | `test_the_voxel_hash_is_taken_piece_by_piece` (R3a–R3d, D11, N26) | See R3 notes below. |
| R4 pipeline wiring | **fixed** | fake-pod tests (N5, N23, N35, N36, N38 — all five of my survivors) | See R4 notes below. |
| R5 done before checksums | **fixed** | `test_a_run_is_done_only_after_its_checksums` (R5) | nit 11 |
| R6 relative `PYTHON` | **fixed** | `test_the_purpose_decides_…` (R6) | `PYTHON=no/such/dir/python` → rc 2 with its message (nit 6) |
| R7 yes/no field, `env -u` | **fixed** | yes/no test (R7b, R7c), step-4 import test (R7a: `licences=unset`) | See R7 notes below. |

**R1.**
- I used only my own processes.
- A stale `run.pid` holding my `sleep`'s PID: `status` → "Не запущено"; `start` goes ahead; `stop` leaves the sleep alive.
- `stop` on a live pipeline sends SIGTERM to its group; the EXIT trap removed `run.pid` and no FAILED archive appeared.
- Subshells do not run the EXIT trap.
- `start` on a run that ends at once shows its log (after its 10-second wait).

**R2.**
- I ran the gate on 14 list files under both C and C.UTF-8; the results were identical.
- Refused with rc 2: empty, blank, BOM-only, BOM with blank CRLF lines, NBSP-only.
- Refused with rc 2 as "not UTF-8": UTF-16 with a BOM, latin-1.
- The real CLI refuses BOM-only, blank and UTF-16 lists before any conversion, in both locales.

**R3.**
- Same digest as the whole-array formula for 14 in-range cases: float32 with a partial last piece, reversed, transposed and strided views, float64, int16, int32, uint16, uint8, bool, 1-D, 2-D and empty arrays.
- Peak extra memory:

| volume | extra memory |
|---|---|
| already LPS | about 0 |
| stored RPI, int16 | one copy, 2.1 bytes/voxel |
| stored RPI, float32 | one copy, 4.1 bytes/voxel |
| before the fix | 12–16 bytes/voxel |

**R4.**
- The stub CLI accepts any arguments. To close that gap, I checked that the real `dentalct.cli` parser accepts the exact `import-dataset` argv the script builds, for personal and product, with and without `--test-list`.
- `install-trainers`, `evaluate`, `export-model` and nnU-Net run for real only in the slow run, which passed.

**R7.**
- I tested 22 values. Only a bare yes opens product training: «так», «Так!», «ТАК», quoted «так», «т а к», «Yes.», «YES».
- Refused: any sentence («так, але …», «так — див. лист», «так/ні»), «tak», «y», «да», «ні», and a Latin-«a» homoglyph.
- `env -u DENTALCT_LICENCES_MD` sits on the step-4 import. The gate's own call already read an explicit path under `-I`, so the variable never reached it.

## 3. The slow dry run (P2-11) and the self-test fix

**My run.**
- Command: `flock <lock> env MALLOC_ARENA_MAX=2 PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=<snapshot>/src DENTALCT_CONFIG=<snapshot>/configs PYTEST_ADDOPTS=--basetemp=<mine>/smoke/selftest timeout 3300 nice -n 10 python3 -m pytest -m slow tests/test_nnunet_smoke.py -q -p no:cacheprovider -o addopts= --basetemp=<mine>/smoke`.
- Environment: system Python with torch 2.15.0+cu132 and nnU-Net 2.8.1; disk had 20 GB free; I held the lock 11:09–11:44.
- Result: **`1 passed in 2117.94s (0:35:17)`**, rc 0.
- Inner self-test: `883 passed, 3 skipped, 1 deselected, 2265 warnings in 1857.46s (0:30:57)`. That is one more skip than the record's 884 passed / 2 skipped; I did not check which test it was.
- Outputs: both archives verify with `sha256sum -c`; `model.json` says personal, `dry_run`, 4 cases, with the fingerprint hash.
- Same side effect as your runs: `install-trainers` rewrote `/usr/local/lib/python3.13/site-packages/nnunetv2/training/nnUNetTrainer/variants/dentalct/nnUNetTrainer_dentalct.py`, from the same code.
- `dentalct` has no `__init__.py`, so it resolved as a namespace over my snapshot first and the editable `wt_s5` checkout second. Both are at 16dada3, so the code tested is the same.

**The self-test fix is right for a default pod.**
- The package's addopts are `-q -m 'not slow'`. With them, the old command prints no summary line; the new one does. I saw this on a small test file and on the full suite above.
- With `-v`, pytest prints `=== 13 passed in … ===`, which the grep also matches.
- "No tests ran" exits with code 5, which stops the run through the exit code.
- Caveat: step 2 inherits `PYTEST_ADDOPTS` (finding 1).

**The fake pod's silent-pytest case tests it, mostly.**
- `test_a_self_test_without_a_summary_line_stops_the_run` kills ST2 (drop the stop) and ST3 (the old grep inside the echo).
- ST1 (drop `-o addopts=`) is killed only by a text assertion: the fake pytest ignores its arguments. So the `-qq` behaviour itself is pinned by text and by the slow run.

**The smoke test's last check is meaningful but weaker than intended** (finding 3).
- In my run the map was `unnumbered_unsided`:
  - the dentition was "mixed" (rule 3.6);
  - the orientation was unconfirmed because the noise map's anatomy contradicts the header on lr and ap, although lr was "trusted because … (its record)".
- So the `136 pulp_36` branch did not run in my pass, and according to the record not in yours either.
- The mask itself held no numbered or sided class (I checked it by hand).

## 4. New findings (minor and nit only)

1. **minor — step 2 inherits `PYTEST_ADDOPTS`.** I probed the real pytest with step 2's flags.
   - `PYTEST_ADDOPTS=-q` → no summary → the run stops at step 2, blaming pytest.
   - `PYTEST_ADDOPTS=-k <name>` → `1 passed, 12 deselected` → the self-test silently shrinks and the run goes on.
   - Fix: add `-u PYTEST_ADDOPTS` to step 2's `env` and pass `--basetemp="$RUN/selftest-tmp"` explicitly. Your dry-run command would then not need `PYTEST_ADDOPTS`.
2. **minor — the FAILED archive leaves out `selftest.txt`.** `on_error` zips only `run.log import_report.txt metrics ditto` (`runpod_ct.sh:324`). The new no-summary message says "перевірте …/selftest.txt", but that file stays on the pod; I reproduced this with a fake Python. Fix: add `selftest.txt` to the list (it holds synthetic-test output only).
3. **minor — the smoke test's last check** accepts either block cause without saying which, checks the colour table but not the mask, and its numbered branch has not run in any recorded pass.
   - History: b92cd91 required a dentition block with the sides kept. 93795c3 relaxed that. 60743e0 then fixed the study ID (the cause of the unconfirmed orientation) but kept the relaxation, and my run shows the noise anatomy can still leave the orientation unconfirmed.
   - Suggestion: assert that `out["info"]["qa"]` gives one of the two expected causes.
   - Suggestion: check the mask's values, not only the table's.
   - Suggestion: keep "numbered classes reach the table" in a deterministic test, for example the predict post-processing on the phantom's ground-truth labels.
4. **minor — R1's new `start` branch is untested (R1f survives).** It shows the log when a run ends before `start` sees its `run.pid`. It works (I checked by hand), but it waits the full 10 s. Fix: a fake-pod `start` test with `FAKE_NO_ENV=1 SMOKE=1`.
5. **minor — the record's traceability.**
   - It cites `docs/reviews/evidence/2026-11-18-stage5/`, which exists only on `wip/ct-land-stages2-5`, not on the stage branch.
   - Its slow pass names `75ee1cb`, a pre-rebase hash not on the branch. That commit's dental-ct tree equals 60743e0's apart from two stage 2–4 records.
   - The evidence's counts do match the record: 28/28, 23/23 twice, Q1–Q3 killed; K0 is a control that only edits a comment.
6. **nit — a missing interpreter is not caught.** R6 refuses a relative path to a missing folder. But `PYTHON=python3.99`, an absolute path that does not exist, or a missing file in an existing folder all pass the top check:
   - `check` passes a personal run (rc 0);
   - a product check fails with "command not found" followed by "TEST_LIST: список не прочитати як текст UTF-8", which blames the list.

   Fix: add `[ -x "$PY" ] || exit 2` with a message after resolving the path.
7. **nit — non-ID lists are refused only after the conversion.** A zero-width space, UTF-16 without a BOM, a NUL byte or a `# S-INT` comment line pass the gate (1–3 "IDs") and the CLI's emptiness check; only `make_splits` refuses them, after the whole set is converted. This fails closed but costs the import on a paid pod. Fix: compare the list with the source case IDs in `cmd_import` before `build_dataset`.
8. **nit — `is_pipeline` matches any checkout's pipeline.** It matches `runpod_ct.sh _pipeline` by basename, by design (the test's "elsewhere" case). With PID reuse and two pipelines on one pod, `stop` could kill the other workspace's run. Optional fix: compare WORKSPACE from `/proc/<pid>/environ`, or the start time against `run.pid`'s mtime.
9. **nit — out-of-int16 values now clip** (40000 → 32767, where the earlier code gave −25536) under the same `HASH_OF` tag. Harmless, because no manifest from the earlier code exists outside test runs. R3e (no clipping) is untested.
10. **nit — platform assumptions in the pod tests.**
    - The skip reason says "needs bash", but the condition checks bash and `sha256sum`.
    - The fake-pod `start` test also needs `setsid` and GNU `tail --pid`, so it would fail on a Mac with Homebrew coreutils.
    - `LC_ALL=C.UTF-8` silently falls back to C where that locale is missing.

    Suggestion: skip these tests unless on Linux.
11. **nit — a failed step 8 leaves its first pair of archives behind.** They have no checksums and sit beside the re-run's archives under another timestamp.

## 5. Mutants on 16dada3

37 mutants. Each was applied in turn to one working copy and the file was restored afterwards; the working copy was identical to the snapshot at the end.
- **Recheck-1 survivors:** 14 of my 15 re-run; 13 killed, L2 equivalent. E1 was not re-run: `teeth.py` and its threshold are unchanged, so it stays equivalent at 1.5.
- **New mutants:** 23 for the fixes; 21 killed.

| ID | change | tests | result |
|---|---|---|---|
| N5 | `start` writes no pointer | pod | killed (`test_start_runs_the_pipeline_…`) |
| N23 | a dry run installs again | pod | killed (`test_a_dry_run_installs_nothing_…`) |
| N35 | pipeline skips the applied-list check | pod | killed (`test_the_pipeline_stops_on_another_split_…`) |
| N36 | pipeline skips the training-split check | pod | killed (same) |
| N38 | step 8 archives the environment's list | pod | killed (`test_start_runs_…`) |
| L2 | field matched anywhere in its row | pod+data | survived (equivalent) |
| D11 | hash leaves the shape out | data | killed (`test_the_voxel_hash_…`) |
| N10 | two copies in the list not logged | data | killed |
| N11 | copies' different orientation fixes not logged | data | killed |
| N12 | failed case removed from Tr only | data | killed |
| N13 | set vote looks in Tr only | data | killed |
| N15 | list reader keeps the BOM | pod+data | killed (4) |
| N26 | no reorientation to LPS | data | killed |
| N37 | CLI keeps no copy of the applied list | data | killed |
| R1a | no EXIT trap | pod | killed (2) |
| R1b | any live PID is a pipeline | pod | killed |
| R1c | `running_pid` without `is_pipeline` | pod | killed |
| R1d | `live_runs` without `is_pipeline` | pod | killed |
| R1e | cmdline read without NUL→space | pod | killed |
| R1f | `start` shows nothing when the run ended at once | pod | **survived** (finding 4) |
| R2a | gate counts with `wc -w` | pod | killed (2) |
| R2c | `make_splits` takes an empty list | data | killed |
| R2d | CLI takes an empty list | data | killed |
| R2e | a non-UTF-8 list reads as empty | pod+data | killed (3) |
| R3a | hash in one piece | data | killed |
| R3b | floats truncated, not rounded | data | killed |
| R3c | pieces in reverse order | data | killed |
| R3d | partial last piece dropped | data | killed (3) |
| R3e | floats outside int16 not clipped | data | **survived** (nit 9) |
| R5 | `mark_done 8` before the checksums | pod | killed |
| R6 | relative `PYTHON`'s folder unchecked | pod | killed |
| R7a | step-4 import takes `DENTALCT_LICENCES_MD` | pod | killed |
| R7b | any text fills the yes/no field | pod | killed (25) |
| R7c | a sentence starting with yes fills it | pod | killed (2) |
| ST1 | step 2 without `-o addopts=` | pod | killed (text assertion only) |
| ST2 | no-summary self-test does not stop | pod | killed |
| ST3 | step 2 as before the fix | pod | killed |

"pod" = `test_pod_script.py` + `test_runpod_script.py`; "data" = `test_datasets.py`. Results are in `/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/review5/recheck2/mutants3.jsonl`.

## 6. Runs, and what I did not check

**Baseline at 16dada3 (venv):**
- `test_pod_script.py`: 67 passed
- `test_runpod_script.py`: 4 passed
- `test_nnunet_axes.py`: 13 passed
- `test_datasets.py`: 16 passed
- `test_nnunet_smoke.py -m slow`: 1 skipped ("could not import 'torch'")

My first baseline task was stopped at the 30-minute background limit while still waiting for the lock. `test_datasets.py` and the smoke-skip check were re-run afterwards.

**Other runs.**
- The self-test probe: 7 pytest runs on `test_nnunet_axes.py`, under the lock.
- The dry run described above.
- Probes without pytest: the gate matrices, the CLI refusal, R6/R7 values, PID scenarios, R3 digest and memory, the argv contract, the FAILED-archive contents.
- `scripts/guard_private_files.py` on the 12 dental-ct files changed since my last recheck: exit 0. The added dates are audit and run dates.

**Not checked.**
- E1 (equivalent, as explained in section 5).
- A product run end to end, real or fake: the fake pod runs personal `SMOKE=1` only. The product path is covered by the gate tests, the `_import` / `_check_*` / `_finish` tests and my argv check.
- GPU runs, real ToothFairy data and nnU-Net planning on real data.
- Near-duplicate and same-patient checks (not implemented, as declared).
- The landing tree's full suite (the record gives 879 passed, 3 skipped), apart from the inner self-test of my dry run.
- Which test was the extra skip in that inner self-test: I deleted the folder before looking.
- `PYTEST_ADDOPTS` on a real RunPod; I probed it locally only.
- The Project notes outside the repository.
