"""Read-only adapters, one per module (requirements PLT-ADP-01…04; brief, sections 5.5 and 9).

An adapter reads one output file of its module and returns what the case document records about it. It checks
the file against the module's own schema (a copy in `module_schemas/`, held to the original by a repository
test) or, for dental-ct, against `ct_contract.yaml`; it refuses an unknown format, version, status value or key.
It never writes to the file and never interprets a finding: statuses, blocks, warnings and side checks are
carried as the module's own codes, verbatim (`field=value`). The only translation is the review status, through
`status_map.yaml`, and one rule per module that says when the module itself withholds its whole result
(`whole_result_blocked`): dental-ct's own fail-safe `is_blocked()` (analysis/pipeline.py), dental-seg's deferred
labelling, dental-ceph's contradicted profile side, dental-tmj-mri's non-diagnostic study. dental-face (phase 4)
has no review and no rule that withholds its result: a scan it cannot read it refuses at its own import, a
registration that did not converge says so (`registered=false`) and gives no transform.

The module's own words about its result as a whole travel with it verbatim as `module_notices` (decisions Д-48,
Д-63): its disclaimer or intended use, what it did not assess or limited, the rules it switched off, its warnings and
the reasons it asks for a review - never its findings, measurements, norms or method descriptions. `quality_check`
says how the module checked its input's quality (Д-64, brief 4.2): by its own rules, from the headers only, not at all
(«якість не перевірялась»), or not applicable (a file derived from another result).

Its findings (phase 5, Д-141) - the values the lenses ask for, as the module gave them - are read with the file
(`findings.extract`): a structure the findings contract cannot read refuses the file (`schema_invalid`, code
`findings`), as any other structure the contract does not describe; it never stops the building of a case.

Privacy (repository rule 4): an identifier a module writes reaches the case document only if it has the form of a
pseudonym (no date, no run of five digits, no space or non-ASCII letter); otherwise the file is refused
(`identifier_suspect`) and the value is not repeated. Every code is screened the same way, and so is every line of
the module's words: a line with a date or a run of five digits is `redacted`.
"""
from __future__ import annotations

import copy
import hashlib
import json
import math
import re
from dataclasses import dataclass, field
from functools import lru_cache
from importlib import resources
from pathlib import Path
from typing import Any

import yaml
from jsonschema import Draft202012Validator

from . import frames as FR

MODULES = ("dental-seg", "dental-ct", "dental-ceph", "dental-tmj-mri", "dental-photo", "dental-face")
RESULT_FIELDS = ("kind", "format", "format_version", "module_version", "subject", "synthetic",
                 "source_review_status", "review", "mode", "refusal", "whole_result_blocked", "module_blocks",
                 "module_contradictions", "contents", "laterality", "module_dates", "observations", "module_notices",
                 "quality_check")
TMJ_NOTICES = ("disclaimer", "out_of_scope_notice", "laterality_notice")   # dental-tmj-mri's own words (Д-48)
# dental-tmj-mri's own words when it did not assess the red flags: its report's fixed notice (its report glossary,
# `ui.red_flags_not_assessed`; held to the module's file by the repository test tests/test_case_contracts.py)
TMJ_RED_FLAGS_NOT_ASSESSED = {"uk": "Червоні прапорці не оцінювалися: версія 1 модуля їх не скринінгує.",
                              "en": "Red flags were not assessed: version 1 of the module does not screen for them."}
SEG_DRAFT = "2.0.0-draft.5"      # the module's current draft only: an earlier draft is refused (re-run dental-seg)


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
    findings: list = field(default_factory=list)     # the values the lenses ask for (findings.extract, Д-141)


def _data(name: str) -> str:
    return resources.files("dentalcase").joinpath(name).read_text(encoding="utf-8")


@lru_cache(maxsize=None)
def status_map() -> dict:
    return yaml.safe_load(_data("status_map.yaml"))


# the format names of dental-ct's files (planner_scan_frame: its scan-frame file since its audit of 17.11.2026, P2-12)
CT_PREFIXES = ("ct_", "planner_export", "planner_scan_frame")


@lru_cache(maxsize=None)
def ct_contract() -> dict:
    return yaml.safe_load(_data("ct_contract.yaml"))


@lru_cache(maxsize=None)
def _validator(module: str, name: str) -> Draft202012Validator:
    return Draft202012Validator(json.loads(_data(f"module_schemas/{module}/{name}")))


def data_sha256(name: str) -> str:
    return hashlib.sha256(resources.files("dentalcase").joinpath(name).read_bytes()).hexdigest()


# ----------------------------------------------------------------------------------------- privacy screening
_HASHLIKE = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}|\b[0-9a-f]{64}\b")
_DATE = re.compile(r"(?<!\d)(?:19|20)\d\d[-_./]?(?:0[1-9]|1[0-2])[-_./]?(?:0[1-9]|[12]\d|3[01])(?!\d)"
                   r"|(?<!\d)(?:0?[1-9]|[12]\d|3[01])[-_./](?:0?[1-9]|1[0-2])[-_./](?:19|20)\d\d(?!\d)")
_DIGITS = re.compile(r"\d{5,}")
_REF = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_:.-]{0,79}$")
# the pseudonym the repository's anonymisers issue (8 symbols of A-Z and 0-9, a letter among them: the case_id
# rule), alone or with a study suffix (`SYNTHPT1_upper`): accepted as it is, whatever digits it holds
_PSEUDONYM = re.compile(r"^(?=[0-9]{0,7}[A-Z])[A-Z0-9]{8}(?:_[a-z][a-z_]{0,30})?$")


def suspect(text: str) -> bool:
    """A calendar date or a run of five or more digits (a card number), outside a UUID or a sha256."""
    t = _HASHLIKE.sub("h", text)
    return bool(_DATE.search(t) or _DIGITS.search(t))


NOTICE_LINE_MAX = 2000          # the case schema's bound of a notice line


def notice_lines(texts) -> list[str]:
    """A module's sentences as the lines of a notice: each a non-empty string, kept as written but for its outer
    spaces; a line with a date or a run of five digits is `redacted` (as a code's value is); a longer line is cut."""
    out = []
    for t in texts:
        if not isinstance(t, str) or not t.strip():
            continue
        t = t.strip()
        if suspect(t):
            t = "redacted"
        elif len(t) > NOTICE_LINE_MAX:
            t = t[:NOTICE_LINE_MAX - 1] + "…"
        out.append(t)
    return out


def _notice(source: str, uk=(), en=()) -> list[dict]:
    """One notice of the result's field `source` (Д-63), or none when it holds no line."""
    uk, en = notice_lines(uk), notice_lines(en)
    return [{"source": f"result:{source}", "uk": uk, "en": en}] if uk or en else []


def _ascii(text: str) -> str:
    return "".join(ch if (ch.isascii() and ch.isalnum()) or ch in "_.:=/+-" else "_" for ch in text)


def code(name: str, value: Any) -> str:
    """A module's own value as a code `name=value`; no free text, no date and no number that could be a card
    reaches the case document (`redacted` stands in)."""
    text = "null" if value is None else (str(value).lower() if isinstance(value, bool) else str(value))
    n, v = _ascii(str(name)), _ascii(text)
    return f"{'redacted' if suspect(n) else n}={'redacted' if suspect(v) else v}"[:120]


def ref(value: Any, where: str) -> str | None:
    """An identifier of the module (pseudonym, study reference): kept only in the form of a pseudonym."""
    if value is None:
        return None
    text = str(value)
    if _PSEUDONYM.match(text):
        return text
    if not _REF.match(text) or suspect(text):
        raise Refused("identifier_suspect", where)
    return text


def review_of(module: str, value: Any) -> str:
    table = status_map()["modules"][module]["map"]
    if value not in table:
        raise Refused("unknown_status", code("review_status", value))
    return table[value]


def _schema_check(module: str, name: str, doc: dict) -> None:
    errors = sorted(_validator(module, name).iter_errors(doc), key=lambda e: list(map(str, e.absolute_path)))
    if errors:
        paths = ["/".join(map(str, e.absolute_path)) or "root" for e in errors[:5]]
        raise Refused("schema_invalid", *(_ascii(p) if not suspect(p) else "redacted" for p in paths))


