"""Benchmark harness: bench (every listed scan scored or counted as failed; official aggregation), compare
(identical lists, patient bootstrap, margins), handedness measurement (CONV-02 tool), label stats, CLI."""

import csv
import json
import zipfile

import numpy as np
import pytest

from alignerseg.fdi import class_to_fdi
from alignerseg.io import save_obj, save_ply, write_labels_json
from alignerseg.synth import generate_jaw, to_scanner_frame
from dentalseg import bench as bm
from dentalseg import compare as cp
from dentalseg import handedness as hd
from dentalseg.cli import main
from dentalseg.labelstats import label_stats


class FakePredictor:
    """Perfect on most scans; swaps two teeth on one; predicts no tooth on one; crashes on one."""

    def __init__(self, gt):
        self.gt = gt

    def predict(self, V, F, jaw, name="scan", flip_occlusal=False, flip_anterior=False):
        if name == "CRASH000_lower":
            raise RuntimeError("model exploded")
        lab = self.gt[name].copy()
        if name == "SWAP0000_lower":
            lab[self.gt[name] == 44], lab[self.gt[name] == 45] = 45, 44
        if name == "EMPTY000_lower":
            lab[:] = 0
        teeth = [{"fdi": int(c), "confidence": 0.9} for c in np.unique(lab) if c]
        return {"labels": lab, "report": {"teeth": teeth, "flags": [], "needs_review": False, "auto_fixes": [],
                                          "orientation": {"front_checks_agree": True, "occlusal_method": "normal_sum"}}}


@pytest.fixture(scope="module")
def dataset(tmp_path_factory):
    root = tmp_path_factory.mktemp("t3d")
    rng = np.random.default_rng(4)
    gt = {}
    names = ["GOOD0000_lower", "GOOD0000_upper", "SWAP0000_lower", "EMPTY000_lower", "CRASH000_lower", "ZIPPED00_lower"]
    with zipfile.ZipFile(root / "data_part_1.zip", "w") as z:
        for n in names:
            jaw = n.split("_")[1]
            V, F, cls, _ = generate_jaw(jaw, rng, spacing=0.9)
            fdi = class_to_fdi(cls, jaw)
            gt[n] = fdi
            if n == "ZIPPED00_lower":          # only in the zip (as a scan our import rejected)
                save_obj(root / "tmp.obj", V, F)
                z.write(root / "tmp.obj", f"lower/{n.split('_')[0]}/{n}.obj")
                z.writestr(f"lower/{n.split('_')[0]}/{n}.json",
                           json.dumps({"id_patient": n.split("_")[0], "jaw": jaw, "labels": fdi.tolist(),
                                       "instances": bm_instances(fdi)}))
            else:
                save_ply(root / "raw" / n / f"{n}.ply", V, F)
                write_labels_json(root / "raw" / n / f"{n}.json", fdi, jaw, n.split("_")[0])
    (root / "tmp.obj").unlink()
    lst = root / "list.txt"
    lst.write_text("\n".join(names + ["MISSING0_lower"]) + "\n")
    return root, gt, names + ["MISSING0_lower"], lst


def bm_instances(fdi):
    from alignerseg.io import instances_from_labels

    return np.asarray(instances_from_labels(fdi)).tolist()


