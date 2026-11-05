"""Synthetic tracings: a typical adult tracing with values known by construction, random plausible
tracings (for the second independent implementation and property tests), and input files in pixels.

These are geometric test objects, not anatomy references: the numbers below are construction
parameters chosen to look like an adult with a Class I skeletal pattern, they are not norms.
"""

from __future__ import annotations

import math

import numpy as np

from .geometry import primitives as P


def _dir(deg: float) -> np.ndarray:
    return np.array([math.cos(math.radians(deg)), math.sin(math.radians(deg))])


# values that hold exactly by construction of typical_tracing() (used by tests)
TYPICAL_BY_CONSTRUCTION = {
    "SNA": 82.0, "SNB": 80.0, "ANB": 2.0, "SN_GoGn": 32.0, "FMA": 25.0, "N_S_Ar": 123.0,
    "U1_SN": 103.0, "IMPA": 90.0, "U1_L1": 135.0, "Overjet": 2.5, "Overbite": 2.5,
    "SN_FOP": 15.0, "FH_FOP": 8.0, "MP_FOP": 17.0, "SN_FH": 7.0,
}


def _ramus_tangent(ar, go, me, mt):
    """Direction of the ramus tangent through Ar such that Go lies on the bisector of the corner
    between the ramus tangent and the mandibular tangent Me-MT (bisection on the direction angle)."""
    def err(phi):
        rp = ar + _dir(phi)
        t = P.intersection(ar, rp, me, mt)
        b = P.unit(P.unit(ar - t) + P.unit(me - t))
        return P.cross(b, go - t)

    lo, hi = 60.0, 130.0          # inclination of the ramus tangent line (deg, mod 180)
    flo = err(lo)
    if np.sign(flo) == np.sign(err(hi)):
        raise ValueError("ramus tangent not bracketed")
    for _ in range(80):
        mid = (lo + hi) / 2
        fm = err(mid)
        if np.sign(fm) == np.sign(flo):
            lo, flo = mid, fm
        else:
            hi = mid
    return (lo + hi) / 2


