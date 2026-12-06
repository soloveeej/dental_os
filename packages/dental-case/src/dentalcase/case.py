"""Reference parser of the case document (requirements PLT-CASE-01, PLT-CASE-02).

`validate(doc)` checks the JSON Schema and the rules the schema cannot express:

- every null has a reason in `null_reasons` under its JSON pointer, and every reason points to a null;
- study keys and result ids are unique; a study's results point back to it;
- an output lists every source as an accepted result;
- an accepted result has its kind, format, version and review status; a refused one has none of them;
- a validated state names its decision-log record; the validation list covers exactly the module versions of
  the accepted results; a contradiction cites the declarations and accepted results only;
- version 1 names no previous version and every later version names one;
- a case that is not synthetic holds no result a module marks as synthetic;
- with `derived` (the default), for a document built with the current data files: the validation states, the
  contradictions and the outputs are what this package derives from the document's own results. An edited output,
  a contradiction or a validation state nobody derived is an error (`build.verify` checks the results themselves
  against the files). A document built with other data files is `stale` - valid, but to be rebuilt before its
  derived parts are used.

`case_sha256(doc)` is the identity of a case version: the canonical JSON of the whole document.
"""
from __future__ import annotations

import hashlib
import json
from importlib import resources
from pathlib import Path
from typing import Any, Iterator

from jsonschema import Draft202012Validator

from . import adapters, capabilities, faces, params as P, registration, review, views, vocab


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


def _schema_problem(e) -> str:
    """A rule of the schema a stored document breaks, where and which - never what it holds there: the problems of a
    case go into its errors and its page's refusal, and an edited document may hold a date or a name anywhere (found
    while fixing RC5G-07). A key on the way the screen of notes refuses is `redacted`, as the adapter does a module
    file's; a property it lacks is named (the schema's own name)."""
    from .findings import _screen               # (findings reads this module: imported when first used)

    where = "/".join(str(k) if isinstance(k, int) or not _screen(str(k)) else "redacted"
                     for k in e.absolute_path) or "(root)"
    if e.validator == "required" and isinstance(e.instance, dict):
        missing = [k for k in e.validator_value if k not in e.instance]
        return f"schema: {where}: lacks {', '.join(missing)}"
    return f"schema: {where}: breaks its rule {e.validator}"


