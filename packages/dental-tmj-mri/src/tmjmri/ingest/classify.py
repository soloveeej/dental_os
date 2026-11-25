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

import itertools
import math
import re
from collections.abc import Sequence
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


# H5 comparison of tags (decision 2026-11-08, item 3): UIDs exactly, numeric tags within these
# tolerances (exact comparison would also break the check of a NIfTI against its DICOM: pixdim
# is stored as float32).
ORIENTATION_TOL_DEG = 0.5
PIXEL_SPACING_REL_TOL = 0.01
SLICE_STEP_REL_TOL = 0.05


def angle_deg(u: Any, v: Any) -> float:
    """Angle between two direction vectors, degrees."""
    a, b = np.asarray(u, dtype=float), np.asarray(v, dtype=float)
    c = float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b)))
    return math.degrees(math.acos(max(-1.0, min(1.0, c))))


def rel_dev(values: list[float], ref: float) -> float:
    """Largest relative deviation of values from ref."""
    return max(abs(v - ref) / ref for v in values) if values and ref > 0 else math.inf


def mm_scale(headers: list[FileHeader], frames: list[Frame],
             stacks: list[list[int]] | None = None) -> dict[str, Any]:
    """Whether millimetres may be taken from a series (H5; decisions 2026-11-06, item 1, and
    2026-11-08, item 3).

    No anatomical check: the scale is trusted only from the DICOM itself. Provenance: every
    file an original MR image (SOP class MR or Enhanced MR, the same in every file; ImageType
    value 1 ORIGINAL). Consistency (assumption 31): one FrameOfReferenceUID (UIDs compared
    exactly); PixelSpacing present and positive in every frame and within 1 % of the series
    median; the same Rows x Columns (integers, exactly); ImageOrientationPatient within 0.5 deg
    of the first frame (row and column directions); every frame placed (ImagePositionPatient);
    in each stack (``stacks``: frame indices of the two joints of a bilateral series) the
    steps between slice positions within 5 % of their median, and that median within 5 % of
    SpacingBetweenSlices when the tag is present. A missing PixelSpacing is unknown, never 1.0."""
    reasons: list[str] = []
    kinds = {sop_kind(h) for h in headers}
    if not kinds or not kinds <= {"mr", "enhanced_mr"}:
        reasons.append("not_mr_image")
    elif len({h.sop_class_uid for h in headers}) > 1:
        reasons.append("sop_class_inconsistent")
    if not headers or any(not h.image_type or h.image_type[0] != "ORIGINAL" for h in headers):
        reasons.append("not_original_image")
    references = {h.frame_of_reference_uid for h in headers}
    if not headers or None in references:
        reasons.append("frame_of_reference_missing")
    elif len(references) > 1:
        reasons.append("frame_of_reference_inconsistent")
    spacings = [f.pixel_spacing for f in frames]
    if not frames or any(ps is None for ps in spacings):
        reasons.append("pixel_spacing_missing")
    elif any(len(ps) != 2 or min(ps) <= 0 for ps in spacings):
        reasons.append("pixel_spacing_not_positive")
    elif any(rel_dev([ps[k] for ps in spacings], float(np.median([ps[k] for ps in spacings])))
             > PIXEL_SPACING_REL_TOL for k in (0, 1)):
        reasons.append("pixel_spacing_inconsistent")
    if len({(f.rows, f.columns) for f in frames}) > 1 or any(not f.rows or not f.columns for f in frames):
        reasons.append("matrix_inconsistent")
    if not frames or any(f.iop is None for f in frames):
        reasons.append("orientation_missing")
    else:
        ref = np.asarray(frames[0].iop, dtype=float)
        if any(max(angle_deg(np.asarray(f.iop[:3]), ref[:3]), angle_deg(np.asarray(f.iop[3:]), ref[3:]))
               > ORIENTATION_TOL_DEG for f in frames):
            reasons.append("orientation_inconsistent")
        if any(f.ipp is None for f in frames):
            reasons.append("position_missing")          # its slice step cannot be checked
        # every file's SpacingBetweenSlices, not only the first one's; zero, a negative value or one that
        # is not a number is a mismatch, as the NIfTI path has it: "If present, shall not be negative"
        # (PS3.3 C.7.6.2, Image Plane Module; C.7.6.16.2.1, Pixel Measures Macro), and the MR image
        # IODs give the sign no meaning (independent review of 2026-11-18, A-11)
        tags_sbs = list(dict.fromkeys(h.spacing_between_slices for h in headers if h.spacing_between_slices is not None))
        for idx in stacks or [list(range(len(frames)))]:
            positions = slice_positions([frames[i] for i in idx])
            steps = list(np.diff(positions))
            if not steps:
                continue
            median = float(np.median(steps))
            if len(steps) > 1 and rel_dev(steps, median) > SLICE_STEP_REL_TOL:
                reasons.append("slice_step_inconsistent")
            for tag in tags_sbs:
                if not (math.isfinite(tag) and tag > 0) or abs(median - tag) / tag > SLICE_STEP_REL_TOL:
                    reasons.append("slice_step_tag_mismatch")
    return {"trusted": not reasons, "reasons": sorted(set(reasons), key=reasons.index)}


