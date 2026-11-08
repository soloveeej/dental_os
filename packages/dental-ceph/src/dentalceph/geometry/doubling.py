"""Double contours of bilateral structures and head rotation (decisions of 30.10: B6, Ж1–Ж3).

The two sides of the head lie at different depths, so even a perfectly placed head shows two contours
of Go, Ar, Or, Po, molars.  Model for one bilateral structure (working mm of the mid-sagittal plane):

    d = s · 2h · (g ⊙ r / D + ω)

d — separation of the two contours (sign unknown, s = ±1); h — distance of the structure from the
mid-sagittal plane; r — from the central ray to the structure; D — source to mid-sagittal plane;
g — projection multipliers of the device per image axis (1 point source, 0 scanning axis);
ω = (sin ψ, sin φ) in the head frame (FH): ψ — rotation about the vertical axis, φ — tilt.
The magnification M does not enter: working mm are already divided by it (Ж2).

* Two contours of one structure only → ψ from the horizontal residual (B6), φ not estimated.
* Two contours of ≥ 2 structures → joint fit of ω and the h of each structure (with priors);
  a pair whose residual exceeds 2σ is flagged as asymmetry of that structure (Ж1).
* One contour → the true midpoint is the found contour ∓ half the predicted doubling, side unknown:
  a two-point mixture in the Monte-Carlo (Ж3, uncertainty.py).
* Ar is not a point of one bone but where a side's ramus contour (direction u) crosses the single, midline
  contour of the cranial base (direction v): a shift w of the ramus moves Ar along v by t = (w × u) / (v × u)
  (З4).  So two contours of Ar lie on the base contour, their separation runs along v and carries only the part
  of the ramus doubling across u — the fit compares it with that oblique projection of the model (``oblique``).
"""

from __future__ import annotations

import itertools
import math
from statistics import NormalDist

import numpy as np

from . import primitives as P


def to_head(v, alpha_deg: float) -> np.ndarray:
    """Image (module) frame → head frame whose x axis is FH (inclination alpha_deg)."""
    return P.rotate(np.asarray(v, float), -alpha_deg)


def to_image(v, alpha_deg: float) -> np.ndarray:
    return P.rotate(np.asarray(v, float), alpha_deg)


def oblique_map(u, v) -> np.ndarray:
    """З4: the 2×2 matrix x ↦ v · (x × u) / (v × u) — how a shift x of a line with direction u moves its
    crossing with a line of direction v (u, v unit, any common frame; the map does not depend on the frame)."""
    u, v = np.asarray(u, float), np.asarray(v, float)
    den = float(v[0] * u[1] - v[1] * u[0])
    return np.outer(v, [u[1], -u[0]]) / den


def oblique_frame(u_img, v_img, alpha_deg: float):
    """Head-frame directions and the frame of an oblique observation: F rotates the head frame onto (v, v⊥),
    B = F · oblique_map maps a head-frame doubling to the observation (along v, nothing across)."""
    u_h, v_h = (P.unit(to_head(x, alpha_deg)) for x in (u_img, v_img))
    F = np.array([[v_h[0], v_h[1]], [-v_h[1], v_h[0]]])
    return u_h, v_h, F, F @ oblique_map(u_h, v_h)


def geometric(h_mm, r_img, d_mm, g) -> np.ndarray:
    """Expected geometric doubling 2h · (g ⊙ r) / D in the image frame (vectorised over leading dims)."""
    r = np.asarray(r_img, float)
    return 2.0 * np.asarray(h_mm, float)[..., None] * (np.asarray(g, float) * r) / np.asarray(d_mm, float)[..., None]


def predicted(h_mm, r_img, d_mm, g, omega_head, alpha_deg: float) -> np.ndarray:
    """Predicted doubling 2h · (g ⊙ r / D + ω) in the image frame."""
    geo = geometric(h_mm, r_img, d_mm, g)
    return geo + to_image(2.0 * np.asarray(h_mm, float)[..., None] * np.asarray(omega_head, float), alpha_deg)


def central_ray_from_ear_rods(p_near, p_far, rho: float) -> np.ndarray:
    """Centre of similarity of the two ear-rod marks (Ж2): c = (ρ·p_near − p_far) / (ρ − 1),
    ρ = size of the mark farther from the detector / size of the nearer one (> 1)."""
    if rho <= 1.0:
        raise ValueError("rho must be > 1 (the far mark is magnified more)")
    return (rho * np.asarray(p_near, float) - np.asarray(p_far, float)) / (rho - 1.0)


def level_of(angle_deg: float | None, flags_deg: dict) -> str:
    if angle_deg is None:
        return "not_estimated"
    a, tol = abs(angle_deg), 1e-9          # 5° must read as 5°, not 4.999999999999999
    if a + tol >= flags_deg.get("significant", math.inf):
        return "significant"
    if a + tol >= flags_deg.get("possible", math.inf):
        return "possible"
    return "none"


def _asin_deg(x: float) -> float:
    return math.degrees(math.asin(max(-1.0, min(1.0, x))))


def canonical_sign(d, ref) -> float:
    """Orientation of an unordered pair of contours that does not depend on their order in the file:
    along ``ref`` (the geometric expectation) when it is informative, else the first non-zero component > 0."""
    d, ref = np.asarray(d, float), np.asarray(ref, float)
    nd, nr = float(np.linalg.norm(d)), float(np.linalg.norm(ref))
    dot = float(np.dot(d, ref))
    if nd > 0.0 and nr > 0.0 and abs(dot) > 1e-9 * nd * nr:
        return 1.0 if dot > 0.0 else -1.0
    for c in d:
        if abs(c) > 1e-12 * max(nd, 1e-300):
            return 1.0 if c > 0.0 else -1.0
    return 1.0


def analyse_pair(a, b, center, h_mm: float | None, d_mm: float, g, flags_deg: dict, alpha_deg: float = 0.0,
                 orient: float | None = None, oblique=None) -> dict:
    """One structure with two contours: observed separation (far side − near side), geometric expectation,
    residual (B6) and the single-pair rotation estimate ψ = arcsin(|horizontal residual| / 2h).

    orient: +1 / −1 relative to b − a when another part of the model (the rotation fit) has decided which
    contour is which side; None — along the geometric expectation (B6, order of the contours irrelevant).
    oblique: (u, v) image-frame directions for Ar (З4) — the expectation is the oblique projection of the
    ramus doubling onto the base contour, and ψ comes from the residual along v."""
    a, b, center = (np.asarray(x, dtype=float) for x in (a, b, center))
    mid = (a + b) / 2.0
    r = mid - center
    d_obs = b - a
    out = {"observed_mm": [float(d_obs[0]), float(d_obs[1])], "observed_length_mm": float(np.linalg.norm(d_obs)),
           "radial_distance_mm": float(np.linalg.norm(r)), "half_width_mm": h_mm}
    if h_mm is None:
        out.update(status="not_determined", reason="half_width_not_set")
        return out
    geo = geometric(h_mm, r, d_mm, g)
    if oblique is not None:
        geo = oblique_map(*(P.unit(x) for x in oblique)) @ geo
    d_obs = d_obs * (canonical_sign(d_obs, geo) if orient is None else float(orient))
    out["observed_mm"] = [float(d_obs[0]), float(d_obs[1])]
    out["orientation"] = "geometric" if orient is None else "rotation_fit"
    res = d_obs - geo
    res_head = to_head(res, alpha_deg)
    if oblique is None:
        sin_psi = abs(float(res_head[0])) / (2.0 * h_mm)
    else:                       # residual along v = 2h·ω_x·u_y / (v × u) for a pure rotation ψ (φ = 0)
        u_h, v_h, _, _ = oblique_frame(oblique[0], oblique[1], alpha_deg)
        den = 2.0 * h_mm * float(u_h[1])
        sin_psi = (abs(float(res_head @ v_h) * float(v_h[0] * u_h[1] - v_h[1] * u_h[0]) / den)
                   if abs(den) > 1e-9 else math.inf)
        out["oblique"] = True
    psi = _asin_deg(sin_psi) if math.isfinite(sin_psi) else None
    out.update(status="ok", expected_mm=[float(geo[0]), float(geo[1])], expected_length_mm=float(np.linalg.norm(geo)),
               residual_mm=[float(res[0]), float(res[1])], residual_length_mm=float(np.linalg.norm(res)),
               residual_horizontal_mm=float(res_head[0]), residual_vertical_mm=float(res_head[1]),
               rotation_deg=psi, rotation_level=level_of(psi, flags_deg),
               inconsistent=bool(not math.isfinite(sin_psi) or sin_psi > 1.0))
    return out


