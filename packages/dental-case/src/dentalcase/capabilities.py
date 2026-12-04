"""What the case can show, output by output (brief 4.5, 5.5, 5.6; requirement PLT-COMB-01).

For every row of `capabilities.yaml` the platform says either which accepted module results carry the output,
with their review, validation and mode, or why it is not assessed. It computes no value of its own and never
reads a missing result as normal. A contradiction is found, never resolved: it withholds what depends on it
(the tooth numbers, or the whole result).
"""
from __future__ import annotations

import math
import re
from functools import lru_cache
from importlib import resources

import yaml

from . import faces, registration, vocab

# the platform's own code names (all other codes are the modules' own, after a result id); each has a glossary
# term `code_<name>` (tests/test_package.py)
PLATFORM_CODES = ("missing", "missing_any", "planned", "module", "platform_phase", "no_result", "synthetic",
                  "no_registered_model", "contradiction", "clinical_input.dentition_stage",
                  "clinical_input.age_at_study", "scan_segmentation", "registration", "withheld_by_module", "face")


@lru_cache(maxsize=None)
def matrix() -> dict:
    return yaml.safe_load(resources.files("dentalcase").joinpath("capabilities.yaml").read_text(encoding="utf-8"))


@lru_cache(maxsize=None)
def glossary() -> dict:
    """The glossary as the package ships it (every word the platform shows, uk and en)."""
    return yaml.safe_load(resources.files("dentalcase").joinpath("glossary.yaml").read_text(encoding="utf-8"))


@lru_cache(maxsize=None)
def glossary_version() -> str:
    return str(glossary()["version"])


@lru_cache(maxsize=None)
def validation_records() -> tuple:
    text = resources.files("dentalcase").joinpath("validation_records.yaml").read_text(encoding="utf-8")
    return tuple(yaml.safe_load(text)["records"])


def validation_entries(results: list[dict]) -> tuple[dict, list[dict]]:
    """The validation state of every module version among the accepted results: {(module, version): state} and
    the document's `validation` list. A result without a module version is never validated (brief 5.5)."""
    validation_of, entries = {}, []
    for module, version in sorted({(r["module"], r["module_version"] or "unknown") for r in results if r["accepted"]}):
        rec = None if version == "unknown" else next(
            (v for v in validation_records() if v["module"] == module and v["module_version"] == version), None)
        state = rec["state"] if rec else "not_validated"
        validation_of[(module, version)] = state
        entries.append({"module": module, "module_version": version, "state": state,
                        **({"record": rec["record"]} if rec else {})})
    return validation_of, entries


def _strictest_review(values: list[str]) -> str:
    return min(values, key=lambda v: vocab.REVIEW_ORDER[v])


def _strictest_validation(values: list[str]) -> str:
    order = {s: i for i, s in enumerate(vocab.VALIDATION_STATES)}
    return min(values, key=lambda v: order[v])


def _age_years(entry: dict) -> int:
    """The declared age in whole years."""
    return entry["value"] if entry["unit"] == "years" else entry["value"] // 12


def _content(r: dict, name: str) -> str | None:
    """A value the module wrote, as its adapter recorded it in `contents`; None if absent, null or redacted."""
    for c in r["contents"] or []:
        if c.startswith(name + "="):
            v = c.split("=", 1)[1]
            return None if v in ("null", "redacted") else v
    return None


_AS_AGE = re.compile(r"^(\d{3})([DWMY])$")      # DICOM AS, as dental-ct reads it (volmeta.AGE, age_years)


def _module_years(r: dict, name: str) -> int | None:
    """A module's age in whole years: a number, or a DICOM AS string (`035Y`); None if it does not read."""
    v = _content(r, name)
    if v is None:
        return None
    m = _AS_AGE.match(v.upper())
    if m:
        n, unit = int(m.group(1)), m.group(2)
        return math.floor({"Y": n, "M": n / 12, "W": n * 7 / 365.25, "D": n / 365.25}[unit])
    try:
        return math.floor(float(v))
    except ValueError:
        return None


def _numbered_with(doc: dict, r: dict) -> list[str]:
    """The other results that carry the numbering of a CBCT analysis: dental-ct's planner files and fusions of the
    same study and volume (its rule 3.6 withholds them all with the analysis's numbers, R-FUS-06)."""
    if r["kind"] != "cbct_analysis":
        return []
    return sorted(x["result_id"] for x in doc["module_results"]
                  if x["accepted"] and x["result_id"] != r["result_id"] and x["study_key"] == r["study_key"]
                  and x["kind"] in ("cbct_fusion", "cbct_planner_lps", "cbct_planner_scan_frame")
                  and registration._same_volume(x, r))


