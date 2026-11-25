"""Synthetic frontal case with known ground truth, for tests and the demo (NOT training data).

Geometry is built in millimetres in the incisor plane of a front-facing patient and projected with a pixel
scale per image; the patient's right is on the image left (spec 4.3). The ground truth therefore has
exact values for the midline shift, cant, incisor and gingival display, smile arc and proportions.
Optionally the whole image is rolled (camera tilt) or mirrored (selfie export) to test invariances.
"""
from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass, field

import numpy as np

from .core.mirror import mirror_landmarks
from .core.types import (HeadPose, ImageState, Landmark, Mask, NormalizedImage, QCResult, ViewPrediction)


@dataclass
class SyntheticTruth:
    upper_midline_mm: float = 1.5        # + toward the patient's right
    lower_midline_mm: float = -0.5       # lower dental midline relative to the face, + toward the patient's right
    occlusal_cant_deg: float = 2.0       # + patient's right side lower
    commissure_cant_deg: float = 1.0
    incisor_display_rest_mm: float = 3.0
    gingival_display_mm: float = 2.0     # 11/21 on the smile
    crown_height_11_mm: float = 10.0
    width_11_mm: float = 8.6
    width_21_mm: float = 8.6
    smile_sag_incisal_mm: float = 2.5    # s_i in mm
    smile_sag_lip_mm: float = 2.5
    chin_deviation_mm: float = 1.0
    upper_lip_mm: float = 21.0
    interlabial_gap_mm: float = 3.5
    thirds_mm: tuple[float, float, float] = (60.0, 62.0, 66.0)   # tr-g, g-sn, sn-me_s
    lower_third_split_mm: tuple[float, float] = (21.0, 42.5)      # sn-stms, stmi-me_s (stmi-stms = gap)
    intercanthal_mm: float = 31.0
    ipd_mm: float = 62.0
    yaw_deg: float = 0.5
    pitch_deg: float = 1.0


@dataclass
class SyntheticImage:
    state: ImageState
    px_per_mm: float
    truth: SyntheticTruth = field(default_factory=SyntheticTruth)
    polygons: dict[str, np.ndarray] = field(default_factory=dict)
    mirrored: bool = False


