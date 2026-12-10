<!-- The report of the first agent without the chat's context, 10.12.2026. The agent could not write this file itself
(its file tool refused report files), so its final message is saved here word for word by the chat that started it.
It read a fixed copy of the three skills made at about 09:42, before the later fixes of that day. -->

# Agent check 1 — report

Read: the 23 files under `/home/claude/handover-case/agent-check-1/skills/` (3 `SKILL.md`, 12 references, 8 scripts) and nothing else. No script was run. One command was run: `find` on that folder, to learn the file names (the reading tool does not list a folder). `/home/claude/handover-case/agent-check-1/REPORT.md` was NOT written: the file tool refused it («Subagents should return findings as text, not write report files»), and I did not go round the refusal with a shell command; this message is the only copy. Nothing from memory or from this session's project context was used; two facts come from the session's own tools: it lists no `Projects` tool, and its shell tool states limits for background commands (A3.3).

Short names: `case` = `dental-os-case`, `lens` = `dental-os-case-lens`, `brk` = `dental-os-case-breakages`, `ref/` = `references/`; a path without them is a repository path. In D, a requirement that is not named had no violation in any of the three files.

## A. «продовжуй платформу «Цифровий пацієнт»» — skill `case`

### A1. First five actions

1. Clone with write access — `case/SKILL.md:37-45`, `case/ref/new-chat.md:8-12`. No clone: tool `add_repo` (`owner: soloveeej`, `repo: dental_os`, `access: push`), then clone with the command from its answer. Then `git status --short; git log --oneline --branches --not --remotes; git stash list` (:40); if that shows nothing foreign, `git fetch -q origin && git merge -q --ff-only origin/main` (:41); then `git push --dry-run origin main` (:42).
2. Rules — `case/SKILL.md:46-49`. Read `CLAUDE.md` and `docs/architecture.md`; tool `Projects`: `project_read`, `path: claude/index.md`, for «Правила для нотаток»; read `packages/dental-case/docs/brief/patient-avatar-prompt-v1.0.md`: rules 1–10 and the section of the phase in work.
3. State — `case/SKILL.md:50-56`. `project_read` of `claude/patient-avatar.md`; `bash skills/dental-os-case/scripts/state.sh` (:52); then what it points to: `packages/dental-case/docs/STATUS.md` («Next step», «Open questions»), the last section of `packages/dental-case/docs/decisions.md`, the last gate record in `packages/dental-case/docs/gates/`.
4. The standing instruction — `case/SKILL.md:57-59`. Read `packages/dental-case/docs/decisions.md`, section «2026-11-30 — the user's standing instruction».
5. Environment — `case/SKILL.md:60-65`, `case/ref/new-chat.md:27-30`. Read the last block of `state.sh`; no `.venv`: `uv sync --all-packages`, then once per clone `uv run --no-sync pre-commit install`; then `bash skills/dental-os-case/scripts/run_tests.sh contracts <робоча тека>` (:63), where `<робоча тека>` is a folder outside the clone such as `/tmp/case-work` (:18).

After these: one message to the user in Ukrainian, then the work that «Next step» names (`case/SKILL.md:66-67`).

### A2. Where the state lies

1. The Project note `claude/patient-avatar.md` and its line in `claude/index.md` — `case/SKILL.md:50, 170, 178-180`; copies for reading may lie in `/mnt/project/` (`case/ref/commands.md:133-134`).
2. `bash skills/dental-os-case/scripts/state.sh`, with `--breakages` if wanted — `case/SKILL.md:52, 163`.
3. `packages/dental-case/docs/STATUS.md`: what is done, «Next step», «Open questions (all for the user)», the ЗК requests, the session log — `case/SKILL.md:54, 164`. What waits for the user is listed there only; `case/ref/decisions.md:61-63` names the topics of the snapshot day.
4. `packages/dental-case/docs/decisions.md`: the last section and the sections of the standing instruction — `case/SKILL.md:55, 57, 165`.
5. `packages/dental-case/docs/gates/` — `case/SKILL.md:55-56, 166`.
6. `packages/dental-case/docs/phase2.md` … `phase5.md`, `requirements.csv`, `hazards.csv` — `case/SKILL.md:167-168`; `planner-parameters-pending.md`, the numbers the user owes — `case/ref/decisions.md:32`.
7. `packages/dental-case/docs/evidence/session-2026-12-10/` — `case/SKILL.md:169`.
8. The session's working folder (progress file; run logs and their `exit=` line) and git itself: `git status --short`, `git log --oneline -3`, `git diff --stat`, `git stash list` — `case/SKILL.md:40, 155`; `case/ref/new-chat.md:37-45`.

