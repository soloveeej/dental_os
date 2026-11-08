"""Point transformer segmentation network (dental-seg Phase 2, candidate B).

Written from the papers - Zhao, Jiang, Jia, Torr, Koltun, "Point Transformer", ICCV 2021 (vector self-attention
with a subtraction relation and a learned relative-position encoding, a U-Net of transition-down / transition-up
stages) and Wu et al., "Point Transformer V2", NeurIPS 2022 (grouped vector attention, which shares the attention
weights inside channel groups to save memory). No code of either implementation is copied or used.

Differences from the papers, for meshes and for plain PyTorch:

* the points are the face barycentres of the decimated mesh and the per-point input is MeshSegNet's 15 face
  features (vertex positions, barycentre, normal), so the rest of the pipeline is unchanged;
* the hierarchy (sub-sampled points per level, k nearest neighbours inside a level, pooling neighbours of a coarser
  point in the finer level, three interpolation neighbours of a finer point in the coarser level) is computed in the
  data loader with a k-d tree (``pt_sample``), not by CUDA kernels; sub-sampling is on a voxel grid sized to keep
  1 / stride of the points (farthest-point sampling in the paper);
* scans of a batch are concatenated along the point axis (as for MeshSegNet), each level's indices offset.

``forward(batch)`` takes the collated dict (``pt_collate``) and returns logits per level-0 point (= face).
"""

from __future__ import annotations

import math

import numpy as np
import torch
import torch.nn as nn
from scipy.spatial import cKDTree

from ..fdi import IGNORE


