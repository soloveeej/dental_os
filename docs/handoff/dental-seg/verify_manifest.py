#!/usr/bin/env python3
"""Check MANIFEST.md of this folder against a commit of the repository.

Every file the manifest calls lifted ("піднято") or already there ("вже був") must be in that commit with the
sha256 the manifest states; every file it says differs ("відрізняється") must be there and must not have that
sha256; every row of the table of files lifted beside the package must hold as well.

usage, from the root of the clone:
    python3 docs/handoff/dental-seg/verify_manifest.py [REPO [REF]]          (defaults: . and HEAD)
    git fetch origin main && python3 docs/handoff/dental-seg/verify_manifest.py . origin/main

Exit 0 - every row holds; 1 - the rows that do not are printed; 2 - the manifest is not in that commit.
It reads git objects only and changes nothing. A file the manifest calls already there ("вже був") belongs to its
package and may be edited after the lift: the row then holds when an earlier version of the file in the commit's
history has the stated sha256, and the script names such files."""
import hashlib
import re
import subprocess
import sys

HERE = "docs/handoff/dental-seg"
STATES = {"піднято": "lifted", "вже був": "already there", "відрізняється": "differs (not lifted)"}


def show(repo, ref, path):
    done = subprocess.run(["git", "-C", repo, "show", f"{ref}:{path}"], capture_output=True)
    return done.stdout if done.returncode == 0 else None


def earlier_version(repo, ref, path, sha):
    """The commit of ref's history at which the file had this sha256, or None."""
    revs = subprocess.run(["git", "-C", repo, "rev-list", ref, "--", path], capture_output=True, text=True).stdout.split()
    for rev in revs:
        data = show(repo, rev, path)
        if data is not None and hashlib.sha256(data).hexdigest() == sha:
            return rev[:7]
    return None


def main(argv):
    repo = argv[1] if len(argv) > 1 else "."
    ref = argv[2] if len(argv) > 2 else "HEAD"
    manifest = show(repo, ref, f"{HERE}/MANIFEST.md")
    if manifest is None:
        print(f"{HERE}/MANIFEST.md is not in {ref}")
        return 2
    bad, edited = [], []
    counts = {name: 0 for name in STATES.values()}
    counts["lifted beside the package"] = 0
    package_row = re.compile(r"\| `([^`]+)` \| `([0-9a-f]{64})` \| (" + "|".join(STATES) + r") \| `([^`]+)`")
    beside_row = re.compile(r"\| `((?:docs|packages)/[^`]+)` \| `([0-9a-f]{64})` \| ")
    for line in manifest.decode("utf-8").splitlines():
        m = package_row.match(line)
        if m:
            name, sha, state, path = m.groups()
            data = show(repo, ref, path)
            got = hashlib.sha256(data).hexdigest() if data is not None else None
            counts[STATES[state]] += 1
            if state == "відрізняється":
                if got is None or got == sha:
                    bad.append(f"{name}: said to differ from {path}, but that file is "
                               f"{'missing' if got is None else 'identical'}")
            elif got != sha:
                rev = earlier_version(repo, ref, path, sha) if state == "вже був" and got is not None else None
                if rev:
                    edited.append(f"{path}: edited since the lift; the manifest's sha256 is the file at {rev}")
                else:
                    bad.append(f"{name} -> {path}: manifest {sha[:12]}, {ref} {'missing' if got is None else got[:12]}")
            continue
        m = beside_row.match(line)
        if m:
            path, sha = m.groups()
            data = show(repo, ref, path)
            got = hashlib.sha256(data).hexdigest() if data is not None else None
            counts["lifted beside the package"] += 1
            if got != sha:
                bad.append(f"{path}: manifest {sha[:12]}, {ref} {'missing' if got is None else got[:12]}")
    print(f"{ref}: " + "; ".join(f"{name} {n}" for name, n in counts.items()))
    if sum(counts.values()) == 0:
        bad.append("no table row was recognised: the manifest's layout changed")
    for line in edited:
        print("note:", line)
    print("every row holds" if not bad else "\n".join(["ROWS THAT DO NOT HOLD:"] + bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
