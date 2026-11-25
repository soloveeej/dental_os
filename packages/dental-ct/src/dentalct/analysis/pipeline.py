"""analyze_case: segmentation + volume -> all measurements, flags and the planner export.

Since the v0 fixes (phase 2, section 13) every output carries ``schema_version``, the study ID and its
provenance; verdicts on parameters that are not approved are disabled; values that cannot be given are null
with reasons (``analysis.status``).  ``mode="research"`` adds the experimental signs and marks every output
Research use only (R-GEN-10, R-MIG-04).
"""

from __future__ import annotations

import copy
import time

import numpy as np
import SimpleITK as sitk

from .. import labels as L
from .. import provenance as PV
from ..ids import StudyId, as_study_id
from ..params import Params, load_reasons
from ..qa import dentition as DQ
from ..qa import orientation as OQ
from . import bone as B
from . import findings as FD
from . import structures as S
from . import teeth as T
from .context import Case
from .frame import build_frames, frame_for
from .status import add_na_reasons, set_limited, set_na

MODES = PV.MODES
QA_NOT_RUN = PV.QA_NOT_RUN        # the QA checks this release does not run yet: said in every output (provenance.py)
# what rule 3.6 takes away: every output keyed by a tooth number or built on the planes (R-QA-08)
BLOCKED_OUTPUTS = ("numbering", "teeth", "frames", "pairs", "restorations", "inventory", "structures.sinus_canal",
                   "structures.eruption", "structures.implant_sites", "structures.tad_sites", "structures.transverse",
                   "flags")
REMOVED_OPTIONS = {"experimental": "experimental signs run only in research mode (mode='research')",
                   "canal_margin_mm": "set implant_canal_margin_mm in configs/thresholds.yaml",
                   "sinus_margin_mm": "set implant_sinus_margin_mm in configs/thresholds.yaml"}


def _jsonable(obj):
    if isinstance(obj, dict):
        return {str(k): _jsonable(v) for k, v in obj.items() if not str(k).startswith("_")}
    if isinstance(obj, (list, tuple)):
        return [_jsonable(v) for v in obj]
    if isinstance(obj, np.ndarray):
        return obj.round(4).tolist()
    if isinstance(obj, (np.floating,)):
        return None if not np.isfinite(obj) else round(float(obj), 4)
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.bool_,)):
        return bool(obj)
    if isinstance(obj, float) and not np.isfinite(obj):
        return None
    return obj


