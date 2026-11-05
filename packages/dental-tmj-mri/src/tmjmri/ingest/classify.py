"""Series-level classification: vendor, field strength, sequence class, fat suppression,
plane/obliquity and localizer detection.

The numeric limits in ``HEURISTICS`` are engineering heuristics, not clinical norms. PD/T2/T1
and STIR limits and the 5-35 deg obliquity come from the answers of 2026-10-29 (multivendor
DICOM table); the others are ours and are listed in docs/adr/0004 ("Engineering
heuristics"). All are re-checked on every dataset when it arrives (docs/plan.md, stage 1). Standard
defined terms (DICOM PS3.3 C.8.3.1): ScanningSequence SE/IR/GR/EP/RM; ScanOptions FS =
fat saturation; MRAcquisitionType 2D/3D.
"""

from __future__ import annotations

import math
import re
from typing import Any

import numpy as np

from . import tokens as T
from .dicomio import ENHANCED_MR_IMAGE, MR_IMAGE, SECONDARY_CAPTURE_PREFIX, FileHeader, Frame

HEURISTICS: dict[str, Any] = {
    "pd": {"tr_min_ms": 2000.0, "te_max_ms": 40.0},
    "t2": {"te_min_ms": 60.0},
    "t1": {"tr_max_ms": 800.0, "te_max_ms": 30.0},
    # 120-220 ms as given; 3 T STIR may use a longer TI because fat T1 lengthens with field
    # strength -> STIR outside this range is still found by description tokens and flagged.
    "stir_ti_ms": (120.0, 220.0),
    # ours (ADR-0004): FLAIR nulls fluid with a long TI, far above any STIR TI
    "flair_ti_min_ms": 1500.0,
    # ours (ADR-0004): 3D TSE (SPACE/CUBE/VISTA) PD uses shorter TR than 2D PD; marked "3d" in evidence
    "pd_3d": {"tr_min_ms": 900.0, "te_max_ms": 45.0},
    "oblique_deg": (5.0, 35.0),
    "validated_fields_T": (1.5, 3.0),
    # ours (ADR-0004): nominal 1.5 T / 3 T scanners report e.g. 1.494 or 2.89 T
    "field_tolerance_T": 0.11,
}
# ours (ADR-0004): a localizer with images in several planes rarely has more than 15 frames
LOCALIZER_MAX_MIXED_FRAMES = 15

VENDORS = ("siemens", "ge", "philips", "canon", "united_imaging", "fujifilm")


def normalize_vendor(manufacturer: str | None) -> str:
    if not manufacturer:
        return "unknown"
    m = manufacturer.lower()
    if "siemens" in m:
        return "siemens"
    if re.search(r"\bge\b|general electric|gems", m):
        return "ge"
    if "philips" in m:
        return "philips"
    if "canon" in m or "toshiba" in m:
        return "canon"
    if "uih" in m or "united imaging" in m or "united-imaging" in m:
        return "united_imaging"
    if "fujifilm" in m or "hitachi" in m:
        return "fujifilm"
    return "other"


def field_info(value: float | None) -> tuple[float | None, bool, list[str]]:
    """(field in tesla, validated?, flags). Values > 100 are taken as gauss (legacy files)."""
    if value is None or value <= 0:
        return None, False, ["field_strength_unknown"]
    flags: list[str] = []
    if value > 100:
        value = value / 10000.0
        flags.append("field_strength_unit_gauss")
    tol = HEURISTICS["field_tolerance_T"]
    validated = any(abs(value - f) < tol for f in HEURISTICS["validated_fields_T"])
    if not validated:
        flags.append("field_strength_unvalidated")
    return round(value, 3), validated, flags


def sop_kind(h: FileHeader) -> str:
    if h.sop_class_uid == MR_IMAGE:
        return "mr"
    if h.sop_class_uid == ENHANCED_MR_IMAGE:
        return "enhanced_mr"
    if h.sop_class_uid.startswith(SECONDARY_CAPTURE_PREFIX):
        return "secondary_capture"
    return "other"


