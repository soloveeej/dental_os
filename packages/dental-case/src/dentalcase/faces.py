"""A face scan in the case's one coordinate system (phase 4; brief 8, 5.3, 5.4, 10; docs/phase4.md; decisions
Д-94…Д-96, Д-100…).

What is observed and what is derived, as for dental-ct's fusion (`registration.py`):

- `observe()` (the builder) makes a **face registration** per accepted `face_registration` result of dental-face:
  what the module wrote (`module_values`) and the results it pairs with - found by content, never by a name: the
  face scan result of its own study that names the surface it placed (the moving one); the dental-seg documents of
  the mesh it placed it on, or the face scan result of another study that names the fixed surface. A registration
  that converged and whose both ends are in the case gives an **edge** among the transforms: the module's rigid
  matrix as written, its scale a number apart (`p_to = scale · R · p_from + t`).
- `derive()` (the builder and the parser) gives the rest from the document, the declarations, the contradictions and
  the parameters: the checks of each registration, its identity and side outcomes, its marks and its level, and
  the scale of every face scan (`scales`). The parser derives them again and refuses a document that differs.

The rules (docs/phase4.md, section 4):

- **The scale is never assumed** (brief 8; PLT-FACE-01). A face scan's own units are millimetres only where an
  independent reference says so: the scanner's passport calibration declared at dental-face's import, or the teeth -
  a registration with the upper jaw's scan whose inputs, state and fit hold and whose factor is within the platform's
  tolerance of 1. A factor outside it is a `mismatch`, whatever was declared. Otherwise `unverified`: display only,
  no geometric link.
- **The platform draws no conclusion on who a person is from the shape of a face** (brief 10): the identity of a
  pair of two face scans is never assessed by it - the clinician confirms. With the teeth, the identity is
  consistent only when the fit and the scale hold; a fit beyond its bounds is an inconsistency, whose cause the
  clinician names.
- **The side**: `agrees` only when dental-face found its mirrored copy fitting worse - no sign of mirroring found,
  never a verified side; a mirrored copy that fits better is a conflict and a contradiction; `undetermined` (a
  symmetric arch, a forehead) leaves the side not cross-checked, with the mark `mirror_not_excluded`.
- **The level** of an edge is geometric only when every check passed; a confirmation of the clinician never makes
  it so. Every number a check needs is a parameter, unset in the shipped file: each such check is «не оцінено».
- Only the upper jaw: the face is tied to the cranium's body through the maxilla's teeth (brief 5.3).
"""
from __future__ import annotations

from . import vocab

BODY = "cranium"            # brief 5.3: the face moves with the cranium; the upper teeth are the maxilla's
JAW = "upper"
POINTER = "/transform_moving_to_fixed"
METHOD = {"face_to_scan": "dental-face_teeth", "face_to_face": "dental-face_region"}
UNITS = {"face_to_scan": "mm", "face_to_face": "fixed_as_exported"}
DERIVED = ("checks", "side", "marks", "identity", "level")
# the worst first (registration.IDENTITY_WORST, SIDE_WORST: the same orders)
IDENTITY_WORST = ("pair_inconsistent", "not_assessed", "confirmed_by_clinician", "consistent")
SIDE_WORST = ("laterality_conflict", "laterality_not_cross_checked", "confirmed_by_clinician", "agrees")
SCALE_WORST = ("mismatch", "unverified", "verified")
# the stops of a link, in the order they are named
STOPS = ("pair_inconsistent", "laterality_conflict", "contradiction_unresolved", "awaiting_clinician",
         "scan_not_placed")
MAX_PATH = 3                # face edges on a link's path at most (a state through another state to the retractor scan)
BOUNDS = {"face_to_scan": ("face_teeth_fit_median_mm", "face_teeth_fit_p95_mm"),
          "face_to_face": ("face_states_fit_median_mm", "face_states_fit_p95_mm")}
GAPS = {"face_to_scan": "face_scan_max_gap_days", "face_to_face": "face_states_max_gap_days"}
FIT_FLOORS = ("face_fit_min_stability", "face_fit_min_used_fraction")
# what of a fit beyond its bounds says that the two surfaces are not one anatomy (the residual, the share of the
# near points the fit could use); a region that lets the surfaces slide says nothing either way
INCONSISTENT = ("residual_median_above_bound", "residual_p95_above_bound", "used_fraction_below_bound")


def _check(name: str, state: str, *codes: str) -> dict:
    return {"check": name, "state": state, "codes": list(codes)}


def _r(x: float, digits: int = 4) -> float:
    """A number of a code: rounded, so that a code holds no long run of digits."""
    return round(float(x), digits)


SCAN_FACTS = ("face_state", "surface_sha256", "surface_vertices", "surface_triangles", "scale_declared")
REGISTRATION_FACTS = ("registration_kind", "registered", "moving_surface_sha256", "fixed_sha256")


