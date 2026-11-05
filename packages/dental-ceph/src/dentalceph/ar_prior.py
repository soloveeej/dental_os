"""М2, Н6: the prior of the position of the mid-sagittal Ar (the midpoint of its two contours), from annotated data.

As decided (М2, 01.11; Н6, 03.11):
* the position of Ar relative to Ba and S, conditional on the midline points only (S, N, Ba; the bilateral points
  carry a doubling of their own) — a TWO-DIMENSIONAL normal distribution of Ar in the frame of S–Ba, its mean a linear
  regression on the shape of the triangle S–N–Ba, its covariance the residual one (Н6: «густину N(r)/r варто замінити
  двовимірною» — the factor 1/r of the former polar density meant a uniform direction around Ba, anatomically wrong,
  and it favoured the candidate nearer Ba by r₂/r₁, 2–3 times near Ba — the direction of the known error);
* the predictors are chosen on the data (Н6): none; the angle N–S–Ba; the angle and |S–N| / |S–Ba| — by the
  cross-validated log density of held-out cases and, when the records tell the devices apart, device by device (each
  left out of the fit in turn); the simplest within 1 SE of the best;
* Co with two contours (its midpoint known): the regression of the position of Ar in the frame on that of Co and the
  same predictors, which REPLACES the model above for such a case (Н6: right — a product of the two densities fitted
  on the same data would count the shared information twice).  When Ar ≈ Co + a constant shift the coefficients on Co
  are ≈ 1, with Co unrelated to Ar ≈ 0.

The frame: origin Ba, x toward S, unit |S–Ba|, y perpendicular to it on the side of N.  It does not depend on
mirroring nor on the direction of the image y axis, so one prior applies to the pixels of a dataset (y down, any
facing) and to the frame of the module (y up, profile to the right) alike.

What the prior is used for (bilateral, uncertainty): the side of a single contour of Ar — whether the posterior or
the anterior contour is the one seen.  ``applies_to: side`` (as decided): each side's share of the Monte-Carlo is its
likelihood times the prior averaged over that side's draws, while within a side the draws keep their likelihood
weights.  ``draws`` — every draw weighed with the density of its midpoint (the full Bayes) — only for the comparison.
Н3 (в): the mean direction from Ba to the midpoint Ar, with its angular SD — combined with the chord Ar → Ba by
their precisions (bilateral).

The generator part (Co given Ar) and ``draw_ar_co`` are for the phantoms only: «генератор фантомів бере той самий
розподіл із даних» — so the phantoms of the check get Ar and Co from the same distribution.

Datasets.  CL-Detection 2023 (600 images from three centres, 38 points, CC BY-NC-ND 4.0; its training part, 400
images, is what the organisers hand out): the user's decision — fit for the personal non-commercial pipeline; the
numbers of the points — S 1, N 2, Ar 19, Co 25, Ba 27 (М2; the first 19 are those of ISBI 2015).  Each point there is
ONE point: whether a bilateral Ar or Co was marked on one contour or between the two is not stated (verify, Н6: one
contour marked would only widen the distribution — the safe side — and not shift its mean unless always the anterior
or always the posterior contour was taken).
"""

from __future__ import annotations

import hashlib
import json
import math
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .geometry import primitives as P

PRIOR_KIND = "ar_midpoint_prior"
PRIOR_VERSION = 2
CL_DETECTION_NUMBERS = {"S": 1, "N": 2, "Ar": 19, "Co": 25, "Ba": 27}   # the user's numbers (М2)
ALL_PREDICTORS = ["N_S_Ba_deg", "SN_over_SBa"]
# Н6: the candidate predictor sets, simplest first (only the midline points)
PREDICTOR_SETS = [[], ["N_S_Ba_deg"], ["N_S_Ba_deg", "SN_over_SBa"]]
CV_FOLDS = 10                  # technical: the number of folds of the cross-validation (not a clinical number)
CV_SEED = 0
MIN_DEVICE_RECORDS = 20        # technical: a device takes part in the leave-one-device-out with at least this many

# Technical bounds for spotting a wrong numbering of the points or a slipped annotation (not anatomy, not clinical
# thresholds): a record outside them is excluded and listed (a Co outside its own bound — only its Co is dropped);
# medians outside the second set stop the fit.  ar_x, theta — Ar in the frame of S–Ba (between Ba and S, on the side
# of N); co_ar — |Co − Ar| / |S − Ba|.
SANITY_RECORD = {"r": (0.02, 0.8), "N_S_Ba_deg": (90.0, 179.0), "SN_over_SBa": (0.8, 3.0), "ar_x": (-0.1, 1.0),
                 "theta_deg": (-90.0, 135.0)}
