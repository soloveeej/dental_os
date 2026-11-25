"""Self-check of ref_doubling.py on hand-computed cases.

Every expected value in the hand cases is derived by hand from reference/spec/doubling.md (the
derivation is in the comment next to it); none is produced by the code under test.  The last
three tests are numeric self-consistency checks (direct line intersections, contours built from
the model) — they come in addition to the hand cases, not instead of them.

Run:  cd packages/dental-ceph && uv run pytest reference/test_ref_doubling_selfcheck.py -q \
          -p no:cacheprovider -o addopts=""
"""
from __future__ import annotations

import math
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)            # `python3 -I` does not put the script dir on sys.path

import ref_doubling as rd

TOL = 1e-9
SQ3 = math.sqrt(3.0)


def close(a, b, tol=TOL):
    return a is not None and b is not None and abs(a - b) <= tol


def vclose(a, b, tol=TOL):
    return (a is not None and b is not None
            and abs(a[0] - b[0]) <= tol and abs(a[1] - b[1]) <= tol)


def asin_deg(x):
    return math.degrees(math.asin(x))


PAIR_KEYS = {"expected", "observed", "residual", "residual_head", "psi_deg", "inconsistent"}


# ------------------------------------------------------------------------------------------
# §1 Coordinates, rotation, head horizontal
# ------------------------------------------------------------------------------------------

def test_to_model_and_back_not_mirrored():
    # W = 1000 px, sx = 0.25 mm/px, sy = 0.5 mm/px, profile faces right (not mirrored).
    # px (400, 100): x = u·sx = 400·0.25 = 100; y = −v·sy = −100·0.5 = −50
    assert vclose(rd.to_model((400, 100), 1000, 0.25, 0.5, False), (100.0, -50.0))
    # inverse: u = x/sx = 100/0.25 = 400; v = −y/sy = 50/0.5 = 100
    assert vclose(rd.to_pixels((100.0, -50.0), 1000, 0.25, 0.5, False), (400.0, 100.0))
    # the top-left corner is the origin; lower in the image (v grows) is lower (y falls)
    assert vclose(rd.to_model((0, 0), 1000, 0.25, 0.5, False), (0.0, 0.0))
    assert vclose(rd.to_model((0, 300), 1000, 0.25, 0.5, False), (0.0, -150.0))
    # non-binary steps: W = 2000, sx = 0.1, sy = 0.2, px (500, 300) -> (50, −60)
    assert vclose(rd.to_model((500, 300), 2000, 0.1, 0.2, False), (50.0, -60.0))


def test_to_model_and_back_mirrored():
    # mirrored (profile faces left): x = (W − u)·sx = (1000 − 400)·0.25 = 150; y = −50 unchanged
    assert vclose(rd.to_model((400, 100), 1000, 0.25, 0.5, True), (150.0, -50.0))
    # inverse: u = W − x/sx = 1000 − 150/0.25 = 1000 − 600 = 400; v = −y/sy = 100
    assert vclose(rd.to_pixels((150.0, -50.0), 1000, 0.25, 0.5, True), (400.0, 100.0))
    # left edge u = 0 -> x = W·sx = 250 (most forward); right edge u = W -> x = 0
    assert vclose(rd.to_model((0, 0), 1000, 0.25, 0.5, True), (250.0, 0.0))
    assert vclose(rd.to_model((1000, 0), 1000, 0.25, 0.5, True), (0.0, 0.0))
    # mirroring reverses x: u 400 -> 500 moves x 150 -> 125 (backwards)
    assert vclose(rd.to_model((500, 100), 1000, 0.25, 0.5, True), (125.0, -50.0))
    # W = 2000, sx = 0.1, sy = 0.2, px (500, 300): x = (2000 − 500)·0.1 = 150, y = −60; and back
    assert vclose(rd.to_model((500, 300), 2000, 0.1, 0.2, True), (150.0, -60.0))
    assert vclose(rd.to_pixels((150.0, -60.0), 2000, 0.1, 0.2, True), (500.0, 300.0))


def test_rotate():
    # rot(a, θ) = (a_x cos θ − a_y sin θ, a_x sin θ + a_y cos θ), counter-clockwise
    # (1, 0) by 90: (1·0 − 0·1, 1·1 + 0·0) = (0, 1) — forward turns up
    assert vclose(rd.rotate((1, 0), 90), (0.0, 1.0))
    # (1, 2) by 180: (−1, −2)
    assert vclose(rd.rotate((1, 2), 180), (-1.0, -2.0))
    # (3, 4) by −90: cos = 0, sin = −1 -> (3·0 − 4·(−1), 3·(−1) + 4·0) = (4, −3)
    assert vclose(rd.rotate((3, 4), -90), (4.0, -3.0))
    # (2, 0) by 30: (2 cos30, 2 sin30) = (√3, 1)
    assert vclose(rd.rotate((2, 0), 30), (SQ3, 1.0))
    # rot(rot(a, θ), −θ) = a
    assert vclose(rd.rotate(rd.rotate((0.3, -1.7), 37), -37), (0.3, -1.7))


def test_horizontal_fh():
    # α = atan2(Or_y − Po_y, Or_x − Po_x)
    # Or − Po = (70, 0) -> 0°
    a, src = rd.horizontal_deg(po=(-10, -20), or_=(60, -20))
    assert close(a, 0.0) and src == "FH"
    # Or − Po = (10, 10) -> 45°
    a, src = rd.horizontal_deg(po=(0, 0), or_=(10, 10))
    assert close(a, 45.0) and src == "FH"
    # Or − Po = (√3, −1) -> −30°; FH wins over S–N when both are given
    a, src = rd.horizontal_deg(po=(1, 1), or_=(1 + SQ3, 0), s=(0, 0), n=(10, 3))
    assert close(a, -30.0) and src == "FH"


def test_horizontal_hp_sn_minus_7():
    # Or missing: α = atan2(N − S) − 7°; S→N = (10, 0) -> 0 − 7 = −7
    a, src = rd.horizontal_deg(po=(0, 0), s=(0, 0), n=(10, 0))
    assert close(a, -7.0) and src == "HP_SN_minus_7"
    # Po missing: N − S = 70·(cos7°, sin7°) -> 7 − 7 = 0
    c7, s7 = math.cos(math.radians(7)), math.sin(math.radians(7))
    a, src = rd.horizontal_deg(or_=(50, 0), s=(1, 2), n=(1 + 70 * c7, 2 + 70 * s7))
    assert close(a, 0.0) and src == "HP_SN_minus_7"
    # |Or − Po| = 1e-7 ≤ 1e-6 -> «як немає FH» -> HP: S→N = (0, 5) -> 90 − 7 = 83
    a, src = rd.horizontal_deg(po=(3, 3), or_=(3 + 1e-7, 3), s=(0, 0), n=(0, 5))
    assert close(a, 83.0) and src == "HP_SN_minus_7"
    # literal reading (no wrap): S→N = (−10, −1): atan2 = −(180° − atan 0.1) = −174.289…°,
    # −7 -> −181.289…° (SPEC AMBIGUITY: no normalisation into (−180°, 180°] is specified)
    a, src = rd.horizontal_deg(s=(0, 0), n=(-10, -1))
    assert close(a, -180.0 + math.degrees(math.atan(0.1)) - 7.0) and src == "HP_SN_minus_7"


def test_horizontal_image_fallback():
    # nothing usable -> α = 0, "image"
    assert rd.horizontal_deg() == (0.0, "image")
    a, src = rd.horizontal_deg(po=(0, 0), s=(0, 0))          # Or and N missing
    assert close(a, 0.0) and src == "image"
    # |Or − Po| = 5e-7 ≤ 1e-6 and |N − S| = 0 ≤ 1e-6 -> both as missing
    a, src = rd.horizontal_deg(po=(1, 1), or_=(1 + 5e-7, 1), s=(2, 2), n=(2, 2))
    assert close(a, 0.0) and src == "image"


# ------------------------------------------------------------------------------------------
# §2 Central ray
# ------------------------------------------------------------------------------------------

def test_central_ray_from_po():
    # α = 0: c = Po + (2.3, −10.3) = (10 + 2.3, 20 − 10.3) = (12.3, 9.7)
    assert vclose(rd.central_ray_from_po((10, 20), 0.0), (12.3, 9.7))
    # α = 90: rot((2.3, −10.3), 90) = (2.3·0 − (−10.3)·1, 2.3·1 + (−10.3)·0) = (10.3, 2.3)
    #   ("forward along the horizontal" is now +y, "down" is +x) -> c = (20.3, 22.3)
    assert vclose(rd.central_ray_from_po((10, 20), 90.0), (20.3, 22.3))
    # α = −30: rot((2.3, −10.3), −30) = (2.3·cos30 − 10.3·sin30, −2.3·sin30 − 10.3·cos30)
    #        = (1.15√3 − 5.15, −1.15 − 5.15√3)
    assert vclose(rd.central_ray_from_po((10, 20), -30.0),
                  (10 + 1.15 * SQ3 - 5.15, 20 - 1.15 - 5.15 * SQ3))
    # custom offset (1, 0), α = 180 -> (−1, 0) -> c = (9, 20)
    assert vclose(rd.central_ray_from_po((10, 20), 180.0, offset_mm=(1, 0)), (9.0, 20.0))


def test_central_ray_from_ear_rods():
    # c = (ρ·p_near − p_far)/(ρ − 1)
    # p_near (2, 1), p_far (3, 2), ρ = 2: ((4 − 3)/1, (2 − 2)/1) = (1, 0);
    #   check: p_far − c = (2, 2) = ρ·(p_near − c) = 2·(1, 1) — both marks scaled about c
    assert vclose(rd.central_ray_from_ear_rods((2, 1), (3, 2), 2.0), (1.0, 0.0))
    # p_near (8, 4), p_far (10, 5), ρ = 1.25: ((10 − 10)/0.25, (5 − 5)/0.25) = (0, 0)
    assert vclose(rd.central_ray_from_ear_rods((8, 4), (10, 5), 1.25), (0.0, 0.0))
    # p_near (−3, 7), p_far (−5, 10), ρ = 1.5: ((−4.5 + 5)/0.5, (10.5 − 10)/0.5) = (1, 1)
    #   check: p_far − c = (−6, 9) = 1.5·(−4, 6) = 1.5·(p_near − c)
    assert vclose(rd.central_ray_from_ear_rods((-3, 7), (-5, 10), 1.5), (1.0, 1.0))
    # «ρ ≤ 1 — помилка (ValueError)»
    for bad in (1.0, 0.8, 0.0, -2.0):
        with pytest.raises(ValueError):
            rd.central_ray_from_ear_rods((0, 0), (1, 1), bad)


# ------------------------------------------------------------------------------------------
# §3 Expected doubling
# ------------------------------------------------------------------------------------------

def test_geometric_doubling():
    # G = 2h·(g ⊙ r)/D, h = 50, r = (30, −40), D = 1500
    # g = (1, 1): 100·(30, −40)/1500 = (2, −8/3)
    assert vclose(rd.geometric_doubling(50, (30, -40), 1500, (1, 1)), (2.0, -8.0 / 3.0))
    # g = (1, 0) — y is the scanning axis: (2, 0);  g = (0, 1) — x is: (0, −8/3)
    assert vclose(rd.geometric_doubling(50, (30, -40), 1500, (1, 0)), (2.0, 0.0))
    assert vclose(rd.geometric_doubling(50, (30, -40), 1500, (0, 1)), (0.0, -8.0 / 3.0))
    # g = (0.5, 2), h = 40, r = (−25, 10), D = 1000: 80·(−12.5, 20)/1000 = (−1, 1.6)
    assert vclose(rd.geometric_doubling(40, (-25, 10), 1000, (0.5, 2)), (-1.0, 1.6))
    # on the central ray (r = 0) there is no geometric doubling
    assert vclose(rd.geometric_doubling(50, (0, 0), 1500, (1, 1)), (0.0, 0.0))


