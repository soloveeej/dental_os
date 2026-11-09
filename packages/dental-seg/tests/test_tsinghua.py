import json
import re

import numpy as np

from alignerseg.io import load_mesh, read_labels_json
from alignerseg.splits import patient_of
from alignerseg.synth import write_tsinghua_dataset
from alignerseg.tsinghua import discover, import_tsinghua, jaw_of


def test_jaw_from_file_names():
    assert jaw_of("U_Ori") == "upper" and jaw_of("L_Ori") == "lower"
    assert jaw_of("U_Final") == "upper" and jaw_of("L_Final") == "lower"      # the 'l' of Final is no jaw
    assert jaw_of("upper_pred_landmarks") == "upper" and jaw_of("LowerJaw") == "lower"
    assert jaw_of("0001-U") == "upper" and jaw_of("scan") is None


def test_import_synthetic_cases(tmp_path):
    src = tmp_path / "src"
    write_tsinghua_dataset(src, n_cases=3, seed=1, spacing=0.8)
    # case 2: the upper labels are in another frame (1.5 mm shift) -> rejected
    js = src / "0002" / "ori" / "U_Ori.json"
    d = json.loads(js.read_text())
    for v in d["segmentation"].values():
        v["vertices"] = (np.asarray(v["vertices"]) + 1.5).tolist()
    js.write_text(json.dumps(d))
    # case 3: the lower scan is named as upper (other spelling) -> jaw taken from the FDI codes
    o = src / "0003" / "ori"
    (o / "L_Ori.stl").rename(o / "scan_upper.stl")
    (o / "L_Ori.json").rename(o / "scan_upper.json")
    (o / "U_Ori.stl").rename(o / "maxilla.stl")
    (o / "U_Ori.json").rename(o / "maxilla.json")

    assert len(discover(src)) == 12
    s = import_tsinghua(src, tmp_path / "raw", tmp_path / "rep", workers=1, render=False)
    assert s["imported"] == 6 and s["accepted"] == 5 and s["excluded"] == 1
    assert any("not on this mesh" in k for k in s["exclusion_reasons"])
    assert s["jaw_fixed_from_labels"] == 1
    lab = read_labels_json(tmp_path / "raw" / "TSH0003" / "TSH0003_lower.json")
    assert lab["jaw"] == "lower" and set(np.unique(lab["labels"])) - {0} <= set(range(31, 49))
    # labels agree with the JSON point lists of an untouched scan
    lab = read_labels_json(tmp_path / "raw" / "TSH0001" / "TSH0001_upper.json")
    seg = json.loads((src / "0001" / "ori" / "U_Ori.json").read_text())["segmentation"]
    mesh = load_mesh(tmp_path / "raw" / "TSH0001" / "TSH0001_upper.ply")
    assert len(lab["labels"]) == len(mesh.vertices)
    for k, v in seg.items():
        assert (lab["labels"] == int(k)).sum() == len(v["vertices"])
    # no date in the report (dental-seg D-06: reports carry no dates)
    assert not re.search(r"(19|20)\d{2}-\d{2}-\d{2}", (tmp_path / "rep" / "format_report.txt").read_text())
    split = json.loads((tmp_path / "rep" / "split.json").read_text())
    assert sorted(sum(split.values(), [])) == sorted(
        n for n in ("TSH0001_upper", "TSH0001_lower", "TSH0002_lower", "TSH0003_upper", "TSH0003_lower"))


def test_planned_setups_and_links(tmp_path):
    src = tmp_path / "src"
    write_tsinghua_dataset(src, n_cases=4, seed=2, spacing=0.8)
    s = import_tsinghua(src, tmp_path / "raw", tmp_path / "rep", workers=2, include_final=True,
                        mesh_mode="link", render=False, test_frac=0.25)
    assert s["accepted"] == 16 and s["accepted_by_stage"] == {"ori": 8, "final": 8}
    link = tmp_path / "raw" / "TSH0001" / "TSH0001_upper2.stl"
    assert link.is_symlink() and load_mesh(link).vertices.shape[0] > 0
    split = json.loads((tmp_path / "rep" / "split.json").read_text())
    where = {n: k for k, names in split.items() for n in names}
    for n in where:                         # a case's pre and planned scans stay in one part
        assert where[n] == where[f"{patient_of(n)}_upper"]

    from alignerseg.preprocess import PrepConfig, preprocess_dataset
    rows = preprocess_dataset(tmp_path / "raw", tmp_path / "proc", PrepConfig(target_faces=1500), workers=1)
    assert len(rows) == 16 and not [r for r in rows if r.get("error")]


def test_list_form_of_the_labels(tmp_path):
    from alignerseg.tsinghua import labels_from_coordinates

    V = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [5, 5, 5]], dtype=float)
    seg = [{"label": 11, "vertices": [[0, 0, 0], [1, 0, 0]]}, {"fdi": "21", "points": [[0, 1, 0.001]]}]
    labels, st = labels_from_coordinates(V, seg)
    assert labels.tolist() == [11, 11, 21, 0] and st["matched_frac"] == 1.0
