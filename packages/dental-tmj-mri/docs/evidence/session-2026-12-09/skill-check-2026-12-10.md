# The skills checked by agents without the chat's context (2026-12-10)

Step 4 of the user's request of 2026-12-09 (verbatim in
`skills/dental-os-handover/references/request-2026-12-09.md`): give the skills to a separate agent
that has no context of the chat, let it name the first five actions in a new chat, where the state
lies and what it lacks; complete the skills and repeat.

This record belongs to `session-2026-12-09/`: it is the end of the same piece of work, which ran
past midnight.

## How it was done

- The three skill folders (`skills/dental-os-tmj-mri`, `skills/dental-os-independent-review`,
  `skills/dental-os-handover`) were copied into the session's scratch folder. A `general-purpose`
  agent, not a fork of the chat, was told to read only that copy, to run nothing, and to answer
  five groups of questions: the first five actions for each skill's own calling words, where the
  state lies, what it lacks, twelve requirements for `SKILL.md`, and a reading of every script.
  The prompt is kept in `skills/dental-os-handover/references/checker-prompt.md`.
- The agent's report is a tool result: the history of the chat does not keep it. The two reports
  and the prompts as sent were taken from the session's own records
  (`skills/dental-os-handover/scripts/agent_reports.py`) and lie beside this file:
  `skill-check-round-1.prompt.txt`, `skill-check-round-1.report.md`, `skill-check-round-2.prompt.txt`,
  `skill-check-round-2.report.md`. The line numbers in a report are those of the copy it read.

| Round | Copy read | Time | Blockers | Majors | Minors |
|---|---|---|---|---|---|
| 1 | the working tree of 2026-12-09, 23:19, shortly before `a67450f` (five outputs in `commands.md` were still placeholders, the stamps named `a2b0697`) | 27 min | 0 | 23 | 54 |
| 2 | the working tree that became `e9f2e43` | 20 min | 0 | 12 | 51 |

## Round 1: the majors and what was done (`root:` `e9f2e43`)

| # | What a new chat would lack or get wrong | What was done |
|---|---|---|
| 1 | `checks.sh tests`, `root`, `stale`, `only`, `mutation` ended in `\| tail` and exited 0 on red tests; `env` hid a failed `uv sync` | each check now exits with the status of the command it runs and prints that command; shown by a run that exits 5 |
| 2 | `checks.sh gate` lost a failed `rules-check` (`\|\|` saw the status of `tail`) | the status is taken from the command itself |
| 3 | the push stood in the same line as the rebase, before the repository tests that must follow a rebase onto other commits | the cycle fetches, lists the others' commits, rebases, runs the repository tests, then pushes |
| 4 | no tool or command for attaching the repository, and no word on what a dry run proves | the session's tool is named; the dry run is said to show access only |
| 5 | the scripts are called by their path in the repository, and nothing said which copy of a skill is in force | each `SKILL.md` says: the copy in `main`; without the folder in the clone, the files of the skill itself |
| 6 | Project notes are read and written with a tool that was not named, and nothing covered a chat outside the Project | `Projects`, `project_read`, `project_write` named; what to tell the user when the tool is absent |
| 7 | five outputs in `commands.md` were placeholders | already filled before `a67450f`; all outputs taken again with the corrected scripts |
| 8 | after the first message of a new chat: go on, or wait? does "continue" lift a gate stop? | a step says to go on in the same turn; the rules say what "continue" allows after a gate record and what it does not |
| 9 | "generate the examples again" had no command; the platform's copies had no instructions; nothing said when a schema or glossary version grows | the command (run: it reproduces the eight committed files); `workflows.md`, section 7 — no written rule for schema and glossary versions was found, and the section says so |
| 10 | the module's cycle never named the independent review | step 5 of the cycle; the rule is cited from `docs/open-questions.uk.md`, section 8 |
| 11 | the review skill began inside a working session: no repository, rules or environment | its first step sends a new chat to the module skill's first actions, or to the root `CLAUDE.md` for another package |
| 12 | the package to review was a placeholder with no rule for choosing it | the package the chat works on; else one question |
| 13 | "the commit of the last review" had two meanings | one: the commit the reviewers worked on, which the review record names (`a96e7d5` for the review of 2026-11-18; the scope commands were run from it) |
| 14 | no tool or parameters for launching the reviewers | `Agent`, `general-purpose`, not a fork, all in one turn; the parameters of 2026-11-18 are quoted from the history |
| 15 | the brief sent reviewers to the developer's Python by its path: the tests that need `dcm2niix` would skip | the brief puts the developer's `.venv/bin` on PATH; tried in a reviewer's clone |
| 16 | re-running the reviewers' scripts against the fixed tree had no command | the brief now asks for scripts without a clone path, with a last line `VERDICT`, and `breaks` in the name of a script that breaks a line; the loop is in `prompt-templates.md`, section 4, and was run on one synthetic scenario |
| 17 | a brand-new chat with nothing to rescue was not covered | the handover skill says to say so and offers to update the skills |
| 18 | the search for clones stopped five folders deep and missed the session's scratch folder | a search without that limit; it lists the reviewers' clones too |
| 19 | sending a file and showing a skill had no tool named | named, with the other tools of the session, in `session-cache-map.md`, section 4 |
| 20 | "update the skill if it exists" did not say where to look or which copy wins; the condition "if the repository's rules allow" was dropped | `ls skills/` and the session's list of skills; the source in `skills/` is the one to change; the rule is cited (`docs/architecture.md`, Skills) |
| 21 | `prose_digest.py` dropped every short line in Latin letters, in the user's turns too | nothing is left out unless asked, and never from a turn of the user |
| 22 | the digest was piped through `cut -c1-800`, which shortens long paragraphs | removed |
| 23 | for a package other than the MRI module the review skill names no concrete commands | left as pointers to the root `CLAUDE.md`, rules 1 and 9: inside a package its own rules win |

