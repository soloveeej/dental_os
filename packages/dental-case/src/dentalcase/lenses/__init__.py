"""The lenses (brief 6; phase 5, `docs/phase5.md`, sections 2-4 and 8; decisions Д-142…Д-146).

A lens is a view of the stored case document: its specification (`lenses/<id>.yaml`) names its questions, the findings
that answer each (module, result kind, quantity patterns of `findings.yaml`), the modality they come from and what
else stops them, and the scene's layers it looks at; `view(doc, lens_id)` gives its three parts - for each question
the findings seen or why it is not assessed, and the draft problems. A lens reads the case document alone (no module
file, no parameter, no network), writes nothing and is never stored in the case: it cannot change the model. It
measures nothing and compares nothing with a number of its own (PLT-H17). An error in one lens is caught here and said
as that lens's failure.

What every question keeps, whatever its specification says: a result an unresolved contradiction withholds, or its
module blocks whole, gives nothing; a tooth, or a pair of teeth, is shown by its numbers only with the declarations of
its study (П-6, П-11) and never by a number dental-ct withholds (its rule 3.6) - an analysis's numbers hold for the
planner files of its study; an occlusal value only from a study declared in habitual occlusion (brief 5.3, H15); a value
in a scan's frame only where the registration it rests on stands - that registration not stopped, its scan's jaw placed
on the patient frame through that registration's own CBCT (phase 2), its tooth placed by it (brief 5.3); a value a
module did not give is named with its reasons (H06).
"""
from __future__ import annotations

import fnmatch
import re
from functools import lru_cache
from importlib import resources

import yaml

from .. import findings, registration

LENS_IDS = ("orthodontics", "aligners", "brackets", "implants", "prosthodontics", "endodontics", "surgery")
# why a question (or a part of it) has no finding: a closed list (Д-142)
# (`data_missing`: no study of the modality; `no_result`: a study of it holds no result of the kind - its module has not
# run on it, waits to run again after a change of what it ran from, or its step stopped: the case document does not
# say which, the run's own state does)
# (`link_not_ready`: a value in a scan's frame whose registration does not stand, or whose scan's jaw is not placed on
# the patient frame through it; `tooth_not_registered`: one whose tooth that registration does not place - lens 2)
# (`not_requested`: a value the module did not give because the platform did not ask it for it - an option of its
# command the platform's step does not take, `PLATFORM_UNASKED`: the platform's own, never said as the module's -
# RC5B-03)
# the codes of a value a module did not give because the platform's step does not pass the option that asks for it:
# dental-seg's crown meshes (its `--crowns`; the platform's guard passes `--out`, `--dentition`, `--checkpoint`: Д-194).
# Any other `not_requested` of a module - dental-seg's surveying, which no option of its command asks for - is the
# module's own word, said as it is (R5F-03)
PLATFORM_UNASKED = {"dental-seg": ("crown_mesh=not_requested",)}
REASONS = ("data_missing", "no_result", "module_refused", "module_blocked", "module_cannot", "value_not_taken",
           "not_requested", "result_withheld", "awaiting_clinician", "mandible_state_not_habitual", "link_not_ready",
           "tooth_not_registered", "not_in_v1", "norm_not_verified")
# what stops a registration a file in a scan's frame rests on, as the page says it for each jaw of the file (RC5B-02)
FRAME_STOPS = ("pair_inconsistent", "awaiting_clinician", "laterality_conflict", "contradiction_unresolved",
               "numbers_withheld", "placed_through_another_cbct", "no_scan_study", "no_link", "no_registration")
# a registration's own outcomes that stop what rests on it, as phase 2 stops a scan's link (registration.links): its pair
# the modules contradict, or one that waits for the clinician (a confirmation of the clinician is no stop)
STOP_IDENTITY = ("pair_inconsistent", "not_assessed")
STOP_SIDE = ("laterality_conflict", "laterality_not_cross_checked")
# the entities named by tooth numbers: a tooth, a pair of neighbouring teeth (lens 2)
TEETH = ("tooth", "tooth_pair")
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
        "modality" in x and r["module"] == x["module"] and r["kind"] == x["kind"]
        and keys.get(r["study_key"]) == x["modality"] for x in srcs))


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
            "studies": _studies(ctx, used), "scan_frames": _scan_frames(doc, ctx, s, used),
            "problems": _problems(doc, ctx, s, questions)}


def _scan_frames(doc: dict, ctx: dict, s: dict, used: list) -> dict:
    """{result id: its jaws} of each result the lens takes values in a scan's frame from (`needs_link`): per jaw of its
    findings, the registrations that hold the file and the scan link each rests on, with its level and reasons - what
    the page shows such a result's values on, never its CBCT study's own link (RC5A-05) - and what stops that
    registration (`stops`, FRAME_STOPS), as the gate weighs it (`_standing`): a registration that does not stand gives
    the link no level of its own (`semantic`), whatever the scan's jaw has through another (RC5B-02). A jaw no
    registration of the file holds: no link, `no_registration`."""
    kinds = {(x["module"], x["kind"]) for q in s["questions"] for x in q.get("sources", []) if x.get("needs_link")}
    out = {}
    for rid in used:
        r = ctx["by_id"][rid]
        if (r["module"], r["kind"]) not in kinds:
            continue
        regs = _scan_registrations(doc, rid)
        jaws = sorted({_jaw(_numbers(f)[0]) for f in _findings_of(doc, ctx, rid) if _numbers(f)} | set(regs))
        rows = []
        for jaw in jaws:
            for g in regs.get(jaw) or [None]:
                link, _, stops = _standing(doc, ctx, g) if g else (None, [], ["no_registration"])
                rows.append({"jaw": jaw, "registration_id": g["registration_id"] if g else None,
                             "link_id": link["link_id"] if link else None,
                             "level": link["level"] if link and not stops else "semantic",
                             "reasons": list(link["reasons"]) if link else [], "stops": stops})
        out[rid] = rows
    return out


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
                              for x in ctx["links"].values() if x.get("study_key") == key]}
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
            "links": {x["link_id"]: x for x in doc["links"] if "link_id" in x}, "findings": {}, "approved": False}


