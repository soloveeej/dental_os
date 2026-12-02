"""One coordinate system for a case: its frames, the transforms between them, their checks and link levels, the
identity, side and time cross-checks, and the tooth map (phase 2; brief 5.2-5.6; docs/phase2.md, sections 1-9).

What is observed and what is derived:

- `observe()` (the builder: it reads the files) makes a **registration** per fusion result of dental-ct and per jaw
  in it: what the module wrote (`module_values`, `teeth`), the results it pairs with - found by content, never by
  name: the CBCT analysis of the same volume, labels and module version, the scan-frame file of the same scan
  inputs, the dental-seg result whose sha256 dental-ct recorded for the jaw - the files the platform gave the module,
  and the platform's own arithmetic on dental-ct's numbers. A registration whose jaw registered and whose scan is in
  the case gives an **edge** (`transforms`): the module's matrix as written.
- `contradictions()` reads only what was observed (the builder finds them before anything is derived).
- `derive()` (the builder and the parser) gives everything else from the document, the declarations, its
  contradictions and the parameters: each tooth's state, the checks of every registration, its identity and side
  outcomes, its marks and its level; the cycles of the graph; the frames of the case with the patient frame; the link
  of every dataset to the avatar; and the tooth map. The parser derives them again and refuses a document whose
  derived parts differ: a level is never an input.

Nothing here corrects a module: a side, a number or a fit is the module's, and the platform only says whether the
checks of its links hold. Every number a check needs is a parameter (`params.yaml`); unset, its check is
`not_assessed` with `param_not_set`, never `passed`. A signal the platform cannot read fails closed (decision Р-14:
a false merge is worse than an unnecessary refusal).

Phase 4 adds the face scan (`faces.py`): dental-face's registrations of a face scan with the upper jaw's scan and
with another face scan are observed and derived there; here their edges join the graph (each with its scale), their
frames the register, and each face study gets its link - through the upper jaw's scan, never past a scan whose own
jaw is not placed.
"""
from __future__ import annotations

import math

from . import faces as FACES
from . import frames as FR
from . import review as REV
from . import vocab

BODY = {"upper": "cranium", "lower": "mandible"}     # brief 5.3: the maxilla moves with the cranium
JAWS = ("upper", "lower")
CHECKS = vocab.REGISTRATION_CHECKS
REVIEWED = ("labeled", "reviewed")            # dental-seg: human labels (dental-ct's REVIEWED_STATUSES)
UNREVIEWED = ("auto", "draft")
MIN_COMMON_TEETH = 3          # dental-ct's own minimum for a rigid fit by numbers (fusion.initial_by_fdi)
CROWN_FIT = "crown_fit"
MOVED = "moved"
# what a contradiction withholds that stops the link of the results it names (a date is the time check's)
STOPS_LINK = ("result", "numbers", "link")


def jaw_of(fdi: int) -> str:
    return "upper" if fdi // 10 in (1, 2, 5, 6) else "lower"


