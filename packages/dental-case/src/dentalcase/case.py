"""Reference parser of the case document (requirements PLT-CASE-01, PLT-CASE-02).

`validate(doc)` checks the JSON Schema and the rules the schema cannot express:

- every null has a reason in `null_reasons` under its JSON pointer, and every reason points to a null;
- study keys and result ids are unique; a study's results point back to it;
- an output lists every source as an accepted result;
- an accepted result has its kind, format, version and review status; a refused one has none of them;
- a validated state names its decision-log record;
- a case that is not synthetic holds no result a module marks as synthetic.

`case_sha256(doc)` is the identity of a case version: the canonical JSON of the whole document.
"""
from __future__ import annotations

import hashlib
import json
from importlib import resources
from pathlib import Path
from typing import Any, Iterator

from jsonschema import Draft202012Validator

from . import vocab


class CaseError(ValueError):
    """The document is not a valid case document. `problems` lists every failed rule."""

    def __init__(self, problems: list[str]):
        super().__init__("; ".join(problems[:10]) + (f" (+{len(problems) - 10} more)" if len(problems) > 10 else ""))
        self.problems = problems


def _schema() -> dict:
    text = resources.files("dentalcase").joinpath("schemas/case.schema.json").read_text(encoding="utf-8")
    return json.loads(text)


_VALIDATOR = Draft202012Validator(_schema())


def canonical_bytes(doc: dict) -> bytes:
    return json.dumps(doc, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def case_sha256(doc: dict) -> str:
    return hashlib.sha256(canonical_bytes(doc)).hexdigest()


def _escape(token: str) -> str:
    return token.replace("~", "~0").replace("/", "~1")


def iter_nulls(node: Any, pointer: str = "") -> Iterator[str]:
    """JSON pointers of every null in the document, outside `null_reasons` itself."""
    if node is None:
        yield pointer
    elif isinstance(node, dict):
        for k, v in node.items():
            if pointer == "" and k == "null_reasons":
                continue
            yield from iter_nulls(v, f"{pointer}/{_escape(str(k))}")
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from iter_nulls(v, f"{pointer}/{i}")


def problems(doc: Any) -> list[str]:
    """Every rule the document breaks (empty: valid)."""
    out = [f"schema: {'/'.join(map(str, e.absolute_path)) or '(root)'}: {e.message[:200]}"
           for e in sorted(_VALIDATOR.iter_errors(doc), key=lambda e: list(map(str, e.absolute_path)))]
    if out:
        return out                      # the rules below assume the schema's shape
    nulls = set(iter_nulls(doc))
    reasons = set(doc["null_reasons"])
    out += [f"null without a reason: {p}" for p in sorted(nulls - reasons)]
    out += [f"reason without a null: {p}" for p in sorted(reasons - nulls)]
    keys = [s["study_key"] for s in doc["studies"]]
    out += [f"duplicate study key: {k}" for k in sorted({k for k in keys if keys.count(k) > 1})]
    ids = [r["result_id"] for r in doc["module_results"]]
    out += [f"duplicate result id: {i}" for i in sorted({i for i in ids if ids.count(i) > 1})]
    by_id = {r["result_id"]: r for r in doc["module_results"]}
    for s in doc["studies"]:
        for rid in s["result_ids"]:
            if rid not in by_id:
                out.append(f"study {s['study_key']}: unknown result {rid}")
            elif by_id[rid]["study_key"] != s["study_key"]:
                out.append(f"result {rid} belongs to {by_id[rid]['study_key']}, not {s['study_key']}")
        if s["modality"] == "attachment" and (s["result_ids"] or s["attachment_kind"] is None):
            out.append(f"study {s['study_key']}: an attachment has a kind and no module results")
        if s["modality"] != "attachment" and s["attachment_kind"] is not None:
            out.append(f"study {s['study_key']}: only an attachment has an attachment kind")
    listed = {rid for s in doc["studies"] for rid in s["result_ids"]}
    out += [f"result {i} is in no study" for i in sorted(set(by_id) - listed)]
    for r in doc["module_results"]:
        fields = ("kind", "format", "format_version", "review")
        if r["accepted"]:
            out += [f"accepted result {r['result_id']} has no {f}" for f in fields if r[f] is None]
            if r["rejection"] is not None:
                out.append(f"accepted result {r['result_id']} has a rejection")
            if r["kind"] is not None and vocab.MODALITY_OF_KIND[r["kind"]] != _modality(doc, r["study_key"]):
                out.append(f"result {r['result_id']} ({r['kind']}) is not a result of a "
                           f"{_modality(doc, r['study_key'])} study")
        else:
            if r["rejection"] is None:
                out.append(f"refused result {r['result_id']} has no rejection")
            out += [f"refused result {r['result_id']} keeps {f}" for f in fields if r[f] is not None]
    outputs = [o["output_id"] for o in doc["outputs"]]
    out += [f"duplicate output: {o}" for o in sorted({o for o in outputs if outputs.count(o) > 1})]
    for o in doc["outputs"]:
        for rid in o.get("sources", []):
            if rid not in by_id or not by_id[rid]["accepted"]:
                out.append(f"output {o['output_id']}: source {rid} is not an accepted result")
    for v in doc["validation"]:
        if v["state"] != "not_validated" and "record" not in v:
            out.append(f"validation of {v['module']} {v['module_version']}: {v['state']} without a record")
    if not doc["synthetic"]:
        out += [f"synthetic result {r['result_id']} in a case that is not synthetic"
                for r in doc["module_results"] if r["synthetic"] is True]
    return out


def _modality(doc: dict, study_key: str) -> str | None:
    return next((s["modality"] for s in doc["studies"] if s["study_key"] == study_key), None)


def validate(doc: Any) -> dict:
    found = problems(doc)
    if found:
        raise CaseError(found)
    return doc


def load(path) -> dict:
    """Read and validate a case document."""
    return validate(json.loads(Path(path).read_text(encoding="utf-8")))