def test_bench_scores_every_listed_scan(dataset, tmp_path):
    root, gt, names, _ = dataset
    src = bm.scan_sources([root / "raw"], [root / "data_part_1.zip"])
    assert src["ZIPPED00_lower"][0] == "zip" and src["GOOD0000_lower"][0] == "pair"
    rows = bm.bench(FakePredictor(gt), names, src, tmp_path, log=lambda *a: None)
    by = {r["name"]: r for r in rows}
    assert len(rows) == len(names)
    assert by["CRASH000_lower"]["failed"] == 1 and "exploded" in by["CRASH000_lower"]["error"]
    assert by["MISSING0_lower"]["failed"] == 1 and by["MISSING0_lower"]["error"] == "scan not found"
    assert by["GOOD0000_lower"]["miou"] == pytest.approx(1.0) and by["GOOD0000_lower"]["all_correct"] == 1.0
    assert by["ZIPPED00_lower"]["miou"] == pytest.approx(1.0) and by["ZIPPED00_lower"]["source"] == "zip"
    assert by["SWAP0000_lower"]["all_correct"] == 0.0 and by["EMPTY000_lower"]["no_valid_pred_tooth"] == 1
    s = bm.summarize_bench(rows, names, "toy")
    assert (s["n_listed"], s["n_scored"], s["n_failed"]) == (7, 5, 2)
    o = s["official"]
    assert sorted(o["zeroed_scans"]) == ["CRASH000_lower", "EMPTY000_lower", "MISSING0_lower"]
    perfect = [by[n] for n in ("GOOD0000_lower", "GOOD0000_upper", "ZIPPED00_lower")]
    assert all(r["TSA"] == pytest.approx(1.0) and r["exp_neg_TLA"] == pytest.approx(1.0) and r["TIR"] == 1.0
               for r in perfect)
    expected_tsa = (3 * 1.0 + by["SWAP0000_lower"]["TSA"]) / 7
    assert o["TSA"] == pytest.approx(expected_tsa)
    with open(tmp_path / "per_scan.csv") as fh:
        assert len(list(csv.DictReader(fh))) == 7
    bm.write_summary(s, tmp_path, bm.reproduce(s | {"miou": 0.8862, "tooth_identification": 0.9611},
                                               "teeth3ds_v1@t3d-test-591"))
    assert "Reproduced: **no**" in (tmp_path / "summary.md").read_text()      # TIA 0.9611 vs 0.965: outside


def test_reproduce_tolerance():
    s = {"miou": 0.8862, "tooth_identification": 0.9672, "boundary_assd_mm": 0.17, "boundary_hd95_mm": 1.1,
         "challenge_score": 0.97, "n_listed": 591}
    r = bm.reproduce(s, "teeth3ds_v1@t3d-test-591")
    assert r["miou"]["pass"] and r["tooth_identification"]["pass"] and r["passed"]
    assert "pass" not in r["boundary_assd_mm"]                      # reported, not gated
    assert not bm.reproduce(dict(s, miou=0.882), "teeth3ds_v1@t3d-test-591")["passed"]
    assert not bm.reproduce({k: v for k, v in s.items() if k != "n_listed"}, "teeth3ds_v1@t3d-test-591")["passed"]


def _per_scan(path, rows):
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def _runs(tmp_path, delta):
    rng = np.random.default_rng(0)
    base, cand = [], []
    for p in range(40):
        for jaw in ("upper", "lower"):
            m = 0.88 + 0.03 * rng.standard_normal()
            row = {"name": f"P{p:07d}_{jaw}", "jaw": jaw, "failed": 0, "miou": m, "tooth_identification": 0.96,
                   "all_correct": 1.0, "boundary_assd_mm": 0.16}
            base.append(row)
            cand.append(dict(row, miou=m + delta + 0.0005 * rng.standard_normal(), boundary_assd_mm=0.15))
    _per_scan(tmp_path / "base.csv", base)
    _per_scan(tmp_path / "cand.csv", cand)
    return tmp_path / "base.csv", tmp_path / "cand.csv"


