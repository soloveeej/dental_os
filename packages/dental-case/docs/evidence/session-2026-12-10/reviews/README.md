# The independent reviews of dental-case: what each reviewer was asked and what it answered

Saved on 10.12.2026 from the development chat's session, `main` @ `bc268aa`. Every review was made by a separate
agent that had not seen the code being written; the author checked each finding by its own reproduction before
fixing it. The findings and what was done about each are in `../../../decisions.md` (the section named in the last
column) and in the gate records (`../../../gates/`); this folder keeps the reviewers' tasks and, where the session
still had them, their reports word for word. Nothing here was edited; a final newline was added where a file had none.

A report is "not kept" when it lived only in the session's memory of that day: the history of a chat keeps what a
tool was asked, never what it answered, and those reports were not written to a file. Their findings survive only as
the decisions record them.

| Round | Task given to the agent | Report | Findings and fixes in `decisions.md` |
| --- | --- | --- | --- |
| Phase 1a, review | `prompts-from-history/turn_005_246.md` | not kept | `../../../gates/phase-1a.md` |
| Phase 1a, re-check (the same agent, by message) | `prompts-from-history/turn_005_329_sendmessage.md` | not kept | `../../../gates/phase-1a.md` |
| Phase 1b, review | `prompts-from-history/turn_011_097.md` | not kept | "2026-11-25 — phase 1b: the independent review and its fixes" |
| Phase 1b, re-check (the same agent, by message) | `prompts-from-history/turn_011_186_sendmessage.md` | not kept | the same section; `../../../gates/phase-1b.md` |
| Phase 2, review | `prompts-from-history/turn_015_312.md` | not kept | "2026-12-01 — phase 2: the independent review of steps 3-5 and its fixes" |
| Phase 2, re-check | `prompts-from-history/turn_015_543.md` | not kept | "… phase 2: the re-check of the fixes …" |
| Phase 2, second re-check | `prompts-from-history/turn_015_784.md` | not kept | "… phase 2: the second re-check and what it found" |
| Phase 2, check of the second re-check's fixes | `prompts-from-history/turn_015_869.md`, which names `prompts-from-history/home__claude__work__recheck3_prompt.md` | not kept | "… phase 2: the check of the second re-check's fixes" |
| Phase 2, two more rounds with that agent, by message | `prompts-from-history/turn_015_963_sendmessage.md`, `turn_015_994_sendmessage.md` | not kept | "… the re-check of Д-34…Д-40", "… the targeted re-check of Д-41…Д-44" |
| Phase 3, review | `prompts-from-history/turn_015_1637.md` | not kept | "2026-12-01 — phase 3: the independent review and its fixes" |
| Phase 3, re-check | `prompts-from-history/turn_015_1908.md` | not kept | "2026-12-01 — phase 3: the re-check of the review's fixes" |
| Phase 4, review (R4) | not kept: the work of 01.12 20:34 – 02.12 04:27 is absent from the chat's history | not kept | "2026-12-02 — phase 4: the first run of the breakages, the independent review and its fixes" |
| Phase 4, re-check (RC4) | `recheck_prompt.md` | not kept | "2026-12-04 — phase 4: the re-check of the review's fixes" |
| Phase 5, framework and lens 1, review (R5) | `review5_prompt.md` (as sent: `prompts-from-history/turn_018_861.md`) | `review5_report.md` | "… phase 5: the independent review of the framework and lens 1 (R5-01…R5-20)" |
| Lens 1, re-check (RC5) | `prompts-from-history/tmp__recheck5_scratch__PROMPT.md` | `recheck5_report.md` | "… the independent re-check of the fixes (RC5-01…RC5-16)" |
| Lens 2, review (R5A) | `review5a_prompt.md` | `review5a.md` | "… the independent review of lens 2 (R5A-01…R5A-15)" |
| Lens 2, re-check (RC5A) | `recheck5a_prompt.md` | `recheck5a.md` | "… the independent re-check of lens 2's fixes (RC5A-01…RC5A-08)" |
| Lens 2, third check (RC5B) | `recheck5b_prompt.md` | `recheck5b.md` | "… a third check of lens 2's fixes (RC5B-01…RC5B-05)" |
| Lens 3, review (R5C) | `review5c_prompt.md` (as sent: `prompts-from-history/turn_018_2293.md`) | `review5c.md` | "… the independent review of lens 3 (R5C-01…R5C-14)" |
| Lens 3, re-check (RC5C) | `recheck5c_prompt.md` | `recheck5c.md` | "… the independent re-check of lens 3's fixes (RC5C-01…RC5C-09)" |
| Lens 3, third check (RC5D) | `check5d_prompt.md` (its base: `check5d_prompt_base.md`) | `check5d.md` | "… a third check of lens 3's fixes (RC5D-01…RC5D-08)" |
| Lens 4, review (R5E) | `review5e_prompt.md` | `review5e.md` | "… lens 4, implantology and augmentation …" |
| Lens 4, re-check (RC5E) | `recheck5e_prompt.md` | `recheck5e.md` | the same section |
| Lens 5, review (R5F) | `prompts-from-history/turn_018_3164.md` | `review_R5F.md` | "2026-12-06 — phase 5: lens 5, prosthodontics …" |
| Lens 5, re-check (RC5F) | `prompts-from-history/turn_018_3234.md` | `recheck_RC5F.md` | the same section |
| Lens 5, third check (RC5G) | `prompts-from-history/turn_018_3276.md` | `check3_RC5G.md` | the same section |
| Lens 6, review (R6) | `review6_prompt.md` | `review_R6.md` | "2026-12-06 — phase 5: lens 6, endodontics and restorative dentistry …" |
| Lens 6, re-check (RC6) | `recheck6_prompt.md` | `recheck_RC6.md` | the same section |
| Lens 6, third check (RC6C) | `check6c_prompt.md` | `check3_RC6C.md` | the same section |
| Lens 7, review (R7) | `prompts-from-history/turn_018_4151.md` | not kept | "2026-12-06 — phase 5: lens 7, oral surgery …" |
| Lens 7, re-check (RC7) | `prompts-from-history/turn_018_4210.md` | not kept: the findings were written down from the session's summary, without their severities | the same section (Д-264…Д-267) |
| Lens 7, third check (RC7C) | `check7c_prompt.md` | `check3_RC7C.md` | the same section (Д-268…Д-271) |

The other files of `prompts-from-history/` are the short calls that only named a prompt file (`turn_018_1161.md`,
`turn_018_1722.md` and the like) and two earlier re-check prompts of phase 2 written to a file
(`home__claude__work__recheck_prompt.md`, `home__claude__work__recheck2_prompt.md`). A prompt names the paths of
its day (`/tmp/review5`, `/home/claude/dental_os`): they are the session's, gone since.

The lesson of the two reports not kept (lens 7): a reviewer's report is written to a file the moment it arrives -
`skills/dental-os-independent-review` says how.
