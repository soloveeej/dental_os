"""Decisions И1–И5 (30.10.2026): what each changed, checked through the code."""

import math

import numpy as np
import pytest

from dentalceph import bilateral as B
from dentalceph.measure import InputError, measure_case
from dentalceph.phantoms import bilateral_pairs, tracing_to_input


def _m(out, mid):
    return out["measurements"][mid]


def _cfg_edit(config_copy, name, fn):
    from dentalceph.config import load_config

    config_copy.edit(name, fn)
    return load_config(config_copy.root)


def _doc(typical, pairs=None, **kw):
    return tracing_to_input(typical, pairs=pairs, projection_g=[1.0, 1.0], source_to_midsagittal_mm=1440.0, **kw)


SINGLE_CONTOUR = ("FMA", "SN_FH", "IMPA", "N_S_Ar", "S_Ar_Go", "Ar_Go_Me", "SN_FOP", "Wits")
MIDLINE_ONLY = ("SNA", "SNB", "ANB", "U1_SN", "U1_L1", "SN_PP")


# ---------------------------------------------------------------------------- И1 (б)
def test_no_projection_error_term_by_default(cfg):
    pe = cfg.geometry["projection_error_deg"]
    assert pe["bands"] == [] and pe["no_z_above_deg"] == 10.0


# ---------------------------------------------------------------------------- И2
def test_neighbour_asymmetry_sd(cfg, typical):
    """Premolars — the molar values, MT — as Go, RP — between Go and the condyle by height (as h in З8)."""
    tab = cfg.geometry["asymmetry_sd_mm"]
    row = lambda c: np.array([tab["horizontal"][c], tab["vertical"][c]])
    for code, like in (("UPM", "U6"), ("LPM", "L6"), ("MT", "Go")):
        sd, borrowed = B.asymmetry_sd(cfg, code, typical, 0.0)
        assert borrowed and np.allclose(sd, row(like)), code
    sd, borrowed = B.asymmetry_sd(cfg, "RP", typical, 0.0)
    frac = (typical["RP"][1] - typical["Go"][1]) / (typical["Ar"][1] - typical["Go"][1])
    assert borrowed and 0.0 < frac < 1.0
    assert np.allclose(sd, row("Go") + frac * (row("Ar") - row("Go")))
    assert row("Go")[0] < sd[0] < 2.01                              # horizontal SD grows towards the condyle's 2.01
    sd_go, own = B.asymmetry_sd(cfg, "Go", typical, 0.0)
    assert not own and np.allclose(sd_go, row("Go"))


# ---------------------------------------------------------------------------- И3
def test_ar_shift_is_about_one_ramus_doubling_on_the_typical_geometry(cfg_keep, typical):
    """t ≈ 1.0–1.2·|w| (≈ 1.03 on Ar → Ba ≈ 30–35°, ramus ≈ 105°) — computed from the points, not a constant;
    the typical tracing (Ar → Ba ≈ 34°) gives ≈ 1.0."""
    cfg = cfg_keep        # К1 safeguard off: the geometry of Ar at a significant rotation
    out = measure_case(_doc(typical, bilateral_pairs(typical, cfg.geometry, 5.0, codes=["Go"])), cfg)
    assert 0.95 <= out["doubling"]["Ar"]["shift_over_half_doubling"] <= 1.2


def test_co_pair_keeps_the_ar_pair_out_of_the_fit(cfg, typical):
    out = measure_case(_doc(typical, bilateral_pairs(typical, cfg.geometry, 4.0, codes=["Co", "Ar", "Go"])), cfg)
    assert "Ar" not in out["rotation"]["pairs_used"] and {"Co", "Go"} <= set(out["rotation"]["pairs_used"])
    assert out["doubling"]["Ar"]["not_in_fit_reason"] == "same_structure_as_Co"


# ---------------------------------------------------------------------------- И4 (б): no pair
def test_without_pairs_single_contour_measures_have_no_interval(cfg, typical):
    """Value and z without an interval, flag «rotation not estimated»; midline-only measures keep intervals."""
    out = measure_case(tracing_to_input(typical), cfg, sigma_mm=0.5)
    assert out["rotation"]["status"] == "not_determined" and "intervals_withheld:rotation_not_estimated" in out["flags"]
    for mid in SINGLE_CONTOUR:
        u = _m(out, mid)["uncertainty"]
        assert u["status"] == "not_estimated" and u["reason"] == "rotation_not_estimated", mid
        assert _m(out, mid)["value"] is not None
    nsar = _m(out, "N_S_Ar")                                       # value and z, no interval (review И)
    assert nsar["value"] is not None and nsar["norm"]["z"] is not None and nsar["uncertainty"]["status"] == "not_estimated"
    for mid in MIDLINE_ONLY:
        assert _m(out, mid)["uncertainty"]["status"] == "ok", mid
    assert any("значення і z без інтервалу" in m for m in out["messages_uk"])