def _texture(h: int, w: int, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    base = np.full((h, w, 3), 128, np.float32)
    base += rng.normal(0, 22, size=(h, w, 1))
    yy = np.linspace(-12, 12, h)[:, None, None]
    return np.clip(base + yy, 0, 255).astype(np.uint8)


def _points_mm(t: SyntheticTruth, view: str) -> dict[str, tuple[float, float]]:
    """Face points in mm: x toward the IMAGE right (= patient's left), y down, origin at the facial midline
    on the incisal level of a centred smile."""
    r = -1.0  # patient's right is image left
    tr_g, g_sn, sn_me = t.thirds_mm
    y_sn = -16.0
    y_g = y_sn - g_sn
    pts: dict[str, tuple[float, float]] = {
        "tr": (0.0, y_g - tr_g), "g": (0.0, y_g), "n_s": (0.0, y_g + 8.0), "sn": (0.0, y_sn),
        "me_s": (0.0, y_sn + sn_me), "pog_s": (r * t.chin_deviation_mm, y_sn + sn_me - 8.0),
        "pu_r": (r * t.ipd_mm / 2, y_g + 12.0), "pu_l": (-r * t.ipd_mm / 2, y_g + 12.0),
        "en_r": (r * t.intercanthal_mm / 2, y_g + 12.5), "en_l": (-r * t.intercanthal_mm / 2, y_g + 12.5),
        "ex_r": (r * 46.0, y_g + 12.0), "ex_l": (-r * 46.0, y_g + 12.0),
        "al_r": (r * 17.0, y_sn - 3.0), "al_l": (-r * 17.0, y_sn - 3.0),
        "go_s_r": (r * 55.0, y_sn + 35.0), "go_s_l": (-r * 55.0, y_sn + 35.0),
    }
    um = r * t.upper_midline_mm
    w11, w21 = t.width_11_mm, t.width_21_mm
    if view in ("eo_frontal_smile", "io_frontal_occlusion"):
        inc = _incisal_rotation(t)
        y_inc = 0.0
        pts.update({
            "um_inc": inc(um, y_inc - 1.0), "um_pap": inc(um, y_inc - t.crown_height_11_mm + 0.5),
            "cp_11_21": inc(um, y_inc - 2.0), "cp_12_11": inc(um + r * w11, y_inc - 2.0),
            "cp_21_22": inc(um - r * w21, y_inc - 2.0),
            "ie_11": inc(um + r * w11 / 2, y_inc), "ie_21": inc(um - r * w21 / 2, y_inc),
            "ie_13": inc(um + r * 19.0, y_inc - t.smile_sag_incisal_mm),
            "ie_23": inc(um - r * 19.0, y_inc - t.smile_sag_incisal_mm),
            "ie_12": inc(um + r * 13.5, y_inc - 1.0), "ie_22": inc(um - r * 13.5, y_inc - 1.0),
            "gz_11": inc(um + r * w11 / 2, y_inc - t.crown_height_11_mm),
            "gz_21": inc(um - r * w21 / 2, y_inc - t.crown_height_11_mm),
            "gz_12": inc(um + r * 13.5, y_inc - t.crown_height_11_mm + 1.0),
            "gz_22": inc(um - r * 13.5, y_inc - t.crown_height_11_mm + 1.0),
            "gz_13": inc(um + r * 19.0, y_inc - t.crown_height_11_mm - 0.5),
            "gz_23": inc(um - r * 19.0, y_inc - t.crown_height_11_mm - 0.5),
            "lm_inc": inc(r * t.lower_midline_mm, y_inc + 1.5),
        })
        cc = math.radians(t.commissure_cant_deg)
        pts["ch_r"] = (r * 27.0, -4.0 + 27.0 * math.tan(cc))
        pts["ch_l"] = (-r * 27.0, -4.0 - 27.0 * math.tan(cc))
        pts["stms"] = (0.0, y_inc - t.crown_height_11_mm - t.gingival_display_mm)
        pts["stmi"] = (0.0, y_inc + 3.0)
    elif view == "eo_frontal_lips_apart":
        y_stms = y_sn + t.upper_lip_mm
        y_ie = y_stms + t.incisor_display_rest_mm
        pts.update({
            "stms": (0.0, y_stms), "stmi": (0.0, y_stms + t.interlabial_gap_mm),
            "ie_11": (um + r * w11 / 2, y_ie), "ie_21": (um - r * w21 / 2, y_ie),
            "ch_r": (r * 24.0, y_stms + 1.0), "ch_l": (-r * 24.0, y_stms + 1.0),
        })
    else:  # eo_frontal_rest: closed lips
        a, b = t.lower_third_split_mm
        pts.update({"sto": (0.0, y_sn + a), "ch_r": (r * 24.0, y_sn + a), "ch_l": (-r * 24.0, y_sn + a)})
    if view == "io_frontal_occlusion":
        for k in [k for k in pts if not (k.startswith(("um_", "lm_", "cp_", "ie_", "gz_")))]:
            del pts[k]
    return pts


def _incisal_rotation(t: SyntheticTruth):
    """Dental points rotated about the upper midline so that the patient's right (image left, x < 0) is
    lower by the occlusal cant; image y grows downward, so the rotation angle is -cant."""
    um = -t.upper_midline_mm
    phi = -math.radians(t.occlusal_cant_deg)
    c, s = math.cos(phi), math.sin(phi)

    def inc(x: float, y: float) -> tuple[float, float]:
        dx, dy = x - um, y
        return (um + c * dx - s * dy, s * dx + c * dy)
    return inc


def _lip_polygons(t: SyntheticTruth, to_px) -> dict[str, np.ndarray]:
    """Upper and lower lip polygons (px) of the smile."""
    um = -t.upper_midline_mm
    inc = _incisal_rotation(t)
    lip_y = -t.crown_height_11_mm - t.gingival_display_mm   # lower border of the upper lip (mm)
    upper = [inc(x, lip_y) for x in np.linspace(um - 30, um + 30, 25)] + [inc(um + 30, lip_y - 9), inc(um - 30, lip_y - 9)]
    # upper border of the lower lip: convex downward with sag s_l between the canines (+-19 mm)
    lower_top = [inc(x, 1.0 + t.smile_sag_lip_mm * (1.0 - ((x - um) / 19.0) ** 2)) for x in np.linspace(um - 30, um + 30, 31)]
    lower = lower_top + [inc(um + 30, 14.0), inc(um - 30, 14.0)]
    return {cls: np.array([to_px(*q) for q in poly]) for cls, poly in (("lip_upper", upper), ("lip_lower", lower))}


def _masks_from_polygons(polys: dict[str, np.ndarray], h: int, w: int) -> list[Mask]:
    import cv2

    out = []
    for cls, poly in polys.items():
        m = np.zeros((h, w), np.uint8)
        cv2.fillPoly(m, [np.round(poly).astype(np.int32)], 1)
        out.append(Mask(f"seg_{cls}", cls, m.astype(bool), 1.0, source="doctor"))
    return out


def synthetic_image(view: str, image_id: str, *, truth: SyntheticTruth | None = None, px_per_mm: float = 6.0,
                    size: tuple[int, int] = (1200, 1300), center: tuple[float, float] = (600.0, 900.0),
                    roll_deg: float = 0.0, mirrored: bool = False, sigma_px: float = 1.5, seed: int = 0,
                    capture_day: int | None = 0) -> SyntheticImage:
    t = truth or SyntheticTruth()
    w, h = size
    cx, cy = center
    rot = math.radians(roll_deg)
    cr, sr = math.cos(rot), math.sin(rot)

    def to_px(x: float, y: float) -> tuple[float, float]:
        X, Y = x * px_per_mm, y * px_per_mm
        return (cx + cr * X - sr * Y, cy + sr * X + cr * Y)

    pts = _points_mm(t, view)
    landmarks = {}
    for name, (x, y) in pts.items():
        px, py = to_px(x, y)
        vis = "visible"
        if view == "eo_frontal_smile" and name.startswith("gz_") and t.gingival_display_mm <= 0:
            vis = "occluded"
        landmarks[name] = Landmark(name, px, py, 1.0, sigma_px, vis, "doctor")
    polys = _lip_polygons(t, to_px) if view == "eo_frontal_smile" else {}
    pixels = _texture(h, w, seed)
    sha = hashlib.sha256(f"{image_id}-{view}-{seed}".encode()).hexdigest()
    img = NormalizedImage(image_id, pixels, sha, f"{image_id}.jpg")
    if mirrored:  # what a selfie export looks like; names stay POSITIONAL (pu_r = pupil on the image left)
        img.pixels = np.ascontiguousarray(pixels[:, ::-1])
        landmarks = mirror_landmarks(landmarks, w)
        polys = {c: np.c_[(w - 1) - q[:, 0], q[:, 1]] for c, q in polys.items()}
    masks = _masks_from_polygons(polys, h, w)
    state = ImageState(image=img, view=ViewPrediction(view, 1.0, source="doctor"),
                       landmarks=landmarks, masks=masks, days_from_anchor=capture_day,
                       head_pose=HeadPose(t.yaw_deg, t.pitch_deg, roll_deg, 2.0, "mediapipe") if view.startswith("eo_") else None)
    state.qc = QCResult(1.0, "good", [], ["face_frontal", "smile", "midline", "gingival", "tissue_status"], [])
    return SyntheticImage(state, px_per_mm, t, polys, mirrored)


def to_annotation(si: SyntheticImage):
    """The synthetic image as a doctor annotation (JSON format of ingest.annotations)."""
    from .analyzers.view.models import DoctorView
    from .ingest.annotations import ImageAnnotation

    s = si.state
    ann = ImageAnnotation(view=DoctorView(s.view_type, "none", "none", 0), parity="mirrored" if si.mirrored else "direct")
    # spec 12.2: annotations are made on the image after the flip back, with anatomical names
    w = s.image.width
    lms = mirror_landmarks(s.landmarks, w) if si.mirrored else s.landmarks
    polys = {c: np.c_[(w - 1) - q[:, 0], q[:, 1]] for c, q in si.polygons.items()} if si.mirrored else si.polygons
    for name, lm in lms.items():
        ann.landmarks[name] = (lm.x, lm.y, {"sigma_px": lm.sigma_px, "visibility": lm.visibility})
    ann.polygons = [(c, q) for c, q in polys.items()]
    return ann


def encode_jpeg(si: SyntheticImage, quality: int = 92) -> bytes:
    import io

    from PIL import Image

    buf = io.BytesIO()
    Image.fromarray(si.state.image.pixels, "RGB").save(buf, "JPEG", quality=quality)
    return buf.getvalue()


def synthetic_case(case_id: str = "case_synth_01", *, truth: SyntheticTruth | None = None, mirrored_smile: bool = False,
                   roll_deg: float = 0.0, with_io: bool = True):
    """A complete MVP case (smile, lips apart, rest, IO frontal) with STL widths and crowns of 11/21.
    Returns (CaseInput, {image_id: SyntheticImage})."""
    from .analyzers.crosscheck.checks import ScanFacts
    from .calibration.l1 import StlIncisorWidths
    from .pipeline.run import CaseInput, ImageInput, ScanInput

    t = truth or SyntheticTruth()
    images = {
        "img_smile": synthetic_image("eo_frontal_smile", "img_smile", truth=t, mirrored=mirrored_smile, roll_deg=roll_deg, seed=1),
        "img_apart": synthetic_image("eo_frontal_lips_apart", "img_apart", truth=t, px_per_mm=5.4, center=(600, 850),
                                     roll_deg=roll_deg, seed=2),
        "img_rest": synthetic_image("eo_frontal_rest", "img_rest", truth=t, px_per_mm=5.6, center=(600, 870),
                                    roll_deg=roll_deg, seed=3),
    }
    if with_io:
        images["img_io"] = synthetic_image("io_frontal_occlusion", "img_io", truth=t, px_per_mm=14, center=(600, 500),
                                           size=(1200, 900), seed=4)
    inputs = [ImageInput(encode_jpeg(si), f"{iid}.jpg", image_id=iid, capture_day=0) for iid, si in images.items()]
    case = CaseInput(
        case_id=case_id, images=inputs,
        timepoint={"kind": "initial", "index": 0, "scan_visit": 1, "days_from_anchor": 0},   # photos and scan: day 0
        annotations={iid: to_annotation(si) for iid, si in images.items()},
        head_poses={iid: {"yaw_deg": t.yaw_deg, "pitch_deg": t.pitch_deg, "roll_deg": roll_deg, "sigma_deg": 2.0,
                          "source": "mediapipe"} for iid in images if iid != "img_io"},
        scan=ScanInput(widths=StlIncisorWidths(t.width_11_mm, t.width_21_mm, 0.05, 0, "SYNTH_upper"),
                       crowns={11: (t.crown_height_11_mm, 0.1), 21: (t.crown_height_11_mm, 0.1)},
                       facts=ScanFacts(scan_id="SYNTH_upper", scan_day=0)),
    )
    return case, images


def write_case_folder(folder, images: dict, *, case_id: str = "case_synth_01", scan: dict | None = None,
                      truth: SyntheticTruth | None = None) -> None:
    """Write synthetic images as a case folder (case.yaml + photos + annotations.json), the input format of
    `photoanalysis analyze` (pipeline/case_file.py)."""
    import json
    from pathlib import Path

    import yaml

    t = truth or SyntheticTruth()
    root = Path(folder)
    root.mkdir(parents=True, exist_ok=True)
    ann_doc: dict = {"images": {}}
    items = []
    poses = {}
    for iid, si in images.items():
        name = f"{iid}.jpg"
        (root / name).write_bytes(encode_jpeg(si))
        ann = to_annotation(si)
        ann_doc["images"][name] = {
            "view": {"view_type": si.state.view_type}, "parity": ann.parity,
            "landmarks": {n: [round(x, 2), round(y, 2), m] for n, (x, y, m) in ann.landmarks.items()},
            "polygons": [{"class": c, "points": np.round(q, 2).tolist()} for c, q in ann.polygons]}
        items.append({"file": name, "image_id": iid, "view": si.state.view_type, "day": 0})
        if si.state.view_type.startswith("eo_"):
            poses[name] = {"yaw_deg": t.yaw_deg, "pitch_deg": t.pitch_deg, "roll_deg": 0.0, "sigma_deg": 2.0,
                           "source": "mediapipe"}
    (root / "annotations.json").write_text(json.dumps(ann_doc, ensure_ascii=False), encoding="utf-8")
    spec = {"case_id": case_id, "timepoint": {"kind": "initial", "index": 0, "scan_visit": 1, "days_from_anchor": 0},
            "patient": {"age_years": 30, "sex": "female"}, "images": items, "annotations": "annotations.json",
            "head_poses": poses, "language": "uk"}
    if scan is not None:
        spec["scan"] = scan
    (root / "case.yaml").write_text(yaml.safe_dump(spec, allow_unicode=True, sort_keys=False), encoding="utf-8")