def _withheld_numbers(doc: dict, ctx: dict, r: dict) -> tuple[set, set]:
    """The tooth numbers and the quadrants dental-ct withholds for a result of it (its rule 3.6): its own numbers,
    those of every analysis of its study (a fusion's or a planner file's numbering is its study's analysis's), and the
    quadrants the fusion a planner file in a scan's frame was made with does not number (`numbering_not_assessed`,
    its registrations' `withheld_segments`: phase 2)."""
    if r["module"] != "dental-ct":
        return set(), set()
    out = set((r["observations"] or {}).get("numbering_withheld") or [])
    for i in ctx["studies"][r["study_key"]]["result_ids"]:
        a = ctx["by_id"][i]
        if a["accepted"] and a["kind"] == "cbct_analysis":
            out |= set((a["observations"] or {}).get("numbering_withheld") or [])
    segments = {x for g in doc["registrations"] if (g.get("pairing") or {}).get("scan_frame_result") == r["result_id"]
                for x in g["module_values"]["withheld_segments"]}
    return out, segments


def _numbers(f: dict) -> tuple:
    """The tooth numbers a finding is shown by (none, one for a tooth, two for a pair of teeth)."""
    e = f["entity"]
    return (e["fdi"],) if e["kind"] == "tooth" else (e["fdi"], e["fdi2"]) if e["kind"] == "tooth_pair" else ()


# the codes of a finding that name a tooth its value is measured against or between (findings.py), or that a
# restoration sits on, names its abutment or touches (lens 5, Д-223)
RESTS_ON = ("molar=", "measured_against=", "touches_tooth=", "abutment=", "on_tooth=")
# the code of a finding that rests on the numbering of a whole quadrant (an implant site: its neighbours, its place
# along the arch and its jaw are that quadrant's teeth's - findings.py, R5E-01)
RESTS_ON_QUADRANT = "rests_on_quadrant="
# dental-ct's absences: a tooth it says is missing or absent rests on the numbering of its segment - it assesses the
# numbering per segment, and an absence is a number no tooth of the segment took (Д-168; R5F-01) - and with it on a
# numbering check of its jaw and on its jaw's teeth being numbered (Д-220, Д-215): O-16 holds them alike (RC5F-01)
ABSENCES = ("inventory:missing", "inventory:third_molar_absent")
# dental-ct's mark of a value measured against a plane borrowed from the opposing jaw (its teeth.py and pipeline.py:
# `dependency:frame_<jaw>` where a jaw has too few teeth for a plane of its own): such a value rests on where the
# mandible was in that CBCT - an occlusal value, shown only from a study declared in habitual occlusion (H15; R5F-06)
BORROWED_FRAME = re.compile(r"limited\.[^=]+=dependency:frame_(upper|lower)")
# what dental-ct takes from its segmentation alone, never from a jaw's plane (its findings.py inventory and
# restorations; teeth.py raw_geometry: the roots counted, the axis, the crown tip, the apex - a planner file's too -;
# structures.py: a structure's distance at the apex): the rest of what it gives of a jaw whose plane it borrows - its
# marked values (its CEJ among them, so a root mesh cut at it), and those it computes from them unmarked (the root in
# bone from the crest, the verdicts on its values, root proximity and a root's distance below the crest) - rests on
# that plane (RC5F-03, RC5G-05). Its pulp is its segmentation's alone (findings.py pulp_info: its pulp labels' voxels,
# the canal's end from the apex along the axis); a root filling is not - its crown and its root are split at the CEJ -,
# nor a sign near the apex, a given one too: which teeth it looks at is its protective filter on a crown tip against
# the plane (`below_plane_skip_mm`: a tooth deep below it - an impacted one among them - is not looked at), so with a
# borrowed plane - set by where the mandible was - a darker zone may be given at a tooth a plane at the jaw's own level
# would keep out, and the platform cannot tell which (lens 6, Д-236, Д-242). With no plane at all the filter is not
# applied - every tooth looked at -, which the finding says (`below_plane_skip_mm=not_applied`): nothing of it rests
# on the mandible, so it stands (Д-249). A third molar's angle, Winter class and Pell and Gregory depth rest on its
# jaw's plane, but on its own alone: its eruption_status takes the jaws' own planes (`build_frames`), never frame_for's
# borrowed one - with a borrowed plane it writes none of them, and their absence, said so (`measured_in=its_jaws_own_
# plane_alone`), rests on no mandible: it stands (lens 7, R7-02). So does the transverse table, measured in each jaw's
# own plane alone (its structures.py transverse: `frames`, never a borrowed one): a jaw that borrows its plane gets
# none, said so (RC7-03)
FRAME_FREE = ("inventory:*", "restoration", "restoration:*", "tooth:n_roots", "tooth:axis", "tooth:crown_tip",
              "tooth:apex", "root_to_sinus:apex_distance_mm", "root_to_canal:apex_distance_mm", "pulp", "pulp:*",
              "eruption:winter_angle_deg", "eruption:verdict:winter", "eruption:verdict:pell_gregory_depth",
              "transverse", "transverse:*")
