# Rescue of 2026-12-09 — working notes (so the work survives a context compaction)

Task: the user's request of 09.12 (attachment 30a0e04d): steps 1-5 — describe chat+cache, save to repo/notes,
build `dental-os-*` skills (SKILL.md <=200 lines, references/, scripts/; sources in repo `skills/<name>/`, commit `root:`),
verify (run every command, separate agent without context, guard), package `.skill`, report.

## Facts established (09.12)
- Cache exists: clone /home/claude/dental_os (was clean at c0e79da; fast-forwarded to origin/main a2b0697; no stash,
  no unpushed commits, no untracked files). TMJ package unchanged since 5bf9c96. `git push --dry-run` OK.
- No `skills/` dir in the repo yet. architecture.md: no archive may enter git (zip etc.).
- /mnt/user-data/outputs: 13 obsolete archives (stage0, stage1, 11 patch zips). tmj-patches-2026-11-13b.zip == main:
  11 of 12 patch-ids equal commits 948070a..a566fd5, the 12th is the PNG patch; package tree at a566fd5 = 9167c3940ad3...
- Attachments e048cf25 (prompt), 43d6c224 (answers 29.10), 0b99cd68 (decisions 31.10), 1d279aa3 (answers 03.11)
  are IDENTICAL to docs/inputs copies (rescue/compare_inputs.py).
- Audit evidence zip (attachment f83d4343, sha256 f0c76ed41498...): 24 text files; guard exit 0 on all; two scripts
  (exp_phi_make.py, exp_phi_nested.py) hold made-up names/dates outside the 2090-2099 convention -> do not copy, name to user.
