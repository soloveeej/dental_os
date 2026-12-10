"""Lean view of the history digest: what the user saw and decided, without the tool-call lines."""
import re, sys
from pathlib import Path
src, out = Path(sys.argv[1]), Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
tot = 0
for f in sorted(src.glob("turn_*.md")):
    blocks = f.read_text(encoding="utf-8").split("\n\n")
    keep, cur = [], None
    text = f.read_text(encoding="utf-8")
    # re-split on block starts
    parts = re.split(r"\n\n(?=\[[A-Za-z_ ]+\]|\[MESSAGE TO USER\]|\[QUESTION TO USER\]|\[FINAL TEXT\])", text)
    head = parts[0].split("\n\n", 1)
    out_parts = [head[0]]
    if len(head) > 1 and not head[1].startswith("["):
        out_parts.append(head[1])
    commits = []
    for p in parts[1:]:
        tag = p.split("]", 1)[0] + "]"
        if tag in ("[MESSAGE TO USER]", "[QUESTION TO USER]", "[FINAL TEXT]", "[SendUserFile]", "[Projects]", "[propose_skills]"):
            out_parts.append(p)
        elif tag == "[Bash]":
            first, _, rest = p.partition("\n\n")
            m = re.search(r"\| commit: (.*)$", first)
            if m:
                commits.append(m.group(1))
            if rest.strip():
                out_parts.append("[NARRATION]\n" + rest.strip())
        else:
            first, _, rest = p.partition("\n\n")
            if rest.strip() and not rest.lstrip().startswith("["):
                out_parts.append("[NARRATION]\n" + rest.strip())
    if commits:
        out_parts.append("[COMMITS]\n" + "\n".join(dict.fromkeys(commits)))
    s = "\n\n".join(out_parts) + "\n"
    (out / f.name).write_text(s, encoding="utf-8")
    tot += len(s)
    print(f.name, len(s))
print("total", tot)
