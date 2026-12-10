Scope: read only files under /home/claude/agent-check-3/skills/ (all of the three skills under review, review_packet.sh, and the other four where references led). Nothing was run. Paths below are relative to that folder; "seg" = dental-os-seg, "pod" = dental-os-pod-run, "fix" = dental-os-audit-fix, "rev" = dental-os-independent-review.

## A. «продовжуй dental-seg»

A1. First five actions
1. Connect and clone: tool `add_repo` (owner `soloveeej`, repo `dental_os`, access `push`), full clone with the command from its answer (fallback `git clone https://github.com/soloveeej/dental_os`); if a clone exists `git fetch origin && git status -sb && git pull --ff-only origin main`; then `git push --dry-run origin main`. — seg/SKILL.md:39-46
2. Read in order `CLAUDE.md`, `docs/architecture.md`, `packages/dental-seg/CLAUDE.md`, `packages/dental-seg/docs/STATUS.md` (start and «Next step»). — seg/SKILL.md:47-48
3. Tool `Projects`: `project_read` `path: claude/index.md` («Правила для нотаток»), then `path: claude/dental-seg.md`; no tool → tell the user, work from repo files. — seg/SKILL.md:49-51
4. `bash skills/dental-os-seg/scripts/seg_state.sh`. — seg/SKILL.md:52-53
5. `uv sync --all-packages`; `uv run pre-commit install`; `python3 -m pip install --break-system-packages -e "packages/dental-seg[train,dev]"`. — seg/SKILL.md:54-58
(Then: tell the user there are no weights, ask for the code archive and model-B archive, `python3 -I skills/dental-os-seg/scripts/restore_models.py . <архів> [...]` — :59-64; say in one or two sentences what I will do — :66; take the step from «Next step» — :69.)

A2. State places named: `packages/dental-seg/docs/STATUS.md` (seg/SKILL.md:150); `docs/decisions.md`, `KNOWN_ISSUES.md`, `CHANGELOG.md`, `docs/thresholds.md` (:151-152); `models/registry.yaml` (:153); Project notes `claude/dental-seg.md`, `claude/index.md` (:154); `packages/dental-seg/docs/history/` (:155-156); skill `references/` as dated snapshots (:157-160); output of `seg_state.sh` (:52-53). Read first: STATUS.md start + «Next step» (seg/SKILL.md:47-48, :69; references/file-map.md:23 «читати першим»), because it alone names the next step; then `claude/dental-seg.md` for what waits for the user.

A3. What I lack
1. **major** — seg/SKILL.md:69-71 with references/decisions.md:81-82: nothing says which «Next step» item to take when several are open and none waits for the user, nor whether a bare «продовжуй» in a new chat may open a new stage (the sample state in references/commands.md:21-22 shows item 0 and item 1 side by side). I would guess the lowest-numbered free item.
2. **major** — contradiction on a schema change: seg/SKILL.md:88-92 says the dental-case copy is updated "тим самим комітом (корінь, п. 8)" and "з червоними тестами кореня не пуш"; seg/references/pitfalls.md:28 says the red root test "це очікувано; копію оновлює коміт `case:`; сказати про це у звіті". Same commit or a separate `case:` commit, push or not — I would have to guess.
3. **major** — seg/references/commands.md:110 gives `git fetch origin && git rebase origin/main && git push origin HEAD:main` as one line, while seg/SKILL.md:103-106 requires re-running the checks between the rebase and the push when foreign commits arrived. Copying the documented line pushes unchecked.
4. minor — seg/SKILL.md:18-20: "підключений скіл відрізняється" — no command to compare and no location of the attached skill's folder (tmj-mri/SKILL.md:15 gives `diff -r`).
5. minor — seg/SKILL.md:60-61: the attachments folder is named only in handover/references/session-cache-map.md:12-13, whose stamp (line 3) says paths may differ in another environment.
6. minor — seg/SKILL.md:49-51 equates "no `Projects` tool" with "chat opened outside the Project"; a session can be attached without the tool, and the read-only mirror `/mnt/project/claude_<назва>.md` (session-cache-map.md:17) is not offered as a fallback.
7. minor — seg/SKILL.md:81-83: the wait loop contains `sleep 20`, but pitfalls.md:59 says foreground `sleep` is forbidden and a command is cut at 10 min, while the run takes ≈ 22 min (commands.md:54); the tool that runs the loop is not named.
8. minor — seg/SKILL.md:107-108: "робоча директорія сесії" for `project_write` `local_path` is not given as a path (only session-cache-map.md:47, dated).
9. minor — seg/SKILL.md:39-44: target directory of the clone not stated; `git pull --ff-only` fails on a diverged clone and no next step is given.
10. minor — seg/SKILL.md:54: no instruction when `uv` is absent (seg_state.sh only prints `uv: missing`).
11. minor — seg/references/commands.md:109 `git add packages/dental-seg` (whole package) vs seg/SKILL.md:99 `git add <файли>`.
12. minor — seg/references/commands.md:176 sample says pod-run `SKILL.md 133 lines`; the file has 156.

