"""Independent review of the code of decisions І1–І5 (31.10.2026): every finding, checked through the code."""

import importlib.util
import math

import numpy as np
import pytest

from dentalceph.analyses import evaluate
from dentalceph.geometry import doubling as D
from dentalceph.geometry import primitives as P
from dentalceph.geometry.constructs import build_computed
from dentalceph.measure import measure_case
from dentalceph.phantoms import bilateral_pairs, random_tracing, random_tracings, tracing_to_input

from conftest import CONFIGS, ROOT

FLAGS = {"possible": 3.0, "significant": 5.0}


# 1 (serious) ------------------------------------------------------ the device's g from images with ambiguous sides
@pytest.mark.parametrize("g_true", [(1.0, 0.0), (0.5, 0.5)])
def test_device_g_from_real_fits_is_not_biased_by_the_reported_side(cfg, g_true):
    """One device, noise-free images, random anatomy and head rotation 0–6°, unknown device: the reported solution
    (the smallest plausible rotation, З2) is often the wrong combination of sides, and its ĝ alone gave g_x ≈ 0.52
    for a device with g = (1, 0).  Every combination with its weight (`components`) recovers the device's g."""
    rng = np.random.default_rng(2026)
    ests, ambiguous = [], 0
    orig = D.fit_rotation
    seen = {}

    def spy(*a, **k):
        r = orig(*a, **k)
        seen["r"] = r
        return r

    D.fit_rotation = spy
    try:
        for i in range(30):
            t = random_tracing(rng)
            tot, beta = rng.uniform(0, 6), rng.uniform(0, 2 * math.pi)
            pairs = bilateral_pairs(t, cfg.geometry, tot * math.cos(beta), tot * math.sin(beta), g=g_true,
                                    codes=["Po", "Or", "Go", "U6"])
            out = measure_case(tracing_to_input(t, pairs=pairs, case_id=f"DEV{i:03d}"), cfg)
            ge = out["rotation"]["g_estimate"]
            assert ge["components"] and all({"H", "b", "chi2_min", "log_weight"} <= set(c) for c in ge["components"])
            ests.append(ge)
            ambiguous += not seen["r"]["best_is_reported"]
    finally:
        D.fit_rotation = orig
    assert ambiguous >= 3                                  # the case the finding is about does occur here
    res = D.combine_g(ests)                                # К5: the product of the whole likelihoods on 0…1
    assert res["method"] == "grid_product" and res["n"] == 30 and res["n_axis"] == [30, 30]
    assert res["value"] == pytest.approx(list(g_true), abs=0.06)


def test_older_formats_of_one_combination_read_as_gaussians():
    """К5 replaced «1/SE² per axis» (it lost the correlation of g_x and g_y); files of 0.5.0 still combine — as
    Gaussians on the same grid: independent axes give the inverse-variance mean, the box only at the end."""
    ests = [{"components": [{"value": [1.1, 0.2], "se": [0.2, 0.3], "cov": [[0.04, 0.0], [0.0, 0.09]],
                             "weight": 1.0}]},
            {"value": [0.95, 0.1], "se": [0.4, 0.3]}]
    res = D.combine_g(ests)
    assert res["method"] == "grid_product"
    assert res["value"][0] == 1.0 and res["value"][1] == pytest.approx(0.15, abs=1e-6)


def test_mixture_of_one_gaussian_equals_the_gaussian():
    """The product reduces to the Gaussian product when every component is the same in each image."""
    one = {"value": [0.7, 0.2], "se": [0.1, 0.2], "cov": [[0.01, 0.0], [0.0, 0.04]], "weight": 0.5}
    ests = [{"components": [one, dict(one)]} for _ in range(4)]          # two identical halves → one Gaussian
    res = D.combine_g(ests)
    assert res["method"] == "grid_product"
    assert res["value"] == pytest.approx([0.7, 0.2], abs=1e-4)
    assert res["se_curvature"] == pytest.approx([0.05, 0.1], rel=1e-3)
    assert res["sd"][0] == pytest.approx(0.05, rel=0.02) and res["sd"][1] < 0.1    # y: the box cuts below 0


# 2 (medium) ------------------------------------------------------- «g determined» with almost no information
def _near_flat_pairs(dy_mm):
    h = 50.0
    om = np.array([math.sin(math.radians(1.0)), math.sin(math.radians(2.9))])
    g_true = np.array([1.0, 0.5])
    rho = np.array([[0.04, 0.007], [-0.04, 0.007 + dy_mm / 1440.0]])
    out = []
    for code, r, noise_y in zip("AB", rho, (+0.25, -0.25)):
        d = 2 * h * (g_true * r + om) + np.array([0.0, noise_y])
        out.append({"code": code, "d": d, "rho": r, "h_mu": h, "h_sd": 0.0, "sigma": [1.0, 1.0]})
    return out


