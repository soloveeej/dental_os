# Handover of the chat «Промт: 3D-аватар пацієнта» (dental-case) — working notes

Task: /mnt/user-data/uploads/ca4b8cb8-attachment.txt (identical to skills/dental-os-handover/references/request-2026-12-09.md).
Procedure: skills/dental-os-handover/SKILL.md (in the clone). Working folder: /home/claude/handover-case (outside the clone).
Chat id 704ec3b1-1cc5-4171-991a-b27c10fd374e, 19 turns (0-18).

## State (update after every step)
- 10.12 07:55 cache exists. Clone /home/claude/dental_os: clean, no unpushed commits, no stash, was at a2b0697 (41 behind);
  fast-forwarded to origin/main bc268aa ("commit before the work" = bc268aa). Other chats already pushed skills/ (12 skills),
  tests/test_{seg,photo,ct}_skills.py, docs/handoff/dental-tmj-mri, .claude/skills/tmj-module.
- ListSkills/SearchSkills: the user has NO dental-os-* skill enabled.
- agent_reports.py: exit 1 - no agent transcripts in ~/.claude/projects (only tool-results of 5 old sessions).
- cache-files.tsv written (2671 rows).
- History read: all 19 turns fetched 10.12 ~07:58. Big turns saved as files -> history-raw/, store -> turns/ (17 files).
  Turns 3 and 7 came inline (read in conversation, NOT in the store): 3 = step 0b doc (in outputs + Project + repo docs/phase0),
  7 = asked gate 1a + П-1…П-7 with AskUserQuestion after a denied write. Human turns written by hand into turns/.
- extract_all -> out/ ; replay_files -> replay/ (233 files rebuilt, 104 repository files listed).
- said/ of turns 1,5,9,11,13,15,18 READ by me in full (10.12).

## Lessons seen in the chat's text (for skills' pitfalls)
- t1: session got the repo read-only at first (push access denied by permission check); real push worked at first commit.
- t3: WebFetch needs the user's approval -> primary sources not read; say so.
- t3: project_delete of root index.md denied by the session's permission check.
- t7/t9: a one-word «продовжуй» is not an acceptance of proposals: the permission check blocked recording it; asked with AskUserQuestion.
- t14/t17: standing instruction (do not ask each time; answer own questions the best way; personal non-commercial project -> any licence; check everything).
- t11: a breakage whose text did not compile was "caught" by the syntax error -> breakage scripts refuse an entry that does not compile.
- t11: no `timeout` wrapper around breakage scripts.
- t15: final run caught 189/190 - a breakage no test held after a fix hid its effect -> add a test, rerun.
- t15: repository tests in a copy that is not a git clone: 81 passed 2 skipped vs 83 in the working tree.
- t18: viewer test depended on other tests' decisions in a shared demo case -> clean copy of the demo.
- t18: disk filled (29 GB) during breakage runs -> runs delete passed tests' folders (tmp_path_retention_policy=failed).
- t18: a long decimal in a code was screened to `redacted` -> verdict numbers carried as numbers.

## TODO
- [ ] inventory table (step 1) -> send to user
- [ ] step 2 save: tools (/tmp/p4scratch, rc5g, tools7), review prompts/reports, logs -> packages/dental-case/docs/...
- [ ] step 3 skills: dental-os-case (+ lens cycle, breakages), update shared independent-review/handover
- [ ] step 4 checks; step 5 pack + report

## 10.12 ~08:40 progress
- FACT: turn 17 (H) is the message of 01.12 20:34; turn 16 (A) is empty; the tool inputs of 01.12 20:34 - 02.12 04:27 (phase 4: design, dental-face,
  review R4, fixes; commits b6a2495…5eccc41) are NOT in the history. Turn 18 starts 04.12 23:30 "after the pause".
- classify.py / assemble.py (tools/) -> evidence/ assembled in the working folder: reviews 32(+README) + 35 prompts from history,
  run-logs 198 (incl. PROGRESS-phase4-5.md), chat-scripts 43 cache + 87 history (+INDEX.tsv), cache-files.tsv, user-messages.uk.md.
  Guard exit 0, secret_scan clean. NOTE: .gitignore ignores any folder named runs/ or data/ -> folder is run-logs/.
- Archive for the user: /home/claude/handover-case/dental-case-chat-cache-2026-12-10.zip, 1576233 bytes,
  sha256 83000543c72307679b2d4b70d008b88a2c555ea31ec9989a6913cb8c27da2d94, 652 files (NOT yet sent).
