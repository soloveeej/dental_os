"""The lenses (brief 6; phase 5, `docs/phase5.md`, sections 2-4 and 8; decisions Д-142…Д-146).

A lens is a view of the stored case document: its specification (`lenses/<id>.yaml`) names its questions, the findings
that answer each (module, result kind, quantity patterns of `findings.yaml`), the modality they come from and what
else stops them, and the scene's layers it looks at; `view(doc, lens_id)` gives its three parts - for each question
the findings seen or why it is not assessed, and the draft problems. A lens reads the case document alone (no module
file, no parameter, no network), writes nothing and is never stored in the case: it cannot change the model. It
measures nothing and compares nothing with a number of its own (PLT-H17). An error in one lens is caught here and said
as that lens's failure.

What every question keeps, whatever its specification says: a result an unresolved contradiction withholds, or its
module blocks whole, gives nothing; a tooth is shown by its number only with the declarations of its study (П-6,
П-11) and never by a number dental-ct withholds (its rule 3.6); an occlusal value only from a study declared in
habitual occlusion (brief 5.3, H15); a value a module did not give is named with its reasons (H06).
"""
from __future__ import annotations

import fnmatch
from functools import lru_cache
from importlib import resources

import yaml

from .. import registration

LENS_IDS = ("orthodontics",)
# why a question (or a part of it) has no finding: a closed list (Д-142)
# (`data_missing`: no study of the modality; `no_result`: a study of it holds no result of the kind - its module has not
# run on it, waits to run again after a change of what it ran from, or its step stopped: the case document does not
# say which, the run's own state does)
REASONS = ("data_missing", "no_result", "module_refused", "module_blocked", "module_cannot", "value_not_taken",
           "result_withheld", "awaiting_clinician", "mandible_state_not_habitual", "not_in_v1", "norm_not_verified")
HABITUAL = "habitual_occlusion"
INVENTORY_KINDS = ("scan_segmentation", "cbct_analysis")
# Д-143, source 1: a module's verdict that its module enables with approved thresholds, as that module's contract says
# it - dental-ct enables a verdict only when every parameter it rests on is approved (its analysis/status.py, params
# `verdict`); dental-ceph's interpretation rule, enabled with its z threshold confirmed. Nothing else enters: a
# disabled verdict, a state the platform does not know, a norm comparison (a deviation from a norm the user verified
# is source 2, the norm register of phase 6), the photo module's flag (its norms are not the user's verified ones).
APPROVED = {"dental-ct": lambda v: v["state"] == "enabled",
            "dental-ceph": lambda v: v["name"] != "norm" and v["state"] == "enabled"
            and "z_threshold_confirmed=true" in v["codes"]}


@lru_cache(maxsize=None)
def spec(lens_id: str) -> dict:
    if lens_id not in LENS_IDS:
        raise KeyError(lens_id)
    return yaml.safe_load(resources.files("dentalcase").joinpath(f"lenses/{lens_id}.yaml").read_text(encoding="utf-8"))


def question_ids(lens_id: str) -> tuple[str, ...]:
    return tuple(q["id"] for q in spec(lens_id)["questions"])


def _sources(q: dict) -> list[dict]:
    return q.get("sources") or [{"modality": m, "module": mod, "kind": k} for m, mod, k in (
        ("intraoral_scan", "dental-seg", "scan_segmentation"), ("cbct", "dental-ct", "cbct_analysis"))]


def question_results(doc: dict, lens_id: str, qid: str) -> list[str]:
    """The accepted results a question of the lens rests on - of the modules, kinds and modalities its sources name
    (the inventory: every scan's and CBCT analysis's): the basis of the clinician's entry on it (`review`), whatever
    the lens shows of them now."""
    srcs = _sources(next(x for x in spec(lens_id)["questions"] if x["id"] == qid))
    keys = {s["study_key"]: s["modality"] for s in doc["studies"]}
    return sorted(r["result_id"] for r in doc["module_results"] if r["accepted"] and any(
        r["module"] == x["module"] and r["kind"] == x["kind"] and keys.get(r["study_key"]) == x["modality"]
        for x in srcs))


def view(doc: dict, lens_id: str) -> dict:
    """The lens on the case document, or its failure: `{"lens", "state": "lens_failed", "error"}` - the error's class
    alone (no message, no path); nothing else is touched."""
    try:
        return _view(doc, spec(lens_id))
    except Exception as e:                       # noqa: BLE001 - a lens's error is its own (brief 6)
        return {"lens": lens_id, "state": "lens_failed", "error": type(e).__name__}


def views(doc: dict) -> list[dict]:
    return [view(doc, i) for i in LENS_IDS]


