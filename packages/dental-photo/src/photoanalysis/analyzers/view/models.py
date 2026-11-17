"""View, rotation, visible side and mirror-artifact predictors (spec 4.2).

Production: DINOv2 ViT-B/14 + MLP heads exported to ONNX (`OnnxViewModel`), temperature-scaled
(target ECE <= 0.05). Until the heads are trained (stage 2, needs annotated photos), the pipeline runs on
the doctor's confirmation of the view (`DoctorViewProvider`) - spec 3.3 step 3 requires that
confirmation anyway.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import numpy as np

from ...core.types import NormalizedImage, ViewPrediction
from ...models.registry import ModelCard, load_onnx_session, preprocess

VIEW_CLASSES = ("eo_frontal_rest", "eo_frontal_lips_apart", "eo_frontal_smile", "eo_smile_closeup", "eo_oblique_smile",
                "eo_profile_rest", "eo_profile_smile", "io_frontal_occlusion", "io_frontal_open", "io_buccal",
                "io_occlusal", "io_overjet", "other_dental", "non_dental")
ROTATIONS = (0, 90, 180, 270)
SIDES = ("right", "left", "none")


class ViewModel(Protocol):
    name: str
    version: str

    def predict(self, image: NormalizedImage) -> ViewPrediction: ...


@dataclass
class DoctorView:
    view_type: str
    side: str = "none"
    arch: str = "none"
    rotation_deg: int = 0
    source: str = "doctor"   # who named it: "doctor", or "assistant" at upload (waits for the doctor, audit P1-13)


class DoctorViewProvider:
    """Views confirmed by the doctor at upload (source = doctor, confidence 1)."""

    name = "doctor_view"
    version = "1.0.0"

    def __init__(self, views: dict[str, DoctorView]):
        self.views = views

    def predict(self, image: NormalizedImage) -> ViewPrediction:
        v = self.views.get(image.image_id)
        if v is None:
            return ViewPrediction("unknown", 0.0, source="model", visible_side="undetermined")
        return ViewPrediction(v.view_type, 1.0, source="doctor", rotation_deg=v.rotation_deg,
                              rotation_source="doctor" if v.rotation_deg else "none",
                              visible_side=v.side, side_confidence=1.0, arch=v.arch)


def _softmax(z: np.ndarray, temperature: float = 1.0) -> np.ndarray:
    z = np.asarray(z, float) / max(temperature, 1e-6)
    z = z - z.max()
    e = np.exp(z)
    return e / e.sum()


class OnnxViewModel:
    """ONNX graph with outputs view_logits(14), rotation_logits(4), side_logits(3), mirror_logit(1),
    arch_logits(3: upper, lower, none). Shapes and temperatures come from the model card."""

    def __init__(self, card: ModelCard, model_dir: str | Path):
        self.card = card
        self.name, self.version = card.name, card.version
        self.session = load_onnx_session(card, model_dir)

    def predict(self, image: NormalizedImage) -> ViewPrediction:
        x = preprocess(image.pixels, self.card)
        outs = dict(zip([o.name for o in self.session.get_outputs()], self.session.run(None, {self.card.input_name: x})))
        t = self.card.temperatures
        pv = _softmax(outs["view_logits"][0], t.get("view", 1.0))
        pr = _softmax(outs["rotation_logits"][0], t.get("rotation", 1.0))
        ps = _softmax(outs["side_logits"][0], t.get("side", 1.0))
        pa = _softmax(outs["arch_logits"][0], t.get("arch", 1.0)) if "arch_logits" in outs else np.array([0, 0, 1.0])
        k = int(np.argmax(pv))
        mirror_logit = float(np.asarray(outs.get("mirror_logit", [[0.0]])).ravel()[0]) / t.get("mirror", 1.0)
        return ViewPrediction(
            view_type=VIEW_CLASSES[k], confidence=float(pv[k]), source="model",
            probs={c: float(p) for c, p in zip(VIEW_CLASSES, pv)},
            rotation_deg=ROTATIONS[int(np.argmax(pr))], rotation_confidence=float(pr.max()), rotation_source="model",
            visible_side=SIDES[int(np.argmax(ps))], side_confidence=float(ps.max()),
            arch=("upper", "lower", "none")[int(np.argmax(pa))],
            mirror_artifacts_llr=mirror_logit,  # a calibrated logit is the LLR under equal priors
        )
