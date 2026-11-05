"""Synthetic tracings with values known by construction; missing points, fallbacks, checks."""

import numpy as np
import pytest

from dentalceph.analyses import evaluate
from dentalceph.geometry import primitives as P
from dentalceph.geometry.constructs import build_computed, construct_order, gnathion_check, gonion_check
from dentalceph.phantoms import TYPICAL_BY_CONSTRUCTION, random_tracings

from conftest import points_with_computed, values


def test_typical_values_by_construction(cfg, typical):
    v = values(cfg, typical)
    for mid, expected in TYPICAL_BY_CONSTRUCTION.items():
        assert v[mid] == pytest.approx(expected, abs=1e-9), mid


def test_all_42_measurements_computed_on_typical(cfg, typical):
    v = values(cfg, typical)
    assert len(v) == len(cfg.measurements) == 42
    assert all(x is not None and np.isfinite(x) for x in v.values())


def test_bjork_sum_identity(cfg, typical):
    for pts in [typical] + random_tracings(200, seed=3):
        v = values(cfg, pts)
        go_me = P.line_angle(pts["S"], pts["N"], pts["Go"], pts["Me"])
        assert v["Bjork_sum"] == pytest.approx(360.0 + float(go_me), abs=1e-7)


def test_anb_is_sna_minus_snb(cfg):
    for pts in random_tracings(100, seed=4):
        v = values(cfg, pts)
        assert v["ANB"] == pytest.approx(v["SNA"] - v["SNB"], abs=1e-12)


def test_wits_equals_distance_between_projections(cfg):
    for pts in random_tracings(100, seed=5):
        allp = points_with_computed(cfg, pts)
        v = values(cfg, pts)
        u, _ = P.line_frame(allp["M6c"], allp["PMc"])
        assert v["Wits"] == pytest.approx(float(P.dot(allp["AO"] - allp["BO"], u)), abs=1e-9)


def test_contour_gonion_inside_corner_increases_gonial_angle(cfg, typical):
    chk = gonion_check(typical["Ar"], typical["RP"], typical["Me"], typical["MT"], typical["Go"])
    assert chk["deviation_deg"] == pytest.approx(0.0, abs=1e-6) and chk["inside_mm"] > 0
    tgo = np.array(chk["tGo"])
    a_t = float(P.angle3(typical["Ar"], tgo, typical["Me"]))
    a_c = values(cfg, typical, ["Ar_Go_Me"])["Ar_Go_Me"]
    assert a_c > a_t          # contour Go gives the larger angle (plan: ≈ 1.8° per mm)


def test_gnathion_check(typical):
    ok = gnathion_check(typical["Pog"], typical["Me"], typical["Gn"])
    assert ok["ok"] and 0.25 <= ok["t"] <= 0.75
    inner = gnathion_check(typical["Pog"], typical["Me"], typical["Gn"] - np.array([4.0, -2.0]))
    assert not inner["ok"]                     # behind the chord: concave side
    near_pog = gnathion_check(typical["Pog"], typical["Me"], typical["Pog"] + np.array([0.3, -0.5]))
    assert not near_pog["ok"]                  # outside 25–75 %


def test_missing_point_and_dependent_sum(cfg, typical):
    pts = {k: v for k, v in typical.items() if k != "Ar"}
    res = evaluate(cfg, points_with_computed(cfg, pts))
    assert res["N_S_Ar"].status == "missing" and res["N_S_Ar"].missing == ["Ar"]
    # І2: the Björk sum is 360° + SN to Go–Me — it does not need Ar
    assert float(res["Bjork_sum"].value) == pytest.approx(
        360.0 + float(P.line_angle(typical["S"], typical["N"], typical["Go"], typical["Me"])))
    assert res["SNA"].status == "ok"
    pts = {k: v for k, v in typical.items() if k != "A"}
    res = evaluate(cfg, points_with_computed(cfg, pts))
    assert res["ANB"].value is None and "depends_on:SNA" in res["ANB"].flags


def test_fallback_from_incisal_edge(cfg, typical):
    pts = {k: v for k, v in typical.items() if k not in ("U1L", "L1L")}
    res = evaluate(cfg, points_with_computed(cfg, pts))
    m = res["U1_NA_mm"]
    assert m.status == "ok" and m.flags == ["from_incisal_edge"] and m.substitutions == {"U1L": "U1T"}
    assert float(m.value) == pytest.approx(float(P.sdist(typical["U1T"], typical["N"], typical["A"])))
    assert res["L1_NB_mm"].substitutions == {"L1L": "L1T"}


def test_computed_points_order_and_values(cfg, typical):
    order = construct_order(cfg.computed)
    assert order.index("M6c") < order.index("AO") and order.index("PMc") < order.index("BO")
    allp = build_computed(typical, cfg.computed)
    assert np.allclose(allp["M6c"], (typical["U6"] + typical["L6"]) / 2)
    assert np.allclose(allp["I_mid"], (typical["U1T"] + typical["L1T"]) / 2)
    # AO lies on FOP
    assert float(P.sdist(allp["AO"], allp["M6c"], allp["PMc"])) == pytest.approx(0.0, abs=1e-9)


def test_computed_point_missing_inputs_is_left_out(cfg, typical):
    pts = {k: v for k, v in typical.items() if k != "RP"}
    allp = build_computed(pts, cfg.computed)
    assert "tGo" not in allp and "Gn_c" in allp


@pytest.mark.parametrize("mid,change,expect_sign", [
    ("Convexity", ("Sn", [-12.0, 0.0]), -1),        # Sn behind G'–Pog' → concave
    ("Overbite", ("L1T", [0.0, -4.0]), -1),          # lower incisal edge below the upper one → open bite
    ("ANB", ("B", [8.0, 0.0]), -1),                  # B in front of A → Class III sign
    ("Wits", ("B", [8.0, 0.0]), -1),
    ("Li_E", ("Li", [6.0, 0.0]), +1),                # lip in front of E-line
])
def test_sign_flips(cfg, typical, mid, change, expect_sign):
    pts = dict(typical)
    code, delta = change
    pts[code] = pts[code] + np.array(delta)
    v = values(cfg, pts, [mid])[mid]
    assert np.sign(v) == expect_sign