def residual_covariance(doubling_mm, residual_length_mm: float, factor: float) -> np.ndarray:
    """B6: σ = factor · |residual| along the doubling direction (the line joining the two contours)."""
    d = np.asarray(doubling_mm, dtype=float)
    n = float(np.linalg.norm(d))
    if n < 1e-9 or residual_length_mm < 1e-9:
        return np.zeros((2, 2))
    u = d / n
    return (factor * residual_length_mm) ** 2 * np.outer(u, u)


G_PRIOR = (0.5, 1.0 / math.sqrt(12.0))   # mean and SD of U(0, 1): the former normal stand-in (З3) — comparison only
G_GRID = 101                              # І5: points per axis of the integral of g over [0, 1] (odd: Simpson)


def _inv_d_moments(d_spec):
    """E[1/D] and Var(1/D) for D fixed or uniform."""
    if d_spec[0] == "fixed":
        return 1.0 / d_spec[1], 0.0
    lo, hi = d_spec[1], d_spec[2]
    e1 = math.log(hi / lo) / (hi - lo)
    e2 = (1.0 / lo - 1.0 / hi) / (hi - lo)
    return e1, max(e2 - e1 * e1, 0.0)


def geometric_sd(h_mm: float, r_img, g_val, d_spec, sigma_c, g_sd: float = 0.0) -> np.ndarray:
    """SD of the geometric term 2h·g·r/D per image axis from the uncertainty of D and of the central ray only
    (З3: h and g are parameters of the fit, so their uncertainty is not counted twice).
    g_val: the known g, or for a fitted g the RMS of its prior (√⅓); g_sd: the spread of a g that is unknown and
    NOT fitted (projection.g.fit: false) — then it does enter."""
    r = np.abs(np.asarray(r_img, float))
    g = np.asarray(g_val, float) * np.ones(2)
    e1, var_inv = _inv_d_moments(d_spec)
    var = (2.0 * h_mm * g * r) ** 2 * var_inv + (2.0 * h_mm * g * e1 * np.asarray(sigma_c, float)) ** 2
    var = var + (2.0 * h_mm * r * e1 * float(g_sd)) ** 2
    return np.sqrt(var)


MC_DELTA_MAX = 30.0        # solutions further than this in χ² weigh < 3·10⁻⁷ in the Monte-Carlo — left out
MC_MAX_SOLUTIONS = 64


def chi2_same_level(chi2_2dof: float, dof: int) -> float:
    """The χ² threshold for ``dof`` degrees of freedom at the level of a 2-dof threshold (5.99 → 95 % → 3.84 for one
    degree of freedom; an oblique Ar pair without a known contour σ is a 1-D observation)."""
    if dof >= 2:
        return float(chi2_2dof)
    if dof <= 0:
        return math.inf
    level = 1.0 - math.exp(-float(chi2_2dof) / 2.0)
    return NormalDist().inv_cdf((1.0 + level) / 2.0) ** 2


def _patterns(fit_g: bool, g_free=(True, True)):
    """Box constraints on (g_x, g_y): each fitted component free, at 0 or at 1 (exact for a convex quadratic);
    a component that is not fitted stays at its fixed value."""
    opts = [("free", 0.0, 1.0) if (fit_g and g_free[j]) else ("fixed",) for j in (0, 1)]
    return [(a, b) for a in opts[0] for b in opts[1]]


def _linear_step(A, d, w, ex, ey, Bw, g_fix, fit_g, estimate_tilt, prior, g_free=(True, True)):
    """Given h and the signs (A = s·2h, shape (K, n)): weighted least squares for ω and the free g, g in [0, 1]
    (active sets: each free component inside, at 0 or at 1 — exact for a convex quadratic).  Model per pair (its
    observation frame): d = A·(g_x·ex + g_y·ey + Bw·ω), Bw the identity except for the oblique pairs (Ar, З4).
    prior — None: g uniform on [0, 1] (І5), nothing added; (mean, sd): the former normal stand-in (comparison).
    A g that the data do not determine (one pair) takes a point of its flat set; fit_rotation integrates over it.
    Returns ω (K, 2), g (K, 2)."""
    K, n = A.shape
    best_obj = np.full(K, np.inf)
    best_om = np.zeros((K, 2))
    fixed_val = np.asarray(g_fix if g_fix is not None else (0.5, 0.5), float)
    free_mask = np.array([bool(fit_g and g_free[0]), bool(fit_g and g_free[1])])
    best_g = np.tile(fixed_val, (K, 1))
    for pat in _patterns(fit_g, g_free):
        cols, g_set = [], np.tile(fixed_val, (K, 1))
        cols.append(("om", 0))
        if estimate_tilt:
            cols.append(("om", 1))
        for j, pj in enumerate(pat):
            if pj == "free":
                cols.append(("g", j))
                g_set[:, j] = 0.0                          # enters through its column
            elif pj != "fixed":
                g_set[:, j] = pj
        X = np.zeros((K, n, 2, len(cols)))
        for c, (kind, j) in enumerate(cols):
            if kind == "om":
                X[:, :, :, c] = A[..., None] * Bw[None, :, :, j]
            else:
                e = ex if j == 0 else ey
                X[:, :, :, c] = A[..., None] * e[None]
        y = d[None] - A[..., None] * (g_set[:, None, 0, None] * ex[None] + g_set[:, None, 1, None] * ey[None])
        W = w[None]
        XtW = X * W[..., None]
        M = np.einsum("knap,knaq->kpq", XtW, X)
        b = np.einsum("knap,kna->kp", XtW, y)
        if prior is not None:
            for c, (kind, j) in enumerate(cols):
                if kind == "g":
                    M[:, c, c] += 1.0 / prior[1] ** 2
                    b[:, c] += prior[0] / prior[1] ** 2
        # the ordinary solution when determined; the minimum-norm one when the data do not determine g (one pair)
        p_ = M.shape[1]
        scale = np.maximum(np.trace(M, axis1=1, axis2=2) / p_, 1e-300)
        sing = np.abs(np.linalg.det(M / scale[:, None, None])) < 1e-10
        theta = np.zeros((K, p_))
        if np.any(~sing):
            theta[~sing] = np.linalg.solve(M[~sing], b[~sing][..., None])[..., 0]
        if np.any(sing):
            theta[sing] = (np.linalg.pinv(M[sing], rcond=1e-10) @ b[sing][..., None])[..., 0]
        om = np.zeros((K, 2))
        g = g_set.copy()
        for c, (kind, j) in enumerate(cols):
            if kind == "om":
                om[:, j] = theta[:, c]
            else:
                g[:, j] = theta[:, c]
        feasible = np.all((g >= -1e-9) & (g <= 1.0 + 1e-9), axis=1) if fit_g else np.ones(K, bool)
        model = A[..., None] * (g[:, None, 0, None] * ex[None] + g[:, None, 1, None] * ey[None]
                                + np.einsum("nab,kb->kna", Bw, om))
        obj = ((d[None] - model) ** 2 * W).sum((1, 2))
        if fit_g and prior is not None:
            obj = obj + ((((g - prior[0]) / prior[1]) ** 2) * free_mask[None]).sum(1)
        tol = np.where(np.isfinite(best_obj), 1e-12 * np.maximum(1.0, np.abs(np.where(np.isfinite(best_obj),
                                                                                      best_obj, 0.0))), 0.0)
        better = feasible & (obj < best_obj - tol)
        best_obj[better], best_om[better], best_g[better] = obj[better], om[better], np.clip(g[better], 0.0, 1.0)
    return best_om, best_g


def _design(s, h, d, w, ex, ey, Bw, estimate_tilt):
    """Linear model of one solution at fixed signs and h: y = X_ω·ω + X_g·g (stacked per pair and axis), weights."""
    n = len(h)
    a = s * 2.0 * h
    dw = 2 if estimate_tilt else 1
    Xo = np.zeros((n, 2, dw))
    for j in range(dw):
        Xo[:, :, j] = a[:, None] * Bw[:, :, j]
    Xg = np.stack([a[:, None] * ex, a[:, None] * ey], axis=-1)                        # (n, 2, 2)
    return Xo.reshape(2 * n, dw), Xg.reshape(2 * n, 2), d.reshape(2 * n), w.reshape(2 * n)


