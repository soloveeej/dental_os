"""ceph/<ID>_ceph.json: schema, scale handling, hidden measures, review status, input validation."""

import copy
import json
from pathlib import Path

import jsonschema
import numpy as np
import pytest

from dentalceph import DISCLAIMER_UK
from dentalceph.measure import InputError, measure_case, write_case
from dentalceph.phantoms import bilateral_pairs, random_tracings, tracing_to_input

SCHEMA = json.loads((Path(__file__).resolve().parents[1] / "src" / "dentalceph" / "schema" / "ceph.schema.json")
                    .read_text(encoding="utf-8"))


def _valid(out):
    jsonschema.validate(out, SCHEMA)
    json.dumps(out, allow_nan=False)        # strict JSON: no NaN / inf
    return out


@pytest.mark.parametrize("kw", [
    {}, {"mirrored": True}, {"spacing_mm": (0.12, 0.1)}, {"fop_variant": "PM2"}, {"sex": "F", "age_years": 25},
    {"scale_method": "none"},
])
def test_output_matches_schema(cfg, typical, kw):
    doc = tracing_to_input(typical, **kw)
    if kw.get("scale_method") == "none":
        doc["scale"] = {"method": "none"}
    _valid(measure_case(doc, cfg))
    _valid(measure_case(doc, cfg, sigma_mm=0.5))


def test_schema_on_random_and_partial_inputs(cfg, rng):
    for i, s in enumerate(random_tracings(20, seed=9)):
        doc = tracing_to_input(s, case_id=f"RND{i:05d}")
        for code in rng.choice(list(doc["landmarks"]), size=4, replace=False):
            del doc["landmarks"][code]
        _valid(measure_case(doc, cfg, sigma_mm=0.5))


def test_no_scale_hides_mm_keeps_angles(cfg, typical):
    doc = tracing_to_input(typical)
    doc["scale"] = {"method": "none"}
    out = measure_case(doc, cfg)
    ref = measure_case(tracing_to_input(typical), cfg)
    assert out["scale"]["status"] == "none" and "scale_none" in out["flags"]
    assert "pixel_aspect_assumed_square" in out["flags"]
    assert out["coordinates"]["units"] == "relative"
    assert out["landmarks"]["S"]["mm"] is None and out["landmarks"]["S"]["xy_relative"] is not None
    assert out["computed_landmarks"]["M6c"]["mm"] is None
    assert out["checks"]["gnathion"]["side_mm"] is None and out["checks"]["gnathion"]["ok"]
    assert "pixel_aspect_assumed_square" in out["measurements"]["SNA"]["flags"]
    assert {a["parameter"] for a in out["assumptions"]} >= {"pixel_aspect_y_over_x"}
    for mid, m in out["measurements"].items():
        if m["unit"] == "mm":
            assert m["value"] is None and m["status"] == "hidden_no_scale", mid
        else:
            assert m["value"] == pytest.approx(ref["measurements"][mid]["value"], abs=1e-9), mid


def test_implausible_sn_rejects_scale(cfg, typical):
    doc = tracing_to_input(typical, spacing_mm=(0.1, 0.1))
    doc["scale"]["pixel_spacing_mm"] = [0.2, 0.2]          # wrong scale: S–N = 140 mm
    doc["scale"]["imager_pixel_spacing_mm"] = [0.22, 0.22]  # … with a plausible ratio, so the S–N check decides
    out = measure_case(doc, cfg)
    assert out["scale"]["status"] == "rejected" and out["scale"]["hidden_reason"] == "sn_length_out_of_range"
    assert out["measurements"]["Wits"]["value"] is None
    assert out["measurements"]["SNA"]["value"] == pytest.approx(82.0)
    assert any("S–N" in m for m in out["messages_uk"])
    assert out["coordinates"]["units"] == "relative" and out["landmarks"]["N"]["mm"] is None
    assert out["reference_3d"]["units"] == "relative"


def test_sn_check_not_possible_is_flagged(cfg, typical):
    doc = tracing_to_input(typical)
    doc["scale"]["pixel_spacing_mm"] = [0.2, 0.2]          # wrong scale, and N is missing
    doc["scale"]["imager_pixel_spacing_mm"] = [0.22, 0.22]
    del doc["landmarks"]["N"]
    out = measure_case(doc, cfg)
    assert "sn_check_not_possible" in out["flags"]
    assert any("S–N" in m and "неможливо" in m for m in out["messages_uk"])


