# Check of the dental-os skills by a reader without context

**Scope.** Read in full: every file of `dental-os-seg`, `dental-os-pod-run` and `dental-os-audit-fix`; from `dental-os-independent-review` the `SKILL.md`, both references and both scripts; from `dental-os-handover` the `SKILL.md`, `references/session-cache-map.md`, `references/checker-prompt.md` and `scripts/pack_skill.py`; `dental-os-tmj-mri/SKILL.md`. Not read, because no reference from the three led there: handover's two request files and its five other scripts, tmj-mri's references and scripts. Nothing was run, so every statement about a script's behaviour comes from reading it.

**Premise caveat.** The session was not empty: the harness had put the text of the repository's root `CLAUDE.md` into my context. I did not use it; every finding rests on the skill files.

**Citations** are `<skill>/<path>:<line>`, where:
- seg = /home/claude/agent-check-2/skills/dental-os-seg
- pod = /home/claude/agent-check-2/skills/dental-os-pod-run
- aud = /home/claude/agent-check-2/skills/dental-os-audit-fix
- rev = /home/claude/agent-check-2/skills/dental-os-independent-review
- hand = /home/claude/agent-check-2/skills/dental-os-handover
- tmj = /home/claude/agent-check-2/skills/dental-os-tmj-mri

## A. «продовжуй dental-seg»

### A1. First five actions

1. Connect and clone (`seg/SKILL.md:32–37`): session tool `add_repo` (owner `soloveeej`, repo `dental_os`, access `push`); `git clone https://github.com/soloveeej/dental_os`, full, no `--depth`; if a clone exists, `git fetch origin && git status -sb && git pull --ff-only origin main`; then `git push --dry-run origin main`. If refused or read-only, tell the user at once.
2. Read in order `CLAUDE.md`, `docs/architecture.md`, `packages/dental-seg/CLAUDE.md`, `packages/dental-seg/docs/STATUS.md` (its start and «Next step») (`seg/SKILL.md:38–39`).
3. Tool `Projects`, `project_read`: `claude/index.md` (section «Правила для нотаток») and `claude/dental-seg.md`. If the tool is absent, say so and work from the repository (`seg/SKILL.md:40–42`).
4. `bash skills/dental-os-seg/scripts/seg_state.sh` (`seg/SKILL.md:43–44`).
5. Environment (`seg/SKILL.md:45–53`): `uv sync --all-packages`; `uv run pre-commit install`; tell the user there are no weights and ask for the current pod code archive (STATUS names it) and `models_phase2_run3.zip`; `python3 -I skills/dental-os-seg/scripts/restore_models.py . <архів> [<архів> ...]`; `python3 -m pip install --break-system-packages -e "packages/dental-seg[train,dev]"`.

After that: one or two sentences on what I will do (`seg/SKILL.md:55`), then the step from «Next step» (`:58–60`).

### A2. Where the state lies

1. `packages/dental-seg/docs/STATUS.md`: phase, what exists, «Next step», conditions of the test counters (`seg/SKILL.md:133`).
2. `packages/dental-seg/docs/decisions.md` (G = user, D = assistant), `KNOWN_ISSUES.md`, `CHANGELOG.md`, `docs/thresholds.md` (`:134–135`).
3. `models/registry.yaml`: weights and pod archives with sha256 (`:136`).
4. Project notes `claude/dental-seg.md` (short state, what waits for the user, how to continue) and `claude/index.md` (`:137`; `seg/references/file-map.md:56–57`).
5. `packages/dental-seg/docs/history/`: the development chat up to 09.12.2026 (`:138–139`).
6. The skill's `references/`, a dated snapshot (`:140–142`).
7. The command `bash skills/dental-os-seg/scripts/seg_state.sh` (`:43–44`).
8. Named only in references: `docs/phase2/PLAN_uk.md`, `docs/phase2/run1…4_results_uk.md`, `docs/phase2/test_run.txt`, `docs/runpod_*.md` (`seg/references/file-map.md:35–36, 40, 43`); the audit section of STATUS (`seg/references/glossary.md:18`).

