"""З4 for two contours of Ar: both sit on the single cranial-base contour, the separation runs along Ar → Ba and
the rotation fit compares it with the oblique projection of the model.  The 3D phantom of the coverage check builds
Ar NOT the same way (І2): as the true crossing of curved projected contours."""

import math

import numpy as np
import pytest

from dentalceph import validation as V
from dentalceph.geometry import doubling as D
from dentalceph.geometry import primitives as P
from dentalceph.measure import measure_case
from dentalceph.phantoms import bilateral_pairs, tracing_to_input


def test_oblique_map_moves_the_crossing_along_the_base():
    u, v = P.unit(np.array([0.1, -1.0])), P.unit(np.array([-1.0, -0.6]))
    w = np.array([2.0, 0.5])                                  # shift of the ramus line
    t = D.oblique_map(u, v) @ w
    assert abs(float(P.cross(t, v))) < 1e-12                  # along the base
    assert abs(float(P.cross(t - w, u))) < 1e-12              # still on the shifted ramus line
    rot = P.rotate(np.eye(2), 23.0)                           # the map does not depend on the frame
    assert np.allclose(D.oblique_map(rot @ u, rot @ v) @ (rot @ w), rot @ t)


def _dist_to_polyline(p, poly):
    a, b = poly[:-1], poly[1:]
    ab = b - a
    t = np.clip(((p - a) * ab).sum(1) / np.maximum((ab * ab).sum(1), 1e-300), 0.0, 1.0)
    return float(np.min(np.linalg.norm(a + t[:, None] * ab - p, axis=1)))


def test_phantom_ar_is_the_true_crossing_of_curved_contours(cfg):
    """І2: each side's Ar is where its projected curved ramus contour meets the projected curved base contour
    (an arc ending at Ba) — not the module's straight lines: the chord crossing differs."""
    found = 0
    for seed in range(21, 61):
        ph = V.phantom(cfg, np.random.default_rng(seed), sigma_mm=0.0, asym_max_mm=0.0, p_two=1.0)
        ai = ph.ar_image
        lm = ph.doc["landmarks"]
        if "pair_px" not in lm.get("Ar", {}):
            continue
        base, rami = ai["base"], ai["ramus"]
        assert np.allclose(base[-1], base[-1]) and ai["curvature"] != 0.0
        for k in (0, 1):
            x = ai["crossings"][k]
            assert _dist_to_polyline(x, base) < 1e-6 and _dist_to_polyline(x, rami[k]) < 1e-6
        # the module's picture — straight ramus through the projected RP and Ar of the side, straight base
        # through the projected true Ar and Ba — crosses elsewhere when the contours are curved
        k = 0
        chord = P.intersection(rami[k][0], rami[k][int(len(rami[k]) / V.RAMUS_TOP)], base[np.argmin(
            np.linalg.norm(base - ph.true_points["Ar"], axis=1))], base[-1])
        if float(np.linalg.norm(chord - ai["crossings"][k])) > 0.05:
            found += 1
    assert found >= 5


def test_phantom_side_without_a_crossing_shows_one_ar(cfg, monkeypatch):
    """A side whose ramus would cross the base beyond Ba (where the base contour ends) has no Ar: one contour."""
    real = V.first_crossing
    calls = {"n": 0}

    def no_left(path, other):
        calls["n"] += 1
        return None if calls["n"] % 2 == 1 else real(path, other)

    monkeypatch.setattr(V, "first_crossing", no_left)
    ph = V.phantom(cfg, np.random.default_rng(3), sigma_mm=0.0, p_two=1.0)
    lm = ph.doc["landmarks"]["Ar"]
    assert lm.get("contours") == "single" and "pair_px" not in lm
    # the visible RP of one contour is on the same (right) ramus contour
    rp = ph.doc["landmarks"]["RP"]
    if rp.get("contours") == "single":
        right_rp = np.asarray(ph.ar_image["ramus"][1][0], float)
        assert np.linalg.norm(np.asarray(ph.points_mm["RP"]) - right_rp) < 1e-6