def typical_tracing() -> dict[str, np.ndarray]:
    """All 42 landmarks of configs/landmarks.yaml, mm, x forward, y up, FH horizontal."""
    p: dict[str, np.ndarray] = {}
    p["S"] = np.array([0.0, 0.0])
    p["N"] = 70.0 * _dir(7.0)                      # SN 70 mm, 7 deg to FH
    p["A"] = p["N"] + 60.0 * _dir(269.0)           # SNA = 82
    p["B"] = p["N"] + 100.0 * _dir(267.0)          # SNB = 80
    p["Po"] = np.array([-12.0, -20.0])
    p["Or"] = np.array([55.0, -20.0])              # FH horizontal
    p["Pog"] = np.array([66.0, -104.0])
    p["Me"] = np.array([60.0, -113.0])
    p["Gn"] = np.array([64.0, -110.0])
    p["Go"] = p["Gn"] - 75.0 * _dir(-25.0)         # SN-GoGn = 32
    p["MT"] = p["Me"] - 55.0 * _dir(-25.0)         # FMA = 25 (Tweed MP)
    p["Ar"] = 35.0 * _dir(-116.0)                  # N-S-Ar = 123
    phi = _ramus_tangent(p["Ar"], p["Go"], p["Me"], p["MT"])
    tgo = P.intersection(p["Ar"], p["Ar"] + _dir(phi), p["Me"], p["MT"])
    p["RP"] = p["Ar"] + 0.55 * (tgo - p["Ar"])
    p["ANS"] = np.array([76.0, -46.0])
    p["PNS"] = np.array([25.0, -45.0])
    # functional occlusal plane: M6c -> PMc at -8 deg (SN-FOP = 15, FH-FOP = 8)
    m6c = np.array([36.0, -72.0])
    uf = _dir(-8.0)
    nf = P.normal(uf)
    pmc = m6c + 14.0 * uf
    for up, lo, c in (("U6", "L6", m6c), ("UPM", "LPM", pmc)):
        p[up] = c - 1.25 * uf - 0.5 * nf
        p[lo] = c + 1.25 * uf + 0.5 * nf
    # incisors
    p["U1T"] = np.array([71.0, -76.0])
    p["U1A"] = p["U1T"] - 23.5 * _dir(-70.0)       # axis tip direction -70 deg: U1-SN = 103
    p["U1L"] = np.array([72.5, -72.0])
    p["L1T"] = p["U1T"] - 2.5 * uf + 2.5 * nf      # overjet 2.5, overbite 2.5 along FOP
    p["L1A"] = p["L1T"] - 21.0 * _dir(65.0)        # IMPA = 90, U1-L1 = 135
    p["L1L"] = p["L1T"] + np.array([1.0, -3.0])
    upp = P.unit(p["ANS"] - p["PNS"])
    p["UAL"] = p["U1A"] + 2.5 * upp
    p["UAP"] = p["U1A"] - 7.5 * upp
    p["LAL"] = p["L1A"] + 2.0 * uf
    p["LAI"] = p["L1A"] - 6.0 * uf
    p["Co"] = np.array([-11.5, -22.0])
    p["Ba"] = 45.0 * _dir(-123.0)
    # soft tissue
    p["Prn"] = np.array([104.0, -36.0])
    p["Pog_s"] = np.array([80.0, -110.0])
    p["Ls"] = np.array([91.0, -66.0])
    p["Li"] = np.array([88.0, -81.0])
    p["Sn"] = np.array([88.0, -50.0])
    p["Cm"] = np.array([95.0, -47.5])
    p["G_s"] = np.array([82.0, 15.0])
    p["N_s"] = np.array([76.5, 9.0])
    p["Me_s"] = np.array([62.0, -120.0])
    p["Sts"] = np.array([85.5, -72.5])
    p["Sti"] = np.array([85.0, -73.6])
    return p


# ---------------------------------------------------------------------------- random plausible sets

_MAXILLA = ["A", "ANS", "PNS", "U1T", "U1A", "U1L", "UAL", "UAP", "U6", "UPM"]
_MANDIBLE = ["B", "Pog", "Gn", "Me", "Go", "MT", "RP", "L1T", "L1A", "L1L", "LAL", "LAI", "L6", "LPM"]
_SOFT = ["Prn", "Pog_s", "Ls", "Li", "Sn", "Cm", "G_s", "N_s", "Me_s", "Sts", "Sti"]


def random_tracing(rng: np.random.Generator, base: dict | None = None) -> dict[str, np.ndarray]:
    """A random plausible tracing: typical tracing + anatomical modes + per-point noise +
    a random similarity transform.  Covers Class II/III, open bite, retro-/proclined incisors,
    concave profiles."""
    p = {k: v.copy() for k, v in (base or typical_tracing()).items()}
    # maxillary sagittal position
    dx = rng.normal(0.0, 3.0)
    for k in _MAXILLA:
        p[k] = p[k] + np.array([dx, rng.normal(0.0, 0.3)])
    # mandibular rotation about the condyle and advancement
    rot = rng.normal(0.0, 4.0)
    adv = rng.normal(0.0, 3.0)
    co = p["Co"]
    for k in _MANDIBLE + ["Pog_s", "Me_s", "Li", "Sti"]:
        p[k] = P.rotate(p[k], rot, co) + np.array([adv, 0.0])
    # lower face height
    sv = rng.normal(1.0, 0.07)
    for k in _MANDIBLE + ["Pog_s", "Me_s", "Li", "Sti"]:
        p[k] = np.array([p[k][0], p["ANS"][1] + (p[k][1] - p["ANS"][1]) * sv])
    # incisor torque
    tu, tl = rng.normal(0.0, 7.0), rng.normal(0.0, 7.0)
    for k in ("U1T", "U1L"):
        p[k] = P.rotate(p[k], tu, p["U1A"])
    for k in ("L1T", "L1L"):
        p[k] = P.rotate(p[k], tl, p["L1A"])
    # soft tissue thickness
    for k in _SOFT:
        p[k] = p[k] + rng.normal(0.0, 2.0, size=2)
    # per-point noise
    for k in p:
        p[k] = p[k] + rng.normal(0.0, 1.2, size=2)
    # similarity transform: head tilt, size, position
    ang = rng.uniform(-15.0, 15.0)
    s = rng.uniform(0.88, 1.12)
    t = rng.normal(0.0, 40.0, size=2)
    return {k: s * P.rotate(v, ang) + t for k, v in p.items()}


