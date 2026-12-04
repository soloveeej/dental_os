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

- **The scale is never assumed** (brief 8; PLT-FACE-01; Д-131). A face scan's own units are millimetres only where
  an independent reference says so (`scale_states`): the teeth - a registration with the upper jaw's scan of a pair
  the clinician confirmed as this patient's, whose inputs, state and fit hold and whose factor is within the
  platform's tolerance of 1 - or the scanner's passport calibration a clinician declared at dental-face's import,
  where nothing in the case leaves it unconfirmed. What leaves it unconfirmed: any registration of the scan that is
  not a usable confirmation (one that did not hold, one whose pair is stopped, one whose factor the platform cannot
  call millimetres - the tolerance not set, no scale estimated), on the scan itself or on a scan it is rigidly
  registered with: the declaration is then `declared` - said, not verified - and **stopping a pair never raises a
  scale**. Scans that a registration of two face scans holds together are of one unit: a factor of the teeth
  outside the tolerance is a `mismatch` for each of them, whatever was declared. Otherwise `unverified`. Only
  `verified` is millimetres; everything else is display only.
- **The platform never concludes from a fit whose data these are** (brief 4.3, 10; the review of phase 4, R4-01).
  A surface fit alone cannot tell this patient's arch from a similar one - another scan with two teeth missing fits
  the same face within any bound - and the platform holds no tooth-by-tooth comparison of a face scan with the
  teeth. So no check of it ever says a face pair is consistent: with the teeth the identity is `not_assessed`
  (`teeth_not_compared`) until the clinician confirms it, and an inconsistency when the fit is beyond its bounds;
  between two face scans it is never assessed at all (no conclusion on who a person is from the shape of a face).
- **The side** (Д-135): a mirrored copy that fits better by dental-face's own ratio is a conflict and a
  contradiction - a stop needs no validated bound. That the scan as given fits better takes the clinician's question
  away only by the platform's own bound on the ratio of the two costs (`face_mirror_max_cost_ratio`), a parameter
  unset in the shipped file: dental-face's ratio is an engineering number tried on a synthetic head, and no such
  number waives a person's check. Until it is set - and where dental-face cannot tell (`undetermined`: a symmetric
  arch, a forehead) - the side is not cross-checked, with the mark `mirror_not_excluded`, and the clinician is
  asked. `agrees` is no sign of mirroring found, never a verified side.
- **A pair of two face scans is the two studies**, whichever was placed on which (Д-132): a registration each way
  is one pair - the same decisions, the same stops, the same questions.
- **A check that failed stops its pair** (Д-133): the inputs, the state of the scan placed on the teeth, the region
  between two states, the fit (with the teeth a fit beyond its bounds is the pair's inconsistency, whose cause the
  clinician names; any other failed fit stops without a word on whose data these are). Nothing is asked on a pair
  so stopped; dental-face is asked for a registration again.
- **The level: no face scan is at the geometric level in v1** (Д-112). The identity check of a face pair never
  passes, and the level of a registration that held is `approximate` - said so here (`LEVEL`), not left to follow
  from the checks: shown on request, not for measurement; no confirmation of the clinician and no set of passed
  checks makes it more. Whether a face link may ever be geometric is the user's to decide, and the code that
  would act on one (a face drawn in place as a layer) does not exist until then. A registration that did not hold
  places nothing: its level is semantic, and it weighs nothing on its pair (it is no evidence either way; R4-10).
  Every number a check needs is a parameter, unset in the shipped file: each such check is «не оцінено».
