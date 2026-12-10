#!/usr/bin/env python3
"""Check MANIFEST.md of this folder against a commit: every file it calls lifted or already there
is in that commit with the sha256 the manifest states; every file it says differs still differs.

usage, from the root of the clone:
    python3 docs/handoff/dental-tmj-mri/verify_manifest.py [REPO [REF]]     (defaults: . and HEAD)
    git fetch origin main && python3 docs/handoff/dental-tmj-mri/verify_manifest.py . origin/main
Exit 0 - every row holds; 1 - the rows that do not are printed. It reads git objects only and changes nothing."""
import hashlib, re, subprocess, sys
repo = sys.argv[1] if len(sys.argv) > 1 else "."
ref = sys.argv[2] if len(sys.argv) > 2 else "HEAD"


def show(path):
    done = subprocess.run(["git", "-C", repo, "show", f"{ref}:{path}"], capture_output=True)
    return done.stdout if done.returncode == 0 else None


manifest = show("docs/handoff/dental-tmj-mri/MANIFEST.md")
assert manifest is not None, "the manifest is not on " + ref
bad, counts = [], {"lifted": 0, "already there": 0, "differs (not lifted)": 0, "also lifted": 0}
for line in manifest.decode("utf-8").splitlines():
    m = re.match(r"\| `([^`]+)` \| `([0-9a-f]{64})` \| (піднято|вже був|відрізняється) \| `([^`]+)`", line)
    if m:
        rel, sha, state, path = m.groups()
        data = show(path)
        got = hashlib.sha256(data).hexdigest() if data is not None else None
        if state == "відрізняється":
            counts["differs (not lifted)"] += 1
            if got is None or got == sha:
                bad.append(f"{rel}: said to differ from {path}, but that file is {'missing' if got is None else 'identical'}")
            continue
        counts["lifted" if state == "піднято" else "already there"] += 1
        if got != sha:
            bad.append(f"{rel} -> {path}: manifest {sha[:12]}, {ref} {'missing' if got is None else got[:12]}")
        continue
    m = re.match(r"\| `((?:docs|packages)/[^`]+)` \| `([0-9a-f]{64})` \| ", line)
    if m:
        path, sha = m.groups()
        data = show(path)
        got = hashlib.sha256(data).hexdigest() if data is not None else None
        counts["also lifted"] += 1
        if got != sha:
            bad.append(f"{path}: manifest {sha[:12]}, {ref} {'missing' if got is None else got[:12]}")
print(f"{ref}: " + "; ".join(f"{k} {v}" for k, v in counts.items()))
print("every row holds" if not bad else "\n".join(["ROWS THAT DO NOT HOLD:"] + bad))
sys.exit(1 if bad else 0)