def test_almost_undetermined_g_is_treated_as_undetermined():
    """Two pairs with equal ρ_y leave g_y undetermined; ρ_y 0.5 mm / D apart gives it SE ≈ 41 (Δχ² across the box ≈
    0.0006).  The report must not jump: the same φ range over g_y, not the box minimum the noise picks (before:
    φ [2.694, 2.694], level «none», not ambiguous — against [2.70, 3.10], «possible»)."""
    exact, near = (D.fit_rotation(_near_flat_pairs(dy), 0.0, FLAGS, refine_h=False) for dy in (0.0, 0.5))
    for fit in (exact, near):
        assert fit["g"]["determined"] is False and fit["ambiguous"] is True and fit["level_phi"] == "possible"
    assert near["phi_range_deg"] == pytest.approx(exact["phi_range_deg"], abs=0.02)
    # … while the accumulation still gets the weak estimate, with its large SE (a small weight)
    assert near["g"]["components"][0]["se"][1] > 10.0


def test_molars_only_range_holds_the_truth(cfg, typical):
    """Only U6 and L6 doubled (2.6 mm apart), unknown device: g carried with SE 16–9655 was «determined» at a corner
    and the ψ range missed the true 4° (reviewer's trial: [5.04, 6.87], «significant»)."""
    rng = np.random.default_rng(7)
    for trial in range(4):
        noise = {c: rng.normal(0.0, 0.3, (2, 2)) for c in ("U6", "L6")}
        pairs = bilateral_pairs(typical, cfg.geometry, 4.0, 2.0, g=(0.5, 0.5), codes=["U6", "L6"])
        pairs = {c: (a + noise[c][0], b + noise[c][1]) for c, (a, b) in pairs.items()}
        rot = measure_case(tracing_to_input(typical, pairs=pairs), cfg)["rotation"]
        assert rot["g_estimate"]["determined"] is False
        lo, hi = rot["psi_range_deg"]
        assert lo - 1e-6 <= 4.0 <= hi + 1e-6


# 3 (minor) -------------------------------------------------------- a zero S–N is no rough scale
def _s_on_n(cfg, typical, drop=()):
    pts = dict(typical)
    pts["N"] = typical["S"].copy()                         # S and N on one point
    doc = tracing_to_input(pts, pairs=bilateral_pairs(typical, cfg.geometry, 4.0, 2.0, codes=["Po", "Or", "Go"]))
    doc["scale"] = {"method": "none"}
    doc["image"]["pixel_aspect_y_over_x"] = 1.0
    for c in drop:
        doc["landmarks"].pop(c)
    return doc


def test_zero_s_n_gives_no_rough_scale(cfg, typical):
    """S and N on one pixel: a rough scale of 0 became 1 (pixels taken for mm, ψ 43°), with U1 — a division by 0."""
    out = measure_case(_s_on_n(cfg, typical, drop=("U1A",)), cfg, sigma_mm=0.5)
    assert out["uncertainty"]["rough_scale"] is None
    assert out["rotation"]["status"] == "not_determined" and out["rotation"]["reason"] == "no_scale"
    out = measure_case(_s_on_n(cfg, typical), cfg, sigma_mm=0.5)       # with U1: U1 alone, no division by 0
    rs = out["uncertainty"]["rough_scale"]
    assert rs["sources"] == ["U1"] and rs["units_per_mm"] > 0 and out["rotation"]["scale"] == "rough"


# 4 (minor) -------------------------------------------------------- draws without Ar and min_samples
def test_dropped_ar_draws_do_not_make_the_interval_unstable(cfg, typical):
    """samples = min_samples (500), ψ 3°: Л2 — the draws with the other Ar beyond Ba weigh 1, the rest q/2, so the
    effective number falls below n; more rounds bring it back to n (Л4) — the interval stays stable."""
    pairs = bilateral_pairs(typical, cfg.geometry, 3.0, 1.0, codes=["Po", "Or", "Co"])
    single = {c: "single" for c, d in cfg.landmarks.items() if d.get("bilateral") and c not in pairs}
    doc = tracing_to_input(typical, pairs=pairs, contours=single, projection_g=[1.0, 1.0],
                           source_to_midsagittal_mm=1440.0)
    out = measure_case(doc, cfg, sigma_mm=0.5, samples=500)
    u = out["measurements"]["N_S_Ar"]["uncertainty"]
    wd = out["uncertainty"]["weighted_draws"]["Ar"]
    assert u["status"] == "ok" and wd["beyond_limit_share"] > 0.0 and wd["ess"] >= 500 and wd["replenished"]
    assert u.get("n_effective", u["n_valid"]) >= 500
    assert not any(f.startswith("uncertainty_unstable") for f in out["flags"])