- **A registration whose inputs do not hold places nothing** (`face_inputs`: both surfaces in the case as
  dental-face wrote them, the scan's document in millimetres and not withheld): its link is stopped, and no
  confirmation is asked on it (R4-09).
- Only the upper jaw: the face is tied to the cranium's body through the maxilla's teeth (brief 5.3).
"""
from __future__ import annotations

import re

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
SCALE_WORST = ("mismatch", "unverified", "declared", "verified")
# the stops of a link, in the order they are named
STOPS = ("face_inputs_failed", "face_state_failed", "face_region_failed", "face_fit_failed", "pair_inconsistent",
         "laterality_conflict", "contradiction_unresolved", "awaiting_clinician", "scan_not_placed")
# the stops a registration's own failed checks give its pair whatever anybody answers (Д-133)
CHECK_STOPS = ("face_inputs_failed", "face_state_failed", "face_region_failed", "face_fit_failed")
MAX_PATH = 3                # face edges on a link's path at most (a state through another state to the retractor scan)
BOUNDS = {"face_to_scan": ("face_teeth_fit_median_mm", "face_teeth_fit_p95_mm"),
          "face_to_face": ("face_states_fit_median_mm", "face_states_fit_p95_mm")}
GAPS = {"face_to_scan": "face_scan_max_gap_days", "face_to_face": "face_states_max_gap_days"}
FIT_FLOORS = ("face_fit_min_stability", "face_fit_min_used_fraction")
REGION_SHARE = "face_region_max_share"
MIRROR_RATIO = "face_mirror_max_cost_ratio"
# the codes the builder gives a dental-face registration the clinician set aside: its kind, then each face surface it
# named (`build`; Д-131) - set aside, it confirms no calibration, and its scans' declarations stay unconfirmed
SET_ASIDE = "kind=face_registration"
SET_ASIDE_SURFACE = "face_surface="
SET_ASIDE_RE = re.compile(r"^face_surface=[0-9a-f]{64}$")
LEVEL = "approximate"       # of a face registration that held: never geometric in this version (decision Д-112)
STRUCTURE = "face"          # views.FACE_STRUCTURE: the structure of a face scan's surface among the views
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


def surface_states(results: list[dict], study_key: str, sha256: str) -> list[str]:
    """The states the study's accepted face scan results say of the surface with this sha256, each once, sorted."""
    return sorted({r["observations"]["face_state"] for r in face_scans(results)
                   if r["study_key"] == study_key and r["observations"]["surface_sha256"] == sha256})


def surface_studies(results: list[dict], sha256: str) -> list[str]:
    """The studies whose accepted face scan results name the surface with this sha256, sorted."""
    return sorted({r["study_key"] for r in face_scans(results) if r["observations"]["surface_sha256"] == sha256})


def surface_held(doc: dict, result_id: str | None) -> bool:
    """Whether the case holds the surface a face scan result names, as dental-face wrote it (an accepted view of
    it): a result alone - its surface not brought, or not a surface the platform takes - is no scan to place."""
    return result_id is not None and any(v["result_id"] == result_id and v["role"] == "surface"
                                         and v["structure"] == STRUCTURE and v["accepted"] for v in doc["views"])


def pair_studies(reg: dict) -> tuple:
    """The two studies of a registration's pair. With the teeth: the face study placed and the scan's visit. Of two
    face scans the pair is the two studies whichever was placed on which - a registration each way is of the same
    two files, so one pair: the same decisions, the same stops, the same questions (the re-check of phase 4: a
    mirrored verdict of the registration made the other way round stopped nothing; Д-132)."""
    a, b = reg["face_study"], reg["with_study"]
    return (a, b) if reg["kind"] != "face_to_face" or b is None else tuple(sorted((a, b)))


def pair_of(reg: dict) -> tuple:
    """The pair a face registration is of (`pair_studies`), as `review.pair_key` names it."""
    return ("face", *pair_studies(reg))


def subject_of(reg: dict) -> dict:
    a, b = pair_studies(reg)
    return {"face_study": a, "with_study": b}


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
          "mirror": dict(g["mirror"]), "params_sha256": g["params_sha256"]}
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
    elif not surface_held(doc, p["moving_result"]):
        codes.append("moving_surface_not_in_case")      # its result alone: the surface was not brought, or not taken
    if len(surface_studies(doc["module_results"], mv["moving_surface_sha256"])) > 1:
        codes.append("moving_surface_in_several_studies")       # one scan as two studies: which one was placed?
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
        elif not surface_held(doc, p["fixed_result"]):
            codes.append("fixed_surface_not_in_case")
        # the region is marked on the fixed surface: the count of that surface's triangles dental-face gives with it
        # is the count the fixed scan's own result gives (the re-check of phase 4: a count a hundred times larger was
        # read, and the share of the region rests on it)
        region, fixed = mv["region"], res.get(p["fixed_result"]) if p["fixed_result"] else None
        if region is not None and fixed is not None \
                and region["surface_triangles"] != fixed["observations"]["surface_triangles"]:
            codes.append("region_not_of_the_fixed_surface")
    return _check("face_inputs", "failed" if codes else "passed", *codes)