def mm_scale(headers: list[FileHeader], frames: list[Frame]) -> dict[str, Any]:
    """Whether millimetres may be taken from a series (H5; decision 2026-11-06, item 1).

    No anatomical check: the scale is trusted only from the DICOM itself — every file an
    original MR image (SOP class MR or Enhanced MR, ImageType value 1 ORIGINAL) and the
    pixel-geometry tags consistent: PixelSpacing present, positive and identical in every frame,
    the same Rows x Columns and the same ImageOrientationPatient in every frame (identical
    stored values, no tolerance; our reading of "tag consistency", assumption 31). A missing
    PixelSpacing is unknown, never 1.0."""
    reasons: list[str] = []
    kinds = {sop_kind(h) for h in headers}
    if not kinds or not kinds <= {"mr", "enhanced_mr"}:
        reasons.append("not_mr_image")
    if not headers or any(not h.image_type or h.image_type[0] != "ORIGINAL" for h in headers):
        reasons.append("not_original_image")
    spacings = [f.pixel_spacing for f in frames]
    if not frames or any(ps is None for ps in spacings):
        reasons.append("pixel_spacing_missing")
    elif any(len(ps) != 2 or min(ps) <= 0 for ps in spacings):
        reasons.append("pixel_spacing_not_positive")
    elif len({tuple(ps) for ps in spacings}) > 1:
        reasons.append("pixel_spacing_inconsistent")
    if len({(f.rows, f.columns) for f in frames}) > 1 or any(not f.rows or not f.columns for f in frames):
        reasons.append("matrix_inconsistent")
    orientations = {tuple(f.iop) if f.iop is not None else None for f in frames}
    if None in orientations:
        reasons.append("orientation_missing")
    elif len(orientations) > 1:
        reasons.append("orientation_inconsistent")
    return {"trusted": not reasons, "reasons": reasons}


# ----------------------------------------------------------------------- sequence
def _physics_class(h: FileHeader) -> tuple[str | None, list[str]]:
    H = HEURISTICS
    scan = set(h.scanning_sequence)
    ev: list[str] = []
    is_ir = "IR" in scan or (h.inversion_recovery or "").upper() == "YES"
    is_gre = ("GR" in scan and "SE" not in scan) or (h.echo_pulse_sequence or "").upper() == "GRADIENT"
    is_se = "SE" in scan or (h.echo_pulse_sequence or "").upper() == "SPIN"
    if is_ir:
        ev.append("tag:inversion_recovery")
        if h.ti is None:
            return "IR_other", ev + ["ti_missing"]
        lo, hi = H["stir_ti_ms"]
        if lo <= h.ti <= hi:
            return "STIR", ev + [f"ti={h.ti:g}"]
        if h.ti >= H["flair_ti_min_ms"]:
            return "FLAIR", ev + [f"ti={h.ti:g}"]
        return "IR_other", ev + [f"ti={h.ti:g}"]
    if is_gre:
        return "GRE", ["tag:gradient_echo"]
    if "EP" in scan and not is_se:
        return None, ["tag:echo_planar"]
    if not is_se and not scan:
        return None, []
    if h.te is None or h.tr is None:
        return None, ["timing_missing"]
    ev = [f"tr={h.tr:g}", f"te={h.te:g}"]
    if h.te >= H["t2"]["te_min_ms"]:
        return "T2", ev
    if h.tr >= H["pd"]["tr_min_ms"] and h.te <= H["pd"]["te_max_ms"]:
        return "PD", ev
    if h.tr < H["t1"]["tr_max_ms"] and h.te < H["t1"]["te_max_ms"]:
        return "T1", ev
    if (h.mr_acquisition_type or "").upper() == "3D" and h.tr >= H["pd_3d"]["tr_min_ms"] \
            and h.te <= H["pd_3d"]["te_max_ms"]:
        return "PD", ev + ["heuristic_3d_tse_pd"]
    return None, ev + ["intermediate_weighting"]


