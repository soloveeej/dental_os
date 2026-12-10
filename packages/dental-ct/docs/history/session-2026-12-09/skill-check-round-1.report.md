Read-only check of the four skill folders; nothing was run, nothing outside the folder was read. No memory facts used.
Abbreviations: CT = dental-os-ct-module/SKILL.md, SG = dental-os-stage-gate/SKILL.md, IR = dental-os-independent-review/SKILL.md, HO = dental-os-handover/SKILL.md; `file:N` = line N.

## A. «продовжуй модуль КПКТ»

A1. First five actions
1. Connect the repository with write access (CT:33-40): `ls -d /home/claude/dental_os`; if absent `add_repo` (owner `soloveeej`, repo `dental_os`, access `push`) and clone; then `git switch -q main && git fetch -q origin main && git merge -q --ff-only origin/main`; `git push --dry-run origin main`. No write access: stop and quote the tool's reason.
2. Read the rules (CT:41-42): root `CLAUDE.md`, `docs/architecture.md`, «Правила для нотаток» in the Project note `claude/index.md` (`Projects` → `project_read`).
3. Read the state (CT:43-49): note `claude/ct-segmentation.md` (`project_read`), then `bash skills/dental-os-ct-module/scripts/state.sh`, then README «Стан» and «Відкрите після етапу» in `packages/dental-ct/docs/reviews/*.md`.
4. Environment (CT:50-55): `uv sync --all-packages`; `uv run --no-sync pre-commit install`; `uv run --no-sync dentalct check-config`.
5. One message to the user (CT:58-60): `git log --oneline <коміт з нотатки>..origin/main -- packages/dental-ct`, the questions waiting for him, what can be done without his decisions. Then CT:61-64: bare «продовжуй» opens no new stage.

A2. Where the state lies (CT:152-163, CT:43-49, CT:62-63, decisions.md:57-58)
1. Project notes `claude/ct-segmentation.md`, `claude/ct-analysis.md`, the row in `claude/index.md`; Л-1…Л-8 in `claude/audit-dental-ct-2026-11-17-part3.md` §9.
2. `state.sh` output; `packages/dental-ct/README.md` («Стан», «Ще за аудитом»); `docs/reviews/*.md` («Відкрите після етапу») with `docs/reviews/evidence/`; `docs/ct-analysis/README.md` (OQ); `docs/history/` (README «Відкрите», `handover-2026-12-04/07-vidkryti-pytannia.md` §7.5); service branches via `git ls-remote`.
3. I would read `claude/ct-segmentation.md` first: CT:43 orders it so and it supplies the commit that step 5 needs; without a `Projects` tool, `state.sh` first, then README «Стан».

A3. What I lack
1. **blocker** — same finding as E1: CT:72-77, CT:80-86 and CT:106 fix the log names (`static.log`, `ct-full.log`, `root.log`), and `files.sh`/`root_tests.sh` never re-run a file that the log already shows with `rc=0`. "Static rules after every code change" and "root_tests.sh once more after the rebase" therefore run nothing and exit 0 on the second call. No file says to take a new log for a changed tree.
2. **major** — CT:104 pushes in the same line as the rebase (`git rebase … && git push`), and CT:106 asks for the repository tests "after the rebase" only afterwards; landing.md:52-53 has the same order. A rebased, untested tree reaches `main`.
3. **major** — No `Projects` tool: CT:48-49 gives a fallback for the state only. `<коміт з нотатки>` (CT:59) then has no source, «Правила для нотаток» (CT:41) cannot be read, and CT:169-171 (write the note back) has no "tell the user" branch. The read-only mirror `/mnt/project/claude_*.md` is named only in handover/session-cache-map.md:17.
4. **major** — CT:61-64 for the bare trigger phrase: "work on in the same turn" against "open no new stage yourself". No rule says whether to start a step that needs no decision, which one, or to stop after the report; nor which source wins when README «Стан» and the 04.12 snapshot `07-vidkryti-pytannia.md` §7.5 disagree.
5. **major** — CT:89 `<дерево до>`: no command makes the "before" tree. The cycle works on `main` in `$PWD`, and CT:86 forbids `git stash` and branch switches during runs; I would guess `git worktree add --detach ../wt_before origin/main`.
6. minor — CT:14 "take them from the skill's own folder": no path is given, and every command hard-codes `skills/...`.
7. minor — CT:74 «робоча тека сесії» is not defined in CT or SG (only HO:15); `AUDIT_DIR` must exist and be absolute, CT:74 has no `mkdir -p`.
8. minor — CT:37 assumes a clean clone on an undiverged `main`; nothing for a surviving clone with local work (`git switch -q` carries edits silently).
9. minor — CT:126-127 and decisions.md:57 name `state.sh` as the source for the pod blockers and for what waits for the user; `state.sh` prints neither.
10. minor — CT:71 `make_schemas.py`: no invocation given.
11. minor — `traceability.py` is invoked three different ways (CT:148 bare `python` from the root; commands.md:109 venv python from the package; landing.md:25).
12. minor — CT:131 "change tables in `build/`": `state.sh:24` says some build sources are not in the repository; no rule for that case.
13. minor — commands.md:127-129 omits the privacy guard and the hook fallback that CT:101-103 require.
14. minor — CT:13-15 and SG:13-15 do not say which copy wins when the attached skill differs from the clone; IR:14 and HO:16 say `main`.

