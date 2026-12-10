"""Is the request of 2026-12-11 the request of 2026-12-10? Compares the text the user sent in the chat (read from
the session's own record) with the body of docs/handoff/dental-tmj-mri/request-2026-12-10.md, after dropping
trailing spaces. A record of the check; it needs the session's record and cannot be run from the repository.

usage, from the root of the clone: python3 -I request_compare.py SESSION_RECORD.jsonl"""
import difflib
import hashlib
import json
import pathlib
import re
import sys

last = None
with pathlib.Path(sys.argv[1]).open(encoding="utf-8") as f:
    for line in f:
        try:
            o = json.loads(line)
        except Exception:
            continue
        if o.get("type") != "user":
            continue
        c = o.get("message", {}).get("content")
        texts = [c] if isinstance(c, str) else [b.get("text", "") for b in c if isinstance(b, dict) and b.get("type") == "text"]
        for t in texts:
            if "ЗАВДАННЯ. Підніми в GitHub-репозиторій" in t:
                last = t
assert last, "request not found in the session's record"
body = last[last.index("ЗАВДАННЯ. Підніми"):]
body = re.sub(r"<system-reminder>.*?</system-reminder>", "", body, flags=re.S).strip()
repo = pathlib.Path("docs/handoff/dental-tmj-mri/request-2026-12-10.md").read_text(encoding="utf-8")
rbody = repo[repo.index("ЗАВДАННЯ. Підніми"):].strip()
norm = lambda s: re.sub(r"[ \t]+\n", "\n", s.replace("\r\n", "\n"))
a, b = norm(body), norm(rbody)
print("request now:", len(a), "chars, sha256", hashlib.sha256(a.encode()).hexdigest()[:16])
print("request in the repository (body):", len(b), "chars, sha256", hashlib.sha256(b.encode()).hexdigest()[:16])
print("IDENTICAL" if a == b else "DIFFERENT")
if a != b:
    for l in list(difflib.unified_diff(b.split("\n"), a.split("\n"), "repo", "now", lineterm="", n=0))[:40]:
        print(l[:220])
