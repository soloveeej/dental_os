"""Coverage of the 95 % intervals on noisy 3D phantoms (decision З1: «the check is coverage, not width»).

Each phantom is a random plausible tracing (the true mid-sagittal anatomy, phantoms.random_tracing) turned into
a 3D head: midline points at depth 0, every bilateral structure as a left and a right point at ±h (h drawn from
the prior of geometry.yaml) with a natural asymmetry 0–3 mm.  Ar is radiographic (З4, І2): on each side it is the
true crossing of two CURVED projected contours — that side's posterior ramus contour (through its RP and Ar, bending
forward above Ar, at the depths of its points) and the single midline contour of the cranial base (an arc through
the true Ar that ends at Ba) — not the straight-line formula the module uses; a side whose ramus crosses no base
(beyond Ba) shows no Ar (the residual risk of К1).  One visible contour of Ar and of RP is the same contour (the same
side) unless ``rp_other_side`` (К4).  The head is
rotated by ψ about its vertical axis and
by φ about its AP axis (total rotation 0–8°) around the ear-rod axis, and projected by a point source with an
unknown device: g ~ U(0, 1) per image axis, D ~ U(1355, 1524) mm, the ear rods N(Po + offset, σ_c) — the same
priors the module assumes.  Each bilateral structure shows two contours with probability ½, otherwise one of them.
Every point gets isotropic noise σ; the module is run with that σ.

Truth = the measurement on the true anatomy (a bilateral point = the midpoint of left and right, the definition).
Target (З1): the 95 % interval covers the truth in 93–97 % of the phantoms; SE of a share on 1000 runs ≈ 0.7 %.
"""

from __future__ import annotations

import copy
import math
from dataclasses import dataclass

import numpy as np

from . import bilateral as B
from .analyses import evaluate
from .geometry import primitives as P
from .geometry.constructs import build_computed
from .measure import frame_from_input, measure_case
from .phantoms import random_tracing, tracing_to_input, typical_tracing


@dataclass
class Phantom:
    doc: dict
    truth: dict
    psi_deg: float
    phi_deg: float
    g: tuple
    d_mm: float
    h_mm: dict | None = None             # drawn half-width of every bilateral structure
    center: np.ndarray | None = None     # central ray (on the ear-rod axis unless ear_rods offset_sd_mm), module mm
    alpha_deg: float = 0.0               # FH inclination of the true anatomy
    points_mm: dict | None = None        # the image points handed to the module, in the phantom's mm
    ar_image: dict | None = None         # І2: noise-free projected contours of Ar and their crossings (tests)
    true_points: dict | None = None      # the true mid-sagittal anatomy (truth of the measures)
    truth_typical: dict | None = None    # М2: the measures with Ar at the prior's typical position (the «pull» check)
    ar_draw: dict | None = None          # М2: how Ar was drawn from the prior (r, its mean, z)
    mark: dict | None = None             # М4: the Л6 mark the phantom set (the contour of RP of Ar's side)
    ear_rods: dict | None = None         # етап 2, крок 4: the true principal point and pixel aspect behind the marks


def _rot2(v, deg):
    return P.rotate(np.asarray(v, float), deg)


def _asymmetry(cfg, rng, code, model: str, asym_max_mm: float, alpha: float, true2d: dict) -> np.ndarray:
    """Natural right − left difference of one structure (image frame, mm).
    uniform — the phantom of З1: magnitude U(0, max), any direction;
    sanders — per head axis N(0, SD) with the very SD the module assumes (bilateral.asymmetry_sd: Sanders, a
    neighbour's for the premolars and MT, RP between Go and the condyle by height — И2), the magnitude capped at
    max. A check of the model against its own prior: it shows consistency, not that the SDs are right (И2)."""
    if model == "sanders":
        sd, _ = B.asymmetry_sd(cfg, code, true2d, alpha)
        if sd is not None:
            a = _rot2(rng.normal(0.0, 1.0, 2) * np.asarray(sd, float), alpha)
            n = float(np.linalg.norm(a))
            return a if n <= asym_max_mm else a * (asym_max_mm / n)
    t = rng.uniform(0.0, 2 * math.pi)
    return rng.uniform(0.0, asym_max_mm) * np.array([math.cos(t), math.sin(t)])


# Phantom assumption, not a clinical threshold: two contours closer than this look like one — the annotator marks
# one point and says «the contours coincide» (И4); otherwise the second contour is visible with probability p_two.
COINCIDE_BELOW_MM = 1.0

# І2, phantom assumptions (not anatomy from a source): the curvature of the cranial-base contour, signed, |1/R| up
# to BASE_CURVATURE_MAX (R ≥ 60 mm), the contour runs BASE_FORWARD_MM forward of Ar and ends at Ba; the posterior
# ramus contour bends forward above Ar by RAMUS_BEND_MAX · σ(σ − 1) · |Ar − RP| (σ = 0 at RP, 1 at Ar) and runs up
# to σ = RAMUS_TOP.
BASE_CURVATURE_MAX = 1.0 / 60.0
BASE_FORWARD_MM = 30.0
RAMUS_BEND_MAX = 0.12
RAMUS_TOP = 1.6
CURVE_POINTS = 600
# огляд О (M4), a phantom assumption too: a ramus that stops short of the base (neither crosses it nor passes behind
# Ba) has the curvature of the base and the bend of the ramus drawn again, up to RAMUS_REDRAWS times.
RAMUS_REDRAWS = 10


def base_arc(ar, ba, curvature: float, forward_mm: float = BASE_FORWARD_MM, n: int = CURVE_POINTS) -> np.ndarray:
    """Midline cranial-base contour: a circular arc through Ar and Ba of signed curvature, from ``forward_mm``
    ahead of Ar (arc length) to Ba, where it ends (the basilar part of the occipital bone).  (n, 2), Ar → Ba last."""
    ar, ba = np.asarray(ar, float), np.asarray(ba, float)
    e = ba - ar
    L = float(np.linalg.norm(e))
    c = float(curvature)
    if abs(c) < 1e-9:
        t0, s_end = e / L, L
        s_ = np.linspace(-forward_mm, s_end, n)
        return ar + s_[:, None] * t0
    th = math.asin(max(-1.0, min(1.0, c * L / 2.0)))
    t0 = P.rotate(e / L, -math.degrees(th))
    n0 = P.rotate(t0, 90.0)
    s_end = 2.0 * th / c
    s_ = np.linspace(-forward_mm, s_end, n)
    return ar + (np.sin(c * s_) / c)[:, None] * t0 + ((1.0 - np.cos(c * s_)) / c)[:, None] * n0


def ramus_curve(rp, ar, bend: float, forward, top: float = RAMUS_TOP, n: int = CURVE_POINTS):
    """Posterior ramus contour of one side through RP (σ = 0) and Ar (σ = 1), bending forward above Ar:
    C(σ) = RP + σ (Ar − RP) + bend · σ(σ − 1) · |Ar − RP| · f, f — the normal of Ar − RP toward ``forward``.
    Returns the points (n, 2) and σ (n,)."""
    rp, ar = np.asarray(rp, float), np.asarray(ar, float)
    d = ar - rp
    f = P.normal(P.unit(d))
    if float(np.dot(f, forward)) < 0.0:
        f = -f
    sg = np.linspace(0.0, top, n)
    return rp + sg[:, None] * d + (bend * sg * (sg - 1.0) * float(np.linalg.norm(d)))[:, None] * f, sg


def _below_base(pt, base) -> bool:
    """Which side of the base contour a point lies on — by the normal of the base at its nearest point (the sign only
    tells the two ends of a ramus apart: the same side — the ramus never reached the base)."""
    pt = np.asarray(pt, float)
    j = int(np.argmin(np.linalg.norm(base - pt, axis=1)))
    t = base[min(j + 1, len(base) - 1)] - base[max(j - 1, 0)]
    return bool(float((pt - base[j]) @ np.array([-t[1], t[0]])) > 0.0)


def first_crossing(path, other):
    """The first crossing of polyline ``path`` (from its start) with polyline ``other``, or None."""
    a0, a1 = path[:-1], path[1:]
    b0, b1 = other[:-1], other[1:]
    da, db = a1 - a0, b1 - b0
    best = None
    for i in range(len(a0)):
        den = da[i, 0] * db[:, 1] - da[i, 1] * db[:, 0]
        ok = np.abs(den) > 1e-15
        if not np.any(ok):
            continue
        w = b0 - a0[i]
        ta = np.where(ok, (w[:, 0] * db[:, 1] - w[:, 1] * db[:, 0]) / np.where(ok, den, 1.0), -1.0)
        tb = np.where(ok, (w[:, 0] * da[i, 1] - w[:, 1] * da[i, 0]) / np.where(ok, den, 1.0), -1.0)
        hit = ok & (ta >= 0.0) & (ta <= 1.0) & (tb >= 0.0) & (tb <= 1.0)
        if np.any(hit):
            j = int(np.flatnonzero(hit)[np.argmin(ta[hit])])
            best = a0[i] + ta[j] * da[i]
            break
    return best


_GEN_PRIORS: dict = {}


def generator_prior(cfg):
    """М2: the prior the generator draws Ar and Co from — the module's own (``cfg.ar_prior``) or, when the module runs
    with the uniform one (the comparison), the file the configs name (ar_shift.midpoint_prior_file)."""
    if getattr(cfg, "ar_prior", None) is not None:
        return cfg.ar_prior
    from .ar_prior import load_prior

    f = cfg.root / str((cfg.geometry.get("ar_shift") or {}).get("midpoint_prior_file") or "")
    key = str(f)
    if key not in _GEN_PRIORS:
        if not f.is_file():
            raise FileNotFoundError(f"генератор фантомів: немає апріорного {f} (dentalceph ar-prior-fit)")
        _GEN_PRIORS[key] = load_prior(f)
    return _GEN_PRIORS[key]


