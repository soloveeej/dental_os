"""Stage 4 (D-69): partial-scan cues from the mesh. Measured and recorded; they mark a scan partial only with
calibrated thresholds, and none are set until the calibration on training scans."""

import csv
from importlib.util import find_spec
from pathlib import Path

import numpy as np
import pytest

from alignerseg.canonical import estimate_frame
from alignerseg.fdi import class_to_fdi
from alignerseg.io import save_ply, write_labels_json
from alignerseg.synth import generate_jaw
from dentalseg import partial as pc
from dentalseg.ingest import classify_scene

CKPT = Path(__file__).resolve().parents[2] / "models" / "teeth3ds_v1.pt"


@pytest.fixture(scope="module")
def jaw():
    V, F, cls, _ = generate_jaw("lower", np.random.default_rng(3))
    return V, F, class_to_fdi(cls, "lower")


def _crop(V, F, codes, keep_face):
    used = np.unique(F[keep_face])
    remap = -np.ones(len(V), np.int64)
    remap[used] = np.arange(len(used))
    return V[used], remap[F[keep_face]], codes[used]


def test_boundary_edges():
    tri = np.array([[0, 1, 2]])
    assert len(pc.boundary_edges(tri)) == 3
    square = np.array([[0, 1, 2], [0, 2, 3]])
    assert sorted(map(tuple, pc.boundary_edges(square))) == [(0, 1), (0, 3), (1, 2), (2, 3)]
    tet = np.array([[0, 1, 2], [0, 3, 1], [1, 3, 2], [0, 2, 3]])
    assert len(pc.boundary_edges(tet)) == 0 and len(pc.boundary_edges(np.zeros((0, 3), int))) == 0


def test_a_full_arch_has_no_tooth_on_its_boundary(jaw):
    V, F, codes = jaw
    c = pc.partial_cues(V, F, codes, estimate_frame(V, F).apply(V))
    assert c["n_teeth"] == len({int(x) for x in codes if x}) and c["cut_max"] == 0.0 and c["cut_teeth"] == {}
    assert c["boundary_mm"] > 0 and c["boundary_tooth_mm"] == 0.0
    assert min(c["side_fdi"]) >= 6 and min(c["side_geom"]) >= 6


def test_a_crop_through_teeth_cuts_them(jaw):
    V, F, codes = jaw
    Vc = estimate_frame(V, F).apply(V)
    V2, F2, c2 = _crop(V, F, codes, Vc[F].mean(1)[:, 0] >= 12.0)       # one side, through a crown
    c = pc.partial_cues(V2, F2, c2)
    assert c["cut_max"] > 0 and c["cut_teeth"] and c["boundary_tooth_mm"] > 0
    assert all(isinstance(v, float) for v in c["cut_teeth"].values()) and isinstance(c["cut_max"], float)
    assert c["side_fdi"][0] == 0 and "side_geom" not in c               # no canonical coordinates given
    other = {"0", "255", "99"}                                            # gingiva, unknown, objects: not teeth
    assert not other & set(c["cut_teeth"])


def test_the_cues_mark_a_scan_partial_only_with_thresholds():
    cues = {"cut_max": 2.5, "cut_teeth": {"31": 2.5, "32": 0.4}, "side_geom": [2, 8], "side_fdi": [2, 8]}
    assert pc.PARTIAL_CUE_THRESHOLDS is None                             # not calibrated yet (D-69)
    s = classify_scene(True, {}, {}, cues=cues)
    assert not s["partial"] and s["scene_type"] == "open_scan" and not s["flags"]
    s = classify_scene(True, {}, {}, cues=cues, thresholds={"cut_max": 1.0})
    assert s["partial"] and s["scene_type"] == "partial"
    assert s["flags"][0]["code"] == "partial_scan" and "through tooth 31 (cut away)" in s["flags"][0]["reason"]
    assert "32" not in s["flags"][0]["reason"]
    assert not classify_scene(True, {}, {}, cues=cues, thresholds={"cut_max": 3.0})["partial"]
    s = classify_scene(True, {}, {}, cues={**cues, "cut_max": 0.0}, thresholds={"side_min": 1, "side_other_min": 4})
    assert not s["partial"]
    s = classify_scene(True, {}, {}, cues={"cut_max": 0.0, "side_geom": [1, 7]}, thresholds={"side_min": 1})
    assert s["partial"] and "one side only (1 against 7)" in s["flags"][0]["reason"]
    s = classify_scene(False, {}, {}, cues=cues)                          # the U-shape cue as before
    assert s["partial"] and s["flags"][0]["reason"].startswith("the scan is not U-shaped (partial arch?)")


