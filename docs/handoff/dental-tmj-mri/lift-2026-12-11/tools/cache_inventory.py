"""List the files of the session's cache that the inventory of 2026-12-09 does not hold: sha256, size, path,
and - where a file of the repository (its index, so the files being committed count too) has the same content - that file's path.

usage: python3 -I cache_inventory.py REPO_ROOT OLD_INVENTORY ROOT_NAME=DIR [ROOT_NAME=DIR ...] > cache-files-2026-12-11.sha256.txt

A directory that is a clone (it holds a `.git` folder), and a directory two or more levels below a root that
holds more than TREE_LIMIT files, is one line: the number of its files, their bytes, and the sha256 of its
sorted `sha256  relative path` lines. Nothing is read inside `.git` and `.venv` folders. The program reads
and prints; it changes nothing."""
import hashlib
import pathlib
import subprocess
import sys

TREE_LIMIT = 20
repo, old_inventory = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
roots = [a.split("=", 1) for a in sys.argv[3:]]
SKIP_DIRS = {".git", ".venv", "__pycache__", "node_modules", ".pytest_cache", ".ruff_cache"}


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def blob_ids(paths):
    done = subprocess.run(["git", "hash-object", "--stdin-paths"], input="\n".join(map(str, paths)) + "\n",
                          capture_output=True, text=True, check=True)
    return dict(zip(paths, done.stdout.split()))


def files_under(d):
    out = []
    for p in sorted(d.rglob("*")):
        if p.is_symlink() or not p.is_file():
            continue
        if SKIP_DIRS & set(p.relative_to(d).parts[:-1]):
            continue
        out.append(p)
    return out


def is_clone(d):
    return (d / ".git").exists()


tree_of_head = {}
for line in subprocess.run(["git", "-C", str(repo), "ls-files", "-s"], capture_output=True, text=True,
                           check=True).stdout.splitlines():
    meta, path = line.split("\t", 1)
    tree_of_head.setdefault(meta.split()[1], path)

old = {}
for line in old_inventory.read_text(encoding="utf-8").splitlines():
    parts = line.split(None, 2)
    if len(parts) == 3:
        old[parts[2]] = parts[0]

lines, n_same, n_files, n_trees = [], 0, 0, 0


def walk(name, d, depth=0):
    """Files of d one by one; a subdirectory that is a clone, or a deep and large one, becomes one line."""
    global n_same, n_files, n_trees
    singles = []
    for child in sorted(d.iterdir()):
        if child.is_symlink():
            continue
        rel = f"{name}/{child.name}"
        if child.is_dir():
            if child.name in SKIP_DIRS:
                continue
            inside = files_under(child)
            if is_clone(child) or (depth >= 1 and len(inside) > TREE_LIMIT):
                digest = hashlib.sha256()
                total = 0
                for p in inside:
                    digest.update(f"{sha(p)}  {p.relative_to(child).as_posix()}\n".encode())
                    total += p.stat().st_size
                kind = "a clone of the repository" if is_clone(child) else "a folder of many files"
                lines.append(f"{digest.hexdigest()}  {total:>10}  {rel}/  [{len(inside)} files, {kind}]")
                n_trees += 1
            else:
                walk(rel, child, depth + 1)
        elif child.is_file():
            singles.append((rel, child))
    if singles:
        ids = blob_ids([p for _, p in singles])
        for rel, p in singles:
            digest = sha(p)
            if old.get(rel) == digest:
                n_same += 1
                continue
            same_as = tree_of_head.get(ids[p]) if p.stat().st_size else None       # an empty file matches any empty file
            lines.append(f"{digest}  {p.stat().st_size:>10}  {rel}" + (f"  = {same_as}" if same_as else ""))
            n_files += 1


for name, d in roots:
    d = pathlib.Path(d)
    if d.is_dir():
        walk(name, d)
    else:
        lines.append(f"{'-' * 64}  {'-':>10}  {name}/  [no such folder in this session]")

head = subprocess.run(["git", "-C", str(repo), "rev-parse", "--short", "HEAD"], capture_output=True, text=True,
                      check=True).stdout.strip()
print("# Files of the session's cache that the inventory of 2026-12-09 (cache-files.sha256.txt) does not hold, or holds")
print("# with another content. Columns: sha256, bytes, path; `= <path>` names a file of the repository with the same")
print(f"# content (the commit that adds this list, on top of {head}). A line that ends in [N files, …] is a whole")
print("# folder: the bytes of its files and the sha256 of its sorted `sha256  relative path` lines.")
print(f"# {n_files} files and {n_trees} folders listed; {n_same} files stand unchanged in the inventory of 2026-12-09 and are not repeated.")
print("\n".join(lines))