def test_hidden_scale_from_stage2(cfg, typical):
    doc = tracing_to_input(typical)
    doc["scale"]["hidden_reason"] = "scale_sources_disagree"
    out = measure_case(doc, cfg)
    assert out["scale"]["status"] == "hidden"
    assert out["measurements"]["Overjet"]["status"] == "hidden_no_scale"


def test_uncertain_contour_hides_dependent_measures(cfg, typical):
    doc = tracing_to_input(typical)
    doc["landmarks"]["MT"]["status"] = "uncertain"
    out = measure_case(doc, cfg)
    for mid in ("FMA", "IMPA", "MP_FOP"):
        m = out["measurements"][mid]
        assert m["value"] is None and m["status"] == "hidden_uncertain_landmark" and m["hidden_reason"] == "MT"
    assert out["measurements"]["SNA"]["value"] == pytest.approx(82.0)


def test_fallback_flag_reaches_json(cfg, typical):
    doc = tracing_to_input(typical)
    del doc["landmarks"]["U1L"]
    out = measure_case(doc, cfg)
    m = out["measurements"]["U1_NA_mm"]
    assert m["flags"] == ["from_incisal_edge"] and m["substitutions"] == {"U1L": "U1T"}
    assert "U1T" in m["points_used"] and "U1L" not in m["points_used"]
    assert "from_incisal_edge:U1_NA_mm" in out["flags"]
    assert m["norm"]["z"] is None


def test_missing_points_reported(cfg, typical):
    doc = tracing_to_input(typical)
    del doc["landmarks"]["Ar"]
    out = measure_case(doc, cfg)
    assert "Ar" in out["landmarks_absent"]
    assert out["measurements"]["S_Ar_Go"]["status"] == "missing"
    assert out["measurements"]["Bjork_sum"]["value"] is not None          # І2: 360° + SN–GoMe, without Ar


def test_review_status_and_disclaimer(cfg, typical):
    doc = tracing_to_input(typical)
    out = measure_case(doc, cfg)
    assert out["review"]["status"] == "auto_unreviewed" and "review_auto_unreviewed" in out["flags"]
    assert out["disclaimer_uk"] == DISCLAIMER_UK and "підтвердження лікарем" in DISCLAIMER_UK
    doc["review"] = {"status": "confirmed", "log": [{"at": "2026-10-30T10:00:00", "by": "D01", "action": "confirm_all"}]}
    for c in doc["landmarks"]:
        doc["landmarks"][c]["confirmed"] = True
    out = measure_case(doc, cfg)
    assert out["review"]["status"] == "confirmed" and len(out["review"]["confirmed_landmarks"]) == 42
    assert out["review"]["log"][0]["action"] == "confirm_all"
    assert "review_status_inconsistent" not in out["flags"]


def test_review_status_is_derived_not_trusted(cfg, typical):
    doc = tracing_to_input(typical)
    doc["review"] = {"status": "confirmed", "log": []}               # nothing confirmed per landmark
    out = measure_case(doc, cfg)
    assert out["review"]["status"] == "auto_unreviewed" and out["review"]["declared_status"] == "confirmed"
    assert "review_status_inconsistent" in out["flags"] and "review_auto_unreviewed" in out["flags"]
    doc["landmarks"]["S"]["confirmed"] = True
    doc["landmarks"]["Go"].update(confirmed=True, status="uncertain")
    out = measure_case(doc, cfg)
    assert out["review"]["status"] == "partially_confirmed" and out["review"]["confirmed_landmarks"] == ["S"]
    assert "confirmed_but_uncertain:Go" in out["flags"]


def test_reference_3d_block(cfg, typical):
    out = measure_case(tracing_to_input(typical), cfg)
    r = out["reference_3d"]
    assert r["frame"]["origin"] == "M6c" and r["fop"]["variant"] == "PM1"
    assert r["angles"]["SN_FOP"]["value"] == pytest.approx(15.0)
    # incisor axis tip → apex in the FOP frame: U1 points up and back
    ux, uy = r["incisor_axes"]["U1"]["unit_vector_fop"]
    assert uy > 0 and ux < 0
    assert r["status"] == "ok" and r["units"] == "mm"
    u1, l1 = r["points_fop"]["U1T"], r["points_fop"]["L1T"]
    assert u1[0] - l1[0] == pytest.approx(out["measurements"]["Overjet"]["value"])
    assert l1[1] - u1[1] == pytest.approx(out["measurements"]["Overbite"]["value"])