def test_compare_verdicts_and_identical_lists(tmp_path):
    b, c = _runs(tmp_path, +0.004)
    r = cp.compare(b, c, n_boot=2000, margins=cp.START_MARGINS)     # the starting values: TIA had no margin
    mi = r["metrics"]["miou"]
    assert mi["lo"] < mi["mean"] < mi["hi"] and mi["mean"] == pytest.approx(0.004, abs=3e-4)
    assert mi["not_worse"] and mi["better_ci"] and mi["better"] == 80
    assert r["metrics"]["boundary_assd_mm"]["mean"] == pytest.approx(0.01) and r["metrics"]["boundary_assd_mm"]["better_ci"]
    assert r["metrics"]["tooth_identification"]["not_worse"] is None          # margin pending
    assert r["patients"] == 40 and r["slices"]["jaw=upper"]["n"] == 40
    cp.write_compare_md(r, tmp_path / "compare.md", "baseline", "candidate")
    md = (tmp_path / "compare.md").read_text()
    assert "Identical scan lists: **yes** (80 scans, 40 patients" in md and "margin pending" in md
    b2, c2 = _runs(tmp_path, -0.006)
    assert cp.compare(b2, c2, n_boot=2000, margins=cp.START_MARGINS)["metrics"]["miou"]["not_worse"] is False
    # the default is the approved T-20 set (G-29): every metric has a margin, none below its starting value,
    # and 0.006 lies within mIoU's 0.008
    assert set(cp.T20_MARGINS) == set(cp.METRICS)
    assert all(cp.T20_MARGINS[m] >= cp.START_MARGINS.get(m, 0.001) for m in cp.METRICS)
    r2 = cp.compare(b2, c2, n_boot=2000)
    assert all(v["not_worse"] is not None for v in r2["metrics"].values() if v["n"])
    assert r2["metrics"]["miou"]["margin"] == 0.008 and r2["metrics"]["miou"]["not_worse"] is True
    b3, c3 = _runs(tmp_path, -0.012)
    assert cp.compare(b3, c3, n_boot=2000)["metrics"]["miou"]["not_worse"] is False
    rows = list(csv.DictReader(open(c2)))[:-1]
    _per_scan(tmp_path / "short.csv", rows)
    with pytest.raises(cp.ListMismatch):
        cp.compare(b2, tmp_path / "short.csv")


def test_cluster_bootstrap_moves_patients_together():
    d = {f"P{p:07d}_{j}": (1.0 if p < 5 else 0.0) for p in range(10) for j in ("upper", "lower")}
    mean, lo, hi = cp.cluster_bootstrap(d, n_boot=4000)
    assert mean == pytest.approx(0.5)
    # 10 independent patients: CI of a proportion of patients, wider than if the 20 scans were independent
    assert hi - lo > 0.4


def test_calibrate_margins(tmp_path):
    b, c = _runs(tmp_path, 0.0)
    m = cp.calibrate_margins(b, c, n_boot=2000)
    assert m["miou"]["noise_bound"] < 0.003 and m["miou"]["start_margin_above_noise"] is True
    assert m["tooth_identification"]["start_margin"] is None


