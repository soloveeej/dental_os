"""Contract of dental-ceph's ``reference_3d`` block with the 3D planner (ceph audit 17.11, P2-06).

No planner reads the block yet (``dental-plan`` does not exist), so this repository test holds what it will rely on,
from the outside: dental-ceph is run with its own commands on a synthetic phantom (``dentalceph phantom`` →
``dentalceph measure``) and only the written ``ceph/<ID>_<image>.json`` is read.
  * the frame: origin M6c, x along the functional occlusal plane forward (M6c → PMc), y perpendicular to it upward,
    mm of the mid-sagittal plane: the incisal tips lie in front of the origin, S and Po behind it, N above the plane,
    Me below;
  * the incisor axes run from the tip to the apex — U1 up and back, L1 down and back — as unit vectors, and agree with
    the angles U1–FOP and L1–FOP of the same block (sign: + crown forward);
  * the same head with the profile facing left in the image, or with the whole image turned, gives the same block:
    the frame belongs to the head, not to the image;
  * points that contradict the stated side of the profile give no frame, points or axes (``hidden_profile_side``),
    never a mirrored frame with status ``ok`` (ceph audit P1-02); an uncertain point of the occlusal plane gives
    ``hidden_uncertain_landmark``.
A failure here means dental-ceph changed what the planner may rely on: the contract in docs/architecture.md changes
with it, in the same commit.
"""
from __future__ import annotations

import copy
import json
import math
import subprocess
import sys
from pathlib import Path

import pytest

BIN = Path(sys.executable).parent
CASE_ID = "PLANNER1"
TOL_MM = 1e-6
PAD_PX = 400            # room for the turned image: every point stays inside the frame (ceph audit P2-05)


def _run(*args: str) -> None:
    proc = subprocess.run([str(BIN / "dentalceph"), *args], capture_output=True, text=True)
    assert proc.returncode == 0, (args, proc.stdout[-2000:], proc.stderr[-2000:])


def _measure(doc: dict, work: Path, name: str) -> dict:
    d = work / name
    d.mkdir(parents=True)
    lm = d / f"{CASE_ID}_ceph_landmarks.json"
    lm.write_text(json.dumps(doc), encoding="utf-8")
    _run("measure", str(lm), "--out", str(d))
    return json.loads((d / "ceph" / f"{CASE_ID}_ceph.json").read_text(encoding="utf-8"))


def _phantom(work: Path, *extra: str) -> dict:
    lm = work / "phantom" / ("mirrored" if extra else "right") / f"{CASE_ID}_ceph_landmarks.json"
    lm.parent.mkdir(parents=True, exist_ok=True)
    _run("phantom", "--out", str(lm), "--case-id", CASE_ID, "--sex", "M", "--age", "30", *extra)
    return json.loads(lm.read_text(encoding="utf-8"))


def _map_px(doc: dict, fn) -> dict:
    out = copy.deepcopy(doc)
    for e in out["landmarks"].values():
        e["px"] = list(fn(e["px"]))
        if e.get("pair_px"):
            e["pair_px"] = [list(fn(p)) for p in e["pair_px"]]
    return out


def _turned(doc: dict, deg: float) -> dict:
    """The whole image turned by ``deg`` about its centre, on a canvas padded so that nothing leaves it."""
    w, h = doc["image"]["width_px"] + 2 * PAD_PX, doc["image"]["height_px"] + 2 * PAD_PX
    cx, cy = w / 2.0, h / 2.0
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))

    def turn(p):
        x, y = p[0] + PAD_PX - cx, p[1] + PAD_PX - cy
        return cx + c * x - s * y, cy + s * x + c * y

    out = _map_px(doc, turn)
    out["image"].update(width_px=w, height_px=h)
    return out