def random_tracings(n: int, seed: int = 0) -> list[dict[str, np.ndarray]]:
    rng = np.random.default_rng(seed)
    base = typical_tracing()
    return [random_tracing(rng, base) for _ in range(n)]


def _prior_mean(pri: dict, code: str, points: dict, alpha: float, sex=None) -> float:
    """Mean h of the prior table, resolving the rules of З8 (RP by height between Go and Ar, MT as Go)."""
    e = pri[code]
    if "any" in e:
        return (e.get(sex) or e["any"])[0]
    if "like" in e:
        return _prior_mean(pri, e["like"], points, alpha, sex)
    lo_c, hi_c = e["interpolate"]
    up = P.rotate(np.array([0.0, 1.0]), alpha)
    span = float(np.dot(points[hi_c] - points[lo_c], up))
    frac = min(max(float(np.dot(points[code] - points[lo_c], up)) / span, 0.0), 1.0) if abs(span) > 1e-6 else 0.5
    a, b = _prior_mean(pri, lo_c, points, alpha, sex), _prior_mean(pri, hi_c, points, alpha, sex)
    return a + frac * (b - a)


def bilateral_pairs(points: dict, geometry: dict, psi_deg: float = 0.0, phi_deg: float = 0.0, *,
                    g=(1.0, 1.0), d_mm: float | None = None, sex=None, codes=None, asymmetry_mm: dict | None = None,
                    center=None, half_widths: dict | None = None) -> dict:
    """Two contours for bilateral landmarks under the model of Ж1–Ж2 (working mm of the mid-sagittal plane):
    d = 2h · (g ⊙ r / D + ω), ω = (sin ψ, sin φ) in the FH frame, r from the central ray (Po + the ear-rod
    offset of geometry.yaml unless ``center`` is given), h — prior means (or ``half_widths``).  The first
    contour is the near side, the second the far side; ``asymmetry_mm`` adds a right − left difference.
    The working point stays the midpoint.  Ar (З4): both contours lie on the cranial-base contour — the
    separation of the rami is carried onto the line Ar → Ba (direction of the ramus Ar → RP), when both exist."""
    pri = geometry.get("half_width_prior_mm") or {}
    alpha = float(P.incl(points["Po"], points["Or"]))
    rot = lambda v, a: P.rotate(np.asarray(v, float), a)
    if center is None:
        center = points[geometry["central_ray"]["from"]] + rot(geometry["central_ray"]["offset_mm"], alpha)
    d_src = float(d_mm or geometry["projection"]["source_to_midsagittal_mm"]["deterministic"])
    omega = rot([math.sin(math.radians(psi_deg)), math.sin(math.radians(phi_deg))], alpha)
    gg = np.asarray(g, float)
    out = {}
    default = [c for c, e in pri.items() if isinstance(e, dict) and "any" in e and c != "canine"]
    for code in codes or default:
        hv = (half_widths or {}).get(code)
        if hv is None:
            e = pri.get(code)
            if e is None or code not in points:
                continue
            hv = _prior_mean(pri, code, points, alpha, sex)
        mid = np.asarray(points[code], float)
        sep = 2.0 * hv * (gg * (mid - center) / d_src + omega) + np.asarray((asymmetry_mm or {}).get(code, (0.0, 0.0)))
        ars = geometry.get("ar_shift") or {}
        ar_code, rp_code = ars.get("ramus") or ["Ar", "RP"]
        ba_code = (ars.get("base") or ["Ar", "Ba"])[1]
        if code == ar_code and rp_code in points and ba_code in points:
            from .geometry.doubling import oblique_map

            sep = oblique_map(P.unit(points[rp_code] - mid), P.unit(points[ba_code] - mid)) @ sep
        out[code] = (mid - sep / 2.0, mid + sep / 2.0)
    return out


