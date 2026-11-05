import json
import shutil
from pathlib import Path

import numpy as np
import pytest

from alignerseg.download import zenodo_parse_files
from alignerseg.fdi import NUM_CLASSES
from alignerseg.geometry import vertex_to_face_labels
from alignerseg.pseudo import holdout_names, jaw_from_widths
from alignerseg.synth import generate_jaw, write_unlabeled_dataset
from alignerseg.unlabeled import import_unlabeled, jaw_from_text, read_index, strip_jaw

MODEL = Path(__file__).resolve().parents[1] / "models" / "teeth3ds_v1.pt"


def test_jaw_from_names():
    assert jaw_from_text("2026-02-25_864300143_UpperJaw") == "upper"
    assert jaw_from_text("2026-02-25_864300143_LowerJaw") == "lower"
    assert jaw_from_text("upper") == "upper" and jaw_from_text("Mandible_scan") == "lower"
    assert jaw_from_text("0001_U") == "upper" and jaw_from_text("scan_L") == "lower"
    assert jaw_from_text("3485_OK_T0") == "upper" and jaw_from_text("3485_UK_T0") == "lower"
    for s in ("follow_up", "low_res", "IOS", "scan", "upper_lower", "Ultra", "LL3"):
        assert jaw_from_text(s) is None, s
    assert strip_jaw("2026-02-25_864300143_UpperJaw") == strip_jaw("2026-02-25_864300143_LowerJaw")
    assert strip_jaw("upper") == strip_jaw("lower") == ""
    assert strip_jaw("0007_U") == strip_jaw("0007_L") == "0007"


def test_import_layouts(tmp_path):
    b2t, b2b, nj = tmp_path / "b2t", tmp_path / "b2b", tmp_path / "nojaw"
    write_unlabeled_dataset(b2t, "bite2text", n_cases=3, seed=1, spacing=1.0)
    write_unlabeled_dataset(b2b, "bits2bites", n_cases=2, seed=2, spacing=1.0)
    write_unlabeled_dataset(nj, "nojaw", n_cases=2, seed=3, spacing=1.0)
    # one Bits2Bites case is a copy of a Bite2Text case; a third scan without a jaw word in a case
    src = sorted((b2t / "case_0002" / "ios").glob("*.stl"))
    shutil.copy(src[0], b2b / "Bits2Bites" / "002" / "lower.stl")
    shutil.copy(src[0], b2b / "Bits2Bites" / "002" / "scan.stl")

    rows = import_unlabeled(b2t, tmp_path / "imp_b2t", "B2T", source="bite2text", workers=1, log=lambda *a: None)
    ok = [r for r in rows if not r["error"]]
    assert len(ok) == 6 and {r["case"] for r in ok} == {"B2T0001", "B2T0002", "B2T0003"}
    assert sorted(r["name"] for r in ok if r["case"] == "B2T0001") == ["B2T0001_lower", "B2T0001_upper"]
    assert all(r["jaw_source"] == "name" for r in ok)
    assert (tmp_path / "imp_b2t" / "scans" / "B2T0001_upper.stl").exists()

    rows = import_unlabeled(b2b, tmp_path / "imp_b2b", "B2B", workers=1, known=[tmp_path / "imp_b2t"],
                            log=lambda *a: None)
    dup = [r for r in rows if r["duplicate_of"]]
    assert len(dup) == 2 and {d["duplicate_of"] for d in dup} == {"B2T0002_lower"}   # lower.stl and scan.stl
    assert sorted(r["name"] for r in rows if not r["error"]) == ["B2B0001_lower", "B2B0001_upper", "B2B0002_upper"]

    rows = import_unlabeled(nj, tmp_path / "imp_nj", "STS", workers=1, log=lambda *a: None)
    ok = [r for r in rows if not r["error"]]
    assert len(ok) == 4 and all(r["jaw"] == "" and r["name"].endswith("_unknown1") for r in ok)
    assert not any("aligner" in r["original"] for r in rows)                          # not a scan
    s = json.loads((tmp_path / "imp_nj" / "import_summary.json").read_text())
    assert s["jaw_source"] == {"unknown": 4} and len(read_index(tmp_path / "imp_nj")) == 4


