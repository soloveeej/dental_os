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
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import numpy as np

from . import (DISCLAIMER_EN, DISCLAIMER_UK, INTENDED_USE, LATERALITY_NOTICE_EN, LATERALITY_NOTICE_UK, OUT_OF_SCOPE_EN,
               OUT_OF_SCOPE_UK, __version__)
from .rules import RuleSet
from .ingest import orientation
from .rules import aggregate, criteria, geometry
from .rules.engine import ParamPending
from .rules.geometry import REFERENCE_METHODS, angle_to_clock

SCHEMA_VERSION = "0.12.0"         # tmj_findings (0.3.0: 2026-11-03; 0.4.0: aspect_assumed_square; 0.5.0: angles_assessable, 2026-11-08; 0.6.0: laterality_notice, 2026-11-09; 0.7.0: acceptance_eligible, 2026-11-10; 0.8.0: synthetic, stage R; 0.9.0: routing_trace, 2026-11-12; 0.10.0: review items and audit, ADR-0022; 0.11.0: overlay of key images, ADR-0023; 0.12.0: red_flags_assessed const false, acquired_at always null, audit 2026-11-18 P2-02)
FLAGS_SCHEMA_VERSION = "0.5.0"    # tmj_flags (0.4.0: null_means not_cleared, decision 2026-11-06, item 3; 0.5.0: review_status, rejected_by_clinician, ADR-0022)
# The only joint summaries that clear a joint of DDwoR (planner flag ddwor = false). Every other
# summary that is not ddwor gives null, which the planner must treat as "not cleared"
# (decision 2026-11-06, item 3); the safety metric of stage (а) counts a miss as ddwor = false.
DDWOR_CLEARING = ("normal", "ddwr")


def ddwor_value(summary: str) -> bool | None:
    """Planner flag ddwor of one joint summary: True, False (cleared) or None (not cleared)."""
    return True if summary == "ddwor" else (False if summary in DDWOR_CLEARING else None)
RESEARCH = "research"


# ----------------------------------------------------------------------------- inputs
@dataclass
class ClosedSlice:
    role: str                                   # lateral | central | medial (third of the joint)
    visibility: str = "visible"                 # visible | not_visible
    pb_angles: dict[str, float | None] = field(default_factory=dict)
    iz: str = "not_identified"                  # between | anterior | posterior | not_identified
    series_ref: str | None = None
    slice_index: int | None = None
    lateral_order: int | None = None            # 0 = most lateral slice of the joint
    condyle_radius_mm: float | None = None      # circle fitted to the superior contour (decision 2026-10-31)
    # angle between the line centre -> PB/bilaminar junction and the tangent from the centre to
    # the posterior-most PB contour (decision 2026-11-03, item 2: control)
    pb_tangent_offset_deg: float | None = None
    # Shaefer's reference point on the condyle (geometry.ClockFrame.reference_point, LPS mm) or
    # why it could not be placed (reference_note); recorded, not used for the angle (item 1)
    shaefer_point_lps_mm: list[float] | None = None
    shaefer_point_note: str | None = None
    # a 2D export: its angles assume square pixels -> the 7 deg band (decision 2026-11-08, item 2)
    aspect_assumed_square: bool = False
    # False for a published 2D export on a raster neither its declared matrix nor proportional
    # to it: cropping cannot be told from non-uniform scaling, so no angle is computed (decision
    # 2026-11-08, 22:05, item 2); any angle given is dropped
    angles_assessable: bool = True


@dataclass
class OpenSlice:
    role: str
    iz_open: str = "not_identified"
    series_ref: str | None = None
    slice_index: int | None = None


@dataclass
class SeriesLandmarks:
    """Landmarks of one series in scanner coordinates (LPS, mm) for the anatomical orientation
    check (decision 2026-11-08, 23:19, item 1; ``geometry.orientation_check``)."""
    series_ref: str
    fossa_roof_lps_mm: list[float] | None = None
    condyle_centre_lps_mm: list[float] | None = None
    eminence_apex_lps_mm: list[float] | None = None


@dataclass
class SeriesPairCheck:
    """One ordered pair of the cross-series check (decisions 2026-11-09, item 2, and 2026-11-10,
    item 1): the series compared with a partner of the same frame of reference under its own
    transform and the seven false variants (``ingest.orientation.cross_series_similarity``;
    series in different mouth states on the temporal bone above the condyle only). The caller
    records every ordered pair of each frame-of-reference group of the study, both joints
    included; the facts are those of the ingest (UIDs compared exactly there), and the assembler
    recomputes each verdict from the similarities and the overlap."""
    series_ref: str
    partner_ref: str
    same_frame_of_reference: bool
    series_mouth: str                       # closed | open | ... (the mouth state of each series)
    partner_mouth: str
    partner_sagittal: bool
    overlap_voxels: int                     # voxels with data in both series (and in the region)
    landmark_in_overlap: bool               # the condylar centre; the fossa roof across mouth states
    similarity_own: float | None
    similarity_variants: dict[str, float] = field(default_factory=dict)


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
    jma_interval_days: int | None = None
    jma_max_opening_chord_mm: float | None = None   # this joint's side