def _view(doc: dict, s: dict) -> dict:
    ctx = _context(doc)
    questions = [_inventory(doc, ctx, q) if q.get("inventory") else _answer(doc, ctx, q) for q in s["questions"]]
    used = sorted({i for x in questions for i in x["results"]})
    return {"lens": s["id"], "state": "shown", "spec_version": s["version"], "case_id": doc["case_id"],
            "case_version": doc["case_version"], "layers": list(s["layers"]), "questions": questions,
            "studies": _studies(ctx, used), "problems": _problems(doc, ctx, s, questions)}


def _studies(ctx: dict, used: list[str]) -> dict:
    """Each study whose results the lens shows: its place in time (brief 4.4; H04) - its day from the anchor, or none
    (undated: the module writes no day, the clinician declared none; or withheld by a contradiction on its date, then
    not said) -, its mandible state as declared (brief 5.3) and its links to the avatar - each with its level and its
    reasons, as the scene has them (brief 5.5: the link level of every finding; a scan's per jaw). Every study is shown
    with them: the lens shows the findings of every study, each with its own day, never one as the patient's present."""
    out = {}
    for rid in used:
        key = ctx["by_id"][rid]["study_key"]
        study = ctx["studies"][key]
        day = study["days_from_anchor"]
        state = "withheld" if key in ctx["date_withheld"] else "undated" if day is None else "dated"
        out[key] = {"modality": study["modality"], "date": state, "days_from_anchor": day if state == "dated" else None,
                    "mandible_state": study["mandible_state"],
                    "links": [{"link_id": x["link_id"], "level": x["level"], "reasons": list(x["reasons"])}
                              for x in ctx["links"] if x.get("study_key") == key]}
    return out


def _context(doc: dict) -> dict:
    by_id = {r["result_id"]: r for r in doc["module_results"]}
    on_result: dict = {}
    for c in doc["contradictions"]:
        if not c["resolved"] and c["withholds"] in ("result", "numbers"):
            for src in c["sources"]:
                on_result.setdefault(src, []).append(c["contradiction_id"])
    return {"by_id": by_id, "withheld": registration.withheld_results(doc), "on_result": on_result,
            "studies": {s["study_key"]: s for s in doc["studies"]},
            "date_withheld": registration._date_withheld(doc),     # (П-17: the scene's own rule)
            "index": {f["finding_id"]: n for n, f in enumerate(doc["findings"])},
            "links": doc["links"], "findings": {}, "approved": False}


def _findings_of(doc: dict, ctx: dict, rid: str) -> list[dict]:
    if rid not in ctx["findings"]:
        ctx["findings"][rid] = [f for f in doc["findings"] if f["result_id"] == rid]
    return ctx["findings"][rid]


def _matches(f: dict, src: dict) -> bool:
    if not any(fnmatch.fnmatchcase(f["quantity"], p) for p in src["patterns"]):
        return False
    group = src.get("group")
    return group is None or not f["quantity"].startswith("measurement:") or f"group={group}" in f["source_status"]


def _reason(reason: str, *codes: str, study: str | None = None, findings: list[str] | None = None,
            held: int | None = None) -> dict:
    """A reason with its codes, its study; the findings it concerns where the page may show them (values a module did
    not give or the platform did not take: no value, the module's reasons), or `held`, the count of the values it holds
    back - never their ids: a value held back is shown nowhere, not even as «not given» (the re-check of phase 5,
    RC5-01)."""
    assert reason in REASONS, reason
    out = {"reason": reason, "codes": list(codes)}
    if study is not None:
        out["study_key"] = study
    if findings is not None:
        out["findings"] = findings
    if held is not None:
        out["held"] = held
    return out


def _null_reason(doc: dict, ctx: dict, f: dict) -> str | None:
    return doc["null_reasons"].get(f"/findings/{ctx['index'][f['finding_id']]}/value", {}).get("reason")


def _null_codes(doc: dict, ctx: dict, fs: list[dict]) -> list[str]:
    return sorted({c for f in fs for c in doc["null_reasons"].get(
        f"/findings/{ctx['index'][f['finding_id']]}/value", {}).get("codes", [])})