# a value of dental-ct's that is no part of the mandible measured against the lower jaw's own plane - its airway's
# narrowest level where the upper jaw has no plane of its own -, or against a plane its file does not name, rests on
# where the mandible was in that CBCT (H15): held outside habitual occlusion as any occlusal value (RC7C-02)
ON_THE_MANDIBLE = {findings.CT_AIRWAY_PLANE["lower"], findings.CT_AIRWAY_PLANE_UNNAMED}
# dental-ct's segments (its qa.dentition.segment_of; registration.segment_of) and their quadrants; a jaw's quadrants
SEGMENT_QUADRANT = {"upper_right": 1, "upper_left": 2, "lower_left": 3, "lower_right": 4}
JAW_QUADRANTS = {"upper": {1, 2}, "lower": {3, 4}}


def _named_teeth(f: dict) -> tuple:
    """The tooth numbers a finding is shown by or rests on: its own (a tooth, a pair of teeth), the teeth a jaw's or
    the jaws' value of dental-ct is measured between (`molar=<n>`: its transverse table's first molars) and the tooth a
    third molar's class, depth and angle are measured against (`measured_against=<n>`, its second molar), and the teeth a
    restoration sits on, names its abutments or touches (`on_tooth=`, `abutment=`, `touches_tooth=`: lens 5, Д-223) - a
    value resting on a tooth whose number dental-ct withholds or limits is held back with it (R5C-14, RC5C-07; Д-201)."""
    rests = tuple(int(c.split("=", 1)[1]) for c in f["source_status"]
                  if c.startswith(RESTS_ON) and c.split("=", 1)[1].isdigit())
    return _numbers(f) + rests


def _rests_on_quadrants(f: dict) -> set[int]:
    """The quadrants whose numbering a finding rests on as a whole: those its codes name (`rests_on_quadrant=<q>`), a
    site of a missing tooth's own - whatever its codes say, a case document without the code being one the parser
    takes (RC5E-04) -, and an absence's own (`ABSENCES`: R5F-01)."""
    out = {int(c.split("=", 1)[1]) for c in f["source_status"]
           if c.startswith(RESTS_ON_QUADRANT) and c.split("=", 1)[1].isdigit()}
    if f["entity"]["kind"] == "tooth" and (f["quantity"].split(":")[0] == "implant_site" or f["quantity"] in ABSENCES):
        out.add(_quadrant(f["entity"]["fdi"]))
    return out


def _ct_ids(ctx: dict, r: dict) -> list[str]:
    """A dental-ct result and its study's accepted analyses: a fusion's or a planner file's numbering, jaws and planes
    are its study's analysis's."""
    return sorted({r["result_id"]} | {i for i in ctx["studies"][r["study_key"]]["result_ids"]
                                      if ctx["by_id"][i]["accepted"] and ctx["by_id"][i]["kind"] == "cbct_analysis"})


def _marked_numbers(doc: dict, ctx: dict, r: dict) -> set[int]:
    """The tooth numbers dental-ct marks on a tooth's own findings - of the result or of its study's analyses - as
    contradicting their place (`limited.numbering`: its numbering checks, P1-12) or as not assessed (rule 3.6,
    `not_assessed.numbering`): any finding that names such a number - a crown on it, a width between it and its pair,
    a class measured against it - is held back with it in every question, whichever table it is of (RC5A-01). The
    adapter lists such a tooth in the result's `numbering_withheld`, which every question reads (`_withheld_numbers`);
    this reads the mark a second time from the findings, for a stored document whose findings and observations
    disagree (RC5F-02, RC5G-01)."""
    if r["module"] != "dental-ct":
        return set()
    return {n for i in _ct_ids(ctx, r) for f in _findings_of(doc, ctx, i)
            if any(c.startswith(("limited.numbering=", "not_assessed.numbering=")) for c in f["source_status"])
            for n in _numbers(f)}


def _borrowed_jaws(doc: dict, ctx: dict, r: dict) -> set[str]:
    """The jaws whose occlusal plane dental-ct borrows from the opposing jaw (too few teeth for a plane of their own):
    its flag on the tooth (`frame_borrowed`, carried as `frame_borrowed=<jaw>`) or its mark on a value
    (`dependency:frame_<jaw>`), on any finding of the result or of its study's analyses (RC5F-03)."""
    if r["module"] != "dental-ct":
        return set()
    out = set()
    for i in _ct_ids(ctx, r):
        for f in _findings_of(doc, ctx, i):
            for c in f["source_status"]:
                m = BORROWED_FRAME.fullmatch(c)
                if m:
                    out.add(m.group(1))
                elif c in ("frame_borrowed=upper", "frame_borrowed=lower"):
                    out.add(c.split("=", 1)[1])
    return out


def _restored_teeth(f: dict) -> set[int]:
    """The teeth dental-ct measures as crowned because of a restoration finding (its pipeline: a crown's `on_tooth`, a
    bridge's abutments): their values from the CEJ say it (`restoration_covers_cej`)."""
    if f["quantity"] == "restoration:crown" and f["entity"]["kind"] == "tooth":
        return {f["entity"]["fdi"]}
    if f["quantity"] == "restoration:bridge":
        return {int(c.split("=", 1)[1]) for c in f["source_status"]
                if c.startswith("abutment=") and c.split("=", 1)[1].isdigit()}
    return set()