def analyze_case(image: sitk.Image, labels: sitk.Image, case_id: str | StudyId = "case",
                 options: dict | None = None, log=print, *, params: Params | None = None,
                 mode: str = "clinical", native_voxel_mm: float | str | None = "image", config_dir=None,
                 patient: dict | None = None, dentition: dict | None = None, orientation: dict | None = None,
                 trust_phantom_id: bool = False) -> dict:
    """All measurements of one segmented CBCT.  ``case_id``: the study ID (``Q7K2M9XA_cbct``,
    ``phantom:<name>``; other text is kept as an unvalidated library ID).  ``native_voxel_mm``: ``"image"`` when
    the image is the scan itself, the original voxel when it was resampled, ``None`` when that is unknown.
    ``patient``: the sidecar's ``patient`` record (sex, age at the study); ``dentition``: a ``qa.dentition``
    already made (by ``predict``), else the check runs here.  A primary, mixed or undetermined dentition gives
    the result of rule 3.6: no tooth, plane or number anywhere (R-QA-08).  ``orientation``: the ``qa.orientation``
    record (the CLI passes the device and the doctor's confirmation); else the check runs here on the anatomy
    (with the grey image) alone, and a study's left-right stays unconfirmed - the same result, with no side
    either (R-QA-04).  ``trust_phantom_id``: a library caller vouches that ``image`` is its own synthetic phantom
    (the CLI never does: it trusts a phantom by the record ``dentalct phantom`` wrote)."""
    opt = {"bone_profile": True}
    for key, why in REMOVED_OPTIONS.items():
        if key in (options or {}):
            raise ValueError(f"option '{key}' was removed: {why}")
    opt.update(options or {})
    if mode not in MODES:
        raise ValueError(f"mode must be one of {MODES}")
    sid = as_study_id(case_id)
    t0 = time.time()
    case = Case(image, labels, sid.study_id, params=params, native_voxel_mm=native_voxel_mm)
    P = case.P
    reasons = load_reasons(config_dir)
    age = (patient or {}).get("age")
    dent = dentition or DQ.assess(labels, age, P, age_source="sidecar" if age else None,
                                  age_status=(patient or {}).get("age_status") if patient is not None else None)
    ori = orientation or OQ.assess(labels, study_kind=sid.kind, study_id=sid.study_id, config=config_dir,
                                   image=image, trust_phantom_id=trust_phantom_id)
    if DQ.blocked(dent) or OQ.unconfirmed(ori):
        why = (["dentition " + str(dent.get("type", "unknown"))] if DQ.blocked(dent) else []) + \
            (["orientation unconfirmed"] if OQ.unconfirmed(ori) else [])
        log(f"[analyze] {sid.study_id}: {' and '.join(why)} - no tooth numbers, teeth or planes in the outputs")
        return _blocked_result(case, image, labels, sid, P, reasons, mode, dent, opt, ori,
                               devices_sha256=OQ.profiles_digest(config_dir))
    unnumbered = [v for v in L.UNNUMBERED_TEETH if v in case.present]
    if unnumbered:
        log("[analyze] unnumbered teeth in the label map: run post-processing or fusion first; "
            "they are left out of per-tooth measurements")
    log(f"[analyze] {sid.study_id}: {len(case.teeth)} teeth, grid {list(image.GetSize())}, "
        f"spacing {image.GetSpacing()[0]:.2f} mm, mode {mode}, resolution limit {case.res.limit_mm:.2f} mm")

    # 1) raw tooth geometry and the reference frames
    geo = {}
    for f in case.teeth:
        g = T.raw_geometry(case, f)
        if g is not None:
            geo[f] = g
    frames = build_frames(geo, P)

    # 2) restorations first (a crowned tooth has no enamel to find the CEJ)
    rest = FD.restorations(case, {})
    crowned = {c["on_tooth"] for c in rest["crowns"] if c.get("on_tooth")}
    crowned |= {f for c in rest["bridges"] for f in c.get("abutments", [])}

    # 3) per-tooth measurements
    teeth: dict[int, dict] = {}
    for f, g in geo.items():
        fr = frame_for(frames, f)
        teeth[f] = T.measure_tooth(case, g, fr, restored=f in crowned)
    seg_na = dent.get("segments") or {}
    for f, t in teeth.items():
        if DQ.segment_of(f) in seg_na:
            add_na_reasons(t, "numbering", *seg_na[DQ.segment_of(f)])   # persistent primary tooth suspected
    t1 = time.time()
    log(f"[analyze] teeth measured in {t1 - t0:.0f} s")

    # 4) bone around each erupted tooth
    for f, t in teeth.items():
        fr = frame_for(frames, f)
        if fr is None or t.get("_crest_t") is None:
            if opt["bone_profile"]:
                set_na(t, "bone", "dependency:occlusal_plane" if fr is None else "dependency:crest")
            continue
        if (t.get("tip_to_occlusal_plane_mm") or 0.0) < -P["below_plane_skip_mm"]:
            t["bone_note"] = "below the occlusal plane: bone envelope not measured"
            set_na(t, "bone", "dependency:tip_to_occlusal_plane_mm", *P.pending("below_plane_skip_mm"))
            continue
        if opt["bone_profile"]:
            t["bone"] = B.analyse_bone(case, t, fr)
            if t.get("frame_borrowed"):
                set_limited(t, "bone", f"dependency:frame_{L.jaw_of(f)}", *P.pending("min_teeth_plane"))
    t2 = time.time()
    log(f"[analyze] bone measured in {t2 - t1:.0f} s")

    # 5) neighbouring teeth
    pairs = T.neighbour_pairs(list(teeth))
    prox, par, inter = [], [], {}
    for a, b in pairs:
        fr = frame_for(frames, a)
        r = T.root_proximity(case, teeth[a], teeth[b], fr)
        if r:
            prox.append(r)
        if fr is not None:
            par.append(T.parallelism(teeth[a], teeth[b], fr))
            d = B.interdental(case, teeth[a], teeth[b], fr)
            if d:
                inter[f"{a}-{b}"] = d

    # 6) structures and sites
    structures = {
        "sinus_canal": S.sinus_and_canal(case, teeth, frames),
        "eruption": S.eruption_status(case, teeth, frames),
        "implant_sites": S.implant_sites(case, teeth, frames),
        "tad_sites": S.tad_sites(case, teeth, pairs, inter),
        "transverse": S.transverse(case, teeth, frames),
        "airway": S.airway(case, frames),
    }
    if structures["airway"] is None:
        set_na(structures, "airway", "no_class:pharynx")       # no pharynx in the label map: not assessed

    # values outside the tooth records that were computed with a borrowed plane are limited too (S7)
    borrowed = {f for f, t in teeth.items() if t.get("frame_borrowed")}

    def limit_borrowed(entry: dict, keys, fdis) -> None:
        jaws = sorted({L.jaw_of(f) for f in fdis if f in borrowed})
        if not jaws:
            return
        why = [f"dependency:frame_{j}" for j in jaws] + P.pending("min_teeth_plane")
        for k in keys:
            if entry.get(k) is not None:
                set_limited(entry, k, *why)

    for d in inter.values():
        limit_borrowed(d, ("contact_to_crest_mm", "papilla_risk"), d["pair"])
    for pp in par:
        limit_borrowed(pp, ("md_angle_difference_deg",), pp["pair"])
    for site in structures["tad_sites"]:
        limit_borrowed(site, ("inter_radicular_mm", "suitability"), site["pair"])
    for f, e in structures["eruption"].items():
        limit_borrowed(e, ("tip_below_plane_mm", "status", "winter_angle_deg", "winter", "pell_gregory_depth"), [f])

    # 7) findings; the experimental signs only in research mode
    for f, t in teeth.items():
        rf = FD.root_filling(case, t)
        if rf:
            t["root_filling"] = rf
        if case.has_pulp_labels:
            t["pulp"] = FD.pulp_info(case, t, research=mode == "research")
        if mode == "research" and (t.get("tip_to_occlusal_plane_mm") or 0) > -P["below_plane_skip_mm"]:
            pa = FD.periapical_lucency(case, t)
            if pa:
                t["periapical"] = pa
    result = {
        "mode": mode,
        "grid": {"size_xyz": list(image.GetSize()), "spacing_mm": list(image.GetSpacing())},
        "resolution": case.res.as_dict(),
        "frames": {k: (v.as_dict() if hasattr(v, "as_dict") else v) for k, v in frames.items()},
        "teeth": teeth,
        "pairs": {"root_proximity": prox, "parallelism": par, "interdental": list(inter.values())},
        "structures": structures,
        "restorations": rest,
        "inventory": FD.inventory(case, teeth),
        "label_schema": "v2" if L.has_v2_classes(case.raw_lbl) else "v1",
        "_grey_levels": case.grey,            # device-dependent grey values are not reported (R-QA-16)
        "options": opt,
        "review": {"status": "auto_unreviewed"},
        "qa": {"status": "not_run", "dentition": dent, "orientation": ori, "checks_not_run": list(QA_NOT_RUN)},
    }
    # the numbers against the anatomy of the map analysed - predict's map, an edited one or the one renumbered from the
    # scan: a tooth on the other side of the midline or a reversed arch order is a sign of a wrong numbering or of a
    # mirror; such a tooth is limited here, in the report and in the planner files (dental-ct audit 17.11.2026, P1-12)
    from ..postprocess import numbering_checks

    checks = numbering_checks(case.lbl, image, P)
    if checks:
        result["qa"]["numbering_checks"] = checks
        named = {c["tooth"] for c in checks if c["kind"] == "side"} | \
            {f for c in checks if c["kind"] == "order" for f in c["teeth"]}
        if any(c["kind"] == "jaws" for c in checks):
            named |= set(teeth)
        for f in sorted(named & set(teeth)):
            # the checks' tolerances are protective and pending: the limit says so (P1-11)
            set_limited(teeth[f], "numbering", "qa_limited:numbering_check", *P.pending("numbering_checks"))
        # a tooth whose number names the wrong side (or jaw) was measured to the canal or sinus of the number's side:
        # those relations are not assessed (review of stages 2-3 of the audit, S4); a reversed order keeps the side
        sided = {c["tooth"] for c in checks if c["kind"] == "side"} | \
            (set(teeth) if any(c["kind"] == "jaws" for c in checks) else set())
        er = structures.get("eruption") or {}
        for f in sorted(sided):
            rels = [structures.get("sinus_canal", {}).get(f), (er.get(f) or {}).get("canal")]
            for rel in [r for r in rels if r]:
                rel.pop("suspicion", None)            # a possible contact with the other side's canal says nothing
                for k in S.RELATION_KEYS:
                    if k in rel or k in (rel.get("not_assessed") or {}):
                        set_na(rel, k, "dependency:numbering_check")
    if mode == "clinical":
        # the experimental signs are not looked for in clinical mode: say so, so that no sign is not read as
        # "no lesion" (R-MIG-04, H11)
        result["not_assessed"] = {"periapical_lucency": ["research_only"], "pulp_visibility": ["research_only"]}
    result["flags"] = FD.collect_flags(result)
    prov = PV.build(sid, P, reasons, mode=mode, image=image, labels=labels,
                    devices_sha256=OQ.profiles_digest(config_dir))
    result = PV.stamp(result, "analysis", sid, prov)
    log(f"[analyze] done in {time.time() - t0:.1f} s: {len(result['flags'])} flags")
    result["_case"] = case
    result["_frames"] = frames
    result["_study"] = sid
    return result