# ----------------------------------------------------------------------------------------------- hierarchy (CPU)
def grid_subsample(P: np.ndarray, n_target: int, iters: int = 18) -> np.ndarray:
    """Indices of about ``n_target`` points, one per occupied voxel; the voxel size is found by bisection."""
    n = len(P)
    if n_target >= n:
        return np.arange(n)
    lo, hi = 1e-6, float(np.ptp(P, axis=0).max()) + 1e-6
    best = None
    for _ in range(iters):
        v = math.sqrt(lo * hi)
        key = np.floor((P - P.min(0)) / v).astype(np.int64)
        _, first = np.unique(key, axis=0, return_index=True)
        m = len(first)
        if best is None or abs(m - n_target) < abs(len(best) - n_target):
            best = first
        if m > n_target:
            lo = v
        else:
            hi = v
        if abs(m - n_target) <= max(1, n_target // 50):
            break
    return np.sort(best)


def _knn(src: np.ndarray, dst: np.ndarray, k: int) -> np.ndarray:
    """For every point of ``dst``: indices of its k nearest points of ``src`` (fewer points: repeated)."""
    k_eff = min(k, len(src))
    _, idx = cKDTree(src).query(dst, k=k_eff)
    idx = np.asarray(idx, dtype=np.int64).reshape(len(dst), k_eff)
    if k_eff < k:
        idx = np.concatenate([idx, np.repeat(idx[:, :1], k - k_eff, axis=1)], axis=1)
    return idx


def decode_prior(labels, prior_classes: int):
    """Combined per-face labels of a crop (dental-seg candidate A): target + 2 * prior, IGNORE kept.
    -> (target 0/1 or IGNORE, one-hot prior (n, prior_classes))."""
    y = np.asarray(labels, dtype=np.int64)
    ok = y >= 0
    if (y[ok] >= 2 * prior_classes).any():
        raise ValueError("combined crop labels out of range: was the crop mirrored or relabelled?")
    target = np.where(ok, y % 2, IGNORE)
    prior = np.zeros((len(y), prior_classes), np.float32)
    prior[np.flatnonzero(ok), (y[ok] // 2)] = 1.0
    return target, prior


def pt_sample(V, F, fc, labels=None, levels: int = 5, stride: int = 4, k: int = 16, prior_classes: int = 0, **_):
    """Face features and the multi-level neighbourhoods of one scan (numpy; collated by ``pt_collate``). With
    ``prior_classes``, ``labels`` are combined crop labels and the prior one-hot joins the input features."""
    from ..dataset import face_features

    x, bary = face_features(np.asarray(V, dtype=np.float64), np.asarray(F, dtype=np.int64), fc.coord_scale_mm)
    if prior_classes:
        if labels is None:
            raise ValueError("a crop sample needs its prior (combined labels)")
        labels, prior = decode_prior(labels, prior_classes)
        x = np.concatenate([x, prior], axis=1)
    P = [bary.astype(np.float64)]
    for _ in range(1, levels):
        if len(P[-1]) <= k:
            break
        sel = grid_subsample(P[-1], max(k, int(math.ceil(len(P[-1]) / stride))))
        P.append(P[-1][sel])
    s = {"x": x, "n_levels": len(P)}
    for lvl, p in enumerate(P):
        s[f"p{lvl}"] = (p / fc.coord_scale_mm).astype(np.float32)
        s[f"knn{lvl}"] = _knn(p, p, k)
        if lvl + 1 < len(P):
            s[f"down{lvl}"] = _knn(p, P[lvl + 1], k)                    # level-l points pooled into level l+1
            d, idx = cKDTree(P[lvl + 1]).query(p, k=min(3, len(P[lvl + 1])))
            d, idx = np.asarray(d).reshape(len(p), -1), np.asarray(idx).reshape(len(p), -1)
            w = 1.0 / np.maximum(d, 1e-8)
            s[f"up{lvl}"] = idx.astype(np.int64)
            s[f"upw{lvl}"] = (w / w.sum(1, keepdims=True)).astype(np.float32)
    if labels is not None:
        s["y"] = np.asarray(labels, dtype=np.int64)
    return s


def pt_collate(batch):
    """Concatenate scans level by level; every index is offset by the scan's start in its level."""
    L = min(b["n_levels"] for b in batch)
    out = {"n_levels": L, "names": [b.get("name", "") for b in batch]}
    offs = [[0] * len(batch) for _ in range(L)]
    for lvl in range(L):
        o = 0
        for i, b in enumerate(batch):
            offs[lvl][i] = o
            o += len(b[f"p{lvl}"])
    out["x"] = torch.from_numpy(np.concatenate([b["x"] for b in batch]))
    out["y"] = torch.from_numpy(np.concatenate([b["y"] if "y" in b else np.full(len(b["x"]), IGNORE, np.int64)
                                                for b in batch]))
    segs, o = [], 0
    for b in batch:
        segs.append((o, o + len(b["x"])))
        o += len(b["x"])
    out["segs"] = torch.tensor(segs, dtype=torch.long)
    for lvl in range(L):
        out[f"p{lvl}"] = torch.from_numpy(np.concatenate([b[f"p{lvl}"] for b in batch]))
        out[f"knn{lvl}"] = torch.from_numpy(np.concatenate([b[f"knn{lvl}"] + offs[lvl][i] for i, b in enumerate(batch)]))
        if lvl + 1 < L:
            out[f"down{lvl}"] = torch.from_numpy(np.concatenate([b[f"down{lvl}"] + offs[lvl][i] for i, b in enumerate(batch)]))
            out[f"up{lvl}"] = torch.from_numpy(np.concatenate([b[f"up{lvl}"] + offs[lvl + 1][i] for i, b in enumerate(batch)]))
            out[f"upw{lvl}"] = torch.from_numpy(np.concatenate([b[f"upw{lvl}"] for b in batch]))
    return out


# ----------------------------------------------------------------------------------------------- network
def _bn_relu(c):
    return nn.Sequential(nn.BatchNorm1d(c), nn.ReLU(inplace=True))


class GroupedVectorAttention(nn.Module):
    """y_i = sum_j softmax_j(w(k_j - q_i + d_ij)) * (v_j + d_ij), d_ij = pos(p_j - p_i); weights per channel group."""

    def __init__(self, c: int, groups: int):
        super().__init__()
        assert c % groups == 0
        self.c, self.g = c, groups
        self.q, self.k, self.v = nn.Linear(c, c), nn.Linear(c, c), nn.Linear(c, c)
        self.pos = nn.Sequential(nn.Linear(3, c), nn.ReLU(inplace=True), nn.Linear(c, c))
        self.attn = nn.Sequential(nn.Linear(c, groups), nn.ReLU(inplace=True), nn.Linear(groups, groups))

    def forward(self, x, p, knn):
        n, k = knn.shape
        q, kk, v = self.q(x), self.k(x), self.v(x)
        rel = p[knn] - p[:, None, :]                                    # (n, k, 3)
        d = self.pos(rel)                                               # (n, k, c)
        w = self.attn(kk[knn] - q[:, None, :] + d).softmax(dim=1)       # (n, k, g)
        val = (v[knn] + d).view(n, k, self.g, self.c // self.g)
        return (val * w.unsqueeze(-1)).sum(1).reshape(n, self.c)


class PTBlock(nn.Module):
    def __init__(self, c: int, groups: int):
        super().__init__()
        self.fc1, self.bn1 = nn.Linear(c, c, bias=False), _bn_relu(c)
        self.attn, self.bn2 = GroupedVectorAttention(c, groups), _bn_relu(c)
        self.fc3, self.bn3 = nn.Linear(c, c, bias=False), nn.BatchNorm1d(c)

    def forward(self, x, p, knn):
        h = self.bn1(self.fc1(x))
        h = self.bn2(self.attn(h, p, knn))
        h = self.bn3(self.fc3(h))
        return torch.relu(h + x)


class TransitionDown(nn.Module):
    """Coarse point i: max over its k neighbours j in the finer level of MLP([p_j - p_i, x_j])."""

    def __init__(self, cin: int, cout: int):
        super().__init__()
        self.mlp = nn.Linear(cin + 3, cout, bias=False)
        self.bn = _bn_relu(cout)

    def forward(self, x_fine, p_fine, p_coarse, down):
        n, k = down.shape
        rel = p_fine[down] - p_coarse[:, None, :]
        h = self.mlp(torch.cat([rel, x_fine[down]], dim=-1))           # (n, k, cout)
        h = self.bn(h.view(n * k, -1)).view(n, k, -1)
        return h.max(dim=1).values


class TransitionUp(nn.Module):
    """Fine point: its own (skip) features plus the coarse features interpolated from its three nearest coarse points."""

    def __init__(self, c_coarse: int, c_fine: int):
        super().__init__()
        self.coarse = nn.Sequential(nn.Linear(c_coarse, c_fine, bias=False), _bn_relu(c_fine))
        self.fine = nn.Sequential(nn.Linear(c_fine, c_fine, bias=False), _bn_relu(c_fine))

    def forward(self, x_coarse, x_fine, up, upw):
        hc = self.coarse(x_coarse)
        return self.fine(x_fine) + (hc[up] * upw.unsqueeze(-1)).sum(1)


class PointTransformerSeg(nn.Module):
    def __init__(self, in_channels: int = 15, num_classes: int = 17, channels=(32, 64, 128, 256, 512),
                 blocks=(1, 2, 2, 2, 1), groups=(4, 8, 8, 16, 16), dropout: float = 0.0, **_):
        super().__init__()
        self.num_classes = num_classes
        self.levels = len(channels)
        self.stem = nn.Sequential(nn.Linear(in_channels, channels[0], bias=False), _bn_relu(channels[0]))
        self.enc = nn.ModuleList()
        self.down = nn.ModuleList()
        for lvl, (c, nb, g) in enumerate(zip(channels, blocks, groups)):
            if lvl:
                self.down.append(TransitionDown(channels[lvl - 1], c))
            self.enc.append(nn.ModuleList([PTBlock(c, g) for _ in range(nb)]))
        self.up = nn.ModuleList([TransitionUp(channels[lvl + 1], channels[lvl]) for lvl in range(self.levels - 1)])
        self.dec = nn.ModuleList([PTBlock(channels[lvl], groups[lvl]) for lvl in range(self.levels - 1)])
        self.head = nn.Sequential(nn.Linear(channels[0], channels[0]), _bn_relu(channels[0]), nn.Dropout(dropout),
                                  nn.Linear(channels[0], num_classes))

    def forward(self, b: dict) -> torch.Tensor:
        L = min(self.levels, int(b["n_levels"]))
        x = self.stem(b["x"])
        feats = []
        for lvl in range(L):
            if lvl:
                x = self.down[lvl - 1](x, b[f"p{lvl - 1}"], b[f"p{lvl}"], b[f"down{lvl - 1}"])
            for blk in self.enc[lvl]:
                x = blk(x, b[f"p{lvl}"], b[f"knn{lvl}"])
            feats.append(x)
        for lvl in range(L - 2, -1, -1):
            x = self.up[lvl](x, feats[lvl], b[f"up{lvl}"], b[f"upw{lvl}"])
            x = self.dec[lvl](x, b[f"p{lvl}"], b[f"knn{lvl}"])
        return self.head(x)
