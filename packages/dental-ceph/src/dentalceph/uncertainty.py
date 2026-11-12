"""Monte-Carlo propagation of landmark uncertainty to every measurement.

Each landmark gets a 2x2 covariance (mm²) in the module frame.  Sources, highest priority first:
  1. ``--sigma-mm`` (isotropic, for experiments);
  2. covariance supplied with the landmark (model prediction, stage 3);
  3. configs/uncertainty.yaml ``sigma_mm.per_landmark`` / ``sigma_mm.default``.
Extra terms:
* two contours: σ = factor · |residual| along the doubling direction (decision 30.10, B6);
* one contour of a bilateral structure: the two-point mixture of Ж3 (bilateral.Mixture) — the true
  midpoint is the found contour ∓ half the predicted doubling, side unknown (±1 with probability ½); a draw in
  which the second Ar would lie beyond Ba is impossible and rejected whole, then replaced (К1);
* FOP not through the first premolar (PM2 / other): angular jitter of the FOP (B10);
* unknown pixel aspect (Ж5): every y coordinate × a, a uniform in ``aspect_ratio_unknown_range`` (with a ruler —
  across the ruler, ``stretch_aspect``).
Without a trusted mm scale the run is in the working units of the image; σ given in mm is converted
with the rough anatomical scale (U1, measure.py) — for the intervals only (Ж5).
Landmarks are sampled independently (correlations between landmarks are not modelled — assumption).
A landmark without sigma is kept fixed; an interval is reported only for a measurement whose points
all have a sigma (measure.py decides).
"""

from __future__ import annotations

import math

import numpy as np

from .analyses import evaluate
from .geometry import primitives as P
from .geometry.constructs import build_computed


def base_covariance(cfg, code: str, sigma_override: float | None, supplied: dict | None):
    if sigma_override is not None:
        return np.eye(2) * float(sigma_override) ** 2, "cli"
    if supplied and supplied.get(code) is not None:
        return np.asarray(supplied[code], dtype=float), "landmark"
    sig = (cfg.uncertainty.get("sigma_mm") or {})
    per = (sig.get("per_landmark") or {}).get(code)
    if per is not None:
        if isinstance(per, (int, float)):
            return np.eye(2) * float(per) ** 2, "config"
        sx, sy = per["sigma_mm"]
        ang = np.radians(per.get("angle_deg", 0.0))
        r = np.array([[np.cos(ang), -np.sin(ang)], [np.sin(ang), np.cos(ang)]])
        return r @ np.diag([sx ** 2, sy ** 2]) @ r.T, "config"
    if sig.get("default") is not None:
        return np.eye(2) * float(sig["default"]) ** 2, "config"
    return None, None


def _sample(rng, mean, cov, n):
    if cov is None or not np.any(cov):
        return np.broadcast_to(mean, (n, 2)).copy()
    w, v = np.linalg.eigh(cov)
    l = v @ np.diag(np.sqrt(np.clip(w, 0.0, None)))
    return mean + rng.standard_normal((n, 2)) @ l.T


MAX_DRAW_ROUNDS = 20      # К1: rounds of n draws at most to replace the rejected ones (technical; one side of Ar is
                          # always possible on a normal anatomy, so the acceptance is ≥ ~½ and 2–3 rounds suffice)