def _blocked_result(case: Case, image, labels, sid: StudyId, P: Params, reasons, mode: str, dent: dict,
                    opt: dict, ori: dict | None = None, devices_sha256: str | None = None) -> dict:
    """The result under rule 3.6 (R-QA-08) or an unconfirmed orientation (R-QA-04; phase 2, section 2.3, rules 1
    and 2): no tooth, plane, pair, site, tooth number or side; what depends on neither (the airway) is measured;
    QA is limited; every output that depends on them is not assessed with the reasons."""
    why = []
    if DQ.blocked(dent):
        why += list(dent.get("reasons") or ["mixed_dentition"])
    unsided = OQ.unconfirmed(ori)
    if unsided:
        why += [r for r in (ori or {}).get("reasons") or ["orientation_unconfirmed"] if r not in why]
        dent = DQ.without_sides(dent)              # a quadrant's name is a side
    structures = {"airway": S.airway(case, {})}
    if structures["airway"] is None:
        set_na(structures, "airway", "no_class:pharynx")
    result = {
        "mode": mode,
        "grid": {"size_xyz": list(image.GetSize()), "spacing_mm": list(image.GetSpacing())},
        "resolution": case.res.as_dict(),
        "qa": {"status": "limited", "dentition": dent, "orientation": ori, "checks_not_run": list(QA_NOT_RUN)},
        "blocked": {"rule": "3.6" if DQ.blocked(dent) else "orientation", "reasons": why,
                    "unsided": unsided},
        "frames": {}, "teeth": {}, "pairs": {}, "structures": structures, "restorations": {}, "inventory": None,
        "flags": [],
        "label_schema": "v2" if L.has_v2_classes(case.raw_lbl) else "v1",
        "options": opt,
        "review": {"status": "auto_unreviewed"},
        "not_assessed": {k: list(why) for k in BLOCKED_OUTPUTS},
    }
    if mode == "clinical":
        result["not_assessed"].update({"periapical_lucency": ["research_only"], "pulp_visibility": ["research_only"]})
    prov = PV.build(sid, P, reasons, mode=mode, image=image, labels=labels, devices_sha256=devices_sha256)
    result = PV.stamp(result, "analysis", sid, prov)
    result["_case"] = case
    result["_frames"] = {}
    result["_study"] = sid
    return result


