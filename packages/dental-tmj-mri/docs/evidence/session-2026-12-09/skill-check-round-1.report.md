I read all 24 files under the folder (3 `SKILL.md`, 10 references, 11 scripts) and ran nothing. Whatever the skills cite in the repository or the Project (`tests/mutation/run.py`, `scripts/guard_private_files.py`, `tmjmri`, the notes) lies outside the folder and is unchecked.

Short paths used below:
- `tmj/` stands for `/tmp/claude-0/-home-claude/b6ec9c8d-1b6d-562c-9d57-a2c65995a0bf/scratchpad/agent-check-1/skills/dental-os-tmj-mri/`
- `review/` stands for `/tmp/claude-0/-home-claude/b6ec9c8d-1b6d-562c-9d57-a2c65995a0bf/scratchpad/agent-check-1/skills/dental-os-independent-review/`
- `handover/` stands for `/tmp/claude-0/-home-claude/b6ec9c8d-1b6d-562c-9d57-a2c65995a0bf/scratchpad/agent-check-1/skills/dental-os-handover/`

# A. «продовжуй модуль МРТ СНЩС»

The phrase is in the description of `dental-os-tmj-mri` (`tmj/SKILL.md:3`).

## A1. First five actions

1. Connect `soloveeej/dental_os` with write access; stop if there is none. Source: `tmj/SKILL.md:28`. The skill gives no command or tool call. The only write check is `git push --dry-run origin main` in `tmj/references/commands.md:172`.
2. Read the rules: `CLAUDE.md` and `docs/architecture.md` in the clone, and «Правила для нотаток» in the Project note `claude/index.md`. Source: `tmj/SKILL.md:29`. No tool call is named.
3. Read the state. Source: `tmj/SKILL.md:30–35`. First the Project note `claude/tmj-mri.md` («інструмент Projects»), then:
   ```
   git fetch -q origin main && git merge -q --ff-only origin/main
   bash skills/dental-os-tmj-mri/scripts/state.sh
   ```
   Then the last sections of `packages/dental-tmj-mri/docs/gates/*.md` and `packages/dental-tmj-mri/docs/open-questions.uk.md`.
4. Build the environment and check the tree is green. Source: `tmj/SKILL.md:36–40`.
   ```
   bash skills/dental-os-tmj-mri/scripts/checks.sh env
   bash skills/dental-os-tmj-mri/scripts/checks.sh tests
   ```
5. Send the user one message: what changed in the package after the note, which questions wait for him, what can be done without his decisions. Start nothing that waits for a decision. Source: `tmj/SKILL.md:41–46`. For the first point, `tmj/references/commands.md:35` gives `git log --oneline 5bf9c96..origin/main -- packages/dental-tmj-mri`, with the note's commit in place of `5bf9c96`.

## A2. Where the state lies

1. Project note `claude/tmj-mri.md` and its line in `claude/index.md`: the short entry for a new chat (`tmj/SKILL.md:30, 137`).
2. `bash skills/dental-os-tmj-mri/scripts/state.sh`: versions, last commit of the package, mutation journal, newest records (`tmj/SKILL.md:128`).
3. `packages/dental-tmj-mri/docs/plan.md`: stages and gate criteria (`tmj/SKILL.md:129`).
4. `docs/gates/*.md` of the package: what is done and the evidence (`tmj/SKILL.md:130`). The files are `stage-0.md`, `stage-1.md`, `stage-R.md`, `audit-2026-11-18.md`, `review-2026-11-18.md` (`tmj/references/file-map.md:14–16`).
5. `docs/open-questions.uk.md` of the package: what waits for the clinician (`tmj/SKILL.md:131`).
6. `docs/inputs/`, `docs/adr/`, `docs/assumptions.md`, `docs/clinical-definitions.md`, `src/tmjmri/rules/tmj_rules.yaml` (`tmj/SKILL.md:132–135`), and `docs/risk-analysis.md` (`tmj/references/file-map.md:30`).
7. `docs/evidence/README.md` (`tmj/SKILL.md:136`), `docs/evidence/session-2026-12-09/inventory.uk.md` (`handover/SKILL.md:125`), `docs/evidence/project-note-2026-11-25.uk.md` (`tmj/references/file-map.md:56`).
8. `tests/mutation/journal.jsonl` and `safeguards.py`: caught and open breaks (`tmj/references/file-map.md:47`).
9. Open items spread over several files: Open sections of the gate records, «наше» in assumptions, `provisional` and `pending` in the rules, `src: proposed` in `glossary.yaml` (`tmj/references/workflows.md:34`).
10. Project notes: the audit `claude/audit-dental-tmj-mri-2026-11-18.md` with parts 2–4, `claude/patient-avatar-step0a.md`, `claude/index.md` (`tmj/references/file-map.md:67–70`; `handover/SKILL.md:126`).
11. Stamped snapshots inside the skill: `tmj/references/decisions.md` and section 1 of `tmj/references/commands.md`.

