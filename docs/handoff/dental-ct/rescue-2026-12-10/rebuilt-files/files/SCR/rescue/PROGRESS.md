# RESCUE TASK (request of 09.12.2026, attachment ba408913-attachment.txt) - working state, survives compaction

Request: /mnt/user-data/attachments/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/ba408913-attachment.txt (5 steps: describe,
save, skillset dental-os-*, verify (incl. a separate agent without context), connect + report).
Chat = https://claude.ai/chat/dbbfa428-43a4-4c8f-9c84-6945a485dcda, title "кт", 229 turns, starts 30.10.2026 (phase 0
of the CT analysis design prompt), NOT 17.11 as the 04.12 package said.
History is read with mcp__claude_ai__read_conversation(conversation_id="current", page_token="t<N>") - one turn per
call; digests go to rescue/history/digest-*.md (user messages verbatim).

Cache found alive on 09.12: /home/claude/dental_os (main c0e79da clean, no stash; origin/main a2b0697, 29 commits
ahead, none touch packages/dental-ct; no skills/ dir in repo), scratchpad/package (04.12 handoff zip + folder),
scratchpad/recover, scratchpad/skilltest.

## Progress log (append)
- 09.12 22:5x: history pages fetched t0..t41 (raw pages in history/raw/, extractor extract_pages.py after EVERY batch).
  Next: t42.. in parallel batches. Pages > ~50K chars are saved by the harness to
  /root/.claude/projects/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/tool-results/ and never enter context.
  After all 229 turns: write a script that prints Human turns verbatim + assistant plain text (outside tool blocks) +
  a short tool list per turn -> history/condensed.md; build the step-1 table from it.
  User turns seen so far: 4 "перейди до фази 1"; 7 zip question; 11/17/25 phase 2/3/4; 31 OQ32+OQ37 "так";
  33 STSR reporting "так"; 35 "розгорнутими питаннями зроби"; 38 Sidexis base Axeos+Orthophos S, Morita discs;
  40 "1 - так, по половині десь; 2 - скільки потрібно мати, скільки й буде; 3 - так; 4 - так, яку версію sidexis..."
- pages t0..t51 saved. User turns 42-48: 42 "OQ64 і OQ63" (answered via AskUserQuestion card: OQ64 = спільна «Sirona» (б),
  OQ63 = колишній апарат клініки (а), Morita лише у v2); 46 "що далі ?"; 48 "«так, починай»" (= approval of phases 2-3,
  start of phase 5 in the repo, 06.11). 02.11 answers (OQ41/42/52/54 = а) are referenced in turn 39/41 texts - find the
  source turn in raw pages (grep "02.11").
- 09.12 (after compaction 2): pages t52..t59 read. Turn 57 Human: "б - мʼякше дозволено / починай етап 5"; turn 58 = stage 5.0 part 2 start (softer protective values only with V-<n>; AskUserQuestion: left-right, age block); turn 59 Human: empty (answers via card).

## 09.12 ~21:00 UTC — state after the read budget ran out (WRITE-AHEAD NOTES, read these first)
- read_conversation budget: "call budget reached for this hour (256)". Wake-up scheduled by send_later (trigger
  trig_01UrjVUoau2ukWcfi3NgDoNP, fires 22:02 UTC) to resume at the first turn in "missing:" (60). Read SEQUENTIALLY,
  no overlapping tokens. Do not call read_conversation again in the turn where the error came.
- Tools written here (all idempotent, run with python3 -I from this folder):
  extract_pages.py -> history/raw/ ; condense.py -> history/condensed.md, user-turns.md, tools.tsv, commits.tsv,
  questions.md, writes/, agents/ ; replay.py -> replay/files/ (scratch-only files rebuilt from Write+Edit+heredoc),
  replay/index.tsv (fidelity per file), history/bash/t<turn>.sh (every Bash command, whole).
- Turns 0-59: 1907 tool calls, 131 Write contents, 24 Agent prompts (independent reviews of phases 0-4 and stage 5.0),
  111 scratch-only files rebuilt (p1..p4 build scripts of the phase documents: NOT in the repo; audit 17.11 row 16
  asked to put them there). 84 of them were also patched by Bash commands that replay.py does not replay.
- Repo: local main fast-forwarded to origin/main a2b0697 (09.12); `uv sync --all-packages` done (log uv-sync.log).
  dental-ct unchanged since c2643df. No skills/ folder in the repo; no rule forbids one; guard refuses archives and
  files > 1024 KB (pre-commit check-added-large-files).
