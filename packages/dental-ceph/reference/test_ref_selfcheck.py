#!/usr/bin/env python3
"""Self-check of ref_measures.py on hand-computed cases.

Every expected value below is derived by hand from the formulas in spec/primitives.md
(derivation in the comment next to it); none is produced by the code under test.
Run:  python3 -I /home/claude/refimpl/test_ref_selfcheck.py   (pytest also works)
"""
from __future__ import annotations

import math
import os
import sys
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)            # `python3 -I` does not put the script dir on sys.path

import ref_measures as rm          # noqa: E402

SPEC = rm.load_spec(os.path.join(HERE, "spec"))
TOL = 1e-9
s10, c10 = math.sin(math.radians(10)), math.cos(math.radians(10))


def close(a, b, tol=TOL):
    return a is not None and b is not None and abs(a - b) <= tol


def check(values, expected):
    for mid, exp in expected.items():
        got = values[mid]
        if exp is None:
            assert got is None, f"{mid}: expected None, got {got!r}"
        else:
            assert close(got, exp), f"{mid}: expected {exp!r}, got {got!r}"


def mini(measurements, computed=None):
    """A tiny spec with custom measurements (same evaluator as the real spec)."""
    return {"landmarks": {}, "computed": computed or {}, "measurements": measurements}


def along(p, length, dx, dy):
    return (p[0] + length * dx, p[1] + length * dy)


# FOP helpers: U6/L6 -> M6c, UPM/LPM -> PMc (midpoints)
def fop(m6c, pmc, half_gap=1.0):
    return {"U6": (m6c[0], m6c[1] + half_gap), "L6": (m6c[0], m6c[1] - half_gap),
            "UPM": (pmc[0], pmc[1] + half_gap), "LPM": (pmc[0], pmc[1] - half_gap)}


# ------------------------------------------------------------------------------------------
def test_spec_loaded():
    # snapshot of 25.11 (аудит 17.11, P2-02): 10 analyses and mvp.yaml — the report's list, no measurements;
    # 42 measurements — FOP_FH, the duplicate of FH_FOP found on 30.10, is gone
    assert len(SPEC["analyses"]) == 11
    assert sum(1 for a in SPEC["analyses"].values() if a["measurements"]) == 10
    assert len(SPEC["measurements"]) == 42
    assert set(SPEC["computed"]) == {"M6c", "PMc", "tGo", "Gn_c", "I_mid", "AO", "BO"}
    assert len(SPEC["landmarks"]) == 42
    assert all(isinstance(k, str) for k in SPEC["landmarks"])   # YAML must not turn N into bool
    assert rm.spec_problems(SPEC) == []


def test_norm180():
    # (−180, 180]: −180 excluded, +180 included
    for a, exp in [(0, 0), (180, 180), (-180, 180), (190, -170), (-190, 170),
                   (540, 180), (359, -1), (-359, 1), (360, 0), (179.5, 179.5)]:
        assert close(rm.norm180(a), exp), (a, rm.norm180(a), exp)


def test_angle3_right_angle_and_120():
    # SNA: angle at N between S−N = (−10, 0) and A−N = (0, −10)  -> 90°
    v = rm.compute_all({"S": (0, 0), "N": (10, 0), "A": (10, -10)}, SPEC)
    check(v, {"SNA": 90.0})
    # N_S_Ar: at S between N−S = (1, 0)·10 and Ar−S = (−1/2, −√3/2)·10: cos = −1/2 -> 120°
    v = rm.compute_all({"N": (10, 0), "S": (0, 0), "Ar": (-5, -5 * math.sqrt(3))}, SPEC)
    check(v, {"N_S_Ar": 120.0})


def test_sdist_point_2mm_above_horizontal_line():
    m = mini({"d": {"kind": "sdist", "point": "X", "line": ["P", "Q"]}})
    # line P→Q back→forward: u = (1, 0), n = (−0, 1) = up; (X − P)·n = 2
    check(rm.compute_all({"P": (0, 0), "Q": (10, 0), "X": (5, 2)}, m), {"d": 2.0})
    check(rm.compute_all({"P": (0, 0), "Q": (10, 0), "X": (5, -2)}, m), {"d": -2.0})
    # same point, line reversed (forward→back): u = (−1, 0), n = (0, −1) -> −2
    check(rm.compute_all({"P": (10, 0), "Q": (0, 0), "X": (5, 2)}, m), {"d": -2.0})


