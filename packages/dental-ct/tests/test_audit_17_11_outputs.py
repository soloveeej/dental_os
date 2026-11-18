"""Dental-ct audit of 17.11.2026, stage 3: what every output says about v0 (P1-07), no surface of a canal (P1-08), two
names for the two planner files (P2-12)."""
from __future__ import annotations

import json

import numpy as np
import pytest
import SimpleITK as sitk

from dentalct import labels as L
from dentalct import provenance as PV
from dentalct.mesh import NO_SURFACE, export_meshes
from dentalct.synthetic import PhantomConfig, make_phantom

OUTPUTS = ("ABCDEFGH_cbct_segmentation.json", "ABCDEFGH_cbct_analysis.json", "ABCDEFGH_cbct_planner.json",
           "fusion/ABCDEFGH_cbct_fusion.json", "fusion/ABCDEFGH_cbct_planner_scan_frame.json")
PLANNERS = ("ABCDEFGH_cbct_planner.json", "fusion/ABCDEFGH_cbct_planner_scan_frame.json")


@pytest.fixture(scope="module")
def adult():
    return make_phantom(PhantomConfig(spacing=0.6))


def test_every_output_of_a_run_says_what_v0_is_and_no_canal_gets_a_surface(tmp_path, monkeypatch, adult):
    """P1-07: segmentation, analysis, both planner files and the fusion file carry ``validation`` (not validated, not
    for clinical decisions, not validated on Sirona, no uncertainty intervals, the volume not reviewed); both planner
    files carry ``qa``; the report says it.  P2-12: the two planner files have two format names.  P1-08 (BT-94): the
    meshes hold no canal, and a canal's STL an earlier version left under this study's name goes - another study's
    stays."""
    from test_dentition import _fake_model, _write_input

    from dentalct import cli
    from dentalct.synthetic import ios_crowns, write_ios_crowns

    _fake_model(adult, monkeypatch)
    (tmp_path / "in").mkdir()
    inp = _write_input(adult, tmp_path / "in", "040Y")
    write_ios_crowns(ios_crowns(adult), tmp_path / "scans", "ABCDEFGH")
    out = tmp_path / "out"
    meshes = out / "meshes"
    meshes.mkdir(parents=True)
    (meshes / "ABCDEFGH_cbct_canal_left.stl").write_bytes(b"solid")             # an earlier version's canal surface
    (meshes / "ABCDEFGH_cbct_mental_foramen.stl").write_bytes(b"solid")
    (meshes / "ZZZZZZZZ_cbct_canal_left.stl").write_bytes(b"solid")             # another study's file
    assert cli.main(["run", str(inp), "--model", "x", "--out", str(out), "--meshes", "--no-figures", "--scan",
                     str(tmp_path / "scans")]) == 0
    docs = {name: json.loads((out / name).read_text(encoding="utf-8")) for name in OUTPUTS}
    for name, doc in docs.items():
        assert doc["validation"] == PV.VALIDATION, name
        assert doc["validation"]["for_clinical_decisions"] is False and doc["validation"]["validated_on_sirona"] is False
    for name in PLANNERS:
        qa = docs[name]["qa"]
        assert qa["checks_not_run"] == list(PV.QA_NOT_RUN), name
        assert qa["status"] == "not_run" and qa["dentition"] == "permanent" and qa["orientation"] == "confirmed", name
    assert docs["ABCDEFGH_cbct_segmentation.json"]["qa"]["checks_not_run"] == list(PV.QA_NOT_RUN)
    assert docs["ABCDEFGH_cbct_planner.json"]["schema_version"] == "planner_export.v1"
    assert docs["fusion/ABCDEFGH_cbct_planner_scan_frame.json"]["schema_version"] == "planner_scan_frame.v1"
    html = (out / "ABCDEFGH_cbct_report.html").read_text(encoding="utf-8")
    assert "На Sirona не валідовано" in html and "Об'єм не переглянуто повністю" in html
    names = sorted(p.name for p in meshes.glob("*.stl"))
    assert "ABCDEFGH_cbct_mandible.stl" in names and "ABCDEFGH_cbct_tooth_47.stl" in names
    assert not [n for n in names if n.startswith("ABCDEFGH_cbct_") and ("canal" in n or "foramen" in n)], names
    assert "ZZZZZZZZ_cbct_canal_left.stl" in names


def test_an_export_that_says_more_than_v0_has_is_refused(analysis):
    """P1-07: a result without ``validation``, or one that says it is for clinical decisions or validated on Sirona,
    gives no planner file."""
    import copy

    from dentalct.analysis.pipeline import planner_export, to_json
    from dentalct.provenance import ProvenanceError

    p = to_json(planner_export(analysis))
    assert p["validation"] == PV.VALIDATION and p["qa"]["checks_not_run"] == list(PV.QA_NOT_RUN)
    for change in ({"for_clinical_decisions": True}, {"validated_on_sirona": True}, {"volume_reviewed": True},
                   {"state": "validated"}):
        bad = dict(analysis)
        bad["validation"] = {**copy.deepcopy(analysis["validation"]), **change}
        with pytest.raises(ProvenanceError, match="validation"):
            planner_export(bad)
    bad = {k: v for k, v in analysis.items() if k != "validation"}
    with pytest.raises(ProvenanceError, match="validation"):
        planner_export(bad)


def test_a_blocked_planner_file_carries_its_qa_and_validation(adult):
    """A study the orientation check blocks: the planner file holds the status, its reasons, ``qa`` and
    ``validation``."""
    from dentalct.analysis import analyze_case
    from dentalct.analysis.pipeline import planner_export, to_json

    res = analyze_case(adult.hu, adult.labels, "ABCDEFGH_cbct", log=lambda *a: None)      # a clinic study, unconfirmed
    p = to_json(planner_export(res))
    assert p["status"] == "not_assessable" and "orientation_unconfirmed" in p["reasons"]
    assert p["validation"] == PV.VALIDATION and p["qa"]["orientation"] == "unconfirmed"
    assert "teeth" not in p


def test_no_canal_class_gets_a_surface(tmp_path, adult):
    """BT-94 (R-SEG-13, Q7 a): whichever canal the label map holds - the mandibular canal with or without its side, the
    incisive and lingual canals, the nasopalatine canal, the mental foramen - no STL of it; the bone and the teeth
    stay."""
    arr = sitk.GetArrayFromImage(adult.labels).copy()
    extra = sorted(NO_SURFACE - set(int(v) for v in np.unique(arr)))
    for i, v in enumerate(extra):                       # small blocks of the classes the phantom does not draw
        arr[2:7, 2:7, 3 + 7 * i:8 + 7 * i] = v
    lbl = sitk.GetImageFromArray(arr)
    lbl.CopyInformation(adult.labels)
    assert NO_SURFACE <= set(int(v) for v in np.unique(arr))
    files = export_meshes(lbl, tmp_path, "S")
    assert files and not set(files) & NO_SURFACE
    assert L.MANDIBLE in files and 47 in files
    assert not list(tmp_path.glob("*canal*")) and not list(tmp_path.glob("*foramen*"))