- Evidence destination: packages/dental-case/docs/evidence/session-2026-12-10/ (still to write: README.md, inventory.uk.md; then copy to clone,
  run package tests + repo tests, pre-commit, commit case:, push).
- Skills planned: NEW dental-os-case, dental-os-case-lens, dental-os-case-breakages; UPDATE dental-os-independent-review, dental-os-handover;
  tests/test_case_skills.py; README rows. Rules of form: tests/test_seg_skills.py problems() + 7 sections + every ref/script named.

## 10.12 ~09:35 after a pause (the session's process had exited; the user said "continue")
- The package fast suite started at ~08:15 was KILLED at 34 % with the session. Restarted 09:32 with the skill's own runner:
  `DENTAL_CASE_PHASE2_CACHE=/tmp/p5cache bash skills/dental-os-case/scripts/run_tests.sh case /home/claude/handover-case/logs`
  -> log /home/claude/handover-case/logs/dental_case_case.log (ends with exit=<code>). MUST finish before the evidence commit.
- Step-1 table sent to the user (SendUserMessage) before the pause.
- Evidence folder is IN THE CLONE (untracked): packages/dental-case/docs/evidence/session-2026-12-10/ (401 files). Not committed yet.
- Skills in the clone (untracked): skills/dental-os-case (SKILL.md 182 lines written; scripts state.sh, run_tests.sh RUN OK),
  skills/dental-os-case-breakages/scripts (bk_lib, bk_stale, bk_changed, bk_try, bk_fresh_run - all RUN OK on real entries:
  bk_try 1 entry caught; --names 2 caught; --baseline passes; bk_fresh_run 2 of 2 on a2b0697, copy identical, resume + --tally OK),
  skills/dental-os-case-lens/scripts/lens_list.py RUN OK (+ negative check).
- STILL TO WRITE: references of dental-os-case (commands, file-map, decisions, glossary, pitfalls, new-chat); SKILL.md + references of
  dental-os-case-lens (lens-cycle, review, spec-template, module-facts) and dental-os-case-breakages (commands, entry-format);
  updates of dental-os-independent-review (+rows) and dental-os-handover (+pitfalls, history_store --results?); tests/test_case_skills.py;
  README rows; then checks (lint, every command, 2 agent rounds), commits (case: evidence; root: skills), push, Project notes, zip + .skill files, report.
- origin/main moved again (tmj: 2 commits in docs/handoff) -> rebase before push.

