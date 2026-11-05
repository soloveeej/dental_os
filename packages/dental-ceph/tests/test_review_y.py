"""Findings of the independent review of the И1–И5 code (30.10.2026) and the tests it asked for."""

import copy
import math

import numpy as np
import pytest

from dentalceph import validation as V
from dentalceph.measure import measure_case
from dentalceph.phantoms import bilateral_pairs, tracing_to_input


def _m(out, mid):
    return out["measurements"][mid]


def _bil(cfg):
    return [c for c, d in cfg.landmarks.items() if d.get("bilateral")]


def _doc(typical, pairs=None, contours=None, g=(1.0, 1.0), dist=1440.0, **kw):
    return tracing_to_input(typical, pairs=pairs, projection_g=None if g is None else list(g),
                            source_to_midsagittal_mm=dist, contours=contours, **kw)


def _single_except(cfg, *codes):
    return {c: "single" for c in _bil(cfg) if c not in codes}


def _cfg_edit(config_copy, name, fn):
    from dentalceph.config import load_config

    config_copy.edit(name, fn)
    return load_config(config_copy.root)


# 1 (serious) ------------------------------------------------------- one pair: the tilt is not 0 anywhere
@pytest.mark.parametrize("code", ["Po", "Or"])
def test_one_pair_tilt_reaches_the_flags_the_10_deg_rule_and_the_predicted_doubling(cfg, typical, code):
    """И4 (г) + И1 (б): a Po (or Or) pair with ψ = 2°, φ = 11° (total 11.2°) — the tilt is reported, flagged, the
    angles lose z, and a single contour's predicted doubling carries the tilt."""
    pairs = bilateral_pairs(typical, cfg.geometry, 2.0, 11.0, codes=[code])
    out = measure_case(_doc(typical, pairs, _single_except(cfg, code)), cfg, sigma_mm=0.3)
    rot = out["rotation"]
    assert rot["phi_deg"] == pytest.approx(11.0, abs=1e-6) and rot["level_phi"] == "significant"
    assert {"tilt_significant", "rotation_over_10_deg"} <= set(out["flags"])
    assert _m(out, "SNA")["norm"]["z"] is None and _m(out, "SNA")["norm"]["reason"] == "head_rotation_over_10_deg"
    other = "Or" if code == "Po" else "Po"
    true = bilateral_pairs(typical, cfg.geometry, 2.0, 11.0, codes=[other])[other]
    assert np.allclose(out["doubling"][other]["predicted_mm"], true[1] - true[0], atol=0.05)


# 2 ------------------------------------------------------------------ the range of half-lengths: plausible only
def test_half_length_range_is_over_the_plausible_solutions(cfg, typical, monkeypatch):
    """The range must not change when the implausible solutions (Δχ² ≥ 4, weighed only by the Monte-Carlo) are
    dropped altogether."""
    from dentalceph.geometry import doubling as D

    pairs = bilateral_pairs(typical, cfg.geometry, 2.0, codes=["Go", "U6"])
    doc = _doc(typical, pairs, _single_except(cfg, "Go", "U6"), g=None, dist=None)      # unknown g
    out = measure_case(doc, cfg)
    assert any(not a["plausible"] for a in out["rotation"]["alternatives"])
    monkeypatch.setattr(D, "MC_DELTA_MAX", 4.0)
    only = measure_case(doc, cfg)
    assert all(a["plausible"] for a in only["rotation"]["alternatives"])
    for c in ("MT", "Or", "Po"):
        assert out["doubling"][c].get("half_length_range_mm") == only["doubling"][c].get("half_length_range_mm"), c