# Keys read from the JSON of a NIfTI source; nothing else in it is read or written out.
DICOM_TAG_KEYS = ("Modality", "SOPClassUID", "ImageType", "ImageOrientationPatient",
                  "ImageOrientationPatientDICOM", "ImagePositionPatient", "PixelSpacing", "Rows", "Columns",
                  "SpacingBetweenSlices", "ReconMatrixPE", "PhaseEncodingDirection", "PhaseEncodingAxis")
# Signs of post-processing after the conversion (decision 2026-11-08 evening, item 3): they keep
# the millimetres only when the dataset's documentation describes that post-processing. The
# other reasons (provenance, orientation, unit) are never waived.
POSTPROCESSING_REASONS = ("pixel_spacing_mismatch", "matrix_mismatch", "recon_matrix_pe_mismatch",
                          "inplane_size_not_verifiable", "slice_step_tag_mismatch", "pixdim_affine_mismatch",
                          "qform_sform_mismatch", "qform_sform_not_both_set", "xform_code_not_1")
PHASE_AXES = {"i": 0, "j": 1, "k": 2}


def _tag_values(value: Any) -> list[Any] | None:
    """A multi-valued tag as a list: a JSON list, a pydicom MultiValue, or a DICOM string with
    backslashes."""
    if value is None:
        return None
    if isinstance(value, str):
        return value.split("\\")
    if isinstance(value, Sequence) and not isinstance(value, bytes):
        return list(value)
    return [value]


def _whole(value: Any) -> int | None:
    """A count of pixels from a tag: a finite whole number (256 or 256.0), else None."""
    if isinstance(value, bool):
        return None
    try:
        f = float(value)
    except (TypeError, ValueError):
        return None
    return int(f) if math.isfinite(f) and f.is_integer() else None


def _tag_numbers(value: Any, n: int) -> list[float] | None:
    vals = _tag_values(value)
    if vals is None or len(vals) != n:
        return None
    try:
        out = [float(v) for v in vals]
    except (TypeError, ValueError):
        return None
    return out if all(math.isfinite(v) for v in out) else None


def _dedupe(reasons: list[str]) -> list[str]:
    return sorted(set(reasons), key=reasons.index)


def transforms_mirrored(header: dict[str, Any]) -> bool:
    """True when the qform and the sform of a NIfTI header have opposite handedness: qfac does
    not match the sign of the determinant of the sform (decision 2026-11-08, 22:05, item 3).
    One of them mirrors the volume — with the slice axis inverted, lateral and medial slices
    swap, and in a bilateral series the sides (H3); such a series is not processed."""
    s = header.get("sform")
    if header.get("qform") is None or s is None:
        return False
    det = float(np.linalg.det(np.asarray(s, dtype=float)[:3, :3]))
    return det != 0.0 and math.copysign(1.0, det) != float(header.get("qfac", 1.0))


