"""Append-only access and change log with a hash chain (spec 13.2): every read of a photo or a result,
every upload, correction, review and deletion. Each record carries the SHA-256 of the previous one, so
an edited or removed line breaks `verify()`. Records hold identifiers only - never image content,
complaint text or landmark coordinates.
"""
from __future__ import annotations

import hashlib
import json
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

GENESIS = "0" * 64


class AuditLog:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    def _last_hash(self) -> str:
        if not self.path.exists():
            return GENESIS
        last = None
        with self.path.open("rb") as fh:
            for line in fh:
                if line.strip():
                    last = line
        return json.loads(last)["hash"] if last else GENESIS

    def record(self, actor: dict[str, str] | None, action: str, obj: str, **details: Any) -> dict[str, Any]:
        with self._lock:
            entry = {"ts": datetime.now(timezone.utc).isoformat(), "actor": (actor or {}).get("user_id", "anonymous"),
                     "role": (actor or {}).get("role", "none"), "action": action, "object": obj,
                     "details": {k: v for k, v in details.items() if isinstance(v, (str, int, float, bool, type(None)))},
                     "prev": self._last_hash()}
            entry["hash"] = hashlib.sha256(json.dumps(entry, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
            with self.path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
            return entry

    def entries(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        return [json.loads(line) for line in self.path.read_text(encoding="utf-8").splitlines() if line.strip()]

    def verify(self) -> list[str]:
        problems, prev = [], GENESIS
        for n, e in enumerate(self.entries(), 1):
            body = {k: v for k, v in e.items() if k != "hash"}
            if e.get("prev") != prev:
                problems.append(f"line {n}: chain broken")
            if hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False).encode()).hexdigest() != e.get("hash"):
                problems.append(f"line {n}: record altered")
            prev = e.get("hash", "")
        return problems