def _state_check(doc: dict, reg: dict) -> dict:
    """With the teeth: the scan placed is a retractor scan by its own result, and the registration says the same."""
    res = {r["result_id"]: r for r in doc["module_results"]}
    moving = res.get(reg["pairing"]["moving_result"]) if reg["pairing"]["moving_result"] else None
    if moving is None:
        return _check("face_state", "not_assessed", "moving_result=null")
    # every accepted result of the surface, not the first of them: two that say different states leave the state
    # unknown (`study_state`), and no file's place in a list decides it (R4-05)
    states = surface_states(doc["module_results"], reg["face_study"], reg["module_values"]["moving_surface_sha256"])
    said = reg["module_values"]["moving_state"]
    if len(states) != 1:
        return _check("face_state", "failed", "states_disagree", *(f"state={x}" for x in states))
    state = states[0]
    if state == "retractor" and said == "retractor":
        return _check("face_state", "passed", "state=retractor")
    return _check("face_state", "failed", f"state={state}", *([f"registration_state={said}"] if said != state else []))


def _region_check(reg: dict, params) -> dict:
    """The region is one the platform knows with its source - and no larger than a region of that name can be.
    dental-face takes any marks as the region they are named (spheres ten times too large cover the whole face and
    register all the same), so it says what share of the fixed surface's area they cover; the largest share that is
    still the named region is a parameter, unset in the shipped file: the check is then «не оцінено» (R4-03)."""
    region = reg["module_values"]["region"]
    if region is None:
        return _check("face_region", "failed", "region=null")
    if region["name"] not in vocab.FACE_REGIONS:
        return _check("face_region", "failed", "region_not_known", f"region={region['name']}")
    values = [f"region={region['name']}", f"triangles={region['triangles']}",
              f"surface_triangles={region['surface_triangles']}", f"area_share={_r(region['area_share'])}"]
    bound = params.value(REGION_SHARE)
    if bound is None:
        return _check("face_region", "not_assessed", f"param_not_set:{REGION_SHARE}", *values)
    if region["area_share"] > bound:
        return _check("face_region", "failed", "region_share_above_bound", *values)
    return _check("face_region", "passed", *values)


