# Evidence that lived only in chats

What a gate record, an audit step or a review of this package cites, and what until 2026-12-09
was kept only in the development chat, in the audit chat or in the session's cache. Nothing here
is code of the module: no test imports or runs these files, and `package_sha256` does not cover
them. The texts are as they were found; only what the list below names was left out.

| Path | What it is | Where it came from | Cited by |
|---|---|---|---|
| `audit-2026-11-18/` | The auditor's evidence: `README.md` (Ukrainian), 17 scripts of his experiments and deliberate breaks, the journals of his four runs (65 breaks: 60 caught, 5 not) | The archive `audit-evidence-dental-tmj-mri-2026-11-18.zip` (36 730 bytes, sha256 `f0c76ed41498c89a6a4c3effab4d42701fb5c5a5b044cbf2545fbc58beb48313`), attached to the audit chat and to the development chat on 2026-11-18 | `docs/gates/audit-2026-11-18.md`; the project notes `claude/audit-dental-tmj-mri-2026-11-18*.md`; the entries `P01` … `H66` of `tests/mutation/safeguards.py` |
| `review-prompts/` | The prompts given to the agents that reviewed the code or checked sources: the three reviews of stage 0 and stage 1 (03, 05, 06, 07), the brief and the eight prompts of the review of 2026-11-18 (08 … 16; 13 … 16 restarted a reviewer that had stopped at a rate limit), three source checks (01, 02, 04) | The inputs of the tool calls in the history of the development chat, read on 2026-12-09 | `docs/gates/stage-0.md`, `docs/gates/stage-1.md`, `docs/gates/review-2026-11-18.md`, `docs/literature-check-2026-10-30.md`, `docs/data-licenses.md` |
| `project-note-2026-11-25.uk.md` | The project note `claude/tmj-mri.md` as it stood from 2026-11-25 to 2026-12-09 (Ukrainian, 57 619 characters): the state of every stage, the steps of the audit, the readings of the decisions, the open questions. The note in the project was shortened on 2026-12-09 and points here | The project «Dental diagnostic and treatment planning OS» | — (history; the gate records are the state) |
| `session-2026-12-09/inventory.uk.md` | What the development chat and its session held on 2026-12-09, whether it was already kept, and where it went (Ukrainian) | The rescue of that day | this file |
| `session-2026-12-09/cache-files.sha256.txt` | Every file of the session's cache: sha256, size, path | the same | the inventory |
| `session-2026-12-09/inputs-vs-attachments.txt` | The user's four attachments compared with their copies in `docs/inputs/`: identical | the same | `docs/inputs/` (the header of each copy calls it verbatim) |
| `session-2026-12-09/skill-commands-run.txt` | Every command the skills of `skills/dental-os-*` name, run on 2026-12-09, with its exit code and the end of its output (the first `find` of the handover skill, which ended with 1 on unreadable folders, was replaced by the form after it). The scripts are those of that day; they were corrected on 2026-12-10 | the same | `.claude/skills/tmj-module/references/commands.md` |
| `session-2026-12-09/skill-check-2026-12-10.md` | The skills read twice by an agent that had only their folders: what it found, what was changed, the commands run with the corrected scripts, what was not run | The end of the same rescue, 2026-12-10 | `docs/gates/audit-2026-11-18.md`, the last section |
| `session-2026-12-09/skill-check-round-1.prompt.txt`, `skill-check-round-1.report.md`, `skill-check-round-2.prompt.txt`, `skill-check-round-2.report.md` | The prompt given to each of the two agents and the report it handed back, as the session's records held them | the same | `skill-check-2026-12-10.md` |
| `session-2026-12-09/skill-commands-run-2026-12-10.txt` | The light commands of the corrected skills with their exit codes | the same | `skill-check-2026-12-10.md` |
| `session-2026-12-09/decisions-vs-history-2026-12-10.txt` | The user's eight decision messages of 2026-11-05 (evening) … 2026-11-10, read from the chat history on 2026-12-10, compared with their copies in `docs/inputs/`: six identical; two had the same words in another layout and were restored | the same | `docs/gates/audit-2026-11-18.md`, the last section; the headers of `docs/inputs/decisions-2026-11-05b.md` and `decisions-2026-11-08d.md` |
| `session-2026-12-09/patch-archive-vs-main.txt` | The last patch archive compared with the commits on `main` | the same | `docs/gates/audit-2026-11-18.md`, step 1 |
| `session-2026-12-09/mutation-run-2026-12-09.txt` | The console output of the whole mutation set run on 2026-12-09 (`tests/mutation/run.py`, its journal written outside the repository with `--journal`): the baseline, one line for each of the 611 breaks, the total — caught 610 of 611, open 1. The rows of that journal equal those of `tests/mutation/journal.jsonl` | The session's cache, lifted on 2026-12-10 | `docs/gates/audit-2026-11-18.md`, the checks of 2026-12-09 |
| `session-2026-12-10/compare-notes.md` | The working notes of the comparison of the answers document (Claude Docs, revision 56) with the module, as written on 2026-12-10 while reading: each of «Уточнення 4» … «Уточнення 11» against its chat message, its decision record and the code, then the code checks and the corrections of the second pass. Where the notes and the record differ, the record is right | The session's cache, lifted on 2026-12-11 | `docs/answers-vs-module-2026-12-10.uk.md`, section 5 |
| `session-2026-12-10/count_rows.py`, `count-rows-output.txt` | The program that counts the rows of that record by verdict, and its output: 135 rows — 90 the same, 10 the same but recorded as our reading or as a proposal, 30 where the module differs or lacks the rule, 5 outside the package or for the future; the rows of each question | Written on 2026-12-11 from the program the session ran inline on 2026-12-10; run on the committed record | the summary of the record; `docs/gates/audit-2026-11-18.md`, the paragraph of the comparison |
| `session-2026-12-10/early_diff.py`, `early-diff-output.txt` | The program that compares, sentence by sentence, the part of the document before «Уточнення 4» with `docs/inputs/answers-2026-11-03.md`, and its output: of 549 sentences 526 stand the same in the same order; the others are cross-references to the later sections and traces of the export | The program as run on 2026-12-10, from the session's cache; the output of its run of 2026-12-11 | the record, section 4 |
| `session-2026-12-10/checks-main-a54757c.txt` | The log of the checks before the commit of the comparison (`5b66892`): the package's tests, `tmjmri rules-check`, the lock, the guard, the repository's tests | The session's cache, lifted on 2026-12-11 | `docs/gates/audit-2026-11-18.md`, the paragraph of the comparison |