I would read the note `claude/tmj-mri.md` first. `tmj/SKILL.md:30` puts it first, and step 5 reports what changed after the note, so the note's commit is the baseline. Right after it come the fetch, `state.sh` and the newest gate records, because the stamps say the files tell the truth and the note may lag. Without a tool for Project notes I would start at `state.sh`.

## A3. What I lack

1. **major** — `tmj/SKILL.md:28` gives no command or tool for connecting the repository and no clone location. The write check is only in `tmj/references/commands.md:169–174` and `handover/SKILL.md:35`, and section 2 does not point to it. A dry run does not prove that a real push to `main` is accepted; a refusal would surface at `tmj/SKILL.md:74`, after the work is done.
2. **major** — Every command is `bash skills/dental-os-tmj-mri/scripts/…` from the clone root (`tmj/SKILL.md:33, 38–39, 53–54, 58–60, 64–65, 72, 128, 146`; `tmj/references/commands.md:5`). This skill never says its folder must be in the repository under `skills/`. The only source is `handover/SKILL.md:78`, and the request makes it conditional (`handover/references/request-2026-12-09.md:28`). Missing: what to run if `skills/` is not in `main`, and which copy wins if the attached and repository copies differ.
3. **major** — `tmj/SKILL.md:29, 30, 137, 144–150` need Project notes read and written, but the tool is only called «інструмент Projects». The calls are named only in `handover/references/session-cache-map.md:40–44`. Not stated: that the chat must be inside the Project, and what to do when the session has no such tool. The session of this check has none; there the note steps cannot be done at all.
4. **major** — `tmj/references/commands.md:5` says every command was run on 09.12 and the output is real. Five outputs are unfilled placeholders: `<<ROOT>>` (:78), `<<MUT_ONLY>>` (:108), `<<MUT_STALE>>` (:115), `<<MUT_WHOLE>>` (:122), `<<PUSH>>` (:166). I cannot tell what a passing run prints or whether these were run. Since `checks.sh` exits 0 on failure (E1), the printed text is the only signal.
5. **major** — After the message of step 5 (`tmj/SKILL.md:41–46`) it is not said whether I start the unblocked work in the same turn or wait. It is also not said whether «продовжуй» lifts a gate stop (`tmj/references/glossary.md:12`). `tmj/SKILL.md:104` covers only «Ок, рухайся далі», and `tmj/references/workflows.md:56` defines «продовжуй» only for the audit workflow.
6. **major** — `tmj/SKILL.md:68` says «згенеруй приклади знову» with no command anywhere in the skill. For the copies in `packages/dental-case/…` «з копіями й sha256» (`tmj/SKILL.md:120`) there is no copy command, no file named for the sha256 and no word on dental-case's own tests. When schema and glossary versions change is not said either (`tmj/references/workflows.md:20–21, 26` cover definitions, rules and package only).
7. **major** — `tmj/SKILL.md:74` pushes in the same line as the rebase. `tmj/SKILL.md:77` says to run `checks.sh root` again after a rebase onto others' commits, but by then the push has gone out.
8. **major** — `tmj/SKILL.md:62–67` requires only the whole mutation set before a gate record. `review/SKILL.md:16–17` requires an independent review before a gate record «етапу або його частини» and after every 3–4 ADRs; its description (:3) says «перед закриттям етапу». The module cycle never mentions the review, and I cannot tell whether the per-step audit records (`tmj/references/workflows.md:54–55`) need one.
9. **minor** — Preconditions of `checks.sh env` are not stated (uv, network, a system `python3` with Playwright, tesseract, node). Nothing says what to do when tests are red at the start or `env` prints `MISSING`, or whether skipped browser tests count as green (`tmj/SKILL.md:36–40`).
10. **minor** — Commit and push are step 6 (`tmj/SKILL.md:69–77`); the gate record and the edit of `open-questions.uk.md` are step 7 (:78). A second commit is implied, not stated. Where to keep the commit-message file, the note copy and `pairs.json` so that `git status` is clean (:142) is not said.
11. **minor** — Path bases are mixed in `tmj/SKILL.md`. `docs/…` is the repository root at :29, :68, :96, :118 and the package at :78, :85, :87, :98, :130–136. The references state their base (`workflows.md:5`, `file-map.md:5`); `SKILL.md` does not.
12. **minor** — «останні розділи `docs/gates/*.md`» (`tmj/SKILL.md:35`) names neither files nor how many sections. The reading order also differs from `tmj/references/file-map.md:11–18`, which adds `docs/plan.md` and the package `README.md`.
13. **minor** — Pre-commit hooks («один раз на клон») appear only in `tmj/references/commands.md:176–189`. Sections 2 and 3 of `SKILL.md` do not mention them.
14. **minor** — `tmj/SKILL.md:32` and :74 assume local branch `main` is checked out and holds the work. On another branch `git push -q origin main` prints nothing and pushes nothing new; only :75 would show it.
15. **minor** — `only <id> [<id> …]` (`tmj/SKILL.md:53`) is shown with one id and a placeholder output (`tmj/references/commands.md:107–108`). «запускай у фоні» (:62) does not say how to read the result of a run that prints only its last 15 lines.
16. **minor** — Codes collide: `А-1…А-3` in Cyrillic for questions (`tmj/references/glossary.md:48`) and `A-NN` in Latin for reviewer A (:51); hazards `H1…H8` (:52) and break ids `…H66` (:54); audit findings `P0-…` (:50) and break ids `P01…` (:54). JMA, NMI and QA-аркуш are defined nowhere (`tmj/references/decisions.md:34, 47, 115, 223`).
17. **minor** — `tmj/references/workflows.md:87, 90` use `tmjmri dataset lint` and `tmjmri dataset cloud-init`. The list of remaining commands in `tmj/references/commands.md:156` has neither.
18. **minor** — `tmj/references/decisions.md:35` cites «Pullinger et al. 1985»; the source list at :204–205 has only two 1986 papers.
19. **minor** — The `state.sh` sample (`tmj/references/commands.md:10–30`) lacks the `working tree` line and the `== records to read` block that the script prints (`tmj/scripts/state.sh:13, 31–35`). I cannot tell whether it was shortened or predates the script.
20. **minor** — The description phrase «підключи репозиторій і роби далі» (`tmj/SKILL.md:3`) is not tied to the package. In a chat about another package it would switch on this skill, which :22 forbids.

