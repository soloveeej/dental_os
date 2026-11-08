"""Model families: the network, how a scan becomes its input, how scans are batched, and the forward call.

``build_model(name, **cfg)`` builds the network from the ``model`` section of a config (or a checkpoint's meta);
``model_io(name, cfg)`` gives the matching sample / collate / forward functions, so training (``train.py``) and
inference (``infer.py``) treat every family alike. MeshSegNet's path is exactly the one it always had.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import partial
from typing import Callable

from .meshsegnet import MeshSegNet
from .point_transformer import PointTransformerSeg, pt_collate, pt_sample

PT_SAMPLE_KEYS = ("levels", "stride", "k", "prior_classes")


def build_model(name: str = "meshsegnet", **kwargs):
    if name == "meshsegnet":
        return MeshSegNet(**{k: v for k, v in kwargs.items() if k in ("in_channels", "num_classes", "dropout")})
    if name == "point_transformer":
        arch = {k: (tuple(v) if isinstance(v, list) else v) for k, v in kwargs.items()
                if k in ("in_channels", "num_classes", "channels", "blocks", "groups", "dropout")}
        return PointTransformerSeg(**arch)
    raise ValueError(f"unknown model {name!r}")


@dataclass
class ModelIO:
    sample: Callable          # (V, F, FeatureConfig, labels=None) -> dict of numpy arrays
    collate: Callable         # list of samples -> dict of tensors ("x", "y", "segs", ...)
    forward: Callable         # (model, batch, device) -> logits (N, classes)


def _msn_forward(model, b, device):
    return model(b["x"].to(device, non_blocking=True), b["nbr_s"].to(device, non_blocking=True),
                 b["nbr_l"].to(device, non_blocking=True), b["segs"])


def _pt_forward(model, b, device):
    return model({k: (v.to(device, non_blocking=True) if hasattr(v, "to") and k != "segs" else v)
                  for k, v in b.items()})


def model_io(name: str = "meshsegnet", cfg: dict | None = None) -> ModelIO:
    from ..dataset import build_sample, collate

    if name == "meshsegnet":
        return ModelIO(build_sample, collate, _msn_forward)
    if name == "point_transformer":
        opts = {k: v for k, v in (cfg or {}).items() if k in PT_SAMPLE_KEYS}
        return ModelIO(partial(pt_sample, **opts), pt_collate, _pt_forward)
    raise ValueError(f"unknown model {name!r}")


__all__ = ["MeshSegNet", "PointTransformerSeg", "build_model", "model_io", "ModelIO"]