def _need(node: Any, key: str, typ, where: str) -> Any:
    """A nested key the platform relies on: missing -> `missing_keys`, of another type -> `schema_invalid`."""
    if not isinstance(node, dict) or key not in node:
        raise Refused("missing_keys", where)
    if not isinstance(node[key], typ):
        raise Refused("schema_invalid", where)
    return node[key]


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


# ------------------------------------------------------------------------------------------------ geometry
# What the registration needs of a file (phase 2): its own facts, kept in `observations` (never a null: a fact the
# module does not give is left out), and, for dental-ct's fusion and planner files, their geometry (`geometry`).
_SHA = re.compile(r"[0-9a-f]{64}")
POINT_NAMES = ("crown_tip", "apex", "cej", "center_of_resistance", "crest")     # dental-ct's tooth points
SCAN_FRAME = "intra-oral scan (as exported), millimetres"          # dental-ct's name of the scan's frame
SEG_MIRROR_FLAGS = ("possibly_mirrored", "chirality_conflict")    # dental-seg's own signs of a mirrored scan


def _sha_or_none(v) -> str | None:
    return v if isinstance(v, str) and _SHA.fullmatch(v) else None


def _tooth(v) -> bool:
    """An FDI number of a tooth (permanent 11-48, primary 51-85): what dental-seg and dental-ct number teeth by."""
    return isinstance(v, int) and not isinstance(v, bool) and 1 <= v // 10 <= 8 and 1 <= v % 10 <= 8


def _point(v, where: str) -> list[float]:
    if not (isinstance(v, (list, tuple)) and len(v) == 3 and all(
            isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) for x in v)):
        raise Refused("schema_invalid", where)
    return [float(x) for x in v]


def _rigid(m, where: str) -> list[list[float]]:
    """A module's 4x4 rigid transform as written; anything else refuses the file (a corrupted frame is no frame)."""
    bad = FR.problems(m)
    if bad:
        raise Refused("schema_invalid", code(where, ",".join(bad)))
    return [[float(x) for x in r] for r in m]


def _teeth_keys(table, where: str) -> list[int]:
    if not isinstance(table, dict):
        raise Refused("schema_invalid", where)
    out = []
    for k in table:
        try:
            n = int(k)
        except (TypeError, ValueError):
            raise Refused("schema_invalid", where) from None
        if not _tooth(n) or str(n) != str(k):
            raise Refused("schema_invalid", where)
        out.append(n)
    return sorted(out)


# ------------------------------------------------------------------------------------------------ dental-seg
SEG_SIDE_FLAGS = ("possibly_mirrored", "chirality_conflict", "jaw_label_conflict", "jaw_label_unverified",
                  "orientation_uncertain")


def _seg(doc: dict) -> _Out:
    if doc.get("schema") != "dental-seg/2.0":
        raise Refused("unknown_format", code("schema", doc.get("schema")))
    if doc.get("schema_draft") != SEG_DRAFT:
        raise Refused("unknown_version", code("schema_draft", doc.get("schema_draft")))
    _schema_check("dental-seg", "dental-seg-2.0.schema.json", doc)
    o = _Out()
    o.set("kind", "scan_segmentation")
    o.set("format", "dental-seg/2.0")
    o.set("format_version", doc["schema_draft"])
    o.set("module_version", (doc["meta"].get("producer") or {}).get("version"), "not_provided_by_module",
          "meta.producer.version")
    o.set("subject", {"pseudonym": ref(doc["id_patient"], "id_patient"), "study_ref": ref(doc["scan_id"], "scan_id")})
    o.set("synthetic", None, "not_provided_by_module", "dental-seg/2.0")
    o.set("source_review_status", doc["meta"]["status"])
    o.set("review", review_of("dental-seg", doc["meta"]["status"]))
    o.set("mode", None, "not_provided_by_module", "dental-seg/2.0")
    flags = doc["quality"]["flags"]
    refuse = [code("quality.flags", f["code"]) for f in flags if f["severity"] == "refuse"]
    o.set("refusal", {"codes": refuse} if refuse else None, "not_applicable")
    deferred = bool(doc["meta"].get("deferred_reason")) or "deferred" in doc["tags"]
    o.set("whole_result_blocked", deferred)          # labelling deferred: the module gives no labels to trust
    blocks = [code("quality.flags." + f["severity"], f["code"]) for f in flags if f["severity"] != "refuse"]
    if doc["meta"].get("deferred_reason"):
        blocks.append(code("meta.deferred_reason", doc["meta"]["deferred_reason"]))
    blocks += [code("tags", t) for t in doc["tags"] if t == "deferred"]
    orient = (doc.get("frames") or {}).get("orientation") or {}
    if orient.get("uncertain") is not False:
        blocks.append(code("frames.orientation.uncertain", orient.get("uncertain")))
    if orient.get("cues_agree") is False:
        blocks.append(code("frames.orientation.cues_agree", False))
    o.set("module_blocks", sorted(set(blocks)))
    o.set("module_contradictions", None, "not_provided_by_module", "dental-seg/2.0")
    contents = [code("jaw", doc["jaw"])]
    model = (doc.get("provenance") or {}).get("model")
    if isinstance(model, dict):
        contents += [code("model", model.get("name")), code("model.sha256", model.get("sha256"))]
    second = (doc.get("provenance") or {}).get("second_route")
    if isinstance(second, dict):
        # dental-seg G-49: a second model checks the first; its weights count for the profile too
        contents += [code("second_route.model", second.get("name")),
                     code("second_route.model.sha256", second.get("sha256")),
                     code("second_route.agrees", second.get("agrees"))]
    o.set("contents", contents)
    side = [code("quality.flags", f["code"]) for f in flags if f["code"] in SEG_SIDE_FLAGS]
    # dental-seg has no clinician's side confirmation: its side comes from its side table (conventions.md §3)
    table = (doc.get("frames") or {}).get("side_table_version")
    o.set("laterality", {"source_status": side + [code("frames.side_table_version", table)], "side_confirmed": None})
    o.nulls["laterality.side_confirmed"] = {"reason": "not_provided_by_module", "codes": ["dental-seg/2.0"]}
    o.set("module_dates", [])           # the scan's day is in the anonymiser's manifest.csv
    mesh = doc.get("mesh") or {}
    obs = {"jaw": doc["jaw"], "mesh_welded": bool(mesh.get("welded")),
           # millimetres as dental-seg itself detected them, at scale 1 (brief 5.3: «одиниці — мм»)
           "units_mm": mesh.get("units_detected") == "mm" and mesh.get("scale_to_mm") in (1, 1.0)
           and mesh.get("rescaled") is not True,
           "mesh_format": mesh.get("format") if mesh.get("format") in ("stl", "ply", "obj", "off", "3mf") else "other",
           "mirror_flags": sorted({f["code"] for f in flags if f["code"] in SEG_MIRROR_FLAGS}),
           "orientation_settled": orient.get("uncertain") is False and orient.get("cues_agree") is not False}
    teeth = sorted({t["fdi"] for t in doc["teeth"] if isinstance(t, dict) and _tooth(t.get("fdi"))})
    obs["teeth"] = teeth
    obs["tooth_centroids"] = {str(t["fdi"]): [round(x, 3) for x in _point(t["centroid"], "teeth.centroid")]
                              for t in doc["teeth"] if isinstance(t, dict) and _tooth(t.get("fdi"))
                              and t.get("centroid") is not None}
    sha = _sha_or_none((doc.get("provenance") or {}).get("input_sha256"))
    if sha:
        obs["input_sha256"] = sha           # the mesh the document labels (dental-seg's own record)
    fr = doc.get("frames") or {}
    if fr.get("to_canonical") is not None:
        to = _rigid(fr["to_canonical"], "frames.to_canonical")
        back = _rigid(fr.get("from_canonical"), "frames.from_canonical")
        bad = FR.round_trip_problems(to, back)
        if bad:
            raise Refused("schema_invalid", code("frames.from_canonical", ",".join(bad)))
    o.set("observations", obs)
    # its words (Д-63): the reason of each quality flag, after the flag's code (dentalseg: English)
    o.set("module_notices", _notice("quality", en=[f"{f['code']}: {f['reason']}" for f in flags
                                                   if isinstance(f.get("reason"), str) and f["reason"].strip()]))
    # its own rules on the scan (Д-64): `quality` - the scan's confidence, the bad-scan definition, repairs, flags
    o.set("quality_check", "own_rules")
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