# B. «зроби незалежний огляд останніх змін у пакеті»

The phrase «зроби незалежний огляд» is in the description of `dental-os-independent-review` (`review/SKILL.md:3`).

## B1. First five actions

1. Connect `soloveeej/dental_os` with write access and clone it. This skill has no such step; I borrow `tmj/SKILL.md:28`. Write access is needed because the review ends in a commit to `main` (`review/SKILL.md:92`).
2. Read `CLAUDE.md` and `docs/architecture.md`. Source: `review/SKILL.md:66`.
3. Fix the scope. Source: `review/SKILL.md:27–31`. The commit comes from the last `packages/<пакет>/docs/gates/review-*.md`.
   ```
   git log --oneline --stat <коміт останнього огляду>..HEAD -- packages/<пакет> | head -60
   ```
4. Commit everything that must be reviewed (`review/SKILL.md:32`; in a fresh clone, confirm `git status` is clean), then check the tree is green and the environment ready (`review/SKILL.md:33`). This skill gives no command. For MRI only, `tmj/SKILL.md:38–39` gives `checks.sh env` and `checks.sh tests`.
5. Split the scope, one reviewer and one letter per part (`review/SKILL.md:34`), then make the clones (`review/SKILL.md:38–41`).
   ```
   bash skills/dental-os-independent-review/scripts/prepare_review.sh <тека огляду> A B C D
   ```

