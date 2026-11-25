"""Gaps found when the result was checked against the original TZ and the decisions of 30.10 (audit 30.10)."""

import numpy as np
import pytest

from dentalceph.geometry import doubling as D
from dentalceph.geometry import primitives as P
from dentalceph.measure import measure_case
from dentalceph.phantoms import bilateral_pairs, tracing_to_input


def _m(out, mid):
    return out["measurements"][mid]


# B6: the rotation comes from the HORIZONTAL residual at Go -------------------------------------
def test_vertical_residual_is_not_read_as_rotation(cfg, typical):
    g = cfg.geometry
    a, b = bilateral_pairs(typical, g, 0.0, codes=["Go"])["Go"]
    shift = np.array([0.0, 6.0])               # contours 6 mm further apart vertically (b is the lower one)
    c = typical["Po"] + np.asarray(g["central_ray"]["offset_mm"], float)     # FH is horizontal here
    res = D.analyse_pair(a + shift / 2, b - shift / 2, c, 48.8, 1440.0, [1.0, 1.0], g["rotation_flags_deg"])
    assert res["rotation_deg"] == pytest.approx(0.0, abs=1e-9) and res["rotation_level"] == "none"
    assert abs(res["residual_vertical_mm"]) == pytest.approx(6.0, abs=1e-9)


def test_rotation_measured_along_fh_of_a_tilted_head(cfg, typical):
    """Whole head tilted 12° in the image: the horizontal is FH (Po → Or), not the image x axis."""
    g = cfg.geometry
    pairs = bilateral_pairs(typical, g, 4.0)
    tilt = lambda p: P.rotate(p, 12.0, typical["Po"])
    pts = {k: tilt(v) for k, v in typical.items()}
    tilted_pairs = {k: (tilt(a), tilt(b)) for k, (a, b) in pairs.items()}
    out = measure_case(tracing_to_input(pts, pairs=tilted_pairs, projection_g=[1.0, 1.0],
                                        source_to_midsagittal_mm=1440.0), cfg)
    assert out["doubling"]["Go"]["horizontal"] == "FH" and out["rotation"]["projection"]["horizontal"] == "FH"
    assert out["rotation"]["psi_deg"] == pytest.approx(4.0, abs=1e-6)
    assert out["rotation"]["phi_deg"] == pytest.approx(0.0, abs=1e-6)


# TZ §2: mixed dentition — flag, dental measures without interpretation --------------------------
def test_mixed_dentition_dental_measures_not_interpreted(cfg, typical):
    # the age of an adult stated: the adult norms give a status only then (аудит 17.11, P1-03); the mixed dentition
    # is what this test is about
    out = measure_case(tracing_to_input(typical, sex="M", age_years=30), cfg)
    doc = tracing_to_input(typical, sex="M", age_years=30)
    doc["patient"]["dentition"] = "mixed"
    mixed = measure_case(doc, cfg)
    assert "mixed_dentition" in mixed["flags"] and any("Змінний прикус" in m for m in mixed["messages_uk"])
    for mid, m in mixed["measurements"].items():
        if m["group"] == "dental" and m["norm"]["selection"] == "selected":
            assert m["norm"]["status"] == "reference_only" and m["norm"]["reason"] == "mixed_dentition", mid
    assert _m(mixed, "SNA")["norm"]["status"] == _m(out, "SNA")["norm"]["status"] == "normal"
    assert _m(mixed, "U1_SN")["value"] == _m(out, "U1_SN")["value"]       # values are still shown


def test_unstated_dentition_is_an_explicit_assumption(cfg, typical):
    out = measure_case(tracing_to_input(typical), cfg)
    assert "dentition_not_stated" in out["flags"]
    assert {"parameter": "dentition", "value": "permanent", "status": "assumed", "config": None} in out["assumptions"]
    doc = tracing_to_input(typical)
    doc["patient"]["dentition"] = "permanent"
    assert "dentition_not_stated" not in measure_case(doc, cfg)["flags"]


# TZ §8: versions of code, formats and every config in the result -------------------------------
def test_versions_block(cfg, typical):
    v = measure_case(tracing_to_input(typical), cfg)["versions"]
    assert v["code"] and v["output_schema"] == "1.21" and v["input_format"] == "1.0"
    assert v["geometry"] == "1.17" and v["uncertainty"] == "1.8"
    assert v["analyses"]["steiner"] == "1.0" and v["norms"] == {"classic": "1.3"} and v["report"] == "1.0"
    assert v["rules"] == {"interpretation": "1.0", "planner_limits": "1.0"} and v["model"] is None
    assert v["config_hash"] == cfg.hash


# TZ §7: a measure from points the clinician has not confirmed is marked ------------------------
def test_unconfirmed_points_per_measure(cfg, typical):
    doc = tracing_to_input(typical)
    out = measure_case(doc, cfg)
    assert _m(out, "SNA")["unconfirmed_points"] == ["A", "N", "S"]
    for c in ("S", "N", "A"):
        doc["landmarks"][c]["confirmed"] = True
    out = measure_case(doc, cfg)
    assert _m(out, "SNA")["unconfirmed_points"] == [] and _m(out, "SNB")["unconfirmed_points"] == ["B"]


# Decision B10: another available tooth is recorded, FOP gets the extra uncertainty ---------------
def test_other_fop_tooth_is_recorded(cfg, typical):
    doc = tracing_to_input(typical, fop_variant="other")
    doc["fop_teeth"] = {"upper_premolar": "55", "lower_premolar": "85"}
    out = measure_case(doc, cfg, sigma_mm=0.3)
    assert out["fop_teeth"] == doc["fop_teeth"] and out["reference_3d"]["fop"]["teeth"] == doc["fop_teeth"]
    assert out["reference_3d"]["fop"]["extra_angle_sigma_deg"] == cfg.uncertainty["fop_pm2_angle_sigma_deg"]
    assert "fop_variant_other" in _m(out, "SN_FOP")["flags"] and "fop_variant_other" in out["flags"]


# TZ §8: population of the norm sample travels with the norm ------------------------------------
def test_norm_population_is_reported(cfg, typical):
    out = measure_case(tracing_to_input(typical, sex="F"), cfg)
    assert "21 чоловік і 25 жінок" in _m(out, "Wits")["norm"]["population_uk"]
