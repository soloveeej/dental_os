Read: all four `SKILL.md`, every reference of ct-module and stage-gate, review's `recheck-templates.md`, `prompt-templates.md`, `glossary.md`, and the header comments of the scripts the commands call. Nothing was run. Session facts I rely on: the session I run in has no `Projects` tool and no `Agent`/`Task` tool, and its header reports `/home/claude/dental_os` as "not a git repository" (not checked on disk). Nothing here comes from memory.
Notation: `ct:37` = line 37 of `dental-os-ct-module/SKILL.md`; likewise `sg:` stage-gate, `rv:` independent-review, `ho:` handover. Other files are named with their skill.

## A. «продовжуй модуль КПКТ» (trigger: ct:3)

**A1. First five actions**
1. Repository, ct:37–46 — `ls -d /home/claude/dental_os` (absent: `add_repo` owner `soloveeej`, repo `dental_os`, access `push`, then the clone command from its reply); `git status --short`; `git log --oneline origin/main..HEAD`; both empty: `git switch -q main && git fetch -q origin main && git merge -q --ff-only origin/main`, then `git push --dry-run origin main`.
2. Rules, ct:47–48 — Read `CLAUDE.md` and `docs/architecture.md`; `project_read` of `claude/index.md`, «Правила для нотаток» (no tool: say so and try `/mnt/project/claude_<назва>.md`, ct:54–55).
3. State, ct:49–57 — `project_read` of `claude/ct-segmentation.md`; `bash skills/dental-os-ct-module/scripts/state.sh`; then «Стан» in `packages/dental-ct/README.md` and «Відкрите після етапу» in `packages/dental-ct/docs/reviews/*.md`.
4. Environment, ct:58–63 — `uv sync --all-packages`; `uv run --no-sync pre-commit install`; `uv run --no-sync dentalct check-config`.
5. One message, ct:66–68 — `git log --oneline <коміт з нотатки>..origin/main -- packages/dental-ct`, the questions that wait, what needs no decision. Then ct:69–73: start nothing new, give the open steps as questions with options and a recommendation, stop.

**A2. Where the state lies**
1. Output of `state.sh` (ct:180): clone position, version, last package commits, gate records with the line of «Відкрите після етапу», thresholds, plan sources, service branches, environment.
2. `packages/dental-ct/README.md`, «Стан» and «Ще за аудитом» (ct:53, 70, 181).
3. `packages/dental-ct/docs/reviews/*.md`, «Відкрите після етапу»; evidence in `packages/dental-ct/docs/reviews/evidence/` (ct:182; sg:136–137).
4. `packages/dental-ct/docs/ct-analysis/README.md` and the phase documents, OQ (ct:183).
5. Л-1…Л-8: Project note `claude/audit-dental-ct-2026-11-17-part3.md` §9; in the repository `packages/dental-ct/docs/history/handover-2026-12-04/07-vidkryti-pytannia.md` §7.1, next steps §7.5 (ct:71, 184).
6. `packages/dental-ct/docs/history/`: `README.md` «Відкрите», `chat-table.md`, `user-messages.md`, `user-answers/`, `review-prompts/`, `session-2026-12-09/` (ct:185; ct `decisions.md`:4–5, 58; sg:138; sg `commands.md`:5).
7. Project notes `claude/ct-segmentation.md`, `claude/ct-analysis.md`, the row in `claude/index.md` (ct:186).
8. Service branches: `git ls-remote --heads origin | grep -E 'wip/|audit'` (sg:47, 139).
9. First I would run `state.sh` and read README «Стан»: the skill puts the note first (ct:49), but I cannot reach it here, and ct:72 makes the README the arbiter where sources disagree.

**A3. What I lack**
1. **major** — ct:37–46. `ls -d` proves a folder, not a clone: this session's header says the folder is not a git repository, and the step has no branch for that (the «Немає» branch is for an absent folder; where to clone when the folder exists is not said). The `git switch … merge` block (41–42) is also printed before the check that forbids switching and merging in a dirty clone (44–46).
2. **major** — ct:44–46 → ho:10–12, 88. "Save it (handover)" names no procedure: handover takes a user's request text as its specification, and its step 2.1 says commit with the package prefix, fetch, rebase, push. Whether an earlier session's unfinished work goes to `main` or to a `wip/…` branch (sg:56) is a guess.
3. **major** — ct:69–73. For a bare «продовжуй» one sentence says every step there waits for the user's decision, so ask and stop; the next says «Крок, який README називає зробленим без рішень, — роби». «Зробленим» reads as "already done". Whether I may do any work, and which, is a guess.
4. **major** — a stage left unfinished by an earlier chat. Its gate record exists only on its `wip/…` branch (sg:55–60; rv:121); `state.sh` reads the records of the checked-out tree and prints branch names only (`state.sh`:25–31, 36–38). ct:49–57 and 69–73 do not say to read the record on the branch or whether «продовжуй» resumes it; sg `landing.md`:19–20 ("the stage's record says which branch") is circular.
5. **major** — ct:56, 67. `<коміт з нотатки>`: ct:193–194 never asks to write a commit into the note, and the fallback "last package commit in the `state.sh` output" is taken from HEAD, which equals `origin/main` after step 1, so `git log <it>..origin/main` is empty by construction. "What changed since the note" then has no answer.
6. minor — ct:48, 193–195: only `project_read` is named; its arguments and the call that writes a note back are not.
7. minor — ct:14–16, sg:16–18: no command shows that the attached skill differs from the `main` copy, and no fallback exists when `skills/<name>/` is missing in the clone (rv:14 has one).
8. minor — ct:64–65: unclear whether the static rules are run during the first actions or only mentioned.
9. minor — ct:84, 94–104, sg:43: later blocks rely on `AUDIT_DIR` exported earlier and on the clone root as current folder; a session whose shell state does not persist (this one) must repeat both in every call, and this is not said.
10. minor — ct:186 names `claude/ct-analysis.md` as state, but no step reads it (ct:49) or updates it (ct:193).
11. minor — `DENTALCT_DCMJS` (`state.sh`:46, sg `files.sh`:18–19) is explained in no `SKILL.md` or reference: the browser-anonymiser tests skip, and nothing says how to enable or report that.

