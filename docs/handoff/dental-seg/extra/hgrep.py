"""Find a string in the saved history pages; print turn, tool and a window of the unescaped text around each hit."""
import html, re, sys
from pathlib import Path
src, needle = Path(sys.argv[1]), sys.argv[2]
before, after = int(sys.argv[3]) if len(sys.argv) > 3 else 200, int(sys.argv[4]) if len(sys.argv) > 4 else 400
limit = int(sys.argv[5]) if len(sys.argv) > 5 else 40
TURN = re.compile(r'<turn n="(\d+)">(Human|Assistant): (.*?)</turn>', re.S)
hits = 0
for f in sorted(src.glob("*.txt")):
    raw = f.read_text(encoding="utf-8", errors="replace")
    if "<chat url=" not in raw[:400]:
        continue
    for m in TURN.finditer(raw):
        n, body = int(m.group(1)), html.unescape(m.group(3))
        for h in re.finditer(needle, body):
            hits += 1
            if hits > limit:
                continue
            a, b = max(0, h.start() - before), min(len(body), h.end() + after)
            print(f"--- turn {n} @ {h.start()} ---")
            print(body[a:b])
print("hits", hits)