def prior_weights(parts) -> tuple:
    """М2: the weights of all the draws so far with the prior of the mid-sagittal Ar, when the mixture carries one
    (``log_prior`` and ``prior_group`` per draw of a single contour of Ar: +1 — the visible contour is the posterior
    one, −1 — the anterior).  ``side`` (as decided): each hypothesis' share is Σ w·π over its draws (the likelihood
    times the prior, averaged over the hypothesis), and within it the draws keep their likelihood weights w — the
    prior does not pull the position within a hypothesis; ``draws``: w·π for every draw.
    Returns (weights, report | None); the report gives P(the visible contour is the posterior one) with and without
    the prior, and the effective number of the w·π draws with the SE of that probability it implies (огляд М, m5)."""
    w = np.concatenate([p_[2] for p_ in parts])
    codes = sorted(c for c, st in parts[0][3].items() if st.get("log_prior") is not None)
    if not codes:
        return w, None
    c = codes[0]
    lp = np.concatenate([p_[3][c]["log_prior"] for p_ in parts])
    grp = np.concatenate([p_[3][c]["prior_group"] for p_ in parts])
    mode = parts[0][3][c]["prior_mode"]
    rep = {"code": c, "applies_to": mode}
    base = {g_: float(w[grp == g_].sum()) for g_ in (1.0, -1.0)}
    tot0 = base[1.0] + base[-1.0]
    rep["p_visible_posterior_without_prior"] = base[1.0] / tot0 if tot0 > 0 else None
    ok = (w > 0.0) & np.isfinite(lp)
    if not ok.any():
        rep["underflow"] = True
        return w, rep
    pw = np.where(ok, np.exp(np.where(ok, lp, 0.0) - float(lp[ok].max())), 0.0)
    wp = w * pw
    mass = {g_: float(wp[grp == g_].sum()) for g_ in (1.0, -1.0)}
    tot = mass[1.0] + mass[-1.0]
    if tot <= 0.0:
        rep["underflow"] = True
        return w, rep
    p_post = mass[1.0] / tot
    ess_p = effective_n(wp)
    # SE of that share by the effective number of the w·π draws — Agresti–Coull (p̃ = (p·m + 2)/(m + 4)), so that a
    # share near 0 or 1 from few effective draws is not reported as exact (огляд М, повторна перевірка)
    pt = (p_post * ess_p + 2.0) / (ess_p + 4.0)
    rep.update(p_visible_posterior=p_post, ess_with_prior=ess_p,
               se_p_visible_posterior=math.sqrt(pt * (1.0 - pt) / (ess_p + 4.0)))
    if mode == "draws":
        return wp, rep
    out = np.zeros_like(w)
    for g_ in (1.0, -1.0):
        m_ = grp == g_
        if base[g_] > 0.0:
            out[m_] = w[m_] * (mass[g_] / tot) / base[g_]
    return out, rep


def stretch_y(smp: dict, a) -> dict:
    """The pixel aspect of each draw (Ж5, З7, Р14): y (rows) of every point × the draw's factor, x unchanged."""
    a = np.asarray(a, float)
    return {c: np.stack([v[:, 0], v[:, 1] * a], axis=-1) for c, v in smp.items()}


def stretch_aspect(smp: dict, a, axis=None) -> dict:
    """The pixel aspect of each draw × a.  Without ``axis`` the step of the columns is the fixed one (``stretch_y``);
    with it — the unit direction (working frame) along which the scale was measured (the ruler, stage 2 step 5) — the
    step along that direction stays: x × 1/√(dx² + a²dy²), y × a/√(dx² + a²dy²)."""
    if axis is None:
        return stretch_y(smp, a)
    a = np.asarray(a, float)
    dx, dy = float(axis[0]), float(axis[1])
    fx = 1.0 / np.sqrt(dx * dx + (a * dy) ** 2)
    fy = a * fx
    return {c: np.stack([v[:, 0] * fx, v[:, 1] * fy], axis=-1) for c, v in smp.items()}


def aspect_between_factors(rng, m: int, aspect_between) -> np.ndarray:
    """Р14: the ear-rod balls disagree with the known aspect — the factor of ``m`` draws anywhere between the known
    value (u = 0) and the balls' (u = 1), the balls' end with their σ: ln a = u·(ln(balls / known) + σ·z), u ~ U(0, 1),
    z ~ N(0, 1); ``aspect_between`` = (ln(balls / known), σ)."""
    lr, sd_ = float(aspect_between[0]), float(aspect_between[1])
    uu = rng.uniform(0.0, 1.0, m)
    return np.exp(uu * (lr + sd_ * rng.standard_normal(m)))