def contradictions(doc: dict) -> list[dict]:
    """Contradictions between the clinician's declarations and what a module wrote or was run with (brief 5.6).
    None is resolved here. A stage or an age contradiction withholds the whole result: every one is one the module
    itself would have answered with a refusal or a block had it read the declaration (dental-seg G-55 refuses a
    declared mixed dentition; dental-ct blocks every tooth, plane and side below its adult age, rule 3.6), or one
    about the age a module chose its norms by. Only a missing declaration withholds just the numbers (assess). A date
    contradiction - the module's own day from the anchor against the clinician's declaration of the study's day, or
    the module's days of one study against each other - withholds the study's date only (П-17): its results do not
    depend on it, its place in time does."""
    found: list[dict] = []
    ci = doc["clinical_input"]

    def add(topic, r, withholds, *codes):
        found.append({"topic": topic, "sources": ["clinical_input", r["result_id"], *_numbered_with(doc, r)],
                      "codes": list(codes), "withholds": withholds})

    for r in doc["module_results"]:
        if not r["accepted"]:
            continue
        age = ci["age_at_study"].get(r["study_key"])
        years = _age_years(age) if age else None
        stage = (ci["dentition_stage"].get(r["study_key"]) or {}).get("value")     # the stage at this study
        if r["kind"] == "scan_segmentation" and stage in ("mixed", "primary") and not r["whole_result_blocked"] \
                and r["refusal"] is None:
            # dental-seg numbers a scan as permanent dentition unless told otherwise (K-38)
            add("dentition_stage", r, "result", f"clinical_input.dentition_stage={stage}",
                "scan_segmentation=numbered_not_deferred")
        if r["kind"] == "cbct_analysis" and not r["whole_result_blocked"]:
            ct_type = _content(r, "qa.dentition.type")
            if stage is not None and ct_type is not None and ct_type != stage:
                add("dentition_stage", r, "result", f"clinical_input.dentition_stage={stage}",
                    f"qa.dentition.type={ct_type}")
            adult = _module_years(r, "provenance.parameters.dentition_adult_age_years")
            if years is not None and adult is not None and years < adult:
                # dental-ct withholds numbering below its own adult age (rule 3.6) by the age it reads; it did not
                add("age", r, "result", f"clinical_input.age_at_study={years}y",
                    f"provenance.parameters.dentition_adult_age_years={adult}", "qa.dentition.blocked=false")
            read = _module_years(r, "qa.dentition.age.value")
            if years is not None and read is not None and read != years:
                add("age", r, "result", f"clinical_input.age_at_study={years}y", f"qa.dentition.age.value={read}")
        for kind, age_name, stage_name in (("ceph_analysis", "patient.age_years", "patient.dentition"),
                                           ("photo_analysis", "patient_context.age_years", "patient_context.dentition"),
                                           ("tmj_findings", "study.patient_age_years", None)):
            if r["kind"] != kind:
                continue
            used = _module_years(r, age_name)
            if years is not None and used is not None and used != years:
                # the module chose its norms by another age than the clinician declared (whole years)
                add("age", r, "result", f"clinical_input.age_at_study={years}y", f"{age_name}={used}")
            used_stage = _content(r, stage_name) if stage_name else None
            if stage is not None and used_stage not in (None, "unknown") and used_stage != stage:
                add("dentition_stage", r, "result", f"clinical_input.dentition_stage={stage}",
                    f"{stage_name}={used_stage}")
    days = ci.get("days_from_anchor") or {}
    for r in doc["module_results"]:
        if not r["accepted"] or not r["module_dates"]:
            continue
        declared = (days.get(r["study_key"]) or {}).get("value")
        module_days = sorted({d["days_from_anchor"] for d in r["module_dates"]})
        codes = [f"module_dates.{d['where']}={d['days_from_anchor']}" for d in r["module_dates"]]
        if declared is not None and module_days != [declared]:
            found.append({"topic": "date", "sources": ["clinical_input", r["result_id"]],
                          "codes": [f"clinical_input.days_from_anchor={declared}", *codes], "withholds": "date"})
        elif declared is None and len(module_days) > 1:
            found.append({"topic": "date", "sources": [r["result_id"]], "codes": codes, "withholds": "date"})
    # tooth presence, numbering, side across a registration (phase 2) - none from a result one of these withholds
    held = {s for c in found if c["withholds"] in ("result", "numbers") for s in c["sources"]}
    found += registration.contradictions(doc, held)
    found += faces.contradictions(doc)       # a face scan whose mirrored copy fits better (phase 4)
    return [{"contradiction_id": f"c{i}", "topic": c["topic"], "sources": c["sources"], "codes": c["codes"],
             "withholds": c["withholds"], "resolved": False} for i, c in enumerate(found, start=1)]