def _answer(doc: dict, ctx: dict, q: dict) -> dict:
    seen, reasons, blocks, used, verdicts = [], [], [], [], []
    for src in q["sources"]:
        keys = [k for k, s in ctx["studies"].items() if s["modality"] == src["modality"]]
        if not keys:
            reasons.append(_reason("data_missing", f"modality={src['modality']}"))
            continue
        if src.get("not_in_v1"):
            reasons += [_reason("not_in_v1", src["not_in_v1"], study=k) for k in keys]
            continue
        for k in keys:
            study = ctx["studies"][k]
            results = [ctx["by_id"][i] for i in study["result_ids"] if ctx["by_id"][i]["module"] == src["module"]]
            good = [r for r in results if r["accepted"] and r["kind"] == src["kind"]]
            if not good:
                # a refused file of the kind asked, or of no kind the platform could read (another kind's refusal
                # is no reason here)
                refused = [r for r in results if not r["accepted"] and r["kind"] in (src["kind"], None)]
                why = [f"{r['result_id']}:{r['rejection']['code']}" for r in refused]
                reasons.append(_reason("module_refused", *why, study=k) if refused else
                               _reason("no_result", f"result={src['kind']}", study=k))
                continue
            # whether the lens holds a verdict its module enables with approved thresholds - shown, or held back
            # below with its value or its whole result: «немає затверджених правил» only where there is none (RC5-09)
            rule = APPROVED.get(src["module"])
            if rule is not None and any(rule(v) for r in good for f in _findings_of(doc, ctx, r["result_id"])
                                        if _matches(f, src) for v in f["verdicts"]):
                ctx["approved"] = True
            undeclared = registration.undeclared(doc, [k])
            if src.get("needs_declarations") and undeclared:
                reasons.append(_reason("awaiting_clinician", *undeclared, study=k))
                continue
            for r in good:
                rid = r["result_id"]
                if rid in ctx["withheld"]:
                    why = [f"contradiction={c}" for c in ctx["on_result"].get(rid, [])]
                    reasons.append(_reason("result_withheld", *why, study=k))
                    continue
                if r["whole_result_blocked"]:
                    reasons.append(_reason("module_blocked", *(r["module_blocks"] or []), study=k))
                    continue
                used.append(rid)
                blocks += [f"{rid}:{b}" for b in r["module_blocks"] or []]
                fs = matched = [f for f in _findings_of(doc, ctx, rid) if _matches(f, src)]
                # a tooth by its number only with the declarations of its study (П-6, П-11; brief 4.6), whatever
                # module numbered it
                teeth = [f for f in fs if f["entity"]["kind"] == "tooth"]
                if teeth and undeclared:
                    reasons.append(_reason("awaiting_clinician", *undeclared, study=k, held=len(teeth)))
                    fs = [f for f in fs if f["entity"]["kind"] != "tooth"]
                # never by a number dental-ct withholds or limits (its rule 3.6)
                held = set((r["observations"] or {}).get("numbering_withheld") or []) \
                    if r["module"] == "dental-ct" else set()
                gone = [f for f in fs if f["entity"]["kind"] == "tooth" and f["entity"]["fdi"] in held]
                if gone:
                    reasons.append(_reason("module_blocked", *(f"numbering_withheld={t}" for t in sorted(held)),
                                           study=k, held=len(gone)))
                    fs = [f for f in fs if f not in gone]
                # an occlusal value only from a study declared in habitual occlusion (brief 5.3, H15)
                occlusal = [f for f in fs if any(fnmatch.fnmatchcase(f["quantity"], p) for p in src.get("occlusal", ()))]
                if occlusal and study["mandible_state"] != HABITUAL:
                    reasons.append(_reason("mandible_state_not_habitual", f"mandible_state={study['mandible_state']}",
                                           study=k, held=len(occlusal)))
                    fs = [f for f in fs if f not in occlusal]
                given = [f for f in fs if f["value"] is not None]
                seen += [f["finding_id"] for f in given]
                # the module's own verdicts on them, as they stand - a disabled one says what it waits for
                verdicts += [f["finding_id"] for f in fs if f["verdicts"]]
                # what it did not give - each finding without a value, with the module's own reasons - is not
                # assessed, beside the values it gave (H06, H13: no part of a question left out in silence)
                none = [f for f in fs if f["value"] is None]
                # a value the module gave that the platform did not take is the platform's, never the module's (Д-173)
                refused = [f for f in none if _null_reason(doc, ctx, f) == "value_not_taken"]
                none = [f for f in none if f not in refused]
                if refused:
                    reasons.append(_reason("value_not_taken", *_null_codes(doc, ctx, refused), study=k,
                                           findings=[f["finding_id"] for f in refused]))
                if none or not matched:
                    codes = _null_codes(doc, ctx, none)
                    reasons.append(_reason("module_cannot", *(codes or (["not_provided_by_module"] if none else
                                                                       ["no_finding"])), study=k,
                                           findings=[f["finding_id"] for f in none]))
    state = "seen" if seen and not reasons else "partly_seen" if seen else "not_assessed"
    return {"id": q["id"], "term": q["term"], "state": state, "findings": seen, "verdicts": verdicts,
            "not_assessed": reasons, "results": used, "module_blocks": sorted(set(blocks))}


