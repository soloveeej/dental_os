"""Summarise a saved read_conversation page: range, human turns in full, the end text of assistant turns."""
import html, re, sys
t = open(sys.argv[1], encoding="utf-8").read()
lim = int(sys.argv[2]) if len(sys.argv) > 2 else 1200
hdr = re.search(r'turns="(\d+-\d+)"[^>]*next_page_token="(\w+)"', t)
print("RANGE", hdr.group(1) if hdr else "?", "NEXT", hdr.group(2) if hdr else "-")
for m in re.finditer(r'<turn n="(\d+)">(Human|Assistant): (.*?)</turn>', t, re.S):
    n, who, body = m.group(1), m.group(2), html.unescape(m.group(3))
    if who == "Human":
        print(f"--- {n} HUMAN ({len(body)} ch):\n{body[:4000]}")
    else:
        tail = body.rsplit("</tool>", 1)[-1].strip()
        print(f"--- {n} ASSISTANT ({len(body)} ch; tools {body.count('<tool name=')}); end text {len(tail)} ch:\n{tail[:lim]}")
