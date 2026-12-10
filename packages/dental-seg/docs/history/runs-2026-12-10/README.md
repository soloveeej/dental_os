# Logs of the checks of 9–10.12.2026

The runs that `../../phase2/test_run.txt` records in words, as the tools printed them. Until 10.12.2026 these logs
lay only in the session's scratch folder. Paths under `/home/claude/` and `/tmp/` in them are that session's.

| Files | What ran | Result |
|---|---|---|
| `four-suites/` (`summary.txt`, `notorch.txt`, `torch.txt`, `root.txt`, `docs.txt`, `schema.txt`) | `skills/dental-os-seg/scripts/seg_tests.sh` on 10.12.2026, on `main` @ `d76f6c0` with the changes that became `ce3c0a6` and `0de8942`: the package's tests without torch and with torch and the three models, the repository's tests, `build_docs.py`, the schema self-test | 573 passed, 36 skipped; 613 passed; 167 passed, 1 skipped; all checks passed; 5 valid, 45 invalid caught |
| `repository-suite-at-8c36fd3/` (`summary.txt`, `root.txt`, `docs.txt`, `schema.txt`) | the same script with `root docs`, on `main` @ `8c36fd3` before its push | 180 passed, 1 skipped; all checks passed; 5 valid, 45 invalid caught |
| `pod-script-trial-2026-12-09.txt` | `scripts/runpod_phase2_run5.sh` on synthetic data (`SMOKE=1`, CPU), from the archive that `scripts/build_pod_archive.py` built at `9f96fc4` | 12 steps, exit 0, 15 minutes; never a pod's result |
| `analysis-rerun-2026-12-09/` (four `numbering_only_<route>.txt`) | the lists that `../../phase2/analysis_scripts/run2-4/oracle.py` wrote into the session's scratch folder when it was run again on 9.12.2026 on the archive of pod run 2-4: the scans of the 600 whose only error is the numbering, one public Teeth3DS+ scan name per line. `detail.py` and `mixed.py` beside that script read these lists | 25 names for teeth3ds_v1, 27 with the augmentation, 31 for B, 33 for B with the augmentation; the 25 is the number the scripts' README records for the run |

pytest prints one dot per test, so the `.txt` files of the suites are short. The summary line of each suite is the
last line of its file; `summary.txt` is what the script printed at its end.