def _jaws_of(f: dict) -> set[str]:
    """The jaws a finding rests on: those of the teeth it is shown by or rests on, of the quadrants whose numbering it
    rests on, and its own (a jaw's value)."""
    return ({_jaw(n) for n in _named_teeth(f)} | {"upper" if q in (1, 2) else "lower" for q in _rests_on_quadrants(f)}
            | ({f["entity"]["jaw"]} if f["entity"].get("jaw") in ("upper", "lower") else set()))


def _numbering_checked_jaws(doc: dict, ctx: dict, r: dict) -> set[str]:
    """The jaws of a tooth dental-ct's numbering checks limit (`limited.numbering` on the tooth's findings, of the
    result or of its study's analysis: a tooth across the midline, an arch order reversed, the upper teeth below the
    lower - its pipeline limits the teeth a check names, every tooth for the last): there a tooth by its number may
    stand in the other quadrant of its jaw, and a site of a missing tooth may lie where it stands (RC5E-01). Rule 3.6's
    segments (`not_assessed.numbering`) stay per quadrant."""
    if r["module"] != "dental-ct":
        return set()
    return {_jaw(n) for i in _ct_ids(ctx, r) for f in _findings_of(doc, ctx, i)
            if any(c.startswith("limited.numbering=") for c in f["source_status"]) for n in _numbers(f)}


def _unnumbered_quadrants(doc: dict, ctx: dict, r: dict) -> tuple[set[int], list[str]]:
    """The quadrants of a jaw dental-ct left teeth of without numbers (its inventory's `unnumbered_teeth_left`, of the
    result or of its study's analysis), and their labels as codes: there a missing tooth - and a site of one - may be
    a tooth it did not number (H06; R5E-08). A label of no jaw it names: every quadrant."""
    if r["module"] != "dental-ct":
        return set(), []
    ids = {r["result_id"]} | {i for i in ctx["studies"][r["study_key"]]["result_ids"]
                              if ctx["by_id"][i]["accepted"] and ctx["by_id"][i]["kind"] == "cbct_analysis"}
    quadrants, codes = set(), []
    for i in sorted(ids):
        for f in _findings_of(doc, ctx, i):
            if f["quantity"] == "inventory:unnumbered_teeth_left" and f["value"] is True:
                jaw = f["entity"].get("jaw") if f["entity"]["kind"] == "jaw" else None
                quadrants |= {1, 2} if jaw == "upper" else {3, 4} if jaw == "lower" else {1, 2, 3, 4}
                codes += [f"unnumbered_teeth_left={c.split('=', 1)[1]}" for c in f["source_status"]
                          if c.startswith("label=")] or ["unnumbered_teeth_left=unknown"]
    return quadrants, sorted(set(codes))


# the module result kinds a lens's source may ask to say each jaw it does not cover (`jaws`, R5C-03; a planner file in
# a scan's frame by its study's analysis, RC5C-02)
JAW_KINDS = (("dental-seg", "scan_segmentation"), ("dental-ct", "cbct_analysis"),
             ("dental-ct", "cbct_planner_scan_frame"))


def _uncovered_ct_jaws(ctx: dict, k: str, used: list[dict]) -> list[dict]:
    """The jaws dental-ct's analysis of a study says it does not assess (R5C-03): outside its field of view, or too few
    teeth to tell a missing tooth from one out of view (its inventory, `missing_not_assessed`), each once with its
    codes - never a silence beside the other jaw's values (H06, H13). A planner file says no jaw of its own: its jaws
    are its study's analyses' (as its numbering is: `_withheld_numbers`); with none accepted in the case that is said -
    the platform's refusals of its study's analyses where it refused one (`module_refused`, RC5D-03), else
    `no_result` - with `jaws=not_assessed` (RC5C-02)."""
    jaws: dict = {}
    out = []
    for r in used:
        if r["kind"] == "cbct_analysis":
            sources = [r]
        else:
            sources = [ctx["by_id"][i] for i in ctx["studies"][k]["result_ids"]
                       if ctx["by_id"][i]["accepted"] and ctx["by_id"][i]["kind"] == "cbct_analysis"]
            if not sources and not out:
                refused = [f"{a['result_id']}:{a['rejection']['code']}"
                           for a in (ctx["by_id"][i] for i in ctx["studies"][k]["result_ids"])
                           if not a["accepted"] and a["kind"] in ("cbct_analysis", None)]
                out.append(_reason("module_refused", *refused, "jaws=not_assessed", study=k) if refused else
                           _reason("no_result", "result=cbct_analysis", "jaws=not_assessed", study=k))
        for a in sources:
            for jaw, codes in ((a["observations"] or {}).get("missing_not_assessed") or {}).items():
                jaws.setdefault(jaw, [])
                jaws[jaw] += [c for c in codes if c not in jaws[jaw]]
    return out + [_reason("module_cannot", f"jaw={jaw}", *codes, study=k) for jaw, codes in sorted(jaws.items())]


