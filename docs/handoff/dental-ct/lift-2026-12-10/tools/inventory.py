"""Compare a folder with origin/main by content: for each file its sha256, git blob id, and where main already has it.

usage: inventory.py <clone> <folder> <out.tsv>
Columns: relpath, bytes, sha256, blob, same-content paths in origin/main (';'), same-name paths in origin/main (';').
"""
import collections, hashlib, pathlib, subprocess, sys

clone, folder, out = sys.argv[1], pathlib.Path(sys.argv[2]), pathlib.Path(sys.argv[3])
ls = subprocess.run(["git", "-C", clone, "ls-tree", "-r", "-z", "origin/main"], capture_output=True, check=True).stdout
by_blob, by_name = collections.defaultdict(list), collections.defaultdict(list)
for rec in ls.split(b"\0"):
    if not rec:
        continue
    meta, path = rec.split(b"\t", 1)
    path = path.decode("utf-8")
    by_blob[meta.split()[2].decode()].append(path)
    by_name[path.rsplit("/", 1)[-1]].append(path)
files = sorted(p for p in folder.rglob("*") if p.is_file())
blobs = subprocess.run(["git", "-C", clone, "hash-object", "--no-filters", "--stdin-paths"],
                       input="\n".join(str(p) for p in files), capture_output=True, text=True, check=True).stdout.split()
assert len(blobs) == len(files)
rows, same, named = [], 0, 0
for p, blob in zip(files, blobs):
    raw = p.read_bytes()
    there = by_blob.get(blob, [])
    names = [q for q in by_name.get(p.name, []) if q not in there]
    same += bool(there)
    named += bool(not there and names)
    rows.append("\t".join([str(p.relative_to(folder)), str(len(raw)), hashlib.sha256(raw).hexdigest(), blob,
                           ";".join(there), ";".join(names)]))
out.write_text("relpath\tbytes\tsha256\tblob\tsame_content_in_main\tsame_name_in_main\n" + "\n".join(rows) + "\n", encoding="utf-8")
print(f"{folder.name}: {len(files)} files; same content in origin/main: {same}; not there but a same-named file is: {named}; "
      f"neither: {len(files) - same - named}")