## B. «ось моє рішення Л-4 — варіант б; проведи цю зміну dental-ct через гейт і посади в main» (triggers: sg:3, ct:3; sg leads, ct:28)

**B1. First five actions**
1. sg:39 → ct:37–46 — the repository commands of A1.1.
2. ct:47–57 — rules and state as in A1.2–3, and the text of Л-4 with its options: `project_read` of `claude/audit-dental-ct-2026-11-17-part3.md` §9, or `packages/dental-ct/docs/history/handover-2026-12-04/07-vidkryti-pytannia.md` §7.1 (ct:184).
3. ct:58–63 — the environment commands of A1.4.
4. sg:41–45 — `export AUDIT_DIR=<робоча тека сесії>/gate && mkdir -p "$AUDIT_DIR" && touch "$AUDIT_DIR/pytest.lock"`; `df -h / | tail -1; free -g | sed -n 2p`.
5. sg:46–50 — read the last record's «Відкрите після етапу»; `git ls-remote --heads origin | grep -E 'wip/|audit'`; one plan message with the decision quoted verbatim and dated (ct:144–146); then, without waiting, `git worktree add ../wt_<етап> -b wip/dental-ct-<етап> origin/main` (sg:54). With no agent tool the gate cannot close (sg:82–83): I would stop before landing and say so.

**B2. Where the state lies** — the places of A2, plus sg:136–140 (same records, evidence, `review-prompts/`, branches). First the text of Л-4 (place 5): nothing can be planned without it. Then the last gate record's «Відкрите після етапу» and the service branches (sg:46–47), to see whether a stage for this change was already started.

**B3. What I lack**
1. **major** — ct:184. The text of Л-4 and of option «б» has two sources, a Project note (no tool here) and a repository snapshot of 04.12, with no rule which wins; the rule at ct:72 covers §7.5 only. sg:49–50 then tells me not to wait for an answer to the plan, so a stale list of options could become code.
2. **major** — sg:88–92, sg `landing.md`:52–62, 71, sg `record-template.md`:56, 62–64. The landing logs and the record's final numbers can only be added after the full run on the landing tree, so the committed tree is not the tested one, and the texts test reads evidence (rv `recheck-templates.md`:114). Nothing says what may be added after the last run or what to run again.
3. **major** — README «Стан». rv `recheck-templates.md`:21 hands the reviewer "the README's state section" to check, so it is written on the WIP branch; sg:93 and sg `landing.md`:97 place it after landing. Then it is an unreviewed commit straight to `main`, and whether the full suite of ct:92–97 precedes it is not said.
4. **major** — sg:85–86, rv:124. The reviewer's surviving mutants must be re-run with `mutants_runner.py`, which needs the exact old and new text (`mutants_runner.py`:8–9). The task asks only for "id, change, tests run, killed / survived" (rv `recheck-templates.md`:28, 46) and for no list file, though :109–110 expects one in his folder.
5. **major** — `main` moves under the stage. sg `landing.md`:14–16 only looks at it. No rule covers a textual conflict in `merge --squash` (:48) or a branch rebased after "ready for main" (sg:102). After a rebase before the push only the repository tests repeat (:80–81), even when the incoming commits touch `packages/dental-ct` or `dental-case`; sg:8–10 promises the full suite on the final tree.
6. minor — "before" tree for phantom outputs: ct:106 says a worktree of `origin/main`, sg:77 says `$PWD`; they differ once `main` or the clone has moved from the branch base.
7. minor — sg:59, 91: record `<дата>-<назва>.md` and evidence `<дата>-<етап>/` — which date, and whether the two names match, is undefined.
8. minor — sg:89 sends to sg `landing.md` §2 (trial merge of two stage branches) with no "skip for a single stage".
9. minor — sg `commands.md`:17: the WIP branch is "set up to track 'origin/main'"; a bare `git push` or `git pull` in that worktree is not among the traps (only the explicit push of sg:56 is given).
10. minor — sg:84–85 sets no limit on recheck rounds; sg `decisions.md`:38 leaves it to the user, but the plan step (sg:48–50) does not ask for it.
11. minor — the reviewer's task text: sg `record-template.md`:63 puts it in the evidence folder, sg:138 names `packages/dental-ct/docs/history/review-prompts/`.