def segment_of(fdi: int) -> str:
    """The quadrant of a tooth in dental-ct's words (qa.dentition.segment_of: `upper_right` for 1x and 5x)."""
    return jaw_of(fdi) + "_" + ("right" if fdi // 10 in (1, 4, 5, 8) else "left")


# ------------------------------------------------------------------------------------------------- observation
def _same_volume(a: dict, b: dict) -> bool:
    """Two dental-ct results of one volume, one label map and one module version (their own provenance)."""
    oa, ob = a["observations"] or {}, b["observations"] or {}
    return bool(oa.get("image_sha256")) and oa.get("image_sha256") == ob.get("image_sha256") \
        and oa.get("labels_sha256") == ob.get("labels_sha256") and a["module_version"] == b["module_version"]


def _one(candidates: list[dict]):
    """(result, why not): the one candidate; several with the same bytes are one; else none, with the count."""
    if not candidates:
        return None, "candidates=0"
    if len({c["sha256"] for c in candidates}) == 1:
        return sorted(candidates, key=lambda c: c["result_id"])[0], None
    return None, f"candidates={len(candidates)}"


def _arithmetic(jaw: dict, scan_frame: dict, lps: dict, name: str) -> dict:
    """The platform's arithmetic on dental-ct's numbers for one jaw: every tooth of the jaw the scan-frame file holds
    must be a tooth of the fusion; the file's `transform_cbct_to_scan` composed with the transform dental-ct carried
    the tooth by (the tooth's own `tooth_transform_scan_to_cbct`, else the jaw's, as fusion.export_scan_frame does)
    must give the identity; its inverse must carry each of the planner's CBCT points onto the point the scan-frame
    file wrote. Returns the teeth it checked, the worst errors and the problems."""
    problems, worst_point, worst_rot, worst_t, checked = [], 0.0, 0.0, 0.0, []
    teeth = {f: t for f, t in scan_frame["teeth"].items() if jaw_of(f) == name}
    for f, st in sorted(teeth.items()):
        ft = jaw["teeth"].get(f)
        if ft is None:
            problems.append(f"tooth={f}:not_in_fusion")
            continue
        T = ft["transform"] if ft["transform"] is not None else jaw["transform"]
        P = FR.compose(st["transform_cbct_to_scan"], T)
        worst_rot = max(worst_rot, max(abs(P[i][j] - (1.0 if i == j else 0.0)) for i in range(3) for j in range(3)))
        worst_t = max(worst_t, max(abs(P[i][3]) for i in range(3)))
        inv = FR.inverse(T)
        pts = (lps["teeth"].get(f) or {}).get("points") or {}
        for point, p in sorted(st["points"].items()):
            if point not in pts:
                problems.append(f"tooth={f}:{point}:not_in_planner")
                continue
            worst_point = max(worst_point, math.dist(FR.apply(inv, pts[point]), p))
        checked.append(f)
    if worst_rot > FR.TOL:
        problems.append("round_trip_rotation")
    if worst_t > FR.POINT_TOL_MM:
        problems.append("round_trip_translation")
    if worst_point > FR.POINT_TOL_MM:
        problems.append("points")
    return {"teeth_checked": checked, "worst_point_mm": round(worst_point, 6),
            "worst_round_trip_rotation": round(worst_rot, 9), "worst_round_trip_translation_mm": round(worst_t, 6),
            "problems": problems}


def observe(results: list[dict], geometry: dict) -> tuple[list[dict], list[dict], list[dict], list[dict]]:
    """(registrations, transforms, their nulls, the transforms' nulls) of the case. `results`: the module results as
    the builder made them (accepted ones carry `observations` and `given`); `geometry`: result id -> what the adapter
    read of the geometry of a dental-ct fusion, scan-frame or planner file. Nulls: one dict per record, field path
    (relative to the record) -> {"reason", "codes"}."""
    acc = [r for r in results if r["accepted"]]
    kind = lambda k: [r for r in acc if r["kind"] == k]  # noqa: E731
    seg_by_sha: dict = {}
    for r in kind("scan_segmentation"):
        seg_by_sha.setdefault(r["sha256"], []).append(r)
    regs, edges, nulls, edge_nulls = [], [], [], []
    for f in kind("cbct_fusion"):
        g = geometry.get(f["result_id"])
        if g is None:
            continue
        same = lambda k: [r for r in kind(k) if r["study_key"] == f["study_key"] and _same_volume(r, f)]  # noqa
        analysis, why_a = _one(same("cbct_analysis"))
        # an LPS planner file with no points (dental-ct's `status: not_assessable` export) is no planner to check by
        lps_all = same("cbct_planner_lps")
        lps, why_l = _one([r for r in lps_all if r["result_id"] in geometry])
        if lps is None and why_l == "candidates=0" and lps_all:
            why_l = "planner_without_points"
        frames_ = [r for r in same("cbct_planner_scan_frame")
                   if geometry.get(r["result_id"], {}).get("scan_inputs") == g["scan_inputs_files"]]
        scan_frame, why_s = _one(frames_)
        sf = geometry[scan_frame["result_id"]] if scan_frame else None
        given = {"scan_mesh": sorted(x["sha256"] for x in f["given"] if x["role"] == "scan_mesh"),
                 "scan_document": sorted(x["sha256"] for x in f["given"] if x["role"] == "scan_document")}
        for jaw in JAWS:
            j = g["jaws"].get(jaw)
            if j is None:
                continue
            rid = f"{f['result_id']}:{jaw}"
            n: dict = {}
            docs = [(e, d) for e in g["scan_inputs"] for d in e["documents"] if d["jaw"] == jaw]
            entry, document = (docs[0] if len(docs) == 1 else (None, None))
            if document is None:
                n["module_values/document"] = {"reason": "data_missing", "codes": [f"documents={len(docs)}"]}
            elif document["status"] is None:
                n["module_values/document/status"] = {"reason": "not_provided_by_module"}
            seg, why_g = (None, "documents=0") if document is None else _one(seg_by_sha.get(document["sha256"], []))
            if seg is not None and seg["observations"].get("jaw") != jaw:
                seg, why_g = None, "document_of_another_jaw"
            pairing = {"scan_result": seg["result_id"] if seg else None,
                       "cbct_result": analysis["result_id"] if analysis else None,
                       "scan_frame_result": scan_frame["result_id"] if scan_frame else None,
                       "lps_planner_result": lps["result_id"] if lps else None}
            for key, why in (("scan_result", why_g), ("cbct_result", why_a), ("scan_frame_result", why_s),
                             ("lps_planner_result", why_l)):
                if pairing[key] is None:
                    n[f"pairing/{key}"] = {"reason": "data_missing", "codes": [why]}
            registered = not j["error"]
            mv = {"registered": registered, "common_teeth": j["common_teeth"], "scan_teeth": j["scan_teeth"],
                  "cbct_teeth": j["cbct_teeth"], "numbering_disagreements": j["numbering_disagreements"],
                  # dental-ct's quadrants whose numbers it does not assess (its rule 3.6 with a sign): the jaw's
                  "withheld_segments": [s for s in g["withheld_segments"] if s.startswith(jaw + "_")],
                  "crown_fit_median_mm": j["crown_fit_median_mm"], "crown_fit_p95_mm": j["crown_fit_p95_mm"],
                  "handedness": (j["handedness"] or {}).get("state"),
                  "possibly_mirrored": bool((j["handedness"] or {}).get("possibly_mirrored")),
                  "dental_seg_flag": bool((j["handedness"] or {}).get("dental_seg_flag")),
                  "document": None if document is None else {"sha256": document["sha256"],
                                                             "status": document["status"]},
                  # dental-seg's own sign of a mirrored scan on this jaw, as dental-ct attributes it (its
                  # _seg_flags_jaw): a document of the jaw flagged it, or a flagged one that names no jaw; a warning
                  # of the scan path no document carries is attributed to no jaw in particular - so to every jaw
                  "seg_possibly_mirrored": bool(entry) and (
                      any(d["seg_possibly_mirrored"] and d["jaw"] in (jaw, None) for d in entry["documents"])
                      or ("seg_possibly_mirrored" in entry["warnings"]
                          and not any(d["seg_possibly_mirrored"] for d in entry["documents"]))),
                  "scan_warnings": sorted(entry["warnings"]) if entry else [],
                  "scan_files_sha256": sorted(entry["files_sha256"]) if entry else [],
                  "scan_documents_sha256": sorted(d["sha256"] for d in entry["documents"]) if entry else [],
                  "given_scan_meshes_sha256": given["scan_mesh"],
                  "given_scan_documents_sha256": given["scan_document"],
                  "arithmetic": None}
            for name in ("crown_fit_median_mm", "crown_fit_p95_mm", "handedness"):
                if mv[name] is None:
                    n[f"module_values/{name}"] = {"reason": "not_applicable" if not registered
                                                  else "not_provided_by_module"}
            if registered and sf is not None and lps is not None:
                mv["arithmetic"] = _arithmetic(j, sf, geometry[lps["result_id"]], jaw)
            else:
                n["module_values/arithmetic"] = {
                    "reason": "not_applicable" if not registered else "data_missing",
                    "codes": [c for c, miss in (("scan_frame_result", scan_frame is None),
                                                ("lps_planner_result", lps is None)) if miss]}
            teeth = []
            for k, (fdi, t) in enumerate(sorted(j["teeth"].items())):
                # what dental-ct limits of the tooth's registration in the scan's frame (low confidence, a mirror
                # it could not exclude ...): none for a tooth its scan-frame file does not hold
                limited = sf["teeth"][fdi]["limited_registration"] if sf is not None and fdi in sf["teeth"] else None
                rec = {"fdi": fdi, "in_cbct": t["in_cbct"], "transform": t["transform"], "moved_mm": t["moved_mm"],
                       "rotated_deg": t["rotated_deg"], "residual_median_mm": t["residual_median_mm"],
                       "flags": t["flags"], "cbct_tooth": t["cbct_tooth"], "limited": limited}
                for name in ("transform", "moved_mm", "rotated_deg", "residual_median_mm", "cbct_tooth"):
                    if rec[name] is None:
                        n[f"teeth/{k}/{name}"] = {"reason": "not_applicable" if not t["in_cbct"] and
                                                  name != "cbct_tooth" else "not_provided_by_module"}
                if limited is None:
                    n[f"teeth/{k}/limited"] = {"reason": "data_missing" if sf is None else "not_provided_by_module",
                                               "codes": ["scan_frame_result=null"] if sf is None
                                               else ["tooth_not_in_scan_frame"]}
                teeth.append(rec)
            tid = f"t-{rid}" if registered and j["transform"] is not None and seg is not None else None
            if tid is None:
                n["transform_id"] = {"reason": "data_missing" if registered else "not_applicable",
                                     "codes": ["scan_result=null"] if registered else ["registered=false"]}
            regs.append({"registration_id": rid, "result_id": f["result_id"], "jaw": jaw, "body": BODY[jaw],
                         "cbct_study": f["study_key"], "scan_study": seg["study_key"] if seg else None,
                         "pairing": pairing, "module_values": mv, "teeth": teeth, "transform_id": tid})
            if seg is None:
                n["scan_study"] = {"reason": "data_missing", "codes": [why_g]}
            nulls.append(n)
            if tid is not None:
                inputs = sorted({f["sha256"], seg["sha256"]} | {r["sha256"] for r in (analysis, lps, scan_frame) if r})
                edges.append({"transform_id": tid, "from": f"scan:{seg['study_key']}:{jaw}",
                              "to": f"study:{f['study_key']}", "body": BODY[jaw], "matrix": j["transform"],
                              "units": "mm", "scale": 1.0, "method": "dental-ct_fusion",
                              "source": {"result_id": f["result_id"], "pointer": f"/{jaw}/transform_scan_to_cbct"},
                              "registration_id": rid, "inputs_sha256": inputs,
                              "residual": {"kind": "crown_fit", "median_mm": j["crown_fit_median_mm"],
                                           "p95_mm": j["crown_fit_p95_mm"]}})
                edge_nulls.append({f"residual/{k}": {"reason": "not_provided_by_module"}
                                   for k, name in (("median_mm", "crown_fit_median_mm"), ("p95_mm", "crown_fit_p95_mm"))
                                   if j[name] is None})
    return regs, edges, nulls, edge_nulls


# ------------------------------------------------------------------------------------------------- derivation
def _check(name: str, state: str, *codes: str) -> dict:
    return {"check": name, "state": state, "codes": list(codes)}


def _results(doc: dict) -> dict:
    return {r["result_id"]: r for r in doc["module_results"]}


def _analysis(doc: dict, reg: dict) -> dict | None:
    return _results(doc).get(reg["pairing"]["cbct_result"]) if reg["pairing"]["cbct_result"] else None


def withheld_numbers(doc: dict, reg: dict) -> set:
    """The teeth of a registration whose numbers dental-ct does not assess or limits: a quadrant its fusion marks
    (`numbering_not_assessed`), and every tooth its analysis withholds or limits by number (rule 3.6 with a sign,
    P1-12). Nobody places or compares them by number."""
    mv = reg["module_values"]
    teeth = set(mv["scan_teeth"]) | set(mv["cbct_teeth"]) | {t["fdi"] for t in reg["teeth"]}
    out = {f for f in teeth if segment_of(f) in mv["withheld_segments"]}
    a = _analysis(doc, reg)
    if a is not None:
        out |= set((a["observations"] or {}).get("numbering_withheld") or [])
    return out


def undeclared(doc: dict, keys) -> list[str]:
    """The declarations a study's numbers rest on and the clinician has not made (the dentition stage and the age
    at the study, П-6, П-11), as codes: without them no number of the study is compared, placed or listed."""
    ci = doc["clinical_input"]
    return [f"clinical_input.{name}.{k}=null" for k in keys if k is not None
            for name in ("dentition_stage", "age_at_study") if ci[name].get(k) is None]


def withheld_results(doc: dict) -> set:
    """The results an unresolved contradiction withholds whole or by their numbers (brief 5.6): nothing of them
    places, arbitrates or lists a number (a side signal of theirs still raises a side contradiction, which only
    withholds more: Д-35)."""
    return {s for c in doc["contradictions"] if not c["resolved"] and c["withholds"] in ("result", "numbers")
            for s in c["sources"]}


def numbers_withheld(doc: dict, reg: dict) -> list[str]:
    """Why no number of a registration is compared, placed by number, listed or shown (codes; none: its numbers are
    used): no dental-seg result of the case pairs with it (its scan visit, and so its declarations, unknown), nor a
    CBCT analysis; a declaration missing at either study (П-6, П-11); a result it rests on that its module withholds
    whole, or that an unresolved contradiction withholds (brief 5.6)."""
    p = reg["pairing"]
    out = [f"{k}=null" for k in ("scan_result", "cbct_result") if p[k] is None]
    if out:
        return out
    out = undeclared(doc, (reg["scan_study"], reg["cbct_study"]))
    res = _results(doc)
    rests = [reg["result_id"], p["scan_result"], p["cbct_result"]]
    out += [f"withheld_by_module={r}" for r in rests if r in res and res[r]["whole_result_blocked"]]
    out += [f"contradiction={c['contradiction_id']}" for c in doc["contradictions"] if not c["resolved"]
            and c["withholds"] in ("result", "numbers") and set(c["sources"]) & set(rests)]
    return out


def tooth_reasons(doc: dict, reg: dict) -> list[tuple[list, list, bool]]:
    """Per scan tooth (observations only): why it is not registered, its marks, and whether it is capped below its
    jaw's level. «Не суміщено»: a tooth the CBCT does not hold, one without its own transform, a crown on another CBCT
    tooth or on none, a number dental-ct withholds, a flag the platform does not know, and a crown fit dental-ct
    flags - unless dental-ct also finds the tooth's position different between the studies: then it is placed with
    its own transform, as dental-ct carries its root, never above `approximate`. A tooth whose registration dental-ct
    limits in the scan's frame (`low_confidence`, a mirror it could not exclude), or of which no scan-frame record
    says, is capped too."""
    withheld = withheld_numbers(doc, reg)
    out = []
    for t in reg["teeth"]:
        reasons, marks = [], []
        if not t["in_cbct"]:
            reasons.append("not_in_cbct")
        if t["transform"] is None and t["in_cbct"]:
            reasons.append("no_tooth_transform")
        if t["cbct_tooth"] is not None and t["cbct_tooth"] != t["fdi"]:
            reasons.append("crown_on_other_tooth")
        if t["cbct_tooth"] is None and t["in_cbct"]:
            reasons.append("crown_on_no_tooth")         # dental-ct's vote found no CBCT tooth under the crown
        if t["fdi"] in withheld:
            reasons.append("numbering_withheld")
        flags = set(t["flags"])
        if "unknown" in flags:
            reasons.append("module_flag_unknown")
        if MOVED in flags:
            marks.append("moved")
        elif CROWN_FIT in flags:
            reasons.append("crown_fit")
        if not reg["module_values"]["registered"]:
            reasons.append("no_tooth_transform")
        # dental-ct limits the tooth in the scan's frame; or it would be placed, yet no scan-frame record says of it
        if t["limited"] or (t["limited"] is None and not reasons):
            marks.append("limited_by_module")
        out.append((sorted(set(reasons)), sorted(set(marks)), bool(marks)))
    return out


def identity(doc: dict, reg: dict) -> tuple[list[str] | None, list[str]]:
    """(causes, codes) of a registration's identity (derived, with the case's contradictions): none of its numbers is
    compared while they are withheld (`numbers_withheld`), else the comparison `_compare` makes. That dental-ct could
    not register the jaw is its own verdict and uses no number: its fusion, which the module withholds whole for that
    failure alone (every jaw of it failed), does not hide it (Д-36); any other reason to withhold the numbers does."""
    held = numbers_withheld(doc, reg)
    if not reg["module_values"]["registered"]:
        held = [c for c in held if c != f"withheld_by_module={reg['result_id']}"]
    if held:
        return None, held
    return _compare(doc, reg)


def _compare(doc: dict, reg: dict) -> tuple[list[str] | None, list[str]]:
    """(causes, codes) of a registration (docs/phase2.md, section 6), from the module's own verdicts: the jaw did
    not register; a crown sits on another CBCT tooth; a scan tooth the CBCT does not hold; a CBCT tooth the scan does
    not hold. Teeth whose numbers dental-ct withholds are compared by nobody. A CBCT tooth the scan does not hold
    while dental-ct finds it below the occlusal plane may be unerupted - or an erupted tooth below dental-ct's pending
    depth (`below_plane_skip_mm`): it is no cause and no consistency either, a code for the clinician. So is a scan
    tooth the CBCT does not hold in a jaw whose missing teeth dental-ct does not assess - out of its field of view, or
    too few teeth to tell missing from out of view (its inventory) - and a jaw dental-ct could not register there is
    not compared at all (decision Д-21). causes is None, with the codes, when what the comparison needs is not in the
    case: the clinician's stage and age at both studies (without them their numbers are compared by nobody), the
    analysis and its records, and at least one tooth number left to compare."""
    mv = reg["module_values"]
    missing = undeclared(doc, (reg["scan_study"], reg["cbct_study"]))
    if missing:
        return None, missing
    a = _analysis(doc, reg)
    obs = (a["observations"] or {}) if a is not None else {}
    unseen = [f"cbct_inventory_not_assessed:{c}" for c in (obs.get("missing_not_assessed") or {}).get(reg["jaw"], [])]
    if not mv["registered"]:
        return (None, ["jaw_not_registered", *unseen]) if unseen else (["jaw_not_registered"], [])
    if a is None:
        return None, ["cbct_result=null"]
    missing = [f"observation_missing:{k}" for k in ("teeth_below_plane", "numbering_withheld", "missing_not_assessed")
               if k not in obs]
    if missing:
        return None, missing
    withheld = withheld_numbers(doc, reg)
    causes = [f"numbering:scan={d['scan']}:cbct={d['cbct']}" for d in mv["numbering_disagreements"]
              if d["scan"] not in withheld and d["cbct"] not in withheld]
    scan, cbct = set(mv["scan_teeth"]) - withheld, set(mv["cbct_teeth"]) - withheld
    if not scan and not cbct:           # every number of the jaw withheld: nothing is compared, nothing agrees
        return None, ["teeth_compared=0"]
    below = set(obs.get("teeth_below_plane", []))
    absent = sorted(scan - cbct)
    if not unseen:
        causes += [f"scan_tooth_not_in_cbct:{t}" for t in absent]
    causes += [f"cbct_tooth_not_in_scan:{t}" for t in sorted(cbct - scan - below)]
    codes = [f"cbct_tooth_below_plane_not_in_scan:{t}" for t in sorted((cbct - scan) & below)]
    if unseen and absent:
        codes += unseen + [f"scan_tooth_not_assessed_in_cbct:{t}" for t in absent]
    return causes, codes


def _date_withheld(doc: dict) -> set:
    """The studies whose date an unresolved contradiction withholds (П-17)."""
    res = _results(doc)
    return {res[s]["study_key"] for c in doc["contradictions"] if c["withholds"] == "date" and not c["resolved"]
            for s in c["sources"] if s in res}


def registration_checks(doc: dict, reg: dict, params, placeable: list[int]) -> list[dict]:
    """The checks of one registration, in the order of docs/phase2.md, section 5, with time (section 8) and the
    platform's arithmetic (the gate). `placeable`: the scan teeth no reason keeps from their place."""
    mv, res = reg["module_values"], _results(doc)
    out = []
    # the teeth dental-ct registered the jaw by, short of those whose numbers it withholds (a jaw resting on numbers
    # nobody assesses is no geometric merge)
    withheld = withheld_numbers(doc, reg)
    n = sum(t not in withheld for t in mv["common_teeth"])
    held = [f"common_teeth_withheld={len(mv['common_teeth']) - n}"] if n < len(mv["common_teeth"]) else []
    unused = numbers_withheld(doc, reg)
    if not mv["registered"]:    # dental-ct's verdict; the count rests on the numbers, not given while they are withheld
        out.append(_check("common_teeth", "failed", "registered=false", *(unused or [f"common_teeth={n}", *held])))
    elif unused:                # the jaw rests on numbers nobody may use yet
        out.append(_check("common_teeth", "not_assessed", *unused))
    else:
        out.append(_check("common_teeth", "passed" if n >= MIN_COMMON_TEETH else "failed", f"common_teeth={n}",
                          *held))
    seg = res.get(reg["pairing"]["scan_result"]) if reg["pairing"]["scan_result"] else None
    obs = (seg["observations"] or {}) if seg else {}
    doc_entry = mv["document"]
    if doc_entry is None:
        out.append(_check("scan_document", "failed", "no_document"))
    elif seg is None:
        out.append(_check("scan_document", "failed", "scan_result=null"))
    elif seg["whole_result_blocked"]:
        out.append(_check("scan_document", "failed", "deferred"))
    elif obs.get("units_mm") is not True:
        out.append(_check("scan_document", "failed", "units_not_mm"))
    elif "unknown_warning" in mv["scan_warnings"]:
        out.append(_check("scan_document", "failed", "scan_warning_unknown"))
    elif doc_entry["status"] in REVIEWED:
        out.append(_check("scan_document", "passed", f"status={doc_entry['status']}"))
    elif doc_entry["status"] in UNREVIEWED:
        out.append(_check("scan_document", "failed", f"status={doc_entry['status']}"))
    else:
        out.append(_check("scan_document", "failed", "status_unknown"))
    if not mv["given_scan_meshes_sha256"] and not mv["given_scan_documents_sha256"]:
        out.append(_check("scan_hashes", "not_assessed", "not_run_by_platform"))
    elif mv["scan_files_sha256"] == mv["given_scan_meshes_sha256"] \
            and mv["scan_documents_sha256"] == mv["given_scan_documents_sha256"]:
        out.append(_check("scan_hashes", "passed"))
    else:
        out.append(_check("scan_hashes", "failed", "files_read_are_not_the_files_given"))
    seg_flags = obs.get("mirror_flags") if seg else None
    # a signal not read is no clean reading: dental-seg's flags and orientation fail closed when missing
    uncertain = obs.get("orientation_settled") is not True or "orientation_uncertain" in mv["scan_warnings"]
    if not mv["registered"]:
        out.append(_check("mirror_excluded", "not_assessed", "registered=false"))
    elif mv["handedness"] == "mirrored_copy_fits_better" or mv["dental_seg_flag"] or mv["possibly_mirrored"] \
            or seg_flags or mv["seg_possibly_mirrored"]:
        out.append(_check("mirror_excluded", "failed", "laterality_conflict", f"handedness={mv['handedness']}",
                          *(f"dental_seg:{c}" for c in seg_flags or []),
                          *(["dental_seg_flag"] if mv["dental_seg_flag"] else [])))
    elif seg_flags is None:
        out.append(_check("mirror_excluded", "failed", "mirror_not_excluded", "dental_seg_flags_not_read"))
    elif mv["handedness"] == "given_fits_better" and not uncertain:
        out.append(_check("mirror_excluded", "passed", "handedness=given_fits_better"))
    else:
        out.append(_check("mirror_excluded", "failed", "mirror_not_excluded", f"handedness={mv['handedness']}",
                          *(["orientation_uncertain"] if uncertain else [])))
    ct = _analysis(doc, reg)
    if ct is None:
        out.append(_check("cbct_side", "not_assessed", "cbct_result=null"))
    elif ct["whole_result_blocked"]:
        out.append(_check("cbct_side", "failed", "analysis_withheld_by_module"))
    elif (ct["laterality"] or {}).get("side_confirmed") is True:
        out.append(_check("cbct_side", "passed"))
    else:
        out.append(_check("cbct_side", "failed", "laterality_not_cross_checked"))
    bounds = {k: params.value(k) for k in ("scan_cbct_crown_fit_median_mm", "scan_cbct_crown_fit_p95_mm")}
    unset = [k for k, v in bounds.items() if v is None]
    if not mv["registered"] or mv["crown_fit_median_mm"] is None or mv["crown_fit_p95_mm"] is None:
        out.append(_check("residual", "not_assessed", "no_crown_fit"))
    elif unset:
        out.append(_check("residual", "not_assessed", *(f"param_not_set:{k}" for k in unset)))
    else:
        over = [f"crown_fit_median_mm={mv['crown_fit_median_mm']}"] * (
            mv["crown_fit_median_mm"] > bounds["scan_cbct_crown_fit_median_mm"]) + \
            [f"crown_fit_p95_mm={mv['crown_fit_p95_mm']}"] * (mv["crown_fit_p95_mm"] > bounds["scan_cbct_crown_fit_p95_mm"])
        out.append(_check("residual", "failed" if over else "passed", *over))
    causes, codes = identity(doc, reg)
    residual = next(c for c in out if c["check"] == "residual")["state"]
    if causes is None:
        out.append(_check("identity", "not_assessed", *codes))
    else:
        if residual == "failed":
            causes = causes + ["crown_fit_above_bound"]   # section 6: with the bound set, a cause too
        if causes:
            out.append(_check("identity", "failed", *causes, *codes))
        elif residual != "passed":      # brief 4.3: the crown fit is one of the identity's cross-checks (Д-31)
            out.append(_check("identity", "not_assessed", *codes, "residual_not_assessed"))
        elif codes:
            out.append(_check("identity", "not_assessed", *codes))
        else:
            out.append(_check("identity", "passed"))
    out.append(_time_check(doc, reg, params))
    ar = mv["arithmetic"]
    if ar is None:
        out.append(_check("arithmetic", "not_assessed", "scan_frame_or_planner=null"))
    else:
        found = ar["problems"] + [f"tooth={f}:not_checked" for f in placeable if f not in ar["teeth_checked"]]
        if unused:      # no number of it is shown (Д-32, Д-34): the teeth the arithmetic names, counted
            found = _counted(found)
        if found or not ar["teeth_checked"]:
            out.append(_check("arithmetic", "failed", *(found or ["teeth_checked=0"])))
        else:
            out.append(_check("arithmetic", "passed", f"teeth_checked={len(ar['teeth_checked'])}"))
    return out


def _counted(codes: list[str]) -> list[str]:
    """Codes that name a tooth (`tooth=<number>:...:<what>`) as the count of the teeth per what (`teeth_<what>=<n>`),
    the others as they are: the checks of a registration whose numbers are withheld name no tooth (Д-34)."""
    whats: dict = {}
    for c in codes:
        if c.startswith("tooth="):
            whats.setdefault(c.rsplit(":", 1)[1], set()).add(c.split(":", 1)[0])
    return [c for c in codes if not c.startswith("tooth=")] + [f"teeth_{w}={len(t)}" for w, t in sorted(whats.items())]


def _time_check(doc: dict, reg: dict, params) -> dict:
    """Section 8 for a pair: both studies dated, neither date withheld by a contradiction, and their gap within the
    parameter `scan_cbct_max_gap_days` (brief 4.4: the gap the purpose allows); unset, not assessed."""
    if reg["scan_study"] is None:
        return _check("time", "not_assessed", "scan_study=null")
    days = {s["study_key"]: s["days_from_anchor"] for s in doc["studies"]}
    keys = [reg["scan_study"], reg["cbct_study"]]
    withheld = _date_withheld(doc)
    unknown = [f"date_withheld:{k}" for k in keys if k in withheld] + \
        [f"undated:{k}" for k in keys if k not in withheld and days.get(k) is None]
    if unknown:
        return _check("time", "not_assessed", *unknown)
    gap = abs(days[reg["scan_study"]] - days[reg["cbct_study"]])
    bound = params.value("scan_cbct_max_gap_days")
    if bound is None:
        return _check("time", "not_assessed", "param_not_set:scan_cbct_max_gap_days", f"gap_days={gap}")
    return _check("time", "passed" if gap <= bound else "failed", f"gap_days={gap}")


def side_state(checks: list[dict]) -> tuple[str, list[str]]:
    """The side outcome of a pair and its marks (brief 5.4; docs/phase2.md, section 7): a contradiction of the sides
    blocks; a CBCT whose own module does not confirm its side cannot arbitrate, and a mirror check that cannot tell
    (no asymmetric feature both studies show) leaves the side not cross-checked, with the mark `mirror_not_excluded`;
    `agrees` only when dental-ct's mirrored copy fits worse than the scan as given: no sign of mirroring found -
    dental-ct's own words, never a verified side."""
    by = {c["check"]: c for c in checks}
    mirror, side = by["mirror_excluded"], by["cbct_side"]
    marks = ["mirror_not_excluded"] if mirror["state"] != "passed" else []
    if mirror["state"] == "failed" and "laterality_conflict" in mirror["codes"]:
        return "laterality_conflict", marks
    if side["state"] != "passed" or mirror["state"] != "passed":
        return "laterality_not_cross_checked", marks
    return "agrees", []


def patient_frame(doc: dict) -> tuple[str, list[str]]:
    """П-16: the patient frame is the frame of the one CBCT whose side dental-ct confirms (LPS) - in an analysis
    neither its module nor an unresolved contradiction withholds; with none it is not defined, with two or more no
    rule picks one."""
    held = withheld_results(doc)
    cands = sorted({r["study_key"] for r in doc["module_results"] if r["accepted"] and r["kind"] == "cbct_analysis"
                    and not r["whole_result_blocked"] and r["result_id"] not in held
                    and (r["laterality"] or {}).get("side_confirmed") is True})
    if len(cands) == 1:
        return "defined", [f"study:{cands[0]}"]
    return ("not_defined" if not cands else "ambiguous"), [f"study:{k}" for k in cands]


def frame_register(doc: dict, scales: dict | None = None) -> list[dict]:
    """Every frame of the case (docs/phase2.md, section 1): each study's own (defined by its accepted results), each
    scan's (per jaw, as exported) and its dental-seg canonical arch frame (`not_settled` while dental-seg did not
    settle the scan's orientation), each face scan's (as exported, with its scale: `scales`, faces.scale_states -
    unverified when not given), the patient frame, and the named systems - the occlusal planes dental-ct gives in
    a CBCT, dental-ceph's `reference_3d` (a system of the mid-sagittal plane: two dimensions), the Frankfort
    horizontal and natural head position, which no module gives in 3D."""
    out = []
    acc = [r for r in doc["module_results"] if r["accepted"]]
    face_frames = {f["study_key"]: f for f in FACES.frames(doc, scales or {})}
    for s in doc["studies"]:
        key = s["study_key"]
        mine_all = [r for r in acc if r["study_key"] == key]
        if key in face_frames:
            out.append(face_frames[key])
        if s["modality"] in ("cbct", "tmj_mri"):
            out.append({"frame_id": f"study:{key}", "kind": "study", "study_key": key, "convention": "lps",
                        "units": "mm", "state": "defined" if mine_all else "not_defined",
                        "defined_by": sorted(r["result_id"] for r in mine_all)})
        if s["modality"] == "intraoral_scan":
            for jaw in JAWS:
                mine = [r for r in mine_all if r["kind"] == "scan_segmentation"
                        and (r["observations"] or {}).get("jaw") == jaw]
                if not mine:
                    continue
                meshes = {(r["observations"] or {}).get("input_sha256") for r in mine}
                state = "defined" if len(meshes) == 1 and None not in meshes else "ambiguous"
                ids = sorted(r["result_id"] for r in mine)
                settled = all((r["observations"] or {}).get("orientation_settled") is True for r in mine)
                out.append({"frame_id": f"scan:{key}:{jaw}", "kind": "scan", "study_key": key, "jaw": jaw,
                            "convention": "scan_as_exported", "units": "mm", "state": state, "defined_by": ids})
                out.append({"frame_id": f"canonical:{key}:{jaw}", "kind": "canonical_arch", "study_key": key,
                            "jaw": jaw, "convention": f"seg_canonical_{jaw}", "units": "mm",
                            "state": "not_settled" if state == "defined" and not settled else state,
                            "defined_by": ids})
        for r in mine_all:
            for jaw in (r["observations"] or {}).get("occlusal_planes", []):
                out.append({"frame_id": f"occlusal_plane:{key}:{jaw}", "kind": "named_system",
                            "system": "occlusal_plane", "study_key": key, "jaw": jaw, "units": "mm",
                            "state": "defined", "defined_by": [r["result_id"]]})
            if (r["observations"] or {}).get("reference_3d"):
                out.append({"frame_id": f"ceph_reference_3d:{key}", "kind": "named_system",
                            "system": "ceph_reference_3d", "study_key": key, "dimensions": 2, "units": "mm",
                            "state": "defined", "defined_by": [r["result_id"]]})
    state, by = patient_frame(doc)
    out.append({"frame_id": "patient", "kind": "patient", "convention": "lps", "units": "mm", "state": state,
                "defined_by": by})
    for system in ("frankfort_horizontal", "natural_head_position"):
        out.append({"frame_id": system, "kind": "named_system", "system": system, "state": "not_available",
                    "defined_by": []})
    seen, unique = set(), []
    for f in out:                      # an occlusal plane of one study written by two results is one frame
        if f["frame_id"] in seen:
            prev = next(u for u in unique if u["frame_id"] == f["frame_id"])
            prev["defined_by"] = sorted(set(prev["defined_by"]) | set(f["defined_by"]))
            continue
        seen.add(f["frame_id"])
        unique.append(f)
    return unique


def _points(doc: dict, frame: str, body: str) -> list:
    """The data's own points in a frame, where a closure error of a cycle of `body` matters: the crown centroids
    dental-seg writes for a scan of the body's jaw, the crown centres dental-ct writes for a CBCT, of that jaw's
    teeth only; none for another frame (no number then)."""
    kind, _, rest = frame.partition(":")
    key, _, jaw = rest.partition(":")
    want = "upper" if body == "cranium" else "lower"
    pts = []
    for r in doc["module_results"]:
        if not r["accepted"] or r["study_key"] != key:
            continue
        obs = r["observations"] or {}
        if (kind == "scan" and jaw == want and r["kind"] == "scan_segmentation" and obs.get("jaw") == jaw) or \
                (kind == "study" and r["kind"] == "cbct_analysis"):
            pts += [tuple(p) for f, p in sorted(obs.get("tooth_centroids", {}).items()) if jaw_of(int(f)) == want]
    return pts


NOT_WEIGHED = "not_weighed:edge_not_geometric"


def cycles(doc: dict, params, own_levels: dict | None = None) -> list[dict]:
    """The cycles of the graph and their closure checks (docs/phase2.md, section 1), per body at that body's own
    points: above the bound, or with the bound unset, no edge of a cycle is geometric. The parser refuses an edge the
    graph cannot take before this runs (`structure_problems`): an error here is never silenced. A cycle through a
    face scan's frame (phase 4) is composed with each face edge's scale and measured at the points of the scan or
    the CBCT it passes - a frame of the loop itself, never one beside it; one between face scans alone has no point
    to measure at and is not assessed.

    `own_levels`: transform id -> the level its own checks give it. A cycle is **weighed** - lowers its edges when it
    does not close - only when every one of its edges is geometric by its own checks: a loop through an edge that
    is approximate anyway cannot close better than that edge, so it says nothing of the others, and a dataset added
    at the approximate level (a face scan) never takes the geometric level from a scan's own registration (the
    review of phase 4, R4-07). Such a cycle is still measured and shown, with the code `not_weighed:…`."""
    bound = params.value("cycle_closure_mm")
    out = []
    for body in FR.BODIES:
        graph = FR.Graph([FR.Edge(t["transform_id"], t["from"], t["to"], t["body"], t["matrix"], t["method"],
                                  scale=t["scale"])
                          for t in doc["transforms"] if t["body"] == body])
        for c in graph.cycles(lambda f: _points(doc, f, body)):
            err = None if c["closure_mm"] is None else round(c["closure_mm"], 6)
            if err is None:
                state, codes = "not_assessed", ["no_points"]
            elif bound is None:
                state, codes = "not_assessed", ["param_not_set:cycle_closure_mm", f"closure_mm={err}"]
            else:
                state, codes = ("passed" if err <= bound else "failed"), [f"closure_mm={err}"]
            if err is not None and c["at"] != c["from"]:        # measured at another frame of the loop (a face
                codes.append(f"measured_at={c['at']}")          # scan's frame holds no point of the data's own)
            if own_levels is not None and any(own_levels.get(t) != "geometric" for t in c["edges"]):
                codes.append(NOT_WEIGHED)
            out.append({"body": c["body"], "from": c["from"], "to": c["to"], "transforms": c["edges"],
                        "points": c["points"], "state": state, "codes": codes})
    return out


def derive(doc: dict, params) -> dict:
    """Every derived part of the registration of `doc`: {"registrations": [their derived fields],
    "transform_levels": {transform id: level}, "cycles", "frames", "links", "tooth_map", "platform"}. In order: the
    teeth's reasons (observations only), the checks, each registration's own level; the identity and side the checks
    give (`platform`: {registration id: (identity, side)}), then as the clinician's decisions on the pair leave them
    (review.decided: a confirmation where the platform's value waits for it, a cause or a disagreement always stops; the
    checks and the level stay the platform's, so a confirmation never makes a link geometric); the cycles and the
    transforms' levels; each registration's level, never above its transform's; its teeth's levels, never above their
    jaw's; the links, with the contradictions the document holds. The face scans' registrations are derived by
    `faces.derive` (their checks, outcomes, levels, and each face scan's scale) and weighed with the same decisions."""
    decisions = REV.pair_decisions(doc) if doc.get("review") else {}
    regs, platform = [], {}
    for reg in doc["registrations"]:
        tr = tooth_reasons(doc, reg)
        placeable = [t["fdi"] for t, (why, _, _) in zip(reg["teeth"], tr) if not why]
        checks = registration_checks(doc, reg, params, placeable)
        side, marks = side_state(checks)
        ident = next(c for c in checks if c["check"] == "identity")
        identity = {"passed": "consistent", "failed": "pair_inconsistent"}.get(ident["state"], "not_assessed")
        platform[reg["registration_id"]] = (identity, side)
        identity, side = REV.decided(decisions.get((reg["scan_study"], reg["jaw"], reg["cbct_study"]), {}),
                                     identity, side)
        regs.append({"checks": checks, "side": side, "marks": marks, "tooth_reasons": tr, "identity": identity,
                     "level": "geometric" if all(c["state"] == "passed" for c in checks) else "approximate"})
    by_reg = {r["registration_id"]: d for r, d in zip(doc["registrations"], regs)}
    # the face scans' registrations (phase 4): their checks and outcomes by the same rules of decision
    face = FACES.derive(doc, params, decisions)
    by_face = {r["face_registration_id"]: d for r, d in zip(doc["face_registrations"], face["registrations"])}
    platform.update(face["platform"])
    own_levels = {}
    for t in doc["transforms"]:
        own = by_reg.get(t["registration_id"]) or by_face.get(t["registration_id"])
        own_levels[t["transform_id"]] = own["level"] if own else "approximate"
    cyc = cycles(doc, params, own_levels)
    in_open_cycle = {t for c in cyc if c["state"] != "passed" and NOT_WEIGHED not in c["codes"]
                     for t in c["transforms"]}
    levels = {t: "approximate" if t in in_open_cycle else lv for t, lv in own_levels.items()}
    for reg, d in zip(doc["registrations"], regs):
        if reg["transform_id"] in levels:
            d["level"] = FR.worst([d["level"], levels[reg["transform_id"]]])
        d["teeth"] = [{"state": "not_registered" if why else "placed", "reasons": why, "marks": marks,
                       "level": "semantic" if why else ("approximate" if capped else d["level"])}
                      for why, marks, capped in d.pop("tooth_reasons")]
    for reg, d in zip(doc["face_registrations"], face["registrations"]):
        if reg["transform_id"] in levels:
            d["level"] = FR.worst([d["level"], levels[reg["transform_id"]]])
    return {"registrations": regs, "face_registrations": face["registrations"], "transform_levels": levels,
            "cycles": cyc, "frames": frame_register(doc, face["scales"]),
            "links": links(doc, levels, by_reg, by_face, face["scales"]), "tooth_map": tooth_map(doc, by_reg),
            "platform": platform, "face_scales": face["scales"]}


DERIVED = ("checks", "side", "marks", "identity", "level")      # the derived fields of a registration
DERIVED_TOOTH = ("state", "reasons", "marks", "level")         # and of each of its teeth


def apply(doc: dict, params) -> dict:
    """Write the derived parts of the registration into `doc` (the builder, once the case's contradictions are in
    the document: they stop links, withhold numbers and dates)."""
    d = derive(doc, params)
    for reg, dr in zip(doc["registrations"], d["registrations"]):
        reg.update({k: dr[k] for k in DERIVED})
        for t, dt in zip(reg["teeth"], dr["teeth"]):
            t.update(dt)
    for reg, dr in zip(doc["face_registrations"], d["face_registrations"]):
        reg.update({k: dr[k] for k in FACES.DERIVED})
    for t in doc["transforms"]:
        t["level"] = d["transform_levels"][t["transform_id"]]
    for k in ("cycles", "frames", "links", "tooth_map"):
        doc[k] = d[k]
    if doc.get("review"):
        for dec, state in zip(doc["review"]["decisions"], REV.states(doc, d["platform"])):
            dec["state"] = state
    return doc


def derived_problems(doc: dict, params) -> list[str]:
    """The derived parts of the registration in `doc` against what this package derives from its observations, the
    declarations, its contradictions and `params` (the parser)."""
    d = derive(doc, params)
    out = []
    for reg, dr in zip(doc["registrations"], d["registrations"]):
        for k in DERIVED:
            if reg.get(k) != dr[k]:
                out.append(f"registration {reg['registration_id']}: its {k} is not the derived one")
        for t, dt in zip(reg["teeth"], dr["teeth"]):
            if any(t.get(k) != dt[k] for k in DERIVED_TOOTH):
                out.append(f"registration {reg['registration_id']}: tooth {t['fdi']} is not as derived")
    for reg, dr in zip(doc["face_registrations"], d["face_registrations"]):
        for k in FACES.DERIVED:
            if reg.get(k) != dr[k]:
                out.append(f"face registration {reg['face_registration_id']}: its {k} is not the derived one")
    for t in doc["transforms"]:
        if t.get("level") != d["transform_levels"].get(t["transform_id"]):
            out.append(f"transform {t['transform_id']}: its level is not the derived one")
    for k in ("cycles", "frames", "links", "tooth_map"):
        if doc[k] != d[k]:
            out.append(f"{k} differ from what the registrations and results give")
    if doc.get("review"):
        for dec, state in zip(doc["review"]["decisions"], REV.states(doc, d["platform"])):
            if dec["state"] != state:
                out.append(f"decision {dec['decision_id']}: its state is not the derived one")
    return out


def structure_problems(doc: dict) -> list[str]:
    """The rules of the registration parts the schema cannot express (the parser, before any derivation)."""
    out = []
    res = _results(doc)
    regs = {}
    for reg in doc["registrations"]:
        rid = reg["registration_id"]
        if rid in regs:
            out.append(f"duplicate registration: {rid}")
        regs[rid] = reg
        f = res.get(reg["result_id"])
        if f is None or not f["accepted"] or f["kind"] != "cbct_fusion" or f["study_key"] != reg["cbct_study"] \
                or rid != f"{reg['result_id']}:{reg['jaw']}" or reg["body"] != BODY[reg["jaw"]]:
            out.append(f"registration {rid}: not a jaw of an accepted fusion result of its CBCT study")
            continue
        kinds = {"scan_result": "scan_segmentation", "cbct_result": "cbct_analysis",
                 "scan_frame_result": "cbct_planner_scan_frame", "lps_planner_result": "cbct_planner_lps"}
        for key, kind in kinds.items():
            r = res.get(reg["pairing"][key]) if reg["pairing"][key] else None
            if reg["pairing"][key] is not None and (r is None or not r["accepted"] or r["kind"] != kind):
                out.append(f"registration {rid}: its {key} is not an accepted {kind} result")
                continue
            if key != "scan_result" and r is not None and (r["study_key"] != reg["cbct_study"]
                                                           or not _same_volume(r, f)):
                out.append(f"registration {rid}: its {key} is not of the fusion's volume, labels and module version")
        seg = res.get(reg["pairing"]["scan_result"]) if reg["pairing"]["scan_result"] else None
        if (seg["study_key"] if seg else None) != reg["scan_study"]:
            out.append(f"registration {rid}: its scan study is not its scan result's")
        if reg["transform_id"] is not None and reg["transform_id"] != f"t-{rid}":
            out.append(f"registration {rid}: its transform is not its own")
    # every jaw of an accepted fusion is a registration, and none else: a jaw left out is a merge unchecked
    for r in doc["module_results"]:
        if r["accepted"] and r["kind"] == "cbct_fusion":
            have = sorted(reg["jaw"] for reg in doc["registrations"] if reg["result_id"] == r["result_id"])
            if have != sorted((r["observations"] or {}).get("jaws", [])):
                out.append(f"result {r['result_id']}: its registrations are not its jaws")
    ids = set()
    for t in doc["transforms"]:
        tid = t["transform_id"]
        if tid in ids:
            out.append(f"duplicate transform: {tid}")
        ids.add(tid)
        bad = FR.problems(t["matrix"])
        if bad:
            out.append(f"transform {tid}: not a rigid transform ({', '.join(bad)})")
        if t["method"] in FACES.METHOD.values():      # an edge of a face scan's registration: faces.py's rules
            continue
        reg = regs.get(t["registration_id"])
        if reg is None or reg["transform_id"] != tid or t["from"] != f"scan:{reg['scan_study']}:{reg['jaw']}" \
                or t["to"] != f"study:{reg['cbct_study']}" or t["body"] != reg["body"] \
                or t["source"] != {"result_id": reg["result_id"], "pointer": f"/{reg['jaw']}/transform_scan_to_cbct"}:
            out.append(f"transform {tid}: not the edge of its registration")
        # dental-ct's edge is rigid, in millimetres, with the crown fit as its residual (the schema takes a face
        # scan's edge too: the two are told apart here)
        if t["scale"] != 1.0 or t["units"] != "mm" or t["residual"].get("kind") != "crown_fit":
            out.append(f"transform {tid}: a fusion's edge is rigid, in millimetres, with its crown fit")
    for reg in doc["registrations"]:
        if reg["transform_id"] is not None and reg["transform_id"] not in ids:
            out.append(f"registration {reg['registration_id']}: its transform is missing")
    return out + FACES.structure_problems(doc)


def _stopped_by_contradiction(doc: dict, reg: dict) -> bool:
    """An unresolved contradiction stops the pair's link: one that withholds a result the pair rests on - the
    fusion, the scan's document, the CBCT's analysis - or its numbers, and one that withholds the link of the two
    studies, found through this very fusion (either jaw of its scan visit: the visit's files are one record) or
    through any other fusion of the same scan visit and CBCT (Д-6: the link of the two studies). A date is the time
    check's."""
    own = {reg["result_id"], reg["pairing"]["scan_result"], reg["pairing"]["cbct_result"]} - {None}
    pairs = {r["registration_id"]: (r["scan_study"], r["cbct_study"]) for r in doc["registrations"]}
    pair = (reg["scan_study"], reg["cbct_study"])
    for c in doc["contradictions"]:
        if c["resolved"] or c["withholds"] not in STOPS_LINK:
            continue
        if c["withholds"] != "link":
            if set(c["sources"]) & own:
                return True
            continue
        named = {pairs.get(x.split("=", 1)[1]) for x in c["codes"] if x.startswith("registration=")}
        if reg["result_id"] in c["sources"] or (pair[0] is not None and pair in named):
            return True
    return False


# the worst first; the clinician's confirmation sits below what the platform's own checks would find (Д-50)
IDENTITY_WORST = ("pair_inconsistent", "not_assessed", "confirmed_by_clinician", "consistent")
SIDE_WORST = ("laterality_conflict", "laterality_not_cross_checked", "confirmed_by_clinician", "agrees")


def links(doc: dict, levels: dict, by_reg: dict, by_face: dict | None = None, scales: dict | None = None) -> list[dict]:
    """The link of every dataset to the avatar (brief 5.3, 4.3, 5.4): a CBCT that defines the patient frame is in it;
    a scan's jaw is placed through its edge to that CBCT with the edge's level, its side and identity outcomes and
    the mandible state of the CBCT it stands in - unless its pair is stopped: a pair the modules contradict
    (`pair_inconsistent`, `laterality_conflict`), one an unresolved contradiction withholds, or one that waits for
    the clinician (the side not cross-checked, the identity not assessed) is not merged: a semantic link, no path. A
    second CBCT, a photo, a cephalogram, an MRI are semantic in v1; the two jaws of one scan visit are a semantic pair
    «оклюзію не перевірено» (no edge between the scans: section 3). Every registration of the jaw with the patient
    frame's CBCT (two fusions of one pair are one pair) is weighed: the link is stopped when any of them is, and it
    names the worst identity and side among them; it is placed through the best edge. A face study is linked through
    the upper jaw of a scan that is itself placed (`faces.links`; `by_face`: face registration id -> its derived
    fields, `scales`: the face scans' scales)."""
    state, by = patient_frame(doc)
    patient = by[0] if state == "defined" else None
    studies = {s["study_key"]: s for s in doc["studies"]}
    regs = {r["registration_id"]: r for r in doc["registrations"]}
    frames_ = {f["frame_id"]: f for f in frame_register(doc)}
    held = withheld_results(doc)
    out = []
    for s in doc["studies"]:
        key, m = s["study_key"], s["modality"]
        if m == "cbct":
            here = f"study:{key}"
            analyses = [r for r in doc["module_results"] if r["accepted"] and r["study_key"] == key
                        and r["kind"] == "cbct_analysis" and not r["whole_result_blocked"]]
            if here == patient:
                out.append({"link_id": here, "study_key": key, "level": "geometric", "path": [], "side": "confirmed",
                            "reasons": []})
            elif frames_[here]["state"] != "defined":
                out.append({"link_id": here, "study_key": key, "level": "semantic", "path": [],
                            "side": "not_confirmed", "reasons": ["no_result"]})
            elif analyses and all(r["result_id"] in held for r in analyses):
                out.append({"link_id": here, "study_key": key, "level": "semantic", "path": [],
                            "side": "not_confirmed", "reasons": ["contradiction_unresolved"]})
            elif not analyses:
                # no analysis the platform may use: its module withheld it whole (its own rule), or none was taken
                # (only a fusion or a planner file of the study is) - never its side (Д-66)
                blocked = any(r["accepted"] and r["study_key"] == key and r["kind"] == "cbct_analysis"
                              for r in doc["module_results"])
                out.append({"link_id": here, "study_key": key, "level": "semantic", "path": [],
                            "side": "not_confirmed", "reasons": ["whole_result_withheld" if blocked else "no_analysis"]})
            else:
                confirmed = here in by
                reasons = ["side_not_confirmed"] if not confirmed else \
                    ["patient_frame_ambiguous" if state == "ambiguous" else "other_cbct_defines_patient_frame"]
                out.append({"link_id": here, "study_key": key, "level": "semantic", "path": [],
                            "side": "confirmed" if confirmed else "not_confirmed", "reasons": reasons})
        elif m == "intraoral_scan":
            jaws = [j for j in JAWS if f"scan:{key}:{j}" in frames_]
            for jaw in jaws:
                here = f"scan:{key}:{jaw}"
                if frames_[here]["state"] != "defined":
                    out.append({"link_id": here, "study_key": key, "jaw": jaw, "level": "semantic", "path": [],
                                "side": "not_confirmed", "reasons": ["scan_frames_ambiguous"]})
                    continue
                cands = [t for t in doc["transforms"] if t["from"] == here and t["to"] == patient]
                if patient is None or not cands:
                    reason = {"not_defined": "patient_frame_not_defined", "ambiguous": "patient_frame_ambiguous"} \
                        .get(state, "no_registration")
                    link = {"link_id": here, "study_key": key, "jaw": jaw, "level": "semantic", "path": [],
                            "side": "not_confirmed", "reasons": [reason]}
                    # a pair with the patient frame's CBCT whose jaw dental-ct did not register: its identity said
                    # (a jaw the CBCT covers and dental-ct could not register is an inconsistency: the review of
                    # 01.12, finding 1)
                    pair = [by_reg[r["registration_id"]] for r in doc["registrations"] if patient is not None
                            and r["scan_study"] == key and r["jaw"] == jaw and f"study:{r['cbct_study']}" == patient]
                    if pair:
                        link["identity"] = min((d["identity"] for d in pair), key=IDENTITY_WORST.index)
                        if link["identity"] == "pair_inconsistent":
                            link["reasons"].append("pair_inconsistent")
                    out.append(link)
                    continue
                best = min(cands, key=lambda t: (FR.LEVELS.index(levels[t["transform_id"]]), t["transform_id"]))
                reg = regs[best["registration_id"]]
                ct_key = reg["cbct_study"]
                pair = [(r, by_reg[r["registration_id"]]) for r in doc["registrations"]   # with an edge or not
                        if r["scan_study"] == key and r["jaw"] == jaw and f"study:{r['cbct_study']}" == patient]
                side = min((d["side"] for _, d in pair), key=SIDE_WORST.index)
                ident = min((d["identity"] for _, d in pair), key=IDENTITY_WORST.index)
                link = {"link_id": here, "study_key": key, "jaw": jaw, "side": side, "identity": ident,
                        "placed_as_in": {"study_key": ct_key, "mandible_state": studies[ct_key]["mandible_state"]}}
                stopped = [r for r, hit in (("pair_inconsistent", ident == "pair_inconsistent"),
                                            ("laterality_conflict", side == "laterality_conflict"),
                                            ("contradiction_unresolved",
                                             any(_stopped_by_contradiction(doc, g) for g, _ in pair)),
                                            ("awaiting_clinician", side == "laterality_not_cross_checked"
                                             or ident == "not_assessed")) if hit]
                if stopped:
                    link.update(level="semantic", path=[], reasons=stopped)
                else:
                    link.update(level=levels[best["transform_id"]], path=[best["transform_id"]], reasons=[])
                out.append(link)
            if len(jaws) == 2:
                out.append({"link_id": f"occlusion:{key}", "study_key": key, "level": "semantic", "path": [],
                            "side": "not_confirmed", "reasons": ["occlusion_not_verified"]})
        elif m in ("photo", "ceph", "tmj_mri"):
            out.append({"link_id": f"study:{key}", "study_key": key, "level": "semantic", "path": [],
                        "side": "not_confirmed", "reasons": ["semantic_in_v1"]})
        elif m == "face_scan":
            out.append({"face_study": key})         # its place in the order: linked once the scans' links are known
    scan_links = {x["link_id"]: x for x in out if "link_id" in x}
    face_links = {x["study_key"]: x for x in FACES.links(doc, levels, by_face or {}, scan_links, scales or {})}
    return [face_links[x["face_study"]] if "face_study" in x else x for x in out]


def tooth_map(doc: dict, by_reg: dict) -> list[dict]:
    """The tooth correspondence across modalities (brief 5.2): per number, the results that hold the tooth (a scan's
    dental-seg document, a CBCT's dental-ct analysis) and, per registration that has it, its state. A result its
    module withholds whole holds no number here, nor does an analysis for a number it withholds or limits (or when
    it says not which), nor a result an unresolved contradiction withholds, nor one of a study the clinician has not
    declared the stage and the age of (П-6); a registration resting on such a result or study lists none. A
    difference is a contradiction (`contradictions`), never a renumbering."""
    blocked = withheld_results(doc)
    held: dict = {}
    for r in doc["module_results"]:
        if not r["accepted"] or r["whole_result_blocked"] or r["result_id"] in blocked \
                or undeclared(doc, (r["study_key"],)):
            continue
        obs = r["observations"] or {}
        teeth = set(obs.get("teeth", []))
        if r["kind"] == "cbct_analysis":
            teeth = teeth - set(obs["numbering_withheld"]) if "numbering_withheld" in obs else set()
        for t in teeth:
            held.setdefault(t, set()).add(r["result_id"])
    regs: dict = {}
    for reg in doc["registrations"]:
        if numbers_withheld(doc, reg):
            continue
        for t, d in zip(reg["teeth"], by_reg[reg["registration_id"]]["teeth"]):
            regs.setdefault(t["fdi"], []).append({"registration_id": reg["registration_id"], "state": d["state"]})
    return [{"fdi": f, "held_by": sorted(held.get(f, ())), "registrations": sorted(
        regs.get(f, []), key=lambda x: x["registration_id"])} for f in sorted(set(held) | set(regs))]


def contradictions(doc: dict, held: frozenset | set) -> list[dict]:
    """The contradictions of the registrations (brief 5.6; docs/phase2.md, sections 6, 7, 9): every tooth one study
    holds and the other does not (`tooth_presence`), every crown on another CBCT tooth (`tooth_numbering`), every pair
    whose side the modules contradict (`laterality`), with both sources and both dates. Each withholds the link of
    the two studies (`link`), not their own results; the clinician names the cause, the platform never does. Found
    from what was observed only (Д-23). The tooth contradictions come only from numbers that may be used: a
    registration resting on a result its module withholds whole, or that a contradiction of the clinician's
    declarations found just before withholds (`held`), or of a study whose stage and age the clinician has not
    declared, compares no number. A side contradiction rests on the modules' verdicts on the side - dental-ct's mirror
    check, the modules' mirror flags - never on a number: it is found for every jaw dental-ct registered whenever
    dental-seg's result of the scan and dental-ct's fusion are in the case, the analysis among its sources when it is
    too, whatever withholds the numbers (hazard PLT-H02; Д-35, Д-43, Д-45). A jaw dental-ct could not register has no
    verdict of it on the side: dental-seg's own sign on such a scan is no contradiction of two modules."""
    res = _results(doc)
    days = {s["study_key"]: s["days_from_anchor"] for s in doc["studies"]}
    found = []
    for reg in doc["registrations"]:
        p = reg["pairing"]
        if not p["scan_result"] or not reg["module_values"]["registered"]:
            continue
        sources = sorted({p["scan_result"], reg["result_id"]} | ({p["cbct_result"]} if p["cbct_result"] else set()))
        if not all(res[s]["accepted"] for s in sources):
            continue
        usable = p["cbct_result"] is not None and not set(sources) & set(held) \
            and not any(res[s]["whole_result_blocked"] for s in sources)
        dates = [f"registration={reg['registration_id']}",
                 f"{reg['scan_study']}.days_from_anchor={days.get(reg['scan_study'])}",
                 f"{reg['cbct_study']}.days_from_anchor={days.get(reg['cbct_study'])}"]
        for cause in (_compare(doc, reg)[0] or []) if usable else []:
            if cause.startswith("scan_tooth_not_in_cbct:"):
                found.append(("tooth_presence", sources, [f"fdi={cause.split(':')[1]}", "held_by=scan", *dates]))
            elif cause.startswith("cbct_tooth_not_in_scan:"):
                found.append(("tooth_presence", sources, [f"fdi={cause.split(':')[1]}", "held_by=cbct", *dates]))
            elif cause.startswith("numbering:"):
                _, scan, cbct = cause.split(":")
                found.append(("tooth_numbering", sources, [f"scan_fdi={scan.split('=')[1]}",
                                                           f"cbct_fdi={cbct.split('=')[1]}", *dates]))
        mv = reg["module_values"]
        seg_flags = (res[p["scan_result"]]["observations"] or {}).get("mirror_flags") or []
        if mv["handedness"] == "mirrored_copy_fits_better" or mv["dental_seg_flag"] or mv["possibly_mirrored"] \
                or seg_flags or mv["seg_possibly_mirrored"]:
            found.append(("laterality", sources, [f"handedness={mv['handedness']}",
                                                  *(f"dental_seg:{c}" for c in seg_flags),
                                                  *(["dental_seg_flag"] if mv["dental_seg_flag"] else []), *dates]))
    return [{"topic": t, "sources": s, "codes": c, "withholds": "link"} for t, s, c in found]


# ------------------------------------------------------------------------------------------------- time
def layers_on(doc: dict, day: int, params) -> list[dict]:
    """The avatar's state on a chosen day (docs/phase2.md, section 8): per layer the latest dated study not later
    than that day, with its age; a study with no day, or whose day a contradiction withholds, is «дата невідома» and
    takes no part in the choice. Two studies of one layer on that latest day are no choice the platform makes: the
    layer names both (`tied`) and shows neither. The allowed age is the parameter `max_layer_age_days`; unset, the age
    is shown and its check is not assessed."""
    withheld_studies = _date_withheld(doc)
    bound = params.value("max_layer_age_days")
    layers: dict = {}
    for s in doc["studies"]:
        key, m = s["study_key"], s["modality"]
        if m == "attachment":
            continue
        names = [f"crowns_{j}" for j in JAWS if any(
            r["accepted"] and r["study_key"] == key and (r["observations"] or {}).get("jaw") == j
            for r in doc["module_results"])] if m == "intraoral_scan" else [m]
        if m == "face_scan":        # a layer per state: the scans of one visit - rest, smile, retractor - do not tie
            names = [f"face_scan_{s['face_scan_state']}"]
        for name in names:
            layers.setdefault(name, []).append(s)
    out = []
    for name, studies in sorted(layers.items()):
        dated = [s for s in studies if s["days_from_anchor"] is not None and s["study_key"] not in withheld_studies]
        undated = sorted(s["study_key"] for s in studies if s not in dated)
        before = [s for s in dated if s["days_from_anchor"] <= day]
        if not before:
            out.append({"layer": name, "study_key": None, "age_days": None, "age_check": "not_assessed",
                        "codes": ["no_dated_study_on_or_before_the_day"], "undated": undated, "tied": []})
            continue
        last = max(s["days_from_anchor"] for s in before)
        tied = sorted(s["study_key"] for s in before if s["days_from_anchor"] == last)
        age = day - last
        if len(tied) > 1:
            out.append({"layer": name, "study_key": None, "age_days": age, "age_check": "not_assessed",
                        "codes": ["studies_on_the_same_day"], "undated": undated, "tied": tied})
            continue
        if bound is None:
            check, codes = "not_assessed", ["param_not_set:max_layer_age_days"]
        else:
            check, codes = ("passed", []) if age <= bound else ("failed", [f"age_days={age}"])
        out.append({"layer": name, "study_key": tied[0], "age_days": age, "age_check": check, "codes": codes,
                    "undated": undated, "tied": []})
    return out