def _uncovered_scan_jaws(ctx: dict, src: dict, keys: list[str]) -> list[dict]:
    """The jaws no accepted dental-seg result of the case's scans is of (R5C-03): each said (`no_result`, the jaw), with
    the results of the kind the platform refused in a study that has another (one of them may be that jaw's; a study
    with none says its refusals already) - never a silence beside the other jaw's values (H06, H13). A jaw another scan
    study of the case covers is no silence: its values are shown with their own study's day. Nothing is said where no
    study has a result (each study says why)."""
    results = {k: [ctx["by_id"][i] for i in ctx["studies"][k]["result_ids"] if ctx["by_id"][i]["module"] == src["module"]]
               for k in keys}
    good = [r for k in keys for r in results[k] if r["accepted"] and r["kind"] == src["kind"]]
    if not good:
        return []
    covered = {(r["observations"] or {}).get("jaw") for r in good}
    out = [_reason("no_result", f"result={src['kind']}", f"jaw={jaw}") for jaw in ("upper", "lower") if jaw not in covered]
    for k in keys if out else ():
        refused = [f"{r['result_id']}:{r['rejection']['code']}" for r in results[k]
                   if not r["accepted"] and r["kind"] in (src["kind"], None)]
        if refused and any(r["accepted"] and r["kind"] == src["kind"] for r in results[k]):
            out.append(_reason("module_refused", *refused, study=k))
    return out


def _jaw(fdi: int) -> str:
    """The jaw of an FDI number (quadrants 1, 2, 5, 6 the upper; 3, 4, 7, 8 the lower)."""
    return "upper" if fdi // 10 in (1, 2, 5, 6) else "lower"


def _scan_registrations(doc: dict, rid: str) -> dict:
    """{jaw: [registration]} of a dental-ct file in a scan's frame (`needs_link`): the registrations whose pairing holds
    the file (phase 2: the fusion it was exported with, per jaw of its scan visit)."""
    out: dict = {}
    for g in doc["registrations"]:
        if (g.get("pairing") or {}).get("scan_frame_result") == rid:
            out.setdefault(g["jaw"], []).append(g)
    return out


def _standing(doc: dict, ctx: dict, g: dict) -> tuple[dict | None, list[str], list[str]]:
    """The scan jaw's link a value of a registration's file in a scan's frame rests on, and what stops it (codes): the
    registration itself stopped - its pair the modules contradict, its side in conflict or not cross-checked, its
    identity not assessed (a confirmation of the clinician is no stop), an unresolved contradiction withholding it -,
    its scan's jaw not placed on the patient frame (its link semantic, with the link's own reasons), or placed through
    another CBCT than the registration's (a second CBCT's file never rests on a scan the patient frame's CBCT places:
    R5A-01), or its numbers withheld (phase 2's `numbers_withheld`)."""
    rid = g["registration_id"]
    keys = [x for x in (g["identity"] if g["identity"] in STOP_IDENTITY else None,
                        g["side"] if g["side"] in STOP_SIDE else None,
                        "contradiction_unresolved" if registration._stopped_by_contradiction(doc, g) else None) if x]
    why = [f"registration={rid}:{x}" for x in keys]
    keys = [{"not_assessed": "awaiting_clinician", "laterality_not_cross_checked": "awaiting_clinician"}.get(x, x)
            for x in keys]
    # a registration whose numbers phase 2 lets nobody use (its analysis not paired, a declaration missing, a result
    # it rests on withheld: Д-32) places no tooth by number (RC5A-07)
    withheld = registration.numbers_withheld(doc, g)
    why += [f"registration={rid}:numbers_withheld:{c}" for c in withheld]
    keys += ["numbers_withheld"] if withheld else []
    if g["scan_study"] is None:
        return None, why + [f"registration={rid}:no_scan_study"], list(dict.fromkeys(keys + ["no_scan_study"]))
    link = ctx["links"].get(f"scan:{g['scan_study']}:{g['jaw']}")
    if link is None:
        why.append(f"registration={rid}:no_link")
        keys.append("no_link")
    elif link["level"] == "semantic":
        why += [f"{link['link_id']}={x}" for x in link["reasons"] or ["semantic"]]
    elif (link.get("placed_as_in") or {}).get("study_key") != g["cbct_study"]:
        why.append(f"{link['link_id']}:placed_through_another_cbct")
        keys.append("placed_through_another_cbct")
    return link, why, list(dict.fromkeys(keys))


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
            held: list[dict] | int | None = None) -> dict:
    """A reason with its codes, its study; the findings it concerns where the page may show them (values a module did
    not give or the platform did not take: no value, the module's reasons), or what it holds back, counted - never
    their ids: a value held back is shown nowhere, not even as «not given» (the re-check of phase 5, RC5-01). `held`
    counts the values alone; `held_not_given`, the findings without a value it holds back with them (their number or
    their study may not be shown either) - never counted as values (RC5B-01). The inventory gives its count of teeth
    held back (a number)."""
    assert reason in REASONS, reason
    out = {"reason": reason, "codes": list(codes)}
    if study is not None:
        out["study_key"] = study
    if findings is not None:
        out["findings"] = findings
    if isinstance(held, int):
        out["held"] = held
    elif held is not None:
        values = sum(f["value"] is not None for f in held)
        if values:
            out["held"] = values
        if len(held) - values:
            out["held_not_given"] = len(held) - values
    return out


def _null_reason(doc: dict, ctx: dict, f: dict) -> str | None:
    return doc["null_reasons"].get(f"/findings/{ctx['index'][f['finding_id']]}/value", {}).get("reason")


def _null_codes(doc: dict, ctx: dict, fs: list[dict]) -> list[str]:
    return sorted({c for f in fs for c in doc["null_reasons"].get(
        f"/findings/{ctx['index'][f['finding_id']]}/value", {}).get("codes", [])})


