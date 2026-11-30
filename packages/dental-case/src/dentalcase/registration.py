"""One coordinate system for a case: its frames, the transforms between them, their checks and link levels, the
identity, side and time cross-checks, and the tooth map (phase 2; brief 5.2-5.6; docs/phase2.md, sections 1-9).

What is observed and what is derived:

- `observe()` (the builder: it reads the files) makes a **registration** per fusion result of dental-ct and per jaw
  in it: what the module wrote (`module_values`, `teeth`), the results it pairs with - found by content, never by
  name: the CBCT analysis of the same volume, labels and module version, the scan-frame file of the same run, the
  dental-seg result whose sha256 dental-ct recorded for the jaw - the files the platform gave the module, and the
  platform's own arithmetic on dental-ct's numbers. A registration whose jaw registered and whose scan is in the case
  gives an **edge** (`transforms`): the module's matrix as written.
- `derive()` (the builder and the parser) gives everything else from the document, the declarations and the
  parameters: the checks of every registration, its identity and side outcomes and its level, its teeth's states;
  the cycles of the graph; the frames of the case with the patient frame; the link of every dataset to the avatar;
  the tooth map; and the contradictions they bring (`contradictions`). The parser derives them again and refuses a
  document whose derived parts differ: a level is never an input.

Nothing here corrects a module: a side, a number or a fit is the module's, and the platform only says whether the
checks of its links hold. Every number a check needs is a parameter (`params.yaml`); unset, its check is
`not_assessed` with `param_not_set`, never `passed`.
"""
from __future__ import annotations

import math

from . import frames as FR
from . import vocab

BODY = {"upper": "cranium", "lower": "mandible"}     # brief 5.3: the maxilla moves with the cranium
JAWS = ("upper", "lower")
CHECKS = vocab.REGISTRATION_CHECKS
REVIEWED = ("labeled", "reviewed")            # dental-seg: human labels (dental-ct's REVIEWED_STATUSES)
UNREVIEWED = ("auto", "draft")
MIN_COMMON_TEETH = 3          # dental-ct's own minimum for a rigid fit by numbers (fusion.initial_by_fdi)
CROWN_FIT = "crown_fit"
MOVED = "moved"


# ------------------------------------------------------------------------------------------------- observation
def _same_volume(a: dict, b: dict) -> bool:
    """Two dental-ct results of one volume, one label map and one module version (their own provenance)."""
    oa, ob = a["observations"], b["observations"]
    return bool(oa.get("image_sha256")) and oa.get("image_sha256") == ob.get("image_sha256") \
        and oa.get("labels_sha256") == ob.get("labels_sha256") and a["module_version"] == b["module_version"]


def _one(candidates: list[dict]):
    """(result, why not): the one candidate; several with the same bytes are one; else none, with the count."""
    if not candidates:
        return None, "candidates=0"
    if len({c["sha256"] for c in candidates}) == 1:
        return sorted(candidates, key=lambda c: c["result_id"])[0], None
    return None, f"candidates={len(candidates)}"


