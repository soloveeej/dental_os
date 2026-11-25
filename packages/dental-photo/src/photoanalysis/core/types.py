"""Internal data model shared by the analyzers.

Image coordinates are pixels of the normalized image (origin top-left, x to the right,
y downward), the same convention as the result JSON (`image_origin: top_left_px`).
Patient-frame quantities use RAS: x toward the patient's right, y anterior, z superior.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal

import numpy as np

Visibility = Literal["visible", "occluded", "estimated"]
LandmarkSource = Literal["model", "mediapipe", "doctor"]
ParityValue = Literal["direct", "mirrored", "undetermined"]


@dataclass
class Landmark:
    name: str
    x: float
    y: float
    confidence: float = 1.0
    sigma_px: float = 2.0
    visibility: Visibility = "visible"
    source: LandmarkSource = "model"

    @property
    def xy(self) -> np.ndarray:
        return np.array([self.x, self.y], dtype=float)


@dataclass
class Mask:
    """Semantic (class) or instance mask on the normalized image."""

    segment_id: str
    cls: str
    mask: np.ndarray  # bool, H x W
    confidence: float = 1.0
    fdi: int | None = None
    fdi_confidence: float | None = None
    source: Literal["model", "doctor"] = "model"

    @property
    def area(self) -> int:
        return int(self.mask.sum())


@dataclass
class HeadPose:
    yaw_deg: float
    pitch_deg: float
    roll_deg: float
    sigma_deg: float = 2.0
    source: Literal["mediapipe", "model", "registration"] = "mediapipe"


@dataclass
class CameraInfo:
    device_class: str = "unknown"  # dslr_mirrorless | smartphone | intraoral_camera | unknown
    make: str | None = None
    model: str | None = None
    focal_length_mm: float | None = None
    focal_length_35mm: float | None = None
    f_px: float | None = None
    intrinsics_source: str = "none"  # exif | registration | prior | none


@dataclass
class NormalizedImage:
    image_id: str
    pixels: np.ndarray  # H x W x 3 uint8, sRGB
    sha256_original: str
    original_filename: str | None = None
    exif_orientation: int = 1
    transform: np.ndarray = field(default_factory=lambda: np.eye(3))  # original px -> normalized px
    icc_source: str | None = None
    camera: CameraInfo = field(default_factory=CameraInfo)
    capture_time: datetime | None = None
    jpeg_quality: int | None = None  # estimated from the quantization tables, None if not JPEG
    gps_removed: bool = True

    @property
    def height(self) -> int:
        return int(self.pixels.shape[0])

    @property
    def width(self) -> int:
        return int(self.pixels.shape[1])


@dataclass
class ViewPrediction:
    view_type: str
    confidence: float
    source: Literal["model", "doctor", "assistant"] = "model"
    probs: dict[str, float] = field(default_factory=dict)
    rotation_deg: int = 0
    rotation_confidence: float = 1.0
    rotation_source: Literal["model", "doctor", "none"] = "none"
    visible_side: str = "none"  # side seen on this image alone, before the case-level parity decision
    side_confidence: float = 1.0
    arch: str = "none"
    mirror_artifacts_llr: float = 0.0  # log-likelihood ratio log P(img|mirrored)/P(img|direct)


@dataclass
class QualityIssue:
    code: str
    severity: Literal["minor", "major", "blocking"]
    confidence: float
    affects: list[str]
    measured_value: float | None = None
    threshold: float | None = None
    region: tuple[float, float, float, float] | None = None  # x, y, w, h
    params: dict[str, Any] = field(default_factory=dict)


@dataclass
class QCResult:
    score: float
    grade: Literal["good", "acceptable", "poor", "unusable"]
    issues: list[QualityIssue]
    usable_for: list[str]
    retake_advice: list[dict[str, Any]]


@dataclass
class ParityDecision:
    value: ParityValue
    confidence: float
    evidence: list[str]
    threshold: float = 0.98
    log_odds_mirrored: float = 0.0


@dataclass
class ImageState:
    image: NormalizedImage
    view: ViewPrediction | None = None
    side: str = "none"
    arch: str = "none"
    parity: ParityDecision | None = None
    flip_applied: bool = False
    qc: QCResult | None = None
    landmarks: dict[str, Landmark] = field(default_factory=dict)
    masks: list[Mask] = field(default_factory=list)
    head_pose: HeadPose | None = None
    status: str = "analyzed"  # analyzed | qc_rejected | duplicate | excluded_by_doctor | unsupported
    duplicate_of: str | None = None
    duplicate_relation: str | None = None
    days_from_anchor: int | None = None    # the photo's day from the patient's anchor (R-ANON-07)

    @property
    def image_id(self) -> str:
        return self.image.image_id

    @property
    def view_type(self) -> str:
        return self.view.view_type if self.view else "unknown"

    def lm(self, name: str) -> Landmark | None:
        return self.landmarks.get(name)

    def has(self, *names: str) -> bool:
        return all(n in self.landmarks for n in names)

    def mask_of(self, cls: str) -> Mask | None:
        for m in self.masks:
            if m.cls == cls:
                return m
        return None

    def usable_for(self, group: str) -> bool:
        return self.status == "analyzed" and self.qc is not None and group in self.qc.usable_for


@dataclass
class Calibration:
    calibration_id: str
    image_id: str
    kind: Literal["stl_tooth_scale", "scale_transfer", "in_frame_reference", "stl_registration"]
    scale_mm_per_px: float | None
    rel_uncertainty: float  # predicted 1-sigma relative scale uncertainty
    valid_region: Literal["incisor_plane", "dental_arch", "marker_plane"]
    status: Literal["ok", "poor", "failed"]
    reference: dict[str, Any] = field(default_factory=dict)
    registration_id: str | None = None
    failure_reasons: list[str] = field(default_factory=list)  # internal; surfaced as warnings
    details: dict[str, Any] = field(default_factory=dict)  # internal audit values (per-tooth scales, sigmas)

    @property
    def usable(self) -> bool:
        return self.status == "ok" and self.scale_mm_per_px is not None


@dataclass
class ParameterResult:
    """One clinical parameter; mirrors the `Parameter` definition of the result schema."""

    parameter_id: str
    key: str
    status: Literal["determined", "undetermined", "not_applicable"]
    unit: str
    value: Any = None
    value_px: float | None = None
    value_ci95: tuple[float, float] | None = None
    confidence: float = 0.0
    reliability_class: Literal["reliable", "indicative", "3d_only"] = "reliable"
    method_id: str = ""
    method_version: str = "1.0.0"
    calibration_id: str | None = None
    calibration_required: bool = False
    evidence_landmarks: list[tuple[str, str]] = field(default_factory=list)  # (image_id, name)
    evidence_segments: list[tuple[str, str]] = field(default_factory=list)  # (image_id, segment_id)
    evidence_parameters: list[str] = field(default_factory=list)
    source_image_ids: list[str] = field(default_factory=list)
    laterality: Literal["right", "left", "bilateral", "none"] = "none"
    fdi: int | None = None
    side_dependent: bool = False
    norm_range: dict[str, Any] | None = None
    flag: str = "not_evaluated"
    undetermined_reason: str | None = None
    display_text: str = ""
    extras: dict[str, Any] = field(default_factory=dict)  # internal values for the summary / planner
    value_source: Literal["computed", "doctor_typed"] = "computed"   # doctor_typed: typed in the review
    overridden_by: str | None = None


@dataclass
class IssueResult:
    code: str
    severity: Literal["info", "warning", "error"]
    params: dict[str, Any] = field(default_factory=dict)
    image_ids: list[str] = field(default_factory=list)
    parameter_ids: list[str] = field(default_factory=list)


@dataclass
class ContradictionResult:
    code: str
    severity: Literal["low", "medium", "high"]
    sources: list[dict[str, Any]]
    params: dict[str, Any] = field(default_factory=dict)
    parameter_ids: list[str] = field(default_factory=list)
    resolution_hint_key: str | None = None


@dataclass
class PatientContext:
    age_years: float | None = None
    sex: Literal["female", "male", "unspecified"] = "unspecified"
    norm_profile_id: str | None = None
    dentition: Literal["primary", "mixed", "permanent", "unknown"] = "unknown"
    has_stl: bool = False
    has_cbct: bool = False
    scan_refs: dict[str, str] | None = None
    aesthetic_priorities: list[str] = field(default_factory=list)


@dataclass
class TreatmentEvent:
    """Something that changes tooth geometry between the scan and the photos (Q5 condition)."""

    kind: Literal["ipr", "restoration", "veneer", "crown", "extraction", "bonding"]
    fdi: tuple[int, ...]
    day: int  # days from the first scan of the case
    source: Literal["treatment_plan", "doctor"] = "doctor"
