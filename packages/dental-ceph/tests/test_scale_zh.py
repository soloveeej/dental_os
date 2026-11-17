"""Scale checks by source (Ж4), angles and z without a scale (Ж5), image sources from the TZ."""

import json
from pathlib import Path

import jsonschema
import numpy as np
import pytest

from dentalceph.measure import measure_case
from dentalceph.phantoms import bilateral_pairs, tracing_to_input

SCHEMA = json.loads((Path(__file__).resolve().parents[1] / "src" / "dentalceph" / "schema" / "ceph.schema.json")
                    .read_text(encoding="utf-8"))


def _m(out, mid):
    return out["measurements"][mid]


def _valid(out):
    jsonschema.validate(out, SCHEMA)
    json.dumps(out, allow_nan=False)
    return out


def _without_s(typical, **scale):
    doc = tracing_to_input(typical)
    del doc["landmarks"]["S"]
    doc["scale"].update(scale)
    return doc


def _scaled_u1(typical, factor):
    """U1 apex moved so that U1 is `factor` × its typical length (23.5 mm)."""
    pts = dict(typical)
    pts["U1A"] = typical["U1T"] + factor * (typical["U1A"] - typical["U1T"])
    return pts


# ---------------------------------------------------------------------------- Ж4, З6
@pytest.mark.parametrize("scale", [{"method": "ruler"},
                                   {"calibration_type": "GEOMETRY", "calibration_plane": "midsagittal",
                                    "calibration_plane_source": "dicom_0028_0A04"},
                                   {"calibration_type": "FIDUCIAL", "calibration_object": "nasion_relator_ruler"},
                                   {"method": "manual", "calibration_object": "nasion_relator_ruler"},
                                   {"sources_agreeing": 2}])
def test_class_a_without_s_is_checked_by_u1_when_it_can(cfg, typical, scale):
    """З6: class A — S–N or U1 if there is one; a failed check hides the mm; with neither the mm stay."""
    out = _valid(measure_case(_without_s(typical, **scale), cfg))
    assert out["scale"]["source_class"] == "A" and out["scale"]["status"] == "absolute"
    assert out["scale"]["checks"]["sn"]["status"] == "not_possible" and out["scale"]["checks"]["u1"]["status"] == "ok"
    assert "sn_check_not_possible" in out["flags"] and _m(out, "Wits")["value"] is not None
    doc = _without_s(typical, **scale)
    doc["patient"]["u1_status"] = "implant"
    out = _valid(measure_case(doc, cfg))
    assert out["scale"]["status"] == "absolute" and "scale_check_not_possible" in out["flags"]
    assert any("клас A" in m for m in out["messages_uk"])
    doc = tracing_to_input(_scaled_u1(typical, 1.6))
    del doc["landmarks"]["S"]
    doc["scale"].update(scale)
    assert measure_case(doc, cfg)["scale"]["hidden_reason"] == "u1_length_out_of_range"


@pytest.mark.parametrize("method,m", [("pixel_spacing", None), ("imager_spacing_magnification", 1.1),
                                      ("device_profile", None)])
def test_class_b_without_s_is_checked_by_u1(cfg, typical, method, m):
    doc = _without_s(typical, method=method, magnification=m)
    out = _valid(measure_case(doc, cfg))
    u1 = out["scale"]["checks"]["u1"]
    assert out["scale"]["source_class"] == "B" and out["scale"]["status"] == "absolute"
    assert u1["status"] == "ok" and u1["length_mm"] == pytest.approx(23.5) and u1["ratio"] == pytest.approx(1.0)
    assert {"scale_checked_by_u1", "u1_status_not_stated"} <= set(out["flags"])
    params = {a["parameter"] for a in out["assumptions"]}
    assert {"u1_length_check.ratio_band", "u1_status", "age_years"} <= params
    assert "scale_class" not in params                 # И5: these B classes are decided rules, not my readings