def assess(doc: dict, validation_of: dict) -> list[dict]:
    """One output record per row of the matrix. `validation_of[(module, version)]` -> validation state.

    An output is available only when every result it rests on is usable. The checks, in this order: data
    missing; no module; the module cannot yet; a later platform phase; a module file the platform did not accept
    (it may be the newer result: nothing of that modality is shown); no result of the kind; the module refused;
    the clinician rejected; the module withheld its whole result; a needed photo view is missing; the module has
    no model for such data yet (only its synthetic results are shown); an unresolved contradiction on the result.
    The tooth numbers of a numbered output are withheld without the clinician's declarations (`platform_blocks`,
    notice `numbers_withheld`; proposal П-6), or with a contradiction that withholds only the numbers (none in
    phase 1a). The output that reads the tooth map (`reads_tooth_map`: the inventory) names what the map leaves out
    - a CBCT analysis whose declarations are missing, which a contradiction or its module withholds, a registration
    of its scans whose numbers nobody may use - with the same notice, and each registration of its scans the map
    lists whose jaw is not placed through it (Д-37, Д-38)."""
    present = {s["modality"] for s in doc["studies"]}
    studies = {s["study_key"]: s for s in doc["studies"]}
    ci = doc["clinical_input"]
    out = []
    for row in matrix()["outputs"]:
        missing = [f"missing={m}" for m in row["requires"] if m not in present]
        missing += ["missing_any=" + "+".join(g) for g in row.get("requires_any", []) if not set(g) & present]
        if missing:
            out.append(_not(row, "data_missing", *missing))
            continue
        if "no_module" in row:
            out.append(_not(row, "no_module", "planned=" + row["no_module"].split(",")[0]))
            continue
        if "module_unavailable" in row:
            out.append(_not(row, "not_available_in_module_version", "module=" + row["module_unavailable"].split(" ")[0]))
            continue
        if row.get("platform_phase", 0) > matrix()["platform_phase_now"]:
            out.append(_not(row, "not_implemented_in_this_version", f"platform_phase={row['platform_phase']}"))
            continue
        modalities = {vocab.MODALITY_OF_KIND[k] for k in row["kinds"]}
        # a result the clinician decided is not used is no data of the case (Д-50): it neither counts nor stops a row
        mine = [r for r in doc["module_results"] if studies[r["study_key"]]["modality"] in modalities
                and (r["rejection"] or {}).get("code") != "rejected_by_clinician"]
        refused_files = [f"{r['result_id']}:{r['rejection']['code']}" for r in mine if not r["accepted"]]
        if refused_files:
            out.append(_not(row, "result_not_accepted", *refused_files))
            continue
        good = [r for r in mine if r["kind"] in row["kinds"]]
        if not good:
            out.append(_not(row, "data_missing", *(f"no_result={k}" for k in row["kinds"])))
            continue
        refusals = [f"{r['result_id']}:{c}" for r in good if r["refusal"] for c in r["refusal"]["codes"]]
        if refusals:
            out.append(_not(row, "module_refused", *refusals))
            continue
        rejected = [r["result_id"] for r in good if r["review"] == "rejected"]
        if rejected:
            out.append(_not(row, "rejected_by_clinician", *rejected))
            continue
        whole = [r for r in good if r["whole_result_blocked"]]
        if whole:
            out.append(_not(row, "module_blocked", *(f"{r['result_id']}:{b}" for r in whole for b in r["module_blocks"])))
            continue
        if "needs_contents_any" in row:
            have = {c for r in good for c in (r["contents"] or [])}
            if not have & set(row["needs_contents_any"]):
                out.append(_not(row, "data_missing", *(f"missing_any={c}" for c in row["needs_contents_any"])))
                continue
        if row.get("available_only_synthetic"):
            real = [r for r in good if r["synthetic"] is not True]
            if real:
                out.append(_not(row, "not_available_in_module_version", "no_registered_model",
                                *(f"{r['result_id']}:synthetic={str(r['synthetic']).lower()}" for r in real)))
                continue
        ids = {r["result_id"] for r in good}
        on_result = [f"contradiction={c['contradiction_id']}" for c in doc["contradictions"]
                     if c["withholds"] == "result" and set(c["sources"]) & ids]
        on_result += [f"{r['result_id']}:{c}" for r in good for c in (r["module_contradictions"] or [])]
        if row.get("reads_links") or row.get("reads_face_links"):
            # a contradiction across a registration withholds what reads the links
            on_result += [f"contradiction={c['contradiction_id']}" for c in doc["contradictions"]
                          if c["withholds"] == "link" and set(c["sources"]) & ids]
        if on_result:
            out.append(_not(row, "contradiction_unresolved", *on_result))
            continue
        withheld = []
        if row.get("needs_clinical"):
            keys = {r["study_key"] for r in good}
            if "cbct_fusion" in row["kinds"]:      # a merge rests on the scan visits of its registrations too
                keys |= {g["scan_study"] for g in doc["registrations"] if g["result_id"] in ids and g["scan_study"]}
            cts = []
            if row.get("reads_tooth_map"):  # the tooth map holds the CBCT analyses' teeth beside the scans' (Д-38)
                cts = [r for r in doc["module_results"] if r["accepted"] and r["kind"] == "cbct_analysis"]
                keys |= {r["study_key"] for r in cts}
            if "dentition_stage" in row["needs_clinical"]:
                withheld += sorted(f"clinical_input.dentition_stage.{k}=null" for k in keys
                                   if ci["dentition_stage"].get(k) is None)
            if "age" in row["needs_clinical"]:
                withheld += sorted(f"clinical_input.age_at_study.{k}=null" for k in keys
                                   if ci["age_at_study"].get(k) is None)
            withheld += [f"contradiction={c['contradiction_id']}" for c in doc["contradictions"]
                         if c["withholds"] == "numbers" and set(c["sources"]) & ids]
            # an analysis the tooth map leaves out: an unresolved contradiction or its module withholds it
            ct_ids = {r["result_id"] for r in cts}
            withheld += [f"contradiction={c['contradiction_id']}" for c in doc["contradictions"] if not c["resolved"]
                         and c["withholds"] in ("result", "numbers") and set(c["sources"]) & ct_ids]
            withheld += [f"withheld_by_module={r['result_id']}" for r in cts if r["whole_result_blocked"]]
            withheld = list(dict.fromkeys(withheld))
        limits, levels, regs_withheld = [], set(), False
        if row.get("reads_tooth_map"):
            limits, regs_withheld = _tooth_map_limits(doc, ids)
        if "cbct_fusion" in row["kinds"]:
            # the registration of each jaw (phase 2): the jaws the avatar places, what keeps each from the geometric
            # level, and why each other one is not placed, in the platform's codes; with no jaw placed, nothing of
            # the merge is shown
            limits, levels, why_not = _registration_limits(doc, ids)
            if why_not is not None:
                out.append(_not(row, why_not, *limits))
                continue
        unscaled = False
        if row.get("reads_face_frames") or row.get("reads_face_links"):
            # the face scans (phase 4): their surfaces and scales; the scans the avatar places, each one's level
            limits, levels, unscaled, why_not = _face_limits(doc, links_read=bool(row.get("reads_face_links")))
            if why_not is not None:
                out.append(_not(row, why_not, *limits))
                continue
        validation = _strictest_validation([validation_of[(r["module"], r["module_version"] or "unknown")]
                                            for r in good])
        mode = "clinical" if all(r["mode"] == "clinical" for r in good) else "research"
        review = _strictest_review([r["review"] for r in good])
        notices = []
        if validation == "not_validated":
            notices.append("not_validated_notice")
        if review != "confirmed":
            notices.append("automated_result_notice")
        if mode == "research":
            notices.append("research_mode")
        if doc["synthetic"] or any(r["synthetic"] for r in good):
            notices.append("synthetic_data")
        if withheld or regs_withheld:
            notices.append("numbers_withheld")
        if "approximate" in levels:
            notices.append("approximate_link")
        if "geometric" in levels:
            notices.append("limits_not_validated")      # brief 5.5: the bounds of the residuals are not validated
        if unscaled:
            notices.append("scale_unverified")          # brief 8: display only, no measurement in millimetres
        out.append({"output_id": row["id"], "assessment": "available",
                    "sources": sorted(ids), "review": review, "validation": validation, "mode": mode,
                    "module_blocks": sorted({f"{r['result_id']}:{b}" for r in good for b in r["module_blocks"]}),
                    "platform_blocks": withheld + limits, "notices": notices})
    return out