@pytest.fixture(scope="module")
def blocks(tmp_path_factory) -> dict:
    work = tmp_path_factory.mktemp("reference_3d")
    right = _phantom(work)
    mirrored = _phantom(work, "--mirrored")
    contradicted = _map_px(right, lambda p: (right["image"]["width_px"] - p[0], p[1]))   # drawn facing left, said right
    uncertain = copy.deepcopy(right)
    uncertain["landmarks"]["U6"].update(status="uncertain", reason="contour_unclear")
    apex_uncertain = copy.deepcopy(right)                  # a point outside the occlusal plane (ceph review 25.11, № 4)
    apex_uncertain["landmarks"]["U1A"].update(status="uncertain", reason="contour_unclear")
    retroclined = copy.deepcopy(right)                     # the U1 apex moved in front of its tip: crown backward
    tip, apex = retroclined["landmarks"]["U1T"]["px"], retroclined["landmarks"]["U1A"]["px"]
    apex[0] = tip[0] + (tip[0] - apex[0])
    no_scale = copy.deepcopy(right)
    no_scale["scale"] = {"method": "none"}
    docs = {"right": right, "mirrored": mirrored, "turned_plus": _turned(right, 8.0), "turned_minus": _turned(right, -8.0),
            "contradicted": contradicted, "uncertain": uncertain, "apex_uncertain": apex_uncertain,
            "retroclined": retroclined, "no_scale": no_scale}
    assert mirrored["image"]["profile"] == "left" and right["image"]["profile"] == "right"
    out = {k: _measure(v, work, k)["reference_3d"] for k, v in docs.items()}
    out["_input"] = right
    return out


def test_the_frame_is_the_occlusal_plane_forward_and_up(blocks):
    b = blocks["right"]
    assert b["status"] == "ok" and b["units"] == "mm"
    assert b["frame"]["origin"] == "M6c"
    p = b["points_fop"]
    for code in ("U1T", "L1T", "U1A", "L1A", "UPM", "LPM", "Pog", "Me", "N"):
        assert p[code][0] > 0.0, (code, p[code])                 # in front of the molar contact
    for code in ("S", "Po"):
        assert p[code][0] < 0.0, (code, p[code])                 # behind it
    for code in ("N", "S", "Po", "Or", "U1A"):
        assert p[code][1] > 0.0, (code, p[code])                 # above the occlusal plane
    for code in ("Me", "Pog", "L1A"):
        assert p[code][1] < 0.0, (code, p[code])                 # below it
    assert p["Me"][1] < p["L1A"][1] < 0.0 < p["U1A"][1] < p["N"][1]
    # ceph review 25.11, № 4 — the frame itself, from the block's own points and from the input file, not by signs only:
    # M6c — the middle of the first molars — is the origin; PMc lies on the x axis, in front; and the coordinates are mm
    # of the mid-sagittal plane: |S–N| in the block is |S–N| of the input in pixels times its pixel spacing
    m6c = [(p["U6"][i] + p["L6"][i]) / 2.0 for i in (0, 1)]
    pmc = [(p["UPM"][i] + p["LPM"][i]) / 2.0 for i in (0, 1)]
    assert all(abs(v) < TOL_MM for v in m6c), m6c
    assert pmc[0] > 0.0 and abs(pmc[1]) < TOL_MM, pmc
    doc = blocks["_input"]
    row, col = doc["scale"]["pixel_spacing_mm"]
    s_px, n_px = doc["landmarks"]["S"]["px"], doc["landmarks"]["N"]["px"]
    sn_mm = math.hypot((n_px[0] - s_px[0]) * col, (n_px[1] - s_px[1]) * row)
    assert math.isclose(math.dist(p["S"], p["N"]), sn_mm, abs_tol=TOL_MM), (math.dist(p["S"], p["N"]), sn_mm)