def test_sdist_vertical_lines_real_spec():
    # A→Pog top→down: u = (0, −1), n = (1, 0) = forward; L1T 3 mm in front -> +3
    v = rm.compute_all({"A": (0, 0), "Pog": (0, -40), "L1T": (3, -20)}, SPEC)
    check(v, {"L1_APog": 3.0})
    # E-line Prn→Pog_s vertical at x = 10, n forward; Li at x = 8 -> −2, Ls at x = 7 -> −3
    v = rm.compute_all({"Prn": (10, 0), "Pog_s": (10, -60), "Li": (8, -40), "Ls": (7, -30)}, SPEC)
    check(v, {"Li_E": -2.0, "Ls_E": -3.0})


def test_tilt_line_tooth_10_deg_forward():
    # NA vertical top→down: u = (0, −1), n = (1, 0).
    # U1 axis apex→tip = (sin10, −cos10): |â·u| = cos10 -> 10°; (T−A)·n = sin10 > 0 -> +10
    u1a = (2, -60)
    pts = {"N": (0, 0), "A": (0, -50), "U1A": u1a, "U1T": along(u1a, 23, s10, -c10)}
    check(rm.compute_all(pts, SPEC), {"U1_NA_deg": 10.0})
    # crown tilted 10° backward -> −10
    pts["U1T"] = along(u1a, 23, -s10, -c10)
    check(rm.compute_all(pts, SPEC), {"U1_NA_deg": -10.0})
    # L1 axis apex→tip = (sin10, cos10) (tip above apex): |â·u| = cos10, (T−A)·n = sin10 -> +10
    l1a = (-3, -100)
    pts = {"N": (0, 0), "B": (0, -90), "L1A": l1a, "L1T": along(l1a, 21, s10, c10)}
    check(rm.compute_all(pts, SPEC), {"L1_NB_deg": 10.0})
    # NA itself 5° forward of vertical, U1 10° forward of vertical -> +5:
    # u = (sin5, −cos5), â·u = cos(10 − 5); n = (cos5, sin5), (T−A)·n ∝ sin(10 − 5) > 0
    s5, c5 = math.sin(math.radians(5)), math.cos(math.radians(5))
    pts = {"N": (0, 0), "A": (50 * s5, -50 * c5), "U1A": u1a, "U1T": along(u1a, 23, s10, -c10)}
    check(rm.compute_all(pts, SPEC), {"U1_NA_deg": 5.0})


def test_tilt_perpendicular_to_fop():
    # FOP horizontal back→forward: v = (1, 0), u = (v_y, −v_x) = (0, −1) (down), n = (1, 0)
    pts = fop((-30, 0), (-10, 0))
    u1a, l1a = (5, 20), (0, -20)
    s12, c12 = math.sin(math.radians(12)), math.cos(math.radians(12))
    pts.update({"U1A": u1a, "U1T": along(u1a, 23, s10, -c10),       # U1 10° forward -> +10
                "L1A": l1a, "L1T": along(l1a, 21, s12, c12)})       # L1 12° forward -> +12
    check(rm.compute_all(pts, SPEC), {"U1_FOP": 10.0, "L1_FOP": 12.0})
    # FOP descends forward 10°: v = (cos10, −sin10), u = (−sin10, −cos10), n = (cos10, −sin10).
    # Vertical tooth (T−A = (0, −22)): |â·u| = cos10 -> 10°; (T−A)·n = 22·sin10 > 0 -> +10
    pts = fop((0, 0), (20 * c10, -20 * s10))
    pts.update({"U1A": (30, 20), "U1T": (30, -2)})
    check(rm.compute_all(pts, SPEC), {"U1_FOP": 10.0})
    # tooth exactly along the downward perpendicular u -> 0
    pts["U1T"] = along((30, 20), 22, -s10, -c10)
    check(rm.compute_all(pts, SPEC), {"U1_FOP": 0.0})


def test_tilt_perpendicular_to_literal_on_reversed_line():
    # Documents the chosen (literal) reading: the formula u = (v_y, −v_x) is NOT re-oriented
    # "down". For a line given forward→back, v = (−1, 0): u = (0, 1) (up), n = (−1, 0) (back);
    # U1 10° forward: |â·u| = cos10 -> 10°, (T−A)·n = −sin10 < 0 -> −10.
    m = mini({"t": {"kind": "tilt", "perpendicular_to": ["P", "Q"],
                    "tooth": {"apex": "Ap", "tip": "Tp"}}})
    pts = {"P": (0, 0), "Q": (-10, 0), "Ap": (5, 20), "Tp": along((5, 20), 23, s10, -c10)}
    check(rm.compute_all(pts, m), {"t": -10.0})