@pytest.mark.parametrize("scale,image,why", [
    ({"method": "dpi"}, {}, "dpi_tags"),
    ({"method": "device_profile", "frame_matches_native": False}, {}, "resized_image"),
    ({"method": "pixel_spacing", "calibration_type": "GEOMETRY"}, {"acquisition": "film_scan"}, "film_without_ruler"),
    ({"method": "pixel_spacing"}, {"acquisition": "film_photo", "perspective_corrected": True,
                                   "aspect_error_rel": 0.02}, "film_without_ruler"),
    ({"hidden_reason": "scale_sources_disagree"}, {}, "sources_disagree"),
])
def test_class_c_has_no_mm(cfg, typical, scale, image, why):
    doc = tracing_to_input(typical)
    doc["scale"].update(scale)
    doc["image"].update(image)
    out = _valid(measure_case(doc, cfg))
    assert out["scale"]["source_class"] == "C" and f"scale_class_c:{why}" in out["flags"]
    assert _m(out, "Wits")["value"] is None and _m(out, "SNA")["value"] is not None


def test_film_with_a_ruler_is_class_a(cfg, typical):
    doc = tracing_to_input(typical, scale_method="ruler")
    doc["image"].update(acquisition="film_scan")
    out = measure_case(doc, cfg)
    assert out["scale"]["source_class"] == "A" and _m(out, "Wits")["value"] is not None


def test_scale_sigma_in_the_monte_carlo(cfg, typical):
    """З6: class B — 1 % (verify); class A — from the input (ruler fit / half the disagreement)."""
    a = measure_case(tracing_to_input(typical, scale_method="ruler"), cfg, sigma_mm=0.05, samples=3000)
    b = measure_case(tracing_to_input(typical, scale_method="device_profile"), cfg, sigma_mm=0.05, samples=3000)
    assert a["scale"]["sigma_rel"] == 0.0 and "scale_sigma_not_given" in a["flags"]
    assert b["scale"]["sigma_rel"] == 0.01 and b["uncertainty"]["scale_sigma_rel"] == 0.01
    assert "scale_sigma_rel.B" in {x["parameter"] for x in b["assumptions"]}
    # a midline length of ≈ 1 cm (no bilateral point, so no single-contour mixture to drown it): 1 % shows
    wa, wb = (_m(x, "U_alveolus_width")["uncertainty"]["sd"] for x in (a, b))
    assert wb > 1.1 * wa
    l1 = _m(b, "L1_APog")
    assert l1["uncertainty"]["sd"] > 0
    doc = tracing_to_input(typical, scale_method="ruler")
    doc["scale"]["sigma_rel"] = 0.03
    c = measure_case(doc, cfg, sigma_mm=0.05, samples=3000)
    assert c["scale"]["sigma_rel_source"] == "input" and "scale_sigma_not_given" not in c["flags"]


@pytest.mark.parametrize("factor,ok", [(0.69, False), (0.72, True), (1.38, True), (1.42, False), (1.6, False)])
def test_u1_ratio_band(cfg, typical, factor, ok):
    doc = tracing_to_input(_scaled_u1(typical, factor))
    del doc["landmarks"]["N"]
    out = measure_case(doc, cfg)
    assert (out["scale"]["status"] == "absolute") == ok
    if not ok:
        assert out["scale"]["hidden_reason"] == "u1_length_out_of_range" and _m(out, "Wits")["value"] is None
        assert out["coordinates"]["units"] == "relative"


@pytest.mark.parametrize("status", ["crown", "implant", "missing"])
def test_no_natural_u1_hides_mm(cfg, typical, status):
    doc = _without_s(typical)
    doc["patient"]["u1_status"] = status
    out = _valid(measure_case(doc, cfg))
    assert out["scale"]["status"] == "hidden" and out["scale"]["hidden_reason"] == "no_scale_check"
    assert out["scale"]["checks"]["u1"] == {"status": "not_possible", "reason": f"u1_{status}"}
    assert _m(out, "Wits")["status"] == "hidden_no_scale" and _m(out, "SNB")["value"] is None   # SNB needs S


