"""Inputs for block 3, the aligner planner (spec 6.5).

Every input is the MEASURED state (deviation, value or category); block 3 derives the desired change.
`usable: true` needs: a determined parameter, determined parity of every source image when the value is
side-dependent, millimetres from a calibration where required, head pose within the limits of the input,
and a verified norm where block 3 derives the target from a norm. Each failed condition is listed in
`blocking_reasons`; the input is still reported so the planner and the doctor see why it is withheld.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ..core.config import Config
from ..core.types import ImageState, ParameterResult


@dataclass
class PlannerInputResult:
    key: str
    role: str
    parameter_id: str
    semantics: str
    value: Any
    unit: str
    value_ci95: tuple[float, float] | None
    calibration_id: str | None
    frame: str
    side_dependent: bool
    confidence: float | None
    usable: bool
    blocking_reasons: list[str] = field(default_factory=list)
    fdi: int | None = None
    laterality: str = "none"
    value_source: str = "computed"

    def to_json(self) -> dict[str, Any]:
        return {"key": self.key, "role": self.role, "parameter_id": self.parameter_id, "semantics": self.semantics,
                "value": self.value, "unit": self.unit,
                "value_ci95": list(self.value_ci95) if self.value_ci95 else None,
                "calibration_id": self.calibration_id, "fdi": self.fdi,
                "laterality": self.laterality if self.laterality in ("right", "left") else "none",
                "frame": self.frame, "side_dependent": self.side_dependent,
                "confidence": None if self.value_source == "doctor_typed" else self.confidence,
                "value_source": self.value_source, "usable": self.usable, "blocking_reasons": self.blocking_reasons}


def build_planner_inputs(params: list[ParameterResult], states: list[ImageState], cfg: Config) -> list[PlannerInputResult]:
    by_image = {s.image_id: s for s in states}
    out: list[PlannerInputResult] = []
    for p in params:
        spec = cfg.param(p.key)
        pk = spec.get("planner_key")
        if not pk:
            continue
        pin = cfg.planner_inputs[pk]
        reasons: list[str] = []
        if p.status != "determined":
            reasons.append(p.undetermined_reason or "LOW_CONFIDENCE")
        sources = [by_image[i] for i in p.source_image_ids if i in by_image]
        if p.side_dependent and any(s.parity is None or s.parity.value == "undetermined" for s in sources):
            reasons.append("PARITY_UNDETERMINED")
        if pin.get("requires_mm") and p.status == "determined" and p.unit != "mm":
            reasons.append("CALIBRATION_REQUIRED")
        pose = pin.get("pose") or {}
        if pose and p.status == "determined":
            for s in sources:
                if not s.view_type.startswith("eo_"):
                    continue
                hp = s.head_pose
                if hp is None:
                    reasons.append("HEAD_POSE")
                    break
                if "max_abs_yaw_deg" in pose and abs(hp.yaw_deg) > pose["max_abs_yaw_deg"]:
                    reasons.append("HEAD_POSE")
                    break
                if "max_abs_pitch_deg" in pose and abs(hp.pitch_deg) > pose["max_abs_pitch_deg"]:
                    reasons.append("HEAD_POSE")
                    break
        if pin.get("requires_verified_norm") and not (p.norm_range and p.norm_range.get("verified")):
            reasons.append("NORM_NOT_VERIFIED")
        # A target never rests on an unverified norm (contracts.check_references): stricter than the
        # table of spec 6.5 for the midline and the smile arc, see docs/adr/0003.
        if pin["role"] == "target" and p.norm_range and not p.norm_range.get("verified"):
            reasons.append("NORM_NOT_VERIFIED")
        reasons = list(dict.fromkeys(reasons))
        usable = not reasons and p.value is not None
        out.append(PlannerInputResult(
            key=pk, role=pin["role"], parameter_id=p.parameter_id, semantics=pin["semantics"], value=p.value,
            unit=p.unit, value_ci95=p.value_ci95 if p.unit != "category" else None,
            calibration_id=p.calibration_id,
            frame=pin.get("frame", "none"), side_dependent=p.side_dependent, confidence=p.confidence,
            usable=usable, blocking_reasons=reasons, fdi=p.fdi, laterality=p.laterality,
            value_source=p.value_source))
    return out