SANITY_RECORD_CO = (0.01, 0.8)
SANITY_MEDIAN = {"r": (0.08, 0.5), "N_S_Ba_deg": (110.0, 150.0), "ar_x": (0.05, 0.6), "co_ar": (0.05, 0.5)}


def _a(x) -> np.ndarray:
    return np.asarray(x, float)


def frame(S, N, Ba):
    """(origin, ex, ey, L): origin Ba, ex toward S, ey ⟂ ex on the side of N, L = |S − Ba| (vectorised, (..., 2))."""
    S, N, Ba = _a(S), _a(N), _a(Ba)
    b = S - Ba
    L = np.linalg.norm(b, axis=-1)
    ex = b / np.maximum(L, 1e-12)[..., None]
    ey = np.stack([-ex[..., 1], ex[..., 0]], axis=-1)
    sgn = np.sign(np.sum((N - Ba) * ey, axis=-1))
    sgn = np.where(sgn == 0.0, 1.0, sgn)
    return Ba, ex, ey * sgn[..., None], L


def to_frame(X, fr) -> np.ndarray:
    o, ex, ey, L = fr
    d = _a(X) - o
    return np.stack([np.sum(d * ex, axis=-1), np.sum(d * ey, axis=-1)], axis=-1) / np.maximum(L, 1e-12)[..., None]


def from_frame(xy, fr) -> np.ndarray:
    o, ex, ey, L = fr
    xy = _a(xy)
    return o + L[..., None] * (xy[..., 0:1] * ex + xy[..., 1:2] * ey)


def vec_from_frame(v, fr) -> np.ndarray:
    """A direction (or displacement) in the frame → the image (no origin)."""
    _, ex, ey, L = fr
    v = _a(v)
    return L[..., None] * (v[..., 0:1] * ex + v[..., 1:2] * ey)


def predictors(S, N, Ba, names=None) -> np.ndarray:
    """(..., p): the angle N–S–Ba (°) and |S–N| / |S–Ba| — the shape of the midline triangle — or the named ones."""
    allp = np.stack([P.angle3(N, S, Ba), P.dist(S, N) / np.maximum(P.dist(S, Ba), 1e-12)], axis=-1)
    if names is None:
        return allp
    return allp[..., [ALL_PREDICTORS.index(n_) for n_ in names]]


def r_of(Ar, Ba, S) -> np.ndarray:
    """The position of Ar along Ba → Ar from Ba, in fractions of |S–Ba|."""
    return P.dist(Ba, Ar) / np.maximum(P.dist(Ba, S), 1e-12)


def _mvn_logpdf(res, icov, logdet) -> np.ndarray:
    q = np.einsum("...i,ij,...j->...", res, icov, res)
    return -0.5 * q - 0.5 * logdet - math.log(2.0 * math.pi)


def _radial(mean_xy, cov):
    """r = |mean| and the SD along the ray from Ba through the mean (frame units), with the unit of that ray and its
    normal (vectorised over (..., 2))."""
    r = np.linalg.norm(mean_xy, axis=-1)
    e = mean_xy / np.maximum(r, 1e-12)[..., None]
    t = np.stack([-e[..., 1], e[..., 0]], axis=-1)
    s_rr = np.einsum("...i,ij,...j->...", e, cov, e)
    s_tt = np.einsum("...i,ij,...j->...", t, cov, t)
    s_rt = np.einsum("...i,ij,...j->...", e, cov, t)
    return r, np.sqrt(s_rr), e, t, s_rr, s_tt, s_rt