## B. «ось результати пода» + results_phase2_run5.zip, SHA256SUMS_phase2_run5.txt

A1. First five actions
1. All first actions of seg (pod/SKILL.md:28-29): `add_repo` + clone + `git push --dry-run origin main` (seg/SKILL.md:39-46).
2. Read `CLAUDE.md`, `docs/architecture.md`, `packages/dental-seg/CLAUDE.md`, STATUS (seg/SKILL.md:47-48); in «Next step» find the run: approved (G-xx), current code archive name, sha256, `code commit`, `code sha256`, withdrawn archives (pod/SKILL.md:30-31).
3. `project_read` `claude/index.md`, `claude/dental-seg.md` (seg/SKILL.md:49-51); `bash skills/dental-os-seg/scripts/seg_state.sh` (:52-53); environment and weights (:54-64).
4. `models/registry.yaml`, section `archives:` (pod/SKILL.md:32); `ls packages/dental-seg/models/*.pt` (:33).
5. Cycle Б step 1 (pod/SKILL.md:36, :70): `python3 -I skills/dental-os-pod-run/scripts/pod_results_check.py <архів> --repo . --expect-commit <коміт> --expect-code <початок code sha256>`; then at once one message to the user: archive intact, run finished or not, what else to download, whether the pod may be stopped (:76-78).

A2. State places: STATUS «Next step» — approved run, current archive (pod/SKILL.md:144); `packages/dental-seg/docs/runpod_phase2_runN.md`, `docs/phase2/runN_results_uk.md`, `docs/phase2/test_run.txt` (:145-146); `models/registry.yaml` (:147); `references/runs.md`, `commands.md`, `pitfalls.md` (:148-149); plus all seg places (A2 above). Read first: STATUS «Next step», because `--expect-commit`/`--expect-code` and "withdrawn or not" come only from it.

A3. What I lack
1. **major** — order: pod/SKILL.md:28-29 demands ALL seg first actions including environment and weights (uv sync, a torch install, asking for archives) before anything else; :36 says "одразу цикл Б, крок 1"; :76-78 says answer the user at once because the pod costs money. The check needs only the clone and STATUS. Which comes first is a guess, and the wrong guess costs pod time.
2. **major** — pod/SKILL.md:85-92 (step 5): `privacy_scan.md` "без помилок", `leakage/` "витоку немає", `slices_check.txt` "зрізи ті самі", `bench_<базовий варіант>.txt` equal to the previous analysis "K-27 допускає крихітні розбіжності": no sample of any of these files, no statement of which variant is the base one, no numeric tolerance, no command. references/commands.md has nothing for step 5.
3. **major** — pod/SKILL.md:93-96 (step 6, the analysis itself): no command and no method — how the verdict on 600 and 591, the T-20 limits and the replacement rule are computed; references/file-map.md (seg):41 calls the earlier analysis scripts "одноразові… не підтримуються". I would have to reconstruct it from the previous `runN_results_uk.md`.
4. minor — pod/SKILL.md:70-73 does not say where the attached archive lies (only via seg/SKILL.md:60-61 → handover map).
5. minor — the trial run's archive carries the same name `results_phase2_run5.zip` (pod/references/commands.md:65, :74-76) and "is never registered" (:87); nothing says how to tell a trial archive from the real one.
6. minor — pod/SKILL.md:97-101: no sample of an `archives:` / `models:` entry; registry goes in a `root:` commit (:97), the rest in `seg:` (:104) — order and whether both precede one push not stated.
7. minor — pod/SKILL.md:107-114 (cycle В) and :50-52 (trial run in background, ≈ 14-15 min per runs.md:32) give no command for reading `run.log` out of the zip and no wait loop for the `exit N` line.