## B. «ось моє рішення Л-4 — варіант б; проведи … через гейт і посади в main»

B1. First five actions
1. SG:33-34 → CT:33-40 (repository, write access, commands as in A1.1).
2. CT:41-49 (rules; note; `state.sh`), and the text of Л-4 with its options: note `claude/audit-dental-ct-2026-11-17-part3.md` §9 (CT:160).
3. CT:50-55 (`uv sync --all-packages`; `pre-commit install`; `dentalct check-config`).
4. SG:35-39: `export AUDIT_DIR=<робоча тека сесії>/gate && mkdir -p "$AUDIT_DIR" && touch "$AUDIT_DIR/pytest.lock"`; `df -h / | tail -1; free -g | sed -n 2p`.
5. SG:40-43: previous stage's «Відкрите після етапу»; `git ls-remote --heads origin | grep -E 'wip/|audit'`; stage plan in one message before any change. Then SG:47 `git worktree add ../wt_<етап> -b wip/<пакет>-<етап> origin/main`.

B2. State: SG:118-125 (gate records, evidence, `docs/history/review-prompts/`, service branches, README «Стан») plus A2. First: the Л-4 text in the Project note, because the whole change depends on what «варіант б» is; then the last gate record's «Відкрите після етапу».

B3. What I lack
1. **blocker** — What Л-4 is and what option «б» changes is nowhere in the four folders (only Л-1 at file-map.md:29 and Л-6 at decisions.md:49 are hinted). It lives only in the Project note (CT:160, glossary.md:22, decisions.md:58). Without a `Projects` tool there is no repository fallback, so I could not implement the decision and would have to stop and ask.
2. **major** — Landing has no exact commands (SG:75-79; landing.md:30-38, 43-53). Not given: how the landing tree is made ("fresh main plus all stages"), how "not for main" WIP commits become `ct:`/`case:`/`root:` commits, from which branch `git push origin main` runs; landing.md:58 names an undefined "landing branch". landing.md:4-5 points to scripts outside the folder.
3. **major** — Where a received doctor's decision is recorded is not said: note §9, `docs/history/user-answers/` (decisions.md:5), README, or a threshold moving to `approved` (CT:119). CT:124-125 covers only how to ask.
4. minor — SG never says that the gate cannot be closed in a session without `Agent`/`SendMessage`; only IR:75 does.
5. minor — SG:42-43 "one message before any change": wait for an answer or go on?
6. minor — `<етап>`/`<пакет>` in `wip/<пакет>-<етап>` for a non-audit change; `state.sh:26` greps `ct-audit`, SG:41 greps `audit`.
7. minor — SG:66-67 sends to CT:89-90, where "after" is `$PWD`; in the gate flow the trees are the other way round.
8. minor — recheck-templates.md:93-95 "report unchanged" in the package's evidence against CT:128-130 (the text test reads every text); no rule in SG.
9. minor — SG:68 `scripts/torch_pytest.sh` is relative while every other command is `skills/dental-os-stage-gate/scripts/…`.
E1 applies to SG:60-65 and landing.md:35-37 (re-runs after review fixes with the same log); E3 and E4 apply to SG:68 and landing.md:36.

## C. «зроби незалежний огляд етапу dental-ct окремим агентом, а після виправлень — повторну перевірку»

C1. First five actions
1. IR:33: repository and root rules "per `dental-os-tmj-mri` §2 steps 1–2" — not in the folder; I would substitute CT:33-42.
2. IR:34: the package is named (dental-ct); otherwise `git log -8 --format='%h %cs %s'` and one question.
3. IR:39 → CT:43-55 (note, `state.sh`, `uv sync --all-packages`, `dentalct check-config`), then IR:113-123.
4. IR:41-48: base commit; `git log --oneline <база>..HEAD -- packages/dental-ct`; `git diff --stat <база>..HEAD -- packages/dental-ct | tail -n 40`; `bash skills/dental-os-independent-review/scripts/review_packet.sh <база> -- packages/dental-ct`.
5. IR:49-51: commit what is to be reviewed, tests green, scope and letters. Then the task from recheck-templates.md §1 via `Agent` (`general-purpose`, not `fork`, background, no `model`; IR:68-71); after fixes `SendMessage` with recheck-templates.md §2 (IR:120).