- History: tool-results/*.txt hold 27 big assistant turns WITH tool-call inputs (2742 Bash, 15 Agent prompts) but no results.
  My statement of 04.12 "reviewer prompts are not recoverable" was WRONG -> correct it in the report; rescue the prompts.
  rescue/history_store.py builds rescue/turns/NNN-[HA].txt. Chat now has 79 turns (url .../chat/9c1349d1-...).
- claude/index.md read 09.12 (updated 05.12 by the platform chat); section "Що лежить поза репозиторієм і проєктом" exists.

## Plan
1. finish history pass (gap turns via read_conversation), inventory table -> send to user
2. env: uv sync, tests, mutation run in background (use --journal to a scratch path)
3. repo: docs/evidence (audit evidence minus 2 scripts, reviewer prompts, note snapshot, inventory) commit `tmj:`; push
4. skills: dental-os-tmj-mri, dental-os-independent-review -> skills/ commit `root:`; push
5. notes: short claude/tmj-mri.md + index.md line; verify by re-reading
6. agent test of skills; guard on everything; package .skill; report

## State at ~23:15 (09.12)
- Step 1 table sent to the user (SendUserMessage). read_conversation budget exhausted: turns 27,30,32,35,37,39,42,44,46,51,65 not re-read.
- Repo working tree (NOT committed yet): packages/dental-tmj-mri/docs/evidence/ (42 files), docs/open-questions.uk.md, README.md layout lines;
  skills/dental-os-tmj-mri, skills/dental-os-independent-review, skills/dental-os-handover (23 files). Guard exit 0 on all.
- Still to write: skills/dental-os-tmj-mri/references/commands.md (real outputs in rescue/runs/), gate section in
  docs/gates/audit-2026-11-18.md (+ one line in review-2026-11-18.md: reviewers' working files did not survive the session).
- Background: whole mutation run -> rescue/runs/mutation-run.txt, journal rescue/runs/mutation-journal-2026-12-09.jsonl (scratch journal);
  root tests -> rescue/runs/root-tests.txt. Package tests: 656 passed with `uv run --no-sync pytest` (640+16 skipped without venv on PATH).
- Then: commit `tmj:` (package docs) and `root:` (skills), fetch/rebase/push; notes (read current first: project_read claude/tmj-mri.md,
  claude/index.md); send audit evidence zip to user + index.md section; agent test of skills; pack .skill x3 (pack_skill.py); report.
- Attribution lines for commits: Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com> / Claude-Session: https://claude.ai/code/session_01FE4eWYaWqtGYGNTmd4wnn4

## State at ~23:20
- All three skills written under /home/claude/dental_os/skills/ (SKILL.md 151/95/135 lines); root README has section "Скіли Claude".
- commands.md of the tmj skill has placeholders <<ROOT>> <<MUT_ONLY>> <<MUT_STALE>> <<MUT_WHOLE>> <<PUSH>> to fill.
- Root tests (before README edit): 126 passed, 1 skipped in 252 s. pre-commit hook installed in the clone; hooks pass on new files.
- Audit evidence zip sent to the user (file_uuid 1664b4e4-...). Project note read 09.12 == docs/evidence/project-note-2026-11-25.uk.md (sha256 e682cde6...).
- Prepared, not applied: rescue/gate_section.py "<mut>" "<root>" "<commit>"; rescue/tmj-mri.new.md (placeholders {TMJ_COMMIT} {ROOT_COMMIT} {MUT} {ROOT_TESTS});
  rescue/index-current.md = index read today (check project_info updated_at == 2026-12-05T23:45:33 before writing).
- Light skill commands run and logged: rescue/runs/commands-run.txt.
- After the mutation run: checks.sh tests, only P11, stale; fill commands.md; gate section; commit tmj:, commit root:; push; notes; agent test; pack; report.

## State after the first push
- PUSHED: 93e0ab0 `tmj:` (package docs: evidence/, open-questions.uk.md, gates, README) on top of 9f96fc4 (seg chat is doing the same rescue now).
- Mutation whole run 09.12: caught 610 of 611, open P12 (scratch journal). Package tests 656 passed. Root tests 126 passed, 1 skipped (before rebase);
  rerun after rebase in background -> rescue/runs/root-tests-2.txt.
- NOT committed yet: skills/ (3 skills) + root README.md section "Скіли Claude". Stamps now say main @ 93e0ab0.
- Agent check #1 running in background (copy of skills in scratchpad/agent-check-1). Apply its findings, then commit `root:`, push.
- Then notes: tmj-mri.new.md placeholders {TMJ_COMMIT}=93e0ab0 {ROOT_COMMIT}=? {MUT}="зловлено 610 із 611, відкрита P12" {ROOT_TESTS}="126 passed, 1 skipped";
  index: python3 -I rescue/index_pairs.py <tmj> <root> <main> <sha file> > pairs; note_edit.py on rescue/index-current.md; project_write local_path.
- Then: pack .skill x3 -> SendUserFile; final guard on `git diff --name-only a2b0697 HEAD`; second agent check; report.

## State at ~23:38
- PUSHED: 93e0ab0 `tmj:` (docs/evidence etc.) and a67450f `root:` (skills/ x3, README section, architecture.md "Skills"). main = a67450f on top of 68c23ca (ceph chat).
- Root tests after first rebase: 126 passed, 1 skipped; rerun on a67450f in background -> rescue/runs/root-tests-3.txt.
- Project note claude/tmj-mri.md WRITTEN (short, 4808 chars) and re-read OK (updated_at 2026-12-09T21:35Z). Local copy /home/claude/notes-2026-12-09/tmj-mri.md (cannot delete; nothing deleted).
- index.md NOT yet written: needs final .skill sha256 (after agent fixes) + commits (tmj 93e0ab0, root a67450f + any follow-up) -> index_pairs.py.
- Agent check #1 still running (agentId a08ec6682b6a0b901). After its findings: fix skills -> commit `root:` -> push -> agent check #2 -> pack 3x .skill -> SendUserFile -> index.md -> re-read index -> final guard -> report.

## State at ~00:45 (10.12)
- Agent check #1 returned (0 blockers, 23 majors, 54 minors). Its findings applied to the working tree of /home/claude/dental_os/skills
  (NOT yet committed at the time of this note): all 3 SKILL.md rewritten (173/118/145 lines), all 11 scripts fixed (checks.sh exits with the
  command's status; state.sh; weak_catches.py; note_edit.py single pass; prepare_review.sh removes the clone's remote; history_store.py per chat,
  keeps longer stored turns; prose_digest.py drops nothing by default; tool_calls.py `files <text> <out-dir>`; compare_copies.py; pack_skill.py
  reproducible, refuses a folder inside a clone, --replace), references restamped "10.12.2026, main @ a67450f", new
  skills/dental-os-handover/references/checker-prompt.md, workflows.md §7 (versions and the platform's copies).
- Runs of 10.12 with the new scripts: scratchpad/check2/runs/tests.txt (656 passed, exit 0), mutation-and-root.txt (only P11 adr22-52 caught;
  stale nothing to run; exit 5 on an empty selection; root 126 passed 1 skipped). Logs of light commands are only in the conversation.
- Agent check #2 launched ~00:45 on scratchpad/agent-check-2/skills (agentId a7e126f098e98e0c0). Do not read its output file.
- NEXT: guard + pre-commit + root tests -> commit `root:` (skills) -> fetch/rebase/push; `tmj:` commit with
  docs/evidence/session-2026-12-09/skill-check-2026-12-10.md (agent rounds + commands run) and one line in docs/evidence/README.md;
  after agent #2: fix, commit, push; pack 3x .skill into scratchpad/skills-out (pack_skill.py), sha256, SendUserFile;
  index.md (project_info updated_at must be 2026-12-05T23:45:33; rescue/index_pairs.py <tmj> <root> <main> <sha file>; note_edit.py;
  project_write local_path under /home/claude/notes-2026-12-09/); re-read index; final guard; task list; report in Ukrainian.
- Observation for the report: 13 commits of the package after the base of the last review (a96e7d5) were seen only by their author.

## State at ~00:50 (10.12, clock of the container)
- PUSHED: e9f2e43 `root:` (skills after agent round 1), on top of 3fe69c5 (photo chat). origin/main = e9f2e43 at that time.
- Agent round 2 returned: 0 blockers, 12 majors, 51 minors. Fixes applied in the working tree (NOT committed at the time of this note):
  skills/ (3 SKILL.md 174/121/153 lines, scripts, references; NEW skills/dental-os-handover/scripts/agent_reports.py) and
  packages/dental-tmj-mri/docs/evidence/session-2026-12-09/skill-check-2026-12-10.md (+ the two agents' prompts and reports,
  skill-commands-run-2026-12-10.txt), evidence/README.md rows, a dated paragraph at the end of docs/gates/audit-2026-11-18.md.
  In skill-check-2026-12-10.md the placeholder ROOT3 = the hash of the `root:` commit with the round-2 fixes: fill after that commit.
- Found: /mnt/project/claude_<name>.md is a read-only mirror of the Project notes (cmp it with a local copy instead of project_read).
  On 10.12 00:32 the mirror of claude/index.md == rescue/index-current.md (no other chat changed it), claude/tmj-mri.md == what was written 09.12.
- NEXT: package tests + root tests -> commit `root:` (skills) -> commit `tmj:` (evidence; fill ROOT3) -> fetch/rebase (others: root tests again) -> ONE push.
  Then agent round 3 (narrow: blockers and majors only) in background; pack 3x .skill into scratchpad/skills-out; sha256; SendUserFile;
  note claude/tmj-mri.md pairs (dates 10.12, agent check, 13 unreviewed commits) and index.md (check2/index_pairs2.py); verify by mirror/project_read;
  final guard; task list; report in Ukrainian.

## State at ~01:05 (10.12)
- PUSHED: f1a3ba7 `root:` (skills after agent round 2; rebased onto the seg chat's 4cf42a0 which extended the shared review skill - conflict
  in skills/dental-os-independent-review/SKILL.md resolved keeping both) and 654daf3 `tmj:` (evidence of the two agent rounds). origin/main = 654daf3.
  Root tests after the rebase: 144 passed, 1 skipped (the seg chat added tests/test_seg_skills.py).
- .skill files packed from main @ 654daf3 into scratchpad/skills-out and SENT (SendUserFile): sha256 in scratchpad/check2/skills-sha256.txt
  (tmj-mri ab42f3a0…, independent-review 032a77a0…, handover 1560f9ba…).
- The user re-sent the same request at 00:58; a short status was sent (SendUserMessage). No round 3 of the agent check.
- NEXT: note claude/tmj-mri.md (pairs; mirror /mnt/project/claude_tmj-mri.md == /home/claude/notes-2026-12-09/tmj-mri.md) -> project_write
  from /home/claude/notes-2026-12-10/; index.md via check2/index_pairs2.py "93e0ab0, 654daf3" "a67450f, e9f2e43, f1a3ba7" 654daf3
  check2/skills-sha256.txt "<round 2 sentence>" (change "13 комітів" to "12 комітів (a96e7d5..5bf9c96)"); verify; final guard; task list; report.

## State at ~01:35 (10.12)
- Notes written and verified: claude/tmj-mri.md (read back) and claude/index.md (version hash == sha256 of /home/claude/notes-2026-12-10/index.md;
  project_search returned the new section). Task list updated (#99-#103 completed).
- The history tool's limit had reset: the 11 unread user turns were read (27,30,32,35,37,39,42,44,46,51,65) + 76-80; the store rescue/turns has all 81 turns.
  Six of eight decision copies identical; decisions-2026-11-05b.md and -08d.md restored to the history's text (same words, other layout).
  PUSHED 71a6d3b `tmj:` (on top of the ceph chat's 6275ae8 which extended the shared skills dental-os-independent-review and dental-os-handover).
- Re-packed from main @ 71a6d3b into scratchpad/skills-out-2: tmj-mri identical to the file sent (ab42f3a0…, from 654daf3);
  independent-review f5d2ef9b… (33244 bytes) and handover a0c77e30… (38867 bytes) CHANGED -> both SENT again (SendUserFile).
- NEXT: update the two notes (index: main 71a6d3b, tmj commits +71a6d3b, decisions sentence, sha256/sizes of the two shared skill files, ceph commit
  6275ae8; tmj-mri: same) via note_edit.py on /home/claude/notes-2026-12-10/*.md; project_write; verify by version hash; final guard; report.

## DONE at ~01:45 (10.12)
- origin/main = 71a6d3b. Notes final: claude/tmj-mri.md (version 42e9ca12…), claude/index.md (version 64a0b22e…); both verified.
- Only the final report to the user remains (Ukrainian; first what could not be saved/checked and what the user must do; table what -> where;
  skills and calling words; what stays only in the cache and why).

# NEW TASK (user message 10.12 01:24, attachment /mnt/user-data/attachments/b6ec9c8d-1b6d-562c-9d57-a2c65995a0bf/dcac2263-attachment.txt)
"Lift into the repository everything of this chat that is not there yet": the last handoff package -> docs/handoff/dental-tmj-mri/
(+ MANIFEST.md: file -> sha256 -> where lifted | where it already lies | why not lifted), skills -> .claude/skills/tmj-<name>/ (git mv from skills/,
name: == folder), two `root:` commits (handoff; skills), guard + `uv run pytest tests`, fetch/rebase/push, verify sha256 after push, a line in
claude/tmj-mri.md. RULES: read CLAUDE.md + docs/architecture.md first (they are senior: contradiction -> name it and ASK); fresh clone of origin/main;
no archives/images/files > 1 MB; never --no-verify; do NOT change shared files (root CLAUDE.md, README.md, docs/architecture.md, .gitignore, scripts/,
tests/, claude/index.md) - give ready lines in the report; no duplicates (git hash-object vs git ls-tree -r origin/main); no code snapshots or copies
of repo docs; delete nothing; conflict in someone else's file -> stop and tell. Report: 1) what was not lifted/checked and what the user must do;
2) commits, main, paths; 3) counts, what stays outside git with sha256; 4) skills' new names, shared candidates, does the session see them;
5) ready lines for claude/index.md, CLAUDE.md, docs/architecture.md.
State before it: previous task (rescue + dental-os-* skills) DONE and reported; origin/main = 71a6d3b; skills live in skills/dental-os-{tmj-mri,
independent-review,handover}; the last two were extended by the seg chat (4cf42a0) and the ceph chat (6275ae8) = shared now.
Known tension to raise: docs/architecture.md "Skills" + README say skills/<name>/ (written 09.12 at the user's earlier request); the new prompt wants
.claude/skills/<prefix>-<name>/; tests/test_seg_skills.py (seg chat) pins skills/dental-os-seg etc.
PLAN for the new task (decided 10.12 ~01:40):
- fresh clone: /home/claude/dental_os_fresh (origin/main was 5346e23). Package: scratchpad/tmj-mri-paket-2026-12-04/ (37 files) + .zip (sha256 81268291…).
- Step 3: docs/handoff/dental-tmj-mri/ <- blocks 00,01,02,04,05,06,07,08 and 03-skily/ (the 11 skills of 04.12, superseded: kept as text, not live)
  as they are; dodatky/ are copies of repo documents -> NOT lifted, manifest names the repo path and whether the blob is the same; MANIFEST.md.
- Step 4: git mv skills/dental-os-tmj-mri -> .claude/skills/tmj-module (name: tmj-module; paths inside; mentions in the two shared skills).
  The two shared skills (dental-os-independent-review, dental-os-handover) STAY in skills/: seg/ceph/photo chats added to them and their skills and
  tests/test_seg_skills.py / test_photo_skills.py name paths inside them -> moving breaks `uv run pytest tests` (files of others) -> report as
  "candidates for shared", ask the user.
- Shared files not to touch: README.md, docs/architecture.md (its "Skills" section says skills/<name>/), CLAUDE.md, .gitignore, scripts/, tests/,
  claude/index.md -> ready lines in the report.
- Then: guard, uv run pytest tests (env in the fresh clone), two root: commits, fetch/rebase/push, verify sha256 vs manifest, line in claude/tmj-mri.md.
FINDINGS of step 1 (10.12 ~02:00):
- Package: 37 files; 22 to lift (blocks 00,01,02,04-08; 03-skily x12 as text; dodatky/README.md, dodatky/istoriia-rishen/README.md);
  13 dodatky files are byte-equal to repo docs (not lifted); 2 (decisions-2026-11-05b/-08d) differ: main has the text restored from history (71a6d3b).
- Claude Docs: "Відповіді на 7 питань — модуль МРТ СНЩС" https://claude.ai/artifact/GFwae1AQKN8gu9511Nrxp2 is at rev 56 and holds
  "Уточнення 4 … 11" (05.11-09.11), each 2-5x LONGER than the chat messages kept in docs/inputs/decisions-*.md (11 560 words vs 7 007 in
  answers-2026-11-03.md). Export decoded to scratchpad/handoff/claude-docs/answers-export.md (130 624 bytes). -> lift into
  packages/dental-tmj-mri/docs/inputs/ with a header (date, rev), `tmj:` commit; add "not compared with what was implemented" to open-questions.uk.md
  section 6 and a paragraph in docs/gates/audit-2026-11-18.md; report as the main finding.
- Claude Docs plan "МРТ СНЩС — план розробки системи аналізу (DC/TMD)" https://claude.ai/artifact/9gzGkLqFTnZ4C9NXL5ygDh rev 12: the plan of
  29.10 from another chat, obsolete since 31.10 -> NOT exported (say so, offer).
- Also to lift (tmj:): rescue/runs/mutation-run.txt -> docs/evidence/session-2026-12-09/mutation-run-2026-12-09.txt (journal rows == repo journal).
- notes_fix.py, q13.py (attachments; one-off note patchers of 18.11/25.11): lift into docs/handoff/dental-tmj-mri/extra/ or name in the manifest.
- Env for the fresh clone is being built (handoff/env.txt).

## New task: state at ~02:35 (10.12) - WORK IN THE FRESH CLONE /home/claude/dental_os_fresh (base 08a6ec4), NOTHING COMMITTED YET
DECISIONS TAKEN
- Module skill MOVED: git mv skills/dental-os-tmj-mri -> .claude/skills/tmj-module (name: tmj-module); paths inside replaced; 7 name mentions in
  skills/dental-os-handover/SKILL.md (3) and skills/dental-os-independent-review/SKILL.md (4) updated. The two shared skills STAY in skills/:
  probe (scratch/handoff/probe) showed moving them fails 4 tests of other chats (test_seg_skills x3, test_photo_skills x1); moving only mine: 41 passed.
- Contradiction to NAME in the report: docs/architecture.md "Skills" + README "Скіли Claude" + tests/test_seg_skills.py, tests/test_photo_skills.py +
  skills/dental-os-handover/scripts/skill_lint.py (says "назва не починається з dental-os-" for tmj-module) all encode skills/dental-os-*.
  The prompt explicitly orders git mv from skills/ -> done for my own skill; shared files not touched -> ready lines in the report; offer one-commit revert.
- 11 skills of the 04.12 package lifted AS TEXT into docs/handoff/dental-tmj-mri/03-skily/ (superseded, not live) - a deliberate deviation, say so.
FILES IN THE WORKING TREE (uncommitted)
- tmj: docs/inputs/answers-claude-docs-rev56-2026-12-10.md, docs/inputs/plan-claude-docs-rev12-2026-12-10.md (header + export bytes),
  docs/evidence/session-2026-12-09/mutation-run-2026-12-09.txt, edits: docs/open-questions.uk.md (sec. 6, item 7), docs/evidence/README.md
  (row + note), docs/gates/audit-2026-11-18.md (two paragraphs at the end: numbers 656 / 167+1 skipped / main @ 08a6ec4 - VERIFY against checks-final.txt)
- root #1: docs/handoff/dental-tmj-mri/ = 22 package files + extra/notes_fix.py, extra/q13.py + request-2026-12-10.md + MANIFEST.md
  (generator: scratch/handoff/tools/make_manifest.py + manifest_template.md + outside.tsv; REGENERATE before commit)
- root #2: .claude/skills/tmj-module/ (moved + edited), skills/dental-os-handover/SKILL.md, skills/dental-os-independent-review/SKILL.md
RUNNING: background brmra70i7 -> scratch/handoff/checks-final.txt (package tests, gate, root tests on the final tree)
THEN: regenerate manifest; guard on all added/changed files; three commits (tmj:, root: handoff, root: skills) with attribution lines; fetch/rebase/
push; verify every manifest row's sha256 against origin/main (scratch/handoff/tools/verify_manifest.py - to write); project_read claude/tmj-mri.md ->
note_edit.py -> project_write (NOT claude/index.md); ListSkills check; report in the user's order (5 points), question about the shared skills last.
Claude Docs: answers rev 56 (sha256 of export daa13b9c…), plan rev 12 (8cff1d05…); one section of eight compared by eye (Уточнення 7 = decisions-2026-11-08b).

## New task: state at 02:03 EET (10.12) - fresh clone now at main @ 31125f8 (6 commits of other chats arrived: ct skills in skills/, tests/test_ct_skills.py)
- All my work is STAGED, not committed (45 files; staged tree object 6072fd12ec6c…; safety patch of the earlier state: scratch/handoff/safety-staged-on-08a6ec4.patch).
- Running: background b5hdqy0vd -> scratch/handoff/checks-on-31125f8.txt (package tests, gate, root tests). Earlier on 08a6ec4: package 656 passed, gate exit 0.
- After it: put the real root-test numbers into (a) docs/gates/audit-2026-11-18.md last paragraph (now says "167 passed, 1 skipped" and main @ 31125f8),
  (b) the three commit messages in scratch/handoff/msgs/. Then: git reset -q; commit 1 `tmj:` (git add packages/dental-tmj-mri), commit 2 `root:`
  (git add docs/handoff), commit 3 `root:` (git add -A skills/dental-os-tmj-mri .claude skills/dental-os-handover/SKILL.md skills/dental-os-independent-review/SKILL.md).
  MANIFEST must be regenerated ONLY if a listed file changes (it lists sha256 of the tmj: files and of verify_manifest.py).
- Then fetch; if others pushed: rebase (conflict possible only in the two shared SKILL.md -> take theirs + re-apply the replace of `dental-os-tmj-mri` -> `tmj-module`);
  quick tests (tests/test_*_skills.py, guard, face) ; push; verify_manifest.py . origin/main; note (scratch/handoff/tools/note_pairs.py + note_edit.py;
  project_read first; NOT index.md); old clone: git fetch + merge --ff-only; Skill probe `tmj-module`; report.
- Not edited on purpose (others' or shared files) -> ready lines in the report: README.md:48 row; docs/architecture.md "Skills"; CLAUDE.md rule 1;
  claude/index.md lines 3, 19, 89, 96, 97; skills/dental-os-audit-fix/SKILL.md:13 (name `dental-os-tmj-mri` -> `tmj-module`, the seg chat's skill);
  skills/dental-os-handover/scripts/skill_lint.py (requires the dental-os- prefix); tests/test_{seg,photo,ct}_skills.py pin skills/dental-os-*.

## New task DONE at 02:12 EET (10.12): pushed de2eb21..88493a6
- Commits: 54cde23 tmj: (3 A, 3 M) ; 44da899 root: docs/handoff/dental-tmj-mri (27 A) ; 88493a6 root: skill moved to .claude/skills/tmj-module (10 R).
- origin/main = 88493a6. verify_manifest.py . origin/main -> lifted 22; already there 13; differs 2; also lifted 7; every row holds.
  The zip itself vs origin/main: 35 of 37 files identical; 2 differ (decisions-2026-11-05b, -08d: main has the restored text).
- Checks: package 656 passed; gate exit 0; root 179 passed, 1 skipped (on main @ 31125f8 + changes; log scratch/handoff/checks-on-31125f8.txt);
  after the rebase onto de2eb21 only 5 test files re-run: 108 passed. Mutation set not run.
- Note claude/tmj-mri.md written and read back (version 36abb90e…, updated 02:10). claude/index.md NOT touched (forbidden) -> ready lines in the report.
- The two shared skills NOT edited at all (my 7 name edits dropped: other chats edit those files every few minutes); 8 name mentions + README row left.
- Old session clone /home/claude/dental_os fast-forwarded to 88493a6 (only ignored __pycache__ left in skills/dental-os-tmj-mri there).
- ListSkills(tmj, dental, МРТ) -> empty; the session's listing has no tmj-module -> answer "ні / не перевірялось у новій сесії".
- FINDING to lead with: answers doc rev 56, «Уточнення 4», п. 1: `box_margin_low` + box grows to 60 mm; module has no such flag, ADR-0012: "No box is
  enlarged to 60 mm"; chat message of 05.11 lacks the rule. Recorded in open-questions.uk.md sec. 6 item 7 and the gate record.
- OPEN QUESTIONS for the user: (1) move the two shared skills + fix others' paths/tests now or leave to the consolidated step; (2) compare
  Уточнення 4-11 with the module; (3) 11 old skills kept as text in docs/handoff/dental-tmj-mri/03-skily (ok?); (4) revert of the move = one commit.

## 10.12 07:52 EET: the user sent the SAME request again (attachment 923dd44a, byte-identical to dcac2263). Re-run done at 08:05.
- Checked against main @ bc268aa (13 commits of seg and ct chats since 88493a6): my folders untouched; manifest holds; Claude Docs still rev 56 / rev 12;
  note unchanged; clones clean. Other chats (stl, кт) wrote in claude/index.md that they had NOT received the 10.12 request (they cite my request file).
- Added and pushed aa95b09 (root:): docs/handoff/dental-tmj-mri/report-2026-12-10.md (the report + ready lines for the consolidated step) and the
  regenerated MANIFEST.md (generator run with base 31125f8; extra row for the report; "seven mentions": the seg chat fixed audit-fix itself in b3dd1bc).
  verify_manifest.py . origin/main -> lifted 22; already there 13; differs 2; also lifted 8; every row holds. Root tests on bc268aa (clean): 180 passed, 1 skipped.
- Note claude/tmj-mri.md written again (version d30dbf74… = sha256 of /home/claude/notes-2026-12-10/tmj-mri.md): report row, session sees the skill, 180 passed, aa95b09.
- The session NOW lists the skill `tmj-module` (answer to report item 4: yes, from the turn after the push).
- Still NOT done, waiting for the user: (1) compare Уточнення 4-11 with the module; (2) the two shared skills / 7 name mentions (consolidated step).

## 10.12 08:05 EET: the user wrote «запуш все». Done at 08:15: pushed aa95b09..8766beb
- Read as "push everything there is", NOT as an answer to the two questions. Both clones had nothing unpushed.
- Lifted the last things that were only in the cache: docs/handoff/dental-tmj-mri/lift-2026-12-10/ (15 files: tools/ make_manifest.py,
  manifest_template.md, outside.tsv, make_inputs.py, last_export.py, note_pairs.py; note/ three json; logs/ five; README.md).
  The manifest program now lives there and was run from there (base 31125f8). Report updated (numbers, table row). Commit 8766beb (root:).
- verify_manifest.py . origin/main -> lifted 22; already there 13; differs 2; also lifted 23; every row holds. Root tests on aa95b09 + folder: 180 passed, 1 skipped.
- NOT lifted: 18 archives (rules), 15 appendix copies (13 identical, 2 differing), safety patch, log of a killed run.
- STILL waiting for the user's explicit word: (1) compare Уточнення 4-11 of the answers doc with the module; (2) move the two shared skills
  (needs edits in other chats' skills; 4 of their tests fail otherwise) and the 7 mentions of the old name.

## 10.12 10:13 EET: the user answered «так» to my two questions. NEW WORK (started 10:15)
- Read as: YES to "compare Уточнення 4-11 of the answers document (Claude Docs rev 56) with the module, point by point, and record the differences as
  questions to the clinician". NOT an answer to the either/or about moving the two shared skills (skill rule: a short "так" approves only what it answers).
  All five chats left the two shared skills in skills/ for the consolidated step -> not moving; say so, recommend the consolidated step.
- State at start: origin/main 3148418 (other chats lifted their packages: docs/handoff/dental-{ceph,ct,photo,seg}; ceph moved its skill to .claude/skills/ceph-module).
  Answers doc still rev 56. Fresh clone /home/claude/dental_os_fresh at 3148418, clean. Skill tmj-module loaded.
- Mapping: Уточнення 4 (05.11) <-> decisions-2026-11-05b.md <-> ADR-0012 ; 5 (06.11) <-> -06 <-> ADR-0013 ; 6 (06.11 ранок) <-> -08 <-> ADR-0014 ;
  7 (08.11) <-> -08b <-> ADR-0015 ; 8 (08.11 вечір) <-> -08c <-> ADR-0016 ; 9 (08.11 пізно) <-> -08d <-> ADR-0017 ; 10 (09.11) <-> -09 <-> ADR-0018 ;
  11 (09.11 вечір) <-> -10 <-> ADR-0019. Doc sections total 4 430 words; the chat messages 950 words; ADRs 9 400 words.
- Output planned: packages/dental-tmj-mri/docs/answers-vs-module-2026-12-10.uk.md (table per section: statement -> chat message -> module -> verdict),
  new questions А-4… in docs/open-questions.uk.md (series А continues; do not extend Л or review numbers), sec. 6 item 7 rewritten, gate paragraph,
  no code or clinical definition changed. Working notes: scratch/compare/notes.md (append per section).
- Also planned (small root: commit at the end): replace the 7 mentions of `dental-os-tmj-mri` in the two shared skills (the ceph chat did the same for its
  name in b78ac3e), update report-2026-12-10.md + MANIFEST (regenerate with docs/handoff/dental-tmj-mri/lift-2026-12-10/tools/make_manifest.py, base 31125f8).

## 10.12 10:50 EET — comparison written; checks running (background task bk8ssekyp, log scratch/compare/checks-main-a54757c.txt)
- Clone /home/claude/dental_os_fresh ff-merged to origin/main a54757c (others pushed 6 more commits; photo moved its skills to .claude/skills/photo-*;
  seg recorded the owner's answer G-63: ITS two skills stay in skills/ until the consolidated step).
- STAGED (not committed): packages/dental-tmj-mri/docs/answers-vs-module-2026-12-10.uk.md (NEW: 135 rows; 90 same, 10 same-but-"ours", 30 differ/missing,
  5 outside/future), docs/open-questions.uk.md (sec. 2: questions А-4…А-17 inserted after А-3; sec. 3 q5/q10 cross-refs; sec. 4 line; sec. 6 item 7 rewritten;
  sec. 8 step 3; header date 10.12), .claude/skills/tmj-module/references/file-map.md (row for the record; "не звірено" removed).
- TO DO after the checks: (1) append scratch/compare/audit-paragraph.md to docs/gates/audit-2026-11-18.md with numbers (@TESTS@ @GUARD@ @ROOT@);
  (2) commit A `tmj:` (package files only; message file outside the clone, attribution lines), fetch/rebase, push -> hash A is final;
  (3) commit B `root:`: file-map.md + report-2026-12-10.md (new sec. 7 "Оновлення", intro sentence, sec. 1 three places, 5.1 item 6 ready line, sec. 2 table rows
      incl. 8766beb for the lift folder, sec. 6 block) + lift-2026-12-10/tools/manifest_template.md (item 4) + regenerated MANIFEST.md
      (python3 -I docs/handoff/dental-tmj-mri/lift-2026-12-10/tools/make_manifest.py $S/tmj-mri-paket-2026-12-04 $S/tmj-mri-paket-2026-12-04.zip . 31125f8
       docs/handoff/dental-tmj-mri/lift-2026-12-10/tools/outside.tsv  -> check how it writes: stdout or file), verify_manifest.py . HEAD, guard, push,
      verify on origin/main;
  (4) Project note claude/tmj-mri.md: local copy /home/claude/notes-2026-12-10/tmj-mri.md == current (sha d30dbf74…); pairs: Код (add hash A), Перевірки (new numbers),
      new bullet А-4…А-17 after the А-1 bullet, delete the old «Документ…» bullet, table row for the record; project_write; project_read to verify;
  (5) old clone /home/claude/dental_os: git fetch + merge --ff-only; (6) final reply (Ukrainian): differences first, checks, not done, the one question left.
- DECIDED: the two shared skills and the 7 mentions are NOT touched (consolidated step); no agents spawned (not asked).

## 10.12 11:10 EET — DONE: comparison pushed
- tmj: 5b66892 (record docs/answers-vs-module-2026-12-10.uk.md, questions А-4…А-17 in open-questions.uk.md sec. 2, audit gate paragraph);
  root: cf5cbe1 (skill file-map row, handoff report sec. 7 + ready line 5.1/6, manifest template item 4, MANIFEST regenerated). origin/main = cf5cbe1.
- Checks on main @ a54757c + docs: package tests 656 passed (170.76 s); gate exit 0 (guard 223 files); root tests 180 passed, 1 skipped (273.14 s);
  before cf5cbe1: guard on 4 files exit 0, five fast test files 109 passed, verify_manifest on origin/main: every row holds (22/13/2/23).
- Project note claude/tmj-mri.md written (version 7942763f… = sha256 of /home/claude/notes-2026-12-10/tmj-mri.md): hash 5b66892, new bullet А-4…А-17,
  old «Документ…» bullet removed, table row for the record, root tests base a54757c. claude/index.md NOT touched.
- NOT done: independent review of the comparison (no agents asked); the two shared skills and the 7 mentions (consolidated step); mutation set not run (code unchanged).
- WAITING for the user: answers А-4…А-17 (and still Л-1…Л-7, А-1…А-3, 13 review questions, ЗК-08/09).

## 11.12 01:14 EET: the user sent the SAME lifting request a THIRD time (inline text; identical to docs/handoff/dental-tmj-mri/request-2026-12-10.md
## after trimming trailing spaces: 4967 chars both). Work started 01:16. Working files of this run: scratch/lift3/.
STATE FOUND (nothing changed yet)
- Cache present (scratchpad, package dir + zip 154 521 bytes, both clones clean at cf5cbe1, no stash, one branch each). origin/main = 91f24b9
  (9 commits of other chats since cf5cbe1: case/platform skills in skills/dental-os-case*, ct skills moved to .claude/skills/ct-module, ct-stage-gate
  WITH edits of README.md and tests/test_ct_skills.py by the ct chat; photo report). No consolidated step yet. My folders untouched, except that the
  two shared skills were extended by others (6 files). CLAUDE.md and docs/architecture.md unchanged since bc268aa (re-read "Data and weights" today).
- verify_manifest.py . origin/main (91f24b9): lifted 22; already there 13; differs 2; also lifted 23; every row holds.
- Claude Docs: answers rev 56, plan rev 12 (sinceRev reads returned no changed block) -> the exports in docs/inputs are current.
- skill_lint.py (shared) now accepts .claude/skills names: `tmj-module: 174 рядків; ок` -> the report's 5.5 sentence about the linter is outdated.
- The 7 mentions of `dental-os-tmj-mri` are still in skills/dental-os-handover/SKILL.md (47, 88, 89) and skills/dental-os-independent-review/SKILL.md
  (33, 36, 78, 189); README.md:48 still has the old path (shared file -> ready line).
NOT IN origin/main (what this run lifts)
- scratch/compare/: notes.md, early_diff.py, checks-main-a54757c.txt (evidence of the comparison of 10.12) -> tmj: packages/dental-tmj-mri/docs/evidence/
  session-2026-12-10/ (+ count_rows.py written from the inline program, both programs' outputs, README rows).
- scratch/compare/report_update.py, note-pairs-4.json; scratch/handoff/checks-root-aa95b09-lift.txt; this file (PROGRESS.md); an inventory of the cache
  files new since the 09.12 inventory -> root: docs/handoff/dental-tmj-mri/lift-2026-12-11/ + report-2026-12-11.md + manifest (generator extended).
- Step 4 of the request ("згадки старої назви в інших скілах онови"): replace the 7 mentions now (root: commit, skills), fetch right before; on a
  conflict re-apply the one-word replacement on the fresh file, never merge others' text by hand.
ORDER: tmj: evidence -> push; root: skills -> push; root: handoff (report names both hashes) -> push; verify manifest on origin/main; note claude/tmj-mri.md
(project_read first; NOT claude/index.md); both clones ff; final report in the request's five points.

## 11.12 01:45 EET - third run: two commits pushed, the third being assembled
- PUSHED 2e810a5 `tmj:` packages/dental-tmj-mri/docs/evidence/session-2026-12-10/ (compare-notes.md, count_rows.py + output, early_diff.py + output,
  checks-main-a54757c.txt), rows in docs/evidence/README.md, one line in the record, a paragraph in docs/gates/audit-2026-11-18.md.
- PUSHED 69e41c2 `root:` the 7 mentions `dental-os-tmj-mri` -> `tmj-module` in skills/dental-os-handover/SKILL.md (3) and
  skills/dental-os-independent-review/SKILL.md (4). skill_lint.py ok on both and on .claude/skills/tmj-module. No such mention is left in skills/.
- Checks on main @ 91f24b9 + all changes except the report and the manifest: package tests 656 passed (155.91 s); gate exit 0 (guard on 229 package
  files); root tests 199 passed, 1 skipped (243.80 s). Log: scratch/lift3/checks-main-91f24b9.txt (lifted as lift-2026-12-11/logs/).
- THIRD COMMIT (root:, docs/handoff/dental-tmj-mri/): lift-2026-12-11/ = README.md, PROGRESS.md (this file, snapshot), files.tsv (34 rows: path -> what),
  cache-files-2026-12-11.sha256.txt (tools/cache_inventory.py), tools/request_compare.py + logs/request-compare-output.txt, tools/report_update.py (10.12),
  note/note-pairs-4.json (10.12) and -5.json (today), logs/root-tests-main-aa95b09-lift.txt, logs/checks-main-91f24b9.txt, rescue-2026-12-09/tools (9 one-off
  programs of the rescue) and logs (13 run logs of 09-10.12); report-2026-12-11.md (current report, ready lines checked against main and claude/index.md of
  11.12); report-2026-12-10.md gets a pointer; lift-2026-12-10/README.md one line; make_manifest.py + manifest_template.md extended with the table
  "Поза пакетом: що ще піднято 11.12.2026" (rows from files.tsv); MANIFEST.md regenerated (base 31125f8 as before).
- Deliberately NOT lifted (listed with sha256 in the cache inventory; reasons in lift-2026-12-11/README.md): archives, clones, unpacked archives, chat and
  agent records, note copies, drafts, raw exports, early versions of three skill scripts, commit messages, derived lists, raw logs.
- AFTER THE PUSH: verify_manifest.py . origin/main; project_read claude/tmj-mri.md -> note_edit.py with scratch/lift3/note-pairs-5.json -> project_write
  (NOT claude/index.md); both clones ff; report to the user in the request's five points.
- STILL WAITING for the user: А-4…А-17 (comparison), Л-1…Л-7, А-1…А-3, 13 review questions, ЗК-08/09; the two shared skills' place (consolidated step);
  README.md:48 still names skills/dental-os-tmj-mri (shared file -> ready line 5.4).