@dataclass
class ArPrior:
    """A fitted prior (the dict of ``fit``; configs/<file>.yaml)."""
    spec: dict

    def __post_init__(self):
        s = self.spec
        pr = s["predictors"]
        self.names = list(pr.get("names") or [])
        self.pred_mean = _a(pr.get("mean") or [])
        self.coef = _a(s["ar"]["coef"])                                  # (2, 1 + p)
        self.cov = _a(s["ar"]["residual_cov"])                           # (2, 2)
        self.icov = np.linalg.inv(self.cov)
        self.logdet = float(np.log(np.linalg.det(self.cov)))
        co = s.get("co_model")
        self.co_coef = None if not co else _a(co["coef"])                # (2, 1 + p + 2)
        self.co_cov = None if not co else _a(co["residual_cov"])         # (2, 2)
        if self.co_cov is not None:
            self.co_icov = np.linalg.inv(self.co_cov)
            self.co_logdet = float(np.log(np.linalg.det(self.co_cov)))

    @property
    def synthetic(self) -> bool:
        return bool(self.spec.get("synthetic"))

    @property
    def has_co(self) -> bool:
        return self.co_coef is not None

    def design(self, S, N, Ba) -> np.ndarray:
        S = _a(S)
        if not self.names:
            return np.ones(S.shape[:-1] + (1,))
        x = predictors(S, N, Ba, self.names) - self.pred_mean
        return np.concatenate([np.ones(x.shape[:-1] + (1,)), x], axis=-1)

    def mean_cov(self, S, N, Ba, Co=None):
        """The conditional mean of the mid-sagittal Ar in the frame of S–Ba ((..., 2)) and its covariance (2, 2): from
        the triangle, or — with ``Co`` (the midpoint of a Co with two contours) and a Co model — from Co too."""
        fr = frame(S, N, Ba)
        d = self.design(S, N, Ba)
        if Co is not None and self.has_co:
            X = np.concatenate([d, to_frame(Co, fr)], axis=-1)
            return X @ self.co_coef.T, self.co_cov, fr
        return d @ self.coef.T, self.cov, fr

    def log_density(self, M, S, N, Ba, Co=None) -> np.ndarray:
        """log prior density of a mid-sagittal Ar at M, per unit area of the image (vectorised over (..., 2)): the
        two-dimensional normal of Ar in the frame (Н6; with ``Co`` and a Co model — given Co too), ÷ |S–Ba|² for the
        unit of the frame.  Only ratios between draws or sides of one case matter."""
        mu, _, fr = self.mean_cov(S, N, Ba, Co)
        log_l2 = 2.0 * np.log(np.maximum(fr[3], 1e-12))
        res = to_frame(M, fr) - mu
        if Co is not None and self.has_co:
            return _mvn_logpdf(res, self.co_icov, self.co_logdet) - log_l2
        return _mvn_logpdf(res, self.icov, self.logdet) - log_l2

    def radial(self, S, N, Ba, Co=None):
        """r of the conditional mean (|Ar − Ba| / |S − Ba|) and the SD along the ray from Ba through it (the report)."""
        mu, cov, _ = self.mean_cov(S, N, Ba, Co)
        r, sd, *_ = _radial(mu, cov)
        return r, sd

    def direction(self, S, N, Ba, Co=None):
        """Н3 (в): the unit vector from the conditional mean of the mid-sagittal Ar toward Ba (the image; the base
        direction v the module uses runs Ar → Ba) and its angular SD (radians): the SD of the distribution across that
        ray over the distance of the mean from Ba (both in units of |S–Ba|)."""
        mu, cov, fr = self.mean_cov(S, N, Ba, Co)
        r, _, _, _, _, s_tt, _ = _radial(mu, cov)
        to_ba = -vec_from_frame(mu, fr)
        u = to_ba / np.maximum(np.linalg.norm(to_ba, axis=-1), 1e-12)[..., None]
        return u, np.sqrt(s_tt) / np.maximum(r, 1e-12)

    def summary(self) -> dict:
        """What the report says about the prior in use."""
        src = self.spec.get("source") or {}
        sel = self.spec.get("selection") or {}
        return {"model": "data", "density": "normal_2d", "synthetic": self.synthetic, "dataset": src.get("dataset"),
                "licence": src.get("licence"), "n_images": src.get("n_images"), "sha256": src.get("sha256"),
                "predictors": self.names, "predictors_chosen_by": sel.get("rule"), "co_model": self.has_co}

    # ---------------------------------------------------------------- the generator part (phantoms only)

    def draw_ar_co(self, S, N, Ba, rng: np.random.Generator, shift_sd: float = 0.0, width: float = 1.0,
                   at_sd: float | None = None):
        """Ar and Co of one phantom from the distribution of the data: Ar from the 2-D normal — ``width`` times wider
        and its mean moved by ``shift_sd`` SDs along the ray from Ba (the check of a wrong prior), or with its
        component along that ray exactly ``at_sd`` SDs from the mean and the other component from its conditional
        distribution (atypical anatomy: nearer to / farther from Ba); Co from its regression on Ar — so a Co with two
        contours follows the drawn Ar (Co None without a Co part: the caller keeps its own Co, moved with Ar)."""
        gen = self.spec.get("generator") or {}
        fr = frame(S, N, Ba)
        d = self.design(S, N, Ba)
        mu = d @ self.coef.T
        r, sd_r, e, t, s_rr, s_tt, s_rt = _radial(mu, self.cov)
        if at_sd is not None:
            a = float(at_sd) * float(sd_r)
            b = float(s_rt / s_rr) * a + math.sqrt(max(float(s_tt - s_rt * s_rt / s_rr), 0.0)) * float(
                rng.standard_normal())
            z_r = float(at_sd)
        else:
            z = np.linalg.cholesky(self.cov) @ rng.standard_normal(2)
            a = float(shift_sd) * float(sd_r) + float(width) * float(z @ e)
            b = float(width) * float(z @ t)
            z_r = a / float(sd_r)
        ar_xy = mu + a * e + b * t
        ar = from_frame(ar_xy, fr)
        cg = gen.get("co_given_ar")
        if cg:
            X = np.concatenate([d, ar_xy])
            co_xy = _a(cg["coef"]) @ X + np.linalg.cholesky(_a(cg["residual_cov"])) @ rng.standard_normal(2)
            co = from_frame(co_xy, fr)
        else:
            co = None
        return ar, co, {"r": float(np.linalg.norm(ar_xy)), "r_mean": float(r), "z_r": z_r,
                        "radial_sd": float(sd_r)}

    def typical_ar(self, S, N, Ba, toward=None) -> np.ndarray:
        """The prior's typical mid-sagittal Ar of this triangle: the conditional mean (``toward`` — not used, kept for
        the callers of the former polar prior)."""
        mu, _, fr = self.mean_cov(S, N, Ba)
        return from_frame(mu, fr)