def face_scans(results: list[dict]) -> list[dict]:
    """The accepted face scan results that hold their own facts (the adapter writes them all; the parser refuses
    an accepted one without them: `structure_problems`)."""
    return [r for r in results if r["accepted"] and r["kind"] == "face_scan"
            and all(k in (r["observations"] or {}) for k in SCAN_FACTS)]


def scan_documents(results: list[dict], sha256: str) -> list[dict]:
    """The accepted dental-seg documents of the mesh with this sha256 (dental-seg's own record of its input)."""
    return [r for r in results if r["accepted"] and r["kind"] == "scan_segmentation"
            and (r["observations"] or {}).get("input_sha256") == sha256]


def study_state(results: list[dict], study_key: str) -> str:
    """A face study's state (Д-95): its accepted face scan results' own when they are of one surface and say one
    state; `unknown` with no accepted result, with two surfaces, or with two states said of one surface."""
    scans = [r for r in face_scans(results) if r["study_key"] == study_key]
    states = {r["observations"]["face_state"] for r in scans}
    surfaces = {r["observations"]["surface_sha256"] for r in scans}
    return next(iter(states)) if len(states) == 1 and len(surfaces) == 1 else "unknown"


def pair_of(reg: dict) -> tuple:
    """The pair a face registration is of: the face study that was placed and the study it was placed on."""
    return ("face", reg["face_study"], reg["with_study"])


def subject_of(reg: dict) -> dict:
    return {"face_study": reg["face_study"], "with_study": reg["with_study"]}


# ------------------------------------------------------------------------------------------------- observation
def pairing(results: list[dict], result: dict, mv: dict) -> dict:
    """What a registration's two ends are in the case, by content: `moving_result` - the face scan result of the
    registration's own study that names the surface placed; `fixed` - the dental-seg documents of the mesh, or the
    face scan results of another study that name the fixed surface, with their one study (`with_study`; none when
    they are of several studies or of none) and the first of them (`fixed_result`); `to` - the frame the edge ends
    in: the scan's upper jaw (only when every document of the mesh says upper), or the fixed face scan's."""
    scans = face_scans(results)
    moving = [r for r in scans if r["study_key"] == result["study_key"]
              and r["observations"]["surface_sha256"] == mv["moving_surface_sha256"]]
    if mv["fixed_kind"] == "intraoral_scan":
        fixed = scan_documents(results, mv["fixed_sha256"])
    else:
        fixed = [r for r in scans if r["study_key"] != result["study_key"]
                 and r["observations"]["surface_sha256"] == mv["fixed_sha256"]]
    studies = sorted({r["study_key"] for r in fixed})
    with_study = studies[0] if len(studies) == 1 else None
    to = None
    if with_study is not None and mv["fixed_kind"] == "face_scan":
        to = f"face:{with_study}"
    elif with_study is not None and all((r["observations"] or {}).get("jaw") == JAW for r in fixed):
        to = f"scan:{with_study}:{JAW}"
    return {"moving_result": moving[0]["result_id"] if moving else None,
            "fixed_result": fixed[0]["result_id"] if fixed and with_study is not None else None,
            "with_study": with_study, "to": to, "fixed": [r["result_id"] for r in fixed],
            "fixed_studies": len(studies)}


def _values(g: dict) -> tuple[dict, dict]:
    """(module_values, their nulls) of a registration from what the adapter read of its file."""
    registered = g["registered"]
    mv = {"registered": registered, "reason": g["reason"], "method": g["method"], "moving_state": g["moving_state"],
          "moving_surface_sha256": g["moving_surface_sha256"], "fixed_kind": g["fixed_kind"],
          "fixed_sha256": g["fixed_sha256"], "fixed_state": g["fixed_state"], "region": g["region"],
          "start": dict(g["start"]), "scale_estimated": g["scale_estimated"], "scale": g["scale"], "fit": g["fit"],
          "mirror": dict(g["mirror"])}
    n: dict = {}
    if mv["reason"] is None:
        n["module_values/reason"] = {"reason": "not_applicable"}
    if mv["fixed_state"] is None:
        n["module_values/fixed_state"] = {"reason": "not_applicable", "codes": ["fixed.kind=intraoral_scan"]}
    if mv["region"] is None:
        n["module_values/region"] = {"reason": "not_applicable", "codes": [f"kind={g['kind']}"]}
    if mv["start"]["pairs"] is None:
        n["module_values/start/pairs"] = {"reason": "not_applicable", "codes": [f"start.kind={mv['start']['kind']}"]}
    for name in ("scale", "fit"):
        if mv[name] is None:
            n[f"module_values/{name}"] = {"reason": "not_applicable", "codes": ["registered=false"]}
    for name in ("cost_given", "cost_mirrored"):
        if mv["mirror"][name] is None:
            n[f"module_values/mirror/{name}"] = {"reason": "not_applicable" if not registered
                                                 else "not_provided_by_module"}
    return mv, n


