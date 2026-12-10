Read, not run: every script of ct-module and stage-gate, `replay_files.py`, `secret_scan.py`, both SKILL.md with their references; also lines 1-130 of `history_store.py`, only to check the store format `replay_files.py` reads (it matches). Tags used below:
- `ct/SKILL.md` = /tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/rescue/agent-check-3/skills/dental-os-ct-module/SKILL.md
- `ct/commands.md` = /tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/rescue/agent-check-3/skills/dental-os-ct-module/references/commands.md
- `ct/glossary.md` = /tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/rescue/agent-check-3/skills/dental-os-ct-module/references/glossary.md
- `phantom_outputs.sh` = /tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/rescue/agent-check-3/skills/dental-os-ct-module/scripts/phantom_outputs.sh
- `ct_fixtures.py` = /tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/rescue/agent-check-3/skills/dental-os-ct-module/scripts/ct_fixtures.py
- `outputs_compare.py` = /tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/rescue/agent-check-3/skills/dental-os-ct-module/scripts/outputs_compare.py
- `what_changed.py` = /tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/rescue/agent-check-3/skills/dental-os-ct-module/scripts/what_changed.py
- `state.sh` = /tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/rescue/agent-check-3/skills/dental-os-ct-module/scripts/state.sh
- `sg/SKILL.md` = /tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/rescue/agent-check-3/skills/dental-os-stage-gate/SKILL.md
- `sg/commands.md` = /tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/rescue/agent-check-3/skills/dental-os-stage-gate/references/commands.md
- `sg/landing.md` = /tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/rescue/agent-check-3/skills/dental-os-stage-gate/references/landing.md
- `files.sh` = /tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/rescue/agent-check-3/skills/dental-os-stage-gate/scripts/files.sh
- `root_tests.sh` = /tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/rescue/agent-check-3/skills/dental-os-stage-gate/scripts/root_tests.sh
- `sum_log.py` = /tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/rescue/agent-check-3/skills/dental-os-stage-gate/scripts/sum_log.py
- `mutants_runner.py` = /tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/rescue/agent-check-3/skills/dental-os-stage-gate/scripts/mutants_runner.py
- `torch_pytest.sh` = /tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/rescue/agent-check-3/skills/dental-os-stage-gate/scripts/torch_pytest.sh
- `replay_files.py` = /tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/rescue/agent-check-3/skills/dental-os-handover/scripts/replay_files.py
- `secret_scan.py` = /tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/rescue/agent-check-3/skills/dental-os-handover/scripts/secret_scan.py
- `history_store.py` (out of scope, read in part) = /tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/rescue/agent-check-3/skills/dental-os-handover/scripts/history_store.py

**E. Scripts**
1. **blocker** — `secret_scan.py`:31, 46-49, 54-56. The rules are applied to file contents only: a file whose own NAME is a real export name (`<card>_<14 digits>…`, the layout the header promises to find) is never reported.
   And everything under `.git`, `.venv`, `venv`, `node_modules`, `__pycache__` is skipped without a line, even a file named on the command line (`.git/config` with a token in the remote URL).
   Both cases end in `nothing found in N files`, exit 0; the header names neither limit. Match the rules against `str(p)` too and print what was skipped.
2. **major** — `secret_scan.py`:63. `s[:4]` of a "card number with a scan time" is the whole card number when it has 3-4 digits (its first four otherwise), and e-mail addresses are printed whole:
   the scan's own output carries patient identifiers into the chat and the logs (root CLAUDE.md, rule 4), while the header says "never the matched text in full".
3. **major** — `secret_scan.py`:25. The password rule misses the usual layouts: a quoted value (`password = "…"`, JSON `"password": "…"`; quotes are excluded from the value) and any prefixed name
   (`DB_PASSWORD=…`: `\b` does not match after `_`). A folder with such a line gets exit 0.
4. **major** — `files.sh`:47-52, 63; `root_tests.sh`:38-43, 52. "Already run" is decided by the tree hash and the file name only: MARK, PKG, EXTRA_ENV, the venv and package-or-root are not part of it (line 1 of a log names PKG, but only the hash is compared).
   `MARK=slow … <the same log>` after a normal run skips `test_nnunet_smoke.py`, because its `rc=5` counts as done: `run now 0`, exit 0; the slow test never ran and the log reads as complete.