def phantom(cfg, rng: np.random.Generator, base: dict | None = None, sigma_mm: float = 0.5, rot_max_deg: float = 8.0,
            asym_max_mm: float = 3.0, p_two: float = 0.5, case_id: str = "COV00000",
            asym_model: str = "uniform", coincide_below_mm: float = COINCIDE_BELOW_MM,
            mark_coincident: bool = True, scale_class: str | None = None, curved_ar: bool = True,
            curve_scale: float = 1.0, psi_min_deg: float | None = None, ar_single: bool = False,
            rp_other_side: bool = False, mark_rp_other: bool = True, phi_min_deg: float | None = None,
            psi_max_deg: float | None = None, p_two_ar: float | None = None, mark_side: bool = False,
            ar_prior_gen: dict | None = None, ar_h_at_mean: bool = False, device_g=None,
            device_d_mm: float | None = None, d_in_input: bool = False, ear_rods: dict | None = None,
            pixel_spacing_mm=(0.1, 0.1)) -> Phantom:
    """One noisy 3D phantom.  A bilateral structure whose two true contours lie closer than ``coincide_below_mm``
    is seen as one contour and marked «coincide» (one point, И4) — or, with ``mark_coincident`` False, as a single
    contour without that distinction (what the module got before И4); otherwise both contours are traced with
    probability ``p_two``, else one of them («the other is not visible»).
    scale_class "C" — the image comes without any calibration tag (PixelSpacing alone): no trusted mm, the module
    works with the rough scale (І3).  curved_ar False — straight ramus and base contours (before І2, comparison);
    curve_scale — the maxima of both curvatures × this (К3 stress test: 2).
    psi_min_deg — |ψ| drawn from [psi_min, rot_max] (sign random, φ within the total rot_max), for the risk group of К1;
    ar_single — Ar and RP never shown as two contours (one contour unless they coincide).
    rp_other_side (К4) — when Ar and RP both show one contour, RP's is the OTHER side's; mark_rp_other — the
    annotator says so (same_contour_as_ar: false).
    phi_min_deg, psi_max_deg (Л1) — the tilt group: |φ| from [phi_min, rot_max] (sign random), |ψ| below psi_max
    (and within the total rot_max).
    p_two_ar (Л2) — for Ar and RP only: the probability that both contours are traced when both exist (else
    ``p_two``); 1 − p_two_ar is the generator's q, the share of second contours missed (the stability of the model's
    q = ½ to q = 0.2 and 0.8).
    mark_side (М4) — Ar shows one contour and RP two, and the annotator marks which contour of RP the contour of Ar
    runs into (Л6) — correctly: the one of Ar's side, labelled posterior / anterior along FH of the image points.
    ar_prior_gen (М2) — the mid-sagittal Ar (and Co) drawn from the distribution of the data (``generator_prior``),
    not from the anatomy of the phantom: {} the same distribution as the prior; {"shift_sd": δ, "width": κ} — its r
    shifted by δ residual SDs and κ times wider (a wrong prior); {"at_sd": ±2} — Ar exactly that many SDs from the
    conditional mean (atypical anatomy).  The truth of the Ar measures with Ar at the prior's typical position is
    kept for the «pull toward the norm» check.
    device_g, device_d_mm (Л5) — one device for a series of phantoms: its g and D instead of the draws (the draws still
    happen, so the rest of the phantom is the same); d_in_input — the module is told D (scale.source_to_midsagittal_mm,
    as from the tags or the device profile).
    ear_rods (етап 2, крок 4) — the marks of the ear rods traced on the image (``ear_rod_marks``; drawn after
    everything else, so the rest of the phantom is the same); with its ``offset_sd_mm`` the device's central ray is off
    its rod axis by δ ~ N(0, offset_sd_mm) per image axis, and it is the ray that moves — the head sits on the rods
    (Р15; δ from a side stream, so the anatomy, rotation, g and D stay those of the phantom without it).
    pixel_spacing_mm — (rows, columns) of the image;
    with scale_class "none" the file carries no scale at all (the pixel aspect unknown, Ж5)."""
    g_cfg = cfg.geometry
    true2d = random_tracing(rng, base or typical_tracing())
    truth_typ, ar_draw = None, None
    if ar_prior_gen is not None:
        pri = generator_prior(cfg)
        co_like = true2d["Co"] - true2d["Ar"]               # without a Co part in the prior: Co moves with Ar
        ar_new, co_new, ar_draw = pri.draw_ar_co(true2d["S"], true2d["N"], true2d["Ba"], rng,
                                                 shift_sd=float(ar_prior_gen.get("shift_sd", 0.0)),
                                                 width=float(ar_prior_gen.get("width", 1.0)),
                                                 at_sd=ar_prior_gen.get("at_sd"))
        true2d["Ar"] = ar_new
        true2d["Co"] = co_new if co_new is not None else ar_new + co_like
        typ = dict(true2d)
        typ["Ar"] = pri.typical_ar(true2d["S"], true2d["N"], true2d["Ba"], ar_new)
        truth_typ = {k: (None if v.value is None else float(v.value))
                     for k, v in evaluate(cfg, build_computed(typ, cfg.computed)).items()}
    truth = {k: (None if v.value is None else float(v.value))
             for k, v in evaluate(cfg, build_computed(true2d, cfg.computed)).items()}
    alpha = float(P.incl(true2d["Po"], true2d["Or"]))
    # device and ear rods (the module does not know them)
    g = rng.uniform(0.0, 1.0, 2)
    d_src = rng.uniform(*g_cfg["projection"]["source_to_midsagittal_mm"]["unknown_range"])
    if device_g is not None:
        g = np.asarray(device_g, float)
    if device_d_mm is not None:
        d_src = float(device_d_mm)
    cr = g_cfg["central_ray"]
    c = true2d[cr["from"]] + _rot2(np.asarray(cr["offset_mm"], float) + rng.normal(0.0, 1.0, 2) * np.asarray(cr["sigma_mm"]),
                                   alpha)
    er_delta = None
    if ear_rods is not None and float(ear_rods.get("offset_sd_mm") or 0.0) > 0.0:
        # a device whose rod axis is off its central ray by δ: the head sits on the rods, so it is the ray that is off
        # the rods and the anatomy (Po + offset, which finds the rods from the anatomy — Choi 2015 — errs by the same
        # δ), not the rods off the anatomy (Р15).  δ from a side stream (the generator jumped ahead; the main one is
        # untouched), so the anatomy, the rotation, g and D are those of the same phantom without the offset — and the
        # noise too, until the moved ray changes whether some pair's contours coincide (≈ 9 % of the phantoms, огляд
        # Р15: that branch draws other numbers)
        er_delta = np.random.Generator(rng.bit_generator.jumped()).normal(0.0, float(ear_rods["offset_sd_mm"]), 2)
        c = c - er_delta
    # head rotation: total U(0, rot_max), random direction
    tot, beta = rng.uniform(0.0, rot_max_deg), rng.uniform(0.0, 2.0 * math.pi)
    psi, phi = tot * math.cos(beta), tot * math.sin(beta)
    if psi_min_deg is not None:                  # К1 risk group: |ψ| ≥ psi_min (the draws above stay in the stream)
        psi = rng.uniform(float(psi_min_deg), rot_max_deg) * (1.0 if rng.random() < 0.5 else -1.0)
        lim_phi = math.sqrt(max(rot_max_deg ** 2 - psi ** 2, 0.0))
        phi = rng.uniform(-lim_phi, lim_phi)
    if phi_min_deg is not None:                  # Л1 tilt group: |φ| ≥ phi_min, |ψ| < psi_max
        phi = rng.uniform(float(phi_min_deg), rot_max_deg) * (1.0 if rng.random() < 0.5 else -1.0)
        lim_psi = math.sqrt(max(rot_max_deg ** 2 - phi ** 2, 0.0))
        if psi_max_deg is not None:
            lim_psi = min(lim_psi, float(psi_max_deg))
        psi = rng.uniform(-lim_psi, lim_psi)
    cp, sp, cf, sf =(math.cos(math.radians(psi)), math.sin(math.radians(psi)), math.cos(math.radians(phi)),
                      math.sin(math.radians(phi)))

    def project(p2, z):
        """3D point (image-plane position p2, depth z toward the source) → working mm on the detector."""
        # head frame, about the central ray — the ear-rod axis when the device keeps the rods on it; with a device
        # offset δ (Р15) the head turns about the ray, not the rods: a shift of the whole head by ≤ 0.14·δ, second
        # order for the doubling (a phantom simplification)
        q = _rot2(np.asarray(p2, float) - c, -alpha)
        x, y = q
        x1, z1 = x * cp + z * sp, -x * sp + z * cp                    # ψ about the head's vertical axis
        y2, z2 = y * cf - z1 * sf, y * sf + z1 * cf                   # φ about the head's AP axis
        p_img = _rot2(np.array([x1, y2]), alpha)
        return c + p_img * (1.0 + g * z2 / (d_src - z2))

    # every bilateral structure: its own half-width and natural asymmetry, a left and a right point in 3D
    sides = {}
    ar_code_ = ((g_cfg.get("ar_shift") or {}).get("ramus") or ["Ar", "RP"])[0]
    for code, d in cfg.landmarks.items():
        if code in true2d and d.get("bilateral"):
            h = B.half_width(cfg, code, None, "PM1", None, None, true2d, alpha)
            hh = max(rng.normal(h["mu"], h["sd"]), 5.0) if h.get("mu") is not None else 40.0
            if ar_h_at_mean and code == ar_code_ and h.get("mu") is not None:
                hh = float(h["mu"])      # О3 (the cause of the bias far from Ba): Ar's half-width exactly the module's
            a = _asymmetry(cfg, rng, code, asym_model, asym_max_mm, alpha, true2d)
            sides[code] = ((true2d[code] + a / 2.0, +hh), (true2d[code] - a / 2.0, -hh))
    ars = g_cfg.get("ar_shift") or {}
    ar_code, rp_code = ars.get("ramus") or ["Ar", "RP"]
    ba_code = (ars.get("base") or ["Ar", "Ba"])[1]
    ar_crossing = ar_code in sides and rp_code in sides and ba_code in true2d
    ar_image = None
    if ar_crossing:
        # І2: Ar is radiographic — the true crossing of this side's curved ramus contour with the curved midline
        # contour of the cranial base, both projected point by point (not the straight-line formula of the module)
        cs_ = float(curve_scale) * (1.0 if curved_ar else 0.0)
        fwd = _rot2([1.0, 0.0], alpha)                                 # anterior (profile to the right)
        proj_ar = [project(*sides[ar_code][k_]) for k_ in (0, 1)]       # each side's Ar, projected with its depth
        redrawn = 0
        while True:
            curv = rng.uniform(-BASE_CURVATURE_MAX, BASE_CURVATURE_MAX) * cs_
            bend = rng.uniform(0.0, RAMUS_BEND_MAX) * cs_
            base = base_arc(true2d[ar_code], true2d[ba_code], curv)
            base_img = np.array([project(q, 0.0) for q in base])
            rams, crs, short = [], [], []
            for k in (0, 1):
                (pa, za), (pr, zr) = sides[ar_code][k], sides[rp_code][k]
                curve, sg = ramus_curve(pr, pa, bend, fwd)
                zs = zr + sg * (za - zr)
                ram_img = np.array([project(q, z_) for q, z_ in zip(curve, zs)])
                cr_ = first_crossing(ram_img, base_img)
                if cr_ is None and _below_base(ram_img[0], base_img) == _below_base(ram_img[-1], base_img):
                    short.append(k)
                rams.append(ram_img)
                crs.append(cr_)
            # 0.10.0, огляд О (M4): a ramus that neither crosses the base nor passes behind its end (Ba) — its two ends
            # on the same side of the base — stops short of the base: the curved base and the forward-bent ramus run
            # nearly parallel there, and the radiographic Ar is not defined (0.9.0 counted these as «the far side
            # beyond Ba»; continuing the ramus straight met the base 11–20 mm from that side's projected Ar).  The
            # curvature and the bend of this phantom are drawn again (only such phantoms draw more numbers); a ramus
            # passing behind Ba keeps no crossing — the far side of К1
            if not short or cs_ == 0.0 or redrawn >= RAMUS_REDRAWS:
                break
            redrawn += 1
        ar_image = {"base": base_img, "ramus": rams, "crossings": crs, "curvature": curv, "bend": bend,
                    # огляд Н (N1): the true mid-sagittal Ar on the image, noise-free (the base runs through it)
                    "mid_ar": project(true2d[ar_code], 0.0), "proj_ar": proj_ar, "redrawn": redrawn}
        for k in short:
            # still short (straight contours, or RAMUS_REDRAWS draws failed): this side's Ar on the base where its
            # projected Ar is nearest — a two-sided phantom, not a far side (behind Ba by projection — the far side)
            j_ = int(np.argmin(np.linalg.norm(base_img - proj_ar[k], axis=1)))
            if j_ == len(base_img) - 1:
                ar_image.setdefault("beyond_ba_by_projection", []).append(k)
            else:
                ar_image["crossings"][k] = np.asarray(base_img[j_], float)
                ar_image.setdefault("ar_snapped", []).append(k)

    def side_image(code, k):
        if code == ar_code and ar_crossing:
            return ar_image["crossings"][k]
        p3, z = sides[code][k]
        return project(p3, z)

    # one visible contour of Ar and of RP is one and the same ramus contour: the same side for both
    ramus_left = rng.random() < 0.5
    if ar_crossing and sum(x is not None for x in ar_image["crossings"]) == 1:
        ramus_left = ar_image["crossings"][0] is not None              # only one side crosses the base
    pts, pairs, contours = {}, {}, {}
    for code, d in cfg.landmarks.items():
        if code not in true2d:
            continue
        if not d.get("bilateral"):
            pts[code] = project(true2d[code], 0.0) + rng.normal(0.0, sigma_mm, 2)
            continue
        l0, r0 = side_image(code, 0), side_image(code, 1)
        seen_two = rng.random() < (p_two if (p_two_ar is None or code not in (ar_code, rp_code)) else p_two_ar)
        pick_left = rng.random() < 0.5
        if code in (ar_code, rp_code) and ar_crossing:
            pick_left = ramus_left
            if code == rp_code and rp_other_side:      # К4: RP's one contour is the other side's
                pick_left = not ramus_left
            if ar_single or mark_side:
                seen_two = False
            if mark_side and code == rp_code:          # М4: RP with two contours, so that the mark can be set
                seen_two = True
        if l0 is None or r0 is None:                                   # Ar: a side without a crossing
            if l0 is None and r0 is None:
                continue                                               # no Ar at all
            one = l0 if l0 is not None else r0
            pts[code] = one + rng.normal(0.0, sigma_mm, 2)
            contours[code] = "single"
            continue
        left, right = l0 + rng.normal(0.0, sigma_mm, 2), r0 + rng.normal(0.0, sigma_mm, 2)
        if float(np.linalg.norm(r0 - l0)) < coincide_below_mm:
            # one merged contour: one point on it; «coincide» — a pair with d ≈ 0 (И4), or unsaid → single contour
            pts[code] = (l0 + r0) / 2.0 + rng.normal(0.0, sigma_mm, 2)
            contours[code] = "coincident" if mark_coincident else "single"
        elif seen_two:
            pairs[code] = (left, right)
            pts[code] = (left + right) / 2.0
        else:
            pts[code] = left if pick_left else right
            contours[code] = "single"
    origin = (min(v[0] for v in pts.values()) - 30.0, max(v[1] for v in pts.values()) + 30.0)
    if scale_class in ("C", "none"):
        doc = tracing_to_input(pts, case_id=case_id, scale_method="pixel_spacing", pairs=pairs, contours=contours,
                               spacing_mm=pixel_spacing_mm, origin_mm=origin)
        doc["scale"].pop("imager_pixel_spacing_mm", None)          # no calibration tag at all: class C
        if scale_class == "none":
            doc["scale"] = {"method": "none"}                        # nothing at all: the pixel aspect unknown (Ж5)
    else:
        doc = tracing_to_input(pts, case_id=case_id, scale_method="ruler", pairs=pairs, contours=contours,
                               spacing_mm=pixel_spacing_mm, origin_mm=origin)
    doc["patient"]["dentition"] = "permanent"
    if d_in_input:
        doc["scale"]["source_to_midsagittal_mm"] = float(d_src)
    if rp_other_side and mark_rp_other and contours.get(ar_code) == "single" and contours.get(rp_code) == "single" \
            and rp_code in doc["landmarks"]:
        doc["landmarks"][rp_code]["same_contour_as_ar"] = False   # К4: the annotator says «different contours»
    mark = None
    if mark_side and ar_crossing and contours.get(ar_code) == "single" and rp_code in pairs \
            and ar_code in doc["landmarks"] and "Po" in pts and "Or" in pts:
        # М4: the contour of RP on the side of the shown contour of Ar, labelled as the annotator sees the image —
        # posterior / anterior along FH of the image (Po → Or of the points given)
        k_vis = 0 if ramus_left else 1
        rp_vis, rp_oth = side_image(rp_code, k_vis), side_image(rp_code, 1 - k_vis)
        fwd_img = P.unit(pts["Or"] - pts["Po"])
        label = "posterior" if float((rp_vis - rp_oth) @ fwd_img) < 0.0 else "anterior"
        doc["landmarks"][ar_code]["contour_continues_into"] = {"point": rp_code, "contour": label}
        mark = {"point": rp_code, "contour": label, "side": k_vis,
                "fwd_separation_mm": abs(float((rp_vis - rp_oth) @ fwd_img))}
    er_truth = None
    if ear_rods is not None:
        er_truth = ear_rod_marks(doc, rng, c, g, d_src, origin, pixel_spacing_mm, delta_mm=er_delta, **ear_rods)
    return Phantom(doc, truth, psi, phi, (float(g[0]), float(g[1])), float(d_src),
                   {k: float(v[0][1]) for k, v in sides.items()}, c, alpha, pts, ar_image, true2d, truth_typ, ar_draw,
                   mark, er_truth)


def ear_rod_marks(doc: dict, rng: np.random.Generator, c, g, d_mm: float, origin, spacing_mm, shape: str = "ball",
                  ball_mm: float = 6.0, half_sep_mm: float = 70.0, offset_sd_mm: float = 0.0, n_points: int = 8,
                  edge_sd_px: float = 0.7, marks: int = 2, ring_mm: float = 10.0, tilt_sd_deg: float = 0.0,
                  delta_mm=None) -> dict:
    """Етап 2, крок 4 (phantoms only — the sizes are not clinical facts): two marks of identical size ``ball_mm`` on
    the ear rods, ±``half_sep_mm`` from the mid-sagittal plane, on one axis perpendicular to the detector, offset from
    the central ray ``c`` by δ ~ N(0, offset_sd_mm) per image axis (0 — the device keeps the rods on the ray, Ж2; δ
    given — ``delta_mm``, as ``phantom`` does, which moves its ray rather than the head, the head sitting on the rods)
    and tilted about its middle by α ~ N(0, tilt_sd_deg) per image axis (Р15: the lateral place of a mark at depth z
    is δ + z·tan α; the head's rotation is drawn on its own — a simplification).
    ``shape`` ``ring_ball`` (Р13: a ring in one ear rod, a ball in the other — Planmeca ProMax, Trophy US 10,537,298): one mark a
    ring of ``ring_mm``, the other a ball of ``ball_mm``, which side which drawn at random; each mark names its shape.
    Each mark is projected like the phantom's points — per image axis 1 + g·z / (D − z), z toward the source — and
    traced as ``n_points`` points around its outline with noise ``edge_sd_px``; ``marks`` 1 — one of them only.
    The file gets ``ear_rods`` (format 1.1); returns the truth: the principal point (module mm and pixels), ρ."""
    from .geometry.frame import PixelFrame

    g = np.asarray(g, float)
    c = np.asarray(c, float)
    if delta_mm is not None:
        delta = np.asarray(delta_mm, float)
    else:
        delta = rng.normal(0.0, float(offset_sd_mm), 2) if offset_sd_mm else np.zeros(2)
    tilt = np.tan(np.radians(rng.normal(0.0, float(tilt_sd_deg), 2))) if tilt_sd_deg else np.zeros(2)
    row, col = float(spacing_mm[0]), float(spacing_mm[1])
    fr = PixelFrame(doc["image"]["width_px"], doc["image"]["height_px"], spacing_x_mm=col, spacing_y_mm=row,
                    mirrored=doc["image"].get("profile") == "left")

    def to_px(q):
        return fr.to_pixels(np.asarray(q, float) - np.asarray(origin, float))

    out, mags = [], {}
    kinds = ({"far": "ring", "near": "ball"} if rng.random() < 0.5 else {"far": "ball", "near": "ring"}) \
        if shape == "ring_ball" else {"far": shape, "near": shape}
    for role, z in (("far", +half_sep_mm), ("near", -half_sep_mm)):
        m = 1.0 + g * z / (d_mm - z)
        mags[role] = m
        centre = c + (delta + z * tilt) * m
        semi = (ring_mm if kinds[role] == "ring" and shape == "ring_ball" else ball_mm) / 2.0 * m
        t0 = rng.uniform(0.0, 2.0 * math.pi)
        ang = t0 + np.arange(n_points) * 2.0 * math.pi / n_points + rng.uniform(-0.2, 0.2, n_points)
        pts_mm = np.column_stack([centre[0] + semi[0] * np.cos(ang), centre[1] + semi[1] * np.sin(ang)])
        px = np.array([to_px(q) for q in pts_mm]) + rng.normal(0.0, float(edge_sd_px), (n_points, 2))
        mk = {"outline_px": [[float(a), float(b)] for a, b in px]}
        if shape == "ring_ball":
            mk["shape"] = kinds[role]
        out.append(mk)
    if marks == 1:
        out = out[:1]
    doc["version"] = "1.1"
    doc.setdefault("study", "ceph")
    doc["ear_rods"] = {"shape": None if shape == "ring_ball" else shape,
                       "marks": out[::-1] if rng.random() < 0.5 else out}
    return {"center_mm": c.tolist(), "center_px": [float(x) for x in to_px(c)], "delta_mm": delta.tolist(),
            "tilt_deg": np.degrees(np.arctan(tilt)).tolist(),
            "rho": (mags["far"] / mags["near"]).tolist(), "aspect_y_over_x": row / col}


def _covered(value, truth, ci, kind) -> bool:
    lo, hi = ci
    if kind == "line_angle":
        dt = float(P.norm180(truth - value))
        return lo - value - 1e-9 <= dt <= hi - value + 1e-9
    return lo - 1e-9 <= truth <= hi + 1e-9


def _error(value, truth, kind) -> float:
    return float(P.norm180(value - truth)) if kind == "line_angle" else float(value - truth)


GROUPS = ["old_rule_hidden", "ar_single_share_le_5", "ar_single_psi_ge_5", "ar_single_phi_ge_5_psi_lt_5",
          "far_side_beyond_ba", "ar_near_ba", "ar_marked", "ar_marked_share_le_5", "ar_marked_share_gt_5",
          "psi_est_ge_5", "psi_est_ge_5_share_le_5", "psi_est_ge_5_share_gt_5",
          "ar_single", "ar_single_co_pair", "ar_single_no_co_pair"]