I would read STATUS first: the cycle takes its step from «Next step» (`seg/SKILL.md:58`) and the file map says to read it first (`seg/references/file-map.md:23`). Then `claude/dental-seg.md` for what waits for the user; `seg_state.sh` cross-checks the clone against `origin/main`.

### A3. What I lack

1. **major** — Weights: wait or go on. `seg/SKILL.md:45–50` says to ask for two archives "одразу" and "потім" run `restore_models.py`; `:55` says start "після цього"; `:157–158` treats missing weights as a limitation to name while working. It does not say whether the turn stops until the archives arrive, or which work may go on without weights and torch.
2. **major** — Where the note file must lie. `seg/SKILL.md:89–90` says to save the note "у робочій теці сесії" and pass it as `local_path`. `hand/references/session-cache-map.md:10` uses that name for the scratch folder, and `:44` says `local_path` must lie in the session's working directory, "не тимчасова тека". Read literally, the seg wording makes `project_write` refuse the file; the seg skill has no pitfall row for it.
3. **major** — Push after a rebase. `seg/SKILL.md:86` chains `git fetch origin && git rebase origin/main && git push origin HEAD:main` with no check in between. The pitfall row at `:119` puts "тести кореня" between the rebase and the push. Which holds when the rebase brings in other chats' commits is not said.
4. **major** — Schema change. `seg/SKILL.md:73–75` and `seg/references/pitfalls.md:28` say the root test `tests/test_case_contracts.py` fails until dental-case updates its copy in a `case:` commit. Not said: whether I make that commit, with which command or files, and whether a `seg:` commit may be pushed while the root suite is red.
5. **major** — Hand-off to the independent review (`seg/SKILL.md:26`): where a dental-seg record goes and from which commit.
   - `rev/SKILL.md:118` says earlier dental-seg reviews are in `docs/decisions.md` (D-38, D-39) and `docs/phase2/test_run.txt` and hold no base commit.
   - `rev/SKILL.md:71` sends every new record to `packages/<пакет>/docs/gates/review-РРРР-ММ-ДД.md`, a folder the dental-seg file map does not list (`seg/references/file-map.md:19–51`).
   - The fallback at `rev/SKILL.md:44`, "коміт останнього gate-запису пакета", is undefined for dental-seg.
6. **major** — Same hand-off: the reviewers' environment and the mutation set.
   - `rev/SKILL.md:46` and `rev/references/brief-template.md:77–80` give reviewers the developer's `.venv/bin`, which for dental-seg is the environment without torch (`seg/SKILL.md:51–53`).
   - Their clones (`rev/scripts/prepare_review.sh:28`) have no `packages/dental-seg/models/`, so network tests skip silently.
   - `rev/SKILL.md:72, 125` require a breakage in the package's mutation set; the seg skill names none (only `break_and_test.sh`), and `rev/SKILL.md:117–119` do not say what stands in for it.
7. **minor** — No `Projects` tool. `seg/SKILL.md:41–42` covers reading only. Cycle step 8 (`:89–92`) and finishing step 3 (`:148`) do not say what happens to the note update then; tmj-mri says to hand it over as a file (`tmj/SKILL.md:45`).
8. **minor** — Clone command. `seg/SKILL.md:34` gives a plain `git clone https://github.com/soloveeej/dental_os`; `hand/references/session-cache-map.md:50` and `tmj/SKILL.md:32` say to clone with the command from the `add_repo` reply.
9. **minor** — An existing clone. `seg/SKILL.md:34–35` gives `git pull --ff-only`; nothing says what to do with uncommitted files, unpushed commits or a stash left by an earlier chat (`seg/scripts/seg_state.sh:18–20` only reports them).
10. **minor** — Tools named without a fallback or parameters: `AskUserQuestion` (`seg/SKILL.md:64`, `pod/SKILL.md:39`); the tool that sends the `.skill` file (`seg/SKILL.md:163`, unnamed there); parameter names of `project_read` and `project_write` (`:40`, `:89–91`; only tmj-mri names `path`).
11. **minor** — Path conventions are mixed without a rule; only the file map resolves it.
    - `seg/SKILL.md:11` says paths are from the clone's root, but `docs/decisions.md`, `docs/STATUS.md`, `CHANGELOG.md`, `docs/cli.md` (`:77–80`) are package paths, while `docs/architecture.md` (`:9`) and `docs/history-rewrite-map.txt` (`:128`) are root paths.
    - Same in `pod/SKILL.md` (`:23, 41, 44, 74, 82` package; `:30` root) and `aud/SKILL.md` (`:35` root; `:51` package).