def _mirror_check(reg: dict, params) -> dict:
    """dental-face fits the scan as given and its mirrored copy and says which lies better by a ratio of its own -
    an engineering number of the algorithm, tried on a synthetic head only. A mirrored copy that fits better by it
    is a conflict: a stop needs no validated bound. That the scan as given fits better takes the clinician's
    question away only by the platform's own bound on the ratio of the two costs - a parameter, unset in the shipped
    file: until the user sets it with a source the check is «не оцінено» and the clinician is asked (the re-check
    of phase 4: an unvalidated number decided whether a person was asked; Д-135)."""
    mv = reg["module_values"]
    verdict = mv["mirror"]["verdict"]
    if not mv["registered"]:
        return _check("face_mirror", "not_assessed", "registered=false")
    if verdict == "mirrored_copy_fits_better":
        return _check("face_mirror", "failed", "laterality_conflict", "mirror=mirrored_copy_fits_better")
    if verdict != "given_fits_better":
        return _check("face_mirror", "failed", "mirror_not_excluded", f"mirror={verdict}")
    given, mirrored = mv["mirror"]["cost_given"], mv["mirror"]["cost_mirrored"]
    bound = params.value(MIRROR_RATIO)
    if bound is None:
        return _check("face_mirror", "not_assessed", f"param_not_set:{MIRROR_RATIO}", "mirror=given_fits_better")
    if given is None or mirrored is None or not mirrored > 0:
        return _check("face_mirror", "not_assessed", "mirror_costs_not_given", "mirror=given_fits_better")
    values = ["mirror=given_fits_better", f"cost_ratio={_r(given / mirrored)}"]
    if given / mirrored > bound:
        return _check("face_mirror", "failed", "mirror_not_excluded", "cost_ratio_above_bound", *values)
    return _check("face_mirror", "passed", *values)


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
              f"points_used={fit['points_used']}", f"band_final={_r(fit['band_final'])}"]
    if not fit["converged"]:
        return _check("face_fit", "failed", "converged=false", *values)
    if not units_mm:
        return _check("face_fit", "not_assessed", "units_not_millimetres", *values)
    median, p95 = BOUNDS[reg["kind"]]
    unset = [k for k in (median, p95, *FIT_FLOORS) if params.value(k) is None]
    if unset:
        return _check("face_fit", "not_assessed", *(f"param_not_set:{k}" for k in unset), *values)
    # dental-face counts a point as used only within its final band, so no residual of a used point exceeds the
    # band: a bound that is not below it could never fail, and a check that cannot fail is no check (R4-16)
    vacuous = [k for k in (median, p95) if params.value(k) >= fit["band_final"]]
    if vacuous:
        return _check("face_fit", "not_assessed", *(f"bound_not_below_band:{k}" for k in vacuous), *values)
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
    out.append(_mirror_check(reg, params))
    # the scan's own units are millimetres by dental-seg's record (face_inputs: `scan_units_not_mm`)
    fit = _fit_check(reg, params, units_mm="scan_units_not_mm" not in inputs["codes"]
                     and "scan_mesh_not_in_case" not in inputs["codes"])
    out.append(fit)
    scale = out[2]
    # the platform compares no teeth of a face scan with the scan's (it holds none of the face's): a fit within its
    # bounds says the two surfaces lie on each other, not whose they are - never «consistent» from it (R4-01)
    if not mv["registered"]:
        out.append(_check("face_identity", "not_assessed", "not_registered"))
    elif fit["state"] == "failed" and set(fit["codes"]) & set(INCONSISTENT):
        out.append(_check("face_identity", "failed", *(c for c in fit["codes"] if c in INCONSISTENT)))
    else:
        why = [f"{c['check']}_{c['state']}" for c in (out[0], out[1], scale, fit) if c["state"] != "passed"]
        out.append(_check("face_identity", "not_assessed", "teeth_not_compared", *why))
    out.append(_time_check(doc, reg, params))
    return out


def states_checks(doc: dict, reg: dict, params, scales: dict) -> list[dict]:
    """The checks of a registration of two face scans (section 4). The fit is rigid: both scans must be in
    millimetres by their own references for its numbers to be millimetres. The identity is never assessed here
    (brief 10): no check of the platform concludes who a person is from a face."""
    mv = reg["module_values"]
    out = [_inputs_check(doc, reg), _region_check(reg, params)]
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
        out.append(_check("face_scale", "not_assessed", *(f"scale_{v}:{k}" for k, v in states.items()
                                                          if v != "verified")))
    out.append(_mirror_check(reg, params))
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


def check_stops(checks: list[dict]) -> list[str]:
    """The stops a registration's own failed checks give its pair, whatever anybody answers (the re-check of
    phase 4: a region ten times too large, a scan that is no retractor scan, a fit that failed stopped nothing;
    Д-133). The inputs; the state of the scan placed on the teeth; the region between two states (brief 8: only a
    stable region named from a source enters a registration); the fit - except where its failure is the pair's
    inconsistency, which stops as that and whose cause the clinician names (with the teeth: `INCONSISTENT`).
    A scale outside the tolerance and a gap in time stop nothing: they are said (the scale as a mismatch)."""
    by = {c["check"]: c["state"] for c in checks}
    return [stop for stop, hit in (
        ("face_inputs_failed", by.get("face_inputs") == "failed"),
        ("face_state_failed", by.get("face_state") == "failed"),
        ("face_region_failed", by.get("face_region") == "failed"),
        ("face_fit_failed", by.get("face_fit") == "failed" and by.get("face_identity") != "failed")) if hit]