def test_pair_gives_the_other_jaw(tmp_path):
    write_unlabeled_dataset(tmp_path / "src", "bits2bites", n_cases=1, seed=4, spacing=1.0)
    d = tmp_path / "src" / "Bits2Bites" / "001"
    (d / "lower.stl").rename(d / "scan.stl")
    (d / "upper.stl").rename(d / "scan_upper.stl")
    rows = import_unlabeled(tmp_path / "src", tmp_path / "imp", "B2B", workers=1, log=lambda *a: None)
    by = {r["original"].split("/")[-1]: r for r in rows if not r["error"]}
    assert by["scan.stl"]["jaw"] == "lower" and by["scan.stl"]["jaw_source"] == "pair"
    assert by["scan_upper.stl"]["jaw_source"] == "name"


def _res_from_synthetic(jaw, seed):
    V, F, cls_v, _ = generate_jaw(jaw, np.random.default_rng(seed), spacing=0.8, missing_prob=0.1)
    fc = vertex_to_face_labels(F, cls_v)
    return {"decimated": {"vertices": V, "faces": F, "classes": fc, "probs": np.eye(NUM_CLASSES)[fc]}}


@pytest.mark.parametrize("seed", [0, 1, 2, 3])
def test_jaw_from_crown_widths(seed):
    up = jaw_from_widths(_res_from_synthetic("upper", seed))
    low = jaw_from_widths(_res_from_synthetic("lower", seed + 10))
    assert up["jaw"] == "upper" and low["jaw"] == "lower", (up, low)
    assert up["ratio"] >= 2 and low["ratio"] >= 2


def test_holdout_keeps_cases_together():
    names = [f"B2T{k:04d}_{j}" for k in range(1, 21) for j in ("upper", "lower")]
    h = holdout_names(names, 10)
    assert h == ["B2T0001_lower", "B2T0001_upper", "B2T0011_lower", "B2T0011_upper"]
    assert holdout_names(names, 0) == []


def test_zenodo_file_lists():
    rec = {"files": [{"key": "1-50.zip", "size": 1500, "checksum": "md5:c48ee2d8268adafbb189b568ec76b3f4",
                      "links": {"self": "https://zenodo.org/api/records/18488594/files/1-50.zip/content"}},
                     {"key": "MetaData.csv", "size": 35, "checksum": "md5:68f7963c123169880c41bcf33ed9226b",
                      "links": {"self": "https://zenodo.org/api/records/18488594/files/MetaData.csv"}}]}
    f = zenodo_parse_files(rec, "18488594")
    assert [x["name"] for x in f] == ["1-50.zip", "MetaData.csv"]
    assert f[0]["md5"] == "c48ee2d8268adafbb189b568ec76b3f4" and f[0]["size"] == 1500
    assert f[0]["urls"][0] == "https://zenodo.org/records/18488594/files/1-50.zip?download=1"
    assert all(u.endswith("/content") or "download=1" in u for x in f for u in x["urls"])
    legacy = {"files": {"entries": {"a.zip": {"key": "a.zip", "size": 3, "checksum": "md5:" + "0" * 32}}}}
    assert zenodo_parse_files(legacy, "1")[0]["md5"] == "0" * 32
    old = {"files": [{"filename": "b.zip", "filesize": 7, "checksum": "f" * 32}]}
    assert zenodo_parse_files(old, "2")[0]["name"] == "b.zip"


