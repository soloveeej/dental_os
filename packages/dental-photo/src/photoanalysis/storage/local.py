"""Encrypted object store on the local disk (spec 13.2), the stand-in for SeaweedFS + KMS in development.

Envelope encryption: every object gets its own random 256-bit data key (AES-256-GCM); the data key is
wrapped with the master key (AES-256-GCM, from $PHOTOANALYSIS_MASTER_KEY or a KMS in production). Deleting
an object removes its ciphertext and its wrapped key (crypto-shredding), so backups of the ciphertext are
useless without the key file. Object metadata (kind, case, created_at) is stored encrypted next to it.

Data minimisation: the service keeps the normalised master copy (technical EXIF only, no GPS) and the
SHA-256 of the original upload; it does not keep the original bytes (spec 4.1, 13.2).
"""
from __future__ import annotations

import base64
import json
import os
import secrets
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

MAGIC = b"PAE1"


class StorageConfigError(RuntimeError):
    pass


def load_master_key(root: Path, insecure_dev: bool = False) -> bytes:
    raw = os.environ.get("PHOTOANALYSIS_MASTER_KEY")
    if raw:
        key = base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4))
        if len(key) != 32:
            raise StorageConfigError("PHOTOANALYSIS_MASTER_KEY must be 32 bytes (base64url)")
        return key
    if not insecure_dev:
        raise StorageConfigError("no master key: set PHOTOANALYSIS_MASTER_KEY (base64url, 32 bytes) or use a KMS")
    path = root / ".dev-master-key"
    if not path.exists():  # development only: a key file next to the data is NOT protection at rest
        root.mkdir(parents=True, exist_ok=True)
        path.write_bytes(secrets.token_bytes(32))
        os.chmod(path, 0o600)
    return path.read_bytes()


class LocalStore:
    def __init__(self, root: str | Path, master_key: bytes):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self._master = AESGCM(master_key)

    def _path(self, kind: str, obj_id: str) -> Path:
        if not kind.replace("_", "").isalnum() or "/" in obj_id or obj_id.startswith("."):
            raise ValueError("bad object path")
        return self.root / kind / f"{obj_id}.bin"

    def put(self, kind: str, obj_id: str, data: bytes, meta: dict[str, Any] | None = None) -> None:
        dk = AESGCM.generate_key(256)
        n_k, n_d, n_m = secrets.token_bytes(12), secrets.token_bytes(12), secrets.token_bytes(12)
        aad = f"{kind}/{obj_id}".encode()
        wrapped = self._master.encrypt(n_k, dk, aad)
        meta = {"kind": kind, "id": obj_id, "created_at": datetime.now(timezone.utc).isoformat(), **(meta or {})}
        body = AESGCM(dk).encrypt(n_d, data, aad)
        meta_ct = AESGCM(dk).encrypt(n_m, json.dumps(meta).encode(), aad)
        header = json.dumps({"k": base64.b64encode(wrapped).decode(), "nk": base64.b64encode(n_k).decode(),
                             "nd": base64.b64encode(n_d).decode(), "nm": base64.b64encode(n_m).decode(),
                             "m": base64.b64encode(meta_ct).decode()}).encode()
        path = self._path(kind, obj_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_bytes(MAGIC + len(header).to_bytes(4, "big") + header + body)
        os.replace(tmp, path)

    def _open(self, kind: str, obj_id: str) -> tuple[dict[str, Any], bytes, AESGCM, bytes, bytes]:
        raw = self._path(kind, obj_id).read_bytes()
        if raw[:4] != MAGIC:
            raise ValueError("not an encrypted object")
        n = int.from_bytes(raw[4:8], "big")
        header = json.loads(raw[8:8 + n])
        aad = f"{kind}/{obj_id}".encode()
        dk = self._master.decrypt(base64.b64decode(header["nk"]), base64.b64decode(header["k"]), aad)
        return header, raw[8 + n:], AESGCM(dk), base64.b64decode(header["nd"]), aad

    def get(self, kind: str, obj_id: str) -> bytes:
        _, body, aes, nd, aad = self._open(kind, obj_id)
        return aes.decrypt(nd, body, aad)

    def meta(self, kind: str, obj_id: str) -> dict[str, Any]:
        header, _, aes, _, aad = self._open(kind, obj_id)
        return json.loads(aes.decrypt(base64.b64decode(header["nm"]), base64.b64decode(header["m"]), aad))

    def exists(self, kind: str, obj_id: str) -> bool:
        return self._path(kind, obj_id).exists()

    def delete(self, kind: str, obj_id: str) -> bool:
        path = self._path(kind, obj_id)
        if not path.exists():
            return False
        size = path.stat().st_size
        with open(path, "r+b") as fh:  # overwrite before unlinking (best effort on journaling filesystems)
            fh.write(secrets.token_bytes(size))
        path.unlink()
        return True

    def put_json(self, kind: str, obj_id: str, doc: Any, meta: dict[str, Any] | None = None) -> None:
        self.put(kind, obj_id, json.dumps(doc, ensure_ascii=False).encode("utf-8"), meta)

    def get_json(self, kind: str, obj_id: str) -> Any:
        return json.loads(self.get(kind, obj_id))

    def list(self, kind: str) -> Iterator[str]:
        d = self.root / kind
        if d.exists():
            for p in sorted(d.glob("*.bin")):
                yield p.stem

    def purge(self, kind: str, older_than_days: int, now: datetime | None = None) -> list[str]:
        """Retention policy: delete objects of `kind` created more than `older_than_days` ago."""
        cutoff = (now or datetime.now(timezone.utc)) - timedelta(days=older_than_days)
        removed = []
        for obj_id in list(self.list(kind)):
            created = datetime.fromisoformat(self.meta(kind, obj_id)["created_at"])
            if created < cutoff:
                self.delete(kind, obj_id)
                removed.append(obj_id)
        return removed

    def wipe(self) -> None:  # tests only
        shutil.rmtree(self.root, ignore_errors=True)
