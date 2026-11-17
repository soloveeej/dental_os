"""Bilateral structures in one lateral image (decisions of 30.10: B6, Ж1–Ж3, З1–З4, З8).

* Projection (Ж2): multipliers g per image axis (1 point source, 0 scanning axis; CBCT-synthetic 0),
  source → mid-sagittal distance D, central ray c through the ear rods: until stage 2 c = working Po +
  (2.3 mm forward, 10.3 mm down) in the FH frame, σ (2.3, 2.8) mm in the Monte-Carlo.  g of an unknown device is
  estimated together with the rotation (З3) — for the report; the Monte-Carlo keeps g ~ U(0, 1).
* Half-widths h (Ж1, З3, З8): the patient's own 3D data first (``half_width_mm`` in the input), then the prior
  table of geometry.yaml (RP between Go and the condyle by height, MT as Go with a wider SD).
* Two contours: the working point is their midpoint, σ = σ_contour / √2 (З1); the pair enters the rotation fit;
  its residual is only a test (χ², 2 degrees of freedom): failed → «asymmetry or contour error — check» and
  σ = ½ residual along it.
* One contour: the predicted doubling D_i = 2h_i·(g ⊙ r_i / D + ω) and, in the Monte-Carlo, the two-point
  mixture: true midpoint = found contour − s_i·(D_i + a_i) / 2, s_i = ±1 (Ж3; a_i — natural asymmetry, my addition).
  Ar slides along the cranial-base contour: t·v, t = (w × u) / (v × u) (З4).
* The rotation is used for the projection error of every angle (З1) — per Monte-Carlo sample by √(ψ² + φ²).
* The side of a contour is never inferred from its sharpness or size (Ж3).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from . import ear_rods as ER
from .geometry import doubling as D
from .geometry import primitives as P

PREMOLARS = {"UPM": "upper_premolar", "LPM": "lower_premolar"}
G_RMS = math.sqrt(1.0 / 3.0)          # RMS of g ~ U(0, 1): scale of the D and c terms for a fitted g


def _rot(alpha_deg: float) -> np.ndarray:
    a = math.radians(alpha_deg)
    return np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])


def _cross(a, b):
    return a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]


def ar_crossing_shift(half, found, v, side, u=None, rp_mid=None):
    """З4, І2: shift of the true Ar from a found single contour, along the base v: −side · t · v,
    t = (w × u) / (v × u), w — half the predicted doubling of the ramus at Ar (half, (..., 2), working units).
    The other ramus contour is a parallel translation of the visible one, so u is the direction of the VISIBLE
    contour — from points that do not slide along the base in this draw (І2): the visible contour itself
    (found Ar → found RP of one contour: the fixed ``u``) or, for an RP with two contours, the midline ramus
    through the RP midpoint ``rp_mid`` and the found Ar translated by the same −side·w (not slid along the base):
        t = (w × a) / (v × a),  a = rp_mid − found + side · w.
    u from the corrected Ar (or from an RP corrected with its own side) fed the shift back into u: the shift turns
    u toward the base, t grows and the shift grows further — intervals up to 120° (0.4.0)."""
    half = np.asarray(half, float)
    v = np.asarray(v, float)
    side = np.asarray(side, float)
    if rp_mid is None:
        uu = np.asarray(u, float)
        t = _cross(half, uu) / _cross(v, uu)
    else:
        a = np.asarray(rp_mid, float) - np.asarray(found, float) + side[..., None] * half
        t = _cross(half, a) / _cross(v, a)
    return -side[..., None] * t[..., None] * v


def single_ar_weight(toward, L, model: str = "likelihood", q: float = 0.5) -> np.ndarray:
    """Л2: the likelihood that ONE contour of Ar is seen, for a draw (or the point estimates) in which the midpoint lies
    ``toward`` from the found contour along found → Ba (the component of the shift; < 0 — the visible contour is the
    posterior one) and Ba lies ``L`` from the found contour:
      the midpoint beyond Ba — 0: without rotation Ar lies on the basilar part; the only true limit, it replaces
      «the second Ar not beyond Ba» (І2, К1);
      the other (posterior) Ar beyond Ba, the midpoint not (L/2 < toward ≤ L) — 1: that side's ramus meets the base
      only beyond Ba, so one contour is unavoidable — the simplest explanation of what is seen;
      both Ar on the base — q/2: the second one was missed.  q is the share of cases in which, of two existing
      contours, only one is shown (the share of second contours a detector misses — stage 3, verify); the one shown
      is either of the two, so a given side gets q/2 (Л2 says «q»; with q per side the model would match a generator
      that never shows the second contour, q = 1 here).
    The weights multiply the prior of the midpoint's position (Л3: uniform until stage 3).
    model "reject" — К1, for the comparison: 0 when the second Ar would lie beyond Ba, else 1."""
    t = np.asarray(toward, float)
    L = np.asarray(L, float)
    if model == "reject":
        return np.where(2.0 * t > L, 0.0, 1.0)
    return np.where(t > L, 0.0, np.where(2.0 * t > L, 1.0, 0.5 * float(q)))


def ar_beyond_limit(shift, limit, e=None, L=None) -> np.ndarray:
    """І2: the second Ar (the other contour's crossing, found + 2·shift) farther toward Ba than Ba itself — the
    basilar part of the occipital bone ends there and the condyle contour crosses other structures beyond it:
    no Ar in that configuration (not clipped to Ba — that would invent a point on Ba).
    limit: {"e": unit vector found Ar → Ba, "L": |Ba − found Ar|} (working units); e, L — per draw instead (n, 2),
    (n,) when the points are drawn with their noise (К1 check)."""
    sh = 2.0 * np.asarray(shift, float)
    if e is None:
        return sh @ np.asarray(limit["e"], float) > float(limit["L"])
    return np.einsum("ni,ni->n", sh, np.asarray(e, float)) > np.asarray(L, float)


@dataclass
class Projection:
    g_spec: tuple                 # ("fixed", array) | ("uniform", lo, hi) | ("grid",) — Л5, g_log_prior
    g_det: np.ndarray             # value for the deterministic output (known g, else the fallback 0.5; Л5 — prior mean)
    g_source: str                 # input | cbct_synthetic | unknown | device_prior
    d_spec: tuple                 # ("fixed", value) | ("uniform", lo, hi)
    d_det: float
    d_source: str                 # input | unknown
    center: np.ndarray | None     # central ray, working units
    center_cov: np.ndarray        # 2×2, working units², image frame
    center_source: str | None     # input | ear_rod_mark | ear_rods_similarity | Po_offset
    alpha_deg: float              # inclination of the head horizontal (FH) in the image
    horizontal: str               # FH | HP_SN_minus_7 | image
    g_fit: bool = True            # З3: estimate g of an unknown device with the rotation
    scale_rel_sd: float = 0.0     # І3: σ of the rough scale (mm not trusted, working units per mm from U1 / S–N)
    center_anchor: np.ndarray | None = None   # the point the central ray is offset from in mm (Po), working units
    g_log_prior: np.ndarray | None = None     # Л5: log density of the device's g on the grid of І5 (doubling._grid(2))
    g_prior_info: dict | None = None          # Л5: where the prior comes from (device key, images, D) — for the report

    @property
    def geometric_zero(self) -> bool:
        return self.g_spec[0] == "fixed" and not np.any(self.g_det)

    def sample(self, rng: np.random.Generator, n: int) -> dict:
        """g (per image axis, Ж2), D and the central ray for every Monte-Carlo draw — one device per draw, shared
        by the rotation of a single pair (И4 г) and by the single-contour mixture.
        І3: with a rough scale also f — the true working units per mm of the draw over the rough estimate, f ~
        N(1, σ) — by which every mm quantity is put into working units in that draw (the offset of the central ray
        from Po here; ω, asymmetry and the point σ where they are used)."""
        if self.g_spec[0] == "fixed":
            g = np.broadcast_to(np.asarray(self.g_spec[1], float), (n, 2)).copy()
        elif self.g_spec[0] == "grid":
            g = sample_g_grid(rng, self.g_log_prior, n)                 # Л5: g of the device, not U(0, 1)
        else:
            g = rng.uniform(self.g_spec[1], self.g_spec[2], (n, 2))
        dsrc = np.full(n, float(self.d_spec[1])) if self.d_spec[0] == "fixed" else \
            rng.uniform(self.d_spec[1], self.d_spec[2], n)
        f = np.maximum(1.0 + self.scale_rel_sd * rng.standard_normal(n), 0.2) if self.scale_rel_sd > 0 else None
        c0 = self.center if self.center is not None else np.zeros(2)
        if np.any(self.center_cov):
            wv, vv = np.linalg.eigh(self.center_cov)
            c = c0 + rng.standard_normal((n, 2)) @ (vv @ np.diag(np.sqrt(np.clip(wv, 0, None)))).T
        else:
            c = np.broadcast_to(np.asarray(c0, float), (n, 2)).copy()
        if f is not None and self.center_anchor is not None:      # the mm offset from Po at the draw's scale
            c = self.center_anchor + f[:, None] * (c - self.center_anchor)
        out = {"g": g, "d": dsrc, "c": c}
        if f is not None:
            out["f"] = f
        return out

    def report(self, coords) -> dict:
        return {"g": [float(x) for x in self.g_det], "g_source": self.g_source,
                "g_range": [float(self.g_spec[1]), float(self.g_spec[2])] if self.g_spec[0] == "uniform" else None,
                "source_to_midsagittal_mm": self.d_det, "source_to_midsagittal_source": self.d_source,
                "source_to_midsagittal_range_mm": None if self.d_spec[0] == "fixed"
                else [float(self.d_spec[1]), float(self.d_spec[2])],
                "central_ray": self.center_source,
                "central_ray_point": None if self.center is None else coords(self.center),
                "horizontal": self.horizontal}


def sample_g_grid(rng: np.random.Generator, log_density, n: int) -> np.ndarray:
    """Л5: n draws of g from a density on the grid of І5 — a node by its cell's mass (trapezoid cells: half at the box
    edges), then uniformly within its cell: [x − h/2, x + h/2], at the box edges the half cell inside it (огляд кроку
    3, 11: clipping a whole cell piled the draws on g = 0 and 1)."""
    step = 1.0 / (D.G_GRID - 1)
    pts, _ = D._grid(2)
    lp = np.asarray(log_density, float)
    mass = np.exp(lp - lp.max()) * D._cell_weights()
    idx = rng.choice(len(mass), size=n, p=mass / mass.sum())
    x = pts[idx]
    lo, hi = np.maximum(x - step / 2.0, 0.0), np.minimum(x + step / 2.0, 1.0)
    return lo + (hi - lo) * rng.uniform(0.0, 1.0, (n, 2))


def head_horizontal(cfg, pts: dict, uncertain: set) -> tuple[float, str]:
    """Inclination of the head horizontal in the image: FH (Po → Or); without a trusted FH — Burstone's HP,
    SN turned by ``hp_from_sn_deg`` (decision 30.10); otherwise the image x axis (flagged by the caller)."""
    def ok(a, b):
        return a in pts and b in pts and not ({a, b} & uncertain) and float(np.linalg.norm(pts[b] - pts[a])) > 1e-6

    if ok("Po", "Or"):
        return float(P.incl(pts["Po"], pts["Or"])), "FH"
    if ok("S", "N"):
        return float(P.incl(pts["S"], pts["N"])) - float(cfg.geometry.get("hp_from_sn_deg", 7.0)), "HP_SN_minus_7"
    return 0.0, "image"


def projection(cfg, doc: dict, pts: dict, uncertain: set, frame, unit_per_mm: float | None,
               rough_rel_sd: float = 0.0, g_prior: dict | None = None) -> Projection:
    """``g_prior`` (Л5): the device's posterior of g from its other images (device_prior.prior_for_case) — used only
    when g is not known (a known g of the input or a CBCT-synthesised ceph wins)."""
    g = cfg.geometry
    pr = g["projection"]
    img, sc = doc["image"], doc.get("scale") or {}
    g_lp, g_info = None, None
    if img.get("acquisition") == "cbct_synthetic":
        gv = np.asarray(pr["cbct_synthetic_g"], float)
        g_spec, g_src = ("fixed", gv), "cbct_synthetic"
    elif sc.get("projection_g") is not None:
        gv = np.asarray(sc["projection_g"], float)
        g_spec, g_src = ("fixed", gv), "input"
    elif g_prior is not None:
        g_lp, g_info = np.asarray(g_prior["log_density"], float), g_prior.get("info")
        gv = np.asarray(D.g_prior_moments(g_lp)["mean"], float)
        g_spec, g_src = ("grid",), "device_prior"
    else:
        lo, hi = pr["g"]["unknown_range"]
        gv = np.full(2, float(pr["g"]["deterministic"]))
        g_spec, g_src = ("uniform", float(lo), float(hi)), "unknown"
    dd = pr["source_to_midsagittal_mm"]
    if sc.get("source_to_midsagittal_mm") is not None:
        dv = float(sc["source_to_midsagittal_mm"])
        d_spec, d_src = ("fixed", dv), "input"
    else:
        dv = float(dd["deterministic"])
        d_spec, d_src = ("uniform", float(dd["unknown_range"][0]), float(dd["unknown_range"][1])), "unknown"
    alpha, horiz = head_horizontal(cfg, pts, uncertain)
    cr = g["central_ray"]
    center, ccov, csrc, anchor = None, np.zeros((2, 2)), None, None
    er = ER.analyse(doc, cfg)                   # етап 2, крок 4: мітки олив на знімку — самі, з невизначеністю
    if er is not None and er.get("central_ray_px") is not None:
        center = frame.to_model(np.asarray(er["central_ray_px"], float))
        ccov = ER.model_cov(frame, er["central_ray_cov_px"])
        csrc = er["central_ray_source"]
    elif doc.get("central_ray_px") is not None:
        center = frame.to_model(np.asarray(doc["central_ray_px"], float))
        csrc = doc.get("central_ray_source") or "input"
    elif cr["from"] in pts and cr["from"] not in uncertain and unit_per_mm is not None:
        rot = _rot(alpha)
        center = pts[cr["from"]] + rot @ np.asarray(cr["offset_mm"], float) * unit_per_mm
        ccov = rot @ np.diag(np.asarray(cr["sigma_mm"], float) ** 2) @ rot.T * unit_per_mm ** 2
        csrc = f"{cr['from']}_offset"
        anchor = np.asarray(pts[cr["from"]], float)
    return Projection(g_spec, gv, g_src, d_spec, dv, d_src, center, ccov, csrc, alpha, horiz,
                      g_fit=bool(pr["g"].get("fit", True)) and g_src in ("unknown", "device_prior"),
                      scale_rel_sd=float(rough_rel_sd or 0.0), center_anchor=anchor, g_log_prior=g_lp,
                      g_prior_info=g_info)


# ---------------------------------------------------------------------------- half-widths h (Ж1, З3, З8)

def _prior(entry, sex):
    if not isinstance(entry, dict) or "any" not in entry:
        return None
    return entry.get(sex) if sex in entry else entry.get("any")


def _premolar_position(code, fop_variant, fop_teeth, pi):
    pos = pi.get("position") or {}
    if fop_variant in ("PM1", "PM2"):
        return pos.get(fop_variant)
    tooth = (fop_teeth or {}).get(PREMOLARS[code])
    if tooth and tooth[0] in "1234" and tooth[1] in "45":       # permanent first / second premolar (FDI)
        return pos.get("PM1" if tooth[1] == "4" else "PM2")
    return None                                                 # deciduous molar or not stated


def half_width(cfg, code: str, sex, fop_variant, fop_teeth, own: dict | None, pts: dict | None = None,
               alpha_deg: float = 0.0) -> dict:
    """{mu, sd, source, uses} — sd 0 means fixed (own 3D data without an SD); mu None — no source."""
    if own and code in own:
        e = own[code]
        return {"mu": float(e["value_mm"]), "sd": float(e.get("sd_mm") or 0.0), "source": e["source"]}
    pri = cfg.geometry.get("half_width_prior_mm") or {}
    if code in PREMOLARS:
        pi = cfg.geometry.get("premolar_interpolation") or {}
        pos = _premolar_position(code, fop_variant, fop_teeth, pi)
        if pos is None:
            return {"mu": None, "sd": None, "source": None, "reason": "premolar_tooth_unknown"}
        frm, to = pi.get("from"), (pi.get("to") or {}).get(code)
        a, b = _prior(pri.get(frm), sex), _prior(pri.get(to), sex)
        if a is None or b is None:
            return {"mu": None, "sd": None, "source": None, "reason": "half_width_not_set"}
        sd = (pi.get("sd_mm") or {}).get(code)
        return {"mu": a[0] + pos * (b[0] - a[0]), "sd": float(sd) if sd is not None else a[1] + pos * (b[1] - a[1]),
                "source": "prior_interpolated", "position": pos, "uses": [frm, to]}
    rule = pri.get(code)
    if isinstance(rule, dict) and "interpolate" in rule:              # З8: RP between Go and the condyle by height
        lo_c, hi_c = rule["interpolate"]
        a, b = _prior(pri.get(lo_c), sex), _prior(pri.get(hi_c), sex)
        frac = 0.5
        if pts and all(c in pts for c in (lo_c, hi_c, code)):
            up = _rot(alpha_deg) @ np.array([0.0, 1.0])
            span = float(np.dot(pts[hi_c] - pts[lo_c], up))
            if abs(span) > 1e-6:
                frac = min(max(float(np.dot(pts[code] - pts[lo_c], up)) / span, 0.0), 1.0)
        return {"mu": a[0] + frac * (b[0] - a[0]), "sd": float(rule["sd_mm"]), "source": "prior_rule",
                "position": frac, "uses": [lo_c, hi_c]}
    if isinstance(rule, dict) and "like" in rule:                     # З8: MT as Go, wider SD
        a = _prior(pri.get(rule["like"]), sex)
        return {"mu": a[0], "sd": a[1] * float(rule["sd_factor"]), "source": "prior_rule", "uses": [rule["like"]]}
    v = _prior(rule, sex)
    if v is None:
        return {"mu": None, "sd": None, "source": None, "reason": "half_width_not_set"}
    return {"mu": float(v[0]), "sd": float(v[1]), "source": "prior"}


# ---------------------------------------------------------------------------- rotation for the Monte-Carlo

@dataclass
class OmegaModel:
    """ω (head frame) for the Monte-Carlo.
    Joint fit: the solutions of the fit (every combination of sides), each with its Gauss–Newton covariance, drawn
    with weights ∝ exp(−Δχ²/2), the priors of h and g included (И5; Δχ² < 4 only flags «ambiguous»).
    One pair (И4 г): ω tied to that pair in every draw — with the draw's g ~ U(0, 1), D and central ray, h from
    its prior, the side ±1 and the contour + asymmetry error of the separation (both axes, the vertical one
    included): ω = to_head((s·d − e) / 2h − g ⊙ ρ).  So the tilt is never set to 0, and with an unknown g a pair far
    from the ear rods (Go) gives a wide ω — honestly (it cannot tell geometry from asymmetry)."""
    solutions: list = field(default_factory=list)       # [(ω head (2,), cov (2, 2))]
    alpha_deg: float = 0.0
    weights: list | None = None                         # one per solution, sum 1 (None — equal)
    tie: dict | None = None                             # {"d": mm image (2,), "mid": working (2,), "h": (mu, sd),
    proj: "Projection | None" = None                    #  "cov_e": mm² image (2, 2), "unit_per_mm": k}

    @property
    def estimated(self) -> bool:
        return bool(self.solutions) or self.tie is not None

    def sample(self, rng: np.random.Generator, n: int, ps: dict | None = None) -> np.ndarray:
        """ω per sample, head frame (n, 2); zeros when the rotation is not estimated; ps — the device per draw.
        І3, rough scale: the fit's ω (in the mm of the rough estimate) scales as 1/f in a draw whose scale is f
        times the estimate — the predicted doubling in working units does not change, ω in degrees does."""
        if self.tie is not None:
            return self._tied(rng, n, ps if ps is not None else self.proj.sample(rng, n))
        if not self.solutions:
            return np.zeros((n, 2))
        if len(self.solutions) > 1:
            w = np.asarray(self.weights if self.weights is not None else np.ones(len(self.solutions)), float)
            pick = rng.choice(len(self.solutions), size=n, p=w / w.sum())
        else:
            pick = np.zeros(n, int)
        out = np.zeros((n, 2))
        z = rng.standard_normal((n, 2))
        for k, (om, cov) in enumerate(self.solutions):
            sel = pick == k
            wv, vv = np.linalg.eigh(np.asarray(cov, float))
            L = vv @ np.diag(np.sqrt(np.clip(wv, 0.0, None)))
            out[sel] = np.asarray(om, float) + z[sel] @ L.T
        if ps is not None and ps.get("f") is not None:
            out = out / ps["f"][:, None]
        return out

    def _tied(self, rng, n, ps) -> np.ndarray:
        t = self.tie
        mu, sd = t["h"]
        h = np.maximum(mu + sd * rng.standard_normal(n), 1.0) if sd else np.full(n, float(mu))
        side = rng.choice((-1.0, 1.0), size=n)
        wv, vv = np.linalg.eigh(np.asarray(t["cov_e"], float))
        e = rng.standard_normal((n, 2)) @ (vv @ np.diag(np.sqrt(np.clip(wv, 0.0, None)))).T
        f = ps.get("f") if ps.get("f") is not None else np.ones(n)
        k = float(t["unit_per_mm"]) * f                                 # І3: working units per mm of the draw
        rho = (np.asarray(t["mid"], float) - ps["c"]) / k[:, None] / ps["d"][:, None]               # image frame
        d_mm = np.asarray(t["d"], float)[None, :] / f[:, None]         # t["d"] is in the mm of the rough estimate
        om_img = (side[:, None] * d_mm - e) / (2.0 * h[:, None]) - ps["g"] * rho
        return om_img @ _rot(-self.alpha_deg).T


def _asin_abs_deg(x) -> float:
    return math.degrees(math.asin(min(1.0, abs(float(x)))))


def rotation_angles_deg(omega: np.ndarray):
    """|ψ|, |φ| and the total rotation √(ψ² + φ²) in degrees for ω samples (n, 2)."""
    psi = np.degrees(np.arcsin(np.clip(np.abs(omega[:, 0]), 0.0, 1.0)))
    phi = np.degrees(np.arcsin(np.clip(np.abs(omega[:, 1]), 0.0, 1.0)))
    return psi, phi, np.hypot(psi, phi)


def projection_error_bound(total_deg, spec: dict):
    """З1 (Ahlqvist, after Yoon 2001): ± bound of the projection error of an angle for a total rotation."""
    t = np.asarray(total_deg, float)
    out = np.zeros_like(t)
    for start, bound in spec["bands"]:
        out = np.where(t >= start - 1e-9, float(bound), out)
    return out


# ---------------------------------------------------------------------------- the Monte-Carlo mixture (Ж3, З4)

@dataclass
class Mixture:
    points: dict                  # code -> {"found", "h": (mu, sd), "asym_sd": (2,) head | None,
    proj: Projection              #          "ar": {u, v, rp_mid, rp_code, limit} | None}
    unit_per_mm: float
    meta: dict = field(default_factory=dict)
    stats: dict = field(default_factory=dict)   # filled by displacements: per draw checks of the last run

    def displacements(self, rng: np.random.Generator, n: int, omega_head: np.ndarray, ps: dict | None = None,
                      samples: dict | None = None) -> dict:
        """code -> (n, 2) shift of the true midpoint from the found contour (working units); omega_head (n, 2) —
        the rotation of each sample; ps — the device of each sample (Projection.sample), the same one the rotation
        of a single pair was tied to (И4 г).
        Ar (З4, І2): slides along the base, u from the visible contour; a single contour of RP lies on that same
        visible contour, so it takes the side of Ar in every draw — or, marked as the other side's contour (К4), the
        opposite side, and u then runs from the found Ar to RP moved onto the side of Ar (RP + 2s·w_RP, w_RP — half
        the predicted doubling of RP) in each draw.
        Л2: every draw gets the likelihood that one contour of Ar is seen (``single_ar_weight``: 0 with the midpoint
        beyond Ba, 1 when the other Ar would lie beyond Ba, q/2 when both lie on the base; the 20° rule — 0 too); the
        caller (uncertainty.run) weighs the WHOLE draw with it (К1 rejected the draws with the second Ar beyond Ba —
        exactly the configuration that explains one contour best).  ``stats[Ar]``: ``weight`` (n,); ``beyond`` — the
        other Ar beyond Ba; ``midpoint_beyond``; ``visible_posterior`` — the visible contour is the posterior one (the
        other crosses the base farther from Ba); ``ill_conditioned``.
        Л6: a contour of Ar marked as running into one of the two contours of RP or Go has the side of that contour.
        samples (code -> (n, 2), the points of the draws with their noise): the directions of Ar — u (found Ar → RP),
        v (Ar → Ba) — and the limit (Ba) are taken from them in each draw, so their uncertainty enters (the check of
        К1: with the visible contour the posterior one, found Ar lies 1–6 mm from Ba and v from those two points is
        uncertain by tens of degrees — with v fixed the intervals were too narrow).  Without samples — the found
        points (fixed)."""
        pr = self.proj
        ps = ps if ps is not None else pr.sample(rng, n)
        g, dsrc, c = ps["g"], ps["d"], ps["c"]
        kd = self.unit_per_mm * (ps["f"] if ps.get("f") is not None else np.ones(n))   # І3: units per mm, per draw
        rot = _rot(pr.alpha_deg)
        om_img = omega_head @ rot.T
        out = {}
        shared = {}                                  # code of RP -> (code of Ar, +1 the same contour / −1 the other)
        for code in sorted(self.points):
            ar = self.points[code].get("ar")
            if ar is not None and ar.get("rp_code") in self.points:
                shared[ar["rp_code"]] = (code, -1.0 if ar.get("rp_other_side") else 1.0)
        halves, sides = {}, {}

        def half_of(code_):
            """Half the predicted doubling of a point in this run (drawn once: h, asymmetry), working units."""
            if code_ not in halves:
                spec_ = self.points[code_]
                mu, sd = spec_["h"]
                h = np.maximum(mu + sd * rng.standard_normal(n), 1.0) if sd else np.full(n, mu)
                r_mm = (np.asarray(spec_["found"], float) - c) / kd[:, None]
                dvec = 2.0 * h[:, None] * (g * r_mm / dsrc[:, None] + om_img)                   # mm
                if spec_.get("asym_sd") is not None:                                              # right − left
                    dvec = dvec + (rng.standard_normal((n, 2)) * np.asarray(spec_["asym_sd"], float)) @ rot.T
                halves[code_] = kd[:, None] * dvec / 2.0
            return halves[code_]

        for code in sorted(self.points, key=lambda c_: (self.points[c_].get("ar") is None, c_)):    # Ar first
            spec = self.points[code]
            ar = spec.get("ar")
            other = ar is not None and ar.get("rp_other_side") and ar.get("rp_code") in self.points
            if other:
                half_of(ar["rp_code"])               # К4: RP's doubling is needed for u before the side of Ar
            half = half_of(code)
            s = rng.choice((-1.0, 1.0), size=n)
            if code in shared:
                s = sides[shared[code][0]] * shared[code][1]
            if ar is not None and ar.get("side_from") is not None:
                # Л6: the annotator says which of the two contours of RP (or Go) the contour of Ar runs into — the side
                # is that contour's in each draw: the one the draw's predicted doubling there points to
                s = self._marked_side(ar["side_from"], rng, n, g, dsrc, c, kd, om_img)
            sides[code] = s
            if ar is not None:                                       # З4: Ar slides along the cranial base
                def drawn(c_, fixed_):
                    return np.asarray(samples[c_], float) if (samples is not None and c_ in samples) else \
                        np.broadcast_to(np.asarray(fixed_, float), (n, 2))

                def unit_rows(x_):
                    return x_ / np.maximum(np.linalg.norm(x_, axis=1, keepdims=True), 1e-12)

                found_d = drawn(code, spec["found"])
                u_ = ar["u"]
                if ar.get("u_code") is not None and ar.get("rp_mid") is None:      # the visible contour Ar → RP
                    rp_d = drawn(ar["u_code"], ar["u_point"])
                    if other:                        # К4: the visible ramus contour through RP moved onto Ar's side
                        rp_d = rp_d + 2.0 * s[:, None] * halves[ar["rp_code"]]
                    u_ = unit_rows(rp_d - found_d)
                elif other:                          # (no RP code given: the found RP moved onto Ar's side)
                    rp_d = np.asarray(self.points[ar["rp_code"]]["found"], float) + 2.0 * s[:, None] * \
                        halves[ar["rp_code"]]
                    u_ = unit_rows(rp_d - found_d)
                v_ = ar["v"]
                if ar.get("v_code") is not None:                                     # v from Ar → Ba
                    v_ = unit_rows(drawn(ar["v_code"], ar["v_point"]) - found_d)
                vp_ = ar.get("v_prior")
                if vp_ is not None and ar.get("v_code") is not None:
                    # Н3 (в): the draw's chord combined with the prior's direction from the draw's S, N, Ba (and Co),
                    # that direction turned by its own spread in each draw — so a draw is one of the combined estimate
                    # from its posterior (w_c·chord + w_p·(prior + η): the mean and the variance of that combination)
                    chord_d = drawn(ar["v_code"], ar["v_point"]) - found_d
                    cdp_, fxp_ = vp_["codes"], vp_["fixed"]
                    tri_ = [drawn(cdp_[k_], fxp_[k_]) for k_ in ("S", "N", "Ba")]
                    co_ = drawn(cdp_["Co"], fxp_["Co"]) if cdp_.get("Co") is not None else None
                    u_p, s_p = vp_["model"].direction(*tri_, Co=co_)
                    eta = rng.standard_normal(n) * s_p
                    ce_, se_ = np.cos(eta), np.sin(eta)
                    u_p = np.stack([ce_ * u_p[:, 0] - se_ * u_p[:, 1], se_ * u_p[:, 0] + ce_ * u_p[:, 1]], axis=-1)
                    nrm_ = unit_rows(np.stack([-chord_d[:, 1], chord_d[:, 0]], axis=-1))
                    var_perp = np.einsum("ni,ij,nj->n", nrm_, np.asarray(vp_["cov"], float), nrm_)
                    v_, _, _ = combine_base_direction(chord_d, var_perp, u_p, s_p)
                rp_mid = None if ar.get("rp_mid") is None else (drawn(ar["u_code"], ar["rp_mid"])
                                                                 if ar.get("u_code") else ar["rp_mid"])
                shift = ar_crossing_shift(half, found_d, v_, s, u=u_, rp_mid=rp_mid)
                # review of К (S1): the 20° rule holds in every draw too — with the found Ar 1–3 mm from Ba the drawn v
                # can come almost parallel to the ramus, and t = (w × u)/(v × u) explodes (shifts of metres); such a
                # crossing is ill-conditioned, the draw is rejected whole like an impossible one (for both sides
                # alike, so no side is favoured; nothing is hidden)
                a_dir = ar["a_dir"] if ar.get("rp_mid") is not None else None
                if a_dir is None and np.ndim(u_) == 1 and np.ndim(v_) == 1:
                    ill = np.zeros(n, bool)
                else:
                    uu = np.broadcast_to(np.asarray(u_, float), (n, 2)) if rp_mid is None else \
                        unit_rows(np.asarray(rp_mid, float) - found_d + s[:, None] * half)
                    vv = np.broadcast_to(np.asarray(v_, float), (n, 2))
                    cosang = np.abs(np.einsum("ni,ni->n", uu, vv))
                    ill = cosang > math.cos(math.radians(float(ar.get("min_angle_deg", 20.0))))
                st_ = {"ill_conditioned": ill, "weight": np.where(ill, 0.0, 1.0)}
                if ar.get("limit") is not None:
                    lim_pt = (ar["limit"]["point"] if ar["limit"].get("along_shift") else
                              np.asarray(spec["found"], float) + ar["limit"]["e"] * ar["limit"]["L"])
                    to_lim = drawn(ar["limit"]["code"], lim_pt) - found_d
                    if ar["limit"].get("along_shift"):
                        # огляд Н (S1): along the draw's own combined direction — the one its shift runs along
                        e_d = unit_rows(np.broadcast_to(np.asarray(v_, float), (n, 2)))
                        L_d = np.einsum("ni,ni->n", to_lim, e_d)
                    else:
                        L_d = np.linalg.norm(to_lim, axis=1)
                        e_d = to_lim / np.maximum(L_d, 1e-12)[:, None]
                    toward = np.einsum("ni,ni->n", shift, e_d)
                    # Л2: the likelihood of one contour (weights 0 / q/2 / 1) instead of rejecting «impossible» draws;
                    # the caller (uncertainty.run) weighs the WHOLE draw with it and drops the weight-0 ones
                    st_.update(beyond=2.0 * toward > L_d, midpoint_beyond=toward > L_d, visible_posterior=toward < 0.0)
                    st_["weight"] = st_["weight"] * single_ar_weight(toward, L_d, ar.get("model", "likelihood"),
                                                                       ar.get("q", 0.5))
                pr_ = ar.get("prior")
                if pr_ is not None and st_.get("visible_posterior") is not None:
                    # М2: the log prior density of each draw's midpoint, from the draw's own S, N, Ba (and Co): the
                    # caller (uncertainty.run) applies it to the share of each hypothesis («side») or to every draw.
                    # The hypotheses are the VISIBLE CONTOUR (posterior: the midpoint away from Ba), not the left /
                    # right label s — which of the two that is depends on the sign of the draw's doubling along the
                    # base, and with an uncertain rotation it changes from draw to draw (огляд М, M1)
                    cd_, fx_ = pr_["codes"], pr_["fixed"]
                    tri = [drawn(cd_[k_], fx_[k_]) for k_ in ("S", "N", "Ba")]
                    co_d = drawn(cd_["Co"], fx_["Co"]) if cd_.get("Co") is not None else None
                    st_["log_prior"] = pr_["model"].log_density(found_d + shift, *tri, Co=co_d)
                    st_["prior_group"] = np.where(st_["visible_posterior"], 1.0, -1.0)
                    st_["prior_mode"] = pr_["mode"]
                self.stats[code] = st_
                out[code] = shift
                continue
            out[code] = -s[:, None] * half
        return out

    @staticmethod
    def _marked_side(sf: dict, rng, n, g, dsrc, c, kd, om_img) -> np.ndarray:
        """Л6: the side (±1, the convention of the mixture: the found contour = midpoint + s·half) of the contour of a
        point with two contours (RP or Go) the annotator marked as the one the contour of Ar runs into — by the
        predicted doubling there in each draw (h from its prior, the draw's g, D, central ray and ω): the marked contour
        lies on the side its offset from the midpoint points to.  огляд О: with the spread of the separation known
        (``cov_draw``: the contours and the natural asymmetry, mm² — the geometry is drawn here explicitly) the side is
        drawn in each draw with its probability (mark_side_llr), and flipped with the probability that the label names
        the other placed point (``p_label``) — at a small rotation the asymmetry can outweigh the predicted doubling
        there (a mark that uncertain is not used at all)."""
        mu, sd = sf["h"]
        h = np.maximum(mu + sd * rng.standard_normal(n), 1.0) if sd else np.full(n, float(mu))
        r_mm = (np.asarray(sf["mid"], float) - c) / kd[:, None]
        half = kd[:, None] * h[:, None] * (g * r_mm / dsrc[:, None] + om_img)
        off = np.asarray(sf["offset"], float)
        if sf.get("cov_draw") is None:
            return np.where(half @ off >= 0.0, 1.0, -1.0)
        llr = mark_side_llr(off[None, :] / kd[:, None], half / kd[:, None], sf["cov_draw"])
        p_plus = 1.0 / (1.0 + np.exp(-np.clip(llr, -700.0, 700.0)))
        s = np.where(rng.random(n) < p_plus, 1.0, -1.0)
        if sf.get("p_label"):                        # огляд О2 (N1): the label names the other placed point
            s = np.where(rng.random(n) < float(sf["p_label"]), -s, s)
        return s


# ---------------------------------------------------------------------------- per-case analysis

MARK_SIDE_DRAWS = 4000          # огляд О2 (N2): the draws of the mapping of a Л6 mark (technical, as the rotation summary)


def mark_side_llr(offset_mm, half_mm, cov_sep_mm):
    """огляд О (Л6): log P(the marked contour is on side +1) − log P(side −1) for a pair whose separation
    sep = 2·offset (the marked contour minus the other one, mm) is N(s·2·half, Σ) on side s — the predicted doubling
    there (half of it, mm, convention of the mixture) and the spread of the separation Σ (the two contours, the natural
    asymmetry, g / D / c; mm²):  2·sepᵀΣ⁻¹(2·half) = 8·offsetᵀΣ⁻¹half.  offset and half: (2,) or (n, 2) row-wise."""
    off = np.asarray(offset_mm, float)
    w = np.linalg.solve(np.asarray(cov_sep_mm, float), off.T).T
    return 8.0 * np.sum(np.asarray(half_mm, float) * w, axis=-1)


def _head_var(cov_img: np.ndarray, alpha_deg: float) -> np.ndarray:
    rot = _rot(-alpha_deg)
    return np.diag(rot @ cov_img @ rot.T)


def _new_use() -> dict:
    return {"g_det": False, "priors": set(), "premolar_interp": False, "asym": set(), "asym_like": set(),
            "ar_assumed": set(), "ambiguity": False, "single_asym": False, "ar_shift": False, "ar_limit": False,
            "ar_q": False, "ar_mark": False, "ar_mark_side": False, "ar_prior": False, "ar_prior_direction": False,
            "ar_prior_side_rule": False, "ar_prior_safeguard": False}


def combine_base_direction(chord, var_perp, u_prior, s_prior):
    """Н3 (в): the direction of the cranial base at Ar from two estimates weighed by their precision — the chord
    found Ar → Ba (its angular SD ≈ the SD of the two points across it over its length, √2·σ/L for one σ) and the
    prior's direction from the mean mid-sagittal Ar to Ba (ArPrior.direction).  A short chord leaves it to the prior,
    a long one to the chord — no threshold.  Vectorised over (..., 2): chord (unnormalised, Ar → Ba), var_perp (...,)
    in the units² of the chord, u_prior (..., 2) unit, s_prior (...,) radians.  Returns the unit direction, the weight
    of the prior and the angular SD of the chord."""
    chord = np.asarray(chord, float)
    L = np.linalg.norm(chord, axis=-1)
    s_c = np.sqrt(np.maximum(np.asarray(var_perp, float), 0.0)) / np.maximum(L, 1e-12)
    th_c = np.arctan2(chord[..., 1], chord[..., 0])
    u_prior = np.asarray(u_prior, float)
    th_p = np.arctan2(u_prior[..., 1], u_prior[..., 0])
    d = (th_p - th_c + math.pi) % (2.0 * math.pi) - math.pi
    s_p = np.asarray(s_prior, float)
    w_p = s_c * s_c / np.maximum(s_c * s_c + s_p * s_p, 1e-300)
    th = th_c + w_p * d
    return np.stack([np.cos(th), np.sin(th)], axis=-1), w_p, s_c


def _ar_directions(cfg, pts, uncertain, tangents, alpha_deg, rot_significant, dir_prior=None, report=None):
    """З4: u (Ar → RP) and v (contour tangent → Ar → Ba → horizontal) for the shift of Ar, or why Ar cannot
    be determined.  Returns (u, v, source of v, source of u, reason or None).
    Н3 (в): with the prior from data (``dir_prior``: its direction toward Ba, angular SD and the covariance of found
    Ar + Ba) the chord Ar → Ba is combined with the prior's direction by their precisions (``Ar_Ba_prior``) — before
    the 20° rule, so the rule judges the direction used; ``report`` gets what was combined.  Without the σ of the
    points the precisions are unknown: the chord alone (the stage-2 tangent of the base contour will replace the chord
    in that combination)."""
    ars = cfg.geometry.get("ar_shift") or {}
    ar_code, rp_code = (ars.get("ramus") or ["Ar", "RP"])
    _, ba_code = (ars.get("base") or ["Ar", "Ba"])
    head = _rot(alpha_deg)
    if rp_code in pts and rp_code not in uncertain and np.linalg.norm(pts[rp_code] - pts[ar_code]) > 1e-6:
        u, u_src = P.unit(pts[rp_code] - pts[ar_code]), "Ar_RP"
    else:
        u, u_src = head @ np.array([0.0, 1.0]), "vertical_assumed"
    if tangents.get(ar_code) is not None and np.linalg.norm(tangents[ar_code]) > 1e-9:
        v, v_src = P.unit(np.asarray(tangents[ar_code], float)), "contour_tangent"
    elif ba_code in pts and ba_code not in uncertain and np.linalg.norm(pts[ba_code] - pts[ar_code]) > 1e-6:
        chord = pts[ba_code] - pts[ar_code]
        v, v_src = P.unit(chord), "Ar_Ba"
        if dir_prior is not None:
            if dir_prior.get("cov") is None:
                if report is not None:
                    report["base_direction"] = {"combined_with_prior": False, "reason": "sigma_not_set"}
            else:
                nrm = P.normal(v)
                vp = float(nrm @ np.asarray(dir_prior["cov"], float) @ nrm)
                v_c, w_p, s_c = combine_base_direction(chord, vp, dir_prior["u"], dir_prior["s"])
                d_p = math.degrees(math.atan2(float(_cross(v, dir_prior["u"])), float(v @ dir_prior["u"])))
                d_c = math.degrees(math.atan2(float(_cross(v, v_c)), float(v @ v_c)))
                v, v_src = v_c, "Ar_Ba_prior"
                if report is not None:
                    report["base_direction"] = {"combined_with_prior": True, "chord_sd_deg": math.degrees(float(s_c)),
                                                "prior_sd_deg": math.degrees(float(dir_prior["s"])),
                                                "prior_weight": float(w_p), "prior_minus_chord_deg": d_p,
                                                "combined_minus_chord_deg": d_c}
    elif rot_significant:
        return None, None, None, u_src, "no_Ba_significant_rotation"
    else:
        v, v_src = head @ np.array([1.0, 0.0]), "horizontal_assumed"
    ang = math.degrees(math.acos(min(1.0, abs(float(np.dot(u, v))))))
    if ang < float(ars.get("min_angle_deg", 20.0)):
        return None, None, v_src, u_src, "ramus_and_base_nearly_parallel"
    return u, v, v_src, u_src, None


def asymmetry_sd(cfg, code: str, pts: dict | None = None, alpha_deg: float = 0.0):
    """SD of the right − left difference per head axis (horizontal, vertical), mm, and whether it was borrowed:
    the structure's own (Sanders, З3), else ``asymmetry_sd_like`` (И2): a neighbour's code, or for RP
    {interpolate: [Go, Ar], by: height} — linear between Go and the condyle by the height of RP between them,
    as h in З8.  (None, False) — no SD."""
    g = cfg.geometry
    tab = g.get("asymmetry_sd_mm") or {}
    hor, ver = tab.get("horizontal") or {}, tab.get("vertical") or {}
    if code in hor and code in ver:
        return np.array([hor[code], ver[code]], float), False
    rule = (g.get("asymmetry_sd_like") or {}).get(code)
    if rule is None:
        return None, False
    if isinstance(rule, str):
        return (np.array([hor[rule], ver[rule]], float), True) if rule in hor and rule in ver else (None, False)
    lo_c, hi_c = rule["interpolate"]
    a, b = np.array([hor[lo_c], ver[lo_c]], float), np.array([hor[hi_c], ver[hi_c]], float)
    frac = 0.5
    if pts and all(c in pts for c in (lo_c, hi_c, code)):
        up = _rot(alpha_deg) @ np.array([0.0, 1.0])
        span = float(np.dot(pts[hi_c] - pts[lo_c], up))
        if abs(span) > 1e-6:
            frac = min(max(float(np.dot(pts[code] - pts[lo_c], up)) / span, 0.0), 1.0)
    return a + frac * (b - a), True


def _ar_pair_directions(cfg, pts, uncertain, tangents):
    """З4 for two contours of Ar: both sit on the one cranial-base contour, so their separation runs along v and
    measures only the part of the ramus doubling across u.  The rotation fit takes the pair only with measured
    directions (u: Ar → RP; v: contour tangent, else Ar → Ba) — an assumed one is not good enough there; the
    midpoint of the pair is used either way.  Returns ({u, v, v_source}, None) or (None, reason)."""
    ars = cfg.geometry.get("ar_shift") or {}
    ar_code, rp_code = (ars.get("ramus") or ["Ar", "RP"])
    _, ba_code = (ars.get("base") or ["Ar", "Ba"])
    if rp_code not in pts or rp_code in uncertain or np.linalg.norm(pts[rp_code] - pts[ar_code]) < 1e-6:
        return None, "ar_ramus_direction_unknown"
    u = P.unit(pts[rp_code] - pts[ar_code])
    if tangents.get(ar_code) is not None and np.linalg.norm(tangents[ar_code]) > 1e-9:
        v, v_src = P.unit(np.asarray(tangents[ar_code], float)), "contour_tangent"
    elif ba_code in pts and ba_code not in uncertain and np.linalg.norm(pts[ba_code] - pts[ar_code]) > 1e-6:
        v, v_src = P.unit(pts[ba_code] - pts[ar_code]), "Ar_Ba"
    else:
        return None, "ar_base_direction_unknown"
    if math.degrees(math.acos(min(1.0, abs(float(np.dot(u, v)))))) < float(ars.get("min_angle_deg", 20.0)):
        return None, "ar_ramus_and_base_nearly_parallel"
    return {"u": u, "v": v, "v_source": v_src}, None


def analyse(cfg, proj: Projection, pts: dict, pairs: dict, uncertain: set, mm_ok: bool, unit_per_mm: float | None,
            base_cov: dict, hw: dict, tangents: dict, coords, supplied_cov: set | None = None, seed: int = 0,
            coincident: set | None = None, rp_other_side: bool = False, ar_side_mark: dict | None = None) -> dict:
    """Doubling block, rotation block, MC covariances of the pairs (З1), the mixture of single contours (Ж3).

    rp_other_side (К4): the single contour of RP is the other side's, not the visible contour of Ar.
    ar_side_mark (Л6): {"point": RP | Go (two contours), "contour": posterior | anterior} — the one contour of Ar runs
    into that contour of the point: the side of Ar is that contour's.
    What took part is reported separately for the deterministic output (``used`` / ``flags``) and for the
    Monte-Carlo only (``used_mc`` / ``flags_mc``): the caller adds the latter only when the Monte-Carlo ran.
    ``det_shift`` — К1: points of the deterministic output moved from the found contour (working units) because
    one side of Ar is impossible at the point estimates."""
    g = cfg.geometry
    u_cfg = cfg.uncertainty
    flags_deg = g.get("rotation_flags_deg") or {}
    chi2_test = float(g.get("asymmetry_test_chi2", 5.99))
    ambiguity = float(g.get("ambiguity_delta_chi2", 4.0))
    legacy_b6 = u_cfg.get("pair_midpoint_sigma") == "b6_half_residual"
    factor = float(u_cfg.get("doubling_residual_sigma_factor", 0.5))
    asym = g.get("asymmetry_sd_mm") or {}
    cs = g.get("contour_sigma_mm")
    k = 1.0 if unit_per_mm is None else float(unit_per_mm)     # working units per mm (1 with a trusted scale)
    # І3: without a trusted mm scale the rotation is still estimated with the rough one (U1 / S–N): the fit does
    # not depend on its error — ω scales by it, the predicted doubling in working units does not; only ω in degrees
    # (the thresholds) and the mm quantities put into working units do, ±σ of the rough scale
    rough = (not mm_ok) and unit_per_mm is not None
    rot_scale = mm_ok or rough
    supplied_cov = supplied_cov or set()
    coincident = coincident or set()            # И4: two contours that coincide — a pair with d = 0, one point marked
    doubling, pair_cov, fit_pairs, singles, pair_info = {}, {}, [], [], {}
    used, used_mc = _new_use(), _new_use()
    flags, flags_mc, messages = [], [], []
    undetermined = {}
    center = proj.center if proj.center is not None else (np.zeros(2) if proj.geometric_zero else None)
    lost_ray = False
    g_mom = D.g_prior_moments(proj.g_log_prior) if proj.g_spec[0] == "grid" else None
    # the scale of the D and c terms: a known g, else the RMS of its prior (U(0, 1): √⅓; Л5 — of the device's posterior)
    g_var = proj.g_det if not proj.g_fit else (np.asarray(g_mom["rms"], float) if g_mom else np.full(2, G_RMS))
    # the likelihood of g kept for the device (К5) — always with the σ of the uniform prior: it must not depend on
    # whether a device prior took part in this measurement (Л5), or the device's file would drift with every round
    g_var_ref = proj.g_det if not proj.g_fit else np.full(2, G_RMS)
    # g of an unknown device that is NOT fitted (projection.g.fit: false): its own spread enters σ
    g_sd_unfit = (math.sqrt(1.0 / 12.0) if proj.g_source == "unknown" else float(np.mean(g_mom["sd"])) if g_mom
                  else 0.0) if not proj.g_fit else 0.0
    present = [c for c in cfg.landmarks if c in pts and cfg.landmarks[c].get("bilateral")]
    ar_code = ((g.get("ar_shift") or {}).get("ramus") or ["Ar", "RP"])[0]

    like_codes = set()

    def asym_sd(code):
        sd_, via = asymmetry_sd(cfg, code, pts, proj.alpha_deg)
        if sd_ is not None and via:
            like_codes.add(code)
        return sd_

    unmodelled = {}                 # single contours whose doubling the Monte-Carlo cannot model (review 30.10)
    for code in present:
        h = hw.get(code) or {}
        if code in uncertain:
            doubling[code] = {"status": "not_determined", "reason": "uncertain_landmark"}
            continue
        if h.get("mu") is None:
            doubling[code] = {"status": "not_determined", "reason": h.get("reason", "half_width_not_set")}
            if code not in pairs:
                unmodelled[code] = doubling[code]["reason"]
            continue
        if not mm_ok and unit_per_mm is None:
            doubling[code] = {"status": "not_determined", "reason": "no_scale"}
            continue
        if center is None:
            doubling[code] = {"status": "not_determined", "reason": "no_central_ray"}
            lost_ray |= code in pairs
            if code not in pairs:
                unmodelled[code] = "no_central_ray"
            continue
        if code not in pairs:
            singles.append(code)
            continue
        a, b = (q / k for q in pairs[code])                      # mm
        c_mm = center / k
        r = (a + b) / 2.0 - c_mm
        info = {"a": a, "b": b, "c": c_mm, "r": r, "h": h, "rho": r / proj.d_det, "asym": asym_sd(code)}
        pair_info[code] = info
        if code == ar_code:                                     # З4: both contours on the base contour
            ob, why = _ar_pair_directions(cfg, pts, uncertain, tangents)
            if ob is not None:
                info["oblique"] = ob
            else:
                info["not_in_fit_reason"] = why
            if rot_scale and why in (None, "ar_ramus_and_base_nearly_parallel"):
                used["ar_shift"] = True                        # the 20° safeguard decided
        if not rot_scale or info["asym"] is None or info.get("not_in_fit_reason"):
            info["in_fit"] = False
            continue
        # covariance of the separation per head axis: two contour errors + asymmetry + D and c only (З1, З3);
        # a covariance given with the point (cov_px) is that of the midpoint — the separation has four times it
        rot_h = _rot(-proj.alpha_deg)
        if cs is not None:
            cov_c = np.eye(2) * 2.0 * float(cs) ** 2
        elif base_cov.get(code) is not None:
            # (a coincident point given with cov_px is ONE point on the merged contour: 2×, as from a contour σ);
            # working units² → mm² (І3: with the rough scale k ≠ 1)
            four = code in supplied_cov and code not in coincident
            cov_c = (4.0 if four else 2.0) * rot_h @ np.asarray(base_cov[code], float) @ rot_h.T / k ** 2
        else:
            cov_c = np.zeros((2, 2))
        gsd_img = D.geometric_sd(h["mu"], r, g_var, proj.d_spec, np.sqrt(np.diag(proj.center_cov)) / k,
                                 g_sd=g_sd_unfit)
        cov_m = np.diag(info["asym"] ** 2 + _head_var(np.diag(gsd_img ** 2), proj.alpha_deg))
        # К5: for the likelihood of g kept for the device, D is ONE for all images of the device (the doubling sees
        # only g / D) — its uncertainty enters once on the device's result, not in σ of each image (where it would
        # shrink as 1/√N when the images are combined)
        gsd_img_g = D.geometric_sd(h["mu"], r, g_var_ref, ("fixed", proj.d_det),
                                   np.sqrt(np.diag(proj.center_cov)) / k, g_sd=g_sd_unfit)
        cov_m_g = np.diag(info["asym"] ** 2 + _head_var(np.diag(gsd_img_g ** 2), proj.alpha_deg))
        # error of the separation for the tied ω of a single pair (И4 г): contours + asymmetry, image frame; the
        # geometry (g, D, c) is drawn explicitly there
        rot_i = _rot(proj.alpha_deg)
        info["cov_e"] = rot_i @ (cov_c + np.diag(info["asym"] ** 2)) @ rot_i.T
        # огляд О (Л6): the spread of the separation against the predicted doubling at the point estimates — the two
        # contours, the natural asymmetry and g / D / c — image frame, mm²: which side a marked contour of this pair
        # (RP, Go) is on is judged against it (mark_side_llr)
        info["cov_sep"] = rot_i @ (cov_c + cov_m) @ rot_i.T
        info["cov_c_head"] = cov_c          # огляд О2 (N1): the contour errors of the separation, head frame (x — FH)
        pair = {"code": code, "d": b - a, "rho": info["rho"], "h_mu": h["mu"], "h_sd": h["sd"]}
        if info.get("oblique") is not None:
            # along v: contour errors + the asymmetry and geometric terms carried onto the base contour; across v:
            # the contour errors only (both contours lie on the same line) — without a contour σ there is nothing to
            # weigh that spread with, so the pair is a 1-D observation
            _, _, Fr, Bo = D.oblique_frame(info["oblique"]["u"], info["oblique"]["v"], proj.alpha_deg)
            cov_o = Fr @ cov_c @ Fr.T + Bo @ cov_m @ Bo.T
            cov_o_g = Fr @ cov_c @ Fr.T + Bo @ cov_m_g @ Bo.T
            across = float((Fr @ cov_c @ Fr.T)[1, 1])
            sigma = np.array([math.sqrt(max(float(cov_o[0, 0]), 1e-12)),
                              math.sqrt(across) if across > 1e-12 else math.inf])
            sigma_g = np.array([math.sqrt(max(float(cov_o_g[0, 0]), 1e-12)), sigma[1]])
            pair["oblique"] = {"u": info["oblique"]["u"], "v": info["oblique"]["v"]}
            info["one_dimensional"] = not math.isfinite(sigma[1])
        else:
            sigma = np.sqrt(np.diag(cov_c) + np.diag(cov_m))
            sigma_g = np.sqrt(np.diag(cov_c) + np.diag(cov_m_g))
        pair["sigma"] = sigma
        pair["sigma_g"] = sigma_g
        info.update(in_fit=True, sigma=sigma)
        fit_pairs.append(pair)
    # one structure, one pair in the fit: of each group only the first present pair (Co and Ar — the same condyle,
    # the same h and asymmetry: two pairs would count it twice)
    for group in g.get("fit_one_of") or []:
        in_fit = [c_ for c_ in group if any(p_["code"] == c_ for p_ in fit_pairs)]
        for c_ in in_fit[1:]:
            fit_pairs = [p_ for p_ in fit_pairs if p_["code"] != c_]
            pair_info[c_].update(in_fit=False, sigma=None, not_in_fit_reason=f"same_structure_as_{in_fit[0]}")

    # ------------------------------------------------------------------ rotation (Ж1, З1–З3)
    rotation = {"status": "not_determined", "method": None, "pairs_used": [p["code"] for p in fit_pairs],
                "psi_deg": None, "phi_deg": None, "total_deg": None, "psi_range_deg": None, "phi_range_deg": None,
                "total_range_deg": None, "ambiguous": False, "level_psi": "not_estimated",
                "level_phi": "not_estimated", "level": "not_estimated", "asymmetry": [], "omega": None,
                "solutions": 0, "probabilities": None, "projection_error_deg": None, "g_estimate": None,
                "horizontal": proj.horizontal,
                "direction_note_uk": "Напрямок повороту не визначається: невідомо, який контур якого боку",
                "projection": proj.report(coords), "reason": None}
    fit, omega_model = None, OmegaModel(alpha_deg=proj.alpha_deg)
    g_report, g_rep_src = np.asarray(proj.g_det, float), ("fallback" if proj.g_source == "unknown" else proj.g_source)
    if not rot_scale:
        rotation["reason"] = "no_scale"
    elif fit_pairs:
        joint = len(fit_pairs) >= 2
        lone_ar = not joint and fit_pairs[0].get("oblique") is not None
        tied = not joint and not lone_ar and u_cfg.get("single_pair_omega", "tied") == "tied"
        # one 2-D pair (И4 г): the tilt is never 0 — ψ and φ from this pair for both sides (which contour is which
        # side cannot be told once the tilt is free); a lone Ar pair (one number along the base) and the former rule
        # (tilt_zero, Ж1: φ = 0, the vertical residual picks the side, g at 0.5) keep φ out of the fit.
        # І5: an unknown g is uniform on [0, 1] — the fit integrates over the box; with one pair g is not determined
        # and its whole box is the range
        tilt = joint or tied
        g_prior = ((g.get("projection") or {}).get("g") or {}).get("prior", "uniform")
        g_fix = (None if proj.g_fit else proj.g_det) if (joint or tied or lone_ar) else \
            (proj.g_det if not proj.g_fit else np.full(2, 0.5))
        fit = D.fit_rotation(fit_pairs, proj.alpha_deg, flags_deg, chi2_test=chi2_test, ambiguity=ambiguity,
                             estimate_tilt=tilt, refine_h=joint, g_fixed=g_fix,
                             g_prior="normal" if g_prior == "normal_stand_in" else "uniform", g_free=(True, True),
                             g_log_prior=proj.g_log_prior if proj.g_spec[0] == "grid" else None)
        # К2: the level and the 10° rule by the point estimate — the larger of the plausible solutions (З2 is for
        # solutions the data cannot choose between), not widened by a continuous uncertainty.  With the rough scale
        # (І3) ψ and φ in degrees are ±σ of it (ω ∝ 1/f): that band is in the reported range (``scale_range_deg``,
        # «з урахуванням масштабу») and in the probabilities (f in every draw), not in the level — as for classes A
        # and B, whose contours, h, D and central ray are uncertain too
        band = 1.96 * proj.scale_rel_sd if rough else 0.0

        def _widen(r_):
            return None if r_ is None else [r_[0] / (1.0 + band), r_[1] / max(1.0 - band, 0.2)]

        psi_lv, phi_lv, tot_lv = _widen(fit["psi_range_deg"]), _widen(fit["phi_range_deg"]), _widen(fit["total_range_deg"])
        level_psi = D.level_of(fit["psi_range_deg"][1], flags_deg)
        level_phi = D.level_of(fit["phi_range_deg"][1] if (tilt and fit["phi_range_deg"] is not None) else None,
                               flags_deg)
        lv = [level_psi, level_phi]
        level = "significant" if "significant" in lv else "possible" if "possible" in lv else "none"
        # И5: weights ∝ exp(−Δχ²/2) with the priors; equal_plausible — the former З2 (only for the comparison)
        equal = u_cfg.get("solution_weights", "likelihood") == "equal_plausible"
        mc_w = [(1.0 if sl["plausible"] else 0.0) if equal else float(sl["weight"]) for sl in fit["solutions"]]
        mc_w = [x / sum(mc_w) for x in mc_w]
        keep = [i for i, x in enumerate(mc_w) if x > 0.0]
        # each solution: the mean and covariance of ω over its posterior of g on the box (І5)
        fitted = OmegaModel([(np.asarray(fit["solutions"][i]["omega_mc"], float),
                              np.asarray(fit["solutions"][i]["cov_omega"], float)) for i in keep], proj.alpha_deg,
                            weights=[mc_w[i] for i in keep], proj=proj)
        omega_model = fitted
        lone = fit_pairs[0] if not joint else None
        if lone_ar:
            omega_model = OmegaModel(alpha_deg=proj.alpha_deg, proj=proj)   # one number: ω not determined (И4 б)
            mc_rotation = "lone_ar_pair"
        elif tied:
            info_l = pair_info[lone["code"]]
            # the separation in the fit's sign (far − near = s·d): the draws do not depend on the order in the file
            d_c = (info_l["b"] - info_l["a"]) * float(fit["signs"][lone["code"]])
            omega_model = OmegaModel(alpha_deg=proj.alpha_deg, proj=proj, tie={
                "d": d_c, "mid": (pairs[lone["code"]][0] + pairs[lone["code"]][1]) / 2.0,
                "h": (info_l["h"]["mu"], info_l["h"]["sd"] or 0.0), "cov_e": info_l["cov_e"], "unit_per_mm": k})
            mc_rotation = "single_pair_tied"
        else:
            mc_rotation = "joint_fit" if joint else "single_pair_tilt_zero"
        rng = np.random.default_rng(20261030)        # fixed: a summary of the ω distribution, not of the input
        psi_s, phi_s, tot_s = (rotation_angles_deg(omega_model.sample(rng, 20000, proj.sample(rng, 20000)))
                               if omega_model.estimated else (None, None, None))
        pe = g.get("projection_error_deg") or {}
        pe_active = bool(pe.get("bands"))
        tot_hi = fit["total_range_deg"][1]          # К2: «> 10° — без z» by the point estimate (10° — the data's edge)
        rotation.update(status="ok", method="joint_fit" if joint else "single_pair", psi_deg=fit["psi_deg"],
                        phi_deg=fit["phi_deg"], total_deg=fit["total_deg"], psi_range_deg=fit["psi_range_deg"],
                        phi_range_deg=fit["phi_range_deg"], total_range_deg=fit["total_range_deg"],
                        ambiguous=fit["ambiguous"], level_psi=level_psi, level_phi=level_phi,
                        scale="rough" if rough else "trusted",
                        scale_range_deg={"psi": psi_lv, "phi": phi_lv if tilt else None, "total": tot_lv,
                                         "scale_rel_sd": proj.scale_rel_sd} if rough else None,
                        level=level, asymmetry=fit["chi2_failed"], omega=fit["omega"], solutions=len(fit["solutions"]),
                        # from the ω distribution of the pairs that the Monte-Carlo draws from (before the weights of
                        # one contour of Ar, Л2 — огляд Л, m4: they reweight it a little); none when it estimates no ω
                        # (lone Ar pair)
                        chi2=fit["chi2"], probabilities=None if psi_s is None else {
                            "p_rot_ge_3": float(np.mean(psi_s >= 3.0)), "p_rot_ge_5": float(np.mean(psi_s >= 5.0)),
                            "p_tilt_ge_3": float(np.mean(phi_s >= 3.0)) if tilt else None,
                            "p_tilt_ge_5": float(np.mean(phi_s >= 5.0)) if tilt else None,
                            "p_total_ge_10": float(np.mean(tot_s > 10.0))},
                        mc_rotation=mc_rotation,
                        # И5: the sign combinations the Monte-Carlo weighs, ∝ exp(−Δχ²/2) — up to 8 by weight (a tied
                        # single pair draws its two sides equally, a lone Ar pair estimates no ω: none listed)
                        alternatives=[{"psi_deg": _asin_abs_deg(fit["solutions"][i]["omega"][0]),
                                       "phi_deg": _asin_abs_deg(fit["solutions"][i]["omega"][1]) if tilt else None,
                                       "delta_chi2": fit["solutions"][i]["delta_chi2"], "weight": mc_w[i],
                                       "plausible": fit["solutions"][i]["plausible"]}
                                      for i in sorted(range(len(mc_w)), key=lambda j: -mc_w[j])[:8]]
                        if omega_model is fitted else None,
                        projection_error_deg={"total_deg": tot_hi,
                                              "bound_deg": float(projection_error_bound(tot_hi, pe)) if pe_active else None,
                                              "no_z": bool(pe) and tot_hi > float(pe.get("no_z_above_deg", math.inf))})
        if proj.g_fit and fit["g"]["fitted"]:
            g_report, g_rep_src = np.asarray(fit["g"]["value"], float), "fit"
            determined = bool(fit["g"]["determined"])
            comps_g = fit["g"]["components"]
            rank_g = max((c_["rank"] for c_ in comps_g), default=0) if comps_g else 0
            rotation["g_estimate"] = {
                "value": fit["g"]["value"], "se": fit["g"]["se"], "source": "fit", "fitted_axes": fit["g"]["fitted_axes"],
                "determined": determined, "prior": fit["g"]["prior"],
                # К5: for accumulating g by device — the whole likelihood of g of this image: every combination of
                # sides with its 2×2 matrix of g after ω is eliminated (Schur complement), vector, χ²_min and weight at
                # a fixed g, at the D of this image (``d_ref_mm``; D is one for the device, its uncertainty — once on
                # the device's result); the estimate without any prior of the dominant combination — for display
                "unconstrained": fit["g"]["unconstrained"], "components": comps_g,
                "d_ref_mm": float(proj.d_det), "d_source": proj.d_source,
                "note_uk": (("оцінка з одного знімка груба; надійніше — по всіх знімках апарата: dentalceph device-g "
                             "(добуток правдоподібностей g усіх знімків на сітці 0…1 за всіма комбінаціями сторін, одне "
                             "D на апарат)") if determined else
                            ("з цих пар g визначається не повністю (уздовж частини напрямків χ² змінюється менше, ніж на "
                             "Δχ² неоднозначності) — діапазон ротації взято за всіма такими g "
                             + ("з апостеріорним g апарата (Л5)" if fit["g"]["prior"] == "device_grid" else
                                "з 0…1 (рівномірне апріорне)") + "; "
                             + ("для накопичення по апарату знімок дає обмеження на одну комбінацію g_x і g_y "
                                "(правдоподібність збережено повністю)" if rank_g == 1 else
                                "для накопичення по апарату правдоподібність g збережено повністю (мала вага)"
                                if rank_g >= 2 else "інформації про g для накопичення по апарату цей знімок не дає")))}
        names = ", ".join(rotation["pairs_used"])
        used["asym"] |= set(rotation["pairs_used"])
        lo, hi = fit["psi_range_deg"]
        value = f"{lo:.1f}–{hi:.1f}°" if fit["ambiguous"] else f"{fit['psi_deg']:.1f}°"
        how = "спільна підгонка за парами контурів" if joint else "лише за подвоєнням"
        sc_txt = (f" ({psi_lv[0]:.1f}–{psi_lv[1]:.1f}° з урахуванням масштабу)" if rough else "")
        if level_psi in ("possible", "significant"):
            flags.append(f"rotation_{level_psi}")
            word = "Можлива" if level_psi == "possible" else "Значна"
            messages.append(f"{word} ротація голови: ψ ≈ {value}{sc_txt} ({how} {names})")
        if tilt and level_phi in ("possible", "significant"):
            flags.append(f"tilt_{level_phi}")
            word = "Можливий" if level_phi == "possible" else "Значний"
            plo, phi_hi = fit["phi_range_deg"]
            pv = f"{plo:.1f}–{phi_hi:.1f}°" if fit["ambiguous"] else f"{fit['phi_deg']:.1f}°"
            pc_txt = (f" ({phi_lv[0]:.1f}–{phi_lv[1]:.1f}° з урахуванням масштабу)" if rough else "")
            messages.append(f"{word} нахил голови: φ ≈ {pv}{pc_txt} ({how} {names})")
        if rough:
            flags.append("rotation_from_rough_scale")
            messages.append(f"Ротацію оцінено без довіреного масштабу — за грубим (U1 / S–N, σ ≈ "
                            f"{100 * proj.scale_rel_sd:.0f} %): сама підгонка від нього не залежить і передбачене "
                            f"подвоєння в пікселях теж, але ψ і φ у градусах — з цією похибкою: ψ ≈ {value} "
                            f"({psi_lv[0]:.1f}–{psi_lv[1]:.1f}° з урахуванням масштабу). Рівень і правило 10° — за "
                            "точковою оцінкою (К2), смуга масштабу — у діапазоні й імовірностях (масштаб — у кожній "
                            "вибірці)")
        if fit["ambiguous"]:
            flags.append("rotation_ambiguous")
            used["ambiguity"] = True
            in_mc = {"lone_ar_pair": "в інтервалах ротацію не оцінено",
                     "single_pair_tied": "в інтервалах — обидва боки порівну"}.get(
                mc_rotation, "в інтервалах — усі варіанти з вагами за правдоподібністю")
            ph_txt = ""
            if tilt and fit["phi_range_deg"] is not None:
                plo, phi_hi = fit["phi_range_deg"]
                ph_txt = f", φ ≈ {plo:.1f}–{phi_hi:.1f}°"
            messages.append(f"Ротацію за {names} однозначно не визначити (невідомо, який контур якого боку): "
                            f"ψ ≈ {lo:.1f}–{hi:.1f}°{ph_txt}; рівень — за більшим значенням, {in_mc}")
        for code in fit["chi2_failed"]:
            flags.append(f"asymmetry_or_contour_error:{code}")
            messages.append(f"{code}: асиметрія або помилка контуру — перевірити (χ² залишку "
                            f"{fit['chi2'][code]:.1f} > {fit['chi2_threshold'][code]:.2f})")
        if rotation["projection_error_deg"]["no_z"]:
            flags.append("rotation_over_10_deg")
            messages.append(f"Сумарна ротація ≈ {tot_hi:.1f}° (> {pe['no_z_above_deg']:g}°): кути показано без z")
        elif rotation["projection_error_deg"]["bound_deg"]:
            flags.append("projection_error_applied")
        if not joint:
            flags.append("rotation_asymmetry_not_separated")
            g_txt = {"uniform": "g ~ U(0, 1)", "grid": "g з апостеріорного розподілу апарата (Л5)"}.get(
                proj.g_spec[0], "g апарата")
            if lone_ar:
                flags.append("tilt_not_estimated")
                messages.append(f"Два контури лише в {names}: ψ — з розходження вздовж контуру основи (одне число), "
                                "нахил не оцінено, тож в інтервалах ротацію не оцінено; ротацію й асиметрію на одній "
                                "парі не розділити")
            elif tied:
                messages.append(f"Два контури лише в {names}: ψ і нахил φ — з цієї пари (котрий контур якого боку, "
                                f"не визначити — діапазоном за обома боками), в інтервалах — увесь двовимірний розподіл "
                                f"ω цієї пари з {g_txt} і асиметрією; ротацію й асиметрію на одній парі не розділити")
            else:
                flags.append("tilt_not_estimated")
                messages.append(f"Два контури лише в {names}: ψ — з горизонтальної складової, нахил як число не "
                                "оцінено (в інтервалах — як 0); ротацію й асиметрію на одній парі не розділити")
    else:
        no_ray = center is None and any(doubling.get(c_, {}).get("reason") == "no_central_ray" for c_ in present)
        rotation["reason"] = "no_central_ray" if (lost_ray or no_ray) else "no_pairs"
    # І4: coincident contours of Ar say only that the doubling runs along the ramus — one constraint across it, the
    # tilt free (ψ ≈ 0.18·φ for a ramus at 80°), not «no rotation»; Po and Co coincident too are a full 2-D pair (with
    # the ear rods in, Po usually nearly coincides) — then the rule of one pair holds (И4)
    check = [c_ for c_ in ("Po", "Co") if c_ in cfg.landmarks]
    other_pairs = [p_ for p_ in fit_pairs if p_["code"] != ar_code]
    # only where it helps (review 31.10): no 2-D pair in the fit yet, and a scale to estimate the rotation with
    if ar_code in coincident and not other_pairs and rot_scale and not any(c_ in pairs for c_ in check):
        flags.append("ar_coincident_check_po_co")
        messages.append(f"Контури {ar_code} збігаються: це означає лише, що подвоєння гілки йде вздовж неї (одне "
                        "обмеження впоперек гілки, нахил вільний), а не відсутність ротації. Перевірте "
                        + " і ".join(check) + ": якщо оливи вставлені, контури Po зазвичай теж майже збігаються — "
                        "позначте це (contours: coincident); тоді це повна двовимірна пара і діє правило однієї пари (И4)")
    rot_known = rotation["status"] == "ok"
    best = np.asarray(rotation["omega"], float) if rot_known else np.zeros(2)
    # the plausible solutions as (ω, g) points: with a g the data do not determine, the vertices of its flat set (І5)
    plausible = ([(np.asarray(pt[:2], float), np.asarray(pt[2:], float))
                  for sl in fit["solutions"] if sl["plausible"] for pt in sl["region"]] if fit
                 else [(best, np.asarray(proj.g_det, float))])
    rotation["g_used"] = {"value": [float(x) for x in g_report], "source": g_rep_src}
    if proj.g_spec[0] == "grid":
        # Л5: the device's posterior of g as the prior of this image — and the conflict check: the image's own
        # likelihood of g (its components, without any prior) and the device's both have a 95 % region on the grid; when
        # they do not touch, this image does not fit the device (another device, another set-up) — measure_case then
        # measures it again with the uniform prior.  A flat own likelihood covers the whole box: no conflict
        dev_mask = D.hpd_mask(proj.g_log_prior, 0.95)
        mom = D.g_prior_moments(proj.g_log_prior)
        conflict, own_share, log10_bf = False, None, None
        comps_own = (fit["g"].get("components") if fit is not None else None) or None
        if comps_own:
            ll_own, n_own = D.g_log_likelihood([{"components": comps_own, "d_ref_mm": proj.d_det}], proj.d_det)
            if n_own:
                own_mask = D.hpd_mask(D.grid_log_density(ll_own), 0.95)
                own_share = float(own_mask.mean())
                conflict = not bool(np.any(own_mask & dev_mask))
                log10_bf = D.g_log10_bayes_factor(ll_own, proj.g_log_prior)     # for the report only, no threshold
        # in_fit — the deterministic fit used it too (g free on both axes); otherwise only the Monte Carlo draws g from
        # it (огляд кроку 3, 9: a lone pair under the comparison rule single_pair_omega ≠ tied fixes g in the fit)
        in_fit = bool(fit is not None and fit["g"].get("prior") == "device_grid")
        rotation["g_prior"] = {**(proj.g_prior_info or {}), "source": "device_grid", "used": True, "in_fit": in_fit,
                               "mean": [float(x) for x in mom["mean"]], "sd": [float(x) for x in mom["sd"]],
                               "region95_share": float(dev_mask.mean()), "own_region95_share": own_share,
                               "log10_bayes_factor": log10_bf, "conflict": conflict}

    # ------------------------------------------------------------------ pairs: one orientation, σ of the midpoint
    for code, info in pair_info.items():
        h, a, b = info["h"], info["a"], info["b"]
        d_in = b - a
        if fit is not None and info["in_fit"]:
            orient = fit["signs"][code]
        elif rot_known:                                        # side that fits the model with the fitted ω
            model = D.predicted(h["mu"], info["r"], proj.d_det, g_report, best, proj.alpha_deg)
            if info.get("oblique") is not None:
                model = D.oblique_map(info["oblique"]["u"], info["oblique"]["v"]) @ model
            orient = 1.0 if np.linalg.norm(d_in - model) <= np.linalg.norm(-d_in - model) else -1.0
        else:
            orient = None
        ob = info.get("oblique")
        res = D.analyse_pair(a, b, info["c"], h["mu"], proj.d_det, g_report, flags_deg, proj.alpha_deg,
                             orient=orient, oblique=None if ob is None else (ob["u"], ob["v"]))
        if code in coincident:
            res["coincident"] = True                     # «контури збігаються» — пара з d = 0, а не «немає пари»
        if ob is not None:
            res["shift_direction"] = ob["v_source"]
        elif code == ar_code and res.get("status") == "ok":
            # without the directions the separation of Ar (along the base) cannot be read as a rotation
            res.update(rotation_deg=None, rotation_level="not_estimated")
        # h and g of a pair take part in the doubling report (trusted scale) or, in the Monte-Carlo, only in the
        # old B6 σ — under З1 the midpoint's σ needs neither
        tgt = used if (mm_ok or (rough and info["in_fit"] and rot_known)) else \
            (used_mc if (legacy_b6 and unit_per_mm is not None) else None)
        if tgt is not None:
            _mark(tgt, code, h)
            tgt["g_det"] |= proj.g_source == "unknown" and g_rep_src == "fallback"
        if unit_per_mm is not None and base_cov.get(code) is not None:
            if legacy_b6:                       # old B6, only to compare the coverage
                pair_cov[code] = base_cov[code] + D.residual_covariance(
                    res["observed_mm"], res.get("residual_length_mm", 0.0), factor) * unit_per_mm ** 2
            else:                               # З1: σ_contour / √2 — the supplied covariance is the midpoint's own
                c0 = (np.eye(2) * float(cs) ** 2 * unit_per_mm ** 2) if cs is not None else base_cov[code]
                one_point = code in coincident or (code in supplied_cov and cs is None)
                pair_cov[code] = c0 if one_point else c0 / 2.0
                if fit is not None and code in fit["chi2_failed"]:
                    rr = _rot(proj.alpha_deg) @ np.asarray(fit["residual_head_mm"][code], float)
                    pair_cov[code] = pair_cov[code] + D.residual_covariance(rr, float(np.linalg.norm(rr)), factor) \
                        * unit_per_mm ** 2
        hrep = {"h_mm": h["mu"], "h_sd_mm": h["sd"] or None, "h_source": h["source"]}
        if not mm_ok:
            doubling[code] = {"status": "not_determined", "reason": "no_scale", **hrep}
            continue
        res.update(hrep, horizontal=proj.horizontal, in_rotation_fit=bool(info["in_fit"]))
        if info.get("sigma") is not None:
            res["fit_sigma_mm"] = [float(info["sigma"][0]), float(info["sigma"][1])]
            if fit is not None:
                res["chi2"] = fit["chi2"][code]
                res["test_passed"] = code not in fit["chi2_failed"] if len(fit_pairs) >= 2 else None
        else:
            res["not_in_fit_reason"] = info.get("not_in_fit_reason") or "asymmetry_sd_not_set"
        doubling[code] = res

    # З1 without the projection: the midpoint of two contours has σ_contour / √2 even when its doubling cannot be
    # modelled (no central ray, h unknown) — those pairs never reached pair_info (review 30.10, И)
    if unit_per_mm is not None and not legacy_b6:
        for code in present:
            if code in pairs and code not in pair_cov and code not in uncertain and base_cov.get(code) is not None:
                c0 = (np.eye(2) * float(cs) ** 2 * unit_per_mm ** 2) if cs is not None else base_cov[code]
                one_point = code in coincident or (code in supplied_cov and cs is None)
                pair_cov[code] = c0 if one_point else c0 / 2.0

    # ------------------------------------------------------------------ single contours: predicted doubling (Ж3, З4)
    mix_points = {}
    det_shift = {}                  # К1: points of the deterministic output moved from the found contour (working units)
    det_shift_alt = {}              # М1: the same for the other side, when the rule and the model (Л2) disagree
    rot_sig = rotation["level"] == "significant"
    zero_geometry = proj.g_spec[0] == "fixed" and not np.any(np.asarray(proj.g_spec[1], float))   # ТРГ з КПКТ
    ars_cfg = g.get("ar_shift") or {}
    rp_code = (ars_cfg.get("ramus") or ["Ar", "RP"])[1]
    ba_code = (ars_cfg.get("base") or ["Ar", "Ba"])[1]

    # М2: the prior of the mid-sagittal Ar from data (configs: ar_shift.midpoint_prior «data») — it needs the midline
    # triangle S–N–Ba; Co with two contours (or coinciding ones: its midpoint known) adds the regression on Co
    prior_ = getattr(cfg, "ar_prior", None) if ars_cfg.get("midpoint_prior", "uniform") == "data" else None
    prior_mode = ars_cfg.get("midpoint_prior_applies_to", "side")
    prior_pts = None
    if prior_ is not None:
        tri_ = ("S", "N", ba_code)
        if all(c_ in pts and c_ not in uncertain for c_ in tri_):
            co_ok = "Co" in pairs and "Co" in pts and "Co" not in uncertain and prior_.has_co
            prior_pts = {"S": "S", "N": "N", "Ba": ba_code, "Co": "Co" if co_ok else None}

    def prior_flags(code_):
        """М2: the prior from data took part (the side and / or the base direction) — its flags and, for the synthetic
        file, the warning, once."""
        if "ar_prior_from_data" in flags:
            return
        flags.append("ar_prior_from_data")
        if prior_.synthetic:
            flags.append("ar_prior_synthetic")
            messages.append(f"Апріорне положення {code_} — СИНТЕТИЧНЕ (з анатомії фантомів модуля): лише "
                            "для перевірки механіки М2, для знімків не годиться; справжнє — `dentalceph "
                            "ar-prior-fit` з CL-Detection 2023")

    def ar_sides(ar_, found_, h_mu, om, g_om):
        """К1, К4: the shift of the true Ar from the found contour for each side s = +1, −1 at one point (ω, g) — h at
        its mean, no asymmetry — with u of the visible contour for that side (RP moved onto it when it is the other
        side's contour).  Working units; also half the doubling of RP (working units) when RP shares the contour."""
        r_mm = (found_ - center) / k
        half_w = D.predicted(h_mu, r_mm, proj.d_det, g_om, om, proj.alpha_deg) / 2.0 * k
        half_rp = None
        if ar_.get("rp_code") is not None:
            half_rp = D.predicted(hw[rp_code]["mu"], (pts[rp_code] - center) / k, proj.d_det, g_om, om,
                                  proj.alpha_deg) / 2.0 * k
        out_ = []
        for sd_ in (1.0, -1.0):
            u_ = ar_["u"]
            if ar_.get("rp_other_side"):
                u_ = P.unit(pts[rp_code] + 2.0 * sd_ * half_rp - found_)
            out_.append(np.asarray(ar_crossing_shift(half_w, found_, ar_["v"], sd_, u=u_, rp_mid=ar_["rp_mid"]), float))
        return out_, half_rp

    def side_names(shifts_, lim_):
        """The two sides of one contour of Ar named by the contour that is visible: the posterior one when the midpoint
        lies away from Ba (without Ba: in front of the found contour); ``plus`` / ``minus`` when the geometry does not
        tell them apart."""
        fwd_ = P.rotate(np.array([1.0, 0.0]), proj.alpha_deg)
        nm_ = [("posterior" if (float(sh_ @ lim_["e"]) < 0.0 if lim_ is not None else float(sh_ @ fwd_) > 0.0)
                else "anterior") for sh_ in shifts_]
        return ["plus", "minus"] if nm_[0] == nm_[1] else nm_

    def mark_index(mark_, om, g_om):
        """Л6: which of the two sides (0 — «+», 1 — «−») the marked contour is on — by the likelihood of the separation
        when its spread is known (огляд О), else by the sign of its offset along the predicted doubling there."""
        if mark_.get("llr") is not None:
            return 0 if mark_["llr"] >= 0.0 else 1
        half_ = D.predicted(mark_["h"][0], (mark_["mid"] - center) / k, proj.d_det, g_om, om, proj.alpha_deg) / 2.0 * k
        return 0 if float(half_ @ mark_["offset"]) >= 0.0 else 1

    side_shifts = {}                # аудит 17.11, P1-01: both positions of the midpoint of every single contour
    for code in singles:
        h = hw[code]
        found = pts[code]
        ar = None
        ar_rep = {}
        chosen_sign, side_labels = None, None       # P1-01: the side the deterministic output took (Ar only)
        if code == ar_code:
            # Н3 (в): with the prior from data the base direction combines the chord Ar → Ba with the prior's direction
            # from the mean mid-sagittal Ar to Ba, by their precisions (the σ of the found Ar and of Ba)
            dir_prior, dir_rep = None, {}
            if prior_ is not None and prior_pts is not None \
                    and ars_cfg.get("base_direction_with_prior", "combine") == "combine":
                fx_ = {k_: pts[c_] for k_, c_ in prior_pts.items() if c_ is not None}
                u_p, s_p = prior_.direction(fx_["S"], fx_["N"], fx_["Ba"], Co=fx_.get("Co"))
                c_ar, c_ba = base_cov.get(code), base_cov.get(ba_code)
                dir_prior = {"u": np.asarray(u_p, float), "s": float(s_p),
                             "cov": None if (c_ar is None or c_ba is None) else np.asarray(c_ar, float) + c_ba}
            u, v, v_src, u_src, why = _ar_directions(cfg, pts, uncertain, tangents, proj.alpha_deg, rot_sig,
                                                     dir_prior=dir_prior, report=dir_rep)
            tgt = used if mm_ok else (used_mc if unit_per_mm is not None else None)
            if tgt is not None:
                tgt["ar_shift"] = True                      # the 20° safeguard took part either way
            if why is not None:
                undetermined[code] = why
                doubling[code] = {"status": "not_determined", "reason": f"ar_{why}", "h_mm": h["mu"],
                                  "h_source": h["source"]}
                continue
            mark_in = ar_side_mark
            if mark_in is not None:
                used["ar_mark"] = True                      # the threshold below took part
                # огляд Л (m8): «posterior / anterior» of the marked pair is read along FH; two contours closer than
                # ``continuation_min_fwd_mm`` along it (or one above the other) make the label noise — the mark is not used
                a_, b_ = pairs[mark_in["point"]]
                fwd_ = P.rotate(np.array([1.0, 0.0]), proj.alpha_deg)
                min_fwd = float(ars_cfg.get("continuation_min_fwd_mm", 0.5))
                if abs(float((a_ - b_) @ fwd_)) < min_fwd * k:
                    flags.append("contour_continues_into_not_applicable")
                    messages.append(f"Позначку «контур {code} переходить у {'задній' if mark_in['contour'] == 'posterior' else 'передній'} "
                                    f"контур {mark_in['point']}» не враховано: два контури {mark_in['point']} уздовж FH "
                                    f"ближчі за {min_fwd:g} мм, тож котрий задній, не розрізнити (Л6)")
                    mark_in = None
            lim_code = ars_cfg.get("second_ar_limit")
            model = ars_cfg.get("single_contour_model", "likelihood")
            q_miss = float(ars_cfg.get("q_second_contour_missed", 0.5))
            # І2: u of the visible contour — found Ar → found RP when RP has one contour too (the same contour: it
            # takes the side of Ar in the Monte-Carlo; К4 — or the other side's contour, moved onto Ar's side), else
            # the RP midpoint and found Ar translated by the same side
            rp_single = u_src == "Ar_RP" and rp_code in singles
            other = bool(rp_other_side) and rp_single
            ar = {"u": u, "v": v, "rp_mid": pts[rp_code] if (u_src == "Ar_RP" and not rp_single) else None,
                  "rp_code": rp_code if rp_single else None, "rp_other_side": other, "limit": None,
                  # the points the directions come from: drawn with their noise in the Monte-Carlo (К1 check)
                  "u_code": rp_code if u_src == "Ar_RP" else None, "u_point": pts[rp_code] if u_src == "Ar_RP" else None,
                  "v_code": ba_code if v_src in ("Ar_Ba", "Ar_Ba_prior") else None,
                  "v_point": pts[ba_code] if v_src in ("Ar_Ba", "Ar_Ba_prior") else None,
                  "min_angle_deg": float(ars_cfg.get("min_angle_deg", 20.0)), "a_dir": True,
                  "model": model, "q": q_miss, "side_from": None, "prior": None,
                  # Н3 (в): the same combination in every draw — the draw's chord, the prior's direction from the draw's
                  # S, N, Ba (and Co) with its own spread
                  "v_prior": ({"model": prior_, "codes": prior_pts, "fixed": {k_: pts[c_] for k_, c_ in
                                                                               prior_pts.items() if c_ is not None},
                               "cov": dir_prior["cov"]} if v_src == "Ar_Ba_prior" else None)}
            mark = None
            if mark_in is not None:
                # Л6: the contour of Ar runs into the posterior / anterior one of the two contours of RP or Go — that
                # contour's side (the physical side: in every draw the side its predicted doubling points to); its
                # offset from the pair's midpoint and h for the predicted doubling there
                pc_ = mark_in["point"]
                a_, b_ = pairs[pc_]
                fwd_ = P.rotate(np.array([1.0, 0.0]), proj.alpha_deg)
                post_, ant_ = (a_, b_) if float(a_ @ fwd_) <= float(b_ @ fwd_) else (b_, a_)
                marked_ = post_ if mark_in["contour"] == "posterior" else ant_
                mid_ = (a_ + b_) / 2.0
                mark = {"code": pc_, "contour": mark_in["contour"], "mid": mid_, "offset": marked_ - mid_,
                        "h": (hw[pc_]["mu"], hw[pc_]["sd"] or 0.0)}
                ar["side_from"] = mark
            if lim_code and lim_code in pts and lim_code not in uncertain \
                    and float(np.linalg.norm(pts[lim_code] - found)) > 1e-6:
                e_ = pts[lim_code] - found
                ar["limit"] = {"e": e_ / float(np.linalg.norm(e_)), "L": float(np.linalg.norm(e_)), "code": lim_code,
                               "point": np.asarray(pts[lim_code], float)}
                if v_src == "Ar_Ba_prior":
                    # огляд Н (S1): the shift runs along the combined direction v, so «toward Ba», the limit and the
                    # names of the sides are judged along v too — with a short chord v can be far from the chord, and
                    # the chord would then call the right candidate «beyond Ba»; with the chord alone v = e (as before)
                    ar["limit"].update(e=np.asarray(v, float), L=float(e_ @ v), along_shift=True)
            ar_rep = {"shift_direction": v_src, "ramus_direction": u_src,
                      "ramus_direction_of": ("other_side_contour_moved" if other else "visible_contour" if rp_single
                                             else "rp_midpoint_same_side" if ar["rp_mid"] is not None else "assumed"),
                      "side_model": model, **dir_rep}
            if model == "likelihood":
                ar_rep["q_second_contour_missed"] = q_miss
            if mark is not None:
                ar_rep["side_marked"] = {"point": mark["code"], "contour": mark["contour"]}
            if mark is not None and rot_known:
                # огляд О (Л6): which physical side the marked contour is on — its offset from the pair's midpoint
                # against the predicted doubling there at the point estimates, as sure as the spread of the separation
                # allows (the two contours, the natural asymmetry, g / D / c).  At a small rotation the predicted
                # doubling there may be no larger than the asymmetry: the side of the marked contour — and so of Ar —
                # is then not known, and the mark is not used (the threshold of the other side's values, Н5:
                # P(other) ≥ other_side_min_probability); a mark used is drawn with its probability in the Monte-Carlo
                half_m0 = D.predicted(mark["h"][0], (mark["mid"] - center) / k, proj.d_det, g_report, best,
                                      proj.alpha_deg) / 2.0 * k
                pinf_ = pair_info.get(mark["code"]) or {}
                cs_ = pinf_.get("cov_sep")
                if cs_ is not None and ars_cfg.get("mark_side_rule", "probability") == "probability":
                    used["ar_mark_side"] = True             # the rule (my addition) and the threshold took part
                    llr_ = float(mark_side_llr(mark["offset"] / k, half_m0 / k, cs_))
                    p_pt_ = float(1.0 / (1.0 + math.exp(min(abs(llr_), 700.0))))
                    # огляд О2 (N1): which of the two placed points the label names — the posterior one along FH; with
                    # the two contours close along FH the placed points' order can be the reverse of the contours'
                    a_m, b_m = pairs[mark["code"]]
                    dfwd_ = abs(float((a_m - b_m) @ P.rotate(np.array([1.0, 0.0]), proj.alpha_deg))) / k
                    cc_ = pinf_.get("cov_c_head")
                    s_fwd_ = math.sqrt(max(float(cc_[0, 0]), 0.0)) if cc_ is not None else 0.0
                    p_lab_ = float(0.5 * math.erfc(dfwd_ / (s_fwd_ * math.sqrt(2.0)))) if s_fwd_ > 0.0 else 0.0
                    # огляд О2 (N2): the mapping as the Monte-Carlo sees it — the rotation (its solutions and
                    # covariances), g, D, the central ray and h drawn as there, the contours and the asymmetry per draw
                    # (cov_e; the geometry is drawn explicitly) — not at the point estimates alone
                    p_map_ = p_pt_
                    ce_ = pinf_.get("cov_e")
                    if omega_model.estimated and ce_ is not None:
                        rng_m = np.random.default_rng(20261103)    # fixed: a summary of the distribution, as above
                        ps_m = proj.sample(rng_m, MARK_SIDE_DRAWS)
                        om_m = omega_model.sample(rng_m, MARK_SIDE_DRAWS, ps_m) @ _rot(proj.alpha_deg).T
                        kd_m = k * (ps_m["f"] if ps_m.get("f") is not None else np.ones(MARK_SIDE_DRAWS))
                        mu_h, sd_h = mark["h"]
                        h_m = np.maximum(mu_h + sd_h * rng_m.standard_normal(MARK_SIDE_DRAWS), 1.0) if sd_h else \
                            np.full(MARK_SIDE_DRAWS, float(mu_h))
                        r_m = (np.asarray(mark["mid"], float) - ps_m["c"]) / kd_m[:, None]
                        half_d = h_m[:, None] * (ps_m["g"] * r_m / ps_m["d"][:, None] + om_m)          # mm
                        llr_d = mark_side_llr(np.asarray(mark["offset"], float)[None, :] / kd_m[:, None], half_d,
                                              ce_)
                        p_plus = 1.0 / (1.0 + np.exp(-np.clip(llr_d, -700.0, 700.0)))
                        # огляд О3 (T1): «+» and «−» are each draw's own labels — a draw whose predicted doubling at
                        # the marked point runs the other way (another sign combination of the fit, or the other side
                        # of a tied single pair) names the same physical contour the other way round; the point
                        # estimate's side in each draw's labels first, then the chance the draw maps it otherwise
                        align = np.where(half_d @ (np.asarray(half_m0, float) / k) >= 0.0, 1.0, -1.0)
                        s_pt_d = (1.0 if llr_ >= 0.0 else -1.0) * align
                        p_map_ = float(np.mean(np.where(s_pt_d > 0.0, 1.0 - p_plus, p_plus)))
                    p_oth_ = float(p_lab_ * (1.0 - p_map_) + (1.0 - p_lab_) * p_map_)
                    mark.update(llr=llr_, p_other=p_oth_, p_label=p_lab_,
                                cov_draw=None if ce_ is None else np.asarray(ce_, float))
                    ar_rep["side_marked"].update(p_other=p_oth_, p_label=p_lab_, p_mapping=p_map_,
                                                 p_mapping_point_estimates=p_pt_)
                    thr_m = float(ars_cfg.get("other_side_min_probability", 0.025))
                    if p_oth_ >= thr_m:
                        flags.append("contour_continues_into_side_uncertain")
                        why_m = (f"два контури {mark['code']} уздовж FH лише за {dfwd_:.1f} мм, тож котрий з двох "
                                 f"поставлених — «{'задній' if mark['contour'] == 'posterior' else 'передній'}», "
                                 f"непевно (імовірність переплутати {p_lab_:.2f})"
                                 if p_lab_ >= p_map_ else
                                 f"котрого боку цей контур {mark['code']}, за подвоєнням не визначити — передбачене "
                                 f"подвоєння {mark['code']} ({2.0 * float(np.linalg.norm(half_m0)) / k:.1f} мм) не "
                                 "більше за можливу природну асиметрію й розкид ротації (мала ротація)")
                        messages.append(
                            f"Позначку «контур {code} переходить у "
                            f"{'задній' if mark['contour'] == 'posterior' else 'передній'} контур {mark['code']}» не "
                            f"враховано: {why_m}; імовірність іншого боку {p_oth_:.2f} ≥ {thr_m:g}; {code} оброблено як "
                            "без позначки (Л6)")
                        # П2 (б, рішення лікаря 06.11): the journal of the prior records such a mark too, with the side
                        # by the sign of its offset along the predicted doubling there (as before 0.10.0, the rule
                        # ``sign`` — огляд П, m2: not the sign of the likelihood ratio, which weighs the offset by the
                        # spread) — the mark's own errors then count as the prior's, an upper bound; the output does
                        # not use it (above)
                        s_sign = 0 if float(np.asarray(half_m0, float) @ np.asarray(mark["offset"], float)) >= 0.0 else 1
                        ar_rep["side_marked_not_used"] = {
                            "point": mark["code"], "contour": mark["contour"], "reason": "side_uncertain",
                            "side_by_sign": ("+", "-")[s_sign], "p_other": p_oth_,
                            "p_label": p_lab_, "p_mapping": p_map_}
                        mark = None
                        ar["side_from"] = None
                        ar_rep.pop("side_marked", None)
            if mark is not None and ar["limit"] is not None and rot_known:
                # М4: the marked side impossible by the model (its midpoint beyond Ba, at the point estimates) — a
                # message, and Ar is handled as without the mark (the safeguard below acts again)
                sh_m, _ = ar_sides(ar, found, h["mu"], best, g_report)
                i_m = mark_index(mark, best, g_report)
                if float(sh_m[i_m] @ ar["limit"]["e"]) > ar["limit"]["L"]:
                    flags.append("contour_continues_into_conflicts_with_limit")
                    messages.append(f"Позначку «контур {code} переходить у "
                                    f"{'задній' if mark['contour'] == 'posterior' else 'передній'} контур {mark['code']}» "
                                    f"не враховано: за нею середина {code} лягла б за {ar['limit']['code']}, а там Ar не "
                                    f"буває; перевірте позначку, {code} і {ar['limit']['code']} — {code} оброблено як без "
                                    "позначки (М4)")
                    mark = None
                    ar["side_from"] = None
                    ar_rep.pop("side_marked", None)
            guard = ars_cfg.get("single_contour_at_significant_rotation", "keep")
            # Н2: with the prior from data where it takes part (S, N, Ba certain, the limit Ba, an estimated rotation,
            # no mark) the safeguard can be lifted — ``safeguard_with_prior: lift``, once confirmed on the prior from data
            # (|ψ| 5–8° without the safeguard, the far side beyond Ba, a shifted and wider generator); ``keep`` until
            # then.  Where the prior does not apply (ar_prior_unavailable) — the uniform prior, К1 and the safeguard.
            # огляд О (M2): whether the prior would lift it for this case without its mark — so that a mark never hides
            # an Ar the unmarked case would show (one standard, О3)
            prior_would_lift = (prior_ is not None and prior_pts is not None and ar["limit"] is not None and rot_known
                                and ars_cfg.get("safeguard_with_prior", "keep") == "lift")
            prior_lifts = prior_would_lift and mark is None
            if ((guard == "not_determined" and rot_sig) or
                    (guard == "not_determined_psi" and rotation["level_psi"] == "significant")) and prior_lifts:
                flags.append("ar_safeguard_lifted_by_prior")
                messages.append(f"{code} з одним контуром при значній ротації показано: у виборі боку бере участь "
                                f"апріорне положення {code} з даних (Н2); без нього {code} було б приховано (запобіжник К1, "
                                "Л1)")
                used["ar_prior_safeguard"] = True
            elif (guard == "not_determined" and rot_sig) or \
                    (guard == "not_determined_psi" and rotation["level_psi"] == "significant"):
                # К1, the safeguard without a side bias: with a significant rotation the far condyle may project beyond
                # Ba.  Л1: by ψ alone (``not_determined_psi``) — the tilt barely moves Ar along the base (the vertical
                # doubling moves it ctg β times less than the horizontal, 0.09–0.27 for a ramus at 75–85°);
                # ``not_determined`` — the rotation as a whole (0.6.0), for the comparison; ``keep`` — none.
                # The safeguard is there only for the choice of the side (Л1); a usable Л6 mark settles the side, so
                # a marked Ar is not hidden (огляд Л, M2; М4 — підтверджено)
                # О3 (one standard for the marked and the unmarked, М4): the mark settles the side only, not the length
                # of the shift — ``mark_lifts_safeguard: false`` keeps the safeguard for a marked Ar too.  П1 (а, the
                # clinician's decision 06.11): false is the default, until a check on real data (stage 4) shows a small
                # bias; true — М4, as before 0.10.1 (the comparison)
                keep_marked = mark is not None and not ars_cfg.get("mark_lifts_safeguard", False) \
                    and not prior_would_lift
                if mark is None or keep_marked:
                    why = "single_contour_significant_rotation"
                    undetermined[code] = why
                    doubling[code] = {"status": "not_determined", "reason": f"ar_{why}", "h_mm": h["mu"],
                                      "h_source": h["source"]}
                    nu_g = ar_rep.get("side_marked_not_used")
                    if keep_marked or nu_g:
                        # П1 (а), П2 (б): the journal of the prior (О2 а) records every case with a mark, the hidden
                        # ones too — the side the mark names (by the sign of its offset when the mark is not used), as
                        # the sides would be named had Ar been shown
                        nm_g = side_names(ar_sides(ar, found, h["mu"], best, g_report)[0], ar["limit"])
                    if keep_marked:
                        flags.append("ar_safeguard_kept_despite_mark")
                        i_g = mark_index(mark, best, g_report)
                        doubling[code]["side_marked"] = {**ar_rep.get("side_marked", {}), "side": ("+", "-")[i_g],
                                                         "visible_contour": nm_g[i_g]}
                        messages.append(f"{code} з одним контуром при значній ротації приховано, хоча бік позначено "
                                        f"(Л6): позначка фіксує лише бік, а довжина зсуву при значній ротації ще "
                                        f"зміщена, тож запобіжник діє й для позначених, доки перевірка на реальних "
                                        f"даних не покаже малого зміщення (П1, О3); виміри з {code} не показано")
                    elif nu_g:
                        doubling[code]["side_marked_not_used"] = {
                            **nu_g, "visible_contour_by_sign": nm_g[0 if nu_g["side_by_sign"] == "+" else 1]}
                    continue
                if not ars_cfg.get("mark_lifts_safeguard", False):
                    # огляд О (M2): the mark does not lift it (О3), but without the mark the prior would (Н2, lift) —
                    # the same standard for the marked: shown
                    flags.append("ar_safeguard_lifted_as_unmarked")
                    used["ar_prior_safeguard"] = True
                    messages.append(f"{code} з одним контуром при значній ротації показано: позначка запобіжник не "
                                    f"знімає (О3), але без позначки його зняло б апріорне положення {code} з даних "
                                    "(Н2, safeguard_with_prior: lift) — один стандарт для позначених і непозначених")
                else:
                    flags.append("ar_safeguard_lifted_by_mark")
                    messages.append(f"{code} з одним контуром при значній ротації показано, бо бік позначено (Л6): "
                                    f"контур {code} переходить у "
                                    f"{'задній' if mark['contour'] == 'posterior' else 'передній'} контур "
                                    f"{mark['code']}; без позначки його було б приховано (запобіжник К1, Л1)")
            if v_src == "Ar_Ba_prior":
                # Н3 (в): the prior took part in the direction of the shown Ar (after the safeguard) — reported as such
                # (огляд Н, m5: also for a marked Ar or without an estimated rotation, where no side is chosen with it)
                for tgt_ in ((used if mm_ok else None), (used_mc if unit_per_mm is not None else None)):
                    if tgt_ is not None:
                        tgt_["ar_prior_direction"] = True
                prior_flags(code)
            if prior_ is not None and mark is None and ar["limit"] is not None and rot_known:
                # М2: the prior takes part only where the side is chosen — Ar shown (after the safeguard), not marked
                # (Л6 settles the side by itself), with the limit Ba and an estimated rotation (without it the side is
                # not chosen and the single-contour intervals are withheld) — and only then is it reported (огляд М, m3)
                if prior_pts is None:
                    flags.append("ar_prior_unavailable")
                    messages.append(f"Апріорне положення {code} з даних (М2) не застосовано: потрібні S, N і "
                                    f"{ba_code} без позначки «невпевнено» — бік {code} за рівномірного апріорного")
                else:
                    ar["prior"] = {"model": prior_, "mode": prior_mode, "codes": prior_pts,
                                   "fixed": {k_: pts[c_] for k_, c_ in prior_pts.items() if c_ is not None}}
                    if unit_per_mm is not None:
                        used_mc["ar_prior"] = True
                    prior_flags(code)
            for tgt in ((used if mm_ok else None), (used_mc if unit_per_mm is not None else None)):
                if tgt is not None:
                    tgt["ar_assumed"] |= {s_ for s_ in (v_src, u_src) if s_.endswith("_assumed")}
                    tgt["ar_shift"] = True
            side_chosen = False
            if ar["limit"] is not None or mark is not None:
                # Л2: the likelihood of one contour at the point estimates (the reported rotation, h at its mean, no
                # asymmetry) for both sides — the deterministic output takes the side of the larger weight (equal —
                # the found contour stays, the midpoint of the two); Л6: a marked side is taken as marked.  Without an
                # estimated rotation the doubling is not known well enough to choose a side: the found contour stays
                # (its intervals are withheld anyway, И4 б).  model «reject» (К1, comparison): only the impossible side
                # (the second Ar beyond Ba) is left out
                lim = ar["limit"]
                shifts, half_rp = ar_sides(ar, found, h["mu"], best, g_report)
                wts = [1.0, 1.0]
                # огляд Л (S1): the weights the deterministic side is chosen by — ``model`` (as decided, Л2: the same
                # as the Monte-Carlo), ``reject`` (the rule of К1: the side whose second Ar is beyond Ba is left out)
                # or ``midpoint_limit_only`` (only a side with its midpoint beyond Ba is left out); the last two only
                # for the comparison until the prior of Л3
                det_rule = ars_cfg.get("deterministic_side_weights", "model")
                w_det = [1.0, 1.0]
                wts_m = wts                       # М2: the model's weights — the likelihood × the prior (from data)
                lp_ = None
                if lim is not None:
                    tw_ = [float(sh_ @ lim["e"]) for sh_ in shifts]       # the midpoint toward Ba, from the found
                    wts = [float(single_ar_weight(t_, lim["L"], model, q_miss)) for t_ in tw_]
                    wts_m = wts
                    if ar["prior"] is not None:
                        pc_ = ar["prior"]["fixed"]
                        lp_ = [float(prior_.log_density(found + sh_, pc_["S"], pc_["N"], pc_["Ba"], Co=pc_.get("Co")))
                               for sh_ in shifts]
                        mx_ = max([l_ for l_, w_ in zip(lp_, wts) if w_ > 0.0] or lp_)      # огляд М, m8
                        wts_m = [w_ * math.exp(l_ - mx_) for w_, l_ in zip(wts, lp_)]
                        used["ar_prior"] = True
                    w_det = (wts_m if det_rule == "model" else
                             [float(single_ar_weight(t_, lim["L"], "reject")) for t_ in tw_] if det_rule == "reject"
                             else [0.0 if t_ > lim["L"] else 1.0 for t_ in tw_])
                    ar_rep.update(second_ar_toward_limit=[2.0 * t_ / k for t_ in tw_], limit_length=lim["L"] / k,
                                  limit_point=lim["code"])
                    if lim.get("along_shift"):
                        ar_rep["limit_along"] = "shift_direction"          # огляд Н (S1)
                    if lp_ is not None:
                        pc_ = ar["prior"]["fixed"]
                        l_sba = float(np.linalg.norm(pc_["S"] - pc_["Ba"]))
                        mu_r, sd_r = (float(x_) for x_ in prior_.radial(pc_["S"], pc_["N"], pc_["Ba"],
                                                                         Co=pc_.get("Co")))
                        ar_rep["prior"] = {
                            **prior_.summary(), "applies_to": prior_mode, "co_used": pc_.get("Co") is not None,
                            # Н6: the 2-D prior — r of its conditional mean and its SD along the ray from Ba
                            "r_mean": mu_r, "r_sd": sd_r,
                            "r_of_sides": [float(np.linalg.norm(found + sh_ - pc_["Ba"])) / l_sba for sh_ in shifts],
                            "log_density_of_sides": lp_}
                        if mm_ok:
                            ar_rep["prior"].update(distance_from_ba_mean_mm=mu_r * l_sba / k,
                                                   distance_from_ba_sd_mm=sd_r * l_sba / k)
                # огляд О: the side by the likelihood of the separation when its spread is known (the same as the sign
                # of the offset along the predicted doubling wherever the mark is sure enough to be used)
                i_mark = mark_index(mark, best, g_report) if mark is not None else None
                if rot_known:
                    tot_w = sum(wts_m)
                    # the visible contour is the posterior one when the midpoint lies away from Ba (without Ba: in front
                    # of the found contour); the two sides named so (or + / − when the geometry does not tell them)
                    names_ = side_names(shifts, lim)
                    if ar_rep.get("side_marked_not_used"):
                        # П2 (б): the side the unused mark names by the sign of its offset — for the journal only
                        nu_s = ar_rep["side_marked_not_used"]
                        nu_s["visible_contour_by_sign"] = names_[0 if nu_s["side_by_sign"] == "+" else 1]
                    sides_rep = {}
                    mark_ok = i_mark is not None and wts[i_mark] > 0.0
                    for i_, (sh_, w_) in enumerate(zip(shifts, wts)):
                        # огляд Л (M1): with a usable Л6 mark the side is known — probability 1 for the marked side
                        # (огляд О: the mark's own probability when the spread of the separation is known)
                        p_mk_ = mark.get("p_other") if mark_ok else None
                        ent_ = {"side": ("+", "-")[i_], "weight": w_,
                                "probability": (((1.0 - p_mk_) if i_ == i_mark else p_mk_) if p_mk_ is not None else
                                                float(i_ == i_mark) if mark_ok else
                                                (wts_m[i_] / tot_w) if tot_w > 0 else None),
                                "midpoint_shift": [float(x) / k for x in sh_],
                                # working units, for measure to put the midpoint in the image's pixels (Л6: the
                                # annotator's «середина — розрахунок» marker); never reaches the output
                                "_midpoint_shift_w": [float(x) for x in sh_]}
                        if lp_ is not None and not mark_ok:
                            ent_.update(prior_weight=wts_m[i_] / w_ if w_ > 0 else None,
                                        probability_without_prior=(w_ / sum(wts)) if sum(wts) > 0 else None)
                        if mark_ok and i_ == i_mark:
                            ent_["marked"] = True
                        if lim is not None:
                            t_ = float(sh_ @ lim["e"])
                            ent_.update(second_ar_beyond_limit=bool(2.0 * t_ > lim["L"]),
                                        midpoint_beyond_limit=bool(t_ > lim["L"]))
                        sides_rep[f"visible_{names_[i_]}"] = ent_
                    ar_rep["sides"] = sides_rep
                    ar_rep["sides_possible"] = [sd_ for sd_, w_ in zip(("+", "-"), wts) if w_ > 0.0]
                    if not any(w_ > 0.0 for w_ in wts):
                        why = "second_ar_beyond_limit_both_sides" if model == "reject" else "midpoint_beyond_limit_both_sides"
                        undetermined[code] = why
                        doubling[code] = {"status": "not_determined", "reason": f"ar_{why}", "h_mm": h["mu"],
                                          "h_source": h["source"], **ar_rep}
                        (used if mm_ok else used_mc)["ar_limit"] = True
                        continue
                    i_sel, src_ = None, None
                    # Н4, Н5: with the prior from data the side is the most probable one by the model with the prior
                    # (``side_rule_with_prior: most_probable``; the values of the other side go with it whenever its
                    # probability is ≥ other_side_min_probability — decided in measure, with the Monte-Carlo's
                    # probability when it ran); ``k1`` — the rule of К1, and the most probable side where К1 does not
                    # choose (Н5).  With the uniform prior — deterministic_side_weights, as before (К1, М1)
                    prior_rule = ars_cfg.get("side_rule_with_prior", "most_probable") if lp_ is not None else None
                    p_det = [w_ / tot_w for w_ in wts_m] if tot_w > 0 else None
                    i_prob = (0 if wts_m[0] > wts_m[1] else 1) if (wts_m[0] != wts_m[1] and max(wts_m) > 0.0) \
                        else None
                    if i_mark is not None:              # (a mark that conflicts with Ba was dropped above, М4)
                        i_sel, src_ = i_mark, "marked"
                    elif prior_rule == "most_probable" and model == "likelihood":
                        if i_prob is not None:
                            i_sel, src_ = i_prob, "likelihood_prior"
                    elif w_det[0] != w_det[1] and max(w_det) > 0.0 and ars_cfg.get("deterministic_side_from_limit",
                                                                                    True):
                        i_sel = 0 if w_det[0] > w_det[1] else 1
                        src_ = (("likelihood_prior" if lp_ is not None else "likelihood")
                                if (det_rule == "model" and model == "likelihood") else
                                "midpoint_limit" if det_rule == "midpoint_limit_only" else "limit")
                    if i_sel is None and i_mark is None and prior_rule == "k1" and model == "likelihood" \
                            and i_prob is not None:
                        # Н5 with К1 kept: where К1 does not choose, the same rule — the most probable side by the model
                        # with the prior, the other side's values whenever its probability is ≥ the threshold
                        i_sel, src_ = i_prob, "likelihood_prior"
                    # М1: the rule of the deterministic side and the model (Л2) disagree — at the point estimates that is
                    # exactly the band |t|/2 < x < |t| for the rule of К1: the values follow the rule, the other side's
                    # values go with a flag and a message (the Monte-Carlo interval spans both sides anyway)
                    # (with the uniform prior and К1 «both choose and differ» is the band itself; with the prior from
                    # data a model choosing where К1 keeps the found contour is not a conflict — any small difference
                    # of the prior would flag almost every single contour of Ar; огляд М, m2)
                    i_model = (0 if wts_m[0] > wts_m[1] else 1) if wts_m[0] != wts_m[1] else None
                    if src_ == "marked" and mark.get("p_other") is not None:
                        # огляд О2 (N2): the side of the mark is known (its own P(other) below the threshold, or the
                        # mark would not be used), but at a small rotation the Monte-Carlo's draws — each with its own
                        # rotation, g and h — can put the midpoint on the other side of the found contour along the
                        # base: the rule of Н5 holds for a marked Ar too — the other candidate's values whenever the
                        # Monte-Carlo's share of that side reaches the threshold (decided in measure; without the
                        # Monte-Carlo — the mark's own probability)
                        i_alt = 1 - i_sel
                        det_shift_alt[code] = shifts[i_alt]
                        if ar["rp_code"] is not None:
                            s_alt = (1.0, -1.0)[i_alt]
                            det_shift_alt[rp_code] = -(-s_alt if other else s_alt) * half_rp
                        ar_rep["side_ambiguous_candidate"] = {
                            "rule": "marked", "model_prior": "data" if prior_ is not None else "uniform",
                            "chosen_side": ("+", "-")[i_sel], "other_side": ("+", "-")[i_alt],
                            "chosen_visible_contour": names_[i_sel] if names_[i_sel] in ("posterior", "anterior")
                            else None,
                            "p_other_point_estimates": float(mark["p_other"]),
                            "other_possible": bool(wts[i_alt] > 0.0),
                            "threshold": float(ars_cfg.get("other_side_min_probability", 0.025)),
                            "other_visible_contour": names_[i_alt] if names_[i_alt] in ("posterior", "anterior")
                            else None}
                    elif prior_rule is not None and model == "likelihood":
                        # Н4, Н5: with the prior from data — the other side's values are kept whenever that side is
                        # possible; whether they are shown (its probability ≥ other_side_min_probability) is decided in
                        # measure, by the Monte-Carlo's probability when it ran (the interval the threshold is about),
                        # else by these point estimates
                        used["ar_prior_side_rule"] = True
                        if src_ not in (None, "marked"):
                            i_alt = 1 - i_sel
                            possible_ = wts[i_alt] > 0.0
                            # the other side's values — shown when its probability reaches the threshold (огляд Н,
                            # M2: also when that side is impossible at the point estimates but the Monte-Carlo gives
                            # it the threshold: its values then go with a note that its midpoint lies beyond Ba)
                            det_shift_alt[code] = shifts[i_alt]
                            if ar["rp_code"] is not None:
                                s_alt = (1.0, -1.0)[i_alt]
                                det_shift_alt[rp_code] = -(-s_alt if other else s_alt) * half_rp
                            ar_rep["side_ambiguous_candidate"] = {
                                "rule": prior_rule, "model_prior": "data",
                                "chosen_side": ("+", "-")[i_sel], "other_side": ("+", "-")[i_alt],
                                "chosen_visible_contour": names_[i_sel] if names_[i_sel] in ("posterior", "anterior")
                                else None,
                                "p_other_point_estimates": p_det[i_alt] if p_det is not None else None,
                                "other_possible": bool(possible_),
                                "threshold": float(ars_cfg.get("other_side_min_probability", 0.025)),
                                "other_visible_contour": names_[i_alt] if names_[i_alt] in ("posterior", "anterior")
                                else None}
                    elif src_ != "marked" and i_model is not None and i_sel is not None and i_model != i_sel \
                            and model == "likelihood" and ars_cfg.get("deterministic_side_from_limit", True):
                        i_alt = i_model
                        det_shift_alt[code] = shifts[i_alt]
                        if ar["rp_code"] is not None:
                            s_alt = (1.0, -1.0)[i_alt]
                            det_shift_alt[rp_code] = -(-s_alt if other else s_alt) * half_rp
                        flags.append("ar_side_ambiguous")
                        ar_rep["side_ambiguous"] = {
                            "rule": det_rule, "model_side": ("+", "-")[i_alt], "other_side": ("+", "-")[i_alt],
                            "model_prior": "data" if lp_ is not None else "uniform",
                            "other_visible_contour": names_[i_alt] if names_[i_alt] in ("posterior", "anterior") else None}
                    side_labels = [f"visible_{nm_}" for nm_ in names_]
                    if i_sel is not None:
                        side_chosen = True
                        chosen_sign = ("+", "-")[i_sel]
                        s_ok = (1.0, -1.0)[i_sel]
                        det_shift[code] = shifts[i_sel]
                        vis_sel = names_[i_sel] if names_[i_sel] in ("posterior", "anterior") else None
                        ar_rep.update(visible_contour=vis_sel, side_source=src_,
                                      midpoint_shift=[float(x) / k for x in shifts[i_sel]])
                        if ar["rp_code"] is not None:          # RP: the same contour → that side, the other → opposite
                            s_rp = -s_ok if other else s_ok
                            det_shift[rp_code] = -s_rp * half_rp
                        # Н4: «бік вибрало апріорне» — a flag of its own when the prior from data chose the side
                        flags.append("ar_side_marked" if src_ == "marked" else
                                     "ar_side_from_prior" if src_ == "likelihood_prior" else "ar_side_from_limit")
                        vis_uk = {"posterior": "задній", "anterior": "передній"}.get(vis_sel, "позначений")
                        why_uk = (f"розмітник позначив, що контур {code} переходить у "
                                  f"{'задній' if mark['contour'] == 'posterior' else 'передній'} контур {mark['code']} (Л6)"
                                  if src_ == "marked" else
                                  (f"якби видимий контур був {'передній' if vis_sel == 'posterior' else 'задній'}, "
                                   f"другий перетнув би основу далі за {lim['code']} (К1)" if src_ == "limit" else
                                   f"якби видимий контур був {'передній' if vis_sel == 'posterior' else 'задній'}, "
                                   f"середина {code} лягла б за {lim['code']}" if src_ == "midpoint_limit" else
                                   f"за точкових оцінок (ротація, h) вага цього боку {wts[i_sel]:g} проти "
                                   f"{wts[1 - i_sel]:g} (Л2: 1 — другий Ar був би за {lim['code']}, і тоді один контур "
                                   f"неминучий; q/2 = {0.5 * q_miss:g} — обидва Ar на основі, а другий не видно; 0 — "
                                   f"середина за {lim['code']}; апріорне положення {code} уздовж основи — рівномірне, Л3)"
                                   if src_ == "likelihood" else
                                   f"бік вибрало апріорне (Н4): за точкових оцінок імовірність цього боку "
                                   f"{wts_m[i_sel] / tot_w:.2f} — правдоподібність одного контуру (Л2: {wts[i_sel]:g} "
                                   f"проти {wts[1 - i_sel]:g}) × апріорне положення середини {code} з даних (М2, Н6: "
                                   f"{code} від {ba_code} у частках |S–{ba_code}| — "
                                   f"{ar_rep['prior']['r_of_sides'][i_sel]:.2f} проти "
                                   f"{ar_rep['prior']['r_of_sides'][1 - i_sel]:.2f}, типово "
                                   f"{ar_rep['prior']['r_mean']:.2f} ± {ar_rep['prior']['r_sd']:.2f}"
                                   + (", з урахуванням Co" if ar_rep["prior"]["co_used"] else "")
                                   + ("; апріорне СИНТЕТИЧНЕ — лише для перевірки механіки" if prior_.synthetic else "")
                                   + ")"))
                        messages.append(
                            f"{code} з одним контуром: {why_uk}; тож для значень узято бік, де видно {vis_uk} контур "
                            "(з усією невизначеністю — обидва боки з імовірностями в doubling, p_visible_posterior): "
                            "середину "
                            + (f"{code} зсунуто на {float(np.linalg.norm(shifts[i_sel])):.1f} мм уздовж основи"
                               if mm_ok else f"{code} зсунуто уздовж основи")
                            + (f", {rp_code} того самого контуру — на половину свого подвоєння" if
                               ar["rp_code"] is not None and not other else
                               f", {rp_code} іншого боку — на половину свого подвоєння в протилежний бік" if
                               ar["rp_code"] is not None else "")
                            + ("" if src_ == "marked" else
                               f". Якщо {rp_code} чи Go мають два контури, позначте, у який (задній чи передній) "
                               f"переходить контур {code} (Л6), — тоді бік не залежатиме від цих ваг"))
                if lim is not None:
                    (used if (mm_ok or side_chosen) else used_mc)["ar_limit"] = True
                    if model == "likelihood":                   # огляд Л (M5): q took part in the weights
                        (used if (mm_ok or side_chosen) else used_mc)["ar_q"] = True
        h_matters = rot_known or not zero_geometry
        if mm_ok:
            if h_matters:
                _mark(used, code, h)
            used["g_det"] |= proj.g_source == "unknown" and g_rep_src == "fallback"
            entry = {"status": "predicted", "h_mm": h["mu"], "h_sd_mm": h["sd"] or None, "h_source": h["source"],
                     "rotation_included": rot_known}
            for key_, val_ in ar_rep.items():                  # mm with a trusted scale (k = 1)
                entry[{"second_ar_toward_limit": "second_ar_toward_limit_mm", "limit_length": "limit_mm",
                       "midpoint_shift": "midpoint_shift_mm"}.get(key_, key_)] = val_
            halves = []
            for i_om, (om, g_om) in enumerate([(best, g_report)] + plausible):
                dvec = D.predicted(h["mu"], found - center, proj.d_det, g_om, om, proj.alpha_deg)
                half = dvec / 2.0
                if ar is not None:              # the side is unknown: both, the + side shown, the other as length
                    sh, _ = ar_sides(ar, found, h["mu"], om, g_om)
                    sh = [-sh_ * sd_ / k for sh_, sd_ in zip(sh, (1.0, -1.0))]      # working units in, mm out
                    half = sh[0]
                    if i_om == 0:                          # the reported solution
                        entry["half_length_other_side_mm"] = float(np.linalg.norm(sh[1]))
                halves.append((dvec, half))
            dvec, half = halves[0]
            entry.update(predicted_mm=[float(dvec[0]), float(dvec[1])], half_shift_mm=[float(half[0]), float(half[1])],
                         half_length_mm=float(np.linalg.norm(half)))
            if ar is not None and np.linalg.norm(dvec) > 1e-9:
                entry["shift_over_half_doubling"] = float(np.linalg.norm(half) / (np.linalg.norm(dvec) / 2.0))
            lens = [float(np.linalg.norm(hh)) for _, hh in halves[1:]]
            if rotation["ambiguous"] and lens:
                entry["half_length_range_mm"] = [min(lens), max(lens)]
        else:
            # no trusted mm (class C): what decided the side, without its mm (огляд Л, m2) — the values are moved all
            # the same
            entry = {"status": "not_determined", "reason": "no_scale", "h_mm": h["mu"], "h_source": h["source"],
                     **({k_: v_ for k_, v_ in ar_rep.items() if k_ in ("shift_direction", "ramus_direction",
                                                                        "ramus_direction_of", "sides_possible",
                                                                        "visible_contour", "limit_point", "side_model",
                                                                        "q_second_contour_missed", "side_marked",
                                                                        "side_source", "side_ambiguous", "prior",
                                                                        "side_ambiguous_candidate", "base_direction",
                                                                        "limit_along", "side_marked_not_used")})}
            if ar_rep.get("sides"):
                entry["sides"] = {nm_: {k2: v2 for k2, v2 in e_.items() if k2 != "midpoint_shift"}
                                  for nm_, e_ in ar_rep["sides"].items()}
        doubling[code] = entry
        if rot_known:
            # аудит 17.11, P1-01 (РЛ-2 а): where the true midpoint lies if the visible contour is of the one side or of
            # the other — the shift from the found contour for s = +1 and −1 at the reported rotation (h at its mean,
            # no asymmetry; working units), so that measure can give every measure resting on this point its value
            # for both sides.  Ar slides along the base (З4) and takes RP of the same visible contour with it (К4: the
            # other side's contour — the opposite way); a side the model leaves out (Л2: weight 0) is not listed
            if ar is not None:
                sh_pm, half_rp_ = ar_sides(ar, found, h["mu"], best, g_report)
                by_sign = {"+": {code: sh_pm[0]}, "-": {code: sh_pm[1]}}
                tied_ = []
                if ar.get("rp_code") is not None:
                    tied_ = [ar["rp_code"]]
                    for sg_, sv_ in (("+", 1.0), ("-", -1.0)):
                        by_sign[sg_][ar["rp_code"]] = -(-sv_ if ar.get("rp_other_side") else sv_) * half_rp_
                side_shifts[code] = {"shifts": by_sign, "tied": tied_, "chosen": chosen_sign,
                                     "possible": list(ar_rep.get("sides_possible") or ["+", "-"]),
                                     "labels": dict(zip(("+", "-"), side_labels)) if side_labels else None}
            else:
                half_w_ = D.predicted(h["mu"], (found - center) / k, proj.d_det, g_report, best, proj.alpha_deg) \
                    / 2.0 * k
                side_shifts[code] = {"shifts": {"+": {code: -half_w_}, "-": {code: half_w_}}, "tied": [],
                                     "chosen": None, "possible": ["+", "-"], "labels": None}
        if unit_per_mm is not None:
            if h_matters:
                _mark(used_mc, code, h)
            a_sd = asym_sd(code) if u_cfg.get("single_contour_asymmetry", True) else None
            if a_sd is not None:
                used_mc["single_asym"] = True
                used_mc["asym"].add(code)
            mix_points[code] = {"found": found, "h": (h["mu"], h["sd"] or 0.0), "asym_sd": a_sd, "ar": ar}
    used["asym_like"] = like_codes & used["asym"]
    used_mc["asym_like"] = like_codes & used_mc["asym"]
    for code in det_shift:
        # review of К: without a trusted scale the side chosen by the limit still moves the values — the entry says
        # so (the doubling in mm stays hidden)
        e_ = doubling.get(code)
        if isinstance(e_, dict) and e_.get("reason") == "no_scale":
            e_.pop("reason")
            e_.update(status="predicted", mm_hidden=True)
    mixture = None
    if mix_points:
        mixture = Mixture(mix_points, proj, unit_per_mm, {"points": sorted(mix_points),
                                                          "rotation_included": bool(omega_model.estimated)})
    if ar_code in undetermined:
        why = undetermined[ar_code]
        flags.append(f"ar_not_determined:{why}")
    # огляд П (M1): a marked Ar the safeguard hid has its own message (П1) — the generic one would say the side cannot be
    # told, while the mark told it
    if ar_code in undetermined and "ar_safeguard_kept_despite_mark" not in flags:
        messages.append(f"{ar_code} з одним контуром не визначено ("
                        + {"no_Ba_significant_rotation": "немає Ba, а ротація значна",
                           "single_contour_significant_rotation": "ротація значна: далекий виросток може проєктуватися "
                                                                  "за Ba — тоді його Ar на базилярній частині немає, і "
                                                                  "бік не визначити (К1)",
                           "second_ar_beyond_limit_both_sides": "за точкових оцінок другий контур для будь-якого боку "
                                                                "перетнув би основу далі за Ba — перевірте Ar і Ba",
                           # огляд Л (m1): the reasons of Л2 and Л6
                           "midpoint_beyond_limit_both_sides": "за точкових оцінок середина Ar для будь-якого боку лягла "
                                                               "б за Ba — перевірте Ar і Ba",
                           }.get(
                            why, "задній край гілки й контур основи черепа майже паралельні")
                        + f"): виміри з {ar_code} приховано")

    # ------------------------------------------------------------------ flags of what the result rests on
    if present and not rot_known:
        flags.append("rotation_not_estimated")
        why = {"no_scale": "без довіреного масштабу", "no_central_ray": "немає Po для центрального променя",
               "no_pairs": "немає пар контурів з відомою h"}[rotation["reason"]]
        withhold = u_cfg.get("without_rotation", "withhold_intervals") == "withhold_intervals"
        messages.append(f"Ротацію голови не оцінено ({why})"
                        + (("; виміри з двобічними точками з одним контуром — значення і z без інтервалу" if withhold
                            else "; для точок з одним контуром враховано лише геометричне подвоєння") if singles else ""))
    det = any(dd.get("status") in ("ok", "predicted") for dd in doubling.values()) or (rough and rot_known)
    mc = bool(mix_points) or (legacy_b6 and bool(pair_cov))         # З1: the midpoint σ needs no projection
    for target, on in ((flags, det), (flags_mc, mc and not det)):
        if not on:
            continue
        if proj.center_source and proj.center_source.endswith("_offset") and not proj.geometric_zero:
            target.append("central_ray_from_Po_offset")
        if proj.g_source == "unknown":
            target.append("projection_g_unknown")
        elif proj.g_source == "device_prior":
            target.append("projection_g_device_prior")
        if proj.d_source == "unknown" and not proj.geometric_zero:
            target.append("source_distance_unknown")
        if proj.horizontal != "FH":
            target.append("horizontal_from_SN" if proj.horizontal == "HP_SN_minus_7" else "horizontal_image_axis")
    for target, use in ((flags, used), (flags_mc, used_mc)):
        for s_ in sorted(use["ar_assumed"]):
            target.append(f"ar_{s_}")
    if det and proj.horizontal != "FH":
        messages.append("FH немає або вона невпевнена: ротацію, нахил і зсув вушних олив відраховано від "
                        + ("горизонталі через SN − 7°" if proj.horizontal == "HP_SN_minus_7" else "горизонталі знімка"))
    pe_cfg = g.get("projection_error_deg") or {}
    return {"doubling": doubling, "rotation": rotation, "pair_cov": pair_cov, "mixture": mixture,
            "omega": omega_model, "det_shift": det_shift, "det_shift_alt": det_shift_alt,
            "projection_error": (pe_cfg if (rot_known and pe_cfg.get("bands")) else None),
            "undetermined": undetermined, "mc_unmodelled": unmodelled, "used": used, "used_mc": used_mc,
            "side_shifts": side_shifts, "flags": flags,
            "flags_mc": sorted(set(flags_mc) - set(flags)), "messages": messages}


def _mark(used, code, h):
    if h["source"] in ("prior", "prior_interpolated", "prior_rule"):
        used["priors"].add(code)
    if h["source"] == "prior_interpolated" and code in PREMOLARS:
        used["premolar_interp"] = True
    used["priors"] |= {c for c in h.get("uses") or [] if c}


def merge_use(a: dict, b: dict) -> dict:
    out = {}
    for k_, v in a.items():
        out[k_] = (v | b[k_]) if isinstance(v, set) else (v or b[k_])
    return out
