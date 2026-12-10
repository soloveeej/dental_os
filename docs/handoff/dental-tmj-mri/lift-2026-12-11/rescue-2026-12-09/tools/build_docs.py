"""Write the index of the evidence folder, the open questions in Ukrainian and the two pointers in the package."""
from pathlib import Path

S = Path('/tmp/claude-0/-home-claude/b6ec9c8d-1b6d-562c-9d57-a2c65995a0bf/scratchpad')
PKG = Path('/home/claude/dental_os/packages/dental-tmj-mri')
EV = PKG / 'docs' / 'evidence'

def once(text, old, new, where):
    assert text.count(old) == 1, (where, old[:70], text.count(old))
    return text.replace(old, new)

# --- the record of the check of the patch archive
(EV / 'session-2026-12-09' / 'patch-archive-vs-main.txt').write_text("""\
Check of 2026-12-09: is the last patch archive of the development chat the code on main?

archive: tmj-patches-2026-11-13b.zip, 1113779 bytes,
         sha256 cc35d68d79bca419b5a497981bf937e17d197cfcaba6f154fd161fd18b48da74 (12 patches)
commits: 948070a^..a566fd5 on main (12 commits, applied on 2026-11-17)

git patch-id --stable of each patch against `git show` of its commit:
 1 same 948070a  Stage 1: decisions of 2026-11-06 (ADR-0013)
 2 same 39e612e  Stage 1: decisions of 2026-11-08 (ADR-0014)
 3 same 9e627b3  Stage 1: decisions of 2026-11-08, evening (ADR-0015)
 4 same a17b13a  Stage 1: decisions of 2026-11-08, 22:05 (ADR-0016)
 5 same 844219e  Stage 1: decisions of 2026-11-08, 23:19 (ADR-0017)
 6 same e26e786  Stage 1: decisions of 2026-11-09 (ADR-0018)
 7 same 3597505  Stage 1: decisions of 2026-11-10 (ADR-0019)
 8 same 19f9004  Stage R: report generator and glossary (ADR-0020)
 9 same 409f9d6  Stage R: decisions of 2026-11-12 (ADR-0021)
10 same ac04e23  Stage R: review page and audit log (ADR-0022)
11 DIFF 6b02c75  Stage R: key images (ADR-0023) - the patch that carries the four PNG files
12 same a566fd5  Stage R: key images from enhanced MR images (ADR-0024)

tree of packages/dental-tmj-mri at a566fd5: 9167c3940ad3c70e0daa7b2f5b1d8f6bb081c1c7
- the tree the auditor recorded for the twelve patches applied (docs/evidence/audit-2026-11-18/README.md).
So the content of the archive is on main; the id of patch 11 differs only in how the binary files are written.
The eleven older archives and the two stage archives are earlier states of the same series.
""", encoding='utf-8')

# --- docs/evidence/README.md
(EV / 'README.md').write_text("""\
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
| `session-2026-12-09/patch-archive-vs-main.txt` | The last patch archive compared with the commits on `main` | the same | `docs/gates/audit-2026-11-18.md`, step 1 |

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
""", encoding='utf-8')

# --- docs/open-questions.uk.md from the extraction of 2026-12-04, block 7
q = (S / 'tmj-mri-paket-2026-12-04/07-vidkryti-pytannia.md').read_text(encoding='utf-8')
q = once(q, "# 7. ВІДКРИТІ ПИТАННЯ І НАСТУПНІ КРОКИ\n\nСтан на 04.12.2026; з 25.11 нічого не змінилося. Відповідь на будь-яке питання — номер і літера. До відповіді модуль поводиться так, як написано в рядку «Зараз».",
         "# Відкриті питання до лікаря і наступні кроки — модуль МРТ СНЩС\n\n"
         "Знімок на 09.12.2026; пакет не змінювався з 25.11.2026 (`5bf9c96`). Правду кажуть файли: стан кроків — `docs/gates/`, "
         "реєстр припущень — `docs/assumptions.md`, параметри — `src/tmjmri/rules/tmj_rules.yaml`. Тут ті самі питання українською, "
         "щоб на них можна було відповісти номером і літерою. Закрите питання звідси прибирають у тому ж коміті, що вносить відповідь.\n\n"
         "Відповідь на будь-яке питання — номер і літера. До відповіді модуль поводиться так, як написано в рядку «Зараз».", 'q-head')
q = once(q, "## 7.2 Питання А-1…А-3 (25.11, дослівно з нотатки)", "## 7.2 Питання А-1…А-3 (25.11)", 'q-72')
q = once(q, "## 7.3 13 питань незалежного огляду 18.11 (дослівно з нотатки; англійською — `docs/gates/review-2026-11-18.md`, останній розділ)",
         "## 7.3 13 питань незалежного огляду 18.11 (англійською — `docs/gates/review-2026-11-18.md`, останній розділ)", 'q-73')
q = once(q, "→ ADR, реєстр, тести (скіл `tmj-clinician-decisions`).", "→ ADR, реєстр, тести.", 'q-skill1')
q = once(q, "→ перша когорта (скіл `tmj-cohort-import`):", "→ перша когорта:", 'q-skill2')
for old in ("## 7.1 ", "## 7.2 ", "## 7.3 ", "## 7.4 ", "## 7.5 ", "## 7.6 ", "## 7.7 ", "## 7.8 "):
    q = once(q, old, "## " + old[5] + ". ", 'q-num')
(PKG / 'docs' / 'open-questions.uk.md').write_text(q, encoding='utf-8')

# --- README: the layout names the two new places
r = (PKG / 'README.md').read_text(encoding='utf-8')
r = once(r, "                literature check, risk analysis, plan, adr/, gates/ (gate records),\n                inputs/ (verbatim prompt and answers)\n",
         "                literature check, risk analysis, plan, adr/, gates/ (gate records),\n                inputs/ (verbatim prompt and answers), open-questions.uk.md (what waits\n"
         "                for the clinician, in Ukrainian), evidence/ (what the records cite and\n                was kept only in chats: its README.md)\n", 'readme')
(PKG / 'README.md').write_text(r, encoding='utf-8')
print('ok')