## 10.12 ~10:30 progress
- WRITTEN in the clone (untracked): skills/dental-os-case (SKILL 182 l., refs: commands, file-map, decisions, glossary, pitfalls, new-chat;
  scripts state.sh, run_tests.sh), skills/dental-os-case-lens (SKILL 135 l., refs: lens-cycle, review, spec-template, module-facts; script lens_list.py),
  skills/dental-os-case-breakages (SKILL 150 l., refs: commands, entry-format; scripts bk_lib, bk_stale, bk_changed, bk_try, bk_fresh_run),
  tests/test_case_skills.py (17 tests pass), README.md rows (+3, +1 line), shared: dental-os-handover/SKILL.md (+5 rows, 176 l.),
  scripts/history_store.py (--results + default /tmp/claude-tool-results/*; tested), references/history-reading.md (+section),
  dental-os-independent-review/SKILL.md (+3 rows, 190 l.). skill_lint: all ok; skills tests 71 passed.
- TODO in commands.md of dental-os-case: replace the placeholder FIXTURE_RUN_NOTE (run make_module_fixtures.py in a COPY or say not run).
- NEVER run packages/dental-case/scripts/make_module_fixtures.py in the clone: no --help, it rewrites tests/data/modules at once.
- Demo case made OK at /tmp/bkt/demo (57 s with cached scans); dentalcase lens/serve/verify-logs run OK.
- Package fast suite still running (log /home/claude/handover-case/logs/dental_case_case.log; at 34 % at 10:25).
- NEXT: agent check round 1 (copy -> /home/claude/handover-case/agent-check-1/skills), fix, round 2; quick_validate; pack; evidence commit (case:)
  after the suite; skills commit (root:); rebase on origin/main (tmj pushed 2 commits); push; Project notes (patient-avatar.md + index.md);
  send zip + .skill files; final report.

## ~10:35 - after the first agent's report (round 1: 0 blockers, 17 majors, 62 minors)

- The report is saved word for word: /home/claude/handover-case/agent-check-1/REPORT.md (the agent could not write it).
- Runs: repo 198 passed (exit=0, no skip); case 1030 passed; face 217; contracts 23; viewer STILL RUNNING (pid 1613,
  started 09:58, log logs/dental_case_viewer.log). DO NOT edit skills/dental-os-case/scripts/run_tests.sh while it
  runs (bash reads the script as it goes): the fixed version waits in /home/claude/handover-case/run_tests.new.sh -
  copy it over the script AFTER the viewer log shows exit=, then test quick/guard/contracts/refusals (codes 64, 65).
- Done and tested after the report: bk_lib.py, bk_try.py, bk_fresh_run.py, bk_changed.py (--touched), bk_stale.py,
  lens_list.py (all in skills/…/scripts). Tests passed: cache lock, empty names, relative scratch, out-file
  fingerprint (tree changed -> exit 2), not-python and not-a-script entries, BK_TIMEOUT -> NO RESULT, fresh run on
  HEAD 2 of 2 + comparison line, --tally, other commit same out (2), modules differ (4), a recorded difference (1),
  SIGINT (3, copy identical). Not run: exit 5 of bk_fresh_run (needs a commit with a stale entry).
- STILL TO DO from the report: state.sh (git --no-optional-locks, python -B, pgrep, photo-env text: ONE repo test
  skips without it, last recorded breakage runs via `grep -o "fresh cop[a-z]* of [0-9a-f]\{7,40\}" STATUS.md`);
  SKILL.md texts: case (first actions order + branch check + which copy governs + long runs: background limits and
  the detached form `(nohup bash …/run_tests.sh slow <dir> > /dev/null 2>&1 &)` + photo env + cache rules),
  lens (order: code+entries, tests, documents, self-check, probes, review rounds, runs; two rounds always, third when
  the second found critical/serious or its fixes changed code; drafts outside the tree while a run goes; commands or
  pointers in steps 4, 6, 10), breakages (which commit: "fresh copies of <hash>" in STATUS; what bk_changed selects,
  --touched; `grep -c '^CHECK = '` before --check of an older script; cache: fill by an unbroken run, a copy per run;
  new --out after any change; exit codes 4, 5), references (commands.md of both, lens-cycle.md, review.md, new-chat.md,
  pitfalls.md), then cheap minors.
- Facts found in files today: FRESH lists of the breakage scripts (phase 5: empty; phases 2-4 name orchestrate.py,
  intake.py, manifest.py); the cache: scans keyed by make_phantom_scans.py's hash, kept cases by orchestrate.py's hash
  and rebuilt by the code under test, heads by dentalface's hash; make_module_fixtures.py without the photo env stops
  in mid-work (SystemExit after the CT fixtures are written); repo tests that can skip: test_guard_private_files.py:149
  (not a git checkout) and test_seg_photo_contract.py:128 (no photo env); the two-hour test was started in the chat as
  `( … nohup … pytest … > log 2>&1; echo "exit $?" >> log ) > /dev/null 2>&1 &` and polled.
- Then: commit `case:` (evidence) and `root:` (skills, tests, README), fetch+rebase (origin/main moved: 3148418+),
  push; second agent on a fixed copy (agent-check-2); Project notes; pack 5 skills; send zip + skills; report.

## ~11:05 - pushed

- origin/main: 2505ab4 `case:` docs/evidence (405 files), a2b7dea `root:` the three skills + tests/test_case_skills.py +
  README + shared-skill additions. After the rebase onto the other chats' commits: tests/ 198 passed, none skipped.
- All majors of round 1 fixed and re-run (see packages/dental-case/docs/evidence/session-2026-12-10/handover-2026-12-10.md).
- NOTE: other chats moved their skills to `.claude/skills/<module>-…` (a later request this chat did not get); the
  platform's three stay in `skills/` as the 09.12 request says - tell the user in the report, offer to move.
- NEXT: agent round 2 on /home/claude/handover-case/agent-check-2/skills (prompt: agent-check-2/PROMPT.txt; save its
  final message word for word to agent-check-2/REPORT.md and to the evidence folder skill-checks/round-2-report.md);
  `run_tests.sh contracts` on the pushed state; Project notes (claude/patient-avatar.md from note_patient-avatar.md,
  claude/index.md on its CURRENT version); pack 5 skills (pack_skill.py) + zip -> SendUserFile; record sections
  "Round 2" and "6. Commits and notes" (second `case:` commit; `root:` for skill fixes); final report in Ukrainian.

## ~11:07 - waiting for agent round 2 (launched 10:58; copy agent-check-2/skills made from main a2b7dea)

- contracts on the pushed state: 23 passed (197.58 s). Evidence additions NOT YET COMMITTED (in the tree):
  packages/dental-case/docs/evidence/session-2026-12-10/handover-logs/ (+ README rows); skills fix not yet committed:
  skills/dental-os-case-lens/references/review.md («з лінзи 6»).
- Index: the current Project version (updated_at 2026-12-10T04:57:00Z) == mirror /mnt/project/claude_index.md (94250 b).
  Script tools/make_index.py <mirror> <out> <facts.json> builds the new one (title, main line, note row, new section
  before «Що лежить поза…», outside bullets before «Відомі неточності», open-decisions bullet). Write the result under
  /mnt/user-data/outputs, Read it in full (allow_large), then project_write local_path; re-check project_info
  updated_at first (another chat may have written).
- Skills stay in skills/ (docs/architecture.md says so; the seg chat's report says the owner kept them there);
  the 10.12 request (docs/handoff/dental-tmj-mri/request-2026-12-10.md, prefix `case`) was not sent to this chat.
- Facts for the index: lenses 5 (R5F, RC5F, RC5G; 170 caught), 6 (R6, RC6, RC6C; 114), 7 (R7, RC7, RC7C; 103 of 103 in
  fresh copies of fe7ebd3; case 8898ec9, viewer ab93fe9, root fe7ebd3; last platform commit a2b0697); lens 4: 90 caught;
  case document 0.14.0; glossary 0.7.0 (draft); decisions to Д-271; requests to ЗК-41 (none sent).
- Zip to send: /home/claude/handover-case/dental-case-chat-cache-2026-12-10.zip (1 576 233 b, sha256 83000543…2d94).
- Pack at the end: python3 skills/dental-os-handover/scripts/pack_skill.py skills/<name> /home/claude/handover-case/packed
  for dental-os-case, -case-lens, -case-breakages, -handover, -independent-review; sha256; SendUserFile; never say "connected".

## ~11:32 - agent round 2 arrived: 0 blockers, 7 majors, 53 minors (saved: agent-check-2/REPORT.md)
Majors: A3.1 no procedure for a new phase/gate (write references/phase-and-gate.md from gates/README.md + brief 12-13);
A3.2 base cycle does not place breakages/review (needs room: case SKILL.md is at 200 lines - move 3 pitfall rows to
references/pitfalls.md); B3.1 review.md must say it is self-sufficient; C3.1 pristine filled cache vs copies
(cache-filled -> cache (probes), cacheA, cacheB); C3.2 empty list rule (first list; empty -> --touched; both empty ->
say so, no run); E1 bk_try --baseline: all skipped must not be "passes" (-rs, NOT RUN); E2 bk_try without BK_SCRATCH:
remove its own scratch (cache included) at exit and say so. Then cheap minors, tests, lint, commit root: + case:,
push, notes, pack, send, report.

## ~11:50 - round 2 majors fixed and re-run; texts patched; record updated (not yet committed)
Uncommitted in the tree: skills fixes (root:), evidence additions (case:): skill-checks/round-2-report.md,
handover-logs/, handover-2026-12-10.md sections 4-6, README rows. NEXT: repo tests -> commit root: -> test_privacy +
guard -> commit case: -> fetch, rebase, push -> pack 5 skills -> notes (patient-avatar, index) -> send -> report.

## ~11:50 - pushed round-2 fixes; note written
- origin/main: e0dcc9f `root:` (round-2 fixes), f760294 `case:` (round-2 report, logs, record). Lint ok, 73 skills tests.
- Packed from f760294 into /home/claude/handover-case/packed: dental-os-case.skill 40001 e91cf64e…526a;
  -case-lens 23012 98a45fbf…3bb2; -case-breakages 34202 9ada56a5…282f; -handover 59862 334503e5…fefb;
  -independent-review 51130 f5698a69…9d33.
- Project: claude/patient-avatar.md WRITTEN (short note, replaced). claude/index.md NOT YET: build with
  tools/make_index.py /mnt/project/claude_index.md /mnt/user-data/outputs/claude_index_new.md facts.json, Read it in
  full, project_write local_path. Then SendUserFile (5 .skill + zip), final report.

## ~12:00 - index NOT written to the Project
claude/patient-avatar.md written. claude/index.md: project_write refused twice (needs ONE whole read of the file;
105 KB does not come in one read with the context this full). New text ready: /mnt/user-data/outputs/claude_index_new.md
(built from the current version, updated_at 2026-12-10T04:57:00Z). Sent to the user as a file; a chat with a fresh
context can write it: Read the file whole, project_read claude/index.md (must still be the 04:57Z version), project_write.
