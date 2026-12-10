# The logs of the checks of 10.12.2026

The outputs behind `../handover-2026-12-10.md`, section 3, as the tools wrote them (the session's paths in them are
of that day's machine).

| File | What |
| --- | --- |
| `run_tests_case.log`, `run_tests_face.log`, `run_tests_viewer.log` | the short logs of `skills/dental-os-case/scripts/run_tests.sh` for the package without its slowest test, dental-face and the viewer (the first two ran before the runner got `-rs` for them: their last lines count no skipped test) |
| `run_tests_repo.log`, `run_tests_contracts.log` | the repository's tests and the contract tests on the pushed tree, after the rebase onto the other chats' commits |
| `bk_try_one_entry.txt`, `bk_try_list.txt`, `bk_try_page_entry.txt` | `bk_try.py`: one entry; a list with an output file (its first line is the fingerprint of the working tree); an entry of the page, held by a browser test |
| `bk_fresh_run.txt` | the output file of `bk_fresh_run.py` on the clone's commit: the commit and the script in its first line, the entries, the comparison of the copy with the commit |
| `bk_fresh_run_interrupted.txt`, `bk_fresh_run_interrupted_stdout.txt` | the same tool stopped with `kill -INT` in mid-entry: the breakage script's trace, the file restored, the comparison |