def load_prior(path: str | Path) -> ArPrior:
    import yaml

    d = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    problems = check_spec(d)
    if problems:
        raise ValueError(f"{path}: " + "; ".join(problems))
    return ArPrior(d)


def _pd(m) -> bool:
    try:
        m = _a(m)
        return m.shape == (2, 2) and bool(np.all(np.linalg.eigvalsh(m) > 0))
    except (TypeError, ValueError, np.linalg.LinAlgError):
        return False


def check_spec(d) -> list[str]:
    out = []
    if not isinstance(d, dict) or d.get("kind") != PRIOR_KIND:
        return [f"не апріорне положення Ar (kind: {PRIOR_KIND})"]
    if d.get("version") != PRIOR_VERSION:
        out.append(f"version — {PRIOR_VERSION} (двовимірне апріорне, Н6; старі файли — перерахувати `dentalceph "
                   "ar-prior-fit`)")
        return out
    pr = d.get("predictors") or {}
    names = pr.get("names")
    if not isinstance(names, list) or names not in PREDICTOR_SETS or len(pr.get("mean") or []) != len(names):
        out.append(f"predictors — один з наборів {PREDICTOR_SETS} із середніми")
        return out
    p = len(names)
    ar = d.get("ar") or {}
    try:
        if _a(ar.get("coef")).shape != (2, 1 + p) or not _pd(ar.get("residual_cov")):
            out.append(f"ar — coef (2×{1 + p}) і додатно визначена residual_cov (2×2)")
    except (TypeError, ValueError):
        out.append(f"ar — coef (2×{1 + p}) і residual_cov (2×2)")
    co = d.get("co_model")
    if co is not None:
        try:
            if _a(co["coef"]).shape != (2, 3 + p) or not _pd(co["residual_cov"]):
                out.append(f"co_model — coef (2×{3 + p}) і додатно визначена residual_cov (2×2)")
        except (KeyError, TypeError, ValueError):
            out.append(f"co_model — coef (2×{3 + p}) і residual_cov (2×2)")
    if not isinstance(d.get("source"), dict):
        out.append("source — звідки дані (набір, файл, ліцензія)")
    return out


# ---------------------------------------------------------------------------- fitting

def _ols(D: np.ndarray, y: np.ndarray):
    """Least squares y ≈ D β; β, residuals, residual covariance (ddof = number of coefficients)."""
    beta, *_ = np.linalg.lstsq(D, y, rcond=None)
    res = y - D @ beta
    n, p = D.shape
    dof = max(n - p, 1)
    if res.ndim == 1:
        return beta, res, float(res @ res) / dof
    return beta, res, res.T @ res / dof