def _grid(q: int):
    """Grid of the free g axes on [0, 1]^q (І5: 101 points per axis), Simpson weights — the likelihood of g is a
    smooth Gaussian (or flat), so the box integral is exact to ~10⁻⁵ for an SE of g down to ~0.05 (the trapezoid
    rule errs by ~0.4 % where the likelihood is steep at the edge).  Points (m, q), weights (m,)."""
    if q == 0:
        return np.zeros((1, 0)), np.ones(1)
    t = np.linspace(0.0, 1.0, G_GRID)
    step = 1.0 / (G_GRID - 1)
    wt = np.where(np.arange(G_GRID) % 2 == 1, 4.0, 2.0) * step / 3.0
    wt[0] = wt[-1] = step / 3.0
    if q == 1:
        return t[:, None], wt
    gx, gy = np.meshgrid(t, t, indexing="ij")
    return np.stack([gx.ravel(), gy.ravel()], axis=1), np.outer(wt, wt).ravel()


def _profile(s, h, g_fix_val, free_mask, d, w, ex, ey, Bw, estimate_tilt, h_term, prior, det_thr=4.0,
             log_prior=None):
    """І5: at fixed signs and h the model is linear in (ω, g) — ω integrated analytically (flat prior), the free g
    over the box [0, 1] on a grid (uniform prior; the former normal stand-in when ``prior`` is given; Л5: the log
    density of the device's posterior of g on the same grid, ``log_prior``, when both axes are free).
    Returns the profile of the solution: grid points, their χ², the evidence (log), the affine ω*(g), the moments
    of g, the unconstrained estimate of g without any prior (for accumulating it by device, З3)."""
    Xo, Xg, y, ww = _design(s, h, d, w, ex, ey, Bw, estimate_tilt)
    free = [j for j in (0, 1) if free_mask[j]]
    fixed = [j for j in (0, 1) if not free_mask[j]]
    yy = y - (Xg[:, fixed] @ np.asarray(g_fix_val, float)[fixed] if fixed else 0.0)
    Xf = Xg[:, free]
    F = Xo.T @ (ww[:, None] * Xo)
    Finv = np.linalg.pinv(F, rcond=1e-12)
    Pm = np.diag(ww) - (ww[:, None] * Xo) @ Finv @ (Xo.T * ww[None, :])
    H = Xf.T @ Pm @ Xf
    bvec = Xf.T @ Pm @ yy
    c0 = float(yy @ Pm @ yy)
    pts, wt = _grid(len(free))
    chi = c0 - 2.0 * pts @ bvec + np.einsum("mi,ij,mj->m", pts, H, pts) + h_term
    with_prior = log_prior is not None and len(free) == 2
    if prior is not None and free and not with_prior:      # огляд кроку 3 (9): the device's prior replaces the stand-in
        chi = chi + (((pts - prior[0]) / prior[1]) ** 2).sum(1)
    if with_prior:                               # Л5: −2 log p(g) of the device, normalised on the box
        chi = chi - 2.0 * np.asarray(log_prior, float)
    a0 = Finv @ (Xo.T @ (ww * yy))
    Mg = Finv @ (Xo.T @ (ww[:, None] * Xf)) if free else np.zeros((Xo.shape[1], 0))
    ev = np.linalg.eigvalsh(F)
    logdet = float(np.sum(np.log(np.maximum(ev, 1e-300))))
    unc = None
    rank = rank_det = 0
    if free:
        hv = np.linalg.eigvalsh(H) if H.size else np.zeros(0)
        # numerically: a direction with (almost) no information, SE above ~3·10⁴, has no estimate at all
        rank = int(np.sum(hv > 1e-9 * max(1.0, float(hv.max())))) if hv.size else 0
        # for the report (review 31.10): a direction along which χ² changes by less than ``det_thr`` (the ambiguity
        # Δχ² of З2, 4 → SE > 0.5) across the whole box is not determined either — every g along it is plausible
        rank_det = int(np.sum(hv >= det_thr * (1.0 - 1e-9))) if hv.size else 0
        if rank == len(free):
            Hinv = np.linalg.inv(H)
            gu = Hinv @ bvec
            # without any prior on g: the least χ² over all g and the curvature, for the weight of this combination
            # of sides in the accumulation by device (review 31.10)
            unc = {"value": [None, None], "se": [None, None], "cov": [[None, None], [None, None]],
                   "chi2": float(c0 - bvec @ gu + h_term),
                   "logdet_H": float(np.sum(np.log(np.maximum(hv, 1e-300))))}
            for c, j in enumerate(free):
                unc["value"][j] = float(gu[c])
                unc["se"][j] = float(math.sqrt(max(Hinv[c, c], 0.0)))
                for c2, j2 in enumerate(free):
                    unc["cov"][j][j2] = float(Hinv[c, c2])
    return {"pts": pts, "wt": wt, "chi": chi, "a0": a0, "Mg": Mg, "free": free, "logdet_F": logdet, "H": H,
            "bvec": bvec, "c0": c0, "h_term": float(h_term), "with_prior": with_prior,
            "rank": rank, "rank_det": rank_det, "unconstrained": unc, "g_fix": np.asarray(g_fix_val, float)}


def _flat_set(prof, g_k):
    """І5: the set of the free g in the box where the χ² of the solution does not change (by less than the
    ambiguity Δχ² across the box, ``rank_det``), as its vertices (m, q).  All directions determined — one point,
    the box minimum of the fit (``g_k``); none (one pair: any g fits) — the whole box; one of two free axes (e.g. a
    2-D pair with an oblique Ar pair, or two pairs with nearly the same ρ_y) — the segment through the box minimum
    along the undetermined direction, inside the box.  Returns (vertices, determined)."""
    free = prof["free"]
    q = len(free)
    gk = np.asarray(g_k, float)[free]
    if q == 0 or prof["rank_det"] == q:
        return gk[None], True
    corners = np.array([[0.0], [1.0]]) if q == 1 else np.array([[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0]])
    if prof["rank_det"] == 0:
        return corners, False
    _, V = np.linalg.eigh(prof["H"])
    nv = V[:, -1]                                   # the one direction the data determine
    t = float(nv @ gk)
    pts = []
    for a_, b_ in zip(corners, np.roll(corners, -1, axis=0)):
        fa, fb = float(nv @ a_) - t, float(nv @ b_) - t
        if abs(fa) <= 1e-10:
            pts.append(a_)
        elif fa * fb < 0.0 and abs(fb) > 1e-10:
            pts.append(a_ + (b_ - a_) * fa / (fa - fb))
    out = []
    for p in pts:
        if all(np.max(np.abs(p - o)) > 1e-9 for o in out):
            out.append(np.clip(p, 0.0, 1.0))
    return (np.array(out) if out else gk[None]), False


def _min_norm_point(prof, verts, dw):
    """The smallest rotation ‖ω(g)‖ on the flat set given by its vertices (a point, a segment or the whole box; З2:
    the reported solution of a g the data do not determine).  ω(g) is affine, so: the vertices, the minimum on each
    edge and, for the whole box, the least-norm point when it lies inside."""
    cands = [v for v in verts]
    m = len(verts)
    edges = [(verts[i], verts[(i + 1) % m]) for i in range(m)] if m > 2 else ([(verts[0], verts[1])] if m == 2 else [])
    for p0, p1 in edges:
        w0, w1 = _omega_at(prof, p0[None], dw)[0], _omega_at(prof, p1[None], dw)[0]
        dd = w1 - w0
        den = float(dd @ dd)
        if den > 0.0:
            tau = min(1.0, max(0.0, -float(w0 @ dd) / den))
            cands.append(p0 + tau * (p1 - p0))
    if m > 2:
        gs = np.linalg.lstsq(prof["Mg"], prof["a0"], rcond=None)[0]
        if np.all(gs >= 0.0) and np.all(gs <= 1.0):
            cands.append(gs)
    cands = np.array(cands)
    norms = np.linalg.norm(_omega_at(prof, cands, dw), axis=1)
    return cands[int(np.argmin(norms))]