# ---------------------------------------------------------------------------- input files

def tracing_to_input(points: dict, case_id: str = "PHANTOM1", spacing_mm=(0.1, 0.1), mirrored=False,
                     width_px: int | None = None, height_px: int | None = None, origin_mm=None,
                     sex=None, age_years=None, fop_variant="PM1", scale_method="pixel_spacing",
                     pairs: dict | None = None, projection_g=None, source_to_midsagittal_mm=None,
                     contours: dict | None = None) -> dict:
    """Landmarks input document (see schema/landmarks.schema.json) with pixel coordinates.

    contours — {code: "coincident" | "single"} for bilateral points without a pair (И4); unsaid by default.

    spacing_mm = (row spacing, column spacing) as in DICOM PixelSpacing; origin_mm is the model
    position of the image's top-left corner (before mirroring); by default 30 mm outside the points."""
    from .geometry.frame import PixelFrame

    if origin_mm is None:
        origin_mm = (min(v[0] for v in points.values()) - 30.0, max(v[1] for v in points.values()) + 30.0)
    row, col = float(spacing_mm[0]), float(spacing_mm[1])
    xs = np.array([v[0] for v in points.values()]) - origin_mm[0]
    ys = origin_mm[1] - np.array([v[1] for v in points.values()])
    w = width_px or int(math.ceil((xs.max() + 30.0) / col))
    h = height_px or int(math.ceil((ys.max() + 30.0) / row))
    frame = PixelFrame(w, h, spacing_x_mm=col, spacing_y_mm=row, mirrored=mirrored)
    lms = {}
    for code, v in points.items():
        local = np.array([v[0] - origin_mm[0], v[1] - origin_mm[1]])
        uv = frame.to_pixels(local)
        lms[code] = {"px": [float(uv[0]), float(uv[1])], "source": "phantom"}
        if pairs and code in pairs:
            lms[code]["pair_px"] = [[float(c) for c in frame.to_pixels(np.asarray(q) - np.asarray(origin_mm))]
                                    for q in pairs[code]]
        elif contours and code in contours:
            lms[code]["contours"] = contours[code]
    scale = {"method": scale_method, "pixel_spacing_mm": [row, col], "plane": "midsagittal"}
    if scale_method == "pixel_spacing":
        # a calibrated PixelSpacing: ImagerPixelSpacing / PixelSpacing = 1.1, within the ceph magnification — class B
        # with a flag (И5); the tests of the other rules change these fields
        scale["imager_pixel_spacing_mm"] = [round(row * 1.1, 6), round(col * 1.1, 6)]
    if projection_g is not None:
        scale["projection_g"] = [float(x) for x in projection_g]
    if source_to_midsagittal_mm is not None:
        scale["source_to_midsagittal_mm"] = float(source_to_midsagittal_mm)
    return {
        "format": "dentalceph-landmarks",
        "version": "1.0",
        "case_id": case_id,
        "image": {"width_px": w, "height_px": h, "profile": "left" if mirrored else "right"},
        "scale": scale,
        "patient": {"sex": sex, "age_years": age_years},
        "fop_variant": fop_variant,
        "landmarks": lms,
        "review": {"status": "auto_unreviewed", "log": []},
    }
