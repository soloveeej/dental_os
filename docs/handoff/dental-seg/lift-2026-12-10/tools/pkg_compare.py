"""Compare the 30 files of the transfer package (the unpacked folder in the session's scratch) with a ref of the clone.
Prints one row per file: state, sha256, where. Reads only. usage: pkg_compare.py PACK_DIR REPO REF"""
import hashlib, json, subprocess, sys, zipfile
from pathlib import Path
pack, repo, ref = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
def git(*a):
    return subprocess.run(["git", "-C", repo, *a], capture_output=True, text=True, check=True).stdout
tree = {}
for line in git("ls-tree", "-r", ref).splitlines():
    meta, path = line.split("\t", 1)
    tree.setdefault(meta.split()[2], []).append(path)
rows = []
for p in sorted(x for x in pack.rglob("*") if x.is_file()):
    rel = p.relative_to(pack).as_posix()
    data = p.read_bytes()
    sha = hashlib.sha256(data).hexdigest()
    blob = subprocess.run(["git", "-C", repo, "hash-object", "--stdin"], input=data, capture_output=True, check=True).stdout.decode().strip()
    same = [q for q in tree.get(blob, []) if not q.startswith("docs/handoff/dental-seg/")]
    rows.append({"rel": rel, "sha": sha, "bytes": len(data), "same": same})
json.dump(rows, sys.stdout, ensure_ascii=False, indent=1)
