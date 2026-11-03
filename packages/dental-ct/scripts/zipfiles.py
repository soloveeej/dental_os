"""zipfiles.py OUT.zip BASE item [item ...] - zip files/folders relative to BASE (missing ones skipped)."""
import sys
import zipfile
from pathlib import Path

out, base, items = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3:]
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    for it in items:
        p = base / it
        if p.is_dir():
            for f in sorted(p.rglob("*")):
                if f.is_file():
                    z.write(f, f.relative_to(base))
        elif p.is_file():
            z.write(p, p.relative_to(base))
print(f"[zip] {out}")