def _arithmetic(jaw_teeth: dict, scan_frame: dict, lps: dict, jaw: str) -> dict:
    """The platform's arithmetic on dental-ct's numbers for one jaw: every tooth the scan-frame file holds must be
    a tooth of the fusion with its transform; the file's `transform_cbct_to_scan` composed with the fusion's
    `tooth_transform_scan_to_cbct` must give the identity; the inverse of the fusion's transform must carry each of
    the planner's CBCT points onto the point the scan-frame file wrote. Returns the worst errors and the problems."""
    problems, worst_point, worst_rot, worst_t, checked = [], 0.0, 0.0, 0.0, 0
    teeth = {f: t for f, t in scan_frame["teeth"].items() if (f // 10) in ((1, 2, 5, 6) if jaw == "upper"
                                                                            else (3, 4, 7, 8))}
    for f, st in sorted(teeth.items()):
        ft = jaw_teeth.get(f)
        if ft is None or ft.get("transform") is None:
            problems.append(f"tooth={f}:not_in_fusion")
            continue
        T, S = ft["transform"], st["transform_cbct_to_scan"]
        P = FR.compose(S, T)
        worst_rot = max(worst_rot, max(abs(P[i][j] - (1.0 if i == j else 0.0)) for i in range(3) for j in range(3)))
        worst_t = max(worst_t, max(abs(P[i][3]) for i in range(3)))
        inv = FR.inverse(T)
        pts = (lps["teeth"].get(f) or {}).get("points") or {}
        for name, p in sorted(st["points"].items()):
            if name not in pts:
                problems.append(f"tooth={f}:{name}:not_in_planner")
                continue
            worst_point = max(worst_point, math.dist(FR.apply(inv, pts[name]), p))
        checked += 1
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
        lps, why_l = _one(same("cbct_planner_lps"))
        frames_ = [r for r in same("cbct_planner_scan_frame")
                   if geometry.get(r["result_id"], {}).get("scan_inputs") == g["scan_inputs_files"]]
        scan_frame, why_s = _one(frames_)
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
                  "crown_fit_median_mm": j["crown_fit_median_mm"], "crown_fit_p95_mm": j["crown_fit_p95_mm"],
                  "handedness": (j["handedness"] or {}).get("state"),
                  "possibly_mirrored": bool((j["handedness"] or {}).get("possibly_mirrored")),
                  "dental_seg_flag": bool((j["handedness"] or {}).get("dental_seg_flag")),
                  "document": None if document is None else {"sha256": document["sha256"],
                                                             "status": document["status"]},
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
            if registered and scan_frame is not None and lps is not None:
                mv["arithmetic"] = _arithmetic(j["teeth"], geometry[scan_frame["result_id"]],
                                               geometry[lps["result_id"]], jaw)
            else:
                n["module_values/arithmetic"] = {
                    "reason": "not_applicable" if not registered else "data_missing",
                    "codes": [c for c, miss in (("scan_frame_result", scan_frame is None),
                                                ("lps_planner_result", lps is None)) if miss]}
            teeth = []
            for k, (fdi, t) in enumerate(sorted(j["teeth"].items())):
                rec = {"fdi": fdi, "in_cbct": t["in_cbct"], "transform": t["transform"], "moved_mm": t["moved_mm"],
                       "rotated_deg": t["rotated_deg"], "residual_median_mm": t["residual_median_mm"],
                       "flags": t["flags"], "cbct_tooth": t["cbct_tooth"]}
                for name in ("transform", "moved_mm", "rotated_deg", "residual_median_mm", "cbct_tooth"):
                    if rec[name] is None:
                        n[f"teeth/{k}/{name}"] = {"reason": "not_applicable" if not t["in_cbct"] and
                                                  name != "cbct_tooth" else "not_provided_by_module"}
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


def _below_plane(doc: dict, reg: dict) -> list | None:
    a = _results(doc).get(reg["pairing"]["cbct_result"]) if reg["pairing"]["cbct_result"] else None
    return None if a is None else a["observations"].get("teeth_below_plane", [])


def identity_causes(doc: dict, reg: dict) -> list[str] | None:
    """Why the two studies of a registration may not be one mouth (docs/phase2.md, section 6), from the module's own
    verdicts: the jaw did not register; a crown sits on another CBCT tooth; a scan tooth the CBCT does not hold; a
    CBCT tooth the scan does not hold, unless dental-ct's analysis finds it below the occlusal plane. None when the
    analysis that says which teeth are below the plane is not in the case."""
    mv = reg["module_values"]
    if not mv["registered"]:
        return ["jaw_not_registered"]
    below = _below_plane(doc, reg)
    if below is None:
        return None
    causes = [f"numbering:scan={d['scan']}:cbct={d['cbct']}" for d in mv["numbering_disagreements"]]
    scan, cbct = set(mv["scan_teeth"]), set(mv["cbct_teeth"])
    causes += [f"scan_tooth_not_in_cbct:{t}" for t in sorted(scan - cbct)]
    causes += [f"cbct_tooth_not_in_scan:{t}" for t in sorted(cbct - scan - set(below))]
    return causes