@dataclass
class JointInput:
    side: str
    laterality_method: str
    laterality_confirmed: bool = False
    laterality_confidence: float | None = None
    closed_slices: list[ClosedSlice] = field(default_factory=list)
    open_slices: list[OpenSlice] = field(default_factory=list)
    mouth_state_source: str = "unknown"
    # condylar-centre displacement closed -> open after registration on the temporal bone
    # (chord, mm; decision 2026-10-31 items 5 and 8)
    translation_mm: float | None = None
    apex_offset_mm: float | None = None         # Delta of section 4.6, + anterior of the apex
    # Pixel sizes of the series the millimetres come from: the inventory's PixelSpacing, and only
    # when its mm_scale is trusted (original MR image, consistent tags; H5). None = unknown,
    # never 1.0 (decision 2026-11-06, item 1): every mm value of that series is then ignored.
    open_pixel_spacing_mm: float | None = None  # also for apex_tolerance_mm = max(1.0, 2 x pixel)
    closed_pixel_spacing_mm: float | None = None
    disc_shift_mm: float | None = None          # disc vs temporal bone, closed -> open (stuck disc)
    disc_moves: str = "unknown"                 # used only when disc_shift_mm is not measured
    coronal_available: bool = False
    ml_component: str = "not_assessable"
    ml_series_ref: str | None = None            # the coronal series the ML component is read on
    effusion_assessed: bool = False
    effusion_sequence: str = "none"             # reference (T2, T2 FS) | non_reference (STIR, PD FS) | none
    larheim_grade: str = "unknown"              # read on reference sequences only
    rdc_grade: str = "unknown"                  # read directly on non-reference sequences
    # Ahmad & Schiffman 2016, table 2 (operational criterion, decision 2026-11-03, item 0):
    # bright signal beyond the bony contours with a convex shape in the anterior or posterior
    # recess -> "yes"; none, or following the contours -> "no"
    fluid_beyond_contours: str = "unknown"
    fluid_more_than_line: str = "unknown"       # Westesson & Brooks 1992: fallback only
    marrow_assessed: bool = False
    marrow_edema_sequence: str = "none"         # fs_fluid (T2 FS, STIR, PD FS) | non_fs_t2 | none
    marrow_sclerosis_sequences_ok: bool = False # PD or T1 without FS + T2
    edema: str = "unknown"
    sclerosis: str = "unknown"
    osseous_assessed: bool = False
    osseous_findings: list[dict] = field(default_factory=list)
    modality: str = "MRI"
    joint_spaces: list[JointSpace] = field(default_factory=list)
    clinical: ClinicalContext | None = None
    # landmarks of every series a read comes from: a series whose landmarks contradict anatomy
    # is not processed (decision 2026-11-08, 23:19, item 1), nor one without all three (a check
    # not made is not passed: confirmed 2026-11-09, item 2), unless it passes the cross-series
    # check against a fully checked closed-mouth sagittal series of the same study
    series_landmarks: list[SeriesLandmarks] = field(default_factory=list)
    # every series is compared with every other series of its frame of reference; a pair that
    # does not match stops the whole group, and only a DICOM slice with its pixels releases a
    # series of it (decision 2026-11-10, item 1): the series so proven
    series_pair_checks: list[SeriesPairCheck] = field(default_factory=list)
    pixel_proven_series: list[str] = field(default_factory=list)
    # the pairs the other joints of the study recorded (``assemble_joints`` fills it): a frame of
    # reference is one group for the whole study, so a mismatch found through one joint stops a
    # series that both joints read (independent review of 2026-11-18, B-03)
    study_pair_checks: list[SeriesPairCheck] = field(default_factory=list)


def clinical_context_from_input(doc: dict[str, Any], side: str | None = None) -> ClinicalContext | None:
    """Clinical context from a clinical_input.json document.

    Usage rules of the answers (question 6): clinical opening gives the DDwoR subtype (rule 2);
    instrument data are context only and never change an MRI finding (rule 3); data more than
    30 days from the MRI are ignored (rule 4). The JMA chord of ``side`` is read for rule 1,
    which stays disabled until a JMA parser and a real export exist (decision 2026-10-31,
    item 8).
    """
    from .schemas import validate

    validate("clinical_input", doc)
    ax = doc.get("dc_tmd_axis1") or {}
    jma = doc.get("jaw_motion_analysis") or {}
    chord = None
    if side and jma:
        chord = ((jma.get("condylar_path") or {}).get(side) or {}).get("max_opening_chord_mm")
    if not ax and chord is None:
        return None
    return ClinicalContext(interval_days=doc.get("interval_days_exam_to_mri"),
                           max_assisted_opening_mm=ax.get("max_assisted_opening_mm"),
                           includes_vertical_overlap=ax.get("openings_include_vertical_incisal_overlap"),
                           vertical_overlap_mm=ax.get("vertical_incisal_overlap_mm"),
                           jma_interval_days=jma.get("interval_days_to_mri") if jma else None,
                           jma_max_opening_chord_mm=chord)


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


def _fmt(v: Any) -> str:
    if v is None:
        return "none"
    if isinstance(v, bool):
        return "yes" if v else "no"
    return f"{v:g}" if isinstance(v, float) else str(v)


def _criterion_trace(rule_id: str, param: str, section: str, rules: RuleSet, inputs: dict[str, Any],
                     outputs: dict[str, Any], slice_role: str | None = None) -> dict:
    """The trace of a category a criterion function gives (no decision table): the function, the
    parameter it reads with that parameter's source verbatim, the inputs and the output, so
    every reported category names its rule (gate of stage R, ADR-0021)."""
    spec = rules.params[param]
    t = {"table": "criterion", "rule_id": rule_id,
         "rule_status": "approved" if spec.get("status") == "approved" and not spec.get("provisional") else "provisional",
         "source": f"Clinical definitions {section}; parameter {param}: {' '.join(str(spec['source']).split())}",
         "inputs": {k: _fmt(v) for k, v in inputs.items()},
         "outputs": {k: _fmt(v) for k, v in outputs.items()}}
    if slice_role:
        t["slice_role"] = slice_role
    return t


def _not_implemented(**fields: Any) -> dict[str, Any]:
    out = _meta("not_implemented", ["no_model_yet"])
    out.update(fields)
    return out