# the groups of the general tables (the Co split is for the tables of the prior, М2)
GROUPS_MAIN = [g_ for g_ in GROUPS if g_ not in ("ar_single_co_pair", "ar_single_no_co_pair")]
GROUP_UK = {"old_rule_hidden": "приховувало правило 5 % (частка вибірок з другим Ar за Ba > 5 %)",
            "ar_single_share_le_5": "один контур Ar, вибірок з другим Ar за Ba ≤ 5 % (знайдений Ar далі від Ba; Л3)",
            "ar_single_psi_ge_5": "один контур Ar, |ψ| ≥ 5°",
            "ar_single_phi_ge_5_psi_lt_5": "один контур Ar, |φ| ≥ 5° при |ψ| < 5° (Л1)",
            "far_side_beyond_ba": "один контур Ar, бо гілка другого боку не перетинає основу до Ba (проходить за Ba)",
            "ar_near_ba": "один контур Ar, знайдений Ar ближче 2,5 мм до Ba (огляд К)",
            "ar_marked": "один контур Ar, бік узято з позначки Л6 (М4)",
            "ar_marked_share_le_5": "бік позначено, а без позначки вибірок з другим Ar за Ba було б ≤ 5 % (знайдений "
                                    "Ar далеко від Ba; О3)",
            "ar_marked_share_gt_5": "бік позначено, а без позначки вибірок з другим Ar за Ba було б > 5 % (знайдений "
                                    "Ar ближче до Ba; О3)",
            "psi_est_ge_5": "один контур Ar, ОЦІНЕНА ψ значна — де діє запобіжник (верхня межа правдоподібного "
                            "діапазону ≥ 5°; те, що бачить клініка; О3)",
            "psi_est_ge_5_share_le_5": "оцінена ψ значна і вибірок з другим Ar за Ba (без позначки) ≤ 5 % — знайдений "
                                       "Ar далеко від Ba (О3)",
            "psi_est_ge_5_share_gt_5": "оцінена ψ значна і вибірок з другим Ar за Ba (без позначки) > 5 % (О3)",
            "ar_single_co_pair": "один контур Ar, Co з двома контурами (апріорне — регресія на Co, М2)",
            "ar_single_no_co_pair": "один контур Ar, Co без двох контурів (апріорне — модель r, М2)",
            "ar_single": "один контур Ar (усі)"}
AR_MEASURES = ["N_S_Ar", "S_Ar_Go", "Ar_Go_Me"]

REGIMES = {"joint_fit": "≥ 2 пари", "single_pair_tied": "1 пара", "single_pair_tilt_zero": "1 пара",
           "lone_ar_pair": "1 пара Ar", None: "без пар"}
REGIME_ORDER = ["≥ 2 пари", "1 пара", "1 пара Ar", "без пар"]


def run_one(args) -> dict:
    cfg, seed, sigma_mm, samples, kw = args
    rng = np.random.default_rng(seed)
    ph = phantom(cfg, rng, sigma_mm=sigma_mm, case_id=f"COV{seed % 10 ** 8:08d}", **kw)
    out = measure_case(ph.doc, cfg, sigma_mm=sigma_mm, samples=samples)
    rot = out["rotation"]
    res = {"total_deg": math.hypot(ph.psi_deg, ph.phi_deg), "covered": {}, "stats": {}, "withheld": [],
           "regime": REGIMES.get(rot.get("mc_rotation") if rot["status"] == "ok" else None, "без пар"),
           "n_pairs": len(rot.get("pairs_used") or []),
           "coincident": sorted(c for c, d in ph.doc["landmarks"].items() if d.get("contours") == "coincident")}
    for mid, m in out["measurements"].items():
        u = m["uncertainty"] or {}
        if m["value"] is None or ph.truth.get(mid) is None:
            continue
        if u.get("reason") == "rotation_not_estimated":
            res["withheld"].append(mid)
        if u.get("status") != "ok":
            continue
        res["covered"][mid] = _covered(m["value"], ph.truth[mid], u["ci95"], m["kind"])
        lo, hi = u["ci95"]
        res["stats"][mid] = (_error(m["value"], ph.truth[mid], m["kind"]), float(u["sd"]), float(hi - lo),
                             float((lo + hi) / 2.0 - m["value"]))
    res["rotation_estimated"] = rot["status"] == "ok"
    res["psi_est"] = rot["psi_deg"]
    # К1: the groups the check is asked for — what the former 5 % rule hid (share of impossible draws > 5 %), one
    # contour of Ar at |ψ| ≥ 5°, and one side's ramus crossing the base only beyond Ba (that side shows no Ar)
    single_ar = (ph.doc["landmarks"].get("Ar") or {}).get("contours") == "single"
    share = ((out["uncertainty"].get("weighted_draws") or {}).get("Ar") or {}).get("beyond_limit_share")
    cr = (ph.ar_image or {}).get("crossings")
    near_ba = single_ar and "Ba" in ph.points_mm and "Ar" in ph.points_mm and \
        float(np.linalg.norm(ph.points_mm["Ba"] - ph.points_mm["Ar"])) < 2.5
    co_lm = ph.doc["landmarks"].get("Co") or {}
    co_pair = "pair_px" in co_lm or co_lm.get("contours") == "coincident"
    # О2 (а): the journal of the prior on a marked case — and, for О3, the share of draws with the second Ar beyond Ba
    # the module would have had WITHOUT the mark (the same «found Ar far from / near Ba» split as for the unmarked)
    pc_ = (out["doubling"].get("Ar") or {}).get("prior_check") if isinstance(out["doubling"].get("Ar"), dict) else None
    share_nm = (pc_.get("without_mark") or {}).get("beyond_limit_share") if pc_ else None
    share_any = share_nm if pc_ else share
    # огляд О (M1): «what the clinic sees» is what the safeguard acts on — the level of ψ judged on the upper end of
    # the plausible range (rotation.level_psi), not |ψ| of the best solution alone (an ambiguous rotation can have
    # ψ 1.5° with a range up to 5.6°, and the safeguard acts there)
    sig_hat = rot.get("level_psi") == "significant"
    if pc_:
        res["journal"] = {k_: pc_.get(k_) for k_ in ("agrees", "confident", "prior_chose", "shown_without_mark",
                                                     "with_mark")}
        res["journal"].update(p_other=(pc_.get("without_mark") or {}).get("p_other"),
                              status=(pc_.get("without_mark") or {}).get("status"),
                              known_side={"source": (pc_.get("known_side") or {}).get("source")})
    # П2 (б): a mark the output did not use has a journal record too — the «marked» groups below are of the marks used
    marked_used = single_ar and (out["doubling"].get("Ar") or {}).get("side_source") == "marked"
    res["groups"] = [g_ for g_, on in (("old_rule_hidden", single_ar and share is not None and share > 0.05),
                                       ("ar_single_share_le_5", single_ar and share is not None and share <= 0.05),
                                       ("ar_single_psi_ge_5", single_ar and abs(ph.psi_deg) >= 5.0),
                                       ("ar_single_phi_ge_5_psi_lt_5", single_ar and abs(ph.phi_deg) >= 5.0
                                        and abs(ph.psi_deg) < 5.0),
                                       ("far_side_beyond_ba", single_ar and cr is not None
                                        and sum(x_ is None for x_ in cr) == 1),
                                       ("ar_near_ba", near_ba),
                                       ("ar_marked", marked_used),
                                       ("ar_marked_share_le_5", marked_used and share_nm is not None
                                        and share_nm <= 0.05),
                                       ("ar_marked_share_gt_5", marked_used and share_nm is not None
                                        and share_nm > 0.05),
                                       # О3: by what the clinic sees — the ESTIMATED ψ significant, as the safeguard
                                       # judges it (not the true |ψ|), and the share of draws without the mark (the
                                       # marked: from the journal's shadow)
                                       ("psi_est_ge_5", single_ar and sig_hat),
                                       ("psi_est_ge_5_share_le_5", single_ar and sig_hat and share_any is not None
                                        and share_any <= 0.05),
                                       ("psi_est_ge_5_share_gt_5", single_ar and sig_hat and share_any is not None
                                        and share_any > 0.05),
                                       ("ar_single", single_ar),
                                       ("ar_single_co_pair", single_ar and co_pair),
                                       ("ar_single_no_co_pair", single_ar and not co_pair)) if on]
    res["ar_hidden"] = bool(single_ar and (out["measurements"].get("N_S_Ar") or {}).get("status") ==
                            "hidden_not_determined")
    # огляд Л (S1): which contour of Ar is truly seen — the crossing nearest the shown point; the far side (one side's
    # ramus meets the base only behind Ba) — the anterior one — and which side the deterministic output took
    true_vis = None
    if single_ar and cr is not None:
        if sum(x_ is None for x_ in cr) == 1:
            true_vis = "anterior"
        elif all(x_ is not None for x_ in cr) and "Ar" in ph.points_mm:
            vis = ph.points_mm["Ar"]
            kv = int(np.argmin([float(np.linalg.norm(np.asarray(c_, float) - vis)) for c_ in cr]))
            # огляд Н (N1): which contour is the posterior one — from the noise-free geometry: the crossing farther
            # along the projected base toward Ba (it ends at Ba), not along the chord from the noisy found point to the
            # noisy Ba (near Ba that chord is noise, and since Н3 в the module names its sides along its own direction)
            base_ = np.asarray(ph.ar_image["base"], float)
            i_ = [int(np.argmin(np.linalg.norm(base_ - np.asarray(c_, float), axis=1))) for c_ in cr]
            if i_[kv] != i_[1 - kv]:
                true_vis = "posterior" if i_[kv] > i_[1 - kv] else "anterior"
            else:
                e_ba = base_[-1] - np.asarray(cr[kv], float)
                true_vis = ("posterior" if float((np.asarray(cr[kv], float) - np.asarray(cr[1 - kv], float)) @ e_ba)
                            > 0.0 else "anterior")
    ent_a = out["doubling"].get("Ar") or {}
    det_vis = ent_a.get("visible_contour") if not res["ar_hidden"] else None
    # огляд Н (N1): whether the side shown is the right hypothesis — its midpoint the nearer of the two candidates to
    # the true mid-sagittal Ar on the image (the value is what matters; names are the module's own frame); by the
    # names when the candidates are not given in mm (no trusted scale)
    det_ok = None
    if det_vis in ("posterior", "anterior") and true_vis is not None:
        sides_ = ent_a.get("sides") or {}
        ch_, ot_ = sides_.get(f"visible_{det_vis}") or {}, None
        for nm_, e_ in sides_.items():
            if nm_ != f"visible_{det_vis}":
                ot_ = e_
        mid_ = (ph.ar_image or {}).get("mid_ar")
        if mid_ is not None and ch_.get("midpoint_shift") is not None and (ot_ or {}).get("midpoint_shift") is not None:
            sh_true = np.asarray(mid_, float) - np.asarray(ph.points_mm["Ar"], float)
            det_ok = bool(np.linalg.norm(np.asarray(ch_["midpoint_shift"], float) - sh_true)
                          <= np.linalg.norm(np.asarray(ot_["midpoint_shift"], float) - sh_true))
        else:
            det_ok = det_vis == true_vis
    res["ar_side"] = {"true": true_vis, "det": det_vis, "det_correct": det_ok, "source": ent_a.get("side_source")}
    # Н5: the calibration of the probability of the side chosen with the prior — that probability (the Monte-Carlo's
    # when it ran, as the rule takes it; and that of the point estimates) and whether the side is the true one
    ent_ar = out["doubling"].get("Ar") or {}
    spr = ent_ar.get("side_probability")
    vis_det = res["ar_side"]["det"]
    if single_ar and true_vis is not None and vis_det in ("posterior", "anterior") and spr is not None:
        p_pt = ((ent_ar.get("sides") or {}).get(f"visible_{vis_det}") or {}).get("probability")
        res["side_calib"] = (float(spr["chosen"]), bool(res["ar_side"]["det_correct"]), spr["source"],
                             None if p_pt is None else float(p_pt))
    # Н4: the sensitivity to an atypical Ar — whether |z| > 2 is found where the true value has |z| > 2 (and where not)
    if ph.ar_draw is not None:
        res["zsens"] = {}
        for mid in AR_MEASURES:
            m = out["measurements"].get(mid) or {}
            ent = (m.get("norm") or {}).get("entry") or {}
            tr = ph.truth.get(mid)
            if m.get("value") is None or tr is None or not ent.get("sd"):
                continue
            z_t = (tr - float(ent["mean"])) / float(ent["sd"])
            z_r = (float(m["value"]) - float(ent["mean"])) / float(ent["sd"])
            res["zsens"][mid] = (abs(z_t) > 2.0, abs(z_r) > 2.0, single_ar)
    res["ambiguous"] = "ar_side_ambiguous" in out["flags"]          # М1: the rule and the model disagree
    # О2 (в): one value shown, or the other side's values with it — and whether the side shown is the true one
    if single_ar and res["ar_side"]["det"] in ("posterior", "anterior") and res["ar_side"]["det_correct"] is not None:
        res["display"] = (bool(ent_a.get("values_if_other_side")), bool(res["ar_side"]["det_correct"]),
                          ent_a.get("side_source"))
    res["mark"] = None if ph.mark is None else {"set": True, "flags": sorted(f_ for f_ in out["flags"]
                                                                           if f_.startswith("contour_continues")
                                                                           or f_ in ("ar_safeguard_lifted_by_mark",
                                                                                     "ar_safeguard_kept_despite_mark"))}
    # М2, «z не підтягується до норми»: the error of each Ar measure signed toward the value it would have with Ar at
    # the prior's typical position (+ — pulled toward the typical), in degrees and in SDs of the norm
    if ph.truth_typical is not None:
        res["pull"] = {}
        for mid in AR_MEASURES + ["Bjork_sum"]:
            m = out["measurements"].get(mid) or {}
            tt, tr = ph.truth_typical.get(mid), ph.truth.get(mid)
            if m.get("value") is None or tt is None or tr is None or abs(tt - tr) < 1e-9:
                continue
            sgn = 1.0 if tt > tr else -1.0
            e = _error(m["value"], tr, m["kind"])
            sd_n = ((m.get("norm") or {}).get("entry") or {}).get("sd")
            ci = (m.get("uncertainty") or {}).get("ci95")
            e_c = None
            if ci is not None and (m.get("uncertainty") or {}).get("status") == "ok":
                e_c = _error((ci[0] + ci[1]) / 2.0, tr, m["kind"]) * sgn     # (ci unwrapped around the value)
            res["pull"][mid] = (e * sgn, sd_n, e_c)
        res["ar_draw"] = ph.ar_draw
    return res


def _band(total):
    return "0–3°" if total < 3 else "3–5°" if total < 5 else "5–8°"


def _bias(rows) -> dict:
    """Error of the value against the truth, and the interval, over the phantoms where the interval was given."""
    e = np.array([r[0] for r in rows])
    sd = np.array([r[1] for r in rows])
    n = len(e)
    return {"n": n, "mean_error": float(e.mean()), "se_mean_error": float(e.std(ddof=1) / math.sqrt(n)) if n > 1 else None,
            "sd_error": float(e.std(ddof=1)) if n > 1 else None, "rms_error": float(math.sqrt(float((e ** 2).mean()))),
            "mean_sd": float(sd.mean()),
            "rms_sd": float(math.sqrt(float((sd ** 2).mean()))),
            "mean_width": float(np.mean([r[2] for r in rows])), "mean_center_offset": float(np.mean([r[3] for r in rows])),
            "mean_z": float(np.mean(e / np.where(sd > 0, sd, np.nan))) if np.all(sd > 0) else None}


CALIB_BINS = [(0.0, 0.5), (0.5, 0.7), (0.7, 0.9), (0.9, 0.975), (0.975, 0.995), (0.995, 1.0 + 1e-9)]


def _calibration(rows, which: int = 0) -> list:
    """Н5: the phantoms binned by the probability of the side chosen (``which`` 0 — the one the rule takes, the
    Monte-Carlo's when it ran; 3 — the point estimates'): per bin the mean probability and the share of the true side
    (± SE) — calibrated when they agree."""
    out = []
    for lo, hi in CALIB_BINS:
        sel = [r_ for r_ in rows if r_[which] is not None and lo <= r_[which] < hi]
        n_ = len(sel)
        if not n_:
            out.append({"lo": lo, "hi": min(hi, 1.0), "n": 0})
            continue
        k_ = sum(bool(r_[1]) for r_ in sel)
        pt_ = (k_ + 2.0) / (n_ + 4.0)                      # Agresti–Coull: no SE of 0 at a share of 1
        out.append({"lo": lo, "hi": min(hi, 1.0), "n": n_, "mean_p": float(np.mean([r_[which] for r_ in sel])),
                    "share_true": k_ / n_, "se": math.sqrt(pt_ * (1.0 - pt_) / (n_ + 4.0))})
    return out