def _tooth_map_limits(doc: dict, ids: set) -> tuple[list[str], bool]:
    """(codes, whether numbers are withheld) of the registrations of the scans `ids` for the tooth map (brief 5.2):
    one whose numbers nobody may use is left out of it - `registration=<id>:<why>`, the codes of
    `registration.numbers_withheld`; one it lists whose jaw's link is not placed through it says why -
    `registration=<id>:link=<reason>` (with the shipped parameters every pair waits for the clinician, Д-31, Д-37).
    A registration that holds no tooth (a jaw dental-ct could not register) is nothing of the tooth map: none."""
    links = {x["link_id"]: x for x in doc["links"]}
    codes, withheld = [], False
    for reg in sorted(doc["registrations"], key=lambda r: r["registration_id"]):
        if reg["pairing"]["scan_result"] not in ids or not reg["teeth"]:
            continue
        rid = f"registration={reg['registration_id']}"
        held = registration.numbers_withheld(doc, reg)
        if held:
            codes += [f"{rid}:{c}" for c in held]
            withheld = True
            continue
        own = links.get(f"scan:{reg['scan_study']}:{reg['jaw']}") or {"reasons": [], "path": []}
        if not own["path"]:
            codes += [f"{rid}:link={w}" for w in own["reasons"]]
        elif own["path"][0] != reg["transform_id"]:
            codes.append(f"{rid}:link=placed_by_another_registration")
    return codes, withheld