def _doc(typical, cfg, psi, phi=0.0, codes=("Go", "Ar", "Po", "Or"), drop=()):
    pts = {k: v for k, v in typical.items() if k not in drop}
    pairs = bilateral_pairs(pts, cfg.geometry, psi, phi, codes=list(codes))
    return tracing_to_input(pts, pairs=pairs, projection_g=[1.0, 1.0], source_to_midsagittal_mm=1440.0)


def test_rotation_fit_takes_ar_along_the_base(cfg, typical):
    out = measure_case(_doc(typical, cfg, 4.0, 1.5), cfg)
    rot = out["rotation"]
    assert "Ar" in rot["pairs_used"]
    assert rot["psi_deg"] == pytest.approx(4.0, abs=1e-6) and rot["phi_deg"] == pytest.approx(1.5, abs=1e-6)
    ar = out["doubling"]["Ar"]
    assert ar["oblique"] is True and ar["shift_direction"] == "Ar_Ba" and ar["in_rotation_fit"] is True
    assert ar["chi2"] == pytest.approx(0.0, abs=1e-8) and ar["test_passed"] is True


def test_ar_pair_alone_gives_psi_from_the_component_across_the_ramus(cfg, typical):
    """One pair of Ar carries one number (its separation along the base): both sides fit it exactly, so the
    rotation is a range over the two orientations (З2) that holds the true ψ."""
    out = measure_case(_doc(typical, cfg, 5.0, codes=("Ar",)), cfg)
    rot = out["rotation"]
    assert rot["method"] == "single_pair" and rot["pairs_used"] == ["Ar"]
    lo, hi = rot["psi_range_deg"]
    assert rot["ambiguous"] is True and lo <= 5.0 + 1e-6 and hi == pytest.approx(5.0, abs=1e-6)
    assert out["doubling"]["Ar"]["rotation_deg"] == pytest.approx(rot["psi_deg"], abs=1e-6)   # the same orientation


def test_ar_pair_without_measured_base_direction_stays_out_of_the_fit(cfg, typical):
    out = measure_case(_doc(typical, cfg, 4.0, drop=("Ba",)), cfg)
    ar = out["doubling"]["Ar"]
    assert ar["in_rotation_fit"] is False and ar["not_in_fit_reason"] == "ar_base_direction_unknown"
    assert ar["rotation_deg"] is None and ar["rotation_level"] == "not_estimated"
    assert "Ar" not in out["rotation"]["pairs_used"]
    assert out["rotation"]["psi_deg"] == pytest.approx(4.0, abs=1e-6)          # Go, Po, Or
    assert out["measurements"]["N_S_Ar"]["value"] is not None                   # the midpoint is used