def test_calibration_rows_on_a_scan_and_its_crops(jaw):
    from dentalseg.edgesuite import Scan

    V, F, codes = jaw
    rows = pc.calibration_rows(Scan("AAAAAAAA_lower", "lower", V, F, codes))
    assert rows[0]["variant"] == "full" and rows[0]["cut_max"] == 0.0 and not rows[0].get("error")
    assert set(pc.CALIBRATION_FIELDS) >= set(rows[0])
    crops = rows[1:]
    assert crops and {r["variant"] for r in crops} <= {"QUA", "ANT", "DIS"}
    assert all(not r.get("error") for r in crops) and any(r["cut_max"] > 0 for r in crops)
    md = pc.calibration_summary(rows)
    assert "| full | 1 |" in md and "Fires at cut_max" in md


def test_partial_cues_command(tmp_path, jaw):
    from dentalseg.cli import main

    V, F, codes = jaw
    for n in ("AAAAAAAA_lower", "BBBBBBBB_lower"):
        save_ply(tmp_path / "raw" / n / f"{n}.ply", V, F)
        write_labels_json(tmp_path / "raw" / n / f"{n}.json", codes, "lower", n.split("_")[0])
    lst = tmp_path / "list.txt"
    lst.write_text("AAAAAAAA_lower\nBBBBBBBB_lower\nMISSING0_lower\n")
    out = tmp_path / "cues"
    with pytest.raises(SystemExit):
        main(["partial-cues", "--list", str(lst), "--data-root", str(tmp_path / "raw"), "--out", str(out)])
    assert main(["partial-cues", "--list", str(lst), "--data-root", str(tmp_path / "raw"), "--out", str(out),
                 "--allow-missing", "--workers", "2"]) == 0
    rows = list(csv.DictReader(open(out / "partial_cues.csv")))
    assert {r["name"] for r in rows} == {"AAAAAAAA_lower", "BBBBBBBB_lower"}
    assert sum(r["variant"] == "full" for r in rows) == 2 and len(rows) > 2
    assert (out / "partial_cues.md").read_text().startswith("# Partial-scan cues on training scans (D-69)")


@pytest.mark.skipif(not CKPT.exists() or find_spec("torch") is None, reason="needs models/teeth3ds_v1.pt and torch")
def test_the_pipeline_records_the_cues(jaw, tmp_path):
    from alignerseg.infer import Predictor
    from dentalseg.pipeline import predict_scan

    V, F, codes = jaw
    save_ply(tmp_path / "AAAAAAAA_lower.ply", V, F)
    doc = predict_scan(Predictor(CKPT, device="cpu"), tmp_path / "AAAAAAAA_lower.ply", tmp_path / "out",
                       keep_result=True)
    cues = doc["_partial_cues"]
    assert cues["n_teeth"] > 0 and "side_geom" in cues and isinstance(cues["u_shape"], bool)
    assert doc["scene"]["partial"] == (not cues["u_shape"])              # no thresholds: the U-shape cue alone
    nokeep = predict_scan(Predictor(CKPT, device="cpu"), tmp_path / "AAAAAAAA_lower.ply", tmp_path / "out2")
    assert "_partial_cues" not in nokeep