Since 2026-12-10 the skill of this module lies in `.claude/skills/tmj-module/` (until then
`skills/dental-os-tmj-mri/`); the records above name the paths of their day. The handoff package of
the development chat (2026-12-04) is unpacked in the root `docs/handoff/dental-tmj-mri/`; its
`MANIFEST.md` maps every file of the package to its place in the repository. The two Claude Docs
documents of the module, as exported on 2026-12-10, are in `docs/inputs/`
(`answers-claude-docs-rev56-2026-12-10.md`, `plan-claude-docs-rev12-2026-12-10.md`). The first of them was
compared with the module on 2026-12-10: `docs/answers-vs-module-2026-12-10.uk.md`. The working files of
the lifts of 10 and 11 December are in `docs/handoff/dental-tmj-mri/lift-2026-12-10/` and
`lift-2026-12-11/` of the repository's root.

## What is not here, and why

- **Two scripts of the auditor's evidence**, `scripts/exp_phi_make.py` and
  `scripts/exp_phi_nested.py` (2 979 and 2 591 bytes). They build synthetic studies with planted
  identifiers; the names and dates they plant are made up, but they do not follow the repository's
  rule for synthetic values (a word prefix and the years 2090-2099, root `CLAUDE.md`, rule 4). They
  stay in the archive, which the user holds. `exp_quarantine.py`, which follows the rule, is here.
- **The reports of the reviewers.** The history of a chat keeps what a tool was asked, not what
  it answered. Their findings are in the gate records: `docs/gates/review-2026-11-18.md` one by
  one, `docs/gates/stage-1.md` for the reviews of 2026-11-01 and 2026-11-05.
- **The thirteen problems of the second review of 2026-11-01, one by one.** They were a tool
  result and were written down only as five problems «and smaller ones»; the search of 2026-12-09
  through the whole history found no other record.
- **The archives of the development chat** (`dental-tmj-mri-stage0.zip`, `-stage1.zip`, eleven
  `tmj-patches-*.zip`): their content is on `main` (`session-2026-12-09/patch-archive-vs-main.txt`),
  and no archive enters git (`docs/architecture.md`, Data and weights).
