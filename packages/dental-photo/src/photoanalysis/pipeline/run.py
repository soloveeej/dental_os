"""Case pipeline (spec 3.2), stage 1 of the MVP.

ingest -> view -> landmarks and masks -> QC -> duplicates -> parity (+ flip back) -> protocol ->
calibration L1/L1b -> frontal parameters -> norms -> planner inputs -> cross-checks -> overlays and summary
-> result document, validated against the schema and the reference rules before it is returned.

Stage 1 runs on the doctor's view confirmation and annotations (CVAT/JSON) where the trained models are not
yet available (spec 10.1: the models need consented, annotated data first); every analyzer reports which
source produced its inputs (`source: doctor | mediapipe | model`).
"""
from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

from .. import __version__
from ..analyzers.crosscheck.checks import (ScanFacts, date_gap, midline_photo_scan, occlusion_warning, scale_plausibility,
                                          scan_possibly_mirrored, scan_side_warning)
from ..analyzers.face_landmarks.providers import FRONTAL_VIEWS, LandmarkProvider
from ..analyzers.parity.fusion import ParityEvidence, decide_parity, resolve_side
from ..analyzers.protocol.completeness import assess_protocol
from ..analyzers.qc.rules import assess_quality
from ..analyzers.smile.frontal import FrontalContext, compute_frontal_parameters
from ..analyzers.view.models import DoctorView, ViewModel
from ..calibration.l1 import StlIncisorWidths, calibrate_case
from ..contracts import validate_result
from ..core.config import Config, load_config
from ..core.mirror import flip_matrix, mirror_landmarks, mirror_masks
from ..core.types import (ImageState, IssueResult, Landmark, NormalizedImage, ParameterResult, PatientContext,
                          TreatmentEvent, ViewPrediction)
from ..ingest.annotations import ImageAnnotation
from ..ingest.duplicates import find_duplicates, hash_record
from ..ingest.normalize import UnsupportedMedia, apply_rotation, normalize_image
from ..norms.lookup import apply_norms
from ..planner_bridge.inputs import build_planner_inputs
from ..report.overlays import build_overlays
from ..report.summary import build_summary, display_text
from . import assemble

SCHEMA_VERSION = "1.2.0"
PIPELINE_VERSION = f"{__version__}-mvp"
VIEW_REVIEW_BELOW = 0.9   # model view confidence below which the doctor is asked to confirm (starting value)


@dataclass
class ImageInput:
    data: bytes
    filename: str
    image_id: str | None = None
    view_hint: DoctorView | None = None   # the doctor's confirmation at upload (spec 3.3 step 3)
    parity_hint: str | None = None        # "direct" | "mirrored", confirmed by the doctor
    capture_day: int | None = None        # days_from_anchor of the photo (photoanalysis import's manifest, the API)
    excluded: bool = False
    normalized: NormalizedImage | None = None  # already normalised at upload (API): skip decoding
    # doctor corrections from review: name -> (x, y, made_on_flipped_frame); see _apply_landmark_overrides
    landmark_overrides: dict[str, tuple] = field(default_factory=dict)


@dataclass
class ScanInput:
    """What the photo pipeline takes from the scan (filled by photoanalysis.stl from block 2's segmentation)."""
    widths: StlIncisorWidths | None = None
    crowns: dict[int, tuple[float, float]] = field(default_factory=dict)   # fdi -> (clinical crown mm, 1 sigma)
    facts: ScanFacts = field(default_factory=ScanFacts)


@dataclass
class CaseInput:
    case_id: str
    images: list[ImageInput]
    timepoint: dict[str, Any] = field(default_factory=lambda: {"kind": "initial", "index": 0, "scan_visit": 1,
                                                                "days_from_anchor": None})
    patient: PatientContext = field(default_factory=PatientContext)
    annotations: dict[str, ImageAnnotation] = field(default_factory=dict)  # by file name or image id
    head_poses: dict[str, dict[str, float]] = field(default_factory=dict)   # optional, by file name or image id
    scan: ScanInput | None = None
    treatment_events: list[TreatmentEvent] = field(default_factory=list)
    doctor_same_timepoint: bool = False
    protocol_id: str = "aao_abo_standard_v1"
    language: str = "uk"