def classify_sequence(h: FileHeader, toks: list[str]) -> dict[str, Any]:
    phys, pev = _physics_class(h)
    desc, dev = T.sequence_from_tokens(toks)
    # STIR named in the description with an IR tag but TI outside the range (e.g. 3 T):
    if phys == "IR_other" and desc == "STIR":
        phys, pev = "STIR", pev + ["stir_by_description_ti_outside_range"]
    if phys and desc:
        agreement = "agree" if phys == desc else "conflict"
    elif phys:
        agreement = "tags_only"
    elif desc:
        agreement = "description_only"
    else:
        agreement = "none"
    cls = phys or desc or "unknown"
    return {
        "class": cls,
        "agreement": agreement,
        "evidence": pev + dev,
        "tr_ms": h.tr, "te_ms": h.te, "ti_ms": h.ti,
        "echo_train_length": h.echo_train_length,
        "scanning_sequence": list(h.scanning_sequence),
        "sequence_variant": list(h.sequence_variant),
        "scan_options": list(h.scan_options),
    }


def dixon_component(image_type: list[str], toks: list[str]) -> str | None:
    it = set(image_type)
    if "DIXON" not in it and "dixon" not in toks:
        return None
    if "WATER" in it or "W" in it:
        return "water"
    if "FAT" in it or "F" in it:
        return "fat"
    if "IN_PHASE" in it or "IP" in it:
        return "in_phase"
    if "OPPOSED_PHASE" in it or "OP" in it or "OUT_PHASE" in it:
        return "opposed_phase"
    return None


def classify_fat_suppression(h: FileHeader, toks: list[str], seq_class: str) -> dict[str, Any]:
    ev: list[str] = []
    tag_value: bool | None = None
    dixon = dixon_component(h.image_type, toks)
    if "FS" in h.scan_options:
        tag_value, ev = True, ev + ["tag:scan_options_fs"]
    sss = (h.spectrally_selected_suppression or "").upper()
    if sss in ("FAT", "FAT_AND_WATER"):
        tag_value, ev = True, ev + [f"tag:spectrally_selected_suppression={sss.lower()}"]
    if seq_class == "STIR":
        tag_value, ev = True, ev + ["stir"]
    if dixon == "water":
        tag_value, ev = True, ev + ["dixon_water"]
    desc_value, dev = T.fat_suppression_tokens(toks)
    ev += dev
    conflict = tag_value is True and desc_value is False
    if tag_value is True or desc_value is True:
        value: bool | None = True
    elif desc_value is False:
        value = False
    elif h.scan_options or sss in ("NONE",):
        value = False   # options recorded and none of them is FS
        ev.append("no_fs_evidence")
    else:
        value = None
    if dixon == "fat":
        value = False
    return {"value": value, "evidence": ev, "conflict": conflict, "dixon_component": dixon}


# ----------------------------------------------------------------------- plane
def frame_normal(f: Frame) -> np.ndarray | None:
    if f.iop is None:
        return None
    r, c = np.array(f.iop[:3]), np.array(f.iop[3:])
    n = np.cross(r, c)
    norm = float(np.linalg.norm(n))
    return None if norm < 1e-6 else n / norm


def plane_of_normal(n: np.ndarray) -> tuple[str, float]:
    comps = np.abs(n)
    idx = int(np.argmax(comps))
    base = ("sagittal", "coronal", "axial")[idx]
    obliquity = math.degrees(math.acos(min(1.0, float(comps[idx]))))
    lo, hi = HEURISTICS["oblique_deg"]
    if obliquity < lo:
        return base, obliquity
    if obliquity <= hi:
        return f"oblique_{base}", obliquity
    return "oblique_ambiguous", obliquity


def classify_plane(frames: list[Frame]) -> dict[str, Any]:
    normals = [n for n in (frame_normal(f) for f in frames) if n is not None]
    if not normals:
        return {"label": "unknown", "obliquity_deg": None, "normal_lps": None}
    labels = [plane_of_normal(n) for n in normals]
    bases = {lbl.replace("oblique_", "") for lbl, _ in labels}
    if len(bases) > 1:
        return {"label": "mixed", "obliquity_deg": None, "normal_lps": None}
    label, obl = labels[0]
    return {"label": label, "obliquity_deg": round(obl, 2), "normal_lps": [round(float(x), 5) for x in normals[0]]}