def test_predicted_doubling():
    # Δ = G + rot(2h·ω, α), ω = (sin ψ, sin φ) passed as the sines
    # rotation only (r = 0 -> G = 0), h = 50, ω = (0.1, 0): 2hω = (10, 0)
    assert vclose(rd.predicted_doubling(50, (0, 0), 1500, (1, 1), (0.1, 0), 0.0), (10.0, 0.0))
    #   α = 90: rot((10, 0), 90) = (0, 10) — the head system is turned in the image
    assert vclose(rd.predicted_doubling(50, (0, 0), 1500, (1, 1), (0.1, 0), 90.0), (0.0, 10.0))
    # tilt only, ω = (0, 0.1): (0, 10)
    assert vclose(rd.predicted_doubling(50, (0, 0), 1500, (1, 1), (0, 0.1), 0.0), (0.0, 10.0))
    # full: G(50, (30, −40), 1500, (1, 1)) = (2, −8/3); ω = (0.1, 0.05) -> 2hω = (10, 5);
    #   α = 30: rot((10, 5), 30) = (10cos30 − 5sin30, 10sin30 + 5cos30) = (5√3 − 2.5, 5 + 2.5√3)
    exp = (2.0 + 5 * SQ3 - 2.5, -8.0 / 3.0 + 5.0 + 2.5 * SQ3)
    assert vclose(rd.predicted_doubling(50, (30, -40), 1500, (1, 1), (0.1, 0.05), 30.0), exp)
    # no rotation (ω = 0): Δ = G whatever α is
    assert vclose(rd.predicted_doubling(50, (30, -40), 1500, (1, 1), (0, 0), 30.0),
                  (2.0, -8.0 / 3.0))


# ------------------------------------------------------------------------------------------
# §3а Half-width h
# ------------------------------------------------------------------------------------------
# A small prior table in the §3а format (numbers chosen for easy arithmetic) and the premolar
# settings with the spec's own values.
HW_TABLE = {
    "Go": {"M": [48.0, 3.0], "F": [44.0, 2.0], "any": [46.0, 2.5]},
    "Ar": {"M": [52.0, 2.0], "F": [48.0, 2.0], "any": [50.0, 2.5]},
    "Co": {"any": [50.0, 3.0]},
    "U6": {"M": [26.0, 2.0], "any": [25.0, 2.0]},
    "L6": {"any": [24.0, 2.5]},
    "canine": {"M": [17.0, 1.0], "any": [16.0, 1.5]},
    "RP": {"interpolate": ["Go", "Ar"], "by": "height", "sd_mm": 4.0},
    "MT": {"like": "Go", "sd_factor": 1.5},
    "Po": {"M": [70.0, 3.0], "F": [66.0, 3.0]},          # an entry WITHOUT "any"
}
HW_PM = {"from": "canine", "to": {"UPM": "U6", "LPM": "L6"},
         "position": {"PM1": 0.3333, "PM2": 0.6667}, "sd_mm": {"LPM": 3.0}}


def hw(code, **kw):
    return rd.half_width(code, HW_TABLE, HW_PM, **kw)


def hwclose(got, exp):
    return len(got) == 2 and close(got[0], exp[0]) and close(got[1], exp[1])


def test_half_width_table_entry_sex_or_any():
    # «береться запис статі пацієнта (M / F), якщо він є, інакше any»
    assert hwclose(hw("Go", sex="M"), (48.0, 3.0))
    assert hwclose(hw("Go", sex="F"), (44.0, 2.0))
    assert hwclose(hw("Go"), (46.0, 2.5))                 # sex unknown -> any
    assert hwclose(hw("Go", sex="X"), (46.0, 2.5))        # no such row -> any
    assert hwclose(hw("Ar", sex="F"), (48.0, 2.0))
    assert hwclose(hw("Co", sex="M"), (50.0, 3.0))        # Co has only any
    assert hwclose(hw("U6", sex="F"), (25.0, 2.0))        # U6 has M and any, no F -> any


def test_half_width_unknown_point():
    # «Точки, якої в таблиці немає (чи її запис без any), — h невідома (None)»
    assert hw("Xx", sex="M") == (None, None)
    assert hw("Ba") == (None, None)
    # Po has M and F rows but no "any" -> None, even for sex M (SPEC AMBIGUITY: literal reading)
    assert hw("Po", sex="M") == (None, None)
    assert hw("Po") == (None, None)
    # empty / missing table
    assert rd.half_width("Go", {}, HW_PM, sex="M") == (None, None)
    assert rd.half_width("Go", None, None, sex="M") == (None, None)


def test_half_width_rp_between_go_and_ar_by_height():
    # RP = {interpolate: [Go, Ar], by: height, sd_mm: 4}; α = 0 -> up = rot((0, 1), 0) = (0, 1)
    # Go = (0, −80), Ar = (0, −30), RP = (−3, −70): f = ((RP − Go)·up)/((Ar − Go)·up) = 10/50 = 0.2
    pts = {"Go": (0, -80), "Ar": (0, -30), "RP": (-3, -70)}
    # M: h = h_Go + f·(h_Ar − h_Go) = 48 + 0.2·(52 − 48) = 48.8; SD = sd_mm = 4
    assert hwclose(hw("RP", sex="M", pts=pts), (48.8, 4.0))
    # «середні за статтю»: F 44 + 0.2·(48 − 44) = 44.8; no sex (any) 46 + 0.2·(50 − 46) = 46.8
    assert hwclose(hw("RP", sex="F", pts=pts), (44.8, 4.0))
    assert hwclose(hw("RP", pts=pts), (46.8, 4.0))
    # RP at Go's height -> f = 0 -> h_Go = 48; at Ar's height -> f = 1 -> h_Ar = 52 (M)
    assert hwclose(hw("RP", sex="M", pts={**pts, "RP": (5, -80)}), (48.0, 4.0))
    assert hwclose(hw("RP", sex="M", pts={**pts, "RP": (5, -30)}), (52.0, 4.0))


def test_half_width_rp_clamp_and_fallback():
    pts = {"Go": (0, -80), "Ar": (0, -30)}
    # «f обмежено [0; 1]»: below Go, RP = (0, −90): f = −10/50 = −0.2 -> 0 -> h_Go = 48 (M)
    assert hwclose(hw("RP", sex="M", pts={**pts, "RP": (0, -90)}), (48.0, 4.0))
    # above Ar, RP = (0, −20): f = 60/50 = 1.2 -> 1 -> h_Ar = 52 (M)
    assert hwclose(hw("RP", sex="M", pts={**pts, "RP": (0, -20)}), (52.0, 4.0))
    # «коли однієї з трьох точок немає чи |(Ar − Go) · up| ≤ 10⁻⁶ — f = 0,5»:
    #   h = 48 + 0.5·(52 − 48) = 50 (M) — RP missing, no pts at all, Ar missing, RP given as None
    assert hwclose(hw("RP", sex="M", pts=pts), (50.0, 4.0))
    assert hwclose(hw("RP", sex="M"), (50.0, 4.0))
    assert hwclose(hw("RP", sex="M", pts={"Go": (0, -80), "RP": (0, -70)}), (50.0, 4.0))
    assert hwclose(hw("RP", sex="M", pts={**pts, "RP": None}), (50.0, 4.0))
    #   Go and Ar at the same height ((Ar − Go)·up = 0), and 5e-7 apart (≤ 1e-6)
    flat = {"Go": (0, -50), "Ar": (30, -50), "RP": (10, -40)}
    assert hwclose(hw("RP", sex="M", pts=flat), (50.0, 4.0))
    assert hwclose(hw("RP", sex="M", pts={**flat, "Ar": (30, -50 + 5e-7)}), (50.0, 4.0))
    #   no sex: 46 + 0.5·(50 − 46) = 48
    assert hwclose(hw("RP", pts=pts), (48.0, 4.0))


def test_half_width_rp_height_along_head_vertical():
    # α = 90: up = rot((0, 1), 90) = (−1, 0) — "height" runs along −x
    # Go = (10, 0), Ar = (−40, 0), RP = (0, 5): (Ar − Go)·up = (−50)(−1) = 50,
    #   (RP − Go)·up = (−10)(−1) + 5·0 = 10 -> f = 0.2 -> h = 48 + 0.2·4 = 48.8 (M)
    pts = {"Go": (10, 0), "Ar": (-40, 0), "RP": (0, 5)}
    assert hwclose(hw("RP", sex="M", pts=pts, alpha_deg=90.0), (48.8, 4.0))
    # the same points with α = 0: (Ar − Go)·(0, 1) = 0 -> f = 0.5 -> 50
    assert hwclose(hw("RP", sex="M", pts=pts, alpha_deg=0.0), (50.0, 4.0))


def test_half_width_mt_like_go():
    # MT = {like: Go, sd_factor: 1.5}: «те саме середнє, SD × sd_factor»
    # M: (48, 3·1.5 = 4.5); F: (44, 2·1.5 = 3); no sex: (46, 2.5·1.5 = 3.75)
    assert hwclose(hw("MT", sex="M"), (48.0, 4.5))
    assert hwclose(hw("MT", sex="F"), (44.0, 3.0))
    assert hwclose(hw("MT"), (46.0, 3.75))
    # no Go in the table -> MT has no h either
    assert rd.half_width("MT", {"MT": {"like": "Go", "sd_factor": 1.5}}, HW_PM) == (None, None)


def test_half_width_premolars_from_fop_variant():
    # h = h_ікла + p·(h_моляра − h_ікла), p = position[PM1] = 0.3333 or position[PM2] = 0.6667;
    # UPM -> U6, LPM -> L6; canine (M) = (17, 1), (any) = (16, 1.5); U6 (M) = (26, 2),
    # (any) = (25, 2); L6 (any) = (24, 2.5); sd_mm only for LPM (3.0)
    # UPM, PM1, M: 17 + 0.3333·(26 − 17) = 19.9997; SD linear 1 + 0.3333·(2 − 1) = 1.3333
    assert hwclose(hw("UPM", sex="M", fop_variant="PM1"), (19.9997, 1.3333))
    # UPM, PM2, M: 17 + 0.6667·9 = 23.0003; SD 1 + 0.6667·1 = 1.6667
    assert hwclose(hw("UPM", sex="M", fop_variant="PM2"), (23.0003, 1.6667))
    # UPM, PM1, no sex: 16 + 0.3333·(25 − 16) = 18.9997; SD 1.5 + 0.3333·(2 − 1.5) = 1.66665
    assert hwclose(hw("UPM", fop_variant="PM1"), (18.9997, 1.66665))
    # LPM, PM1, M: canine (17, 1), L6 -> any (24, 2.5): 17 + 0.3333·7 = 19.3331; SD = sd_mm 3.0
    assert hwclose(hw("LPM", sex="M", fop_variant="PM1"), (19.3331, 3.0))
    # LPM, PM2, no sex: 16 + 0.6667·(24 − 16) = 21.3336; SD 3.0
    assert hwclose(hw("LPM", fop_variant="PM2"), (21.3336, 3.0))