def _zsens(rows) -> dict:
    """Н4: of the phantoms whose true value has |z| > 2, the share where the module finds |z| > 2 (sensitivity), and
    of those with |z| ≤ 2 the share it flags all the same."""
    out = {}
    for tag, sub in (("all", rows), ("single", [r_ for r_ in rows if r_[2]])):
        t_out = [r_ for r_ in sub if r_[0]]
        t_in = [r_ for r_ in sub if not r_[0]]
        out[tag] = {"n": len(sub), "n_true_outside": len(t_out),
                    "sensitivity": float(np.mean([r_[1] for r_ in t_out])) if t_out else None,
                    "false_alarm": float(np.mean([r_[1] for r_ in t_in])) if t_in else None,
                    "share_found_outside": float(np.mean([r_[1] for r_ in sub])) if sub else None}
    return out


def _pull(rows) -> dict:
    """М2: the mean signed error toward the typical value (+ — pulled toward the norm) ± SE, in degrees and in SDs
    of the norm (where the norm has an SD) — of the deterministic value and of the centre of the 95 % interval (the
    deterministic value does not depend on ``midpoint_prior_applies_to``; the Monte-Carlo does, огляд М, m6 a)."""
    e = np.array([r[0] for r in rows])
    n = len(e)
    z = np.array([r[0] / r[1] for r in rows if r[1]])
    ec = np.array([r[2] for r in rows if len(r) > 2 and r[2] is not None])
    return {"n": n, "mean": float(e.mean()), "se": float(e.std(ddof=1) / math.sqrt(n)) if n > 1 else None,
            "mean_z": float(z.mean()) if z.size else None,
            "se_z": float(z.std(ddof=1) / math.sqrt(z.size)) if z.size > 1 else None,
            "n_ci": int(ec.size), "mean_ci_centre": float(ec.mean()) if ec.size else None,
            "se_ci_centre": float(ec.std(ddof=1) / math.sqrt(ec.size)) if ec.size > 1 else None}


def _journal_summary(cfg, records):
    """О2 (а): prior_journal.summarize with the rule of the configuration (ar_shift.prior_check)."""
    if not records:
        return None
    from .prior_journal import summarize

    pc_ = ((cfg.geometry.get("ar_shift") or {}).get("prior_check") or {})
    return summarize(records, int(pc_.get("confident_cases", 100)), int(pc_.get("max_wrong", 5)))


def coverage(cfg, n: int = 1000, seed: int = 0, sigma_mm: float = 0.5, samples: int = 1000, workers: int = 1,
             **kw) -> dict:
    """Coverage per measurement, pooled, by bands of the true total rotation and by what the module had to estimate
    the rotation from (regime); per measurement also the mean error (bias) and the width of the interval (И1)."""
    args = [(cfg, seed * 1_000_003 + i, sigma_mm, samples, kw) for i in range(n)]
    if workers > 1:
        from concurrent.futures import ProcessPoolExecutor

        with ProcessPoolExecutor(workers) as ex:
            runs = list(ex.map(run_one, args, chunksize=8))
    else:
        runs = [run_one(a) for a in args]
    per, bands, stats = {}, {"0–3°": {}, "3–5°": {}, "5–8°": {}}, {}
    pulls, pulls_single = {}, {}
    for r in runs:
        for mid, row in (r.get("pull") or {}).items():
            pulls.setdefault(mid, []).append(tuple(row))
            if "ar_single" in (r.get("groups") or []):
                pulls_single.setdefault(mid, []).append(tuple(row))
    regimes = {r_: {"cases": 0, "covered": [], "withheld": 0, "per_measure": {}} for r_ in REGIME_ORDER}
    groups = {g_: {"cases": 0, "per": {}, "stats": {}, "ar_hidden": 0, "side_known": 0, "side_chosen": 0,
                   "side_wrong": 0, "true_posterior": 0, "ambiguous": 0} for g_ in GROUPS}
    for r in runs:
        for g_ in r.get("groups") or []:
            grp = groups[g_]
            grp["cases"] += 1
            grp["ar_hidden"] += int(bool(r.get("ar_hidden")))
            grp["ambiguous"] += int(bool(r.get("ambiguous")))
            sd_ = r.get("ar_side") or {}
            if sd_.get("true") is not None and not r.get("ar_hidden"):     # огляд Л (S1): side accuracy
                grp["side_known"] += 1
                grp["true_posterior"] += int(sd_["true"] == "posterior")
                if sd_.get("det") in ("posterior", "anterior"):
                    grp["side_chosen"] += 1
                    ok_ = sd_.get("det_correct")
                    grp["side_wrong"] += int((not ok_) if ok_ is not None else sd_["det"] != sd_["true"])
            for mid, ok in r["covered"].items():
                grp["per"].setdefault(mid, []).append(ok)
                grp["stats"].setdefault(mid, []).append(r["stats"][mid])
    for r in runs:
        band = _band(r["total_deg"])
        reg = regimes[r["regime"]]
        reg["cases"] += 1
        reg["withheld"] += len(r["withheld"])
        for mid, ok in r["covered"].items():
            per.setdefault(mid, []).append(ok)
            bands[band].setdefault(mid, []).append(ok)
            reg["covered"].append(ok)
            reg["per_measure"].setdefault(mid, []).append(ok)
            stats.setdefault(mid, []).append(r["stats"][mid])
    summary = {mid: {"n": len(v), "coverage": float(np.mean(v)), **_bias(stats[mid])} for mid, v in per.items()}
    pooled = [ok for v in per.values() for ok in v]
    by_band = {b: {"n_cases": sum(1 for r in runs if _band(r["total_deg"]) == b),
                   "pooled": float(np.mean([ok for v in d.values() for ok in v])) if d else None}
               for b, d in bands.items()}
    by_regime = {r_: {"n_cases": d["cases"], "share": d["cases"] / max(n, 1),
                      "pooled": float(np.mean(d["covered"])) if d["covered"] else None,
                      "intervals": len(d["covered"]), "withheld": d["withheld"],
                      "per_measure": {m: float(np.mean(v)) for m, v in d["per_measure"].items()}}
                 for r_, d in regimes.items()}
    by_group = {g_: {"n_cases": d["cases"], "ar_hidden": d["ar_hidden"], "ambiguous": d["ambiguous"],
                     "side": {k_: d[k_] for k_ in ("side_known", "true_posterior", "side_chosen", "side_wrong")},
                     "pooled": float(np.mean([ok for v in d["per"].values() for ok in v])) if d["per"] else None,
                     "per_measure": {m: {"n": len(v), "coverage": float(np.mean(v)), **_bias(d["stats"][m])}
                                     for m, v in d["per"].items() if len(v) >= 2}}
                for g_, d in groups.items()}
    return {"n": n, "sigma_mm": sigma_mm, "samples": samples, "per_measure": summary,
            "pooled": float(np.mean(pooled)) if pooled else None, "by_rotation": by_band, "by_regime": by_regime,
            "by_group": by_group,
            "pull": {mid: _pull(v) for mid, v in pulls.items()} or None,
            "pull_single": {mid: _pull(v) for mid, v in pulls_single.items() if len(v) >= 2} or None,
            "marks": {"set": sum(1 for r in runs if r.get("mark")),
                      "lifted": sum(1 for r in runs if "ar_safeguard_lifted_by_mark" in ((r.get("mark") or {})
                                                                                      .get("flags") or [])),
                      # П1 (а): the safeguard kept for a marked Ar (the mark usable, Ar hidden all the same)
                      "kept": sum(1 for r in runs if "ar_safeguard_kept_despite_mark" in ((r.get("mark") or {})
                                                                                         .get("flags") or [])),
                      "not_applicable": sum(1 for r in runs if "contour_continues_into_not_applicable" in
                                            ((r.get("mark") or {}).get("flags") or [])),
                      "conflict": sum(1 for r in runs if "contour_continues_into_conflicts_with_limit" in
                                      ((r.get("mark") or {}).get("flags") or [])),
                      # огляд О: the side of the marked contour not known (asymmetry vs the predicted doubling)
                      "side_uncertain": sum(1 for r in runs if "contour_continues_into_side_uncertain" in
                                            ((r.get("mark") or {}).get("flags") or []))}
            if any(r.get("mark") for r in runs) else None,
            "ambiguous": sum(1 for r in runs if r.get("ambiguous")),
            # Н5, Н4: the calibration of the side's probability with the prior, and the sensitivity |z| > 2
            "side_calibration": ({"rule": _calibration([r["side_calib"] for r in runs if r.get("side_calib")], 0),
                                  "point_estimates": _calibration([r["side_calib"] for r in runs
                                                                   if r.get("side_calib")], 3),
                                  "n": sum(1 for r in runs if r.get("side_calib")),
                                  "source_mc": sum(1 for r in runs if (r.get("side_calib") or (0, 0, ""))[2]
                                                   == "monte_carlo")}
                                 if any(r.get("side_calib") for r in runs) else None),
            "z_sensitivity": ({mid: _zsens([r["zsens"][mid] for r in runs if mid in (r.get("zsens") or {})])
                               for mid in AR_MEASURES if any(mid in (r.get("zsens") or {}) for r in runs)}
                              if any(r.get("zsens") for r in runs) else None),
            # О2 (а): the journal of the prior on the marked phantoms (their mark is right: the generator knows the
            # side), summed up as the clinic's would be — the first confident ones in the order of the phantoms
            "prior_journal": _journal_summary(cfg, [r["journal"] for r in runs if r.get("journal")]),
            # О2 (в): of the single contours of Ar with the side chosen — shown with one value or with the other side's
            # values too, and the wrong side among each (the promise of Н5: few wrong among the one-value ones)
            # (огляд О: the one-value ones split by who chose the side — the model, the other side impossible or below
            # the threshold, or the mark; a marked side is the annotator's, and its «wrong» at a small ψ is mostly the
            # shift's direction, not the side — the natural asymmetry of Ar and the landmark noise outweigh its
            # predicted doubling there; rarely a label that named the other placed contour of RP, огляд О2 N4)
            "side_display": ({k_: {"n": sum(1 for r in runs if r.get("display") and sel(r["display"])),
                                   "wrong": sum(1 for r in runs if r.get("display") and sel(r["display"])
                                                and not r["display"][1])}
                              for k_, sel in (("one_value", lambda d_: not d_[0]),
                                              ("one_value_model", lambda d_: not d_[0] and d_[2] != "marked"),
                                              ("one_value_marked", lambda d_: not d_[0] and d_[2] == "marked"),
                                              ("two_values", lambda d_: bool(d_[0])))}
                             if any(r.get("display") for r in runs) else None),
            "rotation_estimated_share": float(np.mean([r["rotation_estimated"] for r in runs])),
            "coincident_share": float(np.mean([bool(r["coincident"]) for r in runs])),
            "phantom": {k: v for k, v in kw.items()}}


def _pct(x: float) -> str:
    return f"{100.0 * x:.1f} %".replace(".", ",")


NOTES_MARK = "<!-- notes:begin -->"


def _num(x: float, nd: int = 2) -> str:
    return f"{x:.{nd}f}".replace(".", ",").replace("-", "−")


def coverage_doc(cfg, results: dict, labels: dict, n: int, seed: int, sigma_mm: float, samples: int,
                 keep: str | None = None, bias: dict | None = None, prior_meta: dict | None = None) -> str:
    """docs/coverage.md: what was run, the tables, the legend; ``keep`` — the old file, whose hand-written notes
    (from NOTES_MARK on) survive a re-run; ``bias`` — a larger run of one variant (И1: bias and width);
    ``prior_meta`` — the prior of Ar the variants of М2 ran with (М2)."""
    se = 100.0 * (0.95 * 0.05 / max(n, 1)) ** 0.5
    head = ("# Покриття 95 % інтервалів (рішення З1, И1, І2, І3, К1, К3, К4, Л1–Л3, М1–М4, Н2–Н6, О2–О3, П1–П2)\n\n"
            f"{n} зашумлених 3D-фантомів (`dentalceph coverage`, зерно {seed}; ті самі фантоми в усіх стовпцях з "
            "однаковими параметрами фантома): ротація 0–8° (ψ і φ), природна асиметрія 0–3 мм кожної двобічної "
            "структури (величина рівномірно 0–3 мм, напрям будь-який; стовпець 7 — за тими самими SD, що в модулі, "
            "обрізано на 3 мм), Ar — справжній перетин викривлених контурів гілки свого боку й основи черепа, а не "
            "формула модуля (І2; кривизна — припущення фантома: основа до 1/60 мм⁻¹, гілка до 0,12·|Ar–RP|; стовпець "
            "12 — прямі контури, 13 — кривизна ×2, К3); гілка, що перетинає основу лише за Ba, свого Ar не має (тоді "
            "видно один контур Ar — ризик К1), а гілку, що не сягає основи (обидва кінці по один бік від неї), фантом "
            "малює з новими кривизною основи й вигином гілки, до 10 разів (огляд О). Невідомий апарат "
            "(g ~ U(0, 1), D ~ U(1355, 1524) мм), вушні оливи N(Po + зсув, σ). Двобічна структура: якщо два справжні "
            f"контури ближчі за {_num(COINCIDE_BELOW_MM, 1)} мм — розмітник бачить один і позначає «контури "
            "збігаються» (И4; припущення фантома, не клінічний поріг); інакше обидва контури — з імовірністю ½ "
            "(стовпці 8–10 — 0,15), а ні — один («другого не видно»; один видимий контур Ar і RP — той самий, у "
            "стовпцях 14–15 — різні боки, К4; стовпці 16, 18, 26, 29, 30 — лише один контур Ar і RP при |ψ| 5–8°, "
            "група ризику К1, 22 — при |φ| 5–8° і |ψ| < 5°, група нахилу Л1; там генератор показує один контур Ar "
            "завжди, тобто q = 1; стовпці 23–24 — наявний другий контур Ar не показано у 20 % / 80 %, q = 0,2 / 0,8 "
            "при моделі ½, Л2). Положення Ar відносно Ba — моя анатомія фантома (типова відстань Ar–Ba ≈ 11 мм із "
            "шумом точок трасування), модуль бере рівномірне апріорне (Л3); у стовпцях 32–55 (М2, Н) генератор бере Ar з "
            "апріорного з даних (Н6: двовимірного), а модуль — теж його (32–37, 40–43, 48–54) чи рівномірне (38–39, "
            "44–47, 55, для порівняння); 34–35, 43, 46–48, 52–53 — генератор зсунутий і ширший, 36–41 — Ar на ±2 SD; "
            "42–43, 48, 51–53 — запобіжник знято апріорним (Н2); стовпці 31, 54–55, 57 — бік позначено (Л6) і запобіжник "
            "знято позначкою (М4 — з П1 а лише для порівняння: як вирішено, позначка запобіжника не знімає). "
            "О3: 56–57 — 42 і 54 з прямими контурами, 61–63 — 56 з h Ar рівно середнім модуля, без природної асиметрії "
            "і без обох, 64 — уся сукупність з одним контуром Ar, запобіжник знято апріорним, групи за оціненою ψ; "
            "О2 (а): 58–60 — уся сукупність з позначеним боком, як вирішено (П1 а — при значній ψ позначений Ar теж "
            "приховано; П2 б — непевні позначки в журналі з боком за знаком; журнал апріорного; генератор той самий, "
            "+1 SD і −1 SD ×1,5). "
            "Масштаб — лінійка (стовпець 11 — без жодного тегу калібрування, клас C: ротація й інтервали за грубим "
            "масштабом, І3; мм-вимірів тоді немає). Шум точок "
            f"σ = {str(sigma_mm).replace('.', ',')} мм; Монте-Карло — {samples} вибірок. Мета: 93–97 % (стрілка — "
            f"поза нею); SE частки ≈ {f'{se:.1f}'.replace('.', ',')} %. Справжнє значення — на справжній анатомії; "
            "двобічна точка — середина лівої й правої структури. Таблиці пише команда; примітки нижче — від руки.\n\n")
    notes = ""
    if keep and NOTES_MARK in keep:
        notes = "\n" + keep[keep.index(NOTES_MARK):]
    body = markdown(cfg, results, labels=labels) + "\n\n" + regime_markdown(results)
    grp = group_markdown(cfg, results, bias)
    if grp:
        body += "\n\n" + grp
    pm = prior_markdown(cfg, results, prior_meta)
    if pm:
        body += "\n\n" + pm
    if bias:
        body += "\n\n" + bias_markdown(cfg, bias)
    return head + body + "\n" + notes


# Л: the population — decided / К1 model / no safeguard / no side choice / the deterministic side by К1 / only by the
# midpoint limit; the targeted risk groups (one contour of Ar forced: the generator's q is 1 there, огляд Л M4)
GROUP_TABLE_VARIANTS = ("1", "21", "17", "19", "27", "28")
GROUP_TABLE_TARGETED = ("16", "18", "26", "29", "30", "22")
SIDE_GROUPS = ["ar_single", "old_rule_hidden", "ar_single_share_le_5", "ar_single_psi_ge_5",
               "ar_single_phi_ge_5_psi_lt_5", "far_side_beyond_ba"]


