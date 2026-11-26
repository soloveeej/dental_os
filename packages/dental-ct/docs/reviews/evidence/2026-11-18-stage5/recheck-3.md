# Recheck 3: dental-ct stage 5 (fixes 07f8e8b, record b8ddfd2)

**Setup.**
- **Worktree:** read-only. `/home/claude/wt_s5` was at b8ddfd2 with a clean status throughout.
- **Copies:** all work on `git archive` snapshots in `/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/review5/recheck3/` (16 MB left there; the dry-run folders are deleted).
- **Tests:** every pytest and phantom process ran under the shared lock, one at a time, with `MALLOC_ARENA_MAX=2`. I used the venv everywhere except the dry run, which used the system `python3`.

## 1. Verdict

**Ready for main.**
- Findings 1–4, 6 and 9–11 are fixed and each is pinned by a test.
- I accept 5, 7 and 8 as recorded.
- My 12 mutants: 9 killed. The 3 survivors are two small untested paths and one change that makes no difference to duplicate detection. The author's 17 are killed too.
- My own slow dry run passed on b8ddfd2 (34 min 59 s). That is the third pass on this stage's code: yours on 07f8e8b, mine on 16dada3, mine now.
- The new findings are nits.
- The product pod remains off-limits for the reasons in the record (no S-INT list, phase 4 not approved, permission record unfilled).

## 2. Findings of recheck 2

| # | Status | Pinned by (mutants killed) | My checks |
|---|---|---|---|
| 1 `PYTEST_ADDOPTS` | **fixed** | `test_a_self_test_without_a_summary_line_stops_the_run`: the fake pytest logs `addopts=unset` and the basetemp (author A1–A3) | See note 1 below. |
| 2 `selftest.txt` in the FAILED zip | **fixed** | same test opens the zip (A4) | — |
| 3 last check of the dry run | **fixed** | `test_the_dry_run_s_last_checks_on_a_numbered_and_a_blocked_map` (my P1; B1–B5); dentition-only block: `test_dentition.py::test_block_leaves_no_tooth_number_anywhere` (my P2, P4, P5) | See note 3 below. |
| 4 `start`, run already ended | **fixed** | `test_start_shows_the_log_of_a_run_that_ended_at_once` (my R1f; A9) | Either branch prints the log line the test needs; in practice the run has ended before `start`'s first one-second poll. |
| 5 record traceability | **accepted** (now documented) | — | The round-3 evidence (`author-mutants-4.*`, `slow-dry-run-after-recheck-2.log`) is on no branch yet: the landing branch is at a17b749, which predates it. The landing commit must carry it. |
| 6 missing interpreter | **fixed** | `test_the_purpose_decides_…`: 4 cases × `vars`/`check` (A5, A6; my S3) | A non-executable file is refused by the code but untested (my S2 survives). |
| 7 non-ID lists refused after conversion | **accepted** | — | The reason holds: it fails closed before the split, costs only pod time, and the product pod waits for the S-INT list anyway. |
| 8 `is_pipeline` accepts any checkout | **accepted** | — | It needs both PID reuse and two pipelines on one pod. |
| 9 clipping of values outside int16 | **fixed** | `test_the_voxel_hash_is_taken_piece_by_piece` (my R3e; C1–C3) | NaN handling is untested (my H2), but any fixed NaN value serves duplicate detection equally. |
| 10 platform assumptions | **fixed** | skip reason now names `sha256sum`; `LINUX_START` on the two tests that launch with `start`; `C.UTF-8` skipped where missing | The other two `start` calls are refused before `setsid`; `C.utf8` exists here, so the UTF-8 case ran. |
| 11 failed step 8 leaves archives | **fixed** | `test_a_run_is_done_only_after_its_checksums` (my S4, S6; A7, A8) | Removal of `SHA256SUMS` is not pinned (my S5 survives); see also nit 2. |