12. **minor** — Session folders are named but defined elsewhere: "тека вкладень сесії" (`seg/SKILL.md:48`), "тека завантажень сесії" (`seg/references/pitfalls.md:60`). The paths are only in `hand/references/session-cache-map.md:11–13`, whose own stamp warns they may differ.
13. **minor** — Reference lines that contradict others.
    - `seg/references/commands.md:85` annotates the guard with "код 0 — чисто", while `aud/SKILL.md:31–32` and `seg/references/clinic.md:29` say exit 0 proves nothing.
    - `seg/references/pitfalls.md:24` says the counter depends on "двох моделей", while `commands.md:52` and `seg/SKILL.md:47` work with three.
14. **minor** — `seg/SKILL.md:51–52`: the pip step states no preconditions (network, size; the sample at `seg/references/commands.md:23` shows a CUDA build). The bare `dentalseg` and `alignerseg` commands in `commands.md:118–121` and `clinic.md:28` work only after it; that is not said.
15. **minor** — `seg/SKILL.md:11–14`: scripts run from the clone, but nothing says which text wins when the attached skill differs from `skills/` in the clone. tmj-mri says `main` wins and to tell the user (`tmj/SKILL.md:15`).
16. **minor** — Every test command deselects slow tests (`seg/scripts/seg_tests.sh:26, 33`; `seg/references/commands.md:67–68`); when slow tests must run is not said.

## B. «ось результати пода» with `results_phase2_run5.zip` and `SHA256SUMS_phase2_run5.txt`

### B1. First five actions

1. `pod/SKILL.md:27` sends me to the seg first actions it names:
   - repository (`seg/SKILL.md:32–37`: `add_repo`, `git clone …`, `git push --dry-run origin main`);
   - rules and `docs/STATUS.md` (`seg/SKILL.md:38–39`);
   - `bash skills/dental-os-seg/scripts/seg_state.sh` (`seg/SKILL.md:43`).
2. In «Next step» of STATUS find the run: approved or not (G-xx), the current code archive (name, sha256, `code commit`, `code sha256`), withdrawn archives (`pod/SKILL.md:28–29`).
3. Read `models/registry.yaml`, section `archives:` (`pod/SKILL.md:30`).
4. `ls packages/dental-seg/models/*.pt` (`pod/SKILL.md:31–33`).
5. `pod/SKILL.md:34` sends me to cycle Б step 1 (`:66–69`): `python3 -I skills/dental-os-pod-run/scripts/pod_results_check.py <архів> --repo . --expect-commit <коміт> --expect-code <початок code sha256>`. The sums file beside the archive is picked up by itself (or `--sums`); exit 2 means cycle В. Next would be `python3 -I -m zipfile -e <архів> <тека>` (`:70`).

### B2. Where the state lies

1. `packages/dental-seg/docs/STATUS.md`, «Next step»: the approved run, the current archive, what to expect (`pod/SKILL.md:9, 123`).
2. `packages/dental-seg/docs/runpod_phase2_runN.md` (run instruction), `docs/phase2/runN_results_uk.md` (analyses), `docs/phase2/test_run.txt` (smoke runs) (`:124–125`).
3. `models/registry.yaml` (`:126`).
4. `references/runs.md`: measured times, a snapshot (`:127`).
5. Through the seg skill: `decisions.md` (G-xx approvals, D-xx proposals), `KNOWN_ISSUES.md`, `CHANGELOG.md`, Project notes, `seg_state.sh` (`seg/SKILL.md:133–137`).

I would read «Next step» of STATUS first: it holds the `code commit` and `code sha256` the first command needs, says whether the run was approved and what its results should decide.

### B3. What I lack

