#!/usr/bin/env python3
"""List the files under the given folders: sha256, size, path. Reads only.

Usage: python3 -I cache_inventory.py <folder> [<folder> ...] > <scratch folder>/cache-files.tsv
A folder that does not exist gives the row `absent`, so that "empty" and "not there" differ.
A `.git` folder is not walked: describe a clone with git itself (status, stash, unpushed commits).
The list holds the names of the user's attachments: keep it outside the repository.
"""
import hashlib
import os
import sys


def digest(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def main(roots: list[str]) -> int:
    if not roots:
        print(__doc__)
        return 2
    rows = []
    for root in roots:
        if os.path.isfile(root):
            rows.append(root)
        elif not os.path.isdir(root):
            print(f"absent\t-1\t{root}")
        else:
            for folder, dirs, files in os.walk(root):
                dirs[:] = [d for d in dirs if d != ".git"]
                rows.extend(os.path.join(folder, f) for f in files)
    for path in sorted(rows):
        try:
            print(f"{digest(path)}\t{os.path.getsize(path)}\t{path}")
        except OSError:
            print(f"unreadable\t-1\t{path}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
