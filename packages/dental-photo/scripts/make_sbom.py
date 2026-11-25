"""The SBOM of the runtime image (audit 17.11.2026, P2-07): CycloneDX 1.5 JSON from the hash-locked requirements.

    python scripts/make_sbom.py requirements/lock-2026-10-30.hashes.txt requirements/sbom-2026-10-30.cdx.json

One component per locked package - name, version, purl and every SHA-256 the lock allows - plus the module itself.
Licences are not in the lock: they are taken from the installed packages' metadata when the image is scanned
(docs/licenses.md keeps the reviewed list). The output is deterministic (no time stamp, no serial number), so that a
changed SBOM in git always means a changed lock.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REQ = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)==([^\s\\;]+)")
HASH = re.compile(r"--hash=sha256:([0-9a-f]{64})")


def parse_lock(text: str) -> list[dict]:
    out, current = [], None
    for line in text.splitlines():
        m = REQ.match(line)
        if m:
            current = {"name": m.group(1).lower().replace("_", "-"), "version": m.group(2), "hashes": []}
            out.append(current)
        for h in HASH.findall(line):
            if current is None:
                raise ValueError("a hash before any requirement")
            current["hashes"].append(h)
    for c in out:
        if not c["hashes"]:
            raise ValueError(f"{c['name']}: no hash - the lock must be made with --generate-hashes")
    return out


def sbom(lock: list[dict], version: str) -> dict:
    return {
        "bomFormat": "CycloneDX", "specVersion": "1.5", "version": 1,
        "metadata": {"component": {"type": "application", "name": "photo-analysis", "version": version,
                                   "purl": f"pkg:generic/photo-analysis@{version}"}},
        "components": [{"type": "library", "name": c["name"], "version": c["version"],
                        "purl": f"pkg:pypi/{c['name']}@{c['version']}",
                        "hashes": [{"alg": "SHA-256", "content": h} for h in sorted(c["hashes"])]}
                       for c in sorted(lock, key=lambda c: c["name"])]}


def main(argv: list[str]) -> int:
    lock_path, out = Path(argv[0]), Path(argv[1])
    version = re.search(r'^version = "([^"]+)"', (ROOT / "pyproject.toml").read_text(encoding="utf-8"), re.M).group(1)
    doc = sbom(parse_lock(lock_path.read_text(encoding="utf-8")), version)
    out.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    print(f"{out}: {len(doc['components'])} components")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
