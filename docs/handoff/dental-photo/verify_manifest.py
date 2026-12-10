#!/usr/bin/env python3
"""Check MANIFEST.md of this folder against a commit: every row of its tables holds there.

usage, from the root of the clone:
    python3 docs/handoff/dental-photo/verify_manifest.py [REPO [REF]]        (defaults: . and HEAD)
    git fetch origin main && python3 docs/handoff/dental-photo/verify_manifest.py . origin/main

What a row of "Файли пакета" must mean on REF, by its state:
    піднято, вже був  - the file named in the last column is there with the sha256 of the row;
    під штампом       - the file is there, differs from the row's sha256, and its text after the line
                        "Документ створено 30.10.2026; редакція 147." has the sha256 the manifest states below the table;
    в історії         - the file on the commit the row names has the row's sha256, and the file on REF differs;
    відрізняється     - the file is there and differs from the row's sha256.
A row of "Поза пакетом" (a path that starts with docs/ or packages/, then a sha256): the file is there with it.
Exit 0 - every row holds; 1 - the rows that do not are printed. It reads git objects only and changes nothing.
"""
import hashlib
import pathlib
import re
import subprocess
import sys

repo = sys.argv[1] if len(sys.argv) > 1 else "."
ref = sys.argv[2] if len(sys.argv) > 2 else "HEAD"
HERE = pathlib.Path(__file__).resolve().parent
MANIFEST = f"docs/handoff/{HERE.name}/MANIFEST.md"
BYLINE = "\nДокумент створено 30.10.2026; редакція 147.\n\n".encode()


def show(path, at=None):
    done = subprocess.run(["git", "-C", repo, "show", f"{at or ref}:{path}"], capture_output=True)
    return done.stdout if done.returncode == 0 else None


def digest(data):
    return hashlib.sha256(data).hexdigest() if data is not None else None


manifest = show(MANIFEST)
assert manifest is not None, f"{MANIFEST} is not on {ref}"
text = manifest.decode("utf-8")
tail = re.search(r"Решта тексту та сама байт у байт: [\d ]+ байт, sha256 `([0-9a-f]{64})`", text)
bad, counts = [], {}
for line in text.splitlines():
    m = re.match(r"\| `([^`]+)` \| `([0-9a-f]{64})` \| (піднято|вже був|під штампом|в історії|відрізняється) \| `([^`]+)`"
                 r"(?: на коміті `([0-9a-f]{7,40})`)?", line)
    if m:
        rel, sha, state, path, commit = m.groups()
        counts[state] = counts.get(state, 0) + 1
        got = digest(show(path))
        if state in ("піднято", "вже був"):
            if got != sha:
                bad.append(f"{rel} -> {path}: manifest {sha[:12]}, {ref} {'missing' if got is None else got[:12]}")
        elif got is None or got == sha:
            bad.append(f"{rel}: said to differ from {path}, but that file is {'missing' if got is None else 'identical'}")
        elif state == "в історії":
            then = digest(show(path, commit))
            if then != sha:
                bad.append(f"{rel}: {path} on {commit} is {'missing' if then is None else then[:12]}, manifest {sha[:12]}")
        elif state == "під штампом":
            data = show(path)
            cut = data.find(BYLINE)
            rest = digest(data[cut + len(BYLINE):]) if cut >= 0 else None
            if tail is None or rest != tail.group(1):
                bad.append(f"{rel}: the text of {path} after its byline line is not the one the manifest states")
        continue
    m = re.match(r"\| `((?:docs|packages)/[^`]+)` \| `([0-9a-f]{64})` \| ", line)
    if m:
        path, sha = m.groups()
        counts["поза пакетом"] = counts.get("поза пакетом", 0) + 1
        got = digest(show(path))
        if got != sha:
            bad.append(f"{path}: manifest {sha[:12]}, {ref} {'missing' if got is None else got[:12]}")
print(f"{ref}: " + "; ".join(f"{k} {v}" for k, v in counts.items()))
print("every row holds" if not bad else "\n".join(["ROWS THAT DO NOT HOLD:"] + bad))
sys.exit(1 if bad else 0)
