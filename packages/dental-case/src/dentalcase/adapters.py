"""Read-only adapters, one per module (requirements PLT-ADP-01…04; brief, sections 5.5 and 9).

An adapter reads one output file of its module and returns what the case document records about it. It checks
the file against the module's own schema (a copy in `module_schemas/`, held to the original by a repository
test) or, for dental-ct, against `ct_contract.yaml`; it refuses an unknown format, version, status value or key.
It never writes to the file and never interprets a finding: statuses, blocks and side checks are carried as the
module's own codes, verbatim (`field=value`). The only translation is the review status, through
`status_map.yaml`.
"""
from __future__ import annotations

import copy
import hashlib
import json
from dataclasses import dataclass, field
from functools import lru_cache
from importlib import resources
from pathlib import Path
from typing import Any

import yaml
from jsonschema import Draft202012Validator

MODULES = ("dental-seg", "dental-ct", "dental-ceph", "dental-tmj-mri", "dental-photo")
RESULT_FIELDS = ("kind", "format", "format_version", "module_version", "subject", "synthetic",
                 "source_review_status", "review", "mode", "refusal", "module_blocks", "contents", "laterality")


class Refused(Exception):
    """The platform does not accept the file (requirement PLT-ADP-01)."""

    def __init__(self, code: str, *codes: str):
        super().__init__(code)
        self.code, self.codes = code, [c for c in codes if c][:20]


@dataclass
class Read:
    module: str
    sha256: str
    accepted: bool
    fields: dict = field(default_factory=dict)       # the module_result fields of RESULT_FIELDS
    nulls: dict = field(default_factory=dict)        # field -> {"reason": ..., "codes": [...]} for null fields
    rejection: dict | None = None


def _data(name: str) -> str:
    return resources.files("dentalcase").joinpath(name).read_text(encoding="utf-8")


@lru_cache(maxsize=None)
def status_map() -> dict:
    return yaml.safe_load(_data("status_map.yaml"))


@lru_cache(maxsize=None)
def ct_contract() -> dict:
    return yaml.safe_load(_data("ct_contract.yaml"))


@lru_cache(maxsize=None)
def _validator(module: str, name: str) -> Draft202012Validator:
    return Draft202012Validator(json.loads(_data(f"module_schemas/{module}/{name}")))


def data_sha256(name: str) -> str:
    return hashlib.sha256(resources.files("dentalcase").joinpath(name).read_bytes()).hexdigest()


def code(name: str, value: Any) -> str:
    """A module's own value as a verbatim code `name=value` (no free text reaches the case document)."""
    text = "null" if value is None else (str(value).lower() if isinstance(value, bool) else str(value))
    out = f"{name}={text}"
    safe = "".join(ch if (ch.isascii() and ch.isalnum()) or ch in "_.:=/+-" else "_" for ch in out)
    return safe[:120]


def review_of(module: str, value: Any) -> str:
    table = status_map()["modules"][module]["map"]
    if value not in table:
        raise Refused("unknown_status", code("review_status", value))
    return table[value]


def _schema_check(module: str, name: str, doc: dict) -> None:
    errors = sorted(_validator(module, name).iter_errors(doc), key=lambda e: list(map(str, e.absolute_path)))
    if errors:
        raise Refused("schema_invalid", *("/".join(map(str, e.absolute_path)) or "root" for e in errors[:5]))


class _Out:
    """Collects the fields of one result; a null gets its reason here or the result is not built."""

    def __init__(self):
        self.fields: dict = {}
        self.nulls: dict = {}

    def set(self, name: str, value: Any, reason: str | None = None, *codes: str) -> None:
        self.fields[name] = value
        if value is None:
            if reason is None:
                raise AssertionError(f"null {name} without a reason")
            self.nulls[name] = {"reason": reason, **({"codes": list(codes)} if codes else {})}

    def done(self) -> tuple[dict, dict]:
        missing = [f for f in RESULT_FIELDS if f not in self.fields]
        if missing:
            raise AssertionError(f"adapter left {missing} unset")
        return self.fields, self.nulls


