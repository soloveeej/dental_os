"""The finding record (brief 5.5; phase 5, `docs/phase5.md`, sections 1 and 8; decision Д-141).

`extract(module, kind, doc)` gives the findings of one accepted module result: each value a lens asks for, **as the
module gave it** - nothing measured, converted or judged here. A value the module did not give is a finding with
`value: None` and the module's own reasons, never left out (PLT-H06). The quantities each module gives are the rows of
`findings.yaml` (the contract); `tests/test_findings.py` holds the two to each other and to the modules' own examples.
The adapter reads a result's findings with its file and refuses the file when `problems` finds any (a structure, a
name, a state or a value the case document cannot hold): one odd file never stops the building of a case.

A finding here is the module's part of the record: entity, quantity, value, unit, frame, its uncertainties each with
its kind (a 95 % interval, a 95 % range, a spread of samples - never renamed into a probability), the module's own
status of the value, its own verdicts on it (each with its state, its codes, its numbers and its words), and the
module's own evidence of it (the key slice, the landmarks, the points used). What a module says is carried as codes
`name=value` (`adapters.code`: ASCII, no date in digits, no run of five digits; then `_screen`: no date in words and no
number grouped like a card's or a phone's - a value that fails is `redacted`), a value is a number, a truth value, a
category of lower-case letters, digits and `_` that the screen of notes passes, or one of the values the contract lists
for its quantity as the module's own code writes them (`class_I`, `A`); a module's words (a norm's source, its notes)
as screened lines. A value or a unit the module did not give is `None` with its reasons under `_nulls` - the builder
moves them to the document's `null_reasons` (PLT-CASE-02): `not_provided_by_module`, or `value_not_taken` where the
module gave a value the case document cannot hold. The rest of brief 5.5 - the source (module, version,
schema, sha256), the display status, mode, validation, review, the day, the link level - is the result's and its
study's, joined by `result_id`, so it is never written twice.
"""
from __future__ import annotations

import copy
import math
import re
from functools import lru_cache
from importlib import resources
from typing import Any

import yaml

from .adapters import code, notice_lines, suspect

CATEGORY = re.compile(r"[a-z][a-z0-9_]{0,40}")      # a module's category as the case document holds it
LISTED = re.compile(r"[A-Za-z][A-Za-z0-9_ /()-]{0,60}")   # the bound of a value the contract lists (the case schema's)
# digits grouped like a card's or a phone's: three groups or more, nine digits or more (a code's `_` read as a space)
_GROUPED_DIGITS = re.compile(r"(?<![\d.])\d{2,}(?:[ _-]\d{2,}){2,}(?![\d.])")


def _screen(text: str) -> bool:
    """Whether a module's code value or line of words could carry a date or a card or phone number (Д-169): a date in
    digits or a run of five digits (`adapters.suspect`), a date in words, in Roman numerals or spaced
    (`review.date_words`), digits grouped like a card's or a phone's. A hash is the module's own reference, and a
    literature year or a measurement in its words is no date."""
    from .review import date_words              # (review reads this module's lenses: imported when first used)

    t = re.sub(r"[_:]", " ", text)
    return suspect(t) or date_words(t) or any(len(re.sub(r"\D", "", m.group())) >= 9
                                              for m in _GROUPED_DIGITS.finditer(t))


def _screened_code(c: str) -> str:
    name, _, value = c.partition("=")
    return f"{name}=redacted" if _screen(value) else c


def _lines(texts) -> list[str]:
    """A module's words as the lines of a notice, each screened: a line that could carry a date or a number is
    `redacted`."""
    return ["redacted" if _screen(line) else line for line in notice_lines([t for t in texts if isinstance(t, str)])]


class UnknownStatus(ValueError):
    """A verdict state the platform does not know: it stops the intake of the result (brief 5.5), never guessed."""


@lru_cache(maxsize=None)
def contract() -> dict:
    return yaml.safe_load(resources.files("dentalcase").joinpath("findings.yaml").read_text(encoding="utf-8"))


@lru_cache(maxsize=None)
def families() -> dict:
    """{(module, kind): {"frame": ..., "patterns": (...)}} of the contract."""
    return {(k["module"], k["kind"]): {"frame": k["frame"], "patterns": tuple(q["pattern"] for q in k["quantities"])}
            for k in contract()["kinds"]}


@lru_cache(maxsize=None)
def _listed_rows() -> dict:
    """{(module, kind): ((pattern, values), ...)} of the contract's rows that list their values."""
    return {(k["module"], k["kind"]): tuple((q["pattern"], tuple(q["values"])) for q in k["quantities"] if q.get("values"))
            for k in contract()["kinds"]}


def _matches(pattern: str, quantity: str) -> bool:
    parts, pat = quantity.split(":"), pattern.split(":")
    return len(pat) == len(parts) and all(a == "*" or a == b for a, b in zip(pat, parts))


@lru_cache(maxsize=None)
def _flagged_rows() -> dict:
    """{(module, kind): ((pattern, flagged results), ...)} of the contract's rows that name the results their module
    flags."""
    return {(k["module"], k["kind"]): tuple((q["pattern"], tuple(q["flagged"])) for q in k["quantities"] if "flagged" in q)
            for k in contract()["kinds"]}


def flagged(module: str, kind: str, quantity: str) -> tuple | None:
    """The results of a verdict its module itself flags, as the contract names them from the module's own code
    (`flagged`): only those enter a draft problem list (R5C-01). None where the contract names none (Д-166 then)."""
    rows = [vs for p, vs in _flagged_rows().get((module, kind), ()) if _matches(p, quantity)]
    return tuple(v for vs in rows for v in vs) if rows else None


# the forms a row of the contract may give its value alone (findings.yaml: `<form>: true`), and what each takes - none
# of them a unit: `given` - true or none (a value the platform says as given or not, or writes true where the module
# names what it is of: a missing tooth, a crown, a tooth without a number); `truth` - true, false or none (a module's own
# truth value: whether dental-ct found the pulp); `none` - none alone (a part the module does not give, said with its
# reasons) (Д-240, Д-251, Д-254)
FORMS = {"given": lambda v: v is None or v is True, "truth": lambda v: v is None or isinstance(v, bool),
         "none": lambda v: v is None}


@lru_cache(maxsize=None)
def _form_rows() -> dict:
    """{(module, kind): ((pattern, form), ...)} of the contract's rows whose value has one form alone (`FORMS`)."""
    return {(k["module"], k["kind"]): tuple((q["pattern"], form) for q in k["quantities"]
                                            for form in FORMS if q.get(form) is True)
            for k in contract()["kinds"]}


def value_form(module: str, kind: str, quantity: str) -> str | None:
    """The form the contract gives this quantity's value alone (`given`, `truth` or `none`), or None."""
    return next((f for p, f in _form_rows().get((module, kind), ()) if _matches(p, quantity)), None)


def listed(module: str, kind: str, quantity: str) -> tuple:
    """The values the contract lists for a quantity, as the module's own code writes them (its source named in
    `findings.yaml`): a value among them is taken as it is."""
    return tuple(v for p, vs in _listed_rows().get((module, kind), ()) if _matches(p, quantity) for v in vs)


def value_ok(module: str, kind: str, quantity: str, value: Any, unit: str | None = None) -> bool:
    """Whether the case document holds this value of a finding: a finite number, a truth value, a category that
    passes the screen of notes, or one the contract lists for its quantity (the parser asks it of a stored document) -
    a value of dental-ct's with a unit a finite number alone (Д-206; RC5D-05), a quantity whose values the contract
    lists one of them alone, one of a form of its own that form alone (`FORMS`: Д-240, Д-254) - and none of these with
    a unit (RC6-01, RC6-03)."""
    form, values = value_form(module, kind, quantity), listed(module, kind, quantity)
    if form or values:
        # a value of one form, or one of its listed words - the extractor writes no unit there: a unit is no value of
        # it, whatever the module (asked before dental-ct's units: RC6-01)
        if unit is not None:
            return False
        if form:                                 # given (true), a truth value, none: that alone (R6-02, RC6C-03)
            return FORMS[form](value)
        return value is None or _value(value, values) == value      # one of its words as written, nothing else
    if module == "dental-ct" and unit is not None:
        return value is None or _number(value) is not None
    if isinstance(value, str):
        return _value(value) == value
    return value is None or isinstance(value, bool) or _number(value) is not None


def named(module: str, kind: str, quantity: str) -> bool:
    """Whether the contract names `quantity` for that module's kind (`*` stands for one part between colons)."""
    spec = families().get((module, kind))
    if spec is None:
        return False
    parts = quantity.split(":")
    return any(len(p.split(":")) == len(parts) and all(a == "*" or a == b for a, b in zip(p.split(":"), parts))
               for p in spec["patterns"])


def _number(v: Any) -> Any:
    """A finite number as the module gives it, else None."""
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else None


def _value(v: Any, listed_values: tuple = ()) -> Any:
    """A module's value as the case document may hold it: a finite number, a truth value, a category - lower-case
    letters, digits and `_`, which the screen of notes passes (no date in words, no number that could be a phone or a
    card) -, or a value the contract lists for its quantity, as written; anything else is no value, said by `_nulls`
    (`value_not_taken`)."""
    from .review import note_suspect             # (review reads this module's lenses: imported when first used)

    if v is None:
        return v
    if listed_values:           # a quantity whose values the contract lists: those alone, as written - a truth value or
        # a number there is none of them (R6-02: a root filling's kind `true` would read «treated: yes»)
        return v if isinstance(v, str) and v in listed_values and LISTED.fullmatch(v) else None
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return _number(v)
    if isinstance(v, str) and CATEGORY.fullmatch(v) and not note_suspect(v.replace("_", " ")):
        return v
    return None


def _f(entity: dict, quantity: str, value: Any, unit: str | None, frame: str, *, uncertainty: list | None = None,
       status: list[str] | None = None, verdicts: list | None = None, why: list[str] | None = None,
       evidence: list[str] | None = None, listed_values: tuple = (), numeric: bool = False) -> dict:
    # `numeric`: a measured value with its unit (dental-ct's) is a finite number or none - a category, a truth value, a
    # table or a list there is no measurement the platform takes (RC5C-04)
    taken = None if numeric and _number(value) is None else _value(value, listed_values)
    nulls = {}
    if taken is None:
        codes = list(why or [])
        if value is not None:
            # a value the module gave that the case document cannot hold as it is: the platform's refusal, never said
            # as the module's (Д-173)
            codes.append("value_not_taken")
        nulls["value"] = {"reason": "value_not_taken" if value is not None else "not_provided_by_module",
                          "codes": codes}
    if unit is None:                     # a category, a verdict: no unit (a measured value's unit the module gives)
        nulls["unit"] = {"reason": "not_applicable"}
    return {"entity": entity, "quantity": quantity, "value": taken, "unit": unit, "frame": frame,
            "uncertainty": (uncertainty or []) if taken is not None else [], "source_status": status or [],
            "verdicts": verdicts or [], "evidence": evidence or [], "_nulls": nulls}


def _interval(kind: str, pair: Any) -> list[dict]:
    """A 95 % interval or range as the module gives it ([low, high]) - never renamed into a probability."""
    if isinstance(pair, list) and len(pair) == 2 and all(_number(x) is not None for x in pair):
        return [{"kind": kind, "low": pair[0], "high": pair[1]}]
    return []


def _verdict(name: str, state: str, codes: list[str] | None = None, values: dict | None = None,
             text: list[str] | None = None) -> dict:
    return {"name": name, "state": state, "codes": codes or [],
            "values": {k: x for k, x in (values or {}).items() if _number(x) is not None}, "text": text or []}


def _verdicts(table: Any) -> list[dict]:
    """A module's own verdicts on a value: name, state, the parameters it waits for and its reasons, as codes."""
    out = []
    for name, v in sorted((table or {}).items()):
        if isinstance(v, dict):
            out.append(_verdict(code("verdict", name)[8:], code("state", v.get("status"))[6:],
                                [code("param", p) for p in v.get("params") or []]
                                + [code("reason", r) for r in v.get("reasons") or []]))
    return out


def _tooth(fdi: Any, namespace: str, **more) -> dict:
    return {"kind": "tooth", "fdi": int(fdi), "namespace": namespace, **more}


def _fdi_keys(table: Any) -> list[str]:
    """The keys of a module's table by tooth that are tooth numbers (a table of marks beside them is no tooth)."""
    return sorted((k for k in (table or {}) if isinstance(k, str) and k.isdigit()), key=int)


# ------------------------------------------------------------------------------------------------- dental-ceph
NORM_VALUES = ("z", "deviation", "threshold")
NORM_RANGES = ("z_range", "z_ci95", "deviation_range")


def _ceph(doc: dict) -> list[dict]:
    out = []
    for key, m in sorted(doc["measurements"].items()):
        u = m.get("uncertainty") if isinstance(m.get("uncertainty"), dict) else {}
        # its 95 % interval where its uncertainty holds; its 95 % range over the unknown side of a point of one
        # contour (`single_contour.range95`: the module's own words for it are in its report)
        sc = m.get("single_contour") if isinstance(m.get("single_contour"), dict) else {}
        unc = (_interval("ci95", u.get("ci95")) if u.get("status") == "ok" else []) + \
            _interval("range95", sc.get("range95"))
        n = m["norm"]
        # its numbers as numbers (a z of 0.6666666666666666 as a code would be screened as a possible card number);
        # one it does not give is said by a code `name=null`; its source in its own words, screened as notices are
        values = {k: n[k] for k in NORM_VALUES}
        for k in NORM_RANGES:
            pair = n.get(k)
            if isinstance(pair, list) and len(pair) == 2:
                values.update({f"{k}_low": pair[0], f"{k}_high": pair[1]})
        norm = _verdict("norm", code("s", n["status"])[2:],
                        [code("set", n.get("set")), code("selection", n["selection"]), code("verify", n.get("verify")),
                         code("reason", n.get("reason")), code("threshold_confirmed", n["threshold_confirmed"])]
                        + [code(k, None) for k in NORM_VALUES if _number(n[k]) is None],
                        values, _lines([n.get("source"), n.get("population_uk"), n.get("note_uk")]))
        # the population its norm is of, as the module writes it (its age band, whether the patient is inside it)
        pop = n.get("population") if isinstance(n.get("population"), dict) else {}
        population = [code(f"population.{k}", "_to_".join("null" if x is None else str(x) for x in v)
                           if isinstance(v, list) else v) for k, v in sorted(pop.items())]
        status = [code("status", m["status"]), code("group", m["group"]), code("uncertainty", u.get("status")),
                  code("definition_verify", m.get("definition_verify"))] + \
            [code("flag", f) for f in m.get("flags") or []] + population
        why = [code("status", m["status"])] + ([code("hidden_reason", m["hidden_reason"])]
                                               if m.get("hidden_reason") else [])
        # a value only where the module's own status says it is shown (`ok`): a hidden, missing or degenerate one is
        # no value, whatever the file holds beside it
        value = m["value"] if m["status"] == "ok" else None
        out.append(_f({"kind": "profile"}, f"measurement:{code('m', key)[2:]}", value, m["unit"], "cephalogram",
                      uncertainty=unc, status=status, verdicts=[norm], why=why,
                      evidence=[code("point", p) for p in m.get("points_used") or []]))
    interp = doc.get("interpretation") or {}
    for name, r in sorted((interp.get("rules") or {}).items()):
        if not isinstance(r, dict):
            continue
        state = "enabled" if r.get("enabled") is True else "disabled"
        # its result only while the rule is enabled (it gives none while it is off)
        quantity = f"rule:{code('r', name)[2:]}"
        out.append(_f({"kind": "profile"}, quantity, r.get("result") if state == "enabled"
                      else None, None, "cephalogram", status=[code("enabled", r.get("enabled") is True)],
                      verdicts=[_verdict(code("r", name)[2:], state,
                                         [code("z_threshold_confirmed", interp.get("z_threshold_confirmed") is True)],
                                         text=_lines([r.get("note_uk")]))],
                      why=[code("rule", state)], listed_values=listed("dental-ceph", "ceph_analysis", quantity)))
    return out


