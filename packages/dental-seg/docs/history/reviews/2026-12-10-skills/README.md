# The package's skills read by agents without the chat's context (9–10.12.2026)

`skills/dental-os-seg`, `skills/dental-os-pod-run` and `skills/dental-os-audit-fix` (and this chat's lines in the
shared `skills/dental-os-independent-review`) were each time handed to a new agent that knew nothing of the
development chat. The agent had to name its first five actions in a new chat, say where the state lies and list
what it lacks. Each file here is the agent's task or its report, word for word, as
`skills/dental-os-handover/scripts/agent_reports.py` took them out of the session's journal: a chat's history
keeps the task given to an agent and never its report.

| Round | Task | Report | What the agent had | Result |
|---|---|---|---|---|
| 1 | `01-cold-read-the-four-skills.prompt.txt` | `01-cold-read-the-four-skills.report.md` | a copy of the skills' folders and a read-only clone; cheap read-only commands allowed | 11 remarks (C1–C11) |
| 2 | `02-second-cold-read-of-skills.prompt.txt` | `02-second-cold-read-of-skills.report.md` | a fixed copy of six skills' folders, nothing else; no commands (the prompt of `skills/dental-os-handover/references/checker-prompt.md`) | 0 blockers, 19 major, 49 minor |
| 3 | `03-third-cold-read-of-skills.prompt.txt` | `03-third-cold-read-of-skills.report.md` | a fixed copy of seven skills' folders, nothing else; no commands | 0 blockers, 13 major, 51 minor |

What was fixed after each round, and which script was then run through the case it had been wrong in, is recorded
in `../../../phase2/test_run.txt` (the entries of 9–10.12.2026). A fourth reading, after the fixes of round 3, was
not run. The times in the files' headers are UTC.

Read with care: a report describes the skills as they stood when the agent read them. Paths under
`/home/claude/…` are folders of that session and no longer exist; line numbers point into the copies the agents
read, not into the files in `main`.
