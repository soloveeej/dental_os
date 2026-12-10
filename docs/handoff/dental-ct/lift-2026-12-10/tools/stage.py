#!/usr/bin/env python3
"""Copy every `lift` row of plan.tsv into a staging tree, with the end of the file fixed as the commit hook does.

usage: stage.py <plan.tsv> <package dir> <archive dir> <stage root>     (the stage root must be new or empty)
"""
import hashlib, pathlib, sys

plan, package, archive, stage = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]), pathlib.Path(sys.argv[3]), pathlib.Path(sys.argv[4])
assert not stage.exists() or not any(stage.iterdir()), "the stage root is not empty"


def eol_fix(data: bytes) -> bytes:
    body = data.rstrip(b"\r\n")
    if not body:
        return b""
    rest = data[len(body):]
    for seq in (b"\n", b"\r\n", b"\r"):
        if rest.startswith(seq):
            return body + seq
    return body + b"\n"


n = changed = 0
for line in plan.read_text(encoding="utf-8").splitlines()[1:]:
    source, rel, size, sha, state, where, note = line.split("\t")
    if state != "lift":
        continue
    src = (package if source == "package" else archive) / rel
    data = src.read_bytes()
    assert hashlib.sha256(data).hexdigest() == sha, rel
    fixed = eol_fix(data)
    dst = stage / where
    assert not dst.exists(), where
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(fixed)
    n += 1
    changed += fixed != data
print(f"staged {n} files; end of file fixed in {changed}")
