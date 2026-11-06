"""CONV-04 v1 (jaw check) and CONV-05 frame diagnostics (Phase 2): features from synthetic jaws, the fit and its
calibration, swapped copies, the CLI round trip, bench's feature table and the diagnostics' renders."""

import csv
import json

import numpy as np
import pytest

from alignerseg.fdi import class_to_fdi
from alignerseg.geometry import vertex_to_face_labels
from alignerseg.io import save_ply, write_labels_json
from alignerseg.synth import generate_jaw
from dentalseg import bench as bm
from dentalseg import jawcheck as jc
from dentalseg.cli import main


def _rows(n, seed=1):
    rng = np.random.default_rng(seed)
    rows = []
    for i in range(n):
        jaw = "upper" if i % 2 == 0 else "lower"
        V, F, cls, _ = generate_jaw(jaw, rng, spacing=1.0, patient_scale=rng.uniform(0.9, 1.1))
        rows.append({"name": f"S{i // 2:05d}X_{jaw}", "jaw": jaw, **jc.crown_features(V, F, vertex_to_face_labels(F, cls))})
    return rows


@pytest.fixture(scope="module")
def synth_rows():
    return _rows(48)


def test_features_are_finite_where_teeth_exist_and_do_not_depend_on_the_name(synth_rows):
    r = synth_rows[0]
    assert set(jc.FEATURES) <= set(r)
    assert r["n_teeth"] >= 10 and np.isfinite(r["md1"]) and np.isfinite(r["blmd6"]) and r["miss1"] == 0.0
    assert 0.0 <= r["palate_frac"] < 1.0
    # the features are computed without the stated jaw: a swapped copy is the same row with the other name
    assert "jaw" not in jc.FEATURES


def test_fit_separates_synthetic_jaws_and_flags_every_swapped_copy(synth_rows):
    m = jc.fit(synth_rows)
    assert m["training"]["n"] == 48 and m["training"]["cv_accuracy"] == 1.0
    assert len(m["training"]["hardest_s_true_jaw"]) == 10 and len(m["_report"]["hardest"]) == 10
    assert m["training"]["n_teeth_min"] == min(r["n_teeth"] for r in synth_rows)
    ev = jc.evaluate(m, synth_rows)
    assert ev["swapped_flagged_rate"] == 1.0 and not ev["missed_swaps"]
    assert not ev["false_conflicts"] and ev["correct"]["agree"] == 48
    held_out = _rows(12, seed=9)          # scans the model has not seen
    ev2 = jc.evaluate(m, held_out)
    assert ev2["swapped_flagged_rate"] == 1.0 and not ev2["false_conflicts"]


def test_calibration_band_catches_every_swap_and_never_a_correct_name():
    y = np.array([1, 1, 1, 0, 0, 0, 1, 0], dtype=float)
    p = np.array([0.99, 0.95, 0.35, 0.02, 0.10, 0.70, 0.90, 0.05])     # two hard scans: 0.35 upper, 0.70 lower
    th = jc.calibrate(p, y, safety=0.02)
    s_correct = np.where(y == 1, p, 1 - p)
    assert th["min_s_correct"] == pytest.approx(0.30) and th["t_conflict"] == pytest.approx(0.28)
    assert th["t_verified"] == pytest.approx(0.72)
    for s in s_correct:
        assert jc.decide(float(s), th["t_conflict"], th["t_verified"]) != "conflict"
        assert jc.decide(float(1 - s), th["t_conflict"], th["t_verified"]) != "agree"
    # fully separated: one cut in the middle of the gap, no unsure band
    th2 = jc.calibrate(np.array([0.95, 0.9, 0.05, 0.1]), np.array([1, 1, 0, 0.0]))
    assert th2["t_conflict"] == th2["t_verified"] == pytest.approx(0.5)


def test_fit_refuses_too_few_scans_and_skips_rows_with_errors(synth_rows):
    with pytest.raises(ValueError):
        jc.fit(synth_rows[:10])
    rows = synth_rows + [{"name": "BAD00000_upper", "jaw": "upper", "error": "boom",
                          **{f: float("nan") for f in jc.FEATURES}}]
    assert jc.fit(rows)["training"]["n"] == 48


def _pairs(root, n, seed=3):
    rng = np.random.default_rng(seed)
    names = []
    for i in range(n):
        jaw = "upper" if i % 2 == 0 else "lower"
        name = f"P{i // 2:07d}_{jaw}"
        V, F, cls, _ = generate_jaw(jaw, rng, spacing=1.0)
        save_ply(root / name / f"{name}.ply", V, F)
        write_labels_json(root / name / f"{name}.json", class_to_fdi(cls, jaw), jaw, name.split("_")[0])
        names.append(name)
    return names