def test_failed_sn_check_rejects_any_source(cfg, typical):
    pts = {k: v * 1.5 for k, v in typical.items()}            # exported 1.5× too large
    for scale in ({"method": "ruler"}, {"calibration_type": "GEOMETRY"}, {}):
        doc = tracing_to_input(pts)
        doc["scale"].update(scale)
        out = measure_case(doc, cfg)
        assert out["scale"]["status"] == "rejected" and out["scale"]["hidden_reason"] == "sn_length_out_of_range"


def test_imager_spacing_without_magnification_is_no_scale(cfg, typical):
    doc = tracing_to_input(typical, spacing_mm=(0.12, 0.1))
    doc["scale"].update(method="imager_spacing_magnification", magnification=None)
    out = _valid(measure_case(doc, cfg))
    assert out["scale"]["status"] == "none" and "imager_spacing_without_magnification" in out["flags"]
    # the pixel grid is still known: angles are exact, no aspect assumption (Ж5)
    assert out["scale"]["pixel_aspect_assumed"] is False and "pixel_aspect_assumed_square" not in out["flags"]
    ref = measure_case(tracing_to_input(typical, spacing_mm=(0.12, 0.1)), cfg)
    assert _m(out, "SNA")["value"] == pytest.approx(_m(ref, "SNA")["value"], abs=1e-9)
    assert _m(out, "SNA")["norm"]["z"] is not None


# ---------------------------------------------------------------------------- Ж5
def _no_scale(typical, **image):
    doc = tracing_to_input(typical, age_years=30)     # an adult: the adult norms give a status (аудит 17.11, P1-03)
    doc["scale"] = {"method": "none"}
    doc["image"].update(image)
    return doc


def test_unknown_aspect_keeps_z_with_flag_and_widens_intervals(cfg, typical):
    known = measure_case(_no_scale(typical, pixel_aspect_y_over_x=1.0, pixel_aspect_source="jfif_density"), cfg,
                         sigma_mm=0.05)
    unknown = _valid(measure_case(_no_scale(typical), cfg, sigma_mm=0.05))
    for out in (known, unknown):
        assert _m(out, "SNA")["norm"]["z"] is not None and _m(out, "SNA")["norm"]["status"] == "normal"
    assert "pixel_aspect_assumed_square" in _m(unknown, "SNA")["flags"]
    assert "pixel_aspect_assumed_square" not in _m(known, "SNA")["flags"]
    assert unknown["uncertainty"]["aspect_ratio_range"] == [0.96, 1.04] and known["uncertainty"]["aspect_ratio_range"] is None
    # the extra SD from a ~ U(0.96, 1.04) (SD 2.31 %) matches the sensitivity per 1 % of aspect (Ж5 table)
    per_pct = {mid: np.sqrt(max(_m(unknown, mid)["uncertainty"]["sd"] ** 2 - _m(known, mid)["uncertainty"]["sd"] ** 2,
                                0.0)) / (8.0 / np.sqrt(12.0)) for mid in ("SNA", "U1_SN", "U1_L1")}
    assert per_pct["SNA"] < 0.08
    assert per_pct["U1_SN"] == pytest.approx(0.25, abs=0.05) and per_pct["U1_L1"] == pytest.approx(0.40, abs=0.07)


# Ж5: the doctor's sensitivity table, °/1 % deviation of the pixel aspect from 1 (typical tracing)
@pytest.mark.parametrize("mid,table", [("SNA", 0.06), ("SNB", 0.06), ("ANB", 0.06), ("SN_PP", 0.08), ("FMA", 0.22),
                                       ("U1_SN", 0.25), ("SN_GoGn", 0.26), ("Nasolabial", 0.28), ("S_Ar_Go", 0.36),
                                       ("U1_L1", 0.40), ("IMPA", 0.44)])
def test_aspect_sensitivity_table(cfg, typical, mid, table):
    from conftest import values

    base = values(cfg, typical, [mid])[mid]
    got = max(abs(values(cfg, {k: np.array([v[0], v[1] * a]) for k, v in typical.items()}, [mid])[mid] - base)
              for a in (0.99, 1.01))
    if mid in ("SNA", "SNB", "ANB"):
        assert got <= table
    else:
        assert got == pytest.approx(table, abs=0.035), mid       # SN–GoGn: 0.29 here vs 0.26 in the table