def stopped(doc: dict, reg: dict, identity: str, side: str) -> bool:
    """Whether a face pair is stopped for good as things stand: found or called inconsistent, its sides in
    conflict, or withheld by an unresolved contradiction. Such a pair says nothing of its scan - neither its place
    nor its scale. `identity`, `side`: the pair's outcomes as the clinician's decisions leave them."""
    return identity == "pair_inconsistent" or side == "laterality_conflict" or stopped_by_contradiction(doc, reg)


def set_aside_surfaces(doc: dict) -> set:
    """The sha256 of the face surfaces named by a dental-face registration the clinician set aside (`build`)."""
    out = set()
    for r in doc["module_results"]:
        rej = r["rejection"] or {}
        if r["module"] == "dental-face" and rej.get("code") == "rejected_by_clinician" \
                and SET_ASIDE in (rej.get("codes") or []):
            out |= {c[len(SET_ASIDE_SURFACE):] for c in rej["codes"] if SET_ASIDE_RE.match(c)}
    return out


def scale_states(doc: dict, checks_of: dict, outcome_of: dict, ties: list) -> dict:
    """{face study: `verified` | `declared` | `unverified` | `mismatch`} (brief 8; R4-01, R4-02, R4-08; the re-check
    of phase 4, RC4-01; Д-131). What is said of a face scan is said of its surface - one file, whichever studies
    hold it - and a study's scale is its surfaces'.

    **What the teeth say of a surface** is read from its registrations with a scan that are usable: it registered,
    its inputs and state passed, and the pair is not stopped - as a whole: no registration of it inconsistent, in a
    conflict of sides, withheld by a contradiction or stopped by a check of its own (an estimate against another
    anatomy, a mirrored file or a scan that is not in millimetres says nothing of the face file's unit). A usable
    one whose scale check failed: the teeth contradict millimetres. One whose scale and fit checks passed, of a
    pair the clinician confirmed as this patient's: the teeth verify them (the platform never says whose teeth they
    are; a fit to a similar arch gives a similar factor).

    **What leaves a declaration unconfirmed**: every registration of the surface that is no usable confirmation -
    one that did not hold, one whose inputs or state failed, one whose pair is stopped, one whose scale check did
    not pass (the tolerance not set, no scale estimated) - with the teeth or with another face scan; and one the
    clinician set aside (its surfaces kept by the builder: `set_aside_surfaces`). So stopping a pair never raises a
    scale: a file ten times off whose pair is called another patient's, or whose registration is set aside, stays
    `declared`, as it does when nothing was decided. A declaration is read only from results nothing withholds: one
    an unresolved contradiction withholds verifies nothing until the clinician decides.

    **Surfaces of one unit**: a registration of two face scans is rigid, so two surfaces it holds together (it
    registered, its inputs passed, its region did not fail, its pair is not stopped - `ties`) are of one unit, and
    so on along such registrations. Then, for each study:

    - `mismatch` when the teeth contradict millimetres for any surface of its unit, whatever was declared;
    - else `verified` by its own teeth;
    - else, a calibration a clinician declared at import (every accepted result of the study's one surface says
      so, none of them withheld): `verified` by it when no surface of its unit is left unconfirmed, else `declared`;
    - else `unverified` (the teeth of another scan verify nothing here: only a retractor scan shows teeth).

    `checks_of`: face registration id -> its checks (those with the teeth); `outcome_of`: id -> (identity, side) as
    the clinician's decisions leave them; `ties`: [(surface, surface, holds, registered)] of the registrations of
    two face scans, by what does not rest on the scales themselves (`derive`). A pair is stopped as a whole (Д-132):
    a registration of it that registered and does not hold the two together unties them; an attempt that did not
    register unties nothing (it weighs nothing on a pair another registration holds: Д-120) - it only leaves the
    declarations unconfirmed, like any registration that is no usable confirmation."""
    from . import registration as R

    keys = [s["study_key"] for s in doc["studies"] if s["modality"] == "face_scan"]
    withheld = R.withheld_results(doc)
    by_pair: dict = {}
    for reg in doc["face_registrations"]:
        if reg["kind"] == "face_to_scan" and reg["module_values"]["registered"]:
            by_pair.setdefault(pair_of(reg), []).append(reg)

    def pair_stopped(reg: dict) -> bool:
        """The pair as a whole (Д-132): stopped when a registration of it that registered is - inconsistent, in a
        conflict of sides, withheld by a contradiction - or a check of its own stops it (Д-133)."""
        return any(stopped(doc, g, *outcome_of[g["face_registration_id"]])
                   or check_stops(checks_of[g["face_registration_id"]]) for g in by_pair.get(pair_of(reg), []))

    surfaces_of, declared = {}, {}
    for key in keys:
        scans = [r for r in face_scans(doc["module_results"]) if r["study_key"] == key]
        surfaces_of[key] = {r["observations"]["surface_sha256"] for r in scans}
        declared[key] = bool(scans) and len(surfaces_of[key]) == 1 \
            and not any(r["result_id"] in withheld for r in scans) \
            and all(r["observations"].get("scale_declared") is True for r in scans)
    by_teeth, mismatch, unconfirmed = set(), set(), set(set_aside_surfaces(doc))
    for reg in doc["face_registrations"]:
        if reg["kind"] != "face_to_scan":
            continue
        surface = reg["module_values"]["moving_surface_sha256"]
        by = {c["check"]: c["state"] for c in checks_of[reg["face_registration_id"]]}
        identity, _ = outcome_of[reg["face_registration_id"]]
        usable = reg["module_values"]["registered"] and by["face_inputs"] == "passed" \
            and by["face_state"] == "passed" and not pair_stopped(reg)
        if not usable or by["face_scale"] != "passed":
            unconfirmed.add(surface)
        if usable and by["face_scale"] == "failed":
            mismatch.add(surface)
        if usable and by["face_scale"] == "passed" and by["face_fit"] == "passed" \
                and identity == "confirmed_by_clinician":
            by_teeth.add(surface)
    group: dict = {}                                          # surfaces of one unit: the root of each

    def root(x: str) -> str:
        group.setdefault(x, x)
        while group[x] != x:
            x = group[x]
        return x

    loose = {tuple(sorted((a, b))) for a, b, holds, registered in ties if registered and not holds}
    for a, b, holds, _ in ties:
        if holds and tuple(sorted((a, b))) not in loose:
            ra, rb = root(a), root(b)
            group[max(ra, rb)] = min(ra, rb)
        else:
            unconfirmed |= {a, b}
    named = set().union(*surfaces_of.values()) | set(group)
    unit = {x: {y for y in named if root(y) == root(x)} for x in named}
    out = {}
    for key in keys:
        own = surfaces_of[key]
        members = set().union(*(unit[x] for x in own)) if own else set()
        if members & mismatch:
            out[key] = "mismatch"
        elif own & by_teeth:
            out[key] = "verified"
        elif declared[key]:
            out[key] = "declared" if members & unconfirmed else "verified"
        else:
            out[key] = "unverified"
    return out