# --------------------------------------------------------------------------------------------------- dental-ct
CT_TOOTH_ANGLES = ("angulation_deg", "inclination_deg", "tilt_from_plane_normal_deg")
# given or not, in the CBCT's frame: lens 3, B-1 (the axis, the crown tip); lens 6, E-6 (the apex: the mean of its
# apices)
CT_CBCT_POINTS = ("axis", "crown_tip", "apex")
# lens 5 (P-2, P-4): a tooth's crown, root and bone along its axis, and its crown tip against its jaw's occlusal plane, as
# dental-ct's teeth.py measure_tooth writes them - each a number (a count of roots too) with what it is (dental-ct's
# definition, as a code)
CT_TOOTH_PROSTHETIC = (("root_length_mm", "mm"), ("crown_length_mm", "mm"), ("crown_root_ratio", "ratio"),
                       ("root_in_bone_mm", "mm"), ("cej_to_crest_mm", "mm"), ("bone_support_pct", "%"),
                       ("n_roots", None), ("tip_to_occlusal_plane_mm", "mm"))
# those it writes only with a bone crest found (its teeth.py measure_tooth)
CT_TOOTH_BONE = ("root_in_bone_mm", "cej_to_crest_mm", "bone_support_pct")
CT_TOOTH_MEANING = {
    # along the axis from the apex (the mean of its apices): the CEJ's height is the root's length; the crown's is the
    # tooth's length (its `length_mm`: to its most coronal point, from the apex or from its most apical point where that
    # lies beyond the apex) less the root's; the crest's height (at most the tooth's length) the root in bone (R5F-08)
    "root_length_mm": [code("basis", "apex_to_cej_along_the_axis")],
    "crown_length_mm": [code("basis", "tooth_length_less_root_length")],
    "crown_root_ratio": [code("basis", "crown_length_over_root_length")],
    "root_in_bone_mm": [code("basis", "apex_to_bone_crest_along_the_axis")],
    "cej_to_crest_mm": [code("basis", "cej_to_bone_crest_along_the_axis"),
                        code("sign", "positive_with_the_crest_towards_the_apex")],
    "bone_support_pct": [code("basis", "apex_to_crest_at_most_the_cej_over_apex_to_cej")],
    # its frame.py JawFrame.height: positive beyond the plane towards the opposing jaw
    "tip_to_occlusal_plane_mm": [code("sign", "positive_beyond_the_plane_towards_the_opposing_jaw")],
}
# lens 6 (E-3, E-5, E-7): what each of dental-ct's endodontic values is, read from its analysis/findings.py - a root
# filling's extent and its end against the apex (`root_filling`: h = (point - apex) . axis, its root part below the
# boundary of crown and root; negative past the mean apex, `beyond_mean_apex`), the pulp's volume (its pulp labels'
# voxels) and the end of the visible canal (`pulp_info`), the relative drop of grey near the apex (`periapical_lucency`:
# (the bone shell's median - the zone's mean) / (the bone shell's median - soft tissue's)); whether the pulp was found
# and a darker zone near the apex its experimental signs (F07, F12: research mode only)
CT_ENDO_MEANING = {
    "root_filling:extent_mm": [code("basis", "extent_of_its_dense_root_core_along_the_axis")],
    "root_filling:closest_to_apex_mm": [code("basis", "apex_to_its_most_apical_point_along_the_axis"),
                                        code("sign", "negative_past_the_mean_apex")],
    "pulp:volume_mm3": [code("basis", "its_pulp_labels_voxels")],
    "pulp:canal_end_to_apex_mm": [code("basis", "apex_to_the_pulps_most_apical_point_along_the_axis")],
    "pulp:detected": [code("sign", "experimental")],
    "periapical:relative_drop": [code("basis", "bone_shell_median_less_apex_zone_mean_over_bone_less_soft_tissue"),
                                 code("sign", "experimental")],
}
CT_ROOT_CANAL_FILLING = "root canal filling suspected"     # its root_filling's kind in the root (F06)
# dental-ct's own limit of its rule: very dense material in the root's core may be a post - "A post is not told apart
# from a filling" (its configs/thresholds.yaml, root_filling_rule's note; its R-END-01: and so it is written; its
# analysis/findings.py: "root-canal filling / post") - said with a filling in the root and its measures (R6-06, Д-244)
CT_ROOT_FILLING_LIMIT = [code("limit", "post_not_told_apart_from_filling")]
# its other kind: dense material in the crown - written where less than its `root_min_mm3` (`root_filling_rule`,
# pending) of the dense material it finds lies below its boundary of crown and root (its analysis/findings.py
# root_filling); its coverage map S10 calls it its restoration mark. It does not say the root holds no filling: one with
# less than that in the root is not told apart from none - said with it, on the page too (RC6-04, RC6C-01, Д-253)
CT_CROWN_DENSE = "dense material in the crown (restoration)"
CT_CROWN_DENSE_MEANING = [code("basis", "less_than_root_min_mm3_of_it_below_the_crown_root_boundary"),
                          code("limit", "a_root_filling_under_root_min_mm3_not_excluded")]
# its status.py distance takes any value below its resolution limit as not determined - an end at or past the mean
# apex (a negative one) too: said beside its reasons, on the page too (R6-08, RC6-04, Д-250; request ЗК-40 (f))
CT_CANAL_END_BELOW = code("canal_end", "below_resolution_includes_at_or_past_the_mean_apex")
CT_SIDES = ("buccal", "lingual")
CT_JAWS = ("upper", "lower")
CT_VERDICT_STATES = ("enabled", "disabled")      # its analysis/status.py: enabled only when every parameter is approved
CT_TRANSVERSE = ("intermolar_crown_width_mm", "alveolar_width_furcation_mm", "alveolar_width_apical_mm")
CT_TRANSVERSE_KEY = re.compile(r"(intermolar_crown_width|alveolar_width_[a-z]{1,20})_mm")
CT_TRANSVERSE_DIFF = re.compile(r"upper_minus_lower_[a-z]{1,20}_mm")


def _ct_marks(doc: dict, path: tuple) -> tuple[list[str], list[str]]:
    """dental-ct's own marks on the way to a value (its `analysis/status.py`): an entity's `limited[<key>]` keeps the
    value and says why, its `not_assessed[<key>]` nulls it and says why - the value's own entity's, any above it (a
    tooth's whole `bone`), or the file's by the dotted path (`not_assessed["structures.eruption"]`). The limits as
    codes `limited.<key>=<reason>`, the reasons it is not assessed as `<key>=<reason>`."""
    lim: list[str] = []
    na: list[str] = []
    node: Any = doc
    for i, key in enumerate(path):
        k = str(key)
        for table, out, prefix in (("limited", lim, "limited."), ("not_assessed", na, "")):
            reasons = list(((node.get(table) or {}).get(k) or []) if isinstance(node, dict) else [])
            if i > 0:
                reasons += list((doc.get(table) or {}).get(".".join(str(x) for x in path[:i + 1])) or [])
            out += [c for c in (code(prefix + k, r) for r in reasons) if c not in out]
        node = node.get(k) if isinstance(node, dict) else None
    return lim, na


def _ct_at(doc: dict, path: tuple) -> Any:
    node: Any = doc
    for k in path:
        node = node.get(str(k)) if isinstance(node, dict) else None
    return node


def _ct_f(doc: dict, path: tuple, entity: dict, quantity: str, unit: str | None, *, status: list[str] | None = None,
          verdicts: list | None = None) -> dict:
    """A dental-ct value at `path` of its file, with its own marks: a value it says is not assessed is none, whatever
    the file holds there; a limited one keeps its value and says its limits."""
    lim, na = _ct_marks(doc, path)
    v = _ct_at(doc, path)
    return _f(entity, quantity, None if na else v, unit, "cbct", status=(status or []) + lim, verdicts=verdicts,
              why=na, numeric=unit is not None)


def _point(x: Any) -> bool:
    """A point or a direction as dental-ct writes one: three finite numbers."""
    return isinstance(x, list) and len(x) == 3 and all(_number(c) is not None for c in x)


def _polyline(x: Any) -> bool:
    """A line as dental-seg writes one (its `$defs.polyline`): two points or more, each three finite numbers."""
    return isinstance(x, dict) and isinstance(x.get("points"), list) and len(x["points"]) >= 2 \
        and all(_point(p) for p in x["points"])


def _file_ref(x: Any) -> bool:
    """A file dental-seg refers to (its `$defs.file_ref`): a file and its sha256 - the platform takes neither."""
    return isinstance(x, dict) and isinstance(x.get("file"), str) and isinstance(x.get("sha256"), str)


def _refused(f: dict) -> dict:
    """A finding whose value the module gave and the platform did not take (Д-173): its null said as the platform's
    refusal, never as the module's silence."""
    f["_nulls"]["value"] = {"reason": "value_not_taken", "codes": f["_nulls"]["value"]["codes"] + ["value_not_taken"]}
    return f


def _ct_absent(doc: dict, path: tuple, entity: dict, quantity: str, status: list[str] | None = None,
               unit: str | None = None, why: list[str] | None = None) -> dict:
    """A part of the file dental-ct does not give (null, or not written): one finding without a value, with the
    module's reasons where it says them - never left out (H06)."""
    _, na = _ct_marks(doc, path)
    return _f(entity, quantity, None, unit, "cbct", status=status, why=na + (why or []))


def _ct_verdicts(doc: dict, path: tuple, entity: dict, prefix: str, status: list[str] | None = None,
                 above: tuple = ((), ()), units: dict | None = None) -> list[dict]:
    """dental-ct's verdicts on a part (`verdicts: {name: {status, params, reasons}}` beside the result `name`): one
    finding each. Its result is taken only while the verdict is enabled (dental-ct enables one only when every
    parameter it rests on is approved); a list of results is said as whether it holds any, with their count; a table
    of results is not taken (said so); a state the platform does not know stops the intake (brief 5.5). `above`: the
    marks of the file above `doc` where `doc` is an entry of a table (limits, reasons not assessed: R5C-04). `units`: a
    verdict whose result is a measurement (an implant site's available length): its unit in the record, its result a
    finite number or the platform's refusal (R5E-05)."""
    node = _ct_at(doc, path)
    if not isinstance(node, dict):
        return []
    out = []
    for v in _verdicts(node.get("verdicts")):
        if v["state"] not in CT_VERDICT_STATES:
            raise UnknownStatus(f"verdict {v['name']}: {v['state']}")
        # not assessed (its own mark on the result, or above it): no result, whatever is there - as for any value; its
        # limits (its own `limited[<name>]` - a risk read where no CEJ was found -, and those above it) said with it
        lim, na = _ct_marks(doc, path + (v["name"],))
        lim, na = list(above[0]) + lim, list(above[1]) + na      # marks above the node in its file (R5C-04)
        result, more = (node.get(v["name"]) if v["state"] == "enabled" and not na else None), []
        quantity = f"{prefix}:verdict:{v['name']}"
        values = listed("dental-ct", "cbct_analysis", quantity)
        unit = (units or {}).get(v["name"])
        if unit is not None:
            pass                # a measurement: a number, or no value the case document holds (`numeric` below)
        elif isinstance(result, list):
            result, more = bool(result), [code("result_items", len(node[v["name"]]))]
        elif isinstance(result, dict):
            # a table of results: no value the case document holds - the platform's refusal, said with what it is
            # (Д-173), never as the module's silence
            more = [code("result", "table")]
        elif isinstance(result, str) and not values and not CATEGORY.fullmatch(result):
            # a result its module gives in words (an eruption's status; the contract lists no values for it): it holds,
            # its words carried as screened lines
            v = dict(v, text=_lines([result]))
            result, more = True, [code("result", "text")]
        out.append(_f(entity, quantity, result, unit, "cbct", status=(status or []) + lim + more,
                      verdicts=[v], why=na + [code("verdict", v["state"])], listed_values=values,
                      numeric=unit is not None))
    return out


