import json
from pathlib import Path

import numpy as np
import pytest

from alignerseg.prelabel import arch_metrics, read_summary, scan_tag

MODEL = Path(__file__).resolve().parents[1] / "models" / "teeth3ds_v1.pt"


def test_scan_tag():
    assert scan_tag("K7Q2M9XA_lower2") == ("lower2", 2)
    assert scan_tag("K7Q2M9XA_upper") == ("upper", 1)
    assert scan_tag("whatever") == ("", 1)


def test_arch_metrics_on_ground_truth(jaws):
    from alignerseg.fdi import NUM_CLASSES
    from alignerseg.geometry import vertex_to_face_labels

    jaw, V, F, cls, _, _ = jaws[0]
    fcls = vertex_to_face_labels(F, cls)
    probs = np.eye(NUM_CLASSES)[np.clip(fcls, 0, None)]
    m = arch_metrics(V, F, fcls, probs)
    assert m["crowding_mm"] != "" and m["crowding_mm"] < 3.0
    assert m["irregularity_mm"] != "" and m["irregularity_mm"] < 2.0


@pytest.mark.skipif(not MODEL.exists(), reason="models/teeth3ds_v1.pt not in this checkout")
def test_prelabel_resumes_and_marks_labels_unreviewed(tmp_path, jaws):
    pytest.importorskip("torch")
    from alignerseg.io import save_ply
    from alignerseg.prelabel import prelabel

    anon = tmp_path / "anon"
    for k, (jaw, _, F, _, Vs, _) in enumerate(jaws[:2]):
        save_ply(anon / f"TESTID0{k}_{jaw}.ply", Vs, F)
    (anon / "manifest.csv").write_text("anon_id\n")
    rows = prelabel(anon, MODEL, tmp_path / "pre", device="cpu", render=False, limit=1, log=lambda *a: None)
    assert len(rows) == 1
    rows = prelabel(anon, MODEL, tmp_path / "pre", device="cpu", render=False, log=lambda *a: None)
    assert len(rows) == 1                                    # only the one not done yet
    summ = read_summary(tmp_path / "pre" / "summary.csv")
    assert sorted(r["name"] for r in summ) == ["TESTID00_lower", "TESTID01_upper"]
    assert all(not r["error"] and r["model"] == "teeth3ds_v1" for r in summ)
    d = json.loads((tmp_path / "pre" / "TESTID00_lower.json").read_text())
    assert d["meta"]["status"] == "auto" and len(d["labels"]) == len(jaws[0][4])
    assert (tmp_path / "pre" / "TESTID00_lower_segmented.ply").exists()
    assert prelabel(anon, MODEL, tmp_path / "pre", device="cpu", log=lambda *a: None) == []


@pytest.mark.skipif(not MODEL.exists(), reason="models/teeth3ds_v1.pt not in this checkout")
def test_prelabel_in_parallel_matches_one_summary(tmp_path, jaws):
    pytest.importorskip("torch")
    from alignerseg.io import save_ply
    from alignerseg.prelabel import prelabel

    anon = tmp_path / "anon"
    for k, (jaw, _, F, _, Vs, _) in enumerate(jaws):
        save_ply(anon / f"PARALEL{k}_{jaw}.ply", Vs, F)
    rows = prelabel(anon, MODEL, tmp_path / "pre", device="cpu", render=False, workers=2,
                    log=lambda *a: None)
    assert len(rows) == 4
    summ = read_summary(tmp_path / "pre" / "summary.csv")
    assert sorted(r["name"] for r in summ) == sorted(f"PARALEL{k}_{j[0]}" for k, j in enumerate(jaws))
    assert not list((tmp_path / "pre").glob("summary.part*.csv"))
    assert prelabel(anon, MODEL, tmp_path / "pre", device="cpu", workers=2, log=lambda *a: None) == []