def _phantoms_uk(n: int) -> str:
    """«фантом» agreed with the number (1 фантом, 2–4 фантоми, 5–20 фантомів, 21 фантом …)."""
    if n % 10 == 1 and n % 100 != 11:
        return "фантом"
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return "фантоми"
    return "фантомів"


def _group_table(cfg, cols, title: str, groups=None) -> list:
    lines = [title, "",
             "| Група | Вимір | " + " | ".join(c_[0] for c_ in cols) + " |",
             "| --- | --- | " + " | ".join("---" for _ in cols) + " |"]
    for g_ in (groups or GROUPS_MAIN):
        cells = []
        for _, res in cols:
            d = (res.get("by_group") or {}).get(g_) or {}
            cells.append(f"{d['n_cases']} {_phantoms_uk(d['n_cases'])}, Ar приховано в {d.get('ar_hidden', 0)}"
                         if d.get("n_cases") else "—")
        if all(c_ == "—" for c_ in cells):
            continue
        lines.append(f"| {g_} | (фантомів) | " + " | ".join(cells) + " |")
        for mid in AR_MEASURES:
            cells = []
            for _, res in cols:
                d = ((res.get("by_group") or {}).get(g_) or {}).get("per_measure", {}).get(mid)
                if not d:
                    cells.append("—")
                    continue
                mark = "" if 0.93 <= d["coverage"] <= 0.97 else (" ↓" if d["coverage"] < 0.93 else " ↑")
                se_ = d.get("se_mean_error")
                b = f"{_num(d['mean_error'], 2)} ± {_num(se_, 2)}" if se_ is not None else _num(d["mean_error"], 2)
                cells.append(f"{_pct(d['coverage'])}{mark} · {b} · {d['n']}")
            lines.append(f"| {g_} | {cfg.measurements[mid].name_uk} | " + " | ".join(cells) + " |")
    return lines


def _side_table(cfg, cols, title: str, groups=None) -> list:
    """огляд Л (S1): coverage and the mean error do not show a wrong side — its errors cancel; the side chosen against
    the true one and the RMS error do."""
    lines = [title, "",
             "| Група | " + " | ".join(c_[0] for c_ in cols) + " |", "| --- | " + " | ".join("---" for _ in cols) + " |"]
    for g_ in (groups or SIDE_GROUPS):
        cells = []
        for _, res in cols:
            d = (res.get("by_group") or {}).get(g_) or {}
            sd_ = d.get("side") or {}
            if not sd_.get("side_known"):
                cells.append("—")
                continue
            pm = d.get("per_measure") or {}
            rms = " / ".join(_num(pm[m]["rms_error"], 1) if m in pm and pm[m].get("rms_error") is not None else "—"
                             for m in AR_MEASURES)
            cells.append(f"{sd_['side_chosen']} з {sd_['side_known']}, хибно {sd_['side_wrong']} · задній "
                         f"{_pct(sd_['true_posterior'] / sd_['side_known'])} · RMS {rms}")
        if all(c_ == "—" for c_ in cells):
            continue
        lines.append(f"| {g_} | " + " | ".join(cells) + " |")
    return lines


def group_markdown(cfg, results: dict, bias: dict | None = None) -> str:
    """К1, Л: coverage and bias of the measures with Ar in the groups the check is asked for — in the variants of the
    population (and the larger run of the bias table) and in the targeted runs of the risk groups; then the side of
    the deterministic output against the true one and the RMS error (огляд Л)."""
    cols = [(f"{vid} ({results[vid]['n']})", results[vid]) for vid in GROUP_TABLE_VARIANTS
            if vid in results and results[vid].get("by_group")]
    if bias and (bias.get("result") or {}).get("by_group"):
        cols.append((f"{bias['id']} ({bias['meta']['n']})", bias["result"]))
    tcols = [(f"{vid} ({results[vid]['n']})", results[vid]) for vid in GROUP_TABLE_TARGETED
             if vid in results and results[vid].get("by_group")]
    if not cols and not tcols:
        return ""
    lines = ["### Групи ризику К1 і Л: виміри з Ar", "",
             "Клітинка — покриття · зміщення (значення модуля мінус справжнє, ± SE) · кількість фантомів з інтервалом. "
             "Групи: " + "; ".join(f"**{g_}** — {GROUP_UK[g_]}" for g_ in GROUPS_MAIN) + ". Стовпці — варіанти (кількість "
             "фантомів); цілеспрямовані групи (16, 18, 22, 26, 29, 30) показують один контур Ar завжди — у генераторі "
             "там q = 1, а модель (крім 30) бере ½.", ""]
    if cols:
        lines += _group_table(cfg, cols, "**Звичайні фантоми**") + [""]
    if tcols:
        lines += _group_table(cfg, tcols, "**Цілеспрямовані групи**") + [""]
    lines += ["### Бік детермінованого виводу й RMS: виміри з Ar", "",
              "Покриття й середнє зміщення не показують хибного боку: його помилки взаємно знищуються. Клітинка — у "
              "скількох фантомах групи з показаним Ar детермінований вивід вибрав бік (з усіх, де відомо справжній), "
              "у скількох хибно · частка, де справді видно задній контур · RMS похибки N–S–Ar / S–Ar–Go / гоніального "
              "кута, °. Невибраний бік — значення зі знайденого контуру.", ""]
    if cols:
        lines += _side_table(cfg, cols, "**Звичайні фантоми**") + [""]
    if tcols:
        lines += _side_table(cfg, tcols, "**Цілеспрямовані групи**")
    return "\n".join(lines).rstrip() + "\n"


# М2, М4: the prior of Ar from data (the generator from the same distribution, shifted and wider, atypical ±2 SD,
# the uniform prior on the same atypical phantoms, the prior on every draw) and the marked side
PRIOR_TABLE_VARIANTS = ("44", "32", "33", "50", "49", "51", "46", "34", "52", "47", "35", "53", "38", "36", "40",
                        "39", "37", "41")
PRIOR_TABLE_TARGETED = ("31", "55", "54", "57", "45", "42", "56", "43", "48")
JOURNAL_VARIANTS = ("58", "59", "60", "54", "57")                                                    # О2 (а)
DISPLAY_VARIANTS = ("33", "32", "50", "51", "34", "52", "35", "53", "36", "37", "42", "43", "48", "58", "59", "60")
PULL_VARIANTS = ("38", "36", "40", "39", "37", "41")
CALIB_VARIANTS = ("33", "32", "50", "51", "34", "52", "35", "53", "42", "43", "48", "36", "37")    # Н5
ZSENS_VARIANTS = ("38", "36", "40", "39", "37", "41")                                                # Н4
PRIOR_GROUPS = ["ar_single", "ar_single_co_pair", "ar_single_no_co_pair", "old_rule_hidden", "ar_single_share_le_5",
                "ar_near_ba", "ar_marked", "ar_marked_share_gt_5", "ar_marked_share_le_5", "ar_single_psi_ge_5",
                "far_side_beyond_ba"]


def prior_markdown(cfg, results: dict, prior_meta: dict | None = None) -> str:
    """М2: the variants with the prior of Ar from data — the groups, the side and RMS, and the «pull toward the
    norm» of the atypical anatomy; М4: the marks of column 31."""
    cols = [(f"{vid} ({results[vid]['n']})", results[vid]) for vid in PRIOR_TABLE_VARIANTS
            if vid in results and results[vid].get("by_group")]
    tcols = [(f"{vid} ({results[vid]['n']})", results[vid]) for vid in PRIOR_TABLE_TARGETED
             if vid in results and results[vid].get("by_group")]
    if not cols and not tcols:
        return ""
    lines = ["### М2, М4 і Н: апріорне положення Ar з даних і позначений бік", ""]
    if prior_meta:
        if prior_meta.get("synthetic"):
            lines += ["**Апріорне — СИНТЕТИЧНЕ** (з анатомії фантомів модуля, `ar-prior-fit --synthetic`): і модуль, "
                      "і генератор беруть ту саму мою анатомію, тож стовпці 32–55 показують лише механіку (перевірка "
                      "замкнена); справжня перевірка — з апріорним з CL-Detection 2023.", ""]
        else:
            lines += [f"Апріорне — {prior_meta.get('dataset')} ({prior_meta.get('n_images')} знімків, "
                      f"{prior_meta.get('licence')}; файл {prior_meta.get('file')}, sha256 "
                      f"{(prior_meta.get('sha256') or '')[:12]}…).", ""]
        names_uk = {"N_S_Ba_deg": "кут N–S–Ba", "SN_over_SBa": "|S–N|/|S–Ba|"}
        lines += [f"Двовимірне апріорне (Н6): r = |Ar−Ba|/|S−Ba| за середніх предикторів — "
                  f"{_num(prior_meta['r_at_predictor_mean'], 3)}, SD уздовж променя від Ba "
                  f"{_num(prior_meta['radial_sd_at_predictor_mean'], 3)}; предиктори — "
                  f"{', '.join(names_uk[n_] for n_ in prior_meta.get('predictors') or []) or 'без предикторів'}; "
                  f"модель Co — {'є' if prior_meta.get('co_model') else 'немає'}.", ""]
    for vid_m in ("31", "58"):
        marks = (results.get(vid_m) or {}).get("marks")
        if marks:
            lines += [f"Позначки (стовпець {vid_m}): поставлено {marks['set']}, запобіжник знято {marks['lifted']}, "
                      f"збережено попри позначку (П1 а) — {marks.get('kept', 0)}, не "
                      f"враховано: контури RP уздовж FH ближчі за поріг — {marks['not_applicable']}, бік контуру RP за "
                      f"подвоєнням не визначити (огляд О) — {marks.get('side_uncertain', 0)}, конфлікт із межею Ba "
                      f"(М4) — {marks['conflict']}.", ""]
    if cols:
        lines += _group_table(cfg, cols, "**Звичайні фантоми з Ar з апріорного**", PRIOR_GROUPS) + [""]
    if tcols:
        lines += _group_table(cfg, tcols, "**Цілеспрямовані групи (|ψ| 5–8°)**", PRIOR_GROUPS) + [""]
    if cols:
        lines += _side_table(cfg, cols, "**Бік і RMS — звичайні фантоми з Ar з апріорного**", PRIOR_GROUPS) + [""]
    if tcols:
        lines += _side_table(cfg, tcols, "**Бік і RMS — цілеспрямовані групи**", PRIOR_GROUPS) + [""]
    pcols = [vid for vid in PULL_VARIANTS if vid in results and results[vid].get("pull")]
    if pcols:
        lines += ["**Нетипова анатомія: чи тягне до норми** (М2: «z не підтягується до норми»). Клітинка — похибка "
                  "зі знаком у бік значення при типовому положенні Ar (+ — підтягнуто до норми) ± SE, °; у дужках — "
                  "те саме в SD норми · кількість фантомів; «значення» — детермінований вивід (від applies_to не "
                  "залежить), «центр інтервалу» — середина 95 % інтервалу Монте-Карло; спершу всі фантоми з показаним "
                  "Ar, потім лише з одним контуром Ar.", "",
                  "| Вимір | " + " | ".join(pcols) + " |", "| --- | " + " | ".join("---" for _ in pcols) + " |"]
        for key, tag in (("pull", "усі"), ("pull_single", "один контур")):
            for what, mk, sk, nk in (("значення", "mean", "se", "n"), ("центр інтервалу", "mean_ci_centre",
                                                                       "se_ci_centre", "n_ci")):
                for mid in AR_MEASURES:
                    cells = []
                    for vid in pcols:
                        d = (results[vid].get(key) or {}).get(mid)
                        if not d or d.get(mk) is None:
                            cells.append("—")
                            continue
                        z_ = f" ({_num(d['mean_z'], 2)})" if (mk == "mean" and d.get("mean_z") is not None) else ""
                        b = f"{_num(d[mk], 2)} ± {_num(d[sk] or 0.0, 2)}{z_} · {d[nk]}"
                        if d.get(sk) and abs(d[mk]) > 3.0 * d[sk]:
                            b = f"**{b}**"
                        cells.append(b)
                    lines.append(f"| {cfg.measurements[mid].name_uk} — {tag}, {what} | " + " | ".join(cells) + " |")
    lines += [""] + _calibration_lines(results) + [""] + _display_lines(results) + [""] + _zsens_lines(cfg, results)
    lines += [""] + _journal_lines(results)
    lines += [""] + _o3_lines(cfg, results)
    return "\n".join(lines).rstrip() + "\n"


O3_VARIANTS = ("42", "56", "61", "62", "63", "54", "57", "64")
O3_GROUPS = ["ar_single_share_le_5", "old_rule_hidden", "far_side_beyond_ba", "ar_marked_share_le_5",
             "ar_marked_share_gt_5", "psi_est_ge_5", "psi_est_ge_5_share_le_5", "psi_est_ge_5_share_gt_5"]


def _o3_lines(cfg, results: dict) -> list:
    """О3: where the bias «the found Ar far from Ba» comes from — the curvature, h, the asymmetry; the marked; the
    whole population grouped by the estimated ψ — in one table."""
    cols = [(f"{vid} ({results[vid]['n']})", results[vid]) for vid in O3_VARIANTS
            if vid in results and results[vid].get("by_group")]
    if not cols:
        return []
    lines = _group_table(cfg, cols, "**О3: звідки зміщення, коли знайдений Ar далеко від Ba** (запобіжник знято "
                         "апріорним): 42 — |ψ| 5–8° як вирішено, 56 — прямі контури, 61 — h Ar фантома рівно середнє "
                         "модуля, 62 — без природної асиметрії, 63 — без обох; 54 / 57 — бік позначено (викривлені / "
                         "прямі контури; групи позначених — за часткою вибірок, яку модуль мав би без позначки); 64 — "
                         "уся сукупність з одним контуром Ar, групи за ОЦІНЕНОЮ ψ, як її судить запобіжник.", O3_GROUPS)
    # the same groups: the error of the centre of the 95 % interval instead of the value (the value is the point
    # estimates', the interval — the draws'; where they part, the bias is the point estimate's, not the interval's)
    rows = []
    for g_ in O3_GROUPS:
        for mid in AR_MEASURES:
            cells = []
            for _, res in cols:
                d = ((res.get("by_group") or {}).get(g_) or {}).get("per_measure", {}).get(mid)
                cells.append(_num(d["mean_error"] + d["mean_center_offset"], 2)
                             if d and d.get("mean_center_offset") is not None else "—")
            if any(c_ != "—" for c_ in cells):
                rows.append(f"| {g_} | {cfg.measurements[mid].name_uk} | " + " | ".join(cells) + " |")
    if rows:
        lines += ["", "Ті самі групи: похибка центру 95 % інтервалу Монте-Карло (°), а не значення. Значення — за точковими "
                  "оцінками, інтервал — за вибірками; де вони розходяться, зміщене значення, а не інтервал.", "",
                  "| Група | Вимір | " + " | ".join(c_[0] for c_ in cols) + " |",
                  "| --- | --- | " + " | ".join("---" for _ in cols) + " |"] + rows
    return lines


def _display_lines(results: dict) -> list:
    """О2 (в): of the single contours of Ar whose side was chosen — shown with one value, or with the other side's
    values too — and the wrong side among each."""
    vids = [v_ for v_ in DISPLAY_VARIANTS if (results.get(v_) or {}).get("side_display")]
    if not vids:
        return []
    lines = ["**Одне значення чи й інший бік (О2 в).** Фантоми з одним контуром Ar, де бік вибрано: показано одне "
             "значення — кількість (хибний бік у скількох), з ним і значення іншого боку — так само. За правилом Н5 "
             "одне значення — коли P(іншого боку) < 2,5 %; за О2 (в) інший бік показано завжди, коли бік вибрало "
             "апріорне, тож одне значення лишається там, де бік визначила геометрія (інший бік неможливий) чи "
             "позначка. «Хибний» — середина вибраного кандидата далі від справжньої, ніж другого. Для позначеного "
             "боку при малій ψ це здебільшого напрямок зсуву, а не бік: природна асиметрія Ar і шум точок там "
             "переважають передбачене подвоєння, і кандидати близькі; зрідка — позначка, віднесена не до того з двох "
             "поставлених контурів RP (тепер ця імовірність — у P(іншого) позначки, огляд О2).", "",
             "| Показано | " + " | ".join(vids) + " |", "| --- | " + " | ".join("---" for _ in vids) + " |"]
    for key, tag in (("one_value_model", "одне значення — бік визначила модель"),
                     ("one_value_marked", "одне значення — позначка Л6"), ("two_values", "з іншим боком")):
        cells = [(f"{results[v_]['side_display'][key]['n']} ({results[v_]['side_display'][key]['wrong']})"
                  if key in results[v_]["side_display"] else "—") for v_ in vids]
        lines.append(f"| {tag} | " + " | ".join(cells) + " |")
    return lines


