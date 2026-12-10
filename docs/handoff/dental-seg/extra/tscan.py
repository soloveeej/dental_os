"""List the turns of a Claude Code transcript: index, time, role, kind, size, first chars."""
import json, sys
p = sys.argv[1]
width = int(sys.argv[2]) if len(sys.argv) > 2 else 160
with open(p, encoding="utf-8") as f:
    lines = f.readlines()
print("lines", len(lines))
for i, line in enumerate(lines):
    try:
        o = json.loads(line)
    except Exception as e:
        print(i, "BAD", e); continue
    t = o.get("type"); ts = (o.get("timestamp") or "")[:19]
    msg = o.get("message") or {}
    role = msg.get("role")
    c = msg.get("content")
    kinds = []; text = ""
    if isinstance(c, str):
        kinds = ["str"]; text = c
    elif isinstance(c, list):
        for b in c:
            k = b.get("type"); kinds.append(k)
            if k == "text": text += b.get("text", "")
            elif k == "tool_use": text += "[%s] " % b.get("name") + json.dumps(b.get("input"), ensure_ascii=False)[:width]
            elif k == "tool_result":
                r = b.get("content")
                if isinstance(r, list):
                    r = " ".join(x.get("text", "") for x in r if isinstance(x, dict))
                text += "<= " + str(r)[:width]
    extra = ""
    if o.get("isCompactSummary"): extra += " COMPACT"
    if o.get("isMeta"): extra += " META"
    if t not in ("user", "assistant"):
        text = json.dumps({k: v for k, v in o.items() if k not in ("message",)}, ensure_ascii=False)
    print(i, ts, t, role, ",".join(kinds), len(line), extra, "|", text[:width].replace("\n", " ⏎ "))