@dataclass
class Providers:
    face: LandmarkProvider | None = None     # MediaPipe Face Landmarker (+ head pose)
    view_model: ViewModel | None = None      # DINOv2 view heads (stage 2)


@dataclass
class PipelineResult:
    result: dict[str, Any]
    states: list[ImageState]
    problems: list[str]
    # (position of the image in the case, from 1; reason) - never the file name, which often carries the
    # patient's name (audit P3-07)
    skipped: list[tuple[str, str]] = field(default_factory=list)


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def _iso(t: datetime) -> str:
    return t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _view_from(inp: ImageInput, ann: ImageAnnotation | None, image_providers: Providers, img) -> ViewPrediction:
    v = inp.view_hint or (ann.view if ann else None)
    if v is not None:
        # a person named the view: the doctor, or the assistant at upload - recorded as such (audit P1-13), and an
        # assistant's view waits in needs_review for the doctor's confirmation
        who = "assistant" if getattr(v, "source", "doctor") == "assistant" else "doctor"
        return ViewPrediction(v.view_type, 1.0, source=who, rotation_deg=v.rotation_deg,
                              rotation_source="doctor" if v.rotation_deg else "none",
                              visible_side=v.side, side_confidence=1.0, arch=v.arch)
    if image_providers.view_model is not None:
        return image_providers.view_model.predict(img)
    return ViewPrediction("unknown", 0.0, source="model", visible_side="undetermined")