def test_unstable_interval_is_flagged(cfg, typical, monkeypatch):
    from dentalceph import uncertainty as U

    real = U.summarize

    def few(value, samples, kind, min_valid, weights=None):
        return real(value, samples, kind, 10 ** 9, weights=weights)      # never enough
    monkeypatch.setattr(U, "summarize", few)
    out = measure_case(tracing_to_input(typical), cfg, sigma_mm=0.5, samples=500)
    assert out["measurements"]["SNA"]["uncertainty"]["status"] == "unstable"
    assert "uncertainty_unstable:SNA" in out["flags"]


# 5 (minor) -------------------------------------------------------- DX without ImagerPixelSpacing, whatever else
@pytest.mark.parametrize("extra", [{}, {"pixel_spacing_convention_documented": True},
                                   {"nominal_scanned_pixel_spacing_mm": [0.11, 0.11]},
                                   {"calibration_type": "GEOMETRY", "calibration_plane": "midsagittal",
                                    "calibration_plane_source": "dicom_0028_0A04"}])
def test_dx_without_imager_spacing_is_always_flagged(cfg, typical, extra):
    doc = tracing_to_input(typical)
    doc["scale"].pop("imager_pixel_spacing_mm", None)
    doc["scale"].update(extra)
    doc["image"]["dicom_iod"] = "DX"
    out = measure_case(doc, cfg)
    assert "scale_dx_export_without_imager_pixel_spacing" in out["flags"]
    doc["scale"]["imager_pixel_spacing_mm"] = [0.11, 0.11]
    assert "scale_dx_export_without_imager_pixel_spacing" not in measure_case(doc, cfg)["flags"]


# 6 (minor) -------------------------------------------------------- the І4 hint only where it helps
def test_coincident_ar_hint_only_without_other_pairs_and_with_a_scale(cfg, typical):
    pairs = bilateral_pairs(typical, cfg.geometry, 4.0, 2.0, codes=["Go", "Or"])
    single = {c: "single" for c, d in cfg.landmarks.items() if d.get("bilateral") and c not in pairs}
    single["Ar"] = "coincident"
    doc = tracing_to_input(typical, pairs=pairs, contours=single, projection_g=[1.0, 1.0],
                           source_to_midsagittal_mm=1440.0)
    out = measure_case(doc, cfg, sigma_mm=0.5)
    assert out["rotation"]["mc_rotation"] == "joint_fit" and "ar_coincident_check_po_co" not in out["flags"]
    alone = {c: "single" for c, d in cfg.landmarks.items() if d.get("bilateral")}
    alone["Ar"] = "coincident"
    doc = tracing_to_input(typical, contours=alone)
    doc["scale"] = {"method": "none"}
    doc["image"]["pixel_aspect_y_over_x"] = 1.0
    for c in ("U1A", "S"):
        doc["landmarks"].pop(c)
    out = measure_case(doc, cfg, sigma_mm=0.5)                        # no scale at all: nothing Po could do
    assert out["rotation"]["reason"] == "no_scale" and "ar_coincident_check_po_co" not in out["flags"]


# weak tests ------------------------------------------------------------------------------------------------
def test_bjork_sum_agrees_with_the_reference_without_modulo(cfg):
    """The agreement test compares degrees modulo 360 — a lost or doubled offset_deg would pass there."""
    spec_ = importlib.util.spec_from_file_location("ref_measures", ROOT / "reference" / "ref_measures.py")
    rm = importlib.util.module_from_spec(spec_)
    spec_.loader.exec_module(rm)
    spec = rm.load_spec(str(CONFIGS))
    for s in random_tracings(50, seed=7):
        ours = float(evaluate(cfg, build_computed(s, cfg.computed), ["Bjork_sum"])["Bjork_sum"].value)
        theirs = rm.compute_all({c: (float(p[0]), float(p[1])) for c, p in s.items()}, spec)["Bjork_sum"]
        assert 330.0 < ours < 460.0 and abs(ours - theirs) < 1e-6


def test_phantom_variants_of_the_coverage_check(cfg):
    from dentalceph import validation as V

    ph = V.phantom(cfg, np.random.default_rng(4), scale_class="C")
    sc = ph.doc["scale"]
    assert sc["method"] == "pixel_spacing" and "imager_pixel_spacing_mm" not in sc and "calibration_type" not in sc
    out = measure_case(ph.doc, cfg)
    assert out["scale"]["source_class"] == "C" and out["scale"]["class_rule"] == "calibration_tags_absent"
    straight = V.phantom(cfg, np.random.default_rng(4), curved_ar=False)
    assert straight.ar_image["curvature"] == 0.0 and straight.ar_image["bend"] == 0.0
    base = straight.ar_image["base"]                    # straight up to the per-axis g of the device (≈ 10⁻⁵)
    assert abs(float(P.cross(P.unit(base[-1] - base[0]), P.unit(base[len(base) // 2] - base[0])))) < 1e-4