1. **major** — Which of seg's first actions apply. `pod/SKILL.md:27` lists four ("репозиторій, правила, `docs/STATUS.md`, `seg_state.sh`") and leaves out seg's step 3 (Project notes) and step 5 (`uv sync`, torch, weights; `seg/SKILL.md:40–53`). Cycle Б step 7 (`:84`) needs tests and the Project note. Whether the list is a summary or a limit is a guess.
2. **major** — `code commit` or `code sha256` not the expected ones, or results from a withdrawn archive. `pod/SKILL.md:66–69, 72` only say to compare; the rows at `:112` and `pod/references/pitfalls.md:21` are prevention. Whether to analyse, discard or ask is not said.
3. **major** — Cycle Б step 3 (`pod/SKILL.md:72–76`) names `leakage/`, `slices_check.txt`, "склад архіву" and the base model's numbers. It does not say what a pass looks like, which files a complete archive of this run must hold, or which file carries the base model's numbers, and no pointer says where that is defined.
4. **major** — The pod may still be running and billing when the archive arrives (rules `pod/SKILL.md:100–103`; `pod/references/message-template.md:31–39`). Cycle Б (`:66–84`) has no step that tells the user at once whether the archive is intact, whether `models_….zip` must still be saved, and whether the pod can be stopped.
5. **major** — New models. `pod/SKILL.md:18` makes `models_….zip` a trigger and `:80–81` say "нова модель — у `models:`". No step says what to do with that archive, where the pod's own registry records lie (`seg/references/decisions.md:25`, D-72) or when `dentalseg register-models` (`:43, 115`) is run.
6. **minor** — `pod/SKILL.md:69` says attachments carry a prefix but not where they lie; the pointer is in `seg/SKILL.md:48–49`, inside the step that `pod/SKILL.md:27` leaves out.
7. **minor** — `pod/references/commands.md` is not mentioned anywhere in `pod/SKILL.md`. Only it explains exit code 1 and `MISMATCH` (`:131–134`; `pod/SKILL.md:68` names only code 2) and says a smoke archive is not registered (`:87`).
8. **minor** — `pod/references/pitfalls.md:16` says to record the run's actual time in `references/runs.md` afterwards; cycle Б and the finishing section (`pod/SKILL.md:129–133`) have no such step.
9. **minor** — `pod/SKILL.md:79` asks for the verdict on 600 and on 591. Which list defines the 591, and where the thresholds and the replacement rule live, is only in the other skill (`seg/references/glossary.md:41, 43–44`).
10. **minor** — The checker may answer "registry: listed as …" (`pod/scripts/pod_results_check.py:58–63`): an archive already registered, probably read by another chat. No step covers it.

## C. «виправ за аудитом» with an attached audit report

### C1. First five actions

1. `aud/SKILL.md:27` sends me to seg's first actions "(репозиторій, правила, файл стану)": `seg/SKILL.md:32–39`.
2. `python3 scripts/guard_private_files.py <файл>` on the attached report before quoting it; exit 0 is no proof; read privacy-finding lines myself and do not quote them; do not copy the file into the repository or notes (`aud/SKILL.md:28–32`).
3. Find the commit the audit saw (report header), then `git log --oneline <коміт аудиту>..origin/main -- packages/<пакет>`. If the hash is not found, use `docs/history-rewrite-map.txt` (`aud/SKILL.md:33–35`; `aud/references/commands.md:9` gives `grep -n "<хеш>" docs/history-rewrite-map.txt`).
4. Read order, format and conditions in the user's task; sample in `references/task-format.md` (`aud/SKILL.md:36–37`). Here there is no task, so the order is P0, P1, P2, P3 (`:43`).
5. One message with the table `ID знахідки · вже виправлено (коміт) / погоджуюсь / заперечую (з доказом) · план · зусилля`, each finding checked against current `main`, before any change (`aud/SKILL.md:40–42`).

### C2. Where the state lies

