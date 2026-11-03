"""CONV-11 (unchecked model output never trains) and D-06 (no save dates or source names leave the clinic)."""

import json

import numpy as np
import pytest

from alignerseg.collect import collect_labels, effective_status, public_copy
from alignerseg.fdi import class_to_fdi
from alignerseg.io import read_labels_json, save_ply
from alignerseg.synth import generate_jaw


@pytest.mark.parametrize("meta,threshold,expected", [
    ({"status": "labeled", "edited_vertices": 0, "active_seconds": 40}, None, "auto"),
    ({"status": "labeled", "edited_vertices": 0, "active_seconds": 4000}, None, "auto"),      # not calibrated
    ({"status": "labeled", "edited_vertices": 0, "active_seconds": 900}, 600.0, "labeled"),   # checked long enough
    ({"status": "labeled", "edited_vertices": 0, "active_seconds": 300}, 600.0, "auto"),
    ({"status": "labeled", "edited_vertices": 0}, 600.0, "auto"),                             # no time recorded
    ({"status": "labeled", "edited_vertices": 17}, None, "labeled"),
    ({"status": "labeled", "edited_vertices": "0"}, None, "auto"),
    ({"status": "labeled"}, None, "labeled"),               # other tools: cannot tell, status kept
    ({"status": "reviewed", "edited_vertices": 0}, None, "reviewed"),   # the clinician's explicit status
    ({"status": "draft", "edited_vertices": 0}, None, "draft"),
    ({"status": "auto"}, None, "auto"),
    ({}, None, ""),
])
def test_effective_status(meta, threshold, expected):
    st, note = effective_status(meta, threshold)
    assert st == expected
    assert bool(note) == (expected == "auto" and meta.get("status") == "labeled")


def test_public_copy_strips_only_private_meta():
    d = {"labels": [0], "meta": {"status": "labeled", "labeler": "TA", "saved_at": "x", "source_file": "y.stl",
                                 "active_seconds": 5, "edited_vertices": 3}}
    out = public_copy(d)
    assert out["meta"] == {"status": "labeled", "labeler": "TA", "active_seconds": 5, "edited_vertices": 3}
    assert d["meta"]["saved_at"] == "x"                     # the input is not modified


def test_collect_downgrades_opened_and_saved_prelabels(tmp_path):
    rng = np.random.default_rng(5)
    anon = tmp_path / "anon_share"
    ret = tmp_path / "returned"
    ret.mkdir()
    names = {"AAAAAAAA_lower": 0, "BBBBBBBB_lower": 250, "CCCCCCCC_lower": 0}   # name -> edited vertices
    for name, edited in names.items():
        V, F, cls, _ = generate_jaw("lower", rng, spacing=0.8)
        save_ply(anon / f"{name}.ply", V, F)
        fdi = class_to_fdi(cls, "lower")
        meta = {"status": "labeled", "labeler": "TA", "active_seconds": 45 if name == "AAAAAAAA_lower" else 1500,
                "edited_vertices": edited, "saved_at": "2099-01-15T10:00:00Z", "source_file": f"{name}.ply"}
        (ret / f"{name}.json").write_text(json.dumps({"jaw": "lower", "labels": fdi.tolist(), "meta": meta}))
    out = tmp_path / "clinic_labeled"
    rows = collect_labels(ret, anon, out, log=lambda *a: None)
    by = {r["name"]: r for r in rows}
    assert "CONV-11" in by["AAAAAAAA_lower"]["error"]
    assert "CONV-11" in by["CCCCCCCC_lower"]["error"]      # long active time does not count until calibrated
    assert not by["BBBBBBBB_lower"]["error"]
    assert not (out / "AAAAAAAA").exists()
    written = json.loads((out / "BBBBBBBB" / "BBBBBBBB_lower.json").read_text())
    assert "saved_at" not in written["meta"] and "source_file" not in written["meta"]
    assert written["meta"]["edited_vertices"] == 250 and written["meta"]["labeler"] == "TA"
    assert "2099" not in (out / "BBBBBBBB" / "BBBBBBBB_lower.json").read_text()

    rows = collect_labels(ret, anon, tmp_path / "with_threshold", log=lambda *a: None,
                          min_active_seconds_unedited=900.0)
    by = {r["name"]: r for r in rows}
    assert "CONV-11" in by["AAAAAAAA_lower"]["error"] and not by["CCCCCCCC_lower"]["error"]
    assert read_labels_json(tmp_path / "with_threshold" / "CCCCCCCC" / "CCCCCCCC_lower.json")["meta"]["status"] == "labeled"


def test_unedited_second_labeller_is_not_a_calibration_pair(tmp_path):
    rng = np.random.default_rng(6)
    anon, ret = tmp_path / "anon_share", tmp_path / "returned"
    V, F, cls, _ = generate_jaw("lower", rng, spacing=0.8)
    save_ply(anon / "AAAAAAAA_lower.ply", V, F)
    fdi = class_to_fdi(cls, "lower")
    (ret / "TA").mkdir(parents=True)
    (ret / "TB").mkdir()
    (ret / "TA" / "AAAAAAAA_lower.json").write_text(json.dumps(
        {"jaw": "lower", "labels": fdi.tolist(), "meta": {"status": "labeled", "labeler": "TA", "edited_vertices": 80}}))
    (ret / "TB" / "AAAAAAAA_lower.json").write_text(json.dumps(
        {"jaw": "lower", "labels": fdi.tolist(), "meta": {"status": "labeled", "labeler": "TB", "edited_vertices": 0}}))
    collect_labels(ret, anon, tmp_path / "out", report_dir=tmp_path / "rep", log=lambda *a: None)
    calib = (tmp_path / "rep" / "calibration.csv")
    assert not calib.exists() or len(calib.read_text().strip().splitlines()) <= 1