def _robust_sd(x) -> float:
    x = _a(x)
    return float(1.4826 * np.median(np.abs(x - np.median(x))))


def _design(X: np.ndarray, names, mean=None):
    """[1, predictors − their mean] for the named columns of X (the columns of ALL_PREDICTORS)."""
    if not names:
        return np.ones((X.shape[0], 1)), np.zeros(0)
    cols = X[:, [ALL_PREDICTORS.index(n_) for n_ in names]]
    m = cols.mean(axis=0) if mean is None else _a(mean)
    return np.concatenate([np.ones((X.shape[0], 1)), cols - m], axis=1), m


def _heldout_logdens(X, Y, names, train, test) -> np.ndarray:
    """The log density (frame units) of the held-out records under the 2-D model fitted on the others."""
    Dtr, m = _design(X[train], names)
    beta, _, cov = _ols(Dtr, Y[train])
    Dte, _ = _design(X[test], names, m)
    res = Y[test] - Dte @ beta
    return _mvn_logpdf(res, np.linalg.inv(cov), float(np.log(np.linalg.det(cov))))


def _within_1se(cands: list, key_mean: str, key_se: str) -> list:
    """The candidates within 1 SE of the best (the best's SE)."""
    best = max(cands, key=lambda c_: c_[key_mean])
    return [c_ for c_ in cands if c_[key_mean] >= best[key_mean] - best[key_se]]


def select_predictors(X: np.ndarray, Y: np.ndarray, devices=None, folds: int = CV_FOLDS, seed: int = CV_SEED) -> dict:
    """Н6: the predictors of the 2-D model by the cross-validated log density of held-out records — K-fold (the records
    shuffled with a fixed seed) and, when ``devices`` tells at least two devices apart (each with ≥
    MIN_DEVICE_RECORDS records), leave-one-device-out; the simplest set within 1 SE of the best under every criterion
    available (if none is within both — the simplest within the K-fold one)."""
    n = len(Y)
    rng = np.random.default_rng(seed)
    order = rng.permutation(n)
    fold_of = np.empty(n, int)
    fold_of[order] = np.arange(n) % folds
    dev_groups = None
    if devices is not None:
        cnt = Counter(d_ for d_ in devices if d_ is not None)
        keep_dev = [d_ for d_, c_ in sorted(cnt.items(), key=lambda kv: str(kv[0])) if c_ >= MIN_DEVICE_RECORDS]
        if len(keep_dev) >= 2:
            dev_groups = keep_dev
    cands = []
    for names in PREDICTOR_SETS:
        ll = np.empty(n)
        for f_ in range(folds):
            te = fold_of == f_
            ll[te] = _heldout_logdens(X, Y, names, ~te, te)
        ent = {"names": list(names), "cv_mean": float(ll.mean()), "cv_se": float(ll.std(ddof=1) / math.sqrt(n))}
        if dev_groups is not None:
            lld, per = [], {}
            for d_ in dev_groups:
                te = np.array([dv == d_ for dv in devices])
                v = _heldout_logdens(X, Y, names, ~te, te)
                lld.append(v)
                per[str(d_)] = {"n": int(te.sum()), "mean": float(v.mean())}
            allv = np.concatenate(lld)
            ent.update(lodo_mean=float(allv.mean()), lodo_se=float(allv.std(ddof=1) / math.sqrt(allv.size)),
                       lodo_per_device=per)
        cands.append(ent)
    ok_cv = _within_1se(cands, "cv_mean", "cv_se")
    ok = ok_cv
    if dev_groups is not None:
        ok_lodo = _within_1se(cands, "lodo_mean", "lodo_se")
        both = [c_ for c_ in ok_cv if c_ in ok_lodo]
        ok = both or ok_cv
    chosen = min(ok, key=lambda c_: len(c_["names"]))
    return {"rule": "найпростіший у межах 1 SE від найкращого (перехресна перевірка за логарифмом густини відкладених "
                    "випадків" + (" і по апаратах" if dev_groups is not None else "") + "; Н6)",
            "folds": folds, "seed": seed, "devices": [str(d_) for d_ in dev_groups] if dev_groups else None,
            "devices_note_uk": (None if dev_groups else
                                "апаратів не розрізнено (у записах немає ні апарата, ні різних кроків пікселя з ≥ "
                                f"{MIN_DEVICE_RECORDS} знімками) — лише K-кратна перевірка"),
            "candidates": cands, "chosen": list(chosen["names"])}