def _answer(doc: dict, ctx: dict, q: dict) -> dict:
    seen, reasons, blocks, used, verdicts, links, placements = [], [], [], [], [], [], set()
    for src in q["sources"]:
        if "modality" not in src:
            # what no study of the case answers (the types of movement need the target state: lens 2, A-5)
            reasons.append(_reason("not_in_v1", src["not_in_v1"]))
            continue
        if src.get("jaws") and (src["module"], src["kind"]) not in JAW_KINDS:
            raise ValueError(f"jaws on a source of {src['module']} {src['kind']}")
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
            if src.get("jaws") and src["module"] == "dental-ct":
                reasons += _uncovered_ct_jaws(ctx, k, [r for r in good if r["result_id"] not in ctx["withheld"]
                                                       and not r["whole_result_blocked"]])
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
                # a tooth, or a pair of teeth, by its numbers only with the declarations of its study (П-6, П-11;
                # brief 4.6), whatever module numbered it
                teeth = [f for f in fs if f["entity"]["kind"] in TEETH]
                if teeth and undeclared:
                    reasons.append(_reason("awaiting_clinician", *undeclared, study=k, held=teeth))
                    fs = [f for f in fs if f["entity"]["kind"] not in TEETH]
                # never by a number dental-ct withholds or limits (its rule 3.6) - a planner file's by its analysis's
                # and in a quadrant its fusion does not number
                held, segments = _withheld_numbers(doc, ctx, r)
                # and a number the file itself marks as contradicting its place (`limited.numbering`, P1-12) or as
                # one its analysis withholds (a tooth it names only as not assessed: `not_assessed.numbering`), even
                # where its study's analysis is not in the case (RC5A-01)
                held |= _marked_numbers(doc, ctx, r)
                # (a width measured between such a tooth too: R5C-14) - and a site of a missing tooth by any number of
                # its quadrant, whose numbering it rests on, or in a jaw whose teeth dental-ct left partly unnumbered
                # (Д-168's rule for an absence; R5E-01, R5E-08)
                unnumbered, unnumbered_codes = _unnumbered_quadrants(doc, ctx, r)
                # a jaw a numbering check names: every site of it (the tooth it names may stand in the other quadrant:
                # RC5E-01)
                checked = _numbering_checked_jaws(doc, ctx, r)
                quadrants = ({_quadrant(t) for t in held} | {SEGMENT_QUADRANT[x] for x in segments
                                                             if x in SEGMENT_QUADRANT}
                             | {q for j in checked for q in JAW_QUADRANTS[j]})
                def by_number(f: dict) -> bool:
                    return bool(set(_named_teeth(f)) & held
                                or {registration.segment_of(n) for n in _named_teeth(f)} & segments
                                or _rests_on_quadrants(f) & quadrants)

                # (a restoration there too: the tooth it is given to may be a numbered neighbour of a tooth dental-ct
                # did not number - its ring counts numbered teeth alone, RC5F-06)
                def labelled(f: dict) -> bool:
                    return bool((_rests_on_quadrants(f) | ({_quadrant(n) for n in _named_teeth(f)}
                                                           if f["quantity"].startswith("restoration") else set()))
                                & unnumbered)

                gone = [f for f in fs if by_number(f)]
                by_label = [f for f in fs if f not in gone and labelled(f)]
                # a tooth's values dental-ct leaves out or limits because a crown or a bridge covers its CEJ
                # (`restoration_covers_cej`: its pipeline's crowned teeth, copied into a planner file) say that
                # restoration: held with it wherever a number or a label holds it - in every question, whether or not
                # it reads the restorations (RC5G-06)
                restored = [f for i in (_ct_ids(ctx, r) if r["module"] == "dental-ct" else []) for f in
                            _findings_of(doc, ctx, i) if _restored_teeth(f)]
                covered: dict[int, bool] = {}       # each such tooth: True where a number holds its restoration
                for f in restored:
                    if by_number(f) or labelled(f):
                        for n in _restored_teeth(f):
                            covered[n] = covered.get(n, False) or by_number(f)
                with_it = [f for f in fs if f not in gone and f not in by_label and f["entity"]["kind"] == "tooth"
                           and f["entity"]["fdi"] in covered
                           and any(c.endswith("=restoration_covers_cej")
                                   for c in f["source_status"] + _null_codes(doc, ctx, [f]))]
                if gone or by_label or with_it:
                    reasons.append(_reason("module_blocked", *(f"numbering_withheld={t}" for t in sorted(held)),
                                           *(f"numbering_not_assessed={x}" for x in sorted(segments)),
                                           *(f"numbering_checked_jaw={j}" for j in sorted(checked)
                                             if any(_rests_on_quadrants(f) & JAW_QUADRANTS[j] for f in gone)),
                                           *(unnumbered_codes if by_label or any(
                                               not covered[f["entity"]["fdi"]] for f in with_it) else []),
                                           study=k, held=gone + by_label + with_it))
                    fs = [f for f in fs if f not in gone and f not in by_label and f not in with_it]
                # a value in a scan's frame only where the registration it rests on stands and places its tooth
                # (phase 2; brief 5.3: a tooth that failed the registration's control is never drawn in place):
                # otherwise it may be another jaw's, a mirror's, another patient's (lens 2, A-3, A-4). A finding without
                # a value places nothing: said with its own reasons - its number passed the gates above - and never
                # counted as a value held back (R5A-09, RC5A-02)
                # each value's placement and link, recorded once it has passed every gate below (RC5G-04: a value
                # held back is never pointed at, nor its tooth by its registration, marks and move)
                placed_by: dict = {}
                if src.get("needs_link"):
                    regs = _scan_registrations(doc, rid)
                    waiting, why, loose, loose_why = [], set(), [], set()
                    for f in fs:
                        if f["value"] is None:
                            continue
                        jaw = _jaw(_numbers(f)[0]) if _numbers(f) else None
                        on = regs.get(jaw, []) if jaw else []
                        stops = [] if on else [f"jaw={jaw}:no_registration"]
                        standing = []
                        for g in on:
                            link, w, _ = _standing(doc, ctx, g)
                            stops += w
                            standing.append((g, link))
                        if stops:
                            waiting.append(f)
                            why |= set(stops)
                            continue
                        # its tooth placed by every registration it rests on (two fusions of one pair are one pair)
                        teeth = [(g, link, next((t for t in g["teeth"] if t["fdi"] == _numbers(f)[0]), None))
                                 for g, link in standing]
                        lost = [f"registration={g['registration_id']}:" + (",".join(t["reasons"]) if t else
                                                                             "tooth_not_in_registration")
                                for g, _, t in teeth if t is None or t["state"] != "placed"]
                        if lost:
                            loose.append(f)
                            loose_why |= set(lost)
                            continue
                        placed_by[f["finding_id"]] = [
                            (link["link_id"], (rid, g["registration_id"], link["link_id"], t["fdi"], t["level"],
                                               tuple(t["marks"]), t["moved_mm"])) for g, link, t in teeth]
                    if waiting:
                        reasons.append(_reason("link_not_ready", *sorted(why), study=k, held=waiting))
                    if loose:
                        reasons.append(_reason("tooth_not_registered", *sorted(loose_why), study=k, held=loose))
                    fs = [f for f in fs if f not in waiting and f not in loose]
                # an occlusal value only from a study declared in habitual occlusion (brief 5.3, H15) - a value of
                # dental-ct's measured against the opposing jaw's plane among them, whatever its quantity (R5F-06):
                # marked so, or resting on a jaw whose plane it borrows (RC5F-03)
                lent = _borrowed_jaws(doc, ctx, r)
                borrowed = {f["finding_id"]: sorted({m.group(1) for c in f["source_status"]
                                                     for m in [BORROWED_FRAME.fullmatch(c)] if m}
                                                    | ({j for j in _jaws_of(f) & lent}
                                                       if not any(fnmatch.fnmatchcase(f["quantity"], p)
                                                                  for p in FRAME_FREE) else set()))
                            for f in fs if r["module"] == "dental-ct"}
                occlusal = [f for f in fs if any(fnmatch.fnmatchcase(f["quantity"], p) for p in src.get("occlusal", ()))
                            or borrowed.get(f["finding_id"]) or set(f["source_status"]) & ON_THE_MANDIBLE]
                if occlusal and study["mandible_state"] != HABITUAL:
                    jaws = sorted({j for f in occlusal for j in borrowed.get(f["finding_id"], [])})
                    planes = sorted({c for f in occlusal for c in f["source_status"] if c in ON_THE_MANDIBLE})
                    reasons.append(_reason("mandible_state_not_habitual", f"mandible_state={study['mandible_state']}",
                                           *(f"frame_borrowed={j}" for j in jaws), *planes, study=k, held=occlusal))
                    fs = [f for f in fs if f not in occlusal]
                given = [f for f in fs if f["value"] is not None]
                seen += [f["finding_id"] for f in given]
                for f in given:
                    for link_id, placement in placed_by.get(f["finding_id"], []):
                        links.append(link_id)
                        placements.add(placement)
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
                # a value its module was not asked for (an option of its command the platform's step does not take -
                # dental-seg's crown meshes) is the platform's, never the module's (RC5B-03); no other (R5F-03)
                unasked = [f for f in none if any(
                    c in PLATFORM_UNASKED.get(r["module"], ()) for c in _null_codes(doc, ctx, [f]))]
                none = [f for f in none if f not in unasked]
                if unasked:
                    reasons.append(_reason("not_requested", *_null_codes(doc, ctx, unasked), study=k,
                                           findings=[f["finding_id"] for f in unasked]))
                if none or not matched:
                    codes = _null_codes(doc, ctx, none)
                    reasons.append(_reason("module_cannot", *(codes or (["not_provided_by_module"] if none else
                                                                       ["no_finding"])), study=k,
                                           findings=[f["finding_id"] for f in none]))
        if src.get("jaws") and src["module"] == "dental-seg":
            reasons += _uncovered_scan_jaws(ctx, src, keys)
    state = "seen" if seen and not reasons else "partly_seen" if seen else "not_assessed"
    # `links`: the scan links its values in a scan's frame rest on (lens 2), each shown with its level on the page;
    # `placements`: each tooth so shown, with the registration that places it, its level, its marks and its move between
    # the studies (brief 4.4: a moved tooth is shown with its mark and the size of its move)
    return {"id": q["id"], "term": q["term"], "state": state, "findings": seen, "verdicts": verdicts,
            "not_assessed": reasons, "results": used, "module_blocks": sorted(set(blocks)), "links": sorted(set(links)),
            "placements": [{"result_id": r, "registration_id": g, "link_id": li, "fdi": n, "level": lv,
                            "marks": list(mk), "moved_mm": mm} for r, g, li, n, lv, mk, mm in sorted(
                                placements, key=lambda x: (x[0], x[1], x[3]))]}


