"""The fit of one surface's points to another surface: a similarity (scale, rotation, shift) by closest points.

`p_fixed = scale · R · p_moving + t`. The rotation is proper (determinant +1); the mirrored copy is fitted as a
hypothesis of its own, by mirroring the moving points first (decision Д-91 of the platform).

Each iteration takes the moving points that lie within a band of the fixed surface and whose closest triangle does
not touch the surface's boundary (a point there is at or beyond the edge of what the fixed surface covers). While
the band narrows from its start to its final width, a step fits the similarity that takes the points onto their
closest points (Umeyama's closed form); then steps of the point-to-plane fit (the distances along the fixed
surface's normals, with Levenberg-Marquardt damping) run until the points settle. Both bands are fractions of the
fixed surface's RMS radius, so nothing here assumes a unit. The
residuals are the distances, in the fixed surface's units, of the points within the final band; `cost` is the root
mean square of the distances of the points within the start band, each cut at the final band - a number that grows
both with a loose fit and with points left outside, by which the two copies are compared.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .mesh import Surface


class FitError(ValueError):
    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code, self.detail = code, detail


@dataclass(frozen=True)
class Similarity:
    scale: float
    R: np.ndarray
    t: np.ndarray

    def apply(self, P: np.ndarray) -> np.ndarray:
        return self.scale * (P @ self.R.T) + self.t

    def matrix(self) -> np.ndarray:
        """The rigid part as a 4×4 (the scale is a number of its own)."""
        m = np.eye(4)
        m[:3, :3], m[:3, 3] = self.R, self.t
        return m


IDENTITY = Similarity(1.0, np.eye(3), np.zeros(3))
MIRROR = np.diag([-1.0, 1.0, 1.0])            # the mirrored copy: x -> -x in the moving surface's own frame


def umeyama(P: np.ndarray, Q: np.ndarray, with_scale: bool = True) -> Similarity:
    """The similarity that takes the points P onto Q in the least-squares sense (S. Umeyama, IEEE TPAMI 13(4), 1991):
    a proper rotation, never a reflection."""
    if len(P) != len(Q) or len(P) < 3:
        raise FitError("too_few_points")
    with np.errstate(over="ignore", invalid="ignore"):     # numbers too large to square are refused, not warned of
        mp, mq = P.mean(axis=0), Q.mean(axis=0)
        X, Y = P - mp, Q - mq
        var = (X ** 2).sum() / len(P)
        cov = Y.T @ X / len(P)
    if not np.isfinite(var) or not np.all(np.isfinite(cov)):
        raise FitError("points_degenerate")
    if not var > 0:
        raise FitError("points_coincide")
    U, D, Vt = np.linalg.svd(cov)
    S = np.eye(3)
    if np.linalg.det(U) * np.linalg.det(Vt) < 0:
        S[2, 2] = -1.0
    R = U @ S @ Vt
    scale = float((D * np.diag(S)).sum() / var) if with_scale else 1.0
    if not np.isfinite(scale) or not scale > 0:
        raise FitError("points_degenerate")
    return Similarity(scale, R, mq - scale * R @ mp)


def spread_ratio(P: np.ndarray) -> float:
    """The second principal spread of the points over the first: near zero when they lie on one line."""
    s = np.linalg.svd(P - P.mean(axis=0), compute_uv=False)
    return float(s[1] / s[0]) if s[0] > 0 else 0.0


def start_from_pairs(moving: np.ndarray, fixed: np.ndarray, params, with_scale: bool = True) -> Similarity:
    """The start of a fit from picked pairs: at least `pairs_min` of them, not on one line on either surface."""
    if len(moving) != len(fixed) or len(moving) < params.pairs_min:
        raise FitError("too_few_pairs", f"pairs={len(moving)}")
    if min(spread_ratio(moving), spread_ratio(fixed)) < params.pairs_min_spread_ratio:
        raise FitError("pairs_collinear")
    return umeyama(moving, fixed, with_scale)


def _stats(d: np.ndarray) -> dict:
    return {"median": float(np.median(d)), "p95": float(np.percentile(d, 95)),
            "rms": float(np.sqrt((d ** 2).mean()))}


def _rodrigues(w: np.ndarray) -> np.ndarray:
    angle = float(np.linalg.norm(w))
    if angle < 1e-15:
        return np.eye(3)
    a = w / angle
    K = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
    return np.eye(3) + np.sin(angle) * K + (1 - np.cos(angle)) * (K @ K)


def _plane_system(X: np.ndarray, Q: np.ndarray, N: np.ndarray, with_scale: bool):
    """The linear system of one point-to-plane step about the points' centroid, in units of their RMS radius:
    (J, r, centre, rho) with unknowns (rotation·rho, shift, change of scale·rho)."""
    c = X.mean(axis=0)
    rho = float(np.sqrt(((X - c) ** 2).sum(axis=1).mean()))
    if not rho > 0:
        raise FitError("points_coincide")
    xn = (X - c) / rho
    cols = [np.cross(xn, N), N] + ([np.einsum("ij,ij->i", xn, N)[:, None]] if with_scale else [])
    return np.hstack(cols), np.einsum("ij,ij->i", X - Q, N), c, rho


def _stepped(S: Similarity, u: np.ndarray, c: np.ndarray, rho: float, with_scale: bool) -> Similarity:
    Rw = _rodrigues(u[:3] / rho)
    grow = 1.0 + (float(u[6]) / rho if with_scale else 0.0)
    if not grow > 0:
        raise FitError("points_degenerate")
    # X' = grow·Rw·(X - c) + c + tau, with X = scale·R·p + t
    return Similarity(grow * S.scale, Rw @ S.R, grow * (Rw @ (S.t - c)) + c + u[3:6])


def fit(P: np.ndarray, surface: Surface, start: Similarity, params, with_scale: bool = True) -> dict:
    """Fit the points P to `surface` from `start`. With `with_scale` false the scale stays the start's.

    1. Closest-point steps (Umeyama) while the band narrows from its start to its final width.
    2. Point-to-plane steps with Levenberg-Marquardt damping: a step is taken only when it lowers the objective -
       the mean over the fit's points of their squared distance to the surface, each cut at the final band (a point
       beyond the band, or beyond the surface's edge, counts as one at the band) - so the objective never rises and
       the fit cannot wander off along a direction the surfaces slide in. It ends when a taken step moves the
       points by less than the tolerance, or when no step lowers the objective any more.

    Returns {"registered", "reason", "similarity", "points_used", "near_points", "used_fraction", "residual_median",
    "residual_p95", "residual_rms", "extent_rms", "stability", "cost", "band_start", "band_final", "iterations",
    "converged"}; not registered (with the reason) when fewer than `min_points` lie within the band or the steps
    do not settle within `max_iterations`. `stability`: the smallest singular value of the last step's rigid system
    over its largest - near zero where the matched region lets the surfaces slide on each other (a flat or round
    patch): the residuals then say little about where the scan is along those directions."""
    radius = surface.rms_radius
    band0, band1 = params.band_start_fraction * radius, params.band_final_fraction * radius
    tol = params.tolerance_fraction * radius
    out = {"registered": False, "reason": None, "similarity": None, "points_used": 0, "near_points": 0,
           "used_fraction": None, "residual_median": None, "residual_p95": None, "residual_rms": None,
           "extent_rms": None, "stability": None, "cost": None, "band_start": float(band0),
           "band_final": float(band1), "iterations": 0, "converged": False}
    # the points that can take part: within reach of the surface at the start (twice the start band); of them an
    # even, seeded subsample for the iterations
    _, d, tri = surface.closest(start.apply(P), upper=2 * band0)
    cand = np.where(np.isfinite(d))[0]
    if len(cand) < params.min_points:
        return dict(out, reason="too_few_points")
    if len(cand) > params.max_points:
        rng = np.random.default_rng(int(params.seed))
        cand = np.sort(rng.choice(cand, int(params.max_points), replace=False))
    S, band, sub, it = start, band0, P[cand], 0
    limit = int(params.max_iterations)
    try:
        while band > band1:                                   # 1. closest points, the band narrowing
            it += 1
            if it > limit:
                return dict(out, reason="not_converged", iterations=limit)
            X = S.apply(sub)
            Q, d, tri = surface.closest(X, upper=band)
            use = np.isfinite(d) & ~surface.rim[np.where(tri >= 0, tri, 0)]
            if use.sum() < params.min_points:
                return dict(out, reason="too_few_points", iterations=it)
            step = umeyama(sub[use], Q[use], with_scale)
            if not with_scale:
                step = Similarity(S.scale, step.R, Q[use].mean(axis=0) - S.scale * step.R @ sub[use].mean(axis=0))
            S, band = step, max(band1, band * params.band_shrink)

        def look(pose):
            X = pose.apply(sub)
            Q, d, tri = surface.closest(X, upper=band1)
            inl = np.isfinite(d) & ~surface.rim[np.where(tri >= 0, tri, 0)]
            return X, Q, tri, inl, float((np.where(inl, d, band1) ** 2).mean())

        X, Q, tri, inl, cost = look(S)                        # 2. point-to-plane, damped
        damping, stability = 1e-3, None
        while True:
            if inl.sum() < params.min_points:
                return dict(out, reason="too_few_points", iterations=it)
            J, r, c, rho = _plane_system(X[inl], Q[inl], surface.normals[tri[inl]], with_scale)
            sv = np.linalg.svd(J[:, :6], compute_uv=False)
            stability = float(sv[-1] / sv[0]) if sv[0] > 0 else 0.0
            A, g = J.T @ J, J.T @ r
            taken = False
            while damping <= 1e9:
                it += 1
                if it > limit:
                    return dict(out, reason="not_converged", iterations=limit)
                u = np.linalg.solve(A + damping * np.diag(np.diag(A)) + 1e-12 * np.eye(len(g)), -g)
                trial = _stepped(S, u, c, rho, with_scale)
                seen = look(trial)
                if seen[4] < cost:
                    move = float(np.sqrt(((trial.apply(sub[inl]) - X[inl]) ** 2).sum(axis=1).mean()))
                    S, (X, Q, tri, inl, cost) = trial, seen
                    damping, taken = max(damping / 3.0, 1e-9), True
                    break
                damping *= 4.0
            out["iterations"] = it
            if not taken or move < tol:                       # no step lowers the objective, or the points settled
                out["converged"] = True
                break
    except (FitError, np.linalg.LinAlgError) as e:
        return dict(out, reason=getattr(e, "code", "points_degenerate"), iterations=it)
    # the residuals: every point of P against the surface at the final similarity
    X = S.apply(P)
    Q, d, tri = surface.closest(X, upper=band0)
    near = np.isfinite(d) & ~surface.rim[np.where(tri >= 0, tri, 0)]
    used = near & (d <= band1)
    if used.sum() < params.min_points:
        return dict(out, reason="too_few_points")
    stats = _stats(d[used])
    centre = X[used].mean(axis=0)
    return dict(out, registered=True, similarity=S, points_used=int(used.sum()), near_points=int(near.sum()),
                used_fraction=float(used.sum() / near.sum()), residual_median=stats["median"],
                residual_p95=stats["p95"], residual_rms=stats["rms"],
                extent_rms=float(np.sqrt(((X[used] - centre) ** 2).sum(axis=1).mean())), stability=stability,
                cost=float(np.sqrt((np.minimum(d[near], band1) ** 2).mean())))


def verdict(given: dict, mirrored: dict, ratio: float) -> str:
    """Which copy fits better, in dental-ct's words: `given_fits_better`, `mirrored_copy_fits_better`, or
    `undetermined` when neither cost is below `ratio` of the other (or neither copy was registered)."""
    a = given["cost"] if given["registered"] else None
    b = mirrored["cost"] if mirrored["registered"] else None
    if a is None and b is None:
        return "undetermined"
    # a copy whose fit did not settle says nothing: only a copy that lies nowhere near the surface loses outright
    if a is None and given.get("reason") != "too_few_points":
        return "undetermined"
    if b is None and mirrored.get("reason") != "too_few_points":
        return "undetermined"
    if b is None or (a is not None and a <= ratio * b):
        return "given_fits_better"
    if a is None or b <= ratio * a:
        return "mirrored_copy_fits_better"
    return "undetermined"