@pytest.mark.parametrize("curved, rel, absolute", [(False, 0.06, 0.02), (True, 0.35, 0.6)])
def test_single_ar_contour_shift_matches_the_3d_phantom(cfg_keep, monkeypatch, curved, rel, absolute):
    """One contour of Ar in a 3D phantom (exact projection, no noise, no asymmetry, a large rotation): the found
    contour sits off the midpoint of the two true crossings nearly along the base; with the phantom's own h, g, D, ω
    the module's first-order shift — u of the visible contour, here from the RP pair midpoint and the found Ar
    translated by the same side — reproduces it: to first order with straight contours, and within the error of
    the curvature with the curved contours of the coverage phantom (І2: the check is not closed)."""
    cfg = cfg_keep        # К1 safeguard off: the geometry of Ar at a significant rotation
    from dentalceph import bilateral as B

    if not curved:
        monkeypatch.setattr(V, "BASE_CURVATURE_MAX", 0.0)
        monkeypatch.setattr(V, "RAMUS_BEND_MAX", 0.0)
    checked, errs = 0, []
    for seed in range(300):
        ph = V.phantom(cfg, np.random.default_rng(seed), sigma_mm=0.0, asym_max_mm=0.0, p_two=1.0)
        if math.hypot(ph.psi_deg, ph.phi_deg) < 5.0 or "pair_px" not in ph.doc["landmarks"].get("Ar", {}) \
                or "pair_px" not in ph.doc["landmarks"]["RP"]:
            continue
        doc = ph.doc
        lm = doc["landmarks"]["Ar"]
        a, b = (np.asarray(x, float) for x in lm.pop("pair_px"))
        lm["px"] = [float(a[0]), float(a[1])]
        out = measure_case(doc, cfg)
        ar = out["doubling"]["Ar"]
        if ar.get("reason") == "ar_shift_unstable":         # І2: the second Ar of too many draws beyond Ba
            continue
        assert ar["status"] == "predicted" and ar["shift_direction"] == "Ar_Ba"
        assert ar["ramus_direction_of"] == "rp_midpoint_same_side"
        to_mm = lambda px: np.asarray(px, float) * np.array([0.1, -0.1])          # x forward, y up; no mirroring
        found, mid = to_mm(a), to_mm((a + b) / 2.0)
        actual = mid - found
        ba, rp = to_mm(doc["landmarks"]["Ba"]["px"]), to_mm(doc["landmarks"]["RP"]["px"])   # RP: a pair midpoint
        v = P.unit(ba - found)
        half = np.asarray(ar["half_shift_mm"], float)
        assert abs(float(P.cross(P.unit(half), v))) < 1e-9                         # the module: along the base
        assert abs(float(P.cross(P.unit(actual), v))) < math.sin(math.radians(12.0 if curved else 0.5))
        offset = ph.points_mm["Po"] - to_mm(doc["landmarks"]["Po"]["px"])   # document frame = phantom frame + shift
        om = P.rotate(np.array([math.sin(math.radians(ph.psi_deg)), -math.sin(math.radians(ph.phi_deg))]),
                      ph.alpha_deg)
        w = ph.h_mm["Ar"] * (np.asarray(ph.g) * (mid + offset - ph.center) / ph.d_mm + om)
        side = 1.0 if float(np.dot(w, found - to_mm(b))) > 0 else -1.0      # found = mid + side·w (its own side)
        shift = B.ar_crossing_shift(w, found, v, np.array(side), rp_mid=rp)
        err = float(np.linalg.norm(shift - actual))                      # mm
        assert err < rel * float(np.linalg.norm(actual)) + absolute
        errs.append(err)
        checked += 1
        if checked >= 6:
            break
    assert checked >= 3
    if curved:                                       # not the module's own formula: the curvature shows
        assert max(errs) > 0.05


def test_neighbour_asymmetry_is_an_option_and_an_assumption(config_copy, typical):
    from dentalceph.config import check_config, load_config

    config_copy.edit("geometry.yaml", lambda d: d.update(asymmetry_sd_like={"UPM": "U6", "LPM": "L6", "Go": "U6"}))
    assert any("asymmetry_sd_like.Go" in e for e in check_config(load_config(config_copy.root, check=False)))
    config_copy.edit("geometry.yaml", lambda d: d.update(asymmetry_sd_like={"UPM": "U6", "LPM": "L6", "RP": "Go"}))
    cfg2 = load_config(config_copy.root)
    assert check_config(cfg2) == []
    out = measure_case(_doc(typical, cfg2, 4.0, codes=("Go", "Po", "RP")), cfg2)
    assert "RP" in out["rotation"]["pairs_used"]
    assert any(a["parameter"] == "asymmetry_sd_like" and a["status"] == "verify" for a in out["assumptions"])


def test_ar_pair_with_a_horizontal_ramus_reports_no_single_pair_psi(cfg, typical):
    """Degenerate geometry (Ar → RP along FH): the residual along the base says nothing about ψ alone — the
    per-pair ψ is absent (not_estimated), the output still fits the schema."""
    import json
    from pathlib import Path

    import jsonschema

    schema = json.loads((Path(__file__).resolve().parents[1] / "src" / "dentalceph" / "schema" / "ceph.schema.json")
                        .read_text(encoding="utf-8"))
    pts = dict(typical)
    alpha = float(P.incl(pts["Po"], pts["Or"]))
    pts["RP"] = pts["Ar"] + P.rotate(np.array([25.0, 0.0]), alpha)        # along FH, forward
    pairs = bilateral_pairs(pts, cfg.geometry, 4.0, codes=["Ar", "Go", "Po"])
    out = measure_case(tracing_to_input(pts, pairs=pairs, projection_g=[1.0, 1.0], source_to_midsagittal_mm=1440.0), cfg)
    ar = out["doubling"]["Ar"]
    assert ar["oblique"] is True and ar["rotation_deg"] is None and ar["rotation_level"] == "not_estimated"
    jsonschema.validate(json.loads(json.dumps(out)), schema)


