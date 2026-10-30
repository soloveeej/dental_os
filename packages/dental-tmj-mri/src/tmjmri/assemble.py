"""Measurements -> rule decisions -> schema-valid findings (the executable specification).

In stage 0 the measurements are synthetic (tests); from stage (a) on they come from the
segmentation / landmark models. The assembler never invents a value: anything that is not
measured is ``not_implemented`` (no model yet) or ``not_assessable`` (data missing or a
[PARAM] pending), with reason codes.
"""

from __future__ import annotations

import datetime as _dt
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import DISCLAIMER_EN, DISCLAIMER_UK, INTENDED_USE, __version__
from .rules import RuleSet
from .rules import aggregate, criteria
from .rules.geometry import REFERENCE_METHODS, angle_to_clock

SCHEMA_VERSION = "0.1.0"
RESEARCH = "research"


# ----------------------------------------------------------------------------- inputs
@dataclass
class ClosedSlice:
    role: str                                   # lateral | central | medial
    visibility: str = "visible"                 # visible | not_visible
    pb_angles: dict[str, float | None] = field(default_factory=dict)
    iz: str = "not_identified"                  # between | anterior | posterior | not_identified
    series_ref: str | None = None
    slice_index: int | None = None


@dataclass
class OpenSlice:
    role: str
    iz_open: str = "not_identified"
    series_ref: str | None = None
    slice_index: int | None = None


@dataclass
class JointSpace:
    role: str
    anterior_mm: float | None
    posterior_mm: float | None


@dataclass
class ClinicalContext:
    interval_days: int | None = None
    max_assisted_opening_mm: float | None = None
    includes_vertical_overlap: bool | None = None
    vertical_overlap_mm: float | None = None


@dataclass
class JointInput:
    side: str
    laterality_method: str
    laterality_confirmed: bool = False
    laterality_confidence: float | None = None
    closed_slices: list[ClosedSlice] = field(default_factory=list)
    open_slices: list[OpenSlice] = field(default_factory=list)
    mouth_state_source: str = "unknown"
    reaches_posterior_slope: str = "unknown"
    translation_mm: float | None = None
    apex_offset_mm: float | None = None
    disc_shift_mm: float | None = None          # disc displacement closed -> open (stuck disc, 4.3)
    disc_moves: str = "unknown"                 # used only when disc_shift_mm is not measured
    coronal_available: bool = False
    ml_component: str = "not_assessable"
    effusion_assessed: bool = False
    t2_closed_available: bool = False
    larheim_grade: str = "unknown"
    fluid_more_than_line: str = "unknown"
    marrow_assessed: bool = False
    marrow_sequences_ok: bool = False
    edema: str = "unknown"
    sclerosis: str = "unknown"
    osseous_assessed: bool = False
    osseous_findings: list[dict] = field(default_factory=list)
    modality: str = "MRI"
    joint_spaces: list[JointSpace] = field(default_factory=list)
    clinical: ClinicalContext | None = None


def clinical_context_from_input(doc: dict[str, Any]) -> ClinicalContext | None:
    """Clinical context for the DDwoR subtype from a clinical_input.json document.

    Usage rules of the answers (question 6): clinical opening gives the subtype (rule 2);
    instrument data (JMA, EMG, gnathography) are not read here, so they can never change an
    MRI finding (rule 3); the 30-day limit is applied in the rules (rule 4). Rule 1 (JMA
    translation vs the MRI category) waits for a decision (clinical-definitions, question 8).
    """
    from .schemas import validate

    validate("clinical_input", doc)
    ax = doc.get("dc_tmd_axis1") or {}
    if not ax:
        return None
    return ClinicalContext(interval_days=doc.get("interval_days_exam_to_mri"),
                           max_assisted_opening_mm=ax.get("max_assisted_opening_mm"),
                           includes_vertical_overlap=ax.get("openings_include_vertical_incisal_overlap"),
                           vertical_overlap_mm=ax.get("vertical_incisal_overlap_mm"))


# ---------------------------------------------------------------------------- helpers
def _meta(status: str, reasons: list[str] | None = None, needs_review: bool = False,
          trace: list[dict] | None = None, evidence: list[dict] | None = None) -> dict[str, Any]:
    return {
        "status": status,
        "reasons": sorted(set(reasons or [])),
        "confidence": None,
        "validation_status": RESEARCH,
        "needs_review": needs_review,
        "evidence": evidence or [],
        "rule_trace": trace or [],
    }


