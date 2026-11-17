"""Serialisation of the internal state into the result document (schemas/photo-analysis-result.schema.json)."""
from __future__ import annotations

from typing import Any

import numpy as np

from ..core.config import Config
from ..core.geometry import mask_bbox, mask_polygon
from ..core.types import (Calibration, ContradictionResult, ImageState, IssueResult, Landmark, ParameterResult,
                          PatientContext, QualityIssue)

PARITY_EVIDENCE = {"mirror_artifacts", "case_consistency", "frontal_match", "stl_match", "stl_incisal_pattern",
                   "session_face_consistency", "in_frame_text", "uploader_prior", "doctor"}


def _f(x: Any, nd: int = 3) -> Any:
    if x is None:
        return None
    if isinstance(x, (float, np.floating)):
        return round(float(x), nd)
    return x


def landmark_json(lm: Landmark) -> dict[str, Any]:
    return {"name": lm.name, "x": round(lm.x, 2), "y": round(lm.y, 2), "confidence": round(float(np.clip(lm.confidence, 0, 1)), 4),
            "visibility": lm.visibility, "sigma_px": round(max(lm.sigma_px, 0.0), 3), "source": lm.source}


def segments_json(state: ImageState) -> list[dict[str, Any]]:
    out = []
    for m in state.masks:
        if m.area == 0:
            continue
        x, y, w, h = mask_bbox(m.mask)
        poly = mask_polygon(m.mask)
        if len(poly) < 3 or w <= 0 or h <= 0:
            continue
        seg = {"segment_id": m.segment_id, "class": m.cls, "confidence": round(float(np.clip(m.confidence, 0, 1)), 4),
               "bbox": {"x": x, "y": y, "w": w, "h": h}, "area_px": float(m.area),
               "geometry": {"type": "polygon", "points": poly}, "source": m.source}
        if m.cls == "tooth":
            seg["fdi"], seg["fdi_confidence"] = m.fdi, m.fdi_confidence
        else:
            seg["fdi"], seg["fdi_confidence"] = None, None
        out.append(seg)
    return out


def _issue_json(i: QualityIssue) -> dict[str, Any]:
    region = None
    if i.region is not None and i.region[2] > 0 and i.region[3] > 0:
        region = {"x": max(0.0, float(i.region[0])), "y": max(0.0, float(i.region[1])),
                  "w": float(i.region[2]), "h": float(i.region[3])}
    return {"code": i.code, "severity": i.severity, "confidence": round(float(np.clip(i.confidence, 0, 1)), 4),
            "measured_value": _f(i.measured_value), "threshold": _f(i.threshold), "region": region,
            "affects": list(dict.fromkeys(i.affects))}


def image_json(s: ImageState) -> dict[str, Any]:
    img = s.image
    view = s.view
    qc = s.qc
    parity = s.parity
    evidence = [e for e in (parity.evidence if parity else []) if e in PARITY_EVIDENCE]
    rotation = view.rotation_deg if view else 0
    rotation_source = view.rotation_source if view and view.rotation_source != "none" else ("exif" if img.exif_orientation not in (None, 1) else "none")
    cam = img.camera
    out: dict[str, Any] = {
        # original file names are left out on purpose: they often carry the patient's name (spec 13.2)
        "image_id": s.image_id, "status": s.status, "sha256_original": img.sha256_original,
        "days_from_first_scan": s.days_from_first_scan,
        "view_type": s.view_type, "view_confidence": round(float(view.confidence if view else 0.0), 4),
        "view_source": view.source if view else "model",
        "side": s.side if s.side in ("right", "left", "none", "undetermined") else "undetermined",
        "arch": s.arch if s.arch in ("upper", "lower", "both", "none", "undetermined") else "undetermined",
        "parity": {"value": parity.value if parity else "undetermined",
                   "confidence": round(float(parity.confidence if parity else 0.5), 4),
                   "evidence": list(dict.fromkeys(evidence)), "threshold": parity.threshold if parity else 0.98},
        "flip_applied": bool(s.flip_applied),
        "orientation_applied": {"exif_orientation": img.exif_orientation or None, "rotation_deg": int(rotation) % 360,
                                "source": rotation_source},
        "normalization": {"width": img.width, "height": img.height, "color_space": "sRGB", "icc_source": img.icc_source,
                          "transform_original_to_normalized": [[round(float(v), 6) for v in row] for row in img.transform],
                          "gps_removed": True},
        "camera": {"device_class": cam.device_class, "make": cam.make, "model": cam.model,
                   "focal_length_mm": _f(cam.focal_length_mm), "focal_length_35mm": _f(cam.focal_length_35mm),
                   "f_px": _f(cam.f_px, 1), "intrinsics_source": cam.intrinsics_source},
        "quality": {"score": round(qc.score, 4) if qc else 0.0, "grade": qc.grade if qc else "unusable",
                    "issues": [_issue_json(i) for i in qc.issues] if qc else [],
                    "retake_advice": qc.retake_advice if qc else [],
                    "usable_for": list(dict.fromkeys(qc.usable_for)) if qc else []},
        "duplicate_of": s.duplicate_of, "duplicate_relation": s.duplicate_relation,
        "landmarks": [landmark_json(lm) for lm in s.landmarks.values()],
        "segments": segments_json(s),
        "head_pose": None if s.head_pose is None else {
            "yaw_deg": round(s.head_pose.yaw_deg, 2), "pitch_deg": round(s.head_pose.pitch_deg, 2),
            "roll_deg": round(s.head_pose.roll_deg, 2), "sigma_deg": round(s.head_pose.sigma_deg, 2),
            "source": s.head_pose.source},
    }
    return out