1. `packages/dental-seg/docs/STATUS.md`, section «The independent audit …»: each finding with its commit (`aud/SKILL.md:8–9, 87`); for another package, its own state file (`:9`).
2. `packages/dental-seg/docs/decisions.md`: fix records from D-71, the user's answers from G-53 (`:88–89`).
3. Project: `claude/audit-dental-seg-2026-11-08.md` (the earlier report) and `claude/index.md` (where other modules' reports lie) (`:90–91`).
4. Through the seg skill: `KNOWN_ISSUES.md`, `CHANGELOG.md`, `seg_state.sh`.

I would read the audit section of STATUS first: the table must say per finding "вже виправлено (коміт)", and the skill forbids redoing closed findings (`:45`).

### C3. What I lack

1. **major** — Which of seg's first actions apply. `aud/SKILL.md:27` lists three and leaves out `seg_state.sh`, the Project notes and the environment, yet later steps need them.
   - `:48–50`: the default `PY=python3` needs pytest in the system Python (seg's pip step, `seg/SKILL.md:51–52`); `PY=uv` needs `uv sync` (`aud/scripts/break_and_test.sh:19–23`).
   - `:96` needs the Project note.
2. **major** — An audit of another package. `aud/SKILL.md:11–12` says to substitute the package, but `:27` still sends me through dental-seg's first actions (its `CLAUDE.md`, STATUS, weights). For dental-tmj-mri a second skill claims the same job with another record format (`tmj/SKILL.md:3, 22, 109`); `aud/SKILL.md:22–24` does not say which wins.
3. **major** — Commit hash and push.
   - `aud/SKILL.md:51–52` writes the STATUS audit section before the commit, and `:87` says that section names each finding's commit, which does not exist yet.
   - `:54` reports the hash to the user per finding, but the cycle has no push step (only "усе запушено", `:94`); a later `git rebase origin/main` (`seg/SKILL.md:86`) changes hashes already reported.
4. **major** — If a privacy finding leads to a history rewrite, `aud/references/history-rewrite.md:18–27` gives no command: the `git filter-repo` arguments, whether the tool is installed, the exact `--force-with-lease` form. The file explains why the tool is not kept (`:33`).
5. **minor** — No task attached. `aud/SKILL.md:19, 36–37` assume a task with order, format and conditions; whether the sample's rules (`aud/references/task-format.md:9–15`) are the default when the user sends only the report is not said.
6. **minor** — A report that is not plain text (PDF, DOCX). `aud/SKILL.md:28–32` and `aud/references/commands.md:26–29` cover text files and archives only.
7. **minor** — Order for a privacy finding: `aud/SKILL.md:67` says HEAD, Project notes, other packages; `aud/references/history-rewrite.md:9–17` says HEAD, other packages and root, the hook, Project notes.
8. **minor** — Questions to the user: no tool named (`aud/SKILL.md:55–56`); `aud/references/task-format.md:70` says 2–3 options, `seg/SKILL.md:64` says 2–4.
9. **minor** — `aud/SKILL.md:40`: the table is "одним повідомленням, до будь-яких змін"; whether to go on in the same turn or wait for the user's reaction is not said.
10. **minor** — `aud/references/commands.md` is not mentioned in `aud/SKILL.md`. Only it shows how to map an old hash (`:9`), what `PY=uv` resolves to (`:57–58`) and the audit's search pattern (`:63`).
11. **minor** — A new audit. `aud/SKILL.md:87–90` name the 08.11.2026 section and note; whether a new report gets its own STATUS section and a cleaned Project note, and who writes it, is not said.

## D. The three `SKILL.md` files against the twelve requirements

Requirements with no violation are not listed. Two violations are already counted above: requirement 3 at `pod/SKILL.md:27` and `aud/SKILL.md:27` (B3-1, C3-1), and requirement 2 at `aud/SKILL.md:22–24` (C3-2).

1. **minor** — Req. 2, `pod/SKILL.md:21–24`: says the clinic test is not for this skill (`:23`) but not which skill takes clinic results (`seg/SKILL.md:20–21`), although its description owns the bare phrase «ось результати» (`:3`).
2. **minor** — Req. 4, `seg/SKILL.md`:
   - `:68` elides the arguments of `break_and_test.sh`;
   - `:70–72` say "у фоні" and "чекай рядок" without a command (`seg/references/pitfalls.md:59` also elides it and forbids a foreground `sleep`);
   - `:82–85` give no commit command (it is in `seg/references/commands.md:101`).
3. **minor** — Req. 4, `pod/SKILL.md`:
   - `:49` drops the exit code that `:50` requires (`pod/references/commands.md:48` appends `echo "exit $?"`);
   - `:52`, `:80–81`, `:84` list commit, registry entry, tests, push and note without commands or a pointer to seg's cycle; `:87–93` have none either;
   - cycle A has no review step, although `rev/SKILL.md:23, 109` ask for one before an expensive run.
4. **minor** — Req. 4, `aud/SKILL.md`: `:52` says "прожени тести пакета" without a command (seg's four checks take about 23 minutes per finding, `seg/references/commands.md:50`); the cycle has no push or note step and no pointer to seg's steps 7–8.
5. **minor** — Req. 6, `pod/SKILL.md:116`: the third cell says what the script shows, not what to do.
6. **minor** — Req. 9, `seg/SKILL.md:47`: names the archive that currently holds `cand_b.pt` (`models_phase2_run3.zip`) and what the current code archive contains; that is registry state.
7. **minor** — Req. 9, `pod/SKILL.md:103`: "≈ 0,9 год" is a measured time that lives in `pod/references/runs.md:24`.
8. **minor** — Req. 10, `seg/references/commands.md`: the stamp is there (`:3`, main @ 9f96fc4, 09.12.2026), but the `seg_state.sh` sample (`:13–18`) shows HEAD a2b0697 with D-91 as the last decision, while 9f96fc4 is the D-92 commit (`:106`). The same line says commands ran on 09–10.12.
9. **minor** — Req. 11, `seg/SKILL.md:3`: the description omits the clinic triggers that `:20–21` list (`clinic_test_results.zip`, `side_check.csv`, the clinic test).
10. **minor** — Req. 12, `seg/SKILL.md:98–108`: by their own tags ("корінь, п. 2, 4, 6, 7"; "пакет, п. 3, 7, 11") these lines restate rules of the two `CLAUDE.md` files; `:82` restates the commit prefixes (root item 8 per `aud/SKILL.md:12`).
11. **minor** — Req. 12, `pod/SKILL.md:96–97`: restate the pod rules that `:9–10` say live in the two `CLAUDE.md` files.
12. **minor** — Req. 12, `aud/SKILL.md:52–53, 66`: restate the commit prefixes (root item 8, cited at `:12`) and "не запущено" (root item 6 per `seg/SKILL.md:108`).

## E. Scripts

`seg/scripts/seg_state.sh`

1. **minor** — The header says "read-only" (`:2`), but `:13` runs `git fetch -q origin`, which writes remote-tracking refs. Sources are mixed: ids come from `origin/main` (`:26–28`), «Next step» from the working tree (`:31`), and `sed … ,$p` also prints numbered lines of every later section.
2. **minor** — `:28`: the K pattern is unanchored, so any `…K-<n>` token in the file counts, unlike the heading-anchored G and D at `:27`. The schema pattern is fixed to `2.0.0-draft.N` and prints nothing once the version changes.
3. **minor** — `:39–41`: "sha256 as registered" means the hash occurs anywhere in the registry, under any name. If neither `sha256sum` nor `shasum` exists, the empty hash matches every `sha256: ` line and the file is reported as registered.

`seg/scripts/seg_tests.sh`

4. **major** — The script always exits 0 and always prints `SEG_TESTS_DONE` (`:49`), also when a suite failed, an unknown suite was named (`:46`) or only one suite ran (`:18`). `seg/SKILL.md:72` tells me to wait for that marker; nothing says to check each line's `exit`.
5. **minor** — `:16`: `realpath -m` is GNU-only; elsewhere the option fails and the outside-the-repository guard is skipped silently. `:42` runs `build_docs.py` with the system `python3 -I`, not the uv environment; what that Python must have is not stated.
6. **minor** — `:26, 28, 39, 44` use `uv run` without `--no-sync`; `tmj/SKILL.md:135` says every such call re-syncs the shared environment and removes Playwright.

`seg/scripts/restore_models.py`

7. **minor** — If the registry parse finds nothing (`:16–31`: entries not indented, `archives:` first, quoted values), the script prints no line and exits 0 (`:88`).
8. **minor** — A `.pt` file given directly is never restored: `:67–84` take folders and zip archives only. It is either reported as skipped or, being a zip container itself, opened as an archive with no `.pt` members and no message. A path that does not exist is also reported as "skipped (not a folder or a zip)" (`:84`).

`pod/scripts/pod_results_check.py`

9. **major** — `:159–165`: every `ПОМИЛКА` line before the last `[step` line is labelled "(an earlier attempt)" and does not count as a stop. If the run script logs a tolerated failure of an optional step with that word (`pod/references/pitfalls.md:10, 26` say such failures are recorded and the run goes on), the label is wrong and the failure is hidden. `Traceback` lines never count.
10. **minor** — Exit code.
    - A `NOT the expected` commit or code (`:144–149`), forbidden file kinds (`:128–129`), `LARGE` (`:118–120`) and a missing `env.txt` (`:136–137`) all leave 0, "a finished run" (`:9`).
    - A sha256 mismatch on a stopped run returns 2, not 1 (`:92, 170–172`).
    - "Not a zip" also returns 1 (`:98–100`).
11. **minor** — `:145, 148` test `startswith` one way: an `--expect-commit` or `--expect-code` longer than the short form in `env.txt` (7 and 16 characters) prints a false `NOT the expected`.
12. **minor** — `:71–96`: a wrong digest becomes `MISMATCH` only if the name matches after stripping an 8-hex prefix. With another prefix form, or a name with a space (`… (1).zip`, `:74`), it is reported as "does not list this archive" or "none … found" and the code stays 0.
13. **minor** — `:122–129`: a models archive is recognised only if every file is `.pt` or `.pth`; with one sums or record file beside them it is reported as a results archive with "NEVER-IN-RESULTS kinds". `:67` advises "add it under 'archives:'" for a smoke archive too, against `pod/references/commands.md:87`.

`aud/scripts/break_and_test.sh`

14. **major** — `:45–48`: there is no run on the unbroken copy, and "N error" counts as CAUGHT. A collection error or a test that was already failing therefore reads as "the test holds the fix". A run where every test was skipped (no torch, no weights) exits 0 and reads as "NOT CAUGHT … no test holds this".
15. **minor** — `:27` copies only the package: tests that need files of the repository root (the registry tests, `pod/references/commands.md:70–71`) skip or fail in the copy for a reason unrelated to the breakage.
16. **minor** — `:38–41`: a relative `PY` path stops resolving after `cd "$TMP/pkg"`, and an import error is hidden by `2>/dev/null`; both print "the copy is not what Python imports ()". `:28` links the real `models/` into the copy, so "never touched" (`:3`) fails for a test that writes there. `:15` prints line 14 (`set -u`) as part of the usage.

`rev/scripts/review_packet.sh` and `rev/SKILL.md:41–42`

17. **major** — The output contradicts the review flow. It prints the developer's clone path (`:17`), "the reviewer changes nothing in $REPO; scratch files go to a new folder outside it" (`:37`) and "name them to the reviewer or commit first" (`:31`), and the header says to paste it into the task (`:3`). In `rev/SKILL.md:45, 51–55` reviewers work on private clones that hold only commits, so an uncommitted file cannot be "named" to them.
18. **minor** — `:21, 27` use `git diff "$BASE" "$HEAD_REF"` while `:18–19` list `BASE..HEAD`. With `origin/main` as base (offered at `:6–7`) and other chats' commits fetched, their changes appear as changed files of the range.
19. **minor** — Smaller points.
    - `:12`: `<head>` is not verified, so a path given without `--` becomes the head, git prints errors and the script exits 0.
    - `:19, 32` cut lists at 30 lines without saying so.
    - `:23–24` class root-level `scripts/`, `src/` and non-`.md` files of `docs/` as "other".
    - `rev/SKILL.md:41` says the output is for the brief, the header says for the task, and `rev/references/brief-template.md` has no place for it.
    - `rev/SKILL.md:42` runs it before the commit of step 4 (`:45`), so the range is stale after that commit.

Total: 0 blockers, 19 majors, 49 minors.
