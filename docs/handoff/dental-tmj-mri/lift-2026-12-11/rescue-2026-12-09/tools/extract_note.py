import json, sys
F = sys.argv[1]; out = sys.argv[2]
found = []
def walk(o):
    if isinstance(o, dict):
        for v in o.values(): yield from walk(v)
    elif isinstance(o, list):
        for v in o: yield from walk(v)
    elif isinstance(o, str):
        yield o
for line in open(F, encoding="utf-8"):
    try: rec = json.loads(line)
    except Exception: continue
    for s in walk(rec):
        if '"path":"claude/tmj-mri.md"' in s and '"content":"# МРТ СНЩС (модуль dental-tmj-mri): стан на 25.11.2026' in s:
            try:
                d = json.loads(s)
                found.append(d["content"])
            except Exception as e:
                pass
print("candidates:", len(found), [len(x) for x in found])
note = found[-1]
open(out, "w", encoding="utf-8").write(note)
import hashlib; print(hashlib.sha256(note.encode()).hexdigest()[:16], len(note))