def test_half_width_premolars_from_fdi_number():
    # «інший варіант — з номера зуба FDI ...: квадрант 1–4 і зуб 4 — PM1, зуб 5 — PM2»
    # x4 -> PM1: UPM 14 -> 19.9997 / 1.3333 (M), LPM 44 -> 19.3331 / 3.0 (M)
    teeth = {"upper_premolar": 14, "lower_premolar": 44}
    assert hwclose(hw("UPM", sex="M", fop_variant="M1", fop_teeth=teeth), (19.9997, 1.3333))
    assert hwclose(hw("LPM", sex="M", fop_variant="M1", fop_teeth=teeth), (19.3331, 3.0))
    # x5 -> PM2: UPM 25 -> 23.0003 / 1.6667; LPM 35 -> 17 + 0.6667·7 = 21.6669 / 3.0
    teeth = {"upper_premolar": 25, "lower_premolar": 35}
    assert hwclose(hw("UPM", sex="M", fop_variant="M1", fop_teeth=teeth), (23.0003, 1.6667))
    assert hwclose(hw("LPM", sex="M", fop_variant="M1", fop_teeth=teeth), (21.6669, 3.0))
    # a string number "24" -> PM1; no variant at all (None) also goes to the number
    # (SPEC AMBIGUITY: None read as «інший варіант»)
    assert hwclose(hw("UPM", sex="M", fop_teeth={"upper_premolar": "24"}), (19.9997, 1.3333))
    # the PM1 / PM2 variant comes first: PM1 with tooth 15 -> PM1
    assert hwclose(hw("UPM", sex="M", fop_variant="PM1", fop_teeth={"upper_premolar": 15}),
                   (19.9997, 1.3333))
    # «інакше (молочний зуб, номера немає) — h невідома»: deciduous 54, 64, 74, 85 (quadrants
    # 5–8), a canine 13, a molar 16, no quadrant (4), quadrant 9 (94), no number, not a number
    for tooth in (54, 64, 74, 85, 13, 16, 4, 94, None, "x5"):
        assert hw("UPM", sex="M", fop_variant="M1",
                  fop_teeth={"upper_premolar": tooth}) == (None, None), tooth
    assert hw("UPM", sex="M", fop_variant="M1") == (None, None)                 # no fop_teeth
    assert hw("LPM", sex="M", fop_teeth={"upper_premolar": 14}) == (None, None)  # LPM reads lower_premolar
    # the canine missing from the table -> h unknown
    table = {k: val for k, val in HW_TABLE.items() if k != "canine"}
    assert rd.half_width("UPM", table, HW_PM, sex="M", fop_variant="PM1") == (None, None)


# ------------------------------------------------------------------------------------------
# §4 One contour
# ------------------------------------------------------------------------------------------

def test_single_midpoints():
    # m₊ = p − Δ/2, m₋ = p + Δ/2; p = (10, 20), Δ = (4, −2) -> m₊ = (8, 21), m₋ = (12, 19)
    m = rd.single_midpoints((10, 20), (4, -2))
    assert set(m) == {"+", "-"}
    assert vclose(m["+"], (8.0, 21.0)) and vclose(m["-"], (12.0, 19.0))
    # the "+" contour of a structure whose middle is (0, 0), Δ = (2, 6), sits at +Δ/2 = (1, 3):
    # m₊ of it is the middle again, m₋ a full Δ further: (1, 3) + (1, 3) = (2, 6)
    m = rd.single_midpoints((1, 3), (2, 6))
    assert vclose(m["+"], (0.0, 0.0)) and vclose(m["-"], (2.0, 6.0))


# ------------------------------------------------------------------------------------------
# §5 Oblique projection
# ------------------------------------------------------------------------------------------

def test_oblique_projection():
    # O(u, v)·x = v·(x × u)/(v × u)
    # u = (0, 1), v = (1, 0): x × u = x_x·1 − x_y·0 = x_x, v × u = 1 -> (x_x, 0)
    assert vclose(rd.oblique((3, 5), (0, 1), (1, 0)), (3.0, 0.0))
    # u, v are normalised inside: u = (0, 5), v = (3, 0) -> the same
    assert vclose(rd.oblique((3, 5), (0, 5), (3, 0)), (3.0, 0.0))
    # u = (1, 1)/√2, v = (1, 0); x = (2, 0) ∥ v: x × u = 2/√2, v × u = 1/√2 -> t = 2 -> (2, 0)
    assert vclose(rd.oblique((2, 0), (1, 1), (1, 0)), (2.0, 0.0))
    # x = (0, 2): x × u = −2/√2 -> t = −2 -> (−2, 0): lifting a 45° line by 2 moves its
    # crossing with the x-axis back by 2
    assert vclose(rd.oblique((0, 2), (1, 1), (1, 0)), (-2.0, 0.0))
    # x ∥ u is invisible on the base: x = (3, 3) -> x × u = 0 -> (0, 0)
    assert vclose(rd.oblique((3, 3), (1, 1), (1, 0)), (0.0, 0.0))
    # u = (0, −1), v = (−0.6, −0.8), x = (−2, 1): x × u = (−2)(−1) − 1·0 = 2,
    #   v × u = (−0.6)(−1) − (−0.8)(0) = 0.6 -> t = 10/3 -> (−2, −8/3)
    assert vclose(rd.oblique((-2, 1), (0, -1), (-0.6, -0.8)), (-2.0, -8.0 / 3.0))
    # parallel (|v × u| = 0) and nearly parallel (|v × u| = 1e-13 ≤ 1e-12) -> None
    assert rd.oblique((1, 1), (1, 0), (2, 0)) is None
    assert rd.oblique((1, 1), (1, 1e-13), (1, 0)) is None
    # just above the limit: u = (1, 1e-11) -> v × u = 1e-11 > 1e-12; x = (0, 1e-11):
    #   x × u = −1e-11 -> t = −1 -> (−1, 0)
    assert vclose(rd.oblique((0, 1e-11), (1, 1e-11), (1, 0)), (-1.0, 0.0))


# ------------------------------------------------------------------------------------------
# §5 pair(): orientation, residual, ψ from one pair
# ------------------------------------------------------------------------------------------
# Plain-pair geometry: c = (0, 0), h = 50, D = 1000, g = (1, 1), α = 0
#   a = (18.875, −9.5), b = (21.125, −10.5): m = (20, −10) = r -> E = G = 100·(20, −10)/1000 = (2, −1)
P_A, P_B = (18.875, -9.5), (21.125, -10.5)


def test_pair_basic_and_order_independent():
    # d₀ = b − a = (2.25, −1); d₀·E = 4.5 + 1 = 5.5 > 1e-9·|d₀||E| -> σ = +1 -> d = (2.25, −1)
    # e = d − E = (0.25, 0); e_h = rot(e, 0) = e; sin ψ = |0.25|/(2·50) = 0.0025
    #   -> ψ = asin(0.0025) ≈ 0.143240°, consistent
    # swapped (b, a): d₀ = (−2.25, 1), d₀·E = −5.5 -> σ = −1 -> the same d = (2.25, −1)
    for first, second in ((P_A, P_B), (P_B, P_A)):
        res = rd.pair(first, second, (0, 0), 50, 1000, (1, 1), 0.0)
        assert set(res) == PAIR_KEYS
        assert vclose(res["expected"], (2.0, -1.0))
        assert vclose(res["observed"], (2.25, -1.0))
        assert vclose(res["residual"], (0.25, 0.0))
        assert vclose(res["residual_head"], (0.25, 0.0))
        assert close(res["psi_deg"], asin_deg(0.0025))
        assert res["inconsistent"] is False


def test_pair_alpha_moves_residual_into_head_system():
    # E = (2, −1) again (G does not depend on α).
    # (i) the basic contours, α = 90: e = (0.25, 0), e_h = rot(e, −90) = (0, −0.25)
    #     -> e_h,x = 0 -> sin ψ = 0 -> ψ = 0
    res = rd.pair(P_A, P_B, (0, 0), 50, 1000, (1, 1), 90.0)
    assert vclose(res["expected"], (2.0, -1.0))
    assert vclose(res["residual_head"], (0.0, -0.25))
    assert close(res["psi_deg"], 0.0) and res["inconsistent"] is False
    # (ii) a = (19, −9.625), b = (21, −10.375): m = (20, −10), d₀ = (2, −0.75), d₀·E = 4.75 > 0
    #     -> d = (2, −0.75), e = (0, 0.25); α = 90: e_h = rot((0, 0.25), −90) = (0.25, 0)
    #     -> sin ψ = 0.25/100 = 0.0025; with α = 0: e_h = (0, 0.25) -> ψ = 0
    a, b = (19, -9.625), (21, -10.375)
    res = rd.pair(a, b, (0, 0), 50, 1000, (1, 1), 90.0)
    assert vclose(res["residual"], (0.0, 0.25))
    assert vclose(res["residual_head"], (0.25, 0.0))
    assert close(res["psi_deg"], asin_deg(0.0025))
    assert close(rd.pair(a, b, (0, 0), 50, 1000, (1, 1), 0.0)["psi_deg"], 0.0)
    # (iii) α = 30: e_h = rot((0, 0.25), −30) = (0.25·sin30, 0.25·cos30) = (0.125, 0.125√3)
    #     -> sin ψ = 0.125/100 = 0.00125
    res = rd.pair(a, b, (0, 0), 50, 1000, (1, 1), 30.0)
    assert vclose(res["residual_head"], (0.125, 0.125 * SQ3))
    assert close(res["psi_deg"], asin_deg(0.00125))


def test_pair_orientation_tiebreak_when_expected_is_zero():
    # E = 0 when m = c (r = 0).  a = (1, 0), b = (−1, 0.5): m = (0, 0.25) = c
    # |E| = 0 -> first component of d₀ = (−2, 0.5) with |·| > 1e-12·|d₀|: x = −2 -> σ = −1
    # -> d = (2, −0.5) for either order; e = d − 0; α = 0: sin ψ = 2/100 = 0.02
    for first, second in (((1, 0), (-1, 0.5)), ((-1, 0.5), (1, 0))):
        res = rd.pair(first, second, (0, 0.25), 50, 1000, (1, 1), 0.0)
        assert vclose(res["expected"], (0.0, 0.0))
        assert vclose(res["observed"], (2.0, -0.5))
        assert vclose(res["residual"], (2.0, -0.5))
        assert close(res["psi_deg"], asin_deg(0.02))
    # x component 0 -> y decides: a = (0, 1), b = (0, −2), c = m = (0, −0.5): d₀ = (0, −3):
    # |0| is not > 1e-12·3, y = −3 -> σ = −1 -> d = (0, 3) for either order; e_h,x = 0 -> ψ = 0
    for first, second in (((0, 1), (0, -2)), ((0, -2), (0, 1))):
        res = rd.pair(first, second, (0, -0.5), 50, 1000, (1, 1), 0.0)
        assert vclose(res["observed"], (0.0, 3.0))
        assert close(res["psi_deg"], 0.0)


def test_pair_orientation_tiebreak_perpendicular_and_zero():
    # c = (0, 0), m = (10, 0) -> E = 100·(10, 0)/1000 = (1, 0)
    # a = (10, 1), b = (10, −1): d₀ = (0, −2) ⟂ E -> d₀·E = 0, not > 1e-9·2·1 -> tie-break:
    #   x = 0 skipped, y = −2 -> σ = −1 -> d = (0, 2); e = (0, 2) − (1, 0) = (−1, 2);
    #   sin ψ = |−1|/100 = 0.01  (for either order)
    for first, second in (((10, 1), (10, -1)), ((10, -1), (10, 1))):
        res = rd.pair(first, second, (0, 0), 50, 1000, (1, 1), 0.0)
        assert vclose(res["observed"], (0.0, 2.0))
        assert vclose(res["residual"], (-1.0, 2.0))
        assert close(res["psi_deg"], asin_deg(0.01))
    # a = b: d₀ = 0 -> |d₀| = 0; threshold 1e-12·max(0, 1e-300) = 1e-312; no component exceeds
    #   it -> σ = +1, d = (0, 0); e = −E = (−1, 0); sin ψ = 0.01
    res = rd.pair((10, 0), (10, 0), (0, 0), 50, 1000, (1, 1), 0.0)
    assert vclose(res["observed"], (0.0, 0.0))
    assert vclose(res["residual"], (-1.0, 0.0))
    assert close(res["psi_deg"], asin_deg(0.01))


def test_pair_orientation_relative_thresholds():
    # E = (1, 0): c = (−10, 0), m = (0, 0) -> r = (10, 0) -> G = (1, 0)
    # d₀ = (1e-12, −2) [a = (−5e-13, 1), b = (5e-13, −1)]:
    #   d₀·E = 1e-12 is not > 1e-9·|d₀|·|E| = 2e-9 -> tie-break;
    #   x: 1e-12 is not > 1e-12·|d₀| = 2e-12 -> skipped; y = −2 -> σ = −1 -> d = (−1e-12, 2)
    res = rd.pair((-5e-13, 1), (5e-13, -1), (-10, 0), 50, 1000, (1, 1), 0.0)
    assert vclose(res["expected"], (1.0, 0.0))
    assert vclose(res["observed"], (-1e-12, 2.0)) and res["observed"][0] < 0
    # d₀ = (1e-8, −2): d₀·E = 1e-8 > 2e-9 -> σ = sign(d₀·E) = +1 -> d = (1e-8, −2)
    res = rd.pair((-5e-9, 1), (5e-9, -1), (-10, 0), 50, 1000, (1, 1), 0.0)
    assert vclose(res["observed"], (1e-8, -2.0)) and res["observed"][0] > 0