def test_former_geometric_only_rule_stays_for_the_comparison(config_copy, typical):
    cfg2 = _cfg_edit(config_copy, "uncertainty.yaml", lambda d: d.update(without_rotation="geometric_only"))
    out = measure_case(tracing_to_input(typical), cfg2, sigma_mm=0.5)
    assert all(_m(out, mid)["uncertainty"]["status"] == "ok" for mid in SINGLE_CONTOUR)
    assert "intervals_withheld:rotation_not_estimated" not in out["flags"]


def test_lone_ar_pair_estimates_no_omega(cfg, typical):
    """И3, И4: a pair of Ar is one number along the base — no ω for the Monte-Carlo, so as without a pair."""
    doc = tracing_to_input(typical, pairs=bilateral_pairs(typical, cfg.geometry, 4.0, codes=["Ar"]))
    out = measure_case(doc, cfg, sigma_mm=0.5)
    assert out["rotation"]["mc_rotation"] == "lone_ar_pair" and out["rotation"]["alternatives"] is None
    assert _m(out, "FMA")["uncertainty"]["reason"] == "rotation_not_estimated"
    assert _m(out, "SNA")["uncertainty"]["status"] == "ok"


# ---------------------------------------------------------------------------- И4: «coincide» vs «not visible»
def test_coincident_contours_are_a_pair_with_zero_separation(cfg, typical):
    """A well positioned head: Po's two contours coincide — direct evidence of no rotation, not «no pair»."""
    rest = {c: "single" for c, d in cfg.landmarks.items() if d.get("bilateral")}
    single = measure_case(_doc(typical, contours=rest), cfg, sigma_mm=0.5)
    assert single["rotation"]["status"] == "not_determined"
    assert _m(single, "FMA")["uncertainty"]["reason"] == "rotation_not_estimated"
    co = measure_case(_doc(typical, contours={**rest, "Po": "coincident"}), cfg, sigma_mm=0.5)
    rot = co["rotation"]
    assert rot["status"] == "ok" and rot["pairs_used"] == ["Po"] and rot["mc_rotation"] == "single_pair_tied"
    assert co["doubling"]["Po"]["coincident"] is True and co["landmarks"]["Po"]["contours"] == "coincident"
    assert co["landmarks"]["Or"]["contours"] == "single" and "contours" not in co["landmarks"]["S"]
    # d = 0 = 2h·(g ⊙ ρ + ω): ω = −g ⊙ ρ — tiny for Po (the ear rods sit by it)
    assert rot["psi_deg"] < 0.3 and rot["level"] == "none"
    assert _m(co, "FMA")["uncertainty"]["status"] == "ok"
    assert "contours_not_stated" not in co["flags"]


def test_coincident_point_keeps_the_sigma_of_one_point(config_copy, typical):
    """One point marked on the merged contour: its σ is that of a point, not σ / √2 of the midpoint of two traced
    contours — with σ only on Po, SN–FH widens by √2."""
    cfg2 = _cfg_edit(config_copy, "uncertainty.yaml",
                     lambda d: d["sigma_mm"].update(default=1e-6, per_landmark={"Po": 0.5}, source="тест"))
    pairs = bilateral_pairs(typical, cfg2.geometry, 0.0, codes=["Go", "Or"])
    q = typical["Po"]
    two = measure_case(_doc(typical, {**pairs, "Po": (q, q)}), cfg2, samples=4000)
    co = measure_case(_doc(typical, pairs, contours={"Po": "coincident"}), cfg2, samples=4000)
    assert co["doubling"]["Po"]["coincident"] is True and "Po" in co["rotation"]["pairs_used"]
    ratio = _m(co, "SN_FH")["uncertainty"]["sd"] / _m(two, "SN_FH")["uncertainty"]["sd"]
    assert ratio == pytest.approx(math.sqrt(2.0), rel=0.05)


@pytest.mark.parametrize("edit,msg", [
    (lambda d: d["landmarks"]["S"].update(contours="single"), "лише для двобічної"),
    (lambda d: d["landmarks"]["Go"].update(contours="coincident", pair_px=[[100.0, 100.0], [110.0, 100.0]]),
     "лише для двобічної"),
    (lambda d: d["landmarks"]["Po"].update(contours="coincident", px=None), "потрібна px"),
])
def test_contours_field_is_checked(cfg, typical, edit, msg):
    doc = tracing_to_input(typical)
    edit(doc)
    with pytest.raises(InputError, match=msg):
        measure_case(doc, cfg)


