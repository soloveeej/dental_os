# Rescue log (09.12.2026) — running notes so the work survives a context compaction

## Task (attachment 3ab71e2c): skillset `dental-os-<тема>` + rescue every file/decision from session cache.
Steps: 1 inventory table (no changes) -> 2 save (repo package commit+push; evidence -> docs/ of package; notes claude/<topic>.md + claude/index.md; big files -> send + index) -> 3 skills (SKILL.md<=200 lines, references/, scripts/; sources also in repo skills/<name>/, commit root:) -> 4 verify (run every command; read notes back; push reached origin/main; fresh agent names first five actions; guard) -> 5 cards/.skill files + report.

## Cache state found 09.12 22:50
- /home/claude/dental_os: shallow clone, clean, main @ c0e79da; origin/main now a2b0697 (+29 commits). No unpushed commits, no stash, no untracked.
- scratchpad: chat/ (page.py, extract.py, extracted.json, turns_notes.md), pkg/ (handoff package of 04.12 + zip sha256 ef7151b269aa…), pkg_src/spec.md (spec export rev 147, sha 78e6b471c3e7…), ziptest2/.
- 25.11 scratchpad (mut_*.json break-run logs, deid.py, lock-c.txt, refresh_photo_fixtures.py…) was already gone on 04.12.
- /mnt/user-data/outputs/photo-analysis-mvp-v0.1.0.zip (382309 b, sha256 2147df18d9ec44da… = the audited archive, imported 17.11 as 1dd6801).
- /mnt/user-data/uploads/attachment.txt = original brief (26043 b) = attachments/da65f650-attachment.txt.
- attachments: 26468339 = the user's answers to Q1–Q5 (turn 15); old copies of notes/READMEs (stale).
- transcript jsonl 4.98 MB (since 25.11 compaction) + tool-results/ (saved chat pages of turns 1,2,6,12,18,20,25,28 and spec export).

## Chat turns read (59 total)
- 0 brief (attachment, read 09.12), 1-32 read 04.12 (see chat/turns_notes.md), 33 Human: «я виберу stl файли пацієнтів якиї потрібно - просто скажи які»
- 34 Assistant (02.11): q4_split.py written on Mac ($HOME/q4/q4_split.py; SEED 20261102, N_TEST 30, N_VAL 10; 66 candidates: 32 recent 2025-2026, 34 earlier); CSV `5.2/_Q4_перевірка_архіву/STL_для_тесту_і_валідації.csv`; ПРОЧИТАЙ.txt instructions; spec 12.4 updated. (Later CANCELLED: 5.2 are not orthodontic patients -> cards_split.py seed 20261105.)
- 35 Human: «що потрібно від мене щоб рухатись дальше?»
- 36 Assistant (02–03.11): list of 8 things needed from the doctor: (1) scans by list until 40 «так» (Connect exports one case at a time); (2) is profile in the standard protocol; (3) who annotates: doctor ≈55–75 h, second doctor ≈15 h (≥30 % of test images, ≥10 patients), assistant ≈20–30 h masks; (4) clinic computer for CVAT (Mac with Docker Desktop or PC/server); (5) norms verification table; (6) lawyer's written opinion; (7) posed-head test ≥10 volunteers, 0/±3/±6°; (8) ML engineer + GPU for stage 2. Offer: prepare the norms table — UNANSWERED.
- 37 Human: «є ще велика база фото до але вони всі посортовані і вставлені в документи  word, окремо на кожного пацієнта»
- 38 Assistant (03.11): wrote docx_census.py + test_docx_census.py (scratchpad/q4views — synthetic test passes; text in transcript jsonl); notes updated; Mac offline at that moment; asked where the documents are. Word facts: .docx = zip, pictures in word/media, order/flip/crop in document.xml (flip in Word = ready parity labels), Word may recompress to ≈220 ppi.
- 39 Human: «папка з word картками з ортодонтичним пацієнтами до»
- 40 Assistant (05.11): cards census on Mac (persisted page: tool-results/toolu_01WNP8yS2ycT92q1bdiZEqbF.txt, 70KB) — cards_census.py etc.
- 41 Human: «5.2- це ортопедичні і хірургічні пацієнти 9 там також є папки з не посортованими фото, а в patients -ортодонтія»
- 42 Assistant (05.11): test must come from orthodontic patients (target population); search by the 5.2 list SUSPENDED; 66 candidates = 37 from «Ортодонт…» folder, 16 other 5.2 folder, 12 photos, 1 unsorted (excluded: 63 different days). Asked: (1) who is in «Ортодонт…» and «photos»; (2) permission to open photos in Word cards. Cards: 2 700 (2 511 .doc + 189 .docx), 2001–2026, ≈2 600 names, 14 887 photos, median long side 2 638 px, EXIF date in 73 %; templates 3–4 photos 4:3 (to 2015: 487+1 118 cards), 5–6 photos 3:2 (from 2016: 261+362), >20 photos (171 cards), 135 without photos; 55 cards ↔ 39 folders overlap with 5.2/photos, 10 among 66 candidates; Total Commander + rename batch file in folder (harmless, not run).
- 43 Human: «1-  не Ортодонт…, а ортодент, там теж ортопедичні й хірургічні 2- так» (2 = permission to open photos inside Word cards locally)
- 44 Assistant (05.11): cards_views.py (+ cards_split.py?) on Mac; persisted page tool-results/toolu_011NqisaS6RZ3EW4dhvsX6LQ.txt (57KB)
- 45 Human: «з посмішкою»
- 46 Assistant (05.11): frontal photo in cards = smile; cards cover 12 of 20 MVP parameters (smile № 2–5, 15–19, 71 + IO midline № 46), not the 8 rest parameters (№ 6–12, 14); CORRECTION: flow 0.4/week was for 5.2; orthodontic flow ≈ 120–150 cards/year ≈ 2.5/week → 30–40 prospective full-protocol patients in 3–4 months. Question: «Чи можете з наступного ортодонтичного пацієнта знімати такий розширений протокол?» — UNANSWERED (pending since 05.11). Column «фото в картці» fixed in the list; order unchanged.

