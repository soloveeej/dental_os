#!/usr/bin/env python3
"""List the files under the given folders: sha256, size, path. Reads only.

Usage: python3 -I cache_inventory.py <folder> [<folder> ...] > cache-files.tsv
A `.git` folder is not walked: describe a clone with git itself (status, stash, unpushed commits).
"""
import hashlib
import os
import sys


def main(roots: list[str]) -> int:
    if not roots:
        print(__doc__)
        return 2
    rows = []
    for root in roots:
        if os.path.isfile(root):
            rows.append(root)
            continue
        for folder, dirs, files in os.walk(root):
            dirs[:] = [d for d in dirs if d != ".git"]
            rows.extend(os.path.join(folder, f) for f in files)
    for path in sorted(rows):
        try:
            with open(path, "rb") as fh:
                digest = hashlib.sha256(fh.read()).hexdigest()
            print(f"{digest}\t{os.path.getsize(path)}\t{path}")
        except OSError:
            print(f"unreadable\t-1\t{path}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
