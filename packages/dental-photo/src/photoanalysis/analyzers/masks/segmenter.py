"""Semantic segmentation of the mouth crop and IO views (spec 5.1, MVP classes).

Production: DINOv2-B/14 features + a light segmentation head, exported to ONNX; output logits (C, h, w)
over the letterboxed input. Classes come from the model card (`extra.classes`). Until it is trained the
masks come from doctor polygons (`ingest.annotations`).
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

from ...core.types import Mask, NormalizedImage
from ...models.registry import ModelCard, load_onnx_session, preprocess

MVP_CLASSES = ("background", "lip_upper", "lip_lower", "teeth_region", "gingiva", "oral_dark_space", "tongue",
               "retractor", "mirror_edge", "finger", "saliva")


def logits_to_masks(logits: np.ndarray, classes: list[str], out_hw: tuple[int, int], offset_xy: tuple[int, int],
                    image_hw: tuple[int, int], temperature: float = 1.0) -> list[Mask]:
    """Argmax masks (one per non-background class present) pasted into the full normalized image."""
    import cv2

    c, h, w = logits.shape
    z = logits.astype(np.float64) / max(temperature, 1e-6)
    z -= z.max(axis=0, keepdims=True)
    p = np.exp(z)
    p /= p.sum(axis=0, keepdims=True)
    oh, ow = out_hw
    probs = np.stack([cv2.resize(p[i].astype(np.float32), (ow, oh), interpolation=cv2.INTER_LINEAR) for i in range(c)])
    label = probs.argmax(axis=0)
    conf = probs.max(axis=0)
    x0, y0 = offset_xy
    out = []
    for i, name in enumerate(classes[:c]):
        if name == "background":
            continue
        m = label == i
        if not m.any():
            continue
        full = np.zeros(image_hw, bool)
        full[y0:y0 + oh, x0:x0 + ow] = m
        out.append(Mask(f"seg_{name}", name, full, float(conf[m].mean()), source="model"))
    return out


class OnnxSegmenter:
    def __init__(self, card: ModelCard, model_dir: str | Path):
        self.card = card
        self.name, self.version = card.name, card.version
        self.session = load_onnx_session(card, model_dir)
        self.classes = list(card.extra.get("classes", MVP_CLASSES))

    def segment(self, image: NormalizedImage, crop_xywh: tuple[float, float, float, float] | None = None) -> list[Mask]:
        if crop_xywh is None:
            x0, y0, w, h = 0, 0, image.width, image.height
        else:
            x0, y0, w, h = (int(round(v)) for v in crop_xywh)
        patch = image.pixels[y0:y0 + h, x0:x0 + w]
        x = preprocess(patch, self.card)
        logits = self.session.run(None, {self.card.input_name: x})[0][0]
        s = self.card.input_size / max(patch.shape[:2])
        lh = max(1, int(round(logits.shape[1] * patch.shape[0] * s / self.card.input_size)))
        lw = max(1, int(round(logits.shape[2] * patch.shape[1] * s / self.card.input_size)))
        return logits_to_masks(logits[:, :lh, :lw], self.classes, patch.shape[:2], (x0, y0), (image.height, image.width),
                               self.card.temperatures.get("segmentation", 1.0))
