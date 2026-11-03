"""MeshSegNet (Lian et al., IEEE TMI 2020) re-implemented from the paper.

Differences from the reference implementation:
* graph-constrained modules use sparse k-NN adjacency (radius-capped) instead of dense N x N
  matrices, so full 16k-face meshes fit in memory;
* scans of different sizes are concatenated along the point axis (no padding);
* the feature-transform fully connected layers have no BatchNorm (works with batch size 1).

Input per face: 15 features (3 vertex positions, barycentre, normal). Output: logits per face.
"""

from __future__ import annotations

import torch
import torch.nn as nn


def _cbr(cin: int, cout: int) -> nn.Sequential:
    return nn.Sequential(nn.Conv1d(cin, cout, 1, bias=False), nn.BatchNorm1d(cout), nn.ReLU(inplace=True))


def build_adjacency(nbr: torch.Tensor, n: int) -> torch.Tensor:
    """Row-normalised sparse adjacency from padded neighbour indices (-1 = empty)."""
    mask = nbr >= 0
    rows = torch.arange(n, device=nbr.device).unsqueeze(1).expand_as(nbr)[mask]
    cols = nbr[mask]
    deg = mask.sum(1).clamp(min=1).to(torch.float32)
    vals = 1.0 / deg[rows]
    A = torch.sparse_coo_tensor(torch.stack([rows, cols]), vals, (n, n), check_invariants=False)
    return A.coalesce()


def neighbor_mean(A: torch.Tensor, h: torch.Tensor) -> torch.Tensor:
    """h: (1, C, N) -> (1, C, N), mean over each point's neighbourhood (always in fp32)."""
    with torch.autocast(device_type=h.device.type, enabled=False):
        out = torch.sparse.mm(A, h[0].t().float())
    return out.t().unsqueeze(0).to(h.dtype)


def segment_max(h: torch.Tensor, segs: torch.Tensor) -> torch.Tensor:
    """h: (1, C, N) -> (B, C) max over each scan's points."""
    return torch.stack([h[0, :, int(s):int(e)].amax(dim=1) for s, e in segs.tolist()])


def broadcast_segments(g: torch.Tensor, segs: torch.Tensor) -> torch.Tensor:
    """g: (B, C) -> (1, C, N) repeating each scan's vector over its points."""
    parts = [g[b].unsqueeze(1).expand(-1, int(e) - int(s)) for b, (s, e) in enumerate(segs.tolist())]
    return torch.cat(parts, dim=1).unsqueeze(0)


class FeatureTransform(nn.Module):
    """FTM: predicts a k x k transform per scan (PointNet T-Net style), initialised to identity."""

    def __init__(self, k: int = 64):
        super().__init__()
        self.k = k
        self.convs = nn.Sequential(_cbr(k, 64), _cbr(64, 128), _cbr(128, 512))
        self.fc = nn.Sequential(nn.Linear(512, 256), nn.ReLU(inplace=True),
                                nn.Linear(256, 128), nn.ReLU(inplace=True),
                                nn.Linear(128, k * k))
        nn.init.zeros_(self.fc[-1].weight)
        nn.init.zeros_(self.fc[-1].bias)

    def forward(self, h: torch.Tensor, segs: torch.Tensor) -> torch.Tensor:
        g = segment_max(self.convs(h), segs)
        eye = torch.eye(self.k, device=h.device, dtype=g.dtype).unsqueeze(0)
        return self.fc(g).view(-1, self.k, self.k) + eye


class MeshSegNet(nn.Module):
    def __init__(self, in_channels: int = 15, num_classes: int = 17, dropout: float = 0.5):
        super().__init__()
        self.num_classes = num_classes
        self.mlp1 = nn.Sequential(_cbr(in_channels, 64), _cbr(64, 64))
        self.ftm = FeatureTransform(64)
        self.glm1_self = _cbr(64, 32)
        self.glm1_sap = _cbr(64, 32)
        self.glm1_fuse = _cbr(64, 64)
        self.mlp2 = nn.Sequential(_cbr(64, 64), _cbr(64, 128), _cbr(128, 512))
        self.glm2_self = _cbr(512, 128)
        self.glm2_s = _cbr(512, 128)
        self.glm2_l = _cbr(512, 128)
        self.glm2_fuse = _cbr(384, 512)
        self.mlp3_a = nn.Sequential(_cbr(64 + 512 + 512 + 512, 256), _cbr(256, 256), _cbr(256, 128))
        self.mlp3_b = _cbr(128, 128)
        self.drop = nn.Dropout(dropout)
        self.head = nn.Conv1d(128, num_classes, 1)

    def forward(self, x: torch.Tensor, nbr_s: torch.Tensor, nbr_l: torch.Tensor,
                segs: torch.Tensor) -> torch.Tensor:
        """x: (N, 15) concatenated faces of B scans; returns logits (N, num_classes)."""
        n = x.shape[0]
        A_s = build_adjacency(nbr_s, n)
        A_l = build_adjacency(nbr_l, n)
        h = self.mlp1(x.t().unsqueeze(0))
        T = self.ftm(h, segs)
        h_ftm = torch.cat([T[b].transpose(0, 1).to(h.dtype) @ h[0, :, int(s):int(e)]
                           for b, (s, e) in enumerate(segs.tolist())], dim=1).unsqueeze(0)
        g1 = torch.cat([self.glm1_self(h_ftm), self.glm1_sap(neighbor_mean(A_s, h_ftm))], dim=1)
        h = self.glm1_fuse(g1)
        h_mlp2 = self.drop(self.mlp2(h))
        g2 = torch.cat([self.glm2_self(h_mlp2),
                        self.glm2_s(neighbor_mean(A_s, h_mlp2)),
                        self.glm2_l(neighbor_mean(A_l, h_mlp2))], dim=1)
        h_glm2 = self.glm2_fuse(g2)
        glob = broadcast_segments(segment_max(h_glm2, segs), segs)
        h = torch.cat([glob, h_ftm, h_mlp2, h_glm2], dim=1)
        h = self.mlp3_b(self.drop(self.mlp3_a(h)))
        return self.head(h)[0].t()