def run(cfg, points: dict, covs: dict, n: int, seed: int, ids=None, fop_jitter_deg: float = 0.0,
        mixture=None, aspect_range=None, omega=None, projection_error=None, scale_sigma_rel: float = 0.0,
        proj=None, sigma_in_pixels: set | None = None, info: dict | None = None, aspect_sd_rel: float | None = None,
        aspect_between: tuple[float, float] | None = None, aspect_axis=None
        ) -> dict:
    """points: code -> (2,) working units; covs: code -> (2,2) (missing = fixed point).
    Returns measurement id -> samples (n,) or None.

    omega: bilateral.OmegaModel — the rotation of each sample (solutions weighted ∝ exp(−Δχ²/2), И5; one pair —
    ω tied to it and to the sample's device, И4 г); the same samples drive the single-contour mixture (Ж3) and,
    when configured, a projection error of the angles (bands of З1; removed by И1).
    aspect_range: (lo, hi) of the unknown pixel aspect (Ж5, З7); aspect_sd_rel: σ of a measured one (the ellipse of
    the ear-rod balls, stage 2 step 4) — y × N(1, σ) per sample instead; aspect_between: (ln(balls / known), σ) when
    the balls disagree with the known aspect (Р14) — y × exp(u·(ln r + σ·z)), u ~ U(0, 1), on top of the above;
    aspect_axis: the direction along which the scale was measured (a ruler): these factors then keep the step along it
    and change it across it (``stretch_aspect``) instead of the rows;
    scale_sigma_rel: σ of the scale (З6) — every coordinate × (1 + ε) per sample.
    proj: the projection of the case; with a rough scale (І3) its per-draw factor f of the working units per mm
    puts the σ given in mm into working units draw by draw (not those of ``sigma_in_pixels``) — and the rotation and
    the single-contour mixture use the same f.
    Л2: a draw of a single contour of Ar carries the likelihood that one contour is seen (bilateral.single_ar_weight:
    0 / q/2 / 1); the WHOLE draw (every point, the rotation, the device of that draw) is weighed with it, weight-0
    draws are dropped, and new rounds are drawn until the effective number of draws (Σw)²/Σw² reaches n (Л4; К1
    rejected the draws with the second Ar beyond Ba instead).  The weights are returned in ``info["weights"]``
    (None when all are equal — then the draws are exactly what an unweighted run gives) for ``summarize``.
    ``info`` (a dict, filled): per such point the draws made and kept, the effective number, the shares of the
    weight-0 draws and of those with the other Ar beyond Ba, and the probability that the visible contour is the
    posterior one (the weighted share of the draws in which the other contour crosses the base farther from Ba).
    FOP PM2 jitter: the second point of ``geometry.fop_line`` (PMc) is rotated about the first (M6c)
    by N(0, σ°) per sample; points built from it (AO, BO) are rebuilt from the rotated PMc."""
    rng = np.random.default_rng(seed)
    proj = proj if proj is not None else (mixture.proj if mixture is not None else getattr(omega, "proj", None))
    rough = proj is not None and getattr(proj, "scale_rel_sd", 0.0) > 0
    need_dev = mixture is not None or (projection_error and omega is not None and omega.estimated) or rough
    px = sigma_in_pixels or set()

    def one_round(m):
        """m draws of everything, in the order of the former single pass (one round with equal weights draws exactly
        what it did); the weight of each draw (Л2) and, per point with the limit, its per-draw checks."""
        smp = {c: _sample(rng, np.asarray(points[c], float), covs.get(c), m) for c in sorted(points)}
        om_, ps_ = None, None
        if need_dev:
            ps_ = proj.sample(rng, m) if proj is not None else None          # one device per draw (И4 г)
            om_ = omega.sample(rng, m, ps_) if omega is not None else np.zeros((m, 2))
        if ps_ is not None and ps_.get("f") is not None:
            # І3, rough scale: σ given in mm is in working units at the scale of the draw (a covariance given with the
            # point, in pixels, is not)
            f = ps_["f"][:, None]
            smp = {c: (v if c in px else np.asarray(points[c], float) + f * (v - np.asarray(points[c], float)))
                   for c, v in smp.items()}
        wt = np.ones(m)
        vis = {}
        if mixture is not None:
            mixture.stats = {}
            # the points of the draws go in too: the directions of Ar and its limit carry their noise (К1 check, Л4)
            for c, shift in mixture.displacements(rng, m, om_, ps_, samples=smp).items():
                if c in smp:
                    smp[c] = smp[c] + shift
            for c, st in mixture.stats.items():
                if st.get("weight") is not None:
                    wt = wt * st["weight"]
                    vis[c] = st
        if aspect_range is not None:
            smp = stretch_aspect(smp, rng.uniform(float(aspect_range[0]), float(aspect_range[1]), m), aspect_axis)
        elif aspect_sd_rel:
            smp = stretch_aspect(smp, np.maximum(1.0 + float(aspect_sd_rel) * rng.standard_normal(m), 0.5), aspect_axis)
        if aspect_between is not None:
            smp = stretch_aspect(smp, aspect_between_factors(rng, m, aspect_between), aspect_axis)
        if scale_sigma_rel:
            f2 = 1.0 + rng.normal(0.0, float(scale_sigma_rel), m)
            smp = {c: v * f2[:, None] for c, v in smp.items()}
        return smp, om_, wt, vis

    parts, drawn = [], 0
    m_next = n                      # the first round is n draws (the former single pass); later ones sized by the
    for _ in range(MAX_DRAW_ROUNDS):  # effective number seen so far, with a margin (review of К)
        smp, om_r, wt_r, vis = one_round(m_next)
        drawn += m_next
        parts.append((smp, om_r, wt_r, vis))
        w_all, prior_rep = prior_weights(parts)         # М2: with the prior of Ar (otherwise the likelihood alone)
        ess = effective_n(w_all)
        if ess >= n - 1e-9:
            break
        eff = max(ess / drawn, 0.05)
        m_next = int(min(n, math.ceil(1.2 * (n - ess) / eff) + 16))
    keep = w_all > 0.0
    samples = {c: np.concatenate([p_[0][c] for p_ in parts])[keep] for c in parts[0][0]}
    om = None if parts[0][1] is None else np.concatenate([p_[1] for p_ in parts])[keep]
    w_kept = w_all[keep]
    weights = None if (w_kept.size == 0 or np.all(w_kept == w_kept[0])) else w_kept
    if info is not None:
        info["weights"] = weights
        info["ess"] = float(ess)
        for c in sorted(set().union(*(p_[3].keys() for p_ in parts))):
            def cat(key):
                arrs = [p_[3][c][key] for p_ in parts if c in p_[3] and p_[3][c].get(key) is not None]
                return np.concatenate(arrs) if len(arrs) == len(parts) else None

            def share(key):
                x_ = cat(key)
                return float(np.mean(x_)) if x_ is not None and x_.size else None

            limited = any(c in p_[3] and p_[3][c].get("beyond") is not None for p_ in parts)
            w_c = cat("weight")
            if not limited and not (share("ill_conditioned") or 0.0) > 0.0:
                continue                       # no limit and nothing dropped: nothing to record
            vis_all = cat("visible_posterior")
            p_post = None
            if vis_all is not None and w_all.sum() > 0:
                p_post = float((w_all * vis_all).sum() / w_all.sum())
            info.setdefault("limited", {})[c] = {
                "draws": drawn, "kept": int(keep.sum()), "ess": float(ess), "rounds": len(parts),
                "zero_weight_share": float(np.mean(w_c <= 0.0)) if w_c is not None else None,
                "beyond_limit_share": share("beyond"), "midpoint_beyond_share": share("midpoint_beyond"),
                "ill_conditioned_share": share("ill_conditioned"), "p_visible_posterior": p_post,
                "replenished": bool(ess >= n - 1e-9)}
            if prior_rep is not None and prior_rep.get("code") == c:
                info["limited"][c]["prior"] = {k_: v_ for k_, v_ in prior_rep.items() if k_ != "code"}
    m = len(next(iter(samples.values()))) if samples else 0
    pts = build_computed(samples, cfg.computed)
    origin, moved = (cfg.geometry.get("fop_line") or [None, None])
    if fop_jitter_deg and fop_jitter_deg > 0 and origin in pts and moved in pts:
        angles = np.radians(rng.normal(0.0, fop_jitter_deg, m))
        o, d = pts[origin], pts[moved] - pts[origin]
        c, s = np.cos(angles), np.sin(angles)
        rotated = o + np.stack([c * d[:, 0] - s * d[:, 1], s * d[:, 0] + c * d[:, 1]], axis=-1)
        pts = build_computed(samples, cfg.computed, {moved: lambda _pts, _v: rotated})
    res = evaluate(cfg, pts, ids)
    out = {k: (None if v.value is None else np.asarray(v.value, float)) for k, v in res.items()}
    if projection_error and omega is not None and omega.estimated and om is not None:
        from .bilateral import projection_error_bound, rotation_angles_deg

        bound = projection_error_bound(rotation_angles_deg(om)[2], projection_error)
        for mid in sorted(out):
            if out[mid] is not None and cfg.measurements[mid].unit == "deg" and np.any(bound > 0):
                out[mid] = out[mid] + rng.uniform(-1.0, 1.0, m) * bound
    return out