def derive(doc: dict, params, decisions: dict) -> dict:
    """{"registrations": [the derived fields of each face registration], "platform": {id: (identity, side)} as the
    platform's own checks give them, "scales": {face study: scale state}}. The registrations with the teeth first,
    with the clinician's decisions on their pairs: the scales of the scans rest on them, and the checks between two
    face scans on those scales. `decisions`: `review.pair_decisions(doc)`."""
    from . import review as REV

    checks_of: dict = {}
    platform: dict = {}
    outcome_of: dict = {}

    def decided(reg: dict, identity: str, side: str) -> tuple:
        """The pair's outcome on this registration. A stop is the pair's, whatever its records; a confirmation
        rests on the registrations that held (Д-120), so one that did not hold is not confirmed by it."""
        out = REV.decided(decisions.get(pair_of(reg), {}), identity, side)
        if not reg["module_values"]["registered"]:
            out = tuple(own if after == "confirmed_by_clinician" else after for own, after in zip((identity, side), out))
        return out

    def weigh(reg: dict) -> None:
        checks = checks_of[reg["face_registration_id"]]
        side, _ = side_state(checks)
        ident = next(c for c in checks if c["check"] == "face_identity")["state"]
        identity = {"passed": "consistent", "failed": "pair_inconsistent"}.get(ident, "not_assessed")
        platform[reg["face_registration_id"]] = (identity, side)
        outcome_of[reg["face_registration_id"]] = decided(reg, identity, side)

    for reg in doc["face_registrations"]:
        if reg["kind"] == "face_to_scan":
            checks_of[reg["face_registration_id"]] = teeth_checks(doc, reg, params)
            weigh(reg)
    # the pairs of two face scans, by what does not rest on the scales (their own fit and scale checks do): the
    # registration held with its inputs and its region, and the pair is not stopped - its side by the mirror check
    # and the clinician's word, its identity by the clinician's word alone (never the platform's between two faces)
    ties = []
    for reg in doc["face_registrations"]:
        if reg["kind"] != "face_to_face":
            continue
        mv = reg["module_values"]
        side, _ = side_state([_mirror_check(reg, params)])
        holds = reg["with_study"] is not None and mv["registered"] and _inputs_check(doc, reg)["state"] == "passed" \
            and _region_check(reg, params)["state"] != "failed" \
            and not stopped(doc, reg, *decided(reg, "not_assessed", side))
        ties.append((mv["moving_surface_sha256"], mv["fixed_sha256"], bool(holds), mv["registered"]))
    scales = scale_states(doc, checks_of, outcome_of, ties)
    for reg in doc["face_registrations"]:
        if reg["kind"] == "face_to_face":
            checks_of[reg["face_registration_id"]] = states_checks(doc, reg, params, scales)
            weigh(reg)
    regs = []
    for reg in doc["face_registrations"]:
        checks = checks_of[reg["face_registration_id"]]
        _, marks = side_state(checks)
        identity, side = outcome_of[reg["face_registration_id"]]
        # it placed nothing, or it placed a scan approximately: what its checks say decides the scale, the side, an
        # inconsistency and the words on the screen - never a level above this one (Д-112)
        level = LEVEL if reg["module_values"]["registered"] else "semantic"
        regs.append({"checks": checks, "side": side, "marks": marks, "identity": identity, "level": level})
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
    """An unresolved contradiction stops a face pair - the pair as a whole, every registration of it (Д-132: two
    registrations of one pair, either way round between two face scans, are one pair; the re-check of phase 4: a
    mirrored copy found by the registration made the other way round stopped nothing): one that withholds a face
    result the pair rests on (a registration of it, either face scan) or its numbers, and one that withholds the link
    and names a registration of the pair (a mirrored copy that fits better). A contradiction on the scan's own
    document acts through the scan's own link."""
    res = {r["result_id"]: r for r in doc["module_results"]}
    mates = [g for g in doc["face_registrations"] if pair_of(g) == pair_of(reg)] or [reg]
    own, names = set(), set()
    for g in mates:
        names.add(g["result_id"])
        own |= {g["result_id"], g["pairing"]["moving_result"]}
        fixed = res.get(g["pairing"]["fixed_result"]) if g["pairing"]["fixed_result"] else None
        if fixed is not None and fixed["kind"] == "face_scan":
            own.add(fixed["result_id"])
    own.discard(None)
    for c in doc["contradictions"]:
        if c["resolved"]:
            continue
        if c["withholds"] in ("result", "numbers") and set(c["sources"]) & own:
            return True
        if c["withholds"] == "link" and set(c["sources"]) & names:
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
    Stopped (semantic, no path) when a check of a pair on the path failed (its inputs, the state of the scan placed
    on the teeth, the region, the fit: `check_stops`), the pair is inconsistent, its sides conflict, a contradiction
    withholds it, it waits for the clinician (an identity not assessed, a side not cross-checked), or the scan's
    own jaw is not placed. Every registration of a pair on the path that registered is weighed (two of one pair -
    either way round between two face scans - are one pair; one that did not register is no evidence either way);
    of several paths
    the first that is not stopped places the scan. `by_face`: face registration id -> its derived fields;
    `scan_links`: link id -> the links of the scans' jaws."""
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
                       if pair_of(g) in pairs and g["module_values"]["registered"]]
            scan = scan_links.get(path[-1]["to"]) or {"path": [], "reasons": ["no_result"]}
            sides = [d["side"] for _, d in weighed] + ([scan["side"]] if scan["path"] and scan["side"] in SIDE_WORST
                                                      else [])
            idents = [d["identity"] for _, d in weighed] + ([scan["identity"]] if scan["path"] and "identity" in scan
                                                           else [])
            side, ident = min(sides, key=SIDE_WORST.index), min(idents, key=IDENTITY_WORST.index)
            failed = {stop for _, d in weighed for stop in check_stops(d["checks"])}
            stops = [r for r, hit in (
                *((stop, stop in failed) for stop in CHECK_STOPS),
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
    """The contradictions of the face scans, from what was observed only.

    - **The state** (R4-05): two accepted results of one surface that say different states - in one study or in
      two (the re-check of phase 4: the same surface under two studies gave no contradiction, and the order of the
      files decided what the case showed). Which is right no file's place in a list decides: the results are
      withheld until the clinician decides which is not used.
    - **The surface** (Д-134): one surface that two studies hold, saying one state. One scan is one study: which of
      the two it is the platform does not choose - the results are withheld until the clinician decides which is
      not used.
    - **The side** (brief 5.4, 5.6): dental-face found the mirrored copy of the scan it placed fitting better than
      the scan as given - one of the two files is a mirror image. It withholds the link of the two studies, never
      their own results; the clinician decides which file is not used. Its sources are dental-face's own results -
      the registration and the face scans it rests on. The scan visit and its document are named in the codes and
      are no source (R4-04): a contradiction of a face scan withholds nothing that reads the scans' own links, so
      adding a face scan to a case never takes an output of the teeth away."""
    days = {s["study_key"]: s["days_from_anchor"] for s in doc["studies"]}
    kinds = {r["result_id"]: r["kind"] for r in doc["module_results"]}
    found = []
    by_surface: dict = {}
    for r in face_scans(doc["module_results"]):
        by_surface.setdefault(r["observations"]["surface_sha256"], []).append(r)
    for scans in sorted(by_surface.values(), key=lambda g: sorted(r["result_id"] for r in g)):
        studies = [f"face_study={k}" for k in sorted({r["study_key"] for r in scans})]
        if len({r["observations"]["face_state"] for r in scans}) > 1:
            found.append({"topic": "face_state", "sources": sorted(r["result_id"] for r in scans),
                          "codes": studies + sorted(
                              f"{r['result_id']}.state={r['observations']['face_state']}" for r in scans),
                          "withholds": "result"})
        elif len(studies) > 1:
            found.append({"topic": "face_surface", "sources": sorted(r["result_id"] for r in scans),
                          "codes": studies, "withholds": "result"})
    for reg in doc["face_registrations"]:
        mv = reg["module_values"]
        if not mv["registered"] or mv["mirror"]["verdict"] != "mirrored_copy_fits_better":
            continue
        fixed = reg["pairing"]["fixed_result"]
        sources = sorted({reg["result_id"], reg["pairing"]["moving_result"],
                          fixed if kinds.get(fixed) == "face_scan" else None} - {None})
        codes = ["mirror=mirrored_copy_fits_better", f"face_registration={reg['face_registration_id']}",
                 f"{reg['face_study']}.days_from_anchor={days.get(reg['face_study'])}"]
        if reg["with_study"] is not None:
            codes.append(f"{reg['with_study']}.days_from_anchor={days.get(reg['with_study'])}")
            codes.append(f"with_study={reg['with_study']}")
        if fixed is not None and kinds.get(fixed) != "face_scan":
            codes.append(f"scan_document={fixed}")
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