## B2. Where the state lies

1. `packages/<пакет>/docs/gates/review-*.md`: review records; early MRI reviews are in `packages/dental-tmj-mri/docs/gates/stage-1.md` (`review/SKILL.md:85`). The model record is `review-2026-11-18.md` (`review/references/prompt-templates.md:68`).
2. `packages/dental-tmj-mri/docs/evidence/review-prompts/`: the brief (08) and prompts (03, 05–07, 09–16) that worked (`review/SKILL.md:86`; `review/references/prompt-templates.md:3`).
3. The package's mutation set: `tests/mutation/` or `tests/mutations/`, named by the package README (`review/SKILL.md:87`).
4. Whether a review is due: `git log` after the commit of the last review record (`review/SKILL.md:88`).
5. The package's open-questions file and the Project note (`review/SKILL.md:94`).
6. `packages/<пакет>/docs/evidence/`: brief, prompts and reports of each review (`review/SKILL.md:55`).
7. During a review, in the session work folder: `<тека огляду>/BRIEF.md`, `<letter>/dental_os`, `<letter>/work/scripts/`, `<letter>/work/REVIEW.md` (`review/SKILL.md:42`; `review/scripts/prepare_review.sh:18–20`). Not durable (`review/SKILL.md:77`).
8. Known findings for the brief: the audit and earlier reviews (`review/SKILL.md:78`).

I would read the newest `review-*.md` of the package first, after the two rule files. It gives the commit for the scope command and the findings that go into «вже відоме».

## B3. What I lack

1. **major** — `review/SKILL.md:25–34` starts from a working developer session: no repository connection, no rules, no environment. The only bootstrap is `tmj/SKILL.md:28–40`, and `tmj/SKILL.md:23` says not to use that skill for reviews. Neither points to the other.
2. **major** — The package is not named. Every path and command has `<пакет>` (`review/SKILL.md:29, 31, 52, 55, 85, 87`), and there is no rule to ask or choose. Assuming MRI would be a guess: `tmj/references/commands.md:3, 12` say it has not changed since 25.11 and that the newest commit on `main` is a `case:` commit.
3. **major** — For any package other than MRI nothing concrete is named: test and environment commands (`review/SKILL.md:33`), the mutation-set command (:93), the open-questions file and Project note (:94), the `PYTHONPATH` layout (`review/references/brief-template.md:76`). With no earlier `review-*.md` there is no base commit, and the skill is silent.
4. **major** — «Коміт останнього огляду» has two meanings. `review/SKILL.md:31` takes it from the last record, which states the commit the reviewers worked on (`review/references/prompt-templates.md:71`). `review/SKILL.md:88` means the commit that added the record together with the fixes (:55, :92). The two ranges differ by all post-review fixes.
5. **major** — Launching reviewers (`review/SKILL.md:50–51`) has no tool call and no parameters: which tool, agent type, model, how to ensure «не форк», how to run in parallel. «на іншій моделі» names no model. `handover/scripts/tool_calls.py:42–45` shows earlier calls were `Agent` or `Task` with `subagent_type` and `model`, but the values are not in the skill.
6. **major** — `review/references/brief-template.md:75–80` tells reviewers to call `<developer's clone>/.venv/bin/python` directly. `tmj/SKILL.md:112` and `tmj/references/commands.md:63–70` say exactly this leaves `.venv/bin` off PATH, so the dcm2niix tests skip. The brief does not tell reviewers to put that folder on PATH or how to call the CLI against their clone.
7. **major** — Re-running reviewers' scripts on the fixed tree (`review/SKILL.md:54`) has no command. `review/references/prompt-templates.md:90` says it was never run as a command and the 18.11 folders did not survive. The brief (`brief-template.md:81`) does not require a script to take the tree path as a parameter, though `prompt-templates.md:88` relies on changing «лише шлях до клону». The verdict is `held` in `brief-template.md:95–96` and `HELD` in `prompt-templates.md:88`.
8. **minor** — `review/SKILL.md:55` and :92 list brief, prompts and reports for `docs/evidence/`; :77 says reports and scripts vanish and points to step 9. Whether scripts are committed, and under which names, is not said.
9. **minor** — The example reuses letters `A B C D` (`review/SKILL.md:40`), the letters of the 18.11 review (`tmj/references/glossary.md:51`), so new ids repeat old ones.
10. **minor** — The resume prompt points to `work/out/` (`review/references/prompt-templates.md:52`). Neither the brief nor the first prompt asks reviewers to use it.
11. **minor** — Fixes and finishing (`review/SKILL.md:53, 92–94`) give no commit, push, guard or note commands and no pointer to the module skill's cycle, unlike `handover/SKILL.md:68`.
12. **minor** — `| head -60` on `git log --stat` (`review/SKILL.md:29`) cuts the scope after a few commits.
13. **minor** — `handover/SKILL.md:20` sends «аудит чи огляд коду» to this skill. `review/SKILL.md:10` says it is not the audit, which runs in a separate chat by a prompt kept outside the repository and the Project.

