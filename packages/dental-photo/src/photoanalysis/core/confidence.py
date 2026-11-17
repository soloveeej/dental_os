"""Monte Carlo uncertainty (spec 6.4).

Every continuous parameter is recomputed on `n` perturbed copies of its inputs: landmark positions
(isotropic Gaussian with the landmark's sigma), calibration scale (relative 1-sigma), and head pose.
Head pose: points lying in front of the incisor plane (depth prior in conventions.yaml) shift by
depth * sin(angle). Until the sign convention of the pose estimator is verified on the posed test
(spec 11.2), the pose term is SYMMETRIC: angle ~ N(0, sqrt(measured^2 + sigma^2)). It widens the CI
and never moves the estimate.
"""
from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass
from typing import Callable, Mapping

import numpy as np

from .types import HeadPose, Landmark

N_SAMPLES = 200


def seeded_rng(*parts: object) -> np.random.Generator:
    """Deterministic RNG per (case, parameter, image): reruns give identical CIs."""
    h = hashlib.sha256("|".join(map(str, parts)).encode()).digest()
    return np.random.default_rng(int.from_bytes(h[:8], "little"))


@dataclass
class McSummary:
    estimate: float
    ci95: tuple[float, float]
    samples: np.ndarray

    def confidence(self, tolerance: float) -> float:
        """P(|error| < tolerance), using the MC spread around the estimate."""
        if not np.isfinite(self.estimate):
            return 0.0
        ok = np.abs(self.samples - self.estimate) < tolerance
        return float(np.clip(ok.mean(), 0.0, 1.0))


def summarize(point_estimate: float, samples: np.ndarray) -> McSummary:
    s = np.asarray(samples, float)
    s = s[np.isfinite(s)]
    if s.size == 0:
        return McSummary(float(point_estimate), (float("nan"), float("nan")), s)
    lo, hi = np.percentile(s, [2.5, 97.5])
    return McSummary(float(point_estimate), (float(lo), float(hi)), s)


def sample_landmarks(landmarks: Mapping[str, Landmark], names: list[str], n: int,
                     rng: np.random.Generator) -> dict[str, np.ndarray]:
    """(n, 2) samples per landmark; sample 0 is the unperturbed point."""
    out = {}
    for name in names:
        lm = landmarks[name]
        pts = np.repeat(lm.xy[None, :], n, axis=0)
        pts[1:] += rng.normal(0.0, max(lm.sigma_px, 1e-6), size=(n - 1, 2))
        out[name] = pts
    return out


def sample_scale(scale: float | None, rel_sigma: float, n: int, rng: np.random.Generator) -> np.ndarray | None:
    if scale is None:
        return None
    s = np.full(n, float(scale))
    s[1:] *= 1.0 + rng.normal(0.0, rel_sigma, size=n - 1)
    return s


def sample_pose_angles(measured_deg: float | None, sigma_deg: float, n: int, rng: np.random.Generator) -> np.ndarray:
    """Symmetric pose term (see module docstring); sample 0 is zero."""
    spread = math.hypot(measured_deg or 0.0, sigma_deg)
    a = rng.normal(0.0, spread, size=n)
    a[0] = 0.0
    return a


def depth_shift_px(depth_range_mm: tuple[float, float], angles_deg: np.ndarray, px_per_mm: float,
                   rng: np.random.Generator) -> np.ndarray:
    """Image shift (px) of a point at an uncertain depth in front of the incisor plane."""
    lo, hi = depth_range_mm
    depth = rng.uniform(lo, hi, size=angles_deg.shape)
    shift = depth * np.sin(np.radians(angles_deg)) * px_per_mm
    shift[0] = 0.0
    return shift


def run_mc(fn: Callable[[int], float], n: int = N_SAMPLES) -> np.ndarray:
    """Evaluate fn(i) for i in range(n); index 0 is the unperturbed estimate."""
    return np.array([fn(i) for i in range(n)], dtype=float)


def pose_sigma(pose: HeadPose | None, default_sigma: float = 3.0) -> tuple[float | None, float, float | None, float]:
    """(yaw, sigma, pitch, sigma) with conservative defaults when the pose is unknown."""
    if pose is None:
        return None, default_sigma * 2, None, default_sigma * 2
    return pose.yaw_deg, pose.sigma_deg, pose.pitch_deg, pose.sigma_deg