# ------------------------------------------------------------------------------------------------ dental-seg
def _seg(doc: dict) -> _Out:
    if doc.get("schema") != "dental-seg/2.0":
        raise Refused("unknown_format", code("schema", doc.get("schema")))
    # the module's current draft only: a document of an earlier draft is refused (re-run dental-seg on it)
    if doc.get("schema_draft") != "2.0.0-draft.5":
        raise Refused("unknown_version", code("schema_draft", doc.get("schema_draft")))
    _schema_check("dental-seg", "dental-seg-2.0.schema.json", doc)
    o = _Out()
    o.set("kind", "scan_segmentation")
    o.set("format", "dental-seg/2.0")
    o.set("format_version", doc["schema_draft"])
    o.set("module_version", (doc["meta"].get("producer") or {}).get("version"), "not_provided_by_module",
          "meta.producer.version")
    o.set("subject", {"pseudonym": doc["id_patient"], "study_ref": doc["scan_id"]})
    o.set("synthetic", None, "not_provided_by_module", "dental-seg/2.0")
    o.set("source_review_status", doc["meta"]["status"])
    o.set("review", review_of("dental-seg", doc["meta"]["status"]))
    o.set("mode", None, "not_provided_by_module", "dental-seg/2.0")
    flags = doc["quality"]["flags"]
    refuse = [code("quality.flags", f["code"]) for f in flags if f["severity"] == "refuse"]
    o.set("refusal", {"codes": refuse} if refuse else None, "not_applicable")
    blocks = [code("quality.flags." + f["severity"], f["code"]) for f in flags if f["severity"] != "refuse"]
    if doc["meta"].get("deferred_reason"):
        blocks.append(code("meta.deferred_reason", doc["meta"]["deferred_reason"]))
    blocks += [code("tags", t) for t in doc["tags"] if t == "deferred"]
    o.set("module_blocks", sorted(set(blocks)))
    o.set("contents", [code("jaw", doc["jaw"])])
    side = [code("quality.flags", f["code"]) for f in flags if f["code"] in
            ("possibly_mirrored", "chirality_conflict", "jaw_label_conflict", "jaw_label_unverified",
             "orientation_uncertain")]
    # dental-seg has no clinician's side confirmation: its side comes from the side table (conventions.md §3)
    o.set("laterality", {"source_status": side or ["side_table=conv-1"], "side_confirmed": None})
    o.nulls["laterality.side_confirmed"] = {"reason": "not_provided_by_module", "codes": ["dental-seg/2.0"]}
    return o


# ------------------------------------------------------------------------------------------------ dental-ct
def _ct_keys(doc: dict, spec: dict) -> None:
    keys = set(doc)
    missing = sorted(set(spec["required"]) - keys)
    extra = sorted(keys - set(spec["required"]) - set(spec["optional"]))
    if missing:
        raise Refused("missing_keys", *missing)
    if extra:
        raise Refused("unexpected_keys", *extra)


