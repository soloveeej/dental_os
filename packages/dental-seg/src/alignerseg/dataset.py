"""Training dataset: prepared scans -> per-face features + neighbour graphs (+ augmentation)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from .fdi import IGNORE
from .preprocess import load_prepared


@dataclass
class FeatureConfig:
    coord_scale_mm: float = 20.0
    radius_small_mm: float = 1.5
    radius_large_mm: float = 3.0
    k_small: int = 32
    k_large: int = 96


@dataclass
class AugmentConfig:
    rotate_deg: float = 15.0
    scale: float = 0.10
    translate_mm: float = 2.0
    jitter_mm: float = 0.03
    crop_prob: float = 0.3
    crop_radius_mm: tuple = (4.0, 8.0)
    max_crop_frac: float = 0.2
    mirror_prob: float = 0.0  # left-right mirror with the side classes swapped (1..8 <-> 9..16)
    rotate_z_deg: float = 0.0  # extra rotation about the occlusal axis (dental-seg D-44: frames that miss the midline)


def face_features(V: np.ndarray, F: np.ndarray, scale: float):
    """15 values per face, as in MeshSegNet: 3 vertex positions, barycentre, unit normal."""
    tri = V[F].astype(np.float64)
    bary = tri.mean(1)
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    feats = np.concatenate([tri.reshape(-1, 9) / scale, bary / scale, n], axis=1)
    return feats.astype(np.float32), bary


def neighbor_index(points: np.ndarray, radius: float, k: int) -> np.ndarray:
    """k nearest neighbours within ``radius`` (self included); -1 pads missing slots."""
    k = min(k, len(points))
    tree = cKDTree(points)
    d, idx = tree.query(points, k=k, distance_upper_bound=radius)
    idx = idx.reshape(len(points), -1).astype(np.int64)
    idx[~np.isfinite(d.reshape(len(points), -1))] = -1
    return idx


def build_sample(V: np.ndarray, F: np.ndarray, fc: FeatureConfig, labels: np.ndarray | None = None):
    feats, bary = face_features(V, F, fc.coord_scale_mm)
    sample = {
        "x": feats,
        "nbr_s": neighbor_index(bary, fc.radius_small_mm, fc.k_small),
        "nbr_l": neighbor_index(bary, fc.radius_large_mm, fc.k_large),
    }
    if labels is not None:
        sample["y"] = labels.astype(np.int64)
    return sample


def _random_rotation(rng: np.random.Generator, max_deg: float) -> np.ndarray:
    axis = rng.normal(size=3)
    axis /= np.linalg.norm(axis)
    ang = np.deg2rad(rng.uniform(-max_deg, max_deg))
    k = np.array([[0, -axis[2], axis[1]], [axis[2], 0, -axis[0]], [-axis[1], axis[0], 0]])
    return np.eye(3) + np.sin(ang) * k + (1 - np.cos(ang)) * (k @ k)


def mirror_x(V, F, y):
    """Mirror image across the sagittal plane: x -> -x, faces re-wound so that normals keep
    pointing outwards, and positional classes moved to the other side (fdi.py: 1..8 on +x)."""
    V = V * np.array([-1.0, 1.0, 1.0])
    F = F[:, [0, 2, 1]]
    y = np.asarray(y).copy()
    plus, minus = (y >= 1) & (y <= 8), (y >= 9) & (y <= 16)
    y[plus] += 8
    y[minus] -= 8
    return V, F, y


def augment(V, F, y, ac: AugmentConfig, rng: np.random.Generator):
    V = V.astype(np.float64)
    if ac.mirror_prob > 0 and rng.random() < ac.mirror_prob:
        V, F, y = mirror_x(V, F, y)
    if ac.crop_prob > 0 and rng.random() < ac.crop_prob:
        bary = V[F].mean(1)
        keep = np.ones(len(F), bool)
        for _ in range(int(rng.integers(1, 3))):
            c = bary[rng.integers(len(F))]
            r = rng.uniform(*ac.crop_radius_mm)
            keep &= np.linalg.norm(bary - c, axis=1) > r
        if keep.mean() >= 1.0 - ac.max_crop_frac:
            F, y = F[keep], y[keep]
    if ac.rotate_z_deg > 0:
        a = np.deg2rad(rng.uniform(-ac.rotate_z_deg, ac.rotate_z_deg))
        c, s_ = np.cos(a), np.sin(a)
        V = V @ np.array([[c, -s_, 0.0], [s_, c, 0.0], [0.0, 0.0, 1.0]]).T
    V = V @ _random_rotation(rng, ac.rotate_deg).T
    V = V * (1.0 + rng.uniform(-ac.scale, ac.scale))
    V = V + rng.uniform(-ac.translate_mm, ac.translate_mm, 3)
    V = V + np.clip(rng.normal(0, ac.jitter_mm, V.shape), -3 * ac.jitter_mm, 3 * ac.jitter_mm)
    return V, F, y


class PreparedScans:
    """torch-style map dataset over prepared ``.npz`` scans (no torch import needed here)."""

    def __init__(self, files, fc: FeatureConfig, ac: AugmentConfig | None = None,
                 max_faces: int | None = None, seed: int = 0, sample_fn=None):
        self.sample_fn = sample_fn or build_sample     # the model family's input (models.model_io)
        self.files = [Path(f) for f in files]
        self.fc, self.ac = fc, ac
        self.max_faces = max_faces
        self.seed = seed
        self.epoch = 0

    def __len__(self):
        return len(self.files)

    def set_epoch(self, epoch: int):
        self.epoch = epoch

    def __getitem__(self, i):
        d = load_prepared(self.files[i])
        V, F = d["vertices"].astype(np.float64), d["faces"].astype(np.int64)
        y = d["labels"].astype(np.int64) if "labels" in d else np.full(len(F), IGNORE)
        rng = np.random.default_rng([self.seed, self.epoch, i, int(np.random.randint(1 << 30))])
        if self.ac is not None:
            V, F, y = augment(V, F, y, self.ac, rng)
        if self.max_faces and len(F) > self.max_faces:
            sel = np.sort(rng.choice(len(F), self.max_faces, replace=False))
            F, y = F[sel], y[sel]
        s = self.sample_fn(V, F, self.fc, y)
        s["name"] = d["name"]
        return s


def collate(batch):
    """Concatenate variable-size scans; neighbour indices are offset per scan."""
    import torch

    xs, ys, ns, nl, segs, names = [], [], [], [], [], []
    off = 0
    for b in batch:
        n = len(b["x"])
        xs.append(b["x"])
        ys.append(b["y"] if "y" in b else np.full(n, IGNORE, dtype=np.int64))   # inference: no labels
        ns.append(np.where(b["nbr_s"] >= 0, b["nbr_s"] + off, -1))
        nl.append(np.where(b["nbr_l"] >= 0, b["nbr_l"] + off, -1))
        segs.append((off, off + n))
        names.append(b.get("name", ""))
        off += n
    return {
        "x": torch.from_numpy(np.concatenate(xs)),
        "y": torch.from_numpy(np.concatenate(ys)),
        "nbr_s": torch.from_numpy(np.concatenate(ns)),
        "nbr_l": torch.from_numpy(np.concatenate(nl)),
        "segs": torch.tensor(segs, dtype=torch.long),
        "names": names,
    }