def test_mirror_probabilities_swap_back():
    pytest.importorskip("torch")  # alignerseg.infer imports torch (optional extra `train`)
    from alignerseg.infer import swap_sides

    p = np.random.default_rng(0).random((5, NUM_CLASSES))
    q = swap_sides(p)
    assert np.allclose(q[:, 1:9], p[:, 9:17]) and np.allclose(q[:, 0], p[:, 0])
    assert np.allclose(swap_sides(q), p)


@pytest.mark.skipif(not MODEL.exists(), reason="models/teeth3ds_v1.pt not in this checkout")
def test_pseudo_labels_without_objects(tmp_path):
    pytest.importorskip("torch")
    from alignerseg.preprocess import PrepConfig, preprocess_dataset
    from alignerseg.pseudo import PseudoConfig, eval_holdout, run_pseudo

    write_unlabeled_dataset(tmp_path / "src", "bits2bites", n_cases=2, seed=5, spacing=0.9)
    write_unlabeled_dataset(tmp_path / "src2", "nojaw", n_cases=1, seed=6, spacing=0.9)
    import_unlabeled([tmp_path / "src", tmp_path / "src2"], tmp_path / "imp", "EXT", workers=1,
                     log=lambda *a: None)
    cfg = PseudoConfig(conf_min=0.3, tooth_conf_min=0.3, min_teeth=2, max_ignored=0.95, tta=1,
                       holdout_every=4)
    rows = run_pseudo(tmp_path / "imp", MODEL, tmp_path / "pseudo", cfg, device="cpu", log=lambda *a: None)
    hold = (tmp_path / "pseudo" / "holdout.txt").read_text().split()
    assert hold == ["EXT0001_lower", "EXT0001_upper"]
    assert len(rows) == 4 and not [r for r in rows if r["error"]], rows
    assert sorted(r["name"] for r in rows) == ["EXT0002_lower", "EXT0002_upper", "EXT0003_unknown1",
                                               "EXT0004_unknown1"]
    for r in rows:
        assert r["jaw"] in ("upper", "lower") or "jaw unknown" in r["reason"]
    split = json.loads((tmp_path / "pseudo" / "split.json").read_text())
    acc = [r["name"] for r in rows if r["accepted"] == "1"]
    assert sorted(split["train"]) == sorted(acc) and split["val"] == []
    rep = json.loads((tmp_path / "pseudo" / "pseudo_report.json").read_text())
    assert rep["scans"] == 4 and rep["held_out"] == 2 and "jaw_widths_check" in rep
    if acc:
        js = next((tmp_path / "pseudo").rglob(f"{acc[0]}.json"))
        d = json.loads(js.read_text())
        assert d["meta"]["status"] == "auto" and d["meta"]["tta_mirror"] is True
        prep = preprocess_dataset(tmp_path / "pseudo", tmp_path / "proc", PrepConfig(target_faces=1500),
                                  workers=1, include_unreviewed=True)
        assert len([r for r in prep if not r.get("error")]) == len(acc)
    s = eval_holdout(tmp_path / "imp", MODEL, hold, tmp_path / "eval.json", device="cpu")
    assert s["scans"] == 2 and s["geometric_flag_share"] is not None and "crowns" not in s


def test_jaw_ratio_calibration():
    from alignerseg.pseudo import jaw_check, ratio_threshold

    rows = [{"jaw": "upper", "jaw_widths": "upper", "jaw_ratio": "5.0"} for _ in range(40)]
    rows += [{"jaw": "lower", "jaw_widths": "upper", "jaw_ratio": "1.4"} for _ in range(10)]
    c = jaw_check(rows)
    assert c["scans"] == 50 and c["by_ratio"]["1.2"] == {"n": 50, "agree": 40}
    assert c["by_ratio"]["1.5"] == {"n": 40, "agree": 40}
    assert ratio_threshold([{"jaw_widths_check": c}]) == 1.5
    assert ratio_threshold([{"jaw_widths_check": jaw_check(rows[:10])}], fallback=3.0) == 3.0   # too few scans