Of the 54 minors, fixed: the description of the module skill tied to the module; paths in
`SKILL.md` given one base; letters of a new review that repeat old finding ids; `work/out`;
`held` / `FAILED` spelled one way; a reviewer's clone could push into the developer's tree (its
remote is removed now); the folder check of `prepare_review.sh` passed for a folder whose parent
did not exist yet; `note_edit.py` applied the pairs one after another; `history_store.py` mixed
the turns of two chats and could replace a stored turn by a shorter one; `tool_calls.py` wrote into
the current folder and ended in a traceback without its argument; `compare_copies.py` and a
byte-order mark or Windows line ends; `cache_inventory.py` and an absent folder; `pack_skill.py`
wrote over an existing file and into a clone; state in `SKILL.md` (a date range, a depth of a
fetch, "never run on real data"); `JMA`, `NMI` and the QA sheet undefined; ids that look alike
(`А-1` and `A-01`, `H6` and `H66`, `P1-02` and `P12`); the 1985 paper of Pullinger et al. missing
from the list of sources; two CLI commands missing from the list in `commands.md`.

Left as they are, with the reason:
- `weak_catches.py` executes `safeguards.py` to read its list (the set is plain data; a failure
  is reported, not hidden);
- the history marks the end of a tool call with words that a written file can contain too:
  `tool_calls.py` warns when a call has text outside its parameters, and its header says so;
- `tool_calls.py files` gives a file as first written; it now counts the later `Edit` calls;
- write access to the Project cannot be tested without writing: the skill says to write the first
  note early and read it back.

## Round 2: the majors and what was done (the `root:` commit "the skills after their second check", next before this record)

The second agent found no fault that made a script lie; its majors are cases the skills did not
cover.

| # | What a new chat would lack | What was done |
|---|---|---|
| 1 | a bare "continue" had three answers and no order among them | the module skill gives the order for a new chat (what the note names as possible without decisions, then the list of `workflows.md`, section 3) and says a new stage is opened only after a gate stop in the same chat |
| 2 | the platform's copies: no command, no word on one push or two | `workflows.md`, section 7: the copy commands (run: the four files are already byte-equal, nothing changed), the two `sha256` fields to set, two commits and one push; the practice for schema versions is read from the history |
| 3 | no `Projects` tool: only the module's note had a fallback, and only one cause was named | `workflows.md`, section 8: both causes, the read-only mirror of the notes found in this session (`/mnt/project/`), where the base commit, the audit steps and the decisions are found in the repository, and the three rules for notes as a dated snapshot |
| 4 | cohort import: on which machine, and how its evidence returns | `workflows.md`, section 6, now cites ADR-0009, item 11; what the documents do not say is named as a question for the user before the first import |
| 5 | the review skill's first step depended on the package, which the second step names | reordered: the repository and the root rules first, then the package, then its state and environment |
| 6 | no fallback for a session without an agent tool | the skill says to stop: a review by the chat that wrote the code is not independent |
| 7 | a package without a mutation set, outside `packages/`, or with its own environment | named: a fix still needs a test, the record says there is no set; paths and commands from the package's README |
| 8 | a brand-new chat: "offer to update the skills" had no steps | the handover skill offers one thing, packing the skills from `main` again, and waits |
| 9 | the search for clones stayed on one filesystem | it now crosses mounts (run: 0.9 s, the same clones found) |
| 10 | the session keeps tool results, yet the skill called them lost and no script read them | results of past sessions are lost, those of the present one are not: `agent_reports.py` saves each agent's prompt and report (run on this session: the two reports above), and the inventory now takes the session's own records |
| 11 | which request applies when the words of the 2026-12-04 request call the skill | the top of the skill maps the calling words to the two requests |
| 12 | `history_store.py` could take a page shown again inside another output (numbered lines) as a longer, better copy of a turn | only a text that begins with the page's own header is taken |