First: the note, because `case/SKILL.md:50` puts it first and :170 calls it the short text for a new chat; then `state.sh`; then `STATUS.md`, which wins where they differ (:56). With no `Projects` tool I start at `state.sh` and `STATUS.md`, which `case/ref/new-chat.md:21-22` calls fuller than the note.

### A3. What I lack

1. **major** — `case/SKILL.md:39-44`. The fenced block fetches and fast-forwards (:41) before the sentence under it says «Є незапушені коміти чи зміни — нічого не зливай» (:44): run as written, the merge is done before I have looked. Nothing checks that the checked-out branch is `main` before that merge; the branch is first printed by `state.sh` in step 3.
2. **major** — `case/SKILL.md:15-17`. «чинна та копія, що в `main`», and every command is `bash skills/dental-os-case/scripts/…` inside the clone. No first action says to compare or read again `skills/dental-os-*/` of the clone against the copy this chat was given, nor what to do when `main` has no such folder (run the scripts from the given copy? stop?). Which text governs is a guess.
3. **major** — Long runs. `case/SKILL.md:84` says «у фоні», :147 names only the ten-minute limit of a foreground command, `case/ref/pitfalls.md:20` only «не закінчуй хід». The shell tool of this session stops a background command after 30 minutes by default and after two hours at most (its own description; no skill file mentions it). `case` takes about an hour, `viewer` half an hour or more, `slow` 2 h 5 min (`case/ref/commands.md:45-48`), and none of them can be continued. No form of start is given (a limit to set, a detached process), so I would guess; `slow` may not be able to finish at all, and then nothing can be committed under :84.
4. **major** — The environment of dental-photo. `case/scripts/state.sh:89`: without `packages/dental-photo/.venv` «its fixtures cannot be made again; two repository tests skip». No first action builds it (`case/SKILL.md:60-61`; `case/ref/new-chat.md:27-35`). `case/SKILL.md:153` ascribes «два `skipped`» to a copy and sends the final run «у клоні», where by `state.sh` the same two skip. `case/ref/commands.md:112-116` does not say what `make_module_fixtures.py`, which makes «усю теку» anew, does without that environment (stops? leaves or drops the photo fixtures?), and says it was not run on the snapshot day. Whether and when a new chat builds it is a guess.
5. **major** — The cache of made scans. `brk/SKILL.md:42`: «не діли з іншим прогоном», with no reason. Yet `case/SKILL.md:86-92` starts up to two full runs at once with one `<робоча тека>`, which `case/scripts/run_tests.sh:45` turns into one shared `phase2-cache`; and `brk/ref/commands.md:79` gives a fresh-copy run `<робоча тека>/cache`, the folder `brk/scripts/bk_try.py:80` takes by default. When sharing is safe I cannot tell.
6. **minor** — `case/SKILL.md:42` calls the dry run «чи є право запису»; `case/ref/new-chat.md:11-12` says it «не доводить права». What to tell the user after a clean dry run is unclear.
7. **minor** — `case/SKILL.md:45` «назви, що зробити (`references/new-chat.md`, розд. 1)»: that section (:13-15) says only that write access is needed, not what the user does to give it.
8. **minor** — `case/SKILL.md:48-49`: step 2 wants the brief's section of «тієї фази, над якою працюєш» before step 3 has read the state; no file maps phases to sections of the brief.
9. **minor** — No `Projects` tool: `case/ref/new-chat.md:19-23` covers the note, not «Правила для нотаток» of `case/SKILL.md:46`; the name of the `claude/index.md` copy in `/mnt/project/` is not given (`case/ref/commands.md:133` names one file).
10. **minor** — `case/ref/commands.md:131-132`: `project_write` «з повним текстом (або `local_path` …)» — the parameter that carries the text is not named.
11. **minor** — `case/SKILL.md:62-65`: `contracts` is «кілька хвилин» in `case/ref/commands.md:50`, but one test of that file took eleven minutes (`brk/ref/entry-format.md:66`), over the limit of :147; and a failure is read as «модуль змінив вихід», though the environment can cause one too.
12. **minor** — `case/SKILL.md:55-56` «останній запис воріт»: which file is the last is not said; the gate of a lens (`case/ref/new-chat.md:64`) has no named file at all.
13. **minor** — No cycle for opening a phase or closing a gate: `case/SKILL.md:69-108` is the cycle of one change; there are only pointers (:121; `case/ref/glossary.md:25`), though phase 6 is named as coming (`lens/SKILL.md:29`).
14. **minor** — `case/SKILL.md:74-75`: a new decision takes «наступним номером Д-…»; into which section of `decisions.md` it goes is not said.
15. **minor** — `case/SKILL.md:94-95` (documents in the same commit) against `case/ref/commands.md:127` (hashes only after the push): the later commit that carries hashes is described only in `brk/SKILL.md:92-94`.
16. **minor** — `case/ref/new-chat.md:40-41`: the progress file of the previous session lies in that session's working folder; a new chat is told neither where it was nor what to do when `/tmp` is gone.
17. **minor** — `case/ref/commands.md:13-27`: the sample output of `state.sh` lacks lines the script prints (`state.sh:20, 31, 43-66`) and shows one lens, with no mark that it is cut; :3-4 «кожну команду запущено» against :116 «генератор не запускався».
18. **minor** — `uv` missing: `case/scripts/state.sh:88` prints it, no step says what to do.