def _ct_endo(doc: dict, t: dict, base: tuple, tooth: dict, number: list[str]) -> list[dict]:
    """Lens 6 (E-3, E-5, E-7): dental-ct's root-canal filling finding (`root_filling`, its F06: very dense material in
    the root's core - its kind as it writes it, for a filling in the root its extent and its end against the apex, said
    with its own limit: a post is not told apart), the pulp from a label map with it (`pulp`: its volume, the end of the
    visible canal, and whether it was found - an experimental sign, F07) and a darker zone near the apex (`periapical`,
    F12: an experimental sign, its relative drop) - each with its own marks. Its experimental signs come from a result
    in research mode alone: from another its own reason for the whole file where it gives one, else its mode - and an
    entry there the platform's refusal (R6-03). A tooth it writes no entry for is said so, with what the file says of it
    (its label map without the pulp) - never «not treated», never «no lesion»; a volume of dense material in a crown
    and the grey values (they depend on the device) are never read."""
    out = []
    research = doc.get("mode") == "research"
    rf = t.get("root_filling")
    path = base + ("root_filling",)
    if not isinstance(rf, dict):
        lim, na = _ct_marks(doc, path)
        f = _f(tooth, "root_filling", None, None, "cbct", status=number + lim,
               why=na or [code("root_filling", "no_entry" if "root_filling" not in t else
                               None if rf is None else "not_an_entry")])
        out.append(_refused(f) if rf is not None and not na else f)
    else:
        lim, na = _ct_marks(doc, path + ("kind",))
        kind = rf.get("kind")
        in_root = kind == CT_ROOT_CANAL_FILLING and not na
        out.append(_f(tooth, "root_filling", None if na else kind, None, "cbct",
                      status=number + lim + (CT_ROOT_FILLING_LIMIT if in_root else
                                             CT_CROWN_DENSE_MEANING if kind == CT_CROWN_DENSE and not na else []),
                      why=na or ([] if kind is not None else [code("kind", "no_entry" if "kind" not in rf else None)]),
                      listed_values=listed("dental-ct", "cbct_analysis", "root_filling")))
        # a filling in the root: its extent along the axis and its end against the apex (none for dense material in
        # the crown, which it measures by a volume the platform does not read)
        if in_root:
            beyond = [code("beyond_mean_apex", rf["beyond_mean_apex"])] if "beyond_mean_apex" in rf else []
            for q in ("extent_mm", "closest_to_apex_mm"):
                lim_q, na_q = _ct_marks(doc, path + (q,))
                v = rf.get(q)
                # a mark above the filling (the tooth's, the file's) is on the way to its kind and to each measure:
                # said once (R6-13)
                out.append(_f(tooth, f"root_filling:{q}", None if na_q else v, "mm", "cbct",
                              status=number + lim + [c for c in lim_q if c not in lim] +
                              CT_ENDO_MEANING[f"root_filling:{q}"] + CT_ROOT_FILLING_LIMIT +
                              (beyond if q == "closest_to_apex_mm" else []),
                              why=na_q or ([] if v is not None else [code(q, "no_entry" if q not in rf else None)]),
                              numeric=True))
    pulp = t.get("pulp")
    if not isinstance(pulp, dict):
        lim, na = _ct_marks(doc, base + ("pulp",))
        # no pulp in its label map (schema v1, or none labelled): said with the schema it names
        why = na or [code("pulp", "no_entry" if "pulp" not in t else None if pulp is None else "not_an_entry"),
                     code("label_schema", doc.get("label_schema"))]
        f = _f(tooth, "pulp", None, None, "cbct", status=number + lim, why=why)
        out.append(_refused(f) if pulp is not None and not na else f)
    else:
        for q, unit in (("volume_mm3", "mm3"), ("canal_end_to_apex_mm", "mm")):
            lim, na = _ct_marks(doc, base + ("pulp", q))
            v = pulp.get(q)
            below = [CT_CANAL_END_BELOW] if q == "canal_end_to_apex_mm" and f"{q}=below_resolution" in na else []
            out.append(_f(tooth, f"pulp:{q}", None if na else v, unit, "cbct",
                          status=number + lim + CT_ENDO_MEANING[f"pulp:{q}"],
                          why=(na + below) or ([] if v is not None else [code(q, "no_entry" if q not in pulp else None)]),
                          numeric=True))
        # whether it found the pulp (F07): research mode alone - in clinical mode its own reason for the whole file
        lim, na = _ct_marks(doc, base + ("pulp", "detected"))
        na = na + [code("pulp_visibility", r) for r in ((doc.get("not_assessed") or {}).get("pulp_visibility") or [])]
        v = pulp.get("detected")
        if na:                       # the file's own reason wins, whatever the tooth holds
            taken, why, refuse = None, na, False
        elif not research:           # a result in another mode: no experimental sign of it (R6-03)
            taken, why, refuse = None, [code("mode", doc.get("mode"))], v is not None
        elif isinstance(v, bool):
            taken, why, refuse = v, [], False
        else:
            taken, refuse = None, v is not None
            why = [code("detected", "no_entry" if "detected" not in pulp else None if v is None else "not_a_truth_value")]
        f = _f(tooth, "pulp:detected", taken, None, "cbct", status=number + lim + CT_ENDO_MEANING["pulp:detected"],
               why=why)
        out.append(_refused(f) if refuse else f)
    # a darker zone near the apex (F12): research mode alone - in clinical mode its own reason for the whole file
    lim, na = _ct_marks(doc, base + ("periapical", "relative_drop"))
    na = na + [code("periapical_lucency", r) for r in
               ((doc.get("not_assessed") or {}).get("periapical_lucency") or [])]
    pa = t.get("periapical")
    status = number + lim + CT_ENDO_MEANING["periapical:relative_drop"]
    # a crown tip with no distance to a plane (its jaw has none, and none to borrow - its teeth.py): dental-ct's
    # protective filter on the plane (`below_plane_skip_mm`: a tooth deep below it is not looked at) is not applied -
    # its pipeline looks at every such tooth, a deep one too; said with what it gives, or beside its no entry, with the
    # tooth's own reasons for that distance (RC6-02, Д-249)
    unfiltered = [code("below_plane_skip_mm", "not_applied")] + _ct_marks(doc, base + ("tip_to_occlusal_plane_mm",))[1] \
        if research and _number(t.get("tip_to_occlusal_plane_mm")) is None else []
    if na:                           # the file's own reason wins, whatever the tooth holds (R6-09)
        out.append(_f(tooth, "periapical:relative_drop", None, "ratio", "cbct", status=status, why=na, numeric=True))
    elif not research:               # a result in another mode: no experimental sign of it (R6-03)
        f = _f(tooth, "periapical:relative_drop", None, "ratio", "cbct", status=status,
               why=[code("mode", doc.get("mode"))], numeric=True)
        out.append(_refused(f) if pa is not None else f)
    elif pa is not None and not isinstance(pa, dict):
        out.append(_refused(_f(tooth, "periapical:relative_drop", None, "ratio", "cbct", status=status,
                               why=[code("periapical", "not_an_entry")], numeric=True)))
    else:
        v = (pa or {}).get("relative_drop")
        out.append(_f(tooth, "periapical:relative_drop", v, "ratio", "cbct",
                      status=status + (unfiltered if v is not None else []),
                      why=[] if v is not None else
                      ([code("periapical", "no_entry")] if pa is None else
                       [code("relative_drop", "no_entry" if "relative_drop" not in pa else None)]) + unfiltered,
                      numeric=True))
    return out


def _ct(doc: dict) -> list[dict]:
    out = []
    # the levels below the crest the file gives the bone's thickness at, for any of its teeth: one it gives for the
    # others and not for a tooth is said for that tooth (dental-ct leaves a level too close to the apex out without a
    # reason: request ЗК-29) - never a silence (R5C-08)
    bone_levels = sorted({lvl for k in _fdi_keys(doc["teeth"]) if isinstance(doc["teeth"][k], dict)
                          and isinstance(doc["teeth"][k].get("bone"), dict)
                          for lvl in (doc["teeth"][k]["bone"].get("thickness_below_crest") or {})}, key=_level_order)
    for key in _fdi_keys(doc["teeth"]):
        t = doc["teeth"][key]
        if not isinstance(t, dict):
            continue
        tooth = _tooth(key, "dental-ct")
        base = ("teeth", key)
        # the tooth's number as the module holds it: limited or not assessed (its rule 3.6) - said with every value;
        # and its flag of a plane borrowed from the opposing jaw (`frame_borrowed`): a lens holds what rests on it
        # where the CBCT is not declared in habitual occlusion (RC5F-03)
        number = [code("limited.numbering", r) for r in (t.get("limited") or {}).get("numbering") or []] + \
            [code("not_assessed.numbering", r) for r in (t.get("not_assessed") or {}).get("numbering") or []] + \
            ([code("frame_borrowed", _jaw_of(int(key)))] if t.get("frame_borrowed") is True else [])
        for q in CT_TOOTH_ANGLES:
            out.append(_ct_f(doc, base + (q,), tooth, f"tooth:{q}", "deg", status=number))
        # its axis and its crown tip in the CBCT's frame (lens 3, B-1): given or not - a point or a direction is a
        # planner's input, never a value of a lens
        for name in CT_CBCT_POINTS:
            lim, na = _ct_marks(doc, base + (name,))
            raw = t.get(name)
            given = _point(raw) and not na
            if name == "apex":
                # the mean of its apices (its teeth.py raw_geometry): their count said with it, never their points
                # (lens 6, E-6: a root's length is the tooth's, from that mean - R6-05)
                apices = t.get("apices")
                lim = lim + ([code("apices", len(apices))] if isinstance(apices, list) and all(_point(x) for x in apices)
                             else [code("apices", "not_points")] if apices is not None else [])
            f = _f(tooth, f"tooth:{name}", True if given else None, None, "cbct", status=number + lim,
                   why=[] if given else (na or [code(name, None if raw is None else "not_a_point")]))
            # a value that is no point (three numbers): the platform's refusal, never the module's null (RC5D-01)
            out.append(_refused(f) if not given and not na and raw is not None else f)
        # its crown, root and bone along its axis and its crown tip against its jaw's occlusal plane (lens 5, P-2 and
        # P-4): each as dental-ct writes it with its own marks (no CEJ found, a crown covering it, a plane borrowed
        # from the opposing jaw) - a value it leaves out (no bone crest found) said so, never a silence
        bone_na = _ct_marks(doc, base + ("bone",))[1]
        for q, unit in CT_TOOTH_PROSTHETIC:
            lim, na = _ct_marks(doc, base + (q,))
            v = t.get(q)
            # a bone value it does not write (no crest found, or no plane) says its reason for the tooth's bone
            # (`not_assessed.bone`: `dependency:crest`, `dependency:occlusal_plane`) beside its absence (R5F-04)
            absent = [code(q, "no_entry")] + (bone_na if q in CT_TOOTH_BONE else []) if q not in t else [code(q, None)]
            out.append(_f(tooth, f"tooth:{q}", None if na else v, unit, "cbct",
                          status=number + lim + CT_TOOTH_MEANING.get(q, []),
                          why=na or ([] if v is not None else absent), numeric=True))
        # the module's own verdicts on the tooth (short root, bone loss) and on its bone (thin bone), as they stand
        out += _ct_verdicts(doc, base, tooth, "tooth", number)
        # its root-canal filling, its pulp and a sign near its apex (lens 6, E-3, E-5, E-7)
        out += _ct_endo(doc, t, base, tooth, number)
        bone = t.get("bone")
        if not isinstance(bone, dict):
            out.append(_ct_absent(doc, base + ("bone",), tooth, "bone", status=number))
            continue
        out += _ct_verdicts(doc, base + ("bone",), tooth, "bone", number)
        for level, sides in sorted((bone.get("thickness_below_crest") or {}).items(), key=lambda kv: float(kv[0])):
            for side in CT_SIDES:
                v = (sides or {}).get(side) or {}
                out.append(_ct_f(doc, base + ("bone", "thickness_below_crest", level, side, "thickness_mm"), tooth,
                                 f"bone_thickness_below_crest:{level}:{side}", "mm",
                                 status=number + [code("bone_present", v.get("bone_present"))]))
        for level in [x for x in bone_levels if x not in (bone.get("thickness_below_crest") or {})]:
            for side in CT_SIDES:
                _, na = _ct_marks(doc, base + ("bone", "thickness_below_crest", level, side, "thickness_mm"))
                out.append(_f(tooth, f"bone_thickness_below_crest:{level}:{side}", None, "mm", "cbct", status=number,
                              why=na + [code(f"thickness_below_crest.{level}", "no_entry")]))
        for side in CT_SIDES:
            v = ((bone.get("thickness_apical") or {}).get(side)) or {}
            out.append(_ct_f(doc, base + ("bone", "thickness_apical", side, "thickness_mm"), tooth,
                             f"bone_thickness_apical:{side}", "mm",
                             status=number + [code("bone_present", v.get("bone_present"))]))
            for q in ("margin_below_cej_mm", "below_interproximal_crest_mm"):
                out.append(_ct_f(doc, base + ("bone", "dehiscence_fenestration", side, q), tooth,
                                 f"dehiscence_fenestration:{side}:{q}", "mm", status=number))
            # the module's own verdicts on that side, each a finding of its own
            out += _ct_verdicts(doc, base + ("bone", "dehiscence_fenestration", side), tooth,
                                f"dehiscence_fenestration:{side}", number)
        # its envelope in the CBCT's frame per side and level (lens 3, B-4): a level that holds a number is given -
        # dental-ct writes one only with its margin approved and the tooth reviewed (its bone.envelope) -, a null one
        # says its own reasons; the margin it took said with each (none while not approved)
        env = bone.get("envelope") if isinstance(bone.get("envelope"), dict) else {}
        for side in CT_SIDES:
            for level in CT_ENVELOPE_LEVELS:
                lim, na = _ct_marks(doc, base + ("bone", "envelope", side, level))
                # a level's own marks named by its side and level (dental-ct keys them by the level alone)
                lim, na = ([f"envelope.{side}.{c}" if c.startswith(f"{level}=") else
                            f"limited.envelope.{side}.{c[8:]}" if c.startswith(f"limited.{level}=") else c for c in x]
                           for x in (lim, na))
                v = (env.get(side) or {}).get(level) if isinstance(env.get(side), dict) else None
                # a number it gives under no mark is taken; anything else that is no number, the platform's refusal
                # (Д-206; RC5D-01); a null its reasons, or `=null`
                out.append(_f(tooth, f"bone_envelope:{side}:{level}", None if na else v, "mm", "cbct",
                              status=number + lim + [code("margin_mm", env.get("margin_mm"))],
                              why=na or ([] if v is not None else [code(f"envelope.{side}.{level}", None)]),
                              numeric=True))
    # its inventory: the teeth it says are missing, the third molars it says are absent, and how many teeth it left
    # without a number (its own words; a tooth it does not hold is no absence where it says it does not assess the
    # jaw - `missing_not_assessed`)
    inv = doc.get("inventory") if isinstance(doc.get("inventory"), dict) else {}
    for key, name in (("missing", "missing"), ("third_molars_absent", "third_molar_absent")):
        for t in sorted(x for x in inv.get(key) or [] if isinstance(x, int) and not isinstance(x, bool)):
            out.append(_f(_tooth(t, "dental-ct"), f"inventory:{name}", True, None, "cbct"))
    for name in inv.get("unnumbered_teeth_left") or []:     # a jaw's teeth it left as one label, without numbers
        jaw = next((j for j in CT_JAWS if isinstance(name, str) and name.startswith(j)), None)
        out.append(_f({"kind": "jaw", "jaw": jaw} if jaw else {"kind": "structure", "name": "inventory"},
                      "inventory:unnumbered_teeth_left", True, None, "cbct", status=[code("label", name)]))
    st = doc.get("structures") or {}
    out += _ct_eruption(doc, st)
    out += _ct_transverse(doc, st)
    out += _ct_interdental(doc)
    # lens 3 (B-2, B-3): the roots' parallelism and proximity per pair of neighbours, and the mini-screw sites
    out += _ct_pairs(doc, CT_PAIR_TABLES["parallelism"], "parallelism", (("md_angle_difference_deg", "deg"),),
                     meaning={"md_angle_difference_deg": [code("sign", "positive_when_the_roots_diverge_apically")]})
    out += _ct_pairs(doc, CT_PAIR_TABLES["root_proximity"], "root_proximity",
                     (("min_root_distance_mm", "mm"), ("at_height_above_apex_mm", "mm")),
                     below_crest=("min_root_distance_mm", "at_height_above_apex_mm"),
                     meaning={"at_height_above_apex_mm": [code("height_from", "the_apices_mean_along_the_pairs_axis")]})
    out += _ct_pairs(doc, CT_PAIR_TABLES["tad_sites"], "tad_sites", (("inter_radicular_mm", "mm"),),
                     levels=("inter_radicular_mm",))
    # lens 4 (I-1, I-2, I-6): the sites of missing teeth, and each root's relation to the sinus or the canal
    out += _ct_implant_sites(doc)
    out += _ct_sinus_canal(doc)
    # lens 5 (P-1, P-4): its restorations
    out += _ct_restorations(doc)
    air = st.get("airway")
    airway = {"kind": "structure", "name": "airway"}
    if isinstance(air, dict):
        for q, unit in (("volume_cm3", "cm3"), ("min_area_mm2", "mm2"), ("length_mm", "mm"),
                        ("min_area_level_vs_occlusal_plane_mm", "mm")):
            fov = [code("complete_in_fov", air.get("complete_in_fov"))]
            if q == "min_area_level_vs_occlusal_plane_mm" and q not in air and _ct_no_plane_at_all(doc):
                # no plane in either jaw: dental-ct measures no level - said why (RC7C-02)
                out.append(_f(airway, f"airway:{q}", None, unit, "cbct", status=fov, why=[CT_AIRWAY_NO_PLANE],
                              numeric=True))
                continue
            plane = [_ct_airway_plane(doc)] if q == "min_area_level_vs_occlusal_plane_mm" and q in air else []
            out.append(_ct_f(doc, ("structures", "airway", q), airway, f"airway:{q}", unit, status=fov + plane))
        out += _ct_verdicts(doc, ("structures", "airway"), airway, "airway")
    else:
        out.append(_ct_absent(doc, ("structures", "airway"), airway, "airway"))
    return out


def _fdi(x: Any) -> int | None:
    """A tooth number as a module writes it in a table's entry (an integer of the case's range), or none."""
    return x if isinstance(x, int) and not isinstance(x, bool) and 11 <= x <= 88 else None


# the distances of an implant site from its crest, by its jaw (dental-ct's structures.py implant_sites)
CT_SITE_TO = {"lower": "crest_to_canal_mm", "upper": "crest_to_sinus_floor_mm"}
# how dental-ct gives a site's space (its structures.py implant_sites): the gap between the nearest present teeth of the
# quadrant, estimated from their crown centres along the arch and their typical half-widths, apportioned among the
# missing teeth in it by their typical crown widths (`typical_md_width_mm`) - a share, not a measured space (R5E-04)
CT_SITE_MEANING = {"mesiodistal_space_mm": [code("basis", "share_of_the_gap_by_typical_crown_widths")]}