def test_line_direction_check(cfg, typical):
    pts = dict(typical)
    pts["U6"], pts["UPM"] = pts["UPM"].copy(), pts["U6"].copy()
    pts["L6"], pts["LPM"] = pts["LPM"].copy(), pts["L6"].copy()      # molars and premolars swapped
    out = measure_case(tracing_to_input(pts), cfg)
    assert "M6c→PMc" in out["checks"]["line_directions"]["unexpected"]
    assert "line_direction_unexpected" in out["flags"]
    clean = measure_case(tracing_to_input(typical), cfg)
    assert clean["checks"]["line_directions"]["unexpected"] == []


def test_write_case_path(cfg, typical, tmp_path):
    out = measure_case(tracing_to_input(typical, case_id="GLKFXILD"), cfg)
    p = write_case(out, tmp_path)
    assert p == tmp_path / "ceph" / "GLKFXILD_ceph.json"
    assert json.loads(p.read_text(encoding="utf-8"))["case_id"] == "GLKFXILD"


@pytest.mark.parametrize("mutate,msg", [
    (lambda d: d.update(case_id="Testenko"), "схемі"),
    (lambda d: d["patient"].update(name="Петро"), "схемі"),
    (lambda d: d.update(study_date="2026-10-01"), "схемі"),
    (lambda d: d["landmarks"].update(XYZ={"px": [1, 2]}), "невідомі коди"),
    (lambda d: d["landmarks"].update(M6c={"px": [1, 2]}), "обчислювані"),
    (lambda d: d["landmarks"]["S"].update(px=[float("nan"), 1.0]), "скінченними"),
    (lambda d: d["scale"].pop("plane"), "схемі"),
    # no free text anywhere: names, dates or phone numbers cannot get into the file
    (lambda d: d["scale"].update(note="Петренко Іван, 01.02.1990"), "схемі"),
    (lambda d: d["landmarks"]["S"].update(note="+380 67 000 00 00"), "схемі"),
    (lambda d: d["review"]["log"].append({"at": "2026-10-30T10:00", "action": "move", "note": "Петренко"}), "схемі"),
    (lambda d: d["review"]["log"].append({"at": "2026-10-30T10:00", "action": "move", "by": "Petrenko"}), "схемі"),
    (lambda d: d["review"]["log"].append({"at": "Петренко", "action": "move"}), "схемі"),
    (lambda d: d["scale"].update(hidden_reason="Петренко"), "схемі"),
    (lambda d: d["scale"].update(sources=[{"name": "Петренко"}]), "схемі"),
    (lambda d: d["review"]["log"].append({"at": "2026-10-30T10:00", "action": "move", "landmark": "IvanPetrenko0671"}),
     "невідомі коди точок"),
    (lambda d: d["review"]["log"].append({"at": "2026-10-30T10:00", "action": "move", "by": "PETRENKO"}), "схемі"),
    (lambda d: d["review"]["log"].append({"at": "1990-01-01T00:00", "action": "move"}), "схемі"),
    # covariance must be a covariance
    (lambda d: d["landmarks"]["A"].update(cov_px=[[-4.0, 0.0], [0.0, -4.0]]), "невід'ємно"),
    (lambda d: d["landmarks"]["A"].update(cov_px=[[4.0, 1.0], [0.0, 4.0]]), "симетричн"),
    (lambda d: d["landmarks"]["A"].update(cov_px=[[float("nan"), 0.0], [0.0, 4.0]]), "скінченні"),
])
def test_input_validation(cfg, typical, mutate, msg):
    doc = tracing_to_input(typical)
    mutate(doc)
    with pytest.raises(InputError, match=msg):
        measure_case(doc, cfg)


def test_unknown_norm_set(cfg, typical):
    with pytest.raises(InputError):
        measure_case(tracing_to_input(typical), cfg, norm_set="nope")