def test_axis_angle():
    # U1_SN: line [N, S] -> Q − P = S − N = (−70, 0) (back ray); axis (sin13, −cos13):
    # cos = −sin13 -> 90 + 13 = 103°
    s13, c13 = math.sin(math.radians(13)), math.cos(math.radians(13))
    u1a = (60, -40)
    pts = {"N": (70, 0), "S": (0, 0), "U1A": u1a, "U1T": along(u1a, 22, s13, -c13)}
    check(rm.compute_all(pts, SPEC), {"U1_SN": 103.0})
    # U1_PP: line [ANS, PNS] back ray (−50, 0); U1 20° forward -> 110°
    s20, c20 = math.sin(math.radians(20)), math.cos(math.radians(20))
    pts = {"ANS": (60, -25), "PNS": (10, -25), "U1A": u1a, "U1T": along(u1a, 22, s20, -c20)}
    check(rm.compute_all(pts, SPEC), {"U1_PP": 110.0})
    # IMPA: line [Me, MT] back ray (−60, 0); L1 apex→tip (sin5, cos5): cos = −sin5 -> 95°
    s5, c5 = math.sin(math.radians(5)), math.cos(math.radians(5))
    l1a = (55, -95)
    pts = {"Me": (60, -110), "MT": (0, -110), "L1A": l1a, "L1T": along(l1a, 20, s5, c5)}
    check(rm.compute_all(pts, SPEC), {"IMPA": 95.0})


def test_vector_angle_interincisal():
    # U1T→U1A = (−sin20, cos20), L1T→L1A = (−sin25, −cos25):
    # dot = sin20·sin25 − cos20·cos25 = −cos45 -> 135°
    a20, a25 = math.radians(20), math.radians(25)
    u1t, l1t = (0, 0), (-2, 1)
    pts = {"U1T": u1t, "U1A": along(u1t, 23, -math.sin(a20), math.cos(a20)),
           "L1T": l1t, "L1A": along(l1t, 21, -math.sin(a25), -math.cos(a25))}
    check(rm.compute_all(pts, SPEC), {"U1_L1": 135.0})


def test_line_angle():
    c32, s32 = math.cos(math.radians(32)), math.sin(math.radians(32))
    c25, s25 = math.cos(math.radians(25)), math.sin(math.radians(25))
    c7, s7 = math.cos(math.radians(7)), math.sin(math.radians(7))
    pts = {"S": (0, 0), "N": (70, 0),                                   # incl(SN) = 0
           "Go": (0, -70), "Gn": along((0, -70), 80, c32, -s32),       # incl(GoGn) = −32
           "Po": (-10, -20), "Or": (60, -20),                           # incl(FH) = 0
           "MT": (0, -100), "Me": along((0, -100), 70, c25, -s25)}      # incl(MP) = −25
    # SN_GoGn = 0 − (−32) = 32; FMA = 0 − (−25) = 25; SN_FH = 0 − 0 = 0
    check(rm.compute_all(pts, SPEC), {"SN_GoGn": 32.0, "FMA": 25.0, "SN_FH": 0.0})
    pts["N"] = (70 * c7, 70 * s7)                                        # incl(SN) = 7
    check(rm.compute_all(pts, SPEC), {"SN_FH": 7.0, "SN_GoGn": 39.0})
    # wrap: incl(L1) = 170, incl(L2) = −170 -> norm180(340) = −20; reversed -> +20
    m = mini({"a": {"kind": "line_angle", "lines": [["P1", "Q1"], ["P2", "Q2"]]},
              "b": {"kind": "line_angle", "lines": [["P2", "Q2"], ["P1", "Q1"]]}})
    c170, s170 = math.cos(math.radians(170)), math.sin(math.radians(170))
    pts = {"P1": (0, 0), "Q1": (c170, s170), "P2": (0, 0), "Q2": (c170, -s170)}
    check(rm.compute_all(pts, m), {"a": -20.0, "b": 20.0})
    # anti-parallel lines: incl 0 and 180 -> norm180(−180) = +180 (−180 excluded)
    pts = {"P1": (0, 0), "Q1": (1, 0), "P2": (0, 0), "Q2": (-1, 0)}
    check(rm.compute_all(pts, m), {"a": 180.0, "b": 180.0})