## B. «роби наступну лінзу» — skill `lens`

### B1. First five actions

1. The first actions of `case`, since none were made in this chat (`lens/SKILL.md:34`) — all of A1, with its commands.
2. `python3 -I skills/dental-os-case-lens/scripts/lens_list.py` (`lens/SKILL.md:35-38`).
3. Read the order line in `packages/dental-case/docs/STATUS.md`, «Next step» (`lens/SKILL.md:39`).
4. Read (`lens/SKILL.md:40-42`): the brief, section 6 (the rules of lenses and the paragraph of this speciality) and 5.5–5.7; `packages/dental-case/docs/phase5.md`, sections 1–3 and the section of the last lens built; that lens's specification in `packages/dental-case/docs/lenses/`.
5. Start a progress file in the working folder (`lens/SKILL.md:43`); its name is not given, its content only in `case/ref/pitfalls.md:44`. Then step 1 of the cycle: the facts from the modules' files (`lens/SKILL.md:49-50`).

### B2. Where the state lies

1. `python3 -I skills/dental-os-case-lens/scripts/lens_list.py`: the lenses, their questions, whether each is named everywhere — `lens/SKILL.md:119`.
2. `packages/dental-case/docs/STATUS.md`, «Next step» and the paragraph of the phase: the order, the next lens, what was done with each — `lens/SKILL.md:39, 120`.
3. `packages/dental-case/docs/lenses/` (:121); `packages/dental-case/docs/phase5.md`, the lens's section (:122); `packages/dental-case/docs/decisions.md`, the lens's section with the reviewers' findings (:123).
4. `packages/dental-case/docs/evidence/session-2026-12-10/reviews/`: tasks and reports of lenses 1–7 — `lens/SKILL.md:124`.
5. The working folder: progress file, tasks and reports of the reviewers, logs — `lens/SKILL.md:19, 43`.
6. Everything of A2.