def _ct(doc: dict) -> _Out:
    contract = ct_contract()
    fmt = doc.get("schema_version")
    if fmt not in contract["formats"]:
        raise Refused("unknown_format" if not str(fmt).startswith(("ct_", "planner_export")) else "unknown_version",
                      code("schema_version", fmt))
    spec = contract["formats"][fmt]
    if "variants" in spec:
        variant = doc.get("coordinate_system")
        if variant is None and doc.get("status") == "not_assessable":
            variant = "status: not_assessable"
        if variant not in spec["variants"]:
            raise Refused("unknown_format", code("coordinate_system", variant))
        spec = spec["variants"][variant]
    _ct_keys(doc, spec)
    if doc["study_kind"] not in contract["study_kinds"]:
        raise Refused("unknown_status", code("study_kind", doc["study_kind"]))
    if doc["study_kind"] == "clinic":
        # decision Г-5: no clinic study through dental-ct until its R-SEC-10 protocol register exists
        raise Refused("clinic_study_without_protocol", code("study_kind", "clinic"))
    prov = doc["provenance"]
    o = _Out()
    o.set("kind", spec["kind"])
    o.set("format", fmt)
    o.set("format_version", fmt)
    o.set("module_version", ((prov.get("software") or {}).get("version")), "not_provided_by_module",
          "provenance.software.version")
    o.set("subject", {"pseudonym": doc["patient_pseudo_id"], "study_ref": doc["study_id"]})
    if doc["patient_pseudo_id"] is None:
        o.nulls["subject.pseudonym"] = {"reason": "not_provided_by_module", "codes": [code("study_kind", doc["study_kind"])]}
    o.set("synthetic", doc["study_kind"] == "phantom")
    review = (doc.get("review") or {}).get("status")
    if fmt == "ct_fusion.v0.2":
        o.set("source_review_status", None, "not_provided_by_module", "ct_fusion.v0.2")
        # the fusion file carries no review of its own: it is a part of the analysis it was written with
        o.set("review", "unreviewed")
    else:
        o.set("source_review_status", review)
        o.set("review", review_of("dental-ct", review))
    mode = prov.get("mode")
    if mode not in ("clinical", "research"):
        raise Refused("unknown_status", code("provenance.mode", mode))
    o.set("mode", mode)
    o.set("refusal", None, "not_applicable")
    blocks: list[str] = []
    qa = doc.get("qa") or {}
    orient = qa.get("orientation") or {}
    if "status" in orient and orient["status"] not in contract["orientation_statuses"]:
        raise Refused("unknown_status", code("qa.orientation.status", orient["status"]))
    if fmt == "ct_analysis.v0.2":
        if not contract["orientation_statuses"].get(orient.get("status"), False):
            blocks.append(code("qa.orientation.status", orient.get("status")))
        blocks += [code("qa.orientation.problems", p) for p in orient.get("problems", [])]
        dent = qa.get("dentition") or {}
        if dent.get("blocked"):
            blocks.append(code("qa.dentition.blocked", True))
            blocks += [code("qa.dentition.basis", b) for b in dent.get("basis", [])]
        if qa.get("status") is not None:
            blocks.append(code("qa.status", qa["status"]))
        blocks += [code("qa.checks_not_run", c) for c in qa.get("checks_not_run", [])]
        if "blocked" in doc:
            blocks.append(code("blocked.rule", doc["blocked"].get("rule")))
            blocks += [code("blocked.reasons", r) for r in doc["blocked"].get("reasons", [])]
        blocks += [code("not_assessed", k) for k in (doc.get("not_assessed") or {})]
    elif fmt == "ct_fusion.v0.2":
        for jaw in ("upper", "lower"):
            part = doc[jaw] or {}
            if "error" in part:
                blocks.append(code(f"{jaw}.error", "present"))
            blocks += [code(f"{jaw}.numbering_disagreements", str(d)) for d in part.get("numbering_disagreements", [])]
    elif doc.get("status") == "not_assessable":
        blocks.append(code("status", "not_assessable"))
        blocks += [code("reasons", r) for r in doc.get("reasons", [])]
    o.set("module_blocks", sorted(set(blocks)))
    o.set("contents", None, "not_implemented_in_this_version", "platform_phase=2")
    if fmt == "ct_analysis.v0.2":
        o.set("laterality", {"source_status": [code("qa.orientation.status", orient.get("status"))],
                             "side_confirmed": contract["orientation_statuses"].get(orient.get("status"), False)})
    else:
        o.set("laterality", None, "not_provided_by_module", fmt)
    return o


# ------------------------------------------------------------------------------------------------ dental-ceph
def _ceph(doc: dict) -> _Out:
    module = doc.get("module")
    if not isinstance(module, dict) or module.get("name") != "dental-ceph":
        raise Refused("unknown_format", code("module", "missing"))
    if doc.get("schema_version") != "1.21":
        raise Refused("unknown_version", code("schema_version", doc.get("schema_version")))
    _schema_check("dental-ceph", "ceph.schema.json", doc)
    o = _Out()
    o.set("kind", "ceph_analysis")
    o.set("format", "dental-ceph/ceph")
    o.set("format_version", doc["schema_version"])
    o.set("module_version", doc["module"]["version"])
    o.set("subject", {"pseudonym": doc["case_id"], "study_ref": f"{doc['case_id']}_{doc['study']}"})
    o.set("synthetic", None, "not_provided_by_module", "ceph=1.21")
    o.set("source_review_status", doc["review"]["status"])
    o.set("review", review_of("dental-ceph", doc["review"]["status"]))
    o.set("mode", None, "not_provided_by_module", "ceph=1.21")
    o.set("refusal", None, "not_applicable")
    blocks = [code("flags", f) for f in doc.get("flags", [])]
    orient = doc["orientation"]
    if orient.get("profile_side_check") != "consistent":
        blocks.append(code("orientation.profile_side_check", orient.get("profile_side_check")))
    if doc["scale"].get("status") != "absolute":
        blocks.append(code("scale.status", doc["scale"].get("status")))
    if doc["patient"].get("age_years") is None:
        blocks.append(code("patient.age_years", None))
    counts: dict[str, int] = {}
    for m in doc["measurements"].values():
        counts[m["status"]] = counts.get(m["status"], 0) + 1
    blocks += [code(f"measurements.status.{s}", n) for s, n in sorted(counts.items()) if s != "ok"]
    o.set("module_blocks", sorted(set(blocks)))
    # the age the module measured with (its norms and status depend on it): checked against the clinician's
    o.set("contents", [code("patient.age_years", doc["patient"].get("age_years"))])
    o.set("laterality", {"source_status": [code("orientation.profile_in_file", orient.get("profile_in_file")),
                                           code("orientation.profile_side_check", orient.get("profile_side_check"))],
                         "side_confirmed": orient.get("profile_side_check") == "consistent"})
    return o


