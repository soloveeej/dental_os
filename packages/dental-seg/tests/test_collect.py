import csv
import json
import zipfile

import numpy as np

from alignerseg.collect import collect_labels, pack_batches
from alignerseg.fdi import class_to_fdi
from alignerseg.io import read_labels_json, save_ply, write_labels_json
from alignerseg.synth import generate_jaw


def _setup(tmp_path):
    rng = np.random.default_rng(11)
    anon, pre = tmp_path / "anon_share", tmp_path / "pre"
    gt = {}
    for name in ("AAAAAAAA_lower", "AAAAAAAA_upper", "BBBBBBBB_lower"):
        jaw = name.split("_")[1]
        V, F, cls, _ = generate_jaw(jaw, rng, spacing=0.8)
        save_ply(anon / f"{name}.ply", V, F)
        fdi = class_to_fdi(cls, jaw)
        gt[name] = (V, F, fdi)
        model = fdi.copy()
        if name == "BBBBBBBB_lower":                      # the model swapped 44 and 45
            model[fdi == 44], model[fdi == 45] = 45, 44
        write_labels_json(pre / f"{name}.json", model, jaw, name, meta={"status": "auto"})
        save_ply(pre / f"{name}_segmented.ply", V, F, labels=model)
    with open(pre / "summary.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["name", "flags"])
        w.writeheader()
        w.writerow({"name": "BBBBBBBB_lower", "flags": "numbering uncertain (margin 1.0): check"})
    sel = [{"order": "1", "name": "AAAAAAAA_lower", "jaw": "lower", "subset": "train", "calib": "1",
            "reasons": ""},
           {"order": "2", "name": "BBBBBBBB_lower", "jaw": "lower", "subset": "test", "calib": "",
            "reasons": "model in doubt"},
           {"order": "3", "name": "AAAAAAAA_upper", "jaw": "upper", "subset": "train", "calib": "",
            "reasons": ""}]
    return anon, pre, gt, sel


def test_pack_and_collect_round_trip(tmp_path):
    anon, pre, gt, sel = _setup(tmp_path)
    index = pack_batches(sel, pre, tmp_path / "batches", batch_size=1)
    assert sorted({r["batch"] for r in index}) == ["00_calib", "01", "02"]
    with zipfile.ZipFile(tmp_path / "batches" / "batch_01.zip") as z:
        names = set(z.namelist())
        assert names == {"BBBBBBBB_lower_segmented.ply", "tasks.csv", "README.txt"}
        assert "нумерація сумнівна" in z.read("tasks.csv").decode("utf-8-sig")
    pack_batches(sel, pre, tmp_path / "small", batch_size=5, labels_only=True)
    with zipfile.ZipFile(tmp_path / "small" / "batch_01.zip") as z:
        assert "BBBBBBBB_lower.json" in z.namelist()

    ret = tmp_path / "returned"
    ret.mkdir()
    with zipfile.ZipFile(ret / "from_TA.zip", "w") as z:          # technician A: all three, correct
        for name, (V, F, fdi) in gt.items():
            d = {"id_patient": name.split("_")[0], "jaw": name.split("_")[1], "labels": fdi.tolist(),
                 "instances": [], "tags": [], "meta": {"status": "labeled", "labeler": "TA",
                                                       "active_seconds": 720, "saved_at": "2026-11-02T10:00:00Z"}}
            z.writestr(f"{name}.json", json.dumps(d))
    V, F, fdi = gt["AAAAAAAA_lower"]                               # technician B: the calibration scan
    alt = fdi.copy()
    alt[(fdi == 0) & (np.roll(fdi, 1) == 41)] = 41
    (ret / "TB").mkdir()
    (ret / "TB" / "AAAAAAAA_lower.json").write_text(json.dumps(
        {"jaw": "lower", "labels": alt.tolist(), "meta": {"status": "labeled", "labeler": "TB"}}))
    (ret / "CCCCCCCC_lower.json").write_text(json.dumps({"jaw": "lower", "labels": [0, 0, 0],
                                                         "meta": {"status": "labeled"}}))
    (ret / "BBBBBBBB_upper.json").write_text(json.dumps({"jaw": "upper", "labels": [11],
                                                          "meta": {"status": "labeled"}}))
    rows = collect_labels(ret, anon, tmp_path / "clinic_labeled", prelabel_dir=pre, selection_rows=sel,
                          report_dir=tmp_path / "rep", log=lambda *a: None)
    by = {r["name"]: r for r in rows}
    assert not by["AAAAAAAA_lower"]["error"] and not by["BBBBBBBB_lower"]["error"]
    assert "not found" in by["CCCCCCCC_lower"]["error"] and by["BBBBBBBB_upper"]["error"]
    assert by["AAAAAAAA_upper"]["model_miou"] == 1.0
    b = by["BBBBBBBB_lower"]
    assert b["model_miou"] < 0.95 and set(b["model_wrong_numbers"].split()) == {"45->44", "44->45"}
    assert b["subset"] == "test" and by["AAAAAAAA_lower"]["minutes"] == 12.0
    out = tmp_path / "clinic_labeled"
    assert (out / "AAAAAAAA" / "AAAAAAAA_lower.ply").exists()
    assert read_labels_json(out / "AAAAAAAA" / "AAAAAAAA_lower.json")["meta"]["labeler"] in ("TA", "TB")
    with open(tmp_path / "rep" / "calibration.csv") as fh:
        pairs = list(csv.DictReader(fh))
    assert len(pairs) == 1 and pairs[0]["name"] == "AAAAAAAA_lower"
    md = (tmp_path / "rep" / "collect_summary.md").read_text()
    assert "Наскільки модель помилялася" in md and "Узгодженість техніків" in md

    assert (out / "test_patients.txt").read_text().split() == ["BBBBBBBB"]
    from alignerseg.collect import zip_folder
    zp = zip_folder(out)
    with zipfile.ZipFile(zp) as z:
        assert "clinic_labeled/test_patients.txt" in z.namelist()
        assert "clinic_labeled/AAAAAAAA/AAAAAAAA_lower.json" in z.namelist()

    from alignerseg.preprocess import PrepConfig, preprocess_dataset
    prep = preprocess_dataset(out, tmp_path / "proc", PrepConfig(target_faces=1500), workers=1)
    assert len([r for r in prep if not r.get("error")]) == 3


def test_check_hint_in_ukrainian():
    from alignerseg.collect import check_hint

    fl = ("low confidence on tooth 16 (0.76) | low confidence on tooth 17 (0.65) | label split "
          "across separate regions (possible duplicate numbering): [17] | numbering uncertain "
          "(margin 0.2): check")
    sel = {"jaw": "upper", "missing": "27",
           "reasons": "missing 27; crowding 3.7 mm, irregularity 0.7 mm; model in doubt: " + fl[:120]}
    assert check_hint(sel, fl) == ("нумерація сумнівна: звірте номери; не знайдено 27; мітка розірвана: 17; "
                                   "низька впевненість: 16, 17; скупченість")
    sel = {"jaw": "lower", "missing": "35 36 37 43 47",
           "reasons": "missing 35 36 37 43 47; spacing 15.1 mm; model in doubt"}
    assert check_hint(sel, "label split across separate regions (possible duplicate numbering): [44, 45] | "
                           "only 9 teeth found") == ("не знайдено 35 36 37 43 47 (усього 9 зубів); "
                                                     "мітка розірвана: 44, 45")
    # positional classes in the numbering checks become FDI codes; unknown flags pass through
    hint = check_hint({"jaw": "upper", "reasons": ""},
                      "numbering: teeth out of arch order: 3/4 | numbering: class 10 lies on the wrong "
                      "side of the midline | orientation: unusual arch width 25.0 mm (units? partial "
                      "scan?) | something new")
    a, b, c = (int(class_to_fdi([k], "upper")[0]) for k in (3, 4, 10))
    assert hint == (f"номери не по порядку дуги ({a}/{b}): перевірте; зуб {c} по інший бік від середини: "
                    f"перевірте номер; незвична ширина дуги 25 мм: неповний скан?; something new")
    assert check_hint({"jaw": "lower", "reasons": "third molars"}) == "є треті моляри"
    assert check_hint({"jaw": "upper", "reasons": "spacing 4.0 mm", "missing": ""}) == "проміжки між зубами"
    assert check_hint({"jaw": "lower", "reasons": "crowding 0.0 mm, irregularity 1.1 mm"}) == "зуби зміщені з дуги"
    assert check_hint({"jaw": "upper", "reasons": ""}, "") == ""


def test_construction_code_is_accepted_and_not_scored(tmp_path):
    """Code 99 («конструкція»: a removable denture, clasps, abutments) passes the checks, stays in
    the JSON, is IGNORE for training and is left out of the model scores."""
    from alignerseg.evaluate import score_scan
    from alignerseg.fdi import IGNORE, PROSTHESIS, fdi_to_class

    assert PROSTHESIS == 99 and (fdi_to_class([99, 0, 46], "lower") == [IGNORE, 0, 6]).all()
    anon, pre, gt, sel = _setup(tmp_path)
    V, F, fdi = gt["AAAAAAAA_upper"]
    final = fdi.copy()
    final[fdi == 26] = PROSTHESIS                    # the "tooth" 26 is an artificial tooth of a denture
    ret = tmp_path / "returned"
    ret.mkdir()
    (ret / "AAAAAAAA_upper.json").write_text(json.dumps(
        {"jaw": "upper", "labels": final.tolist(), "tags": ["denture"],
         "meta": {"status": "labeled", "labeler": "TA", "prosthesis_code": 99}}))
    rows = collect_labels(ret, anon, tmp_path / "out", prelabel_dir=pre, log=lambda *a: None)
    r = rows[0]
    assert not r["error"], r["error"]
    assert "99" not in r["teeth"].split() and "26" not in r["teeth"].split()
    assert "construction (99)" in r["warnings"] and "pieces" not in r["warnings"]
    assert r["model_miou"] == 1.0 and r["model_wrong_numbers"] == ""   # the model's 26 there is not an error
    assert read_labels_json(tmp_path / "out" / "AAAAAAAA" / "AAAAAAAA_upper.json")["labels"].max() == 99

    # scoring: the construction neither helps nor hurts, in the ground truth or in the prediction
    pred = fdi.copy()
    s_full = score_scan(V, F, final, pred)
    keep = fdi != 26
    assert s_full["miou"] == 1.0 and s_full["tooth_identification"] == 1.0 and s_full["extra"] == ""
    other = final.copy()
    other[(fdi == 25)] = PROSTHESIS                  # a second labeller also put 25 under the construction
    s_cal = score_scan(V, F, final, other)
    assert s_cal["miou"] == 1.0 and s_cal["n_gt_teeth"] == len(np.unique(fdi[keep & (fdi != 25)])) - 1

    from alignerseg.preprocess import PrepConfig, preprocess_dataset
    prep = preprocess_dataset(tmp_path / "out", tmp_path / "proc", PrepConfig(target_faces=1500), workers=1)
    assert prep[0]["ignored_faces"] > 0 and not prep[0]["error"]