def _abs_range(vals):
    """Range of |x| over a convex set from the values of a linear x at its vertices (0 when x changes sign)."""
    lo, hi = float(np.min(vals)), float(np.max(vals))
    return (0.0 if lo <= 0.0 <= hi else min(abs(lo), abs(hi))), max(abs(lo), abs(hi))


def _omega_at(prof, gpts, dw):
    """ω*(g) at the given free-g points, as (m, 2) (φ = 0 when the tilt is not estimated)."""
    om = prof["a0"][None, :] - (gpts @ prof["Mg"].T if prof["free"] else 0.0)
    if dw == 1:
        om = np.concatenate([om, np.zeros((om.shape[0], 1))], axis=1)
    return om


def _full_g(prof, gpts):
    g = np.tile(prof["g_fix"], (gpts.shape[0], 1))
    for c, j in enumerate(prof["free"]):
        g[:, j] = gpts[:, c]
    return g


def fit_rotation(pairs: list, alpha_deg: float, flags_deg: dict, *, chi2_test: float = 5.99, ambiguity: float = 4.0,
                 estimate_tilt: bool = True, refine_h: bool = True, g_fixed=None, g_prior: str = "uniform",
                 g_free=(True, True), max_pairs: int = 12, g_log_prior=None) -> dict:
    """Head rotation from structures with two contours (Ж1; З1–З3; И5; І5).

    Model per pair (working mm): d = s·2h·(g ⊙ r / D + ω), ω = (sin ψ, sin φ) in the head (FH) frame; g per image
    axis is a parameter of the fit when the device is not known — inside the box [0, 1] with a uniform prior (І5;
    ``g_prior="normal"`` — the former stand-in N(0.5, 0.29²), only for the comparison); h has its prior, s = ±1
    says which contour is which side.  For every combination of signs (alternating least squares, vectorised)
    the fit minimises Σ‖d − model‖²/σ² + Σ(h − μ)²/τ² over ω, g in the box and h.

    pairs: code, d (image frame, sign arbitrary), rho (r / D, image frame), h_mu, h_sd (0 → fixed), sigma (2,) —
    SD per head axis: 2σ_contour² + asymmetry² + geometric part from D and c only; for Ar (З4) ``oblique``:
    {u, v} image-frame directions of the ramus and of the base contour — the pair is compared along v with the
    oblique projection of the model, sigma is then given in the frame (along v, across v).
    A component of sigma may be infinite: that component carries no weight.  ``sigma_g`` (optional, К5): sigma
    without the uncertainty of D — for the likelihood of g kept for the device (``g.components``).

    Each combination of signs is then integrated (І5): at its h the model is linear in (ω, g), so ω is integrated
    analytically and g over [0, 1] on a 101-point grid per axis — the evidence weighs the solution in the
    Monte-Carlo (∝ exp(−χ²/2) with the priors, И5), the posterior over g gives the mean and covariance of ω the
    Monte-Carlo draws from, and the flat set of a g the data do not determine (one pair: any g fits) — the range.
    Δχ² < ``ambiguity`` (between the minima) only marks a solution plausible: ψ and φ as ranges over the
    plausible ones (the level by the larger, «ambiguous»), the reported ω, ψ, φ, g, h and sides are those of the
    smallest plausible rotation (З2).  Each pair of the best fit is tested: χ² of its residual (2 degrees of
    freedom, 1 for a 1-D pair, at the level of ``chi2_test``) above it → «asymmetry or contour error» (З1); not
    for a single pair.  The result does not depend on the order of the two contours in the input.
    Л5: ``g_log_prior`` — the device's posterior of g from its other images (log density on the grid of І5,
    ``grid_log_density``) replaces the uniform prior of the box in the integral (evidence, posterior of g and ω); the
    deterministic point is then the posterior mode on the grid and the region of the ranges — the grid points within
    Δχ² < ``ambiguity`` of it (data and prior), instead of the flat set of the data; ``determined`` stays the data's.
    The likelihood of g kept for the device (``components``) never includes it."""
    n = len(pairs)
    if not 1 <= n <= max_pairs:
        raise ValueError(f"fit_rotation: 1…{max_pairs} pairs, got {n}")
    prior = G_PRIOR if g_prior == "normal" else None
    a = math.radians(-alpha_deg)
    R = np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])        # image → head
    F = np.tile(np.eye(2), (n, 1, 1))
    Bw = np.tile(np.eye(2), (n, 1, 1))
    for i, p in enumerate(pairs):
        if p.get("oblique") is not None:
            _, _, F[i], Bw[i] = oblique_frame(p["oblique"]["u"], p["oblique"]["v"], alpha_deg)
    d_in = np.array([F[i] @ R @ np.asarray(p["d"], float) for i, p in enumerate(pairs)])
    rho = np.array([np.asarray(p["rho"], float) for p in pairs])                      # image frame
    ex = np.einsum("nab,nb->na", Bw, (R @ np.stack([rho[:, 0], np.zeros(n)])).T)      # effect of g_x
    ey = np.einsum("nab,nb->na", Bw, (R @ np.stack([np.zeros(n), rho[:, 1]])).T)
    fit_g = g_fixed is None
    g_free = (bool(g_free[0]), bool(g_free[1]))
    free_mask = np.array([fit_g and g_free[0], fit_g and g_free[1]])
    g_ref = np.asarray(g_fixed if g_fixed is not None else (0.5, 0.5), float)
    canon = np.array([canonical_sign(d_in[i], g_ref[0] * ex[i] + g_ref[1] * ey[i]) for i in range(n)])
    d = d_in * canon[:, None]
    mu = np.array([p["h_mu"] for p in pairs], float)
    tau = np.array([p.get("h_sd") or 0.0 for p in pairs], float)
    sig = np.array([p["sigma"] for p in pairs], float)
    w = 1.0 / sig ** 2
    fixed_h = (tau <= 0.0) | (not refine_h)
    prior_w = np.where(fixed_h, 0.0, 1.0 / np.where(fixed_h, 1.0, tau) ** 2)
    dw = 2 if estimate_tilt else 1

    S = np.array(list(itertools.product((1.0, -1.0), repeat=n)))                      # (K, n)
    K = S.shape[0]
    h = np.broadcast_to(mu, (K, n)).copy()
    om = np.zeros((K, 2))
    g = np.tile(g_ref, (K, 1))
    for _ in range(400):
        om_new, g_new = _linear_step(S * 2.0 * h, d, w, ex, ey, Bw, g_fixed, fit_g, estimate_tilt, prior, g_free)
        v = (g_new[:, None, 0, None] * ex[None] + g_new[:, None, 1, None] * ey[None]
             + np.einsum("nab,kb->kna", Bw, om_new))                                                   # (K, n, 2)
        num = (S[..., None] * 2.0 * v * d[None] * w[None]).sum(-1) + prior_w * mu
        den = (4.0 * v * v * w[None]).sum(-1) + prior_w
        h_new = np.where(fixed_h, mu, num / np.where(den > 0, den, 1.0))
        h_new = np.maximum(h_new, 1.0)
        done = (np.max(np.abs(h_new - h)) < 1e-9 and np.max(np.abs(om_new - om)) < 1e-12
                and np.max(np.abs(g_new - g)) < 1e-10)
        h, om, g = h_new, om_new, g_new
        if done:
            break
    v = g[:, None, 0, None] * ex[None] + g[:, None, 1, None] * ey[None] + np.einsum("nab,kb->kna", Bw, om)
    r = d[None] - S[..., None] * 2.0 * h[..., None] * v
    hterm = (prior_w * (h - mu) ** 2).sum(1)
    obj = (r * r * w[None]).sum((1, 2)) + hterm
    if fit_g and prior is not None:
        obj = obj + ((((g - prior[0]) / prior[1]) ** 2) * free_mask[None]).sum(1)

    # ---- every combination near the best: integrate over g (І5), merge combinations that give one solution (the
    # same ω, g, h — e.g. a coincident pair, d = 0, either sign), keep the best MC_MAX_SOLUTIONS distinct ones
    order = [int(k) for k in np.argsort(obj, kind="stable") if obj[k] - obj.min() < MC_DELTA_MAX]
    groups, by_key = [], {}
    for k in order:
        key = (tuple(np.round(om[k], 9)), tuple(np.round(g[k], 9)), tuple(np.round(h[k], 7)))
        if key in by_key:
            by_key[key]["members"].append(k)
            continue
        if len(groups) >= MC_MAX_SOLUTIONS:
            continue
        grp = {"k": k, "members": [k]}
        groups.append(grp)
        by_key[key] = grp
    sols = []
    use_grid = g_log_prior is not None and fit_g and bool(np.all(free_mask))
    for grp in groups:
        k = grp["k"]
        prof = _profile(S[k], h[k], g[k], free_mask, d, w, ex, ey, Bw, estimate_tilt, float(hterm[k]), prior,
                        det_thr=ambiguity, log_prior=g_log_prior if use_grid else None)
        chi = prof["chi"]
        # with the device prior χ² carries −2 log p(g): the box minimum of the data alone is not comparable
        cmin = float(chi.min()) if prof["with_prior"] else float(min(chi.min(), obj[k]))
        lp = -0.5 * (chi - cmin)
        pw = np.exp(lp) * prof["wt"]
        Ig = float(pw.sum())
        gm = (pw @ prof["pts"]) / Ig if prof["free"] else np.zeros(0)
        gc = ((prof["pts"] - gm).T * pw) @ (prof["pts"] - gm) / Ig if prof["free"] else np.zeros((0, 0))
        mean_om = _omega_at(prof, gm[None, :] if prof["free"] else np.zeros((1, 0)), dw)[0]
        Mg = prof["Mg"]
        cov_g_om = np.zeros((2, 2))
        if prof["free"]:
            cg = Mg @ gc @ Mg.T
            cov_g_om[:dw, :dw] = cg
        # the deterministic point: the box minimum when the data determine g, else the smallest rotation of the
        # flat set (З2); the region — that point and the vertices of the flat set (ω is affine on it, so its
        # extremes are there), for the ranges
        verts, determined = _flat_set(prof, g[k])
        if prof["with_prior"]:
            # Л5: the posterior mode of g on the grid, the region — every node within Δχ² < ambiguity of it (data and
            # prior); ω is affine in g, so its extremes over the region are among the nodes with the extreme ω
            # components or the largest |ω|
            i0 = int(np.argmin(chi))
            det_g = _full_g(prof, prof["pts"][i0:i0 + 1])[0]
            det_om = _omega_at(prof, prof["pts"][i0:i0 + 1], dw)[0]
            sel = np.flatnonzero(chi - chi[i0] < ambiguity)
            om_sel = _omega_at(prof, prof["pts"][sel], dw)
            keep_i = {int(np.argmin(om_sel[:, 0])), int(np.argmax(om_sel[:, 0])), int(np.argmin(om_sel[:, 1])),
                      int(np.argmax(om_sel[:, 1])), int(np.argmax((om_sel ** 2).sum(1)))}
            idx = sel[sorted(keep_i)]
            region_om = np.concatenate([det_om[None], _omega_at(prof, prof["pts"][idx], dw)])
            region_g = np.concatenate([det_g[None], _full_g(prof, prof["pts"][idx])])
        elif determined:
            det_om, det_g = om[k].copy(), g[k].copy()
            region_om, region_g = det_om[None], det_g[None]
        else:
            p_min = _min_norm_point(prof, verts, dw)
            det_om, det_g = _omega_at(prof, p_min[None], dw)[0], _full_g(prof, p_min[None])[0]
            region_om = np.concatenate([det_om[None], _omega_at(prof, verts, dw)])
            region_g = np.concatenate([det_g[None], _full_g(prof, verts)])
        cov_cond, _ = _gn_cov(S[k], h[k], det_om, det_g, d, ex, ey, Bw, sig, tau, tau <= 0.0, False, estimate_tilt,
                              None, (False, False))
        logev = -0.5 * cmin + math.log(max(Ig, 1e-300)) - 0.5 * prof["logdet_F"]
        se_g = [None, None]
        for c, jx in enumerate(prof["free"]):
            se_g[jx] = float(math.sqrt(max(gc[c, c], 0.0)))
        sols.append({"k": k, "members": grp["members"], "logdet_F": prof["logdet_F"],
                     "omega": np.asarray(det_om, float), "g": np.asarray(det_g, float),
                     "omega_mc": np.asarray(mean_om, float), "cov_omega": cov_cond + cov_g_om, "g_se": se_g,
                     "g_unc": prof["unconstrained"], "chi2_min": cmin, "logev": logev + math.log(len(grp["members"])),
                     "region_om": region_om, "region_g": region_g, "determined": determined})
    best_chi = min(x["chi2_min"] for x in sols)
    for x in sols:
        x["delta"] = x["chi2_min"] - best_chi
        x["plausible"] = bool(x["delta"] < ambiguity)
    lmax = max(x["logev"] for x in sols)
    wsum = sum(math.exp(x["logev"] - lmax) for x in sols)
    for x in sols:
        x["weight"] = math.exp(x["logev"] - lmax) / wsum
    plaus = [x for x in sols if x["plausible"]]
    # К5: for accumulating g by device — the WHOLE likelihood of g of this image: for every combination of sides the
    # 2×2 matrix of g after ω is eliminated (Schur complement, ``H``), the vector ``b`` and χ²_min, so that
    # χ²_k(g) = χ²_min + (g − g*)ᵀ H (g − g*), H g* = b — with a rank-1 H (a 2-D pair with an oblique Ar pair) that is
    # a linear constraint on g, with full rank it carries the correlation of g_x and g_y too; and the weight of the
    # combination at a FIXED g (ω integrated: |F|^−½, × the combinations it stands for), not after integrating over g —
    # otherwise the uniform prior of g would enter once per image instead of once per device.  σ of the pairs here
    # without the uncertainty of D (``sigma_g``): D is one for the device.  The mirror of a combination (all sides
    # flipped, g → −g) stays: near the box it adds nothing unless g ≈ 0, where it says the same.
    components, unc_dominant = None, None
    if fit_g:
        sig_g = np.array([p.get("sigma_g", p["sigma"]) for p in pairs], float)
        w_g = 1.0 / sig_g ** 2
        comps = []
        for x in sols:
            k = x["k"]
            pg = _profile(S[k], h[k], g[k], free_mask, d, w_g, ex, ey, Bw, estimate_tilt, float(hterm[k]), None,
                          det_thr=ambiguity)
            H2, b2 = np.zeros((2, 2)), np.zeros(2)
            for c, j in enumerate(pg["free"]):
                b2[j] = float(pg["bvec"][c])
                for c2, j2 in enumerate(pg["free"]):
                    H2[j, j2] = float(pg["H"][c, c2])
            H2 = (H2 + H2.T) / 2.0
            lam, V = np.linalg.eigh(H2)
            keep = lam > 1e-9 * max(1.0, float(lam.max()) if lam.size else 1.0)
            Hp = (V[:, keep] / lam[keep]) @ V[:, keep].T if np.any(keep) else np.zeros((2, 2))
            chi2_min = float(pg["c0"] - b2 @ Hp @ b2 + pg["h_term"])
            unc = pg["unconstrained"]
            comps.append({"H": H2.tolist(), "b": b2.tolist(), "chi2_min": chi2_min,
                          "log_weight": -0.5 * pg["logdet_F"] + math.log(len(x["members"])), "rank": int(keep.sum()),
                          "value": None if unc is None else unc["value"], "se": None if unc is None else unc["se"],
                          "cov": None if unc is None else unc["cov"], "_k": k})
        if comps and max(c_["rank"] for c_ in comps) > 0:
            # what weighs nowhere in the box against the rest is left out (the JSON stays small)
            t_ = np.linspace(0.0, 1.0, 41)
            gg = np.stack(np.meshgrid(t_, t_, indexing="ij"), -1).reshape(-1, 2)
            ll = np.array([c_["log_weight"] - 0.5 * component_chi2(c_, gg) for c_ in comps])
            top = ll.max(1)
            comps = [c_ for c_, t_k in zip(comps, top) if t_k >= top.max() - 50.0]
            lw0 = max(c_["log_weight"] for c_ in comps)
            for c_ in comps:
                c_["log_weight"] -= lw0
            # the single estimate for display: one combination of sides (a mirror pair counted as one, shown by the
            # member the box speaks for) with ≥ 95 % of the weight the fit gives it, full rank — ĝ and SE without
            # any prior
            by_k = {x["k"]: x for x in sols}
            full = {c_["_k"]: c_ for c_ in comps if c_["value"] is not None}
            by_signs = {tuple(S[k_]): c_ for k_, c_ in full.items()}
            merged = {}
            for k_, c_ in full.items():
                mir = by_signs.get(tuple(-S[k_]))
                pair = c_ if mir is None or (by_k[k_]["weight"], -k_) >= (by_k[mir["_k"]]["weight"], -mir["_k"]) else mir
                merged.setdefault(pair["_k"], [pair, 0.0])[1] += by_k[k_]["weight"]
            tot_box = sum(by_k[c_["_k"]]["weight"] for c_ in comps)
            if merged:
                top_c, top_w = max(merged.values(), key=lambda v_: v_[1])
                if top_w >= 0.95 * tot_box:
                    unc_dominant = {"value": top_c["value"], "se": top_c["se"]}
            components = [{k_: v_ for k_, v_ in c_.items() if k_ != "_k"}
                          for c_ in sorted(comps, key=lambda c_: -c_["log_weight"])]
    # reported (З2): the smallest rotation among the plausible solutions, then the better fit
    nmin = min(float(np.linalg.norm(x["omega"])) for x in plaus)
    rep = min((x for x in plaus if float(np.linalg.norm(x["omega"])) <= nmin + 1e-12),
              key=lambda x: (x["chi2_min"], x["k"]))
    best = min(sols, key=lambda x: (x["chi2_min"], x["k"]))
    b = best["k"]
    # residuals of the best fit at its deterministic point
    vb = (best["g"][0] * ex + best["g"][1] * ey + np.einsum("nab,b->na", Bw, best["omega"]))
    rb = d - S[b][:, None] * 2.0 * h[b][:, None] * vb
    z2 = (rb / sig) ** 2
    chi2 = z2.sum(1)
    dof = np.isfinite(sig).sum(1)
    failed = ([p["code"] for p, c, k_ in zip(pairs, chi2, dof) if c > chi2_same_level(chi2_test, int(k_))]
              if n >= 2 else [])
    # ranges over the plausible solutions: ω is affine on the region of each, so |ψ| and |φ| run from 0 (a sign
    # change inside it) or the nearer vertex to the farther one; the total from the smallest rotation of the region
    def _deg(x):
        return math.degrees(math.asin(min(1.0, abs(x))))

    psi_lo = psi_hi = phi_lo = phi_hi = tot_lo = tot_hi = None
    for x in plaus:
        r_ = x["region_om"]
        a_lo, a_hi = _abs_range(r_[:, 0])
        b_lo, b_hi = _abs_range(r_[:, 1])
        t_lo = math.hypot(_deg(x["omega"][0]), _deg(x["omega"][1]) if estimate_tilt else 0.0)
        t_hi = max(math.hypot(_deg(o[0]), _deg(o[1]) if estimate_tilt else 0.0) for o in r_)
        psi_lo = _deg(a_lo) if psi_lo is None else min(psi_lo, _deg(a_lo))
        psi_hi = _deg(a_hi) if psi_hi is None else max(psi_hi, _deg(a_hi))
        phi_lo = _deg(b_lo) if phi_lo is None else min(phi_lo, _deg(b_lo))
        phi_hi = _deg(b_hi) if phi_hi is None else max(phi_hi, _deg(b_hi))
        tot_lo = t_lo if tot_lo is None else min(tot_lo, t_lo)
        tot_hi = t_hi if tot_hi is None else max(tot_hi, t_hi)
    psi_rng = [float(psi_lo), float(psi_hi)]
    phi_rng = [float(phi_lo), float(phi_hi)] if estimate_tilt else None
    ambiguous = psi_rng[1] - psi_rng[0] >= 0.1 or (estimate_tilt and phi_rng[1] - phi_rng[0] >= 0.1)
    psi = _asin_deg(abs(float(rep["omega"][0])))
    phi = _asin_deg(abs(float(rep["omega"][1]))) if estimate_tilt else None
    kr = rep["k"]
    return {
        "omega": [float(rep["omega"][0]), float(rep["omega"][1])],
        "psi_deg": psi, "phi_deg": phi, "total_deg": math.hypot(psi, phi or 0.0),
        "psi_range_deg": psi_rng, "phi_range_deg": phi_rng, "total_range_deg": [float(tot_lo), float(tot_hi)],
        "ambiguous": bool(ambiguous),
        "level_psi": level_of(psi_rng[1], flags_deg), "level_phi": level_of(phi_rng[1] if estimate_tilt else None,
                                                                            flags_deg),
        "g": {"value": [float(rep["g"][0]), float(rep["g"][1])], "se": rep["g_se"], "fitted": fit_g,
              "fitted_axes": [bool(x) for x in free_mask], "determined": bool(rep["determined"]),
              "unconstrained": unc_dominant, "components": components,
              "prior": "device_grid" if use_grid else "normal_stand_in" if prior is not None else "uniform"},
        "h_mm": {p["code"]: float(x) for p, x in zip(pairs, h[kr])},
        # sign of every pair relative to the INPUT d: reported solution and all plausible ones (far − near = s·d)
        "signs": {p["code"]: int(S[kr][i] * canon[i]) for i, p in enumerate(pairs)},
        "plausible_signs": {p["code"]: sorted({int(S[x["k"]][i] * canon[i]) for x in plaus})
                            for i, p in enumerate(pairs)},
        "solutions": [{"omega": [float(x["omega"][0]), float(x["omega"][1])],
                       "omega_mc": [float(x["omega_mc"][0]), float(x["omega_mc"][1])],
                       "g": [float(x["g"][0]), float(x["g"][1])], "cov_omega": x["cov_omega"].tolist(),
                       "weight": x["weight"], "plausible": x["plausible"], "delta_chi2": float(x["delta"]),
                       "region": [[float(a_[0]), float(a_[1]), float(b_[0]), float(b_[1])]
                                  for a_, b_ in zip(x["region_om"], x["region_g"])]}
                      for x in sols],
        "chi2": {p["code"]: float(c) for p, c in zip(pairs, chi2)},
        "chi2_threshold": {p["code"]: chi2_same_level(chi2_test, int(k_)) for p, k_ in zip(pairs, dof)},
        "chi2_failed": failed,
        "residual_head_mm": {p["code"]: [float(x) for x in F[i].T @ (rb[i] * canon[i])]
                             for i, p in enumerate(pairs)},
        "residual_sigma": {p["code"]: [float(rb[i][0] / sig[i][0]), float(rb[i][1] / sig[i][1])]
                           for i, p in enumerate(pairs)},
        "objective": float(best["chi2_min"]),
        "best_is_reported": bool(rep is best),
    }