def _ct_quadrant(fdi: int) -> int:
    """The quadrant of an FDI number (1-4; a primary tooth's that of its permanent successor)."""
    return (fdi // 10 - 1) % 4 + 1


def _ct_implant_sites(doc: dict) -> list[dict]:
    """Lens 4, I-1 and I-6: dental-ct's sites of missing teeth (`structures.implant_sites`), each a finding of the
    missing tooth's number in its numbering, resting on the numbering of its quadrant (`rests_on_quadrant=<q>`: its
    neighbours, its place along the arch and its jaw are that quadrant's teeth's - a lens holds it back where dental-ct
    withholds or limits a number there: R5E-01): its state as dental-ct writes it (`status`: a site, an implant present,
    no bone found under it); its share of the gap between the nearest present teeth of its quadrant
    (`mesiodistal_space_mm`, said with how dental-ct apportions it - by its typical crown widths: R5E-04 -, none at the
    end of a row); for a site its bone's height, the ridge's width at each of its levels below the crest and the
    distance from the crest to the canal (lower) or the sinus floor (upper) - each with dental-ct's own marks, the
    site's `suspicion` with a distance below the resolution and with its verdict -; and its verdict
    `available_length_mm` as it stands, a length in millimetres (R5E-05), with what limits it and the margin it took.
    Its points (`site_point`, `crest_point`) are never read. A table not given, an entry that names no tooth, a distance
    a site does not write and a tooth dental-ct's own inventory says is missing - or a third molar it says is absent -
    with no site in its table are said (its own two tables compared, nothing computed: request ЗК-33; R5E-03)."""
    path = ("structures", "implant_sites")
    table = _ct_at(doc, path)
    if not isinstance(table, list):
        return [_ct_absent(doc, path, {"kind": "structure", "name": "implant_sites"}, "implant_site")]
    above_lim, above_na = _ct_marks(doc, path)
    out, listed_sites = [], set()
    for e in table:
        fdi = _fdi(e.get("fdi")) if isinstance(e, dict) else None
        if fdi is None:
            out.append(_f({"kind": "structure", "name": "implant_sites"}, "implant_site", None, None, "cbct",
                          status=list(above_lim), why=above_na + [code("implant_sites.fdi", "not_a_tooth_number")]))
            continue
        listed_sites.add(fdi)
        tooth = _tooth(fdi, "dental-ct")
        rests = [code("rests_on_quadrant", _ct_quadrant(fdi))]
        suspicion = [code("suspicion", e["suspicion"])] if e.get("suspicion") is not None else []
        state = e.get("status")
        lim, na = _ct_marks(e, ("status",))
        out.append(_f(tooth, "implant_site:state", None if above_na or na else state, None, "cbct",
                      status=above_lim + lim + rests,
                      why=above_na + na or ([] if state is not None else [code("status", None)]),
                      listed_values=listed("dental-ct", "cbct_analysis", "implant_site:state")))
        values = ["mesiodistal_space_mm"]
        if state == "site":
            values += ["bone_height_mm", CT_SITE_TO[_jaw_of(fdi)]]
        for q in values:
            lim, na = _ct_marks(e, (q,))
            lim, na = above_lim + lim, above_na + na
            v = e.get(q)
            out.append(_f(tooth, f"implant_site:{q}", None if na else v, "mm", "cbct",
                          status=(suspicion if _below_resolution(na) else []) + lim + CT_SITE_MEANING.get(q, [])
                          + rests,
                          why=na or ([] if v is not None else [code(q, "no_entry" if q not in e else None)]),
                          numeric=True))
        if state == "site":
            widths = e.get("ridge_width_mm")
            if not isinstance(widths, dict):
                f = _f(tooth, "implant_site:ridge_width_mm", None, None, "cbct", status=above_lim + rests,
                       why=above_na + [code("ridge_width_mm", None if widths is None else "not_a_table")])
                out.append(_refused(f) if widths is not None and not above_na else f)
            else:
                for level in sorted(widths, key=_level_order):
                    lim, na = _ct_marks(e, ("ridge_width_mm", level))
                    lim, na = above_lim + lim, above_na + na
                    v = widths.get(level)
                    out.append(_f(tooth, f"implant_site:ridge_width_mm:{code('l', level)[2:]}", None if na else v,
                                  "mm", "cbct", status=lim + rests,
                                  why=na or ([] if v is not None else [code(f"ridge_width_mm.{level}", None)]),
                                  numeric=True))
        # its verdict, as it stands - a length in millimetres while enabled (a number or the platform's refusal), with
        # what limits it and the margin it took
        for f in _ct_verdicts(e, (), tooth, "implant_site", suspicion, above=(above_lim, above_na),
                              units={"available_length_mm": "mm"}):
            if f["quantity"] == "implant_site:verdict:available_length_mm":
                f["source_status"] += [code("limited_by", e.get("limited_by")),
                                       code("safety_margin_mm", e.get("safety_margin_mm"))]
            f["source_status"] += rests
            out.append(f)
    # a tooth its inventory says is missing - or a third molar it says is absent - with no site in the table (a gap
    # below its `implant_min_space_mm`, no neighbour in the quadrant, no frame of the jaw, a position beyond its
    # `implant_site_to_position`: it writes no reason)
    inv = doc.get("inventory") if isinstance(doc.get("inventory"), dict) else {}
    absent = {x for key in ("missing", "third_molars_absent") for x in (inv.get(key) or []) if _fdi(x) is not None}
    for fdi in sorted(absent - listed_sites):
        out.append(_f(_tooth(fdi, "dental-ct"), "implant_site", None, None, "cbct",
                      status=above_lim + [code("rests_on_quadrant", _ct_quadrant(fdi))],
                      why=above_na + [code(f"implant_sites.{fdi}", "no_entry")]))
    return out


# a root's relation by the structure dental-ct names in its entry (its structures.py sinus_and_canal: the sinus for an
# upper tooth, the canal for a lower one)
CT_ROOT_TO = {"sinus": "root_to_sinus", "canal": "root_to_canal"}


def _ct_sinus_canal(doc: dict) -> list[dict]:
    """Lens 4, I-2 and I-6: dental-ct's relation of each root to the sinus (upper teeth) or the canal (lower teeth) of
    its side (`structures.sinus_canal`, from the positions its `tooth_scope` names): the smallest distance from the root
    and from its apex to the structure, each with its own marks (not found in the segmentation, no crest, a numbering
    check, the canal without its side…) and the tooth's `suspicion` with a distance below the resolution, and its
    verdict `relation` as it stands - a root it relates to nothing (its record of every value not assessed, the
    relation too, and no verdict) read with that reason. A root's distance and its relation from the whole tooth, where
    dental-ct has no crest for it, are said so (RC7-02). A root's closest point is never read. A table not given, an
    entry of no structure it names and a tooth of the analysis outside its scope (no entry, no reason: R5E-03) are
    said."""
    path = ("structures", "sinus_canal")
    table = _ct_at(doc, path)
    if not isinstance(table, dict):
        return [_ct_absent(doc, path, {"kind": "structure", "name": "sinus_canal"}, "sinus_canal")]
    above_lim, above_na = _ct_marks(doc, path)
    out = []
    for key in _fdi_keys(table):
        e = table[key]
        tooth = _tooth(key, "dental-ct")
        prefix = CT_ROOT_TO.get(e.get("structure")) if isinstance(e, dict) else None
        if prefix is None:
            f = _f(tooth, "sinus_canal", None, None, "cbct", status=list(above_lim),
                   why=above_na + [code("structure", e.get("structure") if isinstance(e, dict) else None)])
            out.append(_refused(f) if not above_na else f)
            continue
        suspicion = [code("suspicion", e["suspicion"])] if e.get("suspicion") is not None else []
        # the root's part below the crest, or the whole tooth where dental-ct has no crest for it (RC7-02)
        whole = [CT_WHOLE_TOOTH] if _ct_no_crest(doc, key) else []
        for q in ("min_root_distance_mm", "apex_distance_mm"):
            lim, na = _ct_marks(e, (q,))
            lim, na = above_lim + lim, above_na + na
            v = e.get(q)
            said = whole if q == "min_root_distance_mm" else []
            out.append(_f(tooth, f"{prefix}:{q}", None if na else v, "mm", "cbct",
                          status=(suspicion if _below_resolution(na) else []) + lim + [code("side", e.get("side"))
                                                                                       ] * ("side" in e) + said,
                          why=(na or ([] if v is not None else [code(q, None)])) + (said if na or v is None else []),
                          numeric=True))
        found = _ct_verdicts(e, (), tooth, prefix, suspicion, above=(above_lim, above_na))
        for f in found:
            f["source_status"] += whole
        # a root dental-ct relates to nothing (the structure not in the segmentation, the tooth no root points): its
        # record has every value not assessed with the reason - the relation too - and no verdict; said with that
        # reason, never a silence
        if not any(f["quantity"] == f"{prefix}:verdict:relation" for f in found):
            lim, na = _ct_marks(e, ("relation",))
            found.append(_f(tooth, f"{prefix}:verdict:relation", None, None, "cbct",
                            status=above_lim + lim + [code("side", e.get("side"))] * ("side" in e),
                            why=above_na + na or [code("relation", "no_entry" if "relation" not in e else None)]))
        out += found
    # a tooth of the analysis its table does not list - outside its `tooth_scope` (upper teeth from its
    # `sinus_from_position`, lower from its `canal_from_position`): it writes no entry and no reason - said by the
    # structure of its jaw, never a silence (R5E-03)
    for key in _fdi_keys(doc.get("teeth")):
        if key not in table:
            out.append(_f(_tooth(key, "dental-ct"), "root_to_sinus" if _jaw_of(int(key)) == "upper" else "root_to_canal",
                          None, None, "cbct", status=list(above_lim), why=above_na + [code(f"sinus_canal.{key}", "no_entry")]))
    return out


# lens 7 (S-2, S-3; lens 1's O-11): dental-ct's eruption table (its structures.py eruption_status) lists a tooth whose
# crown tip lies deeper under its jaw's occlusal plane than the smaller of `below_plane_skip_mm` and `impacted_depth_mm`
# - its depth, `tip_below_plane_mm`, and its status -, and a third molar with a distance to its plane: a lower one always
# (its relation to the canal, the same function's as `sinus_canal`'s - read there), an upper one where it lies that deep
# or has its second molar and its jaw's own plane. A third molar it lists without a depth lies no deeper (Д-258, R7-05,
# R7-06: said of a third molar alone - another tooth it lists only that deep)
CT_TIP_NOT_DEEP = code("tip_below_plane_mm", "given_only_deeper_than_below_plane_skip_mm_or_impacted_depth_mm")
# a third molar's angle against its second molar as dental-ct measures it (its eruption_status: each axis projected on
# the plane of the jaw's occlusal direction - root to crown - and the mesial direction - from the third molar's crown
# centre to its second molar's, in the occlusal plane -, its angle from the occlusal direction towards mesial; the
# third molar's less the second's): a buccolingual tilt does not enter it (R7-09); positive mesially, as its own Winter
# classes read it - mesioangular above `vertical_max`, distoangular below its negative (Д-258)
CT_WINTER_MEANING = [
    code("basis", "its_axis_projected_on_the_occlusal_mesial_plane_from_occlusal_towards_mesial_less_its_second_molars"),
    code("sign", "positive_mesially_as_its_winter_classes_read_it")]
# what dental-ct gives of a third molar against its second molar (its eruption_status, with the second molar and the
# jaw's own plane - `frames`, never frame_for's borrowed one): the angle, the Winter class, the Pell and Gregory depth
CT_THIRD_MOLAR = (("winter_angle_deg", "eruption:winter_angle_deg", "deg"), ("winter", "eruption:verdict:winter", None),
                  ("pell_gregory_depth", "eruption:verdict:pell_gregory_depth", None))
# why a third molar of a jaw whose plane dental-ct borrows from the opposing jaw has none of them: it measures them in
# its jaw's own plane alone (its pipeline passes eruption_status the jaws' own planes, `build_frames`; the tooth's
# `frame_borrowed`) - they never come with a borrowed plane, whatever the mandible's position (R7-02)
CT_OWN_PLANE_ALONE = code("measured_in", "its_jaws_own_plane_alone")


# a root's distance dental-ct measures «below the crest» (its structures.py _root_points: a root to the sinus or the
# canal; teeth.py root_mask: the roots of a pair) is from the whole tooth - crown included - where it has no crest for
# it (`_crest_t` none: no crest found, or no plane to find one from - its teeth table's `crest` null), and no mark of
# its own says so (request ЗК-41): the platform says it beside the value (RC7-02)
CT_WHOLE_TOOTH = code("measured_from", "the_whole_tooth_no_crest")


# the plane dental-ct measures the airway's narrowest level against (its structures.py airway: the upper jaw's own
# plane, else the lower jaw's own - `frames`, never a borrowed one), named from its file's frames: against the lower
# jaw's, a level of the airway - no part of the mandible - rests on where the mandible was in that CBCT (H15), so a lens
# holds it outside habitual occlusion; one whose plane the file does not name too. Its output names no plane (request
# ЗК-41 (c); RC7C-02)
CT_AIRWAY_PLANE = {"upper": code("plane", "the_upper_jaws_own"), "lower": code("plane", "the_lower_jaws_own")}
CT_AIRWAY_PLANE_UNNAMED = code("plane", "not_named")
# no plane in either jaw (its file's `frames.upper` and `frames.lower` null): it measures no level
CT_AIRWAY_NO_PLANE = code("plane", "none_in_either_jaw")


def _ct_no_plane_at_all(doc: dict) -> bool:
    """Whether dental-ct's file says neither jaw has a plane of its own (both `frames.<jaw>` written null)."""
    frames = doc.get("frames")
    return isinstance(frames, dict) and all(j in frames and frames[j] is None for j in ("upper", "lower"))


def _ct_airway_plane(doc: dict) -> str:
    """The plane dental-ct measured its airway's level against, from its file's frames (RC7C-02)."""
    frames = doc.get("frames") if isinstance(doc.get("frames"), dict) else {}
    for jaw in ("upper", "lower"):
        if isinstance(frames.get(jaw), dict):
            return CT_AIRWAY_PLANE[jaw]
    return CT_AIRWAY_PLANE_UNNAMED


def _ct_no_crest(doc: dict, fdi: Any) -> bool:
    """Whether dental-ct gives a tooth no crest (its teeth table's `crest` written null): its distances from the root
    below the crest are then from the whole tooth (RC7-02)."""
    t = (doc.get("teeth") or {}).get(str(fdi))
    return isinstance(t, dict) and "crest" in t and t["crest"] is None


def _ct_jaw_borrows(doc: dict, jaw: str) -> bool:
    """Whether dental-ct borrows a jaw's plane from the opposing jaw: its flag on a tooth of it (`frame_borrowed`,
    teeth.py: written where the jaw has too few teeth for a plane of its own)."""
    return any(isinstance(t, dict) and t.get("frame_borrowed") is True and _jaw_of(int(k)) == jaw
               for k, t in (doc.get("teeth") or {}).items() if isinstance(k, str) and k.isdigit())


def _ct_third_molar_why(doc: dict, key: str) -> list[str]:
    """Why dental-ct gives a third molar no angle, class or depth, where its file says it: its jaw borrows its plane (the
    tooth's `frame_borrowed`, its own flag) - measured in its jaw's own plane alone (R7-02); else nothing it says."""
    t = (doc.get("teeth") or {}).get(key)
    if isinstance(t, dict) and t.get("frame_borrowed") is True:
        return [code("frame_borrowed", _jaw_of(int(key))), CT_OWN_PLANE_ALONE]
    return []


def _ct_jaw_own_plane_why(doc: dict, jaw: str) -> list[str]:
    """Why dental-ct gives a jaw's table it measures in the jaw's own plane alone none (its transverse table: `frames`,
    never frame_for's borrowed one): the jaw borrows its plane (RC7-03, as R7-02) - or has none at all, neither its own
    nor one to borrow (its `frames.<jaw>` null and no tooth of it borrowing): then the reasons its teeth carry for a
    missing distance to a plane (RC7C-04). Said, and it stands; nothing where the jaw has its own plane."""
    if _ct_jaw_borrows(doc, jaw):
        return [code("frame_borrowed", jaw), CT_OWN_PLANE_ALONE]
    frames = doc.get("frames")
    if not isinstance(frames, dict) or jaw not in frames or frames[jaw] is not None:
        return []
    why = []
    for k in _fdi_keys(doc.get("teeth")):
        if _jaw_of(int(k)) == jaw:
            why += [c for c in _ct_marks(doc, ("teeth", k, "tip_to_occlusal_plane_mm"))[1] if c not in why]
    return why + [CT_OWN_PLANE_ALONE] if why else []


def _ct_eruption(doc: dict, st: dict) -> list[dict]:
    """Lens 1's O-11, lens 7's S-2 and S-3: dental-ct's eruption table - per tooth it lists, the depth of its crown tip
    below its jaw's plane and its verdicts (unerupted, Winter's class, Pell and Gregory's depth), each a finding of its
    own: a result only while enabled, a state the platform does not know refusing the file; for a third molar its
    angle against its second molar with its definition (Д-258). A third molar's values are measured against its second
    molar (its axis, its crown tip and CEJ) - named with it, so that no lens shows them where dental-ct withholds or
    limits that tooth's number (RC5C-07); one it lists without them, or does not list at all, said - never a silence
    (RC5D-08, Д-258), with why where its file says it (a borrowed plane: R7-02) -, and a third molar it lists without a
    depth said as lying no deeper than its listing depth. A table not given is said with the file's own reasons; an
    entry that is no entry is the platform's refusal."""
    path0 = ("structures", "eruption")
    table = st.get("eruption")
    if not isinstance(table, dict):
        return [_ct_absent(doc, path0, {"kind": "structure", "name": "eruption"}, "eruption")]
    out = []
    for key in _fdi_keys(table):
        tooth, e, path = _tooth(key, "dental-ct"), table[key], path0 + (key,)
        if not isinstance(e, dict):
            out.append(_refused(_f(tooth, "eruption", None, None, "cbct", why=[code(f"eruption.{key}", "not_an_entry")])))
            continue
        third = int(key) % 10 == 8
        lim, na = _ct_marks(doc, path + ("tip_below_plane_mm",))
        if third and "tip_below_plane_mm" not in e and not lim and not na:
            out.append(_f(tooth, "eruption:tip_below_plane_mm", None, "mm", "cbct", why=[CT_TIP_NOT_DEEP], numeric=True))
        else:
            out.append(_ct_f(doc, path + ("tip_below_plane_mm",), tooth, "eruption:tip_below_plane_mm", "mm"))
        found = _ct_verdicts(doc, path, tooth, "eruption")
        if third:
            against = code("measured_against", int(key) - 1)
            for f in found:
                if f["quantity"] in ("eruption:verdict:winter", "eruption:verdict:pell_gregory_depth"):
                    f["source_status"].append(against)
            lim, na = _ct_marks(doc, path + ("winter_angle_deg",))
            if "winter_angle_deg" in e or lim or na:
                angle = _ct_f(doc, path + ("winter_angle_deg",), tooth, "eruption:winter_angle_deg", "deg")
                if angle["value"] is not None:
                    angle["source_status"] = CT_WINTER_MEANING + angle["source_status"]
                angle["source_status"].append(against)
                found.insert(0, angle)
            # one dental-ct writes none of them for - without its second molar or its jaw's own plane, and no reason
            # in its code (request ЗК-31) but its flag of a borrowed plane: said, never a silence (RC5D-08, R7-02)
            made = {f["quantity"] for f in found}
            for name, quantity, unit in CT_THIRD_MOLAR:
                if quantity not in made:
                    found.append(_f(tooth, quantity, None, unit, "cbct", numeric=unit is not None,
                                    why=[code(f"eruption.{name}", "no_entry")] + _ct_third_molar_why(doc, key)))
        out += found
    # a third molar of the analysis's teeth the table does not list - no distance to its plane, or an upper one neither
    # deep nor with its second molar and its jaw's own plane: no entry and no reason in its code but the tooth's own for
    # a missing distance to its plane and its flag of a borrowed plane, said with them - never a silence (Д-258, R7-02)
    for key in _fdi_keys(doc.get("teeth")):
        if int(key) % 10 == 8 and key not in table:
            _, na = _ct_marks(doc, ("teeth", key, "tip_to_occlusal_plane_mm"))
            for name, quantity, unit in CT_THIRD_MOLAR:
                out.append(_f(_tooth(key, "dental-ct"), quantity, None, unit, "cbct", numeric=unit is not None,
                              why=[code(f"eruption.{key}", "no_entry")] + na + _ct_third_molar_why(doc, key)))
    return out

# what dental-ct's restorations table holds (its findings.py restorations) and the name of one restoration of each
CT_RESTORATIONS = (("crowns", "crown"), ("bridges", "bridge"), ("implants", "implant"))
# an implant's measurements as dental-ct makes them from its segmentation (its findings.py restorations)
CT_IMPLANT_VALUES = (("length_mm", [code("basis", "extent_along_its_principal_axis")]),
                     ("diameter_mm", [code("basis", "cylinder_of_its_volume_and_length")]))


def _teeth_of(item: dict) -> list[str] | None:
    """The teeth a restoration of dental-ct's names, as codes in its order: the tooth with the most voxels in the ring
    around it (`on_tooth=<n>`), the abutments it names a bridge's (`abutment=<n>`) and every numbered tooth in that ring
    (`touches_tooth=<n>`) - a lens holds the restoration back with any of them withheld or limited. None where any is no
    tooth number, a list of them no list (or the ring's not given): what the platform cannot read of the numbers a
    finding rests on fails closed - the restoration is refused, never shown with fewer numbers (R5F-10)."""
    lists = {}
    for key in ("abutments", "touches_teeth"):
        x = item.get(key, [] if key == "abutments" else None)
        if not isinstance(x, list) or any(_fdi(v) is None for v in x):
            return None
        lists[key] = x
    on = item.get("on_tooth")
    if "on_tooth" in item and _fdi(on) is None:
        return None
    return ([code("on_tooth", on)] if "on_tooth" in item else []) + \
        [code("abutment", x) for x in lists["abutments"]] + [code("touches_tooth", x) for x in lists["touches_teeth"]]


def _ct_restorations(doc: dict) -> list[dict]:
    """Lens 5, P-1 and P-4: dental-ct's restorations (`restorations`), each found in its segmentation - a crown a
    finding of the tooth it sits on (`on_tooth`: the tooth with the most voxels in the ring around it), one with no
    numbered tooth in that ring by its place in the table (`crown=<k>`); a bridge and an implant by their place
    (`bridge=<k>`, `implant=<k>`), each with the tooth it touches most (`on_tooth=<n>`: for an implant no site - dental-ct
    names an implant's site nowhere, request ЗК-38), a bridge with the teeth it names its abutments, an implant with its
    length and diameter as it measures them (with what they are) - each with every numbered tooth in its ring
    (`touches_tooth=<n>`), an implant's measurements too: a lens holds a restoration back, its measurements with it,
    with any number dental-ct withholds or limits (R5F-13). Its volume and centroid are never read. A table not given
    or not assessed (one finding with its reasons), a part of it that is no list, an entry that is no restoration and
    one whose teeth are no tooth numbers (`_teeth_of`) are said - the last two refused."""
    path = ("restorations",)
    table = doc.get("restorations")
    structure = {"kind": "structure", "name": "restorations"}
    lim, na = _ct_marks(doc, path)
    # a table it does not give, or gives empty and not assessed (a blocked result): one finding with its reasons
    if not isinstance(table, dict) or na:
        return [_ct_absent(doc, path, structure, "restoration")]
    out = []
    for key, name in CT_RESTORATIONS:
        items = table.get(key)
        if not isinstance(items, list):
            f = _f(structure, f"restoration:{name}", None, None, "cbct", status=list(lim),
                   why=na + [code(f"restorations.{key}", None if items is None else "not_a_list")])
            out.append(_refused(f) if items is not None and not na else f)
            continue
        for k, item in enumerate(items, 1):
            index = [code(name, k)]
            teeth = _teeth_of(item) if isinstance(item, dict) else None
            if teeth is None:
                why = "not_an_entry" if not isinstance(item, dict) else "teeth_not_tooth_numbers"
                out.append(_refused(_f(structure, f"restoration:{name}", None, None, "cbct", status=lim + index,
                                       why=na + [code(f"restorations.{key}", why)])))
                continue
            on = _fdi(item.get("on_tooth"))
            if name == "crown" and on is not None:
                # a crown is a finding of the tooth it sits on, with the teeth in its ring
                entity, codes = _tooth(on, "dental-ct"), [c for c in teeth if not c.startswith("on_tooth=")]
            else:
                entity, codes = structure, index + teeth
            out.append(_f(entity, f"restoration:{name}", None if na else True, None, "cbct", status=lim + codes,
                          why=na))
            if name == "implant":
                for q, meaning in CT_IMPLANT_VALUES:
                    v = item.get(q)
                    out.append(_f(structure, f"restoration:implant:{q}", None if na else v, "mm", "cbct",
                                  status=lim + index + teeth + meaning,
                                  why=na or ([] if v is not None else [code(q, "no_entry" if q not in item else None)]),
                                  numeric=True))
    return out


def _pair(p: Any) -> tuple[int, int] | None:
    """A pair of two tooth numbers (dental-ct's `pair: [a, b]`; a dental-seg tooth and the neighbour of its contact);
    anything else - a number missing, out of range, or the same tooth twice - is no pair of teeth."""
    if isinstance(p, list) and len(p) == 2 and all(isinstance(x, int) and not isinstance(x, bool) and 11 <= x <= 88
                                                   for x in p) and p[0] != p[1]:
        return p[0], p[1]
    return None


CT_PAIR_TABLES = {"interdental": ("pairs", "interdental"), "parallelism": ("pairs", "parallelism"),
                  "root_proximity": ("pairs", "root_proximity"), "tad_sites": ("structures", "tad_sites")}


def _ct_listed_pairs(doc: dict, path: tuple) -> set:
    table = _ct_at(doc, path)
    return {p for p in (_pair(e.get("pair")) if isinstance(e, dict) else None for e in table) if p} \
        if isinstance(table, list) else set()


def _ct_pairs(doc: dict, path: tuple, name: str, values: tuple, levels: tuple = (), meaning: dict | None = None,
              below_crest: tuple = ()) -> list[dict]:
    """A dental-ct table per pair of neighbouring teeth (lens 2, A-2: `pairs.interdental`; lens 3, B-2 and B-3:
    `pairs.parallelism`, `pairs.root_proximity`, `structures.tad_sites`): per entry, a finding of the pair in its
    numbering for each of its values (`values`: (key, unit); a key in `levels` - the sites' `inter_radicular_mm` - is a
    table of levels, one finding per level), and the entry's verdicts as they stand. With each value: the entry's own
    marks (`not_assessed`, `limited`, for the key, its level - named by table and level - or the whole table), the
    table's own and those above it in the file (`not_assessed["pairs"]`, `structures.tad_sites`…: R5C-04), the
    entry's `suspicion` (`possible_contact`: a distance below the resolution) with a value whose own reasons say it is
    below the resolution and with its verdicts - never with a value it measured or left out for another reason (R5C-06,
    RC5C-05) -, and the module's own sense of a signed or relative value (`meaning`, R5C-13). A point it gives (`point`,
    `contact_point`) is never read. A value that is no finite number where one belongs (a table, a list, a category, a
    truth value), or a table of levels that is none, is one finding the platform did not take (or the module's null) -
    never the whole file refused (R5C-05, RC5C-04). The values of `below_crest` (the roots' proximity, measured on
    the roots below their crests) and the entry's verdicts are said from the whole tooth for each tooth of the pair
    dental-ct has no crest for (RC7-02). A table it does not give is one finding without a value, and so is an entry of it that names
    no two teeth, a jaw of the analysis's teeth with no entry in it, and a pair another of the file's tables lists and
    this one does not (`<table>.<a>-<b>=no_entry`: its own tables compared, nothing computed - R5C-07): never left out
    (H06, H13)."""
    table = _ct_at(doc, path)
    if not isinstance(table, list):
        return [_ct_absent(doc, path, {"kind": "structure", "name": name}, name)]
    above_lim, above_na = _ct_marks(doc, path)
    out = []
    # a jaw with two teeth or more in the analysis and no entry in the table: said (dental-ct leaves a pair out
    # without a reason where it has no occlusal frame for it, finds no contact walk or no root: request ЗК-27; its
    # mini-screw sites start at a position of the arch, its own parameter)
    jaws: dict = {}
    for key in _fdi_keys(doc.get("teeth")):
        jaws.setdefault(_jaw_of(int(key)), []).append(key)
    mine = _ct_listed_pairs(doc, path)
    listed_jaws = {_jaw_of(p[0]) for p in mine}
    for jaw, keys in sorted(jaws.items()):
        if len(keys) >= 2 and jaw not in listed_jaws:
            out.append(_f({"kind": "jaw", "jaw": jaw}, name, None, None, "cbct", status=list(above_lim),
                          why=above_na + [code(f"{name}.{jaw}", "no_entry")]))
    # a pair another of the file's tables per pair lists and this one does not: said, by its two numbers
    others = set().union(*(_ct_listed_pairs(doc, other) for other in CT_PAIR_TABLES.values() if other != path))
    for a, b in sorted(others - mine):
        out.append(_f({"kind": "tooth_pair", "fdi": a, "fdi2": b, "namespace": "dental-ct"}, name, None, None, "cbct",
                      status=list(above_lim), why=above_na + [code(f"{name}.{a}-{b}", "no_entry")]))
    for e in table:
        pair = _pair(e.get("pair")) if isinstance(e, dict) else None
        if pair is None:
            out.append(_f({"kind": "structure", "name": name}, name, None, None, "cbct", status=list(above_lim),
                          why=above_na + [code(f"{name}.pair", "not_two_tooth_numbers")]))
            continue
        entity = {"kind": "tooth_pair", "fdi": pair[0], "fdi2": pair[1], "namespace": "dental-ct"}
        suspicion = [code("suspicion", e["suspicion"])] if e.get("suspicion") is not None else []
        whole = [code("measured_from_the_whole_tooth", n) for n in pair if below_crest and _ct_no_crest(doc, n)]
        for q, unit in values:
            v = e.get(q)
            sense = list((meaning or {}).get(q, ()))
            if q in levels and not isinstance(v, dict):
                # a table of levels the file does not give as one: the module's null, or a value the platform did
                # not take - one finding of the entry, never the file refused
                f = _f(entity, name, None, None, "cbct", status=list(above_lim),
                       why=above_na + [code(q, None if v is None else "not_a_table")])
                if v is not None:
                    f["_nulls"]["value"] = {"reason": "value_not_taken", "codes": f["_nulls"]["value"]["codes"] +
                                            ["value_not_taken"]}
                out.append(f)
                continue
            if q in levels:
                for level in sorted(v, key=_level_order):
                    lim, na = _ct_marks(e, (q, level))
                    # a level's own marks (dental-ct keys them `inter_radicular_mm.<level>`) named by its table and
                    # level, never by the level alone
                    named = [f"{q}.{c}" if c.startswith(f"{level}=") else
                             f"limited.{q}.{c[8:]}" if c.startswith(f"limited.{level}=") else c for c in lim + na]
                    lim, na = above_lim + named[:len(lim)], above_na + named[len(lim):]
                    given = None if na else v.get(level)
                    out.append(_f(entity, f"{name}:{q}:{code('l', level)[2:]}", given, unit, "cbct",
                                  status=(suspicion if _below_resolution(na) else []) + lim + sense, why=na,
                                  numeric=True))
                continue
            lim, na = _ct_marks(e, (q,))
            lim, na = above_lim + lim, above_na + na
            given = None if na else v
            said = whole if q in below_crest else []
            out.append(_f(entity, f"{name}:{q}", given, unit, "cbct",
                          status=(suspicion if _below_resolution(na) else []) + lim + sense + said,
                          why=na + (said if given is None else []), numeric=True))
        found = _ct_verdicts(e, (), entity, name, suspicion, above=(above_lim, above_na))
        for f in found:
            f["source_status"] += whole
        out += found
    return out


def _below_resolution(reasons: list[str]) -> bool:
    """Whether a value's own reasons say it is below dental-ct's resolution - the one cause of its `suspicion:
    possible_contact` (its `status.distance` with `contact`): the suspicion goes with such a value and with the
    entry's verdicts, never with a value it measured or left out for another reason (RC5C-05)."""
    return any(c.endswith("=below_resolution") for c in reasons)


def _level_order(level: Any) -> tuple:
    """A table's levels in their order: by number where they are numbers (dental-ct's depths below the crest)."""
    n = float(level) if isinstance(level, str) and re.fullmatch(r"\d{1,3}(\.\d{1,3})?", level) else None
    return (n is None, n or 0.0, str(level))


def _jaw_of(fdi: int) -> str:
    return "upper" if fdi // 10 in (1, 2, 5, 6) else "lower"


def _ct_interdental(doc: dict) -> list[dict]:
    """Lens 2 (A-2): dental-ct's interdental table, per pair of neighbouring teeth: the gap between the crowns where
    it sees one, the contact's height above the crest, and its verdicts (`_ct_pairs`). `space_mm` is the same gap
    rounded (dental-ct's own delta check): not read."""
    return _ct_pairs(doc, CT_PAIR_TABLES["interdental"], "interdental", (("contact_gap_mm", "mm"),
                                                                         ("contact_to_crest_mm", "mm")))


def _ct_transverse(doc: dict, st: dict) -> list[dict]:
    """dental-ct's transverse table: per jaw the intermolar crown width, the alveolar widths at its levels and the
    molars' inclination; the difference of the jaws at each level where it gives both. A jaw it leaves out (it measures
    between the first molars) is said for each of its values, with no reason of the platform's own (`not_given`) - but
    its own flag and why where the jaw borrows its plane: it measures the table in a jaw's own plane alone (RC7-03). Each
    width names the first molars it is measured between (`molar=<n>`, the table's own `molars`), so that no lens shows
    it where dental-ct withholds such a number (R5C-14)."""
    tr_all = st.get("transverse")
    if not isinstance(tr_all, dict):
        return [_ct_absent(doc, ("structures", "transverse"), {"kind": "structure", "name": "transverse"},
                           "transverse")]
    out = []

    def molars(jaw: str) -> list[str]:
        tr = tr_all.get(jaw)
        return [code("molar", n) for n in (tr.get("molars") if isinstance(tr, dict) else None) or []
                if isinstance(n, int) and not isinstance(n, bool)]
    for jaw in CT_JAWS:
        entity = {"kind": "jaw", "jaw": jaw}
        tr = tr_all.get(jaw)
        if not isinstance(tr, dict):
            # (measured in the jaw's own plane alone: a jaw that borrows its plane gets none - said why: RC7-03)
            out += [_ct_absent(doc, ("structures", "transverse", jaw), entity, f"transverse:{q}", unit="mm",
                               why=[code(f"transverse.{jaw}", "not_given")] + _ct_jaw_own_plane_why(doc, jaw))
                    for q in CT_TRANSVERSE]
            continue
        for q in sorted(k for k in tr if isinstance(k, str) and CT_TRANSVERSE_KEY.fullmatch(k)):
            out.append(_ct_f(doc, ("structures", "transverse", jaw, q), entity, f"transverse:{q}", "mm",
                             status=molars(jaw)))
        # a width it leaves out of a jaw it gives (no crest found for a molar, no end of the bone on a side: no
        # reason - request ЗК-30): said, never a silence (RC5C-03)
        for q in (x for x in CT_TRANSVERSE if x not in tr):
            out.append(_ct_absent(doc, ("structures", "transverse", jaw, q), entity, f"transverse:{q}", unit="mm",
                                  status=molars(jaw), why=[code(f"transverse.{jaw}.{q}", "no_entry")]))
        for key in _fdi_keys(tr.get("inclination_deg")):
            out.append(_ct_f(doc, ("structures", "transverse", jaw, "inclination_deg", key), _tooth(key, "dental-ct"),
                             "transverse:molar_inclination_deg", "deg"))
    for q in sorted(k for k in tr_all if isinstance(k, str) and CT_TRANSVERSE_DIFF.fullmatch(k)):
        out.append(_ct_f(doc, ("structures", "transverse", q), {"kind": "structure", "name": "transverse"},
                         f"transverse:{q}", "mm", status=molars("upper") + molars("lower")))
    # with both jaws given, a difference of the jaws it does not give at a level (one jaw's width there left out):
    # said (RC5C-03)
    if all(isinstance(tr_all.get(j), dict) for j in CT_JAWS):
        for q in (f"upper_minus_lower_{x[len('alveolar_width_'):-len('_mm')]}_mm" for x in CT_TRANSVERSE
                  if x.startswith("alveolar_width_")):
            if q not in tr_all:
                out.append(_ct_absent(doc, ("structures", "transverse", q), {"kind": "structure", "name": "transverse"},
                                      f"transverse:{q}", unit="mm", status=molars("upper") + molars("lower"),
                                      why=[code(f"transverse.{q}", "no_entry")]))
    return out


# -------------------------------------------------------------------------------------------------- dental-seg
SEG_TOOTH = ("mesiodistal_width_mm", "crown_height_mm")
# a tooth's crown and its surfaces as the module gives them (lens 2, A-1): given or not, with its own null reason
SEG_CROWN = ("crown_mesh", "closed_crown", "surfaces", "frame", "long_axis_crown")
SEG_GIVEN = ("measured", "estimated")             # dental-seg 2.0 `metric.status` with a value
SEG_ARCH = ("arch_curve", "dental_midline", "occlusal_plane_functional", "occlusal_plane_anatomical")


def _measure(entity: dict, quantity: str, m: Any) -> dict:
    """A dental-seg measurement object: value, unit, status, ci95, its own null reasons."""
    if not isinstance(m, dict):
        return _f(entity, quantity, None, None, "scan", why=[code(quantity.split(":")[-1], "absent")])
    reasons = m.get("null_reasons") or {}
    given = m.get("status") in SEG_GIVEN          # the module's own: measured or estimated (`status=` says which)
    return _f(entity, quantity, m.get("value") if given else None, m.get("unit"), "scan",
              uncertainty=_interval("ci95", m.get("ci95")) if given else [],
              status=[code("status", m.get("status")), code("definition", m.get("definition"))],
              why=[code(k, v) for k, v in sorted(reasons.items())] + ([] if given else [code("status", m.get("status"))]))


def _seg_flags(doc: dict, t: dict) -> list[str]:
    """dental-seg's flags on one tooth, as codes carried with each of its findings: those of its quality table that
    target the tooth's instance (`flag.<severity>=<code>`) and the tooth's own list (`flag=<code>`) - its code fills
    the second from the first."""
    quality = doc.get("quality") if isinstance(doc.get("quality"), dict) else {}
    out = [code(f"flag.{f.get('severity')}", f.get("code")) for f in quality.get("flags") or []
           if isinstance(f, dict) and isinstance(f.get("target"), dict)
           and f["target"].get("tooth") == t.get("instance_id") and t.get("instance_id") is not None]
    own = t.get("flags") if isinstance(t.get("flags"), list) else []
    return list(dict.fromkeys(out + [code("flag", x) for x in own]))


def _seg(doc: dict) -> list[dict]:
    out = []
    jaw = code("jaw", doc["jaw"])[4:]
    numbered = set()
    for t in doc.get("teeth") or []:
        if not isinstance(t, dict):
            continue
        flags = _seg_flags(doc, t)
        if not isinstance(t.get("fdi"), int) or isinstance(t.get("fdi"), bool):
            # a tooth it gives no number (a supernumerary one): said at its arch, with its nearest number and its own
            # code - and its crown, as for any tooth, each part with the same marks (A-1: R5A-04); the objects on it
            # are said by `_seg_objects`, a contact's gap by no pair of numbers
            arch = {"kind": "arch", "jaw": jaw}
            who = [code("nearest_fdi", t.get("nearest_fdi")), code("code", t.get("code"))]
            out.append(_f(arch, "tooth:unnumbered", True, None, "scan",
                          status=[who[0], code("supernumerary", t.get("supernumerary")), who[1]] + flags))
            for f in _seg_crown(doc, t, arch, numbered=False):
                f["source_status"] = who + [c for c in f["source_status"] + flags if c not in who]
                out.append(f)
            continue
        numbered.add(t.get("instance_id"))
        tooth = _tooth(t["fdi"], "dental-seg", jaw=jaw)
        found = [_measure(tooth, f"tooth:{q}", t.get(q)) for q in SEG_TOOTH] + _seg_crown(doc, t, tooth)
        for f in found:                  # the tooth's flags with each of its findings (A-1: a crown flagged for review)
            f["source_status"] = f["source_status"] + [c for c in flags if c not in f["source_status"]]
        out += found
    out += _seg_objects(doc, jaw, numbered)
    reasons = doc.get("null_reasons") or {}
    # an arch the module does not give at all says its own reason for each of its parts (an edentulous jaw's
    # `edentulous_site`), not each part's absence
    arch_why = [] if isinstance(doc.get("arch"), dict) else [code("arch", reasons.get("arch"))]
    arch = doc["arch"] if isinstance(doc.get("arch"), dict) else {}
    for name, m in sorted((arch.get("widths") or {}).items()):
        out.append(_measure({"kind": "arch", "jaw": jaw}, f"arch_width:{code('w', name)[2:]}", m))
    for name in SEG_ARCH:
        given = arch.get(name) is not None
        out.append(_f({"kind": "arch", "jaw": jaw}, f"arch:{name}", True if given else None, None, "scan",
                      why=[] if given else (arch_why or [code(name, None)])))
    # whether the jaw has teeth, as the module says it (`edentulous.state`: none, partial, complete) - with its own
    # reason where it gives none (its code: `not_implemented_in_this_version`, R5E-07)
    ed = doc.get("edentulous") if isinstance(doc.get("edentulous"), dict) else {}
    ed_why = ed.get("null_reasons") if isinstance(ed.get("null_reasons"), dict) else {}
    out.append(_f({"kind": "arch", "jaw": jaw}, "edentulous:state", ed.get("state"), None, "scan",
                  why=[code("edentulous.state", ed_why.get("state"))]))
    # its ridge (lens 4, I-3 and I-5): the crest line and the profile of the ridge's width and height, each said as
    # given or not with its own reason - never their points, nor the profile's file (R5E-06)
    for name, given in (("ridge_crest", _polyline(ed.get("ridge_crest"))),
                        ("ridge_profile", _file_ref(ed.get("ridge_profile")))):
        f = _f({"kind": "arch", "jaw": jaw}, f"edentulous:{name}", True if given else None, None, "scan",
               why=[] if given else [code(f"edentulous.{name}", ed_why.get(name))])
        out.append(_refused(f) if ed.get(name) is not None and not given else f)
    # its saddles (lens 4, I-3): each edentulous span as dental-seg names it - its `from_site` and `to_site`, its own
    # words, as codes of the arch's finding (whether they are the span's first and last missing sites or its abutments
    # it does not say: request ЗК-34; R5E-11) - with its length as it measures it; an empty list with no reason among
    # its null reasons says no absence (its code writes none in this version: ЗК-34), so it is no value
    saddles = ed.get("saddles")
    if isinstance(saddles, list) and saddles:
        for sd in saddles:
            a, b = (_fdi(sd.get("from_site")), _fdi(sd.get("to_site"))) if isinstance(sd, dict) else (None, None)
            if a is None or b is None:
                out.append(_refused(_f({"kind": "arch", "jaw": jaw}, "edentulous:saddles", None, None, "scan",
                                       why=[code("saddle", "not_two_sites")])))
                continue
            f = _measure({"kind": "arch", "jaw": jaw}, "edentulous:saddle_length_mm", sd.get("length_mm"))
            f["source_status"] = [code("from_site", a), code("to_site", b)] + f["source_status"]
            out.append(f)
    else:
        f = _f({"kind": "arch", "jaw": jaw}, "edentulous:saddles", None, None, "scan",
               why=[code("saddles", ed_why.get("saddles") or ("empty_list" if saddles == [] else
                                                              None if saddles is None else "not_a_list"))])
        out.append(_refused(f) if saddles is not None and not isinstance(saddles, list) else f)
    out += _seg_prosthetic(ed, ed_why, {"kind": "arch", "jaw": jaw})
    reason = reasons.get("occlusion")
    given = doc.get("occlusion") is not None
    out.append(_f({"kind": "arch", "jaw": jaw}, "occlusion", True if given else None, None, "scan",
                  why=[] if given else [code("occlusion", reason)]))
    return out


# the Kennedy classes dental-seg writes (its schema's `$defs.edentulous.kennedy.class`)
SEG_KENNEDY = ("I", "II", "III", "IV")
# the depths of dental-seg's undercut maps (its schema's `$defs.edentulous.surveying.undercut_maps`)
SEG_UNDERCUT_DEPTHS = ("0.25", "0.5", "0.75")
# the visibilities of a preparation margin's segments (its schema's `$defs.margin_segment.visibility`)
SEG_MARGIN_VISIBILITY = ("visible", "obscured", "interpolated")
# a name of dental-seg's own (a denture landmark's): lower-case letters, digits and `_`, one part of a quantity
SEG_NAME = re.compile(r"[a-z0-9_]+")


def _count(x: Any) -> bool:
    """A count as a module writes one: a non-negative integer, never a truth value."""
    return isinstance(x, int) and not isinstance(x, bool) and x >= 0


def _given(raw: Any, ok: bool, own: dict, key: str) -> str:
    """A part of a block dental-seg gives, as a code: `given`, its own reason where it gives none (`null` without one),
    or `not_taken` where it gives something the platform does not take - a point that is no three numbers, a file
    that is no file reference. Never the point, nor the file."""
    return code(key, "given" if ok else own.get(key) if raw is None else "not_taken")


def _seg_prosthetic(ed: dict, ed_why: dict, arch: dict) -> list[dict]:
    """Lens 5, P-1: what dental-seg's edentulous block gives for a prosthesis - its Kennedy class as it estimates it
    (the class, its modifications and the clinician's override as codes, its status and its assumptions in its own words
    beside it: stating them is dental-seg's own control of its hazard H18, a class shown as definitive - R5F-05), its
    surveying (given or not; each of its parts - the path of insertion, the survey line, the undercut map at each
    depth - given or not with its own reason, the guide plane candidates counted: never a direction, a line or a file),
    its denture landmarks each by its name (given or not, with its provenance and confidence; its geometry never; an
    empty list with no reason says no absence: no value) and its vibrating line (given or not) - each with its own
    reason where it gives none. A part that is no block, no list, no line or no entry is the platform's refusal: a class
    whose assumptions it cannot read is not shown without them."""
    out = []
    ken = ed.get("kennedy")
    if isinstance(ken, dict):
        own = ken.get("null_reasons") if isinstance(ken.get("null_reasons"), dict) else {}
        assumptions = ken.get("assumptions")
        words = isinstance(assumptions, list) and all(isinstance(a, str) for a in assumptions)
        mods = ken.get("modifications")
        f = _f(arch, "edentulous:kennedy", ken.get("class") if words else None, None, "scan",
               status=[code("modifications", mods if mods is None or _count(mods) else "not_taken"),
                       code("status", ken.get("status")),
                       code("override", ken.get("override") if ken.get("override") is not None else own.get("override"))],
               verdicts=[_verdict("kennedy", code("s", ken.get("status"))[2:], [code("assumptions", len(assumptions))],
                                  text=_lines(assumptions))] if words else [],
               why=[code("kennedy.class", own.get("class"))] if words else [code("kennedy.assumptions", "not_taken")],
               listed_values=listed("dental-seg", "scan_segmentation", "edentulous:kennedy"))
        if f["value"] is None:              # its words go with a class shown, never with none
            f["verdicts"] = []
        out.append(_refused(f) if not words and ken.get("class") is not None else f)
    else:
        f = _f(arch, "edentulous:kennedy", None, None, "scan", why=[code("edentulous.kennedy", ed_why.get("kennedy"))])
        out.append(_refused(f) if ken is not None else f)
    sv = ed.get("surveying")
    if isinstance(sv, dict):
        own = sv.get("null_reasons") if isinstance(sv.get("null_reasons"), dict) else {}
        maps = sv.get("undercut_maps")
        planes = sv.get("guide_plane_candidates")
        out.append(_f(arch, "edentulous:surveying", True, None, "scan",
                      status=[_given(sv.get("path_of_insertion"), _point(sv.get("path_of_insertion")), own,
                                     "path_of_insertion"),
                              _given(sv.get("survey_line"), _file_ref(sv.get("survey_line")), own, "survey_line")]
                      # each depth's map; a table of maps that is none is no map at any depth (R5F-15)
                      + [_given(maps.get(d) if isinstance(maps, dict) else maps,
                                isinstance(maps, dict) and _file_ref(maps.get(d)), own, f"undercut_maps.{d}")
                         for d in SEG_UNDERCUT_DEPTHS]
                      + [code("guide_plane_candidates", len(planes) if isinstance(planes, list) else
                              own.get("guide_plane_candidates") if planes is None else "not_taken")]))
    else:
        f = _f(arch, "edentulous:surveying", None, None, "scan",
               why=[code("edentulous.surveying", ed_why.get("surveying"))])
        out.append(_refused(f) if sv is not None else f)
    marks = ed.get("denture_landmarks")
    if isinstance(marks, list) and marks:
        for m in marks:
            name = m.get("name") if isinstance(m, dict) else None
            if not isinstance(name, str) or not SEG_NAME.fullmatch(name):
                # an entry that is no landmark, or one whose name is no name of dental-seg's: said, never left out
                out.append(_refused(_f(arch, "edentulous:denture_landmarks", None, None, "scan",
                                       why=[code("denture_landmark", "not_an_entry" if not isinstance(m, dict)
                                                 else "not_named")])))
                continue
            g = m.get("geometry")
            given = _point(g) or _polyline(g)
            f = _f(arch, f"edentulous:denture_landmark:{name}", True if given else None, None, "scan",
                   status=[code("provenance", m.get("provenance")), code("confidence", m.get("confidence"))],
                   why=[] if given else [code("geometry", None if g is None else "not_a_point_or_line")])
            out.append(_refused(f) if g is not None and not given else f)
    else:
        f = _f(arch, "edentulous:denture_landmarks", None, None, "scan",
               why=[code("denture_landmarks", ed_why.get("denture_landmarks") or
                         ("empty_list" if marks == [] else None if marks is None else "not_a_list"))])
        out.append(_refused(f) if marks is not None and not isinstance(marks, list) else f)
    # its vibrating line: a line (its schema: always null - not derivable from a scan); anything else refused
    line = ed.get("vibrating_line")
    f = _f(arch, "edentulous:vibrating_line", True if _polyline(line) else None, None, "scan",
           why=[] if _polyline(line) else [code("edentulous.vibrating_line", ed_why.get("vibrating_line"))])
    out.append(_refused(f) if line is not None and not _polyline(line) else f)
    return out


def _margin_segment(m: Any) -> bool:
    """A segment of a preparation's margin as dental-seg writes one (its `$defs.margin_segment`): two points or more,
    each three finite numbers, and a visibility of its own."""
    return isinstance(m, dict) and m.get("visibility") in SEG_MARGIN_VISIBILITY and isinstance(m.get("points"), list) \
        and len(m["points"]) >= 2 and all(_point(x) for x in m["points"])


def _seg_preparation(t: dict, why: dict, tooth: dict) -> list[dict]:
    """Lens 5, P-5: a tooth's preparation as dental-seg gives it - given or not with its own reason; given, its margin by
    its segments' visibility (visible, obscured, interpolated: counted, never their points), its insertion axis and its
    undercut and reduction maps, each given or not with its own reason (never the axis nor a map's file). A part that
    is no block, a margin with a segment that is none of dental-seg's, an axis that is no direction and a map that is
    no file reference are the platform's refusal."""
    prep = t.get("preparation")
    if not isinstance(prep, dict):
        f = _f(tooth, "tooth:preparation", None, None, "scan", why=[code("preparation", why.get("preparation"))])
        return [_refused(f) if prep is not None else f]
    own = prep.get("null_reasons") if isinstance(prep.get("null_reasons"), dict) else {}
    raw = prep.get("margin")
    margin = raw if isinstance(raw, list) and raw and all(_margin_segment(m) for m in raw) else []
    seen = [m["visibility"] for m in margin]
    out = [_f(tooth, "tooth:preparation", True, None, "scan")]
    f = _f(tooth, "tooth:preparation_margin", True if margin else None, None, "scan",
           status=[code(v, seen.count(v)) for v in SEG_MARGIN_VISIBILITY if v in seen],
           why=[] if margin else [code("margin", own.get("margin") or ("empty_list" if raw == [] else None))])
    out.append(_refused(f) if raw is not None and raw != [] and not margin else f)
    for name, given in (("insertion_axis", _point(prep.get("insertion_axis"))),
                        ("undercut_map", _file_ref(prep.get("undercut_map"))),
                        ("reduction_map", _file_ref(prep.get("reduction_map")))):
        f = _f(tooth, f"tooth:{name}", True if given else None, None, "scan",
               why=[] if given else [code(name, own.get(name))])
        out.append(_refused(f) if prep.get(name) is not None and not given else f)
    return out


def _seg_object_flags(doc: dict, o: dict) -> list[str]:
    """dental-seg's flags on one object (`quality.flags[].target.object`), as codes `flag.<severity>=<code>` carried
    with its finding - their words never (RC5A-06)."""
    quality = doc.get("quality") if isinstance(doc.get("quality"), dict) else {}
    return list(dict.fromkeys(code(f"flag.{f.get('severity')}", f.get("code")) for f in quality.get("flags") or []
                              if isinstance(f, dict) and isinstance(f.get("target"), dict)
                              and f["target"].get("object") == o.get("object_id") and o.get("object_id") is not None))


def _ints(v: Any) -> list[int]:
    return [x for x in v if isinstance(x, int) and not isinstance(x, bool)] if isinstance(v, list) else []


def _object_relations(doc: dict, o: dict, but: Any = None) -> list[str]:
    """Every relation dental-seg writes of an object to a tooth, but the tooth `but` (its instance id) a finding of that
    tooth already says (RC5B-04): its `attached_to_teeth` - a numbered tooth by its number (`attached_to=<fdi>`), one
    without a number by its nearest number (`attached_to=nearest:<n>`), an instance the file does not hold as absent
    (`attached_to=absent:<id>`) - and the teeth whose `covered_by_objects` names it (`covers=<fdi>`, `covers=nearest:<n>`)."""
    teeth = {t.get("instance_id"): t for t in doc.get("teeth") or [] if isinstance(t, dict)}

    def who(i: Any) -> str:
        t = teeth.get(i)
        if t is None:
            return f"absent:{i}"
        fdi = t.get("fdi")
        return str(fdi) if isinstance(fdi, int) and not isinstance(fdi, bool) else f"nearest:{t.get('nearest_fdi')}"
    out = [code("attached_to", who(i)) for i in _ints(o.get("attached_to_teeth")) if i != but]
    out += [code("covers", who(i)) for i, t in teeth.items()
            if i != but and o.get("object_id") in _ints(t.get("covered_by_objects"))]
    return list(dict.fromkeys(out))


def _seg_objects(doc: dict, jaw: str, numbered: set) -> list[dict]:
    """Lens 2 (A-1): each object of the file that the module relates to no numbered tooth - its relations empty (its
    code of this version fills neither list: `relation=empty_list`, which says no absence - request ЗК-26), or only to
    teeth it gives no number or the file does not hold (each relation said: `_object_relations`) -, by its type and
    with its own flags: an object is never left out (H13)."""
    out = []
    teeth = [t for t in doc.get("teeth") or [] if isinstance(t, dict)]
    for o in doc.get("objects") or []:
        if not isinstance(o, dict):
            continue
        oid = o.get("object_id")
        related = {i for i in _ints(o.get("attached_to_teeth"))} | \
            {t.get("instance_id") for t in teeth if oid in _ints(t.get("covered_by_objects"))}
        if related & numbered:
            continue                     # said with each numbered tooth it is related to (`tooth:object`)
        out.append(_f({"kind": "arch", "jaw": jaw}, "object", o.get("type"), None, "scan",
                      status=[code("object_id", oid), code("subtype", o.get("subtype"))] +
                      (_object_relations(doc, o) or [code("relation", "empty_list")]) + _seg_object_flags(doc, o),
                      listed_values=listed("dental-seg", "scan_segmentation", "object")))
    return out


def _unpaired_gap(entity: dict, c: dict, why: str) -> dict:
    """A contact's gap that no pair of tooth numbers holds (a neighbour the file does not number or hold, or a tooth it
    numbers not): no value of the case - a gap the module measured is the platform's refusal (Д-173), one it did not
    measure says its own reasons."""
    m = c.get("gap_mm") if isinstance(c.get("gap_mm"), dict) else {}
    codes = [code("neighbour_instance_id", c.get("neighbour_instance_id")), why]
    f = _f(entity, "contact:gap_mm", None, None, "scan", why=codes)
    if m.get("status") in SEG_GIVEN and _number(m.get("value")) is not None:
        f["_nulls"]["value"] = {"reason": "value_not_taken", "codes": codes + ["value_not_taken"]}
    return f


def _seg_crown(doc: dict, t: dict, tooth: dict, numbered: bool = True) -> list[dict]:
    """Lens 2 (A-1, A-2) and lens 3 (B-1): the tooth's crown and its surfaces, its frame and crown axis - each given or
    not, a mesh by its sha256, a part it does not give with its own null reason -, its cervical zenith and its
    landmarks (each by its family, its position given or not), its gingival margin, its restoration and eruption as the
    module names them,
    each object the module relates to it by its type and by how (`relation=attached`: its `attached_to_teeth` holds
    the tooth; `relation=covered`: the tooth's `covered_by_objects` holds it; an object the tooth names that the file
    does not hold said as absent), and its contacts: an empty list with no reason says no absence (request ЗК-24), so
    it is no value; a contact it gives is the gap to its neighbour as it measures it, by the pair's two numbers."""
    out = []
    why = t.get("null_reasons") if isinstance(t.get("null_reasons"), dict) else {}
    for name in SEG_CROWN:
        part = t.get(name)
        given = part is not None
        ref = part.get("sha256") if isinstance(part, dict) else None
        out.append(_f(tooth, f"tooth:{name}", True if given else None, None, "scan",
                      evidence=[code(name, ref)] if given and isinstance(ref, str) else [],
                      why=[] if given else [code(name, why.get(name))]))
    # its cervical zenith and its landmarks (lens 3, B-1): each by its family - its position given or not, never its
    # coordinates -, with its id, name, provenance and confidence and its own null reasons; an empty list with no
    # null reason says no absence (request ЗК-28), so it is no value
    given = t.get("zenith") is not None
    out.append(_f(tooth, "tooth:zenith", True if given else None, None, "scan",
                  why=[] if given else [code("zenith", why.get("zenith"))]))
    marks = t.get("landmarks")
    out.append(_f(tooth, "tooth:landmarks", True if isinstance(marks, list) and marks else None, None, "scan",
                  status=[code("landmarks", len(marks))] if isinstance(marks, list) and marks else [],
                  why=[] if isinstance(marks, list) and marks else
                  [code("landmarks", why.get("landmarks") or ("empty_list" if marks == [] else None))]))
    for m in marks if isinstance(marks, list) else []:
        if not isinstance(m, dict):
            continue
        given = m.get("position") is not None
        own = m.get("null_reasons") if isinstance(m.get("null_reasons"), dict) else {}
        out.append(_f(tooth, f"tooth:landmark:{code('l', m.get('family'))[2:]}", True if given else None, None, "scan",
                      status=[code("landmark", m.get("id")), code("name", m.get("name")),
                              code("provenance", m.get("provenance")), code("confidence", m.get("confidence"))] +
                      # with its position given, its other null reasons (a confidence not calibrated…) said too (R5C-09)
                      ([code(f"null_reason.{k}", r) for k, r in sorted(own.items())] if given else []),
                      why=[] if given else [code("position", own.get("position"))] +
                      [code(k, r) for k, r in sorted(own.items()) if k != "position"]))
    gm = t.get("gingival_margin")
    out.append(_f(tooth, "tooth:gingival_margin", True if isinstance(gm, dict) else None, None, "scan",
                  status=[code("closed", gm.get("closed"))] if isinstance(gm, dict) else [],
                  why=[] if isinstance(gm, dict) else [code("gingival_margin", why.get("gingival_margin"))]))
    for name in ("restoration", "eruption"):
        quantity = f"tooth:{name}"
        out.append(_f(tooth, quantity, t.get(name), None, "scan", why=[code(name, why.get(name))],
                      listed_values=listed("dental-seg", "scan_segmentation", quantity)))
    # its preparation (lens 5, P-5)
    out += _seg_preparation(t, why, tooth)
    # the objects the module relates to the tooth: those whose `attached_to_teeth` holds its instance id, and those
    # its `covered_by_objects` names - each by its type, by how, with its relations to other teeth and its own flags,
    # in the file's order (a tooth without a number: its objects are said at its arch, `_seg_objects`)
    covered = _ints(t.get("covered_by_objects"))
    objects = {o.get("object_id") for o in doc.get("objects") or [] if isinstance(o, dict)}
    for o in doc.get("objects") or [] if numbered else []:
        if not isinstance(o, dict):
            continue
        how = (["attached"] if t.get("instance_id") in _ints(o.get("attached_to_teeth")) else []) + \
            (["covered"] if o.get("object_id") in covered else [])
        if how:
            out.append(_f(tooth, "tooth:object", o.get("type"), None, "scan",
                          status=[code("object_id", o.get("object_id")), code("subtype", o.get("subtype"))] +
                          [code("relation", x) for x in how] + _object_relations(doc, o, t.get("instance_id")) +
                          _seg_object_flags(doc, o),
                          listed_values=listed("dental-seg", "scan_segmentation", "tooth:object")))
    for x in covered:
        if x not in objects:              # the tooth names an object the file does not hold: said, never guessed
            out.append(_f(tooth, "tooth:object", None, None, "scan",
                          why=[code("covered_by_objects", x), code("object", "absent")]))
    contacts = t.get("contacts")
    out.append(_f(tooth, "tooth:contacts", True if isinstance(contacts, list) and contacts else None, None, "scan",
                  status=[code("contacts", len(contacts))] if isinstance(contacts, list) and contacts else [],
                  why=[] if isinstance(contacts, list) and contacts else
                  [code("contacts", why.get("contacts") or ("empty_list" if contacts == [] else None))]))
    # each contact it gives: the gap to its neighbour as the module measures it, by the pair's two numbers - a
    # neighbour the file does not number (or does not hold) said so, never guessed
    numbers = {x.get("instance_id"): x.get("fdi") for x in doc.get("teeth") or [] if isinstance(x, dict)}
    for c in contacts if isinstance(contacts, list) else []:
        if not isinstance(c, dict):
            continue
        pair = _pair([t.get("fdi"), numbers.get(c.get("neighbour_instance_id"))]) if numbered else None
        if pair:
            out.append(_measure({"kind": "tooth_pair", "fdi": pair[0], "fdi2": pair[1], "namespace": "dental-seg"},
                                "contact:gap_mm", c.get("gap_mm")))
        else:
            # whose number is missing: this tooth's, or its neighbour's - one the file does not hold said absent
            out.append(_unpaired_gap(tooth, c, code("tooth", "not_numbered") if not numbered else
                                     code("neighbour", "absent") if c.get("neighbour_instance_id") not in numbers else
                                     code("neighbour", "not_numbered")))
    return out


# ------------------------------------------------------------------------------------------------ dental-photo
PHOTO_AREAS = ("smile", "face", "rest", "occlusion")


def _photo(doc: dict) -> list[dict]:
    out = []
    for p in doc.get("parameters") or []:
        if not isinstance(p, dict) or not isinstance(p.get("key"), str):
            continue
        area = p["key"].split(".", 1)[0]
        fdi = p.get("fdi")
        entity = _tooth(fdi, "dental-photo") if isinstance(fdi, int) and not isinstance(fdi, bool) else \
            {"kind": area if area in PHOTO_AREAS else "face"}
        given = p.get("status") == "determined"   # the module's own: undetermined or not applicable is no value
        # its flag is its own verdict on the value against its norm (`not_evaluated` while it compares with none)
        flag = [_verdict("flag", code("s", p["flag"])[2:])] if p.get("flag") is not None else []
        # its interval, and the share of its samples within the tolerance of their median (`confidence`, its
        # ADR-0005: "not a calibrated probability of being right") - a spread of samples, never a probability
        unc = _interval("ci95", p.get("value_ci95"))
        if _number(p.get("confidence")) is not None:
            unc.append({"kind": "sample_spread", "value": p["confidence"]})
        evidence = [code("image", i) for i in p.get("source_image_ids") or []] + \
            [code("landmark", f"{x.get('image_id')}:{x.get('name')}")
             for x in ((p.get("evidence") or {}).get("landmarks") or []) if isinstance(x, dict)]
        out.append(_f(entity, f"parameter:{code('k', p['key'])[2:]}", p.get("value") if given else None, p.get("unit"),
                      "photo", uncertainty=unc,
                      status=[code("status", p.get("status")), code("reliability_class", p.get("reliability_class")),
                              code("laterality", p.get("laterality")), code("side_dependent", p.get("side_dependent")),
                              code("value_source", p.get("value_source"))],
                      verdicts=flag, evidence=evidence,
                      why=[code("status", p.get("status"))] + ([code("undetermined_reason", p["undetermined_reason"])]
                                                               if p.get("undetermined_reason") else [])))
    return out


# --------------------------------------------------------------------------------------------- dental-tmj-mri
TMJ_ASPECTS = {"disc_closed": ("category", "summary", "position_detail"),
               "disc_open": ("reduction",),
               "effusion": ("binary", "rdc_tmd", "larheim"),
               "osseous": ("djd_category",),
               "condyle_mobility": ("mobility", "condyle_translation_mm"),
               "direction": ("sagittal_component", "ml_component", "extent")}


def _tmj_evidence(items: Any) -> list[str]:
    """The module's own evidence of an aspect: its key slices (role and index), the image of each, its series."""
    out = []
    for e in items or []:
        if isinstance(e, dict):
            out += [code("key_slice", f"{e.get('slice_role')}:{e.get('slice_index')}"), code("image", e.get("image_ref")),
                    code("series", e.get("series_ref"))]
    return out


def _tmj(doc: dict) -> list[dict]:
    out = []
    provisional = [code("rules_provisional", p) for p in doc.get("rules_provisional_params") or []]
    for j in doc.get("joints") or []:
        if not isinstance(j, dict):
            continue
        joint = {"kind": "joint", "side": code("side", j.get("side"))[5:],
                 "side_confirmed": j.get("laterality_confirmed") is True}
        for aspect, fields in TMJ_ASPECTS.items():
            a = j.get(aspect) if isinstance(j.get(aspect), dict) else {}
            # the aspect's status, validation and review, the joint's own review, its reasons, and the provisional
            # parameters of the module's rules - with every value of it
            reasons = [code("reason", r) for r in a.get("reasons") or []]
            status = [code("status", a.get("status")), code("validation_status", a.get("validation_status")),
                      code("needs_review", a.get("needs_review")), code("joint.needs_review", j.get("needs_review"))] + \
                reasons + provisional
            given = a.get("status") == "assessed"   # not assessable, not implemented: no value, whatever is beside
            for field in fields:
                out.append(_f(joint, f"{aspect}:{field}", a.get(field) if given else None,
                              "mm" if field.endswith("_mm") else None, "mri", status=status,
                              why=[code("status", a.get("status"))] + reasons,
                              evidence=_tmj_evidence(a.get("evidence"))))
    return out


CT_ENVELOPE_LEVELS = ("cervical", "middle", "apical")
CT_PLANNER_POINTS = ("root", "apex", "axis", "center_of_resistance", "cej")
# the reasons dental-ct's fusion gives a tooth it leaves out of the scan-frame file (its fusion.export_scan_frame)
CT_FUSION_OWN = ("no_scan", "dependency:scan_registration", "dependency:scan_crown", "dependency:scan_numbering")
# the values of a tooth in dental-ct's planner files: a mark on one of them is that value's own, not the tooth's
CT_PLANNER_FILE_VALUES = ("axis", "apex", "apices", "crown_tip", "cej", "cej_method", "cej_status", "crest",
                          "center_of_resistance", "root_length_mm", "n_roots", "angulation_deg", "inclination_deg",
                          "envelope_mm", "files", "transform_cbct_to_scan", "boundary_estimated", "qa_flags")


def _ct_planner_scan(doc: dict) -> list[dict]:
    """Lens 2 (A-3, A-4): dental-ct's planner file in the frame of a scan, per tooth - whether its root (a mesh, by its
    sha256), its apex or apices, its axis, its centre of resistance and its CEJ are given, its root length and number
    of roots, and its envelope per side and level -, each with dental-ct's own marks on it and the tooth's limit of
    the registration it was carried with (`limited.registration`, its handedness) on every value. A point is said as
    given or not: its coordinates are the planner's input, not a value of a lens. dental-ct's marks on the tooth as a
    whole (a root boundary estimated, a number that contradicts its place, the registration's limit) go with every
    value of it. A tooth the file says is not assessed whole is one finding without a value."""
    out = []
    teeth = doc.get("teeth") if isinstance(doc.get("teeth"), dict) else {}
    # a tooth the file names only in its table of what it did not assess (`not_assessed["teeth.38"]`): said, with its
    # reasons - never a silence (H06)
    named_only = sorted({k.split(".", 1)[1] for k in (doc.get("not_assessed") or {})
                         if isinstance(k, str) and re.fullmatch(r"teeth\.[1-8][1-8]", k)} - set(teeth), key=int)
    for key in named_only:
        _, whole = _ct_marks(doc, ("teeth", key))
        # its fusion's own reasons (no scan of the jaw, no crown, no registration, the crown on another number) - any
        # other is the reason its analysis withholds the number (its planner export copies `not_assessed.numbering`):
        # said as such, so that no lens shows the tooth by that number (RC5A-01)
        own = (doc.get("not_assessed") or {}).get(f"teeth.{key}") or []
        numbering = [code("not_assessed.numbering", r) for r in (own if isinstance(own, list) else [own])
                     if r not in CT_FUSION_OWN]
        out.append(_f(_tooth(key, "dental-ct"), "tooth", None, None, "scan", status=numbering, why=whole))
    for key in _fdi_keys(teeth):
        t = teeth[key]
        tooth = _tooth(key, "dental-ct")
        base = ("teeth", key)
        _, whole = _ct_marks(doc, base)
        if whole or not isinstance(t, dict):
            out.append(_f(tooth, "tooth", None, None, "scan", why=whole or [code("tooth", None)]))
            continue
        # dental-ct's marks on the tooth as a whole - those of no value of its own: the limit of the registration it
        # was carried with (its handedness, a low confidence), a root boundary not taken from a CEJ found on the
        # enamel (R-FUS-02), a number that contradicts its place (P1-12) - said with every value of the tooth
        reg = [code(f"limited.{k}", r) for k, rs in sorted((t.get("limited") or {}).items())
               if k not in CT_PLANNER_FILE_VALUES for r in (rs if isinstance(rs, list) else [rs])] + \
            [code(f"not_assessed.{k}", r) for k, rs in sorted((t.get("not_assessed") or {}).items())
             if k not in CT_PLANNER_FILE_VALUES for r in (rs if isinstance(rs, list) else [rs])]
        for name in CT_PLANNER_POINTS:
            lim, na = _ct_marks(doc, base + (name,))
            # what the file holds there (`held`): a point - three numbers - or, for the root, its file's hash; anything
            # else there is the platform's refusal, never the module's null (RC5D-01)
            if name == "root":
                files = t.get("files") if isinstance(t.get("files"), dict) else {}
                held = (files.get("sha256") if isinstance(files.get("sha256"), dict) else {}).get("root")
                given = isinstance(held, str)
                ev = [code("root", held)] if given else []
                # where its boundary with the crown was taken (`cej_enamel`, or `estimated`: its own mark, R-FUS-02)
                lim = lim + [code("root_boundary", files.get("root_boundary"))]
            elif name == "apex":
                apices = t.get("apices")
                held = t.get("apex") if t.get("apex") is not None else (apices or None)
                given = _point(t.get("apex")) or (isinstance(apices, list) and bool(apices)
                                                   and all(_point(x) for x in apices))
                ev = []
                lim = lim + ([code("apices", len(apices))] if isinstance(apices, list) else [])
            else:
                held = t.get(name)
                given, ev = _point(held), []
            if name == "cej":
                lim = lim + [code("cej_status", t.get("cej_status")), code("cej_method", t.get("cej_method")),
                             code("boundary_estimated", t.get("boundary_estimated"))]
            malformed = not given and not na and held is not None
            f = _f(tooth, f"tooth:{name}", True if given and not na else None, None, "scan", status=lim + reg,
                   evidence=ev, why=na or [code(name, ("not_a_file" if name == "root" else "not_a_point")
                                                if malformed else None)])
            out.append(_refused(f) if malformed else f)
        for q, unit in (("root_length_mm", "mm"), ("n_roots", None)):
            lim, na = _ct_marks(doc, base + (q,))
            out.append(_f(tooth, f"tooth:{q}", None if na else t.get(q), unit, "scan", status=lim + reg, why=na,
                          numeric=unit is not None))
        for side in CT_SIDES:
            for level in CT_ENVELOPE_LEVELS:
                # the file gives the reasons of every level it does not assess in one list (`not_assessed.envelope_mm`)
                # beside the levels it gives (its planner export): a level that holds a number is given - dental-ct
                # writes one only with its margin approved and the tooth reviewed (its bone.envelope) -, a null one
                # says the list's reasons
                lim, na = _ct_marks(doc, base + ("envelope_mm",))
                v = ((t.get("envelope_mm") or {}).get(side) or {}).get(level)
                # a number is taken; anything else that is no number, the platform's refusal (Д-206; RC5D-01)
                out.append(_f(tooth, f"envelope:{side}:{level}", v, "mm", "scan", status=lim + reg,
                              why=[] if v is not None else (na or [code(f"envelope.{side}.{level}", None)]),
                              numeric=True))
    return out


EXTRACT = {("dental-ceph", "ceph_analysis"): _ceph, ("dental-ct", "cbct_analysis"): _ct,
           ("dental-ct", "cbct_planner_scan_frame"): _ct_planner_scan,
           ("dental-seg", "scan_segmentation"): _seg, ("dental-photo", "photo_analysis"): _photo,
           ("dental-tmj-mri", "tmj_findings"): _tmj}


def extract(module: str, kind: str, doc: dict) -> list[dict]:
    """The findings of one accepted result (its module's file, already read by its adapter); none for a kind no lens
    asks about yet. A verdict state it does not know raises `UnknownStatus`. Every code is screened (`_screen`)."""
    fn = EXTRACT.get((module, kind))
    found = fn(doc) if fn else []
    for f in found:
        f["source_status"] = [_screened_code(c) for c in f["source_status"]]
        f["evidence"] = [_screened_code(c) for c in f["evidence"]]
        for v in f["verdicts"]:
            v["codes"] = [_screened_code(c) for c in v["codes"]]
    return found


@lru_cache(maxsize=None)
def _finding_validator():
    import json

    from jsonschema import Draft202012Validator

    s = json.loads(resources.files("dentalcase").joinpath("schemas/case.schema.json").read_text(encoding="utf-8"))
    return Draft202012Validator({"$defs": s["$defs"], "$ref": "#/$defs/finding"})


def screened(f: dict) -> list[str]:
    """What of a finding could carry a date or a card: a code that is no `name=value`, or whose value the screen of
    notes refuses, and a line of a module's words it refuses (`redacted` stands in for one already screened) - the
    intake's screen (`problems`, whose answer refuses the file and is shown nowhere) and the stored document's
    parser's (case.py, which says so without repeating it) alike (RC5G-07)."""
    bad = [repr(s) for s in f["source_status"] + f["evidence"] + [c for v in f["verdicts"] for c in v["codes"]]
           if not isinstance(s, str) or "=" not in s or _screen(s.split("=", 1)[1])]
    if any(_screen(line) for v in f["verdicts"] for line in v["text"] if line != "redacted"):
        bad.append("words")
    return bad


def problems(module: str, kind: str, findings: list[dict]) -> list[str]:
    """What keeps a result's findings out of the case document - as the case's own parser would refuse them, here,
    before the case is built: a finding its schema refuses (a name, a state, a tooth number, a value), a quantity the
    contract does not name, another frame than the kind's, a tooth outside its module's namespace, a code whose value
    could be a date or a card, a number that is not finite."""
    bad = []
    frame = (families().get((module, kind)) or {}).get("frame")
    for i, f in enumerate(findings):
        shaped = {k: v for k, v in copy.deepcopy(f).items() if k != "_nulls"}
        shaped.update(finding_id="f1", result_id=f"{module}:1")
        bad += [f"{i}: {e.message[:120]}" for e in _finding_validator().iter_errors(shaped)]
        if not named(module, kind, f["quantity"]):
            bad.append(f"{i}: quantity {f['quantity']} not in the contract")
        if f["frame"] != frame:
            bad.append(f"{i}: frame {f['frame']}")
        if f["entity"].get("kind") in ("tooth", "tooth_pair") and f["entity"].get("namespace") != module:
            bad.append(f"{i}: a tooth outside its module's namespace")
        if f["entity"].get("kind") == "tooth_pair" and not ("fdi" in f["entity"] and "fdi2" in f["entity"]):
            bad.append(f"{i}: a pair of teeth without both its numbers")
        if f["entity"].get("kind") == "tooth_pair" and f["entity"].get("fdi") == f["entity"].get("fdi2"):
            bad.append(f"{i}: a pair of one tooth twice")
        if f["entity"].get("kind") != "tooth_pair" and "fdi2" in f["entity"]:
            bad.append(f"{i}: a second tooth number on what is no pair of teeth")
        bad += [f"{i}: {x}" for x in screened(f)]
        if not value_ok(module, kind, f["quantity"], f["value"], f["unit"]):
            # a number that is not finite, or a text the platform does not take: a category the screen of notes
            # refuses, a value its contract does not list (the breakage run of phase 5: one check, not two)
            bad.append(f"{i}: value {f['value']!r}")
    return bad