def registration_checks(doc: dict, reg: dict, params) -> list[dict]:
    """The checks of one registration, in the order of docs/phase2.md, section 5 (and the arithmetic of the gate)."""
    mv, res = reg["module_values"], _results(doc)
    out = []
    n = len(mv["common_teeth"])
    if not mv["registered"]:
        out.append(_check("common_teeth", "failed", "registered=false", f"common_teeth={n}"))
    else:
        out.append(_check("common_teeth", "passed" if n >= MIN_COMMON_TEETH else "failed", f"common_teeth={n}"))
    seg = res.get(reg["pairing"]["scan_result"]) if reg["pairing"]["scan_result"] else None
    doc_entry = mv["document"]
    if doc_entry is None:
        out.append(_check("scan_document", "failed", "no_document"))
    elif seg is None:
        out.append(_check("scan_document", "failed", "scan_result=null"))
    elif seg["whole_result_blocked"]:
        out.append(_check("scan_document", "failed", "deferred"))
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
    seg_flags = (seg["observations"].get("mirror_flags") or []) if seg else []
    uncertain = bool(seg) and seg["observations"].get("orientation_settled") is False
    if not mv["registered"]:
        out.append(_check("mirror_excluded", "not_assessed", "registered=false"))
    elif mv["handedness"] == "mirrored_copy_fits_better" or mv["dental_seg_flag"] or mv["possibly_mirrored"] \
            or seg_flags:
        out.append(_check("mirror_excluded", "failed", "laterality_conflict", f"handedness={mv['handedness']}",
                          *(f"dental_seg:{c}" for c in seg_flags),
                          *(["dental_seg_flag"] if mv["dental_seg_flag"] else [])))
    elif mv["handedness"] == "given_fits_better" and not uncertain and "orientation_uncertain" not in mv["scan_warnings"]:
        out.append(_check("mirror_excluded", "passed", "handedness=given_fits_better"))
    else:
        out.append(_check("mirror_excluded", "failed", "mirror_not_excluded", f"handedness={mv['handedness']}",
                          *(["orientation_uncertain"] if uncertain or "orientation_uncertain" in mv["scan_warnings"]
                            else [])))
    ct = res.get(reg["pairing"]["cbct_result"]) if reg["pairing"]["cbct_result"] else None
    if ct is None:
        out.append(_check("cbct_side", "not_assessed", "cbct_result=null"))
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
    causes = identity_causes(doc, reg)
    if causes is None:
        out.append(_check("identity", "not_assessed", "cbct_result=null"))
    else:
        if next(c for c in out if c["check"] == "residual")["state"] == "failed":
            causes = causes + ["crown_fit_above_bound"]   # section 6: with the bound set, a cause too
        out.append(_check("identity", "failed" if causes else "passed", *causes))
    ar = mv["arithmetic"]
    if ar is None:
        out.append(_check("arithmetic", "not_assessed", "scan_frame_or_planner=null"))
    elif ar["problems"] or ar["teeth_checked"] == 0:
        out.append(_check("arithmetic", "failed", *(ar["problems"] or ["teeth_checked=0"])))
    else:
        out.append(_check("arithmetic", "passed", f"teeth_checked={ar['teeth_checked']}"))
    return out


def side_state(checks: list[dict]) -> str:
    """The side outcome of a pair (docs/phase2.md, section 7): a conflict blocks; a CBCT whose own module does not
    confirm its side cannot arbitrate; a mirror the check could not exclude waits for the clinician."""
    by = {c["check"]: c for c in checks}
    mirror, side = by["mirror_excluded"], by["cbct_side"]
    if mirror["state"] == "failed" and "laterality_conflict" in mirror["codes"]:
        return "laterality_conflict"
    if side["state"] != "passed":
        return "laterality_not_cross_checked"
    if mirror["state"] != "passed":
        return "mirror_not_excluded"
    return "agrees"