def _device_of(rec):
    """The device of a record for the leave-one-device-out: its own ``_device``, else its pixel spacing (CL-Detection
    gives no device, but its centres differ in the pixel spacing — verify on the data: two centres with one spacing
    would count as one)."""
    if rec.get("_device") is not None:
        return rec["_device"]
    s = rec.get("_scale_mm_per_px")
    return None if s is None else round(float(s), 4)


def _co_direction_check(keep: list) -> dict:
    """Н6: the numbering of Co checked by the direction of its shift from Ar too — Co lies above and a little in front
    of Ar, Po above and behind it (the external acoustic meatus lies behind the condyle), so the horizontal sign tells
    them apart.  «Horizontal» — along S → N, «above» — away from Ba across S–N (the dataset's facing and y axis do
    not matter).  Returns the medians (mm-free: in units of |S–Ba|) and the share of records with Co in front."""
    fwd, up = [], []
    for rec in keep:
        if "Co" not in rec:
            continue
        a = P.unit(_a(rec["N"]) - _a(rec["S"]))
        nrm = P.normal(a)
        if float((_a(rec["Ba"]) - _a(rec["S"])) @ nrm) > 0.0:
            nrm = -nrm                                       # «up» — away from Ba
        d = (_a(rec["Co"]) - _a(rec["Ar"])) / max(float(P.dist(rec["S"], rec["Ba"])), 1e-12)
        fwd.append(float(d @ a))
        up.append(float(d @ nrm))
    if not fwd:
        return {}
    return {"co_minus_ar_forward_median": float(np.median(fwd)), "co_minus_ar_up_median": float(np.median(up)),
            "share_co_in_front_of_ar": float(np.mean(np.array(fwd) > 0.0)), "n": len(fwd)}