def test_handedness_measurement_on_synthetic_arches():
    rng = np.random.default_rng(9)
    rows = []
    for k in range(6):
        jaw = ("upper", "lower")[k % 2]
        V, F, cls, _ = generate_jaw(jaw, rng)
        fdi = class_to_fdi(cls, jaw)
        Vs = to_scanner_frame(V, jaw, rng)[0]
        r = hd.measure(Vs, F, fdi, jaw)
        assert r["checked"] == 1 and r["quadrants_agree"] == 1 and r["centrals_agree"] == 1, r
        swapped = np.where(fdi > 0, fdi + np.where(fdi // 10 % 2 == 1, 10, -10), 0)   # left/right swapped labels
        assert hd.measure(Vs, F, swapped, jaw)["quadrants_agree"] == 0
        rows.append(dict(r, name=f"S{k:07d}_{jaw}"))
    s = hd.summarize(rows)
    assert s["upper"]["agree"] == 3 and not s["upper"]["disagree"]
    assert s["conv02_pass"] is False                               # fewer than 50 checked scans per jaw


def test_label_stats(tmp_path):
    for i, (labels, tags, status) in enumerate([([0, 55, 55, 16], ["deferred"], "labeled"),
                                                ([0, 65, 11, 211], [], "reviewed"), ([0, 31, 41], [], "auto")]):
        (tmp_path / f"S{i}.json").write_text(json.dumps({"jaw": "upper", "labels": labels, "tags": tags,
                                                          "meta": {"status": status}}))
    (tmp_path / "notes.json").write_text(json.dumps({"other": 1}))
    s = label_stats([tmp_path])
    assert s["files"] == 3 and s["files_with_primary"] == 2 and s["primary_codes"] == [55, 65]
    assert s["per_code_files"][55] == 1 and s["per_code_vertices"][55] == 2 and s["supernumerary_codes"] == [211]
    assert s["statuses"] == {"labeled": 1, "reviewed": 1, "auto": 1} and s["tags"] == {"deferred": 1}


def test_cli_smoke(dataset, tmp_path, capsys):
    root, gt, names, lst = dataset
    split = tmp_path / "split.json"
    split.write_text(json.dumps({"train": ["GOOD0000_lower"], "val": [], "test": ["GOOD0000_upper"]}))
    assert main(["check-leakage", "--split", str(split)]) == 2            # same patient in train and test (a finding)
    split.write_text(json.dumps({"train": ["SWAP0000_lower"], "val": [], "test": ["GOOD0000_upper"]}))
    assert main(["check-leakage", "--split", str(split), "--data-root", str(root / "raw"),
                 "--index", str(tmp_path / "idx.csv")]) == 0
    assert (tmp_path / "idx.csv").exists()
    assert main(["label-stats", str(root / "raw"), "--out", str(tmp_path / "codes.csv")]) == 0
    b, c = _runs(tmp_path, 0.001)
    assert main(["compare", str(b), str(c), "--out", str(tmp_path / "compare.md")]) == 0
    assert "Identical scan lists" in capsys.readouterr().out


def test_check_leakage_fingerprints_scans_only_in_the_zips(dataset, tmp_path):
    """A scan the import rejected lives only in the dataset zip: without --zips it has no fingerprint and the check
    fails closed (pod run 2-2, step 5); with --zips it is fingerprinted from the zip and written to the index."""
    root, gt, names, lst = dataset
    split = tmp_path / "split.json"
    split.write_text(json.dumps({"train": ["SWAP0000_lower"], "test": ["GOOD0000_upper", "ZIPPED00_lower"]}))
    common = ["check-leakage", "--split", str(split), "--subsets", "train,test", "--data-root", str(root / "raw")]
    assert main(common + ["--index", str(tmp_path / "without.csv")]) == 2
    assert main(common + ["--zips", str(root / "data_part_1.zip"), "--index", str(tmp_path / "with.csv")]) == 0
    assert "ZIPPED00_lower" in (tmp_path / "with.csv").read_text()


def test_tooth_detection_counts_teeth_regardless_of_number():
    g = np.array([0, 0, 11, 11, 11, 11, 12, 12, 12, 12, 13, 13, 0, 99])
    # 11 found under another number, 12 half covered (IoU 0.5: found), 13 missed, 14 extra, objects (99) ignored
    p = np.array([0, 0, 21, 21, 21, 21, 12, 12, 0, 0, 0, 0, 14, 99])
    assert bm.tooth_detection(g, p) == {"det_tp": 2, "det_fn": 1, "det_fp": 1}
    assert bm.tooth_detection(g, np.zeros_like(g)) == {"det_tp": 0, "det_fn": 3, "det_fp": 0}
    rows = [{"name": "A_lower", "failed": 0, "det_tp": 2, "det_fn": 1, "det_fp": 1, "TSA": 1, "exp_neg_TLA": 1, "TIR": 1},
            {"name": "B_lower", "failed": 0, "det_tp": 3, "det_fn": 0, "det_fp": 0, "TSA": 1, "exp_neg_TLA": 1, "TIR": 1}]
    d = bm.summarize_bench(rows, ["A_lower", "B_lower"])["tooth_detection"]
    assert (d["tp"], d["fn"], d["fp"]) == (5, 1, 1) and d["f1"] == pytest.approx(10 / 12)
