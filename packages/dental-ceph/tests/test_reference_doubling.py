"""Second implementation of the doubling and of the shift of Ar (аудит 17.11, P2-02).

reference/ref_doubling.py was written by a separate agent from reference/spec/doubling.md only, without the code of
src/dentalceph (reference/README.md).  The two implementations must agree; a discrepancy above 1e-9 (relative for
large values) is an error:
  A. the formulas themselves on ≥ 10 000 random sets each — the predicted doubling, the oblique projection, one pair
     (orientation, residual, ψ, «inconsistent»), the shift of a single contour of Ar (with RP of one contour and with
     the midpoint of a pair of RP), the weights and limits of Ba, the directions of Ar, the head horizontal, the central
     ray from the ear rods, pixels ↔ mm;
  B. their wiring in the module — phantom cases through measure: for every single contour and every pair the output
     reports, the second implementation recomputes the doubling, the two midpoints, the sides of Ar (names, weights,
     limits, К4) and the pair's expectation, residual and ψ from the input file and the rotation ω, g and D the
     module reports (the joint fit of the rotation is not part of the second implementation)."""

from __future__ import annotations

import copy
import importlib.util
import math

import numpy as np
import pytest

from dentalceph import bilateral as B
from dentalceph.geometry import doubling as D
from dentalceph.geometry.frame import PixelFrame
from dentalceph.measure import measure_case
from dentalceph.phantoms import bilateral_pairs, random_tracings, tracing_to_input

from conftest import ROOT

N_SETS = 10_000
FLAGS = {"possible": 3.0, "significant": 5.0}


