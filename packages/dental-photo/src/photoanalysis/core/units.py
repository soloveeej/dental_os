"""The millimetre rule (spec 6.2).

A value is converted to mm only through a `Calibration` that (1) belongs to the same image, (2) has
status ok, and (3) whose `valid_region` contains the measured points. Anything else raises
`MmRuleError`; the caller then reports the value as a ratio or category. There is no other code path
that produces millimetres from photographs.
"""
from __future__ import annotations

from .types import Calibration


class MmRuleError(ValueError):
    """Raised when a pixel value may not be converted to millimetres."""


def px_to_mm(value_px: float, calibration: Calibration | None, *, image_id: str, region: str) -> float:
    if calibration is None:
        raise MmRuleError("no calibration")
    if calibration.image_id != image_id:
        raise MmRuleError(f"calibration {calibration.calibration_id} belongs to {calibration.image_id}, not {image_id}")
    if not calibration.usable:
        raise MmRuleError(f"calibration {calibration.calibration_id} has status {calibration.status}")
    if calibration.valid_region != region:
        raise MmRuleError(
            f"calibration {calibration.calibration_id} is valid for {calibration.valid_region}, points lie in {region}")
    assert calibration.scale_mm_per_px is not None
    return float(value_px) * calibration.scale_mm_per_px


def try_px_to_mm(value_px: float, calibration: Calibration | None, *, image_id: str, region: str) -> float | None:
    try:
        return px_to_mm(value_px, calibration, image_id=image_id, region=region)
    except MmRuleError:
        return None