def test_cli_ground_truth_features_fit_and_eval(tmp_path):
    names = _pairs(tmp_path / "raw", 24)
    (tmp_path / "list.txt").write_text("\n".join(names + ["NOPE0000_lower"]) + "\n")
    out = tmp_path / "features.csv"
    code = main(["jaw-features", "--list", str(tmp_path / "list.txt"), "--data-root", str(tmp_path / "raw"),
                 "--target-faces", "4000", "--out", str(out)])
    assert code == 2                                   # one listed scan is missing: reported, not dropped
    rows = jc.read_table(out)
    assert len(rows) == 25 and [r["name"] for r in rows if r["error"]] == ["NOPE0000_lower"]
    assert all(np.isfinite(r["md6"]) for r in rows if not r["error"])
    with pytest.raises(SystemExit):                    # a fit without its dataset manifest is refused (rule 8)
        main(["jaw-fit", str(out), "--out", str(tmp_path / "jaw_model.json")])
    assert main(["jaw-fit", str(out), "--out", str(tmp_path / "jaw_model.json"),
                 "--licence-note", "synthetic jaws (alignerseg.synth), no licence restriction"]) == 0
    m = jc.load_model(tmp_path / "jaw_model.json")
    assert m["training"]["n"] == 24 and m["features"] == list(jc.FEATURES)
    assert m["rule"] == jc.RULE and m["licence_note"].startswith("synthetic") and len(m["source"]["tables"]) == 1
    text = (tmp_path / "jaw_model.json").read_text()
    assert "P000" not in text and "_report" not in text      # scan names stay out of model files
    assert main(["jaw-eval", "--model", str(tmp_path / "jaw_model.json"), "--features", str(out),
                 "--out", str(tmp_path / "ev")]) == 0
    ev = json.loads((tmp_path / "ev" / "jaw_eval.json").read_text())
    assert ev["n"] == 24 and ev["swapped_flagged_rate"] == 1.0 and ev["skipped"] == ["NOPE0000_lower"]
    with open(tmp_path / "ev" / "jaw_eval_per_scan.csv") as fh:
        assert len(list(csv.DictReader(fh))) == 24
    # a model file of another kind or feature set is refused
    bad = json.loads((tmp_path / "jaw_model.json").read_text())
    bad["features"] = bad["features"][:-1]
    (tmp_path / "bad.json").write_text(json.dumps(bad))
    with pytest.raises(ValueError):
        jc.load_model(tmp_path / "bad.json")


class DecimatedPredictor:
    """Returns the ground truth as the prediction, with the decimated canonical mesh bench's features need."""

    def __init__(self, scans):
        self.scans = scans

    def predict(self, V, F, jaw, name="scan", flip_occlusal=False, flip_anterior=False):
        Vs, Fs, cls = self.scans[name]
        return {"labels": class_to_fdi(cls, jaw),
                "decimated": {"vertices": Vs, "faces": Fs, "classes": vertex_to_face_labels(Fs, cls)},
                "report": {"teeth": [], "flags": [], "needs_review": False, "auto_fixes": [],
                           "orientation": {"front_checks_agree": True, "occlusal_method": "normal_sum"}}}


def test_bench_writes_the_jaw_features_of_its_predictions(tmp_path):
    rng = np.random.default_rng(5)
    scans, names = {}, []
    for i, jaw in enumerate(("upper", "lower", "upper")):
        name = f"B{i:07d}_{jaw}"
        V, F, cls, _ = generate_jaw(jaw, rng, spacing=1.0)
        save_ply(tmp_path / "raw" / name / f"{name}.ply", V, F)
        write_labels_json(tmp_path / "raw" / name / f"{name}.json", class_to_fdi(cls, jaw), jaw, name.split("_")[0])
        scans[name] = (V, F, cls)
        names.append(name)
    src = bm.scan_sources([tmp_path / "raw"])
    bm.bench(DecimatedPredictor(scans), names, src, tmp_path / "out", log=lambda *a: None)
    rows = jc.read_table(tmp_path / "out" / "jaw_features.csv")
    assert [r["name"] for r in rows] == names and [r["jaw"] for r in rows] == ["upper", "lower", "upper"]
    assert all(np.isfinite(r["md1"]) and not r["error"] for r in rows)
    assert all(r["front_checks_agree"] is True for r in rows)       # the frame cue travels with the features
    with open(tmp_path / "out" / "per_scan.csv") as fh:
        per = list(csv.DictReader(fh))
    assert all(r["jaw_v1"] in ("agree", "unsure", "conflict") for r in per)    # v1 as the pipeline runs it
    assert all(r["jaw_from_widths"] in ("", "upper", "lower") for r in per)     # v0 kept for comparison
    summary = bm.summarize_bench(per, names)
    assert summary["jaw_check_v1"]["scans"] == 3


# ------------------------------------------------------------------ the decision rule of D-43 (G-38)
def _row_like(r, **kw):
    out = dict(r)
    out.update(kw)
    return out


