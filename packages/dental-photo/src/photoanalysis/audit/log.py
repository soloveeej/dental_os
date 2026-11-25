"""Append-only access and change log with a hash chain (spec 13.2): every read of a photo or a result,
every upload, correction, review and deletion. Each record carries the SHA-256 of the previous one, so
an edited or removed line breaks `verify()`. Records hold identifiers only - never image content,
complaint text or landmark coordinates; the API admits only pseudonymous case ids (audit P2-16).

The head (audit P2-16): a chain shows an edited or a removed line in the middle, but not lines cut off its end. After
every record the log writes its head - the number of records and the hash of the last - next to it
(`<log>.head.json`), with an HMAC under a key derived from the store's master key, so that a head rewritten
without the key does not verify. `verify()` holds the log to its head; `photoanalysis audit-verify` prints the head
so that it can be kept elsewhere (the external anchor: an end cut off together with its head still differs from a
head written down earlier) and compares the log with such a kept head.

Not done: the log is plain text on the clinic computer (whether its records are personal data, and for how long it
is kept, is a question to the lawyer - audit 9.4, question 4).
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

GENESIS = "0" * 64


def head_key(master_key: bytes) -> bytes:
    """The key of the log's head, derived from the store's master key (never the master key itself)."""
    return hashlib.sha256(b"photoanalysis audit head v1\x00" + master_key).digest()


class AuditLog:
    def __init__(self, path: str | Path, key: bytes | None = None):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.head_path = self.path.with_name(self.path.name + ".head.json")
        self._key = key
        self._lock = threading.Lock()

    def _mac(self, count: int, last: str) -> str | None:
        if self._key is None:
            return None
        return hmac.new(self._key, f"{count}:{last}".encode(), hashlib.sha256).hexdigest()

    def head(self) -> dict[str, Any] | None:
        if not self.head_path.exists():
            return None
        try:
            return json.loads(self.head_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            return {"count": None, "hash": None, "mac": None}

    def _last_hash(self) -> str:
        if not self.path.exists():
            return GENESIS
        last = None
        with self.path.open("rb") as fh:
            for line in fh:
                if line.strip():
                    last = line
        return json.loads(last)["hash"] if last else GENESIS

    def _write_head(self, count: int, last: str) -> None:
        tmp = self.head_path.with_name(f".{self.head_path.name}.tmp")
        tmp.write_text(json.dumps({"count": count, "hash": last, "mac": self._mac(count, last)}), encoding="utf-8")
        os.replace(tmp, self.head_path)

    def record(self, actor: dict[str, str] | None, action: str, obj: str, **details: Any) -> dict[str, Any]:
        with self._lock:
            entry = {"ts": datetime.now(timezone.utc).isoformat(), "actor": (actor or {}).get("user_id", "anonymous"),
                     "role": (actor or {}).get("role", "none"), "action": action, "object": obj,
                     "details": {k: v for k, v in details.items() if isinstance(v, (str, int, float, bool, type(None)))},
                     "prev": self._last_hash()}
            entry["hash"] = hashlib.sha256(json.dumps(entry, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
            with self.path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
            self._write_head(len(self.entries()), entry["hash"])
            return entry

    def entries(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        return [json.loads(line) for line in self.path.read_text(encoding="utf-8").splitlines() if line.strip()]

    def verify(self, expected: tuple[int, str] | None = None) -> list[str]:
        """Problems of the chain, of the log against its head, and - given a head kept elsewhere, ``(count, hash)``
        - of the log against that; empty when none."""
        problems, prev = [], GENESIS
        entries = self.entries()
        for n, e in enumerate(entries, 1):
            body = {k: v for k, v in e.items() if k != "hash"}
            if e.get("prev") != prev:
                problems.append(f"line {n}: chain broken")
            if hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False).encode()).hexdigest() != e.get("hash"):
                problems.append(f"line {n}: record altered")
            prev = e.get("hash", "")
        last = entries[-1].get("hash") if entries else GENESIS
        head = self.head()
        if head is None:
            if entries:
                problems.append("the head is missing: the end of the log cannot be checked")
        else:
            if head.get("count") != len(entries) or head.get("hash") != last:
                problems.append(f"the log ends at record {len(entries)}, its head at record {head.get('count')}: "
                                "records were cut off or added outside the log")
            if self._key is not None and not hmac.compare_digest(str(head.get("mac")),
                                                                 str(self._mac(head.get("count"), head.get("hash")))):
                problems.append("the head was not written with the log's key")
        if expected is not None:
            count, digest = expected
            if count > len(entries) or (entries[count - 1].get("hash") if count else GENESIS) != digest:
                problems.append(f"the log does not contain the head kept elsewhere (record {count})")
        return problems