- User's account: no dental-os-* skills (ListSkills / SearchSkills empty) -> all skills are new.
- claude/index.md read 09.12 (version of 05.12 23:45 UTC): rules for notes = read before write; say at once when a
  write or push fails; no card numbers, names, dates of patients. Section "Що лежить поза репозиторієм і проєктом".
- inventory/cache_vs_repo.tsv: every file of package/ and recover/ with sha256 and whether the same content is in
  the repo. Not in the repo: the 9 blocks of the 04.12 package, its 8 skills, prompts (delta-check stage 6, recheck-1
  fragment), reports (final report 26.11), helper scripts (files_t.sh, root_tests.sh, torch_pytest.sh, sum_log.py,
  gen.sh, ct_fixtures.py, what_changed.py, cascade_s5_s6.sh, land_*.sh, one-off stage6-*.py), commit messages (in git
  log anyway), recover/bash/*.txt (49 commands of 26.11), recover/other (project notes as written 26.11).

## Design decided 09.12 (keep unless the rest of the history contradicts it)
- Repo, `ct:` commit: packages/dental-ct/docs/reviews/2026-12-09-chat-record.md (the step-1 table, Ukrainian) +
  packages/dental-ct/docs/reviews/evidence/2026-12-09-chat-rescue/ (plan-build/ = rebuilt p1..p4 sources with
  index.tsv and fidelity note; review-prompts/ = agent prompts; cache leftovers not yet in the repo).
- Repo, `root:` commit: skills/dental-os-*/ (SKILL.md, references/, scripts/) + skills/README.md + a line in
  docs/architecture.md. No .skill archives in git (guard).
- Project: update claude/ct-segmentation.md, claude/index.md (row, "Що змінилося 09.12", outside-repo list with
  sha256), maybe claude/dental-os-skills.md.
- Files to the user: <name>.skill per skill; a zip of the raw history pages (after a secret scan) if it is clean.
- Skill candidates: dental-os-ct-module, dental-os-stage-gate, dental-os-independent-review, dental-os-chat-rescue
  (+ dental-os-pod only if the history shows a practised pod procedure).
- Tasks #80-#84 (audit stages 2-6) are done on main since 26.11 -> mark completed.

## 09.12 ~21:45 UTC — PLAN BUILD RESCUED AND VERIFIED (audit 17.11 row 16)
- sandbox2/ = assisted replay of turns 1-45 (assisted_replay.sh). planbuild/ = the final sources taken from it:
  p1 (coverage map), p2 (requirements, traceability, schemas sources), p3 (hazards.py, build_p3.py, docs.py, fills.py,
  assemble_p3.py, sections/, snapshot.json), p4 (vdata.py, build_p4.py, stats_p4.py, assemble_p4.py, fills.py,
  sections/, check/), verify_build.py. 2.4 MB, no file > 900 KB, no sandbox paths inside.
- planbuild/p3/hazards.py = state of 05.11 + the six texts that audit stages 2-3 (c2643df) appended to H04 and H35 in
  phase3-hazards.csv (port_hazards.py; the 05.11 file is kept as planbuild-hazards-0511.py).
- `python3 -I <docs/ct-analysis>/build/verify_build.py` (layout: build/ inside docs/ct-analysis): 13 of 13 files that
  must match are IDENTICAL to HEAD (coverage-map, phase2-traceability, all 5 phase-3 tables, all 6 phase-4 files).
  Known differences: phase1-coverage.md (159 lines: section 7.1 + fills from research files), phase2-requirements.csv
  (one row at another place), phase3-risk-regulatory.md (32 lines: 3 fills from reviewers' files + H04/H35 texts).
  phase2-architecture.md cannot be assembled (research_p2_*.json and examples_report.json are not in the history).
- FINDING (open, not fixed - plan tables are not changed in a rescue): with the c2643df texts in the data the phase-3
  validator reports 3 errors: "H35: text mentions R-REV-04 not in reqs list"; "H35: safeguard R-REV-04 is tested only
  under other hazards (BT-78)"; snapshot safeguards of H35 changed (+R-REV-04).
- NOT recoverable: the corruption probes ("60 псувань": probe.py, probe_v2.py, probe_53.py, probe_q7.py) - written by
  reviewer agents in their own scratch; the history holds only how they were run and the counts.
- Destination in the repo: packages/dental-ct/docs/ct-analysis/build/ (+ README.md in Ukrainian, verify log as
  evidence). Then the full dental-ct suite again (docs scanned by tests: traceability, numbers, texts).
