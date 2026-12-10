"""Save every page of the chat history that read_conversation returned in this session to rescue/history/raw/, from
the session transcript (inline tool results) and the tool-results folder (results too large to be shown inline).
Idempotent: a page already saved is not written again.  Prints the turns covered and the gaps.
usage: python3 -I extract_pages.py"""
import json
import re
from pathlib import Path

T = Path("/root/.claude/projects/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01.jsonl")
RAW = Path("/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/rescue/history/raw")
RAW.mkdir(parents=True, exist_ok=True)

ids = {}
results = {}
for line in T.open(encoding="utf-8"):
    try:
        d = json.loads(line)
    except Exception:
        continue
    msg = d.get("message") or {}
    content = msg.get("content")
    if not isinstance(content, list):
        continue
    for c in content:
        if not isinstance(c, dict):
            continue
        if c.get("type") == "tool_use" and c.get("name") == "mcp__claude_ai__read_conversation":
            ids[c["id"]] = c.get("input", {})
        elif c.get("type") == "tool_result" and c.get("tool_use_id") in ids:
            body = c.get("content")
            if isinstance(body, list):
                body = "".join(x.get("text", "") for x in body if isinstance(x, dict))
            results[c["tool_use_id"]] = body or ""

new = 0
for tid, body in results.items():
    m = re.search(r"Full output saved to: (\S+)", body) if body.startswith("<persisted-output>") else None
    if m:
        p = Path(m.group(1))
        if not p.exists():
            print("MISSING persisted file", p)
            continue
        body = p.read_text(encoding="utf-8")
    m = re.search(r'total_turns="(\d+)" turns="(\d+)-(\d+)"', body)
    if not m:
        print("no turns header for", tid, body[:120].replace("\n", " "))
        continue
    a, b = int(m.group(2)), int(m.group(3))
    out = RAW / f"turns-{a:03d}-{b:03d}.txt"
    if not out.exists() or out.stat().st_size < len(body.encode("utf-8")):
        out.write_text(body, encoding="utf-8")
        new += 1

have = set()
sizes = {}
for p in sorted(RAW.glob("turns-*.txt")):
    a, b = map(int, re.match(r"turns-(\d+)-(\d+)", p.name).groups())
    have.update(range(a, b + 1))
    sizes[(a, b)] = p.stat().st_size
total = 229
missing = [n for n in range(total) if n not in have]
runs = []
for n in missing:
    if runs and runs[-1][1] == n - 1:
        runs[-1][1] = n
    else:
        runs.append([n, n])
print(f"new files: {new}; pages: {len(sizes)}; turns saved: {len(have)}/{total}; bytes: {sum(sizes.values())}")
print("missing:", ", ".join(f"{a}-{b}" if a != b else str(a) for a, b in runs) or "none")