def observe(results: list[dict], geometry: dict) -> tuple[list[dict], list[dict], list[dict], list[dict]]:
    """(face registrations, their edges, the registrations' nulls, the edges' nulls) of the case. `results`: the
    module results as the builder made them; `geometry`: result id -> what the adapter read of a dental-face
    registration (`adapters.face_geometry`). Nulls: one dict per record, field path -> {"reason", "codes"}."""
    regs, edges, nulls, edge_nulls = [], [], [], []
    by_id = {r["result_id"]: r for r in results}
    for f in results:
        if not f["accepted"] or f["kind"] != "face_registration":
            continue
        g = geometry[f["result_id"]]
        mv, n = _values(g)
        p = pairing(results, f, mv)
        tid = f"t-{f['result_id']}" if mv["registered"] and p["moving_result"] and p["to"] else None
        regs.append({"face_registration_id": f["result_id"], "result_id": f["result_id"], "kind": g["kind"],
                     "face_study": f["study_key"], "with_study": p["with_study"],
                     "pairing": {"moving_result": p["moving_result"], "fixed_result": p["fixed_result"]},
                     "module_values": mv, "transform_id": tid})
        if p["with_study"] is None:
            n["with_study"] = {"reason": "data_missing", "codes": [f"candidates={len(p['fixed'])}",
                                                                 f"studies={p['fixed_studies']}"]}
        if p["moving_result"] is None:
            n["pairing/moving_result"] = {"reason": "data_missing", "codes": ["face_scan_of_the_surface=null"]}
        if p["fixed_result"] is None:
            n["pairing/fixed_result"] = {"reason": "data_missing", "codes": [f"candidates={len(p['fixed'])}"]}
        if tid is None:
            n["transform_id"] = {"reason": "not_applicable" if not mv["registered"] else "data_missing",
                                 "codes": ["registered=false"] if not mv["registered"] else
                                 [c for c, miss in (("moving_result=null", p["moving_result"] is None),
                                                    ("fixed_frame=null", p["to"] is None)) if miss]}
        nulls.append(n)
        if tid is not None:
            inputs = sorted({f["sha256"], by_id[p["moving_result"]]["sha256"]} | {by_id[i]["sha256"] for i in p["fixed"]})
            edges.append({"transform_id": tid, "from": f"face:{f['study_key']}", "to": p["to"], "body": BODY,
                          "matrix": g["matrix"], "units": UNITS[g["kind"]], "scale": mv["scale"],
                          "method": METHOD[g["kind"]],
                          "source": {"result_id": f["result_id"], "pointer": POINTER},
                          "registration_id": f["result_id"], "inputs_sha256": inputs,
                          "residual": {"kind": "surface_fit", "median": mv["fit"]["residual_median"],
                                       "p95": mv["fit"]["residual_p95"]}})
            edge_nulls.append({})
    return regs, edges, nulls, edge_nulls


# ------------------------------------------------------------------------------------------------- derivation
def _scan_frame_defined(doc: dict, study: str) -> bool:
    """`registration.frame_register`'s rule for a scan's jaw: every dental-seg result of the jaw in the study is of
    one mesh, each naming it."""
    mine = [r for r in doc["module_results"] if r["accepted"] and r["study_key"] == study
            and r["kind"] == "scan_segmentation" and (r["observations"] or {}).get("jaw") == JAW]
    meshes = {(r["observations"] or {}).get("input_sha256") for r in mine}
    return bool(mine) and len(meshes) == 1 and None not in meshes


def _inputs_check(doc: dict, reg: dict) -> dict:
    mv, res = reg["module_values"], {r["result_id"]: r for r in doc["module_results"]}
    p = pairing(doc["module_results"], res[reg["result_id"]], mv)
    codes = []
    if p["moving_result"] is None:
        codes.append("moving_surface_not_in_its_study")
    if reg["kind"] == "face_to_scan":
        docs = [res[i] for i in p["fixed"]]
        if not docs:
            codes.append("scan_mesh_not_in_case")
        else:
            if p["fixed_studies"] > 1:
                codes.append("scan_mesh_in_several_studies")
            if any((d["observations"] or {}).get("jaw") != JAW for d in docs):
                codes.append("scan_of_another_jaw")
            if any((d["observations"] or {}).get("units_mm") is not True for d in docs):
                codes.append("scan_units_not_mm")
            if all(d["whole_result_blocked"] for d in docs):
                codes.append("scan_document_withheld")
            if p["with_study"] is not None and not _scan_frame_defined(doc, p["with_study"]):
                codes.append("scan_frames_ambiguous")
    else:
        if not p["fixed"]:
            codes.append("fixed_surface_not_in_another_study")
        elif p["fixed_studies"] > 1:
            codes.append("fixed_surface_in_several_studies")
    return _check("face_inputs", "failed" if codes else "passed", *codes)