def effective_n(w) -> float:
    """Л4: the effective number of weighted draws (Σw)² / Σw² (the number of draws when the weights are equal)."""
    w = np.asarray(w, float)
    s2 = float((w * w).sum())
    return float(w.sum()) ** 2 / s2 if s2 > 0.0 else 0.0


def weighted_quantiles(x, w, qs) -> np.ndarray:
    """Quantiles of weighted draws: the empirical distribution with each draw's weight centred on it (with equal
    weights — the Hazen positions (i + ½)/n), linear between the draws."""
    x = np.asarray(x, float)
    w = np.asarray(w, float)
    o = np.argsort(x, kind="stable")
    x, w = x[o], w[o]
    cw = np.cumsum(w)
    pos = (cw - 0.5 * w) / cw[-1]
    return np.interp(np.asarray(qs, float), pos, x)


def summarize(value: float, samples: np.ndarray, kind: str, min_valid: int, weights=None) -> dict:
    """95 % interval (2.5–97.5 percentiles), sd, share of failed samples.  Signed angles are
    unwrapped around the point estimate so that values near ±180° do not split the interval.
    weights (Л2): the draws' weights — weighted percentiles and SD, and the threshold ``min_valid`` on the effective
    number of the valid draws (Л4: 500 is the precision of the Monte-Carlo, not a clinical threshold — the 2.5 % tail
    from 500 draws is known to about ±0.7 %)."""
    s = np.asarray(samples, float)
    ok = np.isfinite(s)
    out = {"n": int(s.size), "n_valid": int(ok.sum())}
    if weights is None:
        if ok.sum() < min_valid:
            out.update(ci95=None, sd=None, status="unstable")
            return out
        s = s[ok]
        if kind == "line_angle" and np.isfinite(value):
            s = value + P.norm180(s - value)
        lo, hi = np.percentile(s, [2.5, 97.5])
        out.update(ci95=[float(lo), float(hi)], sd=float(np.std(s, ddof=1)), status="ok")
        return out
    w = np.asarray(weights, float)[ok]
    ess = effective_n(w)
    out["n_effective"] = ess
    if ess < min_valid or w.sum() <= 0.0:
        out.update(ci95=None, sd=None, status="unstable")
        return out
    s = s[ok]
    if kind == "line_angle" and np.isfinite(value):
        s = value + P.norm180(s - value)
    lo, hi = weighted_quantiles(s, w, [0.025, 0.975])
    W = float(w.sum())
    mu = float((w * s).sum()) / W
    den = W - float((w * w).sum()) / W            # reliability weights: equal weights give ddof = 1
    sd = math.sqrt(max(float((w * (s - mu) ** 2).sum()) / den, 0.0)) if den > 0 else 0.0
    out.update(ci95=[float(lo), float(hi)], sd=sd, status="ok")
    return out