def _journal_lines(results: dict) -> list:
    """О2 (а): the journal of the prior on the marked phantoms, summed up by the clinician's rule."""
    vids = [v_ for v_ in JOURNAL_VARIANTS if (results.get(v_) or {}).get("prior_journal")]
    if not vids:
        return []
    verdict_uk = {"passed": "пройдено", "failed": "**не пройдено**", "collecting": "ще збирається"}
    lines = ["**Журнал апріорного на позначених фантомах (О2 а).** Позначка фантома правильна, тож «хибно» — апріорне без "
             "позначки взяло б не той бік; але бік непевної позначки (П2 б: у виводі її не враховано, у журнал — з боком "
             "за знаком зсуву) може бути й хибним — тоді «хибно» рахується помилка самої позначки. Записів — фантомів з "
             "позначкою, що дала запис (позначка на контурах RP, ближчих за поріг уздовж FH, чи в конфлікті з Ba "
             "запису не дає; у дужках — з непевною, П2; з урахованою позначкою, але Ar приховано запобіжником, П1 а); "
             "показано б — Ar "
             "показано б без позначки (за |ψ| ≥ 5° запобіжник сховав би); вибрало апріорне — обидва боки можливі; "
             "впевнені — без позначки показувалося б одне значення (P(іншого) < 2,5 %). Правило лікаря: перші 100 "
             "впевнених, ≥ 6 хибних — апріорне не відповідає пацієнтам.", "",
             "| Варіант | Записів (непевна позначка; приховано з позначкою) | Показано б | Вибрало апріорне (хибно) | "
             "Впевнених (хибно; частка) | З непевною позначкою: впевнених (хибно) | Правило: оцінено, хибно — висновок |",
             "| --- | --- | --- | --- | --- | --- | --- |"]
    for v_ in vids:
        j = results[v_]["prior_journal"]
        r_ = j["rule"]
        un_ = j.get("uncertain_marks") or {}
        share = f"{_num(100.0 * j['confident_wrong'] / j['confident'], 1)} %" if j["confident"] else "—"
        lines.append(f"| {v_} | {j['records']} ({un_.get('records', '—')}; {j.get('hidden_with_mark', '—')}) | "
                     f"{j['shown_without_mark']} | {j['prior_chose']} ({j['prior_chose_wrong']}) | {j['confident']} "
                     f"({j['confident_wrong']}; {share}) | {un_.get('confident', '—')} ({un_.get('confident_wrong', '—')})"
                     f" | {r_['evaluated']}, {r_['wrong']} — {verdict_uk.get(r_['verdict'], r_['verdict'])} |")
    return lines


def _calibration_lines(results: dict) -> list:
    """Н5: is the probability of the side chosen with the prior calibrated — per bin of that probability the mean
    probability against the share of the true side, in the variants with the prior (the right one and wrong ones)."""
    vids = [v_ for v_ in CALIB_VARIANTS if (results.get(v_) or {}).get("side_calibration")]
    if not vids:
        return []
    lines = ["**Каліброваність імовірності боку з апріорним (Н5).** Фантоми з одним контуром Ar, де бік вибрано й "
             "справжній відомий, розбито за імовірністю вибраного боку — тією, за якою діє правило (за Монте-Карло, "
             "коли він рахувався); клітинка — середня імовірність / частка справжнього боку ± SE · кількість. "
             "Відкалібровано, коли вони збігаються в межах SE.", "",
             "| Імовірність | " + " | ".join(vids) + " |", "| --- | " + " | ".join("---" for _ in vids) + " |"]
    for i, (lo, hi) in enumerate(CALIB_BINS):
        cells = []
        for v_ in vids:
            b = results[v_]["side_calibration"]["rule"][i]
            cells.append("—" if not b.get("n") else
                         f"{_num(b['mean_p'], 3)} / {_num(b['share_true'], 3)} ± {_num(b['se'], 3)} · {b['n']}")
        lines.append(f"| {_num(lo, 3)}–{_num(min(hi, 1.0), 3)} | " + " | ".join(cells) + " |")
    return lines


def _zsens_lines(cfg, results: dict) -> list:
    """Н4: the sensitivity to an atypical Ar — of the phantoms whose true value has |z| > 2, the share where |z| > 2 is
    found, model with the prior against К1 with the uniform prior on the same phantoms."""
    vids = [v_ for v_ in ZSENS_VARIANTS if (results.get(v_) or {}).get("z_sensitivity")]
    if not vids:
        return []
    lines = ["**Чутливість до нетипового Ar (Н4).** Ar на ±2 SD; клітинка — серед фантомів, де справжнє значення має "
             "|z| > 2, частка, де модуль знаходить |z| > 2 (чутливість) · серед решти — частка хибних |z| > 2 · "
             "кількість фантомів зі справжнім |z| > 2; спершу всі фантоми з показаним вимірюванням, потім лише з "
             "одним контуром Ar. 38/39 — рівномірне й К1, 36/37 — модель з апріорним, 40/41 — повний Байєс.", "",
             "| Вимір | " + " | ".join(vids) + " |", "| --- | " + " | ".join("---" for _ in vids) + " |"]
    for tag, tag_uk in (("all", "усі"), ("single", "один контур")):
        for mid in AR_MEASURES:
            cells = []
            for v_ in vids:
                d = ((results[v_]["z_sensitivity"] or {}).get(mid) or {}).get(tag) or {}
                if d.get("sensitivity") is None:
                    cells.append("—")
                    continue
                cells.append(f"{_pct(d['sensitivity'])} · {_pct(d['false_alarm'] or 0.0)} · {d['n_true_outside']}")
            lines.append(f"| {cfg.measurements[mid].name_uk} — {tag_uk} | " + " | ".join(cells) + " |")
    return lines


def regime_markdown(results: dict) -> str:
    """Coverage by what the module had to estimate the rotation from (И4), and the share of phantoms in each."""
    names = list(results)
    lines = ["### За режимом ротації (з чого її оцінено)", "",
             "Клітинка — покриття всіх інтервалів у фантомах цього режиму · частка фантомів. «Без пар» — ротацію не "
             "оцінено; за И4 (б) виміри з двобічними точками з одним контуром тоді без інтервалу, тож їх тут немає.", "",
             "| Режим | " + " | ".join(names) + " |", "| --- | " + " | ".join("---" for _ in names) + " |"]
    for reg in REGIME_ORDER:
        cells = []
        for nm in names:
            d = (results[nm].get("by_regime") or {}).get(reg)
            if not d or not d["n_cases"]:
                cells.append("—")
                continue
            cov = _pct(d["pooled"]) if d["pooled"] is not None else "—"
            cells.append(f"{cov} · {_pct(d['share'])}")
        lines.append(f"| {reg} | " + " | ".join(cells) + " |")
    cells = []
    for nm in names:
        rr = results[nm].get("by_regime") or {}
        w = sum(d["withheld"] for d in rr.values())
        tot = w + sum(d["intervals"] for d in rr.values())
        cells.append(_pct(w / tot) if tot else "—")
    lines.append("| вимірів без інтервалу («ротацію не оцінено») | " + " | ".join(cells) + " |")
    cells = [_pct(results[nm]["coincident_share"]) if results[nm].get("coincident_share") is not None else "—"
             for nm in names]
    lines.append("| фантомів з «контури збігаються» | " + " | ".join(cells) + " |")
    return "\n".join(lines)


