"""The server's access log (brief 5.8; PLT-SEC-01; decision Д-51): every request of the API - who, what, which
object, and how it ended - append-only and hash-chained after dental-photo's audit log (`audit/log.py`): each entry
holds the hash of the one before (`prev`) and its own (`hash`, SHA-256 of its canonical JSON without it); a head file
keeps the count and the last hash, so an entry cut off the end shows too. No calendar date or time (privacy rule 4):
the order is the sequence number. Identifiers only: never a file's content, a note's text or a token. Like the review
journal (`review.py`), it has no secret key: it shows an edited, removed or cut-off entry, not a whole log rewritten.
"""
from __future__ import annotations

import hashlib
import json
import os
import threading
from pathlib import Path

from . import locks

SCHEMA = "dental-case/access/0.1"
LOG = "access/log.jsonl"
HEAD = "access/log.head.json"
LOCK = "access/log.lock"
GENESIS = "0" * 64
OUTCOMES = ("allowed", "denied", "refused", "not_found", "error")
KEYS = {"schema", "seq", "prev", "actor", "action", "object", "outcome", "hash"}


def _canonical(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _hash(entry: dict) -> str:
    return hashlib.sha256(_canonical({k: v for k, v in entry.items() if k != "hash"})).hexdigest()


class AccessLog:
    def __init__(self, case_dir):
        self.dir = Path(case_dir)
        self._lock = threading.Lock()

    def _entries(self) -> list[dict]:
        path = self.dir / LOG
        if not path.exists():
            return []
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]

    def record(self, actor, action: str, obj: str, outcome: str) -> dict:
        """Append one entry; `actor`: a roles.Actor or None (a request without a valid token)."""
        if outcome not in OUTCOMES:
            raise ValueError(f"unknown outcome {outcome!r}")
        (self.dir / LOG).parent.mkdir(parents=True, exist_ok=True)
        with self._lock, locks.exclusive(self.dir / LOCK, "a write of the access log", wait=10.0):
            head = self._head()
            seq = (head or {}).get("count") or 0
            entry = {"schema": SCHEMA, "seq": seq + 1, "prev": (head or {}).get("hash") or GENESIS,
                     "actor": {"role": actor.role, "id": actor.id} if actor is not None else None,
                     "action": action, "object": obj, "outcome": outcome}
            entry["hash"] = _hash(entry)
            fd = os.open(self.dir / LOG, os.O_CREAT | os.O_WRONLY | os.O_APPEND, 0o600)
            try:
                os.write(fd, _canonical(entry) + b"\n")
                os.fsync(fd)
            finally:
                os.close(fd)
            from .build import _atomic_write
            _atomic_write(self.dir / HEAD, _canonical({"count": entry["seq"], "hash": entry["hash"]}) + b"\n")
            return entry

    def _head(self):
        path = self.dir / HEAD
        if not path.exists():
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return {"count": None, "hash": None}

    def problems(self) -> list[str]:
        """Why the log is not intact (empty when it is): a line that is not an entry, a broken chain, an altered
        entry, a head that does not match its end."""
        try:
            entries = self._entries()
        except (UnicodeDecodeError, json.JSONDecodeError):
            return ["a line of the access log is not JSON"]
        out, prev = [], GENESIS
        for n, e in enumerate(entries, 1):
            if not isinstance(e, dict) or set(e) != KEYS or e.get("seq") != n or e.get("schema") != SCHEMA:
                out.append(f"entry {n}: not an entry of the access log")
                continue
            if e["prev"] != prev:
                out.append(f"entry {n}: chain broken")
            if e["hash"] != _hash(e):
                out.append(f"entry {n}: entry altered")
            prev = e["hash"]
        head = self._head()
        if head is None:
            if entries:
                out.append("the head is missing: the end of the log cannot be checked")
        elif head != {"count": len(entries), "hash": prev}:
            out.append(f"the log ends at entry {len(entries)}, its head at entry {head.get('count')}: entries were cut "
                       "off or added outside the server")
        return out
