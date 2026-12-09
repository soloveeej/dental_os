Read-only check; nothing was run, so every statement about a script, regex or command is by reading. Paths are relative to `…/agent-check-2/skills/`; `photo` = `dental-os-photo`, `archive` = `dental-os-clinic-archive`, `spec` = `dental-os-photo-spec`. To follow references I also opened, without reviewing them: `dental-os-independent-review` (SKILL.md, prompt-templates.md, brief-template.md, prepare_review.sh), `dental-os-handover` (SKILL.md, checker-prompt.md, history_store.py, tool_calls.py) and the first lines of the other four SKILL.md (trigger words). Where I compare with something outside the folder (this session's tool descriptions, the `CLAUDE.md` text this session carries) I say so. Nothing here comes from the user's memory.

## A. «продовжуй модуль фото» → `photo`

**A1** (photo/SKILL.md, «Перші дії в новому чаті»)
1. L33-35 — «Підключити репозиторій `soloveeej/dental_os` **з правом запису** (інструмент сесії, який додає репозиторій; право `push`)», then `git push --dry-run origin HEAD:refs/heads/zz-access-check`. The tool is not named; here I would call `add_repo` with access `push` (my inference).
2. L36-37 — read `CLAUDE.md`, `docs/architecture.md`; «Правила для нотаток» in `claude/index.md` («інструмент `Projects`, `project_read`»). This session has no such tool, so «сказати мені й працювати з файлів репозиторію».
3. L38-40 — `bash skills/dental-os-photo/scripts/state.sh`, then «Стан» in `packages/dental-photo/README.md`, `packages/dental-photo/docs/open-questions.md`, note `claude/photo-analysis.md`; if the script prints `SHALLOW CLONE`, `git fetch --unshallow origin`.
4. L41-42 — `cd packages/dental-photo && uv venv && uv pip install -e ".[dev,api]"`; in the root `uv sync --all-packages`.
5. L43-45 — in the package `.venv/bin/python -m pytest` and `.venv/bin/photoanalysis check-config`; last lines of output into a file outside the clone; «Червоне до змін — сказати мені». Then L47-48: one sentence, or one question with options.

**A2**
1. Output of `skills/dental-os-photo/scripts/state.sh` (SKILL.md:9, 38).
2. `packages/dental-photo/README.md`, «Стан»: version, closed, open by who decides (:141).
3. `packages/dental-photo/docs/open-questions.md` (:142; «По коду й документах» :48; «Дії лікаря з даними» — archive/SKILL.md:116).
4. `docs/knowledge-base.md`, `docs/adr/`, `docs/evidence/`, `docs/history/`, `docs/lessons.md`, snapshot `docs/spec/` plus the Claude Doc (:135, 143-145).
5. Project: `claude/photo-analysis.md`, `claude/index.md` («Відкриті рішення користувача»), `claude/audit-photo-analysis-*.md` (:146-147); file-map.md:41-42 adds `claude/dental-os-repo.md`, `claude/patient-avatar*.md`.
6. First: `state.sh` (computed from git and files; shows whether the clone is current), then README «Стан» (done / open by who decides), then `open-questions.md` (what waits for the user).

**A3**
1. **major** — Example changes are not routed to the platform fixtures. Cycles А (SKILL.md:58-59) and Б (:71; audit-findings.md:35) regenerate the examples and commit `photo:`; step Г.3 (:95) asks for root tests only for a `root:` commit. That the platform copies must then be refreshed, or `tests/test_case_contracts.py` goes red, is said only inside cycle В (:83-85) and in a pitfall row (:123). Following А or Б I would push `main` with that root test red and not see it.
2. **major** — Whole break list. commands.md:118-120 says the one-command run of the whole list «не запускався»; :146-147 says it takes about 50 min, that a time-limited background task splits the list with `--only`, and that `run.py` runs the combinations only without `--only`. So a split run never runs the combinations, yet 09.12 is reported as «152 поломки й три комбінації» done in three parts — how is not said. audit-findings.md:42-43 requires the whole list before a pilot or re-audit. Also not said: which time limit to give the background command (in this session the default is 30 min, below this run and below the 51-minute platform run of commands.md:179), and that a killed run leaves the worktree (E9).
3. **major** — Contract change, order of commits against tests. SKILL.md:81-82 and contract-change.md:11-35 order `photo:` → `root:` → `case:` with «перед кожним — тести його пакета» (:34), and the `root:` step runs `uv run --no-sync pytest tests` (:22). After the example changes, the root test `tests/test_case_contracts.py` is red until the fixtures of the third commit exist. Not said: prepare all three changes in the tree and then commit in order, or accept red in between. SKILL.md:96 says «один пакет на коміт»; rule 8 of the `CLAUDE.md` this session carries allows one commit when a contract change touches several packages — the skill neither uses nor mentions that exception.
4. minor — SKILL.md:33: the tool that adds the repository is not named; nothing on an existing clone (reuse, switch to `main`, fast-forward) — `state.sh` prints ahead/behind but no step says what to do when behind.
5. minor — SKILL.md:34: a dry-run push to `refs/heads/zz-access-check` shows credentials, not that `main` accepts a push (protection shows only on a real push) — not said.
6. minor — SKILL.md:36-37, 156-158: only `project_read` is named, the write action of `Projects` is not; for the closing note there is no fallback when `Projects` is absent.
7. minor — SKILL.md:12 «усі шляхи — від кореня клону», yet `references/…` (:52, 63, 79, 164-166) and `scripts/state.sh` (:167) are skill-relative, `scripts/make_examples.py` (:58-59, 119) package-relative, `scripts/guard_private_files.py` (:94) root-relative.
8. minor — SKILL.md:42 `uv venv` vs commands.md:84 `uv venv --python 3.13` (the recorded numbers are from 3.13); what `uv venv` does to an existing `.venv` (replace or refuse, by uv version) is not said.
9. minor — SKILL.md:43, 60 `python -m pytest` vs commands.md:92 `… -p no:cacheprovider`: which is the baseline?
10. minor — SKILL.md:44 «робоча тека сесії» has no path or definition in this skill; :47 «дороге» is undefined.
11. minor — SKILL.md:41-42 cites rule 9 for `.[dev,api]` while commands.md:84-85 says rule 9 gives `.[dev]`; the skill works around a missing pre-commit hook (:93, 125) but never installs it (rule 9 in this session's `CLAUDE.md`: once per clone).
12. minor — SKILL.md:94: `awk '{print $2}'` gives the guard the OLD name of a staged rename, splits names with spaces and passes deleted files; quoted non-ASCII names are handled only in commands.md:198-199.
13. minor — SKILL.md:98: `git rebase origin/main` refuses while modified files that step 1 (:91) left unstaged remain; no stash step.
14. minor — SKILL.md:129: row «`dataclass` … | … | `NamedTuple`» does not say which module, loaded by whom, or where the fix goes.
15. minor — audit-findings.md:31-32 «новій серії — нова літера»: A–V, X, Y, Z are taken; what comes next is a guess.
16. minor — SKILL.md:76-77: the name of the evidence subfolder is not given (only visible in sample output, commands.md:34, 120).
17. minor — contract-change.md:23 (`case:` only if the format changed) vs :32-33 (fixtures also when only the example changed): the commit prefix for a fixtures-only refresh is not stated.
18. minor — SKILL.md:14-15: no rule for the case where the installed skill and `skills/dental-os-photo/` in the clone differ.
19. minor — SKILL.md:3: the trigger «що потрібно від мене, щоб рухатись далі?» names no module and fires in chats about other packages.
20. minor — commands.md:152: the direct `run.py` call has no `--python`, which the wrapper passes (breaks_clean_run.sh:53); the default is unknown.
21. minor — `dental-os-audit-fix` (its SKILL.md:3, 11-12) also claims «закрий знахідки», «що лишилось з аудиту» for «інший пакет»; photo/SKILL.md:22-29 does not say which of the two audit cycles governs photo.
22. minor — when to raise the package `version` is not said (audit-findings.md:3 shows 0.2.0 → 0.3.0 per round); SKILL.md:153 asks only for a table row, the open list and a date.

## B. «склади список для тесту, бачиш папки з фото?» → `archive`

**B1** (archive/SKILL.md, «Перші дії в новому чаті»)
1. L30-32 — `get_device_info` («які теки підключено»); no device tools → tell the user to open the chat in the Claude app on the Mac and add the folder with «+».
2. L33-34 — read `packages/dental-photo/tools/archive_census/README.md` and section 4.5 of `packages/dental-photo/docs/knowledge-base.md` — «щоб не рахувати вже пораховане: список для тесту вже є».
3. L35-36 — pass the text of `scripts/mac_probe.sh` as the command of `device_bash`; compare the sha256 of the scripts with the table in the scripts' README.
4. L37-38 — ask who is in which folder and the goal: «новий підрахунок чи продовжити чинний список».
5. L39-40 — one sentence: what will be counted and whether photos must be opened; opening only after a separate «так».

**B2**
1. Numbers, seed, conclusions: `packages/dental-photo/docs/knowledge-base.md` 4.5 (SKILL.md:8, 73-74, 113).
2. Run outputs: `packages/dental-photo/docs/evidence/` (:9, 113-114), there `archive-census-2026-11/` (file-map.md:28).
3. What waits for the doctor: `packages/dental-photo/docs/open-questions.md`, «Дії лікаря з даними» (:115-116).
4. On the Mac: references/file-map.md; the real state from `scripts/mac_probe.sh` (:117); the current list is the CSV in the cards folder (file-map.md:15) — only its line count may be seen.
5. Project: `claude/photo-analysis.md`; `claude/index.md`, «Що лежить поза репозиторієм і проєктом» (:118). Scripts and their README: `packages/dental-photo/tools/archive_census/` (:9-10).
6. First: knowledge-base 4.5 — the skill says a list already exists, so the first question is whether to make a new one at all; then «Дії лікаря з даними»; then `mac_probe.sh`.

**B3**
1. **blocker** — references/commands.md:26 sets `OUT="$ARCHIVE/_Q4_перевірка_архіву"`, the live folder that holds `candidates.csv` and `views_by_photo.csv` (:53-54), and both `q4_views.py` commands (:98, 107) use `--out "$OUT"`. SKILL.md:60-62, 87 and commands.md:37-40 say these scripts rewrite those files together with the columns the doctor filled, and may run only into a new empty folder. Run as written, the documented commands destroy the doctor's marks. Also unclear: «та сама команда, доки … `DONE`» (:104) — may a resumed run reuse its own, now non-empty, new folder?
2. **major** — No step gets the repository. The first actions (SKILL.md:30-40) start at `get_device_info`; step 2 reads two repository files and step 3 needs the skill's script. The skill never says to connect or clone, with which right, nor who owns the repository (only «клону `dental_os`», :12). spec/SKILL.md:38-39 has such a pointer; this skill has none.
3. **major** — No explicit ban on listing connected folders (`device_list_dir`, `ls`, an unfiltered `find`). A listing of an archive root is a list of patient folder names. The rule (SKILL.md:83-85) speaks of files that hold names; step 3 (:35) says «не відкриваючи нічого з назвами» about the `_Q4` probe only. In this session the description of `device_bash` itself says "call device_list_dir first", and «бачиш папки з фото?» invites exactly that call.
4. **major** — stderr reaches the chat. Only the EXIF command has `2> census.err` (commands.md:89). `q4_views.py` (:98, no redirect at all, against SKILL.md:59), `--labels-only` (:107), `cards_census.py` (:113) and `cards_split.py` (:122) send stderr to the tool result. A Python error message usually quotes the path of the file it failed on, i.e. a patient's folder or card name. Not said: redirect stderr to a file, and what may be done with that file (SKILL.md:63-67 allows only saved stdout).
5. **major** — `mac_probe.sh:19` looks for `_Q4*` only at the top level of each connected folder. file-map.md:9, 15, 18 puts the archives under `Desktop/` and `Downloads/`; if the user connects such a parent, the probe prints the folder names and the Python line and nothing else — the same picture as "nothing has been counted", against step 2. Neither script nor skill says how to look deeper without printing names.
6. **major** — «продовжити чинний список» (SKILL.md:37-38) has no procedure. The list scripts write the list anew (:60-62) and Claude may see only its line count (:69). Not said: how a list is extended or redone without losing the doctor's marks; where the «нова порожня тека» must lie and what it is called (rule :86 allows only `_Q4_…`; `mac_probe.sh` knows top-level `_Q4*` and four fixed subfolders); how marks are carried over; how the fixed order (:70-72) survives a re-run.
7. minor — exact commands exist for 4 of the 12 scripts named in SKILL.md:52-54, 60-61 (`exif_census`, `q4_views`, `cards_census`, `cards_split`); the other eight, and how seed and strata are passed, only in the repository README.
8. minor — SKILL.md:12 «шляхи — від кореня клону», but `scripts/mac_probe.sh` (:35, 117, 122) and `references/…` (:44, 117) are skill-relative.
9. minor — `timeout 175/170` (commands.md:89, 98, 113) is above the default limit of a `device_bash` call in this session (120 s; 180 s only when `timeout_ms` is passed); SKILL.md:57-58 names the field but not that it must be set.
10. minor — commands.md:89: `exif_census.py` has no `--budget`; what to do after exit 124 (a cut `census.json`) is not said.
11. minor — commands.md:73-78: network from the Mac shell to PyPI and GitHub is assumed, no fallback; `$W/models` and `$W/cascades` are never created (`curl -o` fails without the folder); the model already lies in `скрипти/` (:59); `--no-deps` leaves numpy to the system.
12. minor — SKILL.md:35 says to pass the repository's script text, commands.md:45 runs the copy on the Mac from a hard-coded folder; with what to compare the sha256 of the Mac copies of `mac_probe.sh` and `names_check.py` is not said.
13. minor — SKILL.md:49-50: `cat > …` silently overwrites a script of the same name, against «старі не правити» (:48-49).
14. minor — commands.md:14 «`rm` заборонено»: what this means for pip, caches and scripts that delete or replace files in the connected folder, and whether to ask for the delete permission, is not said.
15. minor — SKILL.md:76-77 «помісячні розподіли згортати до років»: by what means, and is the README's «sha256 виходу» that of the raw or of the rolled-up file?
16. minor — SKILL.md:3: the trigger «скажи, які STL вибрати» has no step; only decisions.md:15 touches it.
17. minor — a false "LOOKS LIKE NAMES" on legitimate output (two capitalised words in a row, e.g. a phone model "… Pro Max" among `camera_models`, commands.md:92) leaves the file in the clinic and "counts by hand" (names_check.py:8-9) — by whom and how is not said.
18. minor — commands.md:19-20 says the shell's home «зникає разом із сесією», :32-33 says files of 31.10–05.11 were copied out of it on 09.12 — its lifetime is unclear.
19. minor — commands.md:113, 122: which script produces `q4_sessions.json` is not said.
20. minor — SKILL.md:37 asks who is in which folder although decisions.md:26-27 already answers it for the three known folders; ask for new folders only?

## C. «онови специфікацію модуля фото — вона відстає від коду» → `spec`

**C1** (spec/SKILL.md, «Перші дії в новому чаті»)
1. L26-30 — load the `docs` skill (`anthropic-skills:docs`), then `guide( items = ["topic.index", "topic.editing"] )`; no document tools → say so, do not edit the snapshot instead.
2. L31-36 — find the link (note `claude/photo-analysis.md` via `Projects`/`project_read`; line «Специфікація:» in `packages/dental-photo/docs/knowledge-base.md`; header of the snapshot in `packages/dental-photo/docs/spec/`), then `read( ref = {"object":"project","id":"<посилання цілком>"} )`; before any creation — `Artifact`, action `list`.
3. L37-39 — read `packages/dental-photo/docs/open-questions.md`, «Стан» of the package README, and per section its file from the table (:50-65); «Клону ще немає — спершу `dental-os-photo`, «Перші дії»».
4. L40-42 — `read( ref = {"object":"node","id":"<тіло>"}, engine = "prose", container = C, payload = {"projection":"outline"} )`; keep `rev`.
5. L43 — tell the user in one sentence which sections will change; ask if a decision's content, not a fact, changes.

**C2**
1. Link and revision number: note `claude/photo-analysis.md`; header of the current snapshot; live `rev` from any read (SKILL.md:135-136); the link also in `docs/knowledge-base.md` (:32).
2. What lags: `packages/dental-photo/docs/open-questions.md`, «По коду й документах» (:8, 137); README «Стан» (:9).
3. Snapshots: `packages/dental-photo/docs/spec/`, the largest revision number is current (:138-139); SKILL.md:47 itself carries «редакції 147».
4. First: `open-questions.md`, «По коду й документах» — the message says the document lags, and that list is where lag is recorded; then the outline and `rev` of the live document.

**C3**
1. **major** — The schema copy in the document, the first lag named at SKILL.md:17 («версія схеми»), has three different instructions: :67-68 «краще замінити посиланням … спершу спитати користувача»; pitfall :130 gives «у документі — посилання й номер версії» as the thing to do; photo/references/decisions.md:40 lists copying the schema into the specification under «вже відкинуто». Update the embedded copy, replace it with a link, or stop and ask — a guess (asking is the safe reading).
2. minor — SKILL.md:31-39: step 2 needs the link, which lies in a Project note or in two repository files; the clone appears only in step 3, so without `Projects` the order must be 3 → 2.
3. minor — SKILL.md:13: `C` is never written out (kind and id of the container), only «з першого читання».
4. minor — SKILL.md:28 `"topic.suggestions"`: the `guide` tool of this session lists the topics instructions, index, editing, tabs, comments, charts, chart-definition, diagram, uploads, sharing, skill — no "suggestions"; it puts finding and exporting a doc under `topic.sharing`, which the skill does not load.
5. minor — SKILL.md:27, 33, 41, 74, 82: bare names `guide` / `read` / `update` / `export`; the connector is not named, a file tool `Read` also exists, and in this session two of the four must first be loaded.
6. minor — SKILL.md:41 gives the payload `{"projection":"outline"}`, :72-73 only fragments `{"kind":"view",…}`, `{"kind":"search",…}` — no full call for the reads of step 1.
7. minor — no way to find lag that nobody recorded (:8-9, 137): if `open-questions.md` is silent, nothing says e.g. to export first and search the export for version and command names.
8. minor — SKILL.md:83-93 assumes the export result is saved as a JSON list of parts with `"text"`; a result returned inline, or a part without `"text"` (KeyError at :90), is not covered; the heredoc and its terminator are indented three spaces in the file.
9. minor — SKILL.md:100: the grep covers `skills` and finds :47 itself; changing it is a `root:` change and a re-pack of the installed skill, while :101 and :144 name one `photo:` commit.
10. minor — SKILL.md:146: no fallback when `Projects` is absent, though the note holds the link and the revision number.
11. minor — SKILL.md:115 «один-два рядки» vs :147 four things to report.
12. minor — SKILL.md:3: «внеси це в специфікацію» names no module.
13. minor — SKILL.md:97-99, 143-144: is a new snapshot due after every edit, or only when asked (:18 lists it as a use of its own)?

## D. Requirements (no violation of 1, 2, 5, 6, 7, 8, 10, 11 found)
1. minor — spec/SKILL.md:47 (req. 9): «на редакції 147» and `photo-spec-rev147.md` are the revision of the moment, and step 5 (:100) has to edit them after each snapshot; :50-65 is a snapshot of the document's structure kept in SKILL.md with no date or commit (the skill has no `references/`); :28 «цей документ приймає пропозиції правок» and :123 «сотні тисяч символів» describe the document as it is now.
2. minor — archive/SKILL.md:34 «список для тесту вже є» and :48 «На Mac уже є копії» (req. 9): state of the work.
3. minor — archive/SKILL.md:42-79 (req. 4): steps 4, 5, 7, 10 name scripts without commands (fragments at :50, 51, 64); see B3.7.
4. minor — archive/SKILL.md:28-40 (req. 3): the first actions omit the repository they then read; see B3.2.
5. minor — archive/SKILL.md:10 (req. 12) says the privacy rules «не повторюються», but :90 repeats the file patterns of rule 4 and :124-125 its convention for synthetic fixtures (rule text as carried by this session).
6. minor — photo/SKILL.md (req. 12): :41-42 restates the command of rule 9 in a changed form; :56-57 rule 6; :96 rule 8 without its exception; :103-104 one-phrase restatements of rules 2, 4, 6, 7; :104-105 the Project instruction.
7. minor — spec/SKILL.md:112 restates rule 6 and :114 rule 4, while :116 points to `CLAUDE.md` for «решта» (req. 12).
8. minor — photo/SKILL.md:96-97 (req. 4): the commit step has no command (it is in commands.md:193); :59 `make_sbom.py LOCK SBOM` is a placeholder.

## E. Scripts of the three skills
1. **major** — archive/scripts/mac_probe.sh:14, 26-30: any file with an ASCII name lying directly in `скрипти/`, `підсумки_прогонів/`, `кеш_підрахунку/` or `робоча/` is printed with name and size (and a sha256 prefix for `.txt .md .xml .py .sh .onnx`). The header (:2, 10) and SKILL.md:133 («без назв») hold only while nobody but this work writes there: a scan or export the doctor drops into one of them under a transliterated surname is printed, and the output goes straight to the chat with no `names_check` in between. The script also prints every top-level `_Q4*` folder name in full (:21) and every entry of the mount root (:16).
2. minor — photo/scripts/state.sh:21-23 under `set -euo pipefail` (:4): a `grep` with no match (version line or `SCHEMA_VERSION` moved) ends the script silently with status 1 — catalogue count, README state and evidence list are not printed.
3. minor — state.sh:9: without `--verify`, a missing `origin/main` prints the literal `origin/main` and then `?`.
4. minor — state.sh:24: catalogue entries are counted by the text shape `^    ("`; a reformatted catalogue gives a wrong number without notice.
5. minor — photo/scripts/breaks_clean_run.sh:21-22: OUT_DIR is created before it is refused as lying inside the repository; the test compares a logical `pwd` with git's physical top-level, so a symlinked path passes.
6. minor — breaks_clean_run.sh:30, 32-50: nothing checks that OUT_DIR is empty; if the inline Python dies before writing (e.g. `run.py` renames its private `_env` or `TIMING_TESTS`), "BASELINE FAILED … see baseline.log" points to a file that is missing or left by an earlier run, and that old last line is what :49 writes into `breaks.meta.txt`.
7. minor — breaks_clean_run.sh:39-40: six test folders are hard-coded for the baseline (455 tests against 609 of the package, commands.md:96, 131 — the difference is not explained); whether `run.py` judges breaks on the same set cannot be seen from the skill.
8. minor — breaks_clean_run.sh:53-58: exit 0 and "caught" also for a break stopped by a collection or fixture error (commands.md:141); the script does not mark such rows, the check is left to the reader (SKILL.md:74-75).
9. minor — breaks_clean_run.sh:24 discards git's own message; :25 if the run is killed (time limit) the worktree entry in `.git` and the copy in the temp folder stay, and nothing mentions `git worktree prune`.
10. minor — breaks_clean_run.sh:35-37 and photo/scripts/refresh_photo_fixtures.py:30-32 load a module by path without putting it into `sys.modules` — the cause named in pitfall SKILL.md:129.
11. minor — breaks_clean_run.sh:51-53: an empty `"${ARGS[@]}"` under `set -u` fails in bash older than 4.4.
12. minor — breaks_clean_run.sh:8, 18: the commit's tree is run with the working tree's `.venv`, an editable install of the working tree; that the copy's `src` wins rests on `run.py`'s `_env`, which the skill does not show.
13. minor — refresh_photo_fixtures.py:36-42 leans on four internals of dental-case's script (`made_out[0]`, `record(…, "x")` with an unexplained last argument, `photo_variants`, `OUT`) without any check; :46-53 copies the files one by one and writes `fixtures.json` only at the end, so a fixture missing from the index (KeyError at :47) leaves the folder half updated and the temp folder in place.
14. minor — refresh_photo_fixtures.py:53 rewrites the whole `fixtures.json` in its own formatting although the docstring (:5-6) speaks of the photo sha256 lines; :16 advises `git checkout -- packages/dental-case/tests/data/modules`, which throws away every other uncommitted change there (against photo/SKILL.md:112).
15. minor — mac_probe.sh:28-29: `sha256sum` and `stat -c` exist only in the Linux shell of `device_bash`; started on the Mac itself every line shows errors, and the exit status is 0 either way (:39).
16. minor — mac_probe.sh:16-17 an empty mount root prints no hint; :19, 23 `read -r` without `IFS=` trims names; :35 "other files" also counts every library file under `робоча/`, so the number says little; by my reading, when the connected folder is itself a `_Q4*` folder every file lands in "other files".
17. minor — archive/scripts/names_check.py:34 prints its argument path as given, and an unreadable argument raises with the path in the traceback and stops the remaining files; called with a glob it lists every file name of a folder — "prints numbers, never the text" (:4) holds for content only.
18. minor — names_check.py:26: input that is not UTF-8 (UTF-16 or cp1251 CSV from Excel, `.doc`, `.docx`) yields no words and passes as "counts only", exit 0; replacement characters and NUL are not counted as suspicious.
19. minor — names_check.py:20, 33 misses more than SKILL.md:65-66 admits: names in capitals, names joined by `;`, `_`, `-` or `,` (the doctor's CSV uses `;`, SKILL.md:68), surname with initials, any list of up to 150 distinct words; the sample itself finds a name-like pair in 46 of 94 lines (commands.md:140).
20. minor — names_check.py:39-42: exit 1 means "looks like names", "no arguments" and "crashed" alike.

## F. The two added files
1. **major** — independent-review/references/other-reviews.md:88-92 (§4, differences of a CODE review of the photo module) and §5 sit in a file whose title (:1) and whose only pointer (independent-review/SKILL.md:24) are about reviews without clones. A developer who follows the cycle for dental-photo is told to write the record to `packages/<пакет>/docs/gates/review-….md` (SKILL.md:75) and gets the root `.venv` (prepare_review.sh:39-43, brief-template.md:78), while other-reviews.md:11, 90, 92 say the opposite for this package (no `gates` folder → `docs/evidence/`; interpreter of `packages/dental-photo/.venv`). Nothing leads from the cycle to §4.
2. **major** — handover/scripts/heredoc_files.py:25, 33: `>>` is taken like `>`, an unquoted tag like a quoted one, and `<<-` like `<<`. An appended chunk is listed and saved as a whole file; with an unquoted tag the shell expands `$…`, backticks and backslashes, with `<<-` it strips leading tabs — so "the bytes `cat` wrote" (:6) and the printed sha256 are wrong in these cases, and nothing in the output marks them. A script written to the user's computer in parts (`>` then `>>`) can never match by sha256.
3. minor — other-reviews.md:9-10: the agent writes nothing, yet its report is to be kept «файлом … дослівно» — how is not said (no pointer to `dental-os-handover/scripts/agent_reports.py`); file names of report and record are not given (only the sample at :102).
4. minor — other-reviews.md:11 sends the record to prompt-templates.md §3, whose columns (scenarios run, breaks, "fixed" = test + break) fit code reviews only; packages without `docs/gates/` other than dental-photo are not covered.
5. minor — other-reviews.md:43, 59-67: both prompts need web lookups by the agent; nothing for a session without web tools; the guard before committing the saved report is not mentioned.
6. minor — other-reviews.md:3 «01–06 — факти, 07 — рецензія специфікації», while independent-review/SKILL.md:122 also names the code-review task in that folder — its number is missing.
7. minor — other-reviews.md:94-102 keeps a second list of reviews beside `packages/dental-photo/docs/evidence/README.md` (:11).
8. minor — other-reviews.md:90-91: the other place that hard-codes the root `.venv` is not named (prompt-templates.md:99); :91 does not say that the breaks are the developer's job — the brief forbids reviewers the mutation set (brief-template.md:85).
9. minor — heredoc_files.py:40-55: no check that `<turns-dir>` exists (tool_calls.py:43-45 has one): a wrong path gives "0 files", exit 0; the number of shell calls scanned is not printed.
10. minor — heredoc_files.py:25 silently misses `cat <<'EOF' > PATH`, `tee PATH <<EOF`, a tag followed by anything but a newline (`<<'EOF' && …`) and tags with non-word characters.
11. minor — heredoc_files.py:30: only a tool named exactly `Bash` or ending in `device_bash` is read; a shell tool under another name is skipped without notice.
12. minor — heredoc_files.py:25, 33: no word boundary before `cat` and any target is accepted — `cat >&2 <<EOF` is listed as a file `&2`; a partly quoted target (`"$D"/x.py`) keeps a stray quote; targets are not expanded (`$W/…`), so `<text>` must match the spelling in the command.
13. minor — heredoc_files.py:37-42: `list a b` ignores the extra argument; saving everything needs an empty string as `<text>` — neither is in the usage (:10-11).
14. minor — heredoc_files.py:22: the scripts folder stays first in `sys.path` for the whole run, so later imports can resolve there despite `-I`.

## G. Privacy
No patient's name, card number, visit date, key or token found in the three skills. What looks like one:
1. Folder names of the clinic's archive — «5.2», «photos», «pacient»: archive/SKILL.md:85; archive/references/commands.md:25, 49-51; decisions.md:11-12, 26-27; photo/references/glossary.md:37, decisions.md:38. «ортодент» (archive/SKILL.md:101, decisions.md:26) is a folder name from inside the archive and is not in the exemption of SKILL.md:85; it reads like a category or organisation name, not a person.
2. Work folders and files on the clinic's computer, named by this work — the two `_Q4_…` folders, the test-list CSV and its cancelled copy, `candidates.csv`, `views_by_photo.csv`: archive/references/file-map.md:9-18 (with their place under `Desktop/` and `Downloads/`), commands.md:26, 52-63, mac_probe.sh:13; photo/references/file-map.md:49.
3. Real totals of the clinic's archive, counts only: archive/references/commands.md:101 (sessions, patients, photos), :116 (cards and pictures), :138-140 (line and word counts of three files on the Mac; :140 is the candidates file).
4. Hashes, none a secret: the stamp commit in every reference (line 3); git commits and a tree id in photo/references/commands.md:14, 18-19, 22, 41, 48, 51-52, 127-128; sha256 prefixes of config and fixtures (:97, 174-176); sha256 prefixes of scripts and texts on the Mac (archive commands.md:55, 58-59, 63); the full sha256 of the public YuNet model (:78).
5. Dates of the project's work, not of visits: the stamps; run dates in photo commands.md:3, 130, 133 and archive commands.md:3-4; decision dates in both decisions.md; dated file names (brief, answers, lock file, breaks folder); the selection rules "2016+" and "± 30 днів" (archive decisions.md:13, 15).
6. Numbers that are not card numbers: FDI teeth 11/21; ADR 0001–0010; audit ids (P0-01, P1-01, P1-11, P2-16); break ids (X30, Z01, A5, E5, C3, E4); file sizes in bytes; «редакції 147».
7. The GitHub login of the repository owner and the repository URL: photo/SKILL.md:33, photo/references/commands.md:68, file-map.md:5.
8. Clinical-looking text of the synthetic demo case (photo/references/commands.md:207-208, marked synthetic at :204); the format of the pseudonym, without a value (glossary.md:18).
9. Ways a name could still reach the chat are B3.3, B3.4, E1 and E17.

1 blocker, 12 majors, 84 minors.