def test_no_scale_intervals_use_the_rough_scale(cfg, typical):
    """Ж5, З5: U1 and S–N combined with weights 1/σ² (S–N 7 %, U1 11 %); the phantom's S–N is 70 mm against the
    adult reference 71 / 1.10 = 64.5 mm, so k ≈ 10.6 units per mm (true 10)."""
    out = measure_case(_no_scale(typical, pixel_aspect_y_over_x=1.0), cfg, sigma_mm=0.3)
    ref = measure_case(tracing_to_input(typical), cfg, sigma_mm=0.3)
    rs = out["uncertainty"]["rough_scale"]
    assert out["uncertainty"]["units"] == "relative" and rs["sources"] == ["S-N", "U1"]
    ku, kn = 10.0, 700.0 / (71.0 / 1.10)
    wu, wn = 1 / (ku * 0.11) ** 2, 1 / (kn * 0.07) ** 2
    assert rs["units_per_mm"] == pytest.approx((wu * ku + wn * kn) / (wu + wn), rel=1e-9)
    assert _m(out, "SNA")["uncertainty"]["sd"] == pytest.approx(_m(ref, "SNA")["uncertainty"]["sd"], rel=0.12)
    doc = _no_scale(typical, pixel_aspect_y_over_x=1.0)
    for c in ("U1A", "S"):
        del doc["landmarks"][c]
    out = measure_case(doc, cfg, sigma_mm=0.3)
    assert out["uncertainty"]["estimated"] is False and out["uncertainty"]["reason"] == "no_absolute_scale"


def test_rough_scale_disagreement_takes_s_n(cfg, typical):
    doc = tracing_to_input(_scaled_u1(typical, 1.5))
    doc["scale"] = {"method": "none"}
    doc["image"]["pixel_aspect_y_over_x"] = 1.0
    out = measure_case(doc, cfg, sigma_mm=0.3)
    assert out["uncertainty"]["rough_scale"]["sources"] == ["S-N"] and "rough_scale_sources_disagree" in out["flags"]


@pytest.mark.parametrize("patient,usable", [({"age_years": 10}, False), ({"age_years": 11}, True),
                                            ({"dentition": "mixed", "age_years": 30}, False),
                                            ({"u1_status": "open_apex"}, False), ({}, True)])
def test_u1_only_from_11_with_a_closed_apex(cfg, typical, patient, usable):
    doc = _without_s(typical, method="device_profile")
    doc["patient"].update(patient)
    out = measure_case(doc, cfg)
    assert (out["scale"]["checks"]["u1"]["status"] == "ok") == usable


@pytest.mark.parametrize("age,expect", [(30, 71.0 / 1.10), (None, 71.0 / 1.10), (8, 60.0 / 1.109), (10, 62.0 / 1.109),
                                        (12, 64.0 / 1.109), (15, (64.0 / 1.109 + 71.0 / 1.10) / 2), (6, None)])
def test_sn_reference_by_age(cfg, age, expect):
    from dentalceph.measure import _sn_reference_mm

    got, _ = _sn_reference_mm(cfg, age)
    assert (got is None and expect is None) or got == pytest.approx(expect, rel=1e-9)


@pytest.mark.parametrize("image,reason", [({"acquisition": "film_photo"}, "film_photo_uncorrected"),
                                          ({"acquisition": "film_photo", "perspective_corrected": False},
                                           "film_photo_uncorrected"),
                                          ({"metadata_conflict": True}, "metadata_conflict")])