def test_pair_explicit_orient():
    # basic geometry (E = (2, −1)); orient = −1 replaces σ:
    #   (a, b): d₀ = (2.25, −1) -> d = −d₀ = (−2.25, 1); e = (−2.25 − 2, 1 + 1) = (−4.25, 2);
    #   sin ψ = 4.25/100 = 0.0425
    res = rd.pair(P_A, P_B, (0, 0), 50, 1000, (1, 1), 0.0, orient=-1)
    assert vclose(res["observed"], (-2.25, 1.0))
    assert vclose(res["residual"], (-4.25, 2.0))
    assert close(res["psi_deg"], asin_deg(0.0425))
    #   (b, a), orient = −1: d₀ = (−2.25, 1) -> d = (2.25, −1) -> e = (0.25, 0):
    #   an explicit orient refers to the order given
    res = rd.pair(P_B, P_A, (0, 0), 50, 1000, (1, 1), 0.0, orient=-1)
    assert vclose(res["observed"], (2.25, -1.0)) and vclose(res["residual"], (0.25, 0.0))
    #   (b, a), orient = +1: d = d₀ = (−2.25, 1)
    res = rd.pair(P_B, P_A, (0, 0), 50, 1000, (1, 1), 0.0, orient=1)
    assert vclose(res["observed"], (-2.25, 1.0))


def test_pair_inconsistent_and_not_determined():
    # h = 1, m = c -> E = 0; a = (−1.5, 0), b = (1.5, 0): d₀ = (3, 0) -> tie-break σ = +1;
    # e = (3, 0): sin ψ = 3/(2·1) = 1.5 > 1 -> inconsistent; ψ = asin(min(1, 1.5)) = 90°
    res = rd.pair((-1.5, 0), (1.5, 0), (0, 0), 1, 1000, (1, 1), 0.0)
    assert res["inconsistent"] is True and close(res["psi_deg"], 90.0)
    # sin ψ = 1 exactly is not "> 1": e = (2, 0), h = 1 -> ψ = 90°, consistent
    res = rd.pair((-1, 0), (1, 0), (0, 0), 1, 1000, (1, 1), 0.0)
    assert res["inconsistent"] is False and close(res["psi_deg"], 90.0)
    # «h не задано — розрахунку немає (статус not_determined)», also for the Ar pair
    assert rd.pair((0, 0), (1, 0), (0, 0), None, 1000, (1, 1), 0.0) == {"status": "not_determined"}
    assert rd.pair((0, 0), (1, 0), (0, 0), None, 1000, (1, 1), 0.0,
                   ar_uv=((0, -1), (-1, 0))) == {"status": "not_determined"}


def test_pair_h_not_positive_chosen_reading():
    # SPEC AMBIGUITY (documents the chosen reading): h = 0 makes «sin ψ = |e_h,x|/(2h)» a division
    # by zero; read like the Ar rule «ψ немає, суперечливо» -> psi None, inconsistent True.
    # E = G = 2·0·…/D = 0; d₀ = (2, 0) -> σ = +1 -> d = e = (2, 0)
    res = rd.pair((-1, 0), (1, 0), (0, 0), 0.0, 1000, (1, 1), 0.0)
    assert res["psi_deg"] is None and res["inconsistent"] is True
    assert vclose(res["expected"], (0.0, 0.0)) and vclose(res["residual"], (2.0, 0.0))


# ------------------------------------------------------------------------------------------
# §5 The Ar pair
# ------------------------------------------------------------------------------------------
# Geometry: c = (0, 0), h = 50, D = 1000, g = (1, 1), Ar midpoint m = (−20, 10)
#   -> G = 100·(−20, 10)/1000 = (−2, 1)
# base direction v = (−0.6, −0.8) (back and down, towards Ba), ramus u = (0, −1) (DOWN to RP)
#   O(u, v)·G: G × u = (−2)(−1) − (1)(0) = 2, v × u = (−0.6)(−1) − (−0.8)(0) = 0.6 -> t = 10/3
#   E = (10/3)·v = (−2, −8/3)   (E − G = (0, −11/3) ∥ u: the ramus slides along itself)
# two Ar contours on the base line through m: a = m − 2v = (−18.8, 11.6), b = m + 2v = (−21.2, 8.4)
#   d₀ = 4v = (−2.4, −3.2); d₀·E = 4·(10/3) > 0 -> σ = +1 -> d = (−2.4, −3.2)
#   e = d − E = (4 − 10/3)·v = (2/3)·v = (−0.4, −8/15); e·v = 2/3
AR_V = (-0.6, -0.8)
AR_A, AR_B = (-18.8, 11.6), (-21.2, 8.4)
AR_E = (-2.0, -8.0 / 3.0)
AR_RES = (-0.4, -8.0 / 15.0)


def test_ar_pair_oblique_expected_and_psi_ramus_down():
    # α = 0, u = (0, −1): u_h = u, u_h,y = −1 < 0; v_h × u_h = v × u = 0.6; 2h·|u_h,y| = 100
    # |sin ψ| = |e·v|·|v_h × u_h|/(2h·|u_h,y|) = (2/3)(0.6)/100 = 0.004 -> ψ = asin(0.004) ≈ 0.229184°
    # physics cross-check: a rotation ψ shifts the other ramus by x = (2h sin ψ, 0) = (0.4, 0);
    #   along the base that is t = (x × u)/(v × u) = (0.4·(−1))/0.6 = −2/3, |t| = |e·v| ✓
    for first, second in ((AR_A, AR_B), (AR_B, AR_A)):
        res = rd.pair(first, second, (0, 0), 50, 1000, (1, 1), 0.0, ar_uv=((0, -1), AR_V))
        assert set(res) == PAIR_KEYS
        assert vclose(res["expected"], AR_E)
        assert vclose(res["observed"], (-2.4, -3.2))
        assert vclose(res["residual"], AR_RES)
        assert vclose(res["residual_head"], AR_RES)
        assert close(res["psi_deg"], asin_deg(0.004)) and res["psi_deg"] >= 0
        assert res["inconsistent"] is False


def test_ar_pair_ramus_up_and_non_unit_directions():
    # u = (0, 1) (UP): G × u = −2, v × u = −0.6 -> the same t = 10/3, the same E and the same
    # |sin ψ| = (2/3)(0.6)/100 = 0.004: the sign of u does not matter
    res = rd.pair(AR_A, AR_B, (0, 0), 50, 1000, (1, 1), 0.0, ar_uv=((0, 1), AR_V))
    assert vclose(res["expected"], AR_E) and close(res["psi_deg"], asin_deg(0.004))
    # non-unit u = (0, −7), v = (−3, −4) (= 5·v) are normalised -> identical numbers
    # (without normalisation e·v·|v × u| would be 25 times larger)
    res = rd.pair(AR_A, AR_B, (0, 0), 50, 1000, (1, 1), 0.0, ar_uv=((0, -7), (-3, -4)))
    assert vclose(res["expected"], AR_E) and vclose(res["residual"], AR_RES)
    assert close(res["psi_deg"], asin_deg(0.004))


def test_ar_pair_with_head_tilt_alpha_30():
    # α = 30, u = (0, −1): u_h = rot(u, −30) = (0·cos30 − (−1)·sin(−30), 0·sin(−30) + (−1)·cos30)
    #   = (−1/2, −√3/2): u_h,y = −√3/2 < 0 (still pointing down in the head system)
    # E and e do not depend on α; v_h × u_h = v × u = 0.6
    # |sin ψ| = (2/3)(0.6)/(100·√3/2) = 0.008/√3 ≈ 0.0046188
    # e_h = rot(e, −30) = (e_x cos30 + e_y sin30, −e_x sin30 + e_y cos30)
    #     = (−0.2√3 − 4/15, 0.2 − (4/15)√3)
    res = rd.pair(AR_A, AR_B, (0, 0), 50, 1000, (1, 1), 30.0, ar_uv=((0, -1), AR_V))
    assert vclose(res["expected"], AR_E) and vclose(res["residual"], AR_RES)
    assert vclose(res["residual_head"], (-0.2 * SQ3 - 4.0 / 15.0, 0.2 - 4.0 / 15.0 * SQ3))
    assert close(res["psi_deg"], asin_deg(0.008 / SQ3)) and res["inconsistent"] is False


def test_ar_pair_ramus_horizontal_in_head_system_has_no_psi():
    # α = 90, u = (0, −1): u_h = rot(u, −90) = (−1, 0) -> u_h,y = 0 -> 2h·|u_h,y| = 0 ≤ 1e-9:
    # a pure rotation slides that ramus along itself -> «ψ немає, суперечливо»
    # E and e unchanged; e_h = rot(e, −90) = (e_y, −e_x) = (−8/15, 0.4)
    res = rd.pair(AR_A, AR_B, (0, 0), 50, 1000, (1, 1), 90.0, ar_uv=((0, -1), AR_V))
    assert res["psi_deg"] is None and res["inconsistent"] is True
    assert vclose(res["expected"], AR_E) and vclose(res["residual_head"], (-8.0 / 15.0, 0.4))


def test_ar_pair_inconsistent():
    # h = 0.5: G = 1·(−20, 10)/1000 = (−0.02, 0.01); G × u = 0.02 -> t = 0.02/0.6 = 1/30
    #   -> E = v/30; d = 4v (d₀·E > 0, σ = +1) -> e = (4 − 1/30)·v = (119/30)·v, e·v = 119/30
    # |sin ψ| = (119/30)(0.6)/(2·0.5·1) = 2.38 > 1 -> inconsistent, ψ = asin(1) = 90°
    res = rd.pair(AR_A, AR_B, (0, 0), 0.5, 1000, (1, 1), 0.0, ar_uv=((0, -1), AR_V))
    assert vclose(res["expected"], (AR_V[0] / 30.0, AR_V[1] / 30.0))
    assert vclose(res["residual"], (AR_V[0] * 119.0 / 30.0, AR_V[1] * 119.0 / 30.0))
    assert res["inconsistent"] is True and close(res["psi_deg"], 90.0)


def test_ar_pair_parallel_directions_give_no_expected():
    # SPEC AMBIGUITY (documents the chosen reading): u ∥ v -> O(u, v)·G has no value -> E, e,
    # e_h, ψ None, inconsistent True; d from the tie-break: d₀ = 4v = (−2.4, −3.2), first
    # component −2.4 -> σ = −1 -> d = (2.4, 3.2)
    res = rd.pair(AR_A, AR_B, (0, 0), 50, 1000, (1, 1), 0.0, ar_uv=(AR_V, AR_V))
    assert res["expected"] is None and res["residual"] is None and res["residual_head"] is None
    assert res["psi_deg"] is None and res["inconsistent"] is True
    assert vclose(res["observed"], (2.4, 3.2))


# ------------------------------------------------------------------------------------------
# §5 step 2, second case: ω given (pair outside the joint fit) -> the side by the whole model
# ------------------------------------------------------------------------------------------
# Plain geometry: c = (0, 0), h = 50, D = 1000, g = (1, 1), m = (20, −10) -> E = G = (2, −1).
# ω = (0.0625, 0) -> 2hω = (6.25, 0).  σ = the one of ±1 with the smaller |σ·d₀ − M|, tie -> +1.