def component_chi2(comp, g) -> np.ndarray:
    """К5: χ²_k(g) of one combination of sides at points g (m, 2): χ²_min + (g − g*)ᵀ H (g − g*), H g* = b (any g*:
    with a singular H the χ² is flat along its null directions — a rank-1 H is a linear constraint on g)."""
    H = np.asarray(comp["H"], float)
    H = (H + H.T) / 2.0
    b = np.asarray(comp["b"], float)
    lam, V = np.linalg.eigh(H)
    keep = lam > 1e-9 * max(1.0, float(lam.max()))
    gs = V[:, keep] @ ((V[:, keep].T @ b) / lam[keep]) if np.any(keep) else np.zeros(2)
    dg = np.atleast_2d(np.asarray(g, float)) - gs
    return float(comp["chi2_min"]) + np.einsum("mi,ij,mj->m", dg, H, dg)


def _as_components(e):
    """The likelihood components of one image's g_estimate: К5 (H, b, χ²_min, log_weight); the format of 0.5.0
    (ĝ, covariance and posterior weight of each combination) and a bare {value, se} are read as Gaussians."""
    if not e:
        return None
    comps = e.get("components")
    if comps:
        if all("H" in c_ for c_ in comps):          # a rank-0 combination stays: a constant term of the image's sum
            return comps if any(int(c_.get("rank", 2)) > 0 for c_ in comps) else None
        out = []
        for c_ in comps:                                 # 0.5.0: w·N(ĝ, C) = exp(log w − ½ log|C| − ½ χ²)
            C = np.asarray(c_["cov"], float) if c_.get("cov") is not None else np.diag(np.asarray(c_["se"], float) ** 2)
            Hi = np.linalg.inv(C)
            out.append({"H": Hi.tolist(), "b": (Hi @ np.asarray(c_["value"], float)).tolist(), "chi2_min": 0.0,
                        "log_weight": math.log(max(float(c_.get("weight", 1.0)), 1e-300)) - 0.5 * float(
                            np.linalg.slogdet(C)[1]), "rank": 2})
        return out
    v, se = e.get("value"), e.get("se")
    if v is None or se is None:
        return None
    H = np.zeros((2, 2))
    b = np.zeros(2)
    for j in (0, 1):
        if v[j] is not None and se[j] is not None and float(se[j]) > 0.0:
            H[j, j] = 1.0 / float(se[j]) ** 2
            b[j] = H[j, j] * float(v[j])
    if not np.any(H):
        return None
    return [{"H": H.tolist(), "b": b.tolist(), "chi2_min": 0.0, "log_weight": 0.0, "rank": int((np.diag(H) > 0).sum())}]