def is_localizer(h: FileHeader, toks: list[str], plane_label: str, n_frames: int) -> tuple[bool, list[str]]:
    ev = []
    if "LOCALIZER" in h.image_type:
        ev.append("tag:image_type_localizer")
    hits = T.is_localizer_tokens(toks)
    ev += [f"desc:{t}" for t in hits]
    if plane_label == "mixed" and n_frames <= LOCALIZER_MAX_MIXED_FRAMES:
        ev.append("mixed_planes_few_frames")
    return bool(ev), ev


# ----------------------------------------------------------------------- geometry
def frame_center(f: Frame) -> np.ndarray | None:
    """Centre of the image in LPS mm. ImagePositionPatient is the top-left pixel, not the centre:
    pixel (r, c) = IPP + c * PixelSpacing[1] * row_dir + r * PixelSpacing[0] * col_dir."""
    if f.ipp is None or f.iop is None or f.pixel_spacing is None or not f.rows or not f.columns:
        return None if f.ipp is None else np.array(f.ipp, dtype=float)
    row_dir, col_dir = np.array(f.iop[:3]), np.array(f.iop[3:])
    dr, dc = f.pixel_spacing
    return (np.array(f.ipp, dtype=float)
            + row_dir * dc * (f.columns - 1) / 2.0
            + col_dir * dr * (f.rows - 1) / 2.0)


def frame_x_extent(f: Frame) -> tuple[float, float] | None:
    """Lowest and highest patient x (LPS, + = left) reached by the image plane of one frame."""
    if f.ipp is None or f.iop is None or f.pixel_spacing is None or not f.rows or not f.columns:
        return None
    row_dir, col_dir = np.array(f.iop[:3]), np.array(f.iop[3:])
    dr, dc = f.pixel_spacing
    ipp = np.array(f.ipp, dtype=float)
    corners = [ipp + row_dir * dc * c + col_dir * dr * r
               for r in (0, f.rows - 1) for c in (0, f.columns - 1)]
    xs = [float(p[0]) for p in corners]
    return min(xs), max(xs)


def slice_positions(frames: list[Frame], tol_mm: float = 0.1) -> list[float]:
    """Distinct slice positions along the first frame's normal (repeated positions = dynamic or repeat)."""
    normal = next((n for n in (frame_normal(f) for f in frames) if n is not None), None)
    centers = [c for c in (frame_center(f) for f in frames) if c is not None]
    if normal is None or not centers:
        return []
    d = sorted(float(np.dot(c, normal)) for c in centers)
    distinct: list[float] = []
    for v in d:
        if not distinct or abs(v - distinct[-1]) > tol_mm:
            distinct.append(v)
    return distinct


def geometry(frames: list[Frame], h: FileHeader) -> dict[str, Any]:
    f0 = frames[0] if frames else None
    centers = [c for c in (frame_center(f) for f in frames) if c is not None]
    positions = slice_positions(frames)
    ps = list(f0.pixel_spacing) if f0 and f0.pixel_spacing else None
    rows, cols = (f0.rows, f0.columns) if f0 else (None, None)
    fov = [round(ps[0] * rows, 2), round(ps[1] * cols, 2)] if ps and rows and cols else None
    center = np.mean(centers, axis=0) if centers else None
    xs = [float(c[0]) for c in centers]
    return {
        "pixel_spacing_mm": [round(v, 4) for v in ps] if ps else None,
        "slice_thickness_mm": f0.slice_thickness if f0 else None,
        "spacing_between_slices_mm": h.spacing_between_slices,
        "n_slices": len(positions) if positions else len(frames),
        "rows": rows,
        "columns": cols,
        "fov_mm": fov,
        "center_lps_mm": [round(float(v), 2) for v in center] if center is not None else None,
        "x_range_mm": [round(min(xs), 2), round(max(xs), 2)] if xs else None,
    }