def tooth_states(reg: dict, level: str) -> list[dict]:
    """Per scan tooth: placed (drawn with its own transform, never above its jaw's level) or not registered
    («не суміщено») with the reasons: a crown fit dental-ct flags, a crown on another CBCT tooth, a tooth the CBCT does
    not hold, a flag the platform cannot read."""
    out = []
    for t in reg["teeth"]:
        reasons, marks = [], []
        if not t["in_cbct"]:
            reasons.append("not_in_cbct")
        if t["transform"] is None and t["in_cbct"]:
            reasons.append("no_tooth_transform")
        if t["cbct_tooth"] is not None and t["cbct_tooth"] != t["fdi"]:
            reasons.append("crown_on_other_tooth")
        for fl in t["flags"]:
            if fl == CROWN_FIT:
                reasons.append("crown_fit")
            elif fl == MOVED:
                marks.append("moved")
            else:
                reasons.append("module_flag_unknown")
        state = "not_registered" if reasons or not reg["module_values"]["registered"] else "placed"
        # a tooth that is not registered stays tied to its number only, never drawn at a place: semantic
        out.append({"state": state, "reasons": sorted(set(reasons)), "marks": sorted(set(marks)),
                    "level": level if state == "placed" else "semantic"})
    return out


def patient_frame(doc: dict) -> tuple[str, list[str]]:
    """П-16: the patient frame is the frame of the one CBCT whose side dental-ct confirms (LPS); with none it is
    not defined, with two or more no rule picks one."""
    cands = sorted({r["study_key"] for r in doc["module_results"] if r["accepted"] and r["kind"] == "cbct_analysis"
                    and not r["whole_result_blocked"] and (r["laterality"] or {}).get("side_confirmed") is True})
    if len(cands) == 1:
        return "defined", [f"study:{cands[0]}"]
    return ("not_defined" if not cands else "ambiguous"), [f"study:{k}" for k in cands]


def frame_register(doc: dict) -> list[dict]:
    """Every frame of the case (docs/phase2.md, section 1): each study's own, each scan's (per jaw, as exported)
    and its dental-seg canonical arch frame, the patient frame, and the named systems - the occlusal planes dental-ct
    gives in a CBCT, dental-ceph's `reference_3d` (a system of the mid-sagittal plane: two dimensions), the
    Frankfort horizontal and natural head position, which no module gives in 3D."""
    out = []
    acc = [r for r in doc["module_results"] if r["accepted"]]
    for s in doc["studies"]:
        key = s["study_key"]
        if s["modality"] in ("cbct", "tmj_mri"):
            out.append({"frame_id": f"study:{key}", "kind": "study", "study_key": key, "convention": "lps",
                        "units": "mm", "state": "defined", "defined_by": []})
        if s["modality"] == "intraoral_scan":
            for jaw in JAWS:
                mine = [r for r in acc if r["study_key"] == key and r["kind"] == "scan_segmentation"
                        and r["observations"].get("jaw") == jaw]
                if not mine:
                    continue
                meshes = {r["observations"].get("input_sha256") for r in mine}
                state = "defined" if len(meshes) == 1 and None not in meshes else "ambiguous"
                ids = sorted(r["result_id"] for r in mine)
                out.append({"frame_id": f"scan:{key}:{jaw}", "kind": "scan", "study_key": key, "jaw": jaw,
                            "convention": "scan_as_exported", "units": "mm", "state": state, "defined_by": ids})
                out.append({"frame_id": f"canonical:{key}:{jaw}", "kind": "canonical_arch", "study_key": key,
                            "jaw": jaw, "convention": f"seg_canonical_{jaw}", "units": "mm", "state": state,
                            "defined_by": ids})
        for r in acc:
            if r["study_key"] != key:
                continue
            for jaw in r["observations"].get("occlusal_planes", []):
                out.append({"frame_id": f"occlusal_plane:{key}:{jaw}", "kind": "named_system",
                            "system": "occlusal_plane", "study_key": key, "jaw": jaw, "units": "mm",
                            "state": "defined", "defined_by": [r["result_id"]]})
            if r["observations"].get("reference_3d"):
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