def _trace(decision, slice_role: str | None = None) -> dict:
    t = decision.as_trace()
    if slice_role:
        t["slice_role"] = slice_role
    return t


def _not_implemented(**fields: Any) -> dict[str, Any]:
    out = _meta("not_implemented", ["no_model_yet"])
    out.update(fields)
    return out


def _key_slices(slices) -> list[dict]:
    ev = []
    for s in slices:
        if s.series_ref is not None and s.role == "central":
            ev.append({"kind": "key_slice", "series_ref": s.series_ref, "slice_index": s.slice_index,
                       "slice_role": "central", "image_ref": None, "description": None})
    return ev


# --------------------------------------------------------------------------- assembly
def assemble_joint(j: JointInput, rules: RuleSet) -> dict[str, Any]:
    review: list[str] = []
    limitations: list[str] = ["red_flags_not_assessed"]
    if not j.laterality_confirmed:
        review.append("laterality_not_confirmed")

    # ---------------------------------------------------------------- disc, closed mouth
    closed_cats: dict[str, str] = {}
    closed_sags: dict[str, str] = {}
    per_slice_closed: list[dict] = []
    closed_trace: list[dict] = []
    closed_reasons: list[str] = []
    closed_review = False
    central_pb = None
    for s in j.closed_slices:
        if s.visibility == "visible":
            pb = criteria.pb_consensus(s.pb_angles, rules)
        else:
            pb = criteria.PbResult("not_identified", {}, dict(s.pb_angles), (), "none")
        d = rules.decide("disc_closed_slice", visibility=s.visibility, pb=pb.criterion, iz=s.iz)
        closed_cats[s.role] = d["category"]
        closed_sags[s.role] = d["sagittal"]
        closed_trace.append(_trace(d, s.role))
        closed_reasons += list(pb.reasons) + d.reasons
        closed_review |= d.needs_review
        per_slice_closed.append({
            "slice_role": s.role, "series_ref": s.series_ref, "slice_index": s.slice_index,
            "visibility": s.visibility, "pb_angle_by_method": dict(s.pb_angles),
            "pb_criterion": pb.criterion, "iz_criterion": s.iz, "category": d["category"], "rule_id": d.rule_id,
        })
        if s.role == "central":
            central_pb = (pb, s)

    if j.closed_slices:
        closed_cat, agg_reasons = aggregate.disc_closed_joint(closed_cats, rules)
        sagittal = aggregate.sagittal_component_joint(closed_sags)
        closed_reasons += agg_reasons
        closed_status = "assessed" if closed_cat != "not_assessable" else "not_assessable"
    else:
        closed_cat, sagittal = "not_assessable", "not_assessable"
        closed_reasons.append("no_closed_sagittal_series")
        closed_status = "not_assessable"

    ml = j.ml_component if j.coronal_available else "not_assessable"
    pattern = aggregate.sagittal_pattern(closed_cats)
    pdec = rules.decide("position_detail", pattern=pattern, ml=ml, sagittal=sagittal)

    # ---------------------------------------------------------------- disc, open mouth
    open_trace: list[dict] = []
    open_reasons: list[str] = []
    per_slice_open: list[dict] = []
    adequate = "unknown"
    if not j.open_slices:
        reduction = "not_applicable" if closed_cat == "normal" else "not_assessable"
        open_reasons.append("no_open_mouth_series")
        open_status = "not_assessable" if reduction == "not_assessable" else "assessed"
    else:
        tv = criteria.translation_vs_min(j.translation_mm, rules)
        oa = rules.decide("opening_adequacy", reaches_posterior_slope=j.reaches_posterior_slope, translation=tv)
        adequate = oa["adequate"]
        open_trace.append(_trace(oa))
        open_reasons += oa.reasons
        if j.disc_shift_mm is not None:
            disc_moves, dm_reasons = criteria.disc_motion(j.disc_shift_mm, rules)
        else:
            disc_moves, dm_reasons = j.disc_moves, []
        if disc_moves == "unknown":
            dm_reasons.append("disc_motion_unknown")   # a stuck disc is not excluded
        open_reasons += dm_reasons
        votes: dict[str, str] = {}
        for s in j.open_slices:
            closed_here = closed_cats.get(s.role, closed_cat)
            d = rules.decide("reduction_slice", closed=closed_here, adequate=adequate,
                             iz_open=s.iz_open, disc_moves=disc_moves)
            votes[s.role] = d["reduction"]
            open_trace.append(_trace(d, s.role))
            open_reasons += d.reasons
            per_slice_open.append({"slice_role": s.role, "series_ref": s.series_ref, "slice_index": s.slice_index,
                                   "iz_open_criterion": s.iz_open, "reduction": d["reduction"], "rule_id": d.rule_id})
        reduction = aggregate.reduction_joint(votes, rules)
        open_status = "not_assessable" if reduction == "not_assessable" else "assessed"
    if j.mouth_state_source in ("acquisition_order", "unknown") and j.open_slices:
        open_reasons.append("mouth_state_not_confirmed")
        review.append("mouth_state_not_confirmed")

    sdec = rules.decide("summary", closed=closed_cat, sagittal=sagittal, ml=ml, reduction=reduction)
    closed_trace += [_trace(pdec), _trace(sdec)]
    closed_review |= sdec.needs_review or pdec.needs_review
    closed_reasons += sdec.reasons + pdec.reasons

    # DDwoR subtype (clinical data only)
    clin = j.clinical
    freshness = criteria.clinical_freshness(clin.interval_days if clin else None, rules)
    below = (criteria.opening_below_limit(clin.max_assisted_opening_mm, clin.includes_vertical_overlap,
                                          clin.vertical_overlap_mm, rules) if clin else "unknown")
    subdec = rules.decide("ddwor_subtype", summary="ddwor" if sdec["summary"] == "ddwor" else "other",
                          clinical=freshness, opening_below_limit=below)
    open_trace.append(_trace(subdec))
    if freshness == "stale":
        limitations.append("clinical_data_older_than_limit_ignored")

    # representative posterior-band values from the central slice
    pb_angles: dict[str, float | None] = {}
    pb_crit_by_method: dict[str, str] = {}
    pb_criterion_joint, ref_method = "not_identified", "none"
    if central_pb:
        pb, s = central_pb
        pb_angles = dict(s.pb_angles)
        pb_crit_by_method = dict(pb.per_method)
        pb_criterion_joint, ref_method = pb.criterion, pb.method_used
    central_iz = next((s.iz for s in j.closed_slices if s.role == "central"), "not_identified")
    sv = pb_angles.get("slice_vertical")
    disc_closed = _meta(closed_status, closed_reasons, closed_review, closed_trace, _key_slices(j.closed_slices))
    disc_closed.update({
        "category": closed_cat,
        "summary": sdec["summary"],
        "position_detail": pdec["detail"],
        "pb_angle_by_method": pb_angles,
        "pb_clock_by_method": {m: (angle_to_clock(a) if a is not None else None) for m, a in pb_angles.items()},
        "pb_criterion_by_method": pb_crit_by_method,
        "pb_criterion": pb_criterion_joint,
        "iz_criterion": central_iz,
        "reference_method": ref_method if ref_method in REFERENCE_METHODS + ("consensus",) else "none",
        "drace_enzmann_within_10deg": criteria.drace_enzmann_within(sv, rules),
        "per_slice": per_slice_closed,
    })

    disc_open = _meta(open_status, open_reasons, any(t.get("rule_id") in ("RS-04", "RS-99") for t in open_trace),
                      open_trace, _key_slices(j.open_slices))
    disc_open.update({
        "reduction": reduction,
        "opening_adequate": adequate,
        "opening_standardized": None,          # assumption 1: unknown
        "mouth_state_source": j.mouth_state_source,
        "ddwor_subtype": subdec["subtype"],
        "per_slice": per_slice_open,
    })
    limitations.append("opening_not_standardized_unknown")

    # Complete vs partial applies to anterior-type displacement (section 4.4).
    detail = pdec["detail"]
    if detail in ("partial_anterior_lateral", "partial_anterior_medial"):
        extent = "partial"
    elif detail == "anterior":
        extent = "complete"
    elif detail in ("rotational_anterolateral", "rotational_anteromedial"):
        extent = "complete" if pattern == "all_displaced" else "partial"
    elif detail in ("indeterminate", "not_assessable"):
        extent = detail
    else:  # superior, lateral, medial, posterior
        extent = "not_applicable"
    direction = _meta("assessed" if pdec["detail"] != "not_assessable" else "not_assessable",
                      pdec.reasons, pdec.needs_review, [_trace(pdec)])
    direction.update({"sagittal_component": sagittal, "ml_component": ml, "extent": extent,
                      "coronal_available": j.coronal_available})

    # ---------------------------------------------------------------- mobility (4.6)
    tcat, treasons = criteria.translation_category(j.apex_offset_mm, rules) if j.open_slices else (
        "not_assessable", ["no_open_mouth_series"])
    mob, mreasons = criteria.mobility(tcat, rules)
    condyle_mobility = _meta("assessed" if tcat != "not_assessable" else "not_assessable", treasons + mreasons)
    condyle_mobility.update({"translation_category": tcat, "mobility": mob,
                             "condyle_translation_mm": j.translation_mm, "apex_offset_mm": j.apex_offset_mm})

    # ---------------------------------------------------------------- effusion (4.7)
    if not j.effusion_assessed:
        effusion = _not_implemented(rdc_tmd="not_assessable", larheim="not_assessable", binary="not_assessable")
    else:
        seq = "yes" if j.t2_closed_available else "no"
        eg = rules.decide("effusion_grade", sequence_ok=seq, larheim=j.larheim_grade)
        eb = rules.decide("effusion_binary", sequence_ok=seq, more_than_line=j.fluid_more_than_line)
        status = "not_assessable" if eg["rdc_tmd"] == "not_assessable" and eb["binary"] == "not_assessable" else "assessed"
        effusion = _meta(status, eg.reasons + eb.reasons, eg.needs_review or eb.needs_review, [_trace(eg), _trace(eb)])
        effusion.update({"rdc_tmd": eg["rdc_tmd"], "larheim": eg["larheim"], "binary": eb["binary"],
                         "area_mm2": None, "volume_mm3": None})

    # ---------------------------------------------------------------- marrow (4.8)
    if not j.marrow_assessed:
        marrow = _not_implemented(category="not_assessable", osteonecrosis_suspected="unknown")
    else:
        md = rules.decide("marrow", sequence_ok="yes" if j.marrow_sequences_ok else "no",
                          edema=j.edema, sclerosis=j.sclerosis)
        marrow = _meta("assessed" if md["category"] != "not_assessable" else "not_assessable",
                       md.reasons, md.needs_review, [_trace(md)])
        marrow.update({"category": md["category"], "osteonecrosis_suspected": md["osteonecrosis_suspected"]})

    # ---------------------------------------------------------------- osseous (4.9)
    if not j.osseous_assessed:
        osseous = _not_implemented(findings=[], djd_category="not_assessable", djd_grade=None,
                                   modality_basis="not_applicable", cbct_recommended="unknown")
    else:
        types = [f["type"] for f in j.osseous_findings]
        djd_f, ind_f = criteria.djd_inputs(types)
        dd = rules.decide("djd", djd_feature=djd_f, indeterminate_feature=ind_f, modality=j.modality)
        grade, greasons = (criteria.djd_grade(j.osseous_findings, rules) if dd["category"] == "djd" else (None, []))
        osseous = _meta("assessed", dd.reasons + greasons, dd.needs_review, [_trace(dd)])
        osseous.update({"findings": [dict(f) for f in j.osseous_findings], "djd_category": dd["category"],
                        "djd_grade": grade, "modality_basis": dd["basis"],
                        "cbct_recommended": dd["cbct_recommended"]})

    # ---------------------------------------------------------------- condyle position (4.11)
    cfp_slices = []
    for sp in j.joint_spaces:
        idx, cat = criteria.pullinger(sp.posterior_mm, sp.anterior_mm, rules)
        cfp_slices.append({"slice_role": sp.role, "anterior_space_mm": sp.anterior_mm,
                           "posterior_space_mm": sp.posterior_mm,
                           "index_pct": None if idx is None else round(idx, 2), "category": cat})
    if cfp_slices:
        condyle_fossa = _meta("assessed", ["research_parameter"])
    else:
        condyle_fossa = _meta("not_implemented", ["no_model_yet"])
    condyle_fossa.update({"method": "pullinger_1985", "research_parameter": True, "per_slice": cfp_slices})

    # ---------------------------------------------------------------- DC/TMD candidates (4.14)
    candidates: list[dict] = []
    if sdec["summary"] == "ddwr":
        candidates.append({"diagnosis": "DDwR", "subtype": None, "basis": "MRI", "confidence": None,
                           "note": "Intermittent locking is a clinical criterion; not assessed."})
    if sdec["summary"] == "ddwor":
        candidates.append({"diagnosis": "DDwoR", "subtype": subdec["subtype"], "basis": "MRI", "confidence": None,
                           "note": "Subtype needs clinical data (max assisted opening incl. vertical overlap)."})
    if osseous["djd_category"] == "djd":
        basis = "MRI screening; CBCT needed" if osseous["modality_basis"] == "MRI_suspicion" else osseous["modality_basis"]
        candidates.append({"diagnosis": "DJD", "subtype": None, "basis": basis, "confidence": None, "note": None})
    if condyle_mobility["translation_category"] == "beyond_apex":
        candidates.append({"diagnosis": "subluxation", "subtype": None, "basis": "MRI shows hypermobility only",
                           "confidence": None, "note": "Subluxation is a clinical diagnosis."})

    for block in (disc_closed, disc_open, direction, effusion, marrow, osseous):
        if block["needs_review"]:
            review.extend(r for r in block["reasons"] if r not in review)
    needs_review = bool(review)

    return {
        "side": j.side,
        "laterality_confirmed": j.laterality_confirmed,
        "laterality_method": j.laterality_method,
        "laterality_confidence": j.laterality_confidence,
        "disc_closed": disc_closed,
        "disc_open": disc_open,
        "direction": direction,
        "morphology": _not_implemented(category="not_assessable"),
        "condyle_mobility": condyle_mobility,
        "effusion": effusion,
        "bone_marrow": marrow,
        "osseous": osseous,
        "retrodiscal": _not_implemented(signal="not_assessable"),
        "condyle_fossa_position": condyle_fossa,
        "lateral_pterygoid": _not_implemented(category="not_assessable"),
        "red_flags": [],
        "dc_tmd_candidates": candidates,
        "wilkes_imaging_estimate": {"status": "not_implemented", "stage": None, "confidence": None,
                                    "label": "imaging-based estimate"},
        "limitations": sorted(set(limitations)),
        "needs_review": needs_review,
        "review_reasons": sorted(set(review)),
    }