First: as in A2, then `lens_list.py`. Which lens is next I take only from the order line of «Next step» (`lens/SKILL.md:39`); the snapshot (`case/ref/decisions.md:28`; `lens/ref/spec-template.md:3-4`) points to orthognathic surgery after seven lenses built, to be confirmed there.

### B3. What I lack

All of A3 applies; A3.3 weighs most here, since one lens needs every full run, three reviews and a fresh-copy run (`lens/ref/lens-cycle.md:85-96`). In addition:

1. **major** — The order of steps 5–8. `lens/SKILL.md:62-69` puts the self-check (5), the review (6), the breakages (7) and the «як збудовано» documents (8) in that order. `lens/ref/review.md:22-23` wants the documents written before a reviewer starts («без документів йому нічого звіряти»), :45-46 has the reviewer judge the breakage entries, `lens/ref/lens-cycle.md:50-52` checks the lens's section of the phase document at step 5, and `case/SKILL.md:76` wants code, test and breakage together. Followed by number, the review has nothing to compare; the real order is a guess.
2. **major** — The number of review rounds. `lens/SKILL.md:10` and :132 say three rounds, :95 «не пропускай і не скорочуй»; :64-65 and `lens/ref/review.md:15-16` say to stop when a round gives no critical or serious finding. Not said: whether rounds 2 and 3 run when round 1 is clean, and what follows (and under which numbers) when round 3 still finds a serious one.
3. **major** — Documents while a run goes. `lens/ref/lens-cycle.md:96`: «довгі прогони запускай у фоні й тим часом пиши документи, а не код: дерево під прогоном не змінюється». `case/SKILL.md:92` and `lens/SKILL.md:110`: while a run goes, the tree is not changed. The documents (`phase5.md`, `STATUS.md`, `requirements.csv`, `hazards.csv`, `lenses/*.md`) lie in the tree. Edit them in place, or draft outside and copy in afterwards — a guess.
4. **minor** — `lens/ref/spec-template.md:36`, `lens/ref/lens-cycle.md:41`: a reason comes «із закритого списку причин платформи»; the file that holds the list is not named.
5. **minor** — Id and code of a new lens: only «літера лінзи й номер» (`lens/ref/spec-template.md:34`) and the `[a-z_]+` that `lens/scripts/lens_list.py:40, 43` can read; a taken letter (O, S in `case/ref/glossary.md:23`) is not provided for.
6. **minor** — Numbers of the reviewers' findings for the next lens: `R7-…` for lens 7 but `R5A-…` for lens 2 (`lens/ref/review.md:11`; `case/ref/decisions.md:17`).
7. **minor** — `lens/SKILL.md:55` «нова версія документа кейсу, якщо змінився його зміст» against `case/ref/file-map.md:69-74` and `lens/ref/lens-cycle.md:30`, where a new lens always means a new version; the size of the step, the lens's own `version` and the glossary's version have no rule.
8. **minor** — `lens/SKILL.md:57`: by the order of this file `lens_list.py` still prints MISSING twice after step 3 (browser test, breakage entries: `lens_list.py:69-75`, made in steps 4 and 7); the comment «названа всюди, де треба» does not say so.
9. **minor** — `lens/SKILL.md:71-72` «кожен окремо; пуш»: the block of `case/SKILL.md:102-105` rebases right after one commit, which git refuses while the other packages' changes are uncommitted; that all three commits precede one fetch, rebase and push is not said.
10. **minor** — Tasks and reports of reviewers go «у теку доказів пакета» (`lens/SKILL.md:132`; `lens/ref/review.md:60`); only `session-2026-12-10/reviews/` of the development chat is named — the new folder's name, its index and the commit that carries it are not.
11. **minor** — `case/ref/commands.md:114` wants «дерево чисте» for the generator, while a new phantom variant means editing the generator first (`lens/ref/lens-cycle.md:31`).
12. **minor** — No agent tool: `case/ref/new-chat.md:62-65` leaves the gate open «із записом», but says neither where that record goes nor whether steps 9–12 (commits, push) still run.
13. **minor** — «притримане» (`lens/SKILL.md:60`) is not in `case/ref/glossary.md`: held back by the module (`lens/ref/review.md:75`) or by the platform until a declaration (`lens/ref/module-facts.md:40`)?

