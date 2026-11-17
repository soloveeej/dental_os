"""Model cards and verified loading of exported weights (spec 9: models/ and MLflow registry).

A model card (`<model_dir>/model_card.yaml`) records the ONNX file, its SHA-256, licence, input
preprocessing, output names and calibration temperatures. Weights are never downloaded at runtime and
are refused when the hash differs (traceability for the technical file).
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import yaml

IMAGENET_MEAN = (0.485, 0.456, 0.406)
IMAGENET_STD = (0.229, 0.224, 0.225)


class ModelUnavailable(RuntimeError):
    pass


@dataclass
class ModelCard:
    name: str
    version: str
    component: str
    file: str
    sha256: str
    license: str
    input_name: str = "image"
    input_size: int = 448  # multiple of the ViT-B/14 patch size
    mean: tuple[float, float, float] = IMAGENET_MEAN
    std: tuple[float, float, float] = IMAGENET_STD
    temperatures: dict[str, float] = field(default_factory=dict)
    extra: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def load(cls, path: str | Path) -> "ModelCard":
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
        known = {k: data.pop(k) for k in list(data) if k in cls.__dataclass_fields__ and k != "extra"}
        for k in ("mean", "std"):
            if k in known:
                known[k] = tuple(known[k])
        return cls(**known, extra=data)

    def model_version(self, runtime: str = "onnxruntime") -> dict[str, Any]:
        return {"component": self.component, "name": self.name, "version": self.version,
                "weights_sha256": self.sha256, "license": self.license, "runtime": runtime}


def sha256_file(path: str | Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_onnx_session(card: ModelCard, model_dir: str | Path):
    path = Path(model_dir) / card.file
    if not path.exists():
        raise ModelUnavailable(f"weights not found: {path}")
    actual = sha256_file(path)
    if actual != card.sha256:
        raise ModelUnavailable(f"SHA-256 mismatch for {path}: {actual} != {card.sha256}")
    try:
        import onnxruntime as ort  # type: ignore
    except ImportError as exc:  # pragma: no cover
        raise ModelUnavailable("onnxruntime is not installed (extra [onnx])") from exc
    providers = [p for p in ("CUDAExecutionProvider", "CPUExecutionProvider") if p in ort.get_available_providers()]
    return ort.InferenceSession(str(path), providers=providers)


def preprocess(pixels: np.ndarray, card: ModelCard, size: int | None = None) -> np.ndarray:
    """Letterbox to a square of `size`, normalise, NCHW float32."""
    import cv2

    size = size or card.input_size
    h, w = pixels.shape[:2]
    s = size / max(h, w)
    resized = cv2.resize(pixels, (max(1, round(w * s)), max(1, round(h * s))), interpolation=cv2.INTER_AREA)
    canvas = np.zeros((size, size, 3), np.float32)
    canvas[:resized.shape[0], :resized.shape[1]] = resized.astype(np.float32) / 255.0
    canvas = (canvas - np.array(card.mean, np.float32)) / np.array(card.std, np.float32)
    return canvas.transpose(2, 0, 1)[None].astype(np.float32)