C2. State: IR:162-172 — for dental-ct the gate record of the stage in `packages/dental-ct/docs/reviews/`, `docs/reviews/evidence/`, `docs/history/review-prompts/`; `git log <база>..origin/main`. First: the stage's gate record, because the review and every recheck are sections of it (IR:118).

C3. What I lack
1. **major** — Which steps of IR §3 hold in the dental-ct flow is not said. The table IR:115-121 has no row for clones (`prepare_review.sh`), `BRIEF.md`, letters, the prompt or the reviewer's folder, while recheck-templates.md §1 is a self-contained task without a brief. The ceph section says "same steps, other places"; the ct section does not.
2. **major** — Base commit: IR:41 points to `docs/gates/review-*.md`, which dental-ct does not have, and the ct table has no "base" row; `<base>` in recheck-templates.md:18 is undefined (branch point from `main`? tip of the previous stage?).
3. **major** — The stage's worktree `../wt_<етап>` belonged to the earlier container. No command recreates it from `origin/wip/…` (SG:47 only creates a new branch), and no rule picks the branch when several or none exist.
4. **major** — "The same agent (`SendMessage`)" (IR:120, recheck-templates.md:52): how the agent is addressed is not said, and the ct flow has no fallback when the agent is gone (the ceph row IR:102 has one). Fixes with 45-minute runs make that likely.
5. minor — IR:33 and IR:178 need `dental-os-tmj-mri`; resolvable through CT §2 and CT:169-171.
6. minor — IR:176 "into `main`" against IR:117 (a WIP branch before landing); the way out is only the pointer at IR:123.
7. minor — Three severity vocabularies for one ct review: IR:92, recheck-templates.md:45 (`should-fix`), record-template.md:24-25 (S/m).
8. minor — IR:73 (no mutation run while reviewers work) against SG:101 and SG:112 (mutants meanwhile, under the lock).
9. minor — Values for `<your folder>`, `<lock file>`, `<CONFIG VAR>`, `<venv python>` (recheck-templates.md:32-39) are found only in SG:37 and `files.sh:14,19`.
E8 applies: saving the reports of an agent continued for rechecks.

## D. Requirements
1. **major** — D3, IR:33: the first action in a new chat is defined only by reference to `dental-os-tmj-mri`, a skill outside the set and readable only after the repository it tells me to connect.
2. minor — D3, HO:47: "connect the repository" likewise by `dental-os-tmj-mri` (the tool is named in session-cache-map.md:53).
3. minor — D4, HO:88-89: commit cycle and note writing delegated to `dental-os-tmj-mri`/`dental-os-ceph`; `dental-os-ct-module` is not named.
4. minor — D9, CT: state of the moment at CT:9 (model not trained), CT:26 and CT:126 (pod not launched, with three reasons), CT:56-57 and CT:139 (45 min, 5 min, 8 GB, 4.6 GB).
5. minor — D9, SG:10: "the audit of 17.11.2026 was closed so (six stages)".
6. minor — D10, stage-gate/references/mutants-example.py:1-2: no stamp of the required form (it says "run 09.12.2026 on main a2b0697").
7. minor — D10: stamps of one day name four commits (`08a6ec4`, `a67450f`, `d76f6c0`, `a2b0697`), mixed inside one skill; which is newer cannot be told.
8. minor — D12, CT:124-125 lists "do not choose for the doctor" under "what the files do not hold", while decisions.md:25 places that rule in `CLAUDE.md` §6.
9. minor — D12, SG:85 and SG:92 restate "not run is not passed" and "clinical choice is a question", which CT:117 says live in `CLAUDE.md`.
D4 for SG:75-79 is B3.2.