def transforms_rotated(header: dict[str, Any]) -> bool:
    """True when the qform and the sform point an axis in different directions (more than
    0.5 deg) without being mirror images of each other — a rotation, for instance by 180 deg
    about one axis, which can put the joint on the other side or turn anterior-posterior and
    superior-inferior, and with them the categories of disc displacement (decision 2026-11-08,
    23:19, item 1: stopped like a mirror). The 0.5 deg is the orientation tolerance of the
    clinician (2026-11-08, item 3) applied to the turn: our reading, assumption 37."""
    q, s = header.get("qform"), header.get("sform")
    if q is None or s is None or transforms_mirrored(header):
        return False
    q, s = np.asarray(q, dtype=float), np.asarray(s, dtype=float)
    return any(angle_deg(q[:3, k], s[:3, k]) > ORIENTATION_TOL_DEG for k in range(3))


def orientation_stops(header: dict[str, Any]) -> list[str]:
    """Why the orientation of a NIfTI header cannot be trusted at all (S4, H3): its two
    transforms mirror (``transforms_mirrored``) or rotate (``transforms_rotated``) against each
    other. Only a technical proof lifts this, never documentation: the DICOM orientation and
    position tags of the series (``tags_prove``) or one slice of it with its pixels
    (``orientation.pixel_proof``) (decisions 2026-11-08, 22:05, item 3, and 23:19, item 1;
    2026-11-09, item 1)."""
    if not all(np.all(np.isfinite(np.asarray(header[k], dtype=float)))
               for k in ("pixdim", "qform", "sform") if header.get(k) is not None):
        return ["transform_not_finite"]          # NaN compares as agreeing (review 2026-11-18, B-05)
    if transforms_mirrored(header):
        return ["qform_sform_mirrored"]
    if transforms_rotated(header):
        return ["qform_sform_rotated"]
    return []


def fits_dicom_geometry(tags: dict[str, Any] | None, affine_lps: Any, shape: tuple[int, ...]) -> bool:
    """True when a transform places the volume where the DICOM tags of its series say: for
    every ImagePositionPatient given (one slice or every slice), two axes of the file run along
    the row and the column of ImageOrientationPatient (within 0.5 deg, either way), and the
    first pixel of a slice — the corner from which both run forward, the sign included — lies
    at that position within 1 % of the smallest voxel (the origin tolerance of assumption 37)."""
    if not tags:
        return False
    iop = _tag_numbers(tags.get("ImageOrientationPatient", tags.get("ImageOrientationPatientDICOM")), 6)
    raw = tags.get("ImagePositionPatient")
    if iop is None or raw is None or affine_lps is None:
        return False
    many = isinstance(raw, (list, tuple)) and len(raw) > 0 and isinstance(raw[0], (list, tuple))
    points = [_tag_numbers(v, 3) for v in (raw if many else [raw])]
    if not points or any(pt is None for pt in points):
        return False
    a = np.asarray(affine_lps, dtype=float)
    dims = list(shape[:3]) + [1] * (3 - len(shape[:3]))
    tol = PIXEL_SPACING_REL_TOL * min(float(np.linalg.norm(a[:3, k])) for k in range(3))
    row, col = np.asarray(iop[:3], dtype=float), np.asarray(iop[3:], dtype=float)

    def sense(axis: int, direction: np.ndarray) -> int:
        """+1 if the axis runs along the direction, -1 if against it, 0 otherwise."""
        ang = angle_deg(a[:3, axis], direction)
        return 1 if ang <= ORIENTATION_TOL_DEG else (-1 if ang >= 180.0 - ORIENTATION_TOL_DEG else 0)

    def placed(ipp: list[float]) -> bool:
        for k_slice in range(3):
            for k_row, k_col in itertools.permutations([k for k in range(3) if k != k_slice]):
                s_row, s_col = sense(k_row, row), sense(k_col, col)
                if not s_row or not s_col:
                    continue
                corner = [0, 0, 0]
                corner[k_row] = 0 if s_row > 0 else dims[k_row] - 1
                corner[k_col] = 0 if s_col > 0 else dims[k_col] - 1
                base = a[:3, :3] @ np.asarray(corner, dtype=float) + a[:3, 3]
                step = a[:3, k_slice]
                m = int(round(float(np.dot(np.asarray(ipp) - base, step) / float(np.dot(step, step)))))
                if 0 <= m < dims[k_slice] and float(np.linalg.norm(base + step * m - np.asarray(ipp))) <= tol:
                    return True
        return False

    return all(placed(pt) for pt in points)