def _ct_reasons(prefix: str, table: Any) -> list[str]:
    """`not_assessed` tables of dental-ct: {part: [reason, ...]} -> codes `prefix.part=reason`."""
    if not table:
        return []
    if not isinstance(table, dict):
        raise Refused("schema_invalid", prefix)
    out = []
    for part, reasons in table.items():
        for r in (reasons if isinstance(reasons, list) else [reasons]):
            out.append(code(f"{prefix}.{part}", r))
    return out


def _ct(doc: dict) -> _Out:
    contract = ct_contract()
    fmt = doc.get("schema_version")
    if fmt not in contract["formats"]:
        raise Refused("unknown_format" if not str(fmt).startswith(CT_PREFIXES) else "unknown_version",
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
    kind_of_study = doc["study_kind"]
    if kind_of_study not in contract["study_kinds"]:
        raise Refused("unknown_status", code("study_kind", kind_of_study))
    if kind_of_study not in contract["accepted_study_kinds"]:
        # decision Г-5 and brief rule 9: no study that is, or may be, the clinic's until the R-SEC-10 protocol
        # register exists (dental-ct names a study id of no known form `unvalidated`: ids.py)
        raise Refused("clinic_study_without_protocol", code("study_kind", kind_of_study))
    prov = _need(doc, "provenance", dict, "provenance")
    o = _Out()
    o.set("kind", spec["kind"])
    o.set("format", fmt)
    o.set("format_version", fmt)
    o.set("module_version", ((prov.get("software") or {}).get("version")), "not_provided_by_module",
          "provenance.software.version")
    o.set("subject", {"pseudonym": ref(doc["patient_pseudo_id"], "patient_pseudo_id"),
                      "study_ref": ref(doc["study_id"], "study_id")})
    if doc["patient_pseudo_id"] is None:
        o.nulls["subject.pseudonym"] = {"reason": "not_provided_by_module", "codes": [code("study_kind", kind_of_study)]}
    o.set("synthetic", kind_of_study == "phantom")
    if fmt == "ct_fusion.v0.2":
        o.set("source_review_status", None, "not_provided_by_module", "ct_fusion.v0.2")
        # the fusion file carries no review of its own: it is a part of the analysis it was written with
        o.set("review", "unreviewed")
    else:
        review = _need(_need(doc, "review", dict, "review"), "status", str, "review.status")
        o.set("source_review_status", review)
        o.set("review", review_of("dental-ct", review))
    mode = prov.get("mode")
    if mode not in ("clinical", "research"):
        raise Refused("unknown_status", code("provenance.mode", mode))
    if "mode" in doc and doc["mode"] != mode:
        raise Refused("schema_invalid", "mode", "provenance.mode")     # the file disagrees with itself
    if (prov.get("inputs") or {}).get("labels_renumbered_from_scan"):
        # brief 5.3 (Скан ↔ КПКТ): `--renumber-from-scan` stays off - a renumbering can merge two teeth (ct P1-01)
        raise Refused("renumbered_from_scan", "provenance.inputs.labels_renumbered_from_scan=true")
    o.set("mode", mode)
    o.set("refusal", None, "not_applicable")
    blocks: list[str] = []
    contents: list[str] = []
    trusted = contract["trusted_orientation_statuses"]
    if fmt == "ct_analysis.v0.2":
        qa = _need(doc, "qa", dict, "qa")
        dent = _need(qa, "dentition", dict, "qa.dentition")
        _need(dent, "blocked", bool, "qa.dentition.blocked")
        orient = _need(qa, "orientation", dict, "qa.orientation")
        status = _need(orient, "status", str, "qa.orientation.status")
        checks = _need(qa, "checks_not_run", list, "qa.checks_not_run")
        if status not in contract["orientation_statuses"]:
            raise Refused("unknown_status", code("qa.orientation.status", status))
        # dental-ct's own fail-safe is_blocked(): the result says so, its dentition check did not clear the
        # numbering, or its orientation is neither consistent nor confirmed
        o.set("whole_result_blocked", bool(doc.get("blocked")) or dent["blocked"] or status not in trusted)
        if status not in trusted:
            blocks.append(code("qa.orientation.status", status))
        blocks += [code("qa.orientation.problems", p) for p in orient.get("problems") or []]
        if dent["blocked"]:
            blocks.append(code("qa.dentition.blocked", True))
        blocks += [code("qa.dentition.basis", b) for b in dent.get("basis") or []]
        if qa.get("status") is not None:
            blocks.append(code("qa.status", qa["status"]))
        blocks += [code("qa.checks_not_run", c) for c in checks]
        if doc.get("blocked"):
            blocks.append(code("blocked.rule", doc["blocked"].get("rule")))
            blocks += [code("blocked.reasons", r) for r in doc["blocked"].get("reasons", [])]
        blocks += _ct_reasons("not_assessed", doc.get("not_assessed"))
        inventory = doc.get("inventory")
        if isinstance(inventory, dict):
            blocks += _ct_reasons("inventory.not_assessed", inventory.get("not_assessed"))
        flags = doc.get("flags")
        if not isinstance(flags, list):
            raise Refused("schema_invalid", "flags")
        blocks += [code(f"flags.{f.get('severity')}", f.get("code")) for f in flags]
        age = dent.get("age") or {}
        adult = ((prov.get("parameters") or {}).get("dentition_adult_age_years") or {})
        contents += [code("qa.dentition.type", dent.get("type")), code("qa.dentition.age.value", age.get("value")),
                     code("qa.dentition.age.status", age.get("status")),
                     code("provenance.parameters.dentition_adult_age_years", adult.get("value")),
                     code("provenance.parameters.dentition_adult_age_years.status", adult.get("status"))]
    elif fmt == "ct_fusion.v0.2":
        jaws = []
        for jaw in ("upper", "lower"):
            part = doc.get(jaw)
            if part is None:
                continue
            if not isinstance(part, dict):
                raise Refused("schema_invalid", jaw)
            jaws.append(jaw)
            if "error" in part:
                blocks.append(code(f"{jaw}.error", "present"))
            blocks += [code(f"{jaw}.numbering_disagreements", str(d)) for d in part.get("numbering_disagreements", [])]
        # the quadrants whose numbers dental-ct withholds (an adult with a sign, rule 3.6): their teeth are not
        # registered by number (its scan-frame file leaves them out)
        blocks += [code("numbering_not_assessed", seg) for seg in _segments(doc.get("numbering_not_assessed"))]
        # its proposal to renumber the CBCT's teeth by the scan, which waits for a doctor's --confirm-renumbering
        # (R-FUS-01): carried as its codes; the platform does not ask for it (Д-68: a difference of numbers is the
        # case's contradiction, brief 5.2, 5.3)
        prop = doc.get("numbering_proposal")
        if isinstance(prop, dict):
            for change in prop.get("changes") or []:
                if not (isinstance(change, list) and len(change) == 2 and all(_tooth(x) for x in change)):
                    raise Refused("schema_invalid", "numbering_proposal.changes")
                blocks.append(code("numbering_proposal.changes", f"{change[0]}:{change[1]}"))
            blocks += [code("numbering_proposal.problems", q.get("kind") if isinstance(q, dict) else q)
                       for q in prop.get("problems") or []]            # dental-ct's own kinds: merge, other_jaw, …
        o.set("whole_result_blocked", not jaws or all(code(f"{j}.error", "present") in blocks for j in jaws))
    elif doc.get("status") == "not_assessable":
        o.set("whole_result_blocked", True)
        blocks.append(code("status", "not_assessable"))
        blocks += [code("reasons", r) for r in doc.get("reasons", [])]
    else:
        o.set("whole_result_blocked", False)
    # what the module says of its own validation (every file of 0.2.0; the platform keeps its own state, brief 5.5):
    # each statement that is not a plain yes, as its code
    val = doc.get("validation")
    if isinstance(val, dict):
        blocks += [code(f"validation.{k}", v) for k, v in sorted(val.items()) if v is not True]
    o.set("module_blocks", sorted(set(blocks)))
    o.set("module_contradictions", None, "not_provided_by_module", fmt)
    contents.append(code("provenance.labels_source", prov.get("labels_source")))
    model = prov.get("model")
    if isinstance(model, dict):
        contents += [code("model", model.get("name")), code("model.sha256", model.get("sha256"))]
    o.set("contents", contents)
    if fmt == "ct_analysis.v0.2":
        o.set("laterality", {"source_status": [code("qa.orientation.status", status)],
                             "side_confirmed": status in trusted})
    else:
        o.set("laterality", None, "not_provided_by_module", fmt)
    o.set("module_dates", [])           # the CBCT's day is in the anonymiser's sidecar and manifest_cbct.csv
    inputs = prov.get("inputs") or {}
    obs: dict = {}
    for name in ("image_sha256", "labels_sha256"):     # the volume and label map the module read (its own record)
        if _sha_or_none(inputs.get(name)):
            obs[name] = inputs[name]
    if fmt == "ct_analysis.v0.2":
        obs["teeth"] = _teeth_keys(doc["teeth"], "teeth")
        # the teeth whose numbers dental-ct does not assess or limits (its rule 3.6 for a quadrant with a sign)
        obs["numbering_withheld"] = [t for t in obs["teeth"] if "numbering" in (
            (doc["teeth"][str(t)] or {}).get("not_assessed") or {}) or "numbering" in (
            (doc["teeth"][str(t)] or {}).get("limited") or {})]
        eruption = ((doc.get("structures") or {}).get("eruption") or {})
        obs["teeth_below_plane"] = [t for t in _teeth_keys(eruption, "structures.eruption")
                                    if (eruption.get(str(t)) or {}).get("tip_below_plane_mm") is not None]
        # the jaws whose missing teeth dental-ct does not assess - out of its field of view, or too few teeth to tell
        # missing from out of view (its inventory): there a tooth the analysis lacks is no absence. No inventory
        # (dental-ct writes none for a result it blocks): neither jaw is assessed (decision Р-14)
        inventory = doc.get("inventory")
        if isinstance(inventory, dict):
            table = inventory.get("not_assessed") or {}
            obs["missing_not_assessed"] = {
                j: [code(f"missing_{j}", r) for r in (table[f"missing_{j}"] if isinstance(table[f"missing_{j}"], list)
                                                       else [table[f"missing_{j}"]]) or [None]]
                for j in ("upper", "lower") if f"missing_{j}" in table}
        else:
            obs["missing_not_assessed"] = {j: [code("inventory", None)] for j in ("upper", "lower")}
        planes = doc.get("frames") if isinstance(doc.get("frames"), dict) else {}
        obs["occlusal_planes"] = sorted(j for j in ("upper", "lower") if isinstance(planes.get(j), dict)
                                        and planes[j].get("origin") is not None)
        obs["tooth_centroids"] = {str(t): [round(x, 3) for x in _point(doc["teeth"][str(t)]["crown_center"],
                                                                       "teeth.crown_center")]
                                  for t in obs["teeth"] if (doc["teeth"][str(t)] or {}).get("crown_center") is not None}
    elif fmt == "ct_fusion.v0.2":
        fusion_geometry(doc)            # a transform that is not rigid refuses the file here
        obs["jaws"] = sorted(j for j in ("upper", "lower") if isinstance(doc.get(j), dict))
    elif fmt == "planner_scan_frame.v1" or (fmt == "planner_export.v1" and doc.get("coordinate_system") == SCAN_FRAME):
        scan_frame_geometry(doc)        # likewise
    elif fmt == "planner_export.v1" and doc.get("teeth") is not None:
        planner_geometry(doc)           # a point that is not three numbers refuses the file
    o.set("observations", obs)
    # its words (Д-63): the research-use notice it writes in research mode (provenance.py: RUO) and the scan-frame
    # file's note; the sections of its report come with the report (build.py, Д-48)
    o.set("module_notices", _notice("research_use_only", en=[doc.get("research_use_only")])
          + (_notice("note", en=[doc.get("note")]) if spec["kind"] == "cbct_planner_scan_frame" else []))
    # its quality checks (Д-64): the analysis says which it did not run (`qa.status`, `qa.checks_not_run`; at
    # 0.2.0.dev11 none, image quality among them - brief 4.2); a fusion or planner file is derived from an analysis
    if fmt == "ct_analysis.v0.2":
        qa = doc["qa"]
        not_run = qa.get("status") == "not_run" or "image_quality" in (qa.get("checks_not_run") or [])
        o.set("quality_check", "not_checked" if not_run else "own_rules")
    else:
        o.set("quality_check", "not_applicable")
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
    case_id = ref(doc["case_id"], "case_id")
    o.set("subject", {"pseudonym": case_id, "study_ref": ref(f"{case_id}_{doc['study']}", "study")})
    o.set("synthetic", None, "not_provided_by_module", "ceph=1.21")
    o.set("source_review_status", doc["review"]["status"])
    o.set("review", review_of("dental-ceph", doc["review"]["status"]))
    o.set("mode", None, "not_provided_by_module", "ceph=1.21")
    o.set("refusal", None, "not_applicable")
    orient = doc["orientation"]
    side_check = orient.get("profile_side_check")
    # the profile on the other side than the file says: every side-dependent value may be mirrored
    o.set("whole_result_blocked", side_check == "contradicted")
    blocks = [code("flags", f) for f in doc.get("flags", [])]
    if side_check != "consistent":
        blocks.append(code("orientation.profile_side_check", side_check))
    if doc["scale"].get("status") != "absolute":
        blocks.append(code("scale.status", doc["scale"].get("status")))
    if doc["patient"].get("age_years") is None:
        blocks.append(code("patient.age_years", None))
    if doc["patient"].get("dentition") is None:
        blocks.append(code("patient.dentition", None))
    counts: dict[str, int] = {}
    for m in doc["measurements"].values():
        counts[m["status"]] = counts.get(m["status"], 0) + 1
    blocks += [code(f"measurements.status.{s}", n) for s, n in sorted(counts.items()) if s != "ok"]
    o.set("module_blocks", sorted(set(blocks)))
    o.set("module_contradictions", None, "not_provided_by_module", "ceph=1.21")
    # what the module measured with (its norms and statuses depend on them): checked against the declarations
    o.set("contents", [code("patient.age_years", doc["patient"].get("age_years")),
                       code("patient.dentition", doc["patient"].get("dentition"))])
    o.set("laterality", {"source_status": [code("orientation.profile_in_file", orient.get("profile_in_file")),
                                           code("orientation.profile_side_check", side_check)],
                         "side_confirmed": side_check == "consistent"})
    o.set("module_dates", [])           # the cephalogram's day is in the anonymiser's manifest_ceph.csv
    # its reference system of the mid-sagittal plane (tests/test_ceph_reference_3d_contract.py): a named system
    o.set("observations", {"reference_3d": True} if isinstance(doc.get("reference_3d"), dict) else {})
    # its words (Д-63; Ukrainian only): its disclaimer, its messages on this measurement (scale, aspect, partial
    # analysis, what is hidden), each interpretation rule it switched off (measure._interpretation) and the note on
    # its planner limits (measure._planner_limits)
    rules = (doc.get("interpretation") or {}).get("rules") or {}
    off = [f"{name}: {r['note_uk']}" for name, r in rules.items()
           if isinstance(r, dict) and isinstance(r.get("note_uk"), str) and r["note_uk"].strip()]
    o.set("module_notices", _notice("disclaimer_uk", uk=[doc["disclaimer_uk"]])
          + _notice("messages_uk", uk=doc["messages_uk"]) + _notice("interpretation", uk=off)
          + _notice("planner_limits", uk=[(doc.get("planner_limits") or {}).get("note_uk")]))
    # no quality rule of its own (Д-64): at 0.11.0.dev30 its checks are the landmarks' geometry (gnathion, gonion,
    # line directions, the profile side), its `image` block the image's size, acquisition and metadata
    o.set("quality_check", "not_checked")
    return o


# ------------------------------------------------------------------------------------------------ dental-face
FACE_FORMATS = {"face_scan.v1": "face_scan", "face_registration.v1": "face_registration"}
FACE_FIT_NUMBERS = ("used_fraction", "residual_median", "residual_p95", "residual_rms", "extent_rms", "stability",
                    "band_final")
# Bounds of the type, not clinical numbers: no two units of length a scanner exports differ by more than this
# factor (micrometres and metres are a thousand from millimetres), and a shift beyond the second is no place of a
# head in any of them - a file with either is no registration (and its numbers would overflow a composition).
FACE_SCALE_SPAN = 1.0e4
FACE_SHIFT_SPAN = 1.0e9
FACE_ROUNDING = 2.0e-6          # dental-face writes its numbers to six decimals: what a comparison of two allows
FACE_ID_DIGITS = re.compile(r"[0-9]+")   # the runs of digits of a dental-face id (its scan.identifier_like)


def _number(v, where: str) -> float:
    if not isinstance(v, (int, float)) or isinstance(v, bool) or not math.isfinite(v):
        raise Refused("schema_invalid", where)
    return float(v)


def _face(doc: dict) -> _Out:
    """dental-face's two files (phase 4; decisions Д-94, Д-95): an imported face scan (`face_scan.v1`) and a
    registration of one with the upper jaw's scan or with another face scan (`face_registration.v1`). Both are
    research use only by the module's own constant. A person's id the module records (who declared the scanner's
    calibration) stays in its file: the case keeps the role."""
    module = doc.get("module")
    if not isinstance(module, dict) or module.get("name") != "dental-face":
        raise Refused("unknown_format", code("module", "missing"))
    fmt = doc.get("format")
    if not isinstance(fmt, str) or not fmt.startswith(("face_scan.", "face_registration.")):
        raise Refused("unknown_format", code("format", fmt))
    if fmt not in FACE_FORMATS:
        raise Refused("unknown_version", code("format", fmt))
    _schema_check("dental-face", f"{fmt}.schema.json", doc)
    kind = FACE_FORMATS[fmt]
    o = _Out()
    o.set("kind", kind)
    o.set("format", "dental-face/" + kind)
    o.set("format_version", fmt)
    o.set("module_version", module["version"])
    case_id = ref(doc["case_id"], "case_id")
    study = doc["study_id"] if kind == "face_scan" else doc["moving"]["study_id"]
    # dental-face's own rule for its ids - one number, of at most three digits (Д-114) - held here too, on a file
    # edited by hand (the re-check of phase 4: `face-2090-12` was taken, a year and a month)
    runs = FACE_ID_DIGITS.findall(str(study))
    if len(runs) > 1 or any(len(r) > 3 for r in runs):
        raise Refused("identifier_suspect", "study_id")
    o.set("subject", {"pseudonym": case_id, "study_ref": ref(study, "study_id")})
    o.set("synthetic", doc["synthetic"])
    o.set("source_review_status", None, "not_provided_by_module", fmt)     # the module has no review of its own
    o.set("review", "unreviewed")
    o.set("mode", "research")                   # `research_use_only: true` is a constant of its schema
    o.set("refusal", None, "not_applicable")
    o.set("whole_result_blocked", False)
    o.set("module_contradictions", None, "not_provided_by_module", fmt)
    o.set("laterality", None, "not_provided_by_module", fmt)
    o.set("module_dates", [])                   # a registration holds no day; a face scan's is set below
    if kind == "face_scan":
        q, scale, surface = doc["quality"], doc["scale"], doc["surface"]
        # the scan's day from the patient's anchor as dental-face's registered import counted it (the shared ID
        # table; review R4-06): the module's own date, compared with the clinician's declaration of the study's day
        # (П-17) - never taken over it, and never a date
        if _whole(doc["days_from_anchor"]):
            o.set("module_dates", [{"where": "scan", "days_from_anchor": doc["days_from_anchor"]}])
        blocks = [code("quality.flags", f) for f in q["flags"]]
        blocks += [code("quality.not_assessed", x["check"]) for x in q["not_assessed"]]
        if scale["status"] != "declared_calibration":
            blocks.append(code("scale.status", scale["status"]))
        o.set("module_blocks", sorted(set(blocks)))
        facts = q["facts"]
        contents = [code("state", doc["state"]), code("source.class", doc["source"]["class"]),
                    code("input.type", doc["input"]["type"]), code("scale.status", scale["status"]),
                    code("surface.units", surface["units"])]     # its counts are numbers of `observations`
        if isinstance(scale.get("declared_by"), dict):     # a clinician alone, by the module's schema; the id stays
            contents += [code("scale.declared_by.role", scale["declared_by"].get("role")),
                         code("scale.unit", scale["unit"])]
        # its counted facts (Д-93), a length to two decimals of the file's own unit
        contents += [code("quality.facts." + name, round(v, 2) if isinstance(v, float) else v)
                     for name, v in sorted(facts.items())]
        o.set("contents", contents)
        o.set("observations", {"face_state": doc["state"], "surface_sha256": surface["sha256"],
                               "surface_vertices": surface["vertices"], "surface_triangles": surface["triangles"],
                               "scale_declared": scale["status"] == "declared_calibration"})
        o.set("module_notices", _notice("notices", uk=doc["notices"]["uk"], en=doc["notices"]["en"])
              + _notice("quality_advice", uk=[a["uk"] for a in q["advice"]], en=[a["en"] for a in q["advice"]]))
        o.set("quality_check", "own_rules")     # its counted facts and flags; what it does not assess it lists
        return o
    g = face_geometry(doc)
    blocks = [] if g["registered"] else [code("registered", False), code("reason", g["reason"])]
    o.set("module_blocks", blocks)
    o.set("contents", [code("kind", g["kind"]), code("method", g["method"]),
                       code("moving.state", g["moving_state"]), code("fixed.kind", g["fixed_kind"]),
                       code("region.name", (g["region"] or {}).get("name")), code("start.kind", g["start"]["kind"]),
                       code("scale_estimated", g["scale_estimated"]), code("mirror.verdict", g["mirror"]["verdict"])])
    o.set("observations", {"registration_kind": g["kind"], "registered": g["registered"],
                           "moving_surface_sha256": g["moving_surface_sha256"], "fixed_sha256": g["fixed_sha256"]})
    o.set("module_notices", _notice("notices", uk=doc["notices"]["uk"], en=doc["notices"]["en"]))
    o.set("quality_check", "not_applicable")    # derived from a face scan's result: that one checked the scan
    return o


def face_geometry(doc: dict) -> dict:
    """What the platform reads of a `face_registration.v1` file: its two inputs by their sha256, its method and
    start, whether it registered and, when it did, its rigid matrix, its scale apart and the numbers of its fit - a
    registered file without any of them is refused (a fit the platform cannot check is no fit)."""
    moving, fixed, fit, mirror, start = doc["moving"], doc["fixed"], doc["fit"], doc["mirror"], doc["start"]
    registered = doc["registered"] is True
    region = doc.get("region")
    out = {"kind": doc["kind"], "method": doc["method"], "registered": registered,
           "reason": None if registered else str(doc["reason"]),
           "moving_state": moving["state"], "moving_surface_sha256": moving["surface_sha256"],
           "fixed_kind": fixed["kind"],
           "fixed_sha256": fixed["mesh_sha256"] if fixed["kind"] == "intraoral_scan" else fixed["surface_sha256"],
           "fixed_state": fixed.get("state"),
           "region": None if region is None else {
               "name": str(region["name"]), "spheres": region["spheres"], "triangles": region["triangles"],
               "surface_triangles": region["surface_triangles"],
               "area_share": _number(region["area_share"], "region.area_share")},
           "start": {"kind": start["kind"], "pairs": start["pairs"]},
           "scale_estimated": doc["scale_estimated"] is True,
           "matrix": None, "scale": None, "fit": None,
           "mirror": {"verdict": mirror["verdict"], "mirrored_registered": mirror["mirrored_registered"] is True,
                      "cost_given": None if mirror["cost_given"] is None else _number(mirror["cost_given"],
                                                                                    "mirror.cost_given"),
                      "cost_mirrored": None if mirror["cost_mirrored"] is None else _number(
                          mirror["cost_mirrored"], "mirror.cost_mirrored"),
                      "ratio": _number(mirror["ratio"], "mirror.ratio")},
           "params_sha256": doc["params_sha256"]}
    if region is not None and region["triangles"] > region["surface_triangles"]:
        raise Refused("schema_invalid", "region.triangles")       # a region is a part of the surface it is marked on
    if registered:
        out["matrix"] = _rigid(doc["transform_moving_to_fixed"], "transform_moving_to_fixed")
        if any(abs(row[3]) > FACE_SHIFT_SPAN for row in out["matrix"][:3]):
            raise Refused("schema_invalid", "transform_moving_to_fixed")
        out["scale"] = _number(doc["scale_moving_to_fixed"], "scale_moving_to_fixed")
        if not 1.0 / FACE_SCALE_SPAN <= out["scale"] <= FACE_SCALE_SPAN \
                or (not out["scale_estimated"] and out["scale"] != 1.0):
            raise Refused("schema_invalid", "scale_moving_to_fixed")      # a rigid fit has the scale 1 exactly
        out["fit"] = {"points_used": fit["points_used"], "near_points": fit["near_points"],
                      **{k: _number(fit[k], "fit." + k) for k in FACE_FIT_NUMBERS},
                      "iterations": fit["iterations"], "converged": fit["converged"] is True}
    where = _face_contradicts_itself(out, registered)
    if where:
        raise Refused("schema_invalid", where)
    return out


def _face_contradicts_itself(g: dict, registered: bool) -> str | None:
    """Where a `face_registration.v1` file contradicts itself (review R4-16), or None: a file whose numbers cannot
    all be dental-face's own - a residual of the points it used beyond the band it used them within, a share that is
    not its two counts', a verdict its own two costs do not give - is no registration the platform reads. Each rule
    is the module's own arithmetic (its fit.py), with the slack of the six decimals it writes."""
    mirror, e = g["mirror"], FACE_ROUNDING
    a, b = mirror["cost_given"], mirror["cost_mirrored"]
    if (a is None) != (not registered) or (b is None) != (not mirror["mirrored_registered"]):
        return "mirror.cost"                    # a copy that registered has its cost, another has none
    if any(c is not None and c < 0 for c in (a, b)):
        return "mirror.cost"
    ratio = mirror["ratio"]
    if a is not None and b is not None:
        # dental-face's rule on the costs as it held them: given when a <= ratio·b, else mirrored when b <= ratio·a,
        # else undetermined; on the six decimals it wrote, a verdict is refused only where no rounding explains it
        given_possible, given_certain = a <= ratio * b + e, a <= ratio * b - e
        mirrored_possible, mirrored_certain = b <= ratio * a + e, b <= ratio * a - e
        allowed = {v for v, ok in (("given_fits_better", given_possible),
                                   ("mirrored_copy_fits_better", mirrored_possible and not given_certain),
                                   ("undetermined", not given_certain and not mirrored_certain)) if ok}
    elif a is not None:
        allowed = {"given_fits_better", "undetermined"}       # the mirrored copy did not hold
    elif b is not None:
        allowed = {"mirrored_copy_fits_better", "undetermined"}
    else:
        allowed = {"undetermined"}
    if mirror["verdict"] not in allowed:
        return "mirror.verdict"
    if not registered:
        return None
    fit = g["fit"]
    if not 1 <= fit["points_used"] <= fit["near_points"]:
        return "fit.points_used"
    if not 0.0 < fit["used_fraction"] <= 1.0 or abs(fit["used_fraction"] - fit["points_used"] / fit["near_points"]) > e:
        return "fit.used_fraction"
    if fit["band_final"] <= 0 or fit["extent_rms"] <= 0 or not 0.0 <= fit["stability"] <= 1.0:
        return "fit.band_final" if fit["band_final"] <= 0 else ("fit.extent_rms" if fit["extent_rms"] <= 0
                                                                 else "fit.stability")
    if not 0.0 <= fit["residual_median"] <= fit["residual_p95"] + e or fit["residual_p95"] > fit["band_final"] + e \
            or not 0.0 <= fit["residual_rms"] <= fit["band_final"] + e:
        return "fit.residual"                   # the points used lie within the band: none is farther than it
    if any(c is not None and c > fit["band_final"] + e for c in (a, b)):
        return "mirror.cost"                    # a cost counts no point farther than the band
    # the cost of the copy as given is its fit's own (dental-face's fit.py): the root of the mean, over the near
    # points, of their squared distances each cut at the final band - the points used lie within it, the others
    # count as at it. So it is fixed by three numbers of the same file (the re-check of phase 4: the two costs
    # swapped, or the given one lowered, turned a conflict of sides into an agreement)
    used, rms, band = fit["points_used"] / fit["near_points"], fit["residual_rms"], fit["band_final"]
    if abs(a * a - (used * rms * rms + (1.0 - used) * band * band)) > 2 * e * (a + rms + band) + 3 * e * e:
        return "mirror.cost_given"
    return None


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
    contents: list[str] = []
    if kind == "tmj_findings":
        st = doc["study"]
        o.set("module_version", doc["software"]["version"])
        o.set("subject", {"pseudonym": ref(st["pseudo_id"], "study.pseudo_id"), "study_ref": None})
        o.nulls["subject.study_ref"] = {"reason": "not_provided_by_module", "codes": ["tmj_findings"]}
        o.set("synthetic", bool(doc["synthetic"]))
        o.set("source_review_status", doc["review"]["status"])
        o.set("review", review_of("dental-tmj-mri", doc["review"]["status"]))
        q = (st.get("quality") or {}).get("status")
        o.set("whole_result_blocked", q == "nondiagnostic")
        if q != "diagnostic":
            blocks.append(code("study.quality.status", q))
            blocks += [code("study.quality.reasons", r) for r in (st.get("quality") or {}).get("reasons", [])]
        blocks += [code("study.ood_flags", f) for f in st.get("ood_flags") or []]
        blocks += [code("study.limitations", r) for r in st.get("limitations") or []]     # its section 4.14
        if st.get("pediatric_mode") != "no":
            blocks.append(code("study.pediatric_mode", st.get("pediatric_mode")))
        if doc["red_flags_assessed"] is not True:
            blocks.append(code("red_flags_assessed", doc["red_flags_assessed"]))
        for j in doc["joints"]:
            s = j.get("side")
            if j.get("needs_review"):
                blocks.append(code(f"joints.{s}.needs_review", True))
            if j.get("radiologist_reading_recommended") != "no":
                blocks.append(code(f"joints.{s}.radiologist_reading_recommended", j.get("radiologist_reading_recommended")))
            for key in ("review_reasons", "limitations", "routing_reasons"):
                blocks += [code(f"joints.{s}.{key}", r) for r in j.get(key) or []]
        sides = [(j.get("side"), j.get("laterality_confirmed")) for j in doc["joints"]]
        contents.append(code("study.patient_age_years", st.get("patient_age_years")))
    else:
        o.set("module_version", doc["source"]["version"])
        o.set("subject", {"pseudonym": ref(doc["pseudo_id"], "pseudo_id"), "study_ref": None})
        o.nulls["subject.study_ref"] = {"reason": "not_provided_by_module", "codes": ["tmj_flags"]}
        o.set("synthetic", None, "not_provided_by_module", "tmj_flags")
        o.set("source_review_status", doc["review_status"])
        o.set("review", review_of("dental-tmj-mri", doc["review_status"]))
        o.set("whole_result_blocked", False)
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
    o.set("module_contradictions", None, "not_provided_by_module", kind)
    o.set("contents", sorted(set(contents + [code("joints", s) for s, _ in sides])))
    o.set("laterality", {"source_status": [code(f"joints.{s}.laterality_confirmed", c) for s, c in sides],
                         "side_confirmed": bool(sides) and all(c is True for _, c in sides)})
    o.set("module_dates", [])           # the MRI module writes no day from the anchor (request ЗК-09)
    o.set("observations", {})
    # its own words (Д-48, Д-63): the intended use (English, both documents), and the findings' three notices
    # (constants of its schema, uk and en)
    notices = _notice("intended_use", en=[doc.get("intended_use")])
    if kind == "tmj_findings":
        notices += [n for k in TMJ_NOTICES for n in _notice(k, uk=[doc[k]["uk"]], en=[doc[k]["en"]])]
        if doc["red_flags_assessed"] is not True:          # the review of 01.12, finding 16
            notices += _notice("red_flags_assessed", uk=[TMJ_RED_FLAGS_NOT_ASSESSED["uk"]],
                               en=[TMJ_RED_FLAGS_NOT_ASSESSED["en"]])
    o.set("module_notices", notices)
    # its quality (Д-64, brief 4.2): the study's status from the series headers (tmjmri ingest/inventory.py,
    # _study_summary: the series each joint needs); the flags are derived from the findings
    o.set("quality_check", "headers_only" if kind == "tmj_findings" else "not_applicable")
    return o


# ------------------------------------------------------------------------------------------------ dental-photo
def _photo(doc: dict) -> _Out:
    if "analysis_id" not in doc or "doctor_review" not in doc:
        raise Refused("unknown_format", code("schema_version", doc.get("schema_version")))
    if doc.get("schema_version") != "1.2.0":
        raise Refused("unknown_version", code("schema_version", doc.get("schema_version")))
    _schema_check("dental-photo", "photo-analysis-result.schema.json", doc)
    o = _Out()
    o.set("kind", "photo_analysis")
    o.set("format", "photo-analysis-result")
    o.set("format_version", doc["schema_version"])
    o.set("module_version", doc.get("pipeline_version"), "not_provided_by_module", "pipeline_version")
    o.set("subject", {"pseudonym": ref(doc["case_id"], "case_id"), "study_ref": ref(doc["analysis_id"], "analysis_id")})
    o.set("synthetic", None, "not_provided_by_module", "photo=1.2.0")
    o.set("source_review_status", doc["doctor_review"]["status"])
    o.set("review", review_of("dental-photo", doc["doctor_review"]["status"]))
    o.set("mode", None, "not_provided_by_module", "photo=1.2.0")
    o.set("refusal", {"codes": [code("status", "failed")]} if doc["status"] == "failed" else None, "not_applicable")
    o.set("whole_result_blocked", False)
    blocks = [code("status", doc["status"])] if doc["status"] != "completed" else []
    blocks += [code("needs_review", r["code"]) for r in (doc.get("needs_review") or {}).get("reasons", [])]
    blocks += [code("warnings", w["code"]) for w in doc.get("warnings", [])]
    views = []
    for i in doc.get("images", []):
        v = i.get("view_type")
        q = i.get("quality") or {}
        if q.get("grade") not in (None, "good"):
            blocks.append(code(f"images.{v}.quality.grade", q.get("grade")))
        blocks += [code(f"images.{v}.quality.{x.get('severity')}", x.get("code")) for x in q.get("issues") or []]
        if i.get("status") != "analyzed":
            blocks.append(code(f"images.{v}.status", i.get("status")))
        elif i.get("view_source") != "doctor":
            # a view the model or the assistant named waits for the doctor (the module's own review)
            blocks.append(code(f"images.{v}.view_source", i.get("view_source")))
        else:
            views.append(code("images.view_type", v))
    o.set("module_blocks", sorted(set(blocks)))
    # brief 5.6: the module's own contradictions stand unresolved until the clinician decides
    o.set("module_contradictions", sorted({code(f"contradictions.{c['severity']}", c["code"])
                                           for c in doc.get("contradictions", [])}))
    pc = doc.get("patient_context") or {}
    contents = sorted(set(views)) + [code("patient_context.age_years", pc.get("age_years")),
                                     code("patient_context.dentition", pc.get("dentition"))]
    contents += sorted({code("model_versions.runtime", m.get("runtime")) for m in doc.get("model_versions", [])})
    o.set("contents", contents)
    parity = sorted({code("images.parity", (i.get("parity") or {}).get("value")) for i in doc.get("images", [])})
    o.set("laterality", {"source_status": parity,
                         "side_confirmed": bool(parity) and all(not p.endswith("=undetermined") and not
                                                                p.endswith("=null") for p in parity)})
    # the visit's day and each photo's day from the patient's anchor (result 1.2.0, photo audit P2-01): the module's
    # own dates, compared with the clinician's declaration of the study's day (П-17); never a photo's own date
    dates = []
    day = (doc.get("timepoint") or {}).get("days_from_anchor")
    if _whole(day):
        dates.append({"where": "timepoint", "days_from_anchor": day})
    for n, i in enumerate(doc.get("images", []), start=1):
        if _whole(i.get("days_from_anchor")):
            dates.append({"where": f"image:{n}", "days_from_anchor": i["days_from_anchor"]})
    o.set("module_dates", dates)
    o.set("observations", {})
    # its words (Д-63): its warnings, its contradictions and the reasons it asks for a review, in the language it
    # wrote them (`summary.language`, pipeline/run.py); without a summary the language is not known and the words
    # stay out (their codes are in module_blocks and module_contradictions)
    lang = (doc.get("summary") or {}).get("language")
    notices = []
    if lang in ("uk", "en"):
        for source, texts in (("warnings", [w.get("text") for w in doc.get("warnings", [])]),
                              ("contradictions", [c.get("text") for c in doc.get("contradictions", [])]),
                              ("needs_review", [r.get("text") for r in (doc.get("needs_review") or {}).get("reasons", [])])):
            notices += _notice(source, **{lang: texts})
    o.set("module_notices", notices)
    # its own quality rules on each photo (Д-64): `images[].quality` (analyzers/qc, config/qc_rules.yaml)
    o.set("quality_check", "own_rules")
    return o


def _whole(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _flag(text) -> str:
    """dental-ct's flag of a tooth's registration (fusion.fuse_jaw) as a code; a text the platform does not know is
    `unknown` (the tooth is then not placed: never a guess)."""
    if isinstance(text, str) and text.startswith("crown fit "):
        return "crown_fit"
    if text == "tooth position differs between CBCT and scan":
        return "moved"
    return "unknown"


def _ints(v, where: str) -> list[int]:
    if not isinstance(v, list) or not all(_tooth(x) for x in v):
        raise Refused("schema_invalid", where)
    return sorted(v)


# dental-ct's warning codes of a scan input (fusion.SCAN_WARNINGS): any other text is kept as `unknown_warning`,
# never as written (it could carry anything) and never as a crash
SCAN_WARNINGS = ("no_document", "status:auto", "status:draft", "status_unknown", "orientation_uncertain",
                 "seg_possibly_mirrored", "crowns_without_faces")
# dental-ct's codes of a tooth's limited registration in the scan's frame (fusion.export_scan_frame)
LIMITED = ("low_confidence", "possibly_mirrored", "handedness_undetermined")
_PENDING = re.compile(r"^param_pending:[a-z][a-z0-9_]{0,63}$")


def _segments(v) -> list[str]:
    """dental-ct's quadrants in words (qa.dentition.segment_of: `lower_right`)."""
    if v is None:
        return []
    ok = {f"{j}_{s}" for j in ("upper", "lower") for s in ("left", "right")}
    if not isinstance(v, list) or not all(x in ok for x in v):
        raise Refused("schema_invalid", "numbering_not_assessed")
    return sorted(set(v))


def _scan_entries(entries, where: str) -> list[dict]:
    if not isinstance(entries, list):
        raise Refused("schema_invalid", where)
    out = []
    for e in entries:
        files = e.get("files_sha256") if isinstance(e, dict) else None
        if not isinstance(files, list) or not all(_sha_or_none(x) for x in files):
            raise Refused("schema_invalid", f"{where}.files_sha256")
        docs = []
        for d in e.get("documents") or []:
            if not isinstance(d, dict) or not _sha_or_none(d.get("sha256")):
                raise Refused("schema_invalid", f"{where}.documents")
            docs.append({"sha256": d["sha256"], "jaw": d.get("jaw") if d.get("jaw") in ("upper", "lower") else None,
                         "status": d.get("status") if d.get("status") in ("auto", "draft", "labeled", "reviewed")
                         else None, "seg_possibly_mirrored": d.get("seg_possibly_mirrored") is True})
        warnings = e.get("warnings") or []
        if not isinstance(warnings, list) or not all(isinstance(w, str) for w in warnings):
            raise Refused("schema_invalid", f"{where}.warnings")
        out.append({"files_sha256": sorted(files), "documents": sorted(docs, key=lambda d: d["sha256"]),
                    "warnings": sorted({w if w in SCAN_WARNINGS else "unknown_warning" for w in warnings})})
    return out


def _number_or_none(v, where: str) -> float | None:
    if v is None:
        return None
    if not isinstance(v, (int, float)) or isinstance(v, bool) or not math.isfinite(v):
        raise Refused("schema_invalid", where)
    return float(v)


def fusion_geometry(doc: dict) -> dict:
    """What the registration reads of dental-ct's fusion (`ct_fusion.v0.2`, fusion.fuse_jaw): per jaw the transform
    as written, the teeth both studies hold, the module's numbering disagreements, crown fit and mirror check, per
    scan tooth its transform, move, fit, flags and the CBCT tooth its crown sits on; the scan inputs it read."""
    entries = _scan_entries((doc.get("scan_inputs") or []), "scan_inputs")
    jaws = {}
    for jaw in ("upper", "lower"):
        j = doc.get(jaw)
        if j is None:
            continue
        if not isinstance(j, dict):
            raise Refused("schema_invalid", jaw)
        error = "error" in j
        hand = j.get("handedness")
        if hand is not None and not (isinstance(hand, dict) and hand.get("state") in (
                "given_fits_better", "mirrored_copy_fits_better", "undetermined")):
            raise Refused("unknown_status", code(f"{jaw}.handedness.state", (hand or {}).get("state")))
        cbct = _ints(j.get("cbct_teeth", []), f"{jaw}.cbct_teeth")
        teeth = {}
        for k, t in (j.get("teeth") or {}).items() if not error else ():
            fdi = int(k)
            if not _tooth(fdi) or not isinstance(t, dict):
                raise Refused("schema_invalid", f"{jaw}.teeth")
            tt = t.get("tooth_transform_scan_to_cbct")
            cbct_tooth = t.get("cbct_tooth")
            if cbct_tooth is not None and not _tooth(cbct_tooth):
                raise Refused("schema_invalid", f"{jaw}.teeth.cbct_tooth")
            teeth[fdi] = {"in_cbct": fdi in cbct,
                          "transform": None if tt is None else _rigid(tt, f"{jaw}.teeth.tooth_transform_scan_to_cbct"),
                          "moved_mm": _number_or_none(t.get("moved_mm"), f"{jaw}.teeth.moved_mm"),
                          "rotated_deg": _number_or_none(t.get("rotated_deg"), f"{jaw}.teeth.rotated_deg"),
                          "residual_median_mm": _number_or_none(t.get("residual_median_mm"),
                                                                f"{jaw}.teeth.residual_median_mm"),
                          "flags": sorted({_flag(x) for x in t.get("flags") or []}), "cbct_tooth": cbct_tooth}
        dis = []
        for d in j.get("numbering_disagreements") or []:
            if not (isinstance(d, dict) and _tooth(d.get("scan")) and _tooth(d.get("cbct"))):
                raise Refused("schema_invalid", f"{jaw}.numbering_disagreements")
            dis.append({"scan": d["scan"], "cbct": d["cbct"]})
        jaws[jaw] = {"error": error,
                     "transform": None if error else _rigid(j["transform_scan_to_cbct"], f"{jaw}.transform_scan_to_cbct"),
                     "common_teeth": _ints((j.get("initial") or {}).get("common_teeth", []), f"{jaw}.initial"),
                     "scan_teeth": _ints(j.get("scan_teeth", []), f"{jaw}.scan_teeth"), "cbct_teeth": cbct,
                     "numbering_disagreements": sorted(dis, key=lambda d: (d["scan"], d["cbct"])),
                     "crown_fit_median_mm": None if error else _number_or_none(j.get("crown_fit_median_mm"), jaw),
                     "crown_fit_p95_mm": None if error else _number_or_none(j.get("crown_fit_p95_mm"), jaw),
                     "handedness": None if hand is None else {
                         "state": hand["state"], "possibly_mirrored": hand.get("possibly_mirrored") is True,
                         "dental_seg_flag": hand.get("dental_seg_flag") is True},
                     "teeth": teeth}
    return {"scan_inputs": entries, "scan_inputs_files": sorted(e["files_sha256"] for e in entries), "jaws": jaws,
            "withheld_segments": _segments(doc.get("numbering_not_assessed"))}


def _tooth_points(t: dict, where: str) -> dict:
    pts = {name: _point(t[name], f"{where}.{name}") for name in POINT_NAMES if t.get(name) is not None}
    for i, a in enumerate(t.get("apices") or []):
        pts[f"apices.{i}"] = _point(a, f"{where}.apices")
    return pts


def scan_frame_geometry(doc: dict) -> dict:
    """dental-ct's planner file in the scan's frame (`planner_scan_frame.v1`): per tooth its `transform_cbct_to_scan`
    and its points as written, and the scan inputs of its run (its provenance)."""
    entries = _scan_entries(((doc.get("provenance") or {}).get("inputs") or {}).get("intraoral_scans") or [],
                            "provenance.inputs.intraoral_scans")
    teeth = {}
    for k in _teeth_keys(doc.get("teeth") or {}, "teeth"):
        t = doc["teeth"][str(k)]
        reg = ((t.get("limited") or {}).get("registration")) or []
        if not isinstance(reg, list):
            raise Refused("schema_invalid", "teeth.limited.registration")
        teeth[k] = {"transform_cbct_to_scan": _rigid(t["transform_cbct_to_scan"], "teeth.transform_cbct_to_scan"),
                    "points": _tooth_points(t, "teeth"),
                    # what dental-ct limits of the tooth's registration in the scan's frame (low confidence, ...)
                    "limited_registration": sorted({x if x in LIMITED or (isinstance(x, str) and _PENDING.match(x))
                                                    else "unknown" for x in reg})}
    return {"scan_inputs": sorted(e["files_sha256"] for e in entries), "teeth": teeth}


def planner_geometry(doc: dict) -> dict:
    """dental-ct's planner file in the CBCT's frame (`ct_planner_export.v1`, LPS): per tooth its points as written."""
    return {"teeth": {k: {"points": _tooth_points(doc["teeth"][str(k)], "teeth")}
                      for k in _teeth_keys(doc.get("teeth") or {}, "teeth")}}


def geometry(module: str, raw: bytes) -> dict | None:
    """The geometry the registration reads of an accepted dental-ct file (fusion, scan-frame or planner) or of an
    accepted dental-face registration, or None."""
    if module == "dental-face":
        doc = json.loads(raw.decode("utf-8"))
        return face_geometry(doc) if doc.get("format") == "face_registration.v1" else None
    if module != "dental-ct":
        return None
    doc = json.loads(raw.decode("utf-8"))
    fmt = doc.get("schema_version")
    cs = doc.get("coordinate_system")
    if fmt == "ct_fusion.v0.2":
        return fusion_geometry(doc)
    if doc.get("teeth") is None:
        return None
    if fmt == "planner_scan_frame.v1" or (fmt == "planner_export.v1" and cs == SCAN_FRAME):
        return scan_frame_geometry(doc)
    if fmt == "planner_export.v1" and cs == "CBCT, LPS millimetres":
        return planner_geometry(doc)
    return None


_READERS = {"dental-seg": _seg, "dental-ct": _ct, "dental-ceph": _ceph, "dental-tmj-mri": _tmj,
            "dental-photo": _photo, "dental-face": _face}
# what makes a file look like another module's (wrong_module)
_OWN = {"dental-seg": lambda d: str(d.get("schema", "")).startswith("dental-seg"),
        "dental-ct": lambda d: str(d.get("schema_version", "")).startswith(CT_PREFIXES),
        "dental-ceph": lambda d: isinstance(d.get("module"), dict) and d["module"].get("name") == "dental-ceph",
        "dental-tmj-mri": lambda d: ("joints" in d and "study" in d) or "null_means" in d,
        "dental-photo": lambda d: "analysis_id" in d and "doctor_review" in d,
        "dental-face": lambda d: isinstance(d.get("module"), dict) and d["module"].get("name") == "dental-face"}


def read(module: str, path) -> Read:
    """Read one output file of `module`. Never raises for the file's content: a file the platform does not
    accept comes back with `accepted=False` and a rejection code."""
    return read_bytes(module, Path(path).read_bytes())


def read_bytes(module: str, raw: bytes) -> Read:
    """`read` for bytes already in memory (the intake reads each file once)."""
    if module not in _READERS:
        raise ValueError(f"unknown module {module!r}")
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
        try:
            fields, nulls = _READERS[module](doc).done()
        except (KeyError, TypeError, AttributeError, IndexError, ValueError):
            # a structure the contract does not describe (e.g. `provenance: null`): refused, never a crash
            raise Refused("schema_invalid", "structure") from None
        from . import findings as FD             # (findings reads this module's code screening)
        try:
            found = FD.extract(module, fields["kind"], doc)
        except FD.UnknownStatus:                 # a verdict state the platform does not know (brief 5.5)
            raise Refused("unknown_status", "findings") from None
        except (KeyError, TypeError, AttributeError, IndexError, ValueError):
            raise Refused("schema_invalid", "findings") from None
        if FD.problems(module, fields["kind"], found):
            # a finding the case document cannot hold as the module wrote it (a name, a state, a tooth number, a
            # value): the file is refused here, before the case is built - never the whole case
            raise Refused("schema_invalid", "findings")
    except Refused as r:
        return Read(module, digest, False, rejection={"code": r.code, **({"codes": r.codes} if r.codes else {})})
    return Read(module, digest, True, fields, nulls, findings=found)
