"""Make `web/vendor/three-subset.min.js` from the pinned three.js with the pinned esbuild (decision Д-53).

    cd apps/patient-viewer/vendor
    npm ci --ignore-scripts          # three 0.187.0 and esbuild 0.28.2, as package-lock.json pins them
    python3 build_bundle.py

The bundle holds the parts of three.js the viewer uses (`entry.js`), minified, with three.js's licence comment kept;
three.js's LICENSE goes beside it. `bundle.json` records the versions, the lock file's integrity of both packages and
the sha256 of the entry, the lock file and the bundle: the viewer's test holds the files to it. Same inputs, same
bundle (esbuild is deterministic). `node_modules/` never enters git.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
WEB = HERE.parent / "web" / "vendor"
OUT = WEB / "three-subset.min.js"
ARGS = ["--bundle", "--minify", "--format=esm", "--legal-comments=inline", "--target=es2020"]


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> int:
    lock = json.loads((HERE / "package-lock.json").read_text(encoding="utf-8"))
    pinned = {name: lock["packages"][f"node_modules/{name}"] for name in ("three", "esbuild")}
    for name, entry in pinned.items():
        installed = json.loads((HERE / "node_modules" / name / "package.json").read_text(encoding="utf-8"))
        if installed["version"] != entry["version"]:
            print(f"{name} {installed['version']} is installed, the lock pins {entry['version']}: npm ci first")
            return 1
    WEB.mkdir(parents=True, exist_ok=True)
    subprocess.run([str(HERE / "node_modules" / ".bin" / "esbuild"), "entry.js", *ARGS, f"--outfile={OUT}"],
                   cwd=HERE, check=True)
    shutil.copyfile(HERE / "node_modules" / "three" / "LICENSE", WEB / "THREE-LICENSE.txt")
    record = {"bundle": OUT.name, "bundle_sha256": sha(OUT), "bundle_bytes": OUT.stat().st_size,
              "licence": {"file": "THREE-LICENSE.txt", "sha256": sha(WEB / "THREE-LICENSE.txt"), "spdx": "MIT"},
              "entry_sha256": sha(HERE / "entry.js"), "lock_sha256": sha(HERE / "package-lock.json"),
              "esbuild_args": ARGS,
              "packages": {n: {"version": e["version"], "integrity": e["integrity"], "license": e.get("license")}
                           for n, e in pinned.items()}}
    (WEB / "bundle.json").write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: record[k] for k in ("bundle_sha256", "bundle_bytes")}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