def fit(records: list, source: dict, synthetic: bool = False, numbers: dict | None = None,
        predictor_names=None) -> dict:
    """The prior from annotated records (code -> (2,) in any image frame; S, N, Ba and Ar needed, Co optional).
    Records failing the technical sanity bounds are excluded and listed; medians outside them, or a Co that lies behind
    Ar (Po?), stop the fit (a wrong numbering of the points).  ``predictor_names`` — a set of PREDICTOR_SETS instead of
    the choice by cross-validation (tests)."""
    keep, excluded, co_dropped = [], [], []
    for i, rec in enumerate(records):
        tag = rec.get("_image", i)
        if not all(c in rec for c in ("S", "N", "Ba", "Ar")):
            excluded.append({"image": tag, "reason": "missing_point"})
            continue
        x = predictors(rec["S"], rec["N"], rec["Ba"])
        r = float(r_of(rec["Ar"], rec["Ba"], rec["S"]))
        xy = to_frame(rec["Ar"], frame(rec["S"], rec["N"], rec["Ba"]))
        th = math.degrees(math.atan2(float(xy[1]), float(xy[0])))
        bad = [k for k, v in (("r", r), ("N_S_Ba_deg", float(x[0])), ("SN_over_SBa", float(x[1])),
                              ("ar_x", float(xy[0])), ("theta_deg", th))
               if not (np.isfinite(v) and SANITY_RECORD[k][0] < v < SANITY_RECORD[k][1])]
        if bad:
            excluded.append({"image": tag, "reason": "outside_sanity:" + ",".join(bad)})
            continue
        if "Co" in rec:
            ca = float(P.dist(rec["Co"], rec["Ar"]) / max(float(P.dist(rec["S"], rec["Ba"])), 1e-12))
            if not (np.isfinite(ca) and SANITY_RECORD_CO[0] < ca < SANITY_RECORD_CO[1]):
                co_dropped.append(tag)
                rec = {k_: v_ for k_, v_ in rec.items() if k_ != "Co"}
        keep.append(rec)
    if len(keep) < 20:
        top = Counter(e_["reason"] for e_ in excluded).most_common(1)
        raise ValueError(f"замало придатних записів ({len(keep)}) для апріорного"
                         + (f"; найчастіше — {top[0][0]} ({top[0][1]}): найімовірніше, номери точок не ті "
                            f"({numbers or CL_DETECTION_NUMBERS})" if top else ""))
    S = np.stack([_a(r["S"]) for r in keep])
    N = np.stack([_a(r["N"]) for r in keep])
    Ba = np.stack([_a(r["Ba"]) for r in keep])
    Ar = np.stack([_a(r["Ar"]) for r in keep])
    X = predictors(S, N, Ba)
    r = r_of(Ar, Ba, S)
    fr = frame(S, N, Ba)
    ar_xy = to_frame(Ar, fr)
    med = {"r": float(np.median(r)), "N_S_Ba_deg": float(np.median(X[:, 0])), "ar_x": float(np.median(ar_xy[:, 0]))}
    co_ar = [float(P.dist(rec["Co"], rec["Ar"]) / P.dist(rec["S"], rec["Ba"])) for rec in keep if "Co" in rec]
    if co_ar:
        med["co_ar"] = float(np.median(co_ar))
    for k, (lo, hi) in SANITY_MEDIAN.items():
        if k in med and not lo < med[k] < hi:
            raise ValueError(f"медіана {k} = {med[k]:.3g} поза {lo}–{hi}: найімовірніше, номери точок не ті "
                             f"({numbers or CL_DETECTION_NUMBERS})")
    co_dir = _co_direction_check(keep)
    if co_dir and not (co_dir["co_minus_ar_forward_median"] > 0.0 and co_dir["co_minus_ar_up_median"] > 0.0):
        raise ValueError("Co за медіаною не вище й не попереду Ar (уздовж S→N "
                         f"{co_dir['co_minus_ar_forward_median']:+.3f}, угору {co_dir['co_minus_ar_up_median']:+.3f} "
                         "у частках |S–Ba|): Co лежить вище й трохи попереду Ar, а Po — вище й позаду, тож найімовірніше "
                         f"номер Co не той (Po?) ({numbers or CL_DETECTION_NUMBERS}; Н6)")
    devices = [_device_of(rec) for rec in keep]
    if predictor_names is None:
        sel = select_predictors(X, ar_xy, devices)
        names = sel["chosen"]
    else:
        if list(predictor_names) not in PREDICTOR_SETS:
            raise ValueError(f"предиктори — один з наборів {PREDICTOR_SETS}")
        names = list(predictor_names)
        sel = {"rule": "задано (не за перехресною перевіркою)", "chosen": names, "candidates": None}
    D, m = _design(X, names)
    b_a, res_a, cov_a = _ols(D, ar_xy)
    r_mu, r_sd, *_ = _radial(ar_xy.mean(axis=0), cov_a)
    out = {
        "kind": PRIOR_KIND, "version": PRIOR_VERSION, "synthetic": bool(synthetic),
        "source": {**source, "n_images": len(keep), "n_excluded": len(excluded)},
        "landmark_numbers": numbers,
        "definition_uk": ("положення середини Ar у системі S–Ba (початок Ba, x до S, одиниця |S–Ba|, y — перпендикуляр "
                          "у бік N) — двовимірний нормальний розподіл (Н6): середнє = coef · [1, предиктори − їхні "
                          "середні], коваріація — залишкова (residual_cov); предиктори — з трикутника S–N–Ba, вибрані "
                          "перехресною перевіркою (selection)"),
        "predictors": {"names": names, "mean": [float(v) for v in m],
                       "sd": [float(v) for v in (X[:, [ALL_PREDICTORS.index(n_) for n_ in names]].std(axis=0, ddof=1)
                                                 if names else [])]},
        "ar": {"coef": b_a.T.tolist(), "residual_cov": cov_a.tolist(), "n": len(keep),
               "residual_sd_frame": [float(math.sqrt(cov_a[0, 0])), float(math.sqrt(cov_a[1, 1]))],
               "residual_corr": float(cov_a[0, 1] / math.sqrt(cov_a[0, 0] * cov_a[1, 1])),
               "robust_residual_sd_frame": [_robust_sd(res_a[:, 0]), _robust_sd(res_a[:, 1])],
               "r_at_predictor_mean": float(r_mu), "radial_sd_at_predictor_mean": float(r_sd)},
        "r_marginal": {"mean": float(r.mean()), "sd": float(r.std(ddof=1)), "median": med["r"]},
        "generator": {},
        "co_model": None,
        "selection": sel,
        "checks": {"medians": med, "co_direction": co_dir, "excluded": excluded[:200], "co_dropped": co_dropped[:200]},
        "verify": True,
        "confirm_by_clinician": True,
    }
    with_co = [i for i, rec in enumerate(keep) if "Co" in rec]
    if len(with_co) >= 20:
        Co = np.stack([_a(keep[i]["Co"]) for i in with_co])
        co_xy = to_frame(Co, (fr[0][with_co], fr[1][with_co], fr[2][with_co], fr[3][with_co]))
        Dc = D[with_co]
        b_c, _, cov_c = _ols(np.concatenate([Dc, co_xy], axis=1), ar_xy[with_co])
        b_g, _, cov_g = _ols(np.concatenate([Dc, ar_xy[with_co]], axis=1), co_xy)
        delta = ar_xy[with_co] - co_xy
        out["co_model"] = {"coef": b_c.T.tolist(), "residual_cov": cov_c.tolist(), "n": len(with_co),
                           "shift_co_to_ar_mean": delta.mean(axis=0).tolist(),
                           "shift_co_to_ar_cov": np.cov(delta.T).tolist(),
                           "note_uk": ("Ar у системі S–Ba регресовано на Co й трикутник S–N–Ba: коефіцієнти при Co ≈ 1 — "
                                       "Ar ≈ Co + сталий зсув; ≈ 0 — Co про Ar нічого не каже")}
        out["generator"]["co_given_ar"] = {"coef": b_g.T.tolist(), "residual_cov": cov_g.tolist()}
    return out


