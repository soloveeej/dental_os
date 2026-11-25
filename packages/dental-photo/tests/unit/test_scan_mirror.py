"""A scan mirrored before its segmentation (audit P2-03; the platform's request ЗК-12): its labels agree with its
geometry, so the side check passes; the photos show it - the widths of 11 and 21 agree only when swapped, the
midline offsets disagree in a way the opposite side explains. The module says so, sends the case to review and
withholds side-dependent inputs whose photo parity no person confirmed; it never decides a side from the scan."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "stl"))
from test_stl_synthetic import MIRROR_X, UPPER_WIDTHS, build_jaw  # noqa: E402

from photoanalysis.analyzers.crosscheck.checks import mirror_fits  # noqa: E402
from photoanalysis.calibration.l1 import StlIncisorWidths, compute_l1  # noqa: E402
from photoanalysis.cli import main  # noqa: E402
from photoanalysis.core.types import ParityDecision  # noqa: E402
from photoanalysis.pipeline.run import _block_on_a_possibly_mirrored_scan  # noqa: E402
from photoanalysis.planner_bridge.inputs import PlannerInputResult  # noqa: E402
from photoanalysis.stl import JawMesh, write_obj  # noqa: E402
from photoanalysis.stl.io import derive_instances  # noqa: E402
from photoanalysis.testing import SyntheticTruth, synthetic_image, write_case_folder  # noqa: E402

LOWER = [10 * q + r for q in (3, 4) for r in range(1, 8)]
SWAP_QUADRANT = {1: 2, 2: 1, 3: 4, 4: 3, 5: 6, 6: 5, 7: 8, 8: 7}


@pytest.mark.parametrize("photo, stl, fits", [
    (-2.0, 2.0, True), (0.6, -0.6, True), (1.2, -1.1, True),
    (-2.0, -2.0, False),            # agree
    (1.0, -0.05, False),            # the flip changes too little: a tiny scan offset is not evidence
    (2.0, -0.3, False),             # disagree, but the opposite side does not explain it
    (0.4, -0.4, False)])            # within the tolerance anyway
def test_mirror_fits(photo, stl, fits):
    assert mirror_fits(photo, stl, 1.0) is fits


def _smile(truth, px_per_mm=12.0):
    s = synthetic_image("eo_frontal_smile", "img_s", truth=truth, px_per_mm=px_per_mm, center=(600.0, 2000.0),
                        size=(1200, 2400)).state
    s.parity = ParityDecision("direct", 1.0, ["doctor"])
    return s


def test_widths_that_agree_only_when_swapped_are_said_so(cfg):
    s = _smile(SyntheticTruth(width_11_mm=8.6, width_21_mm=9.3))
    assert compute_l1(s, StlIncisorWidths(8.6, 9.3, 0.05, 0), cfg, photo_day=0).calibration.status == "ok"
    out = compute_l1(s, StlIncisorWidths(9.3, 8.6, 0.05, 0), cfg, photo_day=0)
    assert out.calibration.status == "failed" and out.calibration.failure_reasons == ["widths_swapped"]
    assert "місцями" in out.warnings[0].params["reason"]
    out = compute_l1(s, StlIncisorWidths(8.6, 8.6, 0.05, 0), cfg, photo_day=0)
    assert out.calibration.failure_reasons == ["widths_inconsistent"]


def test_side_dependent_inputs_keep_only_a_parity_a_person_confirmed():
    from photoanalysis.core.types import ParameterResult

    states = [_smile(SyntheticTruth()), _smile(SyntheticTruth())]
    states[1].image.image_id = "img_m"
    states[1].parity = ParityDecision("direct", 0.99, ["mirror_artifacts"])
    params = [ParameterResult("p_1", "smile.midline.upper_to_face", "determined", "mm", 1.0, source_image_ids=["img_s"]),
              ParameterResult("p_2", "smile.midline.upper_to_face", "determined", "mm", 1.0, source_image_ids=["img_m"]),
              ParameterResult("p_3", "face.thirds", "determined", "ratio", 0.3, source_image_ids=["img_m"])]

    def pin(pid, side):
        return PlannerInputResult("k", "measured", pid, "deviation", 1.0, "mm", None, None, "patient_ras", side, 0.9,
                                  True)
    planner = [pin("p_1", True), pin("p_2", True), pin("p_3", False)]
    _block_on_a_possibly_mirrored_scan(planner, params, states)
    assert [(p.usable, p.blocking_reasons) for p in planner] == [
        (True, []), (False, ["SCAN_POSSIBLY_MIRRORED"]), (True, [])]


def mirrored_before_segmentation(jaw: JawMesh) -> JawMesh:
    """The geometry mirrored, then labelled as a segmenter labels what it sees: the labels agree with the mirrored
    geometry (quadrant 1 on the patient's right again), so the side check passes."""
    m = jaw.transformed(MIRROR_X)
    lab = m.labels.copy()
    teeth = lab != 0
    lab[teeth] = [10 * SWAP_QUADRANT[int(c) // 10] + int(c) % 10 for c in lab[teeth]]
    return JawMesh(m.vertices, m.faces, lab, derive_instances(lab), jaw.jaw)


def _write(folder: Path, jaw: JawMesh, name: str) -> None:
    write_obj(folder / f"{name}.obj", jaw.vertices, jaw.faces)
    (folder / f"{name}.json").write_text(json.dumps({"jaw": jaw.jaw, "labels": [int(v) for v in jaw.labels]}))


@pytest.mark.parametrize("mirrored", [False, True])
def test_a_scan_mirrored_before_segmentation_is_seen_on_the_midline(tmp_path, mirrored):
    w = UPPER_WIDTHS[1]
    t = SyntheticTruth(width_11_mm=w, width_21_mm=w, upper_midline_mm=1.5, lower_midline_mm=-0.5)  # photo: -2.0 mm
    images = {"img_smile": synthetic_image("eo_frontal_smile", "img_smile", truth=t, seed=1),
              "img_io": synthetic_image("io_frontal_occlusion", "img_io", truth=t, px_per_mm=14, center=(600, 500),
                                        size=(1200, 900), seed=4)}
    upper, lower = build_jaw("upper"), build_jaw("lower", offsets={f: (-2.0, 0.0, 0.0) for f in LOWER})
    if mirrored:
        upper, lower = mirrored_before_segmentation(upper), mirrored_before_segmentation(lower)
    _write(tmp_path, upper, "S_upper")
    _write(tmp_path, lower, "S_lower")
    write_case_folder(tmp_path, images, truth=t, scan={
        "id": "S_upper", "upper_mesh": "S_upper.obj", "upper_labels": "S_upper.json",
        "lower_mesh": "S_lower.obj", "lower_labels": "S_lower.json"})
    assert main(["analyze", str(tmp_path), "--out", str(tmp_path / "out")]) == 0
    doc = json.loads((tmp_path / "out" / "result.json").read_text(encoding="utf-8"))
    codes = [c["code"] for c in doc["contradictions"]]
    review = [r["code"] for r in doc["needs_review"]["reasons"]]
    assert "SCAN_SIDE_CHECK_FAILED" not in [x["code"] for x in doc["warnings"]]   # the labels agree with the geometry
    assert "MIDLINE_PHOTO_SCAN_MISMATCH" not in codes
    if mirrored:
        assert codes.count("SCAN_POSSIBLY_MIRRORED") == 1 and "SCAN_POSSIBLY_MIRRORED" in review
        assert doc["needs_review"]["required"]
        c = next(c for c in doc["contradictions"] if c["code"] == "SCAN_POSSIBLY_MIRRORED")
        assert "середніх ліній" in c["text"] and {s["kind"] for s in c["sources"]} == {"photo", "stl"}
        # the photos' parity was confirmed at upload: their side-dependent inputs stay; nothing decides a side
        assert all("SCAN_POSSIBLY_MIRRORED" not in p["blocking_reasons"] for p in doc["planner_inputs"])
        assert {i["parity"]["value"] for i in doc["images"]} == {"direct"}
    else:
        assert "SCAN_POSSIBLY_MIRRORED" not in codes + review


def test_incisor_widths_that_agree_only_when_swapped_reach_the_result(tmp_path):
    """The other route: the scan's 11 is 0.7 mm narrower than its 21, the photo shows the opposite - L1 fails with
    `widths_swapped`, and the case gets the contradiction and the review."""
    t = SyntheticTruth(width_11_mm=8.6, width_21_mm=9.3)
    images = {"img_smile": synthetic_image("eo_frontal_smile", "img_smile", truth=t, px_per_mm=12.0,
                                           center=(600.0, 2000.0), size=(1200, 2400), seed=1)}
    for name, widths, expected in (("as_photo", (8.6, 9.3), False), ("swapped", (9.3, 8.6), True)):
        folder = tmp_path / name
        folder.mkdir()
        write_case_folder(folder, images, truth=t, scan={"id": "S_upper",
                                                         "widths_mm": {11: widths[0], 21: widths[1], "sigma": 0.05}})
        assert main(["analyze", str(folder), "--out", str(folder / "out")]) == 0
        doc = json.loads((folder / "out" / "result.json").read_text(encoding="utf-8"))
        l1 = [c for c in doc["calibrations"] if c["kind"] == "stl_tooth_scale"]
        mirrored = [c for c in doc["contradictions"] if c["code"] == "SCAN_POSSIBLY_MIRRORED"]
        assert bool(mirrored) is expected and l1
        if expected:
            assert l1[0]["status"] == "failed" and l1[0]["failure_reasons"] == ["widths_swapped"]
            assert "ширини 11 і 21" in mirrored[0]["text"] and doc["needs_review"]["required"]
        else:
            assert l1[0]["status"] == "ok"
