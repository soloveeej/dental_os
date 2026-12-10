#!/usr/bin/env python3
"""Check the manifest of this folder against a commit.

manifest.tsv has one row per file of the chat's archive (dental-case-chat-cache-2026-12-10.zip) and one per other
lifted file. For every row the commit must hold what the row says:
  lift, lifted-as, extra   the path is in the commit with the sha256 of the last column
  same                     the path is in the commit and is the very blob of the archive's file
  same-text                the path is in the commit with the sha256 of the last column
  in-history               the path is in the commit and the blob of the archive's file is in the history
  commit-message           the commit named is in the history
  doc-copy, code-snapshot, snapshot-by-name    the repository file named is in the commit
  twin-same, twin-older    the archive's file named is a row of the manifest
  empty, project-note-copy nothing to check in git
MANIFEST.md must name the same files with the same sha256 as manifest.tsv: every file of the archive once, every
other lifted file once.

usage, from the root of the clone:
    python3 docs/handoff/dental-case/verify_manifest.py [REPO [REF]]            (defaults: . and HEAD)
    git fetch origin main && python3 docs/handoff/dental-case/verify_manifest.py . origin/main
Exit 0 - every row holds; 1 - the rows that do not are printed. It reads git objects only and changes nothing.
"""
import collections
import hashlib
import re
import subprocess
import sys

repo = sys.argv[1] if len(sys.argv) > 1 else "."
ref = sys.argv[2] if len(sys.argv) > 2 else "HEAD"
HERE = "docs/handoff/dental-case"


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


def show(path):
    done = git("show", f"{ref}:{path}", check=False)
    if done.returncode != 0:
        sys.exit(f"{path} is not in {ref}")
    return done.stdout.decode("utf-8")


rows = [line.split("\t") for line in show(f"{HERE}/manifest.tsv").splitlines()[1:]]
archive = {r[0]: r for r in rows if r[4] != "extra"}
history = None
bad, counts = [], collections.Counter()
for r in rows:
    if len(r) != 8:
        bad.append(f"{r[0]}: the row has {len(r)} columns, not 8")
        continue
    name, _size, sha, blob, kind, where, _score, repo_sha = r
    counts[kind] += 1
    if kind in ("lift", "lifted-as", "extra", "same-text"):
        if sha_of(where) != repo_sha:
            bad.append(f"{name}: {where} has sha256 {sha_of(where)}, the manifest says {repo_sha}")
        if kind == "lift" and not where.startswith(f"{HERE}/chat-cache-2026-12-10/"):
            bad.append(f"{name}: lifted outside chat-cache-2026-12-10/: {where}")
    elif kind == "same":
        if tree.get(where) != blob:
            bad.append(f"{name}: {where} is not the blob {blob} in {ref}")
    elif kind == "in-history":
        if history is None:
            listed = git("rev-list", "--objects", ref).stdout.decode("utf-8", "replace")
            history = {line.split(" ", 1)[0] for line in listed.splitlines()}
        if blob not in history:
            bad.append(f"{name}: the blob {blob} is not in the history of {ref}")
        if where not in tree:
            bad.append(f"{name}: {where} is not in {ref}")
    elif kind == "commit-message":
        if git("merge-base", "--is-ancestor", where, ref, check=False).returncode != 0:
            bad.append(f"{name}: the commit {where} is not in the history of {ref}")
    elif kind in ("doc-copy", "code-snapshot", "snapshot-by-name"):
        if where not in tree:
            bad.append(f"{name}: {where} is not in {ref}")
    elif kind in ("twin-same", "twin-older"):
        if where not in archive:
            bad.append(f"{name}: its twin {where} is not a row of the manifest")
    elif kind not in ("empty", "project-note-copy"):
        bad.append(f"{name}: a kind the check does not know: {kind}")

# MANIFEST.md names the same files with the same sha256
named = collections.Counter()
for line in show(f"{HERE}/MANIFEST.md").splitlines():
    m = re.match(r"^\| `([^`]+)` \| `([0-9a-f]{64})` \| ", line)
    if m:
        named[(m.group(1), m.group(2))] += 1
expected = collections.Counter()
for r in rows:
    if len(r) == 8:
        expected[(r[5], r[7]) if r[4] == "extra" else (r[0], r[2])] += 1
for key in sorted(set(named) | set(expected)):
    if named[key] != expected[key]:
        bad.append(f"MANIFEST.md names {key[0]} with sha256 {key[1][:12]}… {named[key]} time(s), manifest.tsv {expected[key]}")

print(f"{ref}: " + ", ".join(f"{kind} {n}" for kind, n in sorted(counts.items())))
print(f"rows of the archive: {len(archive)}; other lifted files: {counts['extra']}; rows of MANIFEST.md with a sha256: {sum(named.values())}")
for line in bad:
    print("NOT HELD:", line)
print("every row holds" if not bad else f"{len(bad)} row(s) do not hold")
sys.exit(1 if bad else 0)
