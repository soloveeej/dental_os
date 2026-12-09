"""Put registered model files back where the package's scripts expect them (packages/dental-seg/models/, gitignored).

Reads models/registry.yaml of the repository, looks for *.pt files inside the given zip archives or folders, and
copies only those whose sha256 is registered for dental-seg, under the registry's file name (pilot models, all called
model.pt, go to models/<id>.pt). Nothing else is extracted from an archive. Prints one line per model.

  python3 -I restore_models.py <repo> <archive, folder or .pt file> [...] [--all]     (--all: the pilot models too)
Exit code: 0 every wanted model is in place, 1 one is MISSING, 2 wrong arguments or a registry that cannot be read.
"""
import hashlib, re, sys, zipfile
from pathlib import Path


def registered(repo: Path, pilots: bool = False) -> dict:
    """sha256 -> target file name, for the dental-seg entries of the registry."""
    out, cur = {}, {}
    for line in (repo / "models" / "registry.yaml").read_text(encoding="utf-8").splitlines():
        if line.startswith("archives:"):
            break
        m = re.match(r"^\s+- id: (\S+)", line)
        if m:
            cur = {"id": m.group(1)}
            continue
        m = re.match(r"^\s+(file|sha256): (\S+)", line)
        if m and cur:
            cur[m.group(1)] = m.group(2)
            if "file" in cur and "sha256" in cur and cur["id"].startswith("dental-seg/") and cur["file"].endswith(".pt"):
                if cur["file"] == "model.pt" and not pilots:      # the one-hour pilots of run 2-2: only with --all
                    continue
                name = cur["file"] if cur["file"] != "model.pt" else cur["id"].split("/", 1)[1] + ".pt"
                out[cur["sha256"]] = name
    return out


def sha256_of(fh) -> str:
    h = hashlib.sha256()
    for chunk in iter(lambda: fh.read(1 << 20), b""):
        h.update(chunk)
    return h.hexdigest()


def main(argv) -> int:
    pilots = "--all" in argv
    argv = [a for a in argv if a != "--all"]
    if len(argv) < 3:
        print(__doc__)
        return 2
    repo = Path(argv[1]).resolve()
    if not (repo / "models" / "registry.yaml").is_file():
        print(f"no models/registry.yaml under {repo}: give the path of the dental_os clone first")
        return 2
    want = registered(repo, pilots)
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
