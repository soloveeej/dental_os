"""Append the record of 2026-12-09 to the audit gate record and correct one sentence of the review record.
Usage: python3 -I gate_section.py "<mutation result>" "<repository tests result>" "<commit the checks ran on>"
"""
import sys
from pathlib import Path
mut, root, commit = sys.argv[1:4]
PKG = Path('/home/claude/dental_os/packages/dental-tmj-mri')

def once(text, old, new, where):
    assert text.count(old) == 1, (where, old[:60], text.count(old)); return text.replace(old, new)

a = PKG / 'docs/gates/audit-2026-11-18.md'
s = a.read_text(encoding='utf-8').rstrip('\n') + f"""

## After the passes: what lived only in the development chat (2026-12-09)

No code of the package changed on this day. The development chat was read from its first turn
(its history keeps the text and the inputs of the tool calls, not their results) and the cache of
its session was listed. What a record of this package cites and what was kept nowhere else went
into `docs/evidence/`; its `README.md` says what each file is and what was left out, and why.

| Item of section 10 | What was done | Evidence | Status |
|---|---|---|---|
| 4 — the breaks and experiments of the auditor | His archive unpacked: his README, 17 scripts, the journals of his four runs. Two scripts that plant made-up names and dates outside the repository's rule for synthetic values (`exp_phi_make.py`, `exp_phi_nested.py`) stay in the archive | `docs/evidence/audit-2026-11-18/` | **Kept**; two files outside git |
| 5 — the scenario scripts of the reviewers | The prompts given to the reviewers of 2026-10-30, 2026-11-01 (two), 2026-11-05 and 2026-11-18 (the brief and eight prompts) recovered from the history. Their reports and their scripts were tool results and working files of sessions that no longer exist: the working files of the review of 2026-11-18 were not in the cache. No turn of the chat holds the thirteen problems of the second review of 2026-11-01 | `docs/evidence/review-prompts/` | **Prompts kept; reports lost** |
| 6 — statements of the development chat that are in no document | The chat read whole. Eleven of the user's messages could not be read again that day (the hourly limit of the history tool): the decisions of 2026-11-05 (evening) … 2026-11-10 and three short ones; the verbatim copies made on their days are in `docs/inputs/`. What the chat and the cache held, and where each thing is kept | `docs/evidence/session-2026-12-09/inventory.uk.md` | **Done**, with that limit |
| 7 — the answers document against `docs/inputs/` | The user's four attachments (the prompt, the answers of 2026-10-29, the decisions of 2026-10-31, the answers as of 2026-11-03) compared with their copies: identical. The Claude Docs documents themselves were not opened | `docs/evidence/session-2026-12-09/inputs-vs-attachments.txt` | **Attachments done**; the live documents not compared |
| Step 1 — the patch archives of the development chat | The last archive compared with `main`: eleven of twelve patch ids equal, the twelfth carries the PNG files; the tree of the package at `a566fd5` is the tree the auditor recorded | `docs/evidence/session-2026-12-09/patch-archive-vs-main.txt` | **Done** |

What waits for the clinician is now also in Ukrainian in `docs/open-questions.uk.md` (Л-1 … Л-7,
А-1 … А-3, the thirteen questions of the review, what else waits for his word, the lawyer's
questions, the next steps). An answered question leaves that file in the commit that applies the
answer. Nothing of it was decided or started on this day.

Checks of 2026-12-09 on `main @ {commit}` with these documents in the working tree: the package's
tests — 656 passed (`uv run --no-sync pytest packages/dental-tmj-mri/tests`; run as
`.venv/bin/python -m pytest`, without the environment's `bin` on the PATH, 640 pass and the 16 that
need the `dcm2niix` binary skip); the mutation set run whole, its journal written outside the
repository (`--journal`) — {mut}; the repository's tests — {root}; `tmjmri rules-check`,
`uv lock --check` and the privacy guard on the package — exit 0.
"""
a.write_text(s, encoding='utf-8')

r = PKG / 'docs/gates/review-2026-11-18.md'
t = r.read_text(encoding='utf-8')
t = once(t, "The reports, the scripts and their outputs are\nkept with the session's records, outside the repository (they hold no patient data, but they are\nworking files).",
         "The reports, the scripts and their outputs were\nkept with the session's records, outside the repository (they held no patient data, but they were\nworking files); they did not outlive that session (not found on 2026-12-09). The brief and the\nprompts of the reviewers were recovered from the chat history: `docs/evidence/review-prompts/`.", 'review')
r.write_text(t, encoding='utf-8')
print('ok')
