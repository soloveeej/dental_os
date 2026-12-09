#!/usr/bin/env python3
"""The code archive for a pod run: ``dental-seg-runpod-<commit>.zip`` and its ``SHA256SUMS`` file (D-92).

What goes in:
- ``packages/dental-seg`` at a commit, through ``git archive`` — tracked files only, whatever the working tree holds;
- ``COMMIT``: the short id of that commit (the pod scripts print it as ``code commit …`` in ``env.txt``);
- the model files named with ``--model`` (they are gitignored): each must be registered for dental-seg in
  ``models/registry.yaml`` and its sha256 must be the registered one.

Then the archive is read back and checked before anything is said about it: every tracked file is byte-identical to
the commit's blob, nothing else is in it but ``COMMIT`` and the models, the models carry their registered sha256, and
the repository's privacy guard passes on its text files. The script prints the archive's sha256 (also written to
``SHA256SUMS_dental-seg-runpod-<commit>.txt`` for ``shasum -a 256 -c`` on the Mac) and the code sha256 the pod will
print (the same sum as ``dentalseg.bench.code_sha256``, taken over the archive's own source). Entries carry the commit's
time, so building the same commit with the same models twice on one machine gives the same archive; an archive built
elsewhere or by an older tool has another sha256 and the same contents (compare ``COMMIT`` and the code sha256).

Run from anywhere:
    python3 packages/dental-seg/scripts/build_pod_archive.py --commit HEAD --out <folder> \\
        --model teeth3ds_v1.pt --model main_v1.pt

A commit that is not on ``origin/main`` is refused unless ``--allow-unpushed`` is given: the archive's commit is the
one named to the user and recorded in ``docs/STATUS.md``. This script builds and checks the archive; the synthetic
run of the pod script from the extracted archive (``SMOKE=1 … _pipeline``) stays a separate step of the runbook.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import re
import subprocess
import sys
import tarfile
import tempfile
import time
import zipfile
from pathlib import Path

PACKAGE = "packages/dental-seg"
PREFIX = "dental-seg"


def git(repo: Path, *args: str, text: bool = True):
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=text).stdout


def registered_models(repo: Path) -> dict:
    """file name -> sha256 for the dental-seg model entries of ``models/registry.yaml`` (a file name used by several
    entries, like the pilots' ``model.pt``, is left out: it cannot be told apart by name)."""
    out, seen, cur = {}, {}, {}
    for line in (repo / "models" / "registry.yaml").read_text(encoding="utf-8").splitlines():
        if re.match(r"^archives:", line):
            break
        m = re.match(r"^\s+- id: (\S+)", line)
        if m:
            cur = {"id": m.group(1)}
            continue
        m = re.match(r"^\s+(file|sha256): (\S+)", line)
        if m and cur:
            cur[m.group(1)] = m.group(2)
            if "file" in cur and "sha256" in cur and cur["id"].startswith("dental-seg/"):
                seen[cur["file"]] = seen.get(cur["file"], 0) + 1
                out[cur["file"]] = cur["sha256"]
                cur = {}
    return {name: sha for name, sha in out.items() if seen[name] == 1}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def code_sha256(src: Path) -> str:
    """``dentalseg.bench.code_sha256`` over a source tree, without importing it."""
    h = hashlib.sha256()
    for pkg in ("alignerseg", "dentalseg"):
        root = src / pkg
        for p in sorted(root.rglob("*.py")):
            if "__pycache__" in p.parts:
                continue
            h.update(f"{pkg}/{p.relative_to(root).as_posix()}".encode() + b"\0" + p.read_bytes() + b"\0")
    return h.hexdigest()


def build(repo: Path, commit: str, out_dir: Path, models: list, allow_unpushed: bool = False) -> dict:
    short = git(repo, "rev-parse", "--short", f"{commit}^{{commit}}").strip()
    if not allow_unpushed:
        on_main = subprocess.run(["git", "-C", str(repo), "merge-base", "--is-ancestor", short, "origin/main"],
                                 capture_output=True)
        if on_main.returncode != 0:
            raise SystemExit(f"commit {short} is not on origin/main: push it first (or --allow-unpushed for a trial)")
    registry = registered_models(repo)
    picked = []
    for name in models:
        if name not in registry:
            raise SystemExit(f"{name}: not a dental-seg model file of models/registry.yaml (or its name is not unique)")
        path = repo / PACKAGE / "models" / name
        if not path.is_file():
            raise SystemExit(f"{name}: not found in {PACKAGE}/models/ - copy it there from the owner's archive first")
        got = sha256_file(path)
        if got != registry[name]:
            raise SystemExit(f"{name}: sha256 {got} is not the registered {registry[name]}")
        picked.append((name, path, got))

    out_dir.mkdir(parents=True, exist_ok=True)
    zip_path = out_dir / f"dental-seg-runpod-{short}.zip"
    sums_path = out_dir / f"SHA256SUMS_dental-seg-runpod-{short}.txt"
    tar = git(repo, "archive", "--format=tar", f"{short}:{PACKAGE}", text=False)
    # every entry carries the commit's own time, so the same commit and models give the same bytes on this machine
    when = time.gmtime(int(git(repo, "show", "-s", "--format=%ct", short).strip()))[:6]
    n = 0
    tmp_zip = zip_path.with_suffix(".zip.part")

    def put(z, name: str, data: bytes, mode: int = 0o644) -> None:
        info = zipfile.ZipInfo(name, date_time=when)
        info.compress_type = zipfile.ZIP_DEFLATED
        info.external_attr = (0o100000 | mode) << 16
        z.writestr(info, data, compresslevel=6)

    with zipfile.ZipFile(tmp_zip, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        with tarfile.open(fileobj=io.BytesIO(tar)) as t:
            for m in sorted((m for m in t.getmembers() if m.isfile()), key=lambda m: m.name):
                put(z, f"{PREFIX}/{m.name}", t.extractfile(m).read(), 0o755 if m.mode & 0o100 else 0o644)
                n += 1
        put(z, f"{PREFIX}/COMMIT", (short + "\n").encode())
        for name, path, _ in picked:
            put(z, f"{PREFIX}/models/{name}", path.read_bytes())
    try:
        report = verify(repo, short, tmp_zip, picked)
    except BaseException:
        tmp_zip.unlink(missing_ok=True)
        raise
    tmp_zip.replace(zip_path)
    digest = sha256_file(zip_path)
    sums_path.write_text(f"{digest}  {zip_path.name}\n", encoding="utf-8")
    return {"zip": zip_path, "sums": sums_path, "sha256": digest, "commit": short, "tracked": n,
            "models": [(name, sha) for name, _, sha in picked], **report}


def verify(repo: Path, short: str, zip_path: Path, picked: list) -> dict:
    """Read the archive back: tracked files against the commit's blobs, the extras, the models, the guard."""
    tracked = {}
    for line in git(repo, "ls-tree", "-r", short, f"{PACKAGE}/").splitlines():
        meta, path = line.split("\t", 1)
        mode, kind, blob = meta.split()
        if kind == "blob" and mode != "120000":
            tracked[path[len(PACKAGE) + 1:]] = blob
    with tempfile.TemporaryDirectory(prefix="podzip-") as tmp:
        with zipfile.ZipFile(zip_path) as z:
            z.extractall(tmp)
        root = Path(tmp) / PREFIX
        files = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}
        allowed = {"COMMIT"} | {f"models/{name}" for name, _, _ in picked}
        missing, extra = sorted(set(tracked) - files), sorted(files - set(tracked) - allowed)
        if missing or extra:
            raise SystemExit(f"archive differs from commit {short}: missing {missing[:5]}, unexpected {extra[:5]}")
        differ = []
        for rel, blob in tracked.items():
            data = (root / rel).read_bytes()
            if hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest() != blob:
                differ.append(rel)
        if differ:
            raise SystemExit(f"archive differs from commit {short} in {len(differ)} file(s): {differ[:5]}")
        if (root / "COMMIT").read_text(encoding="utf-8").strip() != short:
            raise SystemExit("COMMIT in the archive is not the commit it was built from")
        for name, _, sha in picked:
            if sha256_file(root / "models" / name) != sha:
                raise SystemExit(f"models/{name} in the archive does not carry its registered sha256")
        guard = repo / "scripts" / "guard_private_files.py"
        guarded = "not run (no scripts/guard_private_files.py in this repository)"
        if guard.is_file():
            texts = [str(p) for p in sorted(root.rglob("*")) if p.is_file() and p.suffix not in (".pt", ".pth")]
            r = subprocess.run([sys.executable, str(guard), *texts], capture_output=True, text=True, cwd=repo)
            if r.returncode != 0:
                lines = [ln.replace(str(root) + "/", "") for ln in (r.stdout + r.stderr).splitlines() if ln.strip()]
                raise SystemExit("the privacy guard refused the archive's files:\n  " + "\n  ".join(lines[:20]))
            guarded = f"passed on {len(texts)} files"
        return {"code_sha256": code_sha256(root / "src"), "guard": guarded, "files": len(files)}


def main(argv=None) -> int:
    here = Path(__file__).resolve()
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--repo", type=Path, default=here.parents[3], help="the dental_os clone (default: this file's)")
    ap.add_argument("--commit", default="HEAD", help="the commit to archive (default HEAD)")
    ap.add_argument("--out", type=Path, required=True, help="folder for the archive and its SHA256SUMS file")
    ap.add_argument("--model", action="append", default=[], metavar="FILE",
                    help="a model file of packages/dental-seg/models/ to add, by its registry file name (repeatable)")
    ap.add_argument("--allow-unpushed", action="store_true", help="accept a commit that is not on origin/main")
    a = ap.parse_args(argv)
    r = build(a.repo.resolve(), a.commit, a.out, a.model, a.allow_unpushed)
    print(f"{r['zip']}  {r['zip'].stat().st_size / 1e6:.1f} MB")
    print(f"  commit {r['commit']}: {r['tracked']} tracked files byte-identical to it, COMMIT, "
          f"{len(r['models'])} model file(s); {r['files']} files in all")
    for name, sha in r["models"]:
        print(f"  models/{name}  sha256 {sha} (as registered)")
    print(f"  code sha256 {r['code_sha256'][:16]}  - the run's env.txt must show this and 'code commit {r['commit']}'")
    print(f"  privacy guard: {r['guard']}")
    print(f"  sha256 {r['sha256']}  -> {r['sums'].name}")
    print(f"  on the Mac, next to both files: shasum -a 256 -c {r['sums'].name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
