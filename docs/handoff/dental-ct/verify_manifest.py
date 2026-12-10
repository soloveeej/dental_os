#!/usr/bin/env python3
"""Check the tables of this folder against a commit.

MANIFEST.md, the tables «Файли пакета» and «Поза пакетом і архівом»: every row that says a file was lifted or was
already there names a path; that path is in the commit with the sha256 the row states (the package's own, or the one
after «sha256 у репозиторії»).  A row that points at a commit message names a commit of that history.
manifest-rescue-archive.tsv: every row with a `repo_sha256` names a path with that sha256 in the commit; a row that
calls a file a version or a draft of another names a path that is in the commit; a row that points at a commit
message names a commit of that history; a row that points at the history of git names a blob of that history.

usage, from the root of the clone:
    python3 docs/handoff/dental-ct/verify_manifest.py [REPO [REF]]          (defaults: . and HEAD)
    git fetch origin main && python3 docs/handoff/dental-ct/verify_manifest.py . origin/main
Exit 0 - every row holds; 1 - the rows that do not are printed.  It reads git objects only and changes nothing.
"""
import collections
import hashlib
import re
import subprocess
import sys

repo = sys.argv[1] if len(sys.argv) > 1 else "."
ref = sys.argv[2] if len(sys.argv) > 2 else "HEAD"
HERE = "docs/handoff/dental-ct"


def git(*args, check=True):
    return subprocess.run(["git", "-C", repo, *args], capture_output=True, check=check)


tree = {}
for rec in git("ls-tree", "-r", "-z", ref).stdout.split(b"\0"):
    if rec:
        meta, path = rec.split(b"\t", 1)
        tree[path.decode("utf-8")] = meta.split()[2].decode()
_sha = {}


def sha_of(path):
    """sha256 of the file at `path` in the commit, or None when the commit has no such file."""
    blob = tree.get(path)
    if blob is None:
        return None
    if blob not in _sha:
        _sha[blob] = hashlib.sha256(git("cat-file", "blob", blob).stdout).hexdigest()
    return _sha[blob]


def in_history(commit):
    return git("merge-base", "--is-ancestor", commit, ref, check=False).returncode == 0


bad, counts = [], collections.Counter()
manifest = git("show", f"{ref}:{HERE}/MANIFEST.md", check=False)
assert manifest.returncode == 0, f"{HERE}/MANIFEST.md is not in {ref}"
ROW = re.compile(r"^\| `([^`]+)` \| `([0-9a-f]{64})` \| ([^|]+?) \| (.+) \|$")
ALSO = re.compile(r"^\| `(docs/[^`]+)` \| `([0-9a-f]{64})` \| ")           # the table «Поза пакетом і архівом»
for line in manifest.stdout.decode("utf-8").splitlines():
    m = ALSO.match(line)
    if m:
        counts["поза пакетом і архівом"] += 1
        path, want = m.groups()
        got = sha_of(path)
        if path.endswith("/MANIFEST.md"):
            bad.append("MANIFEST.md lists itself")
        elif got != want:
            bad.append(f"MANIFEST.md: {path}: the row says {want[:12]}, {ref} has {'no such file' if got is None else got[:12]}")
        continue
    m = ROW.match(line)
    if not m:
        continue
    name, sha, state, where = m.groups()
    first = re.search(r"`([^`]+)`", where)
    target = first.group(1) if first else ""
    other = re.search(r"sha256 у репозиторії `([0-9a-f]{64})`", where)
    want = other.group(1) if other else sha
    if state.startswith(("піднято", "вже був")):
        counts[state.split(",")[0]] += 1
        got = sha_of(target)
        if got != want:
            bad.append(f"MANIFEST.md: {name} -> {target}: the row says {want[:12]}, {ref} has {'no such file' if got is None else got[:12]}")
    elif state.startswith("повідомлення коміту"):
        counts["повідомлення коміту"] += 1
        commit = re.search(r"([0-9a-f]{7,40})$", target)
        if not commit or not in_history(commit.group(1)):
            bad.append(f"MANIFEST.md: {name}: the commit {target!r} is not in the history of {ref}")
    elif state.startswith("копія"):
        counts["копія документа репозиторію"] += 1
        if target not in tree:
            bad.append(f"MANIFEST.md: {name}: {target} is not in {ref}")
    else:
        bad.append(f"MANIFEST.md: {name}: a state this script does not know: {state}")

table = git("show", f"{ref}:{HERE}/manifest-rescue-archive.tsv", check=False)
assert table.returncode == 0, f"{HERE}/manifest-rescue-archive.tsv is not in {ref}"
rows = [line.split("\t") for line in table.stdout.decode("utf-8").splitlines()[1:]]
reachable = None
for rel, size, sha, state, where, repo_sha, note in rows:
    counts["archive: " + state] += 1
    if repo_sha:
        got = sha_of(where)
        if got != repo_sha:
            bad.append(f"archive: {rel} -> {where}: the row says {repo_sha[:12]}, {ref} has {'no such file' if got is None else got[:12]}")
    elif state in ("version", "draft"):
        if where not in tree:
            bad.append(f"archive: {rel}: {where} is not in {ref}")
    elif state == "commit-message":
        if not in_history(where):
            bad.append(f"archive: {rel}: the commit {where} is not in the history of {ref}")
    elif state == "git-history":
        blob = re.search(r"blob ([0-9a-f]{40})", note)
        if reachable is None:
            reachable = {ln.split(" ", 1)[0] for ln in git("rev-list", "--objects", ref).stdout.decode("utf-8", "replace").splitlines()}
        if not blob or blob.group(1) not in reachable:
            bad.append(f"archive: {rel}: its content is not in the history of {ref}")
print(f"{ref}: " + "; ".join(f"{k} {v}" for k, v in sorted(counts.items())))
print("every row holds" if not bad else "\n".join(["ROWS THAT DO NOT HOLD:"] + bad))
sys.exit(1 if bad else 0)