5. **major** — `files.sh`:45, 77; `root_tests.sh`:36, 62. The tree is hashed once, before the first file. A change during the run (an edit, a hook's end-of-file fix, a switch of branch) is not seen: the remaining files run on the new code,
   `DONE` is written, exit 0, and `sum_log.py` calls the log finished. The header's "a log never mixes two states" holds only for the next call; hash again before `DONE` and refuse.
6. **major** — `files.sh`:17, 69 with `sg/commands.md`:58-59. "Повільні тести: `MARK=slow`" meets the default FILE_TIMEOUT=1800: the dry run takes about 35 min (`ct/glossary.md`:29), so `timeout` kills it and the log says `rc=124`, FAILED.
   The same advice needs torch in the venv (`state.sh`:44 says the run cannot happen without it); neither condition stands next to it.
7. **major** — `mutants_runner.py`:29, 82-83, 94-99, 109. The exit status is 0 whatever happened: an id on the command line that is not in the list (nothing runs, nothing is printed), NOT APPLIED, `rc=N`, a killed control.
   "0 the list was run" is then untrue, and a background task reports success.
8. **major** — `torch_pytest.sh`:20-23, 28-34. Status 3 ("NOT run") covers only "the system python3 cannot import torch". When the venv's Python cannot load that torch (another minor version of Python, another numpy, a wrong TORCH_SITE),
   the `-c` program ends with a traceback and status 1, which the header defines as pytest's "tests failed". `ct/commands.md`:77-78 says the path with a real torch has never been run.
9. **major** — `outputs_compare.py`:41-50, 77. `a.get(p) != b.get(p)` takes a missing leaf and `null` as equal, and an empty list or dict gives no leaf at all: a key with `null`, `[]` or `{}` added or removed, or `["a", null]` → `["a"]`,
   prints `same` and exits 0, against "exit status 0 means every JSON is the same" (line 10). Compare with a sentinel for "absent" and yield empty containers as leaves.
10. **major** — `replay_files.py`:4, 118-137. The store holds inputs only, so every call is replayed as if it had succeeded: an Edit the tool refused (old_string found several times, no replace_all) is applied to the first match
    and counted as applied; a refused Write becomes the file's text. `index.tsv` does not mark such files and "Limits" does not name the case.
11. **major** — `replay_files.py`:38, 144-157. Heredocs are rebuilt inexactly and without a mark: `cat <<EOF > f` and `tee f <<EOF` are not matched and a target that starts with `$` (`"$AUDIT_DIR/msg.txt"`) is dropped (146-147), so these files
    are in neither `files/` nor `index.tsv`; the body of an unquoted `<<EOF` is taken without the shell's expansion; the end is matched as a prefix (`\n\3\b`), so a body line that begins with the delimiter word cuts the file.
12. minor — `phantom_outputs.sh`:13, `torch_pytest.sh`:12, `files.sh`:23, `root_tests.sh`:14: an unset AUDIT_DIR ends with bash's own status 1 (in the headers "a file / a step failed"), not the 2 promised for a wrong environment.
13. minor — `files.sh`:28-30 and 39, `root_tests.sh`:18-20 and 29, `torch_pytest.sh`:17-19 and 25: a relative REPO or VENV_PY passes the `-x` test, then the script changes folder and every run ends with `rc=127`.
14. minor — `files.sh`:54: a log in a folder that does not exist — the first write fails, the script goes on, runs the whole suite and records nothing.
15. minor — `files.sh`:75, `root_tests.sh`:60: `<log>.<file>.fail` of a failed attempt stays after the re-run passes — a stale failure file beside a green log.
16. minor — `files.sh`:2, 60: the usage does not say that the paths are relative to `packages/$PKG` (a path from the root gives `rc=4`, FAILED); "every test" means `tests/test_*.py` of the top level only.
17. minor — `files.sh`:57, `root_tests.sh`:48: PYTHONPATH is built from `packages/*/src`; a sibling package without `src/` (not checkable here) would be imported from the clone's editable install — silently the wrong tree.
18. minor — `sum_log.py`:35: "finished" is the DONE of the last call — a cut-off full run followed by a call with named files into the same log reads as finished; `asked N` is not compared with `files=`.
19. minor — `sum_log.py`:17: a missing log (an unmatched `land-*.log`, an unset AUDIT_DIR) is a traceback with status 1 = "a file failed"; `sum_log.py`:27: `rc=0` with an empty summary counts as passed, against `sg/SKILL.md`:117.
20. minor — `mutants_runner.py`:103: PYTHONPATH is only the copy's `src`, so sibling packages come from the venv's clone, not from the tree of PKG_DIR (`files.sh` takes the whole tree); REPO is not read (58-66), unlike the shell scripts.
21. minor — `mutants_runner.py`:106-113: no timeout — a mutant that loops holds the shared lock for good, with no output; stderr of an `rc=N` run is thrown away, so the log does not say why it broke.
22. minor — `mutants_runner.py`:92-93: a wrong file name in the list is a traceback in the middle of the list (status 1, the copy stays), not NOT APPLIED; 84-88: nothing refuses an out dir inside PKG_DIR (its `docs/` is then copied into itself).
23. minor — `torch_pytest.sh`:26: only `$PKG/src` is on PYTHONPATH, and `DENTALCT_CONFIG=$PKG/configs` is set for every package — with another PKG_IMPORT it names a folder that is not there.
24. minor — `state.sh`:28 takes the first line with «Відкрите після етапу» anywhere, not the heading; :33 counts any line with the text, comments included; :43, :47 in a worktree (`.git` is a file) or with `core.hooksPath` say "venv: none", "hooks: not installed".
25. minor — `what_changed.py`:17, 27-29: fixed names of modes and keys — a renamed or absent section reads as "no change"; entries are keyed by `pair` alone, so two sites of one pair collapse; `blocked` and other steps are not read.
26. minor — `outputs_compare.py`:57 with `ct_fixtures.py`:56: only `*.json`, made with `--no-figures` — report, meshes and label maps are not compared, while `ct/SKILL.md`:100-107 speaks of "виходи" and "жодної різниці".
27. minor — `phantom_outputs.sh`:25, `ct_fixtures.py`:100-103: unknown options are ignored — a mistyped `--update` updates nothing with status 0; `<tree> --update` without an out dir writes into a folder named `--update` and then updates the fixtures.
28. minor — `ct_fixtures.py`:86-92 against 104-105: completeness is read from the generator's tree, the update goes to WT (with GENERATOR_WT: FileNotFoundError); :90 no fixtures.json — the check is skipped without a word; :83 a non-JSON output of a new step would break the run.
29. minor — `ct_fixtures.py`:42-47, 51-80: it relies on the generator's `run`, `record`, `made_out` and on every `ct_*` callable taking `(made, work)`; lines 51-77 are a hand copy of the generator's commands — a changed argument there goes unnoticed (only missing names are checked). Not checkable inside this folder.
30. minor — `replay_files.py`:94-96: the repo prefix and `/mnt/user-data/outputs/` are replaced anywhere in a path, not at its start; :175-176, 190: the chat's uncommitted new files of the clone are counted but not listed in `index.tsv`.
31. minor — `replay_files.py`:40, 163: `rm`, `git checkout/restore`, `patch`, formatters are not in MUTATORS — a deleted or reverted file is rebuilt unmarked; names of five characters or fewer are never flagged; :151-154 `>>` to an unknown file becomes its whole text.
32. minor — `secret_scan.py`:64-68: "distinct" counts 4-character prefixes and one path is shown per prefix (twelve files with passwords print as `pass… | 12 files, e.g. <one>`); archives are read as text — their contents are not seen but count as read.

**D. SKILL.md and references** (requirement number in brackets)
1. **major** [3] — `ct/SKILL.md`:40-46. The command block switches to `main` and merges before the sentence that forbids it when the clone holds earlier work ("нічого не зливай і не перемикай"). After the switch `git log origin/main..HEAD` cannot show
   unpushed commits of the branch the clone stood on, nor those of the worktrees `../wt_*`. Put the check first; use `git log --oneline --branches --not --remotes` and `git worktree list`.
2. **major** [4, 13] — `ct/SKILL.md`:84 against `sg/SKILL.md`:43, 99. The "shared lock" is `$AUDIT_DIR/pytest.lock`, and the two skills set AUDIT_DIR to different folders (`…/ct`, `…/gate`): a run started under one does not wait for a run started
   under the other (`ct/SKILL.md`:113 hands a change over to the gate). Both also `export` it once; where every command is a new shell, each later block stops on the unset variable — say to give it with every command.
3. **major** [4] — `sg/landing.md`:70-77. `cd ../wt_land`, then bare `git add … && git commit`, `git add -A`, `git push origin HEAD:main`. In the cloud session the shell returns to the start folder when a command ends outside the working directory,
   so lines run one by one act in the clone on `main`: line 73 would commit the clone's stray files there. Write `git -C ../wt_land …` on every line, as sections 2-3 do.
4. **major** [4] — `sg/landing.md`:48-49, 71. `merge --squash` and `reset -q` stand on two lines with no word about conflicts: after a conflicting squash the reset clears the unmerged entries and leaves the conflict markers in the files,
   which `git add packages/<пакет>` then commits. Join the lines with `&&` and say what to do on a conflict.
5. minor [9] — `ct/SKILL.md`:72 "Кожен крок там чекає рішення користувача" is the state of the work as of 04.12; numbers of the moment: `ct/SKILL.md`:64-65, 162-164 (5 хв, 45 хв, 8 ГБ, 4,6 ГБ, 2 години), `sg/SKILL.md`:114-115.
6. minor [12] — `ct/SKILL.md`:139, 193-195 retell the note rules it places in `claude/index.md`; :149 retells CLAUDE.md p. 7 under the heading "Чого у файлах немає" (:136 repeats its "open datasets only"); `sg/SKILL.md`:98, 105 retell CLAUDE.md p. 6.
7. minor [13] — `ct/SKILL.md`:164, `sg/SKILL.md`:116 advise `--basetemp`, but `files.sh` and `root_tests.sh` take no pytest option (given as a "file" it makes pytest collect the whole package in one process); what works is `EXTRA_ENV="TMPDIR=…"`, in `files.sh` only.
8. minor [13] — `sg/commands.md`:77-78 "копіюються теки пакета": the runner copies six named folders only (`mutants_runner.py`:86).
9. minor [13] — `ct/commands.md`:126 passes `$(git diff --cached --name-only)` unquoted — names with spaces or non-ASCII letters reach the guard broken; `ct/SKILL.md`:117 has the right form, but its `guard exit $?` prints xargs' 123, not the guard's status.
10. minor [13] — `ct/SKILL.md`:98-99 gives the codes 0, 1, 3 only (2 is in `ct/commands.md`:57); statuses 2 and 3 of `phantom_outputs.sh` ("a committed fixture was NOT made") are described in neither file.
11. minor [4] — `sg/SKILL.md`:54, `sg/landing.md`:47: `worktree add -b … origin/main` makes the WIP branch track `origin/main` (`sg/commands.md`:17 shows it): `git status` and `git pull` compare it with main, and with `push.default=upstream` a bare `git push` goes to main; add `--no-track`.
12. minor [4] — `sg/SKILL.md`:58, 84-87, 93-94: steps 2, 7 and 10 of the cycle carry no command (step 2: which call runs the one test against the broken line); `ct/SKILL.md`:90-91 names no log for step 3.
13. minor [4] — `sg/SKILL.md`:59-60, 91: the record and the evidence are added after the runs, so the committed tree has no log of its own state, and no step says to run the static rules again on it (the text test reads every text of the package).
14. minor [4] — `sg/landing.md`:18: `git fetch origin wip/…` creates `origin/wip/…` only when the clone fetches all branches; in a single-branch clone `worktree add` fails with "invalid reference" (not checkable here).
15. minor [4] — `sg/landing.md`:94-95: `git reset --hard origin/wip/<пакет>-land` "after checking that its commits are in main" has no command for that check, and nothing in section 4 pushes that branch, so the ref may not exist.

Total: 1 blocker, 14 majors (10 in E, 4 in D), 32 minors (21 in E, 11 in D).