# 3 ------------------------------------------------------------------ a lone Ar pair: no claims about intervals
def test_lone_ar_pair_does_not_claim_a_rotation_in_the_intervals(cfg, typical):
    pairs = bilateral_pairs(typical, cfg.geometry, 4.0, codes=["Ar"])
    out = measure_case(_doc(typical, pairs, _single_except(cfg, "Ar")), cfg, sigma_mm=0.5)
    rot = out["rotation"]
    assert rot["mc_rotation"] == "lone_ar_pair" and rot["probabilities"] is None and rot["alternatives"] is None
    assert out["uncertainty"]["single_contour_mixture"] is None and "Po" in out["uncertainty"]["intervals_withheld"]
    assert "intervals_withheld:rotation_not_estimated" in out["flags"] and "tilt_not_estimated" in out["flags"]
    assert not any("обидва варіанти" in m or "обидва боки порівну" in m for m in out["messages_uk"])
    assert any("в інтервалах ротацію не оцінено" in m for m in out["messages_uk"])


# 4 ------------------------------------------------------------------ a film with the nasion-relator ruler
@pytest.mark.parametrize("acq", ["film_scan", "film_photo"])
def test_film_measured_on_the_nasion_relator_ruler_is_class_a(cfg, typical, acq):
    doc = tracing_to_input(typical)
    doc["scale"].update(method="manual", calibration_object="nasion_relator_ruler")
    doc["scale"].pop("imager_pixel_spacing_mm")
    doc["image"].update(acquisition=acq, perspective_corrected=True, aspect_error_rel=0.02)
    out = measure_case(doc, cfg)
    assert out["scale"]["source_class"] == "A" and out["scale"]["class_rule"] == "manual_nasion_relator_ruler"
    doc["scale"]["calibration_object"] = "other"
    assert measure_case(doc, cfg)["scale"]["class_rule"] == "film_without_ruler"


# 5, 6 -------------------------------------------------------------- unstated contours without a trusted scale
def test_unstated_contours_are_reported_without_a_trusted_scale_too(cfg, typical):
    doc = _doc(typical, contours=_single_except(cfg, "Po", "Or"))
    doc["scale"] = {"method": "none"}
    out = measure_case(doc, cfg, sigma_mm=0.5)                     # Monte-Carlo on the rough scale
    assert "contours_not_stated" in out["flags"] and _m(out, "SN_FH")["uncertainty"]["reason"] == "rotation_not_estimated"
    a = next(x for x in out["assumptions"] if x["parameter"] == "contours")
    assert a["value"] == "unstated_as_single:Or,Po"
    msg = next(m for m in out["messages_uk"] if "не вказано, чи два контури збігаються" in m)
    assert "ротацію буде оцінено" not in msg and "Po, Co чи Or" in msg      # no promise for Ar (И3, question І4)
    co = measure_case({**doc, "landmarks": {**doc["landmarks"], "Po": {**doc["landmarks"]["Po"], "contours": "coincident"},
                                            "Or": {**doc["landmarks"]["Or"], "contours": "coincident"}}}, cfg, sigma_mm=0.5)
    assert _m(co, "SN_FH")["uncertainty"]["status"] == "ok" and "contours_not_stated" not in co["flags"]


def test_coincident_ar_alone_is_still_one_number(cfg, typical):
    """Question І4: a coincident Ar says ψ ≈ 0 but nothing of the tilt — as a lone Ar pair (no ω)."""
    out = measure_case(_doc(typical, contours={**_single_except(cfg), "Ar": "coincident"}), cfg, sigma_mm=0.5)
    assert out["rotation"]["mc_rotation"] == "lone_ar_pair"
    assert _m(out, "FMA")["uncertainty"]["reason"] == "rotation_not_estimated"