def _points(doc: dict, frame: str) -> list:
    """The data's own points in a frame, where a closure error matters: the crown centroids dental-seg writes for a
    scan of that jaw, the crown centres dental-ct writes for a CBCT; none for another frame (no number then)."""
    kind, _, rest = frame.partition(":")
    key, _, jaw = rest.partition(":")
    pts = []
    for r in doc["module_results"]:
        if not r["accepted"] or r["study_key"] != key:
            continue
        if (kind == "scan" and r["kind"] == "scan_segmentation" and r["observations"].get("jaw") == jaw) or \
                (kind == "study" and r["kind"] == "cbct_analysis"):
            pts += [tuple(p) for _, p in sorted(r["observations"].get("tooth_centroids", {}).items())]
    return pts


def cycles(doc: dict, params) -> list[dict]:
    """The cycles of the graph and their closure checks (docs/phase2.md, section 1): above the bound, or with the
    bound unset, no edge of a cycle is geometric."""
    try:
        graph = FR.Graph([FR.Edge(t["transform_id"], t["from"], t["to"], t["body"], t["matrix"], t["method"])
                          for t in doc["transforms"]])
    except ValueError:
        return []
    bound = params.value("cycle_closure_mm")
    out = []
    for c in graph.cycles(lambda f: _points(doc, f)):
        err = None if c["closure_mm"] is None else round(c["closure_mm"], 6)
        if err is None:
            state, codes = "not_assessed", ["no_points"]
        elif bound is None:
            state, codes = "not_assessed", ["param_not_set:cycle_closure_mm", f"closure_mm={err}"]
        else:
            state, codes = ("passed" if err <= bound else "failed"), [f"closure_mm={err}"]
        out.append({"body": c["body"], "from": c["from"], "to": c["to"], "transforms": c["edges"],
                    "points": c["points"], "state": state, "codes": codes})
    return out


def derive(doc: dict, params) -> dict:
    """Every derived part of the registration of `doc`: {"registrations": [their derived fields],
    "transform_levels": {transform id: level}, "cycles", "frames", "links", "tooth_map"}."""
    regs = []
    for reg in doc["registrations"]:
        checks = registration_checks(doc, reg, params)
        level = "geometric" if all(c["state"] == "passed" for c in checks) else "approximate"
        ident = next(c for c in checks if c["check"] == "identity")
        regs.append({"checks": checks, "side": side_state(checks),
                     "identity": {"passed": "consistent", "failed": "pair_inconsistent"}.get(ident["state"],
                                                                                            "not_assessed"),
                     "level": level, "teeth": tooth_states(reg, level)})
    by_reg = {r["registration_id"]: d for r, d in zip(doc["registrations"], regs)}
    cyc = cycles(doc, params)
    in_open_cycle = {t for c in cyc if c["state"] != "passed" for t in c["transforms"]}
    levels = {}
    for t in doc["transforms"]:
        lv = by_reg[t["registration_id"]]["level"] if t["registration_id"] in by_reg else "approximate"
        levels[t["transform_id"]] = "approximate" if t["transform_id"] in in_open_cycle else lv
    return {"registrations": regs, "transform_levels": levels, "cycles": cyc, "frames": frame_register(doc),
            "links": links(doc, levels, by_reg), "tooth_map": tooth_map(doc, by_reg)}


DERIVED = ("checks", "side", "identity", "level")            # the derived fields of a registration
DERIVED_TOOTH = ("state", "reasons", "marks", "level")         # and of each of its teeth