def _inventory(doc: dict, ctx: dict, q: dict) -> dict:
    """O-16 (Д-145): each result's own teeth, in its module's numbering - present, said missing or absent by its
    module (dental-ct's inventory), or given without a number (dental-seg's supernumerary tooth, dental-ct's teeth left
    unnumbered) -, each with the registrations that placed it (the tooth map, phase 2) and their identity, side and
    link level: no row joins two modules by a number alone (brief 5.2). A result an unresolved contradiction withholds or
    its module blocks whole gives no tooth; a study's teeth wait for its declarations (П-6, П-11); a number dental-ct
    withholds is not listed (its rule 3.6), nor a tooth it says is missing or absent in a quadrant where it withholds a
    number - it assesses the numbering per segment (its `qa.dentition.segments`), and such an absence rests on the
    numbering of that segment (Д-168); a jaw whose missing teeth dental-ct does not assess is said (H06), and so are a
    jaw dental-seg says has no tooth, the results' partial blocks and the unresolved contradictions on teeth, in the
    case's order. Each value held back is counted on its reason, never shown. Nothing renumbered, no absence read from a
    tooth a result lacks."""
    rows, reasons, used, not_assessed, blocks = [], [], [], [], []
    regs = {g["registration_id"]: g for g in doc["registrations"]}
    tooth_map = {e["fdi"]: e for e in doc["tooth_map"]}
    studies = [k for k, s in ctx["studies"].items() if s["modality"] in ("intraoral_scan", "cbct")]
    if not studies:
        reasons.append(_reason("data_missing", "modality=intraoral_scan", "modality=cbct"))
    # a scan or CBCT study without a result that lists its teeth says why (its result refused, or none in the case)
    for k in studies:
        results = [ctx["by_id"][i] for i in ctx["studies"][k]["result_ids"]
                   if ctx["by_id"][i]["kind"] in INVENTORY_KINDS + (None,)]
        if any(r["accepted"] for r in results):
            continue
        kind = "scan_segmentation" if ctx["studies"][k]["modality"] == "intraoral_scan" else "cbct_analysis"
        refused = [f"{r['result_id']}:{r['rejection']['code']}" for r in results if not r["accepted"]]
        reasons.append(_reason("module_refused", *refused, study=k) if refused else
                       _reason("no_result", f"result={kind}", study=k))
    for r in doc["module_results"]:
        if not r["accepted"] or r["kind"] not in INVENTORY_KINDS:
            continue
        rid, k = r["result_id"], r["study_key"]
        if rid in ctx["withheld"]:
            reasons.append(_reason("result_withheld", *(f"contradiction={c}" for c in ctx["on_result"].get(rid, [])),
                                   study=k))
            continue
        if r["whole_result_blocked"]:
            reasons.append(_reason("module_blocked", *(r["module_blocks"] or []), study=k))
            continue
        undeclared = registration.undeclared(doc, [k])
        if undeclared:
            reasons.append(_reason("awaiting_clinician", *undeclared, study=k))
            continue
        used.append(rid)
        blocks += [f"{rid}:{b}" for b in r["module_blocks"] or []]
        obs = r["observations"] or {}
        held = set(obs.get("numbering_withheld") or []) if r["module"] == "dental-ct" else set()
        held_segments = {_quadrant(t) for t in held}
        n_held = len(set(obs.get("teeth") or []) & held)

        def placed(fdi: int) -> list[dict]:
            out = []
            for x in (tooth_map.get(fdi) or {}).get("registrations") or []:
                g = regs.get(x["registration_id"])
                if x["state"] == "placed" and g is not None and \
                        rid in (g["result_id"], *(g.get("pairing") or {}).values()):
                    out.append({"registration_id": g["registration_id"], "identity": g["identity"], "side": g["side"],
                                "level": g["level"]})
            return out

        for t in sorted(set(obs.get("teeth") or []) - held):
            rows.append({"result_id": rid, "fdi": t, "state": "present", "placed": placed(t), "codes": []})
        for f in _findings_of(doc, ctx, rid):
            if f["quantity"] in ("inventory:missing", "inventory:third_molar_absent") and f["value"] is True:
                if f["entity"]["fdi"] in held or _quadrant(f["entity"]["fdi"]) in held_segments:
                    n_held += 1
                    continue
                rows.append({"result_id": rid, "fdi": f["entity"]["fdi"], "state": f["quantity"].split(":")[1],
                             "placed": [], "codes": []})
            elif f["quantity"] in ("tooth:unnumbered", "inventory:unnumbered_teeth_left"):
                rows.append({"result_id": rid, "fdi": None, "state": "unnumbered", "placed": [],
                             "codes": list(f["source_status"])})
            elif f["quantity"] == "edentulous:state" and f["value"] == "complete":
                # a jaw dental-seg says has no tooth: said, never a silence
                rows.append({"result_id": rid, "fdi": None, "state": "edentulous", "placed": [],
                             "codes": [f"jaw={f['entity'].get('jaw')}", "edentulous.state=complete"]})
        if held:
            reasons.append(_reason("module_blocked", *(f"numbering_withheld={t}" for t in sorted(held)), study=k,
                                   held=n_held or None))
        for jaw, codes in sorted((obs.get("missing_not_assessed") or {}).items()):
            not_assessed.append({"result_id": rid, "jaw": jaw, "codes": list(codes)})
            reasons.append(_reason("module_cannot", *codes, study=k))
    contradictions = [c["contradiction_id"] for c in doc["contradictions"]
                      if c["topic"] in ("tooth_presence", "tooth_numbering") and not c["resolved"]]
    state = "seen" if rows and not reasons else "partly_seen" if rows else "not_assessed"
    if not rows and not reasons:
        reasons.append(_reason("module_cannot", "no_finding"))
    return {"id": q["id"], "term": q["term"], "state": state, "findings": [], "verdicts": [], "not_assessed": reasons,
            "results": sorted(used), "module_blocks": sorted(set(blocks)),
            "inventory": {"teeth": rows, "missing_not_assessed": not_assessed, "contradictions": contradictions}}


