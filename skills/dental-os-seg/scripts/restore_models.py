"""Put registered model files back where the package's scripts expect them (packages/dental-seg/models/, gitignored).

Reads models/registry.yaml of the repository, looks for *.pt files inside the given zip archives or folders, and
copies only those whose sha256 is registered for dental-seg, under the registry's file name. Nothing else is
extracted from an archive. Prints one line per model.

By default it wants the models the package's code and tests use. The research weights - the pilots of run 2-2 (all
called model.pt) and every entry the registry marks `restore: on_request` (the seed replicate of the Phase 1 gate,
the self-training student) - come only with --all; those with a name several files share (model.pt, best.pt,
last.pt) go to models/<id>.pt.

  python3 -I restore_models.py <repo> <archive, folder or .pt file> [...] [--all]     (--all: the research weights too)
Exit code: 0 every wanted model is in place, 1 one is MISSING, 2 wrong arguments or a registry that cannot be read.
"""
import hashlib, re, sys, zipfile
from pathlib import Path


SHARED_NAMES = {"model.pt", "best.pt", "last.pt"}          # names several model files carry: restored as <id>.pt


def registered(repo: Path, research: bool = False) -> dict:
    """sha256 -> target file name, for the dental-seg entries of the registry. Without ``research`` the pilots
    (``file: model.pt``) and the entries marked ``restore: on_request`` are left out."""
    entries, cur = [], None
    for line in (repo / "models" / "registry.yaml").read_text(encoding="utf-8").splitlines():
        if line.startswith("archives:"):
            break
        m = re.match(r"^\s+- id: (\S+)", line)
        if m:
            cur = {"id": m.group(1)}
            entries.append(cur)
            continue
        m = re.match(r"^\s+(file|sha256|restore): (\S+)", line)
        if m and cur is not None:
            cur[m.group(1)] = m.group(2)
    out = {}
    for e in entries:
        if not (e["id"].startswith("dental-seg/") and e.get("file", "").endswith(".pt") and "sha256" in e):
            continue
        if (e["file"] == "model.pt" or e.get("restore") == "on_request") and not research:
            continue
        out[e["sha256"]] = e["id"].split("/", 1)[1] + ".pt" if e["file"] in SHARED_NAMES else e["file"]
    return out


def sha256_of(fh) -> str:
    h = hashlib.sha256()
    for chunk in iter(lambda: fh.read(1 << 20), b""):
        h.update(chunk)
    return h.hexdigest()


def main(argv) -> int:
    research = "--all" in argv
    argv = [a for a in argv if a != "--all"]
    if len(argv) < 3:
        print(__doc__)
        return 2
    repo = Path(argv[1]).resolve()
    if not (repo / "models" / "registry.yaml").is_file():
        print(f"no models/registry.yaml under {repo}: give the path of the dental_os clone first")
        return 2
    want = registered(repo, research)
    if not want:
        print("no dental-seg model entries read from models/registry.yaml: its layout changed - fix registered() first")
        return 2
    dest = repo / "packages" / "dental-seg" / "models"
    dest.mkdir(parents=True, exist_ok=True)
    found = {}
    for sha, name in want.items():                       # a file already there with its registered sha256 is left alone
        if (dest / name).is_file():
            with open(dest / name, "rb") as fh:
                if sha256_of(fh) == sha:
                    found[sha] = None

    def put(sha: str, data: bytes, origin: str) -> None:
        part = dest / (want[sha] + ".part")              # written beside and renamed: a reader never sees half a file
        part.write_bytes(data)
        part.replace(dest / want[sha])
        found[sha] = origin

    for src in map(Path, argv[2:]):
        if not src.exists():
            print(f"not found: {src.name}")
        elif src.is_file() and src.suffix == ".pt":      # a weights file given by itself
            with open(src, "rb") as fh:
                sha = sha256_of(fh)
            if sha in want and sha not in found:
                put(sha, src.read_bytes(), src.name)
            elif sha not in want:
                print(f"not a registered dental-seg model: {src.name}")
        elif src.is_dir():
            for p in sorted(src.rglob("*.pt")):
                with open(p, "rb") as fh:
                    sha = sha256_of(fh)
                if sha in want and sha not in found:
                    put(sha, p.read_bytes(), f"{src.name}/{p.name}")
        elif zipfile.is_zipfile(src):
            with zipfile.ZipFile(src) as z:
                for info in z.infolist():
                    if not info.filename.endswith(".pt"):
                        continue
                    with z.open(info) as fh:
                        sha = sha256_of(fh)
                    if sha in want and sha not in found:
                        put(sha, z.read(info), f"{src.name}:{info.filename}")
        else:
            print(f"skipped (not a folder or a zip): {src.name}")
    for sha, name in sorted(want.items(), key=lambda kv: kv[1]):
        state = "MISSING" if sha not in found else ("already there" if found[sha] is None else f"restored from {found[sha]}")
        print(f"{name:24s} {sha[:16]}  {state}")
    return 0 if len(found) == len(want) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
