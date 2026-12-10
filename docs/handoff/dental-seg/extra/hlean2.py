"""Lean view of the saved chat history: what the user saw and decided.

Per assistant turn: the plain text between tool calls, messages and questions to the user, the final text, files
sent, project writes and commit subjects. Tool calls themselves are counted, not listed.
"""
import html, json, re, sys
from collections import Counter
from pathlib import Path

src, out = Path(sys.argv[1]), Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
for old in out.glob("turn_*.md"):
    old.unlink()
TURN = re.compile(r'<turn n="(\d+)">(Human|Assistant): (.*?)</turn>', re.S)
TOOL = re.compile(r'<tool name="([^"]+)">(.*?)</tool>', re.S)
PARAM = re.compile(r'<parameter name="([^"]+)">(.*?)</parameter>', re.S)
total = 0
for f in sorted(src.glob("*.txt")):
    raw = f.read_text(encoding="utf-8", errors="replace")
    if "<chat url=" not in raw[:400]:
        continue
    for m in TURN.finditer(raw):
        n, role, body = int(m.group(1)), m.group(2), html.unescape(m.group(3))
        parts, pos, names, commits = [], 0, Counter(), []
        for t in TOOL.finditer(body):
            text = body[pos:t.start()].strip()
            if text:
                parts.append("[TEXT] " + text)
            pos = t.end()
            name = t.group(1); names[name] += 1
            params = dict(PARAM.findall(t.group(2)))
            if name == "SendUserMessage":
                parts.append("[MESSAGE TO USER]\n" + params.get("message", "").strip())
            elif name == "AskUserQuestion":
                parts.append("[QUESTION TO USER]\n" + params.get("questions", "").strip())
            elif name == "SendUserFile":
                parts.append("[FILE SENT] " + params.get("files", "") + " | " + params.get("caption", ""))
            elif name == "Projects" and params.get("method") in ("project_write", "project_delete"):
                parts.append("[PROJECT WRITE] " + params.get("path", "") + " <- " + params.get("local_path", "(inline)"))
            elif name == "Bash":
                cmd = params.get("command", "")
                for cm in re.finditer(r"git commit[^\n]*?(?:-m \"([^\n\"]+)|-F - <<'?EOF'?\n([^\n]+))", cmd):
                    commits.append((cm.group(1) or cm.group(2) or "").strip())
            elif name in ("Agent",):
                parts.append("[AGENT] " + params.get("description", "") + " | " + params.get("prompt", "")[:300].replace("\n", " "))
        tail = body[pos:].strip()
        if tail:
            parts.append("[FINAL TEXT]\n" + tail)
        if commits:
            parts.append("[COMMITS]\n" + "\n".join(dict.fromkeys(commits)))
        head = f"# turn {n} ({role}); raw {len(body)} chars; tools: " + ", ".join(f"{k}×{v}" for k, v in names.most_common(8))
        s = head + "\n\n" + "\n\n".join(parts) + "\n"
        (out / f"turn_{n:03d}.md").write_text(s, encoding="utf-8")
        total += len(s)
        print(f"turn_{n:03d}.md", len(s))
print("total", total)