# C. «збери з цього чату скіллсет і врятуй із кешу сесії всі дані й напрацювання»

The phrase is the description of `dental-os-handover` verbatim (`handover/SKILL.md:3`).

## C1. First five actions

1. Read the task in full (`handover/SKILL.md:24`). The message carries no task text, so the specification is `handover/references/request-2026-12-09.md` (`handover/SKILL.md:10`).
2. Check whether there is a cache (`handover/SKILL.md:25–30`). If there is no work folder, clone or attachment, say so in the first line.
   ```
   pwd; ls -la . ~ /mnt/user-data /mnt/user-data/outputs /mnt/user-data/uploads /mnt/user-data/attachments/* 2>&1 | head -80
   find / -maxdepth 5 -name .git -not -path '/proc/*' 2>/dev/null; true
   df -h . | tail -1
   ```
3. Describe the clone without changing it (`handover/SKILL.md:31–37`). Stop if there is no write access, no space, or something must be deleted or overwritten.
   ```
   cd <клон> && git status --short --ignored | head -30; git stash list; git branch -vv
   git log --oneline origin/main..HEAD; git ls-remote origin refs/heads/main
   git push --dry-run origin main
   ```
4. Read the rules: `CLAUDE.md`, `docs/architecture.md`, «Правила для нотаток» in `claude/index.md` (`handover/SKILL.md:38`).
5. Start a working-notes file in the session work folder and update it after every step (`handover/SKILL.md:39`).

## C2. Where the state lies

1. `packages/dental-tmj-mri/docs/evidence/session-2026-12-09/inventory.uk.md`: what was rescued from the chat «мрт» and where (`handover/SKILL.md:125`).
2. `claude/index.md`, section «Що лежить поза репозиторієм і проєктом» (`handover/SKILL.md:126`).
3. `skills/` in the repository: skill sources (`handover/SKILL.md:127`).
4. `handover/references/request-2026-12-09.md` and `request-2026-12-04.md`: the requests verbatim (`handover/SKILL.md:128`).
5. Cache places (`handover/references/session-cache-map.md:9–15`): `/home/claude/<клон>`, the session work folder, `/mnt/user-data/outputs/`, `/mnt/user-data/attachments/<id чату>/`, `/mnt/user-data/uploads/`, `~/.claude/projects/<тека>/<сесія>.jsonl` and its `tool-results/`.
6. The chat history through the history tool (`handover/SKILL.md:51`).
7. Project notes `claude/<тема>.md` and `claude/index.md` (`handover/SKILL.md:69`).
8. My own working-notes file (`handover/SKILL.md:39`).

I would read the request text first, because its rules bind every later step. The cache check comes second, since its result is the first line of my answer if nothing is there. `inventory.uk.md` comes next, to avoid rescuing what is already saved.

## C3. What I lack