class ReportBlocked(RuntimeError):
    """The study must not get a report (prompt section 5: a side error is a critical defect)."""


# needs_confirmation codes of the inventory that the reader must see as study limitations
_INVENTORY_LIMITATIONS = {"mouth_state_inferred_from_order", "mouth_state_unknown", "side_from_absolute_position",
                          "side_unknown", "dynamic_series", "repeated_acquisition", "sequence_class_conflict"}


def study_from_inventory(inv_study: dict[str, Any], pseudo_id: str,
                         acquired_at: str | None = None) -> dict[str, Any]:
    """Findings `study` block from one study of `tmjmri inventory` (series_inventory schema).

    Raises ReportBlocked when the inventory found a side conflict.
    """
    if inv_study["laterality"]["blocks_report"]:
        raise ReportBlocked("side conflict: no report until the side is confirmed")
    used: dict[str, set[str]] = {}
    for j in inv_study["joints"]:
        for group, refs in j["series"].items():
            if group in ("present", "failed_gates", "mouth_unknown_sag"):
                continue
            for ref in refs:
                used.setdefault(ref, set()).add(f"{j['side'].lower()}_{group}")
    series_found = [{
        "series_ref": s["series_ref"], "sequence_class": s["sequence"]["class"],
        "fat_suppressed": s["fat_suppression"]["value"], "plane": s["plane"]["label"],
        "side": s["side"]["value"], "mouth_state": s["mouth"]["state"],
        "used_for": sorted(used.get(s["series_ref"], set())),
    } for s in inv_study["series"] if not s["is_localizer"]]
    limitations = {"red_flags_not_assessed"} | set(inv_study.get("ood_flags", []))
    limitations |= {n for n in inv_study["laterality"]["notes"] if n != "side_conflict_blocks_report"}
    limitations |= {item.split(":", 1)[1] for item in inv_study["needs_confirmation"]
                    if item.split(":", 1)[1] in _INVENTORY_LIMITATIONS}
    sc = inv_study["scanner"]
    return {
        "pseudo_id": pseudo_id,
        "acquired_at": acquired_at,
        "patient_age_years": inv_study.get("patient_age_years"),
        "pediatric_mode": inv_study.get("pediatric_mode", "unknown"),
        "scanner": {"vendor": sc["vendor"], "model": sc.get("model"), "field_T": sc["field_T"],
                    "field_validated": sc["field_validated"]},
        "series_found": series_found,
        "quality": {"status": inv_study["quality"]["status"], "reasons": list(inv_study["quality"]["reasons"])},
        "ood_flags": list(inv_study.get("ood_flags", [])),
        "limitations": sorted(limitations),
    }


