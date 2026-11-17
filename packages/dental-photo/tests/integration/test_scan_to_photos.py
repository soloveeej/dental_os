"""Segmented scan (block 2 format) + photos in one case folder: L1 from the measured STL widths and the
photo <-> scan midline cross-check."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "stl"))
from test_stl_synthetic import UPPER_WIDTHS, build_jaw  # noqa: E402

from photoanalysis.cli import main  # noqa: E402
from photoanalysis.stl import write_obj  # noqa: E402
from photoanalysis.testing import SyntheticTruth, synthetic_image, write_case_folder  # noqa: E402


def _write_jaw(folder: Path, jaw, name: str) -> None:
    write_obj(folder / f"{name}.obj", jaw.vertices, jaw.faces)
    (folder / f"{name}.json").write_text(json.dumps({"id_patient": "SYN", "jaw": jaw.jaw,
                                                     "labels": [int(v) for v in jaw.labels]}), encoding="utf-8")


@pytest.mark.parametrize("stl_lower_shift_mm,expect_mismatch", [(-2.0, False), (0.0, True)])
def test_case_folder_with_segmented_scan(tmp_path, stl_lower_shift_mm, expect_mismatch):
    w = UPPER_WIDTHS[1]  # the synthetic scan's central incisors
    t = SyntheticTruth(width_11_mm=w, width_21_mm=w, upper_midline_mm=1.5, lower_midline_mm=-0.5)
    images = {"img_smile": synthetic_image("eo_frontal_smile", "img_smile", truth=t, seed=1),
              "img_io": synthetic_image("io_frontal_occlusion", "img_io", truth=t, px_per_mm=14, center=(600, 500),
                                        size=(1200, 900), seed=4)}
    shift = {31: (stl_lower_shift_mm, 0.0, 0.0), 41: (stl_lower_shift_mm, 0.0, 0.0)}
    _write_jaw(tmp_path, build_jaw("upper"), "S_upper")
    _write_jaw(tmp_path, build_jaw("lower", offsets=shift), "S_lower")
    write_case_folder(tmp_path, images, truth=t, scan={
        "id": "S_upper", "upper_mesh": "S_upper.obj", "upper_labels": "S_upper.json",
        "lower_mesh": "S_lower.obj", "lower_labels": "S_lower.json"})
    assert main(["analyze", str(tmp_path), "--out", str(tmp_path / "out")]) == 0
    doc = json.loads((tmp_path / "out" / "result.json").read_text(encoding="utf-8"))
    cal = next(c for c in doc["calibrations"] if c["image_id"] == "img_smile")
    assert cal["status"] == "ok" and cal["reference"]["stl_width_mm"] == pytest.approx(w, abs=1e-3)
    p = {x["key"]: x for x in doc["parameters"] if x["fdi"] is None}
    assert p["smile.midline.upper_to_facial_offset"]["unit"] == "mm"
    assert p["occlusion.midline.lower_to_upper_offset"]["value"] == pytest.approx(-2.0, abs=0.2)
    codes = {c["code"] for c in doc["contradictions"]}
    assert ("MIDLINE_PHOTO_SCAN_MISMATCH" in codes) is expect_mismatch
