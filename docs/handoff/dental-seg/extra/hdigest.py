"""Digest the saved pages of the chat history (read_conversation output).

For every assistant turn found in the saved files: the plain text between tool calls in full, every message sent
to the user (SendUserMessage) in full, every question asked (AskUserQuestion) in full, files sent or written to the
project, commit subjects, and one line per other tool call. Writes <out>/turn_NNN.md and <out>/INDEX.tsv.
"""
import html, json, re, sys
from pathlib import Path

src, out = Path(sys.argv[1]), Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
TURN = re.compile(r'<turn n="(\d+)">(Human|Assistant): (.*?)</turn>', re.S)
TOOL = re.compile(r'<tool name="([^"]+)">(.*?)</tool>', re.S)
PARAM = re.compile(r'<parameter name="([^"]+)">(.*?)</parameter>', re.S)
rows = []
for f in sorted(src.glob("*.txt")):
    raw = f.read_text(encoding="utf-8", errors="replace")
    if "<chat url=" not in raw[:400]:
        continue
    for m in TURN.finditer(raw):
        n, role, body = int(m.group(1)), m.group(2), html.unescape(m.group(3))
        parts, pos, tools, sent, asked, files, commits = [], 0, [], 0, 0, [], []
        for t in TOOL.finditer(body):
            text = body[pos:t.start()].strip()
            if text:
                parts.append(text)
            pos = t.end()
            name = t.group(1)
            params = {k: v for k, v in PARAM.findall(t.group(2))}
            tools.append(name)
            if name == "SendUserMessage":
                sent += 1
                parts.append("[MESSAGE TO USER]\n" + params.get("message", "").strip())
            elif name == "AskUserQuestion":
                asked += 1
                parts.append("[QUESTION TO USER]\n" + params.get("questions", "").strip())
            elif name in ("SendUserFile", "Projects", "Artifact", "propose_skills"):
                keep = {k: (v if len(v) < 400 else v[:400] + "…") for k, v in params.items() if k != "content"}
                parts.append(f"[{name}] " + json.dumps(keep, ensure_ascii=False))
                files.append(name)
            elif name == "Bash":
                cmd = params.get("command", "")
                for cm in re.finditer(r"git commit[^\n]*?(?:-m \"([^\n\"]+)|-F - <<'?EOF'?\n([^\n]+))", cmd):
                    commits.append((cm.group(1) or cm.group(2) or "").strip())
                desc = params.get("description", "").strip()
                parts.append(f"[Bash] {desc}" + (f" | commit: {commits[-1]}" if "git commit" in cmd and commits else ""))
            elif name in ("Agent", "SendMessage"):
                parts.append(f"[{name}] " + params.get("description", "") + " | " + params.get("prompt", params.get("message", ""))[:600])
            else:
                brief = "; ".join(f"{k}={v[:100]}" for k, v in list(params.items())[:3])
                parts.append(f"[{name}] {brief}")
        tail = body[pos:].strip()
        if tail:
            parts.append("[FINAL TEXT]\n" + tail)
        text = "\n\n".join(parts)
        p = out / f"turn_{n:03d}.md"
        p.write_text(f"# turn {n} ({role}) from {f.name}; raw {len(body)} chars; tools {len(tools)}\n\n" + text + "\n", encoding="utf-8")
        rows.append((n, role, f.name, len(body), len(tools), sent, asked, len(commits), len(text), len(tail)))
rows.sort()
with open(out / "INDEX.tsv", "w", encoding="utf-8") as fh:
    fh.write("turn\trole\tfile\traw_chars\ttools\tmessages\tquestions\tcommits\tdigest_chars\tfinal_chars\n")
    for r in rows:
        fh.write("\t".join(map(str, r)) + "\n")
print(open(out / "INDEX.tsv", encoding="utf-8").read())