def test_dist_and_ratio():
    # 3-4-5 triangle -> 5
    check(rm.compute_all({"Sts": (0, 0), "Sti": (3, -4)}, SPEC), {"Interlabial_gap": 5.0})
    # S–Go = 80, N–Me = 120 -> 100·80/120 = 66.666…; ANS–Me = 66 -> 55 %
    pts = {"S": (0, 0), "Go": (0, -80), "N": (70, 0), "Me": (70, -120), "ANS": (70, -54)}
    check(rm.compute_all(pts, SPEC), {"Jarabak_ratio": 200.0 / 3.0, "LAFH_ratio": 55.0})
    # zero denominator (N == Me) -> None (interpretation, see report)
    pts.update({"Me": (70, 0)})
    check(rm.compute_all(pts, SPEC), {"Jarabak_ratio": None, "LAFH_ratio": None})


def test_proj_and_perp_dist():
    # FOP horizontal back→forward: u = (1, 0), n = (0, 1)
    pts = fop((-30, 0), (-10, 0))
    pts.update({"U1T": (5, -1), "L1T": (2, 1), "A": (8, 30), "B": (5, -40)})
    # Overjet = (U1T − L1T)·u = 3; Overbite = (L1T − U1T)·n = 2; Wits = (A − B)·u = 3
    check(rm.compute_all(pts, SPEC), {"Overjet": 3.0, "Overbite": 2.0, "Wits": 3.0})
    # FOP along (0.6, −0.8): n = (0.8, 0.6). X − Y = (10, 0):
    # Overjet = 6; Overbite = (Y − X)·n = (−10, 0)·n = −8; Wits = 6
    pts = fop((0, 0), (6, -8))
    pts.update({"U1T": (10, 0), "L1T": (0, 0), "A": (10, 0), "B": (0, 0)})
    check(rm.compute_all(pts, SPEC), {"Overjet": 6.0, "Overbite": -8.0, "Wits": 6.0})


def test_signed_supplement_and_nasolabial():
    # G'→Pog' vertical (u = (0, −1), n = (1, 0)). Sn 10 mm in front at mid-height:
    # angle3 at Sn = 180 − 2·atan(10/50) -> supplement 2·atan(0.2) = 22.6198649°, sdist = +10
    sup = 2 * math.degrees(math.atan(10 / 50))
    base = {"G_s": (0, 0), "Pog_s": (0, -100)}
    check(rm.compute_all({**base, "Sn": (10, -50)}, SPEC), {"Convexity": sup})
    check(rm.compute_all({**base, "Sn": (-10, -50)}, SPEC), {"Convexity": -sup})
    check(rm.compute_all({**base, "Sn": (0, -50)}, SPEC), {"Convexity": 0.0})   # on the line
    # Nasolabial: angle at Sn between (5, 5) and (5, −5) -> 90°
    check(rm.compute_all({"Cm": (5, 5), "Sn": (0, 0), "Ls": (5, -5)}, SPEC), {"Nasolabial": 90.0})


def test_sum_and_difference():
    # SNA: A − N = 50·(−sin8, −cos8), angle to (−1, 0): cos = sin8 -> 82; SNB likewise 80
    a8, a10 = math.radians(8), math.radians(10)
    n = (70, 0)
    pts = {"S": (0, 0), "N": n, "A": along(n, 50, -math.sin(a8), -math.cos(a8)),
           "B": along(n, 90, -math.sin(a10), -math.cos(a10))}
    check(rm.compute_all(pts, SPEC), {"SNA": 82.0, "SNB": 80.0, "ANB": 2.0})
    # Björk polygon: N_S_Ar = 90, S_Ar_Go = 180 (collinear), Ar_Go_Me = 90 -> 360 (SN ∥ GoMe)
    pts = {"N": (70, 0), "S": (0, 0), "Ar": (0, -30), "Go": (0, -70), "Me": (70, -70)}
    check(rm.compute_all(pts, SPEC), {"N_S_Ar": 90.0, "S_Ar_Go": 180.0, "Ar_Go_Me": 90.0,
                                      "Bjork_sum": 360.0})
    # Me lowered so GoMe descends 30°: Ar_Go_Me = 90 + 30 = 120 -> sum 390 = 360 + 30
    pts["Me"] = (70, -70 - 70 * math.tan(math.radians(30)))
    check(rm.compute_all(pts, SPEC), {"Ar_Go_Me": 120.0, "Bjork_sum": 390.0})