## C. «виправ за аудитом» + audit report of dental-seg

A1. First five actions
1. All first actions of seg (fix/SKILL.md:30-31): `add_repo`, clone, `git push --dry-run origin main` (seg/SKILL.md:39-46); read the four rule/state files (:47-48).
2. `project_read` notes (seg/SKILL.md:49-51); `bash skills/dental-os-seg/scripts/seg_state.sh` (:52-53); environment (:54-58).
3. `bash skills/dental-os-audit-fix/scripts/audit_left.sh packages/dental-seg` (fix/SKILL.md:31-32).
4. `python3 scripts/guard_private_files.py <файл>` on the attached report before quoting it; read the privacy lines myself and do not quote them (fix/SKILL.md:33-38).
5. Commit the audit saw (report header) and `git log --oneline <коміт аудиту>..origin/main -- packages/dental-seg`; hash not found → `docs/history-rewrite-map.txt` (fix/SKILL.md:39-41). No task attached → root `CLAUDE.md` rules, order P0 → P3, format from `references/task-format.md` (:42-44); then the status table in one message before any change (:47-50).

A2. State places: STATUS section «The independent audit …» (fix/SKILL.md:8-9, :127); `docs/decisions.md` from D-71 and G-53 (:128-129); Project `claude/audit-dental-seg-2026-11-08.md` and `claude/index.md` (:130-131); `references/commands.md` (:134-135); output of `audit_left.sh` (:31-32); plus seg places. Read first: the STATUS audit section, because every finding must be checked against what is already closed, with commit.

A3. What I lack
1. **major** — nothing tells me how to treat a report that is not the 08.11.2026 one: fix/SKILL.md:131 says only "Новий аудит — новий розділ у STATUS". Finding ids (P0-01, P1-07 …) repeat between audits, yet the commit title `seg: audit P1-07 - …` (:62) carries no audit date (the ceph form does), and decisions/STATUS already hold P-ids of the first audit (references/commands.md(seg):21). How to keep the two apart is a guess.
2. **major** — cadence: fix/SKILL.md:61-63 says between findings run only the affected tests and "повний прогін — перед пушем", while :64-65 requires a message "після пушу" with the hash from `origin/main` after every finding, and task-format.md:17-18 "Після кожної знахідки: коміт…". Push (and a ≈ 22-minute full run) per finding, or one push per batch — not decided.
3. minor — fix/SKILL.md:38: "витягни текст" from PDF/DOCX — no tool or command.
4. minor — fix/SKILL.md:33-37 vs :130-131: whether and how a new report (cleaned) is stored as a Project note is not said.
5. minor — fix/SKILL.md:30-31 says "всі перші дії" but names five of seg's six (weights omitted); pod/SKILL.md:28-29 names six.
6. minor — fix/SKILL.md:31-32 promises `audit_left.sh` shows "що з нього лишилося"; for dental-seg it prints only heading lines of STATUS (trg-commands.md:43-46, audit_left.sh:15-22).
7. minor — fix/SKILL.md:39: no step if the report header names no commit.
8. minor — seg/SKILL.md:129 "`--force` не вживай" vs fix/references/history-rewrite.md:41 (`git filter-repo … --force`) and :44 (`--force-with-lease`); consistent only after reading :54.