def _proj(typical):
    from dentalceph import bilateral as B

    return B.Projection(("uniform", 0.0, 1.0), np.array([0.5, 0.5]), "unknown", ("uniform", 1355.0, 1524.0), 1440.0,
                        "unknown", typical["Po"] + np.array([2.3, -10.3]), np.diag([2.3, 2.8]) ** 2, "Po_offset", 0.0,
                        "FH")


def test_single_ar_takes_u_of_the_visible_contour_without_feedback(typical):
    """І2: Ar and RP both with one contour — one visible ramus contour: u = found Ar → found RP in every draw (the
    shift of Ar does not turn u, so it is the closed form with that u), and RP takes the side of Ar."""
    from dentalceph import bilateral as B

    om = np.array([np.sin(np.radians(2.0)), np.sin(np.radians(6.0))])            # a tilt: w runs along the ramus
    u0, v0 = P.unit(typical["RP"] - typical["Ar"]), P.unit(typical["Ba"] - typical["Ar"])
    c = typical["Po"] + np.array([2.3, -10.3])
    proj = B.Projection(("fixed", np.array([1.0, 0.6])), np.array([1.0, 0.6]), "input", ("fixed", 1440.0), 1440.0,
                        "input", c, np.zeros((2, 2)), "input", 0.0, "FH")
    n = 400

    def run(rp_code):
        pts = {"RP": {"found": typical["RP"], "h": (50.9, 0.0), "asym_sd": None, "ar": None},
               "Ar": {"found": typical["Ar"], "h": (52.9, 0.0), "asym_sd": None,
                      "ar": {"u": u0, "v": v0, "rp_mid": None, "rp_code": rp_code, "limit": None}}}
        return B.Mixture(pts, proj, 1.0).displacements(np.random.default_rng(4), n, np.tile(om, (n, 1)))

    coupled, free = run("RP"), run(None)
    half = {k: h * (np.array([1.0, 0.6]) * (typical[k] - c) / 1440.0 + om) for k, h in (("Ar", 52.9), ("RP", 50.9))}
    x_ar = B.ar_crossing_shift(half["Ar"], typical["Ar"], v0, 1.0, u=u0)          # side +1
    assert np.allclose(np.abs(coupled["Ar"] @ P.unit(x_ar)), np.linalg.norm(x_ar))  # ± the closed form, every draw
    assert np.allclose(coupled["Ar"], free["Ar"])                                    # RP's draw does not enter
    same = np.sign(coupled["Ar"] @ x_ar) == np.sign(coupled["RP"] @ -half["RP"])
    assert same.all()                                                                # one side for both
    assert not (np.sign(free["Ar"] @ x_ar) == np.sign(free["RP"] @ -half["RP"])).all()


def test_ar_shift_with_rp_pair_uses_the_midpoint_and_the_same_side():
    """І2: RP with two contours — u from the RP midpoint to the found Ar translated by −side·w (not slid along the
    base): t = (w × a) / (v × a), a = rp_mid − found + side·w; no dependence on t itself."""
    from dentalceph.bilateral import ar_crossing_shift

    found = np.array([0.0, 0.0])
    rp_mid = np.array([3.0, -40.0])
    v = P.unit(np.array([-1.0, -0.5]))
    w = np.array([[2.5, 0.8], [-1.0, 3.0]])
    for side in (1.0, -1.0):
        sh = ar_crossing_shift(w, found, v, np.full(2, side), rp_mid=np.tile(rp_mid, (2, 1)))
        for i in range(2):
            a = rp_mid - found + side * w[i]
            t = float(P.cross(w[i], a) / P.cross(v, a))
            assert np.allclose(sh[i], -side * t * v)
            # the true Ar lies on the midline ramus: the line through rp_mid and found − side·w
            true_ar = found + sh[i]
            assert abs(float(P.cross(P.unit(true_ar - (found - side * w[i])), P.unit(a)))) < 1e-9