def tags_prove(tags: dict[str, Any] | None, header: dict[str, Any], shape: tuple[int, ...]) -> str | None:
    """The transform ("sform" or "qform") that the DICOM orientation and position tags of the
    series prove, or None (decision 2026-11-08, 23:19, item 1: the tags of this series from its
    authors, never documentation): exactly one of the two transforms fits them
    (``fits_dicom_geometry``). The tags describe where the volume lies, not the order of its
    voxels: when both fit — a turn by 180 deg about the centre of the volume or a mirror
    through its middle keeps the volume in place — only a slice with its pixels can tell
    (``orientation.pixel_proof``, decision 2026-11-09, item 1). Our reading (assumption 37): the
    proven transform is the one used, the qform included."""
    to_lps = np.diag([-1.0, -1.0, 1.0, 1.0])
    q, s = header.get("qform"), header.get("sform")
    if q is None or s is None:
        return None
    fitting = [name for name, t in (("sform", s), ("qform", q))
               if fits_dicom_geometry(tags, to_lps @ np.asarray(t, dtype=float), shape)]
    return fitting[0] if len(fitting) == 1 else None


def nifti_header_reasons(header: dict[str, Any], spacing_known: bool) -> tuple[list[str], list[str], list[str]]:
    """(checks, signs, blocking) of a NIfTI header against itself (decisions 2026-11-08 evening,
    item 3, 22:05, item 3, and 23:19, item 1). Signs of post-processing: pixdim more than 1 %
    from the axes of the affine in use (the sform when set, else the qform); the qform and the
    sform of different scale (1 %) or origin (1 % of the smallest voxel, our reading,
    assumption 37); a header with only one of them, or with a code other than 1 (dcm2niix writes
    both, with code 1). Blocking (``orientation_stops``), never waived by documentation: the two
    transforms mirrored or rotated against each other."""
    checks: list[str] = []
    signs: list[str] = []
    q, s = header.get("qform"), header.get("sform")
    # the transform the file is used with: the sform when set, else the qform — or the one a
    # proof names (``in_use``, decision 2026-11-09, item 1)
    used = header.get(header["in_use"]) if header.get("in_use") else (s if s is not None else q)
    pixdim = [float(v) for v in header.get("pixdim") or []]
    if used is not None and spacing_known and len(pixdim) == 3:
        checks.append("pixdim_affine")
        norms = [float(np.linalg.norm(np.asarray(used, dtype=float)[:3, k])) for k in range(3)]
        if any(p <= 0 or rel_dev([n], p) > PIXEL_SPACING_REL_TOL for n, p in zip(norms, pixdim)):
            signs.append("pixdim_affine_mismatch")
    blocking = orientation_stops(header)
    if q is None or s is None:
        signs.append("qform_sform_not_both_set")
    else:
        checks.append("qform_sform")
        q, s = np.asarray(q, dtype=float), np.asarray(s, dtype=float)
        voxel = min(float(np.linalg.norm(s[:3, k])) for k in range(3))
        same_scale = all(rel_dev([float(np.linalg.norm(q[:3, k]))], float(np.linalg.norm(s[:3, k])))
                         <= PIXEL_SPACING_REL_TOL for k in range(3))
        if not same_scale or float(np.linalg.norm(q[:3, 3] - s[:3, 3])) > PIXEL_SPACING_REL_TOL * voxel \
                or blocking:
            # a mirror or a turn is a disagreement of the two transforms too: once a proof lifts
            # the stop, the millimetres still need the documentation (decision 2026-11-08
            # evening, item 3: "qform — із sform")
            signs.append("qform_sform_mismatch")
    codes = [int(header.get(key) or 0) for key, t in (("qform_code", q), ("sform_code", s)) if t is not None]
    if any(code != 1 for code in codes):
        signs.append("xform_code_not_1")
    return checks, signs, blocking