## D. Requirements check
1. **major** (rev lines under review) — rev/SKILL.md:37 sends a dental-seg review only to seg's first actions, and the pointer to `skills/dental-os-seg/references/review.md` sits only in the state table (:151). Steps 4, 6 and 9 of the same file (:40, :76, :84) then use `packages/<пакет>/docs/gates/review-*.md` and `docs/evidence/review-…/`, which seg/references/review.md:7-13 says do not exist for dental-seg (record = D-xx + `docs/phase2/test_run.txt`, files in `docs/history/reviews/<дата>/`). There is no "У dental-seg" redirect such as line 38 gives for ceph; following rev/SKILL.md I would write to the wrong places.
2. minor — req. 4, fix/SKILL.md:47-55: "звір з поточним main" and "покажи коміт і тест" have no command.
3. minor — req. 9, seg/SKILL.md:145, :155-156: dated facts of the moment (13.11.2026, 09.12.2026, 25.11.2026).
4. minor — req. 9, pod/SKILL.md:59 (current model file names), :125 (cards), :137-139 (131 МБ, 2 ГБ, 10 годин).
5. minor — req. 9, fix/SKILL.md:112, :114, :128-131: identifiers and numbers of the moment (G-36/G-38, 226/227, D-71, G-53, 08.11.2026 note name).
6. minor — req. 12, seg/SKILL.md:46 (zip rule of the Project instruction) and :138 (synthetic-name rule, root п. 4) restated.
7. minor — req. 12, pod/SKILL.md:40-42 restates root п. 7 (approval, open datasets only) that :117-118 says lives in `CLAUDE.md`.
8. minor — req. 12, fix/SKILL.md:106 restates root п. 6 and :117 restates the 2090–2099 naming rule.
9. minor — req. 2/11: trigger words overlap between descriptions — seg «продовжуй», «що далі» (seg/SKILL.md:3) with ceph/SKILL.md:3; fix «аудит», «РЛ-1 — (а)» (fix/SKILL.md:3) with tmj-mri/SKILL.md:3 «виконай кроки аудиту», «Л-1 а».
10. minor — rev/SKILL.md:44: comment "після коміту (крок 4)" — the commit is step 5 (:48); :43 uses `<base>..HEAD` while the script diffs `<base>...<head>`, so "те саме" holds only when base is an ancestor.
11. minor — seg/references/review.md:14-17 wants reviewers on the system Python with torch, while rev/references/brief-template.md:77-82 hard-wires `PATH=<developer's clone>/.venv/bin` and `python`; the wording for a seg brief is not given.
No violations of req. 1 (177 / 156 / 141 lines), 3, 5, 6, 7, 8, 10.