def test_ar_shift_with_fixed_u_is_the_oblique_map():
    from dentalceph.bilateral import ar_crossing_shift

    u, v = P.unit(np.array([0.15, -1.0])), P.unit(np.array([-1.0, -0.6]))
    w = np.array([1.7, -0.4])
    sh = ar_crossing_shift(w, np.zeros(2), v, 1.0, u=u)
    assert np.allclose(sh, -(D.oblique_map(u, v) @ w))


def test_ar_pair_with_ramus_nearly_parallel_to_the_base_stays_out_of_the_fit(cfg, typical):
    pts = dict(typical)
    u = P.unit(pts["RP"] - pts["Ar"])
    pts["Ba"] = pts["Ar"] + 11.0 * P.rotate(u, 12.0)                                 # 12° from the ramus
    pairs = bilateral_pairs(pts, cfg.geometry, 4.0, codes=["Ar", "Go", "Po"])
    out = measure_case(tracing_to_input(pts, pairs=pairs, projection_g=[1.0, 1.0], source_to_midsagittal_mm=1440.0), cfg)
    assert out["doubling"]["Ar"]["not_in_fit_reason"] == "ar_ramus_and_base_nearly_parallel"
    assert "Ar" not in out["rotation"]["pairs_used"]


def test_oblique_residual_is_reported_in_the_head_frame(typical):
    """An error of the Ar pair across the base (its two contours not on one line) comes back as a head-frame
    residual across the base — the fit works in the frame (v, v⊥) and rotates it back."""
    alpha = 9.0
    u = P.unit(typical["RP"] - typical["Ar"])
    v = P.unit(typical["Ba"] - typical["Ar"])
    n = np.array([-v[1], v[0]])
    om = np.array([math.sin(math.radians(4.0)), 0.0])
    pairs = []
    for code, h, r, ob in (("Go", 48.8, np.array([10.0, -60.0]), None), ("Po", 52.9, np.array([-2.0, 10.0]), None),
                           ("Ar", 52.9, np.array([-6.0, -1.0]), {"u": u, "v": v})):
        rho = r / 1440.0
        d = D.predicted(h, r, 1440.0, [1.0, 1.0], om, alpha)
        if ob is not None:
            d = D.oblique_map(u, v) @ d + 0.8 * n                                    # 0.8 mm across the base
        pairs.append({"code": code, "d": d, "rho": rho, "h_mu": h, "h_sd": 0.0, "sigma": np.array([0.7, 0.7]),
                      **({"oblique": ob} if ob else {})})
    fit = D.fit_rotation(pairs, alpha, {"possible": 3.0, "significant": 5.0}, g_fixed=[1.0, 1.0], refine_h=False)
    res_img = D.to_image(np.asarray(fit["residual_head_mm"]["Ar"]), alpha)
    assert abs(float(np.dot(P.unit(res_img), v))) < 1e-6 and np.linalg.norm(res_img) == pytest.approx(0.8, abs=1e-6)


def test_ar_pair_without_contour_sigma_is_one_dimensional(cfg, typical):
    """No σ of the contours known (the shipped config): nothing to weigh the spread across the base with, so the
    Ar pair is compared along the base only — 0.5 mm across is not an «asymmetry», and the rotation stands."""
    pairs = bilateral_pairs(typical, cfg.geometry, 4.0, 2.0, codes=["Go", "Po", "Ar"])
    a, b = pairs["Ar"]
    n = P.normal(P.unit(typical["Ba"] - typical["Ar"]))
    pairs["Ar"] = (a, b + 0.5 * n)
    out = measure_case(tracing_to_input(typical, pairs=pairs, projection_g=[1.0, 1.0], source_to_midsagittal_mm=1440.0),
                       cfg)
    ar = out["doubling"]["Ar"]
    assert ar["in_rotation_fit"] is True and ar["fit_sigma_mm"][1] is None          # infinite → JSON null
    assert out["rotation"]["asymmetry"] == []
    lo, hi = out["rotation"]["psi_range_deg"]
    assert lo - 0.3 <= 4.0 <= hi + 0.3