def run_case(case: CaseInput, cfg: Config | None = None, providers: Providers | None = None,
             out_dir: str | Path | None = None, now: datetime | None = None) -> PipelineResult:
    cfg = cfg or load_config()
    providers = providers or Providers()
    lang = case.language
    started = now or _now()
    t0 = time.perf_counter()
    scan = case.scan or ScanInput()
    skipped: list[tuple[str, str]] = []
    states: list[ImageState] = []
    inputs: dict[str, ImageInput] = {}
    model_versions: dict[str, dict[str, Any]] = {}

    # 1-4: ingest, view, landmarks, masks -------------------------------------------------------------------
    for k, inp in enumerate(case.images):
        image_id = inp.image_id or f"img_{k + 1:02d}"
        if inp.normalized is not None:
            img = inp.normalized
        else:
            try:
                img = normalize_image(inp.data, image_id, inp.filename)
            except UnsupportedMedia as exc:
                skipped.append((f"#{k + 1}", str(exc)))
                continue
        ann = case.annotations.get(inp.filename) or case.annotations.get(image_id)
        view = _view_from(inp, ann, providers, img)
        if view.rotation_deg:
            img = apply_rotation(img, view.rotation_deg)
        # the day counts from the patient's anchor and comes with the photo (photoanalysis import's manifest, the
        # API's days_from_anchor); the EXIF date is never turned into days here (audit P2-01)
        s = ImageState(image=img, view=view, days_from_anchor=inp.capture_day, arch=view.arch, side=view.visible_side)
        if inp.excluded:
            s.status = "excluded_by_doctor"
        if (inp.parity_hint or (ann.parity if ann else None)) == "mirrored":
            # Confirmed by the doctor: flip now. Annotations are made on the normalised image AFTER the flip and
            # rotation, with anatomical names (spec 12.2), so they apply to this frame unchanged.
            w = img.width
            img.pixels = np.ascontiguousarray(img.pixels[:, ::-1])
            img.transform = flip_matrix(w) @ img.transform
            s.flip_applied = True
        if ann is not None:
            s.landmarks = ann.to_landmarks()
            s.masks = ann.to_masks(img.height, img.width)
            model_versions["doctor_annotations"] = {"component": "annotations", "name": "doctor_annotations",
                                                    "version": "1.0.0", "runtime": "rules"}
        if providers.face is not None and view.view_type in FRONTAL_VIEWS:
            lms, pose = providers.face.detect(img, view.view_type)
            for name, lm in lms.items():
                s.landmarks.setdefault(name, lm)   # the doctor's points win
            s.head_pose = pose
            model_versions["face_landmarks_init"] = {"component": "face_landmarks_init", "name": providers.face.name,
                                                     "version": providers.face.version, "license": "Apache-2.0",
                                                     "runtime": "mediapipe"}
        inputs[image_id] = inp
        hp = case.head_poses.get(inp.filename) or case.head_poses.get(image_id)
        if hp is not None and s.head_pose is None:
            from ..core.types import HeadPose
            s.head_pose = HeadPose(hp["yaw_deg"], hp["pitch_deg"], hp.get("roll_deg", 0.0), hp.get("sigma_deg", 2.0),
                                   hp.get("source", "model"))
        states.append(s)

    # 6: parity, flip back, side ------------------------------------------------------------------------
    evidence = ParityEvidence()
    for s in states:
        inp = inputs[s.image_id]
        ann = case.annotations.get(inp.filename) or case.annotations.get(s.image_id)
        hint = inp.parity_hint or (ann.parity if ann else None)
        if hint in ("direct", "mirrored"):
            evidence.doctor[s.image_id] = hint
        elif s.view and s.view.mirror_artifacts_llr and s.view_type in cfg.views["mirror_capable_views"]:
            evidence.add(s.image_id, "mirror_artifacts", s.view.mirror_artifacts_llr)
    decisions = decide_parity(states, evidence, set(cfg.views["side_dependent_views"]))
    for s in states:
        s.parity = decisions[s.image_id]
        if s.parity.value == "mirrored" and not s.flip_applied:   # decided from evidence: flip back now and swap
            w = s.image.width                                      # the positional names of the detectors
            s.image.pixels = np.ascontiguousarray(s.image.pixels[:, ::-1])
            s.image.transform = flip_matrix(w) @ s.image.transform
            s.landmarks = mirror_landmarks(s.landmarks, w)
            s.masks = mirror_masks(s.masks)
            s.flip_applied = True
        _apply_landmark_overrides(s, inputs[s.image_id].landmark_overrides)
        if s.view is not None and s.view.source in ("doctor", "assistant"):
            s.side = s.view.visible_side   # a person names the anatomical side (spec 12.2)
        else:
            s.side = resolve_side(s) if s.view else "undetermined"
        if s.side not in ("right", "left", "none", "undetermined"):
            s.side = "undetermined"
    model_versions["parity_case_level"] = {"component": "parity_case_level", "name": "parity_evidence_fusion",
                                           "version": "1.0.0", "runtime": "rules"}

    # 6b: QC and duplicates, after the side is known (usable_for of buccal views and FRAMING_POSTERIOR depend on it)
    for s in states:
        s.qc = assess_quality(s, cfg, lang)
        if s.status == "analyzed" and s.qc.grade == "unusable":
            s.status = "qc_rejected"
    records = [hash_record(s.image_id, s.view_type, s.image.sha256_original, s.image.pixels,
                           quality_score=s.qc.score if s.qc else 0.0) for s in states if s.status == "analyzed"]
    by_id = {s.image_id: s for s in states}
    dup = cfg.qc_rules["rules"]["DUPLICATE"]          # the configured distance (it used to be the function's default)
    for f in find_duplicates(records, max_hamming=int(dup["max_phash_hamming"])):
        s = by_id[f.image_id]
        s.status, s.duplicate_of, s.duplicate_relation = "duplicate", f.duplicate_of, f.relation
        s.qc = assess_quality(s, cfg, lang, duplicate_of=f.duplicate_of)

    # 7: protocol -----------------------------------------------------------------------------------------
    protocol = assess_protocol(states, cfg, case.protocol_id)

    # 8: calibration -------------------------------------------------------------------------------------
    cals, cal_warnings = calibrate_case(states, cfg, scan.widths, events=case.treatment_events,
                                        doctor_same_timepoint=case.doctor_same_timepoint, lang=lang)

    # 9-10: parameters and norms -------------------------------------------------------------------------
    fctx = FrontalContext(cfg, case.case_id, cals, scan.crowns, [s for s in states if s.status == "analyzed"])
    params, frontal_warnings = compute_frontal_parameters(fctx)
    profile_id = apply_norms(params, cfg, case.patient)
    for p in params:
        p.display_text = display_text(cfg, p, lang)
    model_versions["frontal_parameters"] = {"component": "frontal_parameters", "name": "frontal_rules_mc",
                                            "version": "1.0.0", "runtime": "rules"}
    model_versions["qc"] = {"component": "quality_control", "name": "qc_rules", "version": str(cfg.qc_rules.get("version", 1)),
                            "runtime": "rules"}

    # 11: planner inputs ---------------------------------------------------------------------------------
    planner = build_planner_inputs(params, states, cfg)

    # 12: warnings, contradictions, review -----------------------------------------------------------------
    warnings: list[IssueResult] = []
    if protocol["missing"]:
        names = ", ".join(_slot_text(cfg, sl, lang) for sl in protocol["missing"])
        warnings.append(IssueResult("PROTOCOL_INCOMPLETE", "warning", {"n": len(protocol["missing"]), "views": names}))
    warnings += cal_warnings + frontal_warnings + occlusion_warning(scan.facts) + scan_side_warning(scan.facts)
    facts = scan.facts
    if facts.scan_day is None and case.timepoint.get("days_from_anchor") is not None:   # the visit's day
        facts.scan_day = int(case.timepoint["days_from_anchor"])
    contradictions = (date_gap(states, facts, cfg, lang) + midline_photo_scan(params, facts, cfg, lang)
                      + scan_possibly_mirrored(params, cals, facts, cfg, lang) + scale_plausibility(states, cals, cfg))
    if facts.possibly_mirrored:
        _block_on_a_possibly_mirrored_scan(planner, params, states)
    review = _needs_review(states, params, planner, cfg, lang)
    if scan.facts.side_check is False:   # the scan goes back for checking (audit decision 10 a)
        review["reasons"].append({"code": "SCAN_SIDE_CHECK_FAILED", "image_id": None, "parameter_id": None,
                                  "text": cfg.text("review.scan_side_check_failed", lang)})
        review["required"] = True
    if facts.possibly_mirrored:          # audit P2-03: the doctor checks the scan export and the photos' parity
        review["reasons"].append({"code": "SCAN_POSSIBLY_MIRRORED", "image_id": None, "parameter_id": None,
                                  "text": cfg.text("review.scan_possibly_mirrored", lang)})
        review["required"] = True

    # 13: overlays, summary ------------------------------------------------------------------------------
    overlays, overlay_index = build_overlays(states, params, Path(out_dir) if out_dir else None, lang)
    summary = build_summary(cfg, params, states, protocol, overlay_index, lang)

    analyzed = [s for s in states if s.status == "analyzed"]
    status = "failed" if not analyzed else ("partial" if (protocol["missing"] or len(analyzed) < len(states)) else "completed")
    finished = _now() if now is None else now
    doc: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "analysis_id": str(uuid.uuid5(uuid.NAMESPACE_URL, f"photoanalysis:{case.case_id}:{_iso(started)}")),
        "revision": 1, "case_id": case.case_id, "timepoint": case.timepoint, "created_at": _iso(started),
        "status": status, "pipeline_version": PIPELINE_VERSION,
        "model_versions": list(model_versions.values()),
        "patient_context": assemble.patient_json(case.patient),
        "conventions": dict(cfg.conventions["result_conventions"]),
        "images": [assemble.image_json(s) for s in states],
        "protocol": protocol,
        "calibrations": [assemble.calibration_json(c) for c in cals],
        "registrations": [],
        "parameters": [assemble.parameter_json(p) for p in params],
        "planner_inputs": [p.to_json() for p in planner],
        "warnings": [assemble.issue_json(w, cfg, lang) for w in _dedupe(warnings)],
        "contradictions": [assemble.contradiction_json(c, n + 1, cfg, lang) for n, c in enumerate(contradictions)],
        "needs_review": review,
        "doctor_review": {"status": "pending", "overrides": [], "who": None, "when": None, "comment": None},
        "overlays": overlays,
        "summary": summary,
        "audit": {"run_id": str(uuid.uuid4()), "started_at": _iso(started), "finished_at": _iso(finished),
                  "duration_ms": int((time.perf_counter() - t0) * 1000),
                  "input_image_sha256": [s.image.sha256_original for s in states], "config_sha256": cfg.sha256,
                  "code_version": __version__},
    }
    if profile_id and not case.patient.norm_profile_id:
        doc["patient_context"]["norm_profile_id"] = profile_id
    problems = validate_result(doc, cfg)   # schema, references, and the texts against the numbers
    return PipelineResult(doc, states, problems, skipped)