# 7 ------------------------------------------------------------------ the tied ω does not follow the file order
@pytest.mark.parametrize("code", ["Go", "Po"])
def test_tied_omega_does_not_depend_on_the_order_of_the_contours(cfg, typical, code):
    pairs = bilateral_pairs(typical, cfg.geometry, 4.0, 2.0, codes=[code])
    d1 = _doc(typical, pairs, _single_except(cfg, code), g=None, dist=None)
    d2 = copy.deepcopy(d1)
    d2["landmarks"][code]["pair_px"] = d2["landmarks"][code]["pair_px"][::-1]
    o1, o2 = measure_case(d1, cfg, sigma_mm=0.5), measure_case(d2, cfg, sigma_mm=0.5)
    assert o1["rotation"]["mc_rotation"] == "single_pair_tied"
    for mid in ("SN_FH", "FMA", "S_Ar_Go", "SN_FOP", "Bjork_sum"):
        # (S–Ar–Go: Ar with one contour at ψ 4° is «not determined» since І2 — the same either way)
        assert _m(o1, mid)["status"] == _m(o2, mid)["status"], mid
        assert (_m(o1, mid)["uncertainty"] or {}).get("ci95") == (_m(o2, mid)["uncertainty"] or {}).get("ci95"), mid


# 8 ------------------------------------------------------------------ duplicates merged before the cap of 64
def test_coincident_duplicates_do_not_crowd_out_a_real_alternative(cfg, typical, monkeypatch):
    """Unknown g, a Go pair and 9 coincident pairs (2^10 sign combinations, each solution 512 times): with the cap
    of 64 distinct solutions the result equals the one without any cap (merging before the cut)."""
    from dentalceph.geometry import doubling as D

    co = ["Or", "Po", "Co", "U6", "L6", "UPM", "LPM", "RP", "MT"]
    d = np.array([2.5, 1.5])
    pairs = {"Go": (typical["Go"] - d / 2, typical["Go"] + d / 2)}
    contours = {c: ("coincident" if c in co else "single") for c in _bil(cfg) if c != "Go"}
    doc = _doc(typical, pairs, contours, g=None, dist=None)
    capped = measure_case(doc, cfg)["rotation"]["alternatives"]
    monkeypatch.setattr(D, "MC_MAX_SOLUTIONS", 10 ** 6)
    free = measure_case(doc, cfg)["rotation"]["alternatives"]
    assert len(capped) == len(free) >= 2
    for a, b in zip(capped, free):
        assert a["weight"] == pytest.approx(b["weight"], rel=1e-9) and a["delta_chi2"] == pytest.approx(b["delta_chi2"])


# 9 ------------------------------------------------------------------ З1 for pairs without the projection
def test_pairs_keep_the_midpoint_sigma_without_a_central_ray(cfg, typical):
    pairs = bilateral_pairs(typical, cfg.geometry, 0.0, codes=["Go", "Ar", "RP"])
    with_po = _doc(typical, pairs, _single_except(cfg, "Go", "Ar", "RP"))
    without = copy.deepcopy(with_po)
    del without["landmarks"]["Po"]
    a = measure_case(with_po, cfg, sigma_mm=0.5, samples=4000)
    b = measure_case(without, cfg, sigma_mm=0.5, samples=4000)
    assert b["rotation"]["reason"] == "no_central_ray"
    assert _m(b, "Ar_Go_Me")["uncertainty"]["sd"] == pytest.approx(_m(a, "Ar_Go_Me")["uncertainty"]["sd"], rel=0.05)


# 10 ----------------------------------------------------------------- a coincident point given with cov_px
def test_coincident_point_with_cov_px_is_one_point_in_the_fit_too(cfg, typical):
    contours = {**_single_except(cfg), "Po": "coincident"}
    a = measure_case(_doc(typical, contours=contours), cfg, sigma_mm=0.5)
    doc = _doc(typical, contours=contours)
    doc["landmarks"]["Po"]["cov_px"] = [[25.0, 0.0], [0.0, 25.0]]          # (0.5 mm)² at 0.1 mm per pixel
    b = measure_case(doc, cfg, sigma_mm=0.5)
    assert b["doubling"]["Po"]["fit_sigma_mm"] == pytest.approx(a["doubling"]["Po"]["fit_sigma_mm"], rel=1e-9)


