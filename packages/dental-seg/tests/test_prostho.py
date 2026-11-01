import csv
import json
from pathlib import Path

import numpy as np
import pytest

from alignerseg.fdi import class_to_fdi
from alignerseg.io import save_stl
from alignerseg.prostho import (accept, apply_object_rules, import_prostho, link_objects, norm_class,
                                read_boxes, read_metadata)
from alignerseg.synth import generate_jaw

MODEL = Path(__file__).resolve().parents[1] / "models" / "teeth3ds_v1.pt"


def _lower(seed=4):
    V, F, cls, _ = generate_jaw("lower", np.random.default_rng(seed), spacing=0.9, missing_prob=0.0,
                                third_molar_prob=0.0)
    return V, F, class_to_fdi(cls, "lower")


def _box(V, mask, grow=0.0):
    return {"min": (V[mask].min(0) - grow).tolist(), "max": (V[mask].max(0) + grow).tolist()}


def test_names_and_boxes():
    assert norm_class("scan body") == "scan_body" and norm_class("Healing Abutment") == "healing_abutment"
    assert norm_class("Crown") == "crown" and norm_class("Endocrown") == "endocrown"
    d = {"objects": [{"Restoration ID": 7, "Class label": "Crown", "Min X": 0, "Min Y": 1, "Min Z": 2,
                      "Max X": 3, "Max Y": 4, "Max Z": 5},
                     {"centroid": {"x": 1, "y": 1, "z": 1}, "dimensions": [2, 2, 2]}]}
    b = read_boxes(d)
    assert len(b) == 2 and b[0]["rid"] == 7 and b[0]["cls"] == "crown"
    assert np.allclose(b[0]["max"], [3, 4, 5]) and np.allclose(b[1]["min"], [0, 0, 0])
    rows = [{"rid": 7, "cls": "crown", "fdi": 46}, {"rid": 8, "cls": "scan_body", "fdi": 36}]
    objs = link_objects(b, rows)
    assert [o["fdi"] for o in objs] == [46, 36] and objs[1]["cls"] == "scan_body"


def test_object_rules():
    V, F, fdi = _lower()
    conf = np.ones(len(V))
    conf[:5] = 0.2
    sb = _box(V, fdi == 36)
    sb["max"][0] += 0.0
    near = _box(V, fdi == 36, grow=1.2)            # reaches into the neighbours
    objs = [dict(sb, cls="scan_body", fdi=36), dict(_box(V, fdi == 44), cls="crown", fdi=44)]
    lab, info = apply_object_rules(V, fdi, conf, objs)
    assert (lab[fdi == 36] == 0).all() and info["construction_teeth_removed"] == 1
    assert info["crowns_ok"] == 1 and not info["crowns_bad"]
    assert (lab[:5] == -1).sum() + (lab[:5] == 0).sum() == 5
    ok, why = accept(lab, info, [])
    assert ok, why

    lab2, _ = apply_object_rules(V, fdi, np.ones(len(V)), [dict(near, cls="healing_abutment", fdi=36)])
    inside = np.all((V >= np.array(near["min"]) - 0.3) & (V <= np.array(near["max"]) + 0.3), axis=1)
    assert (lab2[fdi == 36] == 0).all()
    assert (lab2[inside & (fdi == 35)] == -1).all() and (lab2[~inside & (fdi == 35)] == 35).all()

    _, info3 = apply_object_rules(V, fdi, np.ones(len(V)), [dict(_box(V, fdi == 44), cls="crown", fdi=45)])
    ok, why = accept(fdi, info3, [])
    assert not ok and "45->44" in why
    ok, why = accept(fdi, {"crowns_bad": [], "boxes_hit": 1}, ["numbering uncertain (margin 0.4): check"])
    assert not ok and "numbering" in why


def _release(tmp_path):
    root = tmp_path / "release"
    meta = [["Scan ID", "Restoration ID", "Class label", "Tooth type", "Arch quadrant", "Tooth number"]]
    rid = 0
    for scan, seed in ((1, 4), (2, 5), (3, 6)):
        V, F, fdi = _lower(seed)
        save_stl(root / "1-50" / f"{scan}.stl", V, F)
        objs = []
        for cls, t in (("scan body", 36), ("Crown", 44)):
            rid += 1
            q = "LL" if t // 10 == 3 else "LR"
            q = "UL" if scan == 3 and cls == "scan body" else q   # scan 3 mixes the jaws
            meta.append([str(scan), str(rid), cls, "Molar", q, str(t % 10)])
            b = _box(V, fdi == t)
            objs.append({"Restoration ID": rid, "min": b["min"], "max": b["max"]})
        (root / "1-50" / f"{scan}.json").write_text(json.dumps(objs))
    with open(root / "MetaData.csv", "w", newline="") as fh:
        csv.writer(fh).writerows(meta)
    return root


def test_import_prostho(tmp_path):
    root = _release(tmp_path)
    m = read_metadata(root / "MetaData.csv")
    assert m[1][0]["fdi"] == 36 and m[1][1]["fdi"] == 44 and m[1][0]["cls"] == "scan_body"
    rows = import_prostho(root, root / "MetaData.csv", tmp_path / "p3d", log=lambda *a: None)
    by = {r["scan"]: r for r in rows}
    assert not by[1]["error"] and by[1]["name"] == "P3D0001_lower" and by[1]["n_constructions"] == 1
    assert "both jaws" in by[3]["error"]                       # scan 3 mixes LR and UL rows
    o = json.loads((tmp_path / "p3d" / "objects" / "P3D0001_lower.json").read_text())
    assert [x["fdi"] for x in o["objects"]] == [36, 44] and (tmp_path / "p3d" / "scans" / "P3D0001_lower.stl").exists()


