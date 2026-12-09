#!/usr/bin/env python3
"""List the files under the given folders: sha256, size, path. Reads only.

Usage: python3 -I cache_inventory.py --out <file> <folder> [<folder> ...]
  --out <file>  where the list goes; the file itself is left out of the list. Without it the list
                is printed.
A folder that does not exist gives the row `absent`, so that "empty" and "not there" differ.
A git clone is not walked and gives the row `clone`: describe it with git itself (status, stash,
unpushed commits). Not walked either: folders named node_modules or __pycache__, and hidden
folders (a name that begins with a dot: settings, caches and the session's own tokens live there).
A hidden folder is walked only when it is named as a root itself.
The list holds the names of the user's attachments: keep it outside the repository.
"""
import hashlib
import os
import sys

SKIP = {"node_modules", "__pycache__"}


def digest(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def main(roots: list[str]) -> int:
    out = None
    if roots[:1] == ["--out"] and len(roots) > 2:
        out, roots = os.path.realpath(roots[1]), roots[2:]
    if not roots or roots[0].startswith("--"):
        print(__doc__)
        return 2
    rows, lines = [], []
    for root in roots:
        if os.path.isfile(root):
            rows.append(root)
        elif not os.path.isdir(root):
            lines.append(f"absent\t-1\t{root}")
        elif os.path.exists(os.path.join(root, ".git")):
            lines.append(f"clone\t-1\t{root}")
        else:
            for folder, dirs, files in os.walk(root):
                clones = [d for d in dirs if os.path.exists(os.path.join(folder, d, ".git"))]
                lines.extend(f"clone\t-1\t{os.path.join(folder, d)}" for d in clones)
                dirs[:] = [d for d in dirs if d not in clones and d not in SKIP and not d.startswith(".")]
                rows.extend(os.path.join(folder, f) for f in files)
    for path in sorted(rows):
        if out and os.path.realpath(path) == out:
            continue
        try:
            lines.append(f"{digest(path)}\t{os.path.getsize(path)}\t{path}")
        except OSError:
            lines.append(f"unreadable\t-1\t{path}")
    text = "\n".join(lines) + "\n"
    if out:
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with open(out, "w", encoding="utf-8") as fh:
            fh.write(text)
        odd = sum(1 for line in lines if line.startswith(("absent", "unreadable")))
        clones = sum(1 for line in lines if line.startswith("clone"))
        print(f"{len(lines)} rows written to {out}; absent or unreadable: {odd}; clones not walked: {clones}")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