# 11 ----------------------------------------------------------------- nothing listed that shaped nothing
def test_withheld_mixture_lists_none_of_its_parameters(cfg, typical):
    out = measure_case(_doc(typical, contours=_single_except(cfg)), cfg, sigma_mm=0.5)
    assert "intervals_withheld:rotation_not_estimated" in out["flags"]
    params = {a["parameter"] for a in out["assumptions"]}
    assert not {"asymmetry_sd_mm", "asymmetry_sd_like"} & params
    assert out["uncertainty"]["single_contour_mixture"] is None


# 12 ----------------------------------------------------------------- the one-pair message names the device
@pytest.mark.parametrize("g,text", [((1.0, 1.0), "g апарата"), (None, "g ~ U(0, 1)")])
def test_one_pair_message_names_what_g_is(cfg, typical, g, text):
    pairs = bilateral_pairs(typical, cfg.geometry, 4.0, codes=["Po"])
    out = measure_case(_doc(typical, pairs, _single_except(cfg, "Po"), g=g, dist=None if g is None else 1440.0), cfg)
    assert any(m.startswith("Два контури лише в Po") and text in m for m in out["messages_uk"])


# questions answered in code --------------------------------------------------------------------------------------
def test_geometry_plane_needs_its_source_for_class_a(cfg, typical):
    doc = tracing_to_input(typical)
    doc["scale"].update(calibration_type="GEOMETRY", calibration_plane="midsagittal")
    out = measure_case(doc, cfg)
    assert out["scale"]["source_class"] == "B" and "scale_calibration_plane_source_not_given" in out["flags"]
    doc["scale"]["calibration_plane_source"] = "device_profile"
    assert measure_case(doc, cfg)["scale"]["source_class"] == "A"


def test_calibration_type_beside_detector_spacing_is_a_flagged_conflict(cfg, typical):
    doc = tracing_to_input(typical)
    doc["scale"].update(pixel_spacing_mm=[0.11, 0.11], imager_pixel_spacing_mm=[0.11, 0.11], magnification=1.1,
                        calibration_type="GEOMETRY", calibration_plane="midsagittal",
                        calibration_plane_source="dicom_0028_0A04")
    out = measure_case(doc, cfg)
    assert out["scale"]["source_class"] == "B" and out["scale"]["class_rule"] == "pixel_spacing_is_detector_spacing"
    assert "scale_metadata_conflict:calibration_type_with_detector_spacing" in out["flags"]
    assert any("суперечать" in m for m in out["messages_uk"])


def test_ar_instability_flag_follows_the_configured_code_and_the_withholding(cfg, typical):
    pts = dict(typical)
    a = math.radians(50.0)
    pts["Ba"] = typical["Ar"] + 11.0 * np.array([-math.cos(a), -math.sin(a)])
    single = _single_except(cfg)
    # no pair: every single contour withheld — the flag would describe intervals that were never given
    out = measure_case(_doc(pts, contours=single), cfg, sigma_mm=0.5, samples=2000)
    assert "ar_shift_unstable" not in out["flags"] and _m(out, "N_S_Ar")["uncertainty"]["reason"] == "rotation_not_estimated"


# tests that passed for the wrong reason ---------------------------------------------------------------------------
def test_short_coverage_run_sees_the_rules_for_few_contours(cfg, config_copy):
    """The regression run must be able to fail when И4 regresses: with two contours rarely seen (0.15), the former
    rules (one pair — tilt 0, no pair — geometry only) leave the intervals with one pair or none far too narrow."""
    from dentalceph.config import load_config

    new = V.coverage(cfg, n=120, seed=7, samples=500, p_two=0.15)
    config_copy.edit("uncertainty.yaml", lambda d: d.update(single_pair_omega="tilt_zero", without_rotation="geometric_only"))
    old = V.coverage(load_config(config_copy.root), n=120, seed=7, samples=500, p_two=0.15)

    def few(r):
        cov = [(d["pooled"], d["intervals"]) for k, d in r["by_regime"].items() if k != "≥ 2 пари" and d["pooled"]]
        return sum(p * n for p, n in cov) / sum(n for _, n in cov)
    assert few(new) >= 0.92 and few(old) <= few(new) - 0.04, (few(new), few(old))