# ------------------------------------------------------------------------------------------------ dental-tmj-mri
def _tmj(doc: dict) -> _Out:
    version = doc.get("schema_version")
    if "joints" in doc and "study" in doc:
        kind, name, want = "tmj_findings", "tmj_findings.schema.json", "0.12.0"
    elif "null_means" in doc:
        kind, name, want = "tmj_flags", "tmj_flags.schema.json", "0.5.0"
    else:
        raise Refused("unknown_format", code("schema_version", version))
    if version != want:
        raise Refused("unknown_version", code("schema_version", version))
    _schema_check("dental-tmj-mri", name, doc)
    o = _Out()
    o.set("kind", kind)
    o.set("format", kind)
    o.set("format_version", version)
    if not str(doc.get("intended_use", "")).startswith("Research use only"):
        raise Refused("unknown_status", code("intended_use", "other"))
    blocks: list[str] = []
    if kind == "tmj_findings":
        o.set("module_version", doc["software"]["version"])
        o.set("subject", {"pseudonym": doc["study"]["pseudo_id"], "study_ref": None})
        o.nulls["subject.study_ref"] = {"reason": "not_provided_by_module", "codes": ["tmj_findings"]}
        o.set("synthetic", bool(doc["synthetic"]))
        o.set("source_review_status", doc["review"]["status"])
        o.set("review", review_of("dental-tmj-mri", doc["review"]["status"]))
        q = (doc["study"].get("quality") or {}).get("status")
        if q != "diagnostic":
            blocks.append(code("study.quality.status", q))
        if doc["red_flags_assessed"] is not True:
            blocks.append(code("red_flags_assessed", doc["red_flags_assessed"]))
        sides = [(j.get("side"), j.get("laterality_confirmed")) for j in doc["joints"]]
    else:
        o.set("module_version", doc["source"]["version"])
        o.set("subject", {"pseudonym": doc["pseudo_id"], "study_ref": None})
        o.nulls["subject.study_ref"] = {"reason": "not_provided_by_module", "codes": ["tmj_flags"]}
        o.set("synthetic", None, "not_provided_by_module", "tmj_flags")
        o.set("source_review_status", doc["review_status"])
        o.set("review", review_of("dental-tmj-mri", doc["review_status"]))
        if doc["null_means"] != "not_cleared":
            raise Refused("unknown_status", code("null_means", doc["null_means"]))
        reviewed = doc["review_status"] in ("accepted", "edited")
        sides = []
        for j in doc["joints"]:
            sides.append((j.get("side"), j.get("laterality_confirmed")))
            for name_, flag in j.items():
                if isinstance(flag, dict) and flag.get("value") is False and not (reviewed and j.get("laterality_confirmed")):
                    # step 0a request ЗК-08 (tmj audit P1-04): a false before review, or on an unconfirmed side,
                    # clears nothing
                    blocks.append(code(f"false_before_review.{j.get('side')}", name_))
    o.set("mode", "research")
    o.set("refusal", None, "not_applicable")
    blocks += [code(f"joints.{s}.laterality_confirmed", c) for s, c in sides if not c]
    o.set("module_blocks", sorted(set(blocks)))
    o.set("contents", sorted({code("joints", s) for s, _ in sides}))
    o.set("laterality", {"source_status": [code(f"joints.{s}.laterality_confirmed", c) for s, c in sides],
                         "side_confirmed": bool(sides) and all(c is True for _, c in sides)})
    return o


