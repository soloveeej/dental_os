"""The image installs exactly the hash-locked set, and the committed SBOM is that set (audit P2-07)."""
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LOCK = ROOT / "requirements" / "lock-2026-10-30.hashes.txt"


def _make_sbom():
    spec = importlib.util.spec_from_file_location("make_sbom", ROOT / "scripts" / "make_sbom.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_the_image_installs_the_hash_locked_set_only():
    docker = (ROOT / "docker" / "Dockerfile").read_text(encoding="utf-8")
    assert "--require-hashes -r requirements/lock-2026-10-30.hashes.txt" in docker
    assert "--no-deps ." in docker and '".[api]"' not in docker


def test_the_sbom_is_the_lock():
    m = _make_sbom()
    lock = m.parse_lock(LOCK.read_text(encoding="utf-8"))
    assert lock and all(c["hashes"] for c in lock)
    committed = json.loads((ROOT / "requirements" / "sbom-2026-10-30.cdx.json").read_text(encoding="utf-8"))
    from photoanalysis import __version__
    assert committed == m.sbom(lock, __version__)