def _state_check(doc: dict, reg: dict) -> dict:
    """With the teeth: the scan placed is a retractor scan by its own result, and the registration says the same."""
    res = {r["result_id"]: r for r in doc["module_results"]}
    moving = res.get(reg["pairing"]["moving_result"]) if reg["pairing"]["moving_result"] else None
    if moving is None:
        return _check("face_state", "not_assessed", "moving_result=null")
    state, said = moving["observations"]["face_state"], reg["module_values"]["moving_state"]
    if state == "retractor" and said == "retractor":
        return _check("face_state", "passed", "state=retractor")
    return _check("face_state", "failed", f"state={state}", *([f"registration_state={said}"] if said != state else []))


def _region_check(reg: dict) -> dict:
    region = reg["module_values"]["region"]
    if region is None:
        return _check("face_region", "failed", "region=null")
    if region["name"] not in vocab.FACE_REGIONS:
        return _check("face_region", "failed", "region_not_known", f"region={region['name']}")
    return _check("face_region", "passed", f"region={region['name']}", f"triangles={region['triangles']}")


def _mirror_check(reg: dict) -> dict:
    mv = reg["module_values"]
    verdict = mv["mirror"]["verdict"]
    if not mv["registered"]:
        return _check("face_mirror", "not_assessed", "registered=false")
    if verdict == "given_fits_better":
        return _check("face_mirror", "passed", "mirror=given_fits_better")
    if verdict == "mirrored_copy_fits_better":
        return _check("face_mirror", "failed", "laterality_conflict", "mirror=mirrored_copy_fits_better")
    return _check("face_mirror", "failed", "mirror_not_excluded", f"mirror={verdict}")


def _fit_check(reg: dict, params, units_mm: bool) -> dict:
    """The residual of the points dental-face used within the bounds, and the fit itself to be trusted: the share of
    the near points it used and its stability at least their floors. Every bound a parameter; in the fixed
    surface's units, which must be millimetres for a bound in millimetres to say anything."""
    mv = reg["module_values"]
    if not mv["registered"]:
        return _check("face_fit", "failed", "registered=false", f"reason={mv['reason']}")
    fit = mv["fit"]
    values = [f"residual_median={_r(fit['residual_median'])}", f"residual_p95={_r(fit['residual_p95'])}",
              f"used_fraction={_r(fit['used_fraction'])}", f"stability={_r(fit['stability'])}",
              f"points_used={fit['points_used']}"]
    if not fit["converged"]:
        return _check("face_fit", "failed", "converged=false", *values)
    if not units_mm:
        return _check("face_fit", "not_assessed", "units_not_millimetres", *values)
    median, p95 = BOUNDS[reg["kind"]]
    unset = [k for k in (median, p95, *FIT_FLOORS) if params.value(k) is None]
    if unset:
        return _check("face_fit", "not_assessed", *(f"param_not_set:{k}" for k in unset), *values)
    found = [c for c, hit in (
        ("residual_median_above_bound", fit["residual_median"] > params.value(median)),
        ("residual_p95_above_bound", fit["residual_p95"] > params.value(p95)),
        ("used_fraction_below_bound", fit["used_fraction"] < params.value("face_fit_min_used_fraction")),
        ("stability_below_bound", fit["stability"] < params.value("face_fit_min_stability"))) if hit]
    return _check("face_fit", "failed" if found else "passed", *found, *values)


def _time_check(doc: dict, reg: dict, params) -> dict:
    from . import registration as R

    if reg["with_study"] is None:
        return _check("time", "not_assessed", "with_study=null")
    days = {s["study_key"]: s["days_from_anchor"] for s in doc["studies"]}
    keys = [reg["face_study"], reg["with_study"]]
    withheld = R._date_withheld(doc)
    unknown = [f"date_withheld:{k}" for k in keys if k in withheld] + \
        [f"undated:{k}" for k in keys if k not in withheld and days.get(k) is None]
    if unknown:
        return _check("time", "not_assessed", *unknown)
    gap = abs(days[keys[0]] - days[keys[1]])
    bound = params.value(GAPS[reg["kind"]])
    if bound is None:
        return _check("time", "not_assessed", f"param_not_set:{GAPS[reg['kind']]}", f"gap_days={gap}")
    return _check("time", "passed" if gap <= bound else "failed", f"gap_days={gap}")