def test_no_z_for_uncorrected_film_photo_and_conflicting_metadata(cfg, typical, image, reason):
    doc = tracing_to_input(typical, sex="M")
    doc["image"].update(image)
    out = _valid(measure_case(doc, cfg))
    assert reason in out["flags"]
    for mid, m in out["measurements"].items():
        if m["value"] is not None and m["norm"]["selection"] == "selected":
            assert m["norm"]["z"] is None and m["norm"]["status"] == "reference_only" and m["norm"]["reason"] == reason
    assert _m(out, "SNA")["value"] == pytest.approx(82.0)          # values are still shown
    if reason == "film_photo_uncorrected":
        assert "preliminary" in out["flags"] and any("попередній" in m for m in out["messages_uk"])


def test_corrected_film_photo(cfg, typical):
    """З7: always preliminary; aspect error ≤ 4 % → z with that uncertainty; larger or unknown → no z; mm only
    with a ruler on the film; the correction error is added to the σ of the points."""
    doc = tracing_to_input(typical, sex="M", scale_method="ruler")
    doc["image"].update(acquisition="film_photo", perspective_corrected=True, aspect_error_rel=0.02)
    out = _valid(measure_case(doc, cfg, sigma_mm=0.3))
    assert {"preliminary", "film_photo"} <= set(out["flags"]) and _m(out, "SNA")["norm"]["z"] is not None
    assert out["uncertainty"]["aspect_ratio_range"] == [0.98, 1.02] and _m(out, "Wits")["value"] is not None
    assert "film_correction_sigma_not_given" in out["flags"]
    doc["image"]["aspect_error_rel"] = 0.06
    out = measure_case(doc, cfg)
    assert _m(out, "SNA")["norm"]["reason"] == "film_photo_aspect_uncertain"
    doc["image"].update(aspect_error_rel=0.02, correction_sigma_px=5.0)
    wide = measure_case(doc, cfg, sigma_mm=0.3)
    base = measure_case({**doc, "image": {**doc["image"], "correction_sigma_px": None}}, cfg, sigma_mm=0.3)
    assert _m(wide, "SNA")["uncertainty"]["sd"] > 1.3 * _m(base, "SNA")["uncertainty"]["sd"]


# ---------------------------------------------------------------------------- TZ: CBCT-synthetic ceph
def test_cbct_synthetic_partial_analysis(cfg, typical):
    doc = tracing_to_input(typical)
    doc["image"]["acquisition"] = "cbct_synthetic"
    for c in ("Po", "Or"):
        del doc["landmarks"][c]
    out = _valid(measure_case(doc, cfg))
    assert "partial_analysis" in out["flags"] and any("частковий аналіз" in m for m in out["messages_uk"])
    assert out["rotation"]["projection"]["g"] == [0.0, 0.0]
    full = tracing_to_input(typical)
    full["image"]["acquisition"] = "cbct_synthetic"
    assert "partial_analysis" not in measure_case(full, cfg)["flags"]


def test_all_new_inputs_validate(cfg, typical):
    pairs = bilateral_pairs(typical, cfg.geometry, 4.0, 1.0)
    doc = tracing_to_input(typical, pairs=pairs, projection_g=[1.0, 0.0], source_to_midsagittal_mm=1500.0)
    doc["scale"].update(calibration_type="FIDUCIAL", sources_agreeing=2)
    doc["image"].update(acquisition="digital", pixel_aspect_source="pixel_spacing")
    doc["patient"]["u1_status"] = "natural"
    doc["central_ray_px"] = [400.0, 500.0]
    doc["central_ray_source"] = "ear_rods_similarity"
    doc["half_width_mm"] = {"U6": {"value_mm": 27.0, "sd_mm": 0.5, "source": "aligner_seg"}}
    doc["landmarks"]["Ar"]["contour_tangent_px"] = [1.0, 0.5]
    _valid(measure_case(doc, cfg, sigma_mm=0.3))
    bad = json.loads(json.dumps(doc))
    bad["half_width_mm"] = {"S": {"value_mm": 20.0, "source": "dental_ct"}}
    from dentalceph.measure import InputError
    with pytest.raises(InputError, match="двобічні"):
        measure_case(bad, cfg)
    bad = json.loads(json.dumps(doc))
    bad["scale"]["projection_g"] = [1.5, 0.0]
    with pytest.raises(InputError):
        measure_case(bad, cfg)