def test_pair_orientation_by_model_disagrees_with_geometry():
    # α = 0: M = Δ = G + rot((6.25, 0), 0) = (8.25, −1)
    # a = (19.5, −11.5), b = (20.5, −8.5): m = (20, −10), d₀ = (1, 3)
    # geometric rule: d₀·E = 2 − 3 = −1 -> σ = −1 -> d = (−1, −3); e = (−3, −2); sin ψ = 0.03
    # model rule: |d₀ − M| = |(−7.25, 4)| = √68.5625 ≈ 8.28 < |−d₀ − M| = |(−9.25, −2)| = √89.5625
    #   ≈ 9.46 -> σ = +1 -> d = (1, 3); e = d − E = (−1, 4) (E stays geometric); sin ψ = 0.01
    a, b = (19.5, -11.5), (20.5, -8.5)
    res = rd.pair(a, b, (0, 0), 50, 1000, (1, 1), 0.0)
    assert vclose(res["observed"], (-1.0, -3.0)) and close(res["psi_deg"], asin_deg(0.03))
    for first, second in ((a, b), (b, a)):
        # swapped: d₀ = (−1, −3): |d₀ − M| ≈ 9.46 > |−d₀ − M| ≈ 8.28 -> σ = −1 -> the same d
        res = rd.pair(first, second, (0, 0), 50, 1000, (1, 1), 0.0, omega=(0.0625, 0.0))
        assert set(res) == PAIR_KEYS
        assert vclose(res["expected"], (2.0, -1.0))
        assert vclose(res["observed"], (1.0, 3.0))
        assert vclose(res["residual"], (-1.0, 4.0))
        assert close(res["psi_deg"], asin_deg(0.01)) and res["inconsistent"] is False
    # the joint fit comes first: orient = −1 with ω given -> d = −d₀ = (−1, −3)
    res = rd.pair(a, b, (0, 0), 50, 1000, (1, 1), 0.0, orient=-1, omega=(0.0625, 0.0))
    assert vclose(res["observed"], (-1.0, -3.0))


def test_pair_orientation_by_model_uses_head_horizontal():
    # α = 90: rot((6.25, 0), 90) = (0, 6.25) -> M = (2, −1) + (0, 6.25) = (2, 5.25)
    # a = (20.5, −10.5), b = (19.5, −9.5): m = (20, −10), d₀ = (−1, 1)
    # |d₀ − M| = |(−3, −4.25)| = √27.0625 ≈ 5.20 < |−d₀ − M| = |(−1, −6.25)| = √40.0625 ≈ 6.33
    #   -> σ = +1 -> d = (−1, 1); e = d − E = (−3, 2); e_h = rot(e, −90) = (e_y, −e_x) = (2, 3)
    #   -> sin ψ = 2/100 = 0.02
    a, b = (20.5, -10.5), (19.5, -9.5)
    res = rd.pair(a, b, (0, 0), 50, 1000, (1, 1), 90.0, omega=(0.0625, 0.0))
    assert vclose(res["observed"], (-1.0, 1.0)) and vclose(res["residual_head"], (2.0, 3.0))
    assert close(res["psi_deg"], asin_deg(0.02))
    # α = 0, M = (8.25, −1): |d₀ − M| = |(−9.25, 2)| ≈ 9.46 > |−d₀ − M| = |(−7.25, 0)| = 7.25 -> σ = −1
    res = rd.pair(a, b, (0, 0), 50, 1000, (1, 1), 0.0, omega=(0.0625, 0.0))
    assert vclose(res["observed"], (1.0, -1.0))
    # geometric rule (no ω): d₀·E = −2 − 1 = −3 -> σ = −1 -> d = (1, −1)
    assert vclose(rd.pair(a, b, (0, 0), 50, 1000, (1, 1), 90.0)["observed"], (1.0, -1.0))


def test_pair_orientation_by_model_ties():
    # «за рівності — +1»: d = d₀ = b − a, so at a tie the order of the contours DOES matter
    # (SPEC AMBIGUITY, implemented as written).
    # (i) M = 0: m = c (G = 0) and ω = (0, 0) -> |d₀ − 0| = |−d₀ − 0| for every d₀
    #   a = (1, 0), b = (−1, 0.5), c = (0, 0.25): d₀ = (−2, 0.5) -> d = (−2, 0.5); swapped
    #   -> d₀ = (2, −0.5) -> d = (2, −0.5)   (the geometric rule gives (2, −0.5) both ways)
    res = rd.pair((1, 0), (-1, 0.5), (0, 0.25), 50, 1000, (1, 1), 0.0, omega=(0.0, 0.0))
    assert vclose(res["observed"], (-2.0, 0.5))
    res = rd.pair((-1, 0.5), (1, 0), (0, 0.25), 50, 1000, (1, 1), 0.0, omega=(0.0, 0.0))
    assert vclose(res["observed"], (2.0, -0.5))
    # (ii) d₀ ⟂ M: M = (8.25, −1), d₀ = (1, 8.25) (d₀·M = 0):
    #   |d₀ − M| = |(−7.25, 9.25)| = |−d₀ − M| = |(−9.25, −7.25)| -> σ = +1 -> d = d₀
    #   a = (19.5, −14.125), b = (20.5, −5.875): m = (20, −10), d₀ = (1, 8.25)
    a, b = (19.5, -14.125), (20.5, -5.875)
    res = rd.pair(a, b, (0, 0), 50, 1000, (1, 1), 0.0, omega=(0.0625, 0.0))
    assert vclose(res["observed"], (1.0, 8.25))
    res = rd.pair(b, a, (0, 0), 50, 1000, (1, 1), 0.0, omega=(0.0625, 0.0))
    assert vclose(res["observed"], (-1.0, -8.25))


def test_pair_ar_orientation_by_model():
    # Ar geometry above: G = (−2, 1), u = (0, −1), v = (−0.6, −0.8), E = (10/3)·v, d₀ = 4v
    # (a) ω = (0.0625, 0), α = 0: Δ = G + (6.25, 0) = (4.25, 1); M = O(u, v)·Δ:
    #   Δ × u = 4.25·(−1) − 1·0 = −4.25, v × u = 0.6 -> t = −85/12 -> M = (−85/12)·v
    #   along v: σ = +1 -> |4 + 85/12| = 133/12; σ = −1 -> |−4 + 85/12| = 37/12 -> σ = −1
    #   (the geometric rule says +1: d₀·E = 4·(10/3) > 0)
    #   d = −4v = (2.4, 3.2); e = d − E = −(22/3)·v = (4.4, 88/15); e·v = −22/3;
    #   |sin ψ| = (22/3)(0.6)/(2·50·1) = 0.044
    for first, second in ((AR_A, AR_B), (AR_B, AR_A)):
        res = rd.pair(first, second, (0, 0), 50, 1000, (1, 1), 0.0, ar_uv=((0, -1), AR_V),
                      omega=(0.0625, 0.0))
        assert vclose(res["expected"], AR_E)
        assert vclose(res["observed"], (2.4, 3.2))
        assert vclose(res["residual"], (4.4, 88.0 / 15.0))
        assert close(res["psi_deg"], asin_deg(0.044)) and res["inconsistent"] is False
    # (b) it is O(u, v)·Δ, not Δ: ω = (0, 0.0625) (tilt only) -> Δ = G + (0, 6.25) = (−2, 7.25);
    #   Δ × u = (−2)(−1) − 7.25·0 = 2 -> t = 10/3 -> M = (10/3)·v (a vertical ramus slides along
    #   itself): |4 − 10/3| = 2/3 < |−4 − 10/3| = 22/3 -> σ = +1 -> d = 4v, e = (2/3)·v, ψ = asin(0.004).
    #   (Δ itself would give σ = −1: |4v − Δ| = |(−0.4, −10.45)| ≈ 10.46 > |−4v − Δ| = |(4.4, −4.05)| ≈ 5.98)
    res = rd.pair(AR_A, AR_B, (0, 0), 50, 1000, (1, 1), 0.0, ar_uv=((0, -1), AR_V),
                  omega=(0.0, 0.0625))
    assert vclose(res["observed"], (-2.4, -3.2)) and vclose(res["residual"], AR_RES)
    assert close(res["psi_deg"], asin_deg(0.004))
    # NOT IN SPEC (documented): u ∥ v -> O(u, v)·Δ has no value -> the geometric rule, whose E has
    # no value either -> first-component tie-break: d₀ = (−2.4, −3.2) -> σ = −1 -> (2.4, 3.2)
    res = rd.pair(AR_A, AR_B, (0, 0), 50, 1000, (1, 1), 0.0, ar_uv=(AR_V, AR_V),
                  omega=(0.0625, 0.0))
    assert res["expected"] is None and vclose(res["observed"], (2.4, 3.2))


def test_ar_pair_directions():
    ar = (0.0, 0.0)
    # u = unit(RP − Ar) = unit(0, −40) = (0, −1); v = unit(Ba − Ar) = unit(−30, −40) = (−0.6, −0.8)
    # angle between the lines: arccos(|u·v|) = arccos(0.8) = 36.87° ≥ 20°
    res = rd.ar_pair_directions(ar, rp=(0, -40), ba=(-30, -40))
    assert set(res) == {"u", "v", "v_source"} and res["v_source"] == "Ar_Ba"
    assert vclose(res["u"], (0.0, -1.0)) and vclose(res["v"], (-0.6, -0.8))
    # the tangent wins over Ba: (−1, −1) -> v = (−1/√2, −1/√2), 45° from u
    res = rd.ar_pair_directions(ar, rp=(0, -40), ba=(-30, -40), tangent=(-1, -1))
    assert res["v_source"] == "contour_tangent"
    assert vclose(res["v"], (-1 / math.sqrt(2), -1 / math.sqrt(2)))
    # a tangent of length 1e-10 ≤ 1e-9 counts as missing -> Ba is used
    res = rd.ar_pair_directions(ar, rp=(0, -40), ba=(-30, -40), tangent=(1e-10, 0))
    assert res["v_source"] == "Ar_Ba" and vclose(res["v"], (-0.6, -0.8))
    # Ar is the pair midpoint, any place: Ar (5, 5), RP (5, −35), Ba (−25, −35) -> same u, v
    res = rd.ar_pair_directions((5, 5), rp=(5, -35), ba=(-25, -35))
    assert vclose(res["u"], (0.0, -1.0)) and vclose(res["v"], (-0.6, -0.8))


def test_ar_pair_directions_reasons():
    ar = (0.0, 0.0)
    # «Немає RP чи |RP − Ar| < 10⁻⁶ — причина ar_ramus_direction_unknown» (no vertical is assumed)
    assert rd.ar_pair_directions(ar, ba=(-30, -40)) == {"reason": "ar_ramus_direction_unknown"}
    assert rd.ar_pair_directions(ar, rp=(5e-7, 0), ba=(-30, -40)) == {
        "reason": "ar_ramus_direction_unknown"}
    # neither tangent nor Ba (no horizontal is assumed); tangent of length 1e-10; Ba 5e-7 away;
    # zero tangent and Ba = Ar
    for kw in ({}, {"tangent": (1e-10, 0)}, {"ba": (5e-7, 0)}, {"tangent": (0, 0), "ba": (0, 0)}):
        assert rd.ar_pair_directions(ar, rp=(0, -40), **kw) == {
            "reason": "ar_base_direction_unknown"}
    # both missing -> the ramus reason (listed first)
    assert rd.ar_pair_directions(ar) == {"reason": "ar_ramus_direction_unknown"}
    # 10° between the ramus (0, −1) and the tangent (sin10°, −cos10°) is < 20°
    t10 = (math.sin(math.radians(10)), -math.cos(math.radians(10)))
    assert rd.ar_pair_directions(ar, rp=(0, -40), tangent=t10) == {
        "reason": "ar_ramus_and_base_nearly_parallel"}
    # ... accepted with min_angle_deg = 5
    res = rd.ar_pair_directions(ar, rp=(0, -40), tangent=t10, min_angle_deg=5.0)
    assert res["v_source"] == "contour_tangent" and vclose(res["v"], t10)
    # 25° is accepted with the default 20°
    t25 = (math.sin(math.radians(25)), -math.cos(math.radians(25)))
    assert rd.ar_pair_directions(ar, rp=(0, -40), tangent=t25)["v_source"] == "contour_tangent"


# ------------------------------------------------------------------------------------------
# §6 One Ar contour: directions
# ------------------------------------------------------------------------------------------