def test_two_cue_rule_conditions_and_symmetry(synth_rows):
    m = jc.fit(synth_rows)
    r = synth_rows[0]                                                   # an upper jaw the model agrees with
    a = jc.check(m, r, "upper")
    assert a["decision"] == "agree" and a["likely"] == "upper" and a["v0"] == "upper" and a["rule"] == jc.RULE
    assert jc.check(m, r, "lower")["decision"] == "conflict"
    cases = {
        "front": ({}, {"front_checks_agree": False}, "front checks disagree"),
        "few teeth": ({"n_teeth": m["training"]["n_teeth_min"] - 1}, {}, "fewer than in any training scan"),
        "cues": ({"v0_cost_ratio": -abs(r["v0_cost_ratio"])}, {}, "crown widths alone to the lower jaw"),
    }
    for _, (feat_kw, call_kw, why) in cases.items():
        rr = _row_like(r, **feat_kw)
        for stated in ("upper", "lower"):                               # unsure under both names, never one
            d = jc.check(m, rr, stated, **call_kw)
            assert d["decision"] == "unsure" and why in d["reason"]
    # v0 without an answer: the classifier decides alone
    assert jc.check(m, _row_like(r, v0_cost_ratio=float("nan")), "upper")["decision"] in ("agree", "unsure")
    assert jc.v0_jaw({"v0_cost_ratio": 0.0}) is None and jc.v0_jaw({"v0_cost_ratio": 0.3}) == "upper"


def test_evaluate_uses_the_frame_cue_when_the_table_has_it(synth_rows):
    m = jc.fit(synth_rows)
    rows = [_row_like(r, front_checks_agree=(i != 0)) for i, r in enumerate(synth_rows)]
    ev = jc.evaluate(m, rows)
    assert ev["front_checks_known"] == 48 and ev["correct"]["unsure"] >= 1 and ev["swapped_flagged_rate"] == 1.0
    assert ev["per_scan"][0]["correct"] == "unsure" and "front checks" in ev["per_scan"][0]["reason"]
    # bench's in-memory rows carry 1/0, not True/False: 0 must count as disagreeing
    ev01 = jc.evaluate(m, [_row_like(r, front_checks_agree=int(i != 0)) for i, r in enumerate(synth_rows)])
    assert ev01["per_scan"][0]["correct"] == "unsure" and ev01["correct"] == ev["correct"]


def test_packaged_model_carries_its_manifest_and_no_scan_names():
    m = jc.packaged_model()
    assert m["kind"] == jc.KIND and m["rule"] == jc.RULE and m["features"] == list(jc.FEATURES)
    assert m["training"]["n"] == 1165 and m["training"]["n_teeth_min"] == 8.0
    assert "Teeth3DS+" in m["licence_note"] and "Udini" in m["licence_note"]
    assert m["source"]["tables"][0]["sha256"] and m["thresholds"]["t_conflict"] == m["thresholds"]["t_verified"]
    text = jc.PACKAGED.read_text()
    assert "_upper" not in text and "_lower" not in text and '"hardest"' not in text


def test_packaged_model_on_real_rows():
    """Numbers-only feature rows of official Teeth3DS+ test scans (ground truth; the model never saw them):
    twelve it verifies and two whose cues disagree."""
    m = jc.packaged_model()
    rows = jc.read_table(__import__("pathlib").Path(__file__).parents[1] / "data" / "jawcheck" / "t3d_test_gt_rows.csv")
    assert len(rows) == 14
    other = {"upper": "lower", "lower": "upper"}
    got = [(jc.check(m, r, r["jaw"])["decision"], jc.check(m, r, other[r["jaw"]])["decision"]) for r in rows]
    assert got[:12] == [("agree", "conflict")] * 12
    assert got[12:] == [("unsure", "unsure")] * 2


def test_frame_diagnostics_numbers_and_renders(tmp_path):
    names = _pairs(tmp_path / "raw", 2, seed=7)
    lst = tmp_path / "conv05.csv"
    lst.write_text("name,reasons\n" + "\n".join(f"{n},midline_misses_centrals" for n in names)
                   + "\nGONE0000_lower,import_excluded\n")
    code = main(["frame-diagnostics", "--list", str(lst), "--data-root", str(tmp_path / "raw"),
                 "--out", str(tmp_path / "diag")])
    assert code == 2                                   # the missing scan is a row with an error
    with open(tmp_path / "diag" / "frame_diagnostics.csv") as fh:
        rows = {r["name"]: r for r in csv.DictReader(fh)}
    assert rows["GONE0000_lower"]["error"] == "scan not found"
    for n in names:
        assert rows[n]["reasons"] == "midline_misses_centrals" and rows[n]["checked"] in ("0", "1")
        assert "front_checks_agree" in rows[n] and (tmp_path / "diag" / "renders" / f"{n}.png").stat().st_size > 5000