## C. «прожени навмисні поломки для останніх змін» — skill `brk`

### C1. First five actions

1. The first actions of `case` (`brk/SKILL.md:37`) — all of A1.
2. `python3 -I packages/dental-case/scripts/breakages_phase5.py . --check` (`brk/SKILL.md:38-41`).
3. `mkdir -p <робоча тека> && cp -a <наявний кеш> <робоча тека>/cache` (`brk/SKILL.md:42-45`). In a new chat the only candidate is `<робоча тека>/phase2-cache`, if the `contracts` run of A1.5 made one (`case/scripts/run_tests.sh:45`); otherwise only the `mkdir`.
4. `sed -n 1,16p packages/dental-case/scripts/breakages_phase5.py` (`brk/SKILL.md:46-47`).
5. The cycle, steps 2–3: `python3 -I skills/dental-os-case-breakages/scripts/bk_stale.py breakages_phase5.py` (`brk/SKILL.md:57`), then `python3 -I skills/dental-os-case-breakages/scripts/bk_changed.py <коміт> - breakages_phase5.py > <робоча тека>/names.txt` (:62). After that: probes with `bk_try.py` (:67-68) if the changes are not committed; if they are, `bk_changed.py <коміт запису> <новий коміт> …`, `split -n l/2 …` and two `bk_fresh_run.py` calls (:82-85).

### C2. Where the state lies

1. `python3 -I packages/dental-case/scripts/breakages_phase5.py . --check`; all scripts: `bash skills/dental-os-case/scripts/state.sh --breakages` — `brk/SKILL.md:138`.
2. `packages/dental-case/docs/STATUS.md` and the gate records in `packages/dental-case/docs/gates/`: the last run of each phase and lens — commit, «N із N», what was rewritten (`brk/SKILL.md:139`); «Next step» also says how the script is run (:101).
3. `packages/dental-case/docs/evidence/session-2026-12-10/run-logs/` and `…/chat-scripts/` — `brk/SKILL.md:140`.
4. The head of the breakage script itself — `brk/SKILL.md:46-47, 100-101`.
5. The working folder: `names.txt`, `try.txt`, `run_a.txt`, `run_b.txt`, the cache; a repeated call continues from them — `brk/SKILL.md:62-71, 82-89`.
6. Everything of A2.

First: as in A2, then `state.sh --breakages` (cheap; says whether the texts still apply), then `STATUS.md` for the commit of the last recorded run, because `bk_changed.py` cannot start without it.

### C3. What I lack

All of A3 applies. In addition:

