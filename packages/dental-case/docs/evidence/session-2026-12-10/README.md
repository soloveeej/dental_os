# What lived only in the development chat of the platform and in its session - saved on 10.12.2026

The chat «Промт: 3D-аватар пацієнта» built `packages/dental-case`, `packages/dental-face` and `apps/patient-viewer`
from 24.11 to 07.12.2026 (phases 0-4 and lenses 1-7 of phase 5). On 10.12.2026 the user asked that nothing of it live
in the session alone (the request: `skills/dental-os-handover/references/request-2026-12-09.md`). The code, the
decisions and the state were already in the repository; this folder holds the rest. `main` was at `bc268aa` when it
was made. Nothing of the package's code or tests changed with it.

Synthetic data only: the chat never read a clinic's data (brief, rule 9), and every file here passed
`scripts/guard_private_files.py` and the secret scan of `skills/dental-os-handover`.

| Here | What it is |
| --- | --- |
| `inventory.uk.md` | the table the request asks for: everything the chat and the session held, where it already lay and where it went (Ukrainian) |
| `user-messages.uk.md` | every message of the user, verbatim, and the section of `../../decisions.md` that records it |
| `project-note-2026-12-07.uk.md` | the long note of the Project (`claude/patient-avatar.md`) as it stood until 10.12.2026, verbatim; the note in the Project is a short pointer since |
| `handover-2026-12-10.md` | how this folder and the skills were made and checked: the commands run, what the two agents without context found, what was not run |
| `handover-logs/` | the logs of the checks of 10.12.2026 named in `handover-2026-12-10.md`: the test runs and the breakage tools |
| `skill-checks/` | the checks of the platform's three skills by agents without the chat's context: the prompt and each round's report, word for word |
| `reviews/` | what each independent reviewer was asked and, for lenses 1-7, what it answered; `reviews/README.md` maps the rounds |
| `run-logs/` | the outputs of the test runs and of the deliberate breakages of phases 4 and 5, as the session's folders held them; `run-logs/PROGRESS-phase4-5.md` is the working journal of those days |
| `chat-scripts/` | the session's own scripts, each as `<name>.txt` so that no tool takes them for code of the package: `cache/` - as they lay on 10.12; `from-history/` - rebuilt from the chat's history; `chat-scripts/INDEX.tsv` says where each lay and how it was rebuilt |
| `cache-files.tsv` | every file of the session's folders: kind, bytes, sha256, where it went. The sizes and hashes are of the session's files: seven of the copies here ended without a newline and got one from the repository's end-of-file hook (`run-logs/rc5g/entries_all.txt`, `run-logs/p4scratch/try_one.txt`, `run-logs/p4scratch/lens3_page_entries.txt`, `run-logs/tools7/try_one_A.txt`, `try_one_B.txt`, `try_one_P.txt`, `chat-scripts/from-history/tmp/rc6/forms_test.py.txt`), so they are one byte longer |

## How to read it

- A script here is a record, not a tool: it names the paths of its day (`/tmp/p4scratch`, `/home/claude/dental_os`)
  and was not run again on 10.12. The tools worth using again were rewritten without those paths and run:
  `skills/dental-os-case/scripts/`, `skills/dental-os-case-breakages/scripts/`.
- A file under `from-history/` is what the chat asked a tool to write, with its later `Edit` calls applied. A change
  made by a shell command afterwards (`sed -i`, a patch script) is not in it: `INDEX.tsv` names the turns of such
  commands. The files were rebuilt by `skills/dental-os-handover/scripts/replay_files.py`.
- A run log names the copy of the tree it ran in (`/tmp/bkA`, `/tmp/fa`); the commit of each run is in
  `PROGRESS-phase4-5.md`, in the gate records (`../../gates/`) and in `../../STATUS.md`.
- A final newline was added to a file that had none; nothing else was changed.

## What is not here, and why

| What | Why |
| --- | --- |
| The reviewers' reports of phases 1a-4 and the first two of lens 7 | never written to a file; a chat's history keeps no tool result. Their findings are in `../../decisions.md` and `../../gates/` |
| The run logs of phases 1a-3 | the session's folders of those days are gone; the numbers are in the gate records |
| The tool calls of 01.12 20:34 - 02.12 04:27 (phase 4: the design, `dental-face`, the first review) | absent from the chat's history: turn 16 is empty. The commits `b6a2495`…`5eccc41` and the files of 02.12 under `run-logs/p4scratch/` and `chat-scripts/cache/p4scratch/` are what is left |
| Drafts of notes, specifications, gate records and commit messages; copies of repository files made before a change | superseded by what is committed. They are in the archive sent to the user (`inventory.uk.md`, section 6), not in git |
| The scans and cases the tests make from dental-ct's phantom (`DENTAL_CASE_PHASE2_CACHE`), a copy of the tree, a second synthetic head | made again by a command (`inventory.uk.md`, section 5) |
| The raw turns of the chat | they stay in the chat; the secret scan reads test strings in two of them as phone numbers and an address |
