"""Decode the two Claude Docs exports (markdown, base64) into files; print sizes, sha256 and the tool's notes."""
import base64, hashlib, json, pathlib, sys

out = pathlib.Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)

def take(obj, label):
    data = obj["data"]
    raw = base64.b64decode(data["bytes_b64"])
    assert len(raw) == data["bytes"], (len(raw), data["bytes"])
    p = out / f"{label}.raw.md"
    p.write_bytes(raw)
    print(label, "rev", obj["rev"], "bytes", len(raw), "sha256", hashlib.sha256(raw).hexdigest())
    print("  name:", data["name"])
    print("  notes:", json.dumps(data["notes"], ensure_ascii=False))
    print("  url:", obj["frame"]["url"])

# 1. the DPIA: the harness saved the tool result as a file
dpia = pathlib.Path(sys.argv[2]).read_text(encoding="utf-8")
take(json.loads(dpia[dpia.index("{"):dpia.rindex("}") + 1]), "dpia")

# 2. the plan: the result came inline; take it from the session transcript
needle = "Сегментація й аналіз КПКТ — план розробки.md"
found = None
with open(sys.argv[3], encoding="utf-8", errors="replace") as f:
    for line in f:
        if needle not in line and needle.encode("unicode_escape").decode() not in line:
            continue
        try:
            rec = json.loads(line)
        except Exception:
            continue
        def walk(x):
            global found
            if isinstance(x, str):
                if '"bytes_b64"' in x and "64a112f3-e5f1-4c17-ae0b-f47fc040d305" in x and x.lstrip().startswith("{"):
                    try:
                        found = json.loads(x)
                    except Exception:
                        pass
            elif isinstance(x, dict):
                for v in x.values():
                    walk(v)
            elif isinstance(x, list):
                for v in x:
                    walk(v)
        walk(rec)
        if found:
            break
assert found, "the plan export was not found in the transcript"
take(found, "plan")