def teeth_checks(doc: dict, reg: dict, params) -> list[dict]:
    """The checks of a registration with the upper jaw's scan (docs/phase4.md, section 4), in order."""
    mv = reg["module_values"]
    inputs = _inputs_check(doc, reg)
    out = [inputs, _state_check(doc, reg)]
    factor = None if mv["scale"] is None else f"scale_factor={_r(mv['scale'])}"
    tolerance = params.value("face_scale_tolerance")
    if not mv["registered"]:
        out.append(_check("face_scale", "not_assessed", "registered=false"))
    elif not mv["scale_estimated"]:
        out.append(_check("face_scale", "not_assessed", "scale_not_estimated", factor))
    elif tolerance is None:
        out.append(_check("face_scale", "not_assessed", "param_not_set:face_scale_tolerance", factor))
    elif abs(mv["scale"] - 1.0) <= tolerance:
        out.append(_check("face_scale", "passed", factor))
    else:
        out.append(_check("face_scale", "failed", "scale_mismatch", factor))
    out.append(_mirror_check(reg))
    # the scan's own units are millimetres by dental-seg's record (face_inputs: `scan_units_not_mm`)
    fit = _fit_check(reg, params, units_mm="scan_units_not_mm" not in inputs["codes"]
                     and "scan_mesh_not_in_case" not in inputs["codes"])
    out.append(fit)
    scale = out[2]
    if not mv["registered"]:
        out.append(_check("face_identity", "not_assessed", "not_registered"))
    elif fit["state"] == "failed" and set(fit["codes"]) & set(INCONSISTENT):
        out.append(_check("face_identity", "failed", *(c for c in fit["codes"] if c in INCONSISTENT)))
    elif all(c["state"] == "passed" for c in (out[0], out[1], scale, fit)):
        out.append(_check("face_identity", "passed"))
    else:
        why = [f"{c['check']}_{c['state']}" for c in (out[0], out[1], scale, fit) if c["state"] != "passed"]
        out.append(_check("face_identity", "not_assessed", *why))
    out.append(_time_check(doc, reg, params))
    return out


def states_checks(doc: dict, reg: dict, params, scales: dict) -> list[dict]:
    """The checks of a registration of two face scans (section 4). The fit is rigid: both scans must be in
    millimetres by their own references for its numbers to be millimetres. The identity is never assessed here
    (brief 10): no check of the platform concludes who a person is from a face."""
    mv = reg["module_values"]
    out = [_inputs_check(doc, reg), _region_check(reg)]
    keys = [reg["face_study"]] + ([reg["with_study"]] if reg["with_study"] else [])
    states = {k: scales.get(k, "unverified") for k in keys}
    if reg["with_study"] is None:
        out.append(_check("face_scale", "not_assessed", "with_study=null"))
    elif mv["scale_estimated"]:      # dental-face's fit between two face scans is rigid: another file is not read so
        out.append(_check("face_scale", "not_assessed", "scale_estimated_between_face_scans"))
    elif "mismatch" in states.values():
        out.append(_check("face_scale", "failed", *(f"scale_mismatch:{k}" for k, v in states.items()
                                                    if v == "mismatch")))
    elif all(v == "verified" for v in states.values()):
        out.append(_check("face_scale", "passed"))
    else:
        out.append(_check("face_scale", "not_assessed", *(f"scale_unverified:{k}" for k, v in states.items()
                                                          if v != "verified")))
    out.append(_mirror_check(reg))
    out.append(_fit_check(reg, params, units_mm=reg["with_study"] is not None
                          and scales.get(reg["with_study"]) == "verified"))
    out.append(_check("face_identity", "not_assessed", "faces_are_not_compared_for_identity"))
    out.append(_time_check(doc, reg, params))
    return out


def side_state(checks: list[dict]) -> tuple[str, list[str]]:
    """The side outcome of a face pair and its marks: a mirrored copy that fits better is a conflict; a check that
    cannot tell leaves the side not cross-checked, with the mark; `agrees` only when dental-face found its mirrored
    copy fitting worse (no sign of mirroring found - never a verified side). Whether the other end holds its own
    side is the link's matter (`links`)."""
    mirror = next(c for c in checks if c["check"] == "face_mirror")
    marks = ["mirror_not_excluded"] if mirror["state"] != "passed" else []
    if mirror["state"] == "failed" and "laterality_conflict" in mirror["codes"]:
        return "laterality_conflict", marks
    if mirror["state"] != "passed":
        return "laterality_not_cross_checked", marks
    return "agrees", []