def _registration_limits(doc: dict, ids: set) -> tuple[list[str], set, str | None]:
    """(codes, levels of the placed jaws, why nothing is shown or None) of the registrations of the fusions `ids`. A
    placed jaw short of the geometric level is `level=`; a geometric jaw with teeth capped below it (dental-ct limits
    their registration, or finds their position different) `teeth_approximate=`; teeth «не суміщено»
    `teeth_not_registered=`; a jaw placed with none of its teeth `teeth_placed=0` (with its `level=` below geometric),
    as one not placed: its scan is placed whole at its link's level, and no root is joined to a crown (with a merge
    shown through another jaw, its level counts for the notices, Д-41); a jaw not placed `link=` with its link's
    reasons. Nothing placed: the merge is not shown, with the first of these reasons that holds (Д-39) -
    `contradiction_unresolved` when a contradiction stops a link; `awaiting_clinician` when a link waits for the
    clinician or the modules contradict the pair; `no_tooth_registered` when the jaws placed hold no tooth; else
    `data_missing` (no transform, no patient frame: the codes say which)."""
    regs = sorted((r for r in doc["registrations"] if r["result_id"] in ids), key=lambda r: r["registration_id"])
    placed = {x["path"][0]: x for x in doc["links"] if x["path"]}
    scan_links = {x["link_id"]: x for x in doc["links"]}
    codes, levels, stopped, toothless, toothless_levels = [], set(), set(), False, set()
    for reg in regs:
        rid = f"registration={reg['registration_id']}"
        link = placed.get(reg["transform_id"])
        if link is None:
            if reg["transform_id"] is None:
                why = ["transform_null"]
            else:
                own = scan_links.get(f"scan:{reg['scan_study']}:{reg['jaw']}") or {"reasons": [], "path": []}
                why = own["reasons"] if not own["path"] else ["placed_by_another_registration"]
                stopped |= set(own["reasons"])
            codes += [f"{rid}:link={w}" for w in why]
            continue
        if not any(t["state"] == "placed" for t in reg["teeth"]):     # a jaw placed with none of its teeth
            codes.append(f"{rid}:teeth_placed=0")
            if link["level"] != "geometric":
                codes.append(f"{rid}:level={link['level']}")
            toothless = True
            toothless_levels.add(link["level"])
            continue
        levels.add(link["level"])
        if link["level"] != "geometric":
            codes.append(f"{rid}:level={link['level']}")
        capped = sum(t["state"] == "placed" and t["level"] != link["level"] for t in reg["teeth"])
        if capped:
            codes.append(f"{rid}:teeth_approximate={capped}")
            levels.add("approximate")
        apart = sum(t["state"] == "not_registered" for t in reg["teeth"])
        if apart:
            codes.append(f"{rid}:teeth_not_registered={apart}")
    if levels:
        return codes, levels | toothless_levels, None
    if "contradiction_unresolved" in stopped:
        return codes, levels, "contradiction_unresolved"
    if stopped & {"awaiting_clinician", "pair_inconsistent", "laterality_conflict"}:
        return codes, levels, "awaiting_clinician"
    if toothless:       # the jaws placed hold no tooth anybody may join to its root: each says why
        return codes, levels, "no_tooth_registered"
    return codes, levels, "data_missing"


