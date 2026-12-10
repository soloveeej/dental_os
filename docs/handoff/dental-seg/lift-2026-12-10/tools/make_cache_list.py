"""Write the list of the session-cache files that stay outside git: sha256, bytes, path. Reads only."""
import hashlib, sys
from pathlib import Path
S = Path("/tmp/claude-0/-home-claude/13717af0-7b8b-5e7c-909a-8043be3a768e/scratchpad")
roots = [Path("/home/claude/mywork_backup"), Path("/home/claude/projnotes"), Path("/mnt/user-data/outputs"), S / "an24",
         S / "pack" / "tools", S / "rescue" / "tools", S / "rescue" / "logs", S / "rescue" / "history_digest",
         S / "rescue" / "history_lean", S / "rescue" / "history_lean_tail", S / "rescue" / "agent-reports",
         S / "rescue" / "recovered", S / "rescue" / "review_prompts", S / "rescue" / "tail_src"]
single = [S / "pack" / "dental-seg-paket.zip", S / "pack" / "summary_line7.txt", S / "rescue" / "NOTES_history.md",
          S / "rescue" / "NOTES_progress.md", S / "rescue" / "NOTES_task_2026-12-10_handoff.md", S / "rescue" / "inventory_attachments.tsv"]
files = [p for p in single if p.is_file()]
for r in roots:
    files += sorted(p for p in r.rglob("*") if p.is_file() and "__pycache__" not in p.parts)
out = ["# Files of the development chat's session cache that are not in git, 10.12.2026: sha256, bytes, path.",
       "# <scratch> = /tmp/claude-0/-home-claude/13717af0-7b8b-5e7c-909a-8043be3a768e/scratchpad . What each group is and why it",
       "# stays outside git is said in MANIFEST.md beside this file. Not listed: <scratch>/rescue/x (clones of the repository,",
       "# unpacked trial trees and made-up archives, 12 376 files, 579 MB), /home/claude/agent-check-2, -3 (copies of the",
       "# skills' folders as the agents read them) and /home/claude/fresh (the fresh clone the lift of 10.12.2026 was made",
       "# in, its trial work tree and its work folder: the programs that wrote the manifest and this list, logs)."]
for p in files:
    rel = str(p).replace(str(S), "<scratch>")
    out.append(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.stat().st_size:>9}  {rel}")
Path(sys.argv[1]).write_text("\n".join(out) + "\n", encoding="utf-8")
print(len(files), "files listed")