def apply(doc: dict, params) -> dict:
    """Write the derived parts of the registration into `doc` (the builder)."""
    d = derive(doc, params)
    for reg, dr in zip(doc["registrations"], d["registrations"]):
        reg.update({k: dr[k] for k in DERIVED})
        for t, dt in zip(reg["teeth"], dr["teeth"]):
            t.update(dt)
    for t in doc["transforms"]:
        t["level"] = d["transform_levels"][t["transform_id"]]
    for k in ("cycles", "frames", "links", "tooth_map"):
        doc[k] = d[k]
    return doc


def derived_problems(doc: dict, params) -> list[str]:
    """The derived parts of the registration in `doc` against what this package derives from its observations, the
    declarations and `params` (the parser)."""
    d = derive(doc, params)
    out = []
    for reg, dr in zip(doc["registrations"], d["registrations"]):
        for k in DERIVED:
            if reg.get(k) != dr[k]:
                out.append(f"registration {reg['registration_id']}: its {k} is not the derived one")
        for t, dt in zip(reg["teeth"], dr["teeth"]):
            if any(t.get(k) != dt[k] for k in DERIVED_TOOTH):
                out.append(f"registration {reg['registration_id']}: tooth {t['fdi']} is not as derived")
    for t in doc["transforms"]:
        if t.get("level") != d["transform_levels"].get(t["transform_id"]):
            out.append(f"transform {t['transform_id']}: its level is not the derived one")
    for k in ("cycles", "frames", "links", "tooth_map"):
        if doc[k] != d[k]:
            out.append(f"{k} differ from what the registrations and results give")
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
        kinds = {"scan_result": "scan_segmentation", "cbct_result": "cbct_analysis",
                 "scan_frame_result": "cbct_planner_scan_frame", "lps_planner_result": "cbct_planner_lps"}
        for key, kind in kinds.items():
            r = res.get(reg["pairing"][key]) if reg["pairing"][key] else None
            if reg["pairing"][key] is not None and (r is None or not r["accepted"] or r["kind"] != kind):
                out.append(f"registration {rid}: its {key} is not an accepted {kind} result")
            if key != "scan_result" and r is not None and r["study_key"] != reg["cbct_study"]:
                out.append(f"registration {rid}: its {key} is of another study")
        seg = res.get(reg["pairing"]["scan_result"]) if reg["pairing"]["scan_result"] else None
        if (seg["study_key"] if seg else None) != reg["scan_study"]:
            out.append(f"registration {rid}: its scan study is not its scan result's")
        if reg["transform_id"] is not None and reg["transform_id"] != f"t-{rid}":
            out.append(f"registration {rid}: its transform is not its own")
    ids = set()
    for t in doc["transforms"]:
        tid = t["transform_id"]
        if tid in ids:
            out.append(f"duplicate transform: {tid}")
        ids.add(tid)
        reg = regs.get(t["registration_id"])
        if reg is None or reg["transform_id"] != tid or t["from"] != f"scan:{reg['scan_study']}:{reg['jaw']}" \
                or t["to"] != f"study:{reg['cbct_study']}" or t["body"] != reg["body"] \
                or t["source"] != {"result_id": reg["result_id"], "pointer": f"/{reg['jaw']}/transform_scan_to_cbct"}:
            out.append(f"transform {tid}: not the edge of its registration")
        bad = FR.problems(t["matrix"])
        if bad:
            out.append(f"transform {tid}: not a rigid transform ({', '.join(bad)})")
    for reg in doc["registrations"]:
        if reg["transform_id"] is not None and reg["transform_id"] not in ids:
            out.append(f"registration {reg['registration_id']}: its transform is missing")
    return out