def _apply_landmark_overrides(s: ImageState, overrides: dict) -> None:
    """Review corrections: (x, y) in the frame of the result the doctor corrected, or (x, y, made_on_flipped).
    A correction made before the parity of the photo changed is mirrored into the current frame (coordinates
    and names), so a later parity correction cannot turn it into a wrong sign."""
    if not overrides:
        return
    same: dict[str, Landmark] = {}
    other: dict[str, Landmark] = {}
    for name, v in overrides.items():
        x, y = float(v[0]), float(v[1])
        flipped = bool(v[2]) if len(v) > 2 else s.flip_applied
        (same if flipped == s.flip_applied else other)[name] = Landmark(name, x, y, 1.0, 1.5, "visible", "doctor")
    s.landmarks.update(mirror_landmarks(other, s.image.width) if other else {})
    s.landmarks.update(same)


def _slot_text(cfg: Config, slot: str, lang: str) -> str:
    view, _, qual = slot.partition(":")
    text = cfg.text(f"view.{view}", lang)
    if qual in ("right", "left"):
        text += " " + cfg.text(f"view.side_{qual}", lang)
    elif qual in ("upper", "lower"):
        text += " " + cfg.text(f"view.arch_{qual}", lang)
    return text


def _dedupe(items: list[IssueResult]) -> list[IssueResult]:
    seen: dict[tuple, IssueResult] = {}
    for w in items:
        key = (w.code, tuple(sorted((k, str(v)) for k, v in w.params.items())))
        if key in seen:
            seen[key].image_ids = sorted(set(seen[key].image_ids) | set(w.image_ids))
        else:
            seen[key] = w
    return list(seen.values())


