"""SYNTHETIC whole-head volumes for the joint localizer (no patient data).

A head-shaped ellipsoid with a brain, a nose (front-back asymmetry), a jaw and two condyles
(bright marrow in a dark cortical rim) at known LPS positions; a "subject" is the same head
moved by a known affine, with another intensity scale and noise.
"""

from __future__ import annotations

import math

import numpy as np

FOV_MM = (180.0, 220.0, 180.0)               # x (R->L), y (A->P), z (I->S)
CONDYLES = {"R": np.array([-50.0, 8.0, -30.0]), "L": np.array([50.0, 8.0, -30.0])}


def _grid(step: float) -> tuple[tuple[int, int, int], np.ndarray]:
    shape = tuple(int(round(f / step)) for f in FOV_MM)
    a = np.eye(4)
    a[:3, :3] *= step
    a[:3, 3] = [-(n - 1) * step / 2 for n in shape]
    return shape, a


def _coords(aff: np.ndarray, shape) -> np.ndarray:
    ii, jj, kk = np.meshgrid(*(np.arange(n) for n in shape), indexing="ij")
    ijk = np.stack([ii, jj, kk], axis=-1).astype(float)
    return ijk @ aff[:3, :3].T + aff[:3, 3]


def synthetic_head(seed: int = 7, step: float = 3.0) -> tuple[np.ndarray, np.ndarray, dict[str, np.ndarray]]:
    shape, aff = _grid(step)
    p = _coords(aff, shape)
    x, y, z = p[..., 0], p[..., 1], p[..., 2]
    vol = np.zeros(shape, dtype=np.float32)
    head = (x / 75) ** 2 + (y / 95) ** 2 + (z / 85) ** 2 <= 1
    vol[head] = 60
    brain = (x / 60) ** 2 + ((y - 5) / 75) ** 2 + ((z - 20) / 55) ** 2 <= 1
    vol[brain] = 110
    nose = ((x / 12) ** 2 + ((y + 95) / 14) ** 2 + ((z + 5) / 20) ** 2) <= 1
    vol[nose] = 80
    jaw = ((np.abs(x) - 42) / 8) ** 2 + ((y + 10) / 30) ** 2 + ((z + 60) / 12) ** 2 <= 1
    vol[jaw] = 20
    for c in CONDYLES.values():
        d = np.sqrt(((p - c) ** 2).sum(axis=-1))
        vol[d <= 9.0] = 10                    # cortical rim
        vol[d <= 6.5] = 190                   # marrow
    rng = np.random.default_rng(seed)
    for _ in range(25):                       # fixed texture so that the registration has structure
        c = rng.uniform([-50, -60, -10], [50, 60, 60])
        d = np.sqrt(((p - c) ** 2).sum(axis=-1))
        vol[(d <= rng.uniform(4, 9)) & brain] = rng.uniform(70, 150)
    return vol, aff, {k: v.copy() for k, v in CONDYLES.items()}


def _rotation(angles_deg) -> np.ndarray:
    ax, ay, az = (math.radians(a) for a in angles_deg)
    rx = np.array([[1, 0, 0], [0, math.cos(ax), -math.sin(ax)], [0, math.sin(ax), math.cos(ax)]])
    ry = np.array([[math.cos(ay), 0, math.sin(ay)], [0, 1, 0], [-math.sin(ay), 0, math.cos(ay)]])
    rz = np.array([[math.cos(az), -math.sin(az), 0], [math.sin(az), math.cos(az), 0], [0, 0, 1]])
    return rz @ ry @ rx


def moved_head(tpl: np.ndarray, taff: np.ndarray, centers: dict[str, np.ndarray], *, angles_deg=(0, 0, 0),
               shift=(0, 0, 0), scale=1.0, noise=4.0, gain=1.7, seed=11, crop_x: tuple[int, int] | None = None):
    """The template head moved by q = A p + t (A = scale x rotation): sampled on the template grid
    (optionally cropped along x), with another intensity scale and noise. Returns the volume,
    its LPS affine and the true joint centres in it."""
    a = scale * _rotation(angles_deg)
    t = np.asarray(shift, dtype=float)
    shape = tpl.shape
    aff = taff.copy()
    if crop_x is not None:
        lo, hi = crop_x
        aff[:3, 3] = aff[:3, :3] @ np.array([lo, 0, 0]) + aff[:3, 3]
        shape = (hi - lo, shape[1], shape[2])
    q = _coords(aff, shape)
    p = (q - t) @ np.linalg.inv(a).T                 # where each subject voxel comes from
    ijk = (p - taff[:3, 3]) @ np.linalg.inv(taff[:3, :3]).T
    idx = np.rint(ijk).astype(int)
    ok = np.all((idx >= 0) & (idx < np.array(tpl.shape)), axis=-1)
    vol = np.zeros(shape, dtype=np.float32)
    vol[ok] = tpl[idx[ok][:, 0], idx[ok][:, 1], idx[ok][:, 2]]
    rng = np.random.default_rng(seed)
    vol = vol * gain + rng.normal(0, noise, size=shape).astype(np.float32)
    truth = {s: a @ c + t for s, c in centers.items()}
    return vol, aff, truth