def _overlay(landmarks: "SeriesLandmarks | None", shaefer_point: list[float] | None = None) -> dict | None:
    """What the key image of a slice draws (ADR-0023): the landmarks of its series (the fossa
    roof, the condylar centre, the eminence apex) and Shaefer's reference point where it was
    placed, in patient coordinates as measured. The key image draws them only if they lie on
    the slice; stage (а) adds the posterior-band junction, the 12:00 lines and the contours."""
    points = []
    if landmarks is not None:
        for name, value in (("condyle_centre", landmarks.condyle_centre_lps_mm),
                            ("fossa_roof", landmarks.fossa_roof_lps_mm),
                            ("eminence_apex", landmarks.eminence_apex_lps_mm)):
            if value is not None:
                points.append({"name": name, "lps_mm": [float(v) for v in value]})
    if shaefer_point is not None:
        points.append({"name": "shaefer_reference_point", "lps_mm": [float(v) for v in shaefer_point]})
    return {"points": points} if points else None


def _key_slices(slices, landmarks: dict[str, "SeriesLandmarks"] | None = None) -> list[dict]:
    ev = []
    for s in slices:
        if s.series_ref is not None and s.role == "central":
            item = {"kind": "key_slice", "series_ref": s.series_ref, "slice_index": s.slice_index,
                    "slice_role": "central", "image_ref": None, "description": None}
            overlay = _overlay((landmarks or {}).get(s.series_ref), getattr(s, "shaefer_point_lps_mm", None))
            if overlay is not None:
                item["overlay"] = overlay
            ev.append(item)
    return ev


# --------------------------------------------------------------------------- assembly
NOT_CHECKED = "orientation_not_checked"
CROSS_SERIES_MISMATCH = "cross_series_mismatch"
WITHOUT_PARTNER = "series_without_cross_series_partner"


def orientation_failures(j: JointInput, rules: RuleSet) -> tuple[dict[str | None, list[str]], set[str]]:
    """The series of this joint's orientation-dependent reads that are not processed, with the
    reasons, and those processed without a cross-series partner (decisions 2026-11-08, 23:19,
    item 1; 2026-11-09, item 2; 2026-11-10, item 1).

    * The anatomical check: a violated condition always stops the series; a series passes when
      both conditions hold on its landmarks, or — none violated — when it matches a sagittal
      series that passed in full by its landmarks, closed mouth in both (the second way). The
      check is a gate: a series that passes neither way is not processed
      (``orientation_not_checked``), nor a read that names no series (key None).
    * The cross-series check of every series against the others of its frame of reference
      (``orientation.group_status``, with the provisional ``cross_series_margin_min`` and
      ``cross_series_overlap_min_voxels``): any pair that does not match stops every series of
      the group (``cross_series_mismatch``) except one a DICOM slice with its pixels proved; a
      series without a performed comparison is processed with the residual risk and returned in
      the second set — its joint enters no test set of an acceptance criterion."""
    needed: set[str | None] = {s.series_ref for s in j.closed_slices} | {s.series_ref for s in j.open_slices}
    if j.coronal_available and j.ml_component != "not_assessable":
        needed.add(j.ml_series_ref)
    violated: dict[str, list[str]] = {}
    complete: set[str] = set()
    for s in j.series_landmarks:
        conditions = geometry.orientation_conditions(s.fossa_roof_lps_mm, s.condyle_centre_lps_mm,
                                                     s.eminence_apex_lps_mm)
        reasons = [geometry.ORIENTATION_CONDITIONS[n] for n, holds in conditions.items() if holds is False]
        if reasons:
            violated.setdefault(s.series_ref, [])
            violated[s.series_ref] += [r for r in reasons if r not in violated[s.series_ref]]
        elif all(holds for holds in conditions.values()):
            complete.add(s.series_ref)
    complete -= set(violated)
    margin_min = rules.param("cross_series_margin_min")
    overlap_min = rules.param("cross_series_overlap_min_voxels")

    def status(c: SeriesPairCheck) -> str:
        return orientation.pair_status(c.similarity_own, c.similarity_variants, c.overlap_voxels,
                                       c.landmark_in_overlap, margin_min, overlap_min)

    pairs = {(c.series_ref, c.partner_ref): c for c in [*j.study_pair_checks, *j.series_pair_checks]}
    groups = orientation.group_status(
        [{"series_ref": c.series_ref, "partner_ref": c.partner_ref, "same_frame_of_reference": c.same_frame_of_reference,
          "overlap_voxels": c.overlap_voxels, "landmark_in_overlap": c.landmark_in_overlap,
          "own": c.similarity_own, "variants": c.similarity_variants} for c in pairs.values()],
        margin_min, overlap_min)
    second_way = {c.series_ref for c in j.series_pair_checks
                  if c.partner_ref in complete and c.partner_ref != c.series_ref and c.same_frame_of_reference
                  and c.series_mouth == "closed" and c.partner_mouth == "closed" and c.partner_sagittal
                  and status(c) == "match"}
    proven = set(j.pixel_proven_series)
    out: dict[str | None, list[str]] = {}
    unpartnered: set[str] = set()
    for ref in needed:
        if ref in violated:
            out[ref] = violated[ref]
        elif ref is not None and groups.get(ref) == "mismatch" and ref not in proven:
            out[ref] = [CROSS_SERIES_MISMATCH]
        elif ref is None or not (ref in complete or ref in second_way):
            out[ref] = [NOT_CHECKED]
        elif groups.get(ref, "without_partner") == "without_partner":
            unpartnered.add(ref)
    # a series of this joint that no slice names - its landmarks or its pairs are given, so a read
    # comes from it (effusion, marrow, bone, joint spaces cannot say which) - stops too when its
    # check fails: those reads go with it (independent review of 2026-11-18, B-02; assumption 38)
    own = {s.series_ref for s in j.series_landmarks} | {c.series_ref for c in j.series_pair_checks}
    for ref in sorted(r for r in own - needed if r is not None):
        if ref in violated:
            out[ref] = violated[ref]
        elif groups.get(ref) == "mismatch" and ref not in proven:
            out[ref] = [CROSS_SERIES_MISMATCH]
    return out, unpartnered