## C. «зроби незалежний огляд етапу dental-ct окремим агентом, а після виправлень — повторну перевірку» (trigger: rv:3)

**C1. First five actions**
1. rv:33 (points to the absent `dental-os-tmj-mri`; the same steps are ct:37–48) — repository and rules as in A1.1–2.
2. rv:34, 39 → ct:49–63 — the package is named; `bash skills/dental-os-ct-module/scripts/state.sh`, `uv sync --all-packages`, `uv run --no-sync dentalct check-config`.
3. The stage's branch, tree and base — `git ls-remote --heads origin | grep -E 'wip/|audit'` (sg:47); `git fetch -q origin wip/dental-ct-<етап> && git worktree add ../wt_<етап> wip/dental-ct-<етап>` (sg `landing.md`:17–19); `git merge-base origin/main wip/dental-ct-<етап>` (rv:119).
4. rv:49–50 — everything committed on the branch, tests green: `export AUDIT_DIR=<робоча тека сесії>/gate && mkdir -p "$AUDIT_DIR" && touch "$AUDIT_DIR/pytest.lock"` (sg:43); `bash skills/dental-os-stage-gate/scripts/files.sh "$PWD/../wt_<етап>" "$AUDIT_DIR/full-1.log"`, then `root_tests.sh` and `sum_log.py` (sg:70–72).
5. Fill the task of rv `recheck-templates.md`:13–48 from the table at :52–58 and launch `Agent` with `subagent_type: general-purpose` (not `fork`), `prompt`, no `model`, in the background (rv:68–71); save his final message as `review.md` in the stage's evidence folder (:108–112). After the fixes: `SendMessage` to the id his launch returned, with the text of :70–87 (rv:123). With no agent tool: stop and tell the user (rv:75).

**C2. Where the state lies** — the stage's gate record on its WIP branch, `packages/dental-ct/docs/reviews/<дата>-<назва>.md`, and `packages/dental-ct/docs/reviews/evidence/` (rv:121, 173); earlier tasks in `packages/dental-ct/docs/history/review-prompts/` (rv:174); service branches (sg:47); README «Стан»; the Project note. First the gate record on the branch: the task must cite it and the defects the author's runs found (rv `recheck-templates.md`:20–22), and its review sections show whether this is a first review or a round after an agent that no longer exists (rv:123).

**C3. What I lack**
1. **major** — rv:179–180 against rv:121, 124. Section 7 ends the work with record, fixes and evidence in `main` and a "зловлено N із N" run of the package's mutation set; the dental-ct rows say the record lands with the stage and that no such set exists. There is no closing rule for dental-ct (ceph has one, rv:112): whether I stop on the pushed WIP branch or go on to land is a guess.
2. **major** — rv:76. A reviewer stopped by the model limit gets the «resume» prompt (rv `prompt-templates.md`:43–65), which presumes `BRIEF.md`, a private clone and `work/scripts/`. None of these exists in the dental-ct flow, and the dental-ct table (rv:116–124) has no row for it (the ceph table has, rv:102).
3. minor — rv:33, 181 point to the absent `dental-os-tmj-mri` (§2 steps 1–2; §8); followable only by substituting ct:37–48 and ct:193–195, which the text does not say.
4. minor — rv:118 covers a WIP branch only; for a stage already in `main` the generic base rule needs `docs/gates/review-*.md` (rv:41–48), which dental-ct lacks, and ends in "ask the user" with no procedure after the answer.
5. minor — rv:119, rv `recheck-templates.md`:73–74: `<reviewed point>` must be a hash I noted at launch; no step says to note it, and records may not quote WIP hashes (sg:57).
6. minor — rv:78 sends commit and push to the package's skill, i.e. ct:114–124, which pushes to `main`; a stage's fixes go to the WIP branch (sg:56), and the dental-ct table does not override step 7.
7. minor — severity words: the summary uses blocker / major / minor / note (rv:92), the task blocker / should-fix / minor (rv `recheck-templates.md`:45, 60), and rv `glossary.md`:9 has no dental-ct row.
8. minor — the review path never creates `AUDIT_DIR` and the lock (only sg:43 does), though rv `recheck-templates.md`:57 needs `$AUDIT_DIR/pytest.lock`.
9. minor — rv:50: "tests green" before the review — a fresh 45-minute run on the stage tree, or the logs already in the branch's evidence? Not said.
10. minor — rv `recheck-templates.md`:28, 37–39: the reviewer is not told to run a control mutant, nor that a package-only copy fails tests that read the repository (`mutants_runner.py`:18–20), so his "killed" can be false.
11. minor — rv:75 offers to prepare the prompts for another chat; the dental-ct task is built from this session's absolute paths (rv `recheck-templates.md`:52–58) and does not transfer.

Total: 0 blockers, 12 majors, 21 minors.