def _inventory(doc: dict, ctx: dict, q: dict) -> dict:
    """O-16 (Д-145): each result's own teeth, in its module's numbering - present, said missing or absent by its
    module (dental-ct's inventory), or given without a number (dental-seg's supernumerary tooth, dental-ct's teeth left
    unnumbered) -, each with the registrations that placed it (the tooth map, phase 2) and their identity, side and
    link level: no row joins two modules by a number alone (brief 5.2). A result an unresolved contradiction withholds or
    its module blocks whole gives no tooth; a study's teeth wait for its declarations (П-6, П-11); a number dental-ct
    withholds (its rule 3.6) or marks as contradicting its place (its numbering checks) is not listed, nor a tooth it
    says is missing or absent in a quadrant where it withholds or marks a number - it assesses the numbering per
    segment (its `qa.dentition.segments`), and such an absence rests on the numbering of that segment (Д-168) -, in a
    jaw one of whose numbers a numbering check limits (the tooth it names may stand in the other quadrant: Д-220) or in
    a jaw it left partly unnumbered (an absence there may be a tooth it did not number: Д-215; RC5F-01) - as every
    question holds them; a jaw whose missing teeth dental-ct does not assess is said (H06), and so are a
    jaw no scan result of the case is of (Д-200), a jaw dental-seg says has no tooth, the results' partial blocks and
    the unresolved contradictions on teeth, in the case's order. Each value held back is counted on its reason, never shown. Nothing renumbered, no absence read from a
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
    # a jaw no accepted scan result of the case is of: said once, as every question that reads the scans per jaw says
    # it (Д-200; RC5D-07)
    reasons += _uncovered_scan_jaws(ctx, {"module": "dental-seg", "kind": "scan_segmentation"},
                                    [k for k in studies if ctx["studies"][k]["modality"] == "intraoral_scan"])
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
        # a number dental-ct withholds (rule 3.6) or marks (its numbering checks, `limited.numbering`) is not listed,
        # nor an absence in its segment, in a jaw one of whose numbers a numbering check limits or in a jaw it left
        # partly unnumbered - an absence there may be a tooth it numbered elsewhere or did not number: the rules of
        # every question (Д-168, Д-215, Д-220; RC5F-01, RC5F-02)
        held = (set(obs.get("numbering_withheld") or []) | _marked_numbers(doc, ctx, r)) if r["module"] == "dental-ct" \
            else set()
        checked = _numbering_checked_jaws(doc, ctx, r)
        unnumbered, unnumbered_codes = _unnumbered_quadrants(doc, ctx, r)
        held_segments = {_quadrant(t) for t in held} | {q for j in checked for q in JAW_QUADRANTS[j]}
        n_held = len(set(obs.get("teeth") or []) & held)
        by_jaw, by_label = set(), 0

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
            if f["quantity"] in ABSENCES and f["value"] is True:
                quad = _quadrant(f["entity"]["fdi"])
                if f["entity"]["fdi"] in held or quad in held_segments:
                    n_held += 1
                    by_jaw |= {j for j in checked if quad in JAW_QUADRANTS[j]}
                    continue
                if quad in unnumbered:
                    n_held += 1
                    by_label += 1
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
        if held or by_jaw or by_label:
            reasons.append(_reason("module_blocked", *(f"numbering_withheld={t}" for t in sorted(held)),
                                   *(f"numbering_checked_jaw={j}" for j in sorted(by_jaw)),
                                   *(unnumbered_codes if by_label else []), study=k, held=n_held or None))
        for jaw, codes in sorted((obs.get("missing_not_assessed") or {}).items()):
            not_assessed.append({"result_id": rid, "jaw": jaw, "codes": list(codes)})
            reasons.append(_reason("module_cannot", *codes, study=k))
    contradictions = [c["contradiction_id"] for c in doc["contradictions"]
                      if c["topic"] in ("tooth_presence", "tooth_numbering") and not c["resolved"]]
    state = "seen" if rows and not reasons else "partly_seen" if rows else "not_assessed"
    if not rows and not reasons:
        reasons.append(_reason("module_cannot", "no_finding"))
    return {"id": q["id"], "term": q["term"], "state": state, "findings": [], "verdicts": [], "not_assessed": reasons,
            "results": sorted(used), "module_blocks": sorted(set(blocks)), "links": [], "placements": [],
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
    false, empty or not at all; a classification (a class, a depth) whatever its value (Д-166), unless its contract
    names the results its module's own flags raise (`flagged`): those alone, none where it names none (Д-199, Д-204). A
    verdict two questions show is one item, counted once (R5E-09)."""
    by_id = {f["finding_id"]: f for f in doc["findings"]}
    items, shown, seen = [], 0, set()
    for q in questions:
        for fid in dict.fromkeys(q["findings"] + q["verdicts"]):
            # one module verdict is one item and one count, under the first question that shows it (a root's relation
            # to the sinus answers I-2 and I-6 alike: R5E-09)
            if fid in seen:
                continue
            seen.add(fid)
            f = by_id[fid]
            r = ctx["by_id"][f["result_id"]]
            rule = APPROVED.get(r["module"])
            # the results of a graded verdict its module itself flags (its contract's `flagged`, R5C-01): only those
            # are its module's problem - dental-ct's root proximity `none` (not close) or a site `suitable` are not
            flags = findings.flagged(r["module"], r["kind"], f["quantity"])
            for v in f["verdicts"]:
                if rule is not None and rule(v):
                    shown += 1
                    # a verdict names its module's own condition: true or a list with items is the module saying it
                    # holds - an item; false, an empty list or no result is the module saying it does not, or giving
                    # nothing - no item, the finding stays in its question. A classification (a class, a depth, a
                    # relation) has no such sense: it enters whatever its value - the platform judges no class
                    # (Д-166) -, unless its contract names the results its module flags (`flagged`): then with those
                    # alone, none where it names none - dental-ct's class and depth of a third molar (Д-199, Д-204)
                    if flags is not None and f["value"] not in flags:
                        continue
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
