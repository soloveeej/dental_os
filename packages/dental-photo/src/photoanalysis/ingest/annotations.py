"""Doctor annotations: CVAT for images 1.1 XML and the module's JSON format.

They feed landmarks, semantic masks, views and parity confirmations into the same pipeline as the
models (source = "doctor"). This is how the deterministic part of the module is validated before any
model is trained, and how doctor corrections enter a re-analysis.

Frame and names (spec 12.2): annotate the normalised image AFTER the view rotation and, for a photo the
doctor marked as mirrored, after the flip back - the CVAT task is created from exactly that image. Names
and sides are always anatomical (the patient's right), never "the point on the image left".

JSON format (coordinates in pixels of that image):
{
  "images": {
    "<file name>": {
      "view": {"view_type": "eo_frontal_smile", "side": "none", "arch": "none", "rotation_deg": 0},
      "parity": "direct",                         # optional doctor confirmation
      "landmarks": {"pu_r": [x, y], "um_inc": [x, y, {"sigma_px": 1.5, "visibility": "visible"}]},
      "polygons": [{"class": "lip_lower", "points": [[x, y], ...]}]
    }
  }
}
CVAT: <points label="name" points="x,y"/>, <polygon label="class" points="x1,y1;x2,y2;..."/>, tags
"view:<view_type>", "side:<right|left>", "arch:<upper|lower>", "parity:<direct|mirrored>".
"""
from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from ..analyzers.view.models import DoctorView
from ..core.types import Landmark, Mask

SEGMENT_CLASSES = {"tooth", "teeth_region", "prosthesis", "gingiva", "lip_upper", "lip_lower", "oral_dark_space",
                   "tongue", "retractor", "mirror_edge", "finger", "saliva", "appliance"}


@dataclass
class ImageAnnotation:
    view: DoctorView | None = None
    parity: str | None = None
    landmarks: dict[str, tuple[float, float, dict]] = field(default_factory=dict)
    polygons: list[tuple[str, np.ndarray]] = field(default_factory=list)

    def to_landmarks(self, default_sigma: float = 1.5, transform: np.ndarray | None = None) -> dict[str, Landmark]:
        out = {}
        for name, (x, y, meta) in self.landmarks.items():
            if transform is not None:
                x, y = (transform @ np.array([x, y, 1.0]))[:2]
            out[name] = Landmark(name, float(x), float(y), confidence=1.0,
                                 sigma_px=float(meta.get("sigma_px", default_sigma)),
                                 visibility=meta.get("visibility", "visible"), source="doctor")
        return out

    def to_masks(self, height: int, width: int, transform: np.ndarray | None = None) -> list[Mask]:
        import cv2

        merged: dict[str, np.ndarray] = {}
        for cls, pts in self.polygons:
            if cls not in SEGMENT_CLASSES:
                raise ValueError(f"unknown segment class {cls}")
            p = pts if transform is None else (np.c_[pts, np.ones(len(pts))] @ transform.T)[:, :2]
            m = merged.setdefault(cls, np.zeros((height, width), np.uint8))
            cv2.fillPoly(m, [np.round(p).astype(np.int32)], 1)
        return [Mask(f"seg_{cls}", cls, m.astype(bool), 1.0, source="doctor") for cls, m in merged.items()]


def load_annotations(path: str | Path) -> dict[str, ImageAnnotation]:
    path = Path(path)
    if path.suffix.lower() == ".json":
        return _load_json(json.loads(path.read_text(encoding="utf-8")))
    if path.suffix.lower() == ".xml":
        return _load_cvat(ET.parse(path).getroot())
    raise ValueError(f"unsupported annotation file: {path}")


def _load_json(data: dict) -> dict[str, ImageAnnotation]:
    out = {}
    for fname, rec in data.get("images", {}).items():
        ann = ImageAnnotation()
        if "view" in rec:
            v = rec["view"]
            ann.view = DoctorView(v["view_type"], v.get("side", "none"), v.get("arch", "none"), int(v.get("rotation_deg", 0)))
        ann.parity = rec.get("parity")
        for name, val in rec.get("landmarks", {}).items():
            meta = val[2] if len(val) > 2 else {}
            ann.landmarks[name] = (float(val[0]), float(val[1]), meta)
        for poly in rec.get("polygons", []):
            ann.polygons.append((poly["class"], np.asarray(poly["points"], float)))
        out[fname] = ann
    return out


def _load_cvat(root: ET.Element) -> dict[str, ImageAnnotation]:
    out = {}
    for img in root.iter("image"):
        ann = ImageAnnotation()
        tags = {}
        for tag in img.iter("tag"):
            key, _, val = tag.get("label", "").partition(":")
            tags[key] = val
        if "view" in tags:
            ann.view = DoctorView(tags["view"], tags.get("side", "none"), tags.get("arch", "none"),
                                  int(tags.get("rotation", 0) or 0))
        ann.parity = tags.get("parity")
        for pts in img.iter("points"):
            x, y = (float(v) for v in pts.get("points", "").split(";")[0].split(","))
            meta = {a.get("name"): a.text for a in pts.iter("attribute")}
            if "sigma_px" in meta:
                meta["sigma_px"] = float(meta["sigma_px"])
            if pts.get("occluded") == "1":
                meta.setdefault("visibility", "occluded")
            ann.landmarks[pts.get("label")] = (x, y, meta)
        for poly in img.iter("polygon"):
            arr = np.array([[float(c) for c in p.split(",")] for p in poly.get("points", "").split(";") if p])
            ann.polygons.append((poly.get("label"), arr))
        out[img.get("name")] = ann
    return out
