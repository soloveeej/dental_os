"""Files this chat created outside the repositories, as its history shows them (Write calls and here-documents)."""
import html, re, sys
from pathlib import Path
src = Path(sys.argv[1])
TURN = re.compile(r'<turn n="(\d+)">(Human|Assistant): (.*?)</turn>', re.S)
TOOL = re.compile(r'<tool name="([^"]+)">(.*?)</tool>', re.S)
PARAM = re.compile(r'<parameter name="([^"]+)">(.*?)</parameter>', re.S)
HERE = re.compile(r"cat > ([^\s<]+) <<-?'?EOF'?\n(.*?)\nEOF", re.S)
rows = {}
for f in sorted(src.glob("*.txt")):
    raw = f.read_text(encoding="utf-8", errors="replace")
    if "<chat url=" not in raw[:400]:
        continue
    for m in TURN.finditer(raw):
        n, body = int(m.group(1)), html.unescape(m.group(3))
        for t in TOOL.finditer(body):
            params = dict(PARAM.findall(t.group(2)))
            if t.group(1) == "Write":
                p = params.get("file_path", "")
                rows[p] = (n, "Write", len(params.get("content", "")))
            elif t.group(1) == "Bash":
                for h in HERE.finditer(params.get("command", "")):
                    rows[h.group(1)] = (n, "heredoc", len(h.group(2)))
REPO = ("/home/claude/p1/dental-seg/", "/home/claude/dental_os/", "/home/claude/work/dental-seg/")
out = [(p, *v) for p, v in rows.items() if not p.startswith(REPO) and not re.match(r"^(docs|src|tests|scripts|tools)/", p)]
for p, n, kind, size in sorted(out, key=lambda r: (r[1], r[0])):
    print(n, kind, size, p.replace("/tmp/claude-0/-home-claude/13717af0-7b8b-5e7c-909a-8043be3a768e/scratchpad", "$S"))
print(len(out), "files outside the repositories;", len(rows) - len(out), "inside")