def test_unstated_contours_are_read_as_single_with_a_flag(cfg, typical):
    out = measure_case(tracing_to_input(typical), cfg, sigma_mm=0.5)
    assert "contours_not_stated" in out["flags"]
    a = next(x for x in out["assumptions"] if x["parameter"] == "contours")
    assert a["status"] == "assumed" and a["value"].startswith("unstated_as_single:") and "Po" in a["value"]
    assert any("contours: coincident" in m for m in out["messages_uk"])
    single = {c: "single" for c, d in cfg.landmarks.items() if d.get("bilateral")}
    out = measure_case(tracing_to_input(typical, contours=single), cfg, sigma_mm=0.5)
    assert "contours_not_stated" not in out["flags"] and "contours" not in {x["parameter"] for x in out["assumptions"]}


# ---------------------------------------------------------------------------- И5.6: weights of the solutions
def test_solution_weights_follow_the_likelihood(cfg, typical):
    """И5: weights ∝ exp(−Δχ²/2) — exact when g is known and h is not refined (then the integral over ω is the
    same for every combination of signs); Δχ² < 4 only marks the solution plausible."""
    from dentalceph.geometry import doubling as D

    pairs = bilateral_pairs(typical, cfg.geometry, 5.0, codes=["Go", "U6"])
    out = measure_case(_doc(typical, pairs), cfg)
    assert len(out["rotation"]["alternatives"]) >= 2
    fp = [{"code": c, "d": b - a, "rho": ((a + b) / 2 - (typical["Po"] + np.array([2.3, -10.3]))) / 1440.0,
           "h_mu": {"Go": 48.8, "U6": 28.2}[c], "h_sd": 0.0, "sigma": np.array([1.2, 1.1])}
          for c, (a, b) in pairs.items()]
    fit = D.fit_rotation(fp, 0.0, {"possible": 3.0, "significant": 5.0}, g_fixed=[1.0, 1.0], refine_h=False)
    sols = sorted(fit["solutions"], key=lambda x: x["delta_chi2"])
    assert sols[0]["delta_chi2"] == pytest.approx(0.0, abs=1e-12) and len(sols) >= 2
    for x in sols[1:]:
        assert x["weight"] / sols[0]["weight"] == pytest.approx(math.exp(-0.5 * x["delta_chi2"]), rel=1e-6)
        assert x["plausible"] == (x["delta_chi2"] < 4.0)
    assert math.exp(-0.5 * 4.0) == pytest.approx(1 / 7.39, rel=1e-3)


def test_former_equal_weights_stay_for_the_comparison(config_copy, typical):
    cfg2 = _cfg_edit(config_copy, "uncertainty.yaml", lambda d: d.update(solution_weights="equal_plausible"))
    out = measure_case(_doc(typical, bilateral_pairs(typical, cfg2.geometry, 0.0)), cfg2)
    w = [a["weight"] for a in out["rotation"]["alternatives"] if a["weight"] > 0]
    assert all(a["plausible"] for a in out["rotation"]["alternatives"] if a["weight"] > 0)
    assert np.allclose(w, w[0])


# ---------------------------------------------------------------------------- И5.4: class of the scale source
def _scaled(typical, **scale):
    doc = tracing_to_input(typical)
    for k in ("imager_pixel_spacing_mm",):
        doc["scale"].pop(k, None)
    doc["scale"].update(scale)
    return doc