def test_ar_directions_measured():
    A = (0.0, 0.0)
    # u = unit(RP − A) = (0, −1) "Ar_RP"; v = unit(Ba − A) = (−0.6, −0.8) "Ar_Ba"; 36.87° ≥ 20°
    res = rd.ar_directions(A, 0.0, rp=(0, -40), ba=(-30, -40))
    assert set(res) == {"u", "v", "u_source", "v_source"}
    assert res["u_source"] == "Ar_RP" and res["v_source"] == "Ar_Ba"
    assert vclose(res["u"], (0.0, -1.0)) and vclose(res["v"], (-0.6, -0.8))
    # tangent (−3, −4) (length 5 > 1e-9) wins over Ba (−10, 0): v = (−0.6, −0.8) "contour_tangent"
    res = rd.ar_directions(A, 0.0, rp=(0, -40), ba=(-10, 0), tangent=(-3, -4))
    assert res["v_source"] == "contour_tangent" and vclose(res["v"], (-0.6, -0.8))
    # tangent of length 1e-10 -> Ba: v = unit(−10, 0) = (−1, 0)
    res = rd.ar_directions(A, 0.0, rp=(0, -40), ba=(-10, 0), tangent=(1e-10, 0))
    assert res["v_source"] == "Ar_Ba" and vclose(res["v"], (-1.0, 0.0))


def test_ar_directions_assumed_and_reasons():
    A = (0.0, 0.0)
    # no RP, no tangent, no Ba, rotation not significant, α = 30:
    #   u = rot((0, 1), 30) = (−sin30, cos30) = (−1/2, √3/2) "vertical_assumed"
    #   v = rot((1, 0), 30) = (cos30, sin30) = (√3/2, 1/2) "horizontal_assumed"; 90° apart
    res = rd.ar_directions(A, 30.0)
    assert res["u_source"] == "vertical_assumed" and res["v_source"] == "horizontal_assumed"
    assert vclose(res["u"], (-0.5, SQ3 / 2)) and vclose(res["v"], (SQ3 / 2, 0.5))
    # RP 5e-7 away (not > 1e-6) -> vertical assumed; Ba 5e-7 away -> horizontal assumed (α = 0)
    res = rd.ar_directions(A, 0.0, rp=(0, -5e-7), ba=(5e-7, 0))
    assert (res["u_source"], res["v_source"]) == ("vertical_assumed", "horizontal_assumed")
    assert vclose(res["u"], (0.0, 1.0)) and vclose(res["v"], (1.0, 0.0))
    # no tangent and no Ba while the rotation is significant -> Ar not determined (RP or not)
    assert rd.ar_directions(A, 0.0, rotation_significant=True) == {
        "reason": "no_Ba_significant_rotation"}
    assert rd.ar_directions(A, 0.0, rp=(0, -40), rotation_significant=True) == {
        "reason": "no_Ba_significant_rotation"}
    # ... a Ba (or a tangent) is enough even then
    res = rd.ar_directions(A, 0.0, rp=(0, -40), ba=(-30, -40), rotation_significant=True)
    assert res["v_source"] == "Ar_Ba"
    res = rd.ar_directions(A, 0.0, rp=(0, -40), tangent=(-3, -4), rotation_significant=True)
    assert res["v_source"] == "contour_tangent"


def test_ar_directions_20_degree_rule():
    A = (0.0, 0.0)
    # u = (0, −1), tangent (sin15°, −cos15°): arccos(|u·v|) = arccos(cos15°) = 15° < 20°
    t15 = (math.sin(math.radians(15)), -math.cos(math.radians(15)))
    assert rd.ar_directions(A, 0.0, rp=(0, -40), tangent=t15) == {
        "reason": "ramus_and_base_nearly_parallel"}
    # the rule is about LINES: the reversed tangent is 165° from u as a vector, 15° as a line
    assert rd.ar_directions(A, 0.0, rp=(0, -40), tangent=(-t15[0], -t15[1])) == {
        "reason": "ramus_and_base_nearly_parallel"}
    # min_angle_deg = 10 accepts 15°; 25° passes the default
    assert rd.ar_directions(A, 0.0, rp=(0, -40), tangent=t15,
                            min_angle_deg=10.0)["u_source"] == "Ar_RP"
    t25 = (math.sin(math.radians(25)), -math.cos(math.radians(25)))
    assert rd.ar_directions(A, 0.0, rp=(0, -40), tangent=t25)["v_source"] == "contour_tangent"
    # assumed vertical u = (0, 1) (α = 0) against Ba = (1, −10): |u·v| = 10/√101,
    #   arccos = atan(1/10) = 5.71° < 20° -> rejected
    assert rd.ar_directions(A, 0.0, ba=(1, -10)) == {"reason": "ramus_and_base_nearly_parallel"}


# ------------------------------------------------------------------------------------------
# §6 Shift along the base
# ------------------------------------------------------------------------------------------

def test_ar_shift_with_u():
    # w = (1, 0.5), u = (0, −1), v = (−0.6, −0.8):
    # w × u = 1·(−1) − 0.5·0 = −1; v × u = 0.6 -> t = −5/3
    # s = +1: z = −s·t·v = (5/3)·v = (−1, −4/3);  s = −1: z = −(5/3)·v = (1, 4/3)
    # check: m₊ = (−1, −4/3) = (5/3)·v is on the base and on the line through
    #   A − w = (−1, −0.5) with direction u (x = −1)
    w, u, v = (1.0, 0.5), (0.0, -1.0), (-0.6, -0.8)
    for plus in (1, "+"):
        assert vclose(rd.ar_shift(w, v, plus, u=u), (-1.0, -4.0 / 3.0))
    for minus in (-1, "-"):
        assert vclose(rd.ar_shift(w, v, minus, u=u), (1.0, 4.0 / 3.0))
    # u, v rescaled -> same z: v = (−3, −4), u = (0, −9): t = (−9)/27 = −1/3, z = (1/3)(−3, −4)
    assert vclose(rd.ar_shift(w, (-3, -4), 1, u=(0, -9)), (-1.0, -4.0 / 3.0))
    # w ∥ u: the ramus slides along itself -> no shift
    assert vclose(rd.ar_shift((0, 2), v, 1, u=u), (0.0, 0.0))
    # «знаменник 0 — None»: u ∥ v
    assert rd.ar_shift(w, v, 1, u=v) is None
    # a side that is not ±1 / "+" / "-", or nothing to shift with -> ValueError
    with pytest.raises(ValueError):
        rd.ar_shift(w, v, 0, u=u)
    with pytest.raises(ValueError):
        rd.ar_shift(w, v, 1)


def test_ar_shift_with_rp_pair_midpoint():
    # І2: a_s = r_m − A + s·w, t_s = (w × a_s)/(v × a_s), z_s = −s·t_s·v
    # A = (0, 0), w = (1, 0.5), v = (−1, 0), r_m = (−1, −40.5)
    # s = +1: a = (−1 + 1, −40.5 + 0.5) = (0, −40); w × a = 1·(−40) − 0.5·0 = −40;
    #   v × a = (−1)(−40) − 0·0 = 40 -> t = −1 -> z = −(+1)(−1)·v = v = (−1, 0)
    #   (check: the mid ramus through A − w = (−1, −0.5) and r_m is x = −1; it meets y = 0 at (−1, 0))
    # s = −1: a = (−1 − 1, −40.5 − 0.5) = (−2, −41); w × a = 1·(−41) − 0.5·(−2) = −40;
    #   v × a = (−1)(−41) = 41 -> t = −40/41 -> z = −(−1)(−40/41)·v = (40/41, 0)
    #   (check: (1, 0.5) + λ(−2, −41) meets y = 0 at λ = 1/82, x = 1 − 2/82 = 40/41)
    w, v, A, rm = (1.0, 0.5), (-1.0, 0.0), (0.0, 0.0), (-1.0, -40.5)
    assert vclose(rd.ar_shift(w, v, 1, found=A, rp_mid=rm), (-1.0, 0.0))
    assert vclose(rd.ar_shift(w, v, "-", found=A, rp_mid=rm), (40.0 / 41.0, 0.0))
    # translation: A = (5, 7), r_m = (4, −33.5) (same r_m − A) -> same shift
    assert vclose(rd.ar_shift(w, v, 1, found=(5, 7), rp_mid=(4, -33.5)), (-1.0, 0.0))
    # rp_mid wins over u (SPEC AMBIGUITY, documented): u = (1, 0) ∥ v would have no shift at all
    assert vclose(rd.ar_shift(w, v, 1, u=(1, 0), found=A, rp_mid=rm), (-1.0, 0.0))
    # «знаменник 0 — None»: a_s ∥ v (w = (1, 0), v = (1, 0), r_m = (5, 0) -> a₊ = (6, 0))
    assert rd.ar_shift((1, 0), (1, 0), 1, found=A, rp_mid=(5, 0)) is None
    with pytest.raises(ValueError):
        rd.ar_shift(w, v, 1, rp_mid=rm)                   # found is needed with rp_mid


def test_ar_u_other_side_k4():
    # К4: the visible RP is side −s: RP = r_mid − s·w_RP; side s passes through A and RP + 2s·w_RP
    # A = (0, 0), RP = (−4.5, −40), w_RP = (2.25, 0)
    # s = +1: RP + 2w_RP = (0, −40) -> u₊ = (0, −1)
    # s = −1: RP − 2w_RP = (−9, −40), |·| = 41 (9-40-41) -> u₋ = (−9/41, −40/41)
    A, RP, wrp = (0.0, 0.0), (-4.5, -40.0), (2.25, 0.0)
    assert vclose(rd.ar_u_other_side(A, RP, wrp, 1), (0.0, -1.0))
    assert vclose(rd.ar_u_other_side(A, RP, wrp, "+"), (0.0, -1.0))
    assert vclose(rd.ar_u_other_side(A, RP, wrp, -1), (-9.0 / 41.0, -40.0 / 41.0))
    # A not at the origin: A = (1, 2), RP = (−3.5, −38), s = +1:
    #   RP + 2w_RP − A = (−3.5 + 4.5 − 1, −38 + 0 − 2) = (0, −40) -> u₊ = (0, −1)
    assert vclose(rd.ar_u_other_side((1, 2), (-3.5, -38), wrp, 1), (0.0, -1.0))
    # NOT IN SPEC: RP + 2s·w_RP = A -> no direction -> None
    assert rd.ar_u_other_side((0, 0), (-2, 0), (1, 0), 1) is None


# ------------------------------------------------------------------------------------------
# §6 ar_sides: both hypotheses, names, the Ba limit, weights, the deterministic side
# ------------------------------------------------------------------------------------------
# Plain geometry: A = (0, 0), w = (1, 0.5), ramus u = (0, −1), base v = (−1, 0) (towards the back)
#   t = (w × u)/(v × u) = (1·(−1) − 0.5·0)/((−1)(−1) − 0·0) = −1
#   z₊ = −(+1)·t·v = v = (−1, 0), z₋ = −v = (1, 0); m₊ = (−1, 0), m₋ = (1, 0)
#   (side +: visible contour = mid + w, so the mid ramus is x = −1 and meets the base at (−1, 0))
S_A, S_W, S_U, S_V = (0.0, 0.0), (1.0, 0.5), (0.0, -1.0), (-1.0, 0.0)


def test_ar_sides_without_ba_names():
    # no Ba: «posterior, коли z_s · rot((1, 0), α) > 0 (середина попереду A), інакше anterior»
    # α = 0: forward = (1, 0); z₊·f = −1 -> anterior; z₋·f = +1 -> posterior
    res = rd.ar_sides(S_A, S_W, S_U, S_V, 0.0)
    assert vclose(res["+"]["shift"], (-1.0, 0.0)) and vclose(res["+"]["midpoint"], (-1.0, 0.0))
    assert vclose(res["-"]["shift"], (1.0, 0.0)) and vclose(res["-"]["midpoint"], (1.0, 0.0))
    assert res["+"]["name"] == "anterior" and res["-"]["name"] == "posterior"
    assert res["deterministic"] == {"side": None, "reason": "no_limit"}   # «Без Ba бік не вибирається»
    assert set(res["+"]) == {"shift", "midpoint", "name"}                # no Ba keys, no RP
    # α = 180: forward = (−1, 0) -> z₊·f = +1 -> posterior; z₋ -> anterior
    res = rd.ar_sides(S_A, S_W, S_U, S_V, 180.0)
    assert res["+"]["name"] == "posterior" and res["-"]["name"] == "anterior"
    # tie: base vertical v = (0, 1), u = (1, 0): w × u = 1·0 − 0.5·1 = −0.5, v × u = 0·0 − 1·1 = −1
    #   -> t = 0.5, z₊ = −0.5·v = (0, −0.5), z₋ = (0, 0.5); both z·(1, 0) = 0 -> both "anterior"
    #   -> renamed "plus" / "minus"
    res = rd.ar_sides(S_A, S_W, (1, 0), (0, 1), 0.0)
    assert vclose(res["+"]["shift"], (0.0, -0.5)) and vclose(res["-"]["shift"], (0.0, 0.5))
    assert res["+"]["name"] == "plus" and res["-"]["name"] == "minus"


