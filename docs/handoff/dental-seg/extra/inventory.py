"""Inventory of files in the session cache: size, sha256; for zips - entry count, unpacked size, model files inside
(with their sha256) and whether the archive is in the repository's registry (models/registry.yaml, archives:)."""
import hashlib, re, sys, zipfile
from pathlib import Path

registry = Path(sys.argv[1]).read_text(encoding="utf-8")
reg_sha = set(re.findall(r"sha256: ([0-9a-f]{64})", registry))
rows = []
for root in sys.argv[2:]:
    for p in sorted(Path(root).rglob("*")):
        if not p.is_file():
            continue
        h = hashlib.sha256()
        with open(p, "rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""):
                h.update(chunk)
        sha = h.hexdigest()
        note = "registry: yes" if sha in reg_sha else ""
        if p.suffix == ".zip":
            try:
                z = zipfile.ZipFile(p)
                infos = z.infolist()
                pts = [i for i in infos if i.filename.endswith((".pt", ".pth"))]
                parts = [f"{len(infos)} entries, {sum(i.file_size for i in infos) / 1e6:.1f} MB unpacked"]
                for i in pts:
                    hh = hashlib.sha256()
                    with z.open(i) as fh:
                        for chunk in iter(lambda: fh.read(1 << 20), b""):
                            hh.update(chunk)
                    parts.append(f"{i.filename} {hh.hexdigest()[:16]}{' (registry)' if hh.hexdigest() in reg_sha else ' (NOT in registry)'}")
                note = (note + "; " if note else "registry: no; ") + "; ".join(parts)
            except Exception as e:
                note += f" zip error: {e}"
        rows.append((str(p), p.stat().st_size, sha, note))
for path, size, sha, note in rows:
    print(f"{size}\t{sha}\t{path}\t{note}")
