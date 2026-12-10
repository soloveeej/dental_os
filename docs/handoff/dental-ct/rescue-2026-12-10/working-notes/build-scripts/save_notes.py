"""Save the newest answer of project_read for each note from the session's transcript into rescue/notes/
(<path with / as __>.current.md), with its updated_at.  usage: python3 -I save_notes.py <notes dir>"""
import glob
import json
import os
import sys
from pathlib import Path

out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
best = {}


def strings(node):
    if isinstance(node, dict):
        for v in node.values():
            yield from strings(v)
    elif isinstance(node, list):
        for v in node:
            yield from strings(v)
    elif isinstance(node, str):
        yield node


for name in sorted(glob.glob(os.path.expanduser("~/.claude/projects/*/*.jsonl"))):
    with open(name, encoding="utf-8") as fh:
        for n, line in enumerate(fh):
            if '"method\\":\\"project_read\\"' not in line and '"method":"project_read"' not in line:
                continue
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            for text in strings(rec):
                if text.startswith('{"method":"project_read"'):
                    try:
                        d = json.loads(text)
                    except ValueError:
                        continue
                    if "content" in d:
                        best[d["path"]] = (n, d)       # the later line of the transcript wins
for path, (_, d) in best.items():
    target = out / (path.replace("/", "__") + ".current.md")
    target.write_text(d["content"], encoding="utf-8")
    print(path, len(d["content"]), "chars, updated_at", d.get("updated_at", d.get("created_at")), "->", target.name)
