"""A scan whose tooth labels contradict its geometry (audit P1-12, E14 case A).

A mirrored export keeps its labels while the teeth of quadrant 1 end up on the patient's left: the STL module
sees it (`side_check: False`), and the photo module must neither measure from such a scan nor keep silent."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "stl"))
from test_stl_synthetic import MIRROR_X, UPPER_WIDTHS, build_jaw  # noqa: E402

from photoanalysis.cli import main  # noqa: E402
from photoanalysis.pipeline.scan_facts import scan_input_from_jaws  # noqa: E402
from photoanalysis.stl import write_obj  # noqa: E402
from photoanalysis.testing import SyntheticTruth, synthetic_image, write_case_folder  # noqa: E402


def _write_jaw(folder: Path, jaw, name: str) -> None:
    write_obj(folder / f"{name}.obj", jaw.vertices, jaw.faces)
    (folder / f"{name}.json").write_text(json.dumps({"id_patient": "SYN", "jaw": jaw.jaw,
                                                     "labels": [int(v) for v in jaw.labels]}), encoding="utf-8")


def test_a_mirrored_scan_gives_no_widths_no_crowns_and_no_midline():
    upper, lower = build_jaw("upper").transformed(MIRROR_X), build_jaw("lower").transformed(MIRROR_X)
    scan, audit = scan_input_from_jaws(upper, lower, scan_id="S")
    assert audit["frame_side_check"] is False
    assert scan.facts.side_check is False and scan.facts.side_violations
    assert scan.widths is None and scan.crowns == {}
    assert scan.facts.occlusion_verified is True              # the pair itself is in occlusion
    assert scan.facts.lower_to_upper_midline_mm is None       # but its direction cannot be trusted (O3)
    good, _ = scan_input_from_jaws(build_jaw("upper"), build_jaw("lower"), scan_id="S")
    assert good.facts.side_check is True and good.widths is not None and good.facts.lower_to_upper_midline_mm is not None


@pytest.mark.parametrize("mirrored", [False, True])
def test_case_with_a_mirrored_scan_warns_and_reports_no_millimetres(tmp_path, mirrored):
    w = UPPER_WIDTHS[1]
    t = SyntheticTruth(width_11_mm=w, width_21_mm=w, upper_midline_mm=1.5, lower_midline_mm=-0.5)
    images = {"img_smile": synthetic_image("eo_frontal_smile", "img_smile", truth=t, seed=1),
              "img_io": synthetic_image("io_frontal_occlusion", "img_io", truth=t, px_per_mm=14, center=(600, 500),
                                        size=(1200, 900), seed=4)}
    upper, lower = build_jaw("upper"), build_jaw("lower")
    if mirrored:
        upper, lower = upper.transformed(MIRROR_X), lower.transformed(MIRROR_X)
    _write_jaw(tmp_path, upper, "S_upper")
    _write_jaw(tmp_path, lower, "S_lower")
    write_case_folder(tmp_path, images, truth=t, scan={
        "id": "S_upper", "upper_mesh": "S_upper.obj", "upper_labels": "S_upper.json",
        "lower_mesh": "S_lower.obj", "lower_labels": "S_lower.json"})
    assert main(["analyze", str(tmp_path), "--out", str(tmp_path / "out")]) == 0
    doc = json.loads((tmp_path / "out" / "result.json").read_text(encoding="utf-8"))
    warned = any(x["code"] == "SCAN_SIDE_CHECK_FAILED" for x in doc["warnings"])
    in_review = any(x["code"] == "SCAN_SIDE_CHECK_FAILED" for x in doc["needs_review"]["reasons"])
    in_mm = [p["key"] for p in doc["parameters"] if p["unit"] == "mm"]
    l1_ok = [c for c in doc["calibrations"] if c["kind"] == "stl_tooth_scale" and c["status"] == "ok"]
    if mirrored:
        assert warned and in_review and doc["needs_review"]["required"]
        assert in_mm == [] and l1_ok == []
    else:
        assert not warned and not in_review and in_mm and l1_ok


def test_numbers_written_for_a_mirrored_scan_are_not_used_either(tmp_path):
    t = SyntheticTruth()
    images = {"img_smile": synthetic_image("eo_frontal_smile", "img_smile", truth=t, seed=1)}
    _write_jaw(tmp_path, build_jaw("upper").transformed(MIRROR_X), "S_upper")
    write_case_folder(tmp_path, images, truth=t, scan={
        "id": "S_upper", "upper_mesh": "S_upper.obj", "upper_labels": "S_upper.json",
        "widths_mm": {11: 8.5, 21: 8.5, "sigma": 0.05}, "lower_to_upper_midline_mm": -1.0})
    assert main(["analyze", str(tmp_path), "--out", str(tmp_path / "out")]) == 0
    doc = json.loads((tmp_path / "out" / "result.json").read_text(encoding="utf-8"))
    assert [p["key"] for p in doc["parameters"] if p["unit"] == "mm"] == []
    assert any(x["code"] == "SCAN_SIDE_CHECK_FAILED" for x in doc["warnings"])


def test_cli_names_no_file_of_the_case(tmp_path, capsys):
    """P3-07 and P3-12: an undecodable image and bad scan labels are reported without the file names (which carry
    names and card numbers in the clinic) and without a traceback."""
    t = SyntheticTruth()
    images = {"img_smile": synthetic_image("eo_frontal_smile", "img_smile", truth=t, seed=1)}
    write_case_folder(tmp_path, images, truth=t)
    marker = "MARKERNAMEZQX"
    (tmp_path / f"{marker}.jpg").write_bytes(b"not an image")
    import yaml
    spec = yaml.safe_load((tmp_path / "case.yaml").read_text(encoding="utf-8"))
    spec["images"].append({"file": f"{marker}.jpg", "view": "eo_frontal_rest"})
    (tmp_path / "case.yaml").write_text(yaml.safe_dump(spec, allow_unicode=True), encoding="utf-8")
    assert main(["analyze", str(tmp_path), "--out", str(tmp_path / "out")]) == 0
    err = capsys.readouterr().err
    assert "skipped image #2" in err and marker not in err
    # a label the Teeth3DS-style file may not hold (255: dental-seg 2.0's "unknown", not a v1 code) in a file named
    # like the patient
    upper = build_jaw("upper")
    labels = [int(v) for v in upper.labels]
    labels[0] = 255
    write_obj(tmp_path / f"{marker}_upper.obj", upper.vertices, upper.faces)
    (tmp_path / f"{marker}_upper.json").write_text(json.dumps({"jaw": "upper", "labels": labels}), encoding="utf-8")
    spec["scan"] = {"id": "S", "upper_mesh": f"{marker}_upper.obj", "upper_labels": f"{marker}_upper.json"}
    (tmp_path / "case.yaml").write_text(yaml.safe_dump(spec, allow_unicode=True), encoding="utf-8")
    assert main(["analyze", str(tmp_path), "--out", str(tmp_path / "out2")]) == 2
    err = capsys.readouterr().err
    assert "cannot be analysed" in err and marker not in err and str(tmp_path) not in err and "Traceback" not in err


@pytest.mark.parametrize("withheld", [False, True])
def test_a_scan_dental_seg_withheld_is_not_used_and_said_so(tmp_path, withheld):
    """Audit P2-02: dental-seg's 2.0 documents are read; one dental-seg refused (here a declared mixed dentition)
    gives no millimetres - neither from the mesh nor from numbers written for the scan - and a warning that says
    why, while the photos are analysed."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "stl"))
    from test_seg2 import doc as seg_doc
    from test_seg2 import write_ply

    w = UPPER_WIDTHS[1]
    t = SyntheticTruth(width_11_mm=w, width_21_mm=w, upper_midline_mm=1.5, lower_midline_mm=-0.5)
    images = {"img_smile": synthetic_image("eo_frontal_smile", "img_smile", truth=t, seed=1),
              "img_io": synthetic_image("io_frontal_occlusion", "img_io", truth=t, px_per_mm=14, center=(600, 500),
                                        size=(1200, 900), seed=4)}
    upper, lower = build_jaw("upper"), build_jaw("lower")
    write_ply(tmp_path / "SYNT_upper.ply", upper.vertices, upper.faces)
    write_ply(tmp_path / "SYNT_lower.ply", lower.vertices, lower.faces)
    flags = [("primary_permanent_ambiguous", "refuse")] if withheld else []
    seg_doc(tmp_path / "SYNT_upper.json", upper.labels, tmp_path / "SYNT_upper.ply", flags=flags,
            deferred="primary_or_supernumerary" if withheld else None, scan_id="SYNT_upper")
    seg_doc(tmp_path / "SYNT_lower.json", lower.labels, tmp_path / "SYNT_lower.ply", jaw="lower", scan_id="SYNT_lower")
    write_case_folder(tmp_path, images, truth=t, scan={
        "id": "SYNT_upper", "upper_mesh": "SYNT_upper.ply", "upper_labels": "SYNT_upper.json",
        "lower_mesh": "SYNT_lower.ply", "lower_labels": "SYNT_lower.json",
        **({"widths_mm": {11: 8.5, 21: 8.5, "sigma": 0.05}} if withheld else {})})
    assert main(["analyze", str(tmp_path), "--out", str(tmp_path / "out")]) == 0
    doc = json.loads((tmp_path / "out" / "result.json").read_text(encoding="utf-8"))
    warning = [x for x in doc["warnings"] if x["code"] == "SCAN_NOT_USABLE"]
    in_mm = [p["key"] for p in doc["parameters"] if p["unit"] == "mm"]
    l1_ok = [c for c in doc["calibrations"] if c["kind"] == "stl_tooth_scale" and c["status"] == "ok"]
    if withheld:
        assert warning and "primary_permanent_ambiguous" in warning[0]["text"] and in_mm == [] and l1_ok == []
        assert doc["status"] in ("completed", "partial") and doc["parameters"]
    else:
        assert not warning and in_mm and l1_ok