def _block_on_a_possibly_mirrored_scan(planner, params: list[ParameterResult], states: list[ImageState]) -> None:
    """Audit P2-03: when the scan may be mirrored, it is not known whether the scan or a photo is. A side-dependent
    input of block 3 keeps `usable` only when a person confirmed the parity of every image it comes from (the
    doctor's or assistant's parity at upload, evidence "doctor"); otherwise it is withheld with this reason."""
    by_param = {p.parameter_id: p for p in params}
    by_image = {s.image_id: s for s in states}
    for pi in planner:
        p = by_param.get(pi.parameter_id)
        if not pi.side_dependent or p is None:
            continue
        sources = [by_image[i] for i in p.source_image_ids if i in by_image]
        if not sources or any(s.parity is None or "doctor" not in s.parity.evidence for s in sources):
            if "SCAN_POSSIBLY_MIRRORED" not in pi.blocking_reasons:
                pi.blocking_reasons.append("SCAN_POSSIBLY_MIRRORED")
            pi.usable = False


def _needs_review(states: list[ImageState], params: list[ParameterResult], planner, cfg: Config, lang: str) -> dict[str, Any]:
    reasons = []
    for s in states:
        if s.status != "analyzed":
            continue
        if cfg.side_dependent(s.view_type) and (s.parity is None or s.parity.value == "undetermined"):
            reasons.append({"code": "PARITY_UNDETERMINED", "image_id": s.image_id, "parameter_id": None,
                            "text": cfg.text("review.parity_undetermined", lang, image_id=s.image_id)})
        if s.view and s.view.source == "model" and s.view.confidence < VIEW_REVIEW_BELOW:
            reasons.append({"code": "VIEW_LOW_CONFIDENCE", "image_id": s.image_id, "parameter_id": None,
                            "text": cfg.text("review.view_low_confidence", lang, image_id=s.image_id)})
        if s.view and s.view.source == "assistant":
            reasons.append({"code": "VIEW_BY_ASSISTANT", "image_id": s.image_id, "parameter_id": None,
                            "text": cfg.text("review.view_by_assistant", lang, image_id=s.image_id)})
    by_id = {p.parameter_id: p for p in params}
    for pi in planner:
        if "NORM_NOT_VERIFIED" in pi.blocking_reasons:
            p = by_id[pi.parameter_id]
            reasons.append({"code": "NORM_NOT_VERIFIED", "image_id": None, "parameter_id": p.parameter_id,
                            "text": cfg.text("review.norm_not_verified", lang, name=cfg.text(f"param.{p.key}", lang))})
    unique = list({(r["code"], r["image_id"], r["parameter_id"]): r for r in reasons}.values())
    return {"required": bool(unique), "reasons": unique}
