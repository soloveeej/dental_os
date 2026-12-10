"""Take the newest Claude Docs export result out of the session transcript and write its decoded bytes to a file.
usage: python3 -I last_export.py TRANSCRIPT.jsonl OUT_FILE NAME_PART
The base64 is read by the program from the transcript, never retyped."""
import base64, json, re, sys
transcript, out, part = sys.argv[1:4]
found = None
with open(transcript, encoding="utf-8", errors="replace") as fh:
    for line in fh:
        if '"bytes_b64' not in line and 'bytes_b64' not in line:
            continue
        for m in re.finditer(r'\{\\?"verdict\\?":\\?"allow\\?",\\?"rev\\?":(\d+),\\?"data\\?":\{\\?"name\\?":\\?"((?:[^"\\]|\\\\.|\\(?!"))*?)\\?",.*?\\?"bytes\\?":(\d+),.*?\\?"bytes_b64\\?":\\?"([A-Za-z0-9+/=]+)', line):
            name = m.group(2)
            try:
                name = json.loads('"' + name.replace('\\\\', '\\') + '"')
            except Exception:
                pass
            if part in name or part in line[max(0, m.start() - 50):m.end()][:3000]:
                found = (int(m.group(1)), name, int(m.group(3)), m.group(4))
if not found:
    sys.exit("no export result with that name part in the transcript")
rev, name, size, b64 = found
data = base64.b64decode(b64)
if len(data) != size:
    sys.exit(f"decoded {len(data)} bytes, the result says {size}")
open(out, "wb").write(data)
print(f"rev {rev}; name: {name}; {len(data)} bytes -> {out}")