def test_ar_sides_ba_far_both_possible():
    # Ba = (−10, 0): e = unit(Ba − A) = (−1, 0), L = 10; x₊ = z₊·e = 1, x₋ = −1
    # second contour beyond: 2x > L? 2 > 10 no, −2 > 10 no; midpoint: 1 > 10 no, −1 > 10 no
    # likelihood: q/2 = 0.25 each -> probabilities 0.5 / 0.5
    # names: x₊ = 1 (not < 0) -> anterior; x₋ = −1 < 0 -> posterior (the visible contour is the
    #   back one, nearer Ba); deterministic: both possible -> "both_sides_possible"
    res = rd.ar_sides(S_A, S_W, S_U, S_V, 0.0, ba=(-10, 0))
    p, m = res["+"], res["-"]
    assert set(p) == {"shift", "midpoint", "name", "toward", "second_beyond_limit",
                      "midpoint_beyond_limit", "weight", "probability"}
    assert close(p["toward"], 1.0) and close(m["toward"], -1.0)
    assert p["second_beyond_limit"] is False and m["second_beyond_limit"] is False
    assert p["midpoint_beyond_limit"] is False and m["midpoint_beyond_limit"] is False
    assert close(p["weight"], 0.25) and close(m["weight"], 0.25)
    assert close(p["probability"], 0.5) and close(m["probability"], 0.5)
    assert p["name"] == "anterior" and m["name"] == "posterior"
    assert res["deterministic"] == {"side": None, "reason": "both_sides_possible"}
    # reject model (К1): weight 1 each -> 0.5 / 0.5
    res = rd.ar_sides(S_A, S_W, S_U, S_V, 0.0, ba=(-10, 0), side_model="reject")
    assert close(res["+"]["weight"], 1.0) and close(res["-"]["weight"], 1.0)
    assert close(res["+"]["probability"], 0.5) and close(res["-"]["probability"], 0.5)
    # q = 0.3 -> weights q/2 = 0.15 each; probabilities still 0.5
    res = rd.ar_sides(S_A, S_W, S_U, S_V, 0.0, ba=(-10, 0), q=0.3)
    assert close(res["+"]["weight"], 0.15) and close(res["-"]["probability"], 0.5)


def test_ar_sides_second_contour_beyond_ba():
    # Ba = (−1.5, 0): L = 1.5; x₊ = 1: second 2 > 1.5 yes, midpoint 1 > 1.5 no; x₋ = −1: no, no
    # likelihood: w₊ = 1 (second beyond, midpoint not), w₋ = q/2 = 0.25
    #   -> P₊ = 1/1.25 = 0.8, P₋ = 0.25/1.25 = 0.2
    # deterministic (К1): only "-" possible -> side "-"
    res = rd.ar_sides(S_A, S_W, S_U, S_V, 0.0, ba=(-1.5, 0))
    p, m = res["+"], res["-"]
    assert p["second_beyond_limit"] is True and p["midpoint_beyond_limit"] is False
    assert m["second_beyond_limit"] is False and m["midpoint_beyond_limit"] is False
    assert close(p["weight"], 1.0) and close(m["weight"], 0.25)
    assert close(p["probability"], 0.8) and close(m["probability"], 0.2)
    assert res["deterministic"] == {"side": "-", "reason": None}
    # reject: w₊ = 0, w₋ = 1 -> P₊ = 0, P₋ = 1; the deterministic side is К1 whatever the model
    res = rd.ar_sides(S_A, S_W, S_U, S_V, 0.0, ba=(-1.5, 0), side_model="reject")
    assert close(res["+"]["weight"], 0.0) and close(res["-"]["weight"], 1.0)
    assert close(res["+"]["probability"], 0.0) and close(res["-"]["probability"], 1.0)
    assert res["deterministic"] == {"side": "-", "reason": None}
    # q = 0.2: w₋ = 0.1 -> P₊ = 1/1.1, P₋ = 0.1/1.1
    res = rd.ar_sides(S_A, S_W, S_U, S_V, 0.0, ba=(-1.5, 0), q=0.2)
    assert close(res["+"]["probability"], 1 / 1.1) and close(res["-"]["probability"], 0.1 / 1.1)


def test_ar_sides_midpoint_beyond_ba_and_plus_side():
    # Ba = (−0.8, 0): L = 0.8; x₊ = 1 > 0.8 -> midpoint (and second) beyond -> likelihood w₊ = 0;
    #   w₋ = 0.25 -> P₊ = 0, P₋ = 1; deterministic "-"
    res = rd.ar_sides(S_A, S_W, S_U, S_V, 0.0, ba=(-0.8, 0))
    assert res["+"]["midpoint_beyond_limit"] is True and res["+"]["second_beyond_limit"] is True
    assert close(res["+"]["weight"], 0.0) and close(res["-"]["weight"], 0.25)
    assert close(res["+"]["probability"], 0.0) and close(res["-"]["probability"], 1.0)
    assert res["deterministic"] == {"side": "-", "reason": None}
    # Ba in FRONT, (1.5, 0): e = (1, 0), L = 1.5; x₊ = −1, x₋ = 1 -> second(−): 2 > 1.5 yes
    #   names: x₊ < 0 -> posterior, x₋ ≥ 0 -> anterior
    #   likelihood: w₊ = 0.25, w₋ = 1 -> P₊ = 0.2, P₋ = 0.8; deterministic: only "+" possible
    res = rd.ar_sides(S_A, S_W, S_U, S_V, 0.0, ba=(1.5, 0))
    assert res["+"]["name"] == "posterior" and res["-"]["name"] == "anterior"
    assert close(res["+"]["toward"], -1.0) and close(res["-"]["toward"], 1.0)
    assert close(res["+"]["probability"], 0.2) and close(res["-"]["probability"], 0.8)
    assert res["deterministic"] == {"side": "+", "reason": None}
    # Ba off the base line, (0, −10): e = (0, −1) ⟂ z -> x₊ = x₋ = 0 -> both "anterior"
    #   -> "plus" / "minus"; nothing beyond -> both possible
    res = rd.ar_sides(S_A, S_W, S_U, S_V, 0.0, ba=(0, -10))
    assert close(res["+"]["toward"], 0.0) and close(res["-"]["toward"], 0.0)
    assert res["+"]["name"] == "plus" and res["-"]["name"] == "minus"
    assert res["deterministic"] == {"side": None, "reason": "both_sides_possible"}


def test_ar_sides_rp_pair_both_second_beyond():
    # І2 with a short RP pair close to the base, so that both sides shift the SAME way:
    # A = (0, 0), w = (0, 1), v = (−1, 0), r_m = (−4, −0.5)
    # s = +1: a = r_m + w = (−4, 0.5); w × a = 0·0.5 − 1·(−4) = 4; v × a = (−1)(0.5) − 0 = −0.5
    #   -> t = −8 -> z₊ = −(+1)(−8)·v = 8v = (−8, 0)
    #   (check: (0, −1) + λ(−4, 0.5) — through A − w and r_m — meets y = 0 at λ = 2, x = −8)
    # s = −1: a = r_m − w = (−4, −1.5); w × a = 4; v × a = (−1)(−1.5) = 1.5 -> t = 8/3
    #   -> z₋ = −(−1)(8/3)·v = (8/3)·v = (−8/3, 0)
    #   (check: (0, 1) + λ(−4, −1.5) — through A + w and r_m — meets y = 0 at λ = 2/3, x = −8/3)
    A, w, v, rm = (0.0, 0.0), (0.0, 1.0), (-1.0, 0.0), (-4.0, -0.5)
    # Ba = (−3, 0): e = (−1, 0), L = 3; x₊ = 8, x₋ = 8/3
    #   second: 16 > 3 yes, 16/3 > 3 yes -> deterministic "second_ar_beyond_limit_both_sides"
    #   midpoint: 8 > 3 yes, 8/3 > 3 no -> likelihood w₊ = 0, w₋ = 1 -> P₊ = 0, P₋ = 1
    #   names: x₊, x₋ ≥ 0 -> both "anterior" -> "plus" / "minus"
    # rp and w_rp are passed too, but «з rp_mid — немає» rp_midpoint; u is not used
    res = rd.ar_sides(A, w, (0, -1), v, 0.0, ba=(-3, 0), rp_mid=rm, rp=(-4, -1), w_rp=(0.5, 0))
    p, m = res["+"], res["-"]
    assert vclose(p["shift"], (-8.0, 0.0)) and vclose(m["shift"], (-8.0 / 3.0, 0.0))
    assert vclose(p["midpoint"], (-8.0, 0.0)) and vclose(m["midpoint"], (-8.0 / 3.0, 0.0))
    assert close(p["toward"], 8.0) and close(m["toward"], 8.0 / 3.0)
    assert p["second_beyond_limit"] is True and m["second_beyond_limit"] is True
    assert p["midpoint_beyond_limit"] is True and m["midpoint_beyond_limit"] is False
    assert close(p["weight"], 0.0) and close(m["weight"], 1.0)
    assert close(p["probability"], 0.0) and close(m["probability"], 1.0)
    assert p["name"] == "plus" and m["name"] == "minus"
    assert "rp_midpoint" not in p and "rp_midpoint" not in m
    assert res["deterministic"] == {"side": None, "reason": "second_ar_beyond_limit_both_sides"}
    # reject model: both second contours beyond -> weights 0, 0 -> probabilities None
    res = rd.ar_sides(A, w, (0, -1), v, 0.0, ba=(-3, 0), rp_mid=rm, side_model="reject")
    assert res["+"]["weight"] == 0 and res["-"]["weight"] == 0
    assert res["+"]["probability"] is None and res["-"]["probability"] is None
    # Ba = (−2, 0): L = 2, both midpoints beyond (8 > 2, 8/3 > 2) -> likelihood weights 0, 0
    #   -> «обидві ваги 0 — імовірностей немає»
    res = rd.ar_sides(A, w, (0, -1), v, 0.0, ba=(-2, 0), rp_mid=rm)
    assert res["+"]["weight"] == 0 and res["-"]["weight"] == 0
    assert res["+"]["probability"] is None and res["-"]["probability"] is None
    # Ba = (−20, 0): L = 20; 16 > 20 no, 16/3 > 20 no -> both possible; q = 0.3 -> 0.15 each
    res = rd.ar_sides(A, w, (0, -1), v, 0.0, ba=(-20, 0), rp_mid=rm, q=0.3)
    assert close(res["+"]["weight"], 0.15) and close(res["-"]["probability"], 0.5)
    assert res["deterministic"] == {"side": None, "reason": "both_sides_possible"}


