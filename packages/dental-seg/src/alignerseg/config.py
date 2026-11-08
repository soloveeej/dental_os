"""YAML experiment configuration with dotted command-line overrides (train.epochs=50)."""

from __future__ import annotations

import copy
from pathlib import Path

import yaml

DEFAULTS = {
    "experiment": "meshsegnet",
    "data": {
        "processed_dirs": [],      # folders produced by `alignerseg preprocess`
        "split_file": None,        # JSON {"train": [...], "val": [...], "test": [...]}
        "train_subsets": ["train"],
        "val_subset": "val",
        "target_faces": 16000,     # must match the preprocessing (stored in checkpoints)
        "max_faces": None,         # random face subsampling during training (memory cap)
    },
    "features": {
        "coord_scale_mm": 20.0,
        "radius_small_mm": 1.5,
        "radius_large_mm": 3.0,
        "k_small": 32,
        "k_large": 96,
    },
    "augment": {
        "rotate_deg": 15.0,
        "scale": 0.10,
        "translate_mm": 2.0,
        "jitter_mm": 0.03,
        "crop_prob": 0.3,
        "crop_radius_mm": [4.0, 8.0],
        "max_crop_frac": 0.2,
        "mirror_prob": 0.0,
        "rotate_z_deg": 0.0,
    },
    "model": {"name": "meshsegnet", "dropout": 0.5},
    "train": {
        "epochs": 100,
        "batch_size": 4,
        "lr": 1.0e-3,
        "min_lr": 1.0e-5,
        "weight_decay": 1.0e-4,
        "warmup_epochs": 2,
        "dice_weight": 1.0,
        "grad_clip": 5.0,
        "num_workers": 6,
        "amp": "bf16",             # none | bf16 | fp16 (ignored on CPU)
        "seed": 42,
        "out_dir": "runs/meshsegnet",
        "log_every": 20,
        "val_every": 1,
        "save_every": 0,           # also keep epoch_XXX.pt every N epochs (0 = off)
        "max_minutes": None,       # hard stop after this much training time (resumable)
        "time_budget_minutes": None,  # shrink the epoch count (and LR schedule) to fit this time
        "init_checkpoint": None,   # start from pretrained weights (fine-tuning)
        "device": "auto",
    },
    "logging": {"wandb": False, "wandb_project": "aligner-seg", "wandb_entity": None},
}


def _merge(base: dict, upd: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (upd or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def _parse_value(text: str):
    try:
        return yaml.safe_load(text)
    except yaml.YAMLError:
        return text


def load_config(path: str | Path | None = None, overrides: list[str] | None = None) -> dict:
    cfg = copy.deepcopy(DEFAULTS)
    if path:
        with open(path) as fh:
            cfg = _merge(cfg, yaml.safe_load(fh) or {})
    for item in overrides or []:
        if "=" not in item:
            raise ValueError(f"override must look like key.sub=value, got {item!r}")
        key, val = item.split("=", 1)
        node = cfg
        parts = key.split(".")
        for p in parts[:-1]:
            node = node.setdefault(p, {})
        node[parts[-1]] = _parse_value(val)
    return cfg


def save_config(cfg: dict, path) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as fh:
        yaml.safe_dump(cfg, fh, sort_keys=False, allow_unicode=True)