def test_computed_points():
    pts = rm.build_points({"Ar": (-10, -30), "RP": (-10, -60), "Me": (60, -110), "MT": (0, -90),
                           "N": (60, 0), "Pog": (60, -100), "U1T": (4, 2), "L1T": (2, -2),
                           **fop((-30, 0), (-10, 0)), "A": (8, 30), "B": (5, -40)}, SPEC)
    # tGo: x = −10 on line Me→MT (y = −90 − x/3 ... through (0,−90),(60,−110)) -> y = −86.666…
    assert close(pts["tGo"][0], -10.0) and close(pts["tGo"][1], -90 + 10 / 3)
    # Gn_c: x = 60 on y = −90 − x/3 -> (60, −110)
    assert close(pts["Gn_c"][0], 60.0) and close(pts["Gn_c"][1], -110.0)
    assert pts["I_mid"] == (3.0, 0.0)
    assert pts["M6c"] == (-30.0, 0.0) and pts["PMc"] == (-10.0, 0.0)
    # AO/BO: projections onto y = 0
    assert close(pts["AO"][0], 8.0) and close(pts["AO"][1], 0.0)
    assert close(pts["BO"][0], 5.0) and close(pts["BO"][1], 0.0)
    # inclined FOP along (0.8, −0.6): A = (10, 10) -> (A − P)·u = 2 -> AO = (1.6, −1.2)
    p2 = rm.build_points({**fop((0, 0), (4, -3)), "A": (10, 10)}, SPEC)
    assert close(p2["AO"][0], 1.6) and close(p2["AO"][1], -1.2)
    assert p2["BO"] is None                                   # B missing
    # parallel tangents -> tGo has no value
    p3 = rm.build_points({"Ar": (0, 0), "RP": (0, -10), "Me": (10, 0), "MT": (10, -10)}, SPEC)
    assert p3["tGo"] is None
    # dependency order: AO declared BEFORE M6c/PMc must still resolve
    reordered = {"AO": SPEC["computed"]["AO"], "PMc": SPEC["computed"]["PMc"],
                 "M6c": SPEC["computed"]["M6c"]}
    p4 = rm.build_points({**fop((0, 0), (4, -3)), "A": (10, 10)}, mini({}, reordered))
    assert close(p4["AO"][0], 1.6) and close(p4["AO"][1], -1.2)
    # a value supplied under a computed code is ignored (always rebuilt)
    p5 = rm.build_points({**fop((-30, 0), (-10, 0)), "M6c": (999.0, 999.0)}, SPEC)
    assert p5["M6c"] == (-30.0, 0.0)


def test_fallback():
    base = {"N": (0, 0), "A": (0, -50), "U1T": (4, -55)}
    # no U1L -> U1T used: (U1T − N)·n, n = (1, 0) -> 4, flagged
    v, f = rm.compute_all_with_flags(base, SPEC)
    assert close(v["U1_NA_mm"], 4.0) and f.get("U1_NA_mm") == "from_incisal_edge"
    # U1L present -> 6, no flag
    v, f = rm.compute_all_with_flags({**base, "U1L": (6, -45)}, SPEC)
    assert close(v["U1_NA_mm"], 6.0) and "U1_NA_mm" not in f
    # U1L given as None counts as missing -> fallback
    v, f = rm.compute_all_with_flags({**base, "U1L": None}, SPEC)
    assert close(v["U1_NA_mm"], 4.0) and f.get("U1_NA_mm") == "from_incisal_edge"
    # neither -> None, no flag
    v, f = rm.compute_all_with_flags({"N": (0, 0), "A": (0, -50)}, SPEC)
    assert v["U1_NA_mm"] is None and "U1_NA_mm" not in f
    # L1–NB same rule: L1T 2 mm in front of vertical NB
    v, f = rm.compute_all_with_flags({"N": (0, 0), "B": (0, -90), "L1T": (2, -70)}, SPEC)
    assert close(v["L1_NB_mm"], 2.0) and f.get("L1_NB_mm") == "from_incisal_edge"


