import json, sys, collections
p = sys.argv[1]
types = collections.Counter()
first_ts = last_ts = None
rows = []
with open(p, encoding="utf-8") as fh:
    for i, line in enumerate(fh):
        try:
            d = json.loads(line)
        except Exception:
            types["bad"] += 1
            continue
        t = d.get("type")
        types[t] += 1
        ts = d.get("timestamp")
        if ts:
            first_ts = first_ts or ts
            last_ts = ts
        if t == "user":
            msg = d.get("message", {})
            c = msg.get("content")
            text = ""
            if isinstance(c, str):
                text = c
            elif isinstance(c, list):
                parts = [x.get("text", "") for x in c if isinstance(x, dict) and x.get("type") == "text"]
                text = " | ".join(parts)
                if not text and any(isinstance(x, dict) and x.get("type") == "tool_result" for x in c):
                    continue
            rows.append((i, ts, d.get("isCompactSummary", False), text[:300].replace("\n", " ")))
print(types, first_ts, last_ts)
for r in rows:
    print(r)