**Note 1 — what reaches the self-test, and its temporary folder.** I probed with the real pytest, using step 2's exact `env -u` list and flags, run from a workspace laid out as on a pod.
- **Kept out:**
  - the caller's `PYTEST_ADDOPTS` (`-k … -q`);
  - a `pytest.ini` in the working directory (rootdir and configfile stay the package's `pyproject.toml`);
  - a `conftest.py` outside the package.
- **Gets in:** `PYTEST_PLUGINS` (nit 1).
- **Temporary folder:** it lives on the run's volume. In my dry run it peaked at 4.7 GB and was removed after the summary line; none was left. Pytest clears a leftover at the next attempt. After a failure it stays until the next step 2 or `rm -rf $RUN`; it is not zipped. That is right for a pod.

**Note 3 — `check_prediction` against what a dry run can give.** It accepted four fake-model maps:
- the phantom's own labels → `fdi`;
- the same upside down → anatomy contradicts on si → `unnumbered_unsided`;
- the mixed-dentition phantom (successor germs) → dentition block with the orientation consistent → `unnumbered`;
- jaws only → `anatomy_not_enough:ap` → `unnumbered_unsided`.

`anatomy()` raised on none of 7 degenerate maps (empty, a single voxel, uniform noise, sparse noise, jaws only, canals only, one slice). So `check_failed` arises only from a real exception, where failing the test is right.

The fast cases reach the branch the noise map takes. The noise map was blocked by both causes in your runs and both of mine; the fast blocked case reaches that branch through the orientation. The dentition-only block is not among the fast cases, but `test_dentition` pins it in `run_segmentation`, and my P2, P4 and P5 were killed there.

## 3. New findings (nits only)

1. **`PYTEST_PLUGINS` reaches step 2's self-test**: my probe saw the named module loaded. Fix: add `-u PYTEST_PLUGINS`. The package needs no third-party plugin (its `dev` extra is `pytest>=7` only), so `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` would also keep a pod image's installed plugins out.
2. **Latent: the ERR trap inside a step-8 command substitution.**
   - Step 8 passes `$(cd "$RUN" && ls training_log_*.txt 2>/dev/null)` as an argument. If no training log existed, `set -E` would run `on_error` inside that substitution. With the new cleanup, it would delete this attempt's archives there and, in a background run, kill the run.
   - I showed this with a bash experiment that removes nothing: `on_error` runs in the subshell with the archive paths in reach, and `|| true` inside prevents it. My first version of the experiment contained an `rm` and was blocked by the safety check; it did not run.
   - It cannot happen while nnU-Net writes its training log, which it always does. Fix: `|| true` inside the substitution.
3. **Two small test gaps.** A non-executable regular file as `PYTHON` (S2 survives; the code refuses it, but no test tries it). And `SHA256SUMS` removal when step 8 fails after the sums were written (S5 survives; the test makes the sums themselves fail, so none exist).
4. **Record.** The inner self-test count given for your 07f8e8b run (887 passed, 2 skipped) is not in the cited log, which holds only the outer line. It is consistent with the tests added. My inner count is 886 passed, 3 skipped (one more skip, from my environment).

## 4. Mutants (12 on b8ddfd2, applied in turn to a working copy and restored)

| ID | change | tests | result |
|---|---|---|---|
| R1f | `start` shows nothing when the run ended at once (my survivor of recheck 2) | pod | killed (`test_start_shows_the_log_…`) |
| S2 | `PYTHON` that is not executable passes (`-f` only) | pod | **survived** (nit 3) |
| S3 | the check reads `PYTHON` before its path is resolved | pod | killed (3) |
| S4 | a failed step 8 keeps its model archive | pod | killed |
| S5 | a failed step 8 keeps its `SHA256SUMS` | pod | **survived** (nit 3) |
| S6 | a failed step 8 also removes the FAILED archive | pod | killed |
| P1 | colour table keeps sides while the orientation is unconfirmed | smoke fast | killed (`[True]`) |
| P2 | a dentition block alone leaves numbers in the mask | smoke fast + dentition block test | killed by `test_dentition` (2); the fast smoke cases pass |
| P4 | the dentition never blocks (rule 3.6 ignored) | same | killed by `test_dentition` (2) |
| P5 | a dentition-blocked mask recorded as `fdi` | same | killed by `test_dentition` (2) |
| R3e | floats outside int16 not clipped (my survivor of recheck 2) | hash test | killed |
| H2 | NaN read as 1, not 0 | hash test | **survived** (no difference for duplicate detection) |

"pod" = `test_pod_script.py` + `test_runpod_script.py`. Results are in `/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/review5/recheck3/mutants4.jsonl`. The author's log (`mut5e/run.log`) shows K0 (the control) passing and A1–A9, B1–B5 and C1–C3 killed, as the record says.

## 5. Runs, and what I did not check

**Baseline at b8ddfd2:**
- `test_pod_script.py`: 68 passed
- `test_runpod_script.py`: 4 passed
- `test_nnunet_smoke.py -m "not slow"`: 2 passed, 1 deselected
- `test_datasets.py`: 16 passed
- `test_dentition.py::test_block_leaves_no_tooth_number_anywhere`: 2 passed

**Dry run**, on a b8ddfd2 snapshot (same code as 07f8e8b) with system `python3` (torch 2.15.0+cu132, nnU-Net 2.8.1), holding the lock 14:18–14:53:
- `1 passed, 2 deselected in 2099.12s (0:34:59)`.
- Inner self-test: `886 passed, 3 skipped, 1 deselected … in 1840.62s`.
- Prediction: `unnumbered_unsided`. The dentition was "mixed", the anatomy contradicted ap and lr, and lr was trusted "by its record".
- Both archives verify. The run folder held no `selftest-tmp`.
- The folder is deleted.
- As before, `install-trainers` rewrote the dentalct trainer in the system nnU-Net, from the same code.

**Not checked:**
- Behaviour on an actual pod: the temporary folder on the volume, and plugins a pod image might preinstall.
- A Mac, where `LINUX_START` would skip; a system without `C.UTF-8`.
- A product run end to end; GPU runs; real ToothFairy data; near duplicates.
- The landing tree's full suite.
- The author's mutants: I read their log but did not re-run them.
- Which test is the third skip in my inner self-test.