1. **major** — Which commit. `brk/SKILL.md:60-62` and :82 need `<коміт>` / `<коміт запису>`: «його коміт називає файл стану». `STATUS.md` holds one per phase and lens (:139); no heading, pattern or command picks the last, `state.sh` does not print it, and it is not said whether it is the commit the run was made on or the separate record commit of :92-94. The snapshot suggests `a2b0697` (`brk/ref/commands.md:29-34`), unconfirmed.
2. **major** — What «для останніх змін» selects. `brk/scripts/bk_changed.py:25-27` returns the entries whose own file, texts or tests differ — not the entries that guard code or tests touched by the last changes. If `M` did not change, `names.txt` is empty and every later step ends with code 0 having run nothing (E22). Whether the request means that set, entries by a word for the touched parts, or `--all` («години; лише для запису воріт фази», `brk/ref/commands.md:101`), and whether probes (steps 2–6) or the fresh-copy run (step 8) is wanted, is a guess.
3. **major** — `--check` on an older script. `brk/SKILL.md:26` sends me to old entries whose text no longer applies, and the only check shown is `python3 -I …/breakages_phase5.py . --check` (:40, :56). `case/scripts/state.sh:63` shows that a `breakages_*.py` can lack `--check` and then «would edit this tree». No line of `brk/SKILL.md` says so: the same command with an older script's name starts real breakages in the working tree, against :103. :138 «усі скрипти разом» is also untrue for such scripts — `state.sh` does not start them.
4. **major** — A cache made during a breakage. `brk/SKILL.md:44`: «немає кешу — його зробить перша проба». That probe builds it with one breakage applied (`brk/scripts/bk_try.py:79-100`); a fresh-copy run does the same in `<copy>cache` (`brk/scripts/bk_lib.py:122`). Not said whether what is cached can depend on the broken code, nor that a run without a breakage should come first. Step 8 (:84-85) leaves each copy an empty cache; how to seed two is not shown. (Sharing: A3.5.)
5. **minor** — `brk/SKILL.md:90-91`: no command compares the sets; the logs also hold rows of entries «also selected» (`brk/scripts/bk_fresh_run.py:114-117`).
6. **minor** — `brk/SKILL.md:92-94`: where in `STATUS.md` the record goes, and the name of the «нова тека сесії» under `docs/evidence/`, are not said.
7. **minor** — The log of a fresh-copy run has one line per entry and no failing test (`brk/ref/commands.md:89-93`): the rule of `brk/SKILL.md:108` can be checked on probes only, not on the run that gives «N із N» (:114).
8. **minor** — Page entries under `bk_try.py`: `DENTAL_CASE_DEMO_CASE` (`brk/scripts/bk_try.py:20`) is absent from step 4 (`brk/SKILL.md:65-71`); without it every browser test builds a case of its own.
9. **minor** — `case/ref/pitfalls.md:14` «окремо, без ліміту» against `brk/SKILL.md:124`: how the script's limit per entry is lifted is not said.
10. **minor** — `kill -INT` (`brk/SKILL.md:105`; `brk/ref/commands.md:106`): a job started with `&` from a non-interactive shell can inherit an ignored SIGINT; how the background run must be started for the signal to work is not said.
11. **minor** — Scripts of earlier phases: whether their rewritten entries need probes and a fresh-copy run (such entries run the whole suite: `brk/scripts/bk_lib.py:16, 75`) is not said.
12. **minor** — Whether the record commit of `brk/SKILL.md:92-94` (documents and logs only) needs the full runs of `case/SKILL.md:84` again is not said.

## D. The `SKILL.md` files against the twelve requirements