def read_cl_detection(path: str | Path, numbers: dict | None = None) -> tuple[list, dict]:
    """Records from CL-Detection 2023 ``train-gt.json``: {"points": [{"name": "1".."38", "point": [x, y, image_id],
    "scale": mm per pixel}, …]} — as the challenge's own preprocessing reads it.  Pixels, y down (the frame of the
    prior does not care)."""
    numbers = dict(numbers or CL_DETECTION_NUMBERS)
    raw = Path(path).read_bytes()
    d = json.loads(raw.decode("utf-8"))
    by_img: dict = {}
    for p in d.get("points") or []:
        pt = p.get("point") or []
        if len(pt) < 3:
            continue
        img = int(pt[2])
        ent = by_img.setdefault(img, {})
        ent[str(p.get("name"))] = (float(pt[0]), float(pt[1]))
        if p.get("scale") is not None:
            ent["_scale"] = float(p["scale"])
    records = []
    for img in sorted(by_img):
        ent = by_img[img]
        rec = {code: np.array(ent[str(num)], float) for code, num in numbers.items() if str(num) in ent}
        rec["_image"] = img
        rec["_scale_mm_per_px"] = ent.get("_scale")
        records.append(rec)
    meta = {"dataset": "CL-Detection 2023", "file": Path(path).name, "sha256": hashlib.sha256(raw).hexdigest(),
            "licence": "CC BY-NC-ND 4.0", "use": "особистий некомерційний конвеєр (рішення лікаря, М2)",
            "n_records": len(records),
            "pixel_spacings": dict(Counter(str(r_["_scale_mm_per_px"]) for r_ in records))}
    return records, meta


def synthetic_records(n: int = 600, seed: int = 0) -> list:
    """Records from the anatomy of my phantoms (phantoms.random_tracing) — only for the tests and the check of the
    mechanics: a prior fitted on them is closed (it is the phantom's own anatomy), never a prior for images."""
    from .phantoms import random_tracing, typical_tracing

    rng = np.random.default_rng(seed)
    base = typical_tracing()
    out = []
    for i in range(n):
        t = random_tracing(rng, base)
        out.append({c: t[c] for c in ("S", "N", "Ba", "Ar", "Co")} | {"_image": i})
    return out


def write_prior(spec: dict, path: str | Path, header: str = "") -> Path:
    import yaml

    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    text = yaml.safe_dump(spec, allow_unicode=True, sort_keys=False, width=110)
    p.write_text(header + text, encoding="utf-8")
    return p


SYNTHETIC_HEADER = ("# СИНТЕТИЧНЕ апріорне положення Ar — з анатомії фантомів модуля (phantoms.random_tracing), не з\n"
                    "# даних. Лише для тестів і перевірки механіки М2, Н (перевірка замкнена); для знімків не годиться.\n"
                    "# Справжнє — `dentalceph ar-prior-fit --cl-detection train-gt.json` (CL-Detection 2023).\n")
DATA_HEADER = ("# Апріорне положення Ar з даних (М2, Н6). CC BY-NC-ND 4.0 — лише особистий некомерційний конвеєр; файл\n"
               "# не поширювати. Створено `dentalceph ar-prior-fit`; числа — verify, використання — рішення лікаря.\n")