def _load_ref():
    spec = importlib.util.spec_from_file_location("ref_doubling", ROOT / "reference" / "ref_doubling.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def rd():
    return _load_ref()


@pytest.fixture(scope="module")
def rm():
    """The second implementation of the measures (30.10, А6) — for the values of every side (P1-01) below."""
    spec = importlib.util.spec_from_file_location("ref_measures", ROOT / "reference" / "ref_measures.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod, mod.load_spec(str(ROOT / "configs"))


def close(a, b, tol=1e-9) -> bool:
    if a is None or b is None:
        return a is None and b is None
    a, b = np.asarray(a, float), np.asarray(b, float)
    return a.shape == b.shape and bool(np.all(np.abs(a - b) <= tol * np.maximum(1.0, np.abs(b))))


def t2(v):
    return (float(v[0]), float(v[1]))


def unit(v):
    v = np.asarray(v, float)
    return v / np.linalg.norm(v)


# ------------------------------------------------------------------------------------------------- A. the formulas


def test_a_predicted_and_geometric_doubling(rd):
    rng = np.random.default_rng(20261125)
    h = rng.uniform(5.0, 65.0, N_SETS)
    r = rng.uniform(-130.0, 130.0, (N_SETS, 2))
    d = rng.uniform(1300.0, 1600.0, N_SETS)
    g = rng.uniform(0.0, 1.0, (N_SETS, 2))
    g[::7, 0] = 0.0
    g[::11, 1] = 1.0
    om = np.sin(np.radians(rng.uniform(-10.0, 10.0, (N_SETS, 2))))
    alpha = rng.uniform(-35.0, 35.0, N_SETS)
    geo = D.geometric(h, r, d, g)
    bad = []
    for i in range(N_SETS):
        ours = D.predicted(h[i], r[i], d[i], g[i], om[i], alpha[i])
        theirs = rd.predicted_doubling(float(h[i]), t2(r[i]), float(d[i]), t2(g[i]), t2(om[i]), float(alpha[i]))
        if not close(ours, theirs) or not close(geo[i], rd.geometric_doubling(float(h[i]), t2(r[i]), float(d[i]),
                                                                              t2(g[i]))):
            bad.append(i)
    assert not bad, f"{len(bad)} розбіжностей, перші: {bad[:5]}"


def test_a_oblique_projection(rd):
    rng = np.random.default_rng(7)
    bad = []
    for _ in range(N_SETS):
        x = rng.uniform(-10, 10, 2)
        a_u, a_v = rng.uniform(0, 360, 2)
        if abs(math.sin(math.radians(a_u - a_v))) < 1e-3:
            continue
        u, v = np.array([math.cos(math.radians(a_u)), math.sin(math.radians(a_u))]), \
            np.array([math.cos(math.radians(a_v)), math.sin(math.radians(a_v))])
        if not close(D.oblique_map(u, v) @ x, rd.oblique(t2(x), t2(u), t2(v))):
            bad.append((x, u, v))
    assert not bad, f"{len(bad)} розбіжностей, перші: {bad[:3]}"
    assert rd.oblique((1.0, 0.0), (1.0, 0.0), (1.0, 0.0)) is None          # parallel: no value


def _pair_sets(rng, n, oblique: bool):
    for k in range(n):
        alpha = float(rng.uniform(-30, 30))
        c = rng.uniform(-60, 60, 2)
        m = c + rng.uniform(-110, 110, 2)
        h = float(rng.uniform(5, 60))
        d = float(rng.uniform(1300, 1600))
        g = rng.uniform(0, 1, 2)
        sep = rng.normal(0, 4, 2) if k % 5 else np.zeros(2)                       # every fifth: coincident contours
        if k % 13 == 0:
            sep = rng.normal(0, 400, 2)                                         # beyond any rotation: inconsistent
        a, b = m - sep / 2, m + sep / 2
        orient = [None, 1.0, -1.0][k % 3]
        uv = None
        if oblique:
            # the ramus runs down (Ar → RP), the base back and down (Ar → Ba) — and, every fourth, anywhere
            if k % 4:
                u = unit([rng.uniform(-0.3, 0.3), -1.0])
                v = unit([-1.0, rng.uniform(-1.2, 0.2)])
            else:
                u, v = unit(rng.normal(0, 1, 2)), unit(rng.normal(0, 1, 2))
            if math.degrees(math.acos(min(1.0, abs(float(u @ v))))) < 20.0:
                continue
            uv = (u, v)
        yield a, b, c, h, d, g, alpha, orient, uv


@pytest.mark.parametrize("oblique", [False, True], ids=["pair", "pair_of_Ar"])
def test_a_one_pair(rd, oblique):
    rng = np.random.default_rng(31 if oblique else 30)
    bad, n = [], 0
    for a, b, c, h, d, g, alpha, orient, uv in _pair_sets(rng, N_SETS + N_SETS // 5, oblique):
        n += 1
        ours = D.analyse_pair(a, b, c, h, d, g, FLAGS, alpha, orient=orient, oblique=uv)
        theirs = rd.pair(t2(a), t2(b), t2(c), h, d, t2(g), alpha, orient=orient,
                         ar_uv=None if uv is None else (t2(uv[0]), t2(uv[1])))
        same = (close(ours["expected_mm"], theirs["expected"]) and close(ours["observed_mm"], theirs["observed"])
                and close(ours["residual_mm"], theirs["residual"])
                and close([ours["residual_horizontal_mm"], ours["residual_vertical_mm"]], theirs["residual_head"])
                and close(ours["rotation_deg"], theirs["psi_deg"]) and ours["inconsistent"] == theirs["inconsistent"])
        if not same:
            bad.append({"ours": {k: ours[k] for k in ("expected_mm", "observed_mm", "rotation_deg", "inconsistent")},
                        "theirs": {k: theirs[k] for k in ("expected", "observed", "psi_deg", "inconsistent")}})
    assert n >= N_SETS
    assert not bad, f"{len(bad)} з {n} розбіжностей, перші: {bad[:3]}"
    assert D.analyse_pair((0, 0), (1, 0), (0, 0), None, 1440.0, (1, 1), FLAGS)["status"] == "not_determined"
    assert rd.pair((0, 0), (1, 0), (0, 0), None, 1440.0, (1, 1), 0.0)["status"] == "not_determined"


def test_a_shift_of_a_single_contour_of_ar(rd):
    rng = np.random.default_rng(41)
    bad, n = [], 0
    while n < N_SETS:
        found = rng.uniform(-40, 40, 2)
        u = unit([rng.uniform(-0.4, 0.4), -1.0])
        v = unit([-1.0, rng.uniform(-1.2, 0.3)])
        w = rng.normal(0, 3, 2)
        s = float(rng.choice([1.0, -1.0]))
        rp_mid = found + u * rng.uniform(15, 45) + rng.normal(0, 2, 2) if n % 2 else None
        a_dir = (rp_mid - found) if rp_mid is not None else u
        if math.degrees(math.acos(min(1.0, abs(float(unit(a_dir) @ v))))) < 20.0:
            continue
        n += 1
        ours = B.ar_crossing_shift(w, found, v, np.array(s), u=u, rp_mid=rp_mid)
        theirs = rd.ar_shift(t2(w), t2(v), s, u=t2(u), found=t2(found), rp_mid=None if rp_mid is None else t2(rp_mid))
        if not close(np.asarray(ours).reshape(2), theirs):
            bad.append((found, w, s, rp_mid is not None, ours, theirs))
    assert not bad, f"{len(bad)} розбіжностей, перші: {bad[:3]}"


def test_a_weights_and_limits_of_ba(rd):
    rng = np.random.default_rng(43)
    bad = []
    for k in range(N_SETS):
        found = rng.uniform(-40, 40, 2)
        ba = found + unit([-1.0, rng.uniform(-1.5, 0.0)]) * rng.uniform(0.5, 25.0)
        u = unit([rng.uniform(-0.4, 0.4), -1.0])
        v = unit(ba - found)
        if math.degrees(math.acos(min(1.0, abs(float(u @ v))))) < 20.0:
            continue
        w = rng.normal(0, 6, 2)
        q = [0.5, 0.2, 1.0][k % 3]
        model = "reject" if k % 4 == 0 else "likelihood"
        theirs = rd.ar_sides(t2(found), t2(w), t2(u), t2(v), 0.0, ba=t2(ba), q=q, side_model=model)
        e, L = unit(ba - found), float(np.linalg.norm(ba - found))
        for sg, s in (("+", 1.0), ("-", -1.0)):
            sh = np.asarray(B.ar_crossing_shift(w, found, v, np.array(s), u=u), float).reshape(2)
            toward = float(sh @ e)
            ours = {"shift": sh, "toward": toward,
                    "second": bool(B.ar_beyond_limit(sh, {"e": e, "L": L})), "midpoint": toward > L,
                    "weight": float(B.single_ar_weight(toward, L, model=model, q=q))}
            th = theirs[sg]
            if not (close(ours["shift"], th["shift"]) and close(toward, th["toward"])
                    and ours["second"] == th["second_beyond_limit"] and ours["midpoint"] == th["midpoint_beyond_limit"]
                    and close(ours["weight"], th["weight"])):
                bad.append((k, sg, ours, {x: th.get(x) for x in ("toward", "second_beyond_limit", "weight")}))
    assert not bad, f"{len(bad)} розбіжностей, перші: {bad[:3]}"


def _directions_case(rng, k):
    ar = rng.uniform(-40, 40, 2)
    pts, uncertain, tangents = {"Ar": ar}, set(), {}
    if k % 6:
        pts["RP"] = ar + unit([rng.uniform(-0.5, 0.5), -1.0]) * rng.uniform(5, 45)
    if k % 9 == 0 and "RP" in pts:
        uncertain.add("RP")
    if k % 5:
        pts["Ba"] = ar + unit([-1.0, rng.uniform(-1.5, 0.5)]) * rng.uniform(3, 25)
    if k % 11 == 0 and "Ba" in pts:
        uncertain.add("Ba")
    if k % 7 == 0:
        tangents["Ar"] = rng.normal(0, 1, 2)
    if k % 10 == 0 and "RP" in pts and "Ba" in pts:                   # near the 20° rule
        ang = math.radians(rng.uniform(5, 35)) * (1 if k % 20 else -1)
        d = unit(pts["RP"] - ar)
        pts["Ba"] = ar + np.array([d[0] * math.cos(ang) - d[1] * math.sin(ang),
                                   d[0] * math.sin(ang) + d[1] * math.cos(ang)]) * 12.0
    return pts, uncertain, tangents


def test_a_directions_of_ar(rd, cfg):
    rng = np.random.default_rng(47)
    bad = []
    for k in range(N_SETS):
        pts, uncertain, tangents = _directions_case(rng, k)
        alpha = float(rng.uniform(-20, 20))
        sig = bool(k % 3 == 0)
        u, v, v_src, u_src, why = B._ar_directions(cfg, pts, uncertain, tangents, alpha, sig)
        rp = None if ("RP" not in pts or "RP" in uncertain) else t2(pts["RP"])
        ba = None if ("Ba" not in pts or "Ba" in uncertain) else t2(pts["Ba"])
        tg = t2(tangents["Ar"]) if "Ar" in tangents else None
        th = rd.ar_directions(t2(pts["Ar"]), alpha, rp=rp, ba=ba, tangent=tg, rotation_significant=sig)
        if why is not None:
            ok = th.get("reason") == why
        else:
            ok = ("reason" not in th or th["reason"] is None) and close(u, th["u"]) and close(v, th["v"]) \
                and th["u_source"] == u_src and th["v_source"] == v_src
        pair, why_p = B._ar_pair_directions(cfg, pts, uncertain, tangents)
        thp = rd.ar_pair_directions(t2(pts["Ar"]), rp=rp, ba=ba, tangent=tg)
        if why_p is not None:
            ok &= thp.get("reason") == why_p
        else:
            ok &= close(pair["u"], thp["u"]) and close(pair["v"], thp["v"]) and pair["v_source"] == thp["v_source"]
        if not ok:
            bad.append((k, why, why_p, th, thp))
    assert not bad, f"{len(bad)} розбіжностей, перші: {bad[:3]}"


def test_a_head_horizontal_central_ray_and_pixels(rd, cfg):
    rng = np.random.default_rng(53)
    bad = []
    for k in range(N_SETS):
        pts = {c: rng.uniform(-80, 80, 2) for c in ("Po", "Or", "S", "N")}
        uncertain = set(c for c in ("Po", "Or", "S", "N") if rng.uniform() < 0.15)
        for c in [c for c in pts if rng.uniform() < 0.1]:
            del pts[c]
        alpha, src = B.head_horizontal(cfg, pts, uncertain)
        g = {c: (None if (c not in pts or c in uncertain) else t2(pts[c])) for c in ("Po", "Or", "S", "N")}
        a2, src2 = rd.horizontal_deg(po=g["Po"], or_=g["Or"], s=g["S"], n=g["N"])
        if src != src2 or not close(alpha, a2):
            bad.append(("horizontal", k, alpha, src, a2, src2))
        near, far = rng.uniform(-50, 50, 2), rng.uniform(-50, 50, 2)
        rho = float(rng.uniform(1.0001, 1.2))
        if not close(D.central_ray_from_ear_rods(near, far, rho), rd.central_ray_from_ear_rods(t2(near), t2(far), rho)):
            bad.append(("ear_rods", k))
        w, sx, sy, mir = float(rng.integers(500, 3000)), float(rng.uniform(0.05, 0.2)), float(rng.uniform(0.05, 0.2)), \
            bool(k % 2)
        fr = PixelFrame(w, 2000.0, spacing_x_mm=sx, spacing_y_mm=sy, mirrored=mir)
        px = rng.uniform(0, w, 2)
        xy = fr.to_model(px)
        if not close(xy, rd.to_model(t2(px), w, sx, sy, mir)) or not close(fr.to_pixels(xy),
                                                                           rd.to_pixels(t2(xy), w, sx, sy, mir)):
            bad.append(("pixels", k))
    assert not bad, f"{len(bad)} розбіжностей, перші: {bad[:3]}"
    with pytest.raises(ValueError):
        rd.central_ray_from_ear_rods((0.0, 0.0), (1.0, 1.0), 1.0)


# --------------------------------------------------------------------------- B. the wiring in the module (measure)

N_CASES = 160


def _case(cfg, k: int, rng):
    """A phantom image: pairs for some bilateral points, one contour for the rest (Ar alone in most cases), RP of
    one contour, of a pair or of the other side (К4), the profile facing either way, a known or an unknown device."""
    pts = random_tracings(1, seed=1000 + k)[0]
    if k % 5 == 1:          # Ba close to Ar: the limits of Ba (К1, Л2) and the deterministic side come into play
        pts["Ba"] = pts["Ar"] + float(rng.uniform(0.12, 0.45)) * (np.asarray(pts["Ba"]) - np.asarray(pts["Ar"]))
    psi = float(rng.uniform(-4.5, 4.5))
    phi = float(rng.uniform(-3.0, 3.0))
    g = (float(rng.uniform(0, 1)), float(rng.uniform(0, 1)))
    pairs_all = bilateral_pairs(pts, cfg.geometry, psi_deg=psi, phi_deg=phi, g=g, sex="M")
    two = [c for c in ("Go", "Po", "Or", "Co", "U6", "L6") if c in pairs_all and rng.uniform() < 0.6]
    if "Po" not in two and "Or" not in two and "Go" not in two:
        two.append("Go")
    single = [c for c in ("Go", "Po", "Or", "Co", "U6", "L6", "Ar") if c not in two]
    ar_pair = k % 9 == 0
    if ar_pair and "Ar" in pairs_all:
        two.append("Ar")
        single.remove("Ar")
    rp_mode = ["single", "single", "other_side", "pair"][k % 4]
    pairs = {c: pairs_all[c] for c in two}
    contours = {c: "single" for c in single}
    if rp_mode == "pair":
        sep = np.asarray(pairs_all["Go"][1]) - np.asarray(pairs_all["Go"][0])
        rp = np.asarray(pts["RP"], float)
        pairs["RP"] = (rp - 0.9 * sep / 2, rp + 0.9 * sep / 2)
    else:
        contours["RP"] = "single"
    doc = tracing_to_input(pts, case_id=f"REFDBL{k:02d}"[:8], sex="M", age_years=30, mirrored=bool(k % 2),
                           spacing_mm=(float(rng.uniform(0.08, 0.15)),) * 2, pairs=pairs, contours=contours,
                           projection_g=g if k % 3 == 0 else None,
                           source_to_midsagittal_mm=float(rng.uniform(1350, 1520)) if k % 5 == 0 else None)
    if rp_mode == "other_side" and "Ar" in single:
        doc["landmarks"]["RP"]["same_contour_as_ar"] = False
    return doc, rp_mode


def _model_points(rd, doc):
    img, sc = doc["image"], doc["scale"]
    w, (sy, sx), mir = float(img["width_px"]), sc["pixel_spacing_mm"], img["profile"] == "left"
    out, pair = {}, {}
    for code, e in doc["landmarks"].items():
        out[code] = rd.to_model(tuple(e["px"]), w, float(sx), float(sy), mir)
        if e.get("pair_px"):
            pair[code] = [rd.to_model(tuple(p), w, float(sx), float(sy), mir) for p in e["pair_px"]]
            out[code] = ((pair[code][0][0] + pair[code][1][0]) / 2.0, (pair[code][0][1] + pair[code][1][1]) / 2.0)
    return out, pair, (w, float(sx), float(sy), mir)


def _same_value(a, b, unit_, tol=1e-7) -> bool:
    if a is None or b is None:
        return a is None and b is None
    d = a - b
    if unit_ == "deg":
        d = (d + 180.0) % 360.0 - 180.0
    return abs(d) <= tol * max(1.0, abs(b))


def test_b_the_module_wires_the_formulas_as_specified(rd, rm, cfg):
    """Огляд 25.11 (№ 5, № 6): h and q come from the second implementation and the configuration — and are compared
    with what the module reports — not from the module's output; a pair outside the joint fit is oriented by the second
    implementation (the whole model with the estimated ω); the deterministic side of Ar (К1) is compared."""
    rmod, rspec = rm
    geo = cfg.geometry
    q_cfg = float(geo["ar_shift"]["q_second_contour_missed"])
    rng = np.random.default_rng(2026)
    stats = {"single": 0, "ar_sides": 0, "pairs": 0, "pairs_ar": 0, "rp_other_side": 0, "rp_pair": 0, "cases": 0,
             "side_values": 0, "h": 0, "oriented_here": 0, "k1_side": 0, "both_possible": 0, "second_beyond": 0,
             "both_beyond": 0}
    bad = []
    for k in range(N_CASES):
        doc, rp_mode = _case(cfg, k, rng)
        out = measure_case(copy.deepcopy(doc), cfg)
        rot = out["rotation"]
        if rot.get("status") != "ok":
            continue
        stats["cases"] += 1
        pts, pair, fr = _model_points(rd, doc)
        om = tuple(rot["omega"])
        g = tuple(rot["g_used"]["value"])
        proj = rot["projection"]
        dd = float(proj["source_to_midsagittal_mm"])
        alpha, src = rd.horizontal_deg(po=pts.get("Po"), or_=pts.get("Or"), s=pts.get("S"), n=pts.get("N"))
        c = rd.central_ray_from_po(pts["Po"], alpha)
        if proj["central_ray"] != "Po_offset" or not close(c, proj["central_ray_point"]["mm"]):
            bad.append((k, "central_ray", c, proj["central_ray_point"]))
            continue

        def h_of(code):
            h_, _sd = rd.half_width(code, geo["half_width_prior_mm"], geo["premolar_interpolation"], sex="M",
                                    fop_variant=doc.get("fop_variant", "PM1"), pts=pts, alpha_deg=alpha)
            return h_

        mids_of, tied_of = {}, {}           # the second implementation's midpoints of every single contour, per side
        for code, e in out["doubling"].items():
            if e.get("h_mm") is not None:
                stats["h"] += 1
                if not close(e["h_mm"], h_of(code)):
                    bad.append((k, code, "h", e["h_mm"], h_of(code)))
                    continue
            if code in pair and e.get("status") == "ok":                       # a pair
                a, b = pair[code]
                uv = None
                if e.get("oblique"):
                    dirs = rd.ar_pair_directions(pts["Ar"], rp=pts.get("RP"), ba=pts.get("Ba"))
                    uv = (dirs["u"], dirs["v"])
                if e.get("in_rotation_fit"):       # the joint fit decided the orientation: taken from the module
                    d0 = (b[0] - a[0], b[1] - a[1])
                    kw = {"orient": 1.0 if (e["observed_mm"][0] * d0[0] + e["observed_mm"][1] * d0[1]) >= 0 else -1.0}
                else:                              # outside the fit: the second implementation decides, with ω
                    kw = {"omega": om}
                    stats["oriented_here"] += 1
                th = rd.pair(a, b, c, h_of(code), dd, g, alpha, ar_uv=uv, **kw)
                stats["pairs_ar" if uv else "pairs"] += 1
                ok = close(e["expected_mm"], th["expected"], 1e-7) and close(e["residual_mm"], th["residual"], 1e-7) \
                    and close(e["observed_mm"], th["observed"], 1e-7)
                if code != "Ar" or uv is not None:
                    ok &= close(e["rotation_deg"], th["psi_deg"], 1e-7) and e["inconsistent"] == th["inconsistent"]
                if not ok:
                    bad.append((k, code, "pair", e.get("rotation_deg"), th["psi_deg"], e["observed_mm"], th["observed"]))
                continue
            if code == "Ar" and code not in pair:
                ar_ref = None
                dirs = rd.ar_directions(pts["Ar"], alpha, rp=pts.get("RP") if "RP" not in pair else pts["RP"],
                                        ba=pts.get("Ba"))
                if dirs.get("reason") is None:
                    found = pts["Ar"]
                    delta = rd.predicted_doubling(h_of("Ar"), (found[0] - c[0], found[1] - c[1]), dd, g, om, alpha)
                    w = (delta[0] / 2.0, delta[1] / 2.0)
                    rp_kw = {}
                    if rp_mode == "pair":
                        rp_kw = {"rp_mid": pts["RP"]}
                    else:
                        d_rp = rd.predicted_doubling(h_of("RP"), (pts["RP"][0] - c[0], pts["RP"][1] - c[1]), dd, g, om,
                                                     alpha)
                        rp_kw = {"rp": pts["RP"], "w_rp": (d_rp[0] / 2.0, d_rp[1] / 2.0),
                                 "rp_other_side": rp_mode == "other_side"}
                    ar_ref = rd.ar_sides(found, w, dirs["u"], dirs["v"], alpha, ba=pts.get("Ba"), q=q_cfg, **rp_kw)
                    det = ar_ref["deterministic"]
                    if det["reason"] == "second_ar_beyond_limit_both_sides":
                        stats["both_beyond"] += 1
                        if not (e.get("status") == "not_determined"
                                and "second_ar_beyond_limit_both_sides" in str(e.get("reason"))):
                            bad.append((k, "Ar", "both_beyond", e.get("status"), e.get("reason")))
                        continue
            if e.get("status") != "predicted" or e.get("mm_hidden"):
                continue
            found = pts[code]
            delta = rd.predicted_doubling(h_of(code), (found[0] - c[0], found[1] - c[1]), dd, g, om, alpha)
            stats["single"] += 1
            if not close(e["predicted_mm"], delta, 1e-7):
                bad.append((k, code, "predicted", e["predicted_mm"], delta))
                continue
            if code != "Ar":
                mids = rd.single_midpoints(found, delta)
                mids_of[code] = mids
                if not close(e["half_shift_mm"], (found[0] - mids["+"][0], found[1] - mids["+"][1]), 1e-7):
                    bad.append((k, code, "half_shift", e["half_shift_mm"], mids))
                continue
            if not e.get("sides") or ar_ref is None:
                continue
            stats["ar_sides"] += 1
            stats["rp_pair"] += rp_mode == "pair"
            stats["rp_other_side"] += rp_mode == "other_side"
            if not close(e["q_second_contour_missed"], q_cfg):
                bad.append((k, "Ar", "q", e["q_second_contour_missed"], q_cfg))
            th = ar_ref
            mids_of["Ar"] = {sg: th[sg]["midpoint"] for sg in ("+", "-")}
            if rp_mode != "pair":                    # RP of one contour goes with the side of Ar (К4: the other way)
                tied_of["Ar"] = {sg: {"RP": th[sg]["rp_midpoint"]} for sg in ("+", "-")}
            for name, side in e["sides"].items():
                sg = side["side"]
                ts = th[sg]
                stats["second_beyond"] += bool(ts.get("second_beyond_limit"))
                mid_px = rd.to_pixels(ts["midpoint"], *fr)
                ok = (close(side["midpoint_px"], mid_px, 1e-7) and close(side["weight"], ts["weight"])
                      and side["second_ar_beyond_limit"] == ts["second_beyond_limit"]
                      and side["midpoint_beyond_limit"] == ts["midpoint_beyond_limit"]
                      and name == f"visible_{ts['name']}")
                if side.get("probability") is not None or ts.get("probability") is not None:
                    ok &= close(side.get("probability"), ts.get("probability"))
                if not ok:
                    bad.append((k, "Ar", name, rp_mode, side, {x: ts.get(x) for x in ("name", "weight", "midpoint")},
                                mid_px))
            det = th["deterministic"]                # К1: the side the module shows, or none
            if det["side"] is not None:
                stats["k1_side"] += 1
                ts = th[det["side"]]
                ok = e.get("side_source") == "limit" and e.get("visible_contour") == ts["name"] \
                    and close(e.get("midpoint_shift_mm"), ts["shift"], 1e-7)
            else:
                stats["both_possible"] += det["reason"] == "both_sides_possible"
                ok = e.get("side_source") != "limit" and e.get("midpoint_shift_mm") is None
            if not ok:
                bad.append((k, "Ar", "deterministic", det, e.get("side_source"), e.get("visible_contour"),
                            e.get("midpoint_shift_mm")))
        # P1-01 (РЛ-2 а): the value of every measure for every combination of the sides of its single contours —
        # recomputed by the two second implementations together: the midpoints by ref_doubling, the measure by
        # ref_measures (its own computed points and formulas)
        cache = {}
        for mid, m in out["measurements"].items():
            sc = m.get("single_contour") or {}
            for ent in sc.get("values") or []:
                key = tuple(sorted(ent["sides"].items()))
                if key not in cache:
                    moved = dict(pts)
                    for owner, sg in ent["sides"].items():
                        moved[owner] = mids_of[owner][sg]
                        moved.update((tied_of.get(owner) or {}).get(sg) or {})
                    cache[key] = rmod.compute_all(moved, rspec)
                stats["side_values"] += 1
                if not _same_value(ent["value"], cache[key][mid], cfg.measurements[mid].unit):
                    bad.append((k, mid, "side_value", ent, cache[key][mid]))
    assert not bad, f"{len(bad)} розбіжностей, перші: {bad[:3]}"
    assert stats["side_values"] >= 2000 and stats["h"] >= 1500, stats
    assert stats["cases"] >= 0.9 * N_CASES and stats["single"] >= 300 and stats["ar_sides"] >= 60, stats
    assert stats["pairs"] >= 200 and stats["pairs_ar"] >= 5 and stats["rp_other_side"] >= 10 and stats["rp_pair"] >= 15, \
        stats
    # 25.11.2026: 11 pairs oriented here, 15 sides chosen by К1, 124 with both sides possible, 15 «second Ar beyond Ba»
    assert stats["oriented_here"] >= 8 and stats["k1_side"] >= 10 and stats["both_possible"] >= 30 \
        and stats["second_beyond"] >= 10, stats