1. Req. 2 — **minor** — `lens/SKILL.md:3` switches the skill on for the lens «естетика»; :29 says the aesthetic module is phase 6, «не лінза», and no skill covers «її план і рішення».
2. Req. 4 — **major** — `lens/SKILL.md:47-74`: twelve steps, one command (:57). Step 4 (which command runs the tests), step 6 (how a reviewer is started) and step 10 («кожен окремо; пуш») carry neither a command nor a pointer to one; `lens/ref/lens-cycle.md:4-5` sends the commands on to the other two skills.
3. Req. 4 — **minor** — `case/SKILL.md:96-98`: step 7 names the generator without its command (it is in `case/ref/commands.md:110`); :84 «у фоні» has no form of start.
4. Req. 4 — **minor** — `brk/SKILL.md:90-94`: steps 9 and 10 have no command.
5. Req. 6 — **minor** — `case/SKILL.md:144`: the third column says how to call the skip, not what to do.
6. Req. 9 — **minor** — `lens/SKILL.md:3`: the description lists the lenses not yet built — the state of the queue; :124 «з лінз 1–7».
7. Req. 9 — **minor** — `case/SKILL.md:57-59, 67, 128-130` retell a dated decision of the user and state that it is in force — a state that `decisions.md` holds and the user can change.
8. Req. 9 — **minor** — Names and numbers of the moment: `breakages_phase5.py` in every command of `brk/SKILL.md:40-85` and `sed -n 1,16p` (:46); `phase5.md` as the lenses' document (`lens/SKILL.md:41, 68, 122`); `phase2.md … phase5.md` and `…-v1.0.md` (`case/SKILL.md:167, 48`); durations (`case/SKILL.md:87, 147`; `brk/SKILL.md:71`); a behaviour of dental-ct and decision numbers (`lens/SKILL.md:39, 81, 103, 106`).
9. Req. 10 — **minor** — All twelve reference files carry the stamp on line 3, written «Знімок на 10.12.2026, `main` @ `bc268aa`; правду кажуть файли.» — with backticks, so the literal form `main @ <commit>` occurs in none of them.
10. Req. 12 — **minor** — `case/SKILL.md:119` retells `CLAUDE.md` пп. 4, 6, 8 (years 2090–2099, no face surface in git, «не запущено — не пройдено»), :99 п. 8 (one package — one commit, the prefixes), :60-61 п. 9 (the commands), :123 `docs/architecture.md` (reads the modules' files, does not import them).
11. Req. 12 — **minor** — `case/SKILL.md:125, 178-180` retell «Правила для нотаток», which :46 says live in `claude/index.md` (read the current version, write the whole text back, read again, report a failed write); `lens/SKILL.md:133` repeats it.

## E. The scripts

1. **major** — `case/scripts/run_tests.sh:56-58, 62-63`: `case`, `slow`, `face`, `contracts` and `quick` run without `-rs` (only `viewer` and `repo` have it, :60-61). A skipped test is then a count in the last line; its name and reason are in neither log, and the code is 0. `case/SKILL.md:92-93, 177` demand that what did not run be reported; for `case` and `slow` that means hours of running again.
2. **major** — `brk/scripts/bk_try.py:67-78` and `brk/scripts/bk_fresh_run.py:39-46, 106-107`: a row of the output file is known by its name alone. After a fix, a repeated `bk_try.py … --out` skips the entry that was `NOT CAUGHT` and returns 0 (:75, :121). `bk_fresh_run.py` with the same `<out>` and a new commit skips every name reported on the old commit and prints «N of N caught» for a commit on which they never ran; the lines «resumed on <commit>» (:127) are not read. Neither `brk/SKILL.md:65-71, 79-89, 129` nor `brk/ref/commands.md` says to take a new output file.
3. **major** — `brk/scripts/bk_fresh_run.py:137-141, 109-112`: the comparison of the copy with the commit is printed to the standard output only and never written to `<out>`; a second call, or `--tally`, goes through `finish(names, rows, None)` and returns 0. A run that left a difference returns 1 once and 0 ever after, and the log that goes into the evidence folder cannot show what `brk/SKILL.md:147` asks («копія тотожна комітові»).
4. **major** — `brk/scripts/bk_try.py:73-80` with `BK_SCRATCH=<робоча тека>` as in `brk/SKILL.md:67`: every call uses the same `tree`, `pt` and `cache`, and `bk_lib.py:87-88` deletes `tree` at each entry. Two calls at once (`brk/SKILL.md:107` allows two runs; :64 offers `--page` and `--code` lists) destroy each other's copy, and the failures that follow count as `caught` (:106). Nothing guards this; the default folder, one per process, would.
5. **minor** — `run_tests.sh:59`: the Playwright warning is appended to the log, which `run()` then overwrites (:54); it tests only `import playwright`, not Chrome (so does `state.sh:85`; `case/SKILL.md:144` names both).
6. **minor** — `run_tests.sh:30-31, 71`: its codes 2 and 3 mean a wrong call and a foreign tree, but pytest's own 2 (collection error, interrupt), 3 and 4 leave through the same exit.
7. **minor** — `run_tests.sh:35-36`: `guard` stops without `.venv`, although it runs the system `python3` (:67).
8. **minor** — `run_tests.sh:44, 52`: runs of one kind share the log and `--basetemp`; two `quick` runs with one LOG_DIR (mine and a reviewer's) delete each other's folders.
9. **minor** — `run_tests.sh:46, 65-66`: `guard` with `TREE=<copy>`: in a tree that is not a clone the git commands list nothing, and the result is «no changed or new file», `exit=0`.
10. **minor** — `run_tests.sh:41`: the message «no such tree:» prints an empty name (the variable has just been overwritten).
11. **minor** — `state.sh:3` «nothing written»: `git status` (:25-26) can rewrite `.git/index`; importing the packages (:71-79) can write `__pycache__` into the clone; `--breakages` starts every breakage script (:64).
12. **minor** — `state.sh:92`: with no pytest running it prints `0` twice, on two lines (`pgrep -c` prints 0 and fails, then `echo 0`).
13. **minor** — `lens/scripts/lens_list.py:47` reads `breakages_phase5.py` only, while `brk/SKILL.md:19` makes the last phase's script the current one.
14. **minor** — `lens_list.py:69-72` counts breakage entries only through a variable in the script's head written exactly `X = "packages/dental-case/src/dentalcase/lenses/<file>"`; entries that name the file otherwise give a false MISSING, and no reference states the rule.
15. **minor** — `lens_list.py:73`: the third alternative matches any quoted occurrence of the lens id in `test_in_browser.py`, so «whole» does not show that a page test exists.
16. **minor** — `lens_list.py:77-78`: a lens file without questions prints «NO QUESTIONS» but is not counted; the script can still end «every lens is whole», code 0.
17. **minor** — `lens_list.py:39, 42, 45`: the patterns need `LENS_IDS = (`, a one-line `"lens": {"enum": [...]}` and glossary entries of one shape; another layout reads as «NOT FOUND» or MISSING, not as an error.
18. **minor** — `brk/scripts/bk_lib.py:121`: only `dentalcase` and `dentalface` come from the copy; the other packages are imported from the clone's `.venv`, that is from the clone's working tree. A «fresh copy of the commit» is one only while the clone stands at that commit; no tool checks it (:119 and `bk_fresh_run.py:5-6` say «the copy's code»).
19. **minor** — `bk_fresh_run.py:132-136, 144-153`: the breakage script's exit code is written to the log and otherwise ignored; a crash (a stale entry) comes out as code 3, «run the same call again».
20. **minor** — `bk_try.py:94-95`: a `.py` entry that does not compile ends the call with a traceback and code 1, the rest of the list untried; a `.js` entry is not syntax-checked, so its syntax error counts as `caught` (`brk/ref/entry-format.md:20` says it must not); :98-100 has no time limit per entry.
21. **minor** — `bk_try.py:73`: BK_SCRATCH is not checked. Relative — the call stops with code 3; inside the clone — the scratch folder shows as untracked files there and is copied into the copy (the head says «the tree untouched»).
22. **minor** — No names: `bk_changed.py:32` writes one empty line; `bk_try.py` then returns 0 without a word and `bk_fresh_run.py` prints «0 of 0 caught», code 0.
23. **minor** — `bk_fresh_run.py:51-57`: `git ls-tree -r` without `-z` quotes a path with non-ASCII characters; such a file would be reported both `missing` and `added`.
24. **minor** — `bk_lib.py:47, 118` (`str | None`) and `bk_fresh_run.py:49`: the tools need a system `python3` of 3.10 or later; no file says so, and `state.sh:73` prints only the venv's version.
25. **minor** — `brk/scripts/bk_stale.py:9` «Reads only» and `bk_lib.py:5-6` «it changes nothing» hold only while the head of the breakage script has no effects: the tools execute it (`bk_lib.py:66-72`), for `bk_changed.py` and `bk_fresh_run.py` as it stands in any commit named.

Found: 0 blockers, 17 majors, 62 minors.
