"""dental-seg-runpod.zip for a pod run: packages/dental-seg at a commit (git archive, so only tracked files), its
commit id in COMMIT, and the listed model files (gitignored) checked against their sha256."""
import hashlib
import io
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

repo, commit, out = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])
models = dict(a.split("=", 1) for a in sys.argv[4:])          # models/name.pt=sha256
tar = subprocess.run(["git", "-C", str(repo), "archive", "--format=tar", f"{commit}:packages/dental-seg"],
                     check=True, capture_output=True).stdout
full = subprocess.run(["git", "-C", str(repo), "rev-parse", "--short", commit], check=True, capture_output=True,
                      text=True).stdout.strip()
n = 0
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
    with tarfile.open(fileobj=io.BytesIO(tar)) as t:
        for m in t.getmembers():
            if m.isfile():
                z.writestr(f"dental-seg/{m.name}", t.extractfile(m).read())
                n += 1
    z.writestr("dental-seg/COMMIT", full + "\n")
    for rel, sha in models.items():
        p = repo / "packages" / "dental-seg" / rel
        got = hashlib.sha256(p.read_bytes()).hexdigest()
        if got != sha:
            raise SystemExit(f"{rel}: sha256 {got} != {sha}")
        z.write(p, f"dental-seg/{rel}")
        n += 1
print(f"{out} {out.stat().st_size / 1e6:.1f} MB, {n} files, commit {full}")