def links(doc: dict, levels: dict, by_reg: dict) -> list[dict]:
    """The link of every dataset to the avatar (brief 5.3): a CBCT that defines the patient frame is in it; a scan's
    jaw is placed through its edge to that CBCT (the edge's level, its side outcome, and the mandible state of the
    CBCT it stands in); a second CBCT, a photo, a cephalogram, an MRI are semantic in v1; the two jaws of one scan
    visit are a semantic pair «оклюзію не перевірено» (no edge between the scans: section 3)."""
    state, by = patient_frame(doc)
    patient = by[0] if state == "defined" else None
    studies = {s["study_key"]: s for s in doc["studies"]}
    regs = {r["registration_id"]: r for r in doc["registrations"]}
    frames_ = {f["frame_id"]: f for f in frame_register(doc)}
    out = []
    for s in doc["studies"]:
        key, m = s["study_key"], s["modality"]
        if m == "cbct":
            here = f"study:{key}"
            if here == patient:
                out.append({"link_id": here, "study_key": key, "level": "geometric", "path": [], "side": "confirmed",
                            "reasons": []})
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
                    out.append({"link_id": here, "study_key": key, "jaw": jaw, "level": "semantic", "path": [],
                                "side": "not_confirmed", "reasons": [reason]})
                    continue
                best = min(cands, key=lambda t: (FR.LEVELS.index(levels[t["transform_id"]]), t["transform_id"]))
                reg = regs[best["registration_id"]]
                ct_key = reg["cbct_study"]
                out.append({"link_id": here, "study_key": key, "jaw": jaw, "level": levels[best["transform_id"]],
                            "path": [best["transform_id"]], "side": by_reg[best["registration_id"]]["side"],
                            "placed_as_in": {"study_key": ct_key,
                                             "mandible_state": studies[ct_key]["mandible_state"]},
                            "reasons": []})
            if len(jaws) == 2:
                out.append({"link_id": f"occlusion:{key}", "study_key": key, "level": "semantic", "path": [],
                            "side": "not_confirmed", "reasons": ["occlusion_not_verified"]})
        elif m in ("photo", "ceph", "tmj_mri"):
            out.append({"link_id": f"study:{key}", "study_key": key, "level": "semantic", "path": [],
                        "side": "not_confirmed", "reasons": ["semantic_in_v1"]})
        elif m == "face_scan":
            out.append({"link_id": f"study:{key}", "study_key": key, "level": "semantic", "path": [],
                        "side": "not_confirmed", "reasons": ["not_implemented_in_this_version"]})
    return out


def tooth_map(doc: dict, by_reg: dict) -> list[dict]:
    """The tooth correspondence across modalities (brief 5.2): per number, the results that hold the tooth (a scan's
    dental-seg document, a CBCT's dental-ct analysis) and, per registration that has it, its state. A difference is
    a contradiction (`contradictions`), never a renumbering."""
    held: dict = {}
    for r in doc["module_results"]:
        if r["accepted"]:
            for t in r["observations"].get("teeth", []):
                held.setdefault(t, set()).add(r["result_id"])
    regs: dict = {}
    for reg in doc["registrations"]:
        for t, d in zip(reg["teeth"], by_reg[reg["registration_id"]]["teeth"]):
            regs.setdefault(t["fdi"], []).append({"registration_id": reg["registration_id"], "state": d["state"]})
    return [{"fdi": f, "held_by": sorted(held.get(f, ())), "registrations": sorted(
        regs.get(f, []), key=lambda x: x["registration_id"])} for f in sorted(set(held) | set(regs))]