def assemble_joints(inputs: list[JointInput], rules: RuleSet) -> list[dict[str, Any]]:
    """Every joint of one study: the cross-series pairs recorded through any joint are one set
    for the study (a frame of reference is one group, both joints included; decision 2026-11-10,
    item 1), and so are the series a DICOM slice proved (independent review of 2026-11-18, B-03:
    pairs recorded per joint stopped a bilateral series for one joint and read it for the
    other). Use it instead of ``assemble_joint`` per joint."""
    pairs = [c for j in inputs for c in j.series_pair_checks]
    proven = sorted({r for j in inputs for r in j.pixel_proven_series})
    return [assemble_joint(replace(j, study_pair_checks=pairs, pixel_proven_series=proven), rules) for j in inputs]


def without_series(j: JointInput, failed: set[str | None]) -> JointInput:
    """The joint without what may come from a series that is not processed (decision
    2026-11-08, 23:19, item 1): its closed- and open-mouth slices, the millimetres of that mouth
    state and what compares the two, the ML component of its coronal series, and — when a
    named series is not processed — the reads that do not say their series (effusion, marrow,
    bone, joint spaces: the most cautious reading). A read naming no series (None in
    ``failed``) is dropped alone: nothing says that any series is wrong."""
    closed = [s for s in j.closed_slices if s.series_ref not in failed]
    opened = [s for s in j.open_slices if s.series_ref not in failed]
    lost_closed, lost_open = len(closed) < len(j.closed_slices), len(opened) < len(j.open_slices)
    named = any(ref is not None for ref in failed)
    joint_level = {} if not named else dict(
        effusion_assessed=False, marrow_assessed=False, osseous_assessed=False, osseous_findings=[])
    return replace(
        j, closed_slices=closed, open_slices=opened,
        closed_pixel_spacing_mm=None if lost_closed else j.closed_pixel_spacing_mm,
        open_pixel_spacing_mm=None if lost_open else j.open_pixel_spacing_mm,
        translation_mm=None if (lost_open or lost_closed) else j.translation_mm,
        apex_offset_mm=None if lost_open else j.apex_offset_mm,
        disc_shift_mm=None if (lost_open or lost_closed) else j.disc_shift_mm,
        disc_moves="unknown" if (lost_open or lost_closed) else j.disc_moves,
        ml_component="not_assessable" if j.ml_series_ref in failed else j.ml_component,
        joint_spaces=[] if (lost_closed or named) else j.joint_spaces,
        **joint_level)


def _pixel_size(v: Any) -> float | None:
    """A pixel size is a positive finite number, else unknown - never 0, a negative, NaN,
    infinity or a boolean (decision 2026-11-06, item 1; independent review of 2026-11-18, A-15)."""
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not np.isfinite(v) or v <= 0:
        return None
    return float(v)


def _finite_measurements(j: JointInput) -> JointInput:
    """Every measurement of the joint is a finite number or not made (None): a NaN or an infinity
    of any float type, or a boolean, from a model or a hand-made input never reaches a criterion
    or the findings (audit of 2026-11-18, P3-05: a float32 NaN angle read as "normal", and a NaN
    stopped the assembly); a shift of the disc not made leaves its place to ``disc_moves``. The
    clinical numbers are checked by the criteria that read them; the findings do not record them."""
    f = criteria.finite_value
    closed = [replace(s, pb_angles={m: f(a) for m, a in s.pb_angles.items()},
                      pb_tangent_offset_deg=f(s.pb_tangent_offset_deg), condyle_radius_mm=f(s.condyle_radius_mm))
              for s in j.closed_slices]
    spaces = [replace(sp, anterior_mm=f(sp.anterior_mm), posterior_mm=f(sp.posterior_mm)) for sp in j.joint_spaces]
    found = [{**x, "size_mm": f(x["size_mm"])} if "size_mm" in x else x for x in j.osseous_findings]
    return replace(j, laterality_confidence=f(j.laterality_confidence), translation_mm=f(j.translation_mm),
                   apex_offset_mm=f(j.apex_offset_mm), disc_shift_mm=f(j.disc_shift_mm), closed_slices=closed,
                   joint_spaces=spaces, osseous_findings=found)