## E. Scripts
seg/scripts/seg_tests.sh
1. **major** — exits before `summary.txt` exists (not a git clone :15, no argument :18, log folder inside the repository :19-20, unchecked `mkdir` :21) leave no `SEG_TESTS_DONE` line, so the wait loop of seg/SKILL.md:83 never ends; neither the header nor SKILL.md says to check the background job first.
2. **major** — the `docs` suite runs the generator `docs/phase0/tools/build_docs.py` in the working tree (:51); file-map.md:32-33 calls it a generator of `docs/requirements/` and the registers. Neither the header nor seg/SKILL.md:85 says whether it rewrites tracked files; if it does, a "check" changes the tree, line 60 reports "+ uncommitted changes" of its own making, and whether to commit them is a guess.
3. minor — a uv environment that has torch gives only a text WARNING (:34-36); it is not added to BAD, exit 0 and "every suite run here passed".
4. minor — :19-20: a relative log path is resolved after `cd "$REPO"` and with `abspath` (no symlink resolution) against git's real path; the inside-repository check can miss.
5. minor — `schema` has its own line and log but is not a suite name (:57 → "unknown suite", exit 1), though commands.md:67-68 lists `schema.log` and says a check is run by its name.
6. minor — :23 truncates the summary on every run; logs of suites not re-run stay beside the new summary.
seg/scripts/seg_state.sh
7. minor — :44 `grep -q "sha256: $sha"` accepts a sha registered for any entry: a wrong file under a model's name still prints "as registered".
8. minor — :43-50 print `models/<name>` for `packages/dental-seg/models/<name>`; root `models/` holds the registry.
9. minor — after line 11 the exit code is always 0; a missing `origin/main` gives empty fields and stderr noise (:15-16, :29 has no `2>/dev/null`).
seg/scripts/restore_models.py
10. minor — exit 1 whenever any registered non-pilot dental-seg `.pt` is absent (:27-31, :101): if the registry lists weights nobody has, or two entries share a file name, the code is 1 for ever; seg/SKILL.md:62-64 does not say 1 can be normal.
11. minor — :24-26: any indented `file:`/`sha256:` key inside an entry overwrites the entry's own; an id with a second `/` gives a target path in a folder that does not exist (:30, :66).
pod/scripts/pod_results_check.py
12. **major** — with `--expect-commit`/`--expect-code` given and no `<top>/env.txt` in the archive, the script prints "env.txt: none" (:143-144), compares nothing and returns 0 or 2; the docstring (:9-10) and pod/SKILL.md:74 read code ≠ 1 as "commit and code sha256 match". Step Б3 depends on this.
13. **major** — an archive that holds `.pt` files and no `<top>/env.txt` is taken for "a MODELS archive" and returns at :127-133, before the NEVER-IN-RESULTS check (:134-136) and before `stopped` is used (:188-190): a `…_FAILED.zip` or a results archive with weights packed by mistake exits 0. The code-archive returns (:112, :117) skip `stopped` the same way.
14. minor — exit 0 does not mean the run finished: only `_FAILED` in the name or the script's own stop line gives 2 (:104, :174-179); a killed run without that line exits 0, and no "ГОТОВО" line is required (none in the run-4 sample, commands.md:96-109). Step Б2 "чи запуск дійшов до кінця" has no stated criterion.
15. minor — a wrong archive path or `--sums` path ends in a traceback with exit 1, the same code as "does not match" (:44, :77).
16. minor — commands.md:77 shows the line "registry: NOT listed … once it is read"; the script prints it with "(never a trial run's)" (:69).
17. minor — `listed()` splits on blanks and compares bare names (:76-78, :84, :89): a sums line with `./name`, a path or a space in the name gives "does not list this archive - not compared" (exit 0) instead of MISMATCH for a damaged download; the prefix rule is only `^[0-9a-f]{8}-` (:73).
18. minor — no sums file found → one line and exit 0 (:99), also for runs from 2-5 on, where the file is expected.
19. minor — `text()` needs `<folder>/env.txt` (:138-140): files at the top of the zip are reported as "none".
fix/scripts/break_and_test.sh
20. minor — :19 `sed -n '2,18p'` prints the header and line 18 `set -u`.
21. minor — :33 links the real `models/` into the copy; a test that writes there changes the real folder, against the header (:3) and commands.md:58 "робоче дерево не змінюється".
22. minor — :36-37 compares `__file__` with `$TMP` textually; where the temp path is a symlink (macOS `/var` → `/private/var`) it stops with exit 2 "the copy is not what Python imports".
rev/scripts/review_packet.sh
23. minor — after the two `rev-parse` checks the exit code is always 0: `git diff <base>...<head>` failing (no merge base in a shallow clone — the case rev/SKILL.md:47 names) prints empty "changed files" and "size" lines (:26-32; the pipe into awk hides the status).
24. minor — awk takes `$NF` as the file name (:27): a path with a blank is cut; kinds print in arbitrary order (`for (k in n)`, :31).
25. minor — :11 `sed -n '2,10p'` prints `set -u` as well.
26. minor — the uncommitted check runs only when the head argument is literally `HEAD` (:33); the header (:2-3) promises it without that condition.
Headers, arguments and exit codes otherwise agree with the SKILL.md files and commands.md files (seg_state.sh, restore_models.py, break_and_test.sh usage and codes, pod_results_check.py options and codes 0/1/2).

Total: 0 blockers, 13 majors, 51 minors.