@pytest.mark.skipif(not MODEL.exists(), reason="models/teeth3ds_v1.pt not in this checkout")
def test_pseudo_labels_and_eval(tmp_path):
    pytest.importorskip("torch")
    from alignerseg.preprocess import PrepConfig, preprocess_dataset
    from alignerseg.prostho import eval_objects, pseudo_labels

    root = _release(tmp_path)
    imp = tmp_path / "p3d"
    import_prostho(root, root / "MetaData.csv", imp, log=lambda *a: None)
    rows = pseudo_labels(imp, MODEL, tmp_path / "pseudo", holdout_every=2, conf_min=0.3, device="cpu",
                         log=lambda *a: None)
    assert (tmp_path / "pseudo" / "holdout.txt").read_text().split() == ["P3D0001_lower"]
    assert [r["name"] for r in rows] == ["P3D0002_lower"] and not rows[0]["error"]
    again = pseudo_labels(imp, MODEL, tmp_path / "pseudo", holdout_every=2, conf_min=0.3, device="cpu",
                          log=lambda *a: None)
    assert len(again) == 1                                      # resumed, nothing redone
    if rows[0]["accepted"] == "1":
        d = json.loads((tmp_path / "pseudo" / "P3D0002" / "P3D0002_lower.json").read_text())
        assert d["meta"]["status"] == "auto" and set(d["labels"]) <= set(range(-1, 49))
        prep = preprocess_dataset(tmp_path / "pseudo", tmp_path / "proc", PrepConfig(target_faces=1500),
                                  workers=1, include_unreviewed=True)
        assert len([r for r in prep if not r.get("error")]) == 1
    s = eval_objects(imp, MODEL, ["P3D0001_lower"], tmp_path / "eval.json", device="cpu")
    assert s["scans"] == 1 and s["constructions"] == 1 and s["crowns"] == 1
    assert json.loads((tmp_path / "eval.json").read_text())["summary"]["scans"] == 1


REAL_JSON = {   # ProsthoObjects3D 1-50/1.json as released (seen on the pod 29.10.2026)
    "scan_id": "1",
    "restorations": [{
        "restoration_number": 1,
        "location_mm": {"x": -8.262924194335938, "y": 12.417436599731445, "z": 8.040057182312012},
        "dimensions_mm": {"x": 13.002795219421387, "y": 10.94279670715332, "z": 6.742796897888184},
        "min_mm": {"x_min": -14.76432180404663, "y_min": 6.946038246154785, "z_min": 4.66865873336792},
        "max_mm": {"x_max": -1.7615265846252441, "y_max": 17.888834953308105, "z_max": 11.411455631256104}}]}


def test_real_release_layout():
    b = read_boxes(REAL_JSON)
    assert len(b) == 1 and b[0]["rid"] == 1 and b[0]["cls"] is None
    assert np.allclose(b[0]["min"], [-14.7643, 6.9460, 4.6687], atol=1e-3)
    assert np.allclose(b[0]["max"], [-1.7615, 17.8888, 11.4115], atol=1e-3)
    objs = link_objects(b, [{"rid": 1, "cls": "crown", "fdi": 16}])   # class and tooth from MetaData.csv
    assert objs[0]["cls"] == "crown" and objs[0]["fdi"] == 16


@pytest.mark.parametrize("doc", [
    {"objects": [{"Restoration ID": 1, "Class": "Crown", "Centroid X": 1, "Centroid Y": 2, "Centroid Z": 3,
                  "Dimension X": 2, "Dimension Y": 2, "Dimension Z": 2}]},
    [{"id": 1, "label": "Crown", "bbox": [0, 1, 2, 2, 3, 4]}],
    {"1": {"type": "Crown", "bounding_box": {"min": [0, 1, 2], "max": [2, 3, 4]}}},
    {"restorations": [{"RestorationID": "1", "ClassLabel": "Crown", "Minimum X": "0", "Minimum Y": 1,
                       "Minimum Z": 2, "Maximum X": 2, "Maximum Y": 3, "Maximum Z": 4}]},
    [{"rid": 1, "cls": "Crown", "bbox_min_x": 0, "bbox_min_y": 1, "bbox_min_z": 2,
      "bbox_max_x": 2, "bbox_max_y": 3, "bbox_max_z": 4}],
    [{"Object": {"ID": 1, "Class label": "Crown", "Centroid": {"X": 1, "Y": 2, "Z": 3},
                 "Dimensions": {"X": 2, "Y": 2, "Z": 2}}}],
])
def test_box_layouts(doc):
    b = read_boxes(doc)
    assert len(b) == 1, b
    assert np.allclose(b[0]["min"], [0, 1, 2]) and np.allclose(b[0]["max"], [2, 3, 4])
    assert b[0]["cls"] == "crown" and b[0]["rid"] == 1


def test_unknown_layout_is_described():
    from alignerseg.prostho import describe_json

    s = describe_json({"scan": "1.stl", "items": [{"p": [1, 2, 3], "q": "crown"}]})
    assert "items: [1× {p: [3× num], q: 'crown'}]" in s and read_boxes({"scan": "1.stl"}) == []