def _quadrant(fdi: int) -> int:
    """The quadrant of an FDI number - dental-ct's segment (upper right 1 and 5, upper left 2 and 6, lower left 3 and
    7, lower right 4 and 8)."""
    return (fdi // 10 - 1) % 4 + 1


def _problems(doc: dict, ctx: dict, s: dict, questions: list[dict]) -> dict:
    """Д-143: (1) a module's verdict its module enables with approved thresholds (`APPROVED`), on a finding the lens
    shows; (2) a deviation from a norm the user verified (the register of phase 6: none yet); (3) the clinician's own
    entries, each with its state (`stale` when the results its question rests on changed since) and the
    contradictions that withhold any of those results (brief 5.6: what rests on them waits). `rules` says whether any
    module verdict of the results the lens's sources hold is so enabled, shown or held back (`approved`, whatever its
    result: Д-170); `none_approved` - «немає затверджених правил» - otherwise; `approved_shown` counts those shown. A
    condition enters the list only with a result that holds - true, a list with items -, never one its module gives as
    false, empty or not at all; a classification (a class, a depth) whatever its value (Д-166)."""
    by_id = {f["finding_id"]: f for f in doc["findings"]}
    items, shown = [], 0
    for q in questions:
        for fid in dict.fromkeys(q["findings"] + q["verdicts"]):
            f = by_id[fid]
            rule = APPROVED.get(ctx["by_id"][f["result_id"]]["module"])
            for v in f["verdicts"]:
                if rule is not None and rule(v):
                    shown += 1
                    # a verdict names its module's own condition: true or a list with items is the module saying it
                    # holds - an item; false, an empty list or no result is the module saying it does not, or giving
                    # nothing - no item, the finding stays in its question. A classification (a class, a depth, a
                    # relation) has no such sense: it enters whatever its value - the platform judges no class
                    # (Д-166)
                    if f["value"] is not None and f["value"] is not False:
                        items.append({"source": "module_verdict", "question": q["id"], "finding_id": fid,
                                      "verdict": v["name"], "state": v["state"]})
    for d in doc["review"]["decisions"]:
        if d["kind"] != "lens_entry" or d["subject"]["lens"] != s["id"]:
            continue
        rests = question_results(doc, s["id"], d["subject"]["question"])
        items.append({"source": "clinician", "decision_id": d["decision_id"], "question": d["subject"]["question"],
                      "note": d["note"], "by": d["by"], "state": d["state"],
                      "withheld": sorted({c for rid in rests if rid in ctx["withheld"] for c in ctx["on_result"].get(rid, [])}),
                      "blocked": sorted(rid for rid in rests if ctx["by_id"][rid]["whole_result_blocked"])})
    # `approved`: some verdict of the lens's questions is so enabled - shown, or held back with its value (then the
    # page says so: `approved_shown` counts the shown ones)
    return {"rules": "approved" if ctx["approved"] else "none_approved", "approved_shown": shown, "items": items}