def _shortest_interval(t, dens, level: float = 0.95, fine: int = 4001):
    """The shortest interval holding ``level`` of a density on [0, 1] given at the nodes t (review of К: the cumulative
    sum of the Simpson-weighted node masses missed the ends — g = 1, a usual value, was never inside — and an
    equal-tailed interval excludes the edge where the mode sits).  The density is interpolated linearly between the
    nodes and integrated exactly (trapezoid on a fine grid); among the shortest intervals the most central one."""
    x = np.linspace(0.0, 1.0, fine)
    f = np.maximum(np.interp(x, t, np.maximum(np.asarray(dens, float), 0.0)), 0.0)
    cdf = np.concatenate([[0.0], np.cumsum((f[1:] + f[:-1]) / 2.0 * np.diff(x))])
    if cdf[-1] <= 0.0:
        return [0.0, 1.0]
    cdf /= cdf[-1]
    lo_c = cdf[cdf <= 1.0 - level + 1e-12]
    a = x[: len(lo_c)]
    b = np.interp(lo_c + level, cdf, x)
    width = b - a
    best = width.min()
    near = np.flatnonzero(width <= best + 1e-6)
    mean = float((x * f).sum() / f.sum())
    k = near[np.argmin(np.abs((a[near] + b[near]) / 2.0 - mean))]
    lo_, hi_ = float(a[k]), float(min(1.0, b[k]))
    # an end within a thousandth of the box edge is the edge (the interpolation leaves ~10⁻⁵ short of it)
    return [0.0 if lo_ < 1e-3 else lo_, 1.0 if hi_ > 1.0 - 1e-3 else hi_]