def scale_states(doc: dict, checks_of: dict) -> dict:
    """{face study: `verified` | `unverified` | `mismatch`}: verified by the scanner's passport calibration declared
    at import (every accepted result of the study's one surface says so), or by the teeth - a registration with a
    scan whose inputs, state, fit and scale checks all passed; a registration with the teeth whose scale check failed
    is a mismatch, whatever was declared. `checks_of`: face registration id -> its checks (those with the teeth)."""
    out = {}
    for s in doc["studies"]:
        if s["modality"] != "face_scan":
            continue
        key = s["study_key"]
        scans = [r for r in face_scans(doc["module_results"]) if r["study_key"] == key]
        declared = bool(scans) and len({r["observations"]["surface_sha256"] for r in scans}) == 1 \
            and all(r["observations"].get("scale_declared") is True for r in scans)
        by_teeth, mismatch = False, False
        for reg in doc["face_registrations"]:
            if reg["kind"] != "face_to_scan" or reg["face_study"] != key:
                continue
            by = {c["check"]: c["state"] for c in checks_of[reg["face_registration_id"]]}
            if by["face_scale"] == "failed":
                mismatch = True
            if all(by[k] == "passed" for k in ("face_inputs", "face_state", "face_scale", "face_fit")):
                by_teeth = True
        out[key] = "mismatch" if mismatch else ("verified" if declared or by_teeth else "unverified")
    return out


def derive(doc: dict, params, decisions: dict) -> dict:
    """{"registrations": [the derived fields of each face registration], "platform": {id: (identity, side)} as the
    platform's own checks give them, "scales": {face study: scale state}}. The registrations with the teeth first:
    the scales of the scans rest on them, and the checks between two face scans on those scales. `decisions`:
    `review.pair_decisions(doc)`."""
    from . import review as REV

    checks_of: dict = {}
    for reg in doc["face_registrations"]:
        if reg["kind"] == "face_to_scan":
            checks_of[reg["face_registration_id"]] = teeth_checks(doc, reg, params)
    scales = scale_states(doc, checks_of)
    for reg in doc["face_registrations"]:
        if reg["kind"] == "face_to_face":
            checks_of[reg["face_registration_id"]] = states_checks(doc, reg, params, scales)
    regs, platform = [], {}
    for reg in doc["face_registrations"]:
        checks = checks_of[reg["face_registration_id"]]
        side, marks = side_state(checks)
        ident = next(c for c in checks if c["check"] == "face_identity")["state"]
        identity = {"passed": "consistent", "failed": "pair_inconsistent"}.get(ident, "not_assessed")
        platform[reg["face_registration_id"]] = (identity, side)
        identity, side = REV.decided(decisions.get(pair_of(reg), {}), identity, side)
        regs.append({"checks": checks, "side": side, "marks": marks, "identity": identity,
                     "level": "geometric" if all(c["state"] == "passed" for c in checks) else "approximate"})
    return {"registrations": regs, "platform": platform, "scales": scales}


# ------------------------------------------------------------------------------------------------- frames, links
def frames(doc: dict, scales: dict) -> list[dict]:
    """The frame of every face study: defined by the accepted results of its one surface, ambiguous with two
    surfaces, not defined without a result; its units millimetres only where its scale is verified."""
    out = []
    for s in doc["studies"]:
        if s["modality"] != "face_scan":
            continue
        key = s["study_key"]
        scans = [r for r in face_scans(doc["module_results"]) if r["study_key"] == key]
        surfaces = {r["observations"]["surface_sha256"] for r in scans}
        scale = scales.get(key, "unverified")
        out.append({"frame_id": f"face:{key}", "kind": "face_scan", "study_key": key,
                    "convention": "face_as_exported", "units": "mm" if scale == "verified" else "as_exported",
                    "scale": scale,
                    "state": "not_defined" if not scans else ("defined" if len(surfaces) == 1 else "ambiguous"),
                    "defined_by": sorted(r["result_id"] for r in scans)})
    return out


def stopped_by_contradiction(doc: dict, reg: dict) -> bool:
    """An unresolved contradiction stops a face pair: one that withholds a face result the pair rests on (the
    registration, either face scan) or its numbers, and one that withholds the link and names this registration (a
    mirrored copy that fits better). A contradiction on the scan's own document acts through the scan's own link."""
    res = {r["result_id"]: r for r in doc["module_results"]}
    own = {reg["result_id"], reg["pairing"]["moving_result"]}
    fixed = res.get(reg["pairing"]["fixed_result"]) if reg["pairing"]["fixed_result"] else None
    if fixed is not None and fixed["kind"] == "face_scan":
        own.add(fixed["result_id"])
    own.discard(None)
    for c in doc["contradictions"]:
        if c["resolved"]:
            continue
        if c["withholds"] in ("result", "numbers") and set(c["sources"]) & own:
            return True
        if c["withholds"] == "link" and reg["result_id"] in c["sources"]:
            return True
    return False


def _paths(doc: dict, here: str, placed_scans: set) -> list[list[dict]]:
    """Every simple path of face edges from the face frame `here` to the upper-jaw frame of a scan, walked either
    way between two face scans, at most MAX_PATH edges; those that end at a placed scan first, the shorter first."""
    edges = [t for t in doc["transforms"] if t["method"] in METHOD.values()]
    out: list[list[dict]] = []

    def walk(at: str, seen: set, path: list):
        for t in edges:
            if t["from"] == at and t["to"].startswith("scan:"):
                out.append(path + [t])
        if len(path) + 1 >= MAX_PATH:
            return
        for t in edges:
            for a, b in ((t["from"], t["to"]), (t["to"], t["from"])):
                if a == at and b.startswith("face:") and b not in seen:
                    walk(b, seen | {b}, path + [t])

    walk(here, {here}, [])
    return sorted(out, key=lambda p: (p[-1]["to"] not in placed_scans, len(p), [t["transform_id"] for t in p]))