def bias_markdown(cfg, bias: dict) -> str:
    """И1: per measure — coverage, the mean error of the value (bias) with its SE, the spread of the errors against
    the spread the interval assumes, and the mean width of the 95 % interval."""
    r, meta = bias["result"], bias["meta"]
    lines = [f"### Зміщення й ширина: {meta['n']} фантомів, варіант {bias['id']} ({bias['label']})", "",
             "Похибка — значення модуля мінус справжнє. Зміщення — середня похибка ± SE (жирним — понад 3 SE); "
             "SD похибки — розкид похибок навколо середньої; SD інтервалу — середньоквадратична SD Монте-Карло; "
             "відношення > 1 — інтервали завузькі, < 1 — заширокі. Зміщення / SD — у частках SD інтервалу: 0,25 знижує "
             "покриття правильного за шириною інтервалу до ≈ 94 %, 0,4 — до ≈ 93 %.", "",
             "| Вимір | n | покриття | зміщення ± SE | зміщення / SD | SD похибки | SD інтервалу | відношення | "
             "ширина 95 % |",
             "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    unit_uk = {"deg": "°", "mm": "мм", "ratio": ""}
    mids = [m for m in cfg.report_measurements("mvp") if m in r["per_measure"]]
    for mid in mids:
        v = r["per_measure"][mid]
        u = unit_uk.get(cfg.measurements[mid].unit, "")
        mark = "" if 0.93 <= v["coverage"] <= 0.97 else (" ↓" if v["coverage"] < 0.93 else " ↑")
        nd = 3 if cfg.measurements[mid].unit == "ratio" else 2
        b = f"{_num(v['mean_error'], nd)} ± {_num(v['se_mean_error'] or 0.0, nd)}"
        if v["se_mean_error"] and abs(v["mean_error"]) > 3.0 * v["se_mean_error"]:
            b = f"**{b}**"
        rel = v["mean_error"] / v["rms_sd"] if v["rms_sd"] > 0 else float("nan")
        ratio = (v["sd_error"] / v["rms_sd"]) if (v["sd_error"] and v["rms_sd"] > 0) else float("nan")
        name = cfg.measurements[mid].name_uk
        name = name if not u or name.endswith(f", {u}") else f"{name}, {u}"   # «U1–NA, мм» already has its unit
        lines.append(f"| {name} | {v['n']} | {_pct(v['coverage'])}{mark} "
                     f"| {b} | {_num(rel, 2)} | {_num(v['sd_error'] or 0.0, nd)} | {_num(v['rms_sd'], nd)} | "
                     f"{_num(ratio, 2)} | {_num(v['mean_width'], nd)} |")
    return "\n".join(lines)


def markdown(cfg, results: dict, target=(0.93, 0.97), labels: dict | None = None) -> str:
    """Table: coverage per measure for every variant (columns by id, the legend under the table)."""
    names = list(results)
    lo, hi = target
    lines = ["| Вимір | " + " | ".join(names) + " |", "| --- | " + " | ".join("---" for _ in names) + " |"]
    mids = [m for m in cfg.report_measurements("mvp") if any(m in r["per_measure"] for r in results.values())]
    for mid in mids:
        cells = []
        for nm in names:
            v = results[nm]["per_measure"].get(mid)
            if v is None:
                cells.append("—")
                continue
            mark = "" if lo <= v["coverage"] <= hi else (" ↓" if v["coverage"] < lo else " ↑")
            cells.append(f"{_pct(v['coverage'])}{mark}")
        lines.append(f"| {cfg.measurements[mid].name_uk} | " + " | ".join(cells) + " |")
    lines.append("| **Усі виміри разом** | " + " | ".join(f"**{_pct(results[nm]['pooled'])}**" for nm in names) + " |")
    for b in ("0–3°", "3–5°", "5–8°"):
        # a band without phantoms (the targeted risk group is all 5–8°) is «—», not 0 %
        lines.append(f"| ротація {b} | " + " | ".join(
            "—" if results[nm]['by_rotation'][b]['pooled'] is None else _pct(results[nm]['by_rotation'][b]['pooled'])
            for nm in names) + " |")
    outside = [sum(1 for v in results[nm]["per_measure"].values() if not lo <= v["coverage"] <= hi) for nm in names]
    lines.append("| вимірів поза 93–97 % | " + " | ".join(str(x) for x in outside) + " |")
    if labels:
        lines += [""] + [f"- **{nm}** — {labels[nm]}" for nm in names if nm in labels]
    return "\n".join(lines)


# ------------------------------------------------------------------------- Л5: the device prior of g on phantoms
def _other_device_g(g) -> tuple:
    """The «other» device of the check: g mirrored (1 − g); for (1, 1) — (0, 1), since g = (0, 0) doubles nothing."""
    g2 = (1.0 - float(g[0]), 1.0 - float(g[1]))
    return (0.0, 1.0) if g2 == (0.0, 0.0) else g2


def device_prior_check(cfg, g=(0.3, 0.8), n_device: int = 30, n_test: int = 100, n_other: int = 40,
                       d_mm: float = 1500.0, sigma_mm: float = 0.5, samples: int = 1000, g_other=None) -> dict:
    """Л5 (етап 2, крок 3; docs/devices.md): the posterior of g of one device as the prior of its new images.
    ``n_device`` phantoms of one device (the same g and D, D known; two contours with probability 0.8) → the device
    file (device_prior.build); ``n_test`` new phantoms of that device (two contours with probability 0.5) measured
    without and with it; ``n_other`` phantoms of another device (``g_other``, by default g mirrored) measured with the
    same file under the same key — as if the device key had been bypassed.  Reported: the coverage of the 95 %
    intervals of all measurements (З1), the mean |ψ| error of the deterministic fit, the mean width of the |ψ| range
    of its plausible solutions (Δχ² < 4 — not an interval), how often the prior was used, the conflicts, the log10
    Bayes factors of the device against the uniform prior.  Seeds: 1000 + i, 5000 + i, 9000 + i."""
    import hashlib
    import json

    from . import device_prior as DP
    from .geometry.doubling import combine_g

    key = "0123456789abcdef"
    g = (float(g[0]), float(g[1]))
    g2 = tuple(float(x) for x in g_other) if g_other is not None else _other_device_g(g)

    def make(seed, g_, p_two, cid):
        ph = phantom(cfg, np.random.default_rng(seed), sigma_mm=sigma_mm, case_id=cid, p_two=p_two, device_g=g_,
                     device_d_mm=d_mm, d_in_input=True)
        ph.doc.update(version="1.1", study="ceph")
        ph.doc["image"]["device_key"] = key
        ph.doc["image"]["sha256"] = f"{seed:064x}"
        return ph

    def run(ph, dev=None):
        return measure_case(ph.doc, cfg, samples=samples, sigma_mm=sigma_mm, device_g=dev)

    def stats(outs, phs) -> dict:
        cov = n = 0
        perr, width = [], []
        for o, ph in zip(outs, phs):
            for mid, m in o["measurements"].items():
                u = m.get("uncertainty") or {}
                if m["value"] is None or ph.truth.get(mid) is None or u.get("status") != "ok":
                    continue
                n += 1
                cov += int(_covered(m["value"], ph.truth[mid], u["ci95"], m["kind"]))
            r = o["rotation"]
            if r.get("psi_deg") is not None:
                perr.append(abs(r["psi_deg"] - abs(ph.psi_deg)))
                if r.get("psi_range_deg"):
                    width.append(r["psi_range_deg"][1] - r["psi_range_deg"][0])
        return {"coverage": cov / n if n else None, "n_measurements": n,
                "psi_abs_error_deg": float(np.mean(perr)) if perr else None,
                "psi_range_width_deg": float(np.mean(width)) if width else None}

    def priors(outs) -> dict:
        gp = [o["rotation"].get("g_prior") or {} for o in outs]
        bf = np.array([x["log10_bayes_factor"] for x in gp if x.get("log10_bayes_factor") is not None], float)
        return {"prior_used": sum(bool(x.get("used")) for x in gp), "conflicts": sum(bool(x.get("conflict")) for x in gp),
                "log10_bayes_factor": None if not len(bf) else {
                    "median": float(np.median(bf)), "p10": float(np.percentile(bf, 10)),
                    "p90": float(np.percentile(bf, 90)), "share_below_minus_1": float(np.mean(bf < -1.0)),
                    "n": len(bf)}}

    dev_outs = [run(make(1000 + i, g, 0.8, f"DEV{i:05d}")) for i in range(n_device)]
    ests = [o["rotation"]["g_estimate"] for o in dev_outs if (o["rotation"].get("g_estimate") or {}).get("components")]
    res = combine_g(ests, d_device_mm=d_mm, d_known=True)
    dev = DP.build(dev_outs, d_mm, True)
    dev["_sha256"] = hashlib.sha256(json.dumps(dev, sort_keys=True).encode()).hexdigest()
    phs = [make(5000 + i, g, 0.5, f"TST{i:05d}") for i in range(n_test)]
    base, withp = [run(ph) for ph in phs], [run(ph, dev) for ph in phs]
    wphs = [make(9000 + i, g2, 0.5, f"WRG{i:05d}") for i in range(n_other)]
    wbase, wrong = [run(ph) for ph in wphs], [run(ph, dev) for ph in wphs]
    return {"g": list(g), "d_mm": float(d_mm), "sigma_mm": float(sigma_mm), "samples": int(samples),
            "n_device": n_device, "n_test": n_test, "n_other": n_other,
            "device": {"mode": res["value"], "ci95": res["ci95"], "n": res["n"]},
            "same": {"without": stats(base, phs), "with": stats(withp, phs), **priors(withp)},
            "other": {"g": list(g2), "without": stats(wbase, wphs), "with": stats(wrong, wphs), **priors(wrong)}}


# ------------------------------------------------------------------------ етап 2, крок 4: мітки олив на фантомах
def _measure_stats(outs, phs, keep=None) -> dict:
    """Coverage of the 95 % intervals of all measurements with a truth (З1) — the stats of device_prior_check;
    ``keep`` — only the cases whose flag is true."""
    cov = n = 0
    for k, (o, ph) in enumerate(zip(outs, phs)):
        if keep is not None and not keep[k]:
            continue
        for mid, m in o["measurements"].items():
            u = m.get("uncertainty") or {}
            if m["value"] is None or ph.truth.get(mid) is None or u.get("status") != "ok":
                continue
            n += 1
            cov += int(_covered(m["value"], ph.truth[mid], u["ci95"], m["kind"]))
    return {"coverage": cov / n if n else None, "n_measurements": n}


def _width_ratio(outs_a, outs_b, keep) -> float | None:
    """Mean ratio of the 95 % interval widths, case by case and measurement by measurement: ``outs_a`` / ``outs_b``
    (the same phantoms), over the cases whose ``keep`` is true."""
    r = []
    for k, (a, b) in enumerate(zip(outs_a, outs_b)):
        if not keep[k]:
            continue
        for mid, m in a["measurements"].items():
            ua, ub = m.get("uncertainty") or {}, (b["measurements"].get(mid) or {}).get("uncertainty") or {}
            if ua.get("status") != "ok" or ub.get("status") != "ok":
                continue
            wa, wb = ua["ci95"][1] - ua["ci95"][0], ub["ci95"][1] - ub["ci95"][0]
            if wb > 0:
                r.append(wa / wb)
    return float(np.mean(r)) if r else None


def _rotation_compare(o_er, o_po, phs, dc) -> dict:
    """Р15 (the doctor's estimate: the ray's error mostly goes into the fitted rotation, ω′ = ω − g⊙δ / D — about
    0.04° per mm of the ray at g = 1): the same phantoms measured with the marks' ray (``o_er``) and with Po + offset
    (``o_po``), over the phantoms whose rotation both estimate — the absolute error of the reported |ψ| and |φ| (the
    module reports magnitudes) each way (mean, 95th percentile), how far apart the two reports are, the same per mm of
    the rays' difference along that image axis (``dc``: marks − Po + offset, module mm; only where the marks gave a ray
    and the difference is ≥ 2 mm), and on how many phantoms the level of the rotation (К2) differs.  ψ is paired with
    the image x and φ with y; the module's ω lives in the FH frame, so the pairing leaks ≈ sin α between the axes, and
    Po + offset here is the check's own (as the module would take it) — both negligible for a summary."""
    e_er = {"psi": [], "phi": []}
    e_po = {"psi": [], "phi": []}
    apart = {"psi": [], "phi": []}
    per_mm = {"psi": [], "phi": []}
    n = levels = 0
    for o_a, o_b, ph, d in zip(o_er, o_po, phs, dc):
        ra, rb = o_a["rotation"], o_b["rotation"]
        if ra.get("status") != "ok" or rb.get("status") != "ok":
            continue
        n += 1
        levels += int(ra.get("level") != rb.get("level"))
        for k, (name, true) in enumerate((("psi", ph.psi_deg), ("phi", ph.phi_deg))):
            a_, b_ = ra.get(f"{name}_deg"), rb.get(f"{name}_deg")
            if a_ is None or b_ is None:
                continue
            e_er[name].append(abs(a_ - abs(true)))
            e_po[name].append(abs(b_ - abs(true)))
            apart[name].append(abs(a_ - b_))
            if d is not None and abs(float(d[k])) >= 2.0:
                per_mm[name].append(abs(a_ - b_) / abs(float(d[k])))

    def s(x):
        return None if not x else {"mean": float(np.mean(x)), "p95": float(np.percentile(x, 95)), "n": len(x)}

    def m(x):
        return None if not x else {"median": float(np.median(x)), "p95": float(np.percentile(x, 95)), "n": len(x)}
    return {"n": n, "levels_differ": levels,
            **{f"{nm}_abs_error_deg": {"ear_rods": s(e_er[nm]), "po_offset": s(e_po[nm])} for nm in ("psi", "phi")},
            **{f"{nm}_apart_deg": s(apart[nm]) for nm in ("psi", "phi")},
            **{f"{nm}_apart_deg_per_mm": m(per_mm[nm]) for nm in ("psi", "phi")}}


def _device_series(outs, truth: float, sizes=(10, 20)) -> dict:
    """Р14 for the device: consecutive series of ``size`` results pooled as ``dentalceph device-aspect`` does — how
    many series find the ratio balls / known stably ≠ 1, its mean, the mean half-width of the 95 % interval
    (relative) and how many intervals hold ``truth``."""
    from .device_aspect import pool

    res = {"truth": float(truth)}
    for size in sizes:
        rows = [pool(outs[s0:s0 + size]) for s0 in range(0, len(outs) - size + 1, size)]
        rows = [r for r in rows if r["ci95"] is not None]
        res[str(size)] = {
            "series": len(rows), "images_mean": float(np.mean([r["images"] for r in rows])) if rows else None,
            "differs": int(sum(bool(r["differs"]) for r in rows)),
            "ratio_mean": float(np.mean([r["ratio"] for r in rows])) if rows else None,
            "ci95_half_width_rel_mean": float(np.mean([(r["ci95"][1] - r["ci95"][0]) / 2.0 / r["ratio"]
                                                       for r in rows])) if rows else None,
            "ci95_covers_truth": int(sum(r["ci95"][0] <= truth <= r["ci95"][1] for r in rows))}
    return res


def ear_rods_check(cfg, n: int = 100, offset_sd_mm: float = 0.0, shape: str = "ball", n_points: int = 8,
                   edge_sd_px: float = 0.7, ball_mm: float = 6.0, samples: int = 1000, sigma_mm: float = 0.5,
                   aspect_range=(0.96, 1.04), seed: int = 0, ring_mm: float = 10.0,
                   tag_error_rel: float | None = None, tilt_sd_deg: float = 0.0) -> dict:
    """Етап 2, крок 4 (docs/ear_rods.md): the ear-rod marks on phantoms against the stand-ins of stage 1.

    ray — ``n`` phantoms with a ruler scale and two marks (the device's central ray ``offset_sd_mm`` off its rod axis
    per axis, the head on the rods — ``phantom``; the rod axis tilted about its middle by ``tilt_sd_deg``; g and D of
    each phantom drawn as usual): the central ray from the marks against Po + offset (Ж2) — the share of
    phantoms where the marks give the ray, its error (mm) and the coverage of its 95 % ellipse, the coverage of the
    95 % intervals of all measurements with and without the marks, and the reported rotation both ways (Р15:
    ``_rotation_compare``).
    aspect — ``n`` phantoms without any scale (Ж5) on a pixel grid stretched by A ~ U(aspect_range) (rows over
    columns): the pixel aspect from the balls against 1 : 1 with the uniform range — the share where the balls give it,
    its error and coverage, and the coverage of all measurements (angles and ratios) with and without the marks.
    tags (Р14; only with ``tag_error_rel``) — ``n`` phantoms without a scale whose tags give 1 : 1 while the grid is
    stretched by 1 + ``tag_error_rel``: how often the balls flag it, and the coverage of all measurements with the
    interval between the tags and the balls (geometry ``ear_rods.aspect_disagreement_interval: between``) against the
    tags alone (``none``); and the same phantoms with right tags — the false alarms and what they cost.  On the
    flagged images alone (``flagged_images``): the coverage both ways and the mean ratio of the 95 % interval widths,
    between to tags alone; and for the device (``device``): consecutive series of 10 and 20 of these images pooled as
    ``dentalceph device-aspect`` does.
    Seeds ``seed`` + i (ray), ``seed`` + 50000 + i (aspect), ``seed`` + 90000 + i (tags).  The sizes are the phantom's,
    not clinical facts."""
    from . import ear_rods as ER

    kw = {"shape": shape, "n_points": n_points, "edge_sd_px": edge_sd_px, "ball_mm": ball_mm,
          "offset_sd_mm": offset_sd_mm, "ring_mm": ring_mm, "tilt_sd_deg": tilt_sd_deg}
    off = np.asarray(cfg.geometry["central_ray"]["offset_mm"], float)
    sd_off = np.asarray(cfg.geometry["central_ray"]["sigma_mm"], float)

    def without(doc):
        d = copy.deepcopy(doc)
        d.pop("ear_rods", None)
        return d

    used, err_er, cov_er, err_po, cov_po, src = 0, [], [], [], [], {}
    gw_er, gw_po, by_src, by_axis = [], [], {}, {}
    phs, o_er, o_po, dc = [], [], [], []
    for i in range(n):
        ph = phantom(cfg, np.random.default_rng(seed + i), sigma_mm=sigma_mm, case_id=f"ERC{i:05d}", ear_rods=kw)
        frame, _ = frame_from_input(ph.doc, cfg)
        truth = frame.to_model(np.asarray(ph.ear_rods["center_px"], float))
        er = ER.analyse(ph.doc, cfg)
        src[er["central_ray_source"] or "none"] = src.get(er["central_ray_source"] or "none", 0) + 1
        gv = np.asarray(ph.g, float)
        if er["central_ray_px"] is not None:
            used += 1
            c = frame.to_model(np.asarray(er["central_ray_px"], float))
            cv = ER.model_cov(frame, er["central_ray_cov_px"])
            d = c - truth
            err_er.append(float(np.linalg.norm(d)))
            cov_er.append(float(d @ np.linalg.solve(cv, d)) <= ER.CHI2_2_95)
            # what of the error reaches the doubling 2h·g⊙(r)/D: g⊙Δc (an axis with g ≈ 0 does not matter)
            gw_er.append(float(np.linalg.norm(gv * d)))
            key = "/".join(str(x) for x in er["central_ray_axes"])
            b_ = by_src.setdefault(key, {"n": 0, "err": [], "cov": []})
            b_["n"] += 1
            b_["err"].append(float(np.linalg.norm(d)))
            b_["cov"].append(bool(cov_er[-1]))
            # per image axis (what a linear function of the ray — the doubling — sees): |Δ| ≤ 1.96 σ of that axis
            for k, how in enumerate(er["central_ray_axes"]):
                a_ = by_axis.setdefault(how, {"n": 0, "cov": [], "err": []})
                a_["n"] += 1
                a_["cov"].append(abs(float(d[k])) <= ER.Z975 * math.sqrt(float(cv[k, k])))
                a_["err"].append(float(d[k]))
        # Po + offset (Ж2), as the module would take it: the noisy Po of the file, the FH of the file
        o = measure_case(without(ph.doc), cfg, samples=samples, sigma_mm=sigma_mm)
        alpha = float(o["orientation"]["horizontal_inclination_deg"] or 0.0)
        po = frame.to_model(np.asarray(ph.doc["landmarks"]["Po"]["px"], float))
        rot = np.array([[math.cos(math.radians(alpha)), -math.sin(math.radians(alpha))],
                        [math.sin(math.radians(alpha)), math.cos(math.radians(alpha))]])
        cpo = po + rot @ off
        cvp = rot @ np.diag(sd_off ** 2) @ rot.T + sigma_mm ** 2 * np.eye(2)    # + the noise of Po itself
        d = cpo - truth
        err_po.append(float(np.linalg.norm(d)))
        cov_po.append(float(d @ np.linalg.solve(cvp, d)) <= ER.CHI2_2_95)
        if er["central_ray_px"] is not None:
            gw_po.append(float(np.linalg.norm(gv * d)))
        dc.append(c - cpo if er["central_ray_px"] is not None else None)
        phs.append(ph)
        o_po.append(o)
        o_er.append(measure_case(ph.doc, cfg, samples=samples, sigma_mm=sigma_mm))
    def rms(x):
        return float(np.sqrt(np.mean(np.square(x)))) if len(x) else None

    ray = {"n": n, "offset_sd_mm": offset_sd_mm, "tilt_sd_deg": tilt_sd_deg, "used": used, "sources": src,
           "ear_rods": {"error_rms_mm": rms(err_er), "error_median_mm": float(np.median(err_er)) if err_er else None,
                        "g_weighted_error_rms_mm": rms(gw_er),
                        "ellipse95_coverage": float(np.mean(cov_er)) if cov_er else None,
                        "by_axes": {k: {"n": v["n"], "error_rms_mm": rms(v["err"]),
                                        "ellipse95_coverage": float(np.mean(v["cov"]))} for k, v in sorted(by_src.items())},
                        "per_axis": {k: {"n": v["n"], "error_rms_mm": rms(v["err"]),
                                         "interval95_coverage": float(np.mean(v["cov"]))}
                                     for k, v in sorted(by_axis.items())},
                        "measurements": _measure_stats(o_er, phs)},
           "po_offset": {"error_rms_mm": rms(err_po), "error_median_mm": float(np.median(err_po)),
                         "g_weighted_error_rms_mm_where_marks_used": rms(gw_po),
                         "ellipse95_coverage": float(np.mean(cov_po)),
                         "measurements": _measure_stats(o_po, phs)},
           "rotation": _rotation_compare(o_er, o_po, phs, dc)}
    # the pixel aspect without any scale (Ж5)
    a_used, a_err, a_cov, z_err, phs2, o_b, o_s = 0, [], [], [], [], [], []
    for i in range(n):
        rng = np.random.default_rng(seed + 50000 + i)
        a_true = float(rng.uniform(*aspect_range))
        ph = phantom(cfg, rng, sigma_mm=sigma_mm, case_id=f"ERA{i:05d}", ear_rods=kw, scale_class="none",
                     pixel_spacing_mm=(0.1 * a_true, 0.1))
        er = ER.analyse(ph.doc, cfg)
        if er["aspect_y_over_x"] is not None:
            a_used += 1
            e = math.log(er["aspect_y_over_x"]) - math.log(a_true)
            a_err.append(abs(e))
            a_cov.append(abs(e) <= ER.Z975 * er["aspect_sd_rel"])
        z_err.append(abs(math.log(a_true)))                          # the error of the 1 : 1 assumption
        phs2.append(ph)
        o_b.append(measure_case(ph.doc, cfg, samples=samples, sigma_mm=sigma_mm))
        o_s.append(measure_case(without(ph.doc), cfg, samples=samples, sigma_mm=sigma_mm))
    aspect = {"n": n, "range": list(aspect_range), "used": a_used,
              "balls": {"error_rms_rel": float(np.sqrt(np.mean(np.square(a_err)))) if a_err else None,
                        "coverage95": float(np.mean(a_cov)) if a_cov else None,
                        "measurements": _measure_stats(o_b, phs2)},
              "square": {"error_rms_rel": float(np.sqrt(np.mean(np.square(z_err)))),
                         "measurements": _measure_stats(o_s, phs2)}}
    tags = None
    if tag_error_rel is not None:
        cfg_none = copy.deepcopy(cfg)
        cfg_none.geometry.setdefault("ear_rods", {})["aspect_disagreement_interval"] = "none"
        o_w, o_n, o_r, o_rn, phs3, k_w, k_r = [], [], [], [], [], [], []
        for i in range(n):
            a_true = 1.0 + float(tag_error_rel)
            ph = phantom(cfg, np.random.default_rng(seed + 90000 + i), sigma_mm=sigma_mm, case_id=f"ERT{i:05d}",
                         ear_rods=kw, scale_class="none", pixel_spacing_mm=(0.1 * a_true, 0.1))
            wrong, right = copy.deepcopy(ph.doc), copy.deepcopy(ph.doc)
            wrong["image"].update(pixel_aspect_y_over_x=1.0, pixel_aspect_source="pixel_aspect_ratio_tag")
            right["image"].update(pixel_aspect_y_over_x=a_true, pixel_aspect_source="pixel_aspect_ratio_tag")
            phs3.append(ph)
            o_w.append(measure_case(wrong, cfg, samples=samples, sigma_mm=sigma_mm))
            o_n.append(measure_case(wrong, cfg_none, samples=samples, sigma_mm=sigma_mm))
            o_r.append(measure_case(right, cfg, samples=samples, sigma_mm=sigma_mm))
            k_w.append("ear_rod_aspect_disagrees" in o_w[-1]["flags"])
            k_r.append("ear_rod_aspect_disagrees" in o_r[-1]["flags"])
            # the false alarms only: what the interval between costs where the tags were right
            o_rn.append(measure_case(right, cfg_none, samples=samples, sigma_mm=sigma_mm) if k_r[-1] else o_r[-1])

        def flagged(o_between, o_tags, keep):
            return {"between": _measure_stats(o_between, phs3, keep), "tags_only": _measure_stats(o_tags, phs3, keep),
                    "width_ratio_between_to_tags_only": _width_ratio(o_between, o_tags, keep)}
        tags = {"n": n, "tag_error_rel": float(tag_error_rel),
                "wrong_tags": {"flagged": int(sum(k_w)), "measurements_between": _measure_stats(o_w, phs3),
                               "measurements_tags_only": _measure_stats(o_n, phs3),
                               "flagged_images": flagged(o_w, o_n, k_w),
                               "device": _device_series(o_w, 1.0 + float(tag_error_rel))},
                "right_tags": {"flagged": int(sum(k_r)), "measurements": _measure_stats(o_r, phs3),
                               "flagged_images": flagged(o_r, o_rn, k_r), "device": _device_series(o_r, 1.0)}}
    return {"ray": ray, "aspect": aspect, "tags": tags,
            "settings": {"shape": shape, "ring_mm": ring_mm if shape == "ring_ball" else None, "n_points": n_points,
                         "edge_sd_px": edge_sd_px, "ball_mm": ball_mm, "tag_error_rel": tag_error_rel,
                         "offset_sd_mm": offset_sd_mm, "tilt_sd_deg": tilt_sd_deg,
                         "samples": samples, "sigma_mm": sigma_mm, "seed": seed}}


def phantom_ruler(rng: np.random.Generator, k: int, sd: float, spacing_mm: float = 0.1, step_mm: float = 10.0,
                  aspect_range=(0.97, 1.03), shift_from: int | None = None, shift_mm: float = 0.0,
                  neighbour: int | None = None):
    """Р18, phantoms only: the clicks on ``k`` consecutive major ticks ``step_mm`` apart of a ruler at a random angle
    and place, on a grid of ``spacing_mm`` per column and a·``spacing_mm`` per row (a ~ U(``aspect_range``)), each
    click with noise N(0, ``sd``) per image coordinate.  ``shift_from`` — a skipped tick: the clicks from that tick on
    are ``shift_mm`` further along the ruler than their values say; ``neighbour`` — that tick clicked 1 mm off (the
    neighbouring millimetre tick, either way).  Returns (ticks [{px, mm}], a)."""
    a = float(rng.uniform(*aspect_range))
    th = float(rng.uniform(0.0, math.pi))
    d = np.array([math.cos(th), math.sin(th)])
    origin = rng.uniform(100.0, 400.0, 2)
    vals = np.arange(k) * step_mm
    place = vals.copy()
    if shift_from is not None:
        place[shift_from:] += shift_mm
    if neighbour is not None:
        place[neighbour] += float(rng.choice([-1.0, 1.0]))
    phys = origin * spacing_mm + np.outer(place, d)
    px = np.column_stack([phys[:, 0] / spacing_mm, phys[:, 1] / (a * spacing_mm)])
    px = px + rng.normal(0.0, sd, px.shape)
    return [{"px": [float(x), float(y)], "mm": float(v)} for (x, y), v in zip(px, vals)], a


def ruler_check(cfg, n: int = 2000, seed: int = 0, spacing_mm: float = 0.1, click_sd_px=(1.0, 1.5, 2.0),
                tick_counts=(2, 3, 4, 5, 6, 8, 11), step_mm: float = 10.0, aspect_range=(0.97, 1.03),
                level: float | None = None, click_sigma_px: float | None = None) -> dict:
    """Р18 (13.11; docs/annotator.md, «Лінійка: перевірка на фантомах»): the ruler's check and class on phantom rulers
    — the fit alone (``measure.ruler_fit``), no measurement.

    A ruler at a random angle and place on a pixel grid of ``spacing_mm`` per column and a·``spacing_mm`` per row (a ~
    U(``aspect_range``), known to the fit); its consecutive major ticks ``step_mm`` apart (n ∈ ``tick_counts``, the
    span (n − 1)·``step_mm``), each clicked with noise N(0, σ_true) per image coordinate, σ_true ∈ ``click_sd_px``
    (the check assumes σ of a click from uncertainty.yaml, ruler.click_sigma_px).  For every n and σ_true:
    correct — the share the check rejects (false rejection), the coverage of the 95 % interval of the step with the
    raw σ from the residuals (as before Р18), with it widened to Student's t, and with the σ the module uses (never
    below the click's), the share of class A, the median σ;
    skipped — one major tick skipped (the clicks from a random tick on are one step further than their values say):
    the share caught, how far the step is off where it is not (median and largest relative error) and the share of
    class A among the missed (None when none were missed); neighbour_mm — one tick clicked on the neighbouring
    millimetre tick: the same.  The rulers — ``phantom_ruler``.
    ``level`` / ``click_sigma_px`` — instead of the configuration's (to compare levels).  Phantoms only: none of these
    numbers is a clinical fact."""
    from .measure import RULER_CLASS_A_MIN_TICKS, ruler_fit, ruler_settings

    rs = ruler_settings(cfg)
    if level is not None:
        rs["level"] = float(level)
    if click_sigma_px is not None:
        rs["click_sigma_px"] = float(click_sigma_px)
    rng = np.random.default_rng(seed)
    z = 1.959964
    out = {"settings": {**rs, "n": n, "seed": seed, "spacing_mm": spacing_mm, "step_mm": step_mm,
                        "aspect_range": list(aspect_range)}, "rows": []}

    def make(k, sd, shift_from=None, shift_mm=0.0, neighbour=None):
        ticks, a = phantom_ruler(rng, k, sd, spacing_mm, step_mm, aspect_range, shift_from, shift_mm, neighbour)
        f = ruler_fit(ticks, a, rs["click_sigma_px"], rs["level"])
        return f, f["spacing_mm"][1] / spacing_mm - 1.0

    def cls_a(f):
        return (f["n_ticks"] >= RULER_CLASS_A_MIN_TICKS and f["check"]["status"] == "passed"
                and f["sigma_rel"] <= rs["sigma_b"])

    def _share_class_a(fits):
        """Of the rulers the check missed — the share that is class A (None when it missed none)."""
        missed = [cls_a(f) for f, _ in fits if f["check"]["status"] != "failed"]
        return float(np.mean(missed)) if missed else None

    for k in tick_counts:
        for sd in click_sd_px:
            fits = [make(k, sd) for _ in range(n)]
            row = {"ticks": k, "span_mm": (k - 1) * step_mm, "click_sd_px": sd}
            err = np.array([abs(e) for _, e in fits])
            sig = np.array([f["sigma_rel"] for f, _ in fits])
            row["coverage_used"] = float(np.mean(err <= z * sig))
            row["sigma_rel_median"] = float(np.median(sig))
            row["class_a"] = float(np.mean([cls_a(f) for f, _ in fits]))
            if k >= 3:
                row["false_rejection"] = float(np.mean([f["check"]["status"] == "failed" for f, _ in fits]))
                raw = np.array([f["sigma_rel_fit"] for f, _ in fits])
                wid = np.array([f["sigma_rel_fit_t"] for f, _ in fits])
                row["coverage_raw"] = float(np.mean(err <= z * raw))
                row["coverage_t"] = float(np.mean(err <= z * wid))
                sk = [make(k, sd, shift_from=int(rng.integers(1, k)), shift_mm=step_mm) for _ in range(n)]
                miss = [abs(e) for f, e in sk if f["check"]["status"] != "failed"]
                row["skipped_caught"] = 1.0 - len(miss) / n
                row["skipped_missed_err_median"] = float(np.median(miss)) if miss else None
                row["skipped_missed_err_max"] = float(np.max(miss)) if miss else None
                row["skipped_missed_class_a"] = _share_class_a(sk)
                nb = [make(k, sd, neighbour=int(rng.integers(0, k))) for _ in range(n)]
                miss = [abs(e) for f, e in nb if f["check"]["status"] != "failed"]
                row["neighbour_caught"] = 1.0 - len(miss) / n
                row["neighbour_missed_err_median"] = float(np.median(miss)) if miss else None
                row["neighbour_missed_err_max"] = float(np.max(miss)) if miss else None
                row["neighbour_missed_class_a"] = _share_class_a(nb)
            out["rows"].append(row)
    return out


# ------------------------------------------------------------------------- аудит 17.11, P1-01: один контур без σ точок
SINGLE_CONTOUR_GROUPS = (("Ar", ("Ar",)), ("Go, MT, RP", ("Go", "MT", "RP")), ("Po, Or, Co", ("Po", "Or", "Co")),
                         ("U6, L6, премоляри", ("U6", "L6", "UPM", "LPM")))


def single_contour_check(cfg, n: int = 1000, seed: int = 0, noise_mm=(0.0, 0.5), p_two: float = 0.5,
                         rot_max_deg: float = 8.0, asym_model: str = "uniform") -> dict:
    """Аудит 17.11, P1-01 (РЛ-2 а): the measures that rest on a one-contour bilateral point, measured WITHOUT σ of the
    points (the default until stage 3) — against the truth of the same 3D phantoms the coverage check uses.

    For every noise of the phantom's points in ``noise_mm`` (0 — the doubling alone; 0.5 — as in ``coverage``): ``n``
    phantoms, each bilateral structure traced with two contours with probability ``p_two``.  Counted over the measures
    shown with a ``single_contour`` block (all of them, and by the group of its one-contour points): how many have the
    values for both sides; of those — the share whose 95 % range of the mixture (``range95``) covers the truth, the
    share in which a side value lies nearer the truth than the reported value of the visible contour, and for the
    angles the RMS error of the reported value and of the nearest side value, degrees.  ``by_measure`` — the same
    coverage for every measure: the share of the phantoms in which it rests on a one-contour point and its range
    covers the truth.
    ``asym_model`` — the natural asymmetry of the phantom: "uniform" (0–3 mm, any direction — the phantom of З1) or
    "sanders" (the very SDs the module assumes: the range against its own prior).
    The generator shares D, g, the ear-rod offset and the half-widths' priors with the module: consistency, not
    validity (as the whole coverage check)."""
    if asym_model not in ("uniform", "sanders"):
        raise ValueError(f"asym_model: {asym_model!r}")
    out = {"n": int(n), "seed": int(seed), "p_two": float(p_two), "rot_max_deg": float(rot_max_deg),
           "asym_model": asym_model, "config_hash": cfg.hash, "noise": []}
    for sd in noise_mm:
        rows = {name: {"measures": 0, "with_values": 0, "with_range": 0, "covered": 0, "side_nearer": 0,
                       "sq_visible": 0.0, "sq_side": 0.0, "angles": 0, "no_values": {}}
                for name in ("усі",) + tuple(g_[0] for g_ in SINGLE_CONTOUR_GROUPS)}
        cases = with_single = 0
        by_measure = {}
        for i in range(int(n)):
            rng = np.random.default_rng(int(seed) + i)
            ph = phantom(cfg, rng, sigma_mm=float(sd), rot_max_deg=float(rot_max_deg), p_two=float(p_two),
                         asym_model=asym_model, case_id=f"SCC{(int(seed) + i) % 10 ** 5:05d}")
            res = measure_case(ph.doc, cfg)                     # no σ of the points: no Monte-Carlo of them
            cases += 1
            seen = False
            for mid, m in res["measurements"].items():
                sc, truth = m.get("single_contour"), ph.truth.get(mid)
                if sc is None or m["value"] is None or truth is None:
                    continue
                seen = True
                names = ["усі"] + [name for name, codes in SINGLE_CONTOUR_GROUPS if set(codes) & set(sc["points"])]
                err_v = abs(_error(m["value"], truth, m["kind"]))
                err_s = min((abs(_error(e_["value"], truth, m["kind"])) for e_ in sc["values"] or []), default=None)
                cov = (_covered(m["value"], truth, sc["range95"], m["kind"]) if sc.get("range95") is not None
                       else None)
                bm_ = by_measure.setdefault(mid, {"name_uk": m["name_uk"], "measures": 0, "with_range": 0,
                                                  "covered": 0})
                bm_["measures"] += 1
                if cov is not None:
                    bm_["with_range"] += 1
                    bm_["covered"] += int(cov)
                for name in names:
                    r_ = rows[name]
                    r_["measures"] += 1
                    if cov is not None:                 # also without the values (too many points to list them)
                        r_["with_range"] += 1
                        r_["covered"] += int(cov)
                    if sc["values"] is None:
                        r_["no_values"][sc["reason"]] = r_["no_values"].get(sc["reason"], 0) + 1
                        continue
                    r_["with_values"] += 1
                    r_["side_nearer"] += int(err_s < err_v)
                    if m["unit"] == "deg":
                        r_["angles"] += 1
                        r_["sq_visible"] += err_v ** 2
                        r_["sq_side"] += err_s ** 2
            with_single += int(seen)
        table = {}
        for name, r_ in rows.items():
            table[name] = {
                "measures": r_["measures"], "with_values": r_["with_values"], "with_range": r_["with_range"],
                "no_values": dict(sorted(r_["no_values"].items())),
                "range95_coverage": (r_["covered"] / r_["with_range"]) if r_["with_range"] else None,
                "side_value_nearer_share": (r_["side_nearer"] / r_["with_values"]) if r_["with_values"] else None,
                "rms_visible_deg": math.sqrt(r_["sq_visible"] / r_["angles"]) if r_["angles"] else None,
                "rms_nearest_side_deg": math.sqrt(r_["sq_side"] / r_["angles"]) if r_["angles"] else None}
        order = [mid for mid in res["measurements"] if mid in by_measure] if cases else []
        order += [mid for mid in by_measure if mid not in order]
        out["noise"].append({"noise_mm": float(sd), "phantoms": cases, "phantoms_with_single_contour": with_single,
                             "groups": table,
                             "by_measure": {mid: {"name_uk": by_measure[mid]["name_uk"],
                                                  "measures": by_measure[mid]["measures"],
                                                  "with_range": by_measure[mid]["with_range"],
                                                  "range95_coverage": (by_measure[mid]["covered"]
                                                                       / by_measure[mid]["with_range"])
                                                  if by_measure[mid]["with_range"] else None}
                                            for mid in order}})
    return out


def single_contour_markdown(res: dict) -> str:
    """The table of ``single_contour_check`` for docs/coverage.md."""
    def pct(x):
        return "—" if x is None else f"{100.0 * x:.1f} %".replace(".", ",")

    def num(x):
        return "—" if x is None else f"{x:.2f}".replace(".", ",")

    lines = []
    for part in res["noise"]:
        lines += [f"Шум точок фантома σ = {str(part['noise_mm']).replace('.', ',')} мм; {part['phantoms']} фантомів, з "
                  f"вимірами з одним контуром — {part['phantoms_with_single_contour']}.", "",
                  "| Одноконтурні точки виміру | Вимірів | Зі значеннями обох боків | Діапазон 95 % покриває правду | "
                  "Значення одного з боків ближче до правди, ніж видимого контуру | RMS похибки значення видимого "
                  "контуру, ° | RMS похибки ближчого боку, ° |", "| --- | --- | --- | --- | --- | --- | --- |"]
        for name, r_ in part["groups"].items():
            lines.append(f"| {name} | {r_['measures']} | {r_['with_values']} | {pct(r_['range95_coverage'])} | "
                         f"{pct(r_['side_value_nearer_share'])} | {num(r_['rms_visible_deg'])} | "
                         f"{num(r_['rms_nearest_side_deg'])} |")
        lines.append("")
    parts = [part for part in res["noise"] if part.get("by_measure")]
    if parts:
        ids, names = [], {}
        for part in parts:
            for mid, r_ in part["by_measure"].items():
                if mid not in names:
                    ids.append(mid)
                    names[mid] = r_["name_uk"]
        head = "| Вимір |" + "".join(f" σ = {str(part['noise_mm']).replace('.', ',')} мм: фантомів з діапазоном | "
                                     f"покриває правду |" for part in parts)
        lines += ["За вимірами — у скількох фантомах вимір спирається на одноконтурну точку й має діапазон, і частка "
                  "тих, де діапазон покриває правду.", "", head, "| --- |" + " --- | --- |" * len(parts)]
        for mid in ids:
            row = f"| {names[mid]} |"
            for part in parts:
                r_ = part["by_measure"].get(mid)
                row += " — | — |" if r_ is None else f" {r_['with_range']} | {pct(r_['range95_coverage'])} |"
            lines.append(row)
        lines.append("")
    return "\n".join(lines)