def is_blocked(result: dict | None) -> bool:
    """An analysis result under rule 3.6 or an unconfirmed orientation (or whose checks did not clear it)."""
    qa = (result or {}).get("qa") or {}
    return bool(result) and (bool(result.get("blocked")) or DQ.blocked(qa.get("dentition"))
                             or OQ.unconfirmed(qa.get("orientation")))


def planner_qa(result: dict) -> dict:
    """The QA state a planner file carries (dental-ct audit of 17.11.2026, P1-07): the analysis' QA status, the checks
    this version does not run, the dentition type and the orientation status, and the numbering checks that failed -
    never for a blocked result, whose file names no tooth (review of stage 4 of the audit, M3)."""
    qa = result.get("qa") or {}
    out = {"status": qa.get("status"), "checks_not_run": list(qa.get("checks_not_run") or QA_NOT_RUN),
           "dentition": (qa.get("dentition") or {}).get("type"),
           "orientation": (qa.get("orientation") or {}).get("status")}
    if qa.get("numbering_checks") and not is_blocked(result):
        out["numbering_checks"] = copy.deepcopy(qa["numbering_checks"])
    return out


def planner_export(result: dict) -> dict:
    """What the aligner planner needs per tooth (CBCT LPS mm; fusion.py adds the scan frame).

    Values that cannot be given are null with their reasons: the movement envelope until its margin is
    approved and the tooth reviewed (R-MIG-01), lengths from an estimated CEJ (R-MIG-02).  The CEJ point
    always carries its method and status.  The file says what v0 is - not validated, not for clinical decisions, the
    volume not reviewed (``validation``) - and the QA state (``qa``): P1-07.  A result without its provenance is
    refused (R-GEN-06)."""
    PV.require(result, "analysis result")
    head = {k: result.get(k) for k in ("schema_version", "study_id", "patient_pseudo_id", "case_id", "study_kind",
                                       "validation")}
    if is_blocked(result):
        # rule 3.6 (R-FUS-06): a file with the status and its reasons only - no teeth, planes or envelope
        why = list((result.get("blocked") or {}).get("reasons") or ["mixed_dentition"])
        out = {**head, "status": "not_assessable", "reasons": why, "review": copy.deepcopy(result.get("review")),
               "qa": planner_qa(result), "provenance": copy.deepcopy(result.get("provenance"))}
        out["schema_version"] = PV.SCHEMA["planner"]
        if result.get("research_use_only"):
            out["research_use_only"] = result["research_use_only"]
        PV.require(out, "planner export")
        return out
    teeth_out, withheld = {}, {}
    for f, t in result["teeth"].items():
        if (t.get("not_assessed") or {}).get("numbering"):
            withheld[f"teeth.{f}"] = list(t["not_assessed"]["numbering"])   # its number may be a primary tooth's
            continue
        b = t.get("bone") or {}
        cej = t.get("cej") or {}
        item = {
            "axis": t.get("axis"), "apex": t.get("apex"), "apices": t.get("apices"),
            "crown_tip": t.get("crown_tip"), "cej": cej.get("point"),
            "cej_method": cej.get("method"), "cej_status": cej.get("status"),
            "crest": (t.get("crest") or {}).get("point"),
            "center_of_resistance": t.get("center_of_resistance"),
            "root_length_mm": t.get("root_length_mm"), "n_roots": t.get("n_roots"),
            "angulation_deg": t.get("angulation_deg"), "inclination_deg": t.get("inclination_deg"),
        }
        na = {k: v for k, v in (t.get("not_assessed") or {}).items() if k in item}
        lim = {k: v for k, v in (t.get("limited") or {}).items() if k in item}
        if (t.get("limited") or {}).get("numbering"):       # the tooth's number contradicts its place (P1-12)
            lim["numbering"] = list(t["limited"]["numbering"])
        if cej.get("status") == "limited":
            lim["cej"] = list(cej.get("reasons", []))
        env = b.get("envelope")
        if env is None:
            item["envelope_mm"] = None
            na["envelope_mm"] = list((t.get("not_assessed") or {}).get("bone") or ["dependency:bone"])
        else:
            item["envelope_mm"] = {side: {k: v for k, v in env[side].items() if k != "not_assessed"}
                                   for side in ("buccal", "lingual")}
            reasons = sorted({r for side in ("buccal", "lingual")
                              for rs in (env[side].get("not_assessed") or {}).values() for r in rs})
            if reasons:
                na["envelope_mm"] = reasons
        if na:
            item["not_assessed"] = na
        if lim:
            item["limited"] = lim
        teeth_out[str(f)] = item
    out = {"coordinate_system": "CBCT, LPS millimetres", "frames": result["frames"], "teeth": teeth_out,
           "review": copy.deepcopy(result.get("review")), "qa": planner_qa(result)}
    if withheld:
        out["not_assessed"] = withheld
    out = {**head, **out, "provenance": copy.deepcopy(result.get("provenance"))}
    out["schema_version"] = PV.SCHEMA["planner"]
    if result.get("research_use_only"):
        out["research_use_only"] = result["research_use_only"]
    PV.require(out, "planner export")
    return out


def to_json(result: dict) -> dict:
    return _jsonable(result)