def g_log_likelihood(estimates, d_device_mm: float, pts=None) -> tuple[np.ndarray, int]:
    """К5, Л5: the log of the product of the images' likelihoods of g at the points ``pts`` (default the grid of І5),
    g at the device's D — an image kept at its own D (``d_ref_mm``) is rescaled, g_i = g · D_i / D_dev (the doubling
    sees only g / D).  Per image the sum over its combinations of sides of exp(log_weight − χ²_k(g)/2).  Returns
    (log L, the number of images that carry a likelihood)."""
    if pts is None:
        pts = _grid(2)[0]
    LL = np.zeros(len(pts))
    n = 0
    for e in estimates:
        comps = _as_components(e)
        if not comps:
            continue
        d_i = (e or {}).get("d_ref_mm")
        a = (float(d_i) / float(d_device_mm)) if d_i else 1.0
        terms = np.array([float(c_["log_weight"]) - 0.5 * component_chi2(c_, pts * a) for c_ in comps])
        top = terms.max(0)
        LL += top + np.log(np.exp(terms - top).sum(0))
        n += 1
    return LL, n


def grid_log_density(log_lik) -> np.ndarray:
    """Л5: a log likelihood on the grid of І5 → a log density on [0, 1]² (the uniform prior once, Simpson weights):
    Σ exp(·) · w = 1."""
    _, wt = _grid(2)
    ll = np.asarray(log_lik, float)
    m = float(np.max(ll))
    return ll - m - math.log(float(np.sum(np.exp(ll - m) * wt)))


def _cell_weights() -> np.ndarray:
    """The cells of the grid of І5 on [0, 1]²: trapezoid (a half cell at the box edges) — what a node stands for when
    the mass is counted node by node (огляд кроку 3, 11: Simpson's alternating 4/3 and 2/3 put 92–98 % of the mass
    in a «95 %» region of a sharp density)."""
    step = 1.0 / (G_GRID - 1)
    w1 = np.full(G_GRID, step)
    w1[0] = w1[-1] = step / 2.0
    return np.outer(w1, w1).ravel()


def hpd_mask(log_density, level: float = 0.95) -> np.ndarray:
    """Л5: the highest-density region on the grid of І5 holding ``level`` of the mass (trapezoid cells): nodes by
    density from the top until the mass reaches the level — every node as dense as the last one too (a flat density
    is the whole box, not an arbitrary 95 % of its nodes)."""
    wt = _cell_weights()
    dens = np.exp(np.asarray(log_density, float) - float(np.max(log_density)))
    mass = dens * wt
    order = np.argsort(-dens, kind="stable")
    cum = np.cumsum(mass[order]) / float(mass.sum())
    k = min(int(np.searchsorted(cum, level - 1e-12)), len(order) - 1)
    return dens >= dens[order[k]] * (1.0 - 1e-9)


def g_log10_bayes_factor(log_lik, log_density) -> float:
    """Л5, for the report only: log10 of ∫ L·p / ∫ L·1 on the grid of І5 — how much better a density p of g (the
    device's) explains an image's likelihood L of g than the uniform prior on [0, 1]²; 0 when the image says nothing
    about g, negative when the image's g lies where the device's density is thin."""
    _, wt = _grid(2)
    ll = np.asarray(log_lik, float)
    lik = np.exp(ll - float(np.max(ll))) * wt
    num = float(np.sum(lik * np.exp(np.asarray(log_density, float))))
    return float(np.log10(max(num, 1e-300) / float(np.sum(lik))))


def g_prior_moments(log_density) -> dict:
    """Л5: the mean, the RMS and the SD per axis of a density of g on the grid of І5."""
    pts, wt = _grid(2)
    p = np.exp(np.asarray(log_density, float) - float(np.max(log_density))) * wt
    p /= p.sum()
    mean = p @ pts
    rms = np.sqrt(p @ pts ** 2)
    return {"mean": mean, "rms": rms, "sd": np.sqrt(np.maximum(rms ** 2 - mean ** 2, 0.0))}