def problems(doc: Any, derived: bool = True, params=None) -> list[str]:
    """Every rule the document breaks (empty: valid). `params`: the parameters its derived parts are checked with
    (the shipped file unless given)."""
    out = [_schema_problem(e)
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
        # a face scan's state is its accepted result's own (Д-95); no other study has one
        want = faces.study_state(doc["module_results"], s["study_key"]) if s["modality"] == "face_scan" else None
        if s["face_scan_state"] != want:
            out.append(f"study {s['study_key']}: its face scan state is not its accepted result's")
    ci = doc["clinical_input"]
    for s in doc["studies"]:
        # a study's day and mandible state are the clinician's declarations (П-17, П-18), nothing else
        key = s["study_key"]
        day = None if s["modality"] == "attachment" else (ci["days_from_anchor"].get(key) or {}).get("value")
        state = "unknown" if s["modality"] == "attachment" else \
            (ci["mandible_state"].get(key) or {}).get("value") or "unknown"
        if s["days_from_anchor"] != day:
            out.append(f"study {key}: its day from the anchor is not the declared one")
        if s["mandible_state"] != state:
            out.append(f"study {key}: its mandible state is not the declared one")
    listed = {rid for s in doc["studies"] for rid in s["result_ids"]}
    out += [f"result {i} is in no study" for i in sorted(set(by_id) - listed)]
    for r in doc["module_results"]:
        fields = ("kind", "format", "format_version", "review", "whole_result_blocked")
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
    want = sorted({(r["module"], r["module_version"] or "unknown") for r in doc["module_results"] if r["accepted"]})
    have = [(v["module"], v["module_version"]) for v in doc["validation"]]
    if sorted(have) != want or len(set(have)) != len(have):
        out.append("validation does not list exactly the module versions of the accepted results")
    for c in doc["contradictions"]:
        for s in c["sources"]:
            if s != "clinical_input" and (s not in by_id or not by_id[s]["accepted"]):
                out.append(f"contradiction {c['contradiction_id']}: source {s} is not an accepted result")
    if (doc["case_version"] == 1) != (doc["previous_version_sha256"] is None):
        out.append("only version 1 names no previous version")
    if not doc["synthetic"]:
        out += [f"synthetic result {r['result_id']} in a case that is not synthetic"
                for r in doc["module_results"] if r["synthetic"] is True]
    out += registration.structure_problems(doc)
    out += _view_problems(doc, by_id)
    out += _review_problems(doc)
    out += _finding_problems(doc)
    if derived and not out:
        out += derived_problems(doc, params)
    return out


DATA_FILES = (("profiles_sha256", "profiles.yaml"), ("capabilities_sha256", "capabilities.yaml"),
              ("status_map_sha256", "status_map.yaml"), ("validation_records_sha256", "validation_records.yaml"))


def stale(doc: dict, params=None) -> list[str]:
    """The data files (and the glossary, and the parameters) that changed since the document was built. A stale
    document stays a valid record of what was derived then; its derived parts are not trusted until the case is
    rebuilt."""
    prov = doc["provenance"]
    out = [name for key, name in DATA_FILES if prov[key] != adapters.data_sha256(name)]
    if prov["glossary_version"] != capabilities.glossary_version():
        out.append("glossary.yaml")
    if prov["params_sha256"] != (params or P.load()).sha256:
        out.append("params.yaml")
    return out


def derived_problems(doc: dict, params=None) -> list[str]:
    """The derived parts of a valid, current document against what this package derives from its results now
    (nothing to compare for a stale one: see `stale`). The registration first: the outputs read its levels."""
    out: list[str] = []
    params = params or P.load()
    if stale(doc, params):
        return out
    validation_of, entries = capabilities.validation_entries(doc["module_results"])
    if doc["validation"] != entries:
        out.append("validation differs from the validation records")
    out += registration.derived_problems(doc, params)
    if out:
        return out
    if doc["contradictions"] != capabilities.contradictions(doc):
        out.append("contradictions differ from what the results and declarations give")
    elif doc["outputs"] != capabilities.assess(doc, validation_of):
        out.append("outputs differ from what the results give")
    return out


def _face_view_problems(doc: dict, v: dict, r: dict | None) -> list[str]:
    """A face scan's surface among the views (Д-94): the attachment of its face study that the accepted `face_scan`
    result it names holds by sha256, in that study's own frame, shown exactly when it has no problem of its kind."""
    study = next((s for s in doc["studies"] if s["study_key"] == v["study_key"]), None)
    if r is None or not r["accepted"] or r["kind"] != "face_scan" or r["study_key"] != v["study_key"] \
            or study is None or study["modality"] != "face_scan" \
            or (r["observations"] or {}).get("surface_sha256") != v["sha256"] \
            or {"path": v["path"], "sha256": v["sha256"]} not in study["attachments"]:
        return [f"view {v['view_id']}: not the surface an accepted face scan result of its study names"]
    out = []
    if v["role"] != "surface" or v["structure"] != views.FACE_STRUCTURE or v["frame_id"] != f"face:{v['study_key']}":
        out.append(f"view {v['view_id']}: a face scan's surface names the face and its own study's frame")
    if v["accepted"] != (v["problem"] is None) or (v["problem"] is not None and v["problem"] not in (
            "header", "size", "content")):
        out.append(f"view {v['view_id']}: shown exactly when it has no problem of its kind")
    return out


def _view_problems(doc: dict, by_id: dict) -> list[str]:
    """The files for display (Д-47): numbered in order; each of a result of its own study that is accepted or that the
    clinician decided not to use (Д-71), named after that result; a surface in its CBCT study's own frame, a report
    with neither structure nor frame. A face scan's surface by its own rules (`_face_view_problems`); every accepted
    face scan result's surface among its study's attachments is a view, once."""
    from .build import VIEW_PATH

    out = []
    for n, v in enumerate(doc["views"], 1):
        r = by_id.get(v["result_id"])
        g = VIEW_PATH.fullmatch(v["path"])
        if v["view_id"] != f"v{n}":
            out.append(f"view {v['view_id']}: the views are numbered v1, v2, … in order")
        if v["path"].startswith("attachments/"):
            out += _face_view_problems(doc, v, r)
            continue
        taken = r is not None and (r["accepted"] or (r["rejection"] or {}).get("code") == "rejected_by_clinician")
        if not taken or r["module"] != "dental-ct" or r["study_key"] != v["study_key"]:
            out.append(f"view {v['view_id']}: not of a dental-ct result of its study that is taken or withdrawn")
            continue
        if not g or g["study"] != v["study_key"] or not r["path"].endswith(f"-run-{g['n']}.json") \
                or (g["partner"] is not None) != ("/with-" in r["path"]) \
                or (g["partner"] is not None and f"/with-{g['partner']}/" not in r["path"]):
            out.append(f"view {v['view_id']}: not named after its result")
        if v["role"] == "surface" and (v["structure"] is None or v["structure"] != (g["structure"] if g else None)
                                       or v["frame_id"] != f"study:{v['study_key']}"):
            out.append(f"view {v['view_id']}: a surface names its structure and its CBCT study's frame")
        if v["role"] == "report" and (v["structure"] is not None or v["frame_id"] is not None):
            out.append(f"view {v['view_id']}: a report has no structure and no frame")
        if v["accepted"] != (v["problem"] is None) or (v["problem"] is not None and v["problem"] not in (
                ("not_text", "not_html", "active_content") if v["role"] == "report" else ("structure", "header",
                                                                                         "size"))):
            out.append(f"view {v['view_id']}: shown exactly when it has no problem of its kind")
    shown = [(v["study_key"], v["path"]) for v in doc["views"] if v["path"].startswith("attachments/")]
    if len(shown) != len(set(shown)):
        out.append("a face scan's surface is a view once")
    for s in doc["studies"]:
        if s["modality"] != "face_scan":
            continue
        named = {r["observations"]["surface_sha256"] for r in faces.face_scans(doc["module_results"])
                 if r["study_key"] == s["study_key"]}
        for a in s["attachments"]:
            if a["sha256"] in named and (s["study_key"], a["path"]) not in shown:
                out.append(f"study {s['study_key']}: the surface its accepted result names is not among the views")
    return out


def _review_problems(doc: dict) -> list[str]:
    """The review slot (Д-50): decisions numbered by the journal, one per subject, each a decision the layer takes;
    a result refused as `rejected_by_clinician` exactly when a decision in force says it is not used, and names it."""
    out = []
    rv = doc["review"]
    seen, subjects = set(), set()
    for d in rv["decisions"]:
        out += [f"decision {d['decision_id']}: {p}" for p in review.case_entry_problems(
            {k: v for k, v in d.items() if k != "state"})]
        key = review.subject_key(d["kind"], d["subject"]) if not review.case_entry_problems(
            {k: v for k, v in d.items() if k != "state"}) else None
        if d["decision_id"] in seen or (key is not None and key in subjects):
            out.append(f"decision {d['decision_id']}: one decision per subject and per id")
        seen.add(d["decision_id"])
        subjects.add(key)
    if rv["journal_head"] is None and rv["decisions"]:
        out.append("decisions without the journal's head")
    if rv["journal_head"] is not None and any(int(d["decision_id"][1:]) > rv["journal_head"]["count"]
                                             for d in rv["decisions"]):
        out.append("a decision after the journal's head")
    not_used = review.withdrawn(rv)
    for r in doc["module_results"]:
        rej = r["rejection"] or {}
        if rej.get("code") == "rejected_by_clinician":
            codes = rej.get("codes") or []
            if r["sha256"] not in not_used or codes[:1] != [f"decision={not_used[r['sha256']]}"]:
                out.append(f"result {r['result_id']}: refused as rejected by the clinician without that decision")
            # after the decision, only a dental-face registration's: its kind, then the one or two face surfaces it
            # named (the builder's; Д-131)
            rest = codes[1:]
            if rest and (r["module"] != "dental-face" or rest[0] != faces.SET_ASIDE or not 2 <= len(rest) <= 3
                         or not all(faces.SET_ASIDE_RE.match(c) for c in rest[1:])):
                out.append(f"result {r['result_id']}: a result set aside with codes the builder does not give")
        elif r["accepted"] and r["sha256"] in not_used:
            out.append(f"result {r['result_id']}: the clinician decided it is not used, and it is accepted")
    return out


def _finding_problems(doc: dict) -> list[str]:
    """The findings (Д-141): numbered in order; each of an accepted result whose kind has findings, in that module's
    frame and namespace, of a quantity its contract names (`findings.yaml`), with a value the platform takes, and no
    code or line of a module's words that could carry a date or a card (the intake's screen: RC5G-07)."""
    from . import findings as FD

    out = []
    kinds = FD.families()
    by_id = {r["result_id"]: r for r in doc["module_results"]}
    for n, f in enumerate(doc["findings"]):
        where = f"finding {f['finding_id']}"
        if f["finding_id"] != f"f{n + 1}":
            out.append(f"{where}: not numbered in order")
        r = by_id.get(f["result_id"])
        if r is None or not r["accepted"]:
            out.append(f"{where}: of no accepted result")
            continue
        spec = kinds.get((r["module"], r["kind"]))
        if spec is None:
            out.append(f"{where}: a result whose kind has no findings")
            continue
        if f["frame"] != spec["frame"]:
            out.append(f"{where}: not in its module's frame")
        if f["entity"]["kind"] in ("tooth", "tooth_pair") and f["entity"].get("namespace") != r["module"]:
            out.append(f"{where}: a tooth outside its module's namespace")
        if f["entity"]["kind"] == "tooth_pair" and not ("fdi" in f["entity"] and "fdi2" in f["entity"]):
            out.append(f"{where}: a pair of teeth without both its numbers")
        if f["entity"]["kind"] == "tooth_pair" and f["entity"].get("fdi") == f["entity"].get("fdi2"):
            out.append(f"{where}: a pair of one tooth twice")
        if f["entity"]["kind"] != "tooth_pair" and "fdi2" in f["entity"]:
            out.append(f"{where}: a second tooth number on what is no pair of teeth")
        # a code or a line of a module's words that could carry a date or a card: the intake's screen, again
        # (RC5G-07) - said, never repeated: the problems of a case go into its errors and its page's refusal
        if FD.screened(f):
            out.append(f"{where}: a code or a line of a module's words that could carry a date or a card")
        if not FD.named(r["module"], r["kind"], f["quantity"]):
            out.append(f"{where}: a quantity its module's contract does not name")
        elif not FD.value_ok(r["module"], r["kind"], f["quantity"], f["value"], f["unit"]):
            # a text the case's schema bounds but the platform never takes: a category of its own, or a value the
            # contract lists for the quantity (Д-166)
            out.append(f"{where}: a value its module's contract does not take")
    return out


def _modality(doc: dict, study_key: str) -> str | None:
    return next((s["modality"] for s in doc["studies"] if s["study_key"] == study_key), None)


def validate(doc: Any, derived: bool = True, params=None) -> dict:
    found = problems(doc, derived, params)
    if found:
        raise CaseError(found)
    return doc


def load(path, derived: bool = True, params=None) -> dict:
    """Read and validate a case document (`derived=False` for an earlier version kept as it was)."""
    return validate(json.loads(Path(path).read_text(encoding="utf-8")), derived, params)