def nifti_scale_from_tags(tags: dict[str, Any] | None, affine_lps: Any, shape: tuple[int, ...],
                          spacing_known: bool, header: dict[str, Any],
                          postprocessing_documented: bool = False, orientation_proven: bool = False) -> dict[str, Any]:
    """Whether millimetres may be taken from a NIfTI converted from DICOM (decisions 2026-11-08,
    item 1, and 2026-11-08 evening, item 3; assumption 37). Its dcm2niix JSON or the DICOM tags
    provided with it (DICOM keywords) must show an original MR image whose size the file still
    has.

    Always required (never waived):

    * provenance: Modality MR and/or the SOP class MR or Enhanced MR (at least one given, none
      contradicting); ImageType value 1 ORIGINAL; the spatial unit of the file set;
    * orientation: the row and the column direction of ImageOrientationPatient
      (``ImageOrientationPatientDICOM`` in a dcm2niix JSON) each within 0.5 deg of a different
      axis of the file, either sign (converters flip axes).

    Signs that the volume was cropped or resampled after the conversion (any one of them keeps
    the millimetres only with ``postprocessing_documented``; they are then listed as
    ``waived``):

    * the in-plane size must be verified: directly — PixelSpacing within 1 % (along the rows the
      column spacing, along the columns the row spacing; pixdim is float32) and Rows and Columns
      exactly — or through ReconMatrixPE, the length of the file along the phase-encoding axis
      (``PhaseEncodingDirection`` or ``PhaseEncodingAxis``, i/j/k), exactly; whatever of these
      the JSON has is compared, and a JSON with neither leaves the size not verifiable;
    * SpacingBetweenSlices, when given and the file has more than one slice: within 5 %;
    * the header against itself (``nifti_header_reasons``): pixdim against the affine, qform
      against sform, both transforms set with code 1.

    Never waived by documentation either: a qform and an sform mirrored or rotated against
    each other (H3, S4; the import does not process such a series), unless the series' own
    tags or a slice of the series prove one transform (``tags_prove``, ``orientation.pixel_proof``).
    ``checks`` lists the comparisons made."""
    if tags is None:
        return {"trusted": False, "reasons": ["dicom_tags_missing"], "checks": []}
    reasons: list[str] = []
    checks: list[str] = []
    modality, sop = tags.get("Modality"), tags.get("SOPClassUID")
    if modality is None and sop is None:
        reasons.append("modality_missing")
    elif (modality is not None and str(modality).strip().upper() != "MR") or \
            (sop is not None and str(sop).strip() not in (MR_IMAGE, ENHANCED_MR_IMAGE)):
        reasons.append("not_mr_image")
    types = [str(v).strip().upper() for v in (_tag_values(tags.get("ImageType")) or [])]
    if not types:
        reasons.append("image_type_missing")
    elif types[0] != "ORIGINAL":
        reasons.append("not_original_image")
    checks.append("provenance")
    if not spacing_known:
        reasons.append("nifti_unit_unknown")
    a = np.asarray(affine_lps, dtype=float)[:3, :3]
    zooms = [float(np.linalg.norm(a[:, k])) for k in range(3)]
    iop = _tag_numbers(tags.get("ImageOrientationPatient", tags.get("ImageOrientationPatientDICOM")), 6)
    if iop is None:
        reasons.append("orientation_missing")
        return {"trusted": False, "reasons": _dedupe(reasons), "checks": checks}

    def axis_along(direction: list[float]) -> int | None:
        best: tuple[int, float] | None = None
        for k in range(3):
            if zooms[k] <= 0:
                continue
            ang = angle_deg(a[:, k], direction)
            ang = min(ang, 180.0 - ang)
            if ang <= ORIENTATION_TOL_DEG and (best is None or ang < best[1]):
                best = (k, ang)
        return None if best is None else best[0]

    k_row, k_col = axis_along(iop[:3]), axis_along(iop[3:])
    checks.append("orientation")
    if k_row is None or k_col is None or k_row == k_col:
        reasons.append("orientation_mismatch")
        return {"trusted": False, "reasons": _dedupe(reasons), "checks": checks}
    k_slice = ({0, 1, 2} - {k_row, k_col}).pop()
    dims = list(shape[:3]) + [1] * (3 - len(shape[:3]))
    signs: list[str] = []                          # post-processing detectors
    ps = _tag_numbers(tags.get("PixelSpacing"), 2)
    if ps is not None and spacing_known:
        checks.append("pixel_spacing")
        # PixelSpacing = (between rows, between columns): along the rows the step is the column spacing
        if min(ps) <= 0 or rel_dev([zooms[k_row]], ps[1]) > PIXEL_SPACING_REL_TOL \
                or rel_dev([zooms[k_col]], ps[0]) > PIXEL_SPACING_REL_TOL:
            signs.append("pixel_spacing_mismatch")
    rows, cols = tags.get("Rows"), tags.get("Columns")
    if rows is not None and cols is not None:
        checks.append("matrix")
        # a whole number of pixels or nothing: 40.7 is not truncated into a match, and an infinite
        # value is a mismatch, not an error that ends the import (review of 2026-11-18, A-12)
        if _whole(cols) != dims[k_row] or _whole(rows) != dims[k_col]:
            signs.append("matrix_mismatch")
    phase = tags.get("PhaseEncodingDirection") or tags.get("PhaseEncodingAxis")
    k_phase = PHASE_AXES.get(str(phase).strip().rstrip("-+").lower()) if phase is not None else None
    if tags.get("ReconMatrixPE") is not None and k_phase is not None:
        checks.append("recon_matrix_pe")
        if _whole(tags["ReconMatrixPE"]) != dims[k_phase]:
            signs.append("recon_matrix_pe_mismatch")
    if not ({"pixel_spacing", "matrix"} <= set(checks) or "recon_matrix_pe" in checks):
        signs.append("inplane_size_not_verifiable")
    sbs = _tag_numbers(tags.get("SpacingBetweenSlices"), 1)
    if sbs is not None and spacing_known and dims[k_slice] > 1:
        checks.append("slice_step")
        if sbs[0] <= 0 or rel_dev([zooms[k_slice]], sbs[0]) > SLICE_STEP_REL_TOL:
            signs.append("slice_step_tag_mismatch")
    header_checks, header_signs, header_blocking = nifti_header_reasons(header, spacing_known)
    checks += header_checks
    signs += header_signs
    if header_blocking and orientation_proven:
        checks.append("orientation_proof")           # the series' own DICOM tags confirm the transform in use
    else:
        reasons += header_blocking
    out: dict[str, Any] = {"checks": checks}
    if postprocessing_documented and signs:
        out["waived"] = _dedupe(signs)               # the dataset's documentation describes it
    else:
        reasons += signs
    return {"trusted": not reasons, "reasons": _dedupe(reasons), **out}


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