## 09.12 ~23:10 — state after compaction #2 (work plan and what is done)
- No user skills named dental-* exist (ListSkills) -> all skills are NEW.
- Mac IS connected (folders 5.2, photos, pacient). On the Mac I copied (nothing deleted/overwritten) the VM-home census files into the connected folder `5.2/_Q4_перевірка_архіву/`: `підсумки_прогонів/` (cards.out, cviews.out, views.out, views2.out, faces*.out, census.json — aggregates), `кеш_підрахунку/` (5 caches WITH paths/names — stay in clinic), `скрипти/` + structure.py, keywords.py, extra.py + face_detection_yunet_2023mar.onnx (sha256 8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4).
- Staged to container: /mnt/user-data/uploads/5.2/_Q4_перевірка_архіву/{скрипти/*.py (12), підсумки_прогонів/*, ПРОЧИТАЙ.txt}, /mnt/user-data/uploads/pacient/_Q4_перевірка_карток/ПРОЧИТАЙ.txt, + the onnx.
- Repo (clone at a2b0697, photo venv created: packages/dental-photo/.venv, Python 3.13.18): NEW dir packages/dental-photo/tools/archive_census/ = 12 scripts byte-identical to the Mac + tests/ (5 recovered tests converted to synthetic names/years 2090s + census_env.py + test_exif_scripts.py). 6 tests pass in $S/census_venv (py3.12, opencv-python-headless 4.12.0.88, olefile 0.47, python-docx 1.2.0, pytest; soffice; ARCHIVE_CENSUS_YUNET=staged onnx). In the package venv they SKIP (no docx, no Haar cascades in OpenCV 5).
  - test changes vs recovered: header assertion in test_q4_faces updated to final script's «анфас + IO ≥ 5 (кандидат для MVP)»; resume loop 20 -> 45 in test_q4_views (budget 0 adds >=1 photo per run).
  - q4_split.py crashes with ZeroDivisionError on 0 candidates (not fixed; script kept as run). q4_split/cards_split have no test.
- Mutation run: clean worktree $S/mutrun (a2b0697); driver $S/rescue/mut_run.sh; part A (51 breaks of 0.3.0: A1,A2,V3,T4,X27,X30–X48,Y01–Y17,Z01–Z10) started 23:00 in background (task b83pdcya0) -> $S/rescue/mut_A.log/.json; baseline 455 passed. Part B (101 others, ids in mut_ids_B.txt) + 3 combos (V6+V6b, K1+V8, J3+J4+J5) NOT started yet. Catalog: 152 breaks, redundant V6, V6b, V2.
- TODO next: tools README+requirements; package docs (history/brief, answers, decisions.md, archive-census.md, evidence/, spec snapshot); README «Стан» pointers; package tests + check-config + guard; commit photo:, push. Then notes (short photo-analysis.md + index.md), skills (dental-os-photo, dental-os-clinic-archive, dental-os-independent-review, dental-os-photo-spec, dental-os-session-rescue) in repo skills/ (root: commit), fresh-agent check, cards/.skill, report.
- Task list ids: 42 (step 1), 43 (repo save), 44 (notes), 45 (skills), 46 (verify), 47 (report).

## 10.12 ~00:30 Kyiv — photo commit pushed; another chat added skills meanwhile
- PUSHED: origin/main = 3fe69c5 «photo: archive census tools, history, knowledge base and evidence saved from the chat (no code change)» (63 files; rebased over a67450f). Package tests 609 passed; check-config ok; census tools tests 6 passed (own venv); guard clean.
- Break run 09.12 complete: 152 breaks: 150 caught, V2+V6b redundant not caught (as recorded); 3 combos caught; A5, E5 caught by a fixture's contract check (not a named test). Evidence in packages/dental-photo/docs/evidence/breaks-2026-12-09/.
- OTHER CHAT (tmj, session …YaWqtGYGNTmd4wnn4) pushed a67450f: skills/dental-os-tmj-mri, skills/dental-os-independent-review, skills/dental-os-handover + root README «Скіли Claude» table + docs/architecture.md «Skills». Their stamp format: «Знімок на 09.12.2026, `main` @ `93e0ab0`; правду кажуть файли.» (backticks). Pack tool: python3 skills/dental-os-handover/scripts/pack_skill.py skills/<name> <dir>.
- MY skill drafts moved out of the repo to $S/rescue/my_skills_moved/ (copy also in $S/rescue/my_skills/): dental-os-photo (SKILL.md 147 lines + 6 references + 3 scripts, all verified), dental-os-clinic-archive (SKILL.md + 3 refs + 2 scripts), dental-os-independent-review (SKILL.md + 2 refs) — NAME CLASH with theirs -> merge into theirs additively, dental-os-photo-spec (single SKILL.md), dental-os-session-rescue (SKILL.md + 2 refs + 3 scripts) — DUPLICATES their dental-os-handover -> drop mine, contribute missing pitfalls/scripts to theirs; check_skills.py, README.md (drop README; root README has the table).
- Placeholders still in my references: @@MAIN@@ (stamp), @@PYTEST_TAIL@@ (609 passed, 2 warnings in 103.29s), @@CHECK_SKILLS@@, @@ZIP_TAIL@@.
- Mac link dropped ~23:45 (remote-devices tools gone). Mac work was finished before.
- Date rolled to 10.12 (Kyiv). Docs/evidence dated 09.12 (runs happened 21:04–21:57 UTC 09.12).
- NEXT: read their independent-review + handover skills; restore my 3 unique skills into skills/ with their stamp format; update root README table; root tests; guard; commit root:; push. Then notes (photo-analysis.md short; index.md), fresh agent check, propose_skills/.skill files, report.

## 10.12 ~01:20 Kyiv — skills merged with the other chat's; waiting for checks
- Repo working tree (uncommitted, on top of pushed 3fe69c5):
  * NEW skills/dental-os-photo (SKILL.md 150 l.; references: commands, decisions, glossary, file-map, audit-findings, contract-change; scripts: state.sh, breaks_clean_run.sh, refresh_photo_fixtures.py), skills/dental-os-clinic-archive (SKILL.md 119 l.; references: commands, decisions, file-map; scripts: mac_probe.sh, names_check.py), skills/dental-os-photo-spec (SKILL.md 124 l., single file).
  * UPDATED (additive) the other chat's skills: dental-os-independent-review (description +2 triggers, +1 bullet, +1 state row, NEW references/other-reviews.md), dental-os-handover (SKILL.md +heredoc line, +check_skills sentence, +3 pitfalls, +1 state row; references/session-cache-map.md +1 row; scripts/history_store.py glob fix (reads toolu_*.txt too); NEW scripts/heredoc_files.py, scripts/check_skills.py).
  * root README.md: +3 rows in «Скіли Claude», 1 row extended.
  * packages/dental-photo (follow-up photo: commit): docs/history/project-note-2026-11-25.md (old note verbatim), docs/history/README.md row, docs/evidence/session-inventory fix (handover scripts), docs/evidence/skill-commands-run-2026-12-10.md (placeholders @@ROOT_TESTS@@ @@CASE_RUN@@ @@CASE_TESTS@@ @@CHECK@@), docs/lessons.md (+37, 38; header 31–38), tools/archive_census/README.md (+pool hang note). TODO add: docs/evidence/skills-fresh-agent-check-2026-12-10.md (agent report + what was changed), evidence README rows.
- Stamps in my references: «Знімок на 10.12.2026, `main` @ `3fe69c5`; правду кажуть файли».
- check_skills.py: 6 skills, 0 faults. pack_skill.py trial OK (5 .skill files in $S/rescue/pack_trial).
- Background: root tests (bclgc3kpq), dental-case tests -k "not every_combination" (by3fx3qzm), fresh agent (a1715e3867d6461ee) with 6 questions about the 5 skills.
- Notes prepared (NOT yet written to the Project): /home/claude/notes-tmp/photo-analysis.new.md (placeholders @@PHOTO2@@ @@ROOT@@), /home/claude/notes-tmp/make_index.py SRC DST PHOTO2 ROOT (6 replacements on index.current.md; index updated_at at read: 2026-12-05T23:45:33Z — check project_info before writing).
- Claude Doc spec: rev 147 unchanged; search/view-sinceRev verified; no edits made.
- After checks: fix skills per agent; commit root: (skills + README), commit photo: (follow-up docs); fetch/rebase/push; write notes (photo-analysis.md via local_path, index.md), re-read; pack .skill files to /mnt/user-data/outputs; propose_skills (dental-os-photo-spec card); SendUserFile 4 .skill; final report (Ukrainian).

## 10.12, 00:43–01:17 Kyiv (after the second context compaction)

- Other chats pushed to main five times while I worked: e9f2e43, 4cf42a0, 98fa986, 3b40db2 (seg, ceph: skills
  dental-os-seg, -pod-run, -audit-fix; shared skills rewritten), f1a3ba7, 654daf3 (tmj: second check of skills),
  6275ae8 (ceph: dental-os-ceph, skill_lint.py, extract_all.py), 71a6d3b (tmj docs). Each time: backup of my
  uncommitted work in rescue/build/before-merge-*/, fast-forward, my additions re-applied on top. Nothing of
  theirs overwritten. My fix of history_store.py dropped: tmj chat fixed the same.
- check_skills.py removed from the shared handover skill (kept in rescue/my_skills_moved/handover-scripts/);
  rules now in tests/test_photo_skills.py (23 tests, 18 breakages). Shared linter skill_lint.py: my skills ok.
- dental-case tests: 1030 passed, 1 deselected in 51 min; quick subset 131 passed in 4.5 min.
- Root tests 168 passed on 654daf3 + my changes; after ff: skill+guard tests 93 passed. Package: 609 passed.
- PUSHED: photo: 6d5bfc6, root: 5346e23 -> origin/main = 5346e23 (01:16). Fresh clone check: 93 passed.
- Round 2 agent launched ~01:08 on scratchpad/agent-check-2/skills (frozen copy of all skills; 3 under check).
- Project notes read 01:07: claude/index.md changed by tmj chat (updated_at 2026-12-09T23:01:30Z, 60636 b) ->
  /home/claude/notes-tmp/index.live-2026-12-10.md; photo note unchanged. Script: notes-tmp/make_index2.py.
- TO DO: round-2 report -> evidence + fixes -> commit/push; notes (re-read index first!); pack 4 .skill
  (photo, clinic-archive, independent-review, handover) + card for photo-spec; final report.

## 10.12, 01:17–02:00 Kyiv

- Round 2 agent: 1 blocker (documented census commands wrote into the doctor's live folders), 12 majors, 84 minors.
  All blocker+majors fixed; scripts re-run (breaks_clean_run.sh combos 3/3 and A5,X30; refresh_photo_fixtures.py;
  state.sh; names_check.py and mac_probe.sh new versions ON THE MAC - sha 91ca8236 / bbe5f32f; heredoc_files.py).
- More merges of other chats' pushes (08a6ec4, 69ec547, 3e4ff85, d76f6c0): additive, nothing overwritten.
- PUSHED: photo: aa9d72f, root: f4b0537, c51149a -> origin/main = c51149a. Root tests 168 passed on that tree.
- Project: claude/photo-analysis.md written 01:19 and read back; claude/index.md re-read (changed by tmj chat at
  01:13), my lines applied on top, written 01:57, read back - intact.
- Delivered: 4 .skill files (photo, clinic-archive, independent-review, handover) from c51149a; card for photo-spec.
- NOT done: third agent round; breaks "all" as one command; full platform run with every_combination.