def links(doc: dict, levels: dict, by_face: dict, scan_links: dict, scales: dict) -> list[dict]:
    """The link of every face study to the avatar (docs/phase4.md, section 4): its path to the patient frame through
    the upper jaw of a scan - for another state, through the retractor scan first - at the worst level of the path.
    Stopped (semantic, no path) when a pair on the path is inconsistent, its sides conflict, a contradiction
    withholds it, it waits for the clinician (an identity not assessed, a side not cross-checked), or the scan's own
    jaw is not placed. Every registration of a pair on the path is weighed (two registrations of one pair are one
    pair); of several paths the first that is not stopped places the scan. `by_face`: face registration id -> its
    derived fields; `scan_links`: link id -> the links of the scans' jaws."""
    regs = {r["face_registration_id"]: r for r in doc["face_registrations"]}
    frame_of = {f["frame_id"]: f for f in frames(doc, scales)}
    placed_scans = {k for k, x in scan_links.items() if x["path"]}
    out = []
    for s in doc["studies"]:
        if s["modality"] != "face_scan":
            continue
        key = s["study_key"]
        here = f"face:{key}"
        link = {"link_id": here, "study_key": key, "level": "semantic", "path": [], "side": "not_confirmed",
                "reasons": [], "scale": scales.get(key, "unverified")}
        state = frame_of[here]["state"]
        if state != "defined":
            link["reasons"] = ["no_result" if state == "not_defined" else "face_frames_ambiguous"]
            out.append(link)
            continue
        found = []
        for path in _paths(doc, here, placed_scans):
            pairs = {pair_of(regs[t["registration_id"]]) for t in path}
            weighed = [(g, by_face[g["face_registration_id"]]) for g in doc["face_registrations"]
                       if pair_of(g) in pairs]
            scan = scan_links.get(path[-1]["to"]) or {"path": [], "reasons": ["no_result"]}
            sides = [d["side"] for _, d in weighed] + ([scan["side"]] if scan["path"] and scan["side"] in SIDE_WORST
                                                      else [])
            idents = [d["identity"] for _, d in weighed] + ([scan["identity"]] if scan["path"] and "identity" in scan
                                                           else [])
            side, ident = min(sides, key=SIDE_WORST.index), min(idents, key=IDENTITY_WORST.index)
            stops = [r for r, hit in (
                ("pair_inconsistent", any(d["identity"] == "pair_inconsistent" for _, d in weighed)),
                ("laterality_conflict", any(d["side"] == "laterality_conflict" for _, d in weighed)),
                ("contradiction_unresolved", any(stopped_by_contradiction(doc, g) for g, _ in weighed)),
                ("awaiting_clinician", any(d["identity"] == "not_assessed"
                                           or d["side"] == "laterality_not_cross_checked" for _, d in weighed)),
                ("scan_not_placed", not scan["path"])) if hit]
            found.append((stops, path, scan, side, ident))
        if not found:
            link["reasons"] = ["face_not_registered"]
            out.append(link)
            continue
        free = next((f for f in found if not f[0]), None)
        if free is None:
            first = found[0]
            link.update(reasons=[r for r in STOPS if any(r in f[0] for f in found)], side=first[3],
                        identity=first[4])
            out.append(link)
            continue
        _, path, scan, side, ident = free
        ids = [t["transform_id"] for t in path] + list(scan["path"])
        link.update(level=_worst([levels[i] for i in ids] + [scan["level"]]), path=ids, side=side, identity=ident)
        out.append(link)
    return out


def _worst(levels: list[str]) -> str:
    return max(levels, key=vocab.LEVELS.index)


# ------------------------------------------------------------------------------------------------- contradictions
def contradictions(doc: dict) -> list[dict]:
    """The side contradictions of the face registrations (brief 5.4, 5.6): dental-face found the mirrored copy of
    the scan it placed fitting better than the scan as given - one of the two files is a mirror image. Both sources
    with their dates; it withholds the link of the two studies, never their own results; the clinician decides which
    file is not used. From what was observed only."""
    days = {s["study_key"]: s["days_from_anchor"] for s in doc["studies"]}
    found = []
    for reg in doc["face_registrations"]:
        mv = reg["module_values"]
        if not mv["registered"] or mv["mirror"]["verdict"] != "mirrored_copy_fits_better":
            continue
        sources = sorted({reg["result_id"], reg["pairing"]["moving_result"], reg["pairing"]["fixed_result"]} - {None})
        codes = ["mirror=mirrored_copy_fits_better", f"face_registration={reg['face_registration_id']}",
                 f"{reg['face_study']}.days_from_anchor={days.get(reg['face_study'])}"]
        if reg["with_study"] is not None:
            codes.append(f"{reg['with_study']}.days_from_anchor={days.get(reg['with_study'])}")
        found.append({"topic": "laterality", "sources": sources, "codes": codes, "withholds": "link"})
    return found