def combine_g(estimates, d_device_mm: float | None = None, d_known: bool = False, d_range_mm=None,
              ambiguity: float = 4.0, determined_max_width: float = 0.5) -> dict:
    """К5 (З3, І5): g of one device from its images — the product of the images' likelihoods of g on ONE grid
    [0, 1]² (101 × 101): per image the sum over its combinations of sides of exp(log_weight − χ²_k(g)/2) (the weights
    at a fixed g), the uniform prior of g once for the device.  So a rank-1 image (a 2-D pair with an oblique Ar pair)
    adds its linear constraint and a full-rank one the correlation of g_x and g_y — nothing is thrown away.
    D is one for the device: ``d_device_mm`` (its profile, else the images' own D, else 1440 mm); an image kept at its
    own D (``d_ref_mm``) is rescaled — the doubling sees only g / D, so g at D_dev = g_i · D_dev / D_i.  An unknown D
    (``d_range_mm``, uniform) enters ONCE, as a factor on the result (``d_factor_range``, ``se_total``), not in σ of
    each image (it would shrink as 1/√N).
    estimates: g_estimate dicts of the images (components, d_ref_mm; or the 0.5.0 formats).  Returns the mode
    (``value``), posterior mean, SD and the shortest 95 % interval per axis, ``determined`` per axis — Л5: a flag for
    the report only, the interval no wider than ``determined_max_width`` (verify; for U(0, 1) it is 0.95) — and the
    number of images; ``se_curvature`` — the former rule (SE from the curvature at the mode ≤ 0.5), for information:
    SD of U(0, 1) itself is 0.29, and at an edge mode (g = 1) the curvature means nothing."""
    out = {"value": [None, None], "mean": [None, None], "sd": [None, None], "ci95": [None, None],
           "determined": [False, False], "n": 0, "n_axis": [0, 0], "method": "grid_product", "grid": G_GRID,
           "d_device_mm": None, "d_known": bool(d_known), "d_factor_range": None, "se_total": [None, None],
           "value_range_d": [None, None], "se_curvature": [None, None], "ci95_width": [None, None],
           "determined_max_width": float(determined_max_width)}
    items = []
    for e in estimates:
        comps = _as_components(e)
        if comps:
            items.append((comps, (e or {}).get("d_ref_mm")))
    if not items:
        return out
    d_dev = float(d_device_mm) if d_device_mm is not None else next(
        (float(d_) for _, d_ in items if d_ is not None), 1440.0)
    out["d_device_mm"] = d_dev
    t = np.linspace(0.0, 1.0, G_GRID)
    pts, wt = _grid(2)
    LL, _ = g_log_likelihood([{"components": comps, "d_ref_mm": d_i} for comps, d_i in items], d_dev, pts)
    for comps, d_i in items:
        Hs = sum(np.asarray(c_["H"], float) for c_ in comps)
        for j in (0, 1):
            out["n_axis"][j] += int(Hs[j, j] > 0.0)
    out["n"] = len(items)
    post = np.exp(LL - LL.max()) * wt
    post /= post.sum()
    P2 = post.reshape(G_GRID, G_GRID)
    i_max = int(np.argmax(LL))
    mode = pts[i_max].copy()
    ix, iy = np.unravel_index(i_max, (G_GRID, G_GRID))
    L2 = LL.reshape(G_GRID, G_GRID)
    step = float(t[1] - t[0])
    for j, (i_, line) in enumerate(((ix, L2[:, iy]), (iy, L2[ix, :]))):
        if 0 < i_ < G_GRID - 1:                                # a parabola through the neighbours (interior only)
            y0, y1, y2 = line[i_ - 1], line[i_], line[i_ + 1]
            den = y0 - 2.0 * y1 + y2
            if den < 0.0:
                mode[j] = float(t[i_] + 0.5 * step * (y0 - y2) / den)
    marg = [P2.sum(1), P2.sum(0)]
    wt1 = _grid(1)[1]                           # Simpson weights of one axis: the marginal density is mass / weight
    # the curvature of χ² of the device at its mode — Σ over images of the mixture's curvature (responsibility-weighted
    # H minus the spread of the gradients) — gives each axis its SE after the other axis is profiled; reported for
    # information only (``se_curvature``).  Л5: «determined» is the width of the shortest 95 % interval (below), not
    # this SE — SE 0.5 is too large (the SD of U(0, 1) is 0.29) and the curvature at a mode on the edge means nothing.
    # (The box alone does not determine an axis: a line g_x + g_y = c crossing it leaves both free.)  One image keeps
    # its own rule (І5: χ² changing by less than Δχ² of ambiguity along a direction) — it sets the rotation ranges
    A = np.zeros((2, 2))
    for comps, d_i in items:
        a_ = (float(d_i) / d_dev) if d_i else 1.0
        lk, grads, Hs_ = [], [], []
        for c_ in comps:
            Hk = np.asarray(c_["H"], float) * a_ ** 2               # χ² in g of the device: g_image = a·g
            Hk = (Hk + Hk.T) / 2.0
            lam_, V_ = np.linalg.eigh(np.asarray(c_["H"], float))
            keep_ = lam_ > 1e-9 * max(1.0, float(lam_.max()))
            bk = np.asarray(c_["b"], float)
            gs_ = V_[:, keep_] @ ((V_[:, keep_].T @ bk) / lam_[keep_]) if np.any(keep_) else np.zeros(2)
            dg_ = a_ * mode - gs_
            lk.append(float(c_["log_weight"]) - 0.5 * float(component_chi2(c_, (a_ * mode)[None])[0]))
            grads.append(-a_ * (np.asarray(c_["H"], float) @ dg_))   # ∇ of l_k = lw − χ²_k/2 in g of the device
            Hs_.append(Hk)
        lk = np.array(lk)
        r_ = np.exp(lk - lk.max())
        r_ /= r_.sum()
        gr = np.array(grads)
        m_g = r_ @ gr
        A += sum(r_k * H_k for r_k, H_k in zip(r_, Hs_)) - ((gr * r_[:, None]).T @ gr - np.outer(m_g, m_g))
    lamA, VA = np.linalg.eigh((A + A.T) / 2.0)
    se_curv = [float(math.sqrt(float(np.sum(VA[j, :] ** 2 / np.maximum(lamA, 1e-12))))) for j in (0, 1)]
    out["se_curvature"] = se_curv
    sd_d = None
    if not d_known and d_range_mm is not None:
        lo_d, hi_d = float(d_range_mm[0]), float(d_range_mm[1])
        out["d_factor_range"] = [lo_d / d_dev, hi_d / d_dev]
        sd_d = (hi_d - lo_d) / math.sqrt(12.0) / d_dev
    for j in (0, 1):
        m_ = marg[j] / marg[j].sum()
        mean = float(m_ @ t)
        sd = float(math.sqrt(max(float(m_ @ (t - mean) ** 2), 0.0)))
        out["value"][j] = float(min(1.0, max(0.0, mode[j])))
        out["mean"][j], out["sd"][j], out["ci95"][j] = mean, sd, _shortest_interval(t, marg[j] / wt1, 0.95)
        out["ci95_width"][j] = float(out["ci95"][j][1] - out["ci95"][j][0])
        out["determined"][j] = bool(out["n_axis"][j] > 0 and out["ci95_width"][j] <= float(determined_max_width) + 1e-9)
        out["se_total"][j] = float(math.hypot(sd, mean * sd_d)) if sd_d is not None else sd
        if out["d_factor_range"] is not None:
            out["value_range_d"][j] = [min(1.0, out["value"][j] * out["d_factor_range"][0]),
                                       min(1.0, out["value"][j] * out["d_factor_range"][1])]
    return out


def _gn_cov(s, h, om, g, d, ex, ey, Bw, sig, tau, fixed_h, fit_g, estimate_tilt, prior, free_mask=(True, True)):
    """Gauss–Newton covariance at one solution: (JᵀJ)⁻¹ over ω, the fitted g and the free h (the h with its prior;
    a g with the former normal stand-in only when ``prior`` is given — under І5 the uncertainty of g enters by
    integration over the box instead).  Returns the 2×2 covariance of ω (zeros for a component that is not
    estimated) and the SE of g (None for an axis that is not fitted)."""
    n = len(h)
    cols = [("om", 0)] + ([("om", 1)] if estimate_tilt else [])
    if fit_g:
        cols += [("g", j) for j in (0, 1) if free_mask[j]]
    cols += [("h", i) for i in range(n) if not fixed_h[i]]
    rows = []
    for i in range(n):
        v = g[0] * ex[i] + g[1] * ey[i] + Bw[i] @ om
        for ax in (0, 1):
            row = np.zeros(len(cols))
            for c, (kind, j) in enumerate(cols):
                if kind == "om":
                    row[c] = -s[i] * 2.0 * h[i] * Bw[i][ax, j]
                elif kind == "g":
                    row[c] = -s[i] * 2.0 * h[i] * (ex[i][ax] if j == 0 else ey[i][ax])
                elif kind == "h" and j == i:
                    row[c] = -s[i] * 2.0 * v[ax]
            rows.append(row / sig[i][ax])
    for c, (kind, j) in enumerate(cols):
        if kind == "h":
            row = np.zeros(len(cols))
            row[c] = 1.0 / tau[j]
            rows.append(row)
        elif kind == "g" and prior is not None:
            row = np.zeros(len(cols))
            row[c] = 1.0 / prior[1]
            rows.append(row)
    J = np.array(rows)
    cov = np.linalg.pinv(J.T @ J)
    cov_om = np.zeros((2, 2))
    idx = [c for c, (kind, _) in enumerate(cols) if kind == "om"]
    for a_, ca in enumerate(idx):
        for b_, cb in enumerate(idx):
            cov_om[cols[ca][1], cols[cb][1]] = cov[ca, cb]
    g_se = None
    if fit_g:
        g_se = [None, None]
        for c, (kind, j) in enumerate(cols):
            if kind == "g":
                g_se[j] = float(math.sqrt(max(cov[c, c], 0.0)))
    return cov_om, g_se