def detect_git_sha() -> str | None:
    """Commit of the running code when it runs from a git checkout, else None."""
    try:
        res = subprocess.run(["git", "-C", str(Path(__file__).resolve().parent), "rev-parse", "HEAD"],
                             capture_output=True, text=True, timeout=5, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    sha = res.stdout.strip()
    return sha if res.returncode == 0 and re.fullmatch(r"[0-9a-f]{40}", sha) else None


def build_findings(study: dict[str, Any], joints: list[dict[str, Any]], rules: RuleSet,
                   models: dict[str, str] | None = None, git_sha: str | None = None,
                   now: _dt.datetime | None = None, inventory_study: dict[str, Any] | None = None,
                   record_git_sha: bool = True) -> dict[str, Any]:
    """Assemble the report. With `inventory_study`, a side conflict blocks the report and every
    joint must be one the inventory found."""
    sides = [j["side"] for j in joints]
    if len(sides) != len(set(sides)):
        raise ValueError("each side may appear only once")
    if inventory_study is not None:
        if inventory_study["laterality"]["blocks_report"]:
            raise ReportBlocked("side conflict: no report until the side is confirmed")
        known = {j["side"] for j in inventory_study["joints"]}
        if not set(sides) <= known:
            raise ValueError(f"joint side(s) {sorted(set(sides) - known)} not found by the inventory")
    if git_sha is None and record_git_sha:
        git_sha = detect_git_sha()
    now = now or _dt.datetime.now(_dt.timezone.utc)
    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": now.isoformat(timespec="seconds"),
        "software": {"name": "dental-tmj-mri", "version": __version__, "git_sha": git_sha},
        "intended_use": INTENDED_USE,
        "disclaimer": {"uk": DISCLAIMER_UK, "en": DISCLAIMER_EN},
        "study": study,
        "joints": joints,
        "red_flags_assessed": False,
        "models": dict(models or {}),
        "rules_version": rules.version,
        "report_text": {"uk": None, "en": None},
        "review": {"status": "pending", "reviewer": None, "edits": []},
    }