# ------------------------------------------------------------------------------------------------- the parser
def structure_problems(doc: dict) -> list[str]:
    """The rules of the face registrations and their edges the schema cannot express (the parser, before any
    derivation): each registration is of an accepted `face_registration` result of its own study, pairs with what
    the case's results give by content, and has its own edge exactly when it converged and both its ends are in the
    case; every accepted registration result is a registration, and none else."""
    out = []
    res = {r["result_id"]: r for r in doc["module_results"]}
    for r in doc["module_results"]:
        facts = {"face_scan": SCAN_FACTS, "face_registration": REGISTRATION_FACTS}.get(r["kind"] if r["accepted"]
                                                                                       else None)
        if facts and not all(k in (r["observations"] or {}) for k in facts):
            out.append(f"result {r['result_id']}: an accepted {r['kind']} result without its own facts")
    if out:
        return out
    seen = set()
    for reg in doc["face_registrations"]:
        rid = reg["face_registration_id"]
        if rid in seen:
            out.append(f"duplicate face registration: {rid}")
        seen.add(rid)
        f = res.get(reg["result_id"])
        if rid != reg["result_id"] or f is None or not f["accepted"] or f["kind"] != "face_registration" \
                or f["study_key"] != reg["face_study"]:
            out.append(f"face registration {rid}: not an accepted registration result of its face study")
            continue
        mv, obs = reg["module_values"], f["observations"] or {}
        if obs.get("registration_kind") != reg["kind"] or obs.get("registered") is not mv["registered"] \
                or obs.get("moving_surface_sha256") != mv["moving_surface_sha256"] \
                or obs.get("fixed_sha256") != mv["fixed_sha256"] \
                or (reg["kind"] == "face_to_scan") != (mv["fixed_kind"] == "intraoral_scan") \
                or mv["method"] != {"face_to_scan": "retracted_face_scan_teeth", "face_to_face": "stable_region"}[
                    reg["kind"]]:
            out.append(f"face registration {rid}: its values are not its result's")
        if mv["registered"] != (mv["scale"] is not None) or mv["registered"] != (mv["fit"] is not None) \
                or mv["registered"] != (mv["reason"] is None):
            out.append(f"face registration {rid}: a registration that converged has its scale and fit, another its "
                       "reason")
        p = pairing(doc["module_results"], f, mv)
        if reg["with_study"] != p["with_study"] or reg["pairing"] != {"moving_result": p["moving_result"],
                                                                      "fixed_result": p["fixed_result"]}:
            out.append(f"face registration {rid}: its pairing is not what the case's results give")
        want = f"t-{rid}" if mv["registered"] and p["moving_result"] and p["to"] else None
        if reg["transform_id"] != want:
            out.append(f"face registration {rid}: its transform is not its own")
    for r in doc["module_results"]:
        if r["accepted"] and r["kind"] == "face_registration" and r["result_id"] not in seen:
            out.append(f"result {r['result_id']}: an accepted face registration that is no registration of the case")
    regs = {r["face_registration_id"]: r for r in doc["face_registrations"]}
    for t in doc["transforms"]:
        if t["method"] not in METHOD.values():
            continue
        tid = t["transform_id"]
        reg = regs.get(t["registration_id"])
        if reg is None or reg["transform_id"] != tid:
            out.append(f"transform {tid}: not the edge of a face registration")
            continue
        mv = reg["module_values"]
        p = pairing(doc["module_results"], res[reg["result_id"]], mv) if reg["result_id"] in res else None
        if p is None or t["from"] != f"face:{reg['face_study']}" or t["to"] != p["to"] or t["body"] != BODY \
                or t["method"] != METHOD[reg["kind"]] or t["units"] != UNITS[reg["kind"]] \
                or t["scale"] != mv["scale"] or t["source"] != {"result_id": reg["result_id"], "pointer": POINTER} \
                or mv["fit"] is None or t["residual"] != {"kind": "surface_fit", "median": mv["fit"]["residual_median"],
                                                          "p95": mv["fit"]["residual_p95"]}:
            out.append(f"transform {tid}: not the edge of its face registration")
    for reg in doc["face_registrations"]:
        if reg["transform_id"] is not None and not any(t["transform_id"] == reg["transform_id"]
                                                       for t in doc["transforms"]):
            out.append(f"face registration {reg['face_registration_id']}: its transform is missing")
    return out