def calibration_json(c: Calibration) -> dict[str, Any]:
    return {"calibration_id": c.calibration_id, "image_id": c.image_id, "kind": c.kind,
            "scale_mm_per_px": None if c.scale_mm_per_px is None else round(c.scale_mm_per_px, 7),
            "rel_uncertainty": round(float(c.rel_uncertainty), 5), "valid_region": c.valid_region,
            "reference": c.reference, "registration_id": c.registration_id, "status": c.status,
            "failure_reasons": list(c.failure_reasons)}


def parameter_json(p: ParameterResult) -> dict[str, Any]:
    return {
        "parameter_id": p.parameter_id, "key": p.key, "laterality": p.laterality, "fdi": p.fdi, "status": p.status,
        "value": p.value if p.status == "determined" else None, "unit": p.unit, "value_px": p.value_px,
        "value_ci95": list(p.value_ci95) if (p.value_ci95 and p.unit != "category" and p.status == "determined") else None,
        # a value the doctor typed has no confidence of its own (audit P0-01): null, never 1.0
        "confidence": None if p.value_source == "doctor_typed" else float(np.clip(p.confidence, 0, 1)),
        "value_source": p.value_source, "reliability_class": p.reliability_class,
        "method": {"id": p.method_id, "version": p.method_version}, "calibration_id": p.calibration_id,
        "evidence": {"landmarks": [{"image_id": i, "name": n} for i, n in p.evidence_landmarks],
                     "segments": [{"image_id": i, "segment_id": s} for i, s in p.evidence_segments],
                     "parameters": list(p.evidence_parameters)},
        "source_image_ids": list(p.source_image_ids), "norm_range": p.norm_range,
        "flag": p.flag if p.status == "determined" else "not_evaluated",
        "undetermined_reason": p.undetermined_reason if p.status == "undetermined" else None,
        "display_text": p.display_text, "side_dependent": p.side_dependent,
        "calibration_required": p.calibration_required, "overridden_by": p.overridden_by,
    }


def issue_json(i: IssueResult, cfg: Config, lang: str) -> dict[str, Any]:
    info = cfg.code(i.code)
    sev = info.get("severity", i.severity)
    sev = sev if sev in ("info", "warning", "error") else i.severity
    return {"code": i.code, "severity": sev, "message_key": info["message_key"],
            "text": cfg.text(info["message_key"], lang, **i.params), "image_ids": list(i.image_ids),
            "parameter_ids": list(i.parameter_ids)}


def contradiction_json(c: ContradictionResult, n: int, cfg: Config, lang: str) -> dict[str, Any]:
    info = cfg.code(c.code, "contradiction")
    out = {"contradiction_id": f"c_{n:03d}", "code": c.code, "severity": c.severity, "sources": c.sources,
           "text": cfg.text(info["message_key"], lang, **c.params), "parameter_ids": list(c.parameter_ids)}
    if c.resolution_hint_key:
        out["resolution_hint_key"] = c.resolution_hint_key
    return out


def patient_json(p: PatientContext) -> dict[str, Any]:
    out: dict[str, Any] = {"sex": p.sex, "dentition": p.dentition, "has_stl": p.has_stl, "has_cbct": p.has_cbct,
                           "scan_refs": p.scan_refs, "aesthetic_priorities": list(dict.fromkeys(p.aesthetic_priorities))}
    if p.age_years is not None:
        out["age_years"] = float(p.age_years)
    if p.norm_profile_id:
        out["norm_profile_id"] = p.norm_profile_id
    return out