Minors fixed: a way to compare an attached skill with `main`; the clone that is already in the
session; which records to read first; how long `tests` and `root` take; a rebase conflict; where
`local_path` must lie; the format of the pairs file; the code of a new question; what makes a broad
catch weak; `technical gate`, `needs checking`, data card and model card in the glossary; the header
of `checks.sh` (what exit 0 does not say, which checks rewrite the journal); `state.sh` and a
missing folder; `weak_catches.py` prints why a break is open; `note_edit.py` and a file that is not
JSON; `prepare_review.sh` and a shallow clone; letters that collide with other codes; the
inventory writes its list itself, skips clones and hidden folders (the session keeps its own
tokens there) and no longer lists its own output; empty inputs of `tool_calls.py`,
`prose_digest.py`, `compare_copies.py`; `xargs -r` for the guard; the sentence on the length of
the report added to the prompt template.

Left as they are: GPU runs have no workflow in the skill (none has been run; root `CLAUDE.md`,
rule 7); the review skill is concrete only for the MRI module; `state.sh` reads the first `vN.M`
of the clinical definitions as their version; the names of the session's tools are those of this
session and may differ in another.

## Commands run on 2026-12-10 with the corrected scripts

Long runs:

| Command | Result |
|---|---|
| `checks.sh env` | `uv sync --locked` and the system's Playwright put back; `dcm2niix`, `tesseract`, `node` found; exit 0; `uv.lock` unchanged |
| `checks.sh tests` | 656 passed in 150 s; exit 0 |
| `checks.sh tests -k no_such_test_name_xyz` | 656 deselected; exit 5 (the status of pytest reaches the caller) |
| `checks.sh gate` | `rules-check` (sha256 `2867381774d3…c84b`), `uv lock --check`, the guard on the package's 212 files; exit 0 |
| `checks.sh only P11 adr22-52 --journal <copy outside the repository>` | baseline 139 s; both caught; caught 610 of 611, open 1; exit 0 |
| `checks.sh stale --journal <the same copy>` | nothing to run; exit 0 |
| `checks.sh root` (three times: on the changed tree, before the commit, after the rebase onto `3fe69c5`) | 126 passed, 1 skipped (`tests/test_seg_photo_contract.py`: dental-photo has no environment); exit 0 |
| `tmjmri examples --out <a folder outside the clone>`, then `diff -rq` with `examples/` | the same eight files; exit 0 |

The whole mutation set was not run again on this day: the code of the package has not changed
since the run of 2026-12-09 (caught 610 of 611, open `P12`).

The light commands of the three skills, each with its exit code, are in
`skill-commands-run-2026-12-10.txt` beside this file. The refusals were tried too: `note_edit.py`
(a pair that matches twice, two pairs on one place, an empty `old`), `prepare_review.sh` (a folder
inside the repository, the repository itself, a letter that exists), `pack_skill.py` (a folder
inside a clone, a file that exists), `compare_copies.py` (a row without a tab, a file that is not
text, a missing file), `history_store.py` (a chat that is not there). `pack_skill.py` run twice
gives the same bytes.

## Not run

- The reviewers' own scripts of 2026-11-18 against the developer's tree: their folders did not
  outlive that session. The loop was run on one synthetic scenario.
- `packages/dental-case/scripts/make_module_fixtures.py`: named in `workflows.md`, section 7, as
  the platform's own way to refresh its copies; this chat never ran it.
- The commands of the module that the tests hold (`inventory`, `phi-audit`, `convert`, `report`,
  `review-page`, `review-apply`, `review-verify`, `key-images`, `localize`, `dataset lint`,
  `import`, `verify`, `cloud-init`, `export`) were not run by hand.
- An independent review itself was not started: `git log a96e7d5..HEAD -- packages/dental-tmj-mri`
  lists thirteen commits made after the commit the reviewers of 2026-11-18 worked on (steps 7 to 9
  of the audit, the fixes of that review, section 10 of the audit, the documents of 2026-12-09).
  No ADR was added among them. Whether they get a review is the user's decision.