1. **major** — A brand-new chat has no history and most likely no cache. `handover/SKILL.md:25` covers the case of no cache (say so, work from the chat's text) but not a chat with no text. Not said: report there is nothing to rescue and stop, or update the existing skills from the repository (:75).
2. **major** — `find / -maxdepth 5 -name .git` (`handover/SKILL.md:28`, comment «усі клони») cannot see clones in the session's work folder. That folder is itself five levels deep here (`/tmp/claude-0/-home-claude/<id>/scratchpad`). A clone inside it has `.git` at depth 7 or more; reviewer clones made by `prepare_review.sh` are at depth 9.
3. **major** — Delivery is unnamed: «надішли файлом» (`handover/SKILL.md:70, 95`), «покажи карткою скіла» (:95), `<тека для файлів>` (:93). `handover/references/session-cache-map.md:11` suggests `/mnt/user-data/outputs/`, but the skill does not say so.
4. **major** — «Є такий — онови його (`skills/` у репозиторії, перелік скілів користувача)» (`handover/SKILL.md:75`) does not say how to read the user's list, which copy to edit, or which wins when the attached, repository and installed copies differ. Line 78 also drops the request's condition «Якщо правила репозиторію цього не дозволяють — скажи» (`handover/references/request-2026-12-09.md:28`).
5. **minor** — The description step truncates: `| head -80` over six listings (`handover/SKILL.md:27`), `| head -30` on `git status --short --ignored` (:33). `git log --oneline origin/main..HEAD` (:34) covers only the current branch against the last fetched `origin/main`.
6. **minor** — History reading (`handover/SKILL.md:51`): the tool is not named, and «великими сторінками» has no number (the tool in this session caps a page at 50 turns). When the hourly limit stops the reading, :111 says only to name unread turns, not whether to wait and resume.
7. **minor** — No way is given to test write access to the Project without writing (`handover/SKILL.md:37`), and no threshold for «бракує місця» (:29).
8. **minor** — Step 1 is «нічого не змінюй», but its outputs are relative names (`cache-files.tsv` :49, `<тека>/turns` :53, `pairs.tsv` :62). The script paths force the clone root as current folder, so the outputs land in the clone. `cache-files.tsv` holds raw attachment names.
9. **minor** — The format of `pairs.tsv` is only in `handover/scripts/compare_copies.py:8`. How to match an attachment (stored with an id prefix, `session-cache-map.md:12`) to its copy in `docs/inputs/` is not said.
10. **minor** — Guard command (`handover/SKILL.md:87`): `<коміт до роботи>` is never recorded by the first actions. `git diff --name-only` also lists deleted files (no `--diff-filter=d`, unlike `tmj/scripts/checks.sh:36`). Project notes and the packed `.skill` are not in that diff.
11. **minor** — `request-2026-12-04.md` is listed as a request (`handover/SKILL.md:128`) and the description's second phrase is its wording, but :10 names only the 09.12 text as the specification. The 04.12 text asks for other deliverables (eight blocks, one zip, a start message).
12. **minor** — «Запусти кожну команду й кожен скрипт зі скілів» (`handover/SKILL.md:82`) covers a real `git push`, an hour-long mutation run, `checks.sh env` and agent launches. The only guidance is to mark what was not run.
13. **minor** — The checker agent (`handover/SKILL.md:84, 118`) has no tool call and no prompt text, only «три питання».
14. **minor** — «Надішли її користувачу до будь-яких змін» (`handover/SKILL.md:64`) against «Дозволу на кожен крок не питай» (:103): send and go on, or send and wait.
15. **minor** — Where a new inventory goes (`handover/SKILL.md:125` names only the 09.12 MRI file) and where the long old note is kept verbatim (:69) are left to analogy with `tmj/references/file-map.md:56–57`.

# D. The three `SKILL.md` against the twelve requirements

Requirements not named below had no violation in any of the three files.

Requirement 3 (first actions in a new chat):
1. **major**, counted as B3.1 — `review/SKILL.md:25–34`: «Перші дії» are the first actions of a review inside a working developer session, not of a new chat.
2. **minor** — `handover/SKILL.md:22–39` assumes a clone exists (`cd <клон>`, :33). Nothing covers a session without one, though step 2 (:68) needs the repository.

Requirement 4 (exact commands); all counted above:
3. **major**, counted as A3.1, A3.3, A3.6, A3.7 — `tmj/SKILL.md:28, 30, 68, 147` have no command or call; :74 and :77 are in the wrong order.
4. **major**, counted as B3.3, B3.5, B3.7, B3.8, B3.11 — `review/SKILL.md:33, 50–51, 54, 55, 93` have no command or call.
5. **major**, counted as C3.3, C3.6, C3.13 — `handover/SKILL.md:51, 69–70, 84, 95` have no command or call.

Requirement 9 (no state):
6. **minor** — `tmj/SKILL.md:88`: «На реальних даних не запускалось» is a statement of state.
7. **minor** — `tmj/SKILL.md:98` hard-codes the latest answers file `answers-2026-11-03.md`; :113 states that Playwright is not in `uv.lock`; :118 fixes the depth `--deepen=400`. These are facts of the moment, though not counts or hashes.
8. **minor** — `review/SKILL.md:86`: «(МРТ, 30.10–18.11)» gives dates of past reviews.

Requirement 12 (point, do not rewrite):
9. **minor** — `tmj/SKILL.md:28` («Патчів і архівів не роби»), :68 (the `case:` commit), :73 (prefix `tmj:`, English) and :143 («не запускалось») restate rules that :96 places in `CLAUDE.md` and `docs/architecture.md`. The cells of :96–99 also carry each rule in short.
10. **minor** — `tmj/SKILL.md:119, 145–150` restate the note rules (read the current version first, write back, reread, keep it short) that :99 places in `claude/index.md`.
11. **minor** — `tmj/SKILL.md:101–106` is headed «Чого у файлах немає», but :106 («Код існує тільки в `main`…») is recorded as decided on 18.11 in `tmj/references/decisions.md:227`.
12. **minor** — `review/SKILL.md:62` restates the synthetic-name rule (word prefix, years 2090–2099) and cites `CLAUDE.md`, п. 4 in the same line.
13. **minor** — `handover/SKILL.md:69` (read the current note first), :70 and :115 (archives do not go into git), :102 and :104 (not run is not «працює»; no identifiers) restate rules of the notes, `docs/architecture.md` and `CLAUDE.md`. Line 76 of the same file says to point, not rewrite.

# E. Scripts

I found no option that a command lacks as used, and no script path that cannot exist once `skills/` is in the repository (A3.2).

1. **major** — `tmj/scripts/checks.sh:27, 28, 39, 40, 41`: `tests`, `root`, `stale`, `only` and `mutation` end in `| quiet | tail`, so the script exits 0 when pytest or `run.py` fails. `env` (:19–25) exits 0 when `uv sync` fails and shows only its last 3 lines. With `-rs` and `tail -n 25` (8 for `root`) most names of failed tests are cut; only the final count line is reliable.
2. **major** — `tmj/scripts/checks.sh:31`: in `uv run --no-sync tmjmri rules-check 2>&1 | quiet | tail -n 4 || rc=1` the `||` sees the exit status of `tail`. A failing `rules-check` never sets `rc`, and `gate` exits 0 if the lock and the guard pass. Line 32 does it correctly with `PIPESTATUS`.
3. **minor** — `tmj/scripts/checks.sh:33, 38` pass file lists unquoted, so a name with a space is split into names that do not exist. `git ls-files -m` (:36) also lists files deleted but not staged. What the guard does with a missing path I cannot check.
4. **minor** — `tmj/scripts/checks.sh:19`: `uv sync` without `--locked` can rewrite the tracked `uv.lock`. Line 20 needs `python3` to be the system interpreter; with a venv active it finds no Playwright. The help (:42) prints `set -u` as its last line.
5. **minor** — `tmj/scripts/state.sh:14, 33`: in a shallow clone, which `tmj/SKILL.md:118` expects, `git log -1 -- <path>` returns the boundary commit. «last commit of the package» and the record dates can then be wrong; the script does not check for a shallow clone.
6. **minor** — `tmj/scripts/state.sh` exits 0 whatever was missing. Line 23 hard-codes `v2\.` and takes the first match in the file. Line 29 finds an open break only if its `'id'` is within 8 lines above a line starting with exactly two spaces and `'open':`, and can pick up the previous entry's id. Line 28 prints an empty line without warning when the journal's last line is not the summary. Line 3 («from anywhere inside the clone») holds only if the path to the script is adjusted.
7. **minor** — `tmj/scripts/weak_catches.py:28` looks for `safeguards.py` beside the journal, so with a journal outside the repository (the case of `tmj/references/commands.md:121`) every «protects» is `?`. Line 30 prints «not caught: N» for all rows that are not `caught`, open and error rows included; it says 1 where the journal's own summary says `not_caught: 0; open: 1` (`commands.md:28, 130`).
8. **minor** — `tmj/scripts/weak_catches.py:39, 43–44`: the docstring says «without importing the package», but the file is executed with the system `python3`. An import or `__file__` in `safeguards.py` would break it. Only the first list of dicts with `id` is taken.
9. **minor** — `tmj/scripts/note_edit.py:25–33` checks «exactly once» against the original text, then applies the pairs one after another with `str.replace`, which replaces every occurrence in the already changed text. Pairs that overlap, or whose `new` contains a later `old`, give 0 or 2+ replacements while the script reports all pairs written.
10. **minor** — `review/scripts/prepare_review.sh:11`: the «outside the repository» guard tests the parent of `<review-dir>`. If the parent does not exist yet, or `<review-dir>` is the repository root itself, the guard passes and lines 15–19 create folders and clones inside the developer's tree, against the header (:2–3). A symlinked path can also slip through.
11. **minor** — `review/scripts/prepare_review.sh:19`: each clone's `origin` is the developer's clone, so a reviewer's `git push` would write into it; only the brief's wording prevents that. Line 25 prints `$ROOT/.venv/bin/python` without checking it exists. `work/out/` is not created (:18). The help (:8) prints `set -eu`.
12. **minor** — `handover/scripts/history_store.py:2` says «Reads only.»; lines 72–74 create `<out-dir>` and write or overwrite one file per turn.
13. **minor** — `handover/scripts/history_store.py:33–34, 55–57` reads every session under `~/.claude/projects` and keys turns by number only, so turns of two chats are merged. The «missing» list (:76) is built from this run's sources only and starts at 0. Turns stored by a run made before a context compaction (`handover/references/session-cache-map.md:14`) are reported missing, and a longer stored file is overwritten by a shorter one.
14. **minor** — `handover/scripts/history_store.py:74` stores turns unescaped, and `handover/scripts/tool_calls.py:16–17` then splits on literal `</tool>` and `</parameter>`. A written file whose own text contains them (these scripts do) can be cut at that point in `files` mode, with no message.
15. **major** — `handover/scripts/prose_digest.py:34–36` drops every line that has no character above U+024F, is under 400 characters and does not start with `- | # * [`, in Human turns as well. Commands, paths, numbers, code blocks and a reply typed in Latin letters vanish. A Human turn can print empty, which `session-cache-map.md:23` teaches me to read as «attachment only». The docstring (:4–5) says this applies when the chat is not English, but nothing detects the language. `handover/SKILL.md:54` calls it without `--keep-english`.
16. **major** — `| cut -c1-800` (`handover/scripts/prose_digest.py:5`, `handover/SKILL.md:54`) truncates every long line. GNU `cut -c` has counted bytes, so that is about 400 Cyrillic letters and can split one. A long paragraph of the user is cut, against `handover/SKILL.md:58` («Текст кожного ходу прочитай сам») and rule 1 of the request.
17. **minor** — `handover/scripts/tool_calls.py`: `files` restores only `Write` calls (:53), so a file later edited or created in the shell comes back in its first version or not at all. The same base name twice in a turn overwrites (:55), and output goes to `./written/` in the current folder (:51). `dump-agents`, `files` and `grep` without the third argument end in `IndexError` (:37, 53, 65). The turn number is wrong from turn 1000 (:22).
18. **minor** — `handover/scripts/compare_copies.py:18, 29–31` strips only `\n`, so CRLF or a BOM in the original reports the whole file DIFFERENT. An original that is not UTF-8 text, or a row without a TAB, ends in a traceback with exit 1, the same code as «differs». All of these fail safe.
19. **minor** — `handover/scripts/cache_inventory.py:21`: a folder that does not exist gives no rows and no message, so empty and absent look alike. Each file is read whole into memory (:27) and `MemoryError` is not caught (:29).
20. **minor** — `handover/scripts/pack_skill.py:47–48` overwrites an existing `<name>.skill`. If `<out-folder>` is inside the repository the archive becomes an untracked file the guard refuses (`handover/SKILL.md:115`), and the skill does not say to keep it outside. Refused suffixes (:16) omit `.tgz`, `.7z`, `.xz`, `.bz2`, `.whl`.

Totals: 0 blockers, 23 majors, 54 minors (A3.3 becomes a blocker for the note steps in a session that has no tool for Project notes, as the session of this check does).