def test_ar_sides_k4_rp_on_other_side():
    # К4: A = (0, 0), w = (1, 0.5), v = (−1, 0), visible RP = (−4.5, −40) of side −s, w_RP = (2.25, 0)
    # s = +1: u₊ = unit(RP + 2w_RP − A) = (0, −1); t = (w × u₊)/(v × u₊) = (−1)/(1) = −1
    #   -> z₊ = −(+1)(−1)·v = v = (−1, 0)
    # s = −1: u₋ = (−9, −40)/41; w × u₋ = (1·(−40) − 0.5·(−9))/41 = −35.5/41;
    #   v × u₋ = (−1)(−40/41) − 0 = 40/41 -> t = −35.5/40 = −0.8875
    #   -> z₋ = −(−1)(−0.8875)·v = −0.8875·(−1, 0) = (0.8875, 0)
    #   (check: the mid ramus through A + w = (1, 0.5) parallel to (−9, −40) meets y = 0 at
    #    λ = 0.5/40, x = 1 − 9/80 = 0.8875)
    # rp_midpoint (К4): m_RP,s = RP + s·w_RP -> (−2.25, −40) and (−6.75, −40)
    # the u argument is ignored: (1, 0) ∥ v would have no shift at all
    A, w, v, RP, wrp = (0.0, 0.0), (1.0, 0.5), (-1.0, 0.0), (-4.5, -40.0), (2.25, 0.0)
    res = rd.ar_sides(A, w, (1, 0), v, 0.0, rp=RP, w_rp=wrp, rp_other_side=True)
    p, m = res["+"], res["-"]
    assert vclose(p["shift"], (-1.0, 0.0)) and vclose(m["shift"], (0.8875, 0.0))
    assert vclose(p["midpoint"], (-1.0, 0.0)) and vclose(m["midpoint"], (0.8875, 0.0))
    assert vclose(p["rp_midpoint"], (-2.25, -40.0)) and vclose(m["rp_midpoint"], (-6.75, -40.0))
    # no Ba, α = 0: z₊·(1, 0) = −1 -> anterior; z₋·(1, 0) = 0.8875 > 0 -> posterior
    assert p["name"] == "anterior" and m["name"] == "posterior"
    assert res["deterministic"] == {"side": None, "reason": "no_limit"}
    # Ba = (−10, 0): x₊ = 1, x₋ = −0.8875, L = 10: nothing beyond -> both possible, 0.25 each
    res = rd.ar_sides(A, w, (1, 0), v, 0.0, ba=(-10, 0), rp=RP, w_rp=wrp, rp_other_side=True)
    assert close(res["+"]["toward"], 1.0) and close(res["-"]["toward"], -0.8875)
    assert close(res["+"]["weight"], 0.25) and close(res["-"]["weight"], 0.25)
    assert res["deterministic"] == {"side": None, "reason": "both_sides_possible"}
    # Ba = (−1.5, 0): 2x₊ = 2 > 1.5 -> "+" impossible; 2x₋ < 0 -> deterministic "-"
    res = rd.ar_sides(A, w, (1, 0), v, 0.0, ba=(-1.5, 0), rp=RP, w_rp=wrp, rp_other_side=True)
    assert res["deterministic"] == {"side": "-", "reason": None}
    # NOT IN SPEC (documented): one RP contour of the other side AND an RP pair -> ValueError
    with pytest.raises(ValueError):
        rd.ar_sides(A, w, None, v, 0.0, rp=RP, w_rp=wrp, rp_other_side=True, rp_mid=(-4, -40))


def test_ar_sides_rp_midpoint_same_contour():
    # RP of the same contour as Ar: m_RP,s = RP − s·w_RP; RP = (0, −40), w_RP = (0.75, 0.25)
    #   -> m_RP,+ = (−0.75, −40.25), m_RP,− = (0.75, −39.75); shifts as in the plain case
    res = rd.ar_sides(S_A, S_W, S_U, S_V, 0.0, rp=(0, -40), w_rp=(0.75, 0.25))
    assert vclose(res["+"]["rp_midpoint"], (-0.75, -40.25))
    assert vclose(res["-"]["rp_midpoint"], (0.75, -39.75))
    assert vclose(res["+"]["shift"], (-1.0, 0.0)) and vclose(res["-"]["shift"], (1.0, 0.0))
    # rp without w_rp -> no rp_midpoint
    assert "rp_midpoint" not in rd.ar_sides(S_A, S_W, S_U, S_V, 0.0, rp=(0, -40))["+"]
    # deterministic side "-" (Ba (−1.5, 0), see above): Ar and the single-contour RP are both
    # taken from side "-": m₋ = (1, 0), m_RP,− = (0.75, −39.75)
    res = rd.ar_sides(S_A, S_W, S_U, S_V, 0.0, ba=(-1.5, 0), rp=(0, -40), w_rp=(0.75, 0.25))
    chosen = res[res["deterministic"]["side"]]
    assert vclose(chosen["midpoint"], (1.0, 0.0)) and vclose(chosen["rp_midpoint"], (0.75, -39.75))


def test_ar_sides_rejects_undefined_inputs():
    # NOT IN SPEC (documented): zero denominator on a side (u ∥ v), Ba exactly at A, an unknown
    # side model, no u in the plain case -> ValueError
    with pytest.raises(ValueError):
        rd.ar_sides(S_A, S_W, S_V, S_V, 0.0)
    with pytest.raises(ValueError):
        rd.ar_sides(S_A, S_W, S_U, S_V, 0.0, ba=S_A)
    with pytest.raises(ValueError):
        rd.ar_sides(S_A, S_W, S_U, S_V, 0.0, side_model="bayes")
    with pytest.raises(ValueError):
        rd.ar_sides(S_A, S_W, None, S_V, 0.0)


# ------------------------------------------------------------------------------------------
# Numeric self-consistency (in addition to the hand cases above)
# ------------------------------------------------------------------------------------------

def _unit(p):
    n = math.hypot(p[0], p[1])
    return (p[0] / n, p[1] / n)


def _intersect(p, d1, q, d2):
    """Crossing of the lines p + λ·d1 and q + μ·d2 (Cramer's rule)."""
    den = d1[0] * d2[1] - d1[1] * d2[0]
    lam = ((q[0] - p[0]) * d2[1] - (q[1] - p[1]) * d2[0]) / den
    return (p[0] + lam * d1[0], p[1] + lam * d1[1])


def _cross(a, b):
    return a[0] * b[1] - a[1] * b[0]


def test_selfconsistency_true_ar_by_line_intersection():
    # m_s = A + z_s must lie on the base (through A, direction v) AND on the mid ramus through
    # A − s·w (direction u; through r_m for an RP pair; direction u_s for К4).  The crossing is
    # computed here directly, independently of the oblique-projection formula.
    A = (-12.3, 4.7)
    v = _unit((-0.83, -0.31))
    u = _unit((0.17, -0.96))
    w = (0.9, -0.35)
    rm = (-10.1, -38.2)
    RP, wrp = (-8.4, -41.0), (1.1, -0.2)
    k4 = rd.ar_sides(A, w, None, v, 0.0, rp=RP, w_rp=wrp, rp_other_side=True)
    i2 = rd.ar_sides(A, w, u, v, 0.0, rp_mid=rm)
    plain = rd.ar_sides(A, w, u, v, 0.0)
    for key, s in (("+", 1), ("-", -1)):
        mid_line_point = (A[0] - s * w[0], A[1] - s * w[1])             # A − s·w
        # plain: direction u
        z = rd.ar_shift(w, v, s, u=u)
        m = (A[0] + z[0], A[1] + z[1])
        assert abs(_cross((m[0] - A[0], m[1] - A[1]), v)) < 1e-12        # on the base
        assert abs(_cross((m[0] - mid_line_point[0], m[1] - mid_line_point[1]), u)) < 1e-12
        assert vclose(m, _intersect(A, v, mid_line_point, u), 1e-12)
        assert vclose(plain[key]["midpoint"], m, 1e-12)
        # z_s is the oblique projection of −s·w onto v along u
        assert vclose(rd.oblique((-s * w[0], -s * w[1]), u, v), z, 1e-12)
        # the second Ar contour A + 2z_s is the crossing of the other ramus (through A − 2s·w)
        other = _intersect(A, v, (A[0] - 2 * s * w[0], A[1] - 2 * s * w[1]), u)
        assert vclose(other, (A[0] + 2 * z[0], A[1] + 2 * z[1]), 1e-12)
        # І2: the mid ramus through A − s·w and r_m
        expect = _intersect(A, v, mid_line_point,
                            (rm[0] - mid_line_point[0], rm[1] - mid_line_point[1]))
        assert vclose(i2[key]["midpoint"], expect, 1e-12)
        # К4: the mid ramus through A − s·w parallel to the visible one, u_s ∝ RP + 2s·w_RP − A
        u_s = (RP[0] + 2 * s * wrp[0] - A[0], RP[1] + 2 * s * wrp[1] - A[1])
        assert vclose(k4[key]["midpoint"], _intersect(A, v, mid_line_point, u_s), 1e-12)


def test_selfconsistency_pair_recovers_rotation():
    # Contours built from the model with a known rotation: m ∓ Δ/2,
    # Δ = G + rot((2h sin ψ, 2h sin φ), α) (formulas written out here, not taken from the module)
    c, h, D, g, alpha = (3.0, -2.0), 45.0, 1500.0, (1.0, 0.7), 12.0
    m = (-55.0, 25.0)
    r = (m[0] - c[0], m[1] - c[1])
    G = (2 * h * g[0] * r[0] / D, 2 * h * g[1] * r[1] / D)
    ca, sa = math.cos(math.radians(alpha)), math.sin(math.radians(alpha))
    for psi, phi in ((1.5, 0.8), (-1.5, 0.8), (0.4, -2.0)):
        rx, ry = 2 * h * math.sin(math.radians(psi)), 2 * h * math.sin(math.radians(phi))
        delta = (G[0] + rx * ca - ry * sa, G[1] + rx * sa + ry * ca)
        a = (m[0] - delta[0] / 2, m[1] - delta[1] / 2)
        b = (m[0] + delta[0] / 2, m[1] + delta[1] / 2)
        for first, second in ((a, b), (b, a)):
            res = rd.pair(first, second, c, h, D, g, alpha)
            assert vclose(res["expected"], G) and vclose(res["observed"], delta)
            assert vclose(res["residual_head"], (rx, ry))
            assert close(res["psi_deg"], abs(psi)) and res["inconsistent"] is False


def test_selfconsistency_ar_pair_recovers_psi():
    # Two Ar contours = crossings of the two side rami (through M ± W/2, direction u) with the one
    # base line (through M, direction v); W = G(M) + rot((2h sin ψ, 0), α), the ramus points DOWN.
    c, h, D, g, alpha, psi = (5.0, -3.0), 48.0, 1500.0, (1.0, 0.8), 10.0, 1.0
    M = (-60.0, 20.0)
    v = _unit((-0.8, -0.5))
    r = (M[0] - c[0], M[1] - c[1])
    G = (2 * h * g[0] * r[0] / D, 2 * h * g[1] * r[1] / D)
    rx = 2 * h * math.sin(math.radians(psi))
    W = (G[0] + rx * math.cos(math.radians(alpha)), G[1] + rx * math.sin(math.radians(alpha)))
    for u in (_unit((0.15, -1.0)), _unit((-0.15, 1.0))):               # down, then up
        a_plus = _intersect(M, v, (M[0] + W[0] / 2, M[1] + W[1] / 2), u)
        a_minus = _intersect(M, v, (M[0] - W[0] / 2, M[1] - W[1] / 2), u)
        g_plus = _intersect(M, v, (M[0] + G[0] / 2, M[1] + G[1] / 2), u)
        g_minus = _intersect(M, v, (M[0] - G[0] / 2, M[1] - G[1] / 2), u)
        E_direct = (g_plus[0] - g_minus[0], g_plus[1] - g_minus[1])
        for first, second in ((a_plus, a_minus), (a_minus, a_plus)):
            res = rd.pair(first, second, c, h, D, g, alpha, ar_uv=(u, v))
            assert vclose(res["expected"], E_direct, 1e-12)
            assert vclose(res["observed"], (a_plus[0] - a_minus[0], a_plus[1] - a_minus[1]), 1e-12)
            assert close(res["psi_deg"], psi) and res["inconsistent"] is False
        # §5 ↔ §6: seen alone, the "+" contour a₊ with w = W/2 shifts back to the true Ar M
        z = rd.ar_shift((W[0] / 2, W[1] / 2), v, 1, u=u)
        assert vclose((a_plus[0] + z[0], a_plus[1] + z[1]), M, 1e-12)
        z = rd.ar_shift((W[0] / 2, W[1] / 2), v, -1, u=u)
        assert vclose((a_minus[0] + z[0], a_minus[1] + z[1]), M, 1e-12)


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q", "-p", "no:cacheprovider"]))