def flags_from_findings(findings: dict[str, Any], now: _dt.datetime | None = None) -> dict[str, Any]:
    """tmj_flags.json for the planner. MRI-only absence never becomes 'false' for bone flags."""
    now = now or _dt.datetime.now(_dt.timezone.utc)

    def flag(value, basis, block) -> dict:
        ev = (block.get("evidence") or [None])[0]
        ref = f"{ev['series_ref']}#{ev['slice_index']}" if ev and ev.get("series_ref") else None
        return {"value": value, "confidence": block.get("confidence"), "evidence_ref": ref, "basis": basis,
                "validation_status": block.get("validation_status", RESEARCH)}

    joints = []
    for j in findings["joints"]:
        summary = j["disc_closed"]["summary"]
        ddwor = True if summary == "ddwor" else (False if summary in ("normal", "ddwr") else None)
        # the open-mouth slice shows (non-)reduction; fall back to the closed-mouth slice
        ddwor_block = j["disc_open"] if j["disc_open"].get("evidence") else j["disc_closed"]
        os_ = j["osseous"]
        basis = os_["modality_basis"]
        cbct_like = basis in ("CBCT", "CT")
        if os_["status"] != "assessed":
            djd, resorption, obasis = None, None, "not_assessed"
        else:
            types = {f["type"] for f in os_["findings"]}
            djd = True if os_["djd_category"] == "djd" else (False if cbct_like and os_["djd_category"] == "normal" else None)
            resorption = True if "condylar_resorption" in types else (False if cbct_like else None)
            obasis = basis
        eff = j["effusion"]
        efr = {"frank": True, "absent": False, "slight": False}.get(eff["rdc_tmd"])
        joints.append({
            "side": j["side"],
            "laterality_confirmed": j["laterality_confirmed"],
            "ddwor": flag(ddwor, "MRI" if ddwor is not None else "not_assessed",
                          {**j["disc_closed"], "evidence": ddwor_block.get("evidence", [])}),
            "djd": flag(djd, obasis, os_),
            "resorption_suspected": flag(resorption, obasis, os_),
            "effusion_frank": flag(efr, "MRI" if efr is not None else "not_assessed", eff),
        })
    return {
        "schema_version": SCHEMA_VERSION,
        "pseudo_id": findings["study"]["pseudo_id"],
        "generated_at": now.isoformat(timespec="seconds"),
        "source": {"module": "dental-tmj-mri", "version": findings["software"]["version"],
                   "rules_version": findings["rules_version"], "findings_ref": None},
        "intended_use": INTENDED_USE,
        "joints": joints,
    }