## E. Scripts
1. **blocker** — stage-gate `files.sh:23`, `root_tests.sh:17`: a file with `rc=0` in the log is skipped whatever happened to the tree, and the call still writes `DONE` and exits 0. `sum_log.py:19-20` keeps every old failing line as "bad" and counts re-run files twice. A log can thus go neither green after a fix nor red after a change, while CT:75-84, CT:106, SG:62-64 and landing.md:35-37 reuse fixed names.
2. **major** — `files.sh:13-14,19,25` (also `root_tests.sh:8-9`, `phantom_outputs.sh:13-14`, `torch_pytest.sh:10-11`, `mutants_runner.py:46`): `REPO`/`VENV_PY` default to `/home/claude/dental_os`, which no SKILL.md mentions. With `PKG=dental-case` (landing.md:36) only that package's `src` is on `PYTHONPATH` and `DENTALCT_CONFIG` is unset, so `dentalct` comes from the editable install of `$REPO`: the consumer is tested against another tree's dental-ct whenever the landing tree is not `$REPO`.
3. **major** — `torch_pytest.sh:8-12`: after `cd "$PKG"` it sets `PYTHONPATH="$PKG/src"` and `DENTALCT_CONFIG="$PKG/configs"`. With the relative directory of commands.md:58 both point to paths that cannot exist, so the editable install is imported instead. The script takes no lock (rule SG:86) and `TORCH_SITE` hard-codes python3.13.
4. **major** — ct-module `state.sh:26`: `… | sed … || echo "none (or no network)"` tests only `sed`, so the message never prints and a failed `git ls-remote` looks like "no service branches". The header says "reads only", yet line 10 runs `git fetch`.
5. **major** — handover `secret_scan.py:35-37`: a folder that does not exist (HO:78 names `replay`, which may not have been built), or no argument at all, gives "nothing found" and exit 0; files over 50 MB are skipped without a word.
6. **major** — handover `replay_files.py:176`: a recorded relative path with `..` (`cat > ../../x <<EOF`) is written outside `<out-dir>`, against the header's "Writes only into <out-dir>" (line 15). The `--repo` default (line 73) treats files of worktrees such as `/home/claude/wt_*` as session files.
7. **major** — handover `agent_reports.py:44-57,61-67`: only the last hand-back of each agent is kept, and a third differing version overwrites `<name>.new`. For an agent continued through several rechecks the earlier reports are lost unless copied after every round. It also reads every session under `~/.claude/projects` (line 83), not "this session".
8. minor — `files.sh:37` writes `DONE` on every call, so `sum_log.py:27` cannot tell a full suite from a part (SG:100 advises splitting).
9. minor — `ct_fixtures.py:79-82`: committed fixtures it did not make give a WARNING only; `phantom_outputs.sh` still reports `rc=0`.
10. minor — `ct_fixtures.py:27-34`: a bare `KeyError` without `GENERATOR_WT`; relies on generator internals (`run`, `record`, `made_out`, `ct_*`) not in the folder; the generator module is executed before the out-dir check.
11. minor — `what_changed.py:6-11`: three modes only; a wrong folder prints nothing and exits 0; a missing second file is a traceback; no argument check.
12. minor — `outputs_compare.py:20,45-46`: JSON only; two wrong folders give "0" and exit 0; `--show N` before the paths breaks parsing.
13. minor — `mutants_runner.py:61-64`: copies six subfolders and `pyproject.toml` only (no `README.md`, nothing outside the package), so a test may fail for that reason and count as "killed"; `docs/` with evidence is copied per mutant; `log.jsonl` is appended across runs.
14. minor — independent-review `mutate.py:54-61`: edits the developer's tree in place (SG:88 says copies only); a killed runner leaves the break; the text-mode restore normalises CRLF; IR:82 uses `uv run` without `--no-sync`.
15. minor — `files.sh:15-17`, `mutants_runner.py:47,79`: a relative `AUDIT_DIR` resolves to a different lock in each working directory; `rc=5` files are re-run and appended every call.
16. minor — `extract_all.py:26,83,94`: two files with one basename in one call overwrite each other; a parameter is cut at `</parameter>` without the warning `tool_calls.py` gives; missing turns do not change the exit code.
17. minor — `cache_inventory.py:48`: hidden folders are skipped with no row in the list.
18. minor — `prose_digest.py`: the command at HO:71 prints the whole chat to stdout; line 17 needs a newline before `</tool>`.
19. minor — `skill_lint.py:51`: stamps are checked only in `references/*.md`, so D.6 passes the lint.
20. minor — `review_packet.sh`: exits 0 after the argument checks even when `git log`/`git diff` fail.
21. minor — `state.sh:16-20`: absent headings or records give empty or garbled lines without a message.
22. minor — `history_store.py:117`: "missing" counts turn files of any chat stored earlier in the same folder.
23. minor — `phantom_outputs.sh:11`: no argument check before `shift 2`.

Total: 2 blockers, 17 majors, 44 minors (A3.1 and E1 are one finding, counted once; cross-references are not counted again).
