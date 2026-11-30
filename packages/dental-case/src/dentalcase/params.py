"""The numbers the platform's checks need (`params.yaml`; docs/phase2.md).

A parameter is `pending` (no value: its check reports `not_assessed:param_not_set:<name>`) or `approved` (a value,
its source, who approved it and when). A `test` value exists only inside a test, made with `Params.for_test`: the
shipped file may not hold one. Nothing here holds a number of its own.
"""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from pathlib import Path

import yaml

SCHEMA = "dental-case/params/0.1"
FILE = Path(__file__).with_name("params.yaml")
STATUSES = ("pending", "approved")
KEYS = {"status", "value", "unit", "source", "used_by", "approved_by", "approved_at"}


class ParamsError(ValueError):
    pass


@dataclass(frozen=True)
class Params:
    values: dict          # name -> (status, value)
    origin: str           # "file" or "test"
    file_sha256: str | None = None      # the bytes of the file read (origin "file")

    def value(self, name: str) -> float | None:
        """The value of an approved (or, in a test, a test) parameter; None while it is pending."""
        if name not in self.values:
            raise ParamsError(f"no parameter {name!r}")
        status, value = self.values[name]
        return value if status in ("approved", "test") else None

    @property
    def sha256(self) -> str:
        """What a case document records of the parameters it was built with: the shipped file's sha256, or for test
        values the sha256 of their canonical JSON (such a document is stale for the shipped parameters)."""
        if self.origin == "file":
            return self.file_sha256
        data = json.dumps({"origin": self.origin, "values": {k: list(v) for k, v in sorted(self.values.items())}},
                          sort_keys=True).encode("utf-8")
        return hashlib.sha256(data).hexdigest()

    @staticmethod
    def unset_reason(name: str) -> str:
        return f"not_assessed:param_not_set:{name}"

    @classmethod
    def for_test(cls, **values: float) -> "Params":
        """Every parameter of the shipped file, those given set to a test value, the others pending."""
        base = load()
        unknown = set(values) - set(base.values)
        if unknown:
            raise ParamsError(f"no parameters {sorted(unknown)}")
        merged = {k: (("test", float(values[k])) if k in values else ("pending", None)) for k in base.values}
        return cls(merged, "test")


def _problems(doc) -> list[str]:
    if not isinstance(doc, dict) or doc.get("schema") != SCHEMA or not isinstance(doc.get("params"), dict):
        return [f"not a {SCHEMA} file"]
    out = []
    for name, p in doc["params"].items():
        if not isinstance(p, dict) or set(p) - KEYS or "status" not in p:
            out.append(f"{name}: not a parameter record")
            continue
        status, value = p.get("status"), p.get("value")
        if status not in STATUSES:
            out.append(f"{name}: status {status!r} is not one of {STATUSES} (a test value lives in a test)")
        elif status == "pending" and value is not None:
            out.append(f"{name}: a pending parameter holds no value")
        elif status == "approved":
            if not (isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)):
                out.append(f"{name}: an approved parameter holds a finite number")
            for k in ("source", "approved_by", "approved_at"):
                if not p.get(k):
                    out.append(f"{name}: an approved parameter names its {k}")
    return out


def load(path=None) -> Params:
    raw = Path(path or FILE).read_bytes()
    doc = yaml.safe_load(raw.decode("utf-8"))
    bad = _problems(doc)
    if bad:
        raise ParamsError("; ".join(bad))
    return Params({k: (p["status"], None if p["status"] == "pending" else float(p["value"]))
                   for k, p in doc["params"].items()}, "file", hashlib.sha256(raw).hexdigest())