def _face_limits(doc: dict, links_read: bool) -> tuple[list[str], set, bool, str | None]:
    """(codes, levels of the placed face scans, whether a scale is not verified, why nothing is shown or None) of
    the face scans (docs/phase4.md, section 5). Per face study, as codes `face=<study>:…`: a scale not verified
    (`scale=unverified`, `scale=mismatch`); for the scan itself (`links_read` false) a surface the case does not hold
    or the platform did not take (`surface=missing`, `surface=<problem>`) and a frame that is not defined - with no
    surface taken at all, nothing is shown (`data_missing`); for the merge with the teeth (`links_read`) each scan's
    link: placed - approximately, always (Д-112) - `level=`, not placed `link=` with its reasons - with no face scan
    placed, the first of these that holds: `contradiction_unresolved`, `awaiting_clinician` (a pair waits for the
    clinician or is stopped by its inconsistency or its side), else `data_missing`."""
    frames = {f["study_key"]: f for f in doc["frames"] if f["kind"] == "face_scan"}
    links = {x["study_key"]: x for x in doc["links"] if x["link_id"].startswith("face:")}
    surfaces = {}
    for v in doc["views"]:
        if v["role"] == "surface" and v["structure"] == "face":
            surfaces.setdefault(v["study_key"], []).append(v)
    codes, levels, unscaled, stopped, shown = [], set(), False, set(), 0
    for key in sorted(frames):
        f, link = frames[key], links[key]
        own = surfaces.get(key, [])
        if not links_read:
            if f["state"] != "defined":
                codes.append(f"face={key}:frame={f['state']}")
            if not own:
                codes.append(f"face={key}:surface=missing")
            codes += [f"face={key}:surface={v['problem']}" for v in own if not v["accepted"]]
            if f["state"] == "defined" and any(v["accepted"] for v in own):
                shown += 1
                if f["scale"] != "verified":
                    codes.append(f"face={key}:scale={f['scale']}")
                    unscaled = True
            continue
        if not link["path"]:
            codes += [f"face={key}:link={w}" for w in link["reasons"]]
            stopped |= set(link["reasons"])
            continue
        shown += 1
        levels.add(link["level"])
        codes.append(f"face={key}:level={link['level']}")       # approximate, always (Д-112): said with the output
        if f["scale"] != "verified":
            codes.append(f"face={key}:scale={f['scale']}")
            unscaled = True
    if shown:
        return codes, levels, unscaled, None
    if not links_read:
        return codes, levels, unscaled, "data_missing"
    if "contradiction_unresolved" in stopped:
        return codes, levels, unscaled, "contradiction_unresolved"
    if stopped & {"awaiting_clinician", "pair_inconsistent", "laterality_conflict"}:
        return codes, levels, unscaled, "awaiting_clinician"
    return codes, levels, unscaled, "data_missing"


def _not(row: dict, reason: str, *codes: str) -> dict:
    return {"output_id": row["id"], "assessment": "not_assessed", "reason": reason, "codes": list(codes)}


def clinical_view(doc: dict) -> list[dict]:
    """Brief 5.5: the clinical view holds only findings validated on the clinic's data, in clinical mode and
    confirmed by the clinician, with nothing withheld. On 2026-11-25 nothing qualifies: an empty view is right."""
    return [o for o in doc["outputs"] if o["assessment"] == "available" and o["validation"] == "validated_clinic"
            and o["mode"] == "clinical" and o["review"] in ("confirmed", "confirmed_with_changes")
            and not o.get("platform_blocks")]