REALISTIC = {
    "S": (0, 0), "N": (68, 8), "Or": (55, -22), "Po": (-12, -20), "A": (65, -46), "B": (58, -88),
    "Pog": (60, -105), "Me": (52, -118), "Gn": (58, -114), "Go": (-6, -78), "Ar": (-14, -28),
    "ANS": (70, -38), "PNS": (20, -40), "U1T": (68, -72), "L1T": (65, -70), "Ls": (82, -62),
    "Li": (79, -80), "Sn": (80, -45), "Pog_s": (72, -110), "U1A": (58, -50), "L1A": (52, -92),
    "U1L": (70, -64), "L1L": (67, -76), "Co": (-10, -14), "Ba": (-20, -40), "Prn": (98, -30),
    "Cm": (90, -40), "G_s": (78, 12), "N_s": (75, 6), "Me_s": (58, -128), "Sts": (78, -70),
    "Sti": (78, -72), "U6": (32, -68), "L6": (32, -71), "UPM": (48, -70), "LPM": (48, -72.5),
    "RP": (-10, -50), "MT": (5, -95), "UAL": (62, -50), "UAP": (52, -50), "LAL": (57, -92),
    "LAI": (45, -92),
}


def test_full_realistic_and_identities():
    assert set(REALISTIC) == set(SPEC["landmarks"])
    v, flags = rm.compute_all_with_flags(REALISTIC, SPEC)
    assert list(v) == list(SPEC["measurements"])                  # every id, spec order
    assert all(isinstance(x, float) for x in v.values()), [k for k, x in v.items() if x is None]
    assert flags == {}                                             # U1L/L1L present
    assert close(v["ANB"], v["SNA"] - v["SNB"])
    # FOP_FH — the duplicate of FH_FOP found on 30.10 — is no longer in spec/ (snapshot refreshed, аудит 17.11, P2-02)
    assert "FOP_FH" not in v
    # bjork_jarabak.yaml note: sum = 360° + angle between SN and Go–Me
    sn_gome = rm.line_angle((REALISTIC["S"], REALISTIC["N"]), (REALISTIC["Go"], REALISTIC["Me"]))
    assert close(v["Bjork_sum"], 360.0 + sn_gome)
    # Wits via A, B equals (AO − BO)·u along M6c→PMc
    p = rm.build_points(REALISTIC, SPEC)
    u = rm.direction(p["M6c"], p["PMc"])
    wits_ao_bo = (p["AO"][0] - p["BO"][0]) * u[0] + (p["AO"][1] - p["BO"][1]) * u[1]
    assert close(v["Wits"], wits_ao_bo)
    assert close(v["Jarabak_ratio"], 100 * math.dist(REALISTIC["S"], REALISTIC["Go"])
                 / math.dist(REALISTIC["N"], REALISTIC["Me"]))


def test_missing_points_propagate():
    pts = dict(REALISTIC)
    del pts["S"]
    v = rm.compute_all(pts, SPEC)
    for mid in ["SNA", "SNB", "ANB", "SN_GoGn", "N_S_Ar", "S_Ar_Go", "Bjork_sum",
                "Jarabak_ratio", "U1_SN", "SN_FOP", "SN_FH", "SN_PP"]:
        assert v[mid] is None, mid
    assert v["Ar_Go_Me"] is not None and v["FMA"] is not None and v["LAFH_ratio"] is not None
    pts = dict(REALISTIC)
    del pts["UPM"]                              # PMc -> None -> AO, BO, all FOP measures None
    v = rm.compute_all(pts, SPEC)
    for mid in ["Wits", "Overjet", "Overbite", "SN_FOP", "FH_FOP", "PP_FOP", "MP_FOP",
                "U1_FOP", "L1_FOP"]:
        assert v[mid] is None, mid
    pts["UPM"] = (float("nan"), 0.0)            # NaN coordinate counts as missing
    assert rm.compute_all(pts, SPEC)["Wits"] is None
    v = rm.compute_all({}, SPEC)                # nothing at all -> every value None
    assert len(v) == 42 and all(x is None for x in v.values())


def test_degenerate_geometry_gives_none():
    # coincident points -> undefined direction -> None (interpretation, see report)
    v = rm.compute_all({"S": (0, 0), "N": (0, 0), "A": (1, -5)}, SPEC)
    assert v["SNA"] is None
    v = rm.compute_all({"N": (0, 0), "A": (0, -50), "U1A": (3, -60), "U1T": (3, -60)}, SPEC)
    assert v["U1_NA_deg"] is None               # zero-length tooth axis


# ------------------------------------------------------------------------------------------
def main() -> int:
    tests = [(name, fn) for name, fn in sorted(globals().items())
             if name.startswith("test_") and callable(fn)]
    failed = 0
    for name, fn in tests:
        try:
            fn()
            print(f"PASS  {name}")
        except Exception:                        # noqa: BLE001
            failed += 1
            print(f"FAIL  {name}")
            traceback.print_exc()
    print(f"\n{len(tests) - failed}/{len(tests)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
