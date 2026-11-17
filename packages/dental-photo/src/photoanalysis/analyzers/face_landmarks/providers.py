"""Facial and dental landmark providers (spec 5.1).

- `MediaPipeFaceLandmarks`: MediaPipe Face Landmarker (478 points + transformation matrix) on frontal
  and semi-frontal views only, mapped to clinical points with config/mediapipe_map.yaml. Head pose
  comes from the transformation matrix.
- `HeatmapLandmarks`: heatmap decoder (DINOv2 + ViTPose-style head, exported to ONNX) on a crop;
  soft-argmax position and sigma from the spread of the heatmap.
- Doctor annotations (`ingest.annotations`) feed the same `Landmark` objects with source="doctor".
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import numpy as np

from ...core.config import Config
from ...core.types import HeadPose, Landmark, NormalizedImage
from ...models.registry import ModelCard, ModelUnavailable, load_onnx_session, preprocess

FRONTAL_VIEWS = {"eo_frontal_rest", "eo_frontal_lips_apart", "eo_frontal_smile", "eo_smile_closeup", "eo_oblique_smile"}


class LandmarkProvider(Protocol):
    name: str
    version: str

    def detect(self, image: NormalizedImage, view_type: str) -> tuple[dict[str, Landmark], HeadPose | None]: ...


def euler_from_matrix(m: np.ndarray) -> tuple[float, float, float]:
    """(yaw, pitch, roll) in degrees from a 4x4 / 3x3 rotation, R = Ry(yaw) Rx(pitch) Rz(roll).
    The sign convention relative to the patient is NOT yet verified (posed test, spec 11.2); the Monte
    Carlo therefore uses pose symmetrically (core.confidence)."""
    r = np.asarray(m, float)[:3, :3]
    yaw = math.degrees(math.atan2(r[0, 2], r[2, 2]))
    pitch = math.degrees(math.asin(float(np.clip(-r[1, 2], -1.0, 1.0))))
    roll = math.degrees(math.atan2(r[1, 0], r[1, 1]))
    return yaw, pitch, roll


class MediaPipeFaceLandmarks:
    name = "mediapipe_face_landmarker"

    def __init__(self, cfg: Config, model_asset_path: str | Path, pose_sigma_deg: float = 2.0):
        try:
            from mediapipe.tasks.python import vision  # type: ignore
            from mediapipe.tasks.python.core.base_options import BaseOptions  # type: ignore
        except Exception as exc:  # pragma: no cover - optional dependency
            raise ModelUnavailable(f"mediapipe is not available: {exc}") from exc
        path = Path(model_asset_path)
        if not path.exists():
            raise ModelUnavailable(f"MediaPipe model asset not found: {path}")
        opts = vision.FaceLandmarkerOptions(base_options=BaseOptions(model_asset_path=str(path)),
                                            output_facial_transformation_matrixes=True, num_faces=1)
        self._landmarker = vision.FaceLandmarker.create_from_options(opts)
        self._map = cfg.mediapipe_map
        self.version = "float16-1"
        self.pose_sigma = pose_sigma_deg

    def detect(self, image: NormalizedImage, view_type: str) -> tuple[dict[str, Landmark], HeadPose | None]:
        if view_type not in FRONTAL_VIEWS:  # unreliable on true profiles (spec 5.1)
            return {}, None
        import mediapipe as mp  # type: ignore

        res = self._landmarker.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=image.pixels))
        if not res.face_landmarks:
            return {}, None
        pts = np.array([[p.x * image.width, p.y * image.height] for p in res.face_landmarks[0]])
        return map_mediapipe_points(pts, self._map), (
            HeadPose(*euler_from_matrix(np.array(res.facial_transformation_matrixes[0])), sigma_deg=self.pose_sigma,
                     source="mediapipe") if res.facial_transformation_matrixes else None)


def map_mediapipe_points(points_px: np.ndarray, mp_map: dict) -> dict[str, Landmark]:
    """Clinical points from the 478 MediaPipe points; sigma scales with the face size."""
    span = float(np.ptp(points_px[:, 1])) if len(points_px) else 0.0
    sigma = float(mp_map.get("default_sigma_px_at_1024", 6.0)) * max(span, 1.0) / 1024.0
    out = {}
    for name, spec in mp_map["points"].items():
        idx = int(spec["index"])
        if idx < len(points_px):
            x, y = points_px[idx]
            out[name] = Landmark(name, float(x), float(y), confidence=0.8, sigma_px=sigma, visibility="visible",
                                 source="mediapipe")
    return out


def decode_heatmaps(heatmaps: np.ndarray, names: list[str], crop_xywh: tuple[float, float, float, float],
                    temperature: float = 1.0) -> dict[str, Landmark]:
    """Soft-argmax decoding of K heatmaps (K, h, w) defined on a crop of the normalized image.

    Position = expectation under softmax(heatmap / T); sigma = sqrt of the mean of the x and y
    variances; confidence = peak probability mass in a 3x3 neighbourhood of the argmax."""
    k, h, w = heatmaps.shape
    x0, y0, cw, ch = crop_xywh
    sx, sy = cw / w, ch / h
    ys, xs = np.mgrid[0:h, 0:w]
    out = {}
    for i, name in enumerate(names[:k]):
        z = heatmaps[i].astype(np.float64) / max(temperature, 1e-6)
        z -= z.max()
        p = np.exp(z)
        p /= p.sum()
        mx, my = float((p * xs).sum()), float((p * ys).sum())
        vx, vy = float((p * (xs - mx) ** 2).sum()), float((p * (ys - my) ** 2).sum())
        iy, ix = np.unravel_index(int(np.argmax(p)), p.shape)
        conf = float(p[max(0, iy - 1):iy + 2, max(0, ix - 1):ix + 2].sum())
        sigma = math.sqrt(0.5 * (vx * sx * sx + vy * sy * sy))
        out[name] = Landmark(name, x0 + (mx + 0.5) * sx - 0.5, y0 + (my + 0.5) * sy - 0.5, confidence=min(conf, 1.0),
                             sigma_px=max(sigma, 0.5), visibility="visible" if conf > 0.05 else "estimated",
                             source="model")
    return out


@dataclass
class CropSpec:
    """Which crop a heatmap model works on: face (1024 px), mouth (768 px) or the whole IO image."""
    kind: str
    size: int


class HeatmapLandmarks:
    """ONNX heatmap model; the card lists `extra.keypoints` (names) and `extra.crop` (face|mouth|full)."""

    def __init__(self, card: ModelCard, model_dir: str | Path):
        self.card = card
        self.name, self.version = card.name, card.version
        self.session = load_onnx_session(card, model_dir)
        self.names = list(card.extra["keypoints"])
        self.crop = card.extra.get("crop", "full")

    def detect_in_crop(self, image: NormalizedImage, crop_xywh: tuple[float, float, float, float]) -> dict[str, Landmark]:
        x0, y0, w, h = (int(round(v)) for v in crop_xywh)
        patch = image.pixels[max(0, y0):y0 + h, max(0, x0):x0 + w]
        if patch.size == 0:
            return {}
        x = preprocess(patch, self.card)
        heat = self.session.run(None, {self.card.input_name: x})[0][0]
        s = self.card.input_size / max(patch.shape[:2])
        # the letterboxed content occupies the top-left of the input; heatmaps cover the full input
        hm_w = heat.shape[2] * (patch.shape[1] * s / self.card.input_size)
        hm_h = heat.shape[1] * (patch.shape[0] * s / self.card.input_size)
        heat = heat[:, :max(1, int(round(hm_h))), :max(1, int(round(hm_w)))]
        return decode_heatmaps(heat, self.names, (max(0, x0), max(0, y0), patch.shape[1], patch.shape[0]),
                               self.card.temperatures.get("heatmap", 1.0))


def mouth_crop(landmarks: dict[str, Landmark], image: NormalizedImage, margin: float = 0.6) -> tuple[float, float, float, float] | None:
    """Square crop around the mouth from the commissures and lips (for the dental keypoint model)."""
    names = [n for n in ("ch_r", "ch_l", "stms", "stmi", "ls", "li", "sto") if n in landmarks]
    if len(names) < 2:
        return None
    pts = np.array([landmarks[n].xy for n in names])
    c = pts.mean(axis=0)
    half = max(float(np.ptp(pts[:, 0])), float(np.ptp(pts[:, 1]))) * (0.5 + margin)
    x0, y0 = max(0.0, c[0] - half), max(0.0, c[1] - half)
    return (x0, y0, min(2 * half, image.width - x0), min(2 * half, image.height - y0))