def assemble_joint(j: JointInput, rules: RuleSet) -> dict[str, Any]:
    j = replace(j, closed_pixel_spacing_mm=_pixel_size(j.closed_pixel_spacing_mm),
                open_pixel_spacing_mm=_pixel_size(j.open_pixel_spacing_mm))
    j = _finite_measurements(j)
    review: list[str] = []
    limitations: list[str] = ["red_flags_not_assessed"]
    if not j.laterality_confirmed:
        review.append("laterality_not_confirmed")
    failed, unpartnered = orientation_failures(j, rules)
    if failed:
        # a series whose landmarks contradict anatomy, or are not given, or whose cross-series
        # group does not match, is not processed (H3, S4)
        j = without_series(j, set(failed))
        reasons = [r for rs in failed.values() for r in rs]
        kinds = (["orientation_contradicts_anatomy"] if any(r not in (NOT_CHECKED, CROSS_SERIES_MISMATCH)
                                                            for r in reasons) else []) \
            + ([CROSS_SERIES_MISMATCH] if CROSS_SERIES_MISMATCH in reasons else []) \
            + ([NOT_CHECKED] if NOT_CHECKED in reasons else [])
        for kind in kinds:
            limitations.append(f"series_not_processed:{kind}")
            review.append(f"series_not_processed_{kind}")
    # a series without a cross-series partner is processed with the residual risk, and its joint
    # enters no test set of an acceptance criterion: swapped sides can create a miss or hide one
    # (decision 2026-11-10, item 1); nor does a 2D export (decision 2026-11-08, item 2)
    acceptance_exclusions = ([WITHOUT_PARTNER] if unpartnered else []) + \
        (["aspect_assumed_square"] if any(s.aspect_assumed_square for s in j.closed_slices) else [])
    if unpartnered:
        limitations.append(WITHOUT_PARTNER)

    # ---------------------------------------------------------------- disc, closed mouth
    slice_cats: list[tuple[str, str]] = []
    slice_sags: dict[str, str] = {}
    variant_rows: list[tuple[str, str, float | None, int | None]] = []
    per_slice_closed: list[dict] = []
    closed_trace: list[dict] = []
    closed_reasons: list[str] = []
    closed_review = False
    central_pb = None
    primary = rules.param("primary_reference_method")
    for i, s in enumerate(j.closed_slices):
        angles = dict(s.pb_angles) if s.angles_assessable else {}
        if s.visibility == "visible" and s.angles_assessable:
            pb = criteria.pb_assess(angles, rules, s.pb_tangent_offset_deg, s.aspect_assumed_square)
        elif s.visibility == "visible":
            pb = criteria.PbResult("not_identified", {}, {}, ("angles_not_assessable_aspect_unknown",), primary)
        else:
            pb = criteria.PbResult("not_identified", {}, angles, (), primary)
        d = rules.decide("disc_closed_slice", visibility=s.visibility, pb=pb.criterion, iz=s.iz)
        slice_cats.append((s.role, d["category"]))
        slice_sags[f"{s.role}#{i}"] = d["sagittal"]
        variant_rows.append((s.role, d["category"], angles.get(primary), s.lateral_order))
        closed_trace.append(_trace(d, s.role))
        closed_reasons += list(pb.reasons) + d.reasons
        closed_review |= d.needs_review or "borderline" in pb.reasons
        per_slice_closed.append({
            "slice_role": s.role, "series_ref": s.series_ref, "slice_index": s.slice_index,
            "visibility": s.visibility, "pb_angle_by_method": angles,
            "pb_tangent_offset_deg": s.pb_tangent_offset_deg if s.angles_assessable else None,
            "shaefer_reference_point_lps_mm": s.shaefer_point_lps_mm,
            "shaefer_reference_note": s.shaefer_point_note,
            "pb_criterion": pb.criterion, "pb_borderline": pb.borderline, "iz_criterion": s.iz,
            "condyle_radius_mm": s.condyle_radius_mm, "aspect_assumed_square": s.aspect_assumed_square,
            "angles_assessable": s.angles_assessable,
            "category": d["category"], "rule_id": d.rule_id,
        })
        if s.role == "central" and central_pb is None:
            central_pb = (pb, angles)

    if j.closed_slices:
        closed_cat, agg_reasons = aggregate.disc_closed_joint(slice_cats, rules)
        sagittal = aggregate.sagittal_component_joint(slice_sags)
        closed_reasons += agg_reasons
        closed_review |= "incomplete_coverage" in agg_reasons
        if closed_cat == "displaced" and aggregate.lateral_variant_possible(variant_rows, rules):
            closed_reasons.append("lateral_slice_normal_variant_possible")
            closed_review = True
        closed_status = "assessed" if closed_cat != "not_assessable" else "not_assessable"
    else:
        closed_cat, sagittal = "not_assessable", "not_assessable"
        closed_reasons.append("no_closed_sagittal_series")
        closed_status = "not_assessable"

    ml = j.ml_component if j.coronal_available else "not_assessable"
    pattern = aggregate.sagittal_pattern(aggregate.third_categories(slice_cats, rules))
    pdec = rules.decide("position_detail", pattern=pattern, ml=ml, sagittal=sagittal)

    # ---------------------------------------------------------------- opening (4.3, 4.6)
    # Millimetres only with the pixel size of their series known (decision 2026-11-06, item 1:
    # a missing PixelSpacing is unknown, never 1.0); a value without it is dropped, not used.
    mm_open = j.open_pixel_spacing_mm is not None
    mm_both = mm_open and j.closed_pixel_spacing_mm is not None
    translation_mm = j.translation_mm if mm_both else None
    apex_offset_mm = j.apex_offset_mm if mm_open else None
    disc_shift_mm = j.disc_shift_mm if mm_both else None
    mm_dropped = [name for name, v, ok in (("translation_mm", j.translation_mm, mm_both),
                                           ("apex_offset_mm", j.apex_offset_mm, mm_open),
                                           ("disc_shift_mm", j.disc_shift_mm, mm_both)) if v is not None and not ok]
    tcat, treasons = (criteria.translation_category(apex_offset_mm, rules, j.open_pixel_spacing_mm)
                      if j.open_slices else ("not_assessable", ["no_open_mouth_series"]))
    if mm_dropped:
        treasons = sorted(set(treasons + ["pixel_spacing_unknown"]))
    ttrace: list[dict] = []
    if j.open_slices:
        try:
            tol = (criteria.translation_tolerance(rules, j.open_pixel_spacing_mm)
                   if j.open_pixel_spacing_mm is not None else None)
        except ParamPending:
            tol = None
        ttrace.append(_criterion_trace("translation_category", "apex_tolerance_mm", "4.6", rules,
                                       {"apex_offset_mm": apex_offset_mm, "pixel_spacing_mm": j.open_pixel_spacing_mm,
                                        "tolerance_mm": tol},
                                       {"category": tcat}))
    is_open = criteria.opened(translation_mm, rules) if j.open_slices else "unknown"

    # ---------------------------------------------------------------- disc, open mouth
    open_trace: list[dict] = []
    open_reasons: list[str] = []
    per_slice_open: list[dict] = []
    opening = "not_assessable"
    if not j.open_slices:
        reduction = "not_applicable" if closed_cat == "normal" else "not_assessable"
        open_reasons.append("no_open_mouth_series")
        open_status = "not_assessable" if reduction == "not_assessable" else "assessed"
    else:
        oa = rules.decide("opening_adequacy", opened=is_open, category=tcat)
        opening = oa["opening"]
        open_trace.append(_trace(oa))
        open_reasons += oa.reasons + treasons
        if disc_shift_mm is not None:
            disc_moves, dm_reasons = criteria.disc_motion(disc_shift_mm, rules)
        else:
            disc_moves, dm_reasons = j.disc_moves, []
        if disc_moves == "unknown":
            dm_reasons.append("disc_motion_unknown")   # a stuck disc is not excluded
        open_reasons += dm_reasons
        votes: dict[str, str] = {}
        thirds = aggregate.third_categories(slice_cats, rules)
        for i, s in enumerate(j.open_slices):
            closed_here = thirds.get(s.role, closed_cat)
            d = rules.decide("reduction_slice", closed=closed_here, opening=opening,
                             iz_open=s.iz_open, disc_moves=disc_moves)
            votes[f"{s.role}#{i}"] = d["reduction"]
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

    # DDwoR subtype (clinical data only; imaging never sets it)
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
    pb_criterion_joint, ref_method, pb_borderline, beyond_drace = "not_identified", "none", None, None
    if central_pb:
        pb, central_angles = central_pb
        pb_angles = dict(central_angles)
        pb_crit_by_method = dict(pb.per_method)
        pb_criterion_joint, ref_method = pb.criterion, pb.method_used
        pb_borderline, beyond_drace = pb.borderline, pb.beyond_drace_10deg
    central_iz = next((s.iz for s in j.closed_slices if s.role == "central"), "not_identified")
    landmarks = {m.series_ref: m for m in j.series_landmarks}
    disc_closed = _meta(closed_status, closed_reasons, closed_review, closed_trace, _key_slices(j.closed_slices, landmarks))
    disc_closed.update({
        "category": closed_cat,
        "summary": sdec["summary"],
        "position_detail": pdec["detail"],
        "pb_angle_by_method": pb_angles,
        "pb_clock_by_method": {m: (angle_to_clock(a) if a is not None else None) for m, a in pb_angles.items()},
        "pb_criterion_by_method": pb_crit_by_method,
        "pb_criterion": pb_criterion_joint,
        "pb_borderline": pb_borderline,
        "iz_criterion": central_iz,
        "reference_method": ref_method if ref_method in REFERENCE_METHODS else "none",
        "secondary_reference_method": rules.param("secondary_reference_method"),
        "pb_line_landmark": rules.param("pb_line_landmark"),
        "beyond_drace_10deg": beyond_drace,
        "per_slice": per_slice_closed,
    })

    disc_open = _meta(open_status, open_reasons,
                      any(t.get("rule_id") in ("RS-04", "RS-06", "RS-99") for t in open_trace),
                      open_trace, _key_slices(j.open_slices, landmarks))
    disc_open.update({
        "reduction": reduction,
        "opening_adequacy": opening,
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
    # Decision 2026-10-31, item 5: no mm thresholds; mobility = the section 4.6 category and
    # translation_mm is reported as a number without classification.
    condyle_mobility = _meta("assessed" if tcat != "not_assessable" else "not_assessable", treasons, trace=ttrace)
    condyle_mobility.update({"translation_category": tcat, "mobility": tcat,
                             "condyle_translation_mm": translation_mm, "apex_offset_mm": apex_offset_mm})

    # ---------------------------------------------------------------- effusion (4.7)
    if not j.effusion_assessed:
        effusion = _not_implemented(rdc_tmd="not_assessable", larheim="not_assessable", binary="not_assessable",
                                    grading_basis="not_applicable")
    else:
        eg = rules.decide("effusion_grade", sequence=j.effusion_sequence, larheim=j.larheim_grade,
                          rdc_direct=j.rdc_grade)
        eb = rules.decide("effusion_binary", sequence=j.effusion_sequence, rdc=eg["rdc_tmd"],
                          beyond_contours=j.fluid_beyond_contours, more_than_line=j.fluid_more_than_line)
        status = ("not_assessable" if eg["rdc_tmd"] == "not_assessable" and eb["binary"] == "not_assessable"
                  else "assessed")
        effusion = _meta(status, eg.reasons + eb.reasons, eg.needs_review or eb.needs_review, [_trace(eg), _trace(eb)])
        effusion.update({"rdc_tmd": eg["rdc_tmd"], "larheim": eg["larheim"], "binary": eb["binary"],
                         "grading_basis": eg["basis"], "area_mm2": None, "volume_mm3": None})

    # ---------------------------------------------------------------- marrow (4.8)
    if not j.marrow_assessed:
        marrow = _not_implemented(category="not_assessable", osteonecrosis_suspected="unknown")
    else:
        # decision 2026-10-31, item 3: edema on T2 FS / STIR / PD FS (T2 without FS: reduced
        # confidence); sclerosis on PD or T1 without FS plus T2. A missing basis -> unknown.
        edema_ok = j.marrow_edema_sequence in ("fs_fluid", "non_fs_t2")
        scl_ok = j.marrow_sclerosis_sequences_ok
        md = rules.decide("marrow", sequence_ok="yes" if (edema_ok or scl_ok) else "no",
                          edema=j.edema if edema_ok else "unknown", sclerosis=j.sclerosis if scl_ok else "unknown")
        mreasons = list(md.reasons)
        if edema_ok and j.marrow_edema_sequence == "non_fs_t2":
            mreasons.append("edema_on_t2_without_fat_suppression_reduced_confidence")
        marrow = _meta("assessed" if md["category"] != "not_assessable" else "not_assessable",
                       mreasons, md.needs_review, [_trace(md)])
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
        otrace = [_trace(dd)]
        if dd["category"] == "djd":
            graded = criteria.graded_djd_features(j.osseous_findings)
            sizes = [f["size_mm"] for f in graded if f.get("size_mm") is not None]
            # every input that can withhold the grade is named (independent review of 2026-11-18,
            # C-12): a size missing, and the most severe finding seen in two orientations or not
            most_severe = max(graded, key=lambda f: f["size_mm"]) if graded and len(sizes) == len(graded) else None
            otrace.append(_criterion_trace(
                "djd_grade", "djd_grade2_size_mm", "4.9", rules,
                {"graded_features": len(graded), "largest_mm": max(sizes) if sizes else None,
                 "erosions_or_pseudocysts": sum(f["type"] in ("surface_erosion", "subcortical_pseudocyst") for f in graded),
                 "size_limit_mm": rules.param("djd_grade2_size_mm"), "sizes_missing": len(graded) - len(sizes),
                 "most_severe_in_two_orientations":
                     most_severe.get("visible_in_two_orientations") is True if most_severe else None},
                {"grade": grade}))
        osseous = _meta("assessed", dd.reasons + greasons, dd.needs_review, otrace)
        osseous.update({"findings": [dict(f) for f in j.osseous_findings], "djd_category": dd["category"],
                        "djd_grade": grade, "modality_basis": dd["basis"],
                        "cbct_recommended": dd["cbct_recommended"]})

    # ---------------------------------------------------------------- condyle position (4.11)
    cfp_slices, cfp_trace = [], []
    mm_closed = j.closed_pixel_spacing_mm is not None
    for sp in j.joint_spaces:
        ant, post = (sp.anterior_mm, sp.posterior_mm) if mm_closed else (None, None)
        idx, cat = criteria.pullinger(post, ant, rules)
        index = None if idx is None else round(idx, 2)
        cfp_slices.append({"slice_role": sp.role, "anterior_space_mm": ant, "posterior_space_mm": post,
                           "index_pct": index, "category": cat})
        cfp_trace.append(_criterion_trace("pullinger", "pullinger_concentric_limit_pct", "4.11", rules,
                                          {"anterior_mm": ant, "posterior_mm": post,
                                           "limit_pct": rules.param("pullinger_concentric_limit_pct")},
                                          {"index_pct": index, "category": cat}, sp.role))
    if cfp_slices and not mm_closed:
        condyle_fossa = _meta("not_assessable", ["research_parameter", "pixel_spacing_unknown"], trace=cfp_trace)
    elif cfp_slices:
        condyle_fossa = _meta("assessed", ["research_parameter"], trace=cfp_trace)
    else:
        condyle_fossa = _meta("not_implemented", ["no_model_yet"])
    condyle_fossa.update({"method": "pullinger_1985", "research_parameter": True, "per_slice": cfp_slices})

    # ---------------------------------------------------------------- radiologist routing
    # Decision 2026-10-31, item 7: routing of in-scope findings, not red-flag screening.
    loose = ("yes" if any(f.get("type") == "loose_body" for f in osseous.get("findings", []))
             else ("no" if osseous["status"] == "assessed" else "unknown"))
    marrow_changed = marrow["category"] in ("edema", "sclerosis", "edema_and_sclerosis")
    # marked/extensive on T2; on STIR / PD FS (no Larheim grade) the RDC level frank, which
    # only marked and extensive map to (assumption 7)
    large = (effusion["larheim"] in ("marked", "extensive")
             or (effusion["larheim"] == "not_assessable" and effusion["rdc_tmd"] == "frank"))
    if large and marrow_changed:
        big = "yes"
    elif (effusion["status"] == "assessed" and not large) or marrow["category"] == "normal":
        big = "no"
    else:
        big = "unknown"
    combo = ("yes" if marrow["category"] == "edema_and_sclerosis"
             else ("no" if marrow["osteonecrosis_suspected"] == "no" else "unknown"))
    routing_inputs = {"loose_body": loose, "large_effusion_with_marrow_change": big,
                      "edema_and_sclerosis": combo}
    rr = rules.decide("radiologist_routing", **routing_inputs)
    routing_reasons = list(rr.reasons)
    if rr["recommended"] == "unknown":
        # say which routing items could not be assessed (no finding is implied)
        routing_reasons += [f"not_assessed:{name}" for name, v in routing_inputs.items() if v == "unknown"]

    # ---------------------------------------------------------------- instrument data (rule 1)
    jma_result, jma_reasons = criteria.jma_comparison(
        translation_mm, clin.jma_max_opening_chord_mm if clin else None,
        clin.jma_interval_days if clin else None, rules)
    instrument_check = {"comparison": "jma_chord_vs_mri_chord", "result": jma_result,
                        "reasons": sorted(set(jma_reasons))}
    if jma_result == "submaximal" and reduction == "no":
        open_reasons_extra = ["non_reduction_may_reflect_submaximal_opening"]
        disc_open["reasons"] = sorted(set(disc_open["reasons"] + open_reasons_extra))
        disc_open["needs_review"] = True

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
        "retrodiscal": _meta("not_implemented", ["not_before_stage_b"], False) | {"signal": "not_assessable"},
        "condyle_fossa_position": condyle_fossa,
        "lateral_pterygoid": _meta("not_implemented", ["not_planned"], False) | {"category": "not_assessable"},
        "red_flags": [],
        "dc_tmd_candidates": candidates,
        "wilkes_imaging_estimate": {"status": "not_in_v1", "stage": None, "confidence": None,
                                    "label": "imaging-based estimate"},
        "radiologist_reading_recommended": rr["recommended"],
        "routing_reasons": sorted(set(routing_reasons)),
        "routing_trace": [_trace(rr)],
        "instrument_check": instrument_check,
        "limitations": sorted(set(limitations)),
        "needs_review": needs_review,
        "review_reasons": sorted(set(review)),
        "acceptance_eligible": not acceptance_exclusions,
        "acceptance_exclusions": acceptance_exclusions,
    }


class ReportBlocked(RuntimeError):
    """The study must not get a report (prompt section 5: a side error is a critical defect)."""


# needs_confirmation codes of the inventory that the reader must see as study limitations
_INVENTORY_LIMITATIONS = {"mouth_state_inferred_from_order", "mouth_state_unknown", "side_from_absolute_position",
                          "side_unknown", "dynamic_series", "repeated_acquisition", "sequence_class_conflict"}


def study_from_inventory(inv_study: dict[str, Any], pseudo_id: str) -> dict[str, Any]:
    """Findings `study` block from one study of `tmjmri inventory` (series_inventory schema).
    No study date is written (``acquired_at`` is null, findings 0.12.0): a date leaves the
    clinic only as days from the patient's anchor date (docs/architecture.md), which the module
    does not compute yet.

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
        "acquired_at": None,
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
                   record_git_sha: bool = True, synthetic: bool = False) -> dict[str, Any]:
    """Assemble the report. With `inventory_study`, a side conflict blocks the report and every
    joint must be one the inventory found. `synthetic` labels invented example documents
    (prompt section 14); every report rendered from them says so."""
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
        "synthetic": bool(synthetic),
        "study": study,
        "joints": joints,
        "red_flags_assessed": False,
        "out_of_scope_notice": {"uk": OUT_OF_SCOPE_UK, "en": OUT_OF_SCOPE_EN},
        "laterality_notice": {"uk": LATERALITY_NOTICE_UK, "en": LATERALITY_NOTICE_EN},
        "models": dict(models or {}),
        "rules_version": rules.version,
        "rules_sha256": rules.sha256,
        "rules_provisional_params": rules.provisional_params(),
        "report_text": {"uk": None, "en": None},
        "review": {"status": "pending", "reviewer": None, "edits": [], "items": []},
    }


# The items each planner flag comes from: a flag whose item the clinician rejected is null (not
# cleared) whatever the system said, so a rejected false never clears (ADR-0022).
FLAG_ITEMS = {
    "ddwor": ("disc_closed", "disc_open", "dc_tmd_candidates"),
    "djd": ("osseous", "dc_tmd_candidates"),
    "resorption_suspected": ("osseous",),
    "effusion_frank": ("effusion",),
    "effusion_present": ("effusion",),
}


def flags_from_findings(findings: dict[str, Any], now: _dt.datetime | None = None) -> dict[str, Any]:
    """tmj_flags.json for the planner. MRI-only absence never becomes 'false' for bone flags.

    The clinician's review: a flag whose item he rejected, and every flag of an analysis he
    rejected, is null with basis rejected_by_clinician (null = not cleared)."""
    now = now or _dt.datetime.now(_dt.timezone.utc)
    review = findings["review"]
    rejected = {(d["joint"], d["item"]) for d in review.get("items", []) if d["decision"] == "rejected"}

    def flag(value, basis, block) -> dict:
        ev = (block.get("evidence") or [None])[0]
        ref = f"{ev['series_ref']}#{ev['slice_index']}" if ev and ev.get("series_ref") else None
        return {"value": value, "confidence": block.get("confidence"), "evidence_ref": ref, "basis": basis,
                "validation_status": block.get("validation_status", RESEARCH)}

    def reviewed(side: str, name: str, f: dict) -> dict:
        if review["status"] == "rejected" or any((side, item) in rejected for item in FLAG_ITEMS[name]):
            return {**f, "value": None, "basis": "rejected_by_clinician"}
        return f

    joints = []
    for j in findings["joints"]:
        summary = j["disc_closed"]["summary"]
        ddwor = ddwor_value(summary)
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
        if j["disc_closed"]["status"] != "assessed":
            ddwor = None                    # a block not assessed clears nothing (review 2026-11-18, C-06)
        eff = j["effusion"]
        efr = {"frank": True, "absent": False, "slight": False}.get(eff["rdc_tmd"])
        # the operational criterion of effusion_present is table 2 of Ahmad & Schiffman 2016
        # (decision 2026-11-03, item 0); effusion_frank stays the RDC/TMD grade
        epr = {"present": True, "absent": False}.get(eff["binary"])
        if eff["status"] != "assessed":
            efr = epr = None
        side = j["side"]
        joints.append({
            "side": side,
            "laterality_confirmed": j["laterality_confirmed"],
            "ddwor": reviewed(side, "ddwor", flag(ddwor, "MRI" if ddwor is not None else "not_assessed",
                                                  {**j["disc_closed"], "evidence": ddwor_block.get("evidence", [])})),
            "djd": reviewed(side, "djd", flag(djd, obasis, os_)),
            "resorption_suspected": reviewed(side, "resorption_suspected", flag(resorption, obasis, os_)),
            "effusion_frank": reviewed(side, "effusion_frank", flag(efr, "MRI" if efr is not None else "not_assessed", eff)),
            "effusion_present": reviewed(side, "effusion_present", flag(epr, "MRI" if epr is not None else "not_assessed", eff)),
        })
    return {
        "schema_version": FLAGS_SCHEMA_VERSION,
        "pseudo_id": findings["study"]["pseudo_id"],
        "generated_at": now.isoformat(timespec="seconds"),
        "source": {"module": "dental-tmj-mri", "version": findings["software"]["version"],
                   "rules_version": findings["rules_version"], "rules_sha256": findings["rules_sha256"],
                   "findings_ref": None},
        "intended_use": INTENDED_USE,
        "review_status": review["status"],
        # interface contract (decision 2026-11-06, item 3): only false clears; null never does,
        # for every flag (assumption 34)
        "null_means": "not_cleared",
        "joints": joints,
    }