@pytest.mark.parametrize("scale,cls,rule", [
    # PixelSpacing = ImagerPixelSpacing: the detector step — M from (0018,1114) or the profile → B, else C
    ({"pixel_spacing_mm": [0.11, 0.11], "imager_pixel_spacing_mm": [0.11, 0.11], "magnification": 1.1,
      "magnification_source": "dicom_0018_1114"}, "B", "pixel_spacing_is_detector_spacing"),
    ({"pixel_spacing_mm": [0.11, 0.11], "imager_pixel_spacing_mm": [0.11, 0.11]}, "C",
     "pixel_spacing_is_detector_spacing_without_magnification"),
    # ≠, the ratio within the ceph magnification → B with a flag; outside → C
    ({"imager_pixel_spacing_mm": [0.108, 0.108]}, "B", "pixel_spacing_ratio_in_ceph_range"),
    ({"imager_pixel_spacing_mm": [0.116, 0.116]}, "B", "pixel_spacing_ratio_in_ceph_range"),
    ({"imager_pixel_spacing_mm": [0.125, 0.125]}, "C", "pixel_spacing_ratio_outside_ceph_range"),
    ({"imager_pixel_spacing_mm": [0.105, 0.105]}, "C", "pixel_spacing_ratio_outside_ceph_range"),
    # none of the three tags (type, ImagerPixelSpacing, NominalScannedPixelSpacing) → C, unless the device profile
    # documents the convention (І1)
    ({}, "C", "calibration_tags_absent"),
    ({"pixel_spacing_convention_documented": True}, "B", "pixel_spacing_convention_from_profile"),
    # GEOMETRY: A only with the mid-sagittal plane or the ear-rod axis named; else B
    ({"imager_pixel_spacing_mm": [0.11, 0.11], "calibration_type": "GEOMETRY"}, "B", "geometry_plane_not_named"),
    ({"imager_pixel_spacing_mm": [0.11, 0.11], "calibration_type": "GEOMETRY", "calibration_plane": "other"}, "B",
     "geometry_plane_not_named"),
    ({"imager_pixel_spacing_mm": [0.11, 0.11], "calibration_type": "GEOMETRY", "calibration_plane": "midsagittal",
      "calibration_plane_source": "dicom_0028_0A04"}, "A", "geometry_midsagittal"),
    ({"imager_pixel_spacing_mm": [0.11, 0.11], "calibration_type": "GEOMETRY", "calibration_plane": "ear_rod_axis",
      "calibration_plane_source": "device_profile"}, "A", "geometry_ear_rod_axis"),
    ({"imager_pixel_spacing_mm": [0.125, 0.125], "calibration_type": "GEOMETRY", "calibration_plane": "midsagittal"},
     "C", "pixel_spacing_ratio_outside_ceph_range"),
    # FIDUCIAL and manual: A only for the nasion-relator ruler; else B
    ({"imager_pixel_spacing_mm": [0.11, 0.11], "calibration_type": "FIDUCIAL", "calibration_object": "other"}, "B",
     "fiducial_other_object"),
    ({"imager_pixel_spacing_mm": [0.11, 0.11], "calibration_type": "FIDUCIAL",
      "calibration_object": "nasion_relator_ruler"}, "A", "fiducial_nasion_relator_ruler"),
    ({"method": "manual", "calibration_object": "other"}, "B", "manual_other_object"),
    ({"method": "manual", "calibration_object": "nasion_relator_ruler"}, "A", "manual_nasion_relator_ruler"),
])
def test_scale_class_rules(cfg, typical, scale, cls, rule):
    out = measure_case(_scaled(typical, **scale), cfg)
    assert out["scale"]["source_class"] == cls and out["scale"]["class_rule"] == rule, out["scale"]
    if cls == "C":
        assert f"scale_class_c:{rule}" in out["flags"] and _m(out, "Wits")["value"] is None
        assert _m(out, "SNA")["value"] == pytest.approx(82.0, abs=1e-6)       # angles stay
    else:
        assert out["scale"]["status"] == "absolute" and _m(out, "Wits")["value"] is not None


def test_detector_spacing_is_divided_by_m(cfg, typical):
    """PixelSpacing = ImagerPixelSpacing = 0.11 mm with M = 1.1: the module uses 0.1 mm — the same mm as a calibrated
    file with 0.1 mm."""
    base = measure_case(tracing_to_input(typical), cfg)
    doc = _scaled(typical, pixel_spacing_mm=[0.11, 0.11], imager_pixel_spacing_mm=[0.11, 0.11], magnification=1.1)
    out = measure_case(doc, cfg)
    assert out["scale"]["spacing_mm"]["x"] == pytest.approx(0.1) and "pixel_spacing_divided_by_magnification" in out["flags"]
    assert _m(out, "Wits")["value"] == pytest.approx(_m(base, "Wits")["value"], abs=1e-9)
    assert any("поділено на M" in m for m in out["messages_uk"])


def test_calibration_type_without_imager_spacing_follows_the_type(cfg, typical):
    """І1: «cannot be determined» only without all three tags — a calibration type declares the step calibrated, so
    the type rules decide (no longer a reading to confirm); in DX ImagerPixelSpacing is type 1, so without it the
    export is truncated — a flag, the same rules."""
    for iod, flagged in (("SC", False), ("DX", True), (None, False)):
        doc = _scaled(typical, calibration_type="GEOMETRY", calibration_plane="midsagittal",
                      calibration_plane_source="dicom_0028_0A04")
        doc["image"]["dicom_iod"] = iod
        out = measure_case(doc, cfg)
        assert out["scale"]["source_class"] == "A" and out["scale"]["class_rule"] == "geometry_midsagittal"
        assert "scale_class" not in {a["parameter"] for a in out["assumptions"]}
        assert ("scale_dx_export_without_imager_pixel_spacing" in out["flags"]) == flagged, iod