# ------------------------------------------------------------------------------------------------ dental-photo
def _photo(doc: dict) -> _Out:
    if "analysis_id" not in doc or "doctor_review" not in doc:
        raise Refused("unknown_format", code("schema_version", doc.get("schema_version")))
    if doc.get("schema_version") != "1.1.0":
        raise Refused("unknown_version", code("schema_version", doc.get("schema_version")))
    _schema_check("dental-photo", "photo-analysis-result.schema.json", doc)
    o = _Out()
    o.set("kind", "photo_analysis")
    o.set("format", "photo-analysis-result")
    o.set("format_version", doc["schema_version"])
    o.set("module_version", doc.get("pipeline_version"), "not_provided_by_module", "pipeline_version")
    o.set("subject", {"pseudonym": doc["case_id"], "study_ref": doc["analysis_id"]})
    o.set("synthetic", None, "not_provided_by_module", "photo=1.1.0")
    o.set("source_review_status", doc["doctor_review"]["status"])
    o.set("review", review_of("dental-photo", doc["doctor_review"]["status"]))
    o.set("mode", None, "not_provided_by_module", "photo=1.1.0")
    o.set("refusal", {"codes": [code("status", "failed")]} if doc["status"] == "failed" else None, "not_applicable")
    blocks = [code("status", doc["status"])] if doc["status"] != "completed" else []
    blocks += [code("needs_review", r["code"]) for r in (doc.get("needs_review") or {}).get("reasons", [])]
    blocks += [code("warnings", w["code"]) for w in doc.get("warnings", [])]
    o.set("module_blocks", sorted(set(blocks)))
    o.set("contents", sorted({code("images.view_type", i.get("view_type")) for i in doc.get("images", [])}))
    parity = sorted({code("images.parity", (i.get("parity") or {}).get("value")) for i in doc.get("images", [])})
    o.set("laterality", {"source_status": parity,
                         "side_confirmed": bool(parity) and all(not p.endswith("=undetermined") and not
                                                                p.endswith("=null") for p in parity)})
    return o


_READERS = {"dental-seg": _seg, "dental-ct": _ct, "dental-ceph": _ceph, "dental-tmj-mri": _tmj,
            "dental-photo": _photo}

# formats that identify a module's file; a file claimed for one module but holding another's is refused
_OWN = {"dental-seg": lambda d: str(d.get("schema", "")).startswith("dental-seg"),
        "dental-ct": lambda d: str(d.get("schema_version", "")).startswith(("ct_", "planner_export")),
        "dental-ceph": lambda d: isinstance(d.get("module"), dict) and d["module"].get("name") == "dental-ceph",
        "dental-tmj-mri": lambda d: ("joints" in d and "study" in d) or "null_means" in d,
        "dental-photo": lambda d: "analysis_id" in d and "doctor_review" in d}


def read(module: str, path) -> Read:
    """Read one output file of `module`. Never raises for the file's content: a file the platform does not
    accept comes back with `accepted=False` and a rejection code."""
    if module not in _READERS:
        raise ValueError(f"unknown module {module!r}")
    raw = Path(path).read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if (module, digest) not in _CACHE:
        if len(_CACHE) >= 256:
            _CACHE.pop(next(iter(_CACHE)))
        _CACHE[(module, digest)] = _read(module, raw, digest)
    return copy.deepcopy(_CACHE[(module, digest)])


# the reading is a pure function of the module and the bytes: the same file is checked once per process
_CACHE: dict[tuple[str, str], Read] = {}


def _read(module: str, raw: bytes, digest: str) -> Read:
    try:
        try:
            doc = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise Refused("not_json") from None
        if not isinstance(doc, dict):
            raise Refused("not_json")
        others = [m for m, own in _OWN.items() if m != module and own(doc)]
        if not _OWN[module](doc) and others:
            raise Refused("wrong_module", *others)
        fields, nulls = _READERS[module](doc).done()
    except Refused as r:
        return Read(module, digest, False, rejection={"code": r.code, **({"codes": r.codes} if r.codes else {})})
    return Read(module, digest, True, fields, nulls)
