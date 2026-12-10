- 09.12 ~21:40 UTC: table notes for turns 0-59 written: table/notes-000-025.md, notes-026-038.md, notes-038-059.md
  (from history/replies.md = user turns + the assistant's text after its last tool call; made by an inline script -
  TODO fold that script into condense.py so replies.md is rebuilt for all turns).
  The 02.11 answers (OQ41/42/52/54 = a) were NOT given in this chat: they came through claude/ct-analysis.md + DPIA.
- Sandbox replay (sandbox_replay.py, assisted_replay.sh -> sandbox2/): plain replay 1-45 rebuilt coverage-map.csv and
  phase0-intake.md byte-identical to the repo, phase2 traceability identical, requirements differ by one moved row;
  phase 2 text and later phases need files that research agents wrote (not in the history) -> assisted replay seeds
  them from the repo's first commit 9674e5f. Result: sandbox2.compare.txt, sandbox2.seeds.txt (check when DONE).
- skill-creator loaded: package with `cd <skill-creator dir> && python -m scripts.package_skill <skill folder>`;
  frontmatter keys allowed: name, description, license, allowed-tools, metadata, compatibility; name kebab-case <=64;
  description <=1024 chars, no angle brackets; exactly one SKILL.md per skill.
- 21:48 UTC: queued in the background behind the lock rescue/run/pytest.lock: (1) full dental-ct per-file run
  (run/ct-main-a2b0697.log, 32 of 34 files done, all rc=0 so far), (2) root tests (run/root-main-a2b0697.log),
  (3) phantom outputs with main: casefix/out_main, log casefix/gen_main.log (gen.sh from the 04.12 package).
  Next for the phantom scripts: `python3 outputs-compare.py /home/claude/dental_os/packages/dental-case/tests/data/modules
  casefix/out_main` (expect: identical to the committed fixtures), what_changed.py on the same pair.
- skills/dental-os-chat-rescue/SKILL.md drafted (140 lines, quick_validate ok). References still to write:
  table.md, pitfalls.md, commands.md (with sample output), request-2026-12-09.md (the user's request word for word).
- Read 09.12 from the 04.12 package (content to reuse, check against the full history first): 06-uroky.md (22 lessons),
  04-baza-znan.md (audit numbers, rounds per stage, technical facts, decisions table 4.8, user's facts 4.9),
  07-vidkryti-pytannia.md (Л-1…Л-8 with options, stage questions, what was not run, next steps).
- 21:57 UTC: verified on the real repo: root tests (run/root-main-a2b0697.log: 7 files, 126 passed, 1 skipped);
  mutants runner (skills/dental-os-stage-gate/scripts/mutants_runner.py + references/mutants-example.py: K0 SURVIVED,
  A1 killed; rescue/mut_demo/log.jsonl); phantom outputs with main (casefix/out_main, 11 files).
- FINDING for the ct-module skill: (1) the platform generator make_module_fixtures.py now has ct_pulp and ct_variants
  (borrowed, no_plane, third_molars, pulp/*): the 04.12 ct_fixtures.py does not make them -> new
  skills/dental-os-ct-module/scripts/ct_fixtures.py runs every ct_* step of the generator and warns about committed
  dental-ct fixtures it did not make; phantom_outputs.sh (was gen.sh); outputs_compare.py (merged, handles missing
  files, --by-key, --show N). (2) research/fusion.json and planner_scan_frame.json regenerated at main differ from the
  committed fixtures in the 4th decimal of the per-tooth transforms (145 of 1991 leaves) -> environment or
  nondeterminism; background job is generating out_a and out_b (casefix/gen_a.log, gen_b.log ends with BOTH_DONE)
  to see whether two runs here agree.