def contradictions(doc: dict) -> list[dict]:
    """The contradictions of the registrations (brief 5.6; docs/phase2.md, sections 6, 7, 9): every tooth one study
    holds and the other does not (`tooth_presence`), every crown on another CBCT tooth (`tooth_numbering`), every pair
    whose side the modules contradict (`laterality`), with both sources and both dates. Each withholds the link of
    the two studies (`link`), not their own results; the clinician names the cause, the platform never does."""
    res = _results(doc)
    days = {s["study_key"]: s["days_from_anchor"] for s in doc["studies"]}
    found = []
    for reg in doc["registrations"]:
        p = reg["pairing"]
        if not (p["scan_result"] and p["cbct_result"]) or not reg["module_values"]["registered"]:
            continue
        sources = sorted({p["scan_result"], p["cbct_result"], reg["result_id"]})
        if not all(res[s]["accepted"] for s in sources):
            continue
        dates = [f"registration={reg['registration_id']}",
                 f"{reg['scan_study']}.days_from_anchor={days.get(reg['scan_study'])}",
                 f"{reg['cbct_study']}.days_from_anchor={days.get(reg['cbct_study'])}"]
        for cause in identity_causes(doc, reg) or []:
            if cause.startswith("scan_tooth_not_in_cbct:"):
                found.append(("tooth_presence", sources, [f"fdi={cause.split(':')[1]}", "held_by=scan", *dates]))
            elif cause.startswith("cbct_tooth_not_in_scan:"):
                found.append(("tooth_presence", sources, [f"fdi={cause.split(':')[1]}", "held_by=cbct", *dates]))
            elif cause.startswith("numbering:"):
                _, scan, cbct = cause.split(":")
                found.append(("tooth_numbering", sources, [f"scan_fdi={scan.split('=')[1]}",
                                                           f"cbct_fdi={cbct.split('=')[1]}", *dates]))
        mv = reg["module_values"]
        seg_flags = res[p["scan_result"]]["observations"].get("mirror_flags") or []
        if mv["handedness"] == "mirrored_copy_fits_better" or mv["dental_seg_flag"] or mv["possibly_mirrored"] \
                or seg_flags:
            found.append(("laterality", sources, [f"handedness={mv['handedness']}",
                                                  *(f"dental_seg:{c}" for c in seg_flags),
                                                  *(["dental_seg_flag"] if mv["dental_seg_flag"] else []), *dates]))
    return [{"topic": t, "sources": s, "codes": c, "withholds": "link"} for t, s, c in found]


# ------------------------------------------------------------------------------------------------- time
def layers_on(doc: dict, day: int, params) -> list[dict]:
    """The avatar's state on a chosen day (docs/phase2.md, section 8): per layer the latest dated study not later
    than that day, with its age; a study with no day, or whose day a contradiction withholds, is «дата невідома» and
    takes no part in the choice. The allowed age is the parameter `max_layer_age_days`; unset, the age is shown and
    its check is not assessed."""
    withheld = {s for c in doc["contradictions"] if c["withholds"] == "date" for s in c["sources"]}
    res = _results(doc)
    withheld_studies = {res[s]["study_key"] for s in withheld if s in res}
    bound = params.value("max_layer_age_days")
    layers: dict = {}
    for s in doc["studies"]:
        key, m = s["study_key"], s["modality"]
        if m == "attachment":
            continue
        names = [f"crowns_{j}" for j in JAWS if any(
            r["accepted"] and r["study_key"] == key and r["observations"].get("jaw") == j
            for r in doc["module_results"])] if m == "intraoral_scan" else [m]
        for name in names:
            layers.setdefault(name, []).append(s)
    out = []
    for name, studies in sorted(layers.items()):
        dated = [s for s in studies if s["days_from_anchor"] is not None and s["study_key"] not in withheld_studies]
        undated = sorted(s["study_key"] for s in studies if s not in dated)
        before = [s for s in dated if s["days_from_anchor"] <= day]
        if not before:
            out.append({"layer": name, "study_key": None, "age_days": None, "age_check": "not_assessed",
                        "codes": ["no_dated_study_on_or_before_the_day"], "undated": undated})
            continue
        s = max(before, key=lambda s: (s["days_from_anchor"], s["study_key"]))
        age = day - s["days_from_anchor"]
        if bound is None:
            check, codes = "not_assessed", ["param_not_set:max_layer_age_days"]
        else:
            check, codes = ("passed", []) if age <= bound else ("failed", [f"age_days={age}"])
        out.append({"layer": name, "study_key": s["study_key"], "age_days": age, "age_check": check, "codes": codes,
                    "undated": undated})
    return out