@pytest.mark.parametrize("scale,cls,rule", [
    # NominalScannedPixelSpacing — the step on a digitised film (film mm with magnification): as ImagerPixelSpacing
    ({"pixel_spacing_mm": [0.11, 0.11], "nominal_scanned_pixel_spacing_mm": [0.11, 0.11], "magnification": 1.1},
     "B", "pixel_spacing_is_film_spacing"),
    ({"pixel_spacing_mm": [0.11, 0.11], "nominal_scanned_pixel_spacing_mm": [0.11, 0.11]}, "C",
     "pixel_spacing_is_film_spacing_without_magnification"),
    ({"nominal_scanned_pixel_spacing_mm": [0.11, 0.11]}, "B", "pixel_spacing_ratio_in_ceph_range"),
    ({"nominal_scanned_pixel_spacing_mm": [0.13, 0.13]}, "C", "pixel_spacing_ratio_outside_ceph_range"),
])
def test_nominal_scanned_pixel_spacing_rules(cfg, typical, scale, cls, rule):
    for acq in (None, "film_scan"):                    # a digitised film with the tag: the DICOM rules, not «C» (З7)
        doc = _scaled(typical, **scale)
        doc["image"]["acquisition"] = acq
        doc["image"]["dicom_iod"] = "SC"
        out = measure_case(doc, cfg)
        assert out["scale"]["source_class"] == cls and out["scale"]["class_rule"] == rule, (acq, out["scale"])
        if cls == "B":
            assert _m(out, "Wits")["value"] == pytest.approx(_m(measure_case(tracing_to_input(typical), cfg), "Wits")
                                                             ["value"], abs=1e-9)
    doc = _scaled(typical)                                 # a film scan without the tag: З7 as before
    doc["image"]["acquisition"] = "film_scan"
    assert measure_case(doc, cfg)["scale"]["class_rule"] == "film_without_ruler"


def test_ratio_band_comes_from_the_config(config_copy, typical):
    cfg2 = _cfg_edit(config_copy, "geometry.yaml", lambda d: d.update(pixel_spacing_to_imager_ratio=[1.12, 1.16]))
    out = measure_case(tracing_to_input(typical), cfg2)                 # the phantom's ratio 1.10
    assert out["scale"]["class_rule"] == "pixel_spacing_ratio_outside_ceph_range"
    assert any("1,12–1,16" in m for m in out["messages_uk"])


def test_cbct_synthetic_ceph_is_class_a_with_a_flag(cfg, typical):
    doc = _scaled(typical)
    doc["image"]["acquisition"] = "cbct_synthetic"
    out = measure_case(doc, cfg)
    assert out["scale"]["source_class"] == "A" and "scale_class_a:cbct_synthetic" in out["flags"]


# ---------------------------------------------------------------------------- И1: the width, not only the coverage
@pytest.mark.parametrize("base_deg", [34.0, 50.0])
def test_single_ar_interval_stays_bounded_on_a_steep_base(cfg, typical, base_deg):
    """Found on 5000 phantoms (0.4.0): with a single contour of Ar, a large rotation and a steep cranial base the
    intervals of N–S–Ar reached 50–120° — u taken from the corrected Ar fed the shift back into u (І2).  With u of
    the visible contour the interval stays bounded; where too many draws put the second Ar beyond Ba, Ar is «not
    determined» instead (test_decisions_i)."""
    pts = dict(typical)
    a = math.radians(base_deg)
    pts["Ba"] = typical["Ar"] + 11.0 * np.array([-math.cos(a), -math.sin(a)])      # Ar → Ba, below the horizontal
    pairs = bilateral_pairs(pts, cfg.geometry, 2.5, codes=["Po", "Or", "Co"])
    single = {c: "single" for c, d in cfg.landmarks.items() if d.get("bilateral")}
    out = measure_case(_doc(pts, pairs, contours=single), cfg, sigma_mm=0.5, samples=2000)
    m = _m(out, "N_S_Ar")
    if m["status"] == "ok":
        w = m["uncertainty"]["ci95"]
        assert w[1] - w[0] < 25.0
    else:
        assert m["hidden_reason"] == "Ar:shift_unstable"