def test_the_incisor_axes_run_from_the_tip_to_the_apex_and_agree_with_the_angles(blocks):
    b = blocks["right"]
    for name, up in (("U1", True), ("L1", False)):
        ax = b["incisor_axes"][name]
        assert ax["status"] == "ok" and ax["direction"] == "tip_to_apex"
        assert (ax["from"], ax["to"]) == (f"{name}T", f"{name}A")
        x, y = ax["unit_vector_fop"]
        assert math.isclose(math.hypot(x, y), 1.0, abs_tol=1e-12)
        assert x < 0.0 and ((y > 0.0) if up else (y < 0.0)), (name, x, y)   # apex behind the tip, U1 up, L1 down
        tip, apex = b["points_fop"][f"{name}T"], b["points_fop"][f"{name}A"]
        d = (apex[0] - tip[0], apex[1] - tip[1])
        n = math.hypot(*d)
        assert math.isclose(d[0] / n, x, abs_tol=1e-9) and math.isclose(d[1] / n, y, abs_tol=1e-9)
        # the angle of the same tooth to the perpendicular of FOP: its size is the angle between the axis and that
        # perpendicular, its sign + when the crown (the tip) is in front of the apex
        tilt = b["angles"][f"{name}_FOP"]["value"]
        assert math.isclose(abs(tilt), math.degrees(math.acos(min(1.0, abs(y)))), abs_tol=1e-6), (name, tilt, x, y)
        assert (tilt > 0.0) == (x < 0.0), (name, tilt, x)


@pytest.mark.parametrize("variant", ["mirrored", "turned_plus", "turned_minus"])
def test_the_block_belongs_to_the_head_not_to_the_image(blocks, variant):
    a, b = blocks["right"], blocks[variant]
    assert b["status"] == "ok" and b["frame"] == a["frame"] and b["hidden_points"] == a["hidden_points"]
    assert set(b["points_fop"]) == set(a["points_fop"])
    for code, xy in a["points_fop"].items():
        assert all(math.isclose(u, v, abs_tol=TOL_MM) for u, v in zip(xy, b["points_fop"][code])), (variant, code)
    for name, ax in a["incisor_axes"].items():
        assert all(math.isclose(u, v, abs_tol=1e-9) for u, v in zip(ax["unit_vector_fop"],
                                                                      b["incisor_axes"][name]["unit_vector_fop"]))
    for mid, e in a["angles"].items():
        assert math.isclose(e["value"], b["angles"][mid]["value"], abs_tol=1e-6), (variant, mid)


def test_a_contradicted_profile_side_gives_no_frame_at_all(blocks):
    b = blocks["contradicted"]
    assert b["status"] == "hidden_profile_side" and b["reason"] == "profile_side_contradicted"
    assert b["frame"] is None and b["points_fop"] == {} and b["incisor_axes"] == {}


def test_an_uncertain_point_of_the_occlusal_plane_gives_no_frame(blocks):
    b = blocks["uncertain"]
    assert b["status"] == "hidden_uncertain_landmark" and "U6" in b["reason"]
    assert b["frame"] is None and b["points_fop"] == {}


def test_a_retroclined_incisor_has_the_other_sign(blocks):
    """The sign rule held on proclined incisors only (ceph review 25.11, № 4): with the U1 apex in front of its tip the
    axis runs forward and the angle U1–FOP is negative — the crown is behind the apex."""
    ax = blocks["retroclined"]["incisor_axes"]["U1"]
    assert ax["status"] == "ok" and ax["unit_vector_fop"][0] > 0.0 and ax["unit_vector_fop"][1] > 0.0
    tilt = blocks["retroclined"]["angles"]["U1_FOP"]["value"]
    assert tilt < 0.0 and math.isclose(abs(tilt), math.degrees(math.acos(abs(ax["unit_vector_fop"][1]))), abs_tol=1e-6)


def test_without_a_scale_the_block_is_in_relative_units(blocks):
    """No absolute scale: the block says `relative`, never `mm` (ceph review 25.11, № 4)."""
    b = blocks["no_scale"]
    assert b["units"] == "relative" and b["status"] == "ok"


def test_an_uncertain_point_off_the_plane_hides_only_what_rests_on_it(blocks):
    """An uncertain incisor apex: the frame stays; the point is listed as hidden and the U1 axis is not given."""
    b = blocks["apex_uncertain"]
    assert b["status"] == "ok" and b["frame"] == blocks["right"]["frame"]
    assert "U1A" in b["hidden_points"] and "U1A" not in b["points_fop"]
    assert b["incisor_axes"]["U1"]["status"] == "hidden_uncertain_landmark" and b["incisor_axes"]["L1"]["status"] == "ok"
